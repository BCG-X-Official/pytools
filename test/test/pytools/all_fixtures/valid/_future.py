# Copyright (C) 2019-2026 Boston Consulting Group

"""
Annotations that are evaluated lazily, referring to definitions further down.
"""

from __future__ import annotations

# the annotations are resolved at runtime, so the imports are needed at runtime
from ._aliases import JsonLike, Pair  # noqa: TC001

__all__ = [
    "Box",
    "Later",
    "make_later",
    "unbox",
]


def make_later(pair: Pair[int], data: JsonLike) -> Later:
    """
    Make an instance of :class:`.Later`.

    :param pair: a pair of integers
    :param data: JSON-like data
    :return: the instance
    """
    return Later(pair=pair, data=data)


class Later:
    """
    A class defined after its first use in an annotation.
    """

    def __init__(self, pair: Pair[int], data: JsonLike) -> None:
        """
        :param pair: a pair of integers
        :param data: JSON-like data
        """  # noqa: D205
        self.pair = pair
        self.data = data


class Box[T]:
    """
    A generic class with a type parameter list.

    Its methods refer to the type parameter in annotations that are evaluated lazily.
    """

    def __init__(self, item: T) -> None:
        """
        :param item: the item in the box
        """
        self.item = item

    def get(self) -> T:
        """
        Get the item in the box.

        :return: the item
        """
        return self.item


def unbox[T](box: Box[T]) -> T:
    """
    Get the item in a box.

    :param box: the box
    :return: the item
    """
    return box.get()
