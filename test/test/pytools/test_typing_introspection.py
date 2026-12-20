# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests of the public functions of :mod:`pytools.typing` on many type expressions.

The expected results are those of the previous implementation of pytools 3.0, which
used a third-party package for the introspection of types, on Python 3.12 to 3.14,
unless stated otherwise.
"""

from __future__ import annotations

import sys
import typing
from collections.abc import (
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
)
from collections.abc import Set as AbstractSet
from types import get_original_bases
from typing import (
    Annotated,
    Any,
    Generic,
    Literal,
    Never,
    Protocol,
    TypeVar,
)

import pytest

import pytools.typing
from pytools.typing._introspection import _is_generic_type, _type_parameters
from pytools.typing._typing import _generic_type, _infer_type_var

#
# Type variables and classes
#

T = TypeVar("T")
T_co = TypeVar("T_co", covariant=True)
T_contra = TypeVar("T_contra", contravariant=True)
T_bound = TypeVar("T_bound", bound=int)
T_constr = TypeVar("T_constr", int, str)
T_lazy = TypeVar("T_lazy", bound="Later")

# type variable used in runtime type expressions outside of generic definitions
_T: Any = T

# typing.Generic, indexed with type variables at runtime
_Generic: Any = Generic


class Plain:
    """
    Non-generic class.
    """


class P1[X]:
    """
    Generic class with one type parameter.
    """


class P2[X, Y]:
    """
    Generic class with two type parameters.
    """


class PBound[X: int]:
    """
    Generic class with a bounded type parameter.
    """


class PConstr[X: (int, str)]:
    """
    Generic class with a constrained type parameter.
    """


class PLazy[X: Later]:
    """
    Generic class with a bound that is defined after the class.
    """


class PCo[X]:
    """
    Generic class with an inferred covariant type parameter.
    """

    def get(self) -> X:  # pragma: no cover
        """
        Return a value.
        """
        raise NotImplementedError


class Later:
    """
    Class defined after the class that uses it as a bound.
    """


class G1(Generic[T]):  # noqa: UP046
    """
    Classic generic class.
    """


class GCo(Generic[T_co]):  # noqa: UP046
    """
    Classic generic class with a covariant type variable.
    """


class GContra(Generic[T_contra]):  # noqa: UP046
    """
    Classic generic class with a contravariant type variable.
    """


class GBound(Generic[T_bound]):  # noqa: UP046
    """
    Classic generic class with a bounded type variable.
    """


class GConstr(Generic[T_constr]):  # noqa: UP046
    """
    Classic generic class with a constrained type variable.
    """


class GLazy(Generic[T_lazy]):  # noqa: UP046
    """
    Classic generic class with a forward reference as the bound.
    """


# GLazy, indexed with a forward reference at runtime
_GLazy: Any = GLazy


class Part[Y](P2[int, Y]):
    """
    Partially specialised subclass.
    """


class Full(Part[str]):
    """
    Fully specialised subclass.
    """


class NoOwn(Full):
    """
    Subclass without generic bases of its own.
    """


class NoOwnPlain(Full, Plain):
    """
    Subclass without generic bases of its own, with a non-generic second base.
    """


class PlainNoOwn(Plain, Full):
    """
    Subclass without generic bases of its own, with a non-generic first base.
    """


class BareSub(Part):  # type: ignore[type-arg]
    """
    Subclass of a generic class without type arguments.
    """


class ClassicPart(P2[T, str]):
    """
    Subclass of a PEP 695 class with a classic type variable.
    """


class Swapped[X, Y](P2[Y, X]):
    """
    Subclass that swaps the type parameters.
    """


type ListAlias[V] = list[V]


class Nested[X](P1[list[X]]):
    """
    Type argument nested in a builtin alias.
    """


class NestedUnion[X](P1[X | None]):
    """
    Type argument nested in a union.
    """


class NestedTuple[X](P1[tuple[X, int]]):
    """
    Type argument nested in a tuple.
    """


class NestedCallable[X](P1[Callable[[X], int]]):
    """
    Type argument nested in a callable.
    """


class NestedAlias[X](P1[ListAlias[X]]):
    """
    Type argument nested in a type alias.
    """


class NestedAnnotated[X](P1[Annotated[list[X], "x"]]):
    """
    Type argument nested in an annotated type.
    """


class NestedLiteral(P1[Literal[1]]):
    """
    Literal type argument.
    """


class NestedGeneric[X](P1[P2[X, int]]):
    """
    Type argument nested in a user-defined generic class.
    """


class NestedBareGeneric(P1[P2]):  # type: ignore[type-arg]
    """
    Bare generic class as a type argument.
    """


class MyList(list[int]):
    """
    Subclass of a builtin container.
    """


class MyListSub(MyList):
    """
    Subclass of a subclass of a builtin container.
    """


class MyMapping(Mapping[str, int]):
    """
    Subclass of an abstract base class.
    """


class Proto[X](Protocol):
    """
    Generic protocol.
    """


class ProtoImpl(Proto[int]):
    """
    Explicit implementation of a generic protocol.
    """


class Multi(Full, P1[int]):
    """
    Subclass with several generic bases.
    """


class WithParamSpec[**P]:
    """
    Generic class with a parameter specification.
    """


class WithTypeVarTuple[*Ts]:
    """
    Generic class with a type variable tuple.
    """


_P: Any = WithParamSpec.__type_params__[0]


class NestedParamSpec[X](P1[Callable[[X], int]], WithParamSpec[[X]]):
    """
    Subclass of a generic class with a parameter specification.
    """


#
# Cases
#

# Annotated is a class on Python 3.12, and a special form from Python 3.13
_FALSE_OR_TYPE_ERROR = False if sys.version_info < (3, 13) else TypeError

_get_generic_bases_cases: dict[str, tuple[object, object]] = {
    "plain": (Plain, ()),
    "p1": (P1, get_original_bases(P1)),
    "p1_int": (P1[int], get_original_bases(P1)),
    "p2": (P2, get_original_bases(P2)),
    "part": (Part, get_original_bases(Part)),
    "part_bytes": (Part[bytes], get_original_bases(Part)),
    "full": (Full, (Part[str],)),
    "no_own": (NoOwn, (Part[str],)),
    "no_own_plain": (NoOwnPlain, (Part[str],)),
    "plain_no_own": (PlainNoOwn, (Part[str],)),
    "bare_sub": (BareSub, get_original_bases(Part)),
    "classic_part": (ClassicPart, (P2[_T, str],)),
    "g1": (G1, (_Generic[_T],)),
    "g1_int": (G1[int], (_Generic[_T],)),
    "nested": (Nested, get_original_bases(Nested)),
    "my_list": (MyList, (list[int],)),
    "my_list_sub": (MyListSub, (list[int],)),
    "my_mapping": (MyMapping, (Mapping[str, int],)),
    "proto": (Proto, get_original_bases(Proto)),
    "proto_impl": (ProtoImpl, (Proto[int],)),
    "multi": (Multi, (Full, P1[int])),
    "int": (int, ()),
    "list": (list, (MutableSequence[Any],)),
    "list_int": (list[int], (MutableSequence[int],)),
    "tuple_int_str": (tuple[int, str], (Sequence[int | str],)),
    "tuple_int_ellipsis": (tuple[int, ...], (Sequence[int],)),
    "tuple_empty": (tuple[()], (Sequence[Any],)),
    "dict_str_int": (dict[str, int], (MutableMapping[str, int],)),
    "set_int": (set[int], (MutableSet[int],)),
    "frozenset_int": (frozenset[int], (AbstractSet[int],)),
    "str": (str, (Sequence[str],)),
    "bytes": (bytes, (Sequence[int],)),
    "range": (range, (Sequence[int],)),
    "iterator_int": (Iterator[int], (Iterable[int],)),
    "mapping_str_int": (Mapping[str, int], (Collection[str],)),
    "typing_list_int": (typing.List[int], (MutableSequence[int],)),  # noqa: UP006
    "typing_mapping": (typing.Mapping, (Collection[Any],)),
    "callable": (Callable[[int], str], ()),
    "union": (int | str, ()),
    "typing_union": (typing.Union[int, str], ()),  # noqa: UP007
    "literal": (Literal[1], ()),
    "annotated": (Annotated[P1[int], "x"], ()),
    "annotated_plain": (Annotated[Full, "x"], ()),
    "type_alias": (ListAlias, ()),
    "type_alias_int": (ListAlias[int], ()),
    "generic": (Generic, ()),
    "param_spec": (WithParamSpec, get_original_bases(WithParamSpec)),
    "nested_param_spec": (NestedParamSpec, get_original_bases(NestedParamSpec)),
}

_get_generic_instance_cases: dict[str, tuple[object, object, object]] = {
    "p1_int": (P1[int], P1, [P1[int]]),
    "p1": (P1, P1, [P1[Any]]),
    "p2_int_str": (P2[int, str], P2, [P2[int, str]]),
    "part_bytes": (Part[bytes], P2, [P2[int, bytes]]),
    "part": (Part, P2, [P2[int, Any]]),
    "full": (Full, P2, [P2[int, str]]),
    "full_part": (Full, Part, [Part[str]]),
    "no_own": (NoOwn, P2, [P2[int, str]]),
    "no_own_part": (NoOwn, Part, [Part[str]]),
    "no_own_plain": (NoOwnPlain, P2, [P2[int, str]]),
    "plain_no_own": (PlainNoOwn, P2, [P2[int, str]]),
    "bare_sub": (BareSub, P2, [P2[int, Any]]),
    "classic_part": (ClassicPart, P2, [P2[Any, str]]),
    "classic_part_int": (ClassicPart[int], P2, [P2[int, str]]),
    "swapped": (Swapped[int, str], P2, [P2[str, int]]),
    "p_bound": (PBound, PBound, [PBound[int]]),
    "p_constr": (PConstr, PConstr, TypeError),
    "p_constr_int": (PConstr[int], PConstr, [PConstr[int]]),
    "p_lazy": (PLazy, PLazy, [PLazy[Later]]),
    "g1": (G1, G1, [G1[Any]]),
    "g_bound": (GBound, GBound, [GBound[int]]),
    "g_constr": (GConstr, GConstr, TypeError),
    "g_lazy": (GLazy, GLazy, [_GLazy[typing.ForwardRef("Later")]]),
    "nested_int": (Nested[int], P1, [P1[list[int]]]),
    "nested": (Nested, P1, [P1[list[Any]]]),
    "nested_union_int": (NestedUnion[int], P1, [P1[int | None]]),
    "nested_tuple_int": (NestedTuple[int], P1, [P1[tuple[int, int]]]),
    "nested_callable_int": (NestedCallable[int], P1, [P1[Callable[[int], int]]]),
    "nested_alias_int": (NestedAlias[int], P1, [P1[ListAlias[int]]]),
    "nested_annotated_int": (NestedAnnotated[int], P1, [P1[Annotated[list[int], "x"]]]),
    "nested_literal": (NestedLiteral, P1, [P1[Literal[1]]]),
    "nested_generic_str": (NestedGeneric[str], P1, [P1[P2[str, int]]]),
    "nested_bare_generic": (NestedBareGeneric, P1, [P1[P2]]),  # type: ignore[type-arg]
    "multi": (Multi, P1, [P1[int]]),
    "multi_p2": (Multi, P2, [P2[int, str]]),
    "my_list": (MyList, Sequence, [Sequence[int]]),
    "my_list_sub": (MyListSub, Iterable, [Iterable[int]]),
    "my_mapping": (MyMapping, Collection, [Collection[str]]),
    "proto_impl": (ProtoImpl, Proto, TypeError),
    "list_int": (list[int], Iterable, [Iterable[int]]),
    "list": (list, Sequence, [Sequence[Any]]),
    "tuple_int_str": (tuple[int, str], Sequence, [Sequence[int | str]]),
    "tuple_int_ellipsis": (tuple[int, ...], Iterable, [Iterable[int]]),
    "dict_str_int": (dict[str, int], Mapping, [Mapping[str, int]]),
    "str": (str, Sequence, [Sequence[str]]),
    "bytes": (bytes, Iterable, [Iterable[int]]),
    "typing_list_int": (typing.List[int], Collection, [Collection[int]]),  # noqa: UP006
    "iterator_int": (Iterator[int], Iterable, [Iterable[int]]),
    "generic_base": (P1[int], P1[int], TypeError),
    "not_subclass": (int, P1, TypeError),
    "type_alias": (ListAlias[int], list, TypeError),
    "annotated": (Annotated[P1[int], "x"], P1, TypeError),
    "literal": (Literal[1], int, TypeError),
    "param_spec": (WithParamSpec, WithParamSpec, TypeError),
    "param_spec_int": (WithParamSpec[[int]], WithParamSpec, [WithParamSpec[[int]]]),
    "type_var_tuple": (WithTypeVarTuple, WithTypeVarTuple, TypeError),
    "type_var_tuple_int": (
        WithTypeVarTuple[int, str],
        WithTypeVarTuple,
        [WithTypeVarTuple[int, str]],
    ),
    "nested_param_spec": (NestedParamSpec[int], WithParamSpec, [WithParamSpec[[int]]]),
}

_issubclass_generic_cases: dict[str, tuple[object, object, object]] = {
    "p1_same": (P1[int], P1[int], True),
    "p1_other": (P1[int], P1[str], False),
    "p1_invariant": (P1[bool], P1[int], False),
    "p1_bare_base": (P1[int], P1, False),
    "p1_bare_sub": (P1, P1[int], False),
    "p1_bare_any": (P1, P1[Any], True),
    "pco_covariant": (PCo[bool], PCo[int], False),
    "pco_covariant_reverse": (PCo[int], PCo[bool], False),
    "gco_covariant": (GCo[bool], GCo[int], True),
    "gco_covariant_reverse": (GCo[int], GCo[bool], False),
    "gcontra": (GContra[int], GContra[bool], True),
    "gcontra_reverse": (GContra[bool], GContra[int], False),
    "full": (Full, P2[int, str], True),
    "full_wrong": (Full, P2[int, int], False),
    "full_part": (Full, Part[str], True),
    "no_own": (NoOwn, P2[int, str], True),
    "no_own_wrong": (NoOwn, P2[int, int], False),
    "no_own_plain": (NoOwnPlain, P2[int, str], True),
    "plain_no_own": (PlainNoOwn, Plain, True),
    "bare_sub": (BareSub, P2[int, Any], True),
    "classic_part_int": (ClassicPart[int], P2[int, str], True),
    "swapped": (Swapped[int, str], P2[str, int], True),
    "p_bound": (PBound, PBound[int], True),
    "p_bound_bool": (PBound[bool], PBound[int], False),
    "p_lazy": (PLazy, PLazy[Later], True),
    "g_bound": (GBound, GBound[int], True),
    "g_constr": (GConstr, GConstr[int], TypeError),
    "g_constr_int": (GConstr[int], GConstr[int], True),
    "nested_int": (Nested[int], P1[list[int]], True),
    "nested_union_int": (NestedUnion[int], P1[int | None], True),
    "nested_tuple_int": (NestedTuple[int], P1[tuple[int, int]], True),
    "nested_callable_int": (NestedCallable[int], P1[Callable[[int], int]], True),
    "nested_alias_int": (NestedAlias[int], P1[ListAlias[int]], True),
    "nested_annotated_int": (NestedAnnotated[int], P1[Annotated[list[int], "x"]], True),
    "nested_literal": (NestedLiteral, P1[Literal[1]], True),
    "nested_generic_str": (NestedGeneric[str], P1[P2[str, int]], True),
    "nested_bare_generic": (NestedBareGeneric, P1[P2], True),  # type: ignore[type-arg]
    "multi": (Multi, P1[int], True),
    "list_int": (list[int], Sequence[int], True),
    "list_bool": (list[bool], Sequence[int], True),
    "list_bool_mutable": (list[bool], MutableSequence[int], False),
    "list_bare": (list, Sequence[int], False),
    "list_int_bare": (list[int], list, True),
    "my_list": (MyList, Sequence[int], True),
    "my_list_sub": (MyListSub, Iterable[int], True),
    "my_mapping": (MyMapping, Mapping[str, int], True),
    "proto_impl": (ProtoImpl, Proto[int], TypeError),
    "str": (str, Sequence[str], True),
    "bytes": (bytes, Sequence[int], True),
    "tuple_ellipsis": (tuple[int, ...], Sequence[int], True),
    "tuple_fixed": (tuple[int, str], Sequence[int | str], TypeError),
    "tuple_tuple": (tuple[int, str], tuple[int, str], TypeError),
    "dict": (dict[str, int], Mapping[str, int], True),
    "typing_list": (typing.List[int], Sequence[int], True),  # noqa: UP006
    "union_sub": (int | str, object, True),
    "union_base": (int, int | str, True),
    "tuple_base": (int, (str, int), True),
    "any_base": (Plain, Any, True),
    "any_sub": (Any, Plain, False),
    "never_sub": (Never, Plain, True),
    "none": (None, type(None), True),
    "literal": (Literal[1], int, TypeError),
    "annotated": (Annotated[int, "x"], int, _FALSE_OR_TYPE_ERROR),
    "type_alias": (ListAlias[int], list[int], TypeError),
    "callable": (Callable[[int], str], Callable[[int], str], TypeError),
    "type_int": (type[bool], type[int], False),
    "generic": (P1[int], Generic, True),
    "param_spec": (WithParamSpec[[int]], WithParamSpec[[int]], True),
    "type_var_tuple": (WithTypeVarTuple[int], WithTypeVarTuple[int], AttributeError),
    "sequence_typevar": (list[int], Sequence[_T], True),
    "tuple_typevar": (tuple[int, int], tuple[_T, int], TypeError),
    "sequence_union": (list[int], Sequence[int | str], TypeError),
    "sequence_literal": (list[Literal[1]], Sequence[Literal[1]], TypeError),
    "sequence_alias": (list[ListAlias[int]], Sequence[ListAlias[int]], TypeError),
    "sequence_annotated": (
        list[int],
        Sequence[Annotated[int, "x"]],
        _FALSE_OR_TYPE_ERROR,
    ),
}

_isinstance_generic_cases: dict[str, tuple[object, object, object]] = {
    "p1_int": (P1[int](), P1[int], True),
    "p1_int_str": (P1[int](), P1[str], False),
    "p1_plain": (P1(), P1[int], False),
    "full": (Full(), P2[int, str], True),
    "no_own": (NoOwn(), P2[int, str], True),
    "g1": (G1[str](), G1[str], True),
    "list": ([1], Sequence[int], False),
    "str": ("a", Sequence[str], True),
    "int": (1, int | str, True),
}

_get_type_arguments_cases: dict[str, tuple[object, object, object]] = {
    "p1_int": (P1[int](), P1, [(int,)]),
    "p1": (P1(), P1, [(Any,)]),
    "part_bytes": (Part[bytes](), P2, [(int, bytes)]),
    "full": (Full(), P2, [(int, str)]),
    "no_own": (NoOwn(), P2, [(int, str)]),
    "g_bound": (GBound(), GBound, [(int,)]),
    "list": ([1], Sequence, [(Any,)]),
    "str": ("a", Sequence, [(str,)]),
    "dict": ({"a": 1}, Mapping, [(Any, Any)]),
}

_get_common_generic_base_cases: dict[str, tuple[list[object], object]] = {
    "p1_same": ([P1[int], P1[int]], P1[int]),
    "p1_different": ([P1[int], P1[str]], TypeError),
    "full_part": ([Full, Part[str]], Part[str]),
    "full_no_own": ([Full, NoOwn], Full),
    "full_multi": ([Full, Multi], Full),
    "list_same": ([list[int], list[int]], list),
    "list_different": ([list[int], list[str]], list),
    "int_bool": ([int, bool], int),
    "unrelated_generic": ([P1[int], G1[int]], KeyError),
    "plain": ([Plain], Plain),
}

_get_common_generic_subclass_cases: dict[str, tuple[list[object], object]] = {
    "p2": ([P2[int, str], Full, NoOwn], NoOwn),
    "part": ([Part[str], NoOwnPlain], NoOwnPlain),
    "unrelated": ([int, str], TypeError),
    "list": ([list[int], Sequence[int]], list[int]),
    "single": ([P1[int]], P1[int]),
    "duplicates": ([P1[int], P1[int]], P1[int]),
    "empty": ([], Any),
}


#
# Expected results
#


def _assert_result(fn: Callable[[], object], expected: object) -> None:
    # assert that a call returns the expected result, or raises the expected exception;
    # results that are lists of an undefined order are compared as sets
    if isinstance(expected, type) and issubclass(expected, Exception):
        with pytest.raises(expected):
            fn()
        return
    result = fn()
    if isinstance(expected, list):
        assert isinstance(result, list)
        assert set(result) == set(expected)
    else:
        assert result == expected


@pytest.mark.parametrize(
    ("tp", "expected"),
    list(_get_generic_bases_cases.values()),
    ids=list(_get_generic_bases_cases),
)
def test_get_generic_bases_cases(tp: type, expected: object) -> None:
    """
    Test get_generic_bases.

    A class without generic bases of its own gets those of the first class in its
    method resolution order that has them, as in the previous implementation.
    """
    _assert_result(
        lambda: pytools.typing.get_generic_bases(generic_instance=tp), expected
    )


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    list(_get_generic_instance_cases.values()),
    ids=list(_get_generic_instance_cases),
)
def test_get_generic_instance_cases(
    subclass: type, base: type, expected: object
) -> None:
    """
    Test get_generic_instance.
    """
    _assert_result(
        lambda: pytools.typing.get_generic_instance(subclass, base), expected
    )


@pytest.mark.parametrize(
    ("subclass", "base", "expected"),
    list(_issubclass_generic_cases.values()),
    ids=list(_issubclass_generic_cases),
)
def test_issubclass_generic_cases(
    subclass: object, base: object, expected: object
) -> None:
    """
    Test issubclass_generic.
    """
    _assert_result(lambda: pytools.typing.issubclass_generic(subclass, base), expected)


@pytest.mark.parametrize(
    ("obj", "base", "expected"),
    list(_isinstance_generic_cases.values()),
    ids=list(_isinstance_generic_cases),
)
def test_isinstance_generic_cases(obj: object, base: type, expected: object) -> None:
    """
    Test isinstance_generic.
    """
    _assert_result(lambda: pytools.typing.isinstance_generic(obj, base), expected)


@pytest.mark.parametrize(
    ("obj", "base", "expected"),
    list(_get_type_arguments_cases.values()),
    ids=list(_get_type_arguments_cases),
)
def test_get_type_arguments_cases(obj: object, base: type, expected: object) -> None:
    """
    Test get_type_arguments.
    """
    _assert_result(lambda: pytools.typing.get_type_arguments(obj, base), expected)


@pytest.mark.parametrize(
    ("classes", "expected"),
    list(_get_common_generic_base_cases.values()),
    ids=list(_get_common_generic_base_cases),
)
def test_get_common_generic_base_cases(classes: list[type], expected: object) -> None:
    """
    Test get_common_generic_base.
    """
    _assert_result(lambda: pytools.typing.get_common_generic_base(classes), expected)


@pytest.mark.parametrize(
    ("classes", "expected"),
    list(_get_common_generic_subclass_cases.values()),
    ids=list(_get_common_generic_subclass_cases),
)
def test_get_common_generic_subclass_cases(
    classes: list[type], expected: object
) -> None:
    """
    Test get_common_generic_subclass.
    """
    _assert_result(
        lambda: pytools.typing.get_common_generic_subclass(classes), expected
    )


def test_get_common_generic_subclass_iterables() -> None:
    """
    Test get_common_generic_subclass with iterables that are not lists.
    """
    # an empty generator yields the neutral element
    no_classes: tuple[type, ...] = ()
    assert pytools.typing.get_common_generic_subclass(cls for cls in no_classes) is Any
    # a generator is consumed only once
    assert (
        pytools.typing.get_common_generic_subclass(
            cls for cls in (Sequence[int], list[int])
        )
        == list[int]
    )


#
# Private helpers for the introspection of types
#

# type expressions, with the expected results of _is_generic_type and _type_parameters
_TYPE_EXPRESSIONS: dict[str, tuple[object, bool, tuple[object, ...]]] = {
    "plain": (Plain, False, ()),
    "p1": (P1, True, P1.__type_params__),
    "p1_int": (P1[int], True, ()),
    "p2": (P2, True, P2.__type_params__),
    "part": (Part, True, Part.__type_params__),
    "part_bytes": (Part[bytes], True, ()),
    "full": (Full, True, ()),
    "no_own": (NoOwn, True, ()),
    "no_own_plain": (NoOwnPlain, True, ()),
    "plain_no_own": (PlainNoOwn, True, ()),
    "bare_sub": (BareSub, True, ()),
    "classic_part": (ClassicPart, True, (_T,)),
    "g1": (G1, True, (_T,)),
    "g1_int": (G1[int], True, ()),
    "nested": (Nested, True, Nested.__type_params__),
    "my_list": (MyList, False, ()),
    "my_list_sub": (MyListSub, False, ()),
    "my_mapping": (MyMapping, False, ()),
    "proto": (Proto, True, Proto.__type_params__),
    "proto_impl": (ProtoImpl, True, ()),
    "multi": (Multi, True, ()),
    "int": (int, False, ()),
    "list": (list, False, ()),
    "list_int": (list[int], True, ()),
    "tuple_int_str": (tuple[int, str], False, ()),
    "tuple_int_ellipsis": (tuple[int, ...], False, ()),
    "tuple_empty": (tuple[()], False, ()),
    "dict_str_int": (dict[str, int], True, ()),
    "set_int": (set[int], True, ()),
    "frozenset_int": (frozenset[int], True, ()),
    "str": (str, False, ()),
    "bytes": (bytes, False, ()),
    "range": (range, False, ()),
    "iterator_int": (Iterator[int], True, ()),
    "mapping_str_int": (Mapping[str, int], True, ()),
    "typing_list_int": (typing.List[int], True, ()),  # noqa: UP006
    "typing_mapping": (typing.Mapping, True, ()),
    "callable": (Callable[[int], str], False, ()),
    "union": (int | str, False, ()),
    "typing_union": (typing.Union[int, str], False, ()),  # noqa: UP007
    "literal": (Literal[1], True, ()),
    "annotated": (Annotated[P1[int], "x"], True, ()),
    "annotated_plain": (Annotated[Full, "x"], True, ()),
    "type_alias": (ListAlias, False, ()),
    "type_alias_int": (ListAlias[int], True, ()),
    "generic": (Generic, True, ()),
    "param_spec": (WithParamSpec, True, WithParamSpec.__type_params__),
    "nested_param_spec": (NestedParamSpec, True, NestedParamSpec.__type_params__),
    "p1_t": (P1[_T], True, (_T,)),
    "p2_t_int": (P2[_T, int], True, (_T,)),
    "list_t": (list[_T], True, (_T,)),
    "tuple_t": (tuple[_T, int], False, (_T,)),
    "union_t": (_T | None, False, (_T,)),
    "typing_union_t": (typing.Union[_T, None], False, (_T,)),  # noqa: UP007
    "callable_t": (Callable[[_T], int], False, (_T,)),
    "typing_callable_t": (typing.Callable[[_T], int], False, (_T,)),
    "annotated_t": (Annotated[list[_T], "x"], True, (_T,)),
    "annotated_tuple_t": (Annotated[tuple[_T, int], "x"], True, (_T,)),
    "annotated_bare_tuple": (Annotated[tuple, "x"], True, ()),
    "annotated_bare_callable": (Annotated[Callable, "x"], True, ()),
    "type_alias_t": (ListAlias[_T], True, (_T,)),
    "generic_t": (Generic[_T], True, (_T,)),  # type: ignore[index]
    "class_var": (typing.ClassVar[int], False, ()),
    "final": (typing.Final[int], True, ()),
    "typing_list": (typing.List, True, ()),  # noqa: UP006
    "typing_tuple": (typing.Tuple, False, ()),  # noqa: UP006
    "typing_callable": (typing.Callable, False, ()),
    "protocol": (Protocol, True, ()),
    "any": (Any, False, ()),
    "none": (None, False, ()),
    "ellipsis": (..., False, ()),
    "str_obj": ("x", False, ()),
}


@pytest.mark.parametrize(
    ("tp", "is_generic", "parameters"),
    list(_TYPE_EXPRESSIONS.values()),
    ids=list(_TYPE_EXPRESSIONS),
)
def test_is_generic_type_and_type_parameters(
    tp: object,
    is_generic: bool,  # noqa: FBT001
    parameters: tuple[object, ...],
) -> None:
    """
    Test the helpers that check for generic types and get their type parameters.

    They agree with the functions of the previous implementation, except for these
    deliberate differences:

    - ``Annotated[tuple, "x"]`` and ``Annotated[Callable, "x"]`` are generic types,
      like all other annotated types; the previous implementation excluded them,
      because it compared the annotated object with the origins of the special forms
      that are not generic
    - the type variables of a union are found on every Python version; the previous
      implementation found none from Python 3.14, where ``typing.Union[...]`` creates
      a :class:`types.UnionType`
    """
    assert _is_generic_type(tp) is is_generic
    assert _type_parameters(tp) == parameters


# type variables and other objects, with the type inferred for them, or the error
_INFERRED_TYPES: dict[str, tuple[object, object]] = {
    "t": (T, Any),
    "t_co": (T_co, Any),
    "t_contra": (T_contra, Any),
    "t_bound": (T_bound, int),
    "t_constr": (T_constr, TypeError),
    "t_lazy": (T_lazy, typing.ForwardRef("Later")),
    "pep695_param": (P1.__type_params__[0], Any),
    "pep695_bound_param": (PBound.__type_params__[0], int),
    "pep695_constr_param": (PConstr.__type_params__[0], TypeError),
    # the bound of a type parameter list is evaluated lazily, when it is first needed
    "pep695_lazy_param": (PLazy.__type_params__[0], Later),
    "param_spec_param": (_P, TypeError),
    "param_spec_args": (_P.args, TypeError),
    "type_var_tuple_param": (WithTypeVarTuple.__type_params__[0], TypeError),
    "type_var_class": (TypeVar, TypeError),
    "int": (int, TypeError),
}


@pytest.mark.parametrize(
    ("tp", "expected"), list(_INFERRED_TYPES.values()), ids=list(_INFERRED_TYPES)
)
def test_infer_type_var(tp: TypeVar, expected: object) -> None:
    """
    Test the type inferred for an unbound type variable from its bound or constraints.
    """
    _assert_result(lambda: _infer_type_var(tp), expected)


@pytest.mark.parametrize(
    ("obj", "expected"),
    [
        (P1[int](), P1[int]),
        (P1(), P1),
        (Full(), Full),
        ([1], list),
        (1, int),
        (None, type(None)),
    ],
)
def test_generic_type(obj: object, expected: object) -> None:
    """
    Test that the generic type of an object is the generic alias it was created from.
    """
    assert _generic_type(obj) == expected
