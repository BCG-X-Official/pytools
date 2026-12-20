# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module with every form of ``TYPE_CHECKING`` reference that the hook enables.

Each flag is ``True`` if and only if its block was executed.
"""

import typing
import typing as t
from typing import TYPE_CHECKING
from typing import TYPE_CHECKING as TC

from . import flags

a = b = c = d = e = g = False

if TYPE_CHECKING:
    a = True

if typing.TYPE_CHECKING:
    b = True

if t.TYPE_CHECKING:
    c = True

if not TYPE_CHECKING:
    d = True

# an alias of TYPE_CHECKING
if TC:
    e = True

# an attribute chain ending in TYPE_CHECKING
if flags.Flags.TYPE_CHECKING:
    g = True


def f() -> bool:
    """
    Return ``TYPE_CHECKING``, as read when the function is called.

    :return: the flag
    """
    return TYPE_CHECKING


def f_local() -> bool:
    """
    Return ``TYPE_CHECKING``, imported under another name in the function scope.

    :return: the flag
    """
    from typing import TYPE_CHECKING as TC_LOCAL  # noqa: PLC0415

    return TC_LOCAL
