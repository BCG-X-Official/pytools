# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test that the docstrings of all public modules build in Sphinx without warnings.

The build runs in nitpicky mode, so that every cross-reference (e.g.,
``:class:`.Foo```) must resolve. It is offline: intersphinx is not used, so a
reference to a third-party or standard library object counts as resolved if the
referenced object can be imported.
"""

from __future__ import annotations

import builtins
import importlib
import io
import logging
import pkgutil
import re
import sys
import textwrap
from typing import TYPE_CHECKING

from sphinx.application import Sphinx

import pytools

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger(__name__)

# Sphinx configuration of the test build: document all public members of the
# public packages, without type hints (these are resolved by the Sphinx
# extensions of the full docs build) and without inherited members
_CONF_PY = textwrap.dedent("""
    project = "pytools"
    extensions = ["sphinx.ext.autodoc"]
    nitpicky = True
    autodoc_typehints = "none"
    autodoc_default_options = {
        "members": True,
        "undoc-members": True,
        "imported-members": True,
    }


    def _skip_foreign_members(app, what, name, obj, skip, options):
        # skip members of packages that are imported from outside pytools
        if what == "module":
            module = getattr(obj, "__module__", None)
            if isinstance(module, str) and not module.startswith("pytools"):
                return True
        return None


    def setup(app):
        app.connect("autodoc-skip-member", _skip_foreign_members)
    """)

# top-level packages that the docs build links to, besides the standard library:
# pytools itself and the packages in the intersphinx mapping of the docs build,
# defined in the shared Sphinx configuration in folder sphinx/base
_LINKABLE_PACKAGES = {
    "joblib",
    "matplotlib",
    "mypy",
    "numpy",
    "pandas",
    "pytools",
    "scipy",
    "sphinx",
}

# Sphinx may color its warnings with ANSI escape sequences
_RE_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")

_RE_MISSING_REFERENCE = re.compile(
    r"WARNING: py:\w+ reference target not found: (?P<target>.+?)(?: \[ref\.\w+\])?$"
)


def test_doc_links(tmp_path: Path) -> None:
    """
    Test that the docstrings of all public modules build in nitpicky mode.

    Fails on any Sphinx warning, except unresolved references to objects outside
    pytools that the full docs build links to via intersphinx.
    """
    src_dir = tmp_path / "source"
    src_dir.mkdir()
    (src_dir / "conf.py").write_text(_CONF_PY)
    (src_dir / "index.rst").write_text(
        "API\n===\n\n"
        + "".join(f".. automodule:: {module}\n\n" for module in _public_packages())
    )

    warnings = io.StringIO()
    app = Sphinx(
        srcdir=str(src_dir),
        confdir=str(src_dir),
        outdir=str(tmp_path / "build"),
        doctreedir=str(tmp_path / "doctrees"),
        buildername="dummy",
        status=None,
        warning=warnings,
        freshenv=True,
    )
    app.build()

    problems: list[str] = []
    for line in _RE_ANSI_ESCAPE.sub("", warnings.getvalue()).splitlines():
        if "WARNING" not in line and "ERROR" not in line:
            # continuation lines of a multi-line message
            continue
        match = _RE_MISSING_REFERENCE.search(line)
        if match and _is_importable(match["target"]):
            continue
        problems.append(line)

    assert not problems, (
        f"{len(problems)} Sphinx warnings in docstrings:\n" + "\n".join(problems)
    )


def _public_packages() -> list[str]:
    # all packages and modules of pytools without a private component in their name
    return [
        "pytools",
        *sorted(
            module.name
            for module in pkgutil.walk_packages(pytools.__path__, prefix="pytools.")
            if not any(part.startswith("_") for part in module.name.split("."))
        ),
    ]


def _is_importable(target: str) -> bool:
    # check whether the target is the fully qualified name of an existing object
    # that the docs build can link to: an object of pytools, of the standard
    # library, or of a package in the intersphinx mapping of the docs build
    if target.startswith("."):
        # relative references are only resolved by Sphinx
        return False
    if hasattr(builtins, target):
        return True

    parts = target.split(".")
    if parts[0] not in _LINKABLE_PACKAGES and parts[0] not in sys.stdlib_module_names:
        return False
    for n_module_parts in range(len(parts), 0, -1):
        try:
            obj: object = importlib.import_module(".".join(parts[:n_module_parts]))
        except ImportError:
            continue
        try:
            for attribute in parts[n_module_parts:]:
                obj = getattr(obj, attribute)
        except AttributeError:
            return False
        return True

    return False
