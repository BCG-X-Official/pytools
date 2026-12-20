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
the test of every ``if TYPE_CHECKING:`` statement replaced by ``True``. It never
changes :data:`typing.TYPE_CHECKING`, so it does not affect other modules, nor other
threads, and leaves the loaders of all other modules untouched.

Modules of the hooked packages must follow a strict convention, which the hook
enforces; see :func:`install_type_checking_hook`.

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

    Modules of the given packages are compiled from their source code with the test of
    every ``if TYPE_CHECKING:`` statement replaced by ``True``.
    :data:`typing.TYPE_CHECKING` itself is not changed, so all other modules, including
    the modules imported by the given packages, are not affected.

    The modules of the given packages must follow this convention:

    - ``TYPE_CHECKING`` is imported with ``from typing import TYPE_CHECKING``, without
      an alias, and
    - it is only used as the test of ``if TYPE_CHECKING:`` statements, at any level
      (module, class or function body), without ``elif`` branches. An ``else:``
      branch is allowed: like a type checker, the hook only considers the ``if``
      branch, so the ``else`` branch is not executed under the hook. This suits,
      e.g., an import of an optional package that type checkers and the
      documentation need, with a fallback at runtime.

    Any other use, e.g., ``not TYPE_CHECKING``, ``typing.TYPE_CHECKING``, an import
    under another name, an ``if TYPE_CHECKING:`` statement with an ``elif`` branch, or
    an ``elif TYPE_CHECKING:`` branch, makes the import of the module fail with a
    :class:`SyntaxError` that points to the first violation and lists all others.
    Modules of other packages are not inspected.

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
    # compile the source code of a module with the tests of its "if TYPE_CHECKING:"
    # statements replaced by True, after checking that the module follows the
    # convention for TYPE_CHECKING
    tree = ast.parse(source, filename=path)
    transformer = _EnableTypeChecking()
    tree = transformer.visit(tree)
    if transformer.violations:
        text = (
            source.decode("utf-8", errors="replace")
            if isinstance(source, bytes)
            else source
        )
        raise _TypeCheckingConventionError(path, text, transformer.violations)
    return compile(ast.fix_missing_locations(tree), path, "exec", dont_inherit=True)


class _TypeCheckingConventionError(SyntaxError):
    """
    A module of a hooked package breaks the convention for ``TYPE_CHECKING``.

    A :class:`SyntaxError`, so that tracebacks show the file, line and source code of
    the first violation; the message lists all violations of the module.
    """

    def __init__(
        self, path: str, source: str, violations: list[tuple[int, int, str]]
    ) -> None:
        lines = source.splitlines()
        lineno, offset, _ = violations[0]
        details = "\n".join(
            f"  {path}, line {line}: {description}"
            for line, _, description in violations
        )
        message = (
            "only 'if TYPE_CHECKING:' statements, with the bare name TYPE_CHECKING "
            "imported by 'from typing import TYPE_CHECKING' and without 'elif' "
            "branches ('else' is allowed), are supported in modules of packages "
            "with the type-checking hook installed; change the code to follow this "
            f"convention:\n{details}"
        )
        text = lines[lineno - 1] if 0 < lineno <= len(lines) else None
        super().__init__(message, (path, lineno, offset + 1, text))
        #: the line numbers and descriptions of all violations
        self.violations = violations


def _is_type_checking_name(node: ast.expr) -> bool:
    # check whether an expression is the bare name TYPE_CHECKING
    return isinstance(node, ast.Name) and node.id == "TYPE_CHECKING"


def _is_elif(node: ast.If) -> bool:
    # Check whether an if statement has an elif branch. The parser represents an elif
    # branch as an else branch with a single, nested if statement, which starts at the
    # "elif" keyword, i.e., in the column of the "if" keyword of the enclosing
    # statement. The statements of an "else:" branch are always indented further, or
    # follow the colon on the same line.
    orelse = node.orelse
    return (
        len(orelse) == 1
        and isinstance(orelse[0], ast.If)
        and orelse[0].col_offset == node.col_offset
    )


class _EnableTypeChecking(ast.NodeTransformer):
    """
    Replace the test of every ``if TYPE_CHECKING:`` statement by ``True``.

    Records every other use of ``TYPE_CHECKING`` as a violation of the convention.
    """

    def __init__(self) -> None:
        #: the line, column and description of each violation
        self.violations: list[tuple[int, int, str]] = []

    def _violation(self, node: ast.expr | ast.stmt, description: str) -> None:
        self.violations.append((node.lineno, node.col_offset, description))

    def visit_If(self, node: ast.If) -> ast.AST:
        test = node.test
        if not _is_type_checking_name(test):
            elif_branch = node.orelse[0] if _is_elif(node) else None
            if isinstance(elif_branch, ast.If) and _is_type_checking_name(
                elif_branch.test
            ):
                # the nested if statement of the elif branch is visited below, and
                # would otherwise pass as an "if TYPE_CHECKING:" statement
                self._violation(elif_branch, "'elif TYPE_CHECKING:'")
            return self.generic_visit(node)
        if _is_elif(node):
            self._violation(node.orelse[0], "'if TYPE_CHECKING:' with an 'elif' branch")
        node.test = ast.copy_location(ast.Constant(value=True), test)
        for name in ("body", "orelse"):
            setattr(node, name, [self.visit(stmt) for stmt in getattr(node, name)])
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id == "TYPE_CHECKING" and isinstance(node.ctx, ast.Load):
            self._violation(
                node, "TYPE_CHECKING outside of an 'if TYPE_CHECKING:' test"
            )
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if node.attr == "TYPE_CHECKING":
            self._violation(node, f"{ast.unparse(node)} instead of TYPE_CHECKING")
        return self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST:
        for alias in node.names:
            if alias.name != "TYPE_CHECKING":
                continue
            if node.module != "typing" or node.level:
                self._violation(
                    node,
                    "TYPE_CHECKING imported from a module other than typing",
                )
            elif alias.asname is not None:
                self._violation(
                    node,
                    f"TYPE_CHECKING imported as {alias.asname}",
                )
        return node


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
