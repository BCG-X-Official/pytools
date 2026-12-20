# Copyright (C) 2019-2026 Boston Consulting Group

"""
Core implementation of decorators in :mod:`pytools.api`.
"""

import logging
import re
import textwrap
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)


__all__ = [
    "appenddoc",
    "inheritdoc",
    "subsdoc",
]


def inheritdoc[T_Type: type[Any]](*, match: str) -> Callable[[T_Type], T_Type]:
    """
    Class decorator to inherit docstrings of overridden methods.

    Usage:

    .. code-block:: python

      class A:
          def my_function(self) -> None:
              \"""Some documentation\"""
              # …

      @inheritdoc(match="See superclass.")
      class B(A):
          def my_function(self) -> None:
              \"""See superclass.\"""
              # …

          def my_other_function(self) -> None:
              \"""This docstring will not be replaced\"""
              # …

    In this example, the docstring of ``my_function`` will be replaced with the
    docstring of the overridden function of the same name, or with ``None`` if no
    overridden function exists, or if that function has no docstring.
    If the docstring of the class itself matches, it is replaced with the docstring of
    the first class in its method resolution order (other than the class itself).
    Logs a warning if no docstring matches.

    :param match: the exact text a docstring has to match in order to be replaced
        by the parent's docstring
    :return: the parameterized decorator
    :raises TypeError: if the decorated object is not a class
    """  # noqa: D300 (the examples contain escaped triple quotes)

    def _inheritdoc_inner(_cls: T_Type) -> T_Type:
        if not isinstance(_cls, type):
            msg = (
                f"@{inheritdoc.__name__} can only decorate classes, "
                f"not a {type(_cls).__name__}"
            )
            raise TypeError(msg)

        match_found = False

        if _cls.__doc__ == match:
            _cls.__doc__ = _cls.mro()[1].__doc__
            match_found = True

        for name, member in vars(_cls).items():
            doc = _get_docstring(member)
            if doc == match:
                _set_docstring(member, _get_inherited_docstring(_cls, name))
                match_found = True

        if not match_found:
            log.warning(
                "%s: no match found for docstring %r in class %s",
                inheritdoc.__name__,
                match,
                _cls.__name__,
            )

        return _cls

    return _inheritdoc_inner


def subsdoc[T](
    *, pattern: str, replacement: str, using: object = None
) -> Callable[[T], T]:
    """
    Substitute parts of an object's docstring.

    Matches the given pattern in the docstring, and substitutes it with the given
    replacement string (analogous to :func:`re.sub`).

    Prior to matching, the docstring is *de-dented*, i.e. any whitespace that all
    lines have in common at their start is removed (see :func:`textwrap.dedent`).
    This ensures that docstrings that are
    indented to align with the opening triple quotes are matched correctly, regardless
    of the indentation level.

    :param pattern: a regular expression for the pattern to match
    :param replacement: the replacement for substrings matching the pattern
    :param using: get the docstring from the given object as the basis for the
        substitution (default: use the docstring of the decorated object)
    :return: the parameterized decorator
    :raises TypeError: if arg ``pattern`` or arg ``replacement`` is not a string, or
        if the docstring to substitute is not a string
    :raises ValueError: if the pattern does not match the docstring
    """

    def _decorate(_obj: T) -> T:
        origin = _obj if using is None else using
        docstring_original = _get_docstring(origin)
        if not isinstance(docstring_original, str):
            msg = f"docstring of {origin!r} is not a string: {docstring_original!r}"
            raise TypeError(msg)
        docstring_dedented = textwrap.dedent(docstring_original)
        docstring_substituted, n = re.subn(pattern, replacement, docstring_dedented)
        if not n:
            msg = (
                f"subsdoc: pattern {pattern!r} "
                f"not found in docstring {docstring_dedented!r}"
            )
            raise ValueError(msg)
        _set_docstring(_obj, docstring_substituted)
        return _obj

    if not (isinstance(pattern, str)):
        msg = "arg pattern must be a string"
        raise TypeError(msg)
    if not (isinstance(replacement, str)):
        msg = "arg replacement must be a string"
        raise TypeError(msg)
    return _decorate


def appenddoc[T_Method: Callable[..., Any]](
    *, to: Callable[..., Any], prepend: bool = False
) -> Callable[[T_Method], T_Method]:
    """
    Combine the docstring of the decorated method with the docstring of another method.

    The decorated method's docstring is replaced by the other method's docstring,
    followed by the decorated method's original docstring. The other method remains
    unchanged.

    Useful especially if an ``__init__`` method is defined in a base class, and the
    docstring of the derived class's ``__init__`` method defines additional parameters.

    If the other method has no docstring, logs a warning and leaves the docstring of
    the decorated method unchanged.

    :param to: the other method, whose docstring to combine with the docstring of the
        decorated method
    :param prepend: if ``True``, put the original docstring of the decorated method
        before the docstring of the other method, instead of after it
    :return: the actual decorating function
    """

    # the actual decorator
    def _decorator(method: T_Method) -> T_Method:
        # update the method's docstring, then returns the function itself

        # get the docstring of the other method
        other_doc = to.__doc__

        # do not change the docstring if the other method has no docstring
        if not other_doc:
            log.warning(
                "@appenddoc: %s has no docstring, nothing to append to %s",
                to.__qualname__,
                method.__qualname__,
            )
            return method

        # get the docstring of the parent class
        other_doc = textwrap.dedent(other_doc).rstrip()

        # get the docstring of the decorated method
        method_doc = textwrap.dedent(method.__doc__ or "").rstrip()

        # append the parent docstring to the method docstring
        if prepend:
            method.__doc__ = f"{method_doc}\n{other_doc}"
        else:
            method.__doc__ = f"{other_doc}\n{method_doc}"

        return method

    return _decorator


#
# Auxiliary functions
#


def _get_docstring(obj: object) -> str | None:
    # get the docstring of the given object

    docstring: str | None

    try:
        docstring = obj.__func__.__doc__  # type: ignore[attr-defined]
    except AttributeError:
        docstring = obj.__doc__

    return docstring


def _set_docstring(obj: object, docstring: str | None) -> None:
    # set the docstring of the given object

    try:
        obj.__func__.__doc__ = docstring  # type: ignore[attr-defined]
    except AttributeError:
        obj.__doc__ = docstring


def _get_inherited_docstring(child_class: type, attr_name: str) -> str | None:
    # get the docstring for a given attribute from the base class of the given class

    return _get_docstring(getattr(super(child_class, child_class), attr_name, None))
