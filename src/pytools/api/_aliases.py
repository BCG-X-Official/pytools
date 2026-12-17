# Copyright (C) 2019-2026 Boston Consulting Group

"""
Public module names, exported type aliases, and forward references.
"""

import inspect
import logging
import re
from collections.abc import Collection, Iterable, Iterator
from importlib import import_module
from types import FunctionType, ModuleType
from typing import Any, ForwardRef, TypeAliasType, TypeGuard, get_type_hints

log = logging.getLogger(__name__)

__all__ = [
    "get_public_alias_name",
    "get_public_aliases",
    "is_type_alias_type",
    "public_module_prefix",
    "update_forward_references",
]


#
# Constants
#

# the classes of type aliases declared with the ``type`` statement or with
# ``TypeAliasType``; pytools does not depend on :mod:`typing_extensions`, but if it is
# installed, aliases created with its own implementation are recognized as well
_TYPE_ALIAS_TYPES: tuple[type, ...]
try:
    import typing_extensions
except ImportError:  # pragma: no cover
    _TYPE_ALIAS_TYPES = (TypeAliasType,)
else:
    _TYPE_ALIAS_TYPES = tuple({TypeAliasType, typing_extensions.TypeAliasType})


# regular expression to extract the public prefix of a private module
# this is the module path up to the first submodule with a leading underscore
# noinspection RegExpUnnecessaryNonCapturingGroup
_RE_PUBLIC_MODULE = re.compile(
    # start of match group for the public part of the module path
    r"("
    # first module component must not start with '_')
    r"(?:[a-zA-Z]\w+)"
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
    :raise ValueError: the public prefix is undefined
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
    calling :class:`typing.TypeAliasType` or, if installed,
    :class:`typing_extensions.TypeAliasType`.
    Specializations of generic aliases, such as ``Pair[int]``, are not type aliases
    themselves; their origin is.

    :param obj: the object to check
    :return: ``True`` if the object is a type alias; ``False`` otherwise
    """
    return isinstance(obj, _TYPE_ALIAS_TYPES)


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

    if not _is_exported(module, name) or getattr(module, name, None) is not alias:
        return None
    return f"{public_module}.{name}"


def get_public_aliases(public_module: str) -> dict[str, object]:
    """
    Get the type aliases exported by a public module.

    These are the exported names of the module (the names listed in its ``__all__``
    declaration if defined, otherwise its attributes whose names do not start with an
    underscore) for which :func:`get_public_alias_name` returns a name within the
    module, i.e., type aliases declared with the ``type`` statement that are defined in
    the
    public module or one of its private submodules, and exported under their own name.

    :param public_module: the full name of the public module, e.g., ``pytools.repr``
    :return: the exported type aliases by name, in alphabetical order
    """
    try:
        module = import_module(public_module)
    except ImportError:
        return {}

    aliases: dict[str, object] = {}
    for name in sorted(filter(lambda name: _is_exported(module, name), vars(module))):
        obj = getattr(module, name, None)
        if get_public_alias_name(obj) == f"{public_module}.{name}":
            aliases[name] = obj
    return aliases


def update_forward_references(
    obj: type | FunctionType,
    *,
    globals_: dict[str, Any] | None = None,
    keep_unresolved: Collection[str] = (),
) -> None:
    """
    Replace all forward references with their referenced classes.

    Resolves the annotations of the given function, or of the given class and all
    methods and nested classes it defines, and stores the resolved annotations in the
    objects' ``__annotations__`` attributes.

    Only the annotations a class declares itself are resolved, not those it inherits
    from its base classes. Annotations of a class that cannot be resolved in the
    namespace of the class's module are kept as they are; this applies, e.g., to
    annotations of inherited attributes that Sphinx autodoc adds to a documented class.

    :param obj: a function or class
    :param globals_: a global namespace to search the referenced classes in (optional)
    :param keep_unresolved: names that should not be resolved, so that annotations
        refer to them by name (optional)
    """
    try:
        my_module = obj.__module__
    except AttributeError:
        # the object cannot be a type or function; no action required
        return

    # keep track of classes we already visited to prevent infinite recursion
    visited: set[type] = set()

    def _update(
        _obj: type | FunctionType, local_ns: dict[str, Any] | None = None
    ) -> None:
        if isinstance(_obj, type) and _obj.__module__ == my_module:
            if _obj not in visited:
                visited.add(_obj)
                local_ns = _class_namespace(_obj)
                for member in vars(_obj).values():
                    if isinstance(member, type):
                        _update(member, local_ns=local_ns)
                    else:
                        # functions, class and static methods, property accessors
                        for function in _iter_member_functions(member):
                            _update(function, local_ns=local_ns)
                _resolve_annotations(
                    _obj, local_ns, globals_=globals_, keep_unresolved=keep_unresolved
                )

        elif isinstance(_obj, FunctionType) and _obj.__module__ == my_module:
            _resolve_annotations(
                _obj, local_ns, globals_=globals_, keep_unresolved=keep_unresolved
            )

    _update(obj)


#
# Private auxiliary functions
#


def _is_exported(module: ModuleType, name: str) -> bool:
    # check whether a module exports the given name: the name must be public, and
    # listed in the module's __all__ declaration if the module has one, even if empty
    if name.startswith("_"):
        return False
    all_: Iterable[str] | None = getattr(module, "__all__", None)
    return all_ is None or name in all_


def _class_namespace(cls: type) -> dict[str, Any]:
    # get the local namespace for resolving the annotations of the members of a class:
    # the class attributes, and the type parameters of a class declared with a type
    # parameter list (class C[T]: ...), which are neither global names nor class
    # attributes, so that get_type_hints cannot resolve them in string annotations,
    # e.g., in modules using "from __future__ import annotations"; class attributes
    # take precedence, as they shadow the type parameters inside the class body
    return {**_type_params(cls), **vars(cls)}


def _with_type_params(
    obj: type | FunctionType, local_ns: dict[str, Any] | None
) -> dict[str, Any] | None:
    # extend a local namespace with the type parameters of a generic class or function
    # declared with a type parameter list, which get_type_hints does not resolve in
    # string annotations on all supported Python versions
    type_params = _type_params(obj)
    if not type_params:
        return local_ns
    return {**type_params, **(local_ns or {})}


def _type_params(obj: object) -> dict[str, Any]:
    # get the type parameters declared in the type parameter list of a class or
    # function, by name
    return {param.__name__: param for param in getattr(obj, "__type_params__", ())}


def _iter_member_functions(member: object) -> Iterator[FunctionType]:
    # get the functions underlying a class member: a function, class or static method,
    # or the accessor functions of a property

    if isinstance(member, (classmethod, staticmethod)):
        member = member.__func__
    if isinstance(member, property):
        for accessor in (member.fget, member.fset, member.fdel):
            if isinstance(accessor, FunctionType):
                yield accessor
    elif isinstance(member, FunctionType):
        yield member


def _resolve_annotations(
    obj: type | FunctionType,
    local_ns: dict[str, Any] | None,
    *,
    globals_: dict[str, Any] | None,
    keep_unresolved: Collection[str],
) -> None:
    # replace the forward references in the annotations of the given class or function
    # with the classes they refer to

    if isinstance(obj, type):
        _resolve_class_annotations(
            obj,
            local_ns,
            globals_=globals_,
            keep_unresolved=keep_unresolved,
        )
        return

    # unwrap the object to get the underlying function, if applicable
    while isinstance(obj, FunctionType):
        try:
            obj = obj.__wrapped__  # type: ignore[attr-defined]
        except AttributeError:
            break
    annotations = get_type_hints(
        obj,
        globalns=getattr(obj, "__globals__", globals_),
        localns=_unresolved_namespace(
            _with_type_params(obj, local_ns), keep_unresolved
        ),
    )
    if annotations:
        obj.__annotations__ = annotations


def _resolve_class_annotations(
    cls: type,
    local_ns: dict[str, Any] | None,
    *,
    globals_: dict[str, Any] | None,
    keep_unresolved: Collection[str],
) -> None:
    # Replace the forward references in the annotations the given class declares itself
    # with the classes they refer to.
    #
    # Unlike get_type_hints(cls), this neither merges the annotations of the base
    # classes into those of the class, nor picks up the annotations of the metaclass
    # (which the __annotations__ attribute of a class without annotations of its own
    # returns on some Python versions).
    #
    # Each annotation is resolved on its own, and kept as it is if it cannot be
    # resolved in the namespace of the class's module: Sphinx autodoc adds the
    # annotations of attributes inherited from base classes to the annotations of a
    # documented class, as strings taken from the source code of the base classes,
    # which may refer to names that only the base class's module defines.

    annotations: dict[str, Any] = dict(inspect.get_annotations(cls))
    if not annotations:
        return

    localns = _unresolved_namespace(_with_type_params(cls, local_ns), keep_unresolved)
    for name, annotation in annotations.items():
        # resolve the annotation as the only annotation of a temporary class in the
        # same module, so that get_type_hints evaluates it as a class annotation,
        # e.g., allowing ClassVar
        holder = type(
            cls.__name__,
            (),
            {"__module__": cls.__module__, "__annotations__": {name: annotation}},
        )
        try:
            annotations[name] = get_type_hints(
                holder, globalns=globals_, localns=localns
            )[name]
        except NameError as error:
            log.debug(
                "keeping unresolved annotation %r of %s.%s: %s",
                annotation,
                cls.__module__,
                cls.__qualname__,
                error,
            )

    cls.__annotations__ = annotations


def _unresolved_namespace(
    local_ns: dict[str, Any] | None, keep_unresolved: Collection[str]
) -> dict[str, Any] | None:
    # Extend a local namespace for resolving forward references with the given names
    # evaluating to forward references to themselves; resolution then stops at these
    # names, and annotations keep referring to them by name.
    if not keep_unresolved:
        return local_ns
    return {
        **(local_ns or {}),
        **{name: ForwardRef(name) for name in keep_unresolved},
    }
