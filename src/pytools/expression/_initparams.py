# Copyright (C) 2019-2026 Boston Consulting Group

"""
Implementation of introspection functions.
"""

import logging
from collections.abc import Collection

from pytools.api import get_init_params
from pytools.expression import Expression
from pytools.expression.atomic import Id

log = logging.getLogger(__name__)

__all__ = [
    "expression_from_init_params",
]


def expression_from_init_params(
    obj: object,
    *,
    ignore_null: bool = False,
    ignore_empty: bool = False,
    args: str | None = None,
    kwargs: str | None = None,
) -> Expression:
    """
    Create a call expression ``ClassName(…)`` from the ``__init__`` parameters.

    The values of the parameters are taken from the attributes of the object with the
    same names as the parameters of its ``__init__`` method.
    Parameters without a matching attribute, and parameters whose attribute value
    equals the parameter's default value, are omitted.

    :param obj: the object to create the expression from
    :param ignore_null: if True, ignore attributes with value ``None``
        (does not apply to ``args`` and ``kwargs``)
    :param ignore_empty: if True, ignore attributes whose value is an empty collection,
        including empty strings (does not apply to ``args`` and ``kwargs``)
    :param args: the name of the attribute that stores variable positional arguments
        as an iterable (optional)
    :param kwargs: the name of the attribute that stores variable keyword arguments
        as a name/value mapping (optional)
    :return: a call expression of the object's class, with the parameter values as
        keyword arguments
    :raises KeyError: if ``args`` or ``kwargs`` is given, but the object has no
        matching attribute
    """
    # create the expression
    init_params = get_init_params(obj, ignore_missing=True)
    positional_args = [] if args is None else init_params.pop(args)
    keyword_args = {} if kwargs is None else init_params.pop(kwargs)
    return Id(type(obj))(
        *positional_args,
        **{
            # get the attributes corresponding to the parameters of the __init__ method
            param: value
            for param, value in (
                # get the names and values of the attributes corresponding to the
                # parameters of the __init__ method
                init_params.items()
            )
            if not (
                # if ignore_null is True, ignore attributes with value None
                (ignore_null and value is None)
                # if ignore_empty is True, ignore attributes whose value is an empty
                # collection
                or (ignore_empty and isinstance(value, Collection) and not value)
            )
        },
        **keyword_args,
    )
