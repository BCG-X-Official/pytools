# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the build scripts shared with sklearndf and facet.

The scripts are ``make.py`` and the files in ``sphinx/base``. They use
:mod:`pathlib` internally, but must pass paths on as strings wherever they flow into
environment variables, ``sys.path``, subprocess arguments and Sphinx configuration
values, as the other projects and tools rely on these being strings.
"""

import importlib
import importlib.util
import io
import os
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest
from packaging.version import Version

import pytools

DIR_REPO_ROOT = Path(__file__).absolute().parent.parent.parent
DIR_SPHINX_BASE = DIR_REPO_ROOT / "sphinx" / "base"

# the modules defined by the build scripts, which tests import from the repository
BUILD_SCRIPT_MODULES = ("make", "make_base", "make_util", "conf_base")

# the environment variables that make.py sets
MAKE_ENVIRONMENT_VARIABLES = (
    "FACET_PATH",
    "FACET_PATH_URI",
    "FACET_BUILD_PROJ_VERSION",
    "FACET_NO_BINARY",
    "FACET_PYTHON_EXECUTABLE",
    "FACET_V_PYTHON",
    "CONDA_BLD_PATH",
)

# the project created for the tests of make.py
PROJECT = "proj"
PROJECT_DIST_NAME = "gamma-proj"
PROJECT_VERSION = "1.0.0"


def _isolate_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    # undo the changes the build scripts make to sys.path, and unload the modules
    # they define before and after the test, so that each test imports them afresh
    monkeypatch.setattr(sys, "path", sys.path.copy())
    for name in (*BUILD_SCRIPT_MODULES, "toml"):
        # set each module before deleting it, so that monkeypatch also removes the
        # modules imported during the test once the test is done
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
        monkeypatch.delitem(sys.modules, name)


def _unset_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    # set each variable before deleting it, so that monkeypatch removes the values
    # the build scripts assign to it once the test is done
    for name in MAKE_ENVIRONMENT_VARIABLES:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


def _write_package(package_dir: Path, version: str) -> Path:
    package_dir.mkdir(parents=True)
    (package_dir / "__init__.py").write_text(f'__version__ = "{version}"\n')
    return package_dir


@pytest.fixture
def make_util(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """
    Import ``sphinx/base/make_util.py``.
    """
    _isolate_imports(monkeypatch)
    sys.path.insert(0, str(DIR_SPHINX_BASE))
    return importlib.import_module("make_util")


@pytest.fixture
def make_base(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """
    Import ``sphinx/base/make_base.py``, which reads the version of pytools.
    """
    _isolate_imports(monkeypatch)
    sys.path.insert(0, str(DIR_SPHINX_BASE))
    return importlib.import_module("make_base")


@pytest.fixture
def projects_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    Create a projects root folder holding project ``proj``.

    Points environment variable ``FACET_PATH`` to the new folder.
    """
    _unset_environment_variables(monkeypatch)

    root = tmp_path / "projects"
    project_dir = root / PROJECT
    _write_package(project_dir / "src" / PROJECT, PROJECT_VERSION)
    (project_dir / "condabuild").mkdir()
    (project_dir / "pyproject.toml").write_text(
        f'[tool.flit.metadata]\ndist-name = "{PROJECT_DIST_NAME}"\n'
    )
    (project_dir / "tox.ini").write_text(
        "[testenv:py3-custom-deps]\n"
        "deps =\n"
        "    numpy{env:FACET_V_NUMPY}\n"
        "    pandas{env:FACET_V_PANDAS}\n"
    )
    # a file in the projects root is not a project
    (root / "notes.txt").write_text("")

    monkeypatch.setenv("FACET_PATH", str(root))
    return root


@pytest.fixture
def make(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """
    Import ``make.py`` the way sklearndf and facet do, through the repository root.
    """
    _isolate_imports(monkeypatch)

    if importlib.util.find_spec("toml") is None:
        # make.py reads pyproject.toml using the toml package, which is not a test
        # dependency; stand in for it with tomllib, which parses the same files
        shim_dir = tmp_path / "toml_shim"
        shim_dir.mkdir()
        (shim_dir / "toml.py").write_text(
            "import tomllib\n\n\ndef load(f):\n    return tomllib.loads(f.read())\n"
        )
        sys.path.insert(0, str(shim_dir))

    sys.path.insert(0, str(DIR_REPO_ROOT))
    return importlib.import_module("make")


#
# sphinx/base/make_util.py
#


@pytest.mark.parametrize("path_type", [str, Path])
def test_get_package_version(
    make_util: ModuleType, tmp_path: Path, path_type: Callable[[Path], object]
) -> None:
    """
    Test that the package version is read from ``__init__.py``.

    The package path can be given as a string or as a path object.
    """
    package_dir = _write_package(tmp_path / "pkg", "1.2.3rc1")

    version = make_util.get_package_version(package_path=path_type(package_dir))

    assert version == Version("1.2.3rc1")


def test_get_package_version_invalid(make_util: ModuleType, tmp_path: Path) -> None:
    """
    Test that a missing or ambiguous ``__version__`` declaration is an error.
    """
    package_dir = tmp_path / "pkg"
    package_dir.mkdir()
    init_file = package_dir / "__init__.py"

    init_file.write_text("version = '1.0'\n")
    with pytest.raises(RuntimeError, match="No valid __version__ declaration"):
        make_util.get_package_version(package_path=package_dir)

    init_file.write_text("__version__ = '1.0'\n__version__ = '2.0'\n")
    with pytest.raises(RuntimeError, match="Multiple conflicting __version__"):
        make_util.get_package_version(package_path=package_dir)


#
# sphinx/base/bootstrap.py
#


def test_bootstrap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Test the bootstrap script the way sklearndf and facet use it.

    It downloads the shared files into the Sphinx folder of the project, adds their
    folder to ``sys.path`` as a string, and runs the make script.
    """
    _isolate_imports(monkeypatch)
    downloads: list[str] = []

    def _urlopen(url: str) -> io.BytesIO:
        downloads.append(url)
        filename = url.split("?", maxsplit=1)[0].rsplit("/", maxsplit=1)[-1]
        if filename == "make_base.py":
            return io.BytesIO(b"CALLS = []\n\n\ndef make():\n    CALLS.append(True)\n")
        return io.BytesIO(filename.encode())

    monkeypatch.setattr(urllib.request, "urlopen", _urlopen)

    # sklearndf and facet run the bootstrap script with exec(), in the globals of
    # their own make script; we do the same to test the script as they use it
    namespace: dict[str, object] = {}
    source = (DIR_SPHINX_BASE / "bootstrap.py").read_text()
    exec(source, namespace)  # noqa: S102
    run_make = cast("Callable[..., None]", namespace["run_make"])

    # the projects pass the working directory as a string
    working_directory = str(tmp_path)
    run_make(branch="my-branch", working_directory=working_directory)

    base_dir = tmp_path / "base"
    make_path = str(base_dir.resolve())

    n_files = len(downloads)
    assert n_files > 0
    assert all(
        url.startswith(
            "https://raw.githubusercontent.com/BCG-X-Official/pytools/my-branch/sphinx/"
        )
        for url in downloads
    )
    assert (base_dir / "_static" / "css" / "gamma.css").read_bytes() == b"gamma.css"
    assert (base_dir / "_templates" / "custom-class-template.rst").is_file()
    assert sys.path[0] == make_path
    assert sys.modules["make_base"].CALLS == [True]

    # a second run reuses the downloaded files, and does not add the path again
    run_make(branch="my-branch", working_directory=working_directory)

    assert len(downloads) == n_files
    assert sys.path.count(make_path) == 1
    assert sys.modules["make_base"].CALLS == [True, True]

    # files older than an hour are downloaded again
    stale_file = base_dir / "conf_base.py"
    os.utime(stale_file, (0, 0))
    run_make(branch="my-branch", working_directory=working_directory)

    assert len(downloads) == n_files + 1
    assert downloads[-1].endswith("/sphinx/base/conf_base.py?raw=true")


#
# sphinx/base/make_base.py
#


def test_make_base_paths(make_base: ModuleType) -> None:
    """
    Test that the Sphinx build paths are derived from the location of the script.
    """
    dir_package_src = DIR_REPO_ROOT / "src"

    assert make_base.DIR_SPHINX_ROOT == DIR_REPO_ROOT / "sphinx"
    assert DIR_SPHINX_BASE.resolve() == make_base.DIR_SPHINX_BASE
    assert dir_package_src == make_base.DIR_PACKAGE_SRC
    assert make_base.PROJECT_NAME == "pytools"
    assert dir_package_src / "pytools" == make_base.DIR_PACKAGE_ROOT
    assert Version(pytools.__version__) == make_base.PACKAGE_VERSION
    assert make_base.DIR_SPHINX_TEMPLATES.is_dir()


def test_make_base_commands(
    make_base: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that the commands write their files to the Sphinx folders.

    Paths are passed to the Sphinx command line tools as strings.
    """
    calls: list[list[str]] = []

    def _run(args: list[str], **kwargs: object) -> None:
        assert kwargs == {"check": True}
        calls.append(args)

    dir_generated = tmp_path / "source" / "_generated"
    dir_build = tmp_path / "build"
    file_autosummary = dir_generated / "autosummary.rst_"

    (tmp_path / "README.rst").write_text(
        ".. Begin-Badges\nbadges\n.. End-Badges\nSee sphinx/source/tutorial.\n"
    )
    (tmp_path / "RELEASE_NOTES.rst").write_text("Release notes\n")

    monkeypatch.setattr(make_base.subprocess, "run", _run)
    monkeypatch.setattr(make_base, "check_sphinx_version", lambda: None)
    monkeypatch.setattr(make_base, "DIR_REPO_ROOT", tmp_path)
    monkeypatch.setattr(make_base, "DIR_SPHINX_SOURCE", tmp_path / "source")
    monkeypatch.setattr(make_base, "DIR_SPHINX_GENERATED", dir_generated)
    monkeypatch.setattr(make_base, "DIR_SPHINX_API_GENERATED", tmp_path / "apidoc")
    monkeypatch.setattr(make_base, "DIR_SPHINX_BUILD", dir_build)
    monkeypatch.setattr(make_base, "FILE_AUTOSUMMARY_TEMPLATE", file_autosummary)

    make_base.ApiDoc().run()
    make_base.GettingStartedDoc().run()
    make_base.Html().run()

    assert calls == [
        [
            "sphinx-autogen",
            "-t",
            str(make_base.DIR_SPHINX_TEMPLATES),
            "-i",
            str(file_autosummary),
        ],
        ["sphinx-build", "-M", "html", str(tmp_path / "source"), str(dir_build)],
    ]
    assert "   pytools\n" in file_autosummary.read_text()
    assert dir_build.is_dir()

    getting_started = (dir_generated / "getting_started.rst").read_text()
    assert getting_started.endswith("\nSee /tutorial.\n")
    assert "badges" not in getting_started
    assert (dir_generated / "release_notes.rst").read_text() == (
        ".. _release-notes:\n\nRelease notes\n"
    )

    make_base.Clean().run()

    assert not dir_generated.exists()
    assert not dir_build.exists()


def test_make_base_prepare_docs_deployment(
    make_base: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that the new documentation joins the documentation of previous versions.

    All versions share the new list of versions, and hidden files are skipped.
    """
    version_dir = make_base.version_string_to_url(make_base.PACKAGE_VERSION)
    versions_js = Path("_static", "js", "versions.js")

    dir_docs = tmp_path / "docs"
    dir_docs_version = dir_docs / "docs-version"
    dir_build_html = tmp_path / "build" / "html"

    (dir_build_html / versions_js).parent.mkdir(parents=True)
    (dir_build_html / versions_js).write_text("new")
    (dir_build_html / "index.html").write_text("new docs")

    (dir_docs_version / "0-1" / versions_js).parent.mkdir(parents=True)
    (dir_docs_version / "0-1" / versions_js).write_text("old")
    # hidden files in the version history are not documentation versions
    (dir_docs_version / ".DS_Store").write_text("")
    (dir_docs / ".buildinfo").write_text("")

    monkeypatch.setenv("BUILD_REASON", "test")
    monkeypatch.setattr(make_base, "DIR_DOCS", dir_docs)
    monkeypatch.setattr(make_base, "DIR_DOCS_VERSION", dir_docs_version)
    monkeypatch.setattr(make_base, "DIR_SPHINX_BUILD_HTML", dir_build_html)
    monkeypatch.setattr(
        make_base,
        "get_versions",
        lambda: make_base.Versions([make_base.PACKAGE_VERSION, Version("0.1")]),
    )

    make_base.PrepareDocsDeployment().run()

    assert (dir_docs_version / version_dir / "index.html").read_text() == "new docs"
    assert (dir_docs_version / "0-1" / versions_js).read_text() == "new"
    assert (dir_docs_version / ".DS_Store").is_file()
    assert (dir_docs / "index.html").read_text() == "new docs"
    assert (dir_docs / ".nojekyll").is_file()
    assert not (dir_docs / ".buildinfo").exists()


def test_make_base_python_path(
    make_base: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that the make script puts the package sources first on the ``PYTHONPATH``.
    """
    monkeypatch.setenv("PYTHONPATH", "elsewhere")
    monkeypatch.setattr(sys, "argv", ["make.py", "help"])

    make_base.make()

    assert os.environ["PYTHONPATH"] == os.pathsep.join(
        [str(DIR_REPO_ROOT / "src"), "elsewhere"]
    )


#
# sphinx/base/conf_base.py
#


def test_conf_base_set_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Test that the Sphinx configuration has string values.

    The package sources are added to ``sys.path`` as a string, too.
    """
    pytest.importorskip("sphinx.application")
    _isolate_imports(monkeypatch)
    sys.path.insert(0, str(DIR_SPHINX_BASE))
    conf_base = importlib.import_module("conf_base")

    config: dict[str, object] = {}
    html_logo = str(Path("_images", "logo.png"))
    conf_base.set_config(config, project="pytools", html_logo=html_logo)

    assert config["version"] == pytools.__version__
    assert config["html_logo"] == html_logo
    assert str(DIR_REPO_ROOT / "src") in sys.path
    html_static_path = cast("list[object]", config["html_static_path"])
    assert all(isinstance(path, str) for path in html_static_path)


#
# make.py
#


def test_make_projects_root_path(
    make: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that the projects root defaults to the parent folder of pytools.

    The path is exported to the environment as a string.
    """
    _unset_environment_variables(monkeypatch)

    assert make.get_projects_root_path() == DIR_REPO_ROOT.parent
    assert os.environ["FACET_PATH"] == str(DIR_REPO_ROOT.parent)

    monkeypatch.setenv("FACET_PATH", str(DIR_REPO_ROOT))

    assert make.get_projects_root_path() == DIR_REPO_ROOT


def test_make_known_projects(make: ModuleType, projects_root: Path) -> None:
    """
    Test that the known projects are the folders in the projects root.
    """
    (projects_root / "other").mkdir()

    assert make.get_known_projects() == {PROJECT, "other"}


def test_make_conda(
    make: ModuleType, projects_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that the conda build cleans the build folder, and runs rattler-build.

    Paths are passed to the environment and to rattler-build as strings.
    """
    calls: list[list[str]] = []
    monkeypatch.setattr(make.subprocess, "run", lambda args, **_: calls.append(args))

    builder = make.Builder.for_build_system(
        build_system="conda", project=PROJECT, dependency_type="default"
    )

    build_path = projects_root / PROJECT / "dist" / "conda"
    recipe_path = projects_root / PROJECT / "condabuild"

    assert builder.make_build_path() == build_path
    assert builder.make_local_pypi_index_path() == build_path / "simple"
    assert os.environ["FACET_PATH_URI"].startswith("file://")
    assert os.environ["FACET_BUILD_PROJ_VERSION"] == PROJECT_VERSION

    (build_path / f"{PROJECT_DIST_NAME}_1234").mkdir(parents=True)
    (build_path / "broken").mkdir()
    (build_path / "noarch").mkdir()

    builder.clean()
    builder.build(exposed_package_dependencies={})

    assert sorted(path.name for path in build_path.iterdir()) == ["noarch"]
    assert os.environ["CONDA_BLD_PATH"] == str(build_path)
    assert calls == [
        [
            "rattler-build",
            "build",
            *("-c", "bcg_gamma", "-c", "bcgx", "-c", "conda-forge"),
            *("--output-dir", str(build_path), "--recipe", str(recipe_path)),
        ]
    ]


def test_make_tox(
    make: ModuleType, projects_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test that the tox build runs tox with a patched copy of ``tox.ini``.

    Tox runs in the build folder, and the built packages are added to a local PyPI
    index.
    """
    project_dir = projects_root / PROJECT
    build_path = project_dir / "dist" / "tox"
    tox_ini_tmp = project_dir / "tox_tmp.ini"
    sdist = f"{PROJECT_DIST_NAME}-{PROJECT_VERSION}.tar.gz"

    calls: list[list[str]] = []

    def _run(args: list[str], **_: object) -> None:
        # tox writes the package to the build folder, its working directory
        calls.append(args)
        (Path.cwd() / sdist).write_text("")

    monkeypatch.setattr(make.subprocess, "run", _run)

    working_dir = Path.cwd()
    make.Builder.for_build_system(
        build_system="tox", project=PROJECT, dependency_type="min"
    ).build(exposed_package_dependencies={"FACET_V_NUMPY": ">=1"})

    assert Path.cwd() == working_dir
    assert calls == [["tox", "-c", str(tox_ini_tmp), "-e", "py3-custom-deps", "-v"]]
    assert os.environ["FACET_PYTHON_EXECUTABLE"] == "python3"
    assert "FACET_V_NUMPY" in tox_ini_tmp.read_text()
    assert "FACET_V_PANDAS" not in tox_ini_tmp.read_text()

    index_dir = build_path / "simple" / PROJECT_DIST_NAME
    assert (index_dir / sdist).is_file()
    assert (index_dir / "index.html").read_text() == (
        f"<a href='{sdist}'>{sdist}</a><br/>"
    )
