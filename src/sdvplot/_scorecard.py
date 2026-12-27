"""A traditional baseball scorecard as one SVG page: the visitors' card over the home team's.

The grid of innings by batting slots with a diamond in each cell is the paper scorecard; carrying it as one SVG page
follows Benjamin Crom's ``baseball`` (MIT, https://github.com/benjamincrom/baseball). The drawing and its code are ours.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from html import escape
from itertools import pairwise
from pathlib import Path
from typing import Any

from sdvplot._contrast import contrast, hex6
from sdvplot._errors import InputError, OptionalDependencyError
from sdvplot._index import alias_table, team_table
from sdvplot._lazy import pl
from sdvplot._scorecard_feed import HITS, Cell, Half, batting, pitching, read

COLUMN, ROW, NAMES, STAT, LINE, MARGIN = 88, 74, 214, 30, 15, 28  # px
INNINGS = 9  # a card always has nine innings of columns, played or not
INK, SOFT, RULE, PAPER = "#1b1f24", "#5c6670", "#c9ced4", "#ffffff"
DEFAULT_COLORS = {"away": "#1f5fa8", "home": "#b3372f"}  # for a team outside the index
READABLE = 3.0  # WCAG's contrast floor for graphics and large text, on the card's white
FONT = "Inter, Helvetica, Arial, 'DejaVu Sans', sans-serif"
MAX_PNG = 16384  # px, the longest side
STATS = (("AB", "atBats"), ("R", "runs"), ("H", "hits"), ("RBI", "rbi"), ("BB", "baseOnBalls"), ("SO", "strikeOuts"))
PITCHER_STATS = (
    ("IP", "outs"), ("BF", "battersFaced"), ("H", "hits"), ("R", "runs"), ("ER", "earnedRuns"), ("BB", "baseOnBalls"),
    ("SO", "strikeOuts"), ("HR", "homeRuns"),
)  # fmt: skip
KEY = (
    "Fielders by number: 1 pitcher, 2 catcher, 3 to 6 infield, 7 to 9 outfield. 6-3: shortstop to first. F fly, L line "
    "drive, P popup, U unassisted, number alone: kind of hit not recorded, backward K: called out looking.",
    "Colored path: bases reached; shaded diamond: a run. Dots: runs batted in. Circled number: which out. Small "
    "number: pitches. Thick line: new pitcher. Dashed edge: new batter in that spot. PR: pinch runner.",
    "Data: MLB Stats API play-by-play. Layout after Benjamin Crom's baseball scorecards (MIT).",
)


@dataclass(frozen=True)
class Scorecard:
    """What ``scorecard`` returns: the card as SVG text. A notebook shows it as the last line of a cell."""

    svg: str
    title: str

    def _repr_svg_(self) -> str:
        return self.svg

    def save(self, path: str | Path, *, scale: float = 2.0) -> Path:
        """Write the card to ``path``, as SVG or PNG by its extension; ``scale`` is the PNG's pixels per SVG pixel."""
        path = Path(path)
        kind = path.suffix.lower()
        if kind not in (".svg", ".png"):
            raise InputError(f"a scorecard is saved as .svg or .png, got {path.name!r}")
        data = self.svg.encode("utf-8") if kind == ".svg" else _png(self.svg, scale)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


def _png(svg: str, scale: float) -> bytes:
    width, height = (float(v) for v in svg.split('viewBox="0 0 ', 1)[1].split('"', 1)[0].split())
    if not isinstance(scale, (int, float)) or not 0 < scale * max(width, height) <= MAX_PNG:
        most = MAX_PNG / max(width, height)
        raise InputError(f"scale must be above 0 and at most {most:.1f} for this card, got {scale!r}")
    try:
        import resvg_py
    except ImportError as e:
        raise OptionalDependencyError("a PNG scorecard needs the svg extra: pip install sdvplot[svg]") from e
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=max(1, round(width * scale))))


def _text(
    x: float, y: float, s: object, size: int = 12, fill: str = INK, anchor: str = "start", weight: int = 400
) -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">'
        f"{escape(str(s))}</text>"
    )


def _line(x1: float, y1: float, x2: float, y2: float, stroke: str = RULE, width: float = 1, dash: str = "") -> str:
    dashes = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{stroke}" stroke-width="{width:g}"{dashes}/>'


def _width(s: str, size: int) -> float:
    """About how wide a line of text is drawn: 0.6 em a character is a little over Inter's and Helvetica's mean."""
    return 0.6 * size * len(s)


def _fit(name: str, room: float) -> str:
    """A player's name, or his initial and surname where the whole name would run into his positions."""
    first, _, rest = name.partition(" ")
    return f"{first[0]}. {rest}" if rest and _width(name, 12) > room else name


def _wrap(text: str, room: float, size: int) -> list[str]:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and _width(longer, size) > room:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


def _diamond(c: Cell, x: float, y: float, h: float, color: str) -> list[str]:
    """The trip of a batter who reached base: his path, how he took each base, and where he was put out."""
    out: list[str] = []
    cx, cy, r, reached = x + 54, y + 36, 20, c.base
    corner = [(cx, cy + r), (cx + r, cy), (cx, cy - r), (cx - r, cy), (cx, cy + r)]
    scored = reached == 4
    points = " ".join(f"{a:g},{b:g}" for a, b in corner[:4])
    fill = f'fill="{color}" fill-opacity="0.22"' if scored else f'fill="{PAPER}"'
    out.append(f'<polygon points="{points}" {fill} stroke="{RULE}"/>')
    start = 0
    if c.code == "auto":  # placed on second to start an extra inning: his path begins there
        start = 2
        out.append(f'<circle cx="{corner[2][0]:g}" cy="{corner[2][1]:g}" r="3.5" fill="{color}"/>')
    path = " ".join(f"{a:g},{b:g}" for a, b in corner[start : reached + 1])
    out.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>')
    first = (
        (cx + 13, cy + 21, "start") if c.out is None or len(c.runners) > 1 else (cx, cy + 3, "middle")
    )  # clear of the out's circle
    spot = {1: first, 2: (cx + 14, cy - 11, "start"), 3: (cx - 12, cy - 11, "end"), 4: (cx - 13, cy + 21, "end")}
    for s in c.steps:
        if s.why and s.why != "auto":
            a, b, anchor = spot[s.base]
            out.append(_text(a, b, s.why, 9, SOFT, anchor, 600))
    if c.out_at and c.out is not None:
        at = max(
            c.out_at, reached
        )  # put out at the base he held: the bar is on it, else halfway to the one he was out at
        (ax, ay), (bx, by) = corner[at - 1], corner[at]
        mx, my = (bx, by) if at == reached else ((ax + bx) / 2, (ay + by) / 2)
        for (px, py), (qx, qy) in pairwise([*corner[reached:at], (mx, my)]):
            out.append(_line(px, py, qx, qy, color, 3))
        dx, dy = (by - ay) / 4, (ax - bx) / 4
        out.append(_line(mx - dx, my - dy, mx + dx, my + dy, INK, 2))
        size = 10 if _width(c.out_code, 10) <= COLUMN - 28 else 8  # a long rundown stays clear of the circle
        out.append(_text(x + 5, y + h - 7, c.out_code, size, INK, weight=600))
    size = 12 if _width(c.code, 12) <= COLUMN - 24 else 10  # clear of the pitch count
    out.append(_text(x + 5, y + 15, c.code, size, INK, weight=700))
    if len(c.runners) > 1:
        out.append(_text(cx, cy + 3, "PR", 9, SOFT, "middle", 600))
    return out


def _cell(c: Cell, x: float, y: float, h: float, color: str) -> str:
    out: list[str] = []
    if c.base:
        out += _diamond(c, x, y, h, color)
    elif c.code:
        size = 21 if len(c.code) <= 3 else 17 if len(c.code) <= 5 else 13 if len(c.code) <= 10 else 10
        if c.called:  # the scorer's backward K: called out looking
            k = _text(0, y + 44, c.code, size, INK, "middle", 700)
            out.append(f'<g transform="translate({x + 44:g} 0) scale(-1 1)">{k}</g>')
        else:
            out.append(_text(x + 44, y + 44, c.code, size, INK, "middle", 700))
    if c.out is not None:
        ox, oy = x + COLUMN - 12, y + h - 12
        out.append(f'<circle cx="{ox:g}" cy="{oy:g}" r="8" fill="none" stroke="{SOFT}"/>')
        out.append(_text(ox, oy + 4, c.out, 11, SOFT, "middle", 600))
    if c.pa:
        out.append(_text(x + COLUMN - 5, y + 12, c.pitches, 9, SOFT, "end"))
        dots = y + h - (20 if c.out_at else 8)
        out += [f'<circle cx="{x + 9 + 8 * i:g}" cy="{dots:g}" r="2.8" fill="{color}"/>' for i in range(c.rbi)]
    return "".join(out)


def _columns(half: Half) -> list[tuple[int, int]]:
    """The (inning, trip) columns: one an inning, and one more for each time the order came round again in it."""
    return sorted({(c.inning, c.column) for c in half.cells} | {(i, 0) for i in range(1, INNINGS + 1)})


def _card(half: Half, names: dict[int, str], y0: float, wide: int, color: str, unfinished: int) -> tuple[str, float]:
    """One team's card from ``y0`` down, and where it ends; ``unfinished`` is the inning it still bats in, or 0."""
    out: list[str] = []
    lines, faced = batting(half), pitching(half)
    pitchers = list(dict.fromkeys(who for c in half.cells for who in (c.pitcher, c.mound)))
    grid = MARGIN + NAMES
    stats = grid + COLUMN * wide
    right = stats + STAT * len(STATS)
    columns = {key: grid + COLUMN * i for i, key in enumerate(_columns(half))}
    out.append(_text(MARGIN, y0 + 16, half.team, 18, color, weight=700))
    y = y0 + 26
    for (inning, again), x in columns.items():
        out.append(_text(x + COLUMN / 2, y + 13, f"{inning} again" if again else inning, 12, SOFT, "middle", 600))
    for i, (label, _) in enumerate(STATS, 1):
        out.append(_text(stats + STAT * i - 4, y + 13, label, 11, SOFT, "end", 600))
    y += 20
    top, rows = y, {}
    for slot, players in half.lineup.items():
        h = max(ROW, 14 + LINE * len(players))
        rows[slot] = (y, h)
        out.append(_line(MARGIN, y, right, y))
        for i, p in enumerate(players):
            ty, sub = y + 18 + LINE * i, p["order"] % 100 > 0
            indent = 12 if sub else 0
            name = _fit(p["name"], NAMES - 16 - indent - _width(p["positions"], 10))
            out.append(_text(MARGIN + indent, ty, name, 12, INK, weight=400 if sub else 600))
            out.append(_text(grid - 8, ty, p["positions"], 10, SOFT, "end"))
            for j, (_, stat) in enumerate(STATS, 1):
                out.append(_text(stats + STAT * j - 4, ty, lines[p["id"]][stat], 12, INK, "end"))
        y += h
    out.append(_line(MARGIN, y, right, y))
    out += [_line(grid + COLUMN * i, top, grid + COLUMN * i, y) for i in range(wide + 1)]

    batted: set[int] = set()
    mound = None
    for c in half.cells:
        x, (cy, h) = columns[c.inning, c.column], rows[c.slot]
        out.append(_cell(c, x, cy, h, color))
        if mound not in (None, c.mound):
            out.append(_line(x, cy + 1.5, x + COLUMN, cy + 1.5, INK, 3))
            low = cy + h / 2 + 4 if c.base else cy + 14
            out.append(_text(x + 5, low, f"P{pitchers.index(c.mound) + 1}", 9, INK, weight=700))
        mound = c.mound
        batter = c.runners[0]
        if batter != half.lineup[c.slot][0]["id"] and batter not in batted:
            out.append(_line(x + 1.5, cy, x + 1.5, cy + h, INK, 3, "4 3"))
        batted.add(batter)

    played = {c.inning for c in half.cells}
    totals = {
        "Runs": lambda i: sum(c.base == 4 for c in half.inning(i)),
        "Hits": lambda i: sum(c.event in HITS for c in half.inning(i)),
        "Left on base": lambda i: "" if i == unfinished else sum(c.stranded for c in half.inning(i)),
    }
    for label, count in totals.items():
        y += 17
        out.append(_text(grid - 8, y, label, 11, SOFT, "end", 600))
        for (inning, again), x in columns.items():
            if not again and inning in played:
                out.append(_text(x + COLUMN / 2, y, count(inning), 12, INK, "middle"))
    y += 26
    out.append(_text(MARGIN, y, "Pitching against", 11, SOFT, weight=600))
    out += [_text(grid + 60 + 42 * j, y, label, 11, SOFT, "end", 600) for j, (label, _) in enumerate(PITCHER_STATS)]
    for i, who in enumerate(pitchers, 1):
        y += 16
        out.append(_text(MARGIN, y, f"P{i}", 11, SOFT, weight=700))
        out.append(_text(MARGIN + 24, y, names[who], 12))
        for j, (_, stat) in enumerate(PITCHER_STATS):
            n = faced[who][stat]
            value = f"{n // 3}.{n % 3}" if stat == "outs" else n
            out.append(_text(grid + 60 + 42 * j, y, value, 12, INK, "end"))
    return "".join(out), y + 10


def _color(team_id: int, side: str, given: str | None) -> str:
    """The team's color in the index that reads on white: its primary, else its secondary, else the side's default."""
    if given is not None:
        try:
            return hex6(given)
        except ValueError as e:
            raise InputError(f"{side}_color must be a hex color such as '#005a9c': {e}") from e
    a = alias_table().filter(
        pl.col("league").is_in(["mlb", "milb"]), pl.col("id_system") == "mlbstats", pl.col("value") == str(team_id)
    )
    found = team_table().join(a.select("league", "team_id").unique(), on=["league", "team_id"], how="semi")
    for color in found.select("color_primary", "color_secondary").row(0) if found.height == 1 else ():
        if color and contrast(color, PAPER) >= READABLE:
            return hex6(color)
    return DEFAULT_COLORS[side]


def _check(feed: Any) -> None:
    """Refuse what is not a game feed, or a game with nothing to score yet, before reading it."""
    if not isinstance(feed, Mapping):
        raise TypeError(
            "feed must be the MLB Stats API game feed as a dict (sportsdataverse.mlb.mlb_api.mlb_pbp(game_pk, "
            f"return_parsed=False)), got {type(feed).__name__}"
        )
    live, game = feed.get("liveData") or {}, feed.get("gameData") or {}
    if "plays" not in live or "boxscore" not in live or "teams" not in game:
        raise InputError(
            "feed is not an MLB Stats API game feed: it needs gameData.teams, liveData.plays and liveData.boxscore "
            "(the /api/v1.1/game/{gamePk}/feed/live answer, not the box score or the play-by-play alone)"
        )
    if not live["plays"].get("allPlays"):
        raise InputError(
            "the feed has no plays: the game has not started, was called off, or its plays were never recorded"
        )


def _state(feed: Mapping[str, Any]) -> str:
    """ "Preview", "Live" or "Final"."""
    return str((feed["gameData"].get("status") or {}).get("abstractGameState", "Final"))


def _unfinished(feed: Mapping[str, Any], side: str) -> int:
    """The inning the side is still batting in, or 0: the runners on base then are not left on base yet."""
    last = feed["liveData"]["plays"]["allPlays"][-1]
    batting = side == ("away" if last["about"]["isTopInning"] else "home")
    return last["about"]["inning"] if batting and _state(feed) != "Final" and last["count"]["outs"] < 3 else 0


def _heading(feed: Mapping[str, Any], halves: dict[str, Half]) -> tuple[str, str]:
    """The title and the line under it."""
    game, line = feed["gameData"], feed["liveData"].get("linescore") or {}
    state = _state(feed)
    runs = {side: sum(half.runs.values()) for side, half in halves.items()}
    title = f"{halves['away'].team} {runs['away']}, {halves['home'].team} {runs['home']}"
    last = max(c.inning for half in halves.values() for c in half.cells)
    if state == "Preview":
        title = f"{halves['away'].team} at {halves['home'].team}"
    elif state != "Final":
        title += f" ({line.get('inningState') or 'inning'} {last})"
    elif last != line.get("scheduledInnings", INNINGS):
        title += f" ({last} innings)"
    day = date.fromisoformat(game["datetime"]["officialDate"])
    under = [f"{day:%B} {day.day}, {day.year}", (game.get("venue") or {}).get("name", "")]
    return title, ", ".join(x for x in under if x)


def scorecard(feed: Mapping[str, Any], *, away_color: str | None = None, home_color: str | None = None) -> Scorecard:
    """A traditional baseball scorecard of one MLB game, drawn from its play-by-play as a single SVG page.

    Each team has its card: a row per spot in the batting order and a column per inning, with a cell for every trip to
    the plate. A cell shows how it ended in scorer's shorthand (6-3, F8, K, backward for called out looking), the bases
    the batter reached and how he took each, which out he made or where he was put out, and the pitches he saw. Below
    are each inning's runs, hits and runners left on base, and the line of every pitcher faced. A key at the foot
    explains the marks. Teams wear their colors from the index (a past season's team its franchise's color today); one
    the index does not hold, such as an All-Star team, is blue as the visitor and red at home.

    A game in progress is drawn as far as it has gone. In older seasons the feed often names the fielder of an out and
    not the kind of hit, so the card prints his number alone.

    Args:
        feed: The MLB Stats API's live feed of the game, as a dict: ``mlb_pbp(game_pk, return_parsed=False)`` in
            sportsdataverse, or the JSON of ``https://statsapi.mlb.com/api/v1.1/game/{game_pk}/feed/live``. sdvplot
            does not download it.
        away_color: A hex color for the visitors' card instead of the index's.
        home_color: A hex color for the home team's card instead of the index's.

    Returns:
        Scorecard: ``svg`` (str) and ``title`` (str, the score line). A notebook shows the card as a cell's last line;
        ``.save(path, scale=2)`` writes it as ``.svg``, or as ``.png`` with the ``svg`` extra (``scale`` is the pixels
        per SVG pixel).

    Raises:
        TypeError: If ``feed`` is not a mapping (a parsed play-by-play frame, a path, a JSON string).
        InputError: (a ValueError) If ``feed`` is not a live feed, holds no plays yet, or has a batter who is in no
            spot of the batting order, or if a color is not an opaque hex color. ``.save`` raises it for another file
            type or a ``scale`` out of range, and OptionalDependencyError for a PNG without the ``svg`` extra.

    Example:
        ::

            import sdvplot
            from sportsdataverse.mlb.mlb_api import mlb_pbp

            card = sdvplot.scorecard(mlb_pbp(813024, return_parsed=False))   # Game 7 of the 2025 World Series
            card.title   # 'Los Angeles Dodgers 5, Toronto Blue Jays 4 (11 innings)'
            card.save("game-7.svg")

    See Also:
        sdvplot.save_figure: save it with a record of its source (``save_figure(card.save, path, record)``) ;
        sdv-py: https://py.sportsdataverse.org/ ;
        Benjamin Crom's baseball, whose one-page SVG scorecard the layout follows:
        https://github.com/benjamincrom/baseball
    """
    _check(feed)
    halves = read(feed)
    colors = {side: _color(halves[side].team_id, side, c) for side, c in (("away", away_color), ("home", home_color))}
    title, under = _heading(feed, halves)
    players = [p["person"] for t in feed["liveData"]["boxscore"]["teams"].values() for p in t["players"].values()]
    names = {p["id"]: p["fullName"] for p in players}
    wide = max(len(_columns(half)) for half in halves.values())
    width = MARGIN * 2 + NAMES + COLUMN * wide + STAT * len(STATS)
    out = [_text(MARGIN, 40, title, 24, INK, weight=700), _text(MARGIN, 60, under, 13, SOFT)]
    y = 82.0
    for side, half in halves.items():
        part, y = _card(half, names, y, wide, colors[side], _unfinished(feed, side))
        out.append(part)
        y += 18
    for note in KEY:
        for row in _wrap(note, width - 2 * MARGIN, 11):
            out.append(_text(MARGIN, y + 6, row, 11, SOFT))
            y += 16
    y += 12
    label = escape(f"Scorecard: {title}", quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {y:g}" width="{width:g}" height="{y:g}" '
        f'font-family="{FONT}" style="font-variant-numeric:tabular-nums" role="img" aria-label="{label}">'
        f'<rect width="100%" height="100%" fill="{PAPER}"/>{"".join(out)}</svg>\n'
    )
    return Scorecard(svg=svg, title=title)
