# Copyright (C) 2019-2026 Boston Consulting Group

"""
A public module that does not export its type aliases.
"""

__all__: list[str] = []

#: a public alias that is not listed in the empty ``__all__`` declaration
type Hidden = int

#: a private alias
type _Private = int  # noqa: PYI047 (unused on purpose)
