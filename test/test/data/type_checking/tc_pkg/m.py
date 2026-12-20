# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module with ``if TYPE_CHECKING:`` blocks at module, class and function level.

Each flag is ``True`` if and only if its block was executed.
"""

from typing import TYPE_CHECKING

a = False

if TYPE_CHECKING:
    a = True

# like a type checker, the hook only runs the if branch
if TYPE_CHECKING:
    branch = "if"
else:
    branch = "else"


class C:
    """
    A class with an ``if TYPE_CHECKING:`` block in its body.
    """

    b = False

    if TYPE_CHECKING:
        b = True


def f() -> bool:
    """
    Check whether the ``if TYPE_CHECKING:`` block of this function is executed.

    :return: ``True`` if the block was executed
    """
    result = False
    for _ in range(1):
        if TYPE_CHECKING:
            result = True
    return result
