"""One front door for every library: sdvplot.add_logos(target, ...) routes to the adapter for target's library.

Each adapter registers at the end of this module (registering imports nothing; the adapter module loads on first
use). The full adapter contract, its rules and its test hooks are documented in sdvplot.testing; in short, an adapter
module exposes add_logos, add_wordmarks, add_headshots and axis_logos, plus the test hook

    _drawn_marks(target) -> list[tuple]

which returns one (team_id, x, y, height) or (team_id, x, y, height, url) tuple per image the adapter drew, in draw
order. team_id is the canonical string id, x/y are the position values passed in (positional, never index labels),
height is the fraction of the plot height the image was drawn at (measured, not the value asked for), and url the
image source it drew.

add_logos must return the object that was drawn on: the target itself when the library mutates in place
(matplotlib), or the new object when it builds one (plotnine, altair, tables). The harness reads _drawn_marks from
the returned object when it is not None, and from the target otherwise.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from types import ModuleType
from typing import TYPE_CHECKING, Any, TypeVar, overload

from sdvplot._errors import OptionalDependencyError, UnsupportedTargetError

if TYPE_CHECKING:
    from bokeh.models import Plot
    from folium import Map
    from great_tables import GT
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from plotly.basedatatypes import BaseFigure
    from plotnine import ggplot

# The targets whose verbs return the target itself, or a new object of its type (plotnine, great_tables), so the
# result has the type the target had. Altair is not one: a Chart comes back as a LayerChart.
_Target = TypeVar("_Target", bound="Axes | Figure | BaseFigure | ggplot | GT | Plot | Map")
# The same, for the libraries that draw axis logos
_AxisTarget = TypeVar("_AxisTarget", bound="Axes | Figure | BaseFigure | ggplot")


@dataclass(frozen=True)
class Adapter:
    name: str  # display name, e.g. "Plotly"
    package: str  # top-level package of the target object's type, e.g. "plotly"
    module: str  # adapter module, e.g. "sdvplot.plotly"
    extra: str  # pip extra, e.g. "plotly"


ADAPTERS: dict[str, Adapter] = {}


def register_adapter(adapter: Adapter) -> None:
    ADAPTERS[adapter.package] = adapter


def adapter_for(target: Any) -> ModuleType:
    """The adapter module for target's library.

    Walks type(target).__mro__ and uses the first class whose top-level package is registered, so a user's
    subclass of a library class (even one defined in __main__) still reaches that library's adapter.
    """
    cls = type(target)
    adapter = None
    for klass in cls.__mro__:
        adapter = ADAPTERS.get((klass.__module__ or "").split(".")[0])
        if adapter is not None:
            break
    if adapter is None:
        supported = ", ".join(sorted(a.name for a in ADAPTERS.values())) or "none yet"
        raise UnsupportedTargetError(
            f"sdvplot has no adapter for {cls.__module__}.{cls.__name__} objects; supported: {supported}"
        )
    try:
        return importlib.import_module(adapter.module)
    except OptionalDependencyError:
        raise  # the adapter module's requires_extra already named the extra
    except ModuleNotFoundError as e:
        # Only a missing adapter module or target library (ModuleNotFoundError) means "extra not installed";
        # any other ImportError (a broken transitive import inside the adapter) is a real bug: surface it unchanged.
        name = e.name or ""
        if name == adapter.module or name == adapter.package or name.startswith(adapter.package + "."):
            raise OptionalDependencyError(
                f"{adapter.name} support needs the {adapter.extra} extra: pip install sdvplot[{adapter.extra}]"
            ) from e
        raise


@overload
def add_logos(target: _Target, *args: Any, **kwargs: Any) -> _Target: ...
@overload
def add_logos(target: Any, *args: Any, **kwargs: Any) -> Any: ...
def add_logos(target: Any, *args: Any, **kwargs: Any) -> Any:
    """Add team logos to a plot or table of any supported library.

    Routes to the adapter for ``target``'s library (matplotlib, plotnine, Plotly, Altair, great_tables, ...) and returns
    the object that was drawn on: ``target`` itself when the library mutates in place, a new object otherwise. Plots and
    tables take different arguments. A plot (matplotlib, plotnine, Plotly, Altair, Bokeh, HoloViews, folium and pygal)
    takes ``x``, ``y`` and ``teams``, and a ``height`` that is a fraction of the plot height. A great_tables ``GT``
    takes ``columns`` and a ``height`` in pixels, with no ``alpha`` or ``variant`` (see
    ``sdvplot.great_tables.gt_sdv_logos``).

    Args:
        target: The plot or table object. Its type picks the adapter.
        *args: Passed to the adapter. For a plot: ``x``, ``y`` (positions in the target's own coordinates) and
            ``teams`` (the team values to draw), in that order. For a table: ``columns`` (the columns whose cells
            become marks).
        **kwargs: Passed to the adapter: ``league`` (the SDV league key) and ``season`` (for a plot one season or one
            per team, for a table one season).
            For a plot, also ``height`` (a fraction of the plot height, in (0, 1]), ``alpha`` (opacity, 0 to 1) and
            ``variant`` (a mark variant, as in ``logo_url``); for a table, ``height`` is in pixels (default 30).

    Returns:
        object: The drawn-on plot or table: ``target`` itself, or the new object the adapter built.

    Raises:
        UnsupportedTargetError: (a TypeError) If no adapter is registered for ``target``'s library, or the adapter
            cannot draw on this kind of ``target`` (a pygal Bar chart, a folium FeatureGroup).
        OptionalDependencyError: (a ModuleNotFoundError) If the adapter's optional extra is not installed, or a mark a
            raster adapter draws is an SVG and the ``svg`` extra is not installed.
        TypeError: If the adapter does not take an argument given (a table takes no ``x``, ``y``, ``alpha``).
        InputError: (a ValueError) If a value is out of range: a plot ``height`` outside (0, 1] or ``alpha`` outside [0,
            1], or a table ``height`` below 1 pixel (a fraction such as 0.1 is a plot's unit, not a table's); or
            ``league``, ``id_system``, ``variant`` or ``season`` is not one sdvplot knows.
        ValueError: If the adapter's own checks fail (inputs of different lengths, an axis it cannot place on); its page
            lists them.
        UnresolvedTeamError: (a ValueError) If a table adapter is given ``strict=True`` and a value does not resolve.
        OfflineError: If a download the adapter needs (the logo manifest, a mark's image, a headshot) fails and no
            cached copy exists: a DownloadError (also an OSError) for an HTTP error status, an IntegrityError for a file
            that does not match the manifest's sha256. Which downloads an adapter makes is on its page.
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.

    Example:
        ::

            import matplotlib.pyplot as plt
            import sdvplot

            fig, ax = plt.subplots()
            ax.set_xlim(0, 30)
            ax.set_ylim(-10, 0)
            sdvplot.add_logos(ax, [10, 20], [-3, -7], ["KC", "BUF"], league="nfl", height=0.15)

    See Also:
        sdvplotR: https://sdvplotR.sportsdataverse.org/ ;
        sdv-py: https://py.sportsdataverse.org/
    """
    return adapter_for(target).add_logos(target, *args, **kwargs)


@overload
def add_wordmarks(target: _Target, *args: Any, **kwargs: Any) -> _Target: ...
@overload
def add_wordmarks(target: Any, *args: Any, **kwargs: Any) -> Any: ...
def add_wordmarks(target: Any, *args: Any, **kwargs: Any) -> Any:
    """Add team wordmarks to a plot or table of any supported library.

    Routes to the adapter for ``target``'s library (matplotlib, plotnine, Plotly, Altair, great_tables, ...) and returns
    the object that was drawn on: ``target`` itself when the library mutates in place, a new object otherwise. Plots and
    tables take different arguments. A plot (matplotlib, plotnine, Plotly, Altair, Bokeh, HoloViews, folium and pygal)
    takes ``x``, ``y`` and ``teams``, and a ``height`` that is a fraction of the plot height. A great_tables ``GT``
    takes ``columns`` and a ``height`` in pixels, with no ``alpha`` or ``variant`` (see
    ``sdvplot.great_tables.gt_sdv_wordmarks``).

    Args:
        target: The plot or table object. Its type picks the adapter.
        *args: Passed to the adapter. For a plot: ``x``, ``y`` (positions in the target's own coordinates) and
            ``teams`` (the team values to draw), in that order. For a table: ``columns`` (the columns whose cells
            become marks).
        **kwargs: Passed to the adapter: ``league`` (the SDV league key) and ``season`` (for a plot one season or one
            per team, for a table one season).
            For a plot, also ``height`` (a fraction of the plot height, in (0, 1]), ``alpha`` (opacity, 0 to 1) and
            ``variant`` (a mark variant, as in ``logo_url``); for a table, ``height`` is in pixels (default 30).

    Returns:
        object: The drawn-on plot or table: ``target`` itself, or the new object the adapter built.

    Raises:
        UnsupportedTargetError: (a TypeError) If no adapter is registered for ``target``'s library, or the adapter
            cannot draw on this kind of ``target`` (a pygal Bar chart, a folium FeatureGroup).
        OptionalDependencyError: (a ModuleNotFoundError) If the adapter's optional extra is not installed, or a mark a
            raster adapter draws is an SVG and the ``svg`` extra is not installed.
        TypeError: If the adapter does not take an argument given (a table takes no ``x``, ``y``, ``alpha``).
        InputError: (a ValueError) If a value is out of range: a plot ``height`` outside (0, 1] or ``alpha`` outside [0,
            1], or a table ``height`` below 1 pixel (a fraction such as 0.1 is a plot's unit, not a table's); or
            ``league``, ``id_system``, ``variant`` or ``season`` is not one sdvplot knows.
        ValueError: If the adapter's own checks fail (inputs of different lengths, an axis it cannot place on); its page
            lists them.
        UnresolvedTeamError: (a ValueError) If a table adapter is given ``strict=True`` and a value does not resolve.
        OfflineError: If a download the adapter needs (the logo manifest, a mark's image, a headshot) fails and no
            cached copy exists: a DownloadError (also an OSError) for an HTTP error status, an IntegrityError for a file
            that does not match the manifest's sha256. Which downloads an adapter makes is on its page.
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.

    Example:
        ::

            import matplotlib.pyplot as plt
            import sdvplot

            fig, ax = plt.subplots()
            sdvplot.add_wordmarks(ax, [0.5], [0.5], ["KC"], league="nfl", height=0.1)

    See Also:
        sdvplotR: https://sdvplotR.sportsdataverse.org/ ;
        sdv-py: https://py.sportsdataverse.org/
    """
    return adapter_for(target).add_wordmarks(target, *args, **kwargs)


@overload
def add_headshots(target: _Target, *args: Any, **kwargs: Any) -> _Target: ...
@overload
def add_headshots(target: Any, *args: Any, **kwargs: Any) -> Any: ...
def add_headshots(target: Any, *args: Any, **kwargs: Any) -> Any:
    """Add player headshots to a plot or table of any supported library.

    Routes to the adapter for ``target``'s library (matplotlib, plotnine, Plotly, Altair, great_tables, ...) and returns
    the object that was drawn on: ``target`` itself when the library mutates in place, a new object otherwise. For
    headshots, ``teams`` holds player ids and ``league`` picks the ESPN league. Plots and tables take different
    arguments. A plot (matplotlib, plotnine, Plotly, Altair, Bokeh, HoloViews, folium and pygal) takes ``x``, ``y`` and
    ``teams``, and a ``height`` that is a fraction of the plot height. A great_tables ``GT`` takes ``columns`` and a
    ``height`` in pixels, with no ``alpha`` (see ``sdvplot.great_tables.gt_sdv_headshots``).

    Args:
        target: The plot or table object. Its type picks the adapter.
        *args: Passed to the adapter. For a plot: ``x``, ``y`` (positions in the target's own coordinates) and
            ``teams`` (the player ids to draw), in that order. For a table: ``columns`` (the columns whose cells
            become headshots).
        **kwargs: Passed to the adapter: ``league`` (the SDV league key) and ``id_system`` (``"espn"``, ``"gsis"`` or
            ``"league"``, as in ``headshot_url``). For a plot, also ``height`` (a fraction of the plot height, in
            (0, 1]) and ``alpha`` (opacity, 0 to 1); for a table, ``height`` is in pixels (default 30). Headshots take
            no ``season`` or ``variant``. ``clip="circle"`` clips each photo to a circle; on a plot, ``ring`` (a color,
            or one per player) and ``ring_width`` draw a ring around it.

    Returns:
        object: The drawn-on plot or table: ``target`` itself, or the new object the adapter built.

    Raises:
        UnsupportedTargetError: (a TypeError) If no adapter is registered for ``target``'s library, or the adapter
            cannot draw on this kind of ``target`` (a pygal Bar chart, a folium FeatureGroup).
        OptionalDependencyError: (a ModuleNotFoundError) If the adapter's optional extra is not installed, or a mark a
            raster adapter draws is an SVG and the ``svg`` extra is not installed.
        TypeError: If the adapter does not take an argument given (a table takes no ``x``, ``y``, ``alpha``).
        InputError: (a ValueError) If a value is out of range: a plot ``height`` outside (0, 1] or ``alpha`` outside [0,
            1], or a table ``height`` below 1 pixel (a fraction such as 0.1 is a plot's unit, not a table's); or
            ``league`` has no ESPN headshots, ``id_system`` is not valid for it, or ``clip``, ``ring`` or ``ring_width``
            is not one the adapter takes.
        ValueError: If the adapter's own checks fail (inputs of different lengths, an axis it cannot place on); its page
            lists them.
        OfflineError: If a download the adapter needs (the logo manifest, a mark's image, a headshot) fails and no
            cached copy exists: a DownloadError (also an OSError) for an HTTP error status, an IntegrityError for a file
            that does not match the manifest's sha256. Which downloads an adapter makes is on its page.
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.

    Example:
        ::

            import matplotlib.pyplot as plt
            import sdvplot

            fig, ax = plt.subplots()
            sdvplot.add_headshots(ax, [0.5], [0.5], ["3139477"], league="nfl", height=0.2)

            # round, ringed in the team's color
            sdvplot.add_headshots(
                ax, [0.2], [0.5], ["3918298"], league="nfl", height=0.2, clip="circle",
                ring=sdvplot.team_colors("nfl", ["BUF"]),
            )

    See Also:
        sdvplotR: https://sdvplotR.sportsdataverse.org/ ;
        sdv-py: https://py.sportsdataverse.org/
    """
    return adapter_for(target).add_headshots(target, *args, **kwargs)


@overload
def axis_logos(target: _AxisTarget, *args: Any, **kwargs: Any) -> _AxisTarget: ...
@overload
def axis_logos(target: Any, *args: Any, **kwargs: Any) -> Any: ...
def axis_logos(target: Any, *args: Any, **kwargs: Any) -> Any:
    """Replace an axis' team labels with team logos (or a player axis' with headshots) on any supported library.

    Routes to the adapter for ``target``'s library (matplotlib, plotnine, Plotly, Altair, great_tables, ...) and returns
    the object that was drawn on: ``target`` itself when the library mutates in place, a new object otherwise. The
    adapters that draw axis logos (matplotlib, plotnine, Plotly and Altair) all take ``axis_logos(target, axis, *,
    league, season=None, height=0.1, variant="default", mark_type="logo", id_system="auto")``, and Plotly and Altair
    also take ``embed``. Bokeh, HoloViews, folium, pygal and great_tables have no axis logos: there it raises
    UnsupportedTargetError (a TypeError).

    Args:
        target: The plot object. Its type picks the adapter.
        *args: Passed to the adapter: ``axis`` (which axis' tick labels to replace, ``"x"`` or ``"y"``).
        **kwargs: Passed to the adapter: ``league`` (the SDV league key, required), ``season`` (one season for every
            label, default ``None``), ``height`` (the mark's height as a fraction of the plot height, default 0.1),
            and ``variant``, ``mark_type`` and ``id_system`` as in ``logo_url`` and ``resolve``.
            ``mark_type="headshot"`` reads the labels as player ids (``id_system`` "espn", "gsis", "league" or a
            provider as in ``headshot_url``; "auto" means "espn") and draws their headshots at their own aspect, as
            sdvplotR's ``scale_*_sdv_headshots()``.

    Returns:
        object: The drawn-on plot: ``target`` itself, or the new object the adapter built.

    Raises:
        UnsupportedTargetError: (a TypeError) If no adapter is registered for ``target``'s library, its library has no
            axis logos (Bokeh, HoloViews, folium, pygal, great_tables), or the adapter cannot draw on this kind of
            ``target``.
        OptionalDependencyError: (a ModuleNotFoundError) If the adapter's optional extra is not installed, or a mark a
            raster adapter draws is an SVG and the ``svg`` extra is not installed.
        InputError: (a ValueError) If ``height`` is outside (0, 1], or ``league``, ``id_system``, ``mark_type``,
            ``variant`` or ``season`` is not one sdvplot knows.
        ValueError: If ``axis`` is not "x"/"y", or the axis is not one the adapter can read team labels from (its page
            lists the cases).
        OfflineError: If a download the adapter needs (the logo manifest, a mark's image) fails and no cached copy
            exists: a DownloadError (also an OSError) for an HTTP error status, an IntegrityError for a file that does
            not match the manifest's sha256. Which downloads an adapter makes is on its page.
        UnsafeDownloadError: (an OSError) If a download is refused: larger than the byte cap, past the deadline, or
            redirected away from https.

    Example:
        ::

            import matplotlib.pyplot as plt
            import sdvplot

            fig, ax = plt.subplots()
            ax.bar(["KC", "BUF", "BAL"], [12, 10, 9])
            sdvplot.axis_logos(ax, "x", league="nfl", height=0.08)

    See Also:
        sdvplotR: https://sdvplotR.sportsdataverse.org/ ;
        sdv-py: https://py.sportsdataverse.org/
    """
    return adapter_for(target).axis_logos(target, *args, **kwargs)


def add_bins(target: Any, *args: Any, **kwargs: Any) -> Any:
    """Draw square or hexagonal bins, colored by count or weight, on a plot of any library that has a binned form.

    Routes to the adapter's ``add_bins``: matplotlib (a ``PolyCollection``), plotnine (a ``geom_polygon`` layer),
    Plotly (path shapes plus a selectable trace; ``sdvplot.plotly.link_script`` links it in static HTML), Bokeh (a
    ``patches`` glyph, with linked selection), HoloViews (the Bokeh glyph through a plot hook, linked the same way),
    Altair (an ``area`` layer with a selection param), folium (GeoJSON polygons, in degrees of longitude and latitude)
    and pygal (SVG polygons). Every adapter bins with ``sdvplot.binner``, so the cells, their ids (``"x,y"``, the
    ``data-sdv-id`` of sdvplot-js) and the points in each are the same everywhere; each adapter's page says how its
    cells link to points and tables.

    Args:
        target: The plot object. Its type picks the adapter.
        *args: Passed to the adapter: ``x`` and ``y``, the points' coordinates in the plot's data units.
        **kwargs: Passed to the adapter: ``shape`` (``"square"``, the default, or ``"hex"``), ``side``, ``radius``,
            ``equal_area`` and ``origin`` (as ``sdvplot.binner``: ``origin`` is the point a cell centre falls on, a
            hoop-centred lattice with origin = the basket's coordinates), ``weights`` (one per point, each bin's
            ``weight``), ``value`` (``"count"`` or ``"weight"``, what the fill encodes), ``fill`` (the drawn cell's
            size as a fraction of the lattice cell: 0.88 for squares, 1.0 for hexagons by default), ``min_count``
            (cells with fewer points are not drawn; ``min_count=2`` drops single attempts from a shot chart), and the
            adapter's own styling and linking options.

    Returns:
        object: The drawn-on plot: ``target`` itself, or the new chart (Altair, plotnine, HoloViews).

    Raises:
        UnsupportedTargetError: (a TypeError) If no adapter is registered for ``target``'s library, or its library has
            no ``add_bins`` (the table libraries).
        OptionalDependencyError: (a ModuleNotFoundError) If the adapter's optional extra is not installed.
        InputError: (a ValueError) If the lattice options are not valid (see ``sdvplot.binner``), or ``value``,
            ``fill`` or ``min_count`` is not one ``add_bins`` takes.
        ValueError: If ``x``, ``y`` and ``weights`` differ in length, or a weight is negative.

    Example:
        ::

            import matplotlib.pyplot as plt
            import sdvplot

            # three Brooklyn shots of 2025-26, legacy tenths of a foot (sportsdataverse-data nba_stats_shots)
            fig, ax = plt.subplots()
            sdvplot.add_bins(ax, [0, -1, -44], [0, 7, 252], side=15, cmap="Blues")

    See Also:
        sdvplot.binner: https://sdvplot.sportsdataverse.org/docs/reference/binner ;
        sdvplot-js shot charts: https://sdvplot-js.sportsdataverse.org/
    """
    adapter = adapter_for(target)
    if not hasattr(adapter, "add_bins"):
        raise UnsupportedTargetError(
            f"{adapter.__name__} has no add_bins; bins draw on matplotlib, plotnine, Plotly, Bokeh, HoloViews, "
            "Altair, folium and pygal plots"
        )
    return adapter.add_bins(target, *args, **kwargs)


# The adapters sdvplot ships. Registering imports nothing: the adapter module loads on first use.
register_adapter(Adapter("matplotlib", "matplotlib", "sdvplot.matplotlib", "mpl"))
register_adapter(Adapter("seaborn", "seaborn", "sdvplot.matplotlib", "mpl"))
register_adapter(Adapter("plotnine", "plotnine", "sdvplot.plotnine", "plotnine"))
register_adapter(Adapter("great_tables", "great_tables", "sdvplot.great_tables", "tables"))
register_adapter(Adapter("plotly", "plotly", "sdvplot.plotly", "plotly"))
register_adapter(Adapter("altair", "altair", "sdvplot.altair", "altair"))
register_adapter(Adapter("bokeh", "bokeh", "sdvplot.bokeh", "bokeh"))
register_adapter(Adapter("holoviews", "holoviews", "sdvplot.holoviews", "holoviews"))
register_adapter(Adapter("folium", "folium", "sdvplot.folium", "folium"))
register_adapter(Adapter("pygal", "pygal", "sdvplot.pygal", "pygal"))
