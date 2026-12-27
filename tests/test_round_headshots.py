"""clip="circle": the round picture itself, and every adapter that draws it."""

import base64
import io
import warnings

import numpy as np
import pandas as pd
import pytest
import requests
from PIL import Image, ImageColor

import sdvplot
from sdvplot import InputError, SdvplotWarning, _cache, _web
from sdvplot._circle import CLIPS, MAX_PX, Circle, circles, round_image
from sdvplot._placement import place
from sdvplot._tables import mark_html
from tests.conftest import PLAYERS, FakeResponse, FakeSession

RED, NAVY = "#ff0000", "#000080"
WEB = ("plotly", "altair", "bokeh", "holoviews", "folium", "pygal")


def _photo(width=600, height=436):
    """ESPN's size: clear, with an opaque green block from the top down the middle, as a cut-out head is."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    img.paste((0, 128, 0, 255), (width // 2 - height // 4, 0, width // 2 + height // 4, height))
    return img


def _px(img, x, y):
    """The RGBA at (x, y), in circle diameters from the picture's top left."""
    return img.getpixel((min(img.width - 1, int(x * img.width)), min(img.height - 1, int(y * img.height))))


# --- the picture


@pytest.mark.parametrize("ring", [None, RED])
def test_a_round_photo_is_a_square_that_is_clear_outside_the_circle(ring):
    img = round_image(_photo(), Circle(ring, 0.03))
    assert (img.mode, img.width) == ("RGBA", img.height)
    alpha = np.asarray(img)[:, :, 3]
    y, x = np.mgrid[: img.height, : img.width] + 0.5 - img.width / 2
    assert not alpha[np.hypot(x, y) > img.width / 2 + 1].any()
    assert _px(img, 0.5, 0.5) == (0, 128, 0, 255)  # the head, untouched
    # beside the head: nothing without a ring; with one, a light tint of its color
    assert _px(img, 0.12, 0.5) == ((0, 0, 0, 0) if ring is None else (255, 166, 166, 255))


def test_the_ring_is_its_color_and_its_width():
    img = round_image(_photo(), Circle(NAVY, 0.1))
    navy = (*ImageColor.getrgb(NAVY), 255)
    assert _px(img, 0.05, 0.5) == _px(img, 0.95, 0.5) == _px(img, 0.5, 0.95) == navy  # over the photo too
    assert _px(img, 0.13, 0.5) != navy
    assert _px(round_image(_photo(), Circle(NAVY, 0)), 0.02, 0.5) == (
        166,
        166,
        211,
        255,
    )  # no ring: the tint reaches the edge


def test_a_ring_nearly_as_wide_as_the_circle_still_draws():
    out = round_image(Image.new("RGBA", (600, 436), (10, 20, 30, 255)), Circle("#ff0000", 0.4999))
    assert out.getpixel((10, out.height // 2)) == (255, 0, 0, 255)


@pytest.mark.parametrize(("size", "px"), [((600, 436), 379), ((240, 240), 240), ((3000, 2180), MAX_PX)])
def test_the_picture_keeps_the_photos_detail_within_bounds(size, px):
    assert round_image(_photo(*size), Circle(None, 0)).size == (px, px)


# --- the arguments


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"clip": "square"}, "clip must be one of"),
        ({"clip": None}, "clip must be one of"),
        ({"ring": RED}, 'pass clip="circle"'),
        ({"clip": "circle", "ring": "KC"}, "ring must be a hex or CSS color"),
        ({"clip": "circle", "ring": [RED, 3]}, "ring must be a hex or CSS color"),
        ({"clip": "circle", "ring": [RED]}, "ring has 1 colors but there are 2 players"),
        ({"clip": "circle", "ring_width": 0.5}, "ring_width is a fraction"),
        ({"clip": "circle", "ring_width": float("nan")}, "ring_width is a fraction"),
        ({"ring_width": True}, "ring_width is a fraction"),
    ],
)
def test_bad_arguments_say_what_to_pass(kwargs, message):
    args = {"clip": "none", "ring": None, "ring_width": 0.03} | kwargs
    with pytest.raises(InputError, match=message):
        circles(args["clip"], args["ring"], args["ring_width"], 2)


@pytest.mark.parametrize("ring", [[RED, None], pd.Series([RED, float("nan")], index=[7, 3]), np.array([RED, None])])
def test_a_ring_per_player_is_read_by_position_and_none_draws_no_ring(ring):
    assert circles("circle", ring, 0.03, 2) == [Circle(RED, 0.03), Circle(None, 0.03)]
    assert circles("circle", RED, 0.03, 2) == [Circle(RED, 0.03)] * 2
    assert circles("none", None, 0.03, 2) == [None, None]
    assert CLIPS == ("none", "circle")


# --- the adapters


def _target(name):
    x, y = [0, 10], [0, 10]
    if name == "matplotlib":
        import matplotlib.pyplot as plt

        _, ax = plt.subplots()
        ax.set(xlim=(0, 10), ylim=(0, 10))
        return ax
    if name == "plotnine":
        from plotnine import aes, geom_blank, ggplot

        return ggplot(pd.DataFrame({"x": x, "y": y}), aes("x", "y")) + geom_blank()
    if name == "plotly":
        import plotly.graph_objects as go

        return go.Figure(go.Scatter(x=x, y=y))
    if name == "altair":
        import altair as alt

        return alt.Chart(pd.DataFrame({"x": x, "y": y})).mark_point().encode(x="x", y="y").properties(height=300)
    if name == "bokeh":
        from bokeh.plotting import figure

        return figure(frame_height=300)
    if name == "holoviews":
        import holoviews as hv

        hv.extension("bokeh")
        return hv.Scatter(list(zip(x, y, strict=True))).opts(frame_height=300)
    if name == "folium":
        import folium

        return folium.Map(height=300)
    import pygal

    chart = pygal.XY(stroke=False)
    chart.add("", list(zip(x, y, strict=True)))
    return chart


def _adapter(name):
    pytest.importorskip(name)
    return pytest.importorskip(f"sdvplot.{name}")


def _decode(src):
    head, body = src.split(",", 1)
    assert head == "data:image/png;base64"
    return Image.open(io.BytesIO(base64.b64decode(body)))


@pytest.mark.parametrize("name", WEB)
def test_the_web_adapters_embed_the_round_picture_without_embed(name, headshot_images):
    adapter = _adapter(name)
    if name == "pygal":  # its hook returns the photo's URL; the source it draws is in the chart
        chart = sdvplot.add_headshots(_target(name), [2, 8], [2, 8], PLAYERS, league="nfl", clip="circle", ring=RED)
        sources = [m[5] for m in vars(chart)["_sdvplot_marks"]]
        assert [m[6] for m in vars(chart)["_sdvplot_marks"]] == [1.0, 1.0]
    else:
        drawn = sdvplot.add_headshots(_target(name), [2, 8], [2, 8], PLAYERS, league="nfl", clip="circle", ring=RED)
        marks = adapter._drawn_marks(drawn)
        assert [m[:3] for m in marks] == [(PLAYERS[0], 2, 2), (PLAYERS[1], 8, 8)]
        assert [m[3] for m in marks] == pytest.approx([0.1, 0.1], rel=0.02)
        sources = [m[4] for m in marks]
    for src in sources:
        img = _decode(src)
        assert img.width == img.height
        assert _px(img, 0.5, 0.005)[:3] == (255, 0, 0)


@pytest.mark.parametrize("name", ["matplotlib", "plotnine"])
def test_the_image_adapters_draw_a_square_picture_height_tall(name, headshot_images):
    adapter = _adapter(name)
    drawn = sdvplot.add_headshots(_target(name), [2, 8], [2, 8], PLAYERS, league="nfl", height=0.2, clip="circle",
                                  ring=[RED, NAVY])  # fmt: skip
    marks = adapter._drawn_marks(drawn)
    assert [m[0] for m in marks] == list(PLAYERS)
    assert [m[3] for m in marks] == pytest.approx([0.2, 0.2], rel=0.01)
    ax = drawn if name == "matplotlib" else drawn.draw().axes[0]
    pictures = [box.offsetbox for box in ax.artists if hasattr(box, "_sdvplot_mark")][-2:]  # the newest of two draws
    assert [p._sdv_rows for p in pictures] == [p._sdv_cols for p in pictures]
    top = [tuple(int(v) for v in np.asarray(p.get_data())[2, p._sdv_cols // 2, :3]) for p in pictures]
    assert top == [ImageColor.getrgb(RED), ImageColor.getrgb(NAVY)]


def test_one_player_in_two_rings_is_two_pictures(headshot_images):
    p, q = place([0, 1], [0, 1], [PLAYERS[0]] * 2, league="nfl", kind="headshot", clip="circle", ring=[RED, NAVY])
    assert p.url == q.url
    a, b = _web.image_sources([p, q])
    assert a != b
    assert _web.aspect(p) == 1.0


def test_logos_ignore_the_clip(manifest):
    (p,) = place([0], [0], ["LV"], league="nfl", clip="circle", ring=RED)
    assert p.circle is None


def test_a_round_headshot_the_cdn_has_no_photo_for_is_skipped_with_one_warning(cache, monkeypatch):
    pytest.importorskip("plotly")
    response = FakeResponse(404)
    monkeypatch.setattr(_cache, "SESSION", FakeSession(*[response] * 5))
    monkeypatch.setattr(response, "raise_for_status", _raise_404(response), raising=False)
    with pytest.warns(SdvplotWarning, match="HTTP 404"):
        fig = sdvplot.add_headshots(_target("plotly"), [1], [1], ["999999"], league="nfl", clip="circle")
    assert not fig.layout.images


def _raise_404(response):
    def raise_for_status():
        raise requests.HTTPError("404", response=response)

    return raise_for_status


# --- plotnine's aesthetics


def _rings(plot):
    """The color at the top of each photo's circle, in draw order."""
    boxes = [b for ax in plot.draw().axes for b in ax.artists if hasattr(b, "_sdvplot_mark")]
    return [tuple(int(v) for v in np.asarray(b.offsetbox.get_data())[2, b.offsetbox._sdv_cols // 2, :3]) for b in boxes]


def test_a_plotnine_fill_goes_through_the_scale_and_ring_does_not(headshot_images):
    p9 = _adapter("plotnine")
    from plotnine import aes, ggplot, scale_fill_manual

    df = pd.DataFrame({"x": [2, 8], "y": [2, 8], "p": PLAYERS, "team": ["A", "B"], "color": [NAVY, RED]})
    base = ggplot(df, aes("x", "y", player_id="p"))
    scaled = base + p9.geom_sdv_headshots(aes(fill="team"), league="nfl", clip="circle")
    assert _rings(scaled + scale_fill_manual({"A": RED, "B": NAVY})) == [(255, 0, 0), (0, 0, 128)]
    assert _rings(base + p9.geom_sdv_headshots(aes(ring="color"), league="nfl", clip="circle")) == [
        (0, 0, 128),
        (255, 0, 0),
    ]
    assert _rings(base + p9.geom_sdv_headshots(league="nfl", clip="circle", ring=RED)) == [(255, 0, 0)] * 2


def test_a_fill_the_plot_has_for_its_bars_leaves_an_unclipped_photo_alone(headshot_images):
    p9 = _adapter("plotnine")
    from plotnine import aes, ggplot

    df = pd.DataFrame({"x": [2, 8], "y": [2, 8], "p": PLAYERS, "team": ["A", "B"]})
    plot = ggplot(df, aes("x", "y", player_id="p", fill="team")) + p9.geom_sdv_headshots(league="nfl")
    with warnings.catch_warnings():
        warnings.simplefilter("error", SdvplotWarning)
        assert len(p9._drawn_marks(plot)) == 2


def test_a_plotnine_layer_checks_the_clip_when_it_is_built():
    p9 = _adapter("plotnine")
    with pytest.raises(InputError, match="clip must be one of"):
        p9.geom_sdv_headshots(league="nfl", clip="round")


# --- the tables


def test_table_headshots_clip_in_css_alone(cache):  # an empty cache with no network: nothing may download
    (plain,) = mark_html([PLAYERS[0]], league="nfl", kind="headshot", height=40, id_system="espn")
    (round_,) = mark_html([PLAYERS[0]], league="nfl", kind="headshot", height=40, id_system="espn", clip="circle")
    assert "border-radius" not in plain
    assert "width:40px;border-radius:50%;object-fit:cover;object-position:top" in round_
    assert sdvplot.headshot_url(PLAYERS[0], "nfl") in round_
    with pytest.raises(InputError, match="clip must be one of"):
        mark_html([PLAYERS[0]], league="nfl", kind="headshot", height=40, id_system="espn", clip="oval")


def test_great_tables_and_reactable_take_the_clip():
    gt = _adapter("great_tables")
    from great_tables import GT

    table = gt.gt_sdv_headshots(GT(pd.DataFrame({"p": [PLAYERS[0]]})), "p", league="nfl", clip="circle")
    assert "border-radius:50%" in table.as_raw_html()
    reactable = _adapter("reactable")
    column = reactable.reactable_sdv_headshots(league="nfl", id="p", clip="circle")
    assert "border-radius:50%" in column.cell(type("Info", (), {"value": PLAYERS[0]}))
    with pytest.raises(InputError, match="clip must be one of"):
        reactable.reactable_sdv_headshots(league="nfl", id="p", clip="oval")


def test_a_plottable_cell_is_round(headshot_images):
    plottable = _adapter("plottable")
    import matplotlib.pyplot as plt

    _, ax = plt.subplots()
    plottable.headshot_column("p", league="nfl", clip="circle", ring=RED).plot_fn(ax, PLAYERS[0])
    rows, cols = ax.images[0].get_array().shape[:2]
    assert rows == cols
    with pytest.raises(InputError, match='pass clip="circle"'):
        plottable.headshot_column("p", league="nfl", ring=RED)
