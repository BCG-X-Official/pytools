# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for :mod:`pytools.asyncio`.
"""

import asyncio
import gc
import warnings
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from typing import cast

import pytest

from pytools.asyncio import (
    arun,
    async_flatten,
    iter_sync_to_async,
    unpack_exception_group,
)

# timeout in seconds for tests that would hang if the code under test regressed
_TIMEOUT = 5.0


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


async def _counting(produced: list[int], n: int) -> AsyncIterator[int]:
    # yield the numbers 0 to n-1 without pausing; record each number when produced
    for i in range(n):
        produced.append(i)
        yield i


def test_async_flatten_backpressure() -> None:
    """
    Test that a nested iterator is suspended while the buffer is full.
    """
    produced: list[int] = []
    collected: list[int] = []

    async def _run() -> None:
        async with asyncio.timeout(_TIMEOUT):
            async for item in async_flatten(
                iter_sync_to_async([_counting(produced, 100)]), max_buffer=5
            ):
                if not collected:
                    # give the nested iterator ample time to run ahead
                    await asyncio.sleep(0.1)
                    # it is suspended once the buffer is full: besides the element
                    # being returned, at most 5 elements are buffered, and one more is
                    # waiting for a free slot in the buffer
                    assert len(produced) <= 1 + 5 + 1
                collected.append(item)

    asyncio.run(_run())
    assert collected == list(range(100))


def test_async_flatten_unbounded() -> None:
    """
    Test that a buffer size of 0 means an unlimited buffer, and negative sizes fail.
    """
    produced: list[int] = []

    async def _run() -> None:
        async with asyncio.timeout(_TIMEOUT):
            flat = cast(
                "AsyncGenerator[int]",
                async_flatten(
                    iter_sync_to_async([_counting(produced, 100)]), max_buffer=0
                ),
            )
            assert await anext(flat) == 0
            await asyncio.sleep(0.1)
            assert len(produced) == 100
            await flat.aclose()

    asyncio.run(_run())

    async def _run_negative() -> None:
        async for _ in async_flatten(iter_sync_to_async([]), max_buffer=-1):
            pass  # pragma: no cover

    with pytest.raises(ValueError, match=r"^arg max_buffer must not be negative"):
        asyncio.run(_run_negative())


def test_async_flatten_abandoned_with_full_buffer() -> None:
    """
    Test that abandoning the iterator while the buffer is full does not hang.

    The producer must not wait for a free slot to signal the end of processing, once
    the consumer has left.
    """
    produced: list[int] = []

    async def _run() -> None:
        async with asyncio.timeout(_TIMEOUT):
            flat = cast(
                "AsyncGenerator[int]",
                async_flatten(
                    iter_sync_to_async(
                        [_counting(produced, 100), _counting(produced, 100)]
                    ),
                    max_buffer=2,
                ),
            )
            assert await anext(flat) == 0
            # let the nested iterators fill the buffer
            await asyncio.sleep(0.1)
            await flat.aclose()
            await asyncio.sleep(0)
            assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(_run())
    assert len(produced) < 200


def test_async_flatten_exception_with_full_buffer() -> None:
    """
    Test that an exception in a nested iterator is propagated with a full buffer.

    The buffered elements are returned before the exception is raised.
    """
    collected: list[int] = []

    async def _failing_late() -> AsyncIterator[int]:
        # fail once the other nested iterator has filled the buffer
        await asyncio.sleep(0.05)
        msg = "nested iterator failed"
        raise ValueError(msg)
        yield  # pragma: no cover

    async def _run() -> None:
        async with asyncio.timeout(_TIMEOUT):
            async for item in async_flatten(
                iter_sync_to_async([_counting([], 100), _failing_late()]),
                max_buffer=3,
            ):
                if not collected:
                    # let the buffer fill up and the other nested iterator fail
                    await asyncio.sleep(0.1)
                collected.append(item)

    with pytest.raises(ExceptionGroup) as exc_info:
        asyncio.run(_run())
    assert exc_info.group_contains(ValueError, match=r"^nested iterator failed$")
    # the elements produced before the failure are returned, but no more than the
    # buffer can hold, plus the element being returned and one waiting for a slot
    assert collected == list(range(len(collected)))
    assert 1 <= len(collected) <= 1 + 3 + 1


#
# arun
#


async def _get_running_loop() -> asyncio.AbstractEventLoop:
    return asyncio.get_running_loop()


def test_arun() -> None:
    """
    Test that arun closes the event loops it creates, with and without a running loop.
    """
    loop = arun(_get_running_loop())
    assert loop.is_closed()

    async def _run_nested() -> tuple[asyncio.AbstractEventLoop, ...]:
        # arun from within a running event loop runs the coroutine in a new loop
        return tuple(arun(_get_running_loop()) for _ in range(3))

    outer_loop = asyncio.new_event_loop()
    try:
        inner_loops = outer_loop.run_until_complete(
            asyncio.wait_for(_run_nested(), timeout=_TIMEOUT)
        )
    finally:
        outer_loop.close()
    assert len({id(inner_loop) for inner_loop in inner_loops}) == 3
    assert outer_loop not in inner_loops
    assert all(inner_loop.is_closed() for inner_loop in inner_loops)


def test_arun_no_resource_warning() -> None:
    """
    Test that arun from within a running event loop does not leak an event loop.

    An unclosed event loop emits a :class:`ResourceWarning` when garbage collected.
    """

    async def _get_answer() -> int:
        return 42

    async def _run_nested() -> int:
        return arun(_get_answer())

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ResourceWarning)
        assert asyncio.run(asyncio.wait_for(_run_nested(), timeout=_TIMEOUT)) == 42
        gc.collect()
    assert not [w for w in caught if issubclass(w.category, ResourceWarning)]


class _Abort(BaseException):
    pass


async def _raise(exception: BaseException) -> None:
    raise exception


@pytest.mark.parametrize("nested", [False, True])
def test_arun_exception_groups(*, nested: bool) -> None:
    """
    Test that arun unpacks exception groups with a single atomic exception.

    This includes base exception groups; groups with multiple exceptions are raised
    unchanged.
    """

    def _arun(exception: BaseException) -> None:
        if nested:

            async def _run_nested() -> None:
                arun(_raise(exception))

            asyncio.run(asyncio.wait_for(_run_nested(), timeout=_TIMEOUT))
        else:
            arun(_raise(exception))

    # a single atomic exception in nested exception groups is raised directly
    with pytest.raises(ValueError, match=r"^single$"):
        _arun(
            ExceptionGroup("outer", [ExceptionGroup("inner", [ValueError("single")])])
        )

    # ... also if it is not an Exception, in a BaseExceptionGroup
    with pytest.raises(_Abort, match=r"^aborted$"):
        _arun(BaseExceptionGroup("outer", [_Abort("aborted")]))
    with pytest.raises(KeyboardInterrupt):
        _arun(BaseExceptionGroup("outer", [KeyboardInterrupt()]))

    # multiple exceptions are raised as the original group
    with pytest.raises(BaseExceptionGroup) as exc_info:
        _arun(BaseExceptionGroup("outer", [_Abort("a"), ValueError("b")]))
    assert exc_info.value.message == "outer"
    assert [type(e) for e in unpack_exception_group(exc_info.value)] == [
        _Abort,
        ValueError,
    ]
