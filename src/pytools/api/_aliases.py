# Copyright (C) 2019-2026 Boston Consulting Group

"""
Public module names and exported type aliases.
"""

import logging
import re
from importlib import import_module
from types import ModuleType
from typing import TYPE_CHECKING, TypeAliasType, TypeGuard, cast

if TYPE_CHECKING:
    from collections.abc import Iterable

log = logging.getLogger(__name__)

__all__ = [
    "get_public_alias_name",
    "get_public_aliases",
    "is_type_alias_type",
    "public_module_prefix",
]


#
# Constants
#


# regular expression to extract the public prefix of a private module
# this is the module path up to the first submodule with a leading underscore
# noinspection RegExpUnnecessaryNonCapturingGroup
_RE_PUBLIC_MODULE = re.compile(
    # start of match group for the public part of the module path
    r"("
    # first module component must not start with '_')
    r"(?:[a-zA-Z]\w*)"
    # then as many path components as can be matched non-greedily …)
    r"(?:\.\w+)*?"
    # but when we hit the first private path component, we stop matching the
    # public part of the path …
    r")"
    # … and match the rest as the private path
    r"(?:\._\w*(?:\.\w+)*)?"
)


#
# Functions
#


def public_module_prefix(module_name: str) -> str:
    """
    Get the public prefix of the given module name.

    A module name is composed of one or more identifiers, separated by ``.`` operators.
    The public prefix is the module name including all identifiers up to, and excluding,
    the first identifier starting with an underscore character (``_``) .
    If there is no such identifier, then the public prefix is the same as the full
    module name.
    If the first identifier starts with a ``_``, then the public prefix is not defined.

    For example:

    - the public module prefix of ``a.b._c.d._e`` is ``a.b``
    - the public module prefix of ``a.b`` is ``a.b``
    - the public module prefix of ``_a.b.c`` is undefined

    :param module_name: the module name for which to get the public prefix
    :return: the public prefix
    :raises ValueError: if the public prefix is undefined
    """
    match = _RE_PUBLIC_MODULE.fullmatch(module_name)
    if not match:
        msg = f"cannot infer public module path from module {module_name}"
        raise ValueError(msg)
    return match[1]


def is_type_alias_type(obj: object) -> TypeGuard[TypeAliasType]:
    """
    Check whether an object is a type alias declared with the ``type`` statement.

    Recognizes aliases declared with the ``type`` statement, and aliases created by
    calling :class:`typing.TypeAliasType`; aliases created with third-party
    implementations of ``TypeAliasType`` are not recognized.
    Specializations of generic aliases, such as ``Pair[int]``, are not type aliases
    themselves; their origin is.

    :param obj: the object to check
    :return: ``True`` if the object is a type alias; ``False`` otherwise
    """
    return isinstance(obj, TypeAliasType)


def get_public_alias_name(alias: object) -> str | None:
    """
    Get the fully qualified public name of an exported type alias.

    A type alias is exported if it is declared with the ``type`` statement (see
    :func:`is_type_alias_type`), and the public module of the module that defines it
    (see :func:`public_module_prefix`) exports it under its own name: the name does not
    start with an underscore, the module has the alias as an attribute of that name,
    and the module's ``__all__`` declaration, if defined, lists the name.

    :param alias: the object to look up
    :return: the fully qualified public name of the alias, e.g.,
        ``pytools.repr.JsonLike``; ``None`` if the object is not an exported alias
    """
    if not is_type_alias_type(alias):
        return None

    name: str = alias.__name__
    module_name: str | None = alias.__module__
    if module_name is None:
        return None
    try:
        public_module = public_module_prefix(module_name)
        module = import_module(public_module)
    except (ValueError, ImportError):
        return None

    if not _is_exported(module, name) or _lookup_attribute(module, name) is not alias:
        return None
    return f"{public_module}.{name}"


def get_public_aliases(public_module: str) -> dict[str, object]:
    """
    Get the type aliases exported by a public module.

    These are the exported names of the module (the names listed in its ``__all__``
    declaration if defined, otherwise its attributes whose names do not start with an
    underscore) for which :func:`get_public_alias_name` returns a name within the
    module, i.e., type aliases declared with the ``type`` statement that are defined in
    the public module or one of its private submodules, and exported under their own
    name.

    :param public_module: the full name of the public module, e.g., ``pytools.repr``
    :return: the exported type aliases by name, in alphabetical order; empty if the
        module cannot be imported
    """
    try:
        module = import_module(public_module)
    except ImportError:
        return {}

    aliases: dict[str, object] = {}
    for name in sorted(filter(lambda name: _is_exported(module, name), vars(module))):
        obj = _lookup_attribute(module, name)
        if get_public_alias_name(obj) == f"{public_module}.{name}":
            aliases[name] = obj
    return aliases


#
# Private auxiliary functions
#


def _is_exported(module: ModuleType, name: str) -> bool:
    # check whether a module exports the given name: the name must be public, and
    # listed in the module's __all__ declaration if the module has one, even if empty
    if name.startswith("_"):
        return False
    all_ = cast("Iterable[str] | None", _lookup_attribute(module, "__all__"))
    return all_ is None or name in all_


def _lookup_attribute(obj: object, name: str) -> object | None:
    # Get the attribute with the given name of an object, usually a module; None if
    # the attribute cannot be looked up.
    # Unlike getattr with a default, this also catches exceptions other than
    # AttributeError: the module-level __getattr__ of a 3rd party package may raise
    # any exception for a name it does not provide, e.g., scikit-learn raises an
    # ImportError for experimental estimators such as sklearn.impute.IterativeImputer
    # until they are enabled, and lazy loaders may fail to import a submodule. For a
    # lookup of a name that a module may or may not export, any such failure means
    # that the module does not export the name.
    try:
        value: object = getattr(obj, name)
    except Exception:  # noqa: BLE001 - any failed lookup means "no such attribute"
        return None
    return value
