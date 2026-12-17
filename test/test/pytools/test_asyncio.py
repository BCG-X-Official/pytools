# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for :mod:`pytools.asyncio`.
"""

import asyncio
from collections.abc import AsyncIterable, AsyncIterator

import pytest

from pytools.asyncio import async_flatten, iter_sync_to_async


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


def test_async_flatten_exception() -> None:
    """
    Test that an exception in a nested iterator is propagated as it is.

    The exception is not wrapped in an :class:`ExceptionGroup`.
    """
    with pytest.raises(ValueError, match=r"^nested iterator failed$"):
        _flatten([_failing([1, 2]), iter_sync_to_async([3])])
