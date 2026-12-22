# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of sphinx utility callbacks specific to building Gamma documentation.
"""

from __future__ import annotations

import builtins
import collections.abc
import contextlib
import importlib
import inspect
import itertools
import logging
import re
import sys
import types
import typing
from abc import ABCMeta, abstractmethod
from inspect import getattr_static
from re import Pattern
from types import CodeType, FunctionType, MethodType, UnionType
from typing import (
    TYPE_CHECKING,
    Any,
    Final,
    ForwardRef,
    Generic,
    ParamSpec,
    TypeVar,
    TypeVarTuple,
    Union,
    cast,
    get_type_hints,
    override,
)

from pytools._type_checking import _is_hook_installed, _is_hooked_module
from pytools.api import (
    get_public_aliases,
    inheritdoc,
    is_type_alias_type,
    public_module_prefix,
)
from pytools.api._aliases import _lookup_attribute
from pytools.meta import SingletonABCMeta
from pytools.sphinx import (
    AutodocBeforeProcessSignature,
    AutodocProcessDocstring,
    AutodocProcessSignature,
    AutodocSkipMember,
)
from pytools.typing._introspection import _class_type_parameters

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Generator, Iterable, Mapping

try:
    # import sphinx classes if available ...
    from docutils.nodes import Element, Text
    from sphinx.application import Sphinx
except ImportError:
    # ... otherwise mock them up; the mocks claim the modules of the classes they
    # replace, so that they count as imported rather than defined in this module

    # noinspection PyMissingOrEmptyDocstring,PyUnusedLocal,SpellCheckingInspection
    class _Element:
        __module__ = "docutils.nodes"

        children: list[Element]
        attributes: dict[str, Any]

        # the arguments are unused on purpose: this mock of the docutils class only
        # raises an error, but must accept the arguments of the class it replaces
        def __init__(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            msg = "docutils package is not installed"
            raise TypeError(msg)

        def replace(self, old: Element, new: Element) -> None: ...

    # noinspection PyMissingOrEmptyDocstring,SpellCheckingInspection
    class _Text(_Element):
        __module__ = "docutils.nodes"

        rawsource: str

        # noinspection SpellCheckingInspection
        def astext(self) -> str:  # type: ignore[empty-body]
            ...

    # mypy sees the installed classes and rejects replacing them with the mocks
    Sphinx = type(  # type: ignore[misc, assignment]
        "Sphinx", (object,), {"__module__": "sphinx.application"}
    )
    Element = _Element  # type: ignore[misc, assignment]
    Text = _Text  # type: ignore[misc, assignment]


#
# Constants
#


log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = [
    "AddInheritance",
    "CollapseModulePaths",
    "CollapseModulePathsInDocstring",
    "DocumentTypeAliases",
    "IncludeUndocumented3rdPartyMembers",
    "RenamePrivateArguments",
    "Replace3rdPartyDoc",
    "ResolveTypeVariables",
    "TrackCurrentClass",
]

#
# Types of built-in callables
#

method_descriptor: type[Any] = type(str.startswith)
wrapper_descriptor: type[Any] = type(str.__add__)
internal_function_or_method: type[Any] = type(iter)


#
# Constants
#

METHOD_TYPE_DYNAMIC = 0
METHOD_TYPE_STATIC = 1
METHOD_TYPE_CLASS = 2


@inheritdoc(match="""See superclass.""")
class AddInheritance(AutodocProcessDocstring):
    """
    Add the base classes, type parameters, and metaclasses to a class docstring.

    The fields listing them are inserted after the introductory text, before the
    first field list of the docstring.
    Base classes :class:`object` and :class:`~typing.Generic` are omitted, and private
    base classes (with names starting with an underscore) are replaced by their own
    base classes.
    For classes whose docstring is processed in several parts (e.g., the class
    docstring and the docstring of ``__init__``), the fields are only added to the
    part that is processed first.
    """

    #: Mapping of submodule paths to shorter *(collapsed)* versions they should be
    #: replaced with.
    collapsible_submodules: Mapping[str, str]

    def __init__(self, collapsible_submodules: Mapping[str, str]) -> None:
        """
        :param collapsible_submodules: mapping of submodule paths to shorter
            *(collapsed)* versions they should be replaced with
        """  # noqa: D205
        super().__init__()
        self.collapsible_submodules = collapsible_submodules

        #: Dict mapping visited classes to their unprocessed docstrings.
        self._visited: dict[type, str] = {}

    #: Field directive for base classes.
    F_BASES = ":bases:"
    #: Field directive for generic types.
    F_GENERICS = ":generic types:"
    #: Field directive for metaclasses.
    F_METACLASSES = ":metaclasses:"

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        if what != "class":
            return

        # add bases and generics documentation to class

        # generate the RST for bases and generics
        class_ = cast("type", obj)

        _current_lines = "\n".join(lines)
        try:
            _seen_lines = self._visited[class_]
            if _current_lines != _seen_lines:
                # we are seeing another part of the docstring, probably in __init__
                # vs. the class docstring;
                # ignore this to prevent adding the same content at two places
                return
        except KeyError:
            # we are seeing a class for the first time; store its content, so we can
            # detect and allow repeat visits
            self._visited[class_] = _current_lines

        bases_lines: list[str] = [""]

        bases: list[type] = _get_minimal_bases(class_)
        if bases:
            base_names = (self._class_name_with_generics(base) for base in bases)
            bases_lines.append(f"{AddInheritance.F_BASES} {', '.join(base_names)}")

        generics: list[str] = self._get_generics(class_)
        if generics:
            bases_lines.append(f"{AddInheritance.F_GENERICS} {', '.join(generics)}")

        metaclasses: list[str] = self._get_metaclasses(class_)
        if metaclasses:
            bases_lines.append(
                f"{AddInheritance.F_METACLASSES} {', '.join(metaclasses)}"
            )

        bases_lines.append("")

        # The prefixes of type variable tuples (*Ts) and parameter specifications
        # (**P) are the only asterisks in these lines; the start of emphasis in reST
        # unless escaped. Cross-references contain none, as they are enclosed in
        # backticks.
        bases_lines = [line.replace("*", r"\*") for line in bases_lines]

        # insert this after the intro text, and before class parameters

        self._insert_bases_lines(bases_lines, lines)

    @staticmethod
    def _insert_bases_lines(bases_lines: list[str], lines: list[str]) -> None:
        def _insert_position() -> int:
            for n, line in enumerate(lines):
                if re.match(r"\s*:\w+(?:\s+\w+)*:", line) and (
                    n == 0 or not lines[n - 1].strip()
                ):
                    return n
            return len(lines)

        if len(bases_lines) > 0:
            pos = _insert_position()
            lines[pos:pos] = bases_lines

    def _class_module(self, cls: object) -> str:
        module_name: str = _public_module_name(cls)

        # return the collapsed submodule if it exists,
        # else return the unchanged module name
        return self.collapsible_submodules.get(module_name, module_name)

    def _full_name(self, cls: object) -> str:
        # get the full name of the class, including the module prefix
        return f"{self._class_module(cls)}.{_class_name(cls)}"

    def _class_name_with_generics(self, cls: object) -> str:  # noqa: PLR0911
        if isinstance(cls, _TYPE_PARAMETER_CLASSES):
            return _type_parameter_label(cls)

        if isinstance(cls, list):
            # the parameter list of a callable, e.g., the [int] in Callable[[int], str]
            return f"[{', '.join(self._class_name_with_generics(c) for c in cls)}]"

        if isinstance(cls, ForwardRef):
            forward_arg = cls.__forward_arg__
            cls = _forward_ref_value(cls)
            if cls is _UNRESOLVED:
                return _class_tag(forward_arg, is_local=True)

        if typing.get_origin(cls) in (Union, UnionType):
            return self._union_name(cls)

        if not hasattr(cls, "__module__"):
            return _class_tag(str(cls))

        if cls.__module__ in ("__builtin__", "builtins"):
            return _builtin_class_tag(cls)

        generic_args = [
            self._class_name_with_generics(arg) for arg in typing.get_args(cls)
        ]

        generic_arg_str = f" [{', '.join(generic_args)}]" if generic_args else ""

        return (
            _class_tag(
                self._full_name(cls), is_class=isinstance(cls, type), is_short=True
            )
            + generic_arg_str
        )

    def _union_name(self, union: object) -> str:
        # unions are shown using the pipe operator
        return " | ".join(
            (
                _class_tag("None", is_class=False)
                if arg is type(None)
                else self._class_name_with_generics(arg)
            )
            for arg in typing.get_args(union)
        )

    def _type_parameter_name(self, param: object) -> str:
        # format a type parameter using the syntax of PEP 695 (``T: int``)
        return _format_type_parameter(param, self._class_name_with_generics)

    def _get_generics(self, child_class: type) -> list[str]:
        # type parameters declared with a type parameter list, e.g., class A[T]: ...
        type_params: tuple[object, ...] = child_class.__dict__.get(
            "__type_params__", ()
        )
        if type_params:
            return [self._type_parameter_name(param) for param in type_params]

        # type parameters declared using Generic[...], with classic type variables
        return list(
            itertools.chain.from_iterable(
                (self._type_parameter_name(arg) for arg in typing.get_args(base))
                for base in _get_generic_bases(child_class)
                if typing.get_origin(base) is Generic
            )
        )

    def _get_metaclasses(self, class_: type) -> list[str]:
        return [
            self._class_name_with_generics(meta_)
            for meta_ in _get_bases(type(class_), include_subclass=True)
            if meta_ is not type
        ]


class CollapseModulePaths(metaclass=ABCMeta):
    """
    Replace private module paths with their public prefix.

    This allows object references to be matched by *intersphinx*.
    """

    # matches a full name of an object, including the preceding module path with at
    # least one private submodule (starting with a "_") directly preceding the item
    # name, and optionally followed by the names of public members of the item, e.g.,
    # the method in "pytools.viz._viz.DrawingStyle.finalize_drawing"; as the member
    # names must not be private, the private module path is the last one in the
    # name, e.g., "._z" in "a._x.y._z.Item"
    __RE_PRIVATE_MODULE_AND_ITEM = re.compile(
        r"\b(?# we start with a word break so we match full words)"
        r"(?# public module path)(\w+(?:\.\w+)*?)"
        r"(?# private module path)((?:\._\w+)+)"
        r"\."
        r"(?# item name)(\w+)"
        r"(?# public member names)((?:\.(?!_)\w+)*)(?![.\w])"
    )

    def __init__(
        self,
        collapsible_submodules: Mapping[str, str],
        *,
        collapse_private_modules: bool = True,
    ) -> None:
        """
        :param collapsible_submodules: mapping from module paths to their public
            prefix, e.g., ``{"pandas.core.frame": "pandas"}``
        :param collapse_private_modules: if ``True``, collapse module sub-paths
            consisting of one or more protected modules (i.e. the module name starts
            with an underscore)
        """  # noqa: D205
        super().__init__()
        self._classes_visited: set[type] = set()

        col = [
            self._make_substitution_pattern(old.replace(".", r"\."), new)
            for old, new in collapsible_submodules.items()
        ]

        self._intersphinx_collapsible_prefixes: list[tuple[Pattern[str], str]] = col
        self._collapse_private_modules = collapse_private_modules

    @abstractmethod
    def _make_substitution_pattern(
        self, old: str, new: str
    ) -> tuple[Pattern[str], str]:
        # create the regex substitution rule given a raw match and replacement patterns
        pass

    def collapse_module_paths(self, line: str) -> str:
        """
        In the given line, replace all module paths with their collapsed version.

        :param line: the line in which to collapse module paths
        :return: the resulting line with collapsed module paths
        """
        if self._collapse_private_modules:
            line = self._collapse_private_module_paths(line)

        for expanded, collapsed in self._intersphinx_collapsible_prefixes:
            line = expanded.sub(collapsed, line)

        return line

    @staticmethod
    def _collapse_private_module_paths(line: str) -> str:
        for (
            # e.g., "pytools.expression"
            public_module_path,
            # e.g., "._expression"
            private_module_path,
            # e.g., "Expression"
            item_name,
            # e.g., ".to_expression", or empty if the item itself is referenced
            member_names,
        ) in CollapseModulePaths.__RE_PRIVATE_MODULE_AND_ITEM.findall(line):
            module_path = public_module_path + private_module_path
            collapsed_path = public_module_path
            try:
                module = importlib.import_module(name=module_path)
                item = vars(module)[item_name]
                collapsed_path = public_module_prefix(item.__module__)
            except (KeyError, AttributeError, ModuleNotFoundError):
                if member_names:
                    # the item is not defined in the module, so the item may be a
                    # submodule rather than an object; leave the name as it is
                    continue

            line = line.replace(
                f"{module_path}.{item_name}", f"{collapsed_path}.{item_name}"
            )

        return line


@inheritdoc(match="""See superclass.""")
class CollapseModulePathsInDocstring(CollapseModulePaths, AutodocProcessDocstring):
    """
    Replace private module paths in docstrings with their public prefix.

    This allows object references to be matched by *intersphinx*.
    """

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        for i, line in enumerate(lines):
            lines[i] = self.collapse_module_paths(line)

    def _make_substitution_pattern(
        self, old: str, new: str
    ) -> tuple[Pattern[str], str]:
        return re.compile(f"(`~?){old}"), f"\\1{new}"


@inheritdoc(match="""See superclass.""")
class Replace3rdPartyDoc(AutodocProcessDocstring, metaclass=SingletonABCMeta):
    """
    Replace 3rd party docstrings with a reference to the 3rd party documentation.

    This is necessary for methods and attributes inherited from 3rd party packages,
    as these might use an incompatible format for docstrings.
    """

    __RE_ROOT_PACKAGE = re.compile(r"\w+(?=\.)")

    __RST_DIRECTIVE: Final = {
        "module": "mod",
        "class": "class",
        "exception": "exception",
        "function": "func",
        "method": "meth",
        "attribute": "attr",
        "property": "attr",
    }

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        reference: str | None
        if what in ("attribute", "property"):
            # the object represents the value of the attribute, or a property whose
            # getter may be a lambda, so we refer to the attribute of the class that
            # defines it
            reference = self._get_3rd_party_attribute_reference(name)
        else:
            reference = self._get_3rd_party_function_reference(name, obj)

        if reference is not None:
            # replace 3rd party docstring with cross-reference
            directive = Replace3rdPartyDoc.__RST_DIRECTIVE.get(what, what)
            del lines[:]
            lines.append(f"See :{directive}:`{reference}`")

    @staticmethod
    def _get_3rd_party_attribute_reference(name: str) -> str | None:
        # Get the full name of the attribute with the given full name in the class that
        # defines it, if that class is defined outside the package of the attribute's
        # documentation; else None.
        owner_name, _, attribute = name.rpartition(".")
        owner = _resolve_qualified_name(owner_name)
        if owner is None:
            log.debug("could not determine the class of %s", name)
            return None
        defining_class = next(
            (cls for cls in getattr(owner, "__mro__", ()) if attribute in cls.__dict__),
            None,
        )
        if defining_class is None or Replace3rdPartyDoc.__root_package(
            name
        ) == Replace3rdPartyDoc.__root_package(defining_class.__module__):
            return None
        if defining_class.__module__ == "builtins":
            return f"{defining_class.__qualname__}.{attribute}"
        return (
            f"{_public_module_name(defining_class)}."
            f"{defining_class.__qualname__}.{attribute}"
        )

    @staticmethod
    def _get_3rd_party_function_reference(name: str, obj: object) -> str | None:
        # Get the full name of the given function or method, if it is defined outside
        # the package of its documentation; else None.
        try:
            # if the object has an __objclass__ attribute, use that to determine the
            # module
            obj_module = getattr(obj, "__objclass__", obj).__module__
        except AttributeError:
            log.debug("could not determine module for %s", name)
            return None

        name_root_package = Replace3rdPartyDoc.__root_package(name)
        obj_root_package = (
            Replace3rdPartyDoc.__root_package(obj_module) if obj_module else None
        )
        if name_root_package == obj_root_package:
            return None

        if not isinstance(
            obj,
            (
                FunctionType,
                MethodType,
                method_descriptor,
                wrapper_descriptor,
                internal_function_or_method,
            ),
        ):
            log.warning("%r:%s is not a function or method", obj, type(obj))
            return None

        qualname: str = obj.__qualname__
        if not obj_module or obj_module == "builtins":
            return qualname
        return f"{public_module_prefix(obj_module)}.{qualname}"

    @staticmethod
    def __root_package(name: str) -> str:
        root_package_match = Replace3rdPartyDoc.__RE_ROOT_PACKAGE.match(name)
        return root_package_match[0] if root_package_match else ""


#
# auxiliary functions
#


def _get_bases(subclass: type, *, include_subclass: bool) -> Generator[type]:
    # get the base classes to document, replacing private base classes by their own
    # bases

    visited_classes: set[type] = set()

    def _inner(_subclass: type, *, _include_subclass: bool) -> Generator[type]:
        # ensure we have the non-generic origin class
        _subclass = typing.get_origin(_subclass) or _subclass

        if _subclass in visited_classes:
            return
        visited_classes.add(_subclass)

        # get the base classes; try generic bases first then fall back to regular
        # bases
        base_classes: tuple[type, ...] = (
            _get_generic_bases(_subclass) or _subclass.__bases__
        )

        # include the _subclass itself in the list of bases, if requested
        if _include_subclass:
            # noinspection PyTypeChecker
            base_classes = (_subclass, *base_classes)

        # get the names of all base classes; go up the class hierarchy in case of
        # hidden classes
        for base in base_classes:
            # exclude object and Generic types
            if base is object or typing.get_origin(base) is Generic:
                continue

            # exclude protected classes
            elif _class_name(base).startswith("_"):
                yield from _inner(base, _include_subclass=False)

            # all other classes will be listed as bases
            else:
                yield base

    return _inner(subclass, _include_subclass=include_subclass)


def _get_minimal_bases(class_: type) -> list[type]:
    bases_with_origin = [
        (base, typing.get_origin(base) or base)
        for base in set(_get_bases(class_, include_subclass=False))
    ]
    return [
        base
        for base, origin in bases_with_origin
        if not any(
            origin is not other and issubclass(other, origin)
            for _, other in bases_with_origin
        )
    ]


#: Marker for a forward reference that cannot be resolved to a value.
_UNRESOLVED = object()


def _forward_ref_value(forward_ref: ForwardRef) -> object:
    # Get the value a forward reference refers to, or _UNRESOLVED if it has not been
    # resolved
    if sys.version_info >= (3, 14):
        # ForwardRef no longer caches its value; evaluate it on demand, and
        # get the unresolved reference back if it cannot be evaluated
        # annotationlib only exists on Python 3.14 and later
        import annotationlib  # noqa: PLC0415

        value = forward_ref.evaluate(format=annotationlib.Format.FORWARDREF)
        return _UNRESOLVED if isinstance(value, ForwardRef) else value

    if forward_ref.__forward_evaluated__:
        return forward_ref.__forward_value__
    return _UNRESOLVED


def _class_tag(
    name: str,
    *,
    is_class: bool = True,
    is_local: bool = False,
    is_short: bool = False,
) -> str:
    # create a Sphinx cross-reference to a class or other object
    if is_local:
        name = f".{name}"
    if is_short:
        name = f"~{name}"
    if is_class:
        return f":class:`{name}`"
    return f":obj:`{name}`"


def _resolve_qualified_name(name: str) -> object | None:
    # Get the object with the given fully qualified name, e.g., "a.b.Outer.Inner":
    # import the longest prefix of the name that is a module, then look up the
    # remaining names as attributes; None if the object cannot be found.
    parts = name.split(".")
    for n_module_parts in range(len(parts), 0, -1):
        try:
            obj: object = importlib.import_module(".".join(parts[:n_module_parts]))
        except ImportError:
            continue
        for attribute in parts[n_module_parts:]:
            obj = _lookup_attribute(obj, attribute)
            if obj is None:
                return None
        return obj
    return None


def _is_deliberately_excluded(
    name: str, obj: object, *, parent: type, options: object
) -> bool:
    # Check whether autodoc excludes the given member of the given class for a reason
    # other than its missing docstring, mirroring the checks of autodoc
    # (sphinx.ext.autodoc._dynamic._member_finder._should_keep_member): the member is
    # mocked, listed in option exclude-members, or inherited from a class whose name
    # is listed in option inherited-members, or from one of its base classes.
    try:
        # public module of ismock, which re-imports it from a private module without
        # declaring it in __all__
        from sphinx.ext.autodoc.mock import ismock  # type: ignore[attr-defined]  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        pass
    else:
        if ismock(obj):
            return True

    exclude_members = _get_autodoc_option(options, "exclude_members")
    if exclude_members and name in exclude_members:
        return True

    inherited_members = _get_autodoc_option(options, "inherited_members")
    return bool(inherited_members) and _is_filtered_inherited_member(
        name, parent=parent, inherited_members=inherited_members
    )


def _get_autodoc_option(options: object, name: str) -> Any:  # noqa: ANN401
    # get an autodoc option from the options object of an autodoc event, which is a
    # mapping in older versions of Sphinx, with hyphens in the option names
    if isinstance(options, collections.abc.Mapping):
        return options.get(name.replace("_", "-"), options.get(name))
    return getattr(options, name, None)


def _is_filtered_inherited_member(
    name: str, *, parent: type, inherited_members: Iterable[str]
) -> bool:
    # Check whether option inherited-members excludes the member with the given name
    # of the given class, because the member is defined in a base class at or beyond
    # one of the named classes (the logic of
    # sphinx.ext.autodoc._dynamic._member_finder._is_filtered_inherited_member)
    inherited_names = set(inherited_members)
    seen: set[type] = set()
    for cls in parent.__mro__:
        if name in cls.__dict__:
            seen.add(cls)
        if (
            cls.__name__ in inherited_names
            and cls is not parent
            and any(issubclass(child, cls) for child in seen)
        ):
            return True
        if name in cls.__dict__:
            return False
        if name in _annotated_names(cls):
            return False
    return False


def _annotated_names(cls: type) -> Collection[str]:
    # Get the names of the attributes annotated in the body of the given class,
    # without evaluating the annotations: since Python 3.14 (PEP 649), accessing
    # __annotations__ evaluates them, which raises a NameError for names that are only
    # imported for type checking; this happens for third-party classes
    if sys.version_info >= (3, 14):
        # annotationlib only exists on Python 3.14 and later
        import annotationlib  # noqa: PLC0415

        return annotationlib.get_annotations(
            cls, format=annotationlib.Format.FORWARDREF
        ).keys()
    # before Python 3.14, annotations are evaluated when the class is defined, and
    # inspect.get_annotations only gets those of the class itself
    return inspect.get_annotations(cls).keys()


def _root_package(module_name: str) -> str:
    # get the root package of the module with the given name
    return module_name.partition(".")[0]


def _has_own_docstring(member: object) -> bool:
    # check whether a member as defined in a class body has a docstring of its own;
    # other values, e.g., numbers, only have the docstrings of their types
    if isinstance(member, (staticmethod, classmethod)):
        member = member.__func__
    if (
        inspect.isroutine(member)
        or inspect.isdatadescriptor(member)
        or inspect.ismethoddescriptor(member)
    ):
        return bool(getattr(member, "__doc__", None))
    return False


def _builtin_class_tag(cls: object) -> str:
    # get the reST reference to a class defined in the builtins module
    if cls is types.NoneType:
        # rendered as in unions, see AddInheritance._union_name
        return _class_tag("None", is_class=False)
    name: str = cls.__name__  # type: ignore[attr-defined]
    if getattr(builtins, name, None) is cls:
        return _class_tag(name)
    # some built-in classes are only accessible from module types, where they are
    # documented under different names, e.g., "function" as types.FunctionType
    for types_name, value in vars(types).items():
        if value is cls and not types_name.startswith("_"):
            return _class_tag(f"types.{types_name}", is_class=False, is_short=True)
    return _class_tag(name)


def _public_module_name(obj: object) -> str:
    # Get the name of the public module that exports the given object: the public
    # prefix of the module defining the object if it exports the object, else the
    # public submodule of that prefix that exports the object, with the shortest name.
    # E.g., numpy.typing for numpy.typing.ArrayLike, defined in numpy._typing.
    prefix = public_module_prefix(obj.__module__)
    target = typing.get_origin(obj) or obj
    name = _class_name(target).partition(".")[0]

    def _exports(module_name: str) -> bool:
        # a module does not export the name if the lookup fails for any reason, e.g.,
        # with an ImportError for an experimental scikit-learn estimator
        module = sys.modules.get(module_name)
        return module is not None and _lookup_attribute(module, name) is target

    if _exports(prefix):
        return prefix

    candidates = [
        module_name
        for module_name in list(sys.modules)
        if module_name.startswith(f"{prefix}.")
        and not any(part.startswith("_") for part in module_name.split("."))
        and _exports(module_name)
    ]
    return min(candidates, key=lambda m: (m.count("."), m), default=prefix)


def _class_name(cls: object) -> str:
    return cast("str", _class_attr(cls=cls, attr=["__qualname__", "__name__", "_name"]))


def _class_attr(cls: object, attr: list[str]) -> object:
    def _get_attr(_cls: object) -> object:
        # we try to get the class attribute
        for attr_name in attr:
            attr_value = getattr(_cls, attr_name, None)
            if attr_value is not None:
                return attr_value

        # if the attribute is not defined, this class is likely to have generic
        # arguments, so we re-try recursively with the origin (unless the origin
        # is the class itself to avoid infinite recursion)
        cls_origin = typing.get_origin(_cls)
        if cls_origin is not None and cls_origin != _cls:
            return _get_attr(cls_origin)
        # none of the attributes exist: raise an error
        msg = f"none of the attributes found in class {cls}: {', '.join(attr)}"
        raise AttributeError(msg)

    return _get_attr(_cls=typing.get_origin(cls) or cls)


class _TypeVarBindings:
    current_class: type[Any]
    _bindings: dict[
        type[Any],
        dict[
            TypeVar,
            type[Any] | TypeVar,
        ],
    ]

    def __init__(self, current_class: type[Any]) -> None:
        super().__init__()

        self.current_class = current_class
        self._bindings = self._get_parameter_bindings(
            cls=current_class, subclass_bindings={}
        )

    def resolve_parameter(
        self, defining_class: type[Any], parameter: TypeVar
    ) -> type[Any] | TypeVar:
        """
        Resolve a type parameter, substituting it with an actual type if possible.

        The parameter is substituted if it is bound to a type argument in the context of
        the current class; otherwise it is returned unchanged.

        :param defining_class: the class that introduced the type parameter; this is
            the current class itself, or a base class of the current class
        :param parameter: the type variable
        :return: the resolved parameter if bound to a type argument; else the original
            parameter as a type variable
        """
        return self._bindings.get(defining_class, {}).get(parameter, parameter)

    def _get_parameter_bindings(
        self,
        cls: type[Any],
        subclass_bindings: dict[TypeVar, type[Any] | TypeVar],
    ) -> dict[type[Any], dict[TypeVar, type[Any] | TypeVar]]:
        # get type variable bindings for all generic types defined in the class
        # hierarchy of the given parent class, applying the given bindings derived from
        # child classes

        # the type arguments of an annotated alias are those of the annotated type
        cls = cast("type[Any]", _unwrap_annotated(cls))

        # if arg cls has generic type parameters, it will have a corresponding
        cls_origin: type[Any] | None = _generic_class_origin(cls)

        class_bindings: dict[TypeVar, type[Any] | TypeVar]
        if cls_origin:
            class_bindings = {
                param: subclass_bindings.get(arg, arg) if subclass_bindings else arg
                for param, arg in zip(
                    _class_type_parameters(cls_origin),
                    typing.get_args(cls),
                    strict=False,
                )
            }
            cls = cls_origin
        else:
            # this class has no generic parameters of itself, so we adopt the existing
            # parameter bindings from the subclass(es)
            class_bindings = subclass_bindings

        superclass_bindings = {
            superclass: bindings
            for generic_superclass in _get_generic_bases(cls)
            for superclass, bindings in (
                self._get_parameter_bindings(
                    cls=generic_superclass, subclass_bindings=class_bindings
                ).items()
            )
            if bindings
        }

        if cls_origin:
            # we have generic type parameters in this class, so we remember the
            # associated bindings
            return {cls_origin: class_bindings, **superclass_bindings}
        # we have no generic type parameters in this class, so we return the
        # parameter bindings of the superclasses
        return superclass_bindings


class ResolveTypeVariables(AutodocBeforeProcessSignature, metaclass=SingletonABCMeta):
    """
    Resolve type variables that can be inferred from the context.

    Type variables can be inferred through generic class parameters or ``self``/``cls``
    special arguments.

    For example, the Sphinx documentation for the inherited method ``B.f`` in the
    following example will be rendered with the signature ``(x: int) -> int``:

    .. code-block:: python

        class A[T]:
            def f(self, x: T) -> T:
                return x

        class B(A[int]):
            pass

    Annotations are resolved with :func:`typing.get_type_hints`. If the annotations
    of a module of a package for which the type-checking hook
    (``pytools._type_checking.install_type_checking_hook``) is installed cannot be
    resolved, the original error is raised. For pytools and the package of the
    documented class, if the hook is installed but not for that package, a
    :class:`TypeError` naming the hook is raised; if no hook is installed at all, a
    warning is logged once per package and the annotations are left as they are.
    Unresolvable annotations of other packages are left as they are.
    """

    #: Cache of the original (unresolved) type hints of each processed function,
    #: keyed by function.
    original_signatures: dict[Any, dict[str, type[Any] | TypeVar]]

    _current_class: type[Any] | None
    _current_class_bindings: _TypeVarBindings | None
    _track_current_class: TrackCurrentClass
    # packages for which a missing type-checking hook has been reported
    _packages_without_hook: set[str]

    def __init__(self) -> None:
        super().__init__()

        self.original_signatures = {}
        self._current_class = None
        self._current_class_bindings = None
        self._track_current_class = TrackCurrentClass()
        self._packages_without_hook = set()

    def connect(self, app: Sphinx, priority: int | None = None) -> int:
        """
        Register this callback for :attr:`.AutodocBeforeProcessSignature.event`.

        Requires the :class:`.TrackCurrentClass` singleton to be connected to the same
        Sphinx application beforehand.

        :param app: the Sphinx application to register this processor with
        :param priority: the priority of this processor
        :return: a listener ID that can be used as an argument to
            :meth:`~sphinx.application.Sphinx.disconnect`.
        :raises RuntimeError: if :class:`.TrackCurrentClass` is not connected to the
            given Sphinx application, or if this callback is already connected to a
            Sphinx application
        """
        if TrackCurrentClass().app is not app:
            msg = (
                f"connect {TrackCurrentClass.__name__}() to the same app "
                f"before connecting {ResolveTypeVariables.__name__}()"
            )
            raise RuntimeError(msg)

        return super().connect(app, priority)

    def _resolve_function_signature(
        self, bindings: _TypeVarBindings, func: FunctionType
    ) -> None:
        # get the class in which the method has been defined
        defining_class: type[Any] | None = self._get_defining_class(func)
        if defining_class is None:
            # missing or unknown defining class: nothing to resolve in the signature
            return

        # get the actual signature object that we will modify
        signature = func.__annotations__
        if not signature:
            return

        # get the original signature and convert it to a list of (name, type) tuples
        signature_original_items = list(
            self._get_original_signature(func, defining_class).items()
        )

        # a type variable that annotates self or cls stands for the current class
        self_or_cls_type_var = self._get_self_or_cls_type_var(
            defining_class, func, signature_original_items
        )

        def _substitute_type_vars_in_type_expression(
            type_expression: type[Any] | TypeVar,
        ) -> type[Any] | TypeVar:
            # recursively substitute type vars with their resolutions
            if isinstance(type_expression, TypeVar):
                if self_or_cls_type_var is not None and (
                    type_expression == self_or_cls_type_var
                ):
                    # special case: substitute a type variable introduced by the
                    # initial self/cls argument of a dynamic or class method
                    return bindings.current_class
                # resolve type variables defined by Generic[] in the
                # class hierarchy
                return bindings.resolve_parameter(defining_class, type_expression)
            # dynamically resolve type variables inside nested type expressions
            return _substitute_generic_type_arguments(
                type_expression=type_expression,
                fn_substitute_type_vars=_substitute_type_vars_in_type_expression,
            )

        for name, tp in signature_original_items:
            signature[name] = _substitute_type_vars_in_type_expression(tp)

        self._update_stated_signature(func, signature)

    @staticmethod
    def _update_stated_signature(
        func: FunctionType, annotations: dict[str, Any]
    ) -> None:
        # Sphinx stores a copy of the signature in __signature__ if it preserves the
        # default values as written in the source code (autodoc_preserve_defaults), and
        # tools that read the signature, e.g., sphinx-autodoc-typehints, use that copy
        # instead of the annotations of the function. Apply the resolved annotations to
        # it, and keep everything else, in particular the default values.
        stated = getattr(func, "__signature__", None)
        if not isinstance(stated, inspect.Signature):
            return

        func.__signature__ = stated.replace(  # type: ignore[attr-defined]
            parameters=[
                (
                    parameter.replace(annotation=annotations[parameter.name])
                    if parameter.name in annotations
                    else parameter
                )
                for parameter in stated.parameters.values()
            ],
            return_annotation=annotations.get("return", stated.return_annotation),
        )

    def _get_self_or_cls_type_var(
        self,
        defining_class: type[Any],
        func: FunctionType,
        signature_items: list[tuple[str, type[Any] | TypeVar]],
    ) -> TypeVar | None:
        # Get the type variable that annotates the self or cls parameter of a dynamic
        # or class method, or None if there is none.
        # Self or cls is only annotated if it is the function's first parameter;
        # unannotated parameters are missing from the signature items.
        first_parameter = next(iter(inspect.signature(func).parameters), None)
        if not signature_items or signature_items[0][0] != first_parameter:
            return None

        arg_0_type = signature_items[0][1]
        method_type = self._get_method_type(defining_class, func)

        if method_type is METHOD_TYPE_DYNAMIC:
            # the annotation of self is a type variable
            return arg_0_type if isinstance(arg_0_type, TypeVar) else None

        if method_type is METHOD_TYPE_CLASS and typing.get_origin(arg_0_type) is type:
            # the annotation of cls is a type of a type variable
            arg_0_type_args = typing.get_args(arg_0_type)
            if len(arg_0_type_args) == 1 and isinstance(arg_0_type_args[0], TypeVar):
                return arg_0_type_args[0]

        return None

    def _resolve_attribute_signatures(self, cls: type[Any]) -> None:
        bindings: _TypeVarBindings = self._get_current_class_bindings()

        def _substitute_type_vars_in_type_expression(
            type_expression: type[Any] | TypeVar,
        ) -> type[Any] | TypeVar:
            # recursively substitute type vars with their resolutions
            if isinstance(type_expression, TypeVar):
                # resolve type variables defined by Generic[] in the
                # class hierarchy
                return bindings.resolve_parameter(cls, type_expression)
            return _substitute_generic_type_arguments(
                type_expression=type_expression,
                fn_substitute_type_vars=_substitute_type_vars_in_type_expression,
            )

        annotations = getattr(cls, "__annotations__", None)
        if annotations:
            cls.__annotations__ = {
                attr: _substitute_type_vars_in_type_expression(annotation)
                for attr, annotation in annotations.items()
            }

    @staticmethod
    def _get_defining_class(method: FunctionType) -> type[Any] | None:
        # get the class that defined the callable; None for a function, or if the
        # class cannot be looked up from the method's module, e.g., for a method of a
        # class defined inside a function (qualified name "f.<locals>.C.method")
        return _defining_class(method)

    @staticmethod
    def _get_method_type(defining_class: type[Any], func: FunctionType) -> int:
        # do we have a static or class method?
        try:
            raw_func = getattr_static(defining_class, func.__name__)
            if isinstance(raw_func, staticmethod):
                return METHOD_TYPE_STATIC
            if isinstance(raw_func, classmethod):
                return METHOD_TYPE_CLASS
        except AttributeError:
            # this should not happen, but we try to handle this gracefully
            log.warning(
                "failed to look up method %r in class %s",
                func.__name__,
                defining_class.__name__,
            )
        return METHOD_TYPE_DYNAMIC

    def _get_original_signature(
        self, func: FunctionType, defining_class: type[Any]
    ) -> dict[str, type[Any] | TypeVar]:
        # get the original signature as defined in the code
        signature_original: dict[str, type[Any] | TypeVar]
        try:
            signature_original = self.original_signatures[func]
        except KeyError:
            # Annotations are evaluated in the scope of the class body, so names defined
            # there, e.g., nested classes, must be resolved, too. The type parameters
            # of a class or method declared with a type parameter list are neither
            # global names nor class attributes, so get_type_hints only resolves them
            # in string annotations if we pass them on explicitly; names defined in the
            # class body shadow the type parameters of the class.
            localns: dict[str, Any] = {
                **{
                    p.__name__: p
                    for p in getattr(defining_class, "__type_params__", ())
                },
                **vars(defining_class),
                **{p.__name__: p for p in getattr(func, "__type_params__", ())},
            }
            try:
                signature_original = get_type_hints(func, localns=localns)
            except Exception as error:
                self._check_unresolvable_annotations(func, error)
                # We cannot fix annotations of 3rd party code, e.g., names that are
                # only imported when type checking: leave them as they are.
                log.debug(
                    "not resolving type variables of %s.%s: annotations cannot be "
                    "resolved",
                    func.__module__,
                    func.__qualname__,
                    exc_info=True,
                )
                signature_original = {}
            self.original_signatures[func] = signature_original
        return signature_original

    def _check_unresolvable_annotations(
        self, func: FunctionType, error: Exception
    ) -> None:
        # Raise an error if the annotations of the given function cannot be resolved,
        # and the function belongs to the documented packages: these are the packages
        # the type-checking hook is installed for, the package of the class currently
        # being documented, and pytools itself. Return if the function belongs to a
        # 3rd party package, whose annotations we cannot fix.
        package = func.__module__.partition(".")[0]
        if _is_hooked_module(func.__module__):
            # an error in our own code or in the documented project
            raise error

        bindings = self._current_class_bindings
        documented_packages = {"pytools"}
        if bindings is not None:
            documented_packages.add(bindings.current_class.__module__.partition(".")[0])
        if package not in documented_packages:
            return

        # without the hook, names that are imported only when type checking are
        # missing, and the signature would silently lose its annotations
        advice = (
            "If they refer to names imported in an 'if TYPE_CHECKING:' block, call "
            f"pytools._type_checking.install_type_checking_hook({package!r}) before "
            f"the first module of package {package!r} is imported, e.g., at the start "
            "of the Sphinx configuration"
        )

        if not _is_hook_installed():
            # The hook is not installed at all, e.g., by a Sphinx configuration that
            # predates it: leave the annotations as they are, as earlier versions did,
            # and warn once per package
            if package not in self._packages_without_hook:
                self._packages_without_hook.add(package)
                log.warning(
                    "not resolving type variables in package %s, whose annotations "
                    "cannot be resolved, e.g., %s.%s: %s. %s",
                    package,
                    func.__module__,
                    func.__qualname__,
                    error,
                    advice,
                )
            return

        msg = (
            f"cannot resolve the annotations of {func.__module__}.{func.__qualname__}: "
            f"{error}. {advice}"
        )
        raise TypeError(msg) from error

    def _get_method_bindings(
        self, method: FunctionType, defining_class: type[Any]
    ) -> _TypeVarBindings:
        # get the type variable bindings for the class in which an unbound method is
        # processed
        bindings: _TypeVarBindings
        if method.__name__ in ["__init__", "__init_subclass__", "__new__"] or (
            method.__name__ == "__call__" and issubclass(defining_class, type)
        ):
            # special case of class initializer, this usually means that we are
            # starting to document a new class, or refer to a special method
            # of a metaclass
            bindings = self._update_current_class(defining_class)
        else:
            bindings = self._get_current_class_bindings()

        if not issubclass(bindings.current_class, defining_class):
            # autodoc may continue with the members of an enclosing class after it
            # has documented a nested class
            enclosing = self._track_current_class.restore_enclosing_class(
                defining_class
            )
            if enclosing is not None:
                bindings = self._update_current_class(enclosing)

        if not issubclass(bindings.current_class, defining_class):
            msg = (
                f"current class {bindings.current_class.__name__} "
                f"is not a subclass of the class of unbound method "
                f"{method.__qualname__}, class={defining_class}"
            )
            # an inconsistent state rather than an invalid argument type
            raise RuntimeError(msg)  # noqa: TRY004

        return bindings

    @override
    def process(self, app: Sphinx, obj: object, bound_method: bool) -> None:
        """
        Resolve the type variables in the signature of a method.

        The method belongs to the class currently being processed by autodoc.

        :param app: the Sphinx application object
        :param obj: the object itself
        :param bound_method: indicates an object is bound method or not
        :raises TypeError: if arg ``obj`` is a method bound to an instance rather than
            to a class, or if the annotations of a function of pytools or of the
            package of the documented class cannot be resolved while the type-checking
            hook is installed for other packages only
        :raises RuntimeError: if no class is currently being processed, or if arg
            ``obj`` is a method of a class other than the class currently being
            processed or one of its base classes
        """
        current_class = self._track_current_class.current_class
        if current_class is not None:
            self._update_current_class(current_class)

        if isinstance(obj, FunctionType):
            # instance method definitions are unbound, so we need to determine
            # the class we are currently in from context

            bindings: _TypeVarBindings
            if obj.__name__ == obj.__qualname__:
                # this is a function, not a method
                return

            defining_class = self._get_defining_class(obj)
            if defining_class is None:
                # the class cannot be looked up from the function's module, e.g.,
                # for a function defined inside another function, such as accessors
                # of properties created by a decorator: there are no type variables
                # of a class to bind
                log.debug(
                    "not resolving type variables of %s.%s: no defining class found",
                    obj.__module__,
                    obj.__qualname__,
                )
                return

            bindings = self._get_method_bindings(obj, defining_class)
            self._resolve_function_signature(bindings=bindings, func=obj)

        elif isinstance(obj, MethodType):
            # class method definitions are bound, so we can infer the current class
            cls = obj.__self__
            if not isinstance(cls, type):
                msg = (
                    f"expected a class method, but {obj.__qualname__} is bound to "
                    f"an instance of {type(cls).__name__}"
                )
                raise TypeError(msg)

            bindings = self._get_current_class_bindings()
            if bindings.current_class is not cls:
                msg = (
                    f"bindings are for class {bindings.current_class.__name__}, "
                    f"but bound method {obj.__qualname__} belongs to {cls.__name__}"
                )
                raise RuntimeError(msg)

            self._resolve_function_signature(
                bindings=bindings, func=cast("FunctionType", obj.__func__)
            )

    def _get_current_class_bindings(self) -> _TypeVarBindings:
        # get the type variable bindings for the class currently being processed
        bindings = self._current_class_bindings
        if bindings is None:
            msg = "no class is currently being processed"
            raise RuntimeError(msg)
        return bindings

    def _update_current_class(self, cls: type[Any]) -> _TypeVarBindings:
        bindings: _TypeVarBindings | None = self._current_class_bindings

        if bindings is None or bindings.current_class is not cls:
            # we're visiting a new class
            log.debug("visiting new class %s", cls.__name__)

            # create a TypeVar bindings object for this class
            bindings = self._current_class_bindings = _TypeVarBindings(cls)

            # and resolve type variables in type annotations for class attributes
            self._resolve_attribute_signatures(cls=cls)

        return bindings


@inheritdoc(match="""See superclass.""")
class TrackCurrentClass(AutodocProcessSignature, metaclass=SingletonABCMeta):
    """
    Keep track of the class currently being processed by autodoc.

    This is required to attribute unbound methods to the correct class, e.g.,
    in class :class:`.ResolveTypeVariables`.
    """

    #: The class currently being processed by autodoc.
    current_class: type[Any] | None

    # the class currently being processed, preceded by the classes it is nested in
    _class_stack: list[type[Any]]

    def __init__(self) -> None:
        super().__init__()

        self.current_class = None
        self._class_stack = []

    def restore_enclosing_class(self, cls: type[Any]) -> type[Any] | None:
        """
        Return to the class that autodoc continues to process after a nested class.

        Autodoc documents the members of a class one after the other, including nested
        classes with all their members, and then continues with the remaining members
        of the enclosing class. Drops the nested classes from the tracked classes, up
        to the innermost class that is a subclass of the given class.

        :param cls: the class that defines the member that autodoc processes
        :return: the new current class, or ``None`` if no tracked class is a subclass
            of ``cls``
        """
        stack = self._class_stack
        while stack and not issubclass(stack[-1], cls):
            stack.pop()
        self.current_class = stack[-1] if stack else None
        return self.current_class

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        signature: str | None,
        return_annotation: str | None,
    ) -> tuple[str | None, str | None] | None:
        """See superclass."""
        if what == "class":
            cls = cast("type", obj)
            stack = self._class_stack
            # keep the enclosing classes of a nested class, drop all other classes
            while stack and not (
                cls.__module__ == stack[-1].__module__
                and cls.__qualname__.startswith(f"{stack[-1].__qualname__}.")
            ):
                stack.pop()
            stack.append(cls)
            self.current_class = cls

        return None


class IncludeUndocumented3rdPartyMembers(AutodocSkipMember, metaclass=SingletonABCMeta):
    """
    Include undocumented members that a class inherits from 3rd party classes.

    Autodoc skips members without a docstring, but the method and attribute
    summaries of a class list all its public members, so that their links to
    undocumented members inherited from 3rd party classes would not resolve. This
    callback includes these members in the documentation, where
    :class:`.Replace3rdPartyDoc` refers to the documentation of their 3rd party
    package.

    A member is 3rd party if the class that defines it belongs to a different root
    package than the class being documented. Undocumented members defined in the
    documented package remain skipped, so that links to them still fail to resolve.

    The class being documented is obtained from :class:`.TrackCurrentClass`.
    """

    def __init__(self) -> None:
        super().__init__()
        self._track_current_class = TrackCurrentClass()

    @override
    def connect(self, app: Sphinx, priority: int | None = None) -> int:
        """
        Register this callback for :attr:`.AutodocSkipMember.event`.

        Requires the :class:`.TrackCurrentClass` singleton to be connected to the same
        Sphinx application beforehand.

        :param app: the Sphinx application to register this processor with
        :param priority: the priority of this processor
        :return: a listener ID that can be used as an argument to
            :meth:`~sphinx.application.Sphinx.disconnect`.
        :raises RuntimeError: if :class:`.TrackCurrentClass` is not connected to the
            given Sphinx application, or if this callback is already connected to a
            Sphinx application
        """
        if TrackCurrentClass().app is not app:
            msg = (
                f"connect {TrackCurrentClass.__name__}() to the same app "
                f"before connecting {IncludeUndocumented3rdPartyMembers.__name__}()"
            )
            raise RuntimeError(msg)

        return super().connect(app, priority)

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        skip: bool,
        options: object,
    ) -> bool | None:
        """
        Include a member skipped by autodoc if it is an undocumented 3rd party member.

        :param app: the Sphinx application object
        :param what: the type of the object which the docstring belongs to
        :param name: the name of the member
        :param obj: the member itself
        :param skip: a boolean indicating if autodoc will skip this member if the user
            handler does not override the decision
        :param options: the options given to the directive
        :return: ``False`` to include an undocumented member inherited from a 3rd
            party class; ``None`` to leave the decision to autodoc
        """
        if not skip or what != "class" or name.startswith("_"):
            return None

        current_class = self._track_current_class.current_class
        if current_class is None:
            return None

        defining_class = next(
            (cls for cls in current_class.__mro__ if name in cls.__dict__), None
        )
        if defining_class is None or _has_own_docstring(defining_class.__dict__[name]):
            return None

        if _is_deliberately_excluded(name, obj, parent=current_class, options=options):
            # autodoc skips the member for another reason than its missing docstring
            return None

        if _root_package(defining_class.__module__) == _root_package(
            current_class.__module__
        ):
            # an undocumented member of the documented package: keep skipping it
            return None

        return False


@inheritdoc(match="""See superclass.""")
class RenamePrivateArguments(AutodocBeforeProcessSignature, metaclass=SingletonABCMeta):
    """
    Rename private argument names to their original names given in the source code.

    For example, arg ``__x`` of method ``f`` in

    .. code-block:: python

        class A:
            def f(self, __x: int) -> None:
                ...

    will be renamed from its internal, private name ``_A__x`` back to ``__x``.
    """

    @override
    def process(self, app: Sphinx, obj: object, bound_method: bool) -> None:
        """See superclass."""
        if not (bound_method or isinstance(obj, FunctionType)):
            return

        private_prefix = self._get_private_prefix(obj)
        if private_prefix is None:
            return

        # rename the private names in the annotations, if there are any
        annotations: dict[str, Any] | None = getattr(obj, "__annotations__", None)
        if annotations is not None:
            self._rename_keys(annotations, private_prefix)

        # rename the private names of keyword-only arguments in their defaults
        kwdefaults: dict[str, Any] | None = getattr(obj, "__kwdefaults__", None)
        if kwdefaults is not None:
            self._rename_keys(kwdefaults, private_prefix)

        # rename the private names of arguments and variables in the code object
        code: CodeType | None = getattr(obj, "__code__", None)
        if code is not None:
            self._rename_variables(obj, code, private_prefix)

    @staticmethod
    def _get_private_prefix(obj: object) -> str | None:
        # Get the prefix of mangled private names in the class that the function is a
        # member of, or None if the function is not a method or the class does not
        # mangle names.
        try:
            qualname: str = obj.__qualname__  # type: ignore[attr-defined]
        except AttributeError:
            return None

        # get the name of the class that the function is a member of
        container_qualname = qualname.rpartition(".")[0]
        if not container_qualname:
            return None

        # Python strips leading underscores from the class name when mangling, and
        # does not mangle names at all in classes whose names consist of underscores
        class_name = container_qualname.rpartition(".")[2].lstrip("_")
        if not class_name:
            return None

        return f"_{class_name}__"

    @staticmethod
    def _public_name(name: str, private_prefix: str) -> str:
        # restore the name as it was written in the source code
        if name.startswith(private_prefix):
            return name[len(private_prefix) - 2 :]
        return name

    @classmethod
    def _rename_keys(cls, annotations: dict[str, Any], private_prefix: str) -> None:
        for name, annotation in list(annotations.items()):
            public_name = cls._public_name(name, private_prefix)
            if public_name != name:
                del annotations[name]
                annotations[public_name] = annotation

    @classmethod
    def _rename_variables(
        cls, obj: object, code: CodeType, private_prefix: str
    ) -> None:
        variable_names = code.co_varnames
        if any(name.startswith(private_prefix) for name in variable_names):
            # the code of a bound method is read-only
            with contextlib.suppress(AttributeError):
                obj.__code__ = code.replace(  # type: ignore[attr-defined]
                    co_varnames=tuple(
                        cls._public_name(name, private_prefix)
                        for name in variable_names
                    ),
                )


@inheritdoc(match="""See superclass.""")
class DocumentTypeAliases(AutodocProcessDocstring, metaclass=SingletonABCMeta):
    """
    Document the type aliases exported by a module.

    Appends a section with an entry for each type alias to the docstring of the
    module that exports it. Only type aliases declared with the ``type`` statement are
    documented; see :func:`.get_public_aliases`.

    *sphinx-autodoc-typehints* refers to the documented aliases by name in type hints.
    """

    @override
    def process(
        self,
        app: Sphinx,
        what: str,
        name: str,
        obj: object,
        options: object,
        lines: list[str],
    ) -> None:
        """See superclass."""
        if what != "module":
            return

        aliases = get_public_aliases(name)
        if not aliases:
            return

        lines.extend(["", "============", "Type aliases", "============", ""])
        for alias_name, alias in aliases.items():
            # PEP 695 notation: the type parameters follow the alias name
            type_params = _format_type_parameters(
                getattr(alias, "__type_params__", ()), _format_alias_definition
            )
            lines.extend(
                [
                    f".. py:type:: {alias_name}{type_params}",
                    f"   :module: {name}",
                    f"   :canonical: {_format_alias_definition(_alias_value(alias))}",
                    "",
                ]
            )
            lines.extend(
                f"   {line}" if line else ""
                for line in _get_alias_doc(public_module=name, name=alias_name)
                .strip()
                .splitlines()
            )
            lines.append("")


#
# Private auxiliary functions
#


_SPECIAL_ALIAS_NAMES: dict[object, str] = {
    None: "None",
    type(None): "None",
    Ellipsis: "...",
}


def _defining_class(method: object) -> type | None:
    # get the class that defines a method, by following the method's qualified name
    # from its module; None if the class cannot be determined, e.g., for a method of
    # a class defined inside a function
    try:
        container: object = sys.modules[getattr(method, "__module__", "")]
        qualname: str = getattr(method, "__qualname__", "")
    except KeyError:
        return None

    defining_class: type | None = None
    for name in qualname.split(".")[:-1]:
        container = _lookup_attribute(container, name)
        if not isinstance(container, type):
            return None
        defining_class = container
    return defining_class


_TYPE_PARAMETER_CLASSES = (TypeVar, ParamSpec, TypeVarTuple)


def _type_parameter_label(param: object) -> str:
    # the name of a type parameter, with the prefix used in its declaration
    name: str = param.__name__  # type: ignore[attr-defined]
    if isinstance(param, TypeVarTuple):
        return f"*{name}"
    if isinstance(param, ParamSpec):
        return f"**{name}"
    return name


def _format_type_parameter(param: object, fn_format: Callable[[Any], str]) -> str:
    # format a type parameter using the syntax of PEP 695:
    #   T, T: int, T: (int, str), *Ts, **P, and defaults such as T = int
    result = _type_parameter_label(param)

    if isinstance(param, TypeVar):
        constraints = param.__constraints__
        if constraints:
            result += f": ({', '.join(map(fn_format, constraints))})"
        elif param.__bound__ is not None:
            result += f": {fn_format(param.__bound__)}"

    # defaults were added in Python 3.13; has_default() is not available before
    has_default = getattr(param, "has_default", None)
    if has_default is not None and has_default():
        default = param.__default__  # type: ignore[attr-defined]
        result += f" = {fn_format(default)}"

    return result


def _format_type_parameters(
    params: Iterable[object], fn_format: Callable[[Any], str]
) -> str:
    # format a type parameter list as ``[T, U: int]``; empty if there are no parameters
    formatted = [_format_type_parameter(param, fn_format) for param in params]
    return f"[{', '.join(formatted)}]" if formatted else ""


def _alias_value(alias: object) -> object:
    # get the value of a type alias declared with the type statement
    return alias.__value__ if is_type_alias_type(alias) else alias


def _format_alias_definition(alias: object) -> str:
    # format the definition of a type alias, referring to forward references and
    # nested type aliases by name
    if isinstance(alias, ForwardRef):
        return alias.__forward_arg__
    if isinstance(alias, list):
        return f"[{', '.join(map(_format_alias_definition, alias))}]"
    if alias in _SPECIAL_ALIAS_NAMES:
        return _SPECIAL_ALIAS_NAMES[alias]

    origin = typing.get_origin(alias)
    if origin is None:
        # a class, a type alias, or a forward reference given as a string
        return str(getattr(alias, "__name__", alias))

    args = list(map(_format_alias_definition, typing.get_args(alias)))
    if origin in (Union, UnionType):
        return " | ".join(args)
    return f"{getattr(origin, '__name__', origin)}[{', '.join(args)}]"


def _get_alias_doc(public_module: str, name: str) -> str:
    # get the documentation comment of a type alias, which is defined in a private
    # submodule of the public module
    try:
        from sphinx.pycode import ModuleAnalyzer  # noqa: PLC0415 (optional)
    except ImportError:
        return ""

    prefix = f"{public_module}."
    for module_name in sorted(sys.modules):
        if module_name.startswith(prefix):
            try:
                attr_docs = ModuleAnalyzer.for_module(module_name).find_attr_docs()
            except Exception:  # noqa: BLE001, S112
                # modules without source code cannot be analysed
                continue
            try:
                return "\n".join(attr_docs["", name])
            except KeyError:
                continue
    return ""


def _substitute_generic_type_arguments(
    type_expression: type[Any] | TypeVar,
    fn_substitute_type_vars: typing.Callable[
        [type[Any] | TypeVar], type[Any] | TypeVar
    ],
) -> type[Any] | TypeVar:
    # dynamically resolve type variables inside nested type expressions

    if is_type_alias_type(type_expression):
        # type aliases are referred to by name in the documentation; we keep the
        # alias object, which get_type_hints() does not expand, and which does not
        # depend on the name under which the documented module imported the alias
        return cast("type[Any]", type_expression)

    type_args: tuple[list[type[Any] | TypeVar] | type[Any] | TypeVar, ...] = (
        typing.get_args(type_expression)
    )

    if type_args:
        if isinstance(type_expression, UnionType):
            # typing.Union is needed to rebuild the union with substituted arguments;
            # it must retain all members, not just the first two
            type_expression = Union[type_args]  # noqa: UP007
        return _copy_generic_type_with_arguments(
            type_expression=type_expression,
            new_arguments=tuple(
                (
                    list(map(fn_substitute_type_vars, arg))
                    if isinstance(arg, list)
                    else fn_substitute_type_vars(arg)
                )
                for arg in type_args
            ),
        )
    return type_expression


def _copy_generic_type_with_arguments(
    type_expression: type[Any] | TypeVar,
    new_arguments: tuple[list[type[Any] | TypeVar] | type[Any] | TypeVar, ...],
) -> type[Any] | TypeVar:
    # create a copy of the given type expression, replacing its type arguments with
    # the given new arguments

    origin = typing.get_origin(type_expression)
    if origin is None:
        msg = f"expected a generic type expression, got {type_expression!r}"
        raise TypeError(msg)

    try:
        copy_with: Callable[
            [
                tuple[
                    list[type[Any] | TypeVar] | type[Any] | TypeVar,
                    ...,
                ]
            ],
            type[Any] | TypeVar,
        ] = type_expression.copy_with  # type: ignore[union-attr]
    except AttributeError:
        # this is a generic type that does not support copying
        return cast("type[Any]", origin[new_arguments])

    # unpack callable args, since copy_with() expects a flat tuple
    # (arg_1, arg_2, ..., arg_n, return)
    # instead of ([arg_1, arg_2, ..., arg_n], return)
    if (origin is collections.abc.Callable) and isinstance(new_arguments[0], list):
        new_arguments = (*new_arguments[0], *new_arguments[1:])

    return copy_with(new_arguments)


def _get_generic_bases(class_: type) -> tuple[type, ...]:
    """
    Get the generic bases of a class, as stated in its definition.

    Unlike ``__orig_bases__``, does not return the generic bases of a superclass if the
    given class has no generic bases of its own.

    :param class_: class to get the generic bases for, or a generic alias of a class,
        possibly wrapped in :data:`typing.Annotated`
    :return: the generic base classes of the given class
    """
    class_ = cast("type", _unwrap_annotated(class_))
    origin = typing.get_origin(class_) or class_
    if not isinstance(origin, type):
        return ()
    return cast("tuple[type, ...]", vars(origin).get("__orig_bases__", ()))


def _generic_class_origin(tp: object) -> type[Any] | None:
    # Get the class of a generic alias of a class, e.g., A for A[int], list for
    # list[int], or None if the given object is not such an alias; special forms such as
    # unions, tuples and callables do not count. Annotated types are unwrapped on every
    # Python version, e.g., Annotated[list[int], "x"] gives list, so typing.Annotated
    # (a class on Python 3.12) is never returned.
    origin = typing.get_origin(_unwrap_annotated(tp))
    if not isinstance(origin, type) or origin in (
        tuple,
        UnionType,
        collections.abc.Callable,
    ):
        return None
    return origin


def _unwrap_annotated(tp: object) -> object:
    # get the type that an Annotated[...] type expression annotates; any other object
    # is returned unchanged
    while typing.get_origin(tp) is typing.Annotated:
        tp = typing.get_args(tp)[0]
    return tp
