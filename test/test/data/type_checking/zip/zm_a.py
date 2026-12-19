# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module for the tests of the type-checking hook, imported from a zip file.
"""

import typing

flag = typing.TYPE_CHECKING


def f() -> bool:
    """
    Return ``typing.TYPE_CHECKING``, as read when the function is called.

    :return: the flag
    """
    return typing.TYPE_CHECKING
