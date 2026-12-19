# Copyright (C) 2019-2026 Boston Consulting Group

"""
Support for resolving annotations at runtime that refer to type-checking-only imports.

Imports that are used only in annotations are declared in ``if TYPE_CHECKING:``
blocks (ruff rule ``TC003``), so these names are missing at runtime. The Sphinx
documentation and :func:`pytools.api.validate_annotations` resolve all annotations at
runtime, so they need these imports to be executed.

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
    for finder in sys.meta_path:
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
                self._wrap_loader(spec.loader, fullname.partition(".")[0])
                return spec
        return None

    def _wrap_loader(self, loader: Loader | None, root: str) -> None:
        # Loaders that are classes (e.g., the loader of frozen modules) are shared and
        # must not be modified
        if loader is None or isinstance(loader, type):
            return
        exec_module = getattr(loader, "exec_module", None)
        if exec_module is None:
            return

        type_checking = root in self._packages

        def _exec_module(module: ModuleType) -> None:
            previous = typing.TYPE_CHECKING
            typing.TYPE_CHECKING = type_checking  # type: ignore[misc]
            try:
                exec_module(module)
            finally:
                typing.TYPE_CHECKING = previous  # type: ignore[misc]

        loader.exec_module = _exec_module  # type: ignore[method-assign]
