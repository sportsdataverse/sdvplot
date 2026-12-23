"""sportypy playing surfaces in team colors: the port of sdvplotR's sdv_surface()."""

from __future__ import annotations

import contextlib
import importlib
import importlib.metadata
import math
import re
from collections.abc import Iterator
from typing import Any

from sdvplot._colors import team_colors
from sdvplot._contrast import contrast, on_color
from sdvplot._errors import InputError, OptionalDependencyError

# SDV league -> (sportypy.surfaces module, class): the SDV surface-key table shared with sdvplot-js (src/surfaces.ts)
# and sdvplotR (surface_map). Always the sport module: the top-level sportypy.surfaces.NCAACourt is the tennis court
# and NCAAField the football field, shadowing the basketball court and the baseball field.
SURFACES: dict[str, tuple[str, str]] = {
    "nfl": ("football", "NFLField"),
    "aaf": ("football", "NFLField"),
    "ufl": ("football", "NFLField"),
    "usfl": ("football", "NFLField"),
    "xfl": ("football", "NFLField"),
    "cfb": ("football", "NCAAField"),
    "cfl": ("football", "CFLField"),
    "nfhs_football": ("football", "NFHSField"),  # 11-player
    "nba": ("basketball", "NBACourt"),
    "nbagl": ("basketball", "NBAGLeagueCourt"),
    "wnba": ("basketball", "WNBACourt"),
    "mbb": ("basketball", "NCAACourt"),
    "wbb": ("basketball", "NCAACourt"),
    "fiba": ("basketball", "FIBACourt"),
    "nfhs_basketball": ("basketball", "NFHSCourt"),
    "mlb": ("baseball", "MLBField"),
    "milb": ("baseball", "MiLBField"),
    "ncaa_baseball": ("baseball", "NCAAField"),
    "little_league": ("baseball", "LittleLeagueField"),
    "pony": ("baseball", "PonyField"),
    "nfhs_baseball": ("baseball", "NFHSField"),
    "ncaa_softball": ("softball", "NCAASoftballField"),
    "nhl": ("hockey", "NHLRink"),
    "whl": ("hockey", "NHLRink"),
    "pwhl": ("hockey", "PWHLRink"),
    "ahl": ("hockey", "AHLRink"),
    "echl": ("hockey", "ECHLRink"),
    "ohl": ("hockey", "OHLRink"),
    "qmjhl": ("hockey", "QMJHLRink"),
    "ushl": ("hockey", "USHLRink"),
    "phf": ("hockey", "PHFRink"),
    "iihf": ("hockey", "IIHFRink"),
    "nwhl": ("hockey", "NWHLRink"),
    "ncaa_mhockey": ("hockey", "NCAARink"),
    "ncaa_whockey": ("hockey", "NCAARink"),
    "soccer": ("soccer", "FIFAPitch"),  # drawn 105 x 68 m (SOCCER_PITCH)
    "fifa": ("soccer", "FIFAPitch"),
    "epl": ("soccer", "EPLPitch"),
    "mls": ("soccer", "MLSPitch"),
    "nwsl": ("soccer", "NWSLPitch"),
    "ncaa_soccer": ("soccer", "NCAAPitch"),
    "nll": ("lacrosse", "NLLField"),
    "pll": ("lacrosse", "PLLField"),
    "world_lacrosse": ("lacrosse", "WorldLacrosseField"),
    "ncaa_mlacrosse": ("lacrosse", "NCAAMLacrosseField"),
    "ncaa_wlacrosse": ("lacrosse", "NCAAWLacrosseField"),
    "usa_mlacrosse": ("lacrosse", "USAMLacrosseField"),
    "usa_wlacrosse": ("lacrosse", "USAWLacrosseField"),
    "atp": ("tennis", "ATPCourt"),
    "wta": ("tennis", "WTACourt"),
    "itf": ("tennis", "ITFCourt"),
    "ita": ("tennis", "ITACourt"),
    "usta": ("tennis", "USTACourt"),
    "ncaa_tennis": ("tennis", "NCAACourt"),
    "fivb": ("volleyball", "FIVBCourt"),
    "usa_volleyball": ("volleyball", "USAVolleyballCourt"),
    "ncaa_volleyball": ("volleyball", "NCAACourt"),
    "wcf": ("curling", "WCFSheet"),
    "curling_canada": ("curling", "CurlingCanadaSheet"),
}
# The keys that are no SDV team league: a team is refused (as in sdvplotR and sdvplot-js)
NO_TEAMS = frozenset({
    "nfhs_football", "nfhs_basketball", "little_league", "pony", "nfhs_baseball", "nwhl", "fifa", "epl", "mls", "nwsl",
    "ncaa_soccer", "world_lacrosse", "usa_mlacrosse", "usa_wlacrosse", "atp", "wta", "itf", "ita", "usta",
    "ncaa_tennis", "fivb", "usa_volleyball", "ncaa_volleyball", "wcf", "curling_canada",
})  # fmt: skip
SOCCER_PITCH = {"pitch_length": 105, "pitch_width": 68}  # sportypy's fifa default is FIFA's 120 x 90 m maximum
# sportyR's regulation surface colors (sdvplotR's surface_base): the ground a team's center logo sits on
SURFACE_BASE = {
    "basketball": "#d2ab6f",
    "football": "#196f0c",
    "hockey": "#ffffff",
    "soccer": "#196f0c",
    "baseball": "#395d33",
    "softball": "#395d33",
    "lacrosse": "#195f0c",
}
_DRAW_KWARGS = ("display_range", "xlim", "ylim", "rotation")
DIAMONDS = ("baseball", "softball")  # origin at home plate: the center logo goes in shallow center field
FIELD_LOGO_FRACTION = 0.15  # a diamond's logo is this fraction of the center-field distance across (as sdvplotR)
_NUMBER_FONT = "Clarendon-Regular"  # sportypy's football yard-line number font (data/surface_dimensions.json)
SPORTYPY_MIN = (1, 2, 6)  # the surfaces extra's floor (pyproject.toml)
_FLOOR = ".".join(map(str, SPORTYPY_MIN))
SPORTYPY_HINT = f'needs sportypy {_FLOOR} or newer: pip install -U "sportypy>={_FLOOR}"'


def _release(version: str) -> tuple[int, ...] | None:
    """A version's leading release numbers ("1.2.6rc1" -> (1, 2, 6)); None when it starts with none."""
    # ponytail: a pre- or dev release of the floor counts as the floor; packaging.version if sdvplot ever needs it
    match = re.match(r"\d+(?:\.\d+)*", version)
    return tuple(map(int, match.group().split("."))) if match else None


def _check_sportypy(caller: str) -> None:
    """Refuse an installed sportypy older than ``SPORTYPY_MIN`` with ``SPORTYPY_HINT``: PyPI's 1.0.0 has most of the
    modules and classes the surface tables name (and 1.2.0-1.2.5 all of them), so only its version tells. A sportypy
    that is not installed is left to the import that follows, which raises the same hint. The version is the installed
    distribution's metadata, which ``pip install -U`` keeps in step with the code imported."""
    try:
        installed = importlib.metadata.version("sportypy")
    except importlib.metadata.PackageNotFoundError:
        return
    release = _release(installed)
    if release is not None and release < SPORTYPY_MIN:
        raise OptionalDependencyError(f"{caller} {SPORTYPY_HINT} (found {installed})", name="sportypy")


def _has_font(family: str) -> bool:
    """Whether matplotlib can find ``family`` itself; asking with no fallback logs nothing."""
    from matplotlib import font_manager

    try:
        font_manager.findfont(font_manager.FontProperties(family=family), fallback_to_default=False)
    except ValueError:
        return False
    return True


@contextlib.contextmanager
def _polygon_limits(ax: Any) -> Iterator[None]:
    """Within the block, ``ax.add_patch`` takes a polygon's data limits from its vertices in one call.

    matplotlib walks every segment of an added patch as a Bezier curve to find its extrema, and sportypy draws its
    circles and arcs as 10,000-point polygons: a rink or court walked ~1.3 M segments, 16-19 s. A straight segment's
    extrema are its two ends, so a polygon's vertices are exactly the points matplotlib's walk measures (the CLOSEPOLY
    slot is not a point; one vertex alone is no segment). Anything else (a curve, a NaN, a transform not in data on
    both axes, a non-rectilinear Axes) goes through matplotlib's own walk.
    """
    import numpy as np
    from matplotlib.patches import Polygon
    from matplotlib.path import Path

    straight = (Path.LINETO, Path.CLOSEPOLY)

    walk = ax._update_patch_limits  # the Axes' own updater, or one set on it before this block
    own = vars(ax).get("_update_patch_limits")

    def update(patch: Any) -> None:
        path, transform = patch.get_path(), patch.get_transform()
        codes, vertices = path.codes, path.vertices
        if not (
            isinstance(patch, Polygon)
            and len(vertices) > 1
            and (codes is None or (codes[0] == Path.MOVETO and np.isin(codes[1:], straight).all()))
            and np.isfinite(vertices).all()
            and ax.name == "rectilinear"
            and transform.contains_branch(ax.transData)
        ):
            walk(patch)
            return
        points = vertices if codes is None else vertices[codes != Path.CLOSEPOLY]
        ax.update_datalim((transform - ax.transData).transform(points))

    ax._update_patch_limits = update
    try:
        yield
    finally:
        if own is None:
            del ax._update_patch_limits
        else:
            ax._update_patch_limits = own


def color_updates(sport: str, primary: str, secondary: str | None) -> dict[str, str]:
    """sportypy ``color_updates`` for a team (sdvplotR's ``surface_color_updates()``): basketball paints the lane and
    apron with a readable ink on top, football the end zones, hockey the center line, faceoff circle and spot and the
    boards (the secondary color when the primary does not read on ice); baseball, softball, soccer, lacrosse, tennis,
    volleyball and curling nothing."""
    if sport == "basketball":
        ink = on_color(primary)
        return {
            "painted_area": primary,
            "court_apron": primary,
            "restricted_arc": ink,
            "free_throw_circle_dash": ink,
            "lane_lower_defensive_box": ink,
            "baseline_lower_defensive_box": ink,
        }
    if sport == "football":
        return {"offensive_endzone": primary, "defensive_endzone": primary}
    if sport == "hockey":
        ice = SURFACE_BASE["hockey"]
        readable = secondary is not None and contrast(primary, ice) < 3 and contrast(secondary, ice) >= 3
        accent = secondary if readable and secondary is not None else primary
        return {
            "center_line": accent,
            "center_faceoff_circle": accent,
            "center_faceoff_spot": accent,
            "boards": primary,
        }
    return {}


def _drawing(league: str, **sportypy_kwargs: Any) -> Any:
    """The sportypy surface object for an SDV surface key, before it is drawn."""
    sport, cls_name = SURFACES[league]
    _check_sportypy("sdvplot.surface()")
    try:
        surface_class = getattr(importlib.import_module(f"sportypy.surfaces.{sport}"), cls_name)
    except (ModuleNotFoundError, AttributeError) as e:
        # a transitive import sportypy needs is that library's error, not sportypy's
        if isinstance(e, ModuleNotFoundError) and (e.name or "").split(".")[0] != "sportypy":
            raise
        # no sportypy, or one before 1.2: no lacrosse, softball or volleyball module, and no PWHLRink
        raise OptionalDependencyError(f"sdvplot.surface() {SPORTYPY_HINT}", name="sportypy") from e
    return surface_class(**sportypy_kwargs)


def _logo_box(drawing: Any, sport: str, rotation: float) -> tuple[float, float, float | None]:
    """The center logo's point and, on a diamond, its square size in surface units (sdvplotR's surface_logo_layer).

    A diamond's origin is home plate, so its logo goes in shallow center field: x = 0, midway between second base
    (``baseline_distance * sqrt(2)``) and the center-field fence, ``FIELD_LOGO_FRACTION * center_field_distance``
    across, from the field's parameters (field_updates applied and units converted, as sportypy draws them). Other
    surfaces center it and leave the size to ``center_logo``. As sportypy draws the surface, rotate it about the
    origin; sportypy's ``x_trans`` / ``y_trans`` move only the data it overlays, never the surface, so not the logo.
    """
    offset, size = 0.0, None
    if sport in DIAMONDS:
        params = drawing.field_params
        offset = (params["baseline_distance"] * math.sqrt(2) + params["center_field_distance"]) / 2
        size = FIELD_LOGO_FRACTION * params["center_field_distance"]
    x, y = 0.0, offset
    cos, sin = math.cos(math.radians(rotation)), math.sin(math.radians(rotation))
    return x * cos - y * sin, x * sin + y * cos, size


def surface(
    league: str,
    team: Any = None,
    *,
    season: Any = None,
    ax: Any = None,
    center_logo: bool | float = False,
    **sportypy_kwargs: Any,
) -> Any:
    """Draw the league's playing surface with sportypy, in a team's colors.

    Args:
        league: The SDV surface key: a team league ("nfl", "nba", "nhl", "pwhl", "cfb", "mlb", "ncaa_softball",
            "cfl", the lacrosse "pll", "nll", "ncaa_mlacrosse", the national teams' "fiba" and "iihf", "soccer" (a
            105 x 68 m pitch, the frame pitch_coords() returns), ...) or a surface without team identities ("fifa",
            "epl", "little_league", "world_lacrosse", the tennis "atp", "wta", "ncaa_tennis", the volleyball "fivb",
            "ncaa_volleyball", the curling "wcf", "curling_canada", ...). Every sportyR surface has a key; an unknown
            one lists them.
        team: A team to color the surface by (end zones, lane and apron, center line and boards; baseball, softball,
            soccer and lacrosse stay in their regulation colors, so the team shows through ``center_logo``); None for
            the plain surface. Only for a key that is an SDV team league.
        season: The season, for teams whose colors changed.
        ax: The matplotlib Axes to draw on; None makes a new figure.
        center_logo: True to draw the team's logo at center ice / court / field (0.25 of the Axes height), or a
            height fraction. A baseball or softball field's origin is home plate, so there the logo goes in shallow
            center field, as in sdvplotR: at x = 0, midway between second base (``baseline_distance * sqrt(2)``)
            and the center-field fence, 0.15 x ``center_field_distance`` across (True; a fraction still sets the
            height), from the league's field parameters and ``field_updates``. On grass (football, soccer, baseball,
            softball, lacrosse) the logo is the team's dark-background variant, as in sdvplotR.
        **sportypy_kwargs: Passed to sportypy: ``display_range``, ``xlim``, ``ylim`` and ``rotation`` go to
            ``draw()``; the rest (``field_updates``, ``color_updates``, ``units``, ...) to the surface class.
            sportypy's ``x_trans`` / ``y_trans`` only shift the data plotted through sportypy's own surface methods
            onto the drawn surface; they do not move the surface or its center logo (unlike sportyR and sdvplotR,
            where they move the surface), so data drawn on the returned Axes must be in the surface's own frame.

    Returns:
        matplotlib.axes.Axes: The Axes sportypy drew on.

    Raises:
        InputError: (a ValueError) If sportypy has no surface for ``league``, or ``team`` is given for a key without
            team identities; and, when ``team`` is given, if
            ``season`` is not a year or is outside the seasons sdvplot knows for the league, or ``center_logo`` is a
            height outside (0, 1]. Without ``team``, ``season`` and ``center_logo`` are not used.
        OptionalDependencyError: If the surfaces extra (sportypy 1.2.6 or newer) is not installed, or ``team`` and
            ``center_logo`` are set and the team's logo is an SVG without the ``svg`` extra.
        OfflineError: If ``team`` and ``center_logo`` are set and the logo manifest or the team's logo is neither
            cached nor downloadable (a DownloadError, also an OSError, when the CDN answers with an error status; an
            IntegrityError when it sends a file that does not match the manifest's sha256, or one PIL cannot decode).
        UnsafeDownloadError: (an OSError) If ``team`` and ``center_logo`` are set and a download is refused: larger
            than the byte cap, past the deadline, or redirected away from https.
        UnsafeCachePathError: (a ValueError) If ``team`` and ``center_logo`` are set and the manifest's sha256 or
            extension for the logo would put the file outside the cache directory.

    Example:
        ::

            import sdvplot

            ax = sdvplot.surface("nfl", "KC", center_logo=True)

    See Also:
        sdvplotR sdv_surface(): https://sdvplotR.sportsdataverse.org/ ;
        sportypy: https://sportypy.sportsdataverse.org/
    """
    if league not in SURFACES:
        raise InputError(f"no sportypy surface for league {league!r}; supported: {sorted(SURFACES)}")
    sport = SURFACES[league][0]
    draw_kwargs = {k: sportypy_kwargs.pop(k) for k in _DRAW_KWARGS if k in sportypy_kwargs}
    if team is not None and league in NO_TEAMS:
        raise InputError(f"no team identities for {league!r}: draw the plain surface with team=None")
    if league == "soccer":  # the regulation pitch pitch_coords() converts to; the caller's pitch_updates win
        # pitch_updates=None means absent, as sdvplotR's pitch_updates = NULL does
        updates = sportypy_kwargs.get("pitch_updates")
        sportypy_kwargs["pitch_updates"] = {**SOCCER_PITCH, **({} if updates is None else updates)}
    if sport == "football" and not _has_font(_NUMBER_FONT):
        # sportypy numbers football fields in Clarendon-Regular, which it does not ship: matplotlib then logs "findfont:
        # Font family 'Clarendon-Regular' not found" for every number it measures and draws its default font anyway.
        # Naming that default draws the same numbers (bar sportypy's Clarendon-only nudge of one "1") and logs nothing.
        sportypy_kwargs["field_updates"] = {"number_font": "DejaVu Sans", **sportypy_kwargs.get("field_updates", {})}
    if team is not None:
        primary, secondary = (team_colors(league, [team], which=w, season=season)[0] for w in ("primary", "secondary"))
        if primary is not None:
            sportypy_kwargs["color_updates"] = {
                **color_updates(sport, primary, secondary),
                **sportypy_kwargs.get("color_updates", {}),
            }
    drawing = _drawing(league, **sportypy_kwargs)
    if ax is None:  # as sportypy's draw() does, so the limits shortcut has an Axes to go on
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots()
        fig.patch.set_facecolor(drawing.feature_colors["plot_background"])
    with _polygon_limits(ax):
        drawn = drawing.draw(ax=ax, **draw_kwargs)
    if center_logo is not False and team is not None:  # 0 reaches add_logos, which rejects it
        from sdvplot.matplotlib import add_logos

        x, y, size = _logo_box(drawing, sport, draw_kwargs.get("rotation") or 0)
        height = 0.25 if center_logo is True else float(center_logo)
        if size is not None and center_logo is True:  # a square size surface units across, at the drawn limits
            drawn.apply_aspect()
            low, high = drawn.get_ylim()
            height = min(size / abs(high - low), 1.0)
        top = max((a.get_zorder() for a in drawn.get_children()), default=0)
        # the dark-background mark where white reads on the regulation surface (grass), as sdvplotR
        variant = "dark" if on_color(SURFACE_BASE[sport]) == "#ffffff" else "default"
        add_logos(drawn, [x], [y], [team], league=league, season=season, zorder=top + 1, height=height, variant=variant)
    return drawn
