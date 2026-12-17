# Copyright (C) 2019-2026 Boston Consulting Group

"""
Exported type aliases, and definitions using them.
"""

from typing import TypeVar

from typing_extensions import TypeAliasType

__all__ = [
    "Holder",
    "JsonLike",
    "Pair",
    "StrAlias",
    "first",
]

T = TypeVar("T")

#
# Constants
#

#: a public constant that is not exported
DEFAULT_SIZE = 2


#
# Type aliases
#

#: A generic pair.
Pair = TypeAliasType("Pair", tuple[T, T], type_params=(T,))

#: A recursive alias; mypy only resolves recursive references in a string.
JsonLike = TypeAliasType(
    "JsonLike", "str | int | list[JsonLike] | dict[str, JsonLike] | None"
)

#: A non-recursive alias given as a string.
StrAlias = TypeAliasType("StrAlias", "int | str")

# a generic alias, specialised at import time
_IntPair = Pair[int]


#
# Classes and functions
#


class Holder:
    """
    A class with annotated attributes, methods and properties.
    """

    #: a pair of integers
    pair: _IntPair

    #: a reference of the class to itself, which validation must not descend into
    holder_type: "type[Holder] | None" = None

    def __init__(self, pair: Pair[int], data: JsonLike) -> None:
        """
        :param pair: a pair of integers
        :param data: JSON-like data
        """  # noqa: D205
        self.pair = pair
        self.data = data

    @property
    def text(self) -> StrAlias:
        """
        The first element of the pair.
        """
        return self.pair[0]

    @classmethod
    def from_value(cls, value: int) -> "Holder":
        """
        Create a holder from a single value.

        :param value: the value
        :return: the holder
        """
        return cls((value, value), data=None)

    @staticmethod
    def nested() -> "Nested":
        """
        Create a nested object; the annotation refers to a name in the class namespace.

        :return: the nested object
        """
        return Holder.Nested()

    class Nested:
        """
        A nested class.
        """

        def get(self) -> "Holder.Nested":
            """
            Get this object.

            :return: this object
            """
            return self


Holder.holder_type = Holder


def first(pair: Pair[T]) -> T:
    """
    Get the first element of a pair.

    :param pair: the pair
    :return: the first element
    """
    return pair[0]
