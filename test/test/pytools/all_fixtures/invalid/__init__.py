# Copyright (C) 2019-2026 Boston Consulting Group

"""
A package that violates the conventions for ``__all__`` declarations and annotations.

Does not import its private modules, since importing all names of a module whose
``__all__`` lists an undefined name fails.
"""
