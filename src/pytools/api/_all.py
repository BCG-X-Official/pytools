# Copyright (C) 2019-2026 Boston Consulting Group

"""
Validation of ``__all__`` declarations and of type annotations, for use in unit tests.
"""

import logging
import typing
from collections.abc import Collection, Iterator
from importlib import import_module
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Any, get_type_hints

from ._aliases import (
    _class_namespace,
    _iter_member_functions,
    _with_type_params,
    is_type_alias_type,
)

log = logging.getLogger(__name__)

__all__ = [
    "validate__all__declarations",
    "validate_annotations",
]


#
# Constants
#

# the classes of type parameters, which are not considered declarations;
# typing_extensions, if installed, may provide its own implementations
_TYPE_PARAMETER_MODULES: list[ModuleType] = [typing]
try:
    import typing_extensions
except ImportError:  # pragma: no cover
    pass
else:
    _TYPE_PARAMETER_MODULES.append(typing_extensions)
_TYPE_PARAMETER_TYPES: tuple[type, ...] = tuple(
    {
        getattr(module, name)
        for module in _TYPE_PARAMETER_MODULES
        for name in ("TypeVar", "ParamSpec", "TypeVarTuple")
    }
)


#
# Functions
#


def validate__all__declarations(
    root_module: ModuleType,
    *,
    allow_global_constants: Collection[str] = (),
    allow_imported_definitions: Collection[str] = (),
) -> None:
    """
    Validate the ``__all__`` declarations of a module and its submodules.

    The convention is to define all public items in private submodules, list them in
    the ``__all__`` declaration of the private submodule, and import them into the
    public package one level up with ``from ._submodule import *``.

    For each module in the file system directory of the root module, including private
    modules and the root module itself, verifies that:

    - ``__all__`` includes all public functions, classes and type aliases (declared
      with the ``type`` statement) that are defined in the module
    - ``__all__`` only lists names that are defined in the module, without duplicates
    - ``__all__`` does not list global constants, i.e., objects other than classes,
      functions and type aliases, such as numbers, strings or class instances; these
      provide less context than constants defined inside classes, and cannot be
      properly documented
    - ``__all__`` does not list plain type expressions such as ``int | None`` or
      ``tuple[T, T]``; exported type aliases must be declared with the ``type``
      statement
    - ``__all__`` does not list definitions imported from other modules
    - ``__all__`` lists each type alias under the name it was declared with; this
      prevents exporting the same alias under multiple names

    Type variables, parameter specifications, type variable tuples and modules are
    ignored.

    Intended for use in a unit test, e.g.:

    .. code-block:: python

        def test_all_declarations() -> None:
            validate__all__declarations(my_package)

    :param root_module: the root module to validate
    :param allow_global_constants: the fully qualified names of global constants that
        may be listed in ``__all__``, e.g., ``"my_package._module.MY_CONSTANT"``
    :param allow_imported_definitions: the fully qualified names, in the importing
        module, of imported definitions that may be listed in ``__all__``, e.g.,
        ``"my_package._module.ImportedClass"``
    :raise ValueError: one or more modules violate the above rules; the error message
        lists all violations
    """
    allowed_constants = set(allow_global_constants)
    allowed_imports = set(allow_imported_definitions)
    used_exceptions: set[str] = set()
    errors: list[str] = []

    for module in _iter_modules(root_module):
        module_errors = _validate_module_all(
            module,
            allowed_constants=allowed_constants,
            allowed_imports=allowed_imports,
            used_exceptions=used_exceptions,
        )
        if module_errors:
            errors.append(
                f"module {module.__name__}:\n"
                + "\n".join(f"  {error}" for error in module_errors)
            )

    stale_exceptions = (allowed_constants | allowed_imports) - used_exceptions
    if stale_exceptions:
        errors.append(
            "allowed exceptions that are not needed: "
            + ", ".join(sorted(stale_exceptions))
        )

    if errors:
        msg = "invalid __all__ declarations:\n" + "\n".join(errors)
        raise ValueError(msg)


def validate_annotations(root_module: ModuleType) -> None:
    """
    Validate that all type annotations of the public API of a package can be resolved.

    For each module in the file system directory of the root module, including private
    modules and the root module itself, resolves the type annotations of each class
    and function listed in the module's ``__all__`` declaration using
    :func:`typing.get_type_hints`. For classes, this includes the annotations of the
    class itself, and of the functions, class and static methods, properties, and
    nested classes defined in the class.

    Annotations that cannot be resolved, e.g., because they refer to names that are
    only imported when type checking, would break the generated documentation.

    Intended for use in a unit test, e.g.:

    .. code-block:: python

        def test_annotations() -> None:
            validate_annotations(my_package)

    :param root_module: the root module to validate
    :raise ValueError: one or more annotations cannot be resolved; the error message
        lists all failures
    """
    errors: list[str] = []

    for module in _iter_modules(root_module):
        module_name = module.__name__
        for name in getattr(module, "__all__", ()):
            obj = getattr(module, name, None)
            if getattr(obj, "__module__", None) == module_name:
                errors.extend(_validate_annotations(obj, module_name=module_name))

    if errors:
        msg = "unresolvable type annotations:\n" + "\n".join(
            f"  {error}" for error in errors
        )
        raise ValueError(msg)


#
# Private auxiliary functions
#


def _validate_module_all(
    module: ModuleType,
    *,
    allowed_constants: set[str],
    allowed_imports: set[str],
    used_exceptions: set[str],
) -> list[str]:
    # validate the __all__ declaration of a single module; return the violations

    module_name = module.__name__
    namespace = vars(module)
    all_: list[str] = list(namespace.get("__all__", ()))

    errors: list[str] = []

    duplicates = sorted({name for name in all_ if all_.count(name) > 1})
    if duplicates:
        errors.append(f"listed more than once in __all__: {', '.join(duplicates)}")

    missing = sorted(set(_iter_public_declarations(module)) - set(all_))
    if missing:
        errors.append(f"missing from __all__: {', '.join(missing)}")

    for name in sorted(set(all_)):
        if name not in namespace:
            errors.append(f"listed in __all__ but not defined: {name}")
        else:
            errors.extend(
                _validate_exported_object(
                    name,
                    namespace[name],
                    module_name=module_name,
                    allowed_constants=allowed_constants,
                    allowed_imports=allowed_imports,
                    used_exceptions=used_exceptions,
                )
            )

    return errors


def _validate_exported_object(
    name: str,
    obj: object,
    *,
    module_name: str,
    allowed_constants: set[str],
    allowed_imports: set[str],
    used_exceptions: set[str],
) -> Iterator[str]:
    # validate an object listed in the __all__ declaration of a module; yield the
    # violations

    qualified_name = f"{module_name}.{name}"
    obj_module = getattr(obj, "__module__", None)

    if typing.get_origin(obj) is not None:
        # a subscripted generic or a union, e.g., tuple[T, T] or int | None
        yield (
            "type expression listed in __all__, declare exported type aliases "
            f"with the type statement: {name}"
        )
    elif not _is_definition(obj):
        if qualified_name in allowed_constants:
            used_exceptions.add(qualified_name)
        else:
            yield f"global constant listed in __all__: {name}"
    elif obj_module != module_name:
        if qualified_name in allowed_imports:
            used_exceptions.add(qualified_name)
        else:
            yield f"listed in __all__ but defined in module {obj_module}: {name}"

    # checked independently of the above, so that allowing an imported alias
    # does not permit exporting it under a different name
    if is_type_alias_type(obj) and obj.__name__ != name:
        yield (
            f"type alias {obj.__name__} is listed in __all__ under a different "
            f"name: {name}"
        )


def _iter_public_declarations(module: ModuleType) -> Iterator[str]:
    # get all public declarations in the module: public names bound to objects that
    # are defined in the module

    module_name = module.__name__
    for name, value in vars(module).items():
        if (
            # ignore private declarations
            not name.startswith("_")
            # ignore type parameters and imported modules
            and not isinstance(value, (*_TYPE_PARAMETER_TYPES, ModuleType))
            # ignore objects from other modules, or objects lacking a module ascription
            and getattr(value, "__module__", None) == module_name
            # ignore constants, including instances of classes defined in the module
            and _is_definition(value)
        ):
            yield name


def _is_definition(obj: object) -> bool:
    # check whether an object is a definition, i.e., a class, a function (including
    # callables created by decorators), or a type alias; everything else, including
    # instances of classes, is a constant
    return is_type_alias_type(obj) or hasattr(obj, "__qualname__")


def _validate_annotations(obj: object, *, module_name: str) -> Iterator[str]:
    # resolve the annotations of a class or function, and of the members of a class;
    # yield a message for each failure

    if isinstance(obj, type):
        yield from _resolve(obj, localns=None)
        localns = _class_namespace(obj)
        nested_prefix = f"{obj.__qualname__}."
        for member in vars(obj).values():
            if isinstance(member, type):
                # only descend into classes defined inside this class; other
                # class-valued attributes, e.g., a reference of the class to itself,
                # would lead to infinite recursion
                if member.__module__ == module_name and member.__qualname__.startswith(
                    nested_prefix
                ):
                    yield from _validate_annotations(member, module_name=module_name)
            else:
                for function in _iter_member_functions(member):
                    if function.__module__ == module_name:
                        yield from _resolve(function, localns=localns)

    elif isinstance(obj, FunctionType):
        yield from _resolve(obj, localns=None)


def _resolve(
    obj: type | FunctionType, *, localns: dict[str, Any] | None
) -> Iterator[str]:
    # resolve the annotations of a class or function; yield a message on failure

    # unwrap decorated functions to get the underlying function
    while isinstance(obj, FunctionType) and hasattr(obj, "__wrapped__"):
        obj = obj.__wrapped__

    try:
        get_type_hints(obj, localns=_with_type_params(obj, localns))
    except Exception as e:  # noqa: BLE001 (report all failures, of any kind)
        yield f"{obj.__module__}.{obj.__qualname__}: {type(e).__name__}: {e}"


def _iter_modules(root_module: ModuleType) -> Iterator[ModuleType]:
    # import and iterate the root module and, if it is a package, all modules in its
    # directory, including private modules and subpackages

    # get the path to the root module in the file system; check that it is not None
    root_file = root_module.__file__
    if root_file is None:
        msg = f"root module {root_module} does not have a file path"
        raise ValueError(msg)

    root_path = Path(root_file)
    if root_path.name != "__init__.py":
        # the root module is not a package
        yield root_module
        return

    root_dir = root_path.parent
    log.debug("scanning .py files in path: %s", root_dir)
    for module_name in sorted(
        _iter_module_names(root_dir, root_name=root_module.__name__)
    ):
        yield import_module(module_name)


def _iter_module_names(root_dir: Path, *, root_name: str) -> Iterator[str]:
    # recursively get the names of all modules in the directory of the root package,
    # including private modules and subpackages

    for file in root_dir.rglob("*.py"):
        # the module path is the file path without the suffix; or the directory
        # path in case of an __init__.py file
        module_path = (
            file.parent if file.name == "__init__.py" else file.with_suffix("")
        )

        # join the parts of the path that's relative to the root directory with dots,
        # and prepend the name of the root package
        yield ".".join((root_name, *module_path.relative_to(root_dir).parts))
