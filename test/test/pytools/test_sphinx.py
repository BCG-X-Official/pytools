import logging
import typing
from collections.abc import Iterable
from types import FunctionType
from typing import Any, Generic, TypeVar, cast

from pytools.viz import Drawer
from pytools.viz.distribution import ECDFDrawer
from pytools.viz.distribution.base import ECDFStyle

log = logging.getLogger(__name__)

S = TypeVar("S")
T = TypeVar("T")
U = TypeVar("U")
V = TypeVar("V")


class A(Generic[T, U]):
    def f(self: S, x: type[T]) -> U:  # type: ignore[empty-body]
        pass

    def g(self: S) -> S | None:
        pass

    @classmethod
    def h(cls: type[S]) -> S:
        return cls()


class B(A[U, int], Generic[U, V]):
    pass


class C(B[str, T]):
    pass


# noinspection PyUnresolvedReferences
def test_resolve_generic_class_parameters() -> None:
    from pytools.sphinx.util import ResolveTypeVariables, TrackCurrentClass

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
    type_t = type[T]
    type_u = type[U]
    type_str = type[str]

    assert A.f.__annotations__ == {"self": A, "x": type_t, "return": U}
    resolve_type_variables.process(app=sphinx, obj=A.g, bound_method=False)
    assert A.g.__annotations__ == {"self": A, "return": typing.Optional[A]}

    resolve_type_variables.process(app=sphinx, obj=A.h, bound_method=False)
    assert A.h.__annotations__ == {"cls": type_a, "return": A}

    _set_current_class(B)

    resolve_type_variables.process(app=sphinx, obj=B, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=B.f, bound_method=False)
    assert B.f is A.f
    assert A.f.__annotations__ == {"self": B, "x": type_u, "return": int}
    resolve_type_variables.process(app=sphinx, obj=B.g, bound_method=False)
    assert B.g is A.g
    assert A.g.__annotations__ == {"self": B, "return": typing.Optional[B]}
    resolve_type_variables.process(app=sphinx, obj=B.h, bound_method=False)
    assert B.h is not A.h
    assert B.h.__annotations__ == {"cls": type_b, "return": B}

    _set_current_class(C)

    resolve_type_variables.process(app=sphinx, obj=C, bound_method=False)
    resolve_type_variables.process(app=sphinx, obj=C.f, bound_method=False)
    assert C.f is A.f
    assert A.f.__annotations__ == {"self": C, "x": type_str, "return": int}


def _make_accessor() -> Any:
    # create a function inside another function, as decorators do, e.g., for the
    # accessors of properties; its qualified name contains "<locals>"
    def accessor(self: Any) -> None:
        pass

    return accessor


class D:
    member = _make_accessor()

    class Nested:
        def method(self) -> None:
            pass


def test_resolve_type_variables_without_defining_class() -> None:
    from pytools.sphinx.util import ResolveTypeVariables

    # noinspection PyProtectedMember
    get_defining_class = ResolveTypeVariables._get_defining_class

    assert D.member.__qualname__ == "_make_accessor.<locals>.accessor"

    def defining_class(function: object) -> type[Any] | None:
        return get_defining_class(cast(FunctionType, function))

    assert defining_class(D.member) is None
    assert defining_class(D.Nested.method) is D.Nested
    assert defining_class(A.f) is A
    assert defining_class(_make_accessor) is None

    # a function without a defining class that can be looked up is skipped, as it
    # has no type variables of a class to bind
    sphinx = type("Sphinx", (object,), {})()
    ResolveTypeVariables().process(app=sphinx, obj=D.member, bound_method=False)


def test_before_process_signature_callback() -> None:
    import pytest

    from pytools.sphinx import AutodocBeforeProcessSignature

    calls: list[tuple[object, bool]] = []

    class _Callback(AutodocBeforeProcessSignature):
        def process(self, app: Any, obj: Any, bound_method: bool) -> None:
            calls.append((obj, bound_method))

    class _App:
        def connect(self, event: str, callback: object) -> int:
            assert event == "autodoc-before-process-signature"
            return 42

        def disconnect(self, listener_id: int) -> None:
            assert listener_id == 42

    callback = _Callback()
    app = _App()

    # the callback forwards to process() and returns None, as Sphinx ignores the
    # return value for this event
    assert callback(app, D, False) is None  # type: ignore[func-returns-value]
    assert calls == [(D, False)]

    with pytest.raises(RuntimeError, match="^not connected"):
        callback.disconnect()

    assert callback.connect(app) == 42
    assert callback.app is app
    assert callback.listener_id == 42

    with pytest.raises(RuntimeError, match="^already connected"):
        callback.connect(app)

    callback.disconnect()
    assert callback.app is None
    assert callback.listener_id is None
