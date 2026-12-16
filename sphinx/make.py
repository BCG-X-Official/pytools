#!/usr/bin/env python3
# Copyright (C) 2019-2026 Boston Consulting Group

"""
Make sphinx documentation using the makefile in pytools.
"""

import sys
from pathlib import Path

if __name__ == "__main__":
    # sys.path entries must be strings
    sys.path.insert(0, str(Path(__file__).resolve().parent / "base"))

    from make_base import make

    make()
