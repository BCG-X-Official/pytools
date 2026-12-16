# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module with invalid ``__all__`` declarations.
"""

from collections import OrderedDict

from typing_extensions import TypeAliasType

__all__ = [  # noqa: F822 (deliberately lists an undefined name)
    "CONSTANT",
    "Alias",
    "OrderedDict",
    "Renamed",
    "Undefined",
    "listed_twice",
]

# a duplicate entry, added separately since ruff removes duplicates from the list
__all__ += ["listed_twice"]

#: a constant listed in __all__
CONSTANT = 1

#: an alias that is exported a second time under a different name
Alias = TypeAliasType("Alias", int | str)
Renamed = Alias


class NotListed:
    """
    A public class missing from ``__all__``.
    """


def listed_twice() -> None:
    """
    Do nothing; this function is listed twice in ``__all__``.
    """
