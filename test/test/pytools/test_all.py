# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the validation of ``__all__`` declarations and type annotations.

Also tests type aliases declared with ``TypeAliasType``.
"""

import shutil
import subprocess
import sys
import typing
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any, TypeVar, cast, get_args, get_origin, get_type_hints

import pytest

import pytools
from .all_fixtures import invalid, valid
from .all_fixtures.valid import (
    Holder,
    JsonLike,
    Later,
    Pair,
    StrAlias,
    first,
    make_later,
    swap,
)
from pytools._type_checking import (
    _TypeCheckingConventionError,
    _compile_type_checking,
)
from pytools.api import (
    get_public_alias_name,
    get_public_aliases,
    is_type_alias_type,
    validate__all__declarations,
)
from pytools.sphinx.util._util import (
    _format_alias_definition,
    _substitute_generic_type_arguments,
)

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


def test_type_checking_hook() -> None:
    """
    Test that the hook enables ``TYPE_CHECKING`` blocks for the given packages only.

    The hook must not change ``typing.TYPE_CHECKING`` at any time, and must not
    replace the loaders of modules of other packages.
    """
    _run_isolated("hook_pytools")
    _run_isolated("hook_other_package")


def test_type_checking_hook_syntax(tmp_path: Path) -> None:
    """
    Test that the hook enables ``if TYPE_CHECKING:`` blocks and enforces the convention.

    The hook must not write the modified code to the bytecode cache, and must not
    inspect modules of other packages.
    """
    for package in ("tc_pkg", "tc_nonconforming"):
        shutil.copytree(_DIR_TYPE_CHECKING_DATA / package, tmp_path / package)
    _run_isolated("hook_syntax", str(tmp_path))


def test_type_checking_hook_shared_loader(tmp_path: Path) -> None:
    """
    Test that the hook does not modify loaders shared between modules.

    A ``zipimporter`` serves all modules of a zip file with one loader instance.
    Reinstalling the hook must also leave other finders in ``sys.meta_path`` intact.
    """
    zip_path = tmp_path / "m.zip"
    with zipfile.ZipFile(zip_path, "w") as zip_file:
        for module_file in sorted((_DIR_TYPE_CHECKING_DATA / "zip").glob("*.py")):
            zip_file.write(module_file, module_file.name)
    _run_isolated("hook_shared_loader", str(zip_path))


# a module header for the cases of _TYPE_CHECKING_VIOLATIONS, which start at line 4
_TYPE_CHECKING_HEADER = (
    "import typing\nimport typing as t\nfrom typing import TYPE_CHECKING\n"
)

# uses of TYPE_CHECKING that break the convention, with the line of the violation
_TYPE_CHECKING_VIOLATIONS: dict[str, tuple[str, int]] = {
    "not": ("if not TYPE_CHECKING:\n    pass\n", 4),
    "assignment": ("x = TYPE_CHECKING\n", 4),
    "return": ("def f():\n    return TYPE_CHECKING\n", 5),
    "and": ("x = 1\nif TYPE_CHECKING and x:\n    pass\n", 5),
    "typing_attribute": ("if typing.TYPE_CHECKING:\n    pass\n", 4),
    "alias_attribute": ("if t.TYPE_CHECKING:\n    pass\n", 4),
    "dotted_chain": ("import os.path\nx = os.path.TYPE_CHECKING\n", 5),
    "aliased_import": ("from typing import TYPE_CHECKING as TC\n", 4),
    "typing_extensions_import": (
        "from typing_extensions import TYPE_CHECKING\n",
        4,
    ),
    "elif": ("x = 1\nif TYPE_CHECKING:\n    pass\nelif x:\n    pass\n", 7),
    "match_value": (
        "match 1:\n    case typing.TYPE_CHECKING:\n        pass\n",
        5,
    ),
    "match_class": ("match 1:\n    case TYPE_CHECKING():\n        pass\n", 5),
    "match_guard": (
        "match 1:\n    case 1 if TYPE_CHECKING:\n        pass\n",
        5,
    ),
    "elif_in_function": (
        "def f(x):\n    if TYPE_CHECKING:\n        pass\n    elif x:\n        pass\n",
        7,
    ),
    "elif_else": (
        "x = 1\nif TYPE_CHECKING:\n    pass\nelif x:\n    pass\nelse:\n    pass\n",
        7,
    ),
    "elif_type_checking": (
        "x = 1\nif x:\n    pass\nelif TYPE_CHECKING:\n    pass\n",
        7,
    ),
    "elif_type_checking_in_function": (
        "def f(x):\n    if x:\n        pass\n    elif TYPE_CHECKING:\n        pass\n",
        7,
    ),
    "nested": ("class C:\n    def f(self):\n        x = [TYPE_CHECKING]\n", 6),
}


@pytest.mark.parametrize(
    ("source", "lineno"),
    list(_TYPE_CHECKING_VIOLATIONS.values()),
    ids=list(_TYPE_CHECKING_VIOLATIONS),
)
def test_type_checking_convention(source: str, lineno: int) -> None:
    """
    Test that the hook rejects every use of ``TYPE_CHECKING`` but ``if TYPE_CHECKING:``.

    Such modules compile without the hook, so they would import as usual.
    """
    source = _TYPE_CHECKING_HEADER + source
    compile(source, "m.py", "exec")
    with pytest.raises(SyntaxError, match=r"only 'if TYPE_CHECKING:'") as error:
        _compile_type_checking(source, "m.py")
    assert isinstance(error.value, _TypeCheckingConventionError)
    assert error.value.filename == "m.py"
    assert error.value.lineno == lineno
    assert error.value.text == source.splitlines()[lineno - 1]
    assert f"m.py, line {lineno}:" in error.value.msg


def test_type_checking_convention_all_violations() -> None:
    """
    Test that the error lists all violations of a module, and points to the first.
    """
    source = (
        _TYPE_CHECKING_HEADER
        + "x = TYPE_CHECKING\nif TYPE_CHECKING:\n    y = typing.TYPE_CHECKING\n"
    )
    with pytest.raises(_TypeCheckingConventionError) as error:
        _compile_type_checking(source.encode(), "m.py")
    assert error.value.lineno == 4
    assert [line for line, _, _ in error.value.violations] == [4, 6]
    assert "m.py, line 6: typing.TYPE_CHECKING" in error.value.msg


def test_type_checking_convention_conforming() -> None:
    """
    Test that ``if TYPE_CHECKING:`` blocks at every level are enabled.

    An ``else:`` branch is allowed, also if it only contains an ``if`` statement,
    unlike an ``elif`` branch; it is not executed under the hook.
    """
    source = (
        "from typing import TYPE_CHECKING\n"
        "a = False\n"
        "if TYPE_CHECKING:\n    a = True\n"
        "class C:\n    b = False\n    if TYPE_CHECKING:\n        b = True\n"
        "def f():\n    if TYPE_CHECKING:\n        return True\n    return False\n"
        "if TYPE_CHECKING:\n    if TYPE_CHECKING:\n        c = True\n"
        # else branches, at module level and nested in a function
        "if TYPE_CHECKING:\n    d = 'if'\nelse:\n    d = 'else'\n"
        "def g():\n"
        "    for _ in range(1):\n"
        "        if TYPE_CHECKING:\n            return 'if'\n"
        "        else:\n            return 'else'\n"
        "    return None\n"
        # an else branch with a nested if statement, which is not an elif branch
        "x = True\n"
        "if TYPE_CHECKING:\n    e = 'if'\nelse:\n    if x:\n        e = 'else'\n"
    )
    for hooked in (True, False):
        namespace: dict[str, Any] = {}
        code = (
            _compile_type_checking(source, "m.py")
            if hooked
            else compile(source, "m.py", "exec")
        )
        exec(code, namespace)  # noqa: S102
        expected = "if" if hooked else "else"
        assert namespace["d"] == expected
        assert namespace["g"]() == expected
        assert namespace["e"] == expected
    assert not namespace["TYPE_CHECKING"]

    hooked_namespace: dict[str, Any] = {}
    exec(_compile_type_checking(source, "m.py"), hooked_namespace)  # noqa: S102
    assert hooked_namespace["a"]
    assert hooked_namespace["C"].b
    assert hooked_namespace["f"]()
    assert hooked_namespace["c"]


# the scenarios of the type-checking hook, which run in a fresh interpreter, and the
# modules that they import
_FILE_TYPE_CHECKING_SCENARIOS = Path(__file__).with_name("_type_checking_scenarios.py")
_DIR_TYPE_CHECKING_DATA = Path(__file__).parents[1] / "data" / "type_checking"


def _run_isolated(scenario: str, *args: str) -> None:
    # run a function of module _type_checking_scenarios in a fresh interpreter, and
    # fail with its error output
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-I", _FILE_TYPE_CHECKING_SCENARIOS, scenario, *args],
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


def test_single_module() -> None:
    """
    Test that a module that is not a package can be validated on its own.
    """
    from .all_fixtures.valid import _aliases  # noqa: PLC0415

    validate__all__declarations(_aliases)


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
    assert get_public_alias_name(get_origin(hints["pair"])) == f"{VALID}.Pair"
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


def test_type_alias_type_call() -> None:
    """
    Test that aliases created by calling ``typing.TypeAliasType`` are recognised, too.
    """
    Alias = typing.TypeAliasType("Alias", int)  # noqa: N806, UP040
    assert is_type_alias_type(Alias)


def test_other_type_alias_type() -> None:
    """
    Test that only instances of ``typing.TypeAliasType`` are recognised as type aliases.

    Aliases created with third-party implementations of ``TypeAliasType`` are not;
    this is represented by a stand-in class.
    """

    class TypeAliasType:
        # stand-in for another implementation of TypeAliasType
        def __init__(self, name: str, value: object) -> None:
            self.__name__ = name
            self.__value__ = value
            self.__module__ = __name__

    assert not is_type_alias_type(TypeAliasType("Alias", int))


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


def _raise_import_error(name: str) -> object:
    # module-level __getattr__ of a fake 3rd party module that raises an ImportError
    # for every name it does not define, including __all__, like scikit-learn does
    # for experimental estimators that must be enabled first
    msg = f"{name} must be enabled first"
    raise ImportError(msg)


def test_alias_in_module_raising_on_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Test that names a 3rd party module raises an ImportError for are not exported.
    """
    namespace: dict[str, Any] = {"__name__": "fakealias._impl"}
    exec("type Fake = int\ntype Missing = str", namespace)  # noqa: S102
    fake, missing = namespace["Fake"], namespace["Missing"]

    module = ModuleType("fakealias")
    module.__getattr__ = _raise_import_error  # type: ignore[method-assign]
    module.Fake = fake  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, module.__name__, module)

    assert get_public_alias_name(fake) == "fakealias.Fake"
    assert get_public_alias_name(missing) is None
    assert get_public_aliases("fakealias") == {"Fake": fake}
