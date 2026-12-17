# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module exporting an imported type alias under a different name.
"""

from test.pytools.all_fixtures.valid import Pair as P  # noqa: N817 (deliberate)

__all__ = ["P"]
