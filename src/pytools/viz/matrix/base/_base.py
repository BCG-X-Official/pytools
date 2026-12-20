# Copyright (C) 2019-2026 Boston Consulting Group

"""
Base classes for matrix styles.
"""

import logging
from abc import ABCMeta, abstractmethod
from typing import Any, override

import numpy as np
import numpy.typing as npt

from pytools.viz import DrawingStyle

log = logging.getLogger(__name__)

#
# Exported names
#

__all__ = ["MatrixStyle"]


#
# Classes
#


class MatrixStyle(DrawingStyle, metaclass=ABCMeta):
    """
    Base class for matrix drawer styles.
    """

    @override
    def start_drawing(
        self,
        *,
        title: str,
        name_labels: tuple[str | None, str | None] = (None, None),
        weight_label: str | None = None,
        value_range: tuple[float, float] | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Initialize the matrix plot.

        :param title: the title of the matrix
        :param name_labels: the labels for the row and column axes
        :param weight_label: the label for the matrix values, e.g., for the color
            bar (:class:`.MatrixDrawer` passes the matrix's
            :attr:`~.Matrix.value_label`)
        :param value_range: the minimum and maximum of the finite matrix values, or
            ``None`` if there are no finite values or the values are not numeric;
            styles can use this to scale colors
        :param kwargs: additional drawer-specific arguments
        """
        super().start_drawing(title=title, **kwargs)

    @abstractmethod
    def draw_matrix(
        self,
        data: npt.NDArray[Any],
        *,
        names: tuple[
            npt.NDArray[Any] | None,
            npt.NDArray[Any] | None,
        ],
        weights: tuple[
            npt.NDArray[np.float64] | None,
            npt.NDArray[np.float64] | None,
        ],
    ) -> None:
        """
        Draw the matrix.

        :param data: the values of the matrix cells, as a 2d array
        :param names: the names of the rows and columns
        :param weights: the weights of the rows and columns
        """

    @override
    def finalize_drawing(
        self,
        name_labels: tuple[str | None, str | None] | None = None,
        weight_label: str | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Finalize the matrix plot.

        :param name_labels: the labels for the row and column axes
        :param weight_label: the label for the matrix values, e.g., for the color
            bar (:class:`.MatrixDrawer` passes the matrix's
            :attr:`~.Matrix.value_label`)
        :param kwargs: additional drawer-specific arguments
        """
        super().finalize_drawing(**kwargs)
