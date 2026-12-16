# Copyright (C) 2019-2026 Boston Consulting Group

"""
A type alias imported under a different name.
"""

from ._aliases import Pair as P  # noqa: N817 (a deliberately renamed import)

__all__ = [
    "swap",
]


def swap(pair: P[int]) -> P[int]:
    """
    Swap the elements of a pair.

    :param pair: the pair
    :return: the swapped pair
    """
    return pair[1], pair[0]
