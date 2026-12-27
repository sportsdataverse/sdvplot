"""The Plotly adapter: logos, wordmarks, headshots and axis logos as layout images on a Plotly Figure.

A layout image takes one reference for both its position and its size, so an image placed in data coordinates is sized
in data units: its height is ``height`` times the y axis span. sdvplot pins the axis ranges (with room for the images,
which Plotly clips at the plot edge) so each image is exactly ``height`` of the plot area tall. Axis logos are placed in
paper coordinates, where ``height`` is exact as is.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any

from sdvplot._errors import UnsupportedTargetError, requires_extra, warn

with requires_extra("plotly"):
    import plotly.graph_objects as go

from sdvplot._bins import _cells, _values
from sdvplot._placement import check_alpha, check_height, place
from sdvplot._types import AxisMarkType, BinShape, BinValue, Clip
from sdvplot._web import aspect, axis_letter, image_sources, present

_SUPPORTS_AXIS_LOGOS = True
_PLOTLY_DEFAULT_WIDTH, _PLOTLY_DEFAULT_HEIGHT = 700, 450  # plotly.js's figure size when layout.width/height are unset
_PLOTLY_DEFAULT_MARGIN = {"t": 100, "b": 80, "l": 80, "r": 80}  # plotly.js's margins when unset
_REF = re.compile(r"^([xy])(\d*)$")
_READABLE = ("scatter", "scattergl", "bar")  # trace types whose extent sdvplot can work out

__all__ = ["add_bins", "add_headshots", "add_logos", "add_wordmarks", "axis_logos", "link_script"]


def __dir__() -> list[str]:  # dir() and tab completion show the public API only
    return list(__all__)


def _figure(target: Any) -> go.Figure:
    if not isinstance(target, go.Figure):  # FigureWidget subclasses Figure
        raise UnsupportedTargetError(
            f"sdvplot.plotly draws on a plotly.graph_objects.Figure, got {type(target).__name__}"
        )
    return target


def _margin(fig: go.Figure, side: str) -> float:
    m = fig.layout.margin[side]
    return float(_PLOTLY_DEFAULT_MARGIN[side] if m is None else m)


def _key(ref: str, letter: str) -> str:
    """'y' -> 'yaxis', 'y2' -> 'yaxis2'."""
    m = _REF.match(ref)
    if m is None or m.group(1) != letter:
        raise ValueError(f"{letter}ref must name a {letter} axis such as {letter!r} or '{letter}2', got {ref!r}")
    return f"{letter}axis{m.group(2)}"


def _traces(fig: go.Figure, letter: str, ref: str) -> list[Any]:
    return [t for t in fig.data if hasattr(t, f"{letter}axis") and (getattr(t, f"{letter}axis") or letter) == ref]


def _vals(trace: Any, letter: str) -> list[Any]:
    """A trace's x or y values as a list (Plotly keeps numpy arrays as they are)."""
    values = getattr(trace, letter)
    return [] if values is None else [v for v in values if v is not None]


def _column(trace: Any, letter: str) -> list[Any]:
    """A trace's x or y values point by point; without them, where Plotly draws it: x0 + i * dx (y0 + i * dy)."""
    values = getattr(trace, letter)
    if values is not None:
        return list(values)
    other = getattr(trace, "y" if letter == "x" else "x")
    start, step = getattr(trace, f"{letter}0"), getattr(trace, f"d{letter}")
    return [(start or 0) + i * (1 if step is None else step) for i in range(0 if other is None else len(other))]


def _unmeasurable(what: str, ref: str, letter: str) -> ValueError:
    return ValueError(
        f"cannot work out the {ref} range of {what}; set it first, "
        f"e.g. fig.update_{letter}axes(range=[lo, hi]), then add the marks"
    )


def _value_kind(v: Any) -> str:
    if isinstance(v, str):
        try:
            float(v)
            return "linear"
        except ValueError:
            pass
        try:
            dt.datetime.fromisoformat(v)
            return "date"
        except ValueError:
            return "category"
    if isinstance(v, dt.date) or type(v).__name__ in ("Timestamp", "datetime64"):
        return "date"
    return "linear"


def _axis_type(fig: go.Figure, letter: str, ref: str, values: list[Any]) -> str:
    """The axis type: set explicitly, or inferred from the traces on the axis and the new values, as Plotly does."""
    declared = fig.layout[_key(ref, letter)].type
    if declared not in (None, "-"):
        kind = str(declared)
    else:
        seen = [v for t in _traces(fig, letter, ref) for v in _vals(t, letter)]
        kinds = {_value_kind(v) for v in [*seen, *values] if v is not None}
        kind = "date" if "date" in kinds else "category" if "category" in kinds else "linear"
    if kind not in ("linear", "category"):
        raise ValueError(f"sdvplot does not support {kind} axes yet ({ref}); use a linear or category axis")
    return kind


def _categories(fig: go.Figure, letter: str, ref: str) -> list[Any]:
    """A category axis' categories in display order: categoryarray, or first appearance across the traces."""
    axis = fig.layout[_key(ref, letter)]
    order = axis.categoryorder or ("array" if axis.categoryarray is not None else "trace")
    from_traces = list(dict.fromkeys(v for t in _traces(fig, letter, ref) for v in _vals(t, letter)))
    if order == "array":
        listed = list(axis.categoryarray or ())
        return listed + [c for c in from_traces if c not in listed]
    if order == "trace":
        return from_traces
    if order in ("category ascending", "category descending"):
        return sorted(from_traces, reverse=order == "category descending")
    raise ValueError(f"sdvplot does not support categoryorder={order!r} yet ({ref}); use 'trace' or 'array'")


def _extent(fig: go.Figure, letter: str, ref: str, coords: list[float], index: dict[Any, int] | None) -> list[float]:
    """Every coordinate the axis' traces span, plus the new marks: the data Plotly's autorange would fit."""
    out = list(coords)
    across = "y" if letter == "x" else "x"
    stacked = fig.layout.barmode in ("stack", "relative")
    ends: dict[tuple[Any, ...], float] = {}  # where each bar stack ends so far: Plotly stacks bars in trace order
    filled: set[tuple[str, str]] = set()  # subplots that already have a scatter trace, for fill="tonext..."
    for t in _traces(fig, letter, ref):
        if t.type not in _READABLE:
            raise _unmeasurable(f"a {t.type} trace", ref, letter)
        subplot = (t.xaxis or "x", t.yaxis or "y")
        along = letter == ("x" if getattr(t, "orientation", None) == "h" else "y")  # bar lengths and stacks run along
        nums: list[float | None]
        if index is not None and getattr(t, letter) is not None:
            nums = [index.get(v) for v in _column(t, letter)]
        else:  # numbers; a trace without values sits at Plotly's default positions (on a category axis, as indices)
            nums = [None if v is None else float(v) for v in _column(t, letter)]
        if t.type == "bar" and along:
            if t.base is not None or fig.layout.barnorm or (stacked and t.offsetgroup):
                raise _unmeasurable("bars with a base, barnorm or stacked offsetgroups", ref, letter)
            out.append(0.0)  # bars start at zero
            if stacked:  # a bar starts where the stack at its position ends ("relative": one stack per sign)
                for p, v in zip(_column(t, across), nums, strict=False):
                    if v is not None and not math.isnan(v):
                        key = (subplot, p, fig.layout.barmode == "relative" and v < 0)
                        ends[key] = ends.get(key, 0.0) + v
                        out.append(ends[key])
                continue
        out += [v for v in nums if v is not None]
        if t.type == "bar" and index is None and not along:  # a bar is as wide as the gap between bars
            spots = sorted({v for v in nums if v is not None})
            half = min((b - a for a, b in zip(spots, spots[1:], strict=False)), default=1.0) / 2
            out += [spots[0] - half, spots[-1] + half] if spots else []
        elif t.type != "bar":
            if getattr(t, "stackgroup", None) and along:
                raise _unmeasurable("stacked scatter traces (stackgroup)", ref, letter)
            if t.fill == f"tozero{letter}" or (t.fill == f"tonext{letter}" and subplot not in filled):
                out.append(0.0)  # a filled area from zero; "tonext" fills to zero when no trace comes before it
            filled.add(subplot)
    if index is not None:
        out += [-0.5, len(index) - 0.5]  # a category axis shows every category's band
    return [v for v in out if not math.isnan(v)]


def _range(fig: go.Figure, letter: str, ref: str, coords: list[float], index: dict[Any, int] | None, *,
           mark: float) -> tuple[float, float]:  # fmt: skip
    """The axis range: as set, or the extent of the data with half a mark of room at each end, then pinned.

    ``mark`` is the fraction of the axis length one mark covers.
    """
    axis = fig.layout[_key(ref, letter)]
    if axis.range is not None and None not in axis.range and axis.autorange in (None, False):
        return float(axis.range[0]), float(axis.range[1])
    data = _extent(fig, letter, ref, coords, index)
    lo, hi = (min(data), max(data)) if data else (0.0, 1.0)
    span = (hi - lo or 1.0) / max(1 - mark, 0.5)
    mid = (lo + hi) / 2
    rng = (mid - span / 2, mid + span / 2)
    if isinstance(axis.autorange, str) and "reversed" in axis.autorange:
        rng = rng[::-1]
    axis.update(range=list(rng), autorange=False)
    return rng


def _plot_size(fig: go.Figure, xref: str, yref: str) -> tuple[float, float]:
    """The subplot's size in pixels at the layout's width and height (plotly.js's defaults when unset)."""
    w = (fig.layout.width or _PLOTLY_DEFAULT_WIDTH) - _margin(fig, "l") - _margin(fig, "r")
    h = (fig.layout.height or _PLOTLY_DEFAULT_HEIGHT) - _margin(fig, "t") - _margin(fig, "b")
    xd = fig.layout[_key(xref, "x")].domain or (0, 1)
    yd = fig.layout[_key(yref, "y")].domain or (0, 1)
    return w * (xd[1] - xd[0]), h * (yd[1] - yd[0])


def _coords(fig: go.Figure, letter: str, ref: str, values: list[Any]) -> tuple[list[Any], dict[Any, int] | None]:
    """Values as axis coordinates: numbers as they are, category names as their index (None when not a category)."""
    if _axis_type(fig, letter, ref, values) == "linear":
        return list(values), None
    index = {c: i for i, c in enumerate(_categories(fig, letter, ref))}
    return [index.get(v) for v in values], index


def _add(
    target: Any,
    x: Any,
    y: Any,
    teams: Any,
    *,
    kind: str,
    league: str,
    season: Any,
    height: float,
    alpha: float,
    variant: str,
    xref: str,
    yref: str,
    layer: str,
    embed: bool,
    id_system: str,
    clip: str = "none",
    ring: Any = None,
    ring_width: float = 0.03,
) -> Any:
    h, a = check_height(height), check_alpha(alpha)
    fig = _figure(target)
    _key(xref, "x")
    _key(yref, "y")
    placements = place(x, y, teams, league=league, season=season, kind=kind, variant=variant, id_system=id_system,
                       clip=clip, ring=ring, ring_width=ring_width)  # fmt: skip
    xs, x_index = _coords(fig, "x", xref, [p.x for p in placements])
    ys, y_index = _coords(fig, "y", yref, [p.y for p in placements])
    keep = [i for i, (cx, cy) in enumerate(zip(xs, ys, strict=True)) if cx is not None and cy is not None]
    if len(keep) < len(placements):
        off = [p.team_id for i, p in enumerate(placements) if i not in keep]
        warn(f"skipped {len(off)} point(s) whose category is not on the axis: {off}")  # fmt: skip
    placements, xs, ys = [placements[i] for i in keep], [xs[i] for i in keep], [ys[i] for i in keep]
    found = {id(p) for p in present(placements, embed=embed)}  # after the axis filter: an off-axis one never downloads
    keep = [i for i, p in enumerate(placements) if id(p) in found]
    placements, xs, ys = [placements[i] for i in keep], [xs[i] for i in keep], [ys[i] for i in keep]
    if not placements:
        return fig
    plot_w, plot_h = _plot_size(fig, xref, yref)
    x_lo, x_hi = _range(fig, "x", xref, xs, x_index, mark=h * max(aspect(p) for p in placements) * plot_h / plot_w)
    y_lo, y_hi = _range(fig, "y", yref, ys, y_index, mark=h)
    sizex = 2 * abs(x_hi - x_lo)  # only bounds the width: "contain" fits each image by height
    for p, src, cx, cy in zip(placements, image_sources(placements, embed=embed), xs, ys, strict=True):
        fig.add_layout_image(
            source=src, x=cx, y=cy, xref=xref, yref=yref, sizex=sizex, sizey=h * abs(y_hi - y_lo),
            sizing="contain", xanchor="center", yanchor="middle", opacity=a, layer=layer,
            name=f"sdvplot:{kind}:{p.team_id}",
        )  # fmt: skip
    return fig


def add_logos(
    target: Any,
    x: Any,
    y: Any,
    teams: Any,
    *,
    league: str,
    season: Any = None,
    height: float = 0.1,
    alpha: float = 1,
    variant: str = "default",
    xref: str = "x",
    yref: str = "y",
    layer: str = "above",
    embed: bool = False,
    id_system: str = "auto",
) -> Any:
    """Draw each team's logo centred on its (x, y) point of a Plotly figure, as layout images.

    Call it after adding the traces: an axis range that is not set is worked out from the scatter and bar traces
    (stacked bars included) and the new points, with half a logo of room at each end (Plotly clips images at the plot
    edge), and pinned, because a data-placed image is sized in axis units. The logos then zoom with the data. Linear
    and category axes are supported (a category is placed at its index).

    Args:
        target: A ``plotly.graph_objects.Figure`` (or ``FigureWidget``).
        x: The points' x positions in the axis' own values (numbers, or category names).
        y: The points' y positions, the same length as ``x``.
        teams: The team for each point, in any id system ``resolve()`` understands.
        league: The SDV league key, e.g. "nfl".
        season: One season, or one per point, to pick each team's mark for that era.
        height: The logo height as a fraction of the plot area's height, in (0, 1].
        alpha: Opacity, 0 to 1.
        variant: "default", "dark", or a named variant from ``marks()``.
        xref: The x axis to place on ("x", "x2", ...), for subplots.
        yref: The y axis to place on ("y", "y2", ...).
        layer: "above" or "below" the traces.
        embed: Inline each image as a data URI (HTML that renders offline, and static export with kaleido) instead
            of linking its URL.
        id_system: The id system of ``teams``; "auto" tries each in order.

    Returns:
        object: ``target`` itself, with the images added (like Plotly's own ``add_*`` methods).

    Raises:
        InputError: (a ValueError) If ``height`` or ``alpha`` is out of range, ``league``, ``id_system`` or ``variant``
            is unknown, or ``season`` is not a year or is outside the seasons sdvplot knows for the league.
        ValueError: If the inputs differ in length, ``xref``/``yref`` does not name an x/y axis, an axis is a log or
            date axis, or the range must be worked out from a trace type other than scatter or bar, stacked scatter
            traces (``stackgroup``), or bars with a ``base``, ``barnorm`` or stacked ``offsetgroup`` (set the range
            first).
        UnsupportedTargetError: (a TypeError) If ``target`` is not a Plotly ``Figure``.
        OfflineError: If the logo manifest, or with ``embed=True`` a mark's image, is neither cached nor downloadable (a
            DownloadError, also an OSError, when the CDN answers with an error status; an IntegrityError when it sends a
            file that does not match the manifest's sha256).
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.
        UnsafeCachePathError: (a ValueError) If ``embed=True`` and the manifest's sha256 or extension for a mark would
            put the file outside the cache directory.

    Example:
        ::

            import plotly.graph_objects as go
            import sdvplot

            fig = go.Figure(go.Scatter(x=[10, 20], y=[-3, -7], mode="markers"))
            sdvplot.add_logos(fig, [10, 20], [-3, -7], ["KC", "BUF"], league="nfl", height=0.15)

    See Also:
        sdvplotR geom_nfl_logos(): https://sdvplotR.sportsdataverse.org/ ;
        Plotly layout images: https://plotly.com/python/images/
    """
    return _add(
        target, x, y, teams, kind="logo", league=league, season=season, height=height, alpha=alpha,
        variant=variant, xref=xref, yref=yref, layer=layer, embed=embed, id_system=id_system,
    )  # fmt: skip


def add_wordmarks(
    target: Any,
    x: Any,
    y: Any,
    teams: Any,
    *,
    league: str,
    season: Any = None,
    height: float = 0.1,
    alpha: float = 1,
    variant: str = "default",
    xref: str = "x",
    yref: str = "y",
    layer: str = "above",
    embed: bool = False,
    id_system: str = "auto",
) -> Any:
    """Draw each team's wordmark centred on its (x, y) point of a Plotly figure.

    Args:
        target: A ``plotly.graph_objects.Figure``.
        x: The points' x positions in the axis' own values.
        y: The points' y positions, the same length as ``x``.
        teams: The team for each point, in any id system ``resolve()`` understands.
        league: The SDV league key, e.g. "nfl".
        season: One season, or one per point.
        height: The wordmark height as a fraction of the plot area's height, in (0, 1].
        alpha: Opacity, 0 to 1.
        variant: "default", "dark", or a named variant from ``marks()``.
        xref: The x axis to place on.
        yref: The y axis to place on.
        layer: "above" or "below" the traces.
        embed: Inline each image as a data URI instead of linking its URL.
        id_system: The id system of ``teams``; "auto" tries each in order.

    Returns:
        object: ``target`` itself, with the images added.

    Raises:
        InputError: (a ValueError) If ``height`` or ``alpha`` is out of range, ``league``, ``id_system`` or ``variant``
            is unknown, or ``season`` is not a year or is outside the seasons sdvplot knows for the league.
        ValueError: If the inputs differ in length, or an axis is not supported (see ``add_logos``).
        UnsupportedTargetError: (a TypeError) If ``target`` is not a Plotly ``Figure``.
        OfflineError: If the logo manifest, or with ``embed=True`` a mark's image, is neither cached nor downloadable (a
            DownloadError, also an OSError, when the CDN answers with an error status; an IntegrityError when it sends a
            file that does not match the manifest's sha256).
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.
        UnsafeCachePathError: (a ValueError) If ``embed=True`` and the manifest's sha256 or extension for a mark would
            put the file outside the cache directory.

    Example:
        ::

            import plotly.graph_objects as go
            import sdvplot

            fig = go.Figure(go.Bar(x=["KC", "BUF"], y=[12, 10]))
            sdvplot.add_wordmarks(fig, ["KC", "BUF"], [12, 10], ["KC", "BUF"], league="nfl", height=0.08)

    See Also:
        sdvplotR geom_nfl_wordmarks(): https://sdvplotR.sportsdataverse.org/
    """
    return _add(
        target, x, y, teams, kind="wordmark", league=league, season=season, height=height, alpha=alpha,
        variant=variant, xref=xref, yref=yref, layer=layer, embed=embed, id_system=id_system,
    )  # fmt: skip


def add_headshots(
    target: Any,
    x: Any,
    y: Any,
    players: Any,
    *,
    league: str,
    height: float = 0.1,
    alpha: float = 1,
    xref: str = "x",
    yref: str = "y",
    layer: str = "above",
    embed: bool = False,
    id_system: str = "espn",
    clip: Clip = "none",
    ring: Any = None,
    ring_width: float = 0.03,
) -> Any:
    """Draw each player's headshot centred on its (x, y) point of a Plotly figure.

    Args:
        target: A ``plotly.graph_objects.Figure``.
        x: The points' x positions in the axis' own values.
        y: The points' y positions, the same length as ``x``.
        players: The player id for each point.
        league: The SDV league key, e.g. "nfl".
        height: The headshot height as a fraction of the plot area's height, in (0, 1].
        alpha: Opacity, 0 to 1.
        xref: The x axis to place on.
        yref: The y axis to place on.
        layer: "above" or "below" the traces.
        embed: Inline each image as a data URI instead of linking its URL.
        id_system: "espn" (ESPN athlete ids), "gsis" (NFL) or "league" (the league's own player id: nfl gsis, NBA and
            WNBA Stats ids, MLBAM, NHL), as in ``headshot_url``.
        clip: "none" draws the photo as it is; "circle" clips it to a circle ``height`` tall that the head fills.
            The round picture is made now and goes in as a data URI, so the photo downloads even without ``embed``.
        ring: With ``clip="circle"``, a color, or one per player (None for no ring), for a ring at the circle's edge and
            a light tint of it behind the photo: ``sdvplot.team_colors("nfl", teams)``, for example.
        ring_width: The ring's width as a fraction of the circle's diameter, in [0, 0.5). 0 leaves the tint alone.

    Returns:
        object: ``target`` itself, with the images added.

    Raises:
        InputError: (a ValueError) If ``height``, ``alpha`` or ``ring_width`` is out of range, ``league`` has no ESPN
            headshots, ``id_system`` is not valid for ``league``, ``clip`` is not "none" or "circle", or ``ring`` is not
            a color or one per player, or is given without ``clip="circle"``.
        ValueError: If the inputs differ in length, or an axis is not supported (see ``add_logos``).
        UnsupportedTargetError: (a TypeError) If ``target`` is not a Plotly ``Figure``.
        OfflineError: If the nflverse player table (``id_system="gsis"``), or with ``embed=True`` or ``clip="circle"`` a
            headshot, is neither cached nor downloadable (a DownloadError, also an OSError, for an HTTP error status
            other than 404: a player with no photo is skipped, with one SdvplotWarning).
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.

    Example:
        ::

            import plotly.graph_objects as go
            import sdvplot

            fig = go.Figure(go.Scatter(x=[0.3, 0.7], y=[0.5, 0.5], mode="markers"))
            sdvplot.add_headshots(fig, [0.3], [0.5], ["3139477"], league="nfl", height=0.2)

    See Also:
        sdvplotR geom_nfl_headshots(): https://sdvplotR.sportsdataverse.org/
    """
    return _add(
        target, x, y, players, kind="headshot", league=league, season=None, height=height, alpha=alpha,
        variant="default", xref=xref, yref=yref, layer=layer, embed=embed, id_system=id_system,
        clip=clip, ring=ring, ring_width=ring_width,
    )  # fmt: skip


def axis_logos(
    target: Any,
    axis: str,
    *,
    league: str,
    season: Any = None,
    height: float = 0.1,
    variant: str = "default",
    mark_type: AxisMarkType = "logo",
    embed: bool = False,
    id_system: str = "auto",
) -> Any:
    """Replace a category axis' team labels with the teams' logos (or wordmarks), or a player axis' with headshots.

    The images sit in paper coordinates just outside the plot (under the x axis, left of the y axis), ``height`` of
    the plot area tall; labels that are not teams stay as text, with one SdvplotWarning. The bottom (left) margin grows
    to make room. Call it after adding the traces, so the axis has its categories.

    Args:
        target: A ``plotly.graph_objects.Figure`` whose ``axis`` is a category axis. Player ids look numeric to Plotly
            (and to this inference): for a headshot axis give the axis ``type="category"``.
        axis: "x" or "y" (the first x or y axis).
        league: The SDV league key, e.g. "nfl".
        season: One season for every label.
        height: The image height as a fraction of the plot area's height, in (0, 1].
        variant: "default", "dark", or a named variant from ``marks()``.
        mark_type: "logo", "wordmark" or "headshot". With "headshot" the labels are player ids (``id_system`` "espn",
            "gsis" or "league" as in ``headshot_url``, "auto" meaning "espn"; ``season`` is ignored), drawn at their
            own aspect.
        embed: Inline each image as a data URI instead of linking its URL.
        id_system: The id system of the labels; "auto" tries each in order.

    Returns:
        object: ``target`` itself, with the images added and the resolved labels blanked.

    Raises:
        InputError: (a ValueError) If ``height`` is out of range, ``league``, ``id_system``, ``mark_type`` or
            ``variant`` is unknown, or ``season`` is not a year or is outside the seasons sdvplot knows for the league.
        ValueError: If ``axis`` is not "x"/"y", or the axis is not a category axis.
        UnsupportedTargetError: (a TypeError) If ``target`` is not a Plotly ``Figure``.
        OfflineError: If the logo manifest, or with ``embed=True`` a mark's image, is neither cached nor downloadable (a
            DownloadError, also an OSError, when the CDN answers with an error status; an IntegrityError when it sends a
            file that does not match the manifest's sha256).
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.
        UnsafeCachePathError: (a ValueError) If ``embed=True`` and the manifest's sha256 or extension for a mark would
            put the file outside the cache directory.

    Example:
        ::

            import plotly.graph_objects as go
            import sdvplot

            fig = go.Figure(go.Bar(x=["KC", "BUF", "BAL"], y=[12, 10, 9]))
            sdvplot.axis_logos(fig, "x", league="nfl", height=0.1)

    See Also:
        sdvplotR element_sdv_logo(): https://sdvplotR.sportsdataverse.org/
    """
    letter = axis_letter(axis)
    h = check_height(height)
    fig = _figure(target)
    if _axis_type(fig, letter, letter, []) != "category":
        raise ValueError(f"axis_logos needs a category {letter} axis (team names on the axis)")
    cats = _categories(fig, letter, letter)
    labels = [str(c) for c in cats]
    index: list[Any] = list(range(len(cats)))
    across: list[Any] = [0.0] * len(cats)
    xs, ys = (index, across) if letter == "x" else (across, index)
    placements = place(xs, ys, labels, league=league, season=season, kind=mark_type, variant=variant,
                       id_system=id_system)  # fmt: skip
    placements = present(placements, embed=embed)
    ax = fig.layout[_key(letter, letter)]
    drawn = {int(p.x if letter == "x" else p.y) for p in placements}
    ax.update(tickmode="array", tickvals=cats, ticktext=["" if i in drawn else lab for i, lab in enumerate(labels)])
    if not placements:
        return fig
    plot_h = _plot_size(fig, "x", "y")[1]
    if letter == "x":
        # make room under the plot; the plot area shrinks by what the margin grows, so the images do too
        fig.layout.margin.b = _margin(fig, "b") + math.ceil(h * plot_h / (1 + h))
        lo, hi = 0.0, 1.0
    else:
        lo, hi = _range(fig, "y", "y", [], {c: i for i, c in enumerate(cats)}, mark=0)
        fig.layout.margin.l = _margin(fig, "l") + math.ceil(h * plot_h * max(aspect(p) for p in placements))
    for p, src in zip(placements, image_sources(placements, embed=embed), strict=True):
        loc = int(p.x if letter == "x" else p.y)
        if letter == "x":
            spec = {"x": loc, "y": 0, "xref": "x", "yref": "paper", "sizex": 2 * len(cats), "sizey": h,
                    "xanchor": "center", "yanchor": "top"}  # fmt: skip
        else:
            spec = {"x": 0, "y": loc, "xref": "paper", "yref": "y", "sizex": 1, "sizey": h * abs(hi - lo),
                    "xanchor": "right", "yanchor": "middle"}  # fmt: skip
        fig.add_layout_image(source=src, sizing="contain", layer="above", name=f"sdvplot:axis:{letter}:{p.team_id}",
                             **spec)  # fmt: skip
    return fig


def _span(fig: go.Figure, ref: str) -> float:
    rng = fig.layout[_key(ref, ref[0])].range
    return abs(float(rng[1]) - float(rng[0]))


def _height(fig: go.Figure, im: Any) -> float:
    """A layout image's emitted height as a fraction of the plot height: sizey over its y reference's span."""
    return float(im.sizey) / (1.0 if im.yref == "paper" else _span(fig, im.yref))


def _drawn_marks(target: Any) -> list[tuple[Any, ...]]:
    """Test hook: (team_id, x, y, height, source) for each image add_logos/add_wordmarks/add_headshots drew."""
    out = []
    for im in _figure(target).layout.images:
        parts = (im.name or "").split(":", 2)
        if parts[0] == "sdvplot" and parts[1] != "axis":
            out.append((parts[2], im.x, im.y, _height(target, im), im.source))
    return out


def _drawn_axis_marks(target: Any, axis: str) -> list[tuple[str, float, float]]:
    """Test hook: (team_id, category index, height) for each image on ``axis``, in tick order."""
    letter = axis_letter(axis)
    marks = []
    for im in _figure(target).layout.images:
        parts = (im.name or "").split(":", 3)
        if parts[:3] == ["sdvplot", "axis", letter]:
            marks.append((parts[3], float(im.x if letter == "x" else im.y), _height(target, im)))
    return sorted(marks, key=lambda m: m[1])


def _visible_axis_labels(target: Any, axis: str) -> list[str]:
    """Test hook: the tick labels on ``axis`` still shown as text."""
    return [t for t in (_figure(target).layout[_key(axis_letter(axis), axis)].ticktext or ()) if t]


def _rgb_string(c: str) -> str:
    """A CSS color name or hex as plotly's 'rgb(r, g, b)' (validate_colors takes no names)."""
    from PIL import ImageColor

    if c.startswith("rgb"):
        return c
    r, g, b = ImageColor.getrgb(c)[:3]
    return f"rgb({r}, {g}, {b})"


def add_bins(
    target: Any,
    x: Any,
    y: Any,
    *,
    shape: BinShape | None = None,
    radius: float | None = None,
    side: float | None = None,
    equal_area: bool = False,
    ids: Any = None,
    weights: Any = None,
    origin: tuple[float, float] = (0.0, 0.0),
    value: BinValue = "count",
    fill: float | None = None,
    min_count: int = 1,
    colorscale: Any = "Viridis",
    opacity: float = 1.0,
    xref: str = "x",
    yref: str = "y",
) -> Any:
    """Draw square or hexagonal bins, colored by count or weight, on a Plotly Figure.

    The cells are ``sdvplot.binner``'s, in data units: one ``path`` layout shape per cell (``layer="below"``, so
    traces draw over it), filled from ``colorscale`` by ``value`` (count or weight). One scatter trace named
    ``"sdvplot_bins"`` holds a marker at each centre (invisible until selected) that carries the cell for interaction:
    ``ids`` are the bin ids (``"x,y"``, as sdvplot-js stamps ``data-sdv-id``), ``customdata`` each cell's point ids,
    the marker colors the values (and draw the colorbar), and hovering a cell shows its count and weight.

    Linking: in a static HTML file, pass ``sdvplot.plotly.link_script(fig)`` to ``fig.write_html(post_script=...)``
    (or ``to_html``): plotly.js handlers then link cell and point selections and hover in the browser, with no Python.
    In a ``FigureWidget`` (or Dash) the link is a callback instead: selecting cells gives ``points.point_inds``; the
    ``customdata`` of those markers are the point ids (the row numbers when no ``ids`` were given), which set a points
    trace's ``selectedpoints``. The other way, set the bins trace's ``selectedpoints`` to the cells whose ``customdata``
    holds a selected point. ``sdvplot.bin_ids`` gives a table the same key.

    Args:
        target: A ``plotly.graph_objects.Figure`` (or ``FigureWidget``).
        x: The points' x values, in the axes' data units.
        y: The points' y values.
        shape: ``"square"`` (the default) or ``"hex"``.
        radius: The hexagon's circumradius, in data units; for squares, in place of ``side``, the
            circumradius of the hexagon whose area each square has.
        side: The square's side, in data units.
        equal_area: Insists that squares are sized by ``radius``; giving ``radius`` is enough.
        ids: Optional link ids, one per point (default the row number); see ``sdvplot.hexbin``.
        weights: Optional non-negative weights, one per point (see ``sdvplot.hexbin``): each bin's ``weight``.
        origin: The point a cell centre falls on (default ``(0.0, 0.0)``): a hoop-centred lattice, origin = the
            basket's coordinates.
        value: What the fill encodes: ``"count"`` (the default, the points in each cell) or ``"weight"`` (the sum of
            their ``weights``).
        fill: The drawn cell's size as a fraction of the lattice cell, in (0, 1]: default 0.88 for squares (a gap, so
            they do not touch edge to edge) and 1.0 for hexagons (the tiled hexbin look).
        min_count: Cells with fewer points are not drawn (default 1, every cell). ``min_count=2`` suits shot charts:
            single attempts are not drawn. ``sdvplot.hexbin`` / ``squarebin`` still return every cell.
        colorscale: A Plotly colorscale name or list (default ``"Viridis"``), mapped from the fewest to the most points.
        opacity: The cells' opacity, 0 to 1.
        xref: The x axis to draw on ("x", "x2", ...), for subplots: the shapes' ``xref`` and the trace's ``xaxis``.
        yref: The y axis to draw on ("y", "y2", ...).

    Returns:
        Figure: ``target``, with the shapes and the trace added.

    Raises:
        InputError: If the lattice options are not valid (see ``sdvplot.binner``), ``value`` is not "count" or
            "weight", ``fill`` is not in (0, 1], ``min_count`` is not a whole number >= 1, or ``opacity`` is outside
            [0, 1].
        UnsupportedTargetError: If ``target`` is not a Plotly Figure.
        ValueError: If ``x``, ``y`` and ``ids`` differ in length, or ``xref``/``yref`` does not name an x/y axis.

    Example:
        ::

            import plotly.graph_objects as go
            from sdvplot.plotly import add_bins

            # three Brooklyn shots of 2025-26, legacy tenths of a foot (sportsdataverse-data nba_stats_shots)
            x, y = [0, -1, -44], [0, 7, 252]
            fig = go.Figure(go.Scatter(x=x, y=y, mode="markers", name="shots"))
            add_bins(fig, x, y, side=15, colorscale="Blues")

    See Also:
        sdvplot.binner: https://sdvplot.sportsdataverse.org/docs/reference/binner ;
        Plotly FigureWidget selection: https://plotly.com/python/click-events/
    """
    from plotly.colors import get_colorscale, sample_colorscale  # type: ignore[attr-defined]  # lazy re-exports

    fig = _figure(target)
    alpha = check_alpha(opacity)
    _key(xref, "x")
    _key(yref, "y")
    bins, polygons = _cells(
        x,
        y,
        shape=shape,
        radius=radius,
        side=side,
        equal_area=equal_area,
        ids=ids,
        weights=weights,
        origin=origin,
        fill=fill,
        min_count=min_count,
    )
    counts = _values(bins, value)
    lo, hi = min(counts, default=0), max(counts, default=0)
    # a name, a list of (position, color) pairs, or a list of colors (named, hex or rgb)
    if isinstance(colorscale, str):
        scale = get_colorscale(colorscale)
    elif all(isinstance(c, (list, tuple)) for c in colorscale):
        scale = [[float(pos), _rgb_string(c)] for pos, c in colorscale]
    else:
        colors = [_rgb_string(c) for c in colorscale] * (2 if len(colorscale) == 1 else 1)
        scale = [[i / (len(colors) - 1), c] for i, c in enumerate(colors)]  # evenly spaced, as plotly reads a list
    fills = sample_colorscale(scale, [(c - lo) / (hi - lo) if hi > lo else 0.0 for c in counts]) if bins else []
    shapes = [
        {"type": "path", "path": "M" + "L".join(f"{px},{py}" for px, py in poly) + "Z", "xref": xref, "yref": yref,
         "fillcolor": fill, "opacity": alpha, "layer": "below", "line": {"color": "white", "width": 0.5},
         "name": f"sdvplot_bins:{b.id}"}
        for b, poly, fill in zip(bins, polygons, fills, strict=True)
    ]  # fmt: skip
    fig.update_layout(shapes=[*fig.layout.shapes, *shapes])  # one layout update: add_shape per cell is quadratic
    fig.add_trace(
        go.Scatter(
            x=[b.x for b in bins], y=[b.y for b in bins], ids=[b.id for b in bins], xaxis=xref, yaxis=yref,
            customdata=[list(b.ids) for b in bins], mode="markers", name="sdvplot_bins", showlegend=False,
            marker={"color": counts, "colorscale": scale, "cmin": lo, "cmax": hi, "showscale": True, "opacity": 0,
                    "size": 8, "colorbar": {"title": {"text": value}}},
            selected={"marker": {"opacity": 1}}, unselected={"marker": {"opacity": 0}},
            text=[f"count {b.count}, weight {b.weight:g}" for b in bins],
            hovertemplate="%{text}<extra></extra>",
        )
    )  # fmt: skip
    return fig


# link_script's body: plotly.js events on the div, restyling selectedpoints. CELLS[i] is the points-trace indices of
# cell i's points, worked out in Python, so the browser only indexes. A cell selection selects its points, a point
# selection selects the cells holding them, hovering a cell highlights its points until the pointer leaves.
_LINK_JS = """(function () {
  var gd = document.getElementById("{plot_id}");
  var BINS = %(bins)d, POINTS = %(points)d;
  var CELLS = %(cells)s;
  var chosen = null;
  function show(cells, points) {
    Plotly.restyle(gd, {selectedpoints: [cells]}, [BINS]);
    Plotly.restyle(gd, {selectedpoints: [points]}, [POINTS]);
  }
  gd.on("plotly_selected", function (ev) {
    if (!ev || !ev.points) return;
    var cells = [], points = [];
    ev.points.forEach(function (p) {
      if (p.curveNumber === BINS) cells.push(p.pointIndex);
      else if (p.curveNumber === POINTS) points.push(p.pointIndex);
    });
    if (cells.length) {
      var held = {};
      cells.forEach(function (c) { CELLS[c].forEach(function (r) { held[r] = true; }); });
      points = Object.keys(held).map(Number).sort(function (a, b) { return a - b; });
    } else {
      var picked = {};
      points.forEach(function (r) { picked[r] = true; });
      CELLS.forEach(function (rows, c) { if (rows.some(function (r) { return picked[r]; })) cells.push(c); });
    }
    chosen = points;
    show(cells, points);
  });
  gd.on("plotly_deselect", function () { chosen = null; show(null, null); });
  gd.on("plotly_hover", function (ev) {
    var p = ev && ev.points && ev.points.filter(function (q) { return q.curveNumber === BINS; })[0];
    if (p) Plotly.restyle(gd, {selectedpoints: [CELLS[p.pointIndex]]}, [POINTS]);
  });
  gd.on("plotly_unhover", function (ev) {
    if (ev && ev.points && ev.points.some(function (q) { return q.curveNumber === BINS; }))
      Plotly.restyle(gd, {selectedpoints: [chosen]}, [POINTS]);
  });
})();"""


def link_script(target: Any, *, points: int = 0, bins: int | None = None) -> str:
    """The JavaScript that links ``add_bins``' cells to a points trace in a static HTML file, with no Python running.

    Pass it to ``fig.write_html(post_script=...)`` or ``fig.to_html(post_script=...)``: Plotly runs it after the plot
    is drawn (its ``{plot_id}`` placeholder becomes the div's id). It registers plotly.js handlers on the div:
    selecting cells (box or lasso select) selects their points on the points trace, selecting points selects the cells
    holding them, double-click deselects both, and hovering a cell highlights its points until the pointer leaves. A
    point belongs to a cell when its link id is among the cell's ``customdata``: the points trace's own ``customdata``
    (its first element when each is a list) as a string, as ``sdvplot.hexbin`` writes ids, else its row number, which
    is ``add_bins``' default id. The figure is read once, now: call it after the traces are final.

    Args:
        target: A ``plotly.graph_objects.Figure`` that ``add_bins`` drew on.
        points: The index of the points trace in ``fig.data`` (default 0, the first trace).
        bins: The index of the bins trace (default the last trace named ``"sdvplot_bins"``).

    Returns:
        str: The script, for ``post_script``.

    Raises:
        UnsupportedTargetError: If ``target`` is not a Plotly Figure.
        ValueError: If the figure has no ``add_bins`` trace, ``bins`` is not one, or ``points`` is not the index of
            another trace.

    Example:
        ::

            import plotly.graph_objects as go
            from sdvplot.plotly import add_bins, link_script

            # three Brooklyn shots of 2025-26, legacy tenths of a foot (sportsdataverse-data nba_stats_shots)
            x, y = [0, -1, -44], [0, 7, 252]
            fig = go.Figure(go.Scatter(x=x, y=y, mode="markers", name="shots"))
            add_bins(fig, x, y, side=15)
            fig.update_layout(dragmode="select")
            html = fig.to_html(post_script=link_script(fig))  # or fig.write_html("shots.html", post_script=...)

    See Also:
        sdvplot.plotly.add_bins: https://sdvplot.sportsdataverse.org/docs/reference/plotly ;
        Plotly post_script: https://plotly.com/python-api-reference/generated/plotly.io.to_html.html
    """
    import json

    from sdvplot._bins import _to_id

    data = _figure(target).data
    named = [i for i, t in enumerate(data) if t.name == "sdvplot_bins"]
    if not named:
        raise ValueError("the figure has no add_bins trace (named 'sdvplot_bins') to link")
    b = named[-1] if bins is None else bins
    if b not in named:
        raise ValueError(f"bins must be the index of an add_bins trace ({named}), got {bins!r}")
    if isinstance(points, bool) or not isinstance(points, int) or not 0 <= points < len(data) or points == b:
        raise ValueError(
            f"points must be the index of the points trace, another of the {len(data)} traces, got {points!r}"
        )
    pts = data[points]
    custom = pts.customdata
    n = len(custom) if custom is not None else len(pts.x if pts.x is not None else ())
    keys: dict[str, list[int]] = {}
    for r in range(n):
        k = str(r)
        if custom is not None:
            c = custom[r]
            if isinstance(c, (list, tuple)) or getattr(c, "ndim", 0) >= 1:  # a row of 2-D customdata (Plotly Express)
                c = c[0] if len(c) else None
            k = _to_id(c)
        keys.setdefault(k, []).append(r)
    cells = [sorted(r for i in dict.fromkeys(ids) for r in keys.get(str(i), ())) for ids in data[b].customdata or ()]
    return _LINK_JS % {"bins": b, "points": points, "cells": json.dumps(cells, separators=(",", ":"))}


def _drawn_bins(target: Any) -> list[tuple[str, float, float, int, tuple[str, ...]]]:
    """Test hook: (bin id, x, y, count, point ids) for each cell add_bins drew, in draw order."""
    out = []
    for t in _figure(target).data:
        if t.name == "sdvplot_bins":
            cells = zip(t.ids, t.x, t.y, t.marker.color, t.customdata, strict=True)
            out += [(i, float(cx), float(cy), int(n), tuple(c)) for i, cx, cy, n, c in cells]
    return out
