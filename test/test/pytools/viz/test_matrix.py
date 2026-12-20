"""
Tests for the matrix drawer.
"""

from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pytest
from matplotlib.axes import Axes
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle

from pytools.data import Matrix
from pytools.viz.matrix import MatrixDrawer, MatrixMatplotStyle


def _draw(
    values: npt.NDArray[Any], style: MatrixMatplotStyle
) -> list[tuple[float, ...]]:
    # draw the matrix and return the cell colors, listed column by column
    MatrixDrawer(style=style).draw(
        data=Matrix(
            values,
            names=(
                [f"r{i}" for i in range(values.shape[0])],
                [f"c{i}" for i in range(values.shape[1])],
            ),
            name_labels=("rows", "columns"),
        ),
        title="Test",
    )
    ax: Axes = style.ax
    return [
        tuple(patch.get_facecolor())
        for patch in ax.patches
        if isinstance(patch, Rectangle)
    ]


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_matrix_infinite_values_get_the_end_colors() -> None:
    """
    Test that infinite values are drawn with the colors at the ends of the color range,
    without numerical warnings.
    """
    _, ax = plt.subplots()
    style = MatrixMatplotStyle(ax=ax)
    # cells are listed column by column: 1, -inf, 2, 3, inf, 3
    colors = _draw(np.array([[1.0, 2.0, np.inf], [-np.inf, 3.0, 3.0]]), style)

    colormap = style.colors.colormap
    assert np.allclose(colors[1], colormap(0.0))
    assert np.allclose(colors[4], colormap(1.0))


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_matrix_infinite_values_with_float32_data() -> None:
    """
    Test that infinite values in float32 data get the end colors.

    This holds even if the limits of the normalization are beyond the range of float32.
    """
    _, ax = plt.subplots()
    style = MatrixMatplotStyle(ax=ax, colormap_normalize=Normalize(vmin=0, vmax=1e40))
    # cells are listed column by column: 1, -inf, inf, 2
    colors = _draw(np.array([[1.0, np.inf], [-np.inf, 2.0]], dtype=np.float32), style)

    colormap = style.colors.colormap
    assert np.allclose(colors[1], colormap(0.0))
    assert np.allclose(colors[2], colormap(1.0))
