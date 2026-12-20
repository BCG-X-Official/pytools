# Copyright (C) 2019-2026 Boston Consulting Group

"""
Utilities related to matplotlib.
"""

import logging
from typing import Any, override

from matplotlib.backend_bases import RendererBase
from matplotlib.text import Text
from matplotlib.ticker import Formatter

from pytools.meta import SingletonMeta

log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = [
    "FittedText",
    "PercentageFormatter",
]


#
# Classes
#


class PercentageFormatter(
    Formatter,
    metaclass=SingletonMeta,
):
    """
    Formats floats as percentages.

    Values below ``1.0`` (i.e., below 100%) are formatted with 3 significant digits,
    omitting trailing zeros.
    Values of ``1.0`` and above are rounded to the nearest whole percentage, using
    up to 5 significant digits, i.e., scientific notation from 100,000% upwards.

    Formatting examples:

    - ``0.00005`` is formatted as ``0.005%``
    - ``0.0005`` is formatted as ``0.05%``
    - ``0.0`` is formatted as ``0%``
    - ``0.1`` is formatted as ``10%``
    - ``1.0`` is formatted as ``100%``
    - ``0.01556`` is formatted as ``1.56%``
    - ``0.1555`` is formatted as ``15.6%``
    - ``1.555`` is formatted as ``156%``
    - ``15.55`` is formatted as ``1555%``
    - ``1555`` is formatted as ``1.555e+05%``
    """

    @override
    def __call__(self, x: float, pos: int | None = None) -> str:
        if x < 1.0:
            return f"{x * 100.0:.3g}%"
        return f"{round(x * 100.0):.5g}%"


class FittedText(
    Text,
):
    """
    Handle storing and drawing of text in window or data coordinates.

    Text in an :class:`~matplotlib.axes.Axes` is only rendered if it does not exceed
    the given width and height in data coordinates; text outside an axes is always
    rendered.
    """

    def __init__(
        self,
        *,
        x: float = 0,
        y: float = 0,
        width: float | None = None,
        height: float | None = None,
        text: str = "",
        **kwargs: Any,
    ) -> None:
        """
        :param x: the `x` coordinate of the text
        :param y: the `y` coordinate of the text
        :param width: the maximum allowed width for this text, in data coordinates;
            if ``None``, width is unrestricted
        :param height: the maximum allowed height for this text, in data coordinates;
            if ``None``, height is unrestricted
        :param text: the text to be rendered
        :param kwargs: additional keyword arguments of class
            :class:`matplotlib.text.Text`
        """  # noqa: D205
        super().__init__(x=x, y=y, text=text, **kwargs)
        self._width = width
        self._height = height

    def set_width(self, width: float | None) -> None:
        """
        Set the maximum allowed width for this text, in data coordinates.

        :param width: the maximum allowed width; ``None`` if width is unrestricted
        """
        self.stale = width != self._width
        self._width = width

    def get_width(self) -> int | float | None:
        """
        Get the maximum allowed width for this text, in data coordinates.

        :return: the maximum allowed width; ``None`` if width is unrestricted
        """
        return self._width

    def set_height(self, height: float | None) -> None:
        """
        Set the maximum allowed height for this text, in data coordinates.

        :param height: the maximum allowed height; ``None`` if height is unrestricted
        """
        self.stale = height != self._height
        self._height = height

    def get_height(self) -> int | float | None:
        """
        Get the maximum allowed height for this text, in data coordinates.

        :return: the maximum allowed height; ``None`` if height is unrestricted
        """
        return self._height

    def draw(self, renderer: RendererBase) -> None:
        """
        Draw the text if it is visible and does not exceed the maximum size.

        The maximum size is in data coordinates, so it only applies to text in an
        :class:`~matplotlib.axes.Axes`; other text is always drawn.

        See also :meth:`~matplotlib.artist.Artist.draw`.

        :param renderer: the renderer used for drawing
        """
        width = self.get_width()
        height = self.get_height()
        axes = self.axes

        # the maximum size is in data coordinates, so it only applies to text in axes
        if axes is None or (width is None and height is None):
            super().draw(renderer)
        else:
            (x0, y0), (x1, y1) = axes.transData.inverted().transform(
                self.get_window_extent(renderer)
            )

            if (width is None or abs(x1 - x0) <= width) and (
                height is None or abs(y1 - y0) <= height
            ):
                super().draw(renderer)

    def set(self, **kwargs: Any) -> list[Any]:
        """
        Set multiple properties.

        :param kwargs: the properties to set
        :return: the return values of the setters of the remaining properties, see
            :meth:`~matplotlib.artist.Artist.set`
        """
        if "width" in kwargs:
            self.set_width(kwargs.pop("width"))
        if "height" in kwargs:
            self.set_height(kwargs.pop("height"))
        return super().set(**kwargs)
