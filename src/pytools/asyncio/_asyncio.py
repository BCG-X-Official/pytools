# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of asyncio-related utilities.
"""

from __future__ import annotations

import asyncio
import logging
from asyncio import Queue
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, cast, overload

if TYPE_CHECKING:
    from collections.abc import (
        AsyncIterable,
        AsyncIterator,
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
    Materialize an asynchronous iterable to enable synchronous iteration.

    Returns a synchronous iterator over a list of the elements of the iterable.
    This is a coroutine and must be awaited; the asynchronous iterable is consumed
    completely before the iterator is returned.

    :param async_iterable: an asynchronous iterable
    :return: a synchronous iterator over the materialized elements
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
    *,
    max_ahead: int = 1,
) -> AsyncIterator[T]:
    """
    Flatten an asynchronous iterator of asynchronous iterators into a single one.

    The nested iterators are processed concurrently in an :class:`asyncio.TaskGroup`,
    so their elements are interleaved in the order in which they are produced; the
    order of the elements of each nested iterator is preserved.

    Each nested iterator may run at most ``max_ahead`` elements ahead of the consumer:
    at most ``max_ahead`` of its elements have been produced but not yet requested by
    the consumer. Once this limit is reached, the nested iterator is suspended before
    producing its next element, until the consumer requests one of its elements. The
    limit applies to each nested iterator separately, so the elements waiting to be
    requested grow with the number of active nested iterators, but not with their
    length.

    With the default of ``1``, every nested iterator keeps producing its next element
    while the consumer processes the elements of other nested iterators, so the nested
    iterators still run concurrently, yet a fast nested iterator with a slow consumer
    does not buffer all its elements in memory. Raise ``max_ahead`` if the nested
    iterators produce their elements in bursts, or if producing an element is slow and
    the consumer should find several elements ready after processing a slow element;
    set it to ``0`` to let all nested iterators run to completion without waiting for
    the consumer.

    If a nested iterator, or the iteration of ``async_iter_of_iters`` itself, raises
    an exception, the remaining nested iterators are
    cancelled, and the elements produced so far are returned before the exception is
    propagated as an :class:`ExceptionGroup`, which contains all exceptions raised
    (see :func:`.arun` and :func:`.unpack_exception_group`). If the consumer abandons
    the returned iterator early, all nested iterators are cancelled as well, and
    nested iterators suspended at a ``yield`` are closed.

    :param async_iter_of_iters: an asynchronous iterator of asynchronous iterators
    :param max_ahead: the maximum number of elements per nested iterator that may
        wait to be requested by the consumer before the nested iterator is suspended;
        ``0`` for no limit (default: 1)
    :return: an asynchronous iterator
    :raises ValueError: if ``max_ahead`` is negative (raised when the iteration
        starts, not when this function is called)
    """
    if max_ahead < 0:
        msg = f"arg max_ahead must not be negative, but is {max_ahead}"
        raise ValueError(msg)

    # the queue is unbounded, so that putting the end marker never blocks; the number
    # of elements per nested iterator is limited by the semaphore of the iterator,
    # which is passed along with each element, so that the consumer can release it
    queue: Queue[tuple[object, asyncio.Semaphore | None]] = asyncio.Queue()

    # start a new producer task to process the nested iterators
    producer_task = asyncio.create_task(
        _flatten_producer(async_iter_of_iters, queue, max_ahead)
    )

    try:
        # wait for the iterators to add their values to the queue
        while True:
            value, semaphore = await queue.get()
            if value is _END:
                break
            if semaphore is not None:
                # let the nested iterator produce its next element
                semaphore.release()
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


async def _flatten_producer[T](
    async_iter_of_iters: AsyncIterable[AsyncIterable[T]],
    queue: Queue[tuple[object, asyncio.Semaphore | None]],
    max_ahead: int,
) -> None:
    # The producer of async_flatten: put the elements of the nested iterators into
    # the queue, followed by the end marker

    async def _process_nested(async_iter: AsyncIterable[T]) -> None:
        # each nested iterator has its own semaphore, which the consumer releases
        # when it takes an element of this iterator from the queue
        semaphore = asyncio.Semaphore(max_ahead) if max_ahead else None
        iterator = aiter(async_iter)
        try:
            while True:
                if semaphore is not None:
                    # wait until fewer than max_ahead elements of this iterator have
                    # been produced but not yet taken by the consumer, before
                    # producing the next one
                    await semaphore.acquire()
                try:
                    value = await anext(iterator)
                except StopAsyncIteration:
                    # the permit acquired for the missing element need not be
                    # released: the semaphore belongs to this iterator, and nothing
                    # waits for it
                    return
                queue.put_nowait((value, semaphore))
        except BaseException:
            # we were cancelled, or the iterator failed: close the iterator if it is
            # suspended at a yield (e.g., while we waited for the semaphore), instead
            # of leaving it to the garbage collector
            aclose = getattr(iterator, "aclose", None)
            if aclose is not None:
                await aclose()
            raise

    try:
        # run the nested iterators concurrently; if one fails, the task group
        # cancels the others, then raises an exception group
        async with asyncio.TaskGroup() as task_group:
            async for async_iter in async_iter_of_iters:
                task_group.create_task(_process_nested(async_iter))
    finally:
        # signal the end of processing; the queue is unbounded, so this never blocks,
        # also if the consumer has left
        queue.put_nowait((_END, None))


def arun[T](coroutine: Coroutine[Any, Any, T]) -> T:
    """
    Run a coroutine and return the result once ready.

    If there is no event loop running, creates a new event loop in the current thread.
    If there is an event loop running, creates a new event loop in a new thread, and
    blocks the current thread, including the running event loop, until the coroutine
    has completed.
    In both cases, the new event loop is closed once the coroutine has completed.

    If the coroutine raises an exception group (an :class:`ExceptionGroup` or a
    :class:`BaseExceptionGroup`) that contains a single atomic exception, this
    exception is raised instead of the group.

    :param coroutine: the coroutine to run
    :return: the result of the coroutine once it has completed
    :raises BaseException: if the coroutine raises a single exception
    :raises BaseExceptionGroup: if the coroutine raises multiple exceptions
    """
    # for logging only; not all coroutine-like objects define __qualname__
    coroutine_name = getattr(coroutine, "__qualname__", repr(coroutine))

    try:
        # Get the current event loop, if it exists
        asyncio.get_running_loop()
    except RuntimeError:
        # There is no running loop. Run the coroutine in the current thread.
        log.debug(
            "arun: creating a new event loop in the current thread to run "
            "coroutine %s()",
            coroutine_name,
        )
        run_in_new_thread = False
    else:
        log.debug(
            "arun: creating a new event loop in a new thread to run coroutine %s()",
            coroutine_name,
        )
        run_in_new_thread = True

    try:
        if run_in_new_thread:
            # Use a ThreadPoolExecutor to run the coroutine in a new thread, which
            # has no running event loop
            with ThreadPoolExecutor(max_workers=1) as executor:
                return executor.submit(_run_event_loop, coroutine).result()
        else:
            return _run_event_loop(coroutine)
    except BaseExceptionGroup as e:
        # One or more coroutines raised exceptions. These exceptions are combined
        # into a (possibly nested) exception group, which we catch here.
        exception_group = e

    # Traverse the nested exception groups to find the atomic sub-exceptions
    atomic_exceptions = list(unpack_exception_group(exception_group))
    if len(atomic_exceptions) == 1:
        # If there is only one atomic exception, raise it directly
        raise atomic_exceptions[0]
    # If there are multiple atomic exceptions, raise the exception group
    raise exception_group


def _run_event_loop[T](coroutine: Coroutine[Any, Any, T]) -> T:
    # Run the coroutine in a new event loop in the current thread.
    # asyncio.run sets the new loop as the event loop of the current thread; when the
    # coroutine has completed, also if it failed or was interrupted, it cancels the
    # remaining tasks, shuts down asynchronous generators and the default executor,
    # closes the loop, and resets the event loop of the thread in a finally clause.
    # This way, no event loop (and its file descriptors) is leaked, even if arun is
    # called repeatedly from a running event loop, e.g., in a Jupyter notebook.
    return asyncio.run(coroutine)


@overload
def unpack_exception_group(
    exception_group: ExceptionGroup[Any],
) -> Iterator[Exception]: ...


@overload
def unpack_exception_group(
    exception_group: BaseExceptionGroup[Any],
) -> Iterator[BaseException]: ...


def unpack_exception_group(
    exception_group: BaseExceptionGroup[Any],
) -> Iterator[BaseException]:
    """
    Unpack an exception group to yield its atomic exceptions.

    Nested exception groups are unpacked recursively.

    :param exception_group: the exception group to unpack, an :class:`ExceptionGroup`
        or a :class:`BaseExceptionGroup`
    :return: a generator of atomic exceptions
    """
    for exception in exception_group.exceptions:
        if isinstance(exception, BaseExceptionGroup):
            yield from unpack_exception_group(exception)
        else:
            yield exception
