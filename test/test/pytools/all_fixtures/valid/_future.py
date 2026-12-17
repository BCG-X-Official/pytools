# Copyright (C) 2019-2026 Boston Consulting Group

"""
Annotations that are evaluated lazily, referring to definitions further down.
"""

from __future__ import annotations

# the annotations are resolved at runtime, so the imports are needed at runtime
from ._aliases import JsonLike, Pair  # noqa: TC001

__all__ = [
    "Later",
    "make_later",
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
