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
the effect to the modules of the given packages.

This module is deliberately independent of the rest of pytools, and has to be imported
and called before any other module of the packages is imported.
"""

from __future__ import annotations

import sys
import typing
from importlib.abc import Loader, MetaPathFinder
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from importlib.machinery import ModuleSpec
    from types import ModuleType

__all__ = [
    "install_type_checking_hook",
]


def install_type_checking_hook(*packages: str) -> None:
    """
    Make ``typing.TYPE_CHECKING`` true while the modules of the given packages execute.

    Affects only modules imported after this call. Everything else, including modules
    imported by the given packages, sees ``typing.TYPE_CHECKING`` as ``False``.

    Calling this function repeatedly has no effect on the hook, but replaces the
    packages it applies to.

    :param packages: the names of the root packages to apply the hook to
    """
    for finder in list(sys.meta_path):
        if isinstance(finder, _TypeCheckingFinder):
            sys.meta_path.remove(finder)
    sys.meta_path.insert(0, _TypeCheckingFinder(frozenset(packages)))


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
    A finder that delegates to the other finders, and wraps the loader of each module.
    """

    def __init__(self, packages: frozenset[str]) -> None:
        self._packages = packages

    def find_spec(
        self,
        fullname: str,
        path: typing.Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        for finder in sys.meta_path:
            if finder is self:
                continue
            find_spec = getattr(finder, "find_spec", None)
            if find_spec is None:
                continue
            spec: ModuleSpec | None = find_spec(fullname, path, target)
            if spec is not None:
                self._wrap_loader(spec, fullname.partition(".")[0])
                return spec
        return None

    def _wrap_loader(self, spec: ModuleSpec, root: str) -> None:
        # Replace the loader of this spec by a wrapper. The original loader is never
        # modified, since some finders share one loader instance between modules (e.g.,
        # zipimporter), and loaders that are classes (e.g., the loader of frozen
        # modules) are shared globally.
        loader = spec.loader
        if (
            loader is None
            or isinstance(loader, type)
            or not hasattr(loader, "exec_module")
        ):
            return
        spec.loader = _TypeCheckingLoader(loader, type_checking=root in self._packages)


class _TypeCheckingLoader(Loader):
    """
    Wrap a loader to set ``typing.TYPE_CHECKING`` while a module executes.

    Everything else is delegated to the wrapped loader.
    """

    def __init__(self, loader: Loader, *, type_checking: bool) -> None:
        self._loader = loader
        self._type_checking = type_checking

    def __getattr__(self, name: str) -> object:
        # delegate optional loader methods such as get_source or get_resource_reader
        return getattr(self._loader, name)

    def create_module(self, spec: ModuleSpec) -> ModuleType | None:
        return self._loader.create_module(spec)

    def exec_module(self, module: ModuleType) -> None:
        previous = typing.TYPE_CHECKING
        typing.TYPE_CHECKING = self._type_checking  # type: ignore[misc]
        try:
            self._loader.exec_module(module)
        finally:
            typing.TYPE_CHECKING = previous  # type: ignore[misc]
