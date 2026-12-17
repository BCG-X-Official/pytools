# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test that the package version is declared consistently.
"""

import importlib.util
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from types import ModuleType

import pytest

import pytools

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_version.py"


@pytest.fixture(scope="module")
def check_version() -> ModuleType:
    """
    Load the ``scripts/check_version.py`` module, which is not part of a package.
    """
    spec = importlib.util.spec_from_file_location("check_version", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_version_consistent(check_version: ModuleType) -> None:
    """
    Test that ``__version__`` equals the version in ``pyproject.toml``.
    """
    assert check_version.source_version() == pytools.__version__
    assert check_version.project_version() == pytools.__version__


def test_installed_version() -> None:
    """
    Test that the installed metadata equals ``__version__``, if installed.

    The metadata is written when the package is installed, so it is stale if the
    version was changed without re-installing; run ``uv sync`` in this case.
    """
    try:
        installed = version("gamma-pytools")
    except PackageNotFoundError:
        pytest.skip("gamma-pytools is not installed")
    assert installed == pytools.__version__


def test_branch_version(check_version: ModuleType) -> None:
    """
    Test extracting the version from branch names.
    """
    assert check_version.branch_version("release/3.1.0") == "3.1.0"
    assert check_version.branch_version("refs/heads/dev/3.1.0rc1") == "3.1.0rc1"
    for branch in ("3.1.x", "feature/3.1.0", "dev/"):
        with pytest.raises(ValueError, match="not a dev"):
            check_version.branch_version(branch)
