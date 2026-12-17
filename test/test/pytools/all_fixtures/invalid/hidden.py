# Copyright (C) 2019-2026 Boston Consulting Group

"""
A public module that does not export its type aliases.
"""

from typing_extensions import TypeAliasType

__all__: list[str] = []

#: a public alias that is not listed in the empty ``__all__`` declaration
Hidden = TypeAliasType("Hidden", int)

#: a private alias
_Private = TypeAliasType("_Private", int)
