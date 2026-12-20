# Copyright (C) 2019-2026 Boston Consulting Group

"""
Private helpers for the runtime introspection of generic types.

They only use the :mod:`typing` standard library. Used by :mod:`pytools.typing` and
the Sphinx extensions in :mod:`pytools.sphinx.util`.
"""

from __future__ import annotations

import collections.abc
import typing
from types import UnionType
from typing import Any, Generic, ParamSpecArgs, ParamSpecKwargs, TypeVar, cast

__all__: list[str] = []

#: The origins of generic aliases that are not generic types: unions, tuples, class
#: variables and callables.
_NON_GENERIC_ORIGINS: tuple[object, ...] = (
    typing.Union,
    UnionType,
    tuple,
    typing.ClassVar,
    collections.abc.Callable,
)


def _class_type_parameters(cls: type[Any]) -> tuple[TypeVar, ...]:
    # get the type parameters of a generic class; empty for any other class
    if cls is Generic or not issubclass(cls, Generic):
        return ()
    return cast("tuple[TypeVar, ...]", cls.__parameters__)  # type: ignore[attr-defined]


def _is_generic_type(tp: object) -> bool:
    # check if the given object is a generic class, i.e., a subclass of Generic or
    # Generic itself, or a generic alias such as list[int], A[T], typing.List or
    # Literal[1], other than a union, tuple, class variable or callable
    if isinstance(tp, type):
        return issubclass(tp, Generic)
    if isinstance(tp, (ParamSpecArgs, ParamSpecKwargs)):
        # P.args and P.kwargs have an origin, P, but are not generic
        return False
    origin = typing.get_origin(tp)
    return origin is not None and origin not in _NON_GENERIC_ORIGINS


def _type_parameters(tp: object) -> tuple[Any, ...]:
    # get the type parameters of a generic class, or the type variables that a generic
    # alias or other subscripted type expression has not yet bound; empty for any
    # other object
    if isinstance(tp, type):
        return _class_type_parameters(tp)
    if typing.get_origin(tp) is None:
        return ()
    return cast("tuple[Any, ...]", getattr(tp, "__parameters__", ()))
