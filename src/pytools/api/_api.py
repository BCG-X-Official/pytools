# Copyright (C) 2019-2026 Boston Consulting Group

"""
Core implementation of :mod:`pytools.api`.
"""

import logging
import warnings
from collections.abc import Callable, Collection, Iterable
from functools import wraps
from typing import Any, cast, overload

import numpy as np
import pandas as pd

from ._decorators import subsdoc

log = logging.getLogger(__name__)

# pattern for substituting "tuple" in the docstring of as_tuple, except where it
# refers to a tuple of alternative types for arg element_type
_PATTERN_TUPLE = r"\btuple\b(?! of alternative types)"

__all__ = [
    "as_collection",
    "as_list",
    "as_set",
    "as_tuple",
    "deprecated",
    "deprecation_warning",
    "is_list_like",
    "validate_element_types",
    "validate_type",
]


#
# Functions
#


def is_list_like(obj: object) -> bool:
    """
    Check if the object is list-like.

    Objects are considered list-like if they implement methods ``__len__`` and
    ``__getitem__``. These include, for example, lists, tuples, NumPy arrays, and
    Pandas series and indices, but not sets.

    As an exception, the following types are not considered list-like:

    - :class:`str`
    - :class:`bytes`
    - :class:`~pandas.DataFrame`: inconsistent behaviour of the sequence interface;
      iterating a data frame yields the values of the column index, while the length
      of a data frame is its number of rows
    - :class:`numpy.ndarray` instances with 0 dimensions

    :param obj: The object to check
    :return: ``True`` if ``obj`` has list-like properties, ``False`` otherwise
    """
    return (
        hasattr(obj, "__len__")
        and hasattr(obj, "__getitem__")
        and not isinstance(obj, (str, bytes))
        and not isinstance(obj, pd.DataFrame)
        # exclude zero-dimensional numpy arrays, effectively scalars
        and not (isinstance(obj, np.ndarray) and obj.ndim == 0)
    )


@overload
def as_tuple[T](
    values: Iterable[T],
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> tuple[T, ...]: ...


@overload
def as_tuple[T](
    values: T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> tuple[T, ...]: ...


def as_tuple[T](
    values: Iterable[T] | T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> tuple[T, ...]:
    """
    Return the given values as a tuple.

    The returned tuple is determined as follows:

    - If arg `values` is a tuple, return arg `values` unchanged.
    - If arg `values` is an iterable other than a tuple, return a tuple of its elements.
    - If arg `values` is not an iterable, return a tuple with the value as its only
      element.

    :param values: one or more elements to return as a tuple
    :param element_type: expected type of the values, or a tuple of alternative types
        of which each value must match at least one
    :param optional: if ``True``, return an empty tuple when ``None`` is passed as
        arg ``values``; otherwise, return a tuple with ``None`` as its only element
        unless this conflicts with arg ``element_type``
    :param arg_name: name of the argument as which the values were passed to a function
        or method; used when composing the :class:`TypeError` message
    :return: the values as a tuple
    :raise TypeError: one or more values did not match the expected type(s)
    """
    return _as_collection(
        values=values,
        collection_type=tuple,
        new_collection_type=tuple,
        element_type=element_type,
        optional=optional,
        arg_name=arg_name,
    )


@overload
def as_list[T](
    values: Iterable[T],
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> list[T]: ...


@overload
def as_list[T](
    values: T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> list[T]: ...


@subsdoc(pattern=_PATTERN_TUPLE, replacement="list", using=as_tuple)
def as_list[T](
    values: Iterable[T] | T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> list[T]:
    """To be substituted."""
    return _as_collection(
        values=values,
        collection_type=list,
        new_collection_type=list,
        element_type=element_type,
        optional=optional,
        arg_name=arg_name,
    )


@overload
def as_set[T](
    values: Iterable[T],
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> set[T]: ...


@overload
def as_set[T](
    values: T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> set[T]: ...


@subsdoc(pattern=_PATTERN_TUPLE, replacement="set", using=as_tuple)
def as_set[T](
    values: Iterable[T] | T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> set[T]:
    """To be substituted."""
    return _as_collection(
        values=values,
        collection_type=set,
        new_collection_type=set,
        element_type=element_type,
        optional=optional,
        arg_name=arg_name,
    )


@overload
def as_collection[T](
    values: Iterable[T],
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> Collection[T]: ...


@overload
def as_collection[T](
    values: T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> Collection[T]: ...


@subsdoc(pattern="iterable other than a collection", replacement="iterable")
@subsdoc(pattern="return (a|an empty) collection", replacement=r"return \1 tuple")
@subsdoc(
    pattern=r"(given values as a collection)",
    replacement=r"\1, i.e., an iterable container",
)
@subsdoc(pattern=_PATTERN_TUPLE, replacement="collection", using=as_tuple)
def as_collection[T](
    values: Iterable[T] | T | None,
    *,
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool = False,
    arg_name: str | None = None,
) -> Collection[T]:
    """To be substituted."""
    return _as_collection(
        values=values,
        collection_type=None,
        new_collection_type=cast("type[tuple[Any, ...]]", tuple),
        element_type=element_type,
        optional=optional,
        arg_name=arg_name,
    )


def _as_collection[T, T_Collection: (list[Any], set[Any], tuple[Any, ...])](
    values: Iterable[T] | T | None,
    *,
    collection_type: type[Collection[Any]] | None,
    new_collection_type: type[T_Collection],
    element_type: type[T] | tuple[type[T], ...] | None = None,
    optional: bool,
    arg_name: str | None,
) -> T_Collection:
    elements: T_Collection

    if optional and values is None:
        return new_collection_type()
    if (
        isinstance(values, Iterable)
        and not isinstance(values, str)
        and not isinstance(values, bytes)
    ):
        if isinstance(values, collection_type or Collection):
            # no change needed, values already is the collection we need
            elements = cast("T_Collection", values)
        elif element_type and isinstance(values, element_type):
            # create a single-element collection
            elements = new_collection_type((values,))
        else:
            elements = new_collection_type(values)
    else:
        # create a single-element collection
        elements = new_collection_type((values,))

    if element_type:
        validate_element_types(
            elements,
            expected_type=element_type,
            name=f"arg {arg_name}" if arg_name else None,
        )

    return elements


def validate_type[T](
    value: T,
    *,
    expected_type: type[T] | tuple[type[T], ...],
    optional: bool = False,
    name: str | None = None,
) -> T:
    """
    Validate that a value implements the expected type.

    :param value: an arbitrary object
    :param expected_type: expected type of the values, or a tuple of alternative types
        of which the value must match at least one
    :param optional: if ``True``, accept ``None`` as a valid value (default: ``False``)
    :param name: optional name of the argument or callable with/to which the value
        was passed; use ``"arg …"`` for arguments, or the name of a callable if
        verifying positional arguments
    :return: the value passed as arg `value`
    :raises TypeError: if the value did not match the expected type(s)
    """
    if expected_type is object:
        return value

    if optional and value is None:
        # We ignore the mypy error here because we know that generic type T
        # includes None when the value is None.
        return None  # type: ignore[return-value]

    if not isinstance(value, expected_type):
        _raise_type_mismatch(
            name=name,
            expected_type=_as_optional_type(expected_type, is_optional=optional),
            mismatched_type=type(value),
            is_single=True,
        )

    return value


def validate_element_types[T_Iterable: Iterable[Any]](
    iterable: T_Iterable,
    *,
    expected_type: type | tuple[type, ...],
    optional: bool = False,
    name: str | None = None,
) -> T_Iterable:
    """
    Validate that all elements in the given iterable implement the expected type.

    :param iterable: an iterable
    :param expected_type: the expected type, or a tuple of alternative types of which
        each element must match at least one
    :param optional: if ``True``, accept ``None`` as valid elements (default: ``False``)
    :param name: optional name of the argument or callable with/to which the elements
        were passed; use ``"arg …"`` for arguments, or the name of a callable if
        verifying positional arguments
    :return: the iterable passed as arg `iterable`
    :raises TypeError: if one or more elements of the iterable did not match the
        expected type, or if the iterable is a string or bytes instance
    """
    if isinstance(iterable, (str, bytes)):
        raise TypeError(
            f"{name} must not be a string or bytes instance"
            if name
            else "expected an iterable other than a string or bytes instance"
        )

    if expected_type is not object:
        expected_type = _as_optional_type(type_=expected_type, is_optional=optional)

        for element in iterable:
            if not isinstance(element, expected_type):
                _raise_type_mismatch(
                    name=name,
                    expected_type=expected_type,
                    mismatched_type=type(element),
                    is_single=False,
                )

    return iterable


def _as_optional_type(
    type_: type | tuple[type, ...], *, is_optional: bool
) -> type | tuple[type, ...]:
    # if is_optional is True, return a tuple comprising the original (types) and None
    if is_optional:
        if isinstance(type_, tuple):
            return (*type_, type(None))
        return (type_, type(None))
    return type_


def _raise_type_mismatch(
    *,
    name: str | None,
    expected_type: type | tuple[type, ...],
    mismatched_type: type,
    is_single: bool,
) -> None:
    message_head = f"{name} requires" if name else "expected"

    if isinstance(expected_type, type):
        expected_type_str = expected_type.__name__
    else:
        expected_type_str = f"one of {{{', '.join(t.__name__ for t in expected_type)}}}"

    instance = "an instance" if is_single else "instances"

    msg = (
        f"{message_head} {instance} of {expected_type_str} "
        f"but got: {mismatched_type.__name__}"
    )
    raise TypeError(msg)


#
# Decorators
#


@overload
def deprecated[T_Callable: Callable[..., Any]](function: T_Callable) -> T_Callable: ...


@overload
def deprecated[T_Callable: Callable[..., Any]](
    *, message: str
) -> Callable[[T_Callable], T_Callable]: ...


def deprecated[T_Callable: Callable[..., Any]](
    function: T_Callable | None = None, *, message: str | None = None
) -> T_Callable | Callable[[T_Callable], T_Callable]:
    """
    Mark a function as deprecated.

    Issues a :class:`FutureWarning` when the decorated function is called.

    Usage:

    .. code-block:: python

        @deprecated(message=\
"function f is deprecated and will be removed in the next minor release")
        def f() -> None:
            # ...

    To deprecate classes, apply this decorator to the ``__init__`` method, not to the
    class itself.

    :param function: the function to be decorated (optional)
    :param message: custom message to include in the warning (optional)
    :return: the decorated function if arg function was provided; else a decorator
        function that will accept a function as its parameter, and will return the
        decorated function
    :raises TypeError: if the object to be decorated is not callable, or if the
        message is passed as a positional argument
    """

    def _validate_function(func: T_Callable) -> None:
        if not callable(func):
            msg = "Deprecated object must be callable"
            raise TypeError(msg)

    def _deprecated_inner(func: T_Callable) -> T_Callable:
        _validate_function(func)

        @wraps(func)
        def new_func(*args: Any, **kwargs: Any) -> object:
            """
            Issue a deprecation warning, then call the wrapped function.
            """
            message_header = (
                f"Call to deprecated {type(func).__name__} {func.__qualname__}"
            )
            if message is None:
                warnings.warn(message_header, FutureWarning, stacklevel=2)
            else:
                warnings.warn(
                    f"{message_header}: {message}", FutureWarning, stacklevel=2
                )
            return func(*args, **kwargs)

        return cast("T_Callable", new_func)

    if function is None:
        return _deprecated_inner
    if isinstance(function, str):
        msg = (
            "Deprecation message not provided as a keyword argument. "
            f'Usage: @{deprecated.__name__}(message="...")'
        )
        raise TypeError(msg)
    _validate_function(function)
    return _deprecated_inner(function)


def deprecation_warning(message: str, stacklevel: int = 1) -> None:
    """
    Issue a deprecation warning, as a :class:`FutureWarning`.

    :param message: the warning message
    :param stacklevel: stack level relative to caller for emitting the context of the
        warning (default: 1)
    :raises ValueError: if arg ``stacklevel`` is less than 1
    """
    if stacklevel < 1:
        msg = f"arg stacklevel={stacklevel} must be a positive integer"
        raise ValueError(msg)
    warnings.warn(message, FutureWarning, stacklevel=stacklevel + 1)
