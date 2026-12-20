# Copyright (C) 2019-2026 Boston Consulting Group

"""
Support for resolving annotations at runtime that refer to type-checking-only imports.

Imports that are used only in annotations are declared in ``if TYPE_CHECKING:``
blocks (ruff rule ``TC003``), so these names are missing at runtime. The Sphinx
documentation resolves all annotations at runtime, so it needs these imports to be
executed.

Setting :data:`typing.TYPE_CHECKING` to ``True`` globally is not an option, since the
type-checking blocks of third-party packages would be executed, too, and some of these
fail at runtime. The import hook installed by :func:`install_type_checking_hook` limits
the effect to the modules of the given packages: it compiles their source code with
every reference to ``TYPE_CHECKING`` replaced by ``True``, see
:func:`install_type_checking_hook`. It never changes
:data:`typing.TYPE_CHECKING`, so it does not affect other modules, nor other threads,
and leaves the loaders of all other modules untouched.

This module is deliberately independent of the rest of pytools, and has to be imported
and called before any other module of the packages is imported.
"""

from __future__ import annotations

import ast
import sys
import warnings
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import SourceFileLoader
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from importlib.machinery import ModuleSpec
    from types import CodeType, ModuleType

__all__ = [
    "install_type_checking_hook",
]


def install_type_checking_hook(*packages: str) -> None:
    """
    Execute the ``if TYPE_CHECKING:`` blocks of the modules of the given packages.

    Modules of the given packages are compiled from their source code with every read
    of ``TYPE_CHECKING`` replaced by ``True``. This covers

    - the name ``TYPE_CHECKING``,
    - any name bound by ``from typing import TYPE_CHECKING as <name>`` or
      ``from typing_extensions import TYPE_CHECKING as <name>`` anywhere in the module,
      in any scope (the replacement does not track scopes, so the name is replaced in
      every scope of the module), and
    - any attribute ``TYPE_CHECKING`` of an expression, e.g.,
      ``typing.TYPE_CHECKING``, ``t.TYPE_CHECKING`` or ``a.b.TYPE_CHECKING``.

    :data:`typing.TYPE_CHECKING` itself is not changed, so all other modules, including
    the modules imported by the given packages, are not affected.

    Affects only modules imported after this call. A module that cannot be compiled
    from its source code, e.g., because only its bytecode is available, is imported
    as usual, with a warning.

    Calling this function repeatedly has no effect on the hook, but replaces the
    packages it applies to.

    :param packages: the names of the root packages to apply the hook to
    """
    for finder in list(sys.meta_path):
        if isinstance(finder, _TypeCheckingFinder):
            sys.meta_path.remove(finder)
    sys.meta_path.insert(0, _TypeCheckingFinder(frozenset(packages)))


def _is_hook_installed() -> bool:
    # check whether the type-checking hook is installed, for any packages
    return any(isinstance(finder, _TypeCheckingFinder) for finder in sys.meta_path)


def _is_hooked_module(module_name: str) -> bool:
    # check whether the type-checking hook applies to the given module, i.e., whether it
    # belongs to one of the packages the hook is installed for
    root = module_name.partition(".")[0]
    return any(
        isinstance(finder, _TypeCheckingFinder) and root in finder._packages  # noqa: SLF001
        for finder in sys.meta_path
    )


class _TypeCheckingFinder(MetaPathFinder):
    """
    Find modules of the hooked packages, with loaders that enable type checking.

    Delegates to the other finders, and replaces the loaders they return.
    """

    def __init__(self, packages: frozenset[str]) -> None:
        self._packages = packages

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        if fullname.partition(".")[0] not in self._packages:
            # let the other finders handle modules of all other packages
            return None
        for finder in sys.meta_path:
            if finder is self:
                continue
            find_spec = getattr(finder, "find_spec", None)
            if find_spec is None:
                continue
            spec: ModuleSpec | None = find_spec(fullname, path, target)
            if spec is not None:
                _replace_loader(spec)
                return spec
        return None


def _replace_loader(spec: ModuleSpec) -> None:
    # Replace the loader of this spec by one that compiles the module with the
    # type-checking blocks enabled. The original loader is never modified, since some
    # finders share one loader instance between modules (e.g., zipimporter), and
    # loaders that are classes (e.g., the loader of frozen modules) are shared
    # globally.
    loader = spec.loader
    if loader is None:
        # a namespace package: there is no code to execute
        return
    if type(loader) is SourceFileLoader:
        # the common case: a module from a source file. The replacement is an instance
        # of SourceFileLoader, too, and supports all its methods
        spec.loader = _TypeCheckingSourceFileLoader(loader.name, loader.path)
    elif not isinstance(loader, type) and callable(getattr(loader, "get_source", None)):
        # any other loader that provides the source code, e.g., zipimporter
        spec.loader = _TypeCheckingLoader(loader)
    else:
        warnings.warn(
            f"cannot enable the TYPE_CHECKING blocks of module {spec.name}: its "
            f"loader {loader!r} does not provide the source code",
            stacklevel=2,
        )


def _compile_type_checking(source: str | bytes, path: str) -> CodeType:
    # compile the source code of a module with TYPE_CHECKING replaced by True
    tree = ast.parse(source, filename=path)
    tree = _EnableTypeChecking(_type_checking_names(tree)).visit(tree)
    return compile(ast.fix_missing_locations(tree), path, "exec", dont_inherit=True)


#: Modules that define ``TYPE_CHECKING``, which may be imported under another name.
_TYPE_CHECKING_MODULES = frozenset({"typing", "typing_extensions"})


def _type_checking_names(tree: ast.AST) -> frozenset[str]:
    # get the names that refer to TYPE_CHECKING in a module: the name itself, and any
    # name that it is imported as, in any scope of the module
    return frozenset(
        {
            "TYPE_CHECKING",
            *(
                alias.asname
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module in _TYPE_CHECKING_MODULES
                for alias in node.names
                if alias.name == "TYPE_CHECKING" and alias.asname is not None
            ),
        }
    )


class _EnableTypeChecking(ast.NodeTransformer):
    """
    Replace every read of ``TYPE_CHECKING`` by ``True``.

    Replaces the given names that refer to ``TYPE_CHECKING``, and every attribute
    ``TYPE_CHECKING`` of an expression, e.g., ``typing.TYPE_CHECKING`` or
    ``a.b.TYPE_CHECKING``.
    """

    def __init__(self, names: frozenset[str]) -> None:
        self._names = names

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in self._names and isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.Constant(value=True), node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if node.attr == "TYPE_CHECKING" and isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.Constant(value=True), node)
        return self.generic_visit(node)


class _TypeCheckingSourceFileLoader(SourceFileLoader):
    """
    A source file loader that enables the type-checking blocks of the module.

    Bypasses the bytecode cache, which must neither serve nor store the modified code.
    """

    def get_code(self, fullname: str) -> CodeType:
        path = self.get_filename(fullname)
        return _compile_type_checking(self.get_data(path), path)


class _TypeCheckingLoader(Loader):
    """
    Wrap a loader that provides source code, to enable the type-checking blocks.

    Everything else is delegated to the wrapped loader.
    """

    def __init__(self, loader: Loader) -> None:
        self._loader = loader

    def __getattr__(self, name: str) -> object:
        # delegate optional loader methods such as get_source or get_resource_reader
        return getattr(self._loader, name)

    def create_module(self, spec: ModuleSpec) -> ModuleType | None:
        return self._loader.create_module(spec)

    def exec_module(self, module: ModuleType) -> None:
        source: str | None = self._loader.get_source(  # type: ignore[attr-defined]
            module.__name__
        )
        if source is None:
            warnings.warn(
                f"cannot enable the TYPE_CHECKING blocks of module {module.__name__}: "
                "its source code is not available",
                stacklevel=2,
            )
            self._loader.exec_module(module)
            return
        path = getattr(module.__spec__, "origin", None) or f"<{module.__name__}>"
        exec(_compile_type_checking(source, path), module.__dict__)  # noqa: S102
