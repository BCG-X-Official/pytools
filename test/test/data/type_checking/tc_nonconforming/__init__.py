# Copyright (C) 2019-2026 Boston Consulting Group

"""
A package that breaks the convention for ``TYPE_CHECKING`` of the type-checking hook.

It imports as usual unless the hook is installed for it.
"""

import typing
from typing import TYPE_CHECKING

running = not TYPE_CHECKING

checking = typing.TYPE_CHECKING
