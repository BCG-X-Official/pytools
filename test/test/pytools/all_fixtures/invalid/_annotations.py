# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module with annotations that cannot be resolved at runtime.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from decimal import Decimal

__all__ = [
    "Broken",
    "broken",
]


def broken(x: "Decimal") -> None:
    """
    Refer to a name in an annotation that is only imported when type checking.

    :param x: the value
    """


class Broken:
    """
    A class with a method whose annotation refers to an undefined name.
    """

    def method(self) -> "Undefined":  # type: ignore[name-defined] # noqa: F821
        """
        Refer to an undefined name in an annotation.
        """
        raise NotImplementedError
