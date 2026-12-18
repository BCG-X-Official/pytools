# Copyright (C) 2019-2026 Boston Consulting Group

"""
Configuration file for the Sphinx documentation builder.

For a full list of options see the documentation:
https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import functools
import logging
import os
import shutil
import sys
from typing import Any

from make_util import get_package_version
from packaging import version as pkg_version
from sphinx.application import Sphinx

logging.basicConfig(level=logging.INFO)
_log = logging.getLogger(name=__name__)

# the oldest version of pytools that this configuration works with; it uses the
# Sphinx extensions in pytools.sphinx.util, which are only available since this version
_MIN_PYTOOLS_VERSION = pkg_version.Version("3.1")

# this is the directory that contains all required repos
_dir_conf_base = os.path.dirname(os.path.abspath(__file__))
_dir_sphinx = os.path.dirname(_dir_conf_base)
_dir_src = os.path.join(os.path.dirname(_dir_sphinx), "src")


# noinspection PyShadowingNames
def set_config(
    globals_: dict[str, Any],
    *,
    project: str,
    html_logo: str | None = None,
    intersphinx_mapping: dict[str, tuple[str, str | None]] | None = None,
) -> None:
    """
    Add required modules to the python path, and set custom configuration options.
    """
    globals_["project"] = project
    globals_["version"] = str(
        get_package_version(package_path=os.path.join(_dir_src, project))
    )

    if html_logo:
        globals_["html_logo"] = html_logo
        globals_["latex_logo"] = html_logo

    if intersphinx_mapping:
        _update_intersphinx_mapping(intersphinx_mapping)

    module_path = _dir_src
    if module_path not in sys.path:
        # noinspection PyUnboundLocalVariable
        sys.path.insert(0, module_path)
        _log.info(f"added `{module_path}` to python paths")

    _check_pytools_version()

    _resolve_type_checking_imports(project)

    _document_type_aliases(globals_)

    # Update global variables
    globals_.update(
        (k, v) for k, v in globals().items() if not (k.startswith("_") or k in globals_)
    )


def _update_intersphinx_mapping(mapping: dict[str, tuple[str, str | None]]) -> None:
    intersphinx_mapping.update(mapping)


def _check_pytools_version() -> None:
    # pytools is only importable after set_config() has added the package sources
    # to the python path
    import pytools  # noqa: PLC0415

    # compare the release segment only, so that pre-releases of the minimum version,
    # e.g., 3.1rc0, are accepted
    installed = pkg_version.Version(pytools.__version__)
    if installed.release < _MIN_PYTOOLS_VERSION.release:
        msg = (
            f"building the documentation requires pytools {_MIN_PYTOOLS_VERSION} or "
            f"later, but version {installed} is installed"
        )
        raise RuntimeError(msg)


def _resolve_type_checking_imports(project: str) -> None:
    # Imports used only in annotations are declared in "if TYPE_CHECKING:" blocks, but
    # the documentation resolves all type hints at runtime. Execute these blocks for
    # pytools and the documented project, but not for third-party packages. This must
    # happen before the first module of these packages is imported, and takes
    # precedence over sphinx_autodoc_typehints.set_type_checking_flag, which only takes
    # effect at the start of the build, after the configuration has already imported
    # some of these modules.
    from pytools._type_checking import install_type_checking_hook  # noqa: PLC0415

    install_type_checking_hook("pytools", project)


def _document_type_aliases(globals_: dict[str, Any]) -> None:
    # Refer to the type aliases exported by the package by name in type hints, instead
    # of expanding them, and format unions using the pipe operator
    from pytools.sphinx.util import format_type_hint  # noqa: PLC0415

    # Sphinx cannot cache configuration values that are functions, so we wrap the
    # formatter in a partial object
    globals_["typehints_formatter"] = functools.partial(format_type_hint)


_log.info(f"sys.path = {sys.path}")

# -- Project information -----------------------------------------------------

# Sphinx requires this exact variable name, so we must shadow the builtin
copyright = "2026, Boston Consulting Group (BCG)"  # noqa: A001
author = "FACET Team"

# -- General configuration ---------------------------------------------------

# Add any Sphinx extension module names here, as strings. They can be
# extensions coming with Sphinx (named 'sphinx.ext.*') or your custom
# ones.
extensions = [
    "nbsphinx",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.mathjax",
    "sphinx.ext.intersphinx",
    "sphinx.ext.viewcode",
    "sphinx_autodoc_typehints",
]

# -- Options for autodoc / autosummary -------------------------------------------------

# prevent numpydoc from interfering with autosummary
numpydoc_show_class_members = False

# generate autosummary even if no references
autosummary_generate = False

# always overwrite generated auto summaries with newly generated versions
autosummary_generate_overwrite = True

autosummary_imported_members = True

autodoc_default_options = {
    "ignore-module-all": False,
    "inherited-members": True,
    "imported-members": False,
    "show-inheritance": False,
    "member-order": "groupwise",
}

nbsphinx_allow_errors = True

# add intersphinx mapping
intersphinx_mapping: dict[str, tuple[str, str | None]] = {
    "joblib": ("https://joblib.readthedocs.io/en/latest", None),
    "matplotlib": ("https://matplotlib.org/stable", None),
    "mypy": ("https://mypy.readthedocs.io/en/latest/", None),
    "numpy": ("https://numpy.org/doc/stable", None),
    "pandas": ("https://pandas.pydata.org/pandas-docs/stable", None),
    "python": ("https://docs.python.org/3", None),
    "scipy": ("https://docs.scipy.org/doc/scipy", None),
    "sphinx": ("https://www.sphinx-doc.org/en/master", None),
}

intersphinx_collapsible_submodules = {
    "pandas.core.frame": "pandas",
    "pandas.core.series": "pandas",
    "pandas.core.indexes.base": "pandas",
    "pandas.core.indexes.multi": "pandas",
}

# Add any paths that contain templates here, relative to this directory.
templates_path = ["_templates"]

source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path.
exclude_patterns = ["*/.ipynb_checkpoints/*"]

# -- Options for sphinx_autodoc_typehints ----------------------------------------------
set_type_checking_flag = False
typehints_fully_qualified = False
always_document_param_types = False
autodoc_typehints_format = "short"

# -- Options for Math output -----------------------------------------------------------

imgmath_image_format = "svg"
imgmath_use_preview = True

# -- Options for HTML output -------------------------------------------------

# The theme to use for HTML and HTML Help pages.  See the documentation for
# a list of builtin themes.
#
html_theme = "pydata_sphinx_theme"

html_theme_options = {
    "navigation_depth": 4,
    # Omit the `theme-switcher` since we don't support dark mode
    # (as of pydata theme 0.9):
    "navbar_end": ["navbar-icon-links"],
}

# Set the default mode to "light" instead of "auto" (as of pydata theme 0.9):
html_context = {"default_mode": "light"}


# Add any paths that contain custom static files (such as style sheets) here,
# relative to this directory. They are copied after the builtin static files,
# so a file named "default.css" will overwrite the builtin "default.css".
# only reference the project's own static folder if it exists
html_static_path = [
    p for p in ["_static"] if os.path.isdir(os.path.join(_dir_sphinx, "source", p))
]
html_logo = os.path.join("_static", "gamma_logo.jpg")

# Class documentation to include docstrings both global to the class, and from __init__
autoclass_content = "both"

# -- End of options section ------------------------------------------------------------


def setup(app: Sphinx) -> None:
    """
    Add event handlers to the Sphinx application object.

    :param app: the Sphinx application object
    """
    _connect_callbacks(app=app)

    _add_custom_css_and_js(app=app)


def _connect_callbacks(app: Sphinx) -> None:
    # pytools is only importable after set_config() has added the package sources
    # to the python path
    from pytools.sphinx.util import (  # noqa: PLC0415
        AddInheritance,
        CollapseModulePathsInDocstring,
        CollapseModulePathsInSignature,
        CollapseModulePathsInXRef,
        DocumentTypeAliases,
        RenamePrivateArguments,
        Replace3rdPartyDoc,
        ResolveTypeVariables,
        SkipIndirectImports,
        TrackCurrentClass,
        UpdateForwardReferences,
    )

    AddInheritance(collapsible_submodules=intersphinx_collapsible_submodules).connect(
        app=app
    )

    CollapseModulePathsInDocstring(
        collapsible_submodules=intersphinx_collapsible_submodules
    ).connect(app=app, priority=100000)

    CollapseModulePathsInSignature(
        collapsible_submodules=intersphinx_collapsible_submodules
    ).connect(app=app, priority=100000)

    SkipIndirectImports().connect(app=app)

    Replace3rdPartyDoc().connect(app=app)

    TrackCurrentClass().connect(app=app)

    ResolveTypeVariables().connect(app=app)

    CollapseModulePathsInXRef(
        collapsible_submodules=intersphinx_collapsible_submodules
    ).connect(app=app)

    RenamePrivateArguments().connect(app=app)

    DocumentTypeAliases().connect(app=app)

    UpdateForwardReferences().connect(app=app)


def _add_custom_css_and_js(app: Sphinx) -> None:
    # add custom css and js files, and copy them to the build/html/_static folder
    css_rel_paths = [os.path.join("css", "gamma.css")]
    js_rel_paths = [os.path.join("js", "gamma.js"), os.path.join("js", "versions.js")]

    for css in css_rel_paths:
        app.add_css_file(filename=css)

    for js in js_rel_paths:
        app.add_js_file(filename=js)

    src_root = os.path.join(_dir_sphinx, "base", "_static")
    dst_html = os.path.join(_dir_sphinx, "build", "html", "_static")
    for rel_path in css_rel_paths + js_rel_paths:
        dst_dir = os.path.join(dst_html, os.path.dirname(rel_path))
        os.makedirs(dst_dir, exist_ok=True)
        src_file = os.path.join(src_root, rel_path)
        print(f"copying {src_file} to {dst_dir}")
        shutil.copy(src=src_file, dst=dst_dir)
