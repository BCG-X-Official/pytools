# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module for the tests of the type-checking hook, imported from a zip file.
"""

from typing import TYPE_CHECKING

flag = False

if TYPE_CHECKING:
    flag = True


def f() -> bool:
    """
    Check whether the ``if TYPE_CHECKING:`` block of this function is executed.

    :return: ``True`` if the block was executed
    """
    result = False
    if TYPE_CHECKING:
        result = True
    return result
