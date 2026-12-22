# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the Sphinx extensions that resolve and document type information.
"""

import collections.abc
import inspect
import logging
import re
import sys
import typing
from collections.abc import Iterable
from types import FunctionType, MethodType, ModuleType
from typing import Any, ForwardRef, Protocol, TypeVar, cast

import matplotlib.text
import numpy.typing as npt
import pytest

from .all_fixtures.valid import Pair
from pytools.api import is_type_alias_type
from pytools.repr import JsonLike
from pytools.sphinx import AutodocBeforeProcessSignature
from pytools.sphinx.util import (
    AddInheritance,
    CollapseModulePathsInDocstring,
    DocumentTypeAliases,
    IncludeUndocumented3rdPartyMembers,
    RenamePrivateArguments,
    Replace3rdPartyDoc,
    ResolveTypeVariables,
    TrackCurrentClass,
)
from pytools.sphinx.util._util import (
    _copy_generic_type_with_arguments,
    _defining_class,
    _format_alias_definition,
    _format_type_parameters,
    _generic_class_origin,
    _get_generic_bases,
    _is_filtered_inherited_member,
    _resolve_qualified_name,
    _substitute_generic_type_arguments,
)
from pytools.typing._introspection import _class_type_parameters
from pytools.viz import Drawer
from pytools.viz.distribution import ECDFDrawer
from pytools.viz.distribution.base import ECDFStyle

log = logging.getLogger(__name__)


class A[T, U]:
    """
    Generic base class with methods that use type variables in annotations.

    The methods use the type variables of the class, and of ``self`` and ``cls``, in
    parameter and return positions. They are the subject of the type variable
    resolution.
    """

    # explicit type variable annotations are the subject of this test, so PYI019 is
    # ignored
    def f[S](self: S, x: type[T]) -> U:  # type: ignore[empty-body]  # noqa: PYI019
        """
        Use class type variables in a parameter and in the return type.
        """

    # the self type variable is the subject of the test; PYI019 recommends Self
    def g[S](self: S) -> S | None:  # noqa: PYI019
        """
        Return an optional instance of the (type-variable typed) class of ``self``.
        """

    @classmethod
    # the cls type variable is the subject of the test; PYI019 recommends Self
    def h[S](cls: type[S]) -> S:  # noqa: PYI019
        """
        Create an instance of the (type-variable typed) class of ``cls``.
        """
        return cls()


class B[U, V](A[U, int]):
    """
    Subclass of :class:`A` that fixes one of its type parameters.

    It binds the second parameter of :class:`A` to ``int`` and passes on the first.
    """


class C[T](B[str, T]):
    """
    Subclass of :class:`B` that fixes the other type parameter.

    It binds the first parameter of :class:`B` to ``str``, so that all parameters of
    :class:`A` are resolved, one of them through :class:`B`.
    """


# noinspection PyUnresolvedReferences
def test_resolve_generic_class_parameters() -> None:
    """
    Test that type variables in inherited methods resolve against the current class.

    Sphinx documents inherited methods under the subclass, so the extensions must show
    concrete types instead of the type variables of the base class. The hierarchy ``A ->
    B -> C`` binds the type parameters step by step. The annotations are modified in
    place, and the inherited methods are the same objects as in the base class (``B.f is
    A.f``), so the test processes each class in turn and checks the annotations at each
    step. Self-typed methods are covered, as is a real class of the library,
    :class:`.ECDFDrawer`.
    """
    sphinx = type("Sphinx", (object,), {})()

    track_current_class = TrackCurrentClass()
    resolve_type_variables = ResolveTypeVariables()

    def _set_current_class(cls: type[Any]) -> None:
        track_current_class.process(
            app=sphinx,
            what="class",
            name=cls.__name__,
            obj=cls,
            options={},
            signature="",
            return_annotation="",
        )

    _set_current_class(ECDFDrawer)

    resolve_type_variables.process(app=sphinx, obj=Drawer, bound_method=False)

    resolve_type_variables.process(app=sphinx, obj=ECDFDrawer, bound_method=False)

    resolve_type_variables.process(
        app=sphinx, obj=ECDFDrawer.get_named_styles, bound_method=True
    )

    assert ECDFDrawer.get_style_classes.__annotations__ == {
        "return": Iterable[type[ECDFStyle]]
    }

    _set_current_class(A)

    resolve_type_variables.process(app=sphinx, obj=A, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=A.f, bound_method=False)

    type_a = type[A]  # type: ignore[type-arg]
    type_b = type[B]  # type: ignore[type-arg]
    type_t = type[A.__type_params__[0]]  # type: ignore[name-defined]
    type_u = type[B.__type_params__[0]]  # type: ignore[name-defined]
    type_str = type[str]

    assert A.f.__annotations__ == {
        "self": A,
        "x": type_t,
        "return": A.__type_params__[1],
    }
    resolve_type_variables.process(app=sphinx, obj=A.g, bound_method=False)
    # typing.Optional is used deliberately: the annotation is the expected result
    assert A.g.__annotations__ == {"self": A, "return": typing.Optional[A]}  # noqa: UP045

    resolve_type_variables.process(app=sphinx, obj=A.h, bound_method=False)
    assert A.h.__annotations__ == {"cls": type_a, "return": A}

    _set_current_class(B)

    resolve_type_variables.process(app=sphinx, obj=B, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=B.f, bound_method=False)
    assert B.f is A.f
    assert A.f.__annotations__ == {"self": B, "x": type_u, "return": int}
    resolve_type_variables.process(app=sphinx, obj=B.g, bound_method=False)
    assert B.g is A.g
    # typing.Optional is used deliberately: the annotation is the expected result
    assert A.g.__annotations__ == {"self": B, "return": typing.Optional[B]}  # noqa: UP045
    resolve_type_variables.process(app=sphinx, obj=B.h, bound_method=False)
    assert B.h is not A.h
    assert B.h.__annotations__ == {"cls": type_b, "return": B}

    _set_current_class(C)

    resolve_type_variables.process(app=sphinx, obj=C, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=C.f, bound_method=False)
    assert C.f is A.f
    assert A.f.__annotations__ == {"self": C, "x": type_str, "return": int}


class Container[T, U]:
    """
    Generic base class with static, class and instance methods, and no annotated self.

    The methods are the subject of the tests of the signature resolution that go
    beyond the self-typed methods of class :class:`A`.
    """

    def nested(self, x: list[T]) -> dict[T, list[U]]:
        """
        Use class type variables inside nested generic types.
        """
        raise NotImplementedError

    @staticmethod
    def static(x: T) -> U:
        """
        Use class type variables in a static method.
        """
        raise NotImplementedError

    @classmethod
    def class_plain(cls, x: T) -> U:
        """
        Use class type variables in a class method with an unannotated ``cls``.
        """
        raise NotImplementedError

    @classmethod
    def class_any(cls: type[Any], x: T) -> U:
        """
        Use class type variables in a class method with ``cls`` of type ``type[Any]``.
        """
        raise NotImplementedError

    @classmethod
    def class_other(cls: "type[Container[Any, Any]]", x: T) -> U:
        """
        Use class type variables in a class method whose ``cls`` has no type variable.
        """
        raise NotImplementedError

    def unannotated(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        """
        Have no annotations at all.
        """

    def plain(self, x: T) -> U:
        """
        Use class type variables in an instance method with an unannotated ``self``.
        """
        raise NotImplementedError

    def plain_return(self) -> T:
        """
        Return a class type variable from a method with an unannotated ``self``.
        """
        raise NotImplementedError


class IntStrContainer(Container[int, str]):
    """
    Subclass of :class:`Container` that binds both of its type parameters.
    """


class Orphan[T, U]:
    """
    Generic class with a class method whose qualified name is changed by the test.
    """

    @classmethod
    def method(cls, x: T) -> U:
        """
        Use class type variables in a class method.
        """
        raise NotImplementedError


def _make_local_function() -> FunctionType:
    # create a function inside another function, as decorators do, e.g., for the
    # accessors of properties; its qualified name contains "<locals>"
    def local[T](self: object, x: T) -> T:  # pragma: no cover
        raise NotImplementedError

    return cast("FunctionType", local)


class Local[T, U]:
    """
    Generic class with a method that is defined inside another function.
    """

    method = _make_local_function()


class IntStrLocal(Local[int, str]):
    """
    Subclass of :class:`Local` that binds both of its type parameters.
    """


class _ProcessInClass(Protocol):
    def __call__(self, cls: type[Any], obj: object, *, bound_method: bool) -> None: ...


@pytest.fixture
def process_in_class() -> _ProcessInClass:
    """
    Provide a function that processes an object as a member of a class, like Sphinx.

    The extensions are singletons that are only held by weak references, so the
    function keeps strong references to them to preserve their state between calls.
    """
    sphinx = type("Sphinx", (object,), {})()
    track_current_class = TrackCurrentClass()
    resolve_type_variables = ResolveTypeVariables()

    def _process(cls: type[Any], obj: object, *, bound_method: bool) -> None:
        track_current_class.process(
            app=sphinx,
            what="class",
            name=cls.__name__,
            obj=cls,
            options={},
            signature="",
            return_annotation="",
        )
        resolve_type_variables.process(app=sphinx, obj=obj, bound_method=bound_method)

    return _process


def test_resolve_signature_nested_types(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that type variables are resolved inside nested generic types.

    Parameters and return types that contain the class type variables as arguments of
    generic types are rewritten recursively.
    """
    process_in_class(IntStrContainer, IntStrContainer.nested, bound_method=False)
    assert IntStrContainer.nested.__annotations__ == {
        "x": list[int],
        "return": dict[int, list[str]],
    }


class ClassScope:
    """
    Class with a method annotated with a name that is defined in the class body.
    """

    class _Hidden:
        """
        A private nested class.
        """

    class Inner:
        """
        A nested class with a method.
        """

        def inner_method(self, x: int) -> "int":
            """
            Return the argument.

            :param x: the argument
            :return: the argument
            """
            return x

    def before(self, x: int) -> "Inner":
        """
        Make an inner object.

        :param x: the argument
        :return: the object
        """
        raise NotImplementedError

    def after(self, x: int) -> "_Hidden":
        """
        Make a hidden object.

        :param x: the argument
        :return: the object
        """
        raise NotImplementedError


def test_resolve_signature_class_scope(process_in_class: _ProcessInClass) -> None:
    """
    Test that names defined in the class body are resolved in method annotations.
    """
    process_in_class(ClassScope, ClassScope.before, bound_method=False)
    assert ClassScope.before.__annotations__["return"] is ClassScope.Inner
    process_in_class(ClassScope, ClassScope.after, bound_method=False)
    assert ClassScope.after.__annotations__["return"] is ClassScope._Hidden  # noqa: SLF001


def test_resolve_signature_after_nested_class() -> None:
    """
    Test that the enclosing class is restored after autodoc has documented a nested one.

    Autodoc documents a nested class, including its members, before it continues with
    the remaining members of the enclosing class.
    """
    sphinx = type("Sphinx", (object,), {})()
    track = TrackCurrentClass()
    resolve = ResolveTypeVariables()

    def _announce_class(cls: type[Any]) -> None:
        track.process(
            app=sphinx,
            what="class",
            name=cls.__name__,
            obj=cls,
            options={},
            signature="",
            return_annotation="",
        )

    _announce_class(ClassScope)
    resolve.process(app=sphinx, obj=ClassScope.before, bound_method=False)
    _announce_class(ClassScope.Inner)
    resolve.process(app=sphinx, obj=ClassScope.Inner.inner_method, bound_method=False)
    assert track.current_class is ClassScope.Inner

    # no new class event: autodoc continues with the members of the enclosing class
    resolve.process(app=sphinx, obj=ClassScope.after, bound_method=False)
    assert track.current_class is ClassScope
    assert ClassScope.after.__annotations__["return"] is ClassScope._Hidden  # noqa: SLF001


class UnresolvableAnnotation:
    """
    Class with a method whose annotation refers to an undefined name.
    """

    def method(self, x: int) -> "Undefined":  # type: ignore[name-defined] # noqa: F821
        """
        Refer to an undefined name.

        :param x: the argument
        :return: the object
        """
        raise NotImplementedError


def test_resolve_signature_unresolvable_annotation(
    process_in_class: _ProcessInClass, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that unresolvable annotations are only an error in the documented packages.

    Annotations of 3rd party code that cannot be resolved, e.g., names that are only
    imported when type checking, are left as they are. In the documented packages,
    they are an error even if the type-checking hook is not installed, instead of
    silently dropping the signature.
    """
    method = UnresolvableAnnotation.method

    # the type-checking hook is installed for the package of the method
    monkeypatch.setattr("pytools.sphinx.util._util._is_hooked_module", lambda _: True)
    with pytest.raises(NameError, match="Undefined"):
        process_in_class(UnresolvableAnnotation, method, bound_method=False)

    # the hook is installed for other packages only, but the method belongs to the
    # documented class
    monkeypatch.setattr("pytools.sphinx.util._util._is_hooked_module", lambda _: False)
    monkeypatch.setattr("pytools.sphinx.util._util._is_hook_installed", lambda: True)
    with pytest.raises(TypeError, match=r"install_type_checking_hook\('test'\)"):
        process_in_class(UnresolvableAnnotation, method, bound_method=False)
    assert method.__annotations__["return"] == "Undefined"

    # a method inherited from a 3rd party package is left as it is
    third_party = ModuleType("third_party_package")
    monkeypatch.setitem(sys.modules, third_party.__name__, third_party)
    exec(  # noqa: S102
        "class Base:\n"
        "    def method(self, x: int) -> 'Undefined':\n"
        "        raise NotImplementedError\n",
        vars(third_party),
    )
    third_party_class: type[Any] = third_party.Base

    class Documented(third_party_class):  # type: ignore[misc]
        """
        A documented class that inherits a method from a 3rd party package.
        """

    inherited = Documented.method
    process_in_class(Documented, inherited, bound_method=False)
    assert inherited.__annotations__["return"] == "Undefined"


class UnresolvableAnnotations:
    """
    Class with two methods whose annotations refer to an undefined name.
    """

    def first(self) -> "Undefined":  # type: ignore[name-defined] # noqa: F821
        """
        Refer to an undefined name.

        :return: the object
        """
        raise NotImplementedError

    def second(self) -> "Undefined":  # type: ignore[name-defined] # noqa: F821
        """
        Refer to an undefined name.

        :return: the object
        """
        raise NotImplementedError


def test_resolve_signature_unresolvable_annotation_without_hook(
    process_in_class: _ProcessInClass,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """
    Test that unresolvable annotations are a warning if no hook is installed at all.

    A Sphinx configuration that predates the type-checking hook does not install it;
    the annotations are then left as they are, with one warning per package.
    """
    monkeypatch.setattr("pytools.sphinx.util._util._is_hooked_module", lambda _: False)
    monkeypatch.setattr("pytools.sphinx.util._util._is_hook_installed", lambda: False)

    with caplog.at_level(logging.WARNING, logger="pytools.sphinx.util._util"):
        for method in (UnresolvableAnnotations.first, UnresolvableAnnotations.second):
            process_in_class(UnresolvableAnnotations, method, bound_method=False)
            assert method.__annotations__["return"] == "Undefined"

    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert "install_type_checking_hook('test')" in warnings[0]
    assert "UnresolvableAnnotations.first" in warnings[0]


class PreservedDefaults[V]:
    """
    Generic class with a method whose signature is stored in ``__signature__``.
    """

    def get(self, item: V, default: int = 0) -> list[V]:
        """
        Get items.

        :param item: an item
        :param default: a default value
        :return: the items
        """
        raise NotImplementedError


class IntPreservedDefaults(PreservedDefaults[int]):
    """
    Subclass of :class:`PreservedDefaults` that binds its type parameter.
    """


def test_resolve_signature_stored_signature(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that resolved types are also applied to a signature stored by Sphinx.

    With ``autodoc_preserve_defaults``, Sphinx stores a copy of the signature in
    ``__signature__``, which tools such as *sphinx-autodoc-typehints* read instead of
    the annotations of the function. The copy keeps the default values.
    """
    method = PreservedDefaults.get
    preserved_default = object()
    signature = inspect.signature(method)
    method.__signature__ = signature.replace(  # type: ignore[attr-defined]
        parameters=[
            (
                parameter.replace(default=preserved_default)
                if parameter.name == "default"
                else parameter
            )
            for parameter in signature.parameters.values()
        ]
    )
    try:
        process_in_class(IntPreservedDefaults, method, bound_method=False)

        resolved = inspect.signature(method)
        assert resolved.parameters["item"].annotation is int
        assert resolved.return_annotation == list[int]
        assert resolved.parameters["default"].default is preserved_default
        assert method.__annotations__["item"] is int
    finally:
        del method.__signature__  # type: ignore[attr-defined]


class ParameterListBox[V]:
    """
    Generic class declared with a type parameter list.

    The annotation of its method is a string, as in modules that use
    ``from __future__ import annotations``; the type parameter is neither a global name
    nor a class attribute.
    """

    def get(self) -> "V":
        """
        Get an item.

        :return: the item
        """
        raise NotImplementedError


class IntParameterListBox(ParameterListBox[int]):
    """
    Subclass of :class:`ParameterListBox` that binds its type parameter.
    """


def test_resolve_signature_type_parameter_list(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that type parameters of classes with type parameter lists are resolved.
    """
    process_in_class(IntParameterListBox, IntParameterListBox.get, bound_method=False)
    assert IntParameterListBox.get.__annotations__ == {"return": int}


def test_resolve_signature_static_and_class_methods(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test the resolution for static methods and for class methods.

    Static methods have no ``self`` or ``cls`` argument, and class methods only treat
    ``cls`` specially if it is annotated as ``type[T]`` for a type variable ``T``; all
    other type variables resolve against the current class.
    """
    process_in_class(IntStrContainer, IntStrContainer.static, bound_method=False)
    assert IntStrContainer.static.__annotations__ == {"x": int, "return": str}

    process_in_class(IntStrContainer, IntStrContainer.class_plain, bound_method=True)
    assert IntStrContainer.class_plain.__annotations__ == {"x": int, "return": str}

    process_in_class(IntStrContainer, IntStrContainer.class_any, bound_method=True)
    assert IntStrContainer.class_any.__annotations__ == {
        "cls": type[Any],
        "x": int,
        "return": str,
    }

    process_in_class(IntStrContainer, IntStrContainer.class_other, bound_method=True)
    assert IntStrContainer.class_other.__annotations__ == {
        "cls": type[Container[Any, Any]],
        "x": int,
        "return": str,
    }


def test_resolve_signature_without_annotations(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that methods without annotations are left alone.
    """
    process_in_class(IntStrContainer, IntStrContainer.unannotated, bound_method=False)
    assert IntStrContainer.unannotated.__annotations__ == {}


def test_resolve_signature_unknown_defining_class(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that a method is left alone if its defining class cannot be determined.

    This happens if the qualified name of the method does not name a class in the
    module of the method.
    """
    T, U = Orphan.__type_params__  # noqa: N806
    func = cast("MethodType", Orphan.method).__func__
    qualname = func.__qualname__
    func.__qualname__ = "Missing.method"
    try:
        process_in_class(Orphan, Orphan.method, bound_method=True)
    finally:
        func.__qualname__ = qualname

    assert func.__annotations__ == {"x": T, "return": U}


def test_resolve_signature_function_defined_in_function(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that a method defined inside another function is left alone.

    Its qualified name contains ``<locals>``, so its defining class cannot be looked up
    from its module, and there are no type variables of a class to bind.
    """
    method = IntStrLocal.method
    assert method.__qualname__ == "_make_local_function.<locals>.local"
    process_in_class(IntStrLocal, method, bound_method=False)
    (T,) = method.__type_params__  # noqa: N806
    assert method.__annotations__ == {"self": object, "x": T, "return": T}


def test_resolve_signature_unannotated_self(
    process_in_class: _ProcessInClass,
) -> None:
    """
    Test that type variables resolve against the class if ``self`` is not annotated.

    Only a type variable that annotates ``self`` itself stands for the class; here,
    ``T`` is bound to ``int`` by the subclass, and ``self`` has no annotation.
    """
    process_in_class(IntStrContainer, IntStrContainer.plain, bound_method=False)
    assert IntStrContainer.plain.__annotations__ == {"x": int, "return": str}

    process_in_class(IntStrContainer, IntStrContainer.plain_return, bound_method=False)
    assert IntStrContainer.plain_return.__annotations__ == {"return": int}


_MODULE = Container.__module__
T, U = Container.__type_params__


def _class_name_with_generics(
    type_expression: object, collapsible_submodules: dict[str, str] | None = None
) -> str:
    # the rendering is only reachable through the public interface for real base
    # classes, so we test the private method directly to cover arbitrary expressions
    add_inheritance = AddInheritance(collapsible_submodules or {})
    # see the comment above: the private method is tested directly
    return add_inheritance._class_name_with_generics(type_expression)  # noqa: SLF001


@pytest.mark.parametrize(
    ("type_expression", "expected"),
    [
        # type variables are rendered by name
        (T, "T"),
        # builtins are rendered without module and without type arguments
        (int, ":class:`int`"),
        (list[int], ":class:`list`"),
        (None, ":class:`None`"),
        # NoneType is rendered as None, as in unions
        (type(None), ":obj:`None`"),
        # built-in classes that are only accessible from module types are rendered
        # with their names in module types
        (FunctionType, ":obj:`~types.FunctionType`"),
        # objects are referenced in the public module that exports them, e.g.,
        # numpy.typing.ArrayLike, which is defined in a private module of numpy
        pytest.param(
            npt.ArrayLike,
            ":obj:`~numpy.typing.ArrayLike`",
            marks=pytest.mark.skipif(
                not is_type_alias_type(npt.ArrayLike),
                reason="ArrayLike is a plain union in older numpy versions",
            ),
        ),
        # objects without a module are rendered as is
        (1, ":class:`1`"),
        # classes are rendered as short references including the module
        (Container, f":class:`~{_MODULE}.Container`"),
        (typing.Any, ":class:`~typing.Any`"),
        # unevaluated forward references are rendered as local references
        (ForwardRef("Container"), ":class:`.Container`"),
        # parametrized generics are not classes, so they are rendered as objects
        # followed by their type arguments
        (
            Container[int, str],
            f":obj:`~{_MODULE}.Container` [:class:`int`, :class:`str`]",
        ),
        (
            Container[T, int],  # type: ignore[valid-type]
            f":obj:`~{_MODULE}.Container` [T, :class:`int`]",
        ),
        (
            Container[int, Container[str, T]],  # type: ignore[valid-type]
            (
                f":obj:`~{_MODULE}.Container` [:class:`int`, "
                f":obj:`~{_MODULE}.Container` [:class:`str`, T]]"
            ),
        ),
        # unions are rendered using the pipe operator, and None as an object
        (int | str, ":class:`int` | :class:`str`"),
        (
            # typing.Optional is the type expression under test, not a style choice
            typing.Optional[int],  # noqa: UP045
            ":class:`int` | :obj:`None`",
        ),
        (
            typing.Union[int, str, None],  # noqa: UP007
            ":class:`int` | :class:`str` | :obj:`None`",
        ),
        # type arguments are enclosed in brackets, so unions nested in generics, and
        # generics nested in unions, need no parentheses
        (
            Container[int | None, str],
            f":obj:`~{_MODULE}.Container` [:class:`int` | :obj:`None`, :class:`str`]",
        ),
        (
            Container[int, str] | None,
            f":obj:`~{_MODULE}.Container` [:class:`int`, :class:`str`] | :obj:`None`",
        ),
        (
            collections.abc.Callable[[int | str], int | None],
            (
                ":obj:`~collections.abc.Callable` "
                "[[:class:`int` | :class:`str`], :class:`int` | :obj:`None`]"
            ),
        ),
        # builtin generics are rendered without type arguments, including type[...]
        (type[int | str], ":class:`type`"),
        (type[int] | None, ":class:`type` | :obj:`None`"),
        # forward references in unions
        (
            typing.Optional[ForwardRef("Container")],  # noqa: UP045
            ":class:`.Container` | :obj:`None`",
        ),
        # a | inside a cross-reference is part of its target
        (ForwardRef("A | B"), ":class:`.A | B`"),
        (
            typing.Literal["a|b"] | None,
            ":obj:`~typing.Literal` [:class:`a|b`] | :obj:`None`",
        ),
        (typing.Literal[1], ":obj:`~typing.Literal` [:class:`1`]"),
        # the parameter list of a callable is rendered as a list
        (
            typing.Callable[[int, Container], str],
            (
                ":obj:`~typing.Callable` "
                f"[[:class:`int`, :class:`~{_MODULE}.Container`], :class:`str`]"
            ),
        ),
        (
            collections.abc.Callable[[], str],
            ":obj:`~collections.abc.Callable` [[], :class:`str`]",
        ),
        (
            collections.abc.Callable[..., str],
            ":obj:`~collections.abc.Callable` [:class:`Ellipsis`, :class:`str`]",
        ),
        # typing.List is the type expression under test, not a style choice
        (typing.List[int], ":obj:`~typing.list` [:class:`int`]"),  # noqa: UP006
    ],
)
def test_class_name_with_generics(type_expression: object, expected: str) -> None:
    """
    Test the rendering of types, type variables and forward references.
    """
    assert _class_name_with_generics(type_expression) == expected


@pytest.mark.parametrize(
    "type_expression",
    [
        int | str | None,
        Container[int | None, str] | None,
        collections.abc.Callable[[int | str], int | None],
        typing.Literal["a|b", "c"] | None,
        typing.Optional[ForwardRef("A | B")],  # noqa: UP045
    ],
)
def test_class_name_with_generics_union_is_valid_rest(type_expression: object) -> None:
    """
    Test that the | of a rendered union cannot start a reST substitution reference.

    In reST, ``|text|`` is a substitution reference. Outside interpreted text (the
    cross-references), every ``|`` must therefore be followed and preceded by a space.
    """
    rendered = _class_name_with_generics(type_expression)
    outside_roles = re.sub(r":\w+:`[^`]*`", "", rendered)
    assert "|" in outside_roles
    assert re.fullmatch(r"([^|]| \| )*", outside_roles), rendered


def test_class_name_with_generics_collapsed_module() -> None:
    """
    Test that collapsible submodules are replaced in the rendered class names.
    """
    assert (
        _class_name_with_generics(Container[int, str], {_MODULE: "short.path"})
        == ":obj:`~short.path.Container` [:class:`int`, :class:`str`]"
    )


@pytest.mark.skipif(
    sys.version_info >= (3, 14),
    reason="forward references are no longer cached in Python 3.14",
)
def test_class_name_with_generics_evaluated_forward_reference() -> None:
    """
    Test that an evaluated forward reference is rendered as the class it refers to.
    """

    # typing.List is the type expression under test, not a style choice
    def func(x: typing.List["Container[Any, Any]"]) -> None:  # noqa: UP006
        pass

    (forward_ref,) = typing.get_args(func.__annotations__["x"])
    assert isinstance(forward_ref, ForwardRef)

    assert _class_name_with_generics(forward_ref) == (":class:`.Container[Any, Any]`")

    # evaluating the forward reference resolves it
    typing.get_type_hints(func, globalns=globals())
    assert _class_name_with_generics(forward_ref) == (
        f":obj:`~{_MODULE}.Container` [:class:`~typing.Any`, :class:`~typing.Any`]"
    )


def _module_level_function(_module_level_function__x: int) -> int:
    return _module_level_function__x


def _rename_private_arguments(obj: object, *, bound_method: bool = False) -> None:
    RenamePrivateArguments().process(
        app=type("Sphinx", (object,), {})(), obj=obj, bound_method=bound_method
    )


def test_rename_private_arguments() -> None:
    """
    Test that mangled argument and variable names are restored in a method.

    The annotations and the code object are updated, so the signature shows the
    original names.
    """

    class Mangled:
        # the double underscore is the subject of the test (name mangling)
        def method(self, __x: int, y: str) -> int:  # noqa: PYI063
            __tmp = __x + len(y)
            return __tmp * 2

    function = Mangled.method
    assert function.__code__.co_varnames == (
        "self",
        "_Mangled__x",
        "y",
        "_Mangled__tmp",
    )

    _rename_private_arguments(function)

    assert function.__annotations__ == {"__x": int, "y": str, "return": int}
    assert function.__code__.co_varnames == ("self", "__x", "y", "__tmp")
    assert list(inspect.signature(function).parameters) == ["self", "__x", "y"]


def test_rename_private_arguments_keyword_only_defaults() -> None:
    """
    Test that the defaults of keyword-only arguments follow the renamed arguments.

    Otherwise, the signature shows the arguments as required, and calling the method
    without them fails.
    """

    class Mangled:
        # the double underscore is the subject of the test (name mangling)
        def method(self, *, __x: int = 1, y: int = 2) -> int:
            return __x + y

    function = Mangled.method
    assert function.__kwdefaults__ == {"_Mangled__x": 1, "y": 2}

    _rename_private_arguments(function)

    assert function.__kwdefaults__ == {"__x": 1, "y": 2}
    parameters = inspect.signature(function).parameters
    assert parameters["__x"].default == 1
    assert Mangled().method() == 3


def test_rename_private_arguments_public_names() -> None:
    """
    Test that methods without private names are left unchanged.
    """

    class Public:
        def method(self, x: int, __dunder__: str) -> int:
            return x + len(__dunder__)

    function = Public.method
    annotations = dict(function.__annotations__)
    code = function.__code__

    _rename_private_arguments(function)

    assert function.__annotations__ == annotations
    assert function.__code__ is code


def test_rename_private_arguments_bound_method() -> None:
    """
    Test that the annotations of a bound method are renamed, but not its code.

    The code object of a bound method is read-only, so only the shared annotations
    are updated.
    """

    class Bound:
        # the double underscore is the subject of the test (name mangling)
        def method(self, __x: int) -> int:  # noqa: PYI063
            return __x

    _rename_private_arguments(Bound().method, bound_method=True)

    assert Bound.method.__annotations__ == {"return": int, "__x": int}
    assert Bound.method.__code__.co_varnames == ("self", "_Bound__x")


def test_rename_private_arguments_ignored_objects() -> None:
    """
    Test that objects that are not functions, or that have no class, are skipped.
    """
    # module-level functions have no containing class
    _rename_private_arguments(_module_level_function)
    assert _module_level_function.__annotations__ == {
        "_module_level_function__x": int,
        "return": int,
    }

    # neither a function nor a bound method
    unchanged = type("Unchanged", (), {})
    attributes = dict(vars(unchanged))
    _rename_private_arguments(unchanged)
    assert vars(unchanged) == attributes

    # a bound method with no qualified name
    _rename_private_arguments(object(), bound_method=True)

    # a bound method with a qualified name, but neither annotations nor code
    fake = type("Fake", (), {})()
    fake.__qualname__ = "Mangled.method"
    _rename_private_arguments(fake, bound_method=True)
    assert not hasattr(fake, "__annotations__")


def test_rename_private_arguments_private_class() -> None:
    """
    Test that private names are restored in methods of a class with a private name.

    Python strips leading underscores from the class name when it mangles names, so
    ``__x`` in class ``_Private`` becomes ``_Private__x``.
    """

    class _Private:
        # the double underscore is the subject of the test (name mangling)
        def method(self, __x: int) -> int:  # noqa: PYI063
            return __x

    _rename_private_arguments(_Private.method)
    assert _Private.method.__annotations__ == {"__x": int, "return": int}


def test_rename_private_arguments_underscore_class() -> None:
    """
    Test that names are not renamed in a class whose name consists of underscores.

    Python does not mangle names in such a class, so ``_x`` is not a private name.
    """

    # a class named only of underscores is not mangled; that is the subject of the test
    class __:  # noqa: N801
        # an argument name of underscores only is not a private name either
        def method(self, _____x: int) -> int:  # noqa: PYI063
            return _____x

    function = __.method
    annotations = dict(function.__annotations__)
    _rename_private_arguments(function)
    assert function.__annotations__ == annotations


def test_copy_generic_type_with_arguments_not_generic() -> None:
    """
    Test that copying type arguments requires a generic type expression.
    """
    with pytest.raises(TypeError, match=r"expected a generic type expression"):
        _copy_generic_type_with_arguments(int, ())


def test_type_alias_documentation() -> None:
    """
    Test that the type aliases exported by a module are added to its documentation.
    """
    processor = DocumentTypeAliases()

    lines = ["Module docstring."]
    processor.process(
        app=type("Sphinx", (object,), {})(),
        what="module",
        name="pytools.repr",
        obj=None,
        options=None,
        lines=lines,
    )
    text = "\n".join(lines)
    assert text.startswith("Module docstring.\n")
    assert "Type aliases" in text
    assert (
        ".. py:type:: JsonLike\n   :module: pytools.repr\n   :canonical: str | int"
        in text
    )
    assert (
        "   :canonical: str | int | float | bool | list[JsonLike] | dict[str, JsonLike]"
        " | None" in text
    )

    # modules without exported aliases, and other objects, are left alone
    for what, name in (("module", "pytools.api"), ("class", "pytools.repr")):
        lines = ["Docstring."]
        processor.process(
            app=type("Sphinx", (object,), {})(),
            what=what,
            name=name,
            obj=None,
            options=None,
            lines=lines,
        )
        assert lines == ["Docstring."]


def test_type_alias_substitution() -> None:
    """
    Test that exported aliases are kept as they are, to be documented by name.
    """

    def substitute_type_vars(
        type_expression: type[Any] | TypeVar,
    ) -> type[Any] | TypeVar:
        # recurse into the type arguments, as the callers of the function do
        return _substitute_generic_type_arguments(type_expression, substitute_type_vars)

    # the alias is not descended into, and type hints keep it as it is
    substitute = substitute_type_vars(dict[str, JsonLike])
    assert typing.get_args(substitute)[1] is JsonLike

    def f() -> dict[str, JsonLike]:  # pragma: no cover
        raise NotImplementedError

    f.__annotations__["return"] = substitute
    assert typing.get_args(typing.get_type_hints(f)["return"])[1] is JsonLike


def test_type_alias_documentation_type_parameters() -> None:
    """
    Test that the documentation of a generic alias shows its type parameters.
    """
    module = str(Pair.__module__).rsplit(".", 1)[0]
    lines: list[str] = []
    DocumentTypeAliases().process(
        app=type("Sphinx", (object,), {})(),
        what="module",
        name=module,
        obj=None,
        options=None,
        lines=lines,
    )
    text = "\n".join(lines)
    assert f".. py:type:: Pair[T]\n   :module: {module}" in text
    assert "   :canonical: tuple[T, T]" in text


def test_type_parameter_formatting() -> None:
    """
    Test that type parameters are formatted using the syntax of PEP 695.
    """

    class Declared[T, B: int, C: (int, str), *Ts, **P]:
        pass

    def fmt(*params: object) -> str:
        return _format_type_parameters(params, _format_alias_definition)

    assert fmt() == ""
    assert fmt(*Declared.__type_params__) == "[T, B: int, C: (int, str), *Ts, **P]"
    assert fmt(*Pair.__type_params__) == "[T]"


@pytest.mark.skipif(sys.version_info < (3, 13), reason="type parameter defaults")
def test_type_parameter_defaults() -> None:
    """
    Test that the defaults of type parameters are formatted as in PEP 695.
    """
    ns: dict[str, Any] = {}
    exec("class D[T = int, **P = [int]]: ...", ns)  # noqa: S102
    assert (
        _format_type_parameters(ns["D"].__type_params__, _format_alias_definition)
        == "[T = int, **P = [int]]"
    )


def test_generic_types_field() -> None:
    """
    Test that the type parameters of a class are listed using the PEP 695 syntax.
    """

    class Declared[T, B: int, C: (int, str), *Ts, **P]:
        pass

    # classic declarations remain supported, as dependent projects still use them
    S = TypeVar("S")

    class Classic(typing.Generic[S]):
        pass

    add_inheritance = AddInheritance({})
    generics = add_inheritance._get_generics(Declared)  # noqa: SLF001
    assert [g.replace(":class:", "") for g in generics] == [
        "T",
        "B: `int`",
        "C: (`int`, `str`)",
        "*Ts",
        "**P",
    ]
    assert add_inheritance._get_generics(Classic) == ["S"]  # noqa: SLF001


#
# Helpers for the introspection of types used by the Sphinx extensions
#

_S = TypeVar("_S")


class _Pep695[X, Y]:
    """
    Generic class declared with a type parameter list.
    """


class _Classic(typing.Generic[_S]):
    """
    Generic class declared with a classic type variable.
    """


class _Plain:
    """
    Non-generic class.
    """


class _Partial[Z](_Pep695[int, Z]):
    """
    Partially specialised subclass of a generic class.
    """


class _Bound(_Partial[str]):
    """
    Subclass that binds all type parameters.
    """


class _BoundPlain(_Bound, _Plain):
    """
    Subclass of a generic subclass without generic bases of its own.
    """


type _ListAlias[V] = list[V]

# type expressions with the class returned by _generic_class_origin, or None
_GENERIC_CLASS_ORIGINS: dict[str, tuple[object, type[Any] | None]] = {
    # generic classes are not aliases
    "pep695": (_Pep695, None),
    "classic": (_Classic, None),
    "partial": (_Partial, None),
    "plain": (_Plain, None),
    "int": (int, None),
    "list": (list, None),
    # aliases of user, builtin and collections.abc classes
    "pep695_alias": (_Pep695[int, str], _Pep695),
    "classic_alias": (_Classic[int], _Classic),
    "partial_alias": (_Partial[int], _Partial),
    "list_alias": (list[int], list),
    "dict_alias": (dict[str, int], dict),
    "mapping_alias": (collections.abc.Mapping[str, int], collections.abc.Mapping),
    "typing_mapping_alias": (typing.Mapping[str, int], collections.abc.Mapping),
    "typing_list": (typing.List, list),  # noqa: UP006
    "type_alias": (type[int], type),
    "generic_alias": (typing.Generic[_S], typing.Generic),  # type: ignore[index]
    # excluded special forms
    "tuple_alias": (tuple[int, ...], None),
    "typing_tuple_alias": (typing.Tuple[int], None),  # noqa: UP006
    "union": (int | str, None),
    "typing_union": (typing.Union[int, str], None),  # noqa: UP007
    "optional": (typing.Optional[int], None),  # noqa: UP045
    "callable_alias": (collections.abc.Callable[[int], str], None),
    "typing_callable_alias": (typing.Callable[[int], str], None),
    "callable": (collections.abc.Callable, None),
    # special forms whose origin is not a class
    "literal": (typing.Literal[1], None),
    "class_var": (typing.ClassVar[int], None),
    "type_alias_type": (_ListAlias, None),
    "type_alias_type_alias": (_ListAlias[int], None),
    # annotated types are unwrapped
    "annotated": (typing.Annotated[int, "x"], None),
    "annotated_plain": (typing.Annotated[_Plain, "x"], None),
    "annotated_union": (typing.Annotated[int | str, "x"], None),
    "annotated_list_alias": (typing.Annotated[list[int], "x"], list),
    "annotated_pep695_alias": (typing.Annotated[_Pep695[int, str], "x"], _Pep695),
    "annotated_nested": (
        typing.Annotated[typing.Annotated[_Classic[int], "x"], "y"],
        _Classic,
    ),
}


@pytest.mark.parametrize(
    ("type_expression", "expected"),
    list(_GENERIC_CLASS_ORIGINS.values()),
    ids=list(_GENERIC_CLASS_ORIGINS),
)
def test_generic_class_origin(type_expression: object, expected: type | None) -> None:
    """
    Test that the class of a generic alias of a class is determined.

    Deliberate differences from the third-party code that this replaced in pytools 3.1:

    - special forms whose origin is not a class, e.g., ``Literal[1]`` or an alias of a
      type alias declared with ``type``, are not aliases of a class; the previous code
      counted them as generic types and returned the special form, which
      ResolveTypeVariables then treated as a generic class, and failed when looking up
      its generic bases
    - annotated types are unwrapped, and give the class of the annotated type if it is
      a generic alias of a class; the previous code returned :data:`typing.Annotated`
    """
    assert _generic_class_origin(type_expression) is expected


_CLASS_TYPE_PARAMETERS: dict[str, tuple[type[Any], tuple[object, ...]]] = {
    "generic": (typing.Generic, ()),
    "pep695": (_Pep695, _Pep695.__type_params__),
    "classic": (_Classic, (_S,)),
    "partial": (_Partial, _Partial.__type_params__),
    "bound": (_Bound, ()),
    "bound_plain": (_BoundPlain, ()),
    "plain": (_Plain, ()),
    "list": (list, ()),
    "mapping": (collections.abc.Mapping, ()),
    "protocol": (typing.Protocol, ()),
}


@pytest.mark.parametrize(
    ("cls", "expected"),
    list(_CLASS_TYPE_PARAMETERS.values()),
    ids=list(_CLASS_TYPE_PARAMETERS),
)
def test_class_type_parameters(cls: type[Any], expected: tuple[object, ...]) -> None:
    """
    Test that the type parameters of a class are determined.
    """
    assert _class_type_parameters(cls) == expected


# typing.Generic, indexed with type parameters obtained at runtime
_Generic: Any = typing.Generic
_PEP695_PARAMS: tuple[Any, ...] = _Pep695.__type_params__
_PARTIAL_PARAM: Any = _Partial.__type_params__[0]

_GENERIC_BASES: dict[str, tuple[object, tuple[object, ...]]] = {
    "pep695": (_Pep695, (_Generic[_PEP695_PARAMS],)),
    "classic": (_Classic, (_Generic[_S],)),
    "partial": (_Partial, (_Pep695[int, _PARTIAL_PARAM], _Generic[_PARTIAL_PARAM])),
    "bound": (_Bound, (_Partial[str],)),
    # a subclass without generic bases of its own: not the bases of its superclass
    "bound_plain": (_BoundPlain, ()),
    "plain": (_Plain, ()),
    "int": (int, ()),
    "list": (list, ()),
}

# generic aliases and other type expressions: the bases of the class of an alias, and
# no bases for type expressions that are not aliases of a class
_GENERIC_BASES_NON_CLASS: dict[str, tuple[object, tuple[object, ...]]] = {
    "pep695_alias": (_Pep695[int, str], _GENERIC_BASES["pep695"][1]),
    "partial_alias": (_Partial[int], _GENERIC_BASES["partial"][1]),
    "list_alias": (list[int], ()),
    "mapping_alias": (collections.abc.Mapping[str, int], ()),
    "union": (int | str, ()),
    "literal": (typing.Literal[1], ()),
    "type_alias_type": (_ListAlias, ()),
    "none": (None, ()),
    # annotated types are unwrapped
    "annotated_pep695_alias": (
        typing.Annotated[_Pep695[int, str], "x"],
        _GENERIC_BASES["pep695"][1],
    ),
    "annotated_partial": (
        typing.Annotated[_Partial, "x"],
        _GENERIC_BASES["partial"][1],
    ),
    "annotated_bound_plain": (typing.Annotated[_BoundPlain, "x"], ()),
    "annotated_union": (typing.Annotated[int | str, "x"], ()),
}


@pytest.mark.parametrize(
    ("tp", "expected"),
    [*_GENERIC_BASES.values(), *_GENERIC_BASES_NON_CLASS.values()],
    ids=[*_GENERIC_BASES, *_GENERIC_BASES_NON_CLASS],
)
def test_get_generic_bases(tp: type, expected: tuple[object, ...]) -> None:
    """
    Test that only the generic bases stated in the definition of a class are returned.

    A class without generic bases of its own has none, not those of a superclass.

    Deliberate difference from the third-party code that this replaced in pytools 3.1:
    type expressions other than classes and builtin generic aliases, such as ``A[int]``
    for a user class, give the bases of their class instead of raising a
    :class:`TypeError`.
    """
    assert _get_generic_bases(tp) == expected


def test_before_process_signature_callback() -> None:
    """
    Test calling, connecting and disconnecting a Sphinx callback.
    """
    calls: list[tuple[object, bool]] = []

    class _Callback(AutodocBeforeProcessSignature):
        def process(
            self,
            app: object,  # noqa: ARG002
            obj: object,
            bound_method: bool,  # noqa: FBT001
        ) -> None:
            calls.append((obj, bound_method))

    class _App:
        def connect(self, event: str, callback: object) -> int:
            assert event == "autodoc-before-process-signature"
            assert callback is not None
            return 42

        def disconnect(self, listener_id: int) -> None:
            assert listener_id == 42

    callback = _Callback()
    app = _App()

    # the callback forwards to process() and returns None, as Sphinx ignores the
    # return value for this event
    assert callback(app, ClassScope, bound_method=False) is None  # type: ignore[func-returns-value]
    assert calls == [(ClassScope, False)]

    with pytest.raises(RuntimeError, match=r"^not connected"):
        callback.disconnect()

    assert callback.connect(app) == 42
    assert callback.app is app
    assert callback.listener_id == 42

    with pytest.raises(RuntimeError, match=r"^already connected"):
        callback.connect(app)

    callback.disconnect()
    assert callback.app is None
    assert callback.listener_id is None


def test_resolve_type_variables_errors() -> None:
    """
    Test the errors raised by ResolveTypeVariables.
    """

    class _Other:
        def method(self) -> None:
            pass

    sphinx = type("Sphinx", (object,), {})()

    with pytest.raises(RuntimeError, match=r"^connect TrackCurrentClass"):
        ResolveTypeVariables().connect(app=sphinx)

    # a method bound to an instance rather than a class
    with pytest.raises(TypeError, match=r"^expected a class method"):
        ResolveTypeVariables().process(
            app=sphinx, obj=_Other().method, bound_method=True
        )


def test_collapse_private_module_paths_of_members() -> None:
    """
    Test that private module paths are collapsed in references to class members.
    """
    collapse = CollapseModulePathsInDocstring(collapsible_submodules={})
    assert collapse.collapse_module_paths(
        ":meth:`DrawingStyle.finalize_drawing "
        "<pytools.viz._viz.DrawingStyle.finalize_drawing>`"
    ) == (
        ":meth:`DrawingStyle.finalize_drawing "
        "<pytools.viz.DrawingStyle.finalize_drawing>`"
    )
    assert collapse.collapse_module_paths(
        ":class:`pytools.expression._expression.Expression`"
    ) == (":class:`pytools.expression.Expression`")
    # members of classes in private modules nested in public packages
    assert collapse.collapse_module_paths(
        ":meth:`pytools.viz.dendrogram.base._style.DendrogramStyle.draw_link_leg`"
    ) == (":meth:`pytools.viz.dendrogram.base.DendrogramStyle.draw_link_leg`")
    # a public module between private modules: the last private module is collapsed,
    # as before member references were supported
    assert collapse.collapse_module_paths("pytools._x.y._z.Foo") == "pytools._x.y.Foo"
    # a name that is not defined in the private module may refer to a submodule,
    # so it is left unchanged if it is followed by member names
    assert (
        collapse.collapse_module_paths("pytools._x.y._z.Foo.bar")
        == "pytools._x.y._z.Foo.bar"
    )


def test_replace_3rd_party_doc() -> None:
    """
    Test that docstrings of members inherited from 3rd party classes are replaced.
    """
    from pytools.viz.util import FittedText, PercentageFormatter  # noqa: PLC0415

    replace = Replace3rdPartyDoc()
    sphinx = type("Sphinx", (object,), {})()

    def _replaced(what: str, name: str, obj: object) -> list[str]:
        lines = ["original docstring"]
        replace.process(
            app=sphinx, what=what, name=name, obj=obj, options=None, lines=lines
        )
        return lines

    # an attribute, referenced in the class that defines it
    assert _replaced("attribute", "pytools.viz.util.FittedText.zorder", 3) == [
        "See :attr:`matplotlib.text.Text.zorder`"
    ]
    # a property whose getter is a lambda
    assert _replaced(
        "property",
        "pytools.viz.util.PercentageFormatter.locs",
        inspect.getattr_static(PercentageFormatter, "locs"),
    ) == ["See :attr:`matplotlib.ticker.Formatter.locs`"]
    # a method
    assert _replaced(
        "method",
        "pytools.viz.util.FittedText.get_path_effects",
        FittedText.get_path_effects,
    ) == ["See :meth:`matplotlib.artist.Artist.get_path_effects`"]
    # members defined in the documented package keep their docstrings
    assert _replaced("attribute", "pytools.viz.util.FittedText.__init__", None) == [
        "original docstring"
    ]


def test_include_undocumented_3rd_party_members() -> None:
    """
    Test that only undocumented members inherited from 3rd party classes are included.
    """
    from pytools.viz.util import FittedText  # noqa: PLC0415

    sphinx = type("Sphinx", (object,), {})()
    track_current_class = TrackCurrentClass()
    include = IncludeUndocumented3rdPartyMembers()

    def _set_current_class(cls: type[Any] | None) -> None:
        # simulate autodoc starting to document the given class
        track_current_class.current_class = cls

    def _decision(name: str, *, skip: bool = True) -> bool | None:
        return include.process(
            app=sphinx,
            what="class",
            name=name,
            obj=getattr(FittedText, name, None),
            skip=skip,
            options={},
        )

    class _OwnClass:
        # an undocumented method of the documented package
        def undocumented(self) -> None:
            pass

        def documented(self) -> None:
            """Documented."""

    try:
        _set_current_class(FittedText)
        # undocumented members inherited from matplotlib are included
        assert _decision("zorder") is False
        assert _decision("get_path_effects") is False
        # documented 3rd party members, and members autodoc does not skip, are left
        # to autodoc
        assert _decision("get_text") is None
        assert _decision("zorder", skip=False) is None
        # private members are left to autodoc
        assert _decision("_get_wrap_line_width") is None

        _set_current_class(_OwnClass)
        # undocumented members of the documented package remain skipped
        assert (
            include.process(
                app=sphinx,
                what="class",
                name="undocumented",
                obj=_OwnClass.undocumented,
                skip=True,
                options={},
            )
            is None
        )

        # documented members are left to autodoc
        assert (
            include.process(
                app=sphinx,
                what="class",
                name="documented",
                obj=_OwnClass.documented,
                skip=True,
                options={},
            )
            is None
        )

        # without a current class, the decision is left to autodoc
        _set_current_class(None)
        assert _decision("zorder") is None
    finally:
        _set_current_class(None)

    # the callback requires TrackCurrentClass to be connected to the same app
    with pytest.raises(RuntimeError, match=r"^connect TrackCurrentClass"):
        include.connect(app=sphinx)


class _Outer:
    class Inner(matplotlib.text.Text):
        @property
        def own_property(self) -> int:
            """An own property."""
            return 0


def test_replace_3rd_party_doc_nested_class() -> None:
    """
    Test that members of nested classes are resolved, and unresolvable names ignored.
    """
    replace = Replace3rdPartyDoc()

    def _replaced(what: str, name: str, obj: object) -> list[str]:
        lines = ["original docstring"]
        replace.process(
            app=type("Sphinx", (object,), {})(),
            what=what,
            name=name,
            obj=obj,
            options={},
            lines=lines,
        )
        return lines

    inner = f"{__name__}._Outer.Inner"
    # an attribute inherited from a 3rd party class by a nested class
    assert _replaced("attribute", f"{inner}.zorder", 3) == [
        "See :attr:`matplotlib.text.Text.zorder`"
    ]
    # a property of a nested class, defined in the documented package
    assert _replaced(
        "property",
        f"{inner}.own_property",
        inspect.getattr_static(_Outer.Inner, "own_property"),
    ) == ["original docstring"]
    # names that cannot be resolved leave the docstring unchanged
    assert _replaced("property", "no_such_package.module.Outer.Inner.prop", None) == [
        "original docstring"
    ]
    assert _replaced("attribute", f"{inner}.NoSuchClass.attr", None) == [
        "original docstring"
    ]


def test_include_undocumented_3rd_party_members_exclusions() -> None:
    """
    Test that members deliberately excluded from the documentation stay excluded.
    """
    from pytools.viz.util import FittedText  # noqa: PLC0415

    autodoc_mock = pytest.importorskip("sphinx.ext.autodoc.mock")

    sphinx = type("Sphinx", (object,), {})()
    track_current_class = TrackCurrentClass()
    include = IncludeUndocumented3rdPartyMembers()

    def _decision(name: str, obj: object, options: object) -> bool | None:
        return include.process(
            app=sphinx, what="class", name=name, obj=obj, skip=True, options=options
        )

    class _Options:
        # the options object of Sphinx 9, with attributes for the options
        def __init__(
            self,
            exclude_members: set[str] | None = None,
            inherited_members: set[str] | None = None,
        ) -> None:
            self.exclude_members = exclude_members
            self.inherited_members = inherited_members

    try:
        track_current_class.current_class = FittedText
        zorder = FittedText.zorder

        # included without exclusions, also with option inherited-members given as
        # a flag, which Sphinx represents as {"object"}
        assert _decision("zorder", zorder, _Options()) is False
        assert _decision("zorder", zorder, _Options(inherited_members={"object"})) is (
            False
        )

        # excluded by option exclude-members, as an attribute or a mapping key
        assert _decision("zorder", zorder, _Options(exclude_members={"zorder"})) is None
        assert _decision("zorder", zorder, {"exclude-members": {"zorder"}}) is None

        # excluded by option inherited-members naming the defining class
        assert _decision("zorder", zorder, _Options(inherited_members={"Text"})) is (
            None
        )

        # mocked members
        with autodoc_mock.mock(["_mocked_package"]):
            import _mocked_package  # type: ignore[import-not-found]  # noqa: PLC0415

            mocked = _mocked_package.Mocked
        assert autodoc_mock.ismock(mocked)
        assert _decision("zorder", mocked, _Options()) is None
    finally:
        track_current_class.current_class = None


@pytest.mark.skipif(
    sys.version_info < (3, 14),
    reason="unresolvable annotations are evaluated lazily only since Python 3.14",
)
def test_is_filtered_inherited_member_unresolvable_annotations() -> None:
    """
    Test that annotations of base classes are not evaluated when checking members.

    Since Python 3.14, annotations are evaluated on access; third-party classes may
    annotate attributes with names that are only imported for type checking.
    """

    class _Base:
        annotated: _UndefinedName  # type: ignore[name-defined] # noqa: F821
        value: _UndefinedName = 1  # type: ignore[name-defined] # noqa: F821

    class _Child(_Base):
        pass

    # an attribute that is only annotated stops the search at the annotating class,
    # so it is not filtered
    assert not _is_filtered_inherited_member(
        "annotated", parent=_Child, inherited_members={"object"}
    )
    # an attribute with a value is filtered if option inherited-members names the
    # class that defines it, but not if it names a class further up
    assert _is_filtered_inherited_member(
        "value", parent=_Child, inherited_members={"_Base"}
    )
    assert not _is_filtered_inherited_member(
        "value", parent=_Child, inherited_members={"object"}
    )


#
# 3rd party modules whose attributes cannot all be looked up
#


class _Experimental:
    """
    Class of a fake 3rd party package, exported by one of two public modules.
    """

    def method(self) -> None:
        """
        Do nothing; a method to find the defining class of.
        """


def _raise_import_error(name: str) -> object:
    # module-level __getattr__ of a fake 3rd party module: like scikit-learn for
    # experimental estimators that must be enabled first, it raises an ImportError
    # rather than an AttributeError for names it knows but does not provide yet
    if name.startswith("__"):
        raise AttributeError(name)
    msg = f"{name} is experimental and must be enabled first"
    raise ImportError(msg)


@pytest.fixture
def _fake_3rd_party_package(monkeypatch: pytest.MonkeyPatch) -> None:
    # fake package "fakepkg" with the private module defining _Experimental, a
    # public module "fakepkg.experimental" whose __getattr__ raises an ImportError for
    # the class, and a public module "fakepkg.stable" that exports it
    package = ModuleType("fakepkg")
    package.__getattr__ = _raise_import_error  # type: ignore[method-assign]
    experimental = ModuleType("fakepkg.experimental")
    experimental.__getattr__ = _raise_import_error  # type: ignore[method-assign]
    stable = ModuleType("fakepkg.stable")
    stable._Experimental = _Experimental  # type: ignore[attr-defined]  # noqa: SLF001
    for module in (package, experimental, stable, ModuleType("fakepkg._impl")):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(_Experimental, "__module__", "fakepkg._impl")


@pytest.mark.usefixtures("_fake_3rd_party_package")
def test_unresolvable_3rd_party_module_members(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test that members of 3rd party modules that raise on lookup are skipped.

    E.g., scikit-learn raises an ImportError for experimental estimators such as
    ``sklearn.impute.IterativeImputer`` until they are enabled.
    """
    # the module that raises an ImportError does not export the class, so the class
    # is referenced in the module that does
    assert (
        _class_name_with_generics(_Experimental)
        == ":class:`~fakepkg.stable._Experimental`"
    )

    # if no public module exports the class, it is referenced in the public prefix
    monkeypatch.delitem(sys.modules, "fakepkg.stable")
    assert _class_name_with_generics(_Experimental) == ":class:`~fakepkg._Experimental`"

    # names that raise on lookup cannot be resolved
    assert _resolve_qualified_name("fakepkg.experimental._Experimental") is None
    assert _resolve_qualified_name("fakepkg.experimental._Experimental.x") is None

    # the defining class of a method cannot be found in a module that raises
    monkeypatch.setattr(_Experimental.method, "__module__", "fakepkg.experimental")
    assert _defining_class(_Experimental.method) is None
