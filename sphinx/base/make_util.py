# Copyright (C) 2019-2026 Boston Consulting Group

"""
Utility functions for sphinx and package builds.
"""

# make.py imports this module, and the projects that share make.py run it with the
# Python version of their own build matrix, which can be older than the Python
# versions supported by pytools; postponed evaluation of annotations keeps the type
# hints below compatible with Python 3.9
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from packaging import version as pkg_version

RE_VERSION_DECLARATION = re.compile(r"\b__version__\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")


def get_package_version(package_path: str | os.PathLike[str]) -> pkg_version.Version:
    """
    Retrieve the package version for the project from ``__init__.py``.

    :param package_path: the root directory of the package
    """
    init_path = Path(package_path, "__init__.py").absolute()

    print(f"Retrieving package version from {init_path}", file=sys.stderr)

    with init_path.open() as init_file:
        init_lines = init_file.readlines()

    matches = {
        match[1] or match[2]
        for match in (RE_VERSION_DECLARATION.match(line) for line in init_lines)
        if match
    }

    if len(matches) == 0:
        msg = f"No valid __version__ declaration found in {init_path}"
        raise RuntimeError(msg)

    if len(matches) > 1:
        msg = (
            f"Multiple conflicting __version__ declarations found in {init_path}: "
            f"{matches}"
        )
        raise RuntimeError(msg)

    package_version = next(iter(matches))

    return pkg_version.parse(package_version)
