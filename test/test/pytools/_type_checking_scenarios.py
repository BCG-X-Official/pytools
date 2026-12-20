# Copyright (C) 2019-2026 Boston Consulting Group

"""
Scenarios for the tests of the type-checking hook, each run in a fresh interpreter.

The hook only affects modules imported after it is installed, so every scenario runs
in its own interpreter: ``test_all.py`` runs this file as a script, with the name of the
scenario function and its arguments on the command line. A scenario fails with an
assertion error, which ends the interpreter with a traceback.

This module must not import pytools, or any module that imports pytools, at module
level: all pytools imports are inside the scenario functions, after their setup.
"""

import importlib
import sys
import typing
from importlib.machinery import SourceFileLoader

__all__ = [
    "hook_other_package",
    "hook_pytools",
    "hook_shared_loader",
    "hook_syntax",
]


def hook_pytools() -> None:
    """
    Install the hook for pytools, and check pytools and the modules it imports.
    """
    # record every value of typing.TYPE_CHECKING seen by a finder while modules of
    # pytools and of other packages are imported
    flags: list[bool] = []

    class Spy:
        def find_spec(
            self,
            name: str,  # noqa: ARG002 (finder API)
            path: object,  # noqa: ARG002 (finder API)
            target: object = None,  # noqa: ARG002 (finder API)
        ) -> None:
            flags.append(typing.TYPE_CHECKING)

    sys.meta_path.append(Spy())

    from pytools._type_checking import install_type_checking_hook  # noqa: PLC0415

    install_type_checking_hook("pytools")

    # the TYPE_CHECKING blocks of a module of the package are executed
    import pytools.api._missing as m  # noqa: PLC0415

    assert hasattr(m, "Callable")
    assert not vars(m)["TYPE_CHECKING"]

    # the loader is still a SourceFileLoader, and serves the source code
    assert isinstance(m.__loader__, SourceFileLoader)
    source = m.__loader__.get_source(m.__name__)
    assert source is not None
    assert "TYPE_CHECKING" in source

    # modules of other packages, also those imported by pytools, are unaffected
    import json  # noqa: PLC0415

    import pandas as pd  # noqa: PLC0415

    import pytools.sphinx.util  # noqa: F401, PLC0415

    assert type(json.__loader__) is SourceFileLoader
    assert type(pd.__loader__) is SourceFileLoader
    assert not typing.TYPE_CHECKING
    assert not any(flags)
    assert flags


def hook_other_package() -> None:
    """
    Install the hook for another package, and check that pytools is unaffected.
    """
    from pytools._type_checking import install_type_checking_hook  # noqa: PLC0415

    install_type_checking_hook("other")

    import pytools.api._missing as m  # noqa: PLC0415

    assert not hasattr(m, "Callable")


def hook_syntax(package_dir: str) -> None:
    """
    Check that the hook enables ``if TYPE_CHECKING:`` blocks at every level.

    The hook must not write the modified code to the bytecode cache. A package that
    breaks the convention for ``TYPE_CHECKING`` imports as usual unless the hook is
    installed for it, and fails to import otherwise.

    :param package_dir: the directory that contains copies of the packages ``tc_pkg``
        and ``tc_nonconforming``
    """
    sys.path.insert(0, package_dir)

    # populate the bytecode cache with the unmodified code
    m = importlib.import_module("tc_pkg.m")
    assert not m.a
    assert m.branch == "else"
    _unload("tc_pkg")

    from pytools._type_checking import install_type_checking_hook  # noqa: PLC0415

    install_type_checking_hook("tc_pkg")
    m = importlib.import_module("tc_pkg.m")
    assert m.a
    assert m.branch == "if"
    assert m.C.b
    assert m.f()
    assert not m.TYPE_CHECKING

    # a package that is not hooked is not inspected
    nonconforming = importlib.import_module("tc_nonconforming")
    assert nonconforming.running
    assert not nonconforming.checking
    _unload("tc_nonconforming")

    # a hooked package must follow the convention
    install_type_checking_hook("tc_pkg", "tc_nonconforming")
    error: SyntaxError | None = None
    try:
        importlib.import_module("tc_nonconforming")
    except SyntaxError as raised:
        error = raised
    assert error is not None
    assert error.filename is not None
    assert error.filename.endswith("__init__.py")
    assert error.lineno == 12
    assert error.text == "running = not TYPE_CHECKING"
    assert "line 14: typing.TYPE_CHECKING" in error.msg

    # the modified code was not cached
    _unload("tc_pkg")
    install_type_checking_hook()
    m = importlib.import_module("tc_pkg.m")
    assert not m.a
    assert m.branch == "else"
    assert not m.C.b
    assert not m.f()


def hook_shared_loader(zip_path: str) -> None:
    """
    Check that the hook does not modify loaders shared between modules.

    A ``zipimporter`` serves all modules of a zip file with one loader instance.
    Reinstalling the hook must also leave other finders in ``sys.meta_path`` intact.

    :param zip_path: the path of a zip file with modules ``zm_a`` and ``zm_b``
    """
    from pytools._type_checking import install_type_checking_hook  # noqa: PLC0415

    sys.path.insert(0, zip_path)
    n_finders = len(sys.meta_path)
    install_type_checking_hook("zm_a")
    install_type_checking_hook("zm_a")
    assert len(sys.meta_path) == n_finders + 1

    zm_a = importlib.import_module("zm_a")
    zm_b = importlib.import_module("zm_b")
    assert zm_a.flag
    assert zm_a.f()
    assert not zm_b.flag
    assert not typing.TYPE_CHECKING
    # the wrapper of the hook around the shared zipimporter
    wrapper: typing.Any = zm_a.__loader__
    assert "exec_module" not in vars(wrapper._loader)  # noqa: SLF001

    # the loaders of modules of other packages are not replaced
    assert zm_b.__loader__ is wrapper._loader  # noqa: SLF001


def _unload(package: str) -> None:
    # remove a package and its modules from the module cache
    for name in [n for n in sys.modules if n.partition(".")[0] == package]:
        del sys.modules[name]


def _main(scenario: str, *args: str) -> None:
    # run the scenario of the given name with the given arguments
    if scenario not in __all__:
        msg = f"unknown scenario: {scenario}"
        raise ValueError(msg)
    globals()[scenario](*args)


if __name__ == "__main__":
    _main(*sys.argv[1:])
