# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of asyncio-related utilities.
"""

from __future__ import annotations

import asyncio
import logging
from asyncio import Queue
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import (
        AsyncIterable,
        AsyncIterator,
        Awaitable,
        Coroutine,
        Iterable,
        Iterator,
    )

log = logging.getLogger(__name__)

__all__ = [
    "aenumerate",
    "arun",
    "async_flatten",
    "iter_async_to_sync",
    "iter_sync_to_async",
    "unpack_exception_group",
]


#
# Constants
#

# sentinel to indicate the end of processing; a unique object, so that it cannot be
# mistaken for an element of the iterators being processed
_END = object()


#
# Functions
#


async def iter_async_to_sync[T](async_iterable: AsyncIterable[T]) -> Iterator[T]:
    """
    Materialize an asynchronous iterator as a list to enable synchronous iteration.

    :param async_iterable: an async iterator
    :return: the iterated elements as a list
    """
    return iter([product async for product in async_iterable])


async def iter_sync_to_async[T](iterable: Iterable[T]) -> AsyncIterator[T]:
    """
    Convert a synchronous iterator to an asynchronous iterator.

    :param iterable: a synchronous iterator
    :return: an async iterator
    """
    for product in iterable:
        yield product


async def aenumerate[T](
    async_iterable: AsyncIterable[T], start: int = 0
) -> AsyncIterator[tuple[int, T]]:
    """
    Asynchronous version of :func:`enumerate`.

    :param async_iterable: an asynchronous iterable
    :param start: the starting index (default: 0)
    :return: an asynchronous iterator of tuples containing the index and the element
    """
    i = start
    async for product in async_iterable:
        yield i, product
        i += 1


async def async_flatten[T](
    async_iter_of_iters: AsyncIterable[AsyncIterable[T]],
) -> AsyncIterator[T]:
    """
    Flatten an asynchronous iterator of asynchronous iterators into a single one.

    The nested iterators are processed concurrently in an :class:`asyncio.TaskGroup`,
    and their elements are returned in the order they are produced.

    If a nested iterator raises an exception, the remaining nested iterators are
    cancelled, and the elements produced so far are returned before the exception is
    propagated as an :class:`ExceptionGroup`, which contains all exceptions raised
    (see :func:`.arun` and :func:`.unpack_exception_group`). If the consumer abandons
    the returned iterator early, all nested iterators are cancelled as well.

    :param async_iter_of_iters: an asynchronous iterator of asynchronous iterators
    :return: an asynchronous iterator
    """
    queue: Queue[object] = asyncio.Queue()

    async def _process_nested(async_iter: AsyncIterable[T]) -> None:
        async for _value in async_iter:
            await queue.put(_value)

    async def _producer() -> None:
        try:
            # run the nested iterators concurrently; if one fails, the task group
            # cancels the others, then raises an exception group
            async with asyncio.TaskGroup() as task_group:
                async for async_iter in async_iter_of_iters:
                    task_group.create_task(_process_nested(async_iter))
        finally:
            # signal the end of processing by putting the sentinel in the queue
            await queue.put(_END)

    # start a new producer task to process the nested iterators
    producer_task = asyncio.create_task(_producer())

    try:
        # wait for the iterators to add their values to the queue
        while True:
            value = await queue.get()
            if value is _END:
                break
            yield cast("T", value)

        # wait for the producer task to complete, raising any exception it raised
        await producer_task
    finally:
        # if we get here early (the consumer abandoned the iterator, or was
        # cancelled), cancel the producer, which cancels the nested iterators
        if not producer_task.done():
            producer_task.cancel()
            await asyncio.gather(producer_task, return_exceptions=True)
        elif not producer_task.cancelled():
            # the producer failed while the consumer was leaving; the consumer is no
            # longer interested, but mark the exception as retrieved so that asyncio
            # does not log "Task exception was never retrieved"
            producer_task.exception()


def arun[T](coroutine: Coroutine[Any, Any, T]) -> T:
    """
    Run a coroutine and return the result once ready.

    If there is no event loop running, creates a new event loop in the current thread.
    If there is an event loop running, creates a new event loop in a new thread.

    :param coroutine: the coroutine to run
    :return: the result of the Awaitable once it has completed
    :raises Exception: if the coroutine raises a single exception
    :raises ExceptionGroup: if the coroutine raises multiple exceptions
    """
    # for logging only; not all coroutine-like objects define __qualname__
    coroutine_name = getattr(coroutine, "__qualname__", repr(coroutine))

    # Define a function that runs the event loop and executes the awaitable
    # This internal function is where the action happens, so we also add type hints here
    def _run_event_loop(loop: asyncio.AbstractEventLoop, awaitable: Awaitable[T]) -> T:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(awaitable)

    # Get the current event loop, if it exists
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        # There is no running loop. Run the coroutine in the current thread.
        log.debug(
            "arun: creating a new event loop in the current thread to run "
            "coroutine %s()",
            coroutine_name,
        )
        try:
            return asyncio.run(coroutine)
        except ExceptionGroup as e:
            # One or more coroutines raised exceptions. These exceptions are combined
            # into a (possibly nested) ExceptionGroup, which we catch here.
            # Traverse the nested exception groups to find the first atomic
            # sub-exception.
            exception_group = e
    else:
        # Create a new event loop to run the coroutine in a new thread
        log.debug(
            "arun: creating a new event loop in a new thread to run coroutine %s()",
            coroutine_name,
        )
        new_loop = asyncio.new_event_loop()

        try:
            # Use ThreadPoolExecutor to run the event loop in a new thread
            with ThreadPoolExecutor() as executor:
                # Schedule the execution of the coroutine in the new event loop,
                # and return the result once the coroutine has completed
                return executor.submit(_run_event_loop, new_loop, coroutine).result()
        except ExceptionGroup as e:
            # One or more coroutines raised exceptions. These exceptions are combined
            # into a (possibly nested) ExceptionGroup, which we catch here.
            # Traverse the nested exception groups to find the first atomic
            # sub-exception.
            exception_group = e

    atomic_exceptions = list(unpack_exception_group(exception_group))
    if len(list(atomic_exceptions)) == 1:
        # If there is only one atomic exception, raise it directly
        raise atomic_exceptions[0]
    # If there are multiple atomic exceptions, raise the exception group
    raise exception_group


def unpack_exception_group(exception_group: ExceptionGroup[Any]) -> Iterator[Exception]:
    """
    Unpack an :class:`ExceptionGroup` to yield its atomic exceptions.

    :param exception_group: the exception group to unpack
    :return: a generator of atomic exceptions
    """
    for exception in exception_group.exceptions:
        if isinstance(exception, ExceptionGroup):
            yield from unpack_exception_group(exception)
        else:
            yield exception
