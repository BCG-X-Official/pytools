# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the validation of ``__all__`` declarations and type annotations.

Also tests type aliases declared with ``TypeAliasType``.
"""

import re
import subprocess
import sys
import typing
from typing import Any, TypeVar, cast, get_args, get_origin, get_type_hints

import pytest

import pytools
from .all_fixtures import invalid, valid
from .all_fixtures.valid import (
    Box,
    Holder,
    JsonLike,
    Later,
    Pair,
    StrAlias,
    first,
    make_later,
    swap,
    unbox,
)
from pytools.api import (
    get_public_alias_name,
    get_public_aliases,
    is_type_alias_type,
    update_forward_references,
    validate__all__declarations,
    validate_annotations,
)
from pytools.sphinx.util import UpdateForwardReferences, format_type_alias
from pytools.sphinx.util._util import (
    _format_alias_definition,
    _substitute_generic_type_arguments,
)

if typing.TYPE_CHECKING:
    from types import FunctionType

VALID = valid.__name__
INVALID = invalid.__name__


#
# Validation of pytools itself
#


def test_pytools_all_declarations() -> None:
    """
    Test that the ``__all__`` declarations of all pytools modules are complete.
    """
    validate__all__declarations(pytools)


def test_pytools_annotations() -> None:
    """
    Test that the type annotations of the public pytools API can be resolved.

    Imports used only in annotations are declared in ``if TYPE_CHECKING:`` blocks, so
    the annotations only resolve if ``typing.TYPE_CHECKING`` is true while the pytools
    modules are imported, as is the case in the Sphinx build. Since the modules of this
    test run have already been imported without the flag, the validation runs in a
    fresh interpreter.
    """
    _run_isolated(
        "from pytools._type_checking import install_type_checking_hook\n"
        "install_type_checking_hook('pytools')\n"
        "import pytools\n"
        "from pytools.api import validate_annotations\n"
        "validate_annotations(pytools)\n"
    )


def test_type_checking_hook() -> None:
    """
    Test that the hook enables ``TYPE_CHECKING`` for the given packages only.
    """
    _run_isolated(
        "import typing\n"
        "from pytools._type_checking import install_type_checking_hook\n"
        "install_type_checking_hook('pytools')\n"
        # a module of the package sees the flag, and so does a repeated import
        "import pytools.api._missing as m\n"
        "assert m.TYPE_CHECKING and hasattr(m, 'Callable')\n"
        # modules of other packages, also those imported by pytools, do not
        "import pandas, json\n"
        "assert not typing.TYPE_CHECKING\n"
    )
    _run_isolated(
        "import typing\n"
        "from pytools._type_checking import install_type_checking_hook\n"
        "install_type_checking_hook('other')\n"
        "import pytools.api._missing as m\n"
        "assert not m.TYPE_CHECKING and not hasattr(m, 'Callable')\n"
    )


def _run_isolated(code: str) -> None:
    # run the code in a fresh interpreter, and fail with its error output
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


#
# Validation of __all__ declarations
#


def test_valid_package() -> None:
    """
    Test that a package following the conventions passes both validations.

    The package includes generic, recursive and string type aliases, an alias imported
    under a different name, and a module using ``from __future__ import annotations``.
    """
    validate__all__declarations(valid)
    validate_annotations(valid)


def test_single_module() -> None:
    """
    Test that a module that is not a package can be validated on its own.
    """
    from .all_fixtures.valid import _aliases  # noqa: PLC0415

    validate__all__declarations(_aliases)
    validate_annotations(_aliases)


def _all_errors(**kwargs: Any) -> str:
    # get the error message for the invalid package
    with pytest.raises(ValueError, match=r"^invalid __all__ declarations:") as e:
        validate__all__declarations(invalid, **kwargs)
    return str(e.value)


def test_invalid_declarations() -> None:
    """
    Test that all violations of all modules are reported together.
    """
    message = _all_errors()
    module = f"{INVALID}._declarations"
    for expected in (
        f"module {module}:",
        "listed more than once in __all__: listed_twice",
        "missing from __all__: NotListed",
        "listed in __all__ but not defined: Undefined",
        "global constant listed in __all__: CONSTANT",
        # instances count as constants, even though they have a __module__
        "global constant listed in __all__: RED",
        (
            "type expression listed in __all__, declare exported type aliases with "
            "the type statement: OldStyle"
        ),
        "listed in __all__ but defined in module collections: OrderedDict",
        # the same alias object exported under a second name
        "type alias Alias is listed in __all__ under a different name: Renamed",
    ):
        assert expected in message, expected

    # public instance constants that are not listed in __all__ are not required
    assert "DEFAULT_COLOR" not in message
    assert "missing from __all__: NotListed\n" in message

    # the module with the unresolvable annotations has a valid __all__ declaration
    assert f"{INVALID}._annotations" not in message


def test_allowed_exceptions() -> None:
    """
    Test that constants and imported definitions can be allowed by name.

    Allowed exceptions that are not needed are reported.
    """
    module = f"{INVALID}._declarations"
    message = _all_errors(
        allow_global_constants=[f"{module}.CONSTANT", f"{module}.RED"],
        allow_imported_definitions=[f"{module}.OrderedDict"],
    )
    assert "CONSTANT" not in message
    assert "RED" not in message
    assert "OrderedDict" not in message
    assert "missing from __all__: NotListed" in message

    message = _all_errors(allow_global_constants=[f"{module}.NotAConstant"])
    assert f"allowed exceptions that are not needed: {module}.NotAConstant" in message


def test_allowed_import_of_renamed_alias() -> None:
    """
    Test that an allowed imported alias must keep its name.
    """
    module = f"{INVALID}._renamed_import"
    message = _all_errors(allow_imported_definitions=[f"{module}.P"])
    assert f"defined in module {VALID}._aliases: P" not in message
    assert "type alias Pair is listed in __all__ under a different name: P" in message


def test_invalid_annotations() -> None:
    """
    Test that all unresolvable annotations are reported together.
    """
    with pytest.raises(ValueError, match=r"^unresolvable type annotations:") as e:
        validate_annotations(invalid)
    message = str(e.value)
    module = f"{INVALID}._annotations"
    assert re.search(rf"{re.escape(module)}\.broken: NameError: .*Decimal", message)
    assert re.search(
        rf"{re.escape(module)}\.Broken\.method: NameError: .*Undefined", message
    )


#
# Type aliases declared with TypeAliasType
#


def test_generic_alias() -> None:
    """
    Test that a generic alias can be specialised, and remains identifiable.
    """
    assert is_type_alias_type(Pair)
    assert not is_type_alias_type(Pair[int])
    assert get_origin(Pair[int]) is Pair
    assert get_args(Pair[int]) == (int,)

    # the alias is specialised at import time, and kept in the resolved annotations
    assert get_type_hints(Holder)["pair"] == Pair[int]
    assert get_type_hints(Holder.__init__)["pair"] == Pair[int]
    assert get_origin(get_type_hints(first)["pair"]) is Pair


def test_alias_module() -> None:
    """
    Test that an alias belongs to the module that declares it.

    This holds regardless of the alias's value, e.g., a ``tuple``.
    """
    assert Pair.__module__ == f"{VALID}._aliases"
    assert get_public_alias_name(Pair) == f"{VALID}.Pair"
    assert get_public_alias_name(Pair[int]) is None
    assert get_public_alias_name(tuple[int, int]) is None
    assert get_public_alias_name(Holder) is None
    assert get_public_aliases(VALID) == {
        "JsonLike": JsonLike,
        "Pair": Pair,
        "StrAlias": StrAlias,
    }
    assert get_public_aliases(f"{VALID}.does_not_exist") == {}


def test_alias_not_exported() -> None:
    """
    Test that aliases that a public module does not export have no public name.

    This applies to aliases missing from an ``__all__`` declaration, even an empty one,
    and to private aliases.
    """
    from .all_fixtures.invalid import hidden  # noqa: PLC0415

    hidden_module = f"{INVALID}.hidden"
    assert get_public_alias_name(hidden.Hidden) is None
    assert get_public_alias_name(hidden._Private) is None  # noqa: SLF001
    assert get_public_aliases(hidden_module) == {}


def test_renamed_alias() -> None:
    """
    Test that an alias imported under a different name is known by its own name.
    """
    hints = get_type_hints(swap)
    assert hints["pair"] == Pair[int]
    assert get_origin(hints["return"]) is Pair

    # the documentation refers to the alias by its qualified name, independently of
    # the name under which the documenting module imported it
    assert format_type_alias(get_origin(hints["pair"]), None) == (
        f":py:type:`~{VALID}.Pair`"
    )
    assert "P" not in get_public_aliases(VALID)


def test_recursive_alias() -> None:
    """
    Test that a recursive alias is kept by name in resolved annotations.
    """
    assert get_type_hints(Holder.__init__)["data"] is JsonLike
    assert _format_alias_definition(JsonLike.__value__) == (
        "str | int | list[JsonLike] | dict[str, JsonLike] | None"
    )


def test_string_alias() -> None:
    """
    Test that an alias whose value is given as a string is kept by name.
    """
    text_property = vars(Holder)["text"]
    assert isinstance(text_property, property)
    assert get_type_hints(text_property.fget)["return"] is StrAlias
    assert _format_alias_definition(StrAlias.__value__) == "int | str"


def test_future_annotations() -> None:
    """
    Test that lazily evaluated annotations resolve to the aliases.
    """
    hints = get_type_hints(make_later)
    assert hints == {"pair": Pair[int], "data": JsonLike, "return": Later}


def test_future_annotations_type_parameters() -> None:
    """
    Test that lazily evaluated annotations resolve to declared type parameters.

    The type parameters of a class with a type parameter list are neither global names
    nor class attributes, so the annotations of its methods only resolve if the class's
    type parameters are passed on to :func:`typing.get_type_hints`.
    """
    (t,) = Box.__type_params__
    update_forward_references(Box)
    assert Box.get.__annotations__ == {"return": t}
    assert Box.__init__.__annotations__ == {"item": t, "return": type(None)}

    (u,) = unbox.__type_params__
    update_forward_references(cast("FunctionType", unbox))
    hints = unbox.__annotations__
    origin: object = get_origin(hints["box"])
    assert origin is Box
    assert get_args(hints["box"]) == (u,)
    assert hints["return"] is u


def test_type_alias_type_call() -> None:
    """
    Test that aliases created by calling ``typing.TypeAliasType`` are recognised, too.
    """
    Alias = typing.TypeAliasType("Alias", int)  # noqa: N806, UP040
    assert is_type_alias_type(Alias)


def test_typing_extensions_type_alias_type() -> None:
    """
    Test that aliases created with ``typing_extensions.TypeAliasType`` are recognised.

    :mod:`typing_extensions` is not a dependency of pytools, but other projects may
    still use it to declare type aliases.
    """
    typing_extensions = pytest.importorskip("typing_extensions")
    Alias = typing_extensions.TypeAliasType("Alias", int)  # noqa: N806
    assert is_type_alias_type(Alias)


def test_alias_substitution() -> None:
    """
    Test that the Sphinx type variable substitution keeps aliases as they are.
    """

    def substitute_type_vars(
        type_expression: type[Any] | TypeVar,
    ) -> type[Any] | TypeVar:
        # recurse into the type arguments, as the callers of the function do
        return _substitute_generic_type_arguments(type_expression, substitute_type_vars)

    def substitute(type_expression: object) -> object:
        return substitute_type_vars(cast("type[Any]", type_expression))

    assert substitute(JsonLike) is JsonLike
    (_, value) = get_args(substitute(dict[str, JsonLike]))
    assert value is JsonLike
    assert substitute(Pair[int]) == Pair[int]


def test_forward_references_in_class_namespace() -> None:
    """
    Test that method annotations are resolved in the namespace of their class.

    This applies to methods resolved on their own by the Sphinx extension, and to static
    methods resolved together with their class.
    """
    original = dict(vars(Holder)["nested"].__func__.__annotations__)
    try:
        UpdateForwardReferences().process(
            app=cast("Any", None),
            what="method",
            name=f"{VALID}.Holder.nested",
            obj=Holder.nested,
            options=None,
            signature=None,
            return_annotation=None,
        )
        assert Holder.nested.__annotations__["return"] is Holder.Nested

        Holder.nested.__annotations__.update(original)
        update_forward_references(Holder)
        assert Holder.nested.__annotations__["return"] is Holder.Nested
    finally:
        Holder.nested.__annotations__.clear()
        Holder.nested.__annotations__.update(original)


def test_forward_references_in_class_annotations() -> None:
    """
    Test that only the annotations a class declares itself are resolved.

    The annotations of base classes and of the metaclass are not copied into the
    annotations of the class, and annotations that cannot be resolved in the class's
    module are kept as they are: Sphinx autodoc adds the annotations of inherited
    attributes to the annotations of a documented class, as strings taken from the
    source code of the base class's module.
    """

    class Meta(type):
        # cannot be resolved in this module
        ref: "UndefinedInThisModule[Meta]"  # type: ignore[name-defined] # noqa: F821

    class WithMeta(metaclass=Meta):
        pass

    class Base:
        x: "Holder"

    class Sub(Base):
        y: "Holder"
        c: "typing.ClassVar[int]" = 0

    # an inherited annotation, as added by Sphinx autodoc
    Sub.__annotations__["z"] = "UndefinedInThisModule[int]"

    update_forward_references(WithMeta)
    assert "ref" not in vars(WithMeta).get("__annotations__", {})

    update_forward_references(Sub)
    assert Sub.__annotations__ == {
        "y": Holder,
        "c": typing.ClassVar[int],
        "z": "UndefinedInThisModule[int]",
    }
