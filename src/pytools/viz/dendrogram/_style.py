# Copyright (C) 2019-2026 Boston Consulting Group

"""
Dendrogram styles.
"""

import logging
from collections.abc import Iterable, Sequence
from typing import Any, TextIO, cast, override

import numpy as np
import numpy.typing as npt
from matplotlib.axes import Axes
from matplotlib.colors import LogNorm

from .base import DendrogramStyle
from pytools.api import appenddoc, inheritdoc
from pytools.text import CharacterMatrix
from pytools.viz import ColorbarMatplotStyle, MatplotStyle, TextStyle
from pytools.viz.color import MatplotColorScheme, RgbaColor
from pytools.viz.util import FittedText, PercentageFormatter

log = logging.getLogger(__name__)


#
# Constants
#

#: from this weight percentage upwards, labels round to whole percentages, since
#: rounding to two significant digits would otherwise display 100%
_WEIGHT_PERCENT_ROUND_THRESHOLD = 99.5


#
# Exported names
#

__all__ = [
    "DendrogramMatplotStyle",
    "DendrogramReportStyle",
]


#
# Classes
#


@inheritdoc(match="See superclass.")
class DendrogramMatplotStyle(DendrogramStyle, ColorbarMatplotStyle):
    """
    Draws dendrograms as trees.

    Uses line color and thickness to indicate leaf/branch weights.

    Supports color maps to indicate feature importance on a logarithmic scale,
    and renders a color bar as a legend.
    """

    #: vertical padding to apply between branches (in weight units)
    padding: float

    def __init__(
        self,
        *,
        ax: Axes | None = None,
        colors: MatplotColorScheme | None = None,
        font_family: str | Iterable[str] | None = None,
        min_weight: float = 0.01,
        padding: float = 0.1,
    ) -> None:
        """
        :param min_weight: the minimum weight on the logarithmic feature importance
            color scale; must be greater than `0` and less than `1`
            (default: `0.01`, i.e., 1%)
        :param padding: vertical padding to apply between branches (in weight units);
            must be in the range from `0` to `1` (default: `0.1`)
        :raises ValueError: if arg min_weight or arg padding is out of range
        """  # noqa: D205
        if min_weight >= 1.0 or min_weight <= 0.0:
            msg = "arg min_weight must be > 0.0 and < 1.0"
            raise ValueError(msg)

        percentage_formatter = PercentageFormatter()
        super().__init__(
            ax=ax,
            colors=colors,
            font_family=font_family,
            colormap_normalize=LogNorm(min_weight, 1),
            colorbar_major_formatter=percentage_formatter,
            colorbar_minor_formatter=percentage_formatter,
        )

        if not 0.0 <= padding <= 1.0:
            msg = "arg padding must be in the range from 0.0 to 1.0"
            raise ValueError(msg)

        self.padding = padding

    __init__.__doc__ = cast("str", MatplotStyle.__init__.__doc__) + cast(
        "str", __init__.__doc__
    )

    def start_drawing(
        self,
        *,
        title: str,
        leaf_label: str | None = None,
        distance_label: str | None = None,
        weight_label: str | None = None,
        max_distance: float | None = None,
        leaf_names: Sequence[str] | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Prepare a new dendrogram for drawing, using the given title.

        Sets up the axes and the color bar, using the weight label as the label of
        the color bar.

        :param title: the title of the chart
        :param leaf_label: the label for the leaf axis
        :param distance_label: the label for the distance axis
        :param weight_label: the label for the weight scale
        :param max_distance: the height (= maximum possible distance) of the dendrogram
        :param leaf_names: the names of the dendrogram leaf nodes
        :param kwargs: additional drawer-specific arguments
        :raises ValueError: if any of args leaf_label, distance_label, weight_label,
            max_distance, or leaf_names is ``None``
        :raises RuntimeError: if the superclass did not create the color bar
        """
        # use the weight label as the label of the color bar
        kwargs.setdefault("colorbar_label", weight_label)
        super().start_drawing(
            title=title,
            leaf_label=leaf_label,
            distance_label=distance_label,
            weight_label=weight_label,
            max_distance=max_distance,
            leaf_names=leaf_names,
            **kwargs,
        )

        # super().start_drawing() has already rejected None arguments; we check again
        # for the arguments we use, so that this method does not depend on it
        if max_distance is None or leaf_names is None:
            msg = "args max_distance and leaf_names must not be None"
            raise ValueError(msg)

        colorbar = self.colorbar
        if colorbar is None:
            msg = "the color bar was not created by start_drawing()"
            raise RuntimeError(msg)

        ax = self.ax

        spines = ax.spines
        for side in ["left", "top", "right"]:
            spines[side].set_visible(False)

        margin_x = 0.01 * max_distance
        ax.set_xlim(0.0 - margin_x, max_distance + margin_x)

        if self.padding > 0.0:
            margin_y = 0.0
        else:
            spines["bottom"].set_visible(False)
            margin_y = 0.01

        ax.set_ylim(
            -(1.0 + (len(leaf_names) - 0.5) * self.padding + margin_y),
            0.5 * self.padding + margin_y,
        )

        ax.ticklabel_format(axis="x", scilimits=(-3, 3))
        if distance_label:
            ax.set_xlabel(distance_label, color=self.colors.foreground)
        if leaf_label:
            ax.set_ylabel(leaf_label, color=self.colors.foreground)

        colorbar.ax.yaxis.set_ticks([0.01, 0.02, 0.05, 0.10, 0.20, 0.50, 1.00])

    @override
    def draw_link_leg(
        self,
        *,
        bottom: float,
        top: float,
        leaf: float,
        weight: float,
        weight_cumulative: float,
        tree_height: float,
    ) -> None:
        """See superclass."""
        padding = self.padding
        y = weight_cumulative + leaf * padding
        self._draw_hline(
            x0=bottom, x1=top, y=-y - weight, weight=weight, max_height=weight + padding
        )

    @override
    def draw_link_connector(
        self,
        *,
        bottom: float,
        top: float,
        first_leaf: int,
        n_leaves_left: int,
        n_leaves_right: int,
        weight: float,
        weight_cumulative: float,
        tree_height: float,
    ) -> None:
        """See superclass."""
        lo = weight_cumulative + first_leaf * self.padding
        hi = lo + weight + (n_leaves_left + n_leaves_right - 1) * self.padding

        self._draw_hline(
            x0=bottom,
            x1=top,
            y=-(lo + hi + weight) / 2,
            weight=weight,
            max_height=hi - lo + self.padding,
        )

        if self.padding > 0:
            # draw a vertical connection line
            y_0 = lo + (n_leaves_left - 1) / 2 * self.padding
            y_1 = (
                weight_cumulative
                + weight
                + (first_leaf + n_leaves_left + (n_leaves_right - 1) / 2) * self.padding
            )
            self.ax.plot(
                (bottom, bottom),
                (-y_1, -y_0),
                color=self.colors.foreground,
                linewidth=1,
            )

    def draw_leaf_labels(
        self, *, names: Sequence[str], weights: Sequence[float]
    ) -> None:
        """See superclass."""
        # set the tick locations and labels
        y_axis = self.ax.yaxis
        y_axis.set_ticks(list(self._get_ytick_locations(weights=weights)))
        y_axis.set_ticklabels(names)

    def _get_ytick_locations(
        self, *, weights: Sequence[float]
    ) -> npt.NDArray[np.float64]:
        """
        Get the tick locations for the y axis.

        :param weights: weights of all leaves
        :return: the tick locations for the y axis
        """
        weights_array = np.array(weights)
        # noinspection PyTypeChecker
        ytick_locations: npt.NDArray[np.float64] = -(
            np.arange(len(weights)) * self.padding
            + weights_array.cumsum()
            - weights_array / 2
        )
        return ytick_locations

    def _draw_hline(
        self, x0: float, x1: float, y: float, weight: float, max_height: float
    ) -> None:
        fill_color = self.color_for_value(weight)
        self.ax.set_xlim()
        middle = y + weight / 2
        self.ax.barh(
            y=middle,
            width=x1 - x0,
            height=weight,
            left=x0,
            color=fill_color,
            edgecolor=self.colors.foreground,
            linewidth=1,
        )

        self._plot_weight_label(
            weight=weight,
            x=x0,
            y=middle - max_height / 2,
            w=x1 - x0,
            h=max_height,
            fill_color=fill_color,
        )

    def _plot_weight_label(
        self,
        *,
        weight: float,
        x: float,
        y: float,
        w: float,
        h: float,
        fill_color: RgbaColor,
    ) -> None:
        """
        Plot a weight label for a link leg.

        :param weight: the weight to be shown in the label
        :param x: the x location of the label area
        :param y: the y location of the label area
        :param w: the width of the label area
        :param h: the height of the label area
        :param fill_color: the fill color for the label background
        """
        weight_percent = weight * 100

        label = (
            f"{weight_percent:.2g}%"
            if weight_percent < _WEIGHT_PERCENT_ROUND_THRESHOLD
            else f"{round(weight_percent):.3g}%"
        )

        t = FittedText(
            x=x + w / 2,
            y=y + h / 2,
            width=w,
            height=h,
            text=label,
            ha="center",
            va="center",
            color=self.colors.contrast_color(fill_color),
        )
        self.ax.add_artist(t)
        t.set_bbox(
            {
                "facecolor": fill_color,
                "linewidth": 0.0,
                "pad": (
                    t.get_fontproperties().get_size_in_points()
                    * self._TEXT_PADDING_RATIO
                ),
            }
        )


class DendrogramReportStyle(DendrogramStyle, TextStyle):
    """
    Renders dendrograms as ASCII graphics for inclusion in plain-text reports.
    """

    #: The default width of labels.
    DEFAULT_MAX_LABEL_WIDTH = 20

    #: The output stream this style instance writes to.
    out: TextIO

    #: The maximum width of the text to be produced.
    width: int

    #: The number of characters that will be allocated for the label column,
    #: including the weight.
    max_label_width: int

    #: Maximum number of text lines to output for the dendrogram, excluding the title;
    #: additional lines of the dendrogram will be clipped.
    max_height: int

    #: the width of the weight column
    _WEIGHT_COLUMN_WIDTH = 5

    _char_matrix: CharacterMatrix | None
    _n_labels: int | None

    def __init__(
        self,
        out: TextIO | None = None,
        width: int = 80,
        max_label_width: int | None = None,
        max_height: int = 100,
    ) -> None:
        """
        :param max_label_width: the maximum number of characters that will be allocated
            for the label column, including the weight (optional; defaults to
            %DEFAULT_MAX_LABEL_WIDTH% characters or half of arg ``width``,
            whichever is smaller)
        :param max_height: maximum number of text lines to output for the dendrogram,
            excluding the title; additional lines of the dendrogram will be clipped
            (default: 100)
        :raises ValueError: if arg max_height is not positive, or if arg
            max_label_width is greater than half of arg width
        """  # noqa: D205
        super().__init__(out=out, width=width)
        if max_height <= 0:
            msg = (
                f"arg max_height={max_height} expected to be a positive integer"
                f" {max_height}"
            )
            raise ValueError(msg)
        if max_label_width is not None and max_label_width > width // 2:
            msg = (
                f"arg max_label_width={max_label_width} must be half or less of arg "
                f"width={width}"
            )
            raise ValueError(msg)
        self.max_height = max_height
        self.max_label_width = self._label_width = (
            min(DendrogramReportStyle.DEFAULT_MAX_LABEL_WIDTH, width // 2)
            if max_label_width is None
            else max_label_width
        )
        self._dendrogram_right = width - self.max_label_width
        self._char_matrix = None
        self._n_labels = None

    __init__.__doc__ = cast("str", TextStyle.__init__.__doc__) + cast(
        "str", __init__.__doc__
    ).replace("%DEFAULT_MAX_LABEL_WIDTH%", str(DEFAULT_MAX_LABEL_WIDTH))

    @appenddoc(to=DendrogramStyle.draw_leaf_labels)
    def draw_leaf_labels(
        self, *, names: Sequence[str], weights: Sequence[float]
    ) -> None:
        """
        :raises RuntimeError: if :meth:`start_drawing` has not been called
        """  # noqa: D401 (a field appended to the superclass docstring)
        matrix = self._get_char_matrix()

        n_labels = len(names)
        if n_labels > self.max_height:
            n_labels = self.max_height - 1
            matrix[n_labels, :] = f"{'clipped':~^{self.width}s}\n"
        self._n_labels = n_labels
        name_width = self.__weight_column
        label_width = self._label_width
        for row, name, weight in zip(range(n_labels), names, weights, strict=False):
            matrix[row, :name_width] = name + " "
            matrix[row, name_width:label_width] = f"{weight * 100:3.0f}%"

    @override
    @appenddoc(to=DendrogramStyle.draw_link_leg)
    def draw_link_leg(
        self,
        *,
        bottom: float,
        top: float,
        leaf: float,
        weight: float,
        weight_cumulative: float,
        tree_height: float,
    ) -> None:
        """
        :raises RuntimeError: if :meth:`start_drawing` has not been called
        """  # noqa: D401 (a field appended to the superclass docstring)
        # determine the y coordinate in the character matrix
        line_y = int(leaf)

        # if leaf is in between two leaves, we want to draw a line in
        # between two text lines (using an underscore symbol)
        is_in_between_line = round(leaf * 2) & 1

        # get the character matrix
        matrix = self._get_char_matrix()

        # draw the link leg in the character matrix
        matrix[
            line_y,
            self._x_pos(bottom, tree_height) : self._x_pos(top, tree_height),
        ] = "_" if is_in_between_line else "-"

    @appenddoc(to=DendrogramStyle.draw_link_connector)
    def draw_link_connector(
        self,
        *,
        bottom: float,
        top: float,
        first_leaf: int,
        n_leaves_left: int,
        n_leaves_right: int,
        weight: float,
        weight_cumulative: float,
        tree_height: float,
    ) -> None:
        """
        :raises RuntimeError: if :meth:`start_drawing` has not been called
        """  # noqa: D401 (a field appended to the superclass docstring)
        self.draw_link_leg(
            bottom=bottom,
            top=top,
            leaf=(first_leaf - 0.5) + (n_leaves_left + n_leaves_right) / 2,
            weight=weight,
            weight_cumulative=weight_cumulative,
            tree_height=tree_height,
        )

        x = self._x_pos(bottom, tree_height)
        y0 = first_leaf + n_leaves_left // 2
        y1 = first_leaf + n_leaves_left + (n_leaves_right - 1) // 2

        matrix = self._get_char_matrix()

        if y1 - y0 > 1:
            matrix[(y0 + 1) : y1, x] = "|"
        matrix[y0, x] = "\\"
        matrix[y1, x] = "/"

    def start_drawing(
        self, *, title: str, leaf_names: Sequence[str] | None = None, **kwargs: Any
    ) -> None:
        """
        Prepare a new dendrogram for drawing, using the given title.

        :param title: the title of the chart
        :param leaf_names: the names of the dendrogram leaf nodes
        :param kwargs: additional drawer-specific arguments
        :raises ValueError: if arg leaf_names or any of the label or distance
            arguments is ``None``
        """
        super().start_drawing(title=title, leaf_names=leaf_names, **kwargs)

        # super().start_drawing() has already rejected None arguments; we check again
        # so that this method does not depend on it
        if leaf_names is None:
            msg = "arg leaf_names must not be None"
            raise ValueError(msg)

        self._label_width = min(
            self.max_label_width,
            max(map(len, leaf_names)) + DendrogramReportStyle._WEIGHT_COLUMN_WIDTH,
        )
        self._dendrogram_right = self.width - self._label_width
        self._char_matrix = CharacterMatrix(
            n_rows=self.max_height, n_columns=self.width
        )

    def finalize_drawing(self, **kwargs: Any) -> None:
        """
        Write the rendered dendrogram to :attr:`out`, then finalize the drawing.

        :param kwargs: additional drawer-specific arguments
        :raises RuntimeError: if :meth:`start_drawing` or :meth:`draw_leaf_labels`
            has not been called
        """
        matrix = self._get_char_matrix()

        n_labels = self._n_labels
        if n_labels is None:
            msg = "draw_leaf_labels() has not been called"
            raise RuntimeError(msg)

        try:
            print(
                "\n".join(matrix.lines(range(n_labels))),
                file=self.out,
            )
        finally:
            self._char_matrix = None
            self._n_labels = None
            super().finalize_drawing(**kwargs)

    def _get_char_matrix(self) -> CharacterMatrix:
        matrix = self._char_matrix
        if matrix is None:
            msg = "start_drawing() has not been called"
            raise RuntimeError(msg)
        return matrix

    def _x_pos(self, h: float, h_max: float) -> int:
        # calculate the horizontal position in the character grid,
        # ensuring that h=h_max still yields a position inside the grid (factor 0.99999)
        return self._label_width + int(self._dendrogram_right * h / h_max * 0.99999)

    @property
    def __weight_column(self) -> int:
        return self._label_width - DendrogramReportStyle._WEIGHT_COLUMN_WIDTH
