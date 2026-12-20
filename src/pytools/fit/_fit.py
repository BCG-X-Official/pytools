# Copyright (C) 2019-2026 Boston Consulting Group

"""
Core implementation of :mod:`pytools.fit`.
"""

import functools
import logging
from abc import ABCMeta, abstractmethod
from collections.abc import Callable
from typing import Any, Self, cast, overload

log = logging.getLogger(__name__)

#
# Exported names
#

__all__ = [
    "FittableMixin",
    "NotFittedError",
    "fitted_only",
]


#
# Classes
#


class NotFittedError(Exception):
    """
    Raised when a fittable object was expected to be fitted but was not fitted.

    See also :class:`FittableMixin` and the :obj:`fitted_only` decorator.
    """


class FittableMixin[T_Data](metaclass=ABCMeta):
    # noinspection GrazieInspection
    """
    Mix-in class that supports fitting the object to data.

    See also the :obj:`fitted_only` decorator.

    Usage:

    .. code-block:: python

        class MyFittable(FittableMixin[MyData]):
            def fit(self, data: MyData, /, **fit_params: Any) -> Self:
                # fit object to data
                ...

                return self

            @property
            def is_fitted(self) -> bool:
                # Return True if the object is fitted, False otherwise
                ...

            @fitted_only
            def some_method(self, ...) -> ...:
                # This method may only be called if the object is fitted
                ...

    .. note::
        This class is not meant to be instantiated directly. Instead, it is
        meant to be used as a mix-in class for other classes.
    """

    @abstractmethod
    def fit(self, x: T_Data, /, **fit_params: Any) -> Self:
        """
        Fit this object to the given data.

        :param x: the data to fit this object to
        :param fit_params: optional fitting parameters
        :return: self
        """

    @property
    @abstractmethod
    def is_fitted(self) -> bool:
        """
        ``True`` if this object is fitted, ``False`` otherwise.
        """


@overload
def fitted_only[T_Callable: Callable[..., Any]](
    method: T_Callable, /
) -> T_Callable: ...


@overload
def fitted_only[T_Callable: Callable[..., Any]](
    *,
    not_fitted_error: type[Exception] = NotFittedError,
) -> Callable[[T_Callable], T_Callable]: ...


def fitted_only[T_Callable: Callable[..., Any]](
    method: T_Callable | None = None,
    /,
    *,
    not_fitted_error: type[Exception] = NotFittedError,
) -> T_Callable | Callable[[T_Callable], T_Callable]:
    # noinspection GrazieInspection
    """
    Ensure the decorated method is only called if the object is fitted.

    The decorated method must be a method of a class that inherits from
    :class:`FittableMixin`, or implements a boolean property ``is_fitted``.

    When called on an object that is not fitted, the decorated method raises an
    exception of type ``not_fitted_error`` (default: :class:`.NotFittedError`).

    Usage:

    .. code-block:: python

      class MyFittable(FittableMixin):
          def __init__(self) -> None:
              self._is_fitted = False

          def fit(self, data: Any) -> Self:
              ...  # fit this object to the data
              self._is_fitted = True
              return self

          @fitted_only
          def my_method(self) -> None:
              # this method may only be called if the object is fitted
              ...

          @property
          def is_fitted(self) -> bool:
              return self._is_fitted

    To raise a different exception if the object is not fitted, pass it as a keyword
    argument, e.g., ``@fitted_only(not_fitted_error=MyError)``.

    :param method: the method to decorate
    :param not_fitted_error: the type of exception to raise if the object is not fitted;
        defaults to :class:`.NotFittedError`
    :return: the decorated method
    :raises NotFittedError: when the decorated method is called on an object that is
        not fitted (or the exception type passed as arg ``not_fitted_error``)
    """
    if method is None:
        return functools.partial(fitted_only, not_fitted_error=not_fitted_error)
    decorated: T_Callable = method

    @functools.wraps(decorated)
    def _wrapper(self: FittableMixin[Any], *args: Any, **kwargs: Any) -> object:
        if not self.is_fitted:
            msg = f"{type(self).__name__} is not fitted"
            raise not_fitted_error(msg)
        return decorated(self, *args, **kwargs)

    return cast("T_Callable", _wrapper)
