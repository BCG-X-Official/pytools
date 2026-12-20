# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for the color classes.
"""

import re

import matplotlib as mpl
import pytest

from pytools.viz.color import ColorScheme, MatplotColorScheme, RgbColor, RgbaColor


def test_rgb() -> None:
    """
    Test the flexible constructor of RGB colors.

    A color can be given by name, by positional channels, or by keyword channels, and
    all equivalent forms must produce the same tuple. Every way to misuse the arguments
    (an alpha channel, the wrong number of channels, mixing positional and keyword
    arguments, incomplete keyword channels, values out of range) must raise an error
    with a specific message, rather than guess what was meant.
    """
    red = (1.0, 0.0, 0.0)

    assert RgbColor("red") == red
    assert RgbColor(c="red") == red
    assert RgbColor(1, 0, 0) == red
    assert RgbColor(r=1, g=0, b=0) == red

    with pytest.raises(
        ValueError,
        match="alpha channel is not supported by RgbColor, use RgbaColor instead",
    ):
        RgbColor("red", 1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1, 1\)"
    ):
        RgbColor(1, 1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match="RgbColor expects at most 3 arguments but got: 1, 0, 2, 4"
    ):
        # noinspection PyArgumentList
        RgbColor(1, 0, 2, 4)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="mixed use of positional and keyword arguments for color arguments",
    ):
        # noinspection PyArgumentList
        RgbColor("red", c=1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="RgbColor expects at most 3 arguments but got: r=1, g=1, b=1, c=0",
    ):
        # noinspection PyArgumentList
        RgbColor(r=1, g=1, b=1, c=0)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1,\)"
    ):
        # noinspection PyTypeChecker
        RgbColor(1)  # type: ignore[call-overload]

    with pytest.raises(ValueError, match="invalid RGB values"):
        RgbColor(1, 0, 2)

    with pytest.raises(
        ValueError,
        match="incomplete RGB keyword arguments: need to provide r, g, and b",
    ):
        # noinspection PyArgumentList
        RgbColor(r=1, g=0)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="incomplete RGB keyword arguments: need to provide r, g, and b",
    ):
        # noinspection PyArgumentList
        RgbColor(r=1, c=0)  # type: ignore[call-overload]


def test_rgba() -> None:
    """
    Test the flexible constructor of RGBA colors.

    As for :func:`test_rgb`, all equivalent ways of giving a color must produce the same
    tuple, and misuse must raise an error with a specific message. In addition, alpha
    defaults to opaque, can be given positionally or by keyword, and is validated.
    """
    red = (1.0, 0.0, 0.0, 1.0)

    assert RgbaColor("red") == red
    assert RgbaColor(c="red") == red
    assert RgbaColor(1, 0, 0) == red
    assert RgbaColor(r=1, g=0, b=0) == red

    red_alpha = (1.0, 0.0, 0.0, 0.5)

    assert RgbaColor("red", 0.5) == red_alpha
    assert RgbaColor("red", alpha=0.5) == red_alpha
    assert RgbaColor(c="red", alpha=0.5) == red_alpha
    assert RgbaColor(1, 0, 0, 0.5) == red_alpha
    assert RgbaColor(1, 0, 0, alpha=0.5) == red_alpha
    assert RgbaColor(r=1, g=0, b=0, alpha=0.5) == red_alpha

    with pytest.raises(
        ValueError, match="RgbaColor expects at most 4 arguments but got: 1, 1, 1, 1, 1"
    ):
        # noinspection PyArgumentList
        RgbaColor(1, 1, 1, 1, 1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="RgbaColor expects at most 4 arguments but got: 1, 1, 1, 1, alpha=1",
    ):
        # noinspection PyArgumentList
        RgbaColor(1, 1, 1, 1, alpha=1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match=(
            "RgbaColor expects at most 4 arguments but got: r=1, b=1, g=1, c=1, alpha=1"
        ),
    ):
        # noinspection PyArgumentList
        RgbaColor(r=1, b=1, g=1, c=1, alpha=1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match=r"all color arguments must be numeric, but are: \('red', 1, 1\)",
    ):
        # noinspection PyArgumentList
        RgbaColor("red", 1, 1)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError,
        match="mixed use of positional and keyword arguments for color arguments",
    ):
        # noinspection PyArgumentList
        RgbaColor("red", c=1, alpha=0)  # type: ignore[call-overload]

    with pytest.raises(ValueError, match="mixed use of named color and color channels"):
        # noinspection PyArgumentList
        RgbaColor(r=1, g=1, b=1, c=0)  # type: ignore[call-overload]

    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1,\)"
    ):
        # noinspection PyTypeChecker
        RgbaColor(1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1, 1\)"
    ):
        # noinspection PyTypeChecker
        RgbaColor(1, 1)  # type: ignore[call-overload]
    with pytest.raises(
        ValueError, match=r"need 3 RGB values or 4 RGBA values but got: \(1,\)"
    ):
        # noinspection PyTypeChecker
        RgbaColor(1, alpha=0)  # type: ignore[call-overload]

    with pytest.raises(ValueError, match=r"invalid RGB values: \(1, 0, 2\)"):
        RgbaColor(1, 0, 2)
    with pytest.raises(ValueError, match="invalid alpha value: 2"):
        RgbaColor(1, 0, 1, alpha=2)

    with pytest.raises(
        ValueError,
        match="incomplete RGB keyword arguments: need to provide r, g, and b",
    ):
        # noinspection PyArgumentList
        RgbaColor(r=1, g=0, alpha=1)  # type: ignore[call-overload]


def test_matplot_color_scheme_colormap() -> None:
    """
    Test that a matplotlib color scheme accepts its colormap by name or as an object.

    A name is looked up in matplotlib's colormap registry, which replaced the
    ``matplotlib.cm.get_cmap`` function removed in matplotlib 3.9.
    """
    black = RgbColor("black")
    white = RgbColor("white")
    viridis = mpl.colormaps["viridis"]

    by_name = MatplotColorScheme(foreground=black, background=white, colormap="viridis")
    assert by_name.colormap.name == "viridis"
    assert by_name.colormap(0.5) == viridis(0.5)

    by_object = MatplotColorScheme(foreground=black, background=white, colormap=viridis)
    assert by_object.colormap is viridis

    with pytest.raises(KeyError, match="no-such-map"):
        MatplotColorScheme(foreground=black, background=white, colormap="no-such-map")

    with pytest.raises(TypeError, match="arg colormap must be a Colormap or a string"):
        MatplotColorScheme(
            foreground=black,
            background=white,
            colormap=0,  # type: ignore[arg-type]
        )


def test_color_scheme_args() -> None:
    """
    Test the argument validation and the generated docs of color schemes.

    The additional colors documented as supported keyword arguments must not include
    the foreground and background colors, which are explicit parameters.
    """
    white = RgbColor("white")

    with pytest.raises(TypeError, match=r"^arg foreground requires an instance of"):
        ColorScheme(foreground="black", background=white)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match=r"unsupported color arguments"):
        ColorScheme(foreground=white, background=white, no_such_color=white)

    # foreground and background are explicit parameters, not additional colors
    supported_colors = ColorScheme._SUPPORTED_COLORS  # noqa: SLF001
    assert "foreground" not in supported_colors
    assert "background" not in supported_colors
    assert "fill_1" in supported_colors

    for init in (ColorScheme.__init__, MatplotColorScheme.__init__):
        doc = init.__doc__
        assert doc is not None
        colors_doc = next(line for line in doc.split("\n") if ":param colors:" in line)
        assert "``fill_1``" in colors_doc
        assert "``foreground``" not in colors_doc
        assert "``background``" not in colors_doc
        assert ":param foreground: the foreground color" in doc

    # the colormap parameter is documented before the colors parameter, and the
    # exceptions after all parameters
    doc_lines = [
        line.strip() for line in str(MatplotColorScheme.__init__.__doc__).split("\n")
    ]
    field_names = [
        match.group(1)
        for match in map(re.compile(r"^:((?:param|raises) \w+):").match, doc_lines)
        if match
    ]
    assert field_names == [
        "param foreground",
        "param background",
        "param colormap",
        "param colors",
        "raises TypeError",
        "raises ValueError",
        "raises KeyError",
        "raises TypeError",
    ]
