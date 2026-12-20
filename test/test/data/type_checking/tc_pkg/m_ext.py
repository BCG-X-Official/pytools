# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module that imports ``TYPE_CHECKING`` from :mod:`typing_extensions`, under an alias.

Only imported if :mod:`typing_extensions` is installed.
"""

from typing_extensions import TYPE_CHECKING as TE

e = False

if TE:
    e = True
