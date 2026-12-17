# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module with invalid ``__all__`` declarations.
"""

from collections import OrderedDict

from typing_extensions import TypeAliasType

__all__ = [  # noqa: F822 (deliberately lists an undefined name)
    "CONSTANT",
    "RED",
    "Alias",
    "Color",
    "OldStyle",
    "OrderedDict",
    "Renamed",
    "Undefined",
    "listed_twice",
]

# a duplicate entry, added separately since ruff removes duplicates from the list
__all__ += ["listed_twice"]

#: a constant listed in __all__
CONSTANT = 1

#: a type expression that is not declared with TypeAliasType
OldStyle = int | None

#: an alias that is exported a second time under a different name
Alias = TypeAliasType("Alias", int | str)
Renamed = Alias


class Color:
    """
    A class whose instances are constants.
    """


#: an instance constant listed in __all__
RED = Color()

#: an instance constant that is not listed in __all__, which is not required
DEFAULT_COLOR = Color()


class NotListed:
    """
    A public class missing from ``__all__``.
    """


def listed_twice() -> None:
    """
    Do nothing; this function is listed twice in ``__all__``.
    """
