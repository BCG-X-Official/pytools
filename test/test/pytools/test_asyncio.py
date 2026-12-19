# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for :mod:`pytools.asyncio`.
"""

import asyncio
import gc
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from typing import cast

import pytest

from pytools.asyncio import async_flatten, iter_sync_to_async, unpack_exception_group


async def _delayed[T](items: list[T], delay: float) -> AsyncIterator[T]:
    # yield the given items, pausing before each one
    for item in items:
        await asyncio.sleep(delay)
        yield item


async def _failing(items: list[int]) -> AsyncIterator[int]:
    # yield the given items, then raise an exception
    for item in items:
        yield item
    msg = "nested iterator failed"
    raise ValueError(msg)


def _flatten[T](nested: list[AsyncIterable[T]]) -> list[T]:
    # flatten the nested iterators, and collect the elements in a list
    async def _collect() -> list[T]:
        return [item async for item in async_flatten(iter_sync_to_async(nested))]

    return asyncio.run(_collect())


def test_async_flatten() -> None:
    """
    Test that all elements of all nested iterators are returned.

    The elements of each nested iterator keep their order.
    """
    flat = _flatten(
        [
            iter_sync_to_async([1, 2, 3]),
            iter_sync_to_async([4, 5]),
            iter_sync_to_async([6]),
        ]
    )
    assert sorted(flat) == [1, 2, 3, 4, 5, 6]
    for subsequence in ([1, 2, 3], [4, 5]):
        positions = [flat.index(item) for item in subsequence]
        assert positions == sorted(positions)


def test_async_flatten_concurrent() -> None:
    """
    Test that the nested iterators are processed concurrently.

    The elements are returned in the order they are produced, not grouped by nested
    iterator.
    """
    flat = _flatten(
        [
            _delayed(["slow 1", "slow 2"], delay=0.2),
            _delayed(["fast 1", "fast 2"], delay=0.05),
        ]
    )
    assert flat == ["fast 1", "fast 2", "slow 1", "slow 2"]


def test_async_flatten_empty() -> None:
    """
    Test that empty nested iterators, and an empty outer iterator, are handled.
    """
    assert _flatten([]) == []
    assert _flatten([iter_sync_to_async([]), iter_sync_to_async([1])]) == [1]


def test_async_flatten_end_like_elements() -> None:
    """
    Test that no element is mistaken for the end of processing.

    The end of processing was signalled with the string ``"End"``, so that an element
    ``"End"`` truncated the result.
    """
    assert _flatten([iter_sync_to_async(["a", "End", "b"])]) == ["a", "End", "b"]


async def _slow_tracked(
    started: list[str], cancelled: list[str], name: str
) -> AsyncIterator[str]:
    # yield one item, then sleep for a long time; record start and cancellation
    started.append(name)
    try:
        yield name
        await asyncio.sleep(30)
        yield f"{name} late"
    except asyncio.CancelledError:
        cancelled.append(name)
        raise


def test_async_flatten_exception() -> None:
    """
    Test that an exception in a nested iterator is propagated in an exception group.
    """
    with pytest.raises(ExceptionGroup) as exc_info:
        _flatten([_failing([1, 2]), iter_sync_to_async([3])])
    assert [type(e) for e in unpack_exception_group(exc_info.value)] == [ValueError]
    assert exc_info.group_contains(ValueError, match=r"^nested iterator failed$")


def test_async_flatten_exception_cancels_siblings() -> None:
    """
    Test that a failing nested iterator cancels its siblings.

    The elements produced before the failure are still returned.
    """
    started: list[str] = []
    cancelled: list[str] = []
    collected: list[str] = []

    async def _run() -> None:
        async def _failing_late() -> AsyncIterator[str]:
            await asyncio.sleep(0.1)
            msg = "nested iterator failed"
            raise ValueError(msg)
            yield  # pragma: no cover

        try:
            async for item in async_flatten(
                iter_sync_to_async(
                    [
                        _slow_tracked(started, cancelled, "a"),
                        _failing_late(),
                        _slow_tracked(started, cancelled, "b"),
                    ]
                )
            ):
                # collect item by item, to keep those received before the exception
                collected.append(item)  # noqa: PERF401
        finally:
            # no task other than this one may be left running
            await asyncio.sleep(0)
            assert asyncio.all_tasks() == {asyncio.current_task()}

    with pytest.raises(ExceptionGroup):
        asyncio.run(_run())
    assert sorted(collected) == ["a", "b"]
    assert sorted(started) == ["a", "b"]
    assert sorted(cancelled) == ["a", "b"]


def test_async_flatten_multiple_exceptions() -> None:
    """
    Test that the exceptions of several failing nested iterators are all reported.
    """
    with pytest.raises(ExceptionGroup) as exc_info:
        _flatten([_failing([1]), _failing([2])])
    assert len(list(unpack_exception_group(exc_info.value))) == 2


def test_async_flatten_abandoned() -> None:
    """
    Test that abandoning the iterator early cancels the nested iterators.
    """
    started: list[str] = []
    cancelled: list[str] = []

    async def _run() -> None:
        flat = cast(
            "AsyncGenerator[str]",
            async_flatten(
                iter_sync_to_async(
                    [
                        _slow_tracked(started, cancelled, "a"),
                        _slow_tracked(started, cancelled, "b"),
                    ]
                )
            ),
        )
        assert await anext(flat) in {"a", "b"}
        await flat.aclose()
        await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(_run())
    assert sorted(cancelled) == sorted(started)
    assert started


def test_async_flatten_abandoned_after_failure() -> None:
    """
    Test that a producer failure after the consumer has left is not left unretrieved.

    Asyncio must not log "Task exception was never retrieved".
    """
    reported: list[dict[str, object]] = []

    async def _run() -> None:
        asyncio.get_running_loop().set_exception_handler(
            lambda _loop, context: reported.append(context)
        )
        flat = cast(
            "AsyncGenerator[int]", async_flatten(iter_sync_to_async([_failing([1])]))
        )
        assert await anext(flat) == 1
        # let the nested iterator fail, so that the producer is done with an error
        await asyncio.sleep(0.05)
        await flat.aclose()
        del flat
        gc.collect()

    asyncio.run(_run())
    assert not reported
