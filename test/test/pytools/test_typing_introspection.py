# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests of the public functions of :mod:`pytools.typing` on many type expressions.

Compares the results with those of the previous implementation, which used
:mod:`typing_inspect` (a copy of which is in :mod:`._typing_reference`).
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
    MutableSequence,
    Sequence,
)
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
import typing_inspect as ti

import pytools.typing
from . import _typing_reference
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

_get_generic_bases_cases: dict[str, object] = {
    "plain": Plain,
    "p1": P1,
    "p1_int": P1[int],
    "p2": P2,
    "part": Part,
    "part_bytes": Part[bytes],
    "full": Full,
    "no_own": NoOwn,
    "no_own_plain": NoOwnPlain,
    "plain_no_own": PlainNoOwn,
    "bare_sub": BareSub,
    "classic_part": ClassicPart,
    "g1": G1,
    "g1_int": G1[int],
    "nested": Nested,
    "my_list": MyList,
    "my_list_sub": MyListSub,
    "my_mapping": MyMapping,
    "proto": Proto,
    "proto_impl": ProtoImpl,
    "multi": Multi,
    "int": int,
    "list": list,
    "list_int": list[int],
    "tuple_int_str": tuple[int, str],
    "tuple_int_ellipsis": tuple[int, ...],
    "tuple_empty": tuple[()],
    "dict_str_int": dict[str, int],
    "set_int": set[int],
    "frozenset_int": frozenset[int],
    "str": str,
    "bytes": bytes,
    "range": range,
    "iterator_int": Iterator[int],
    "mapping_str_int": Mapping[str, int],
    "typing_list_int": typing.List[int],  # noqa: UP006
    "typing_mapping": typing.Mapping,
    "callable": Callable[[int], str],
    "union": int | str,
    "typing_union": typing.Union[int, str],  # noqa: UP007
    "literal": Literal[1],
    "annotated": Annotated[P1[int], "x"],
    "annotated_plain": Annotated[Full, "x"],
    "type_alias": ListAlias,
    "type_alias_int": ListAlias[int],
    "generic": Generic,
    "param_spec": WithParamSpec,
    "nested_param_spec": NestedParamSpec,
}

_get_generic_instance_cases: dict[str, tuple[object, object]] = {
    "p1_int": (P1[int], P1),
    "p1": (P1, P1),
    "p2_int_str": (P2[int, str], P2),
    "part_bytes": (Part[bytes], P2),
    "part": (Part, P2),
    "full": (Full, P2),
    "full_part": (Full, Part),
    "no_own": (NoOwn, P2),
    "no_own_part": (NoOwn, Part),
    "no_own_plain": (NoOwnPlain, P2),
    "plain_no_own": (PlainNoOwn, P2),
    "bare_sub": (BareSub, P2),
    "classic_part": (ClassicPart, P2),
    "classic_part_int": (ClassicPart[int], P2),
    "swapped": (Swapped[int, str], P2),
    "p_bound": (PBound, PBound),
    "p_constr": (PConstr, PConstr),
    "p_constr_int": (PConstr[int], PConstr),
    "p_lazy": (PLazy, PLazy),
    "g1": (G1, G1),
    "g_bound": (GBound, GBound),
    "g_constr": (GConstr, GConstr),
    "g_lazy": (GLazy, GLazy),
    "nested_int": (Nested[int], P1),
    "nested": (Nested, P1),
    "nested_union_int": (NestedUnion[int], P1),
    "nested_tuple_int": (NestedTuple[int], P1),
    "nested_callable_int": (NestedCallable[int], P1),
    "nested_alias_int": (NestedAlias[int], P1),
    "nested_annotated_int": (NestedAnnotated[int], P1),
    "nested_literal": (NestedLiteral, P1),
    "nested_generic_str": (NestedGeneric[str], P1),
    "nested_bare_generic": (NestedBareGeneric, P1),
    "multi": (Multi, P1),
    "multi_p2": (Multi, P2),
    "my_list": (MyList, Sequence),
    "my_list_sub": (MyListSub, Iterable),
    "my_mapping": (MyMapping, Collection),
    "proto_impl": (ProtoImpl, Proto),
    "list_int": (list[int], Iterable),
    "list": (list, Sequence),
    "tuple_int_str": (tuple[int, str], Sequence),
    "tuple_int_ellipsis": (tuple[int, ...], Iterable),
    "dict_str_int": (dict[str, int], Mapping),
    "str": (str, Sequence),
    "bytes": (bytes, Iterable),
    "typing_list_int": (typing.List[int], Collection),  # noqa: UP006
    "iterator_int": (Iterator[int], Iterable),
    "generic_base": (P1[int], P1[int]),
    "not_subclass": (int, P1),
    "type_alias": (ListAlias[int], list),
    "annotated": (Annotated[P1[int], "x"], P1),
    "literal": (Literal[1], int),
    "param_spec": (WithParamSpec, WithParamSpec),
    "param_spec_int": (WithParamSpec[[int]], WithParamSpec),
    "type_var_tuple": (WithTypeVarTuple, WithTypeVarTuple),
    "type_var_tuple_int": (WithTypeVarTuple[int, str], WithTypeVarTuple),
    "nested_param_spec": (NestedParamSpec[int], WithParamSpec),
}

_issubclass_generic_cases: dict[str, tuple[object, object]] = {
    "p1_same": (P1[int], P1[int]),
    "p1_other": (P1[int], P1[str]),
    "p1_invariant": (P1[bool], P1[int]),
    "p1_bare_base": (P1[int], P1),
    "p1_bare_sub": (P1, P1[int]),
    "p1_bare_any": (P1, P1[Any]),
    "pco_covariant": (PCo[bool], PCo[int]),
    "pco_covariant_reverse": (PCo[int], PCo[bool]),
    "gco_covariant": (GCo[bool], GCo[int]),
    "gco_covariant_reverse": (GCo[int], GCo[bool]),
    "gcontra": (GContra[int], GContra[bool]),
    "gcontra_reverse": (GContra[bool], GContra[int]),
    "full": (Full, P2[int, str]),
    "full_wrong": (Full, P2[int, int]),
    "full_part": (Full, Part[str]),
    "no_own": (NoOwn, P2[int, str]),
    "no_own_wrong": (NoOwn, P2[int, int]),
    "no_own_plain": (NoOwnPlain, P2[int, str]),
    "plain_no_own": (PlainNoOwn, Plain),
    "bare_sub": (BareSub, P2[int, Any]),
    "classic_part_int": (ClassicPart[int], P2[int, str]),
    "swapped": (Swapped[int, str], P2[str, int]),
    "p_bound": (PBound, PBound[int]),
    "p_bound_bool": (PBound[bool], PBound[int]),
    "p_lazy": (PLazy, PLazy[Later]),
    "g_bound": (GBound, GBound[int]),
    "g_constr": (GConstr, GConstr[int]),
    "g_constr_int": (GConstr[int], GConstr[int]),
    "nested_int": (Nested[int], P1[list[int]]),
    "nested_union_int": (NestedUnion[int], P1[int | None]),
    "nested_tuple_int": (NestedTuple[int], P1[tuple[int, int]]),
    "nested_callable_int": (NestedCallable[int], P1[Callable[[int], int]]),
    "nested_alias_int": (NestedAlias[int], P1[ListAlias[int]]),
    "nested_annotated_int": (NestedAnnotated[int], P1[Annotated[list[int], "x"]]),
    "nested_literal": (NestedLiteral, P1[Literal[1]]),
    "nested_generic_str": (NestedGeneric[str], P1[P2[str, int]]),
    "nested_bare_generic": (NestedBareGeneric, P1[P2]),  # type: ignore[type-arg]
    "multi": (Multi, P1[int]),
    "list_int": (list[int], Sequence[int]),
    "list_bool": (list[bool], Sequence[int]),
    "list_bool_mutable": (list[bool], MutableSequence[int]),
    "list_bare": (list, Sequence[int]),
    "list_int_bare": (list[int], list),
    "my_list": (MyList, Sequence[int]),
    "my_list_sub": (MyListSub, Iterable[int]),
    "my_mapping": (MyMapping, Mapping[str, int]),
    "proto_impl": (ProtoImpl, Proto[int]),
    "str": (str, Sequence[str]),
    "bytes": (bytes, Sequence[int]),
    "tuple_ellipsis": (tuple[int, ...], Sequence[int]),
    "tuple_fixed": (tuple[int, str], Sequence[int | str]),
    "tuple_tuple": (tuple[int, str], tuple[int, str]),
    "dict": (dict[str, int], Mapping[str, int]),
    "typing_list": (typing.List[int], Sequence[int]),  # noqa: UP006
    "union_sub": (int | str, object),
    "union_base": (int, int | str),
    "tuple_base": (int, (str, int)),
    "any_base": (Plain, Any),
    "any_sub": (Any, Plain),
    "never_sub": (Never, Plain),
    "none": (None, type(None)),
    "literal": (Literal[1], int),
    "annotated": (Annotated[int, "x"], int),
    "type_alias": (ListAlias[int], list[int]),
    "callable": (Callable[[int], str], Callable[[int], str]),
    "type_int": (type[bool], type[int]),
    "generic": (P1[int], Generic),
    "param_spec": (WithParamSpec[[int]], WithParamSpec[[int]]),
    "type_var_tuple": (WithTypeVarTuple[int], WithTypeVarTuple[int]),
    "sequence_typevar": (list[int], Sequence[_T]),
    "tuple_typevar": (tuple[int, int], tuple[_T, int]),
    "sequence_union": (list[int], Sequence[int | str]),
    "sequence_literal": (list[Literal[1]], Sequence[Literal[1]]),
    "sequence_alias": (list[ListAlias[int]], Sequence[ListAlias[int]]),
    "sequence_annotated": (list[int], Sequence[Annotated[int, "x"]]),
}

_isinstance_generic_cases: dict[str, tuple[object, object]] = {
    "p1_int": (P1[int](), P1[int]),
    "p1_int_str": (P1[int](), P1[str]),
    "p1_plain": (P1(), P1[int]),
    "full": (Full(), P2[int, str]),
    "no_own": (NoOwn(), P2[int, str]),
    "g1": (G1[str](), G1[str]),
    "list": ([1], Sequence[int]),
    "str": ("a", Sequence[str]),
    "int": (1, int | str),
}

_get_type_arguments_cases: dict[str, tuple[object, object]] = {
    "p1_int": (P1[int](), P1),
    "p1": (P1(), P1),
    "part_bytes": (Part[bytes](), P2),
    "full": (Full(), P2),
    "no_own": (NoOwn(), P2),
    "g_bound": (GBound(), GBound),
    "list": ([1], Sequence),
    "str": ("a", Sequence),
    "dict": ({"a": 1}, Mapping),
}

_get_common_generic_base_cases: dict[str, list[object]] = {
    "p1_same": [P1[int], P1[int]],
    "p1_different": [P1[int], P1[str]],
    "full_part": [Full, Part[str]],
    "full_no_own": [Full, NoOwn],
    "no_own_plain": [NoOwnPlain, PlainNoOwn],
    "full_multi": [Full, Multi],
    "list_same": [list[int], list[int]],
    "list_different": [list[int], list[str]],
    "int_bool": [int, bool],
    "unrelated_generic": [P1[int], G1[int]],
    "plain": [Plain],
}

_get_common_generic_subclass_cases: dict[str, list[object]] = {
    "p2": [P2[int, str], Full, NoOwn],
    "part": [Part[str], NoOwnPlain],
    "unrelated": [int, str],
    "list": [list[int], Sequence[int]],
    "empty": [],
}


#
# Comparison with the previous implementation
#


def _outcome(fn: Callable[[], object]) -> object:
    # get the result of a call, or the type of the exception it raised; results that
    # are lists of an undefined order are converted to sets
    try:
        result = fn()
    except Exception as e:  # noqa: BLE001
        return ("error", type(e).__name__)
    if isinstance(result, list):
        return ("ok", frozenset(result))
    return ("ok", result)


def _assert_parity(name: str, *args: Any, **kwargs: Any) -> None:
    # assert that a function of pytools.typing and its previous implementation agree
    new = _outcome(lambda: getattr(pytools.typing, name)(*args, **kwargs))
    previous = _outcome(lambda: getattr(_typing_reference, name)(*args, **kwargs))
    assert new == previous


@pytest.mark.parametrize(
    "tp", list(_get_generic_bases_cases.values()), ids=list(_get_generic_bases_cases)
)
def test_get_generic_bases_parity(tp: type) -> None:
    """
    Test get_generic_bases against the previous implementation.
    """
    _assert_parity("get_generic_bases", generic_instance=tp)


@pytest.mark.parametrize(
    ("subclass", "base"),
    list(_get_generic_instance_cases.values()),
    ids=list(_get_generic_instance_cases),
)
def test_get_generic_instance_parity(subclass: type, base: type) -> None:
    """
    Test get_generic_instance against the previous implementation.
    """
    _assert_parity("get_generic_instance", subclass, base)


@pytest.mark.parametrize(
    ("subclass", "base"),
    list(_issubclass_generic_cases.values()),
    ids=list(_issubclass_generic_cases),
)
def test_issubclass_generic_parity(subclass: object, base: object) -> None:
    """
    Test issubclass_generic against the previous implementation.
    """
    _assert_parity("issubclass_generic", subclass, base)


@pytest.mark.parametrize(
    ("obj", "base"),
    list(_isinstance_generic_cases.values()),
    ids=list(_isinstance_generic_cases),
)
def test_isinstance_generic_parity(obj: object, base: type) -> None:
    """
    Test isinstance_generic against the previous implementation.
    """
    _assert_parity("isinstance_generic", obj, base)


@pytest.mark.parametrize(
    ("obj", "base"),
    list(_get_type_arguments_cases.values()),
    ids=list(_get_type_arguments_cases),
)
def test_get_type_arguments_parity(obj: object, base: type) -> None:
    """
    Test get_type_arguments against the previous implementation.
    """
    _assert_parity("get_type_arguments", obj, base)


@pytest.mark.parametrize(
    "classes",
    list(_get_common_generic_base_cases.values()),
    ids=list(_get_common_generic_base_cases),
)
def test_get_common_generic_base_parity(classes: list[type]) -> None:
    """
    Test get_common_generic_base against the previous implementation.
    """
    _assert_parity("get_common_generic_base", classes)


@pytest.mark.parametrize(
    "classes",
    list(_get_common_generic_subclass_cases.values()),
    ids=list(_get_common_generic_subclass_cases),
)
def test_get_common_generic_subclass_parity(classes: list[type]) -> None:
    """
    Test get_common_generic_subclass against the previous implementation.
    """
    _assert_parity("get_common_generic_subclass", classes)


#
# Comparison of the private helpers with the typing_inspect functions they replace
#

_TYPE_EXPRESSIONS: dict[str, object] = {
    **_get_generic_bases_cases,
    **{f"tv_{name}": tv for name, tv in globals().items() if name.startswith("T")},
    "pep695_param": P1.__type_params__[0],
    "pep695_bound_param": PBound.__type_params__[0],
    "pep695_constr_param": PConstr.__type_params__[0],
    "pep695_lazy_param": PLazy.__type_params__[0],
    "param_spec_param": WithParamSpec.__type_params__[0],
    "param_spec_args": _P.args,
    "type_var_tuple_param": WithTypeVarTuple.__type_params__[0],
    "p1_t": P1[_T],
    "p2_t_int": P2[_T, int],
    "list_t": list[_T],
    "tuple_t": tuple[_T, int],
    "union_t": _T | None,
    "typing_union_t": typing.Union[_T, None],  # noqa: UP007
    "callable_t": Callable[[_T], int],
    "typing_callable_t": typing.Callable[[_T], int],
    "annotated_t": Annotated[list[_T], "x"],
    "annotated_tuple_t": Annotated[tuple[_T, int], "x"],
    "annotated_bare_tuple": Annotated[tuple, "x"],
    "annotated_bare_callable": Annotated[Callable, "x"],
    "type_alias_t": ListAlias[_T],
    "generic_t": Generic[_T],  # type: ignore[index]
    "class_var": typing.ClassVar[int],
    "final": typing.Final[int],
    "typing_list": typing.List,  # noqa: UP006
    "typing_tuple": typing.Tuple,  # noqa: UP006
    "typing_callable": typing.Callable,
    "protocol": Protocol,
    "any": Any,
    "none": None,
    "ellipsis": ...,
    "str_obj": "x",
}


# annotations of a bare tuple or Callable class: typing_inspect does not count them as
# generic types, because it compares the annotated object with the origins of the
# excluded special forms; _is_generic_type treats all annotated types alike
_NOT_GENERIC_TYPING_INSPECT = [
    _TYPE_EXPRESSIONS["annotated_bare_tuple"],
    _TYPE_EXPRESSIONS["annotated_bare_callable"],
]

# unions with type variables: from Python 3.14, typing.Union[...] creates a
# types.UnionType, which typing_inspect.get_parameters does not recognise; the type
# variables of a union are found on every Python version
_UNIONS = [_TYPE_EXPRESSIONS["union_t"], _TYPE_EXPRESSIONS["typing_union_t"]]


@pytest.mark.parametrize(
    "tp", list(_TYPE_EXPRESSIONS.values()), ids=list(_TYPE_EXPRESSIONS)
)
def test_helpers_typing_inspect(tp: object) -> None:
    """
    Test the private helpers against the typing_inspect functions they replace.
    """
    if tp in _NOT_GENERIC_TYPING_INSPECT:
        # deliberate difference, see _NOT_GENERIC_TYPING_INSPECT
        assert _is_generic_type(tp)
        assert not ti.is_generic_type(tp)
    else:
        assert _is_generic_type(tp) == ti.is_generic_type(tp)
    if sys.version_info >= (3, 14) and tp in _UNIONS:
        # deliberate difference, see _UNIONS
        assert _type_parameters(tp) == (T,)
        assert ti.get_parameters(tp) == ()
    else:
        assert _type_parameters(tp) == ti.get_parameters(tp)
    assert _generic_type(tp) == ti.get_generic_type(tp)
    assert _outcome(lambda: _infer_type_var(tp)) == _outcome(  # type: ignore[arg-type]
        lambda: _typing_reference._infer_type_var(tp)  # type: ignore[arg-type]  # noqa: SLF001
    )
