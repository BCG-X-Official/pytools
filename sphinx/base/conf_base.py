# Copyright (C) 2019-2026 Boston Consulting Group

"""
Configuration file for the Sphinx documentation builder.

For a full list of options see the documentation:
https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import importlib
import logging
import re
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any

from docutils.nodes import Element, TextElement
from make_util import get_package_version
from packaging import version as pkg_version
from sphinx.addnodes import pending_xref
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment

logging.basicConfig(level=logging.INFO)
_log = logging.getLogger(name=__name__)

# the oldest version of pytools that this configuration works with; it uses the
# Sphinx extensions in pytools.sphinx.util, which are only available since this version
_MIN_PYTOOLS_VERSION = pkg_version.Version("3.1")

# this is the directory that contains all required repos
_dir_conf_base = Path(__file__).absolute().parent
_dir_sphinx = _dir_conf_base.parent
_dir_src = _dir_sphinx.parent / "src"


# noinspection PyShadowingNames
def set_config(
    globals_: dict[str, Any],
    *,
    project: str,
    html_logo: str | None = None,
    intersphinx_mapping: dict[str, tuple[str, str | None]] | None = None,
) -> None:
    """
    Set the project-specific configuration options.

    Sets ``project``, ``version`` and the logos, and extends the intersphinx mapping.
    Then prepares the import of the documented packages: adds the ``src`` folder of
    the project to the python path, checks that pytools is version 3.1 or later, and
    installs the type-checking import hook for pytools and the project. Finally
    copies all public options of this module into ``globals_``, without overwriting
    existing ones.

    :param globals_: the global namespace of the project's ``conf.py``
    :param project: the name of the project, which is also the name of its package in
        folder ``src``
    :param html_logo: the path to the logo for the HTML and LaTeX output, if any
    :param intersphinx_mapping: additional intersphinx mappings, if any
    :raises RuntimeError: if the installed pytools is older than 3.1, or if the
        ``__version__`` of the package cannot be determined
    """
    globals_["project"] = project
    globals_["version"] = str(get_package_version(package_path=_dir_src / project))

    if html_logo:
        globals_["html_logo"] = html_logo
        globals_["latex_logo"] = html_logo

    if intersphinx_mapping:
        _update_intersphinx_mapping(intersphinx_mapping)

    module_path = str(_dir_src)
    if module_path not in sys.path:
        # noinspection PyUnboundLocalVariable
        sys.path.insert(0, module_path)
        _log.info(f"added `{module_path}` to python paths")

    _check_pytools_version()

    _resolve_type_checking_imports(project)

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
    # precedence over any TYPE_CHECKING handling of sphinx_autodoc_typehints, which
    # would only take effect at the start of the build, after the configuration has
    # already imported some of these modules. The package pytools itself is imported
    # before, by the version check and by the import of the hook, so its __init__
    # must not contain "if TYPE_CHECKING:" blocks.
    from pytools._type_checking import install_type_checking_hook  # noqa: PLC0415

    install_type_checking_hook("pytools", project)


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

# warn about every cross-reference that does not resolve; together with the -W option
# of the docs build (see make_base.py), unresolved references fail the build
nitpicky = True

# references that cannot be resolved because the referenced objects are missing from
# the inventories of their packages; keep this list short, and prefer fixing the
# reference
nitpick_ignore = [
    # the type of multiprocessing locks; the Python docs only document the factory
    # function multiprocessing.Lock
    ("py:class", "multiprocessing.synchronize.Lock"),
    # added by sphinx-autodoc-typehints for metaclass methods that override
    # type.__call__ (marked with @override), which the Python docs do not document
    ("py:meth", "builtins.type.__call__"),
]

# -- Options for autodoc / autosummary -------------------------------------------------

# prevent numpydoc from interfering with autosummary
numpydoc_show_class_members = False

# generate autosummary even if no references
autosummary_generate = False

# always overwrite generated auto summaries with newly generated versions
autosummary_generate_overwrite = True

autosummary_imported_members = True

# show the default values of parameters as written in the source code, e.g.,
# "NotFittedError" instead of "<class 'pytools.fit._fit.NotFittedError'>"
autodoc_preserve_defaults = True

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
html_static_path = [p for p in ["_static"] if (_dir_sphinx / "source" / p).is_dir()]
html_logo = str(Path("_static", "gamma_logo.jpg"))

# Class documentation to include docstrings both global to the class, and from __init__
autoclass_content = "both"

# -- End of options section ------------------------------------------------------------


def setup(app: Sphinx) -> None:
    """
    Add event handlers to the Sphinx application object.

    :param app: the Sphinx application object
    """
    _connect_callbacks(app=app)

    _connect_reference_resolvers(app=app)

    _ignore_3rd_party_forward_references()

    _add_custom_css_and_js(app=app)


def _connect_reference_resolvers(app: Sphinx) -> None:
    # resolve references that the Python domain and intersphinx leave unresolved;
    # these handlers run after intersphinx (priority 500)
    app.connect("missing-reference", _resolve_type_parameter, priority=900)
    app.connect("missing-reference", _resolve_class_with_other_role, priority=900)
    app.connect("autodoc-process-signature", _drop_invalid_return_annotation)


def _resolve_type_parameter(
    app: Sphinx,  # noqa: ARG001
    env: BuildEnvironment,  # noqa: ARG001
    node: pending_xref,
    contnode: TextElement,
) -> TextElement | None:
    # A type parameter of a generic class, e.g., T in the type of an attribute of
    # class A[T], is rendered as a reference to a class named after the parameter.
    # Render it as plain text instead, if the class in whose context it appears, or
    # one of its base classes, declares a type parameter of that name.
    if node.get("refdomain") != "py" or node.get("reftype") not in ("class", "obj"):
        return None
    target = node.get("reftarget", "")
    if not target.isidentifier():
        return None
    context_class = _get_context_class(node.get("py:module"), node.get("py:class"))
    for cls in getattr(context_class, "__mro__", ()):
        for attribute in ("__type_params__", "__parameters__"):
            # classes declare their type parameters in a tuple; class type defines
            # descriptors of these names
            type_params = cls.__dict__.get(attribute, ())
            if isinstance(type_params, tuple) and any(
                getattr(param, "__name__", None) == target for param in type_params
            ):
                return contnode
    return None


def _get_context_class(module_name: str | None, class_name: str | None) -> type | None:
    # get the class with the given qualified name in the given module, or None
    if not (module_name and class_name):
        return None
    try:
        obj: object = importlib.import_module(module_name)
    except ImportError:
        return None
    for name in class_name.split("."):
        obj = getattr(obj, name, None)
    return obj if isinstance(obj, type) else None


def _resolve_class_with_other_role(
    app: Sphinx, env: BuildEnvironment, node: pending_xref, contnode: TextElement
) -> Element | None:
    # Some packages document classes with other roles, e.g., numpy documents its
    # scalar types such as numpy.float64 as attributes. Retry an unresolved class
    # reference in the intersphinx inventories with any role of the Python domain.
    if node.get("refdomain") != "py" or node.get("reftype") != "class":
        return None
    from sphinx.ext import intersphinx  # noqa: PLC0415

    retry_node = node.deepcopy()
    retry_node["reftype"] = "obj"
    return intersphinx.missing_reference(app, env, retry_node, contnode)


def _drop_invalid_return_annotation(  # noqa: PLR0917 (arguments of the Sphinx event)
    app: Sphinx,  # noqa: ARG001
    what: str,  # noqa: ARG001
    name: str,  # noqa: ARG001
    obj: object,  # noqa: ARG001
    options: object,  # noqa: ARG001
    signature: str | None,
    return_annotation: str | None,
) -> tuple[str | None, str | None] | None:
    # Autodoc reads the signatures of some built-in methods from the first line of
    # their docstrings, e.g., "D.pop(k[,d]) -> v, remove specified key and return the
    # corresponding value." for dict.pop, so that the return annotation is prose.
    # Drop return annotations that are not Python expressions.
    if not return_annotation:
        return None
    try:
        compile(return_annotation, "<return annotation>", "eval")
    except SyntaxError:
        return signature, None
    return None


def _ignore_3rd_party_forward_references() -> None:
    # Annotations of inherited members of 3rd party classes may refer to names that
    # are only imported when type checking, e.g., "_T_Artist" in matplotlib. We cannot
    # fix these, so we do not report them; we still report unresolvable forward
    # references in the documented packages.
    from pytools._type_checking import _is_hooked_module  # noqa: PLC0415

    class _Filter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            message = record.getMessage()
            if "Cannot resolve forward reference" not in message:
                return True
            match = re.search(r"\(module ([\w.]+)\)", message)
            return match is None or _is_hooked_module(match.group(1))

    # Sphinx counts and reports warnings in filters of its handlers, so ours has to
    # run first
    for handler in logging.getLogger("sphinx").handlers:
        handler.filters.insert(0, _Filter())


def _connect_callbacks(app: Sphinx) -> None:
    # pytools is only importable after set_config() has added the package sources
    # to the python path
    from pytools.sphinx.util import (  # noqa: PLC0415
        AddInheritance,
        CollapseModulePathsInDocstring,
        DocumentTypeAliases,
        IncludeUndocumented3rdPartyMembers,
        RenamePrivateArguments,
        Replace3rdPartyDoc,
        ResolveTypeVariables,
        TrackCurrentClass,
    )

    AddInheritance(collapsible_submodules=intersphinx_collapsible_submodules).connect(
        app=app
    )

    CollapseModulePathsInDocstring(
        collapsible_submodules=intersphinx_collapsible_submodules
    ).connect(app=app, priority=100000)

    Replace3rdPartyDoc().connect(app=app)

    TrackCurrentClass().connect(app=app)

    ResolveTypeVariables().connect(app=app)

    IncludeUndocumented3rdPartyMembers().connect(app=app)

    RenamePrivateArguments().connect(app=app)

    DocumentTypeAliases().connect(app=app)


def _add_custom_css_and_js(app: Sphinx) -> None:
    # add custom css and js files, and copy them to the build/html/_static folder
    # the files are referenced by URLs relative to the _static folder, so their paths
    # use forward slashes on all platforms
    css_rel_paths = [PurePosixPath("css", "gamma.css")]
    js_rel_paths = [PurePosixPath("js", "gamma.js"), PurePosixPath("js", "versions.js")]

    for css in css_rel_paths:
        app.add_css_file(filename=str(css))

    for js in js_rel_paths:
        app.add_js_file(filename=str(js))

    src_root = _dir_sphinx / "base" / "_static"
    dst_html = _dir_sphinx / "build" / "html" / "_static"
    for rel_path in css_rel_paths + js_rel_paths:
        dst_dir = dst_html / rel_path.parent
        dst_dir.mkdir(parents=True, exist_ok=True)
        src_file = src_root / rel_path
        print(f"copying {src_file} to {dst_dir}")
        shutil.copy(src=src_file, dst=dst_dir)
