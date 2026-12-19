# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module with every form of ``TYPE_CHECKING`` reference that the hook enables.

Each flag is ``True`` if and only if its block was executed.
"""

import typing
import typing as t
from typing import TYPE_CHECKING

a = b = c = d = False

if TYPE_CHECKING:
    a = True

if typing.TYPE_CHECKING:
    b = True

if t.TYPE_CHECKING:
    c = True

if not TYPE_CHECKING:
    d = True


def f() -> bool:
    """
    Return ``TYPE_CHECKING``, as read when the function is called.

    :return: the flag
    """
    return TYPE_CHECKING
