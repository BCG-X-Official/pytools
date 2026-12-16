# Copyright (C) 2019-2026 Boston Consulting Group

"""
Configuration file for the Sphinx documentation builder.

Receives majority of configuration from pytools conf_base.py
"""

import sys
from pathlib import Path

_dir_base = Path(__file__).parent.parent / "base"
# sys.path entries must be strings
sys.path.insert(0, str(_dir_base))

# conf_base can only be imported after the base folder was added to the path
from conf_base import set_config  # noqa: E402

# ----- set custom configuration -----

set_config(
    globals(),
    project="pytools",
    # Sphinx expects configuration values of type str
    html_logo=str(Path("_images", "gamma_pytools_logo.png")),
)
