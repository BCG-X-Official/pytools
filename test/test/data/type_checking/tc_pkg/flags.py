# Copyright (C) 2019-2026 Boston Consulting Group

"""
A module that exposes a flag ``TYPE_CHECKING`` as a class attribute, for module ``m``.

The flag is ``False``; only reads of it are replaced by the hook.
"""

__all__ = ["Flags"]


class Flags:
    """
    A namespace with the flag ``TYPE_CHECKING``.
    """

    TYPE_CHECKING = False
