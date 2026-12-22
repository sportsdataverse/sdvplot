"""Turn whatever team identifiers a user has into canonical (league, team_id) keys, never guessing."""

from __future__ import annotations

import functools
import numbers
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, overload

from sdvplot import _index
from sdvplot._errors import InputError, UnresolvedTeamError, warn
from sdvplot._normalize import _is_na, check_season, norm_season, norm_value
from sdvplot._types import IdSystem

if TYPE_CHECKING:
    import numpy as np
    import pandas as pd
    import polars as pl
else:
    from sdvplot._lazy import pl

# The order "auto" tries id systems in; the first system with a candidate decides
PRIORITY: tuple[str, ...] = (
    "team_id",
    "espn",
    "espn_abbr",
    "nhl",
    "nflverse",
    "mlbstats",
    "nba_api",
    "hockeytech",
    "pff",
    "cricinfo",
    "cfbd",
    "bref",
    "sportsipy",
    "fangraphs",
    "yahoo",  # Yahoo's dotted ids ("ncaaf.t.1", "nba.t.1") are no other system's
    "kenpom",  # KenPom and Torvik team names (mbb; Torvik wbb too): the providers' own spellings, before "name"
    "torvik",
    "sdvplotr",  # sdvplotR's clean_team_abbrs keys: after every id system, so it only fills gaps (R43)
    "name",
)
# Systems "auto" never tries, only an explicit id_system: their numbers are other teams' ESPN ids. NHL stats API ids
# 1-28 (R49); stats.ncaa.org org ids (513 is Notre Dame, and ESPN's id of a school outside the index); Fox, CBS,
# 247Sports (team and institution ids) and On3 (org ids) ids, from sdv-reference-data's team_aliases: Fox 25 is Ohio
# State, ESPN 25 California
EXPLICIT_ONLY: tuple[str, ...] = ("nhl_id", "ncaa", "fox", "cbs", "sports247", "on3")
# The index's internal id systems: never an id_system= and never read by resolve(). "mark" keys archive rows to teams;
# "conference" holds sdvplotR's other keys of the conference rows; "competition" lists the soccer competitions each
# club was seen in, one slug naming many clubs (suggest() skips both)
_MARKS_ONLY: tuple[str, ...] = ("mark", "conference", "competition")
Candidates = list[tuple[str, int | None, int | None]]


@functools.cache
def _lookup(league: str) -> dict[str, dict[str, Candidates]]:
    """id_system -> normalized value -> [(team_id, valid_from, valid_to)] for one league."""
    out: dict[str, dict[str, Candidates]] = {}
    for r in _index.alias_table().filter(pl.col("league") == league).iter_rows(named=True):
        key = norm_value(r["value"])
        if key is not None:
            out.setdefault(r["id_system"], {}).setdefault(key, []).append(
                (r["team_id"], r["valid_from"], r["valid_to"])
            )
    return out


_index.on_reload(_lookup.cache_clear)


@functools.cache
def _latest(league: str) -> int | None:
    """The latest season any of the league's id-system aliases names (a range's end, else its start); None if none
    is dated. A value given without a season is read in this season first: the code's current holder."""
    a = _index.alias_table().filter((pl.col("league") == league) & ~pl.col("id_system").is_in(_MARKS_ONLY))
    latest = a.select(pl.max_horizontal(pl.col("valid_from").max(), pl.col("valid_to").max())).item()
    return None if latest is None else int(latest)


_index.on_reload(_latest.cache_clear)


def _covers(lo: int | None, hi: int | None, season: int) -> bool:
    return (lo is None or season >= lo) and (hi is None or season <= hi)


def _match(
    key: str,
    season: int | None,
    systems: Sequence[str],
    table: dict[str, dict[str, Candidates]],
    latest: int | None = None,
) -> Any:
    """The team_id for one key, None if unknown, or a sorted tuple of the team_ids when the deciding system names
    several teams (ambiguous).

    With a season, a first pass only considers aliases whose range covers it, so a reused code such as "LA" goes
    to the team that used it that season. Then, or first without a season, a pass reads the ``latest`` season, so a
    code two franchises used (KCA: the 1955-67 Kansas City Athletics, the Royals since) means its current holder.
    A last pass ignores ranges, so a unique code still resolves when no range covers the season (a modern
    abbreviation used on old data)."""
    for when in [*(s for s in dict.fromkeys((season, latest)) if s is not None), None]:
        for system in systems:
            cands = table.get(system, {}).get(key)
            if not cands:
                continue
            if when is not None:
                cands = [c for c in cands if _covers(c[1], c[2], when)]
                if not cands:
                    continue
            ids = {c[0] for c in cands}
            return next(iter(ids)) if len(ids) == 1 else tuple(sorted(ids))
    return None


def _scalar(values: Any) -> tuple[bool, Any]:
    """(True, the value) for one value, 0-d numpy arrays included (np.array("KC") is "KC"); else (False, values)."""
    if getattr(values, "ndim", None) == 0 and hasattr(values, "item"):
        values = values.item()
    # numbers.Number covers numpy scalars such as np.int64
    one = values is None or isinstance(values, (str, bytes, numbers.Number)) or type(values).__name__ == "NAType"
    return one, values


def one_team(team: Any, fn: str) -> Any:
    """team as a scalar, or a TypeError naming fn: the mark functions answer for one team at a time."""
    one, value = _scalar(team)
    if not one:
        raise TypeError(f"{fn}() takes one team, got {type(team).__name__}; use resolve() for several")
    return value


def _unpack(values: Any) -> tuple[list[Any], Callable[[list[Any]], Any]]:
    """values as a list, plus a function that wraps a same-length result back into the caller's container."""
    one, values = _scalar(values)
    if one:
        return [values], lambda out: out[0]
    if isinstance(values, (list, tuple, range)):  # range: coordinates such as add_logos(ax, range(1, 8), ...)
        return list(values), list
    if hasattr(values, "tolist") and not hasattr(values, "to_list"):  # numpy arrays
        kind = getattr(values.dtype, "kind", "")
        if kind in ("m", "M"):
            import numpy as np  # importable: values is a numpy array

            if np.datetime_data(values.dtype)[0] in ("ns", "ps", "fs", "as"):
                # tolist() turns sub-microsecond datetime64/timedelta64 (pandas' default) into integers
                values = values.astype(f"{kind}8[us]")
        return list(values.tolist()), list
    return _unpack_series(values)


def _unpack_series(values: Any) -> tuple[list[Any], Callable[[list[Any]], Any]]:
    """A pandas/polars (or any narwhals-supported) Series in; a same-library String Series of results out."""
    import narwhals as nw

    try:
        s = nw.from_native(values, series_only=True)
    except TypeError as e:
        # shared by every caller (teams, coordinates, seasons), so the message names no one function
        raise TypeError(
            f"expected a scalar, list, tuple, range, numpy array or a pandas/polars Series, got {type(values).__name__}"
        ) from e
    backend = nw.get_native_namespace(s)
    # Capture the original index for pandas-like Series
    original_input = values
    idx = nw.maybe_get_index(s)

    def wrap_result(out: list[Any]) -> Any:
        result = nw.new_series(s.name, out, nw.String(), backend=backend).to_native()
        # Restore the index for pandas-like objects
        if idx is not None and hasattr(result, "index"):
            result.index = original_input.index
        return result

    return s.to_list(), wrap_result


def _seasons(season: Any, n: int, league: str | None = None) -> list[int | None]:
    one, season = _scalar(season)
    if one or _is_na(season):
        return [norm_season(season, league)] * n  # the league's own bounds: one error naming them
    try:
        items, _ = _unpack(season)
    except TypeError:  # _unpack's message names values; this is the season argument
        raise InputError(f"season must be a year, or one per team, got {type(season).__name__}") from None
    if len(items) != n:
        raise InputError(f"season has {len(items)} values but there are {n} teams")
    return [norm_season(s, league) for s in items]


def _report(unresolved: dict[str, str], league: str, strict: bool) -> None:
    shown = ", ".join(f"{v!r} ({why})" for v, why in unresolved.items())
    msg = f"{len(unresolved)} value(s) did not resolve to a {league} team: {shown}"
    if any(why.startswith("ambiguous") for why in unresolved.values()):
        # the candidates are listed: what picks one is a season (a reused code) or the id system the values come from
        msg += "; pass season= for a code reused across eras, or id_system= for the id system of the values"
    ncaa = _lookup(league).get("ncaa", {})
    if any(why == "unknown" and norm_value(v) in ncaa for v, why in unresolved.items()):  # read under "auto" to 0.3.0
        msg += '; if they are NCAA ids, pass id_system="ncaa"'
    if strict:
        raise UnresolvedTeamError(msg)
    warn(msg + ". Use sdvplot.suggest() for candidates, or strict=True to raise.")


def _ambiguous(team_ids: tuple[str, ...], league: str) -> str:
    """'ambiguous: 2390 Miami Hurricanes or 193 Miami (OH) RedHawks': the teams one value could mean."""
    names = dict(_index.teams(league).select("team_id", "name").iter_rows())
    return "ambiguous: " + " or ".join(f"{tid} {names.get(tid, '')}".strip() for tid in team_ids)


# The result comes back in the container the values came in (_unpack). The last overload takes what the others do not
# name: numpy scalars, pandas NA, other narwhals backends. pandas ships no types, so without pandas-stubs (as here)
# pd.Series is Any and the last overload is never reached: hence its ignore.
@overload
def resolve(
    values: str | bytes | int | float | None,
    league: str,
    *,
    season: Any = None,
    id_system: IdSystem = "auto",
    strict: bool = False,
) -> str | None: ...
@overload
def resolve(
    values: pl.Series, league: str, *, season: Any = None, id_system: IdSystem = "auto", strict: bool = False
) -> pl.Series: ...
@overload
def resolve(
    values: list[Any] | tuple[Any, ...] | np.ndarray[Any, Any],
    league: str,
    *,
    season: Any = None,
    id_system: IdSystem = "auto",
    strict: bool = False,
) -> list[str | None]: ...
@overload
def resolve(
    values: pd.Series, league: str, *, season: Any = None, id_system: IdSystem = "auto", strict: bool = False
) -> pd.Series: ...
@overload
def resolve(  # type: ignore[overload-cannot-match]
    values: Any, league: str, *, season: Any = None, id_system: IdSystem = "auto", strict: bool = False
) -> Any: ...
def resolve(values: Any, league: str, *, season: Any = None, id_system: IdSystem = "auto", strict: bool = False) -> Any:
    """Canonical team_id(s) for team values in one league.

    Accepts ids and names from any supported source (ESPN, nflverse, MLB Stats, nba_api, HockeyTech, CFBD, sdvplotR) and
    returns the bundled index's canonical team_id, in the same container the values came in. Values that do not resolve
    come back as None with one SdvplotWarning, or raise with ``strict=True``.

    Args:
        values: A scalar, list/tuple, numpy array, or pandas/polars Series of team identifiers in any supported id
            system. NHL stats API, NCAA, Fox, CBS, 247Sports and On3 ids overlap ESPN's, so "auto" never reads a
            number as one: pass ``id_system="nhl_id"`` (or "ncaa", "fox", "cbs", "sports247", "on3") for them (NHL
            tri-codes such as "NJD" and Yahoo ids such as "nba.t.1" resolve under "auto").
        league: The SDV league key, e.g. "nfl", "cfb", "ohl". Required: the same abbreviation means different teams in
            different leagues.
        season: One season for all values, or one per value. Picks the right team for a reused code; without one,
            a reused code means its current holder (KCA: the Royals, not the 1955-67 Kansas City Athletics).
        id_system: "auto" (try the priority order) or one system name.
        strict: Raise UnresolvedTeamError instead of warning when a value does not resolve.

    Returns:
        str | list | Series | None: The same shape as ``values``: a team_id string (or None), a list, or a Series of the
        caller's library.

    Raises:
        TypeError: If ``values`` is not a scalar, list, tuple, numpy array, or pandas/polars Series.
        InputError: (a ValueError) If ``league`` or ``id_system`` is unknown, or ``season`` is neither a year nor a
            list of them (a ``pd.Timestamp``, ``"2020-21"``), is outside the seasons sdvplot knows for the league
            (from its first dated season in the bundled index, 1920 for the NFL, to next year), or is a list whose
            length does not match the teams.
        UnresolvedTeamError: If ``strict=True`` and a value does not resolve.

    Example:
        ::

            import sdvplot

            sdvplot.resolve("LV", "nfl")                  # '13'
            sdvplot.resolve(["KC", "SF"], "nfl")          # ['12', '25']

    See Also:
        sdvplotR: https://sdvplotR.sportsdataverse.org/ ;
        sdv-py: https://py.sportsdataverse.org/
    """
    return _resolve(values, league, season, id_system, strict)


def resolve_marks(
    values: Any, league: str, *, season: Any = None, id_system: IdSystem = "auto", strict: bool = False
) -> Any:
    """``resolve`` for the mark functions: a value no team answers to may be a conference or league row's key ("SEC",
    "Big 12", "AFC"), which has marks but is never a team, so ``resolve`` itself leaves it unresolved."""
    return _resolve(values, league, season, id_system, strict, marks=True)


def _resolve(values: Any, league: str, season: Any, id_system: str, strict: bool, marks: bool = False) -> Any:
    _index.check_league(league)
    _systems(id_system)
    items, wrap = _unpack(values)
    out, unresolved = _resolve_ids(items, league, _seasons(season, len(items), league), id_system, marks=marks)
    if unresolved:
        _report(unresolved, league, strict)
    return wrap(out)


@functools.cache
def _non_team(league: str) -> dict[str, str]:
    """normalized key -> team_id of the league's conference and league rows (_index.NON_TEAM), by the row's own key and
    by its "conference" aliases (sdvplotR's other keys: "Southeastern Conference", "B1G"), read after every team alias
    and only for marks: a team's code that is also a conference's (cfb's "MAC", Macalester) stays the team's."""
    rows = _index.teams(league, include_conferences=True).filter(pl.col("program").is_in(_index.NON_TEAM))
    out = {k: tid for tid in rows["team_id"].to_list() if (k := norm_value(tid)) is not None}
    for k, cands in _lookup(league).get("conference", {}).items():
        out.setdefault(k, cands[0][0])  # the build keeps a key naming one row only
    return out


_index.on_reload(_non_team.cache_clear)


def _systems(id_system: str) -> tuple[str, ...]:
    if id_system != "auto" and id_system not in PRIORITY + EXPLICIT_ONLY:
        raise InputError(f"unknown id_system {id_system!r}; use 'auto' or one of {list(PRIORITY + EXPLICIT_ONLY)}")
    return PRIORITY if id_system == "auto" else (id_system,)


def _resolve_ids(
    items: list[Any], league: str, seasons: list[int | None], id_system: str, marks: bool = False
) -> tuple[list[str | None], dict[str, str]]:
    """resolve() without the report: the ids (None where a value does not resolve), and each unresolved value with
    why ("unknown", or "ambiguous: " and the teams it could mean). The caller decides whether to warn. With ``marks``
    (the mark functions), a value no team alias names is read as a conference or league row's key (``_non_team``)."""
    _index.check_league(league)
    systems = _systems(id_system)
    for year in {s for s in seasons if s is not None}:  # every season path resolves here: the league's own range
        check_season(year, league)
    table, latest = _lookup(league), _latest(league)
    non_team = _non_team(league) if marks else {}
    out: list[str | None] = []
    unresolved: dict[str, str] = {}
    memo: dict[tuple[str, int | None], Any] = {}
    for value, s in zip(items, seasons, strict=True):
        key = norm_value(value)
        if key is None:
            out.append(None)
            continue
        if (key, s) not in memo:
            memo[(key, s)] = _match(key, s, systems, table, latest)
            if memo[(key, s)] is None:
                memo[(key, s)] = non_team.get(key)
        hit = memo[(key, s)]
        if hit is None or isinstance(hit, tuple):
            unresolved[str(value)] = "unknown" if hit is None else _ambiguous(hit, league)
            out.append(None)
        else:
            out.append(hit)
    return out, unresolved


def suggest(value: Any, league: str, *, n: int = 5) -> list[tuple[str, str]]:
    """Up to n (team_id, name) candidates for a value that did not resolve, best first.

    It never picks one for you: similar names can be different teams ("Bethany (KS)" and "Bethany (WV)").

    Args:
        value: The team value that failed to resolve.
        league: The SDV league key, e.g. "nfl".
        n: The most candidates to return.

    Returns:
        list[tuple[str, str]]: ``(team_id, name)`` pairs, best match first; empty when nothing is close.

    Raises:
        InputError: (a ValueError) If ``league`` is unknown, or ``n`` is not an int of at least 1.

    Example:
        ::

            import sdvplot

            sdvplot.suggest("Kansas Cty Chiefs", "nfl", n=2)   # [('12', 'Kansas City Chiefs')]

    See Also:
        sdvplotR: https://sdvplotR.sportsdataverse.org/ ;
        sdv-py: https://py.sportsdataverse.org/
    """
    import difflib

    _index.check_league(league)
    if isinstance(n, bool) or not isinstance(n, numbers.Integral) or n < 1:
        raise InputError(f"n is the most candidates to return, an int of at least 1, got {n!r}")
    key = norm_value(value)
    if key is None:
        return []
    merged: dict[str, list[str]] = {}
    for name, system in _lookup(league).items():
        if name in ("conference", "competition"):  # a conference row's key, a competition slug: never a team's
            continue
        for k, cands in system.items():
            merged.setdefault(k, []).extend(c[0] for c in cands)
    names = dict(_index.teams(league).select("team_id", "name").iter_rows())
    out: list[tuple[str, str]] = []
    for k in difflib.get_close_matches(key, list(merged), n=n * 3, cutoff=0.6):
        for tid in merged[k]:
            if tid not in {t for t, _ in out}:
                out.append((tid, names.get(tid, tid)))
    return out[:n]


_CLEAN_COLUMNS = ("location", "short_name", "name", "abbr", "team_id")


def _id_str(value: Any) -> str | None:
    """A value as text the way sdvplotR's id_chr() writes it: an integral number without a decimal point (14.0 is
    "14"), anything else as given (untrimmed), a missing value None."""
    if _is_na(value) or (isinstance(value, float) and value != value):
        return None
    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return str(int(value))  # never through a float: 9007199254740993 keeps its digits
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        f = float(value)
        return str(int(f)) if f.is_integer() else str(value)
    return str(value)


def clean_names(
    values: Any,
    league: str,
    *,
    column: str = "location",
    keep_non_matches: bool = True,
    season: Any = None,
    id_system: IdSystem = "auto",
    strict: bool = False,
) -> Any:
    """One display name per team value, for joins and labels (cfbplotR's ``clean_school_names()``).

    Every alias and id system ``resolve`` reads cleans to the same name, and a value it cannot resolve without guessing
    (an unknown name, or one that names two teams) is not cleaned. sdvplotR's ``sdv_clean_names()``; with
    ``column="abbr"`` it is cfbplotR's ``clean_team_abbrs()`` and nflplotR's abbreviation cleaner.

    Args:
        values: A scalar, list/tuple, numpy array, or pandas/polars Series of team identifiers.
        league: The SDV league key, e.g. "cfb".
        column: The ``teams`` column to return: "location" (the default; the school in college sports, the city in
            the pros, and closest to cfbplotR's names), "short_name", "name", "abbr" or "team_id".
        keep_non_matches: True (the default) keeps a value that does not resolve as it is, quietly (an integral number
            as its digits, 14.0 as "14"). False makes it None, with one SdvplotWarning per call.
        season: One season, or one per value, for values reused across eras.
        id_system: The id system of ``values``, as in ``resolve``.
        strict: Raise UnresolvedTeamError when a value does not resolve, whatever ``keep_non_matches`` says.

    Returns:
        str | list | Series | None: The same shape as ``values``: the name for each value (None where a resolved team
        has no value in ``column``), as text.

    Raises:
        TypeError: If ``values`` is not a scalar, list, tuple, numpy array, or pandas/polars Series.
        InputError: (a ValueError) If ``column`` is not one of the five above, ``league`` or ``id_system`` is unknown,
            or ``season`` is not a year, is outside the seasons sdvplot knows for the league, or is a list whose
            length does not match the values.
        UnresolvedTeamError: (a ValueError) If ``strict=True`` and a value does not resolve.

    Example:
        ::

            import sdvplot

            x = ["utah", "San Jose State", "Hawaii", "UTSA", "SLC", "USC"]
            sdvplot.clean_names(x, "cfb")                          # unresolved values kept as given
            sdvplot.clean_names(x, "cfb", keep_non_matches=False)  # or None, with one warning
            sdvplot.clean_names(["Kansas City Chiefs", "OAK"], "nfl", column="abbr")   # ['KC', 'LV']

    See Also:
        sdvplotR sdv_clean_names(): https://sdvplotR.sportsdataverse.org/reference/sdv_clean_names.html ;
        sdvplot.aliases: every name the index knows
    """
    if column not in _CLEAN_COLUMNS:
        raise InputError(f"column must be one of {list(_CLEAN_COLUMNS)}, got {column!r}")
    _index.check_league(league)
    _systems(id_system)
    items, wrap = _unpack(values)
    ids, unresolved = _resolve_ids(items, league, _seasons(season, len(items), league), id_system)
    if unresolved and (strict or not keep_non_matches):
        _report(unresolved, league, strict)
    t = _index.teams(league)
    names = dict(zip(t["team_id"].to_list(), t[column].to_list(), strict=True))
    return wrap(
        [
            names.get(i) if i is not None else (_id_str(v) if keep_non_matches else None)
            for v, i in zip(items, ids, strict=True)
        ]
    )


def team_factor(
    teams: Any, league: str, *, season: Any = None, id_system: IdSystem = "auto", strict: bool = False
) -> Any:
    """The team values as an ordered categorical, its categories ordered by each team's abbreviation.

    For a discrete axis or legend in team order (sdvplotR's ``sdv_team_factor()``, cfbplotR's ``cfb_team_factor()``):
    plotnine, seaborn and Altair keep a categorical's order. The categories are the values as given (the first of each),
    so labels stay the caller's; a value that does not resolve is null (with the resolver's warning), so a scale drops
    it.

    Args:
        teams: A scalar, list/tuple, numpy array, or pandas/polars Series of team identifiers.
        league: The SDV league key, e.g. "nfl".
        season: One season, or one per team, for values reused across eras.
        id_system: The id system of ``teams``, as in ``resolve``.
        strict: Raise UnresolvedTeamError instead of warning when a team does not resolve.

    Returns:
        Series: A pandas Series of an ordered ``category`` dtype for a pandas Series (its index kept), else a polars
        Series of dtype ``pl.Enum``, of the values as text (an integral number as its digits). The categories are the
        resolved values, by abbreviation (a team with none by its team_id), then value.

    Raises:
        TypeError: If ``teams`` is not a scalar, list, tuple, numpy array, or pandas/polars Series.
        InputError: (a ValueError) If ``league`` or ``id_system`` is unknown, or ``season`` is not a year, is outside
            the seasons sdvplot knows for the league, or is a list whose length does not match the teams.
        UnresolvedTeamError: (a ValueError) If ``strict=True`` and a team does not resolve.

    Example:
        ::

            import sdvplot

            f = sdvplot.team_factor(["KC", "BUF", "Kansas City Chiefs"], "nfl")
            f.dtype.categories.to_list()   # ['BUF', 'KC', 'Kansas City Chiefs']

    See Also:
        sdvplotR sdv_team_factor(): https://sdvplotR.sportsdataverse.org/reference/sdv_team_factor.html ;
        sdvplot.resolve: the team ids behind the order
    """
    import narwhals as nw
    from narwhals.dependencies import is_pandas_like_series

    items, _ = _unpack(teams)
    values = [_id_str(v) for v in items]
    ids = _resolve(values, league, season, id_system, strict)
    abbr = dict(_index.teams(league).select("team_id", "abbr").iter_rows())
    seen: set[str | None] = set()
    keyed: list[tuple[str, str]] = []
    for v, i in zip(values, ids, strict=True):
        if i is not None and v is not None and v not in seen:  # R: !is.na(ids) & !duplicated(teams)
            keyed.append((abbr.get(i) or i, v))
        seen.add(v)
    levels = [v for _, v in sorted(keyed)]  # codepoint order: R's order(method = "radix")
    known = set(levels)  # a value whose first occurrence did not resolve is no level: null, as R's factor()
    out = [v if i is not None and v in known else None for v, i in zip(values, ids, strict=True)]
    if not is_pandas_like_series(teams):
        return pl.Series(getattr(teams, "name", None) or "team", out, dtype=pl.Enum(levels))
    s = nw.from_native(teams, series_only=True)
    result = nw.new_series(s.name, out, nw.Enum(levels), backend=nw.get_native_namespace(s)).to_native()
    result.index = teams.index
    return result
