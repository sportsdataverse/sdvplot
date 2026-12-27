"""Read an MLB Stats API game feed into scorecard cells, one per trip to the plate.

A cell says how the trip ended in scorer's shorthand (6-3, F8, K), the bases the batter reached and how, and the out or
the run it became. Every cell comes from the play-by-play (``liveData.plays``); the box score is read for names,
positions and the batting order alone, so ``tests/test_scorecard.py`` can add the cells back up and compare them with
its totals. Standard library only.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from sdvplot._errors import InputError

BASES = {"1B": 1, "2B": 2, "3B": 3, "score": 4, "4B": 4}
HITS = {"single": "1B", "double": "2B", "triple": "3B", "home_run": "HR"}
STRIKEOUTS = {"strikeout", "strikeout_double_play", "strikeout_triple_play", "strike_out"}
WALKS = {"walk", "intent_walk"}
SAC_FLIES = {"sac_fly", "sac_fly_double_play"}
SAC_BUNTS = {"sac_bunt", "sac_bunt_double_play"}
TWIN_KILLINGS = {"grounded_into_double_play"}
# a trip to the plate that ended with the batter still up: the inning ended on the bases
NO_PLATE_APPEARANCE = (
    "caught_stealing", "pickoff", "other_out", "runner_double_play", "stolen_base", "wild_pitch", "passed_ball",
    "balk", "defensive_indiff", "game_advisory",
)  # fmt: skip
MOVES = {
    "stolen_base": "SB", "wild_pitch": "WP", "passed_ball": "PB", "balk": "BK", "defensive_indiff": "DI",
    "caught_stealing": "CS", "pickoff_caught_stealing": "CS", "pickoff_error": "E", "pickoff": "PO",
    "runner_placed": "auto",
}  # fmt: skip
FLIGHT = {"fly_ball": "F", "line_drive": "L", "popup": "P", "bunt_popup": "P", "bunt_line_drive": "L"}
# the counts a pitcher leaves behind in (rule 9.16(h)): the walk that follows is his
BEHIND = {(2, 0), (2, 1), (3, 0), (3, 1), (3, 2)}


@dataclass
class Step:
    """One base gained: the base reached (4 is home), and why when it was not the batter behind him."""

    base: int
    why: str = ""


@dataclass
class Cell:
    """One trip to the plate, or an extra-inning runner's trip from second base."""

    slot: int
    inning: int
    batter: int
    pitcher: int  # who the plate appearance is charged to
    event: str
    mound: int  # who was pitching when it ended
    code: str = ""
    called: bool = False
    pa: bool = True
    steps: list[Step] = field(default_factory=list)
    out: int | None = None  # which out of the inning he became
    out_at: int | None = None  # the base he was put out at, when he was already on
    out_code: str = ""
    rbi: int = 0
    pitches: int = 0
    column: int = 0
    runners: list[int] = field(default_factory=list)  # who ran for this trip: the batter, then any pinch runner

    @property
    def base(self) -> int:
        return self.steps[-1].base if self.steps else 0

    @property
    def stranded(self) -> bool:
        return 0 < self.base < 4 and self.out is None


@dataclass
class Half:
    """One team's batting: its cells, its lineup, and the pitchers it faced."""

    team_id: int
    team: str
    lineup: dict[int, list[dict[str, Any]]]
    cells: list[Cell] = field(default_factory=list)
    runs: Counter[int] = field(default_factory=Counter)
    stolen: Counter[int] = field(default_factory=Counter)
    caught: Counter[int] = field(default_factory=Counter)
    charged: Counter[int] = field(default_factory=Counter)  # runs by the pitcher responsible for the runner
    earned: Counter[int] = field(default_factory=Counter)
    outs_by: Counter[int] = field(default_factory=Counter)  # outs by the pitcher on the mound
    on: dict[int, dict[int, int]] = field(default_factory=dict)  # who the cells have on each base after each play

    def inning(self, number: int) -> list[Cell]:
        return [c for c in self.cells if c.inning == number]


def _why(event: str) -> str:
    return next((MOVES[k] for k in sorted(MOVES, key=len, reverse=True) if event.startswith(k)), "")


def _positions(credits: list[dict[str, Any]]) -> list[str]:
    """The fielders who made an out, in order: assists, then the putout."""
    chain = [c["position"]["code"] for c in credits if c["credit"] in ("f_assist", "f_assist_of", "f_putout")]
    return _squeeze(chain)


def _squeeze(chain: list[str]) -> list[str]:
    return [c for i, c in enumerate(chain) if i == 0 or c != chain[i - 1]]


def _putout(credits: list[dict[str, Any]]) -> str:
    chain = _positions(credits)
    return f"{chain[0]}U" if len(chain) == 1 else "-".join(chain)


def _error(credits: list[dict[str, Any]]) -> str:
    return next((f"E{c['position']['code']}" for c in credits if "error" in c["credit"]), "")


def _how(r: dict[str, Any], moves: list[dict[str, Any]]) -> str:
    """How a runner who was safe took his base, or "" when the batter's own play moved him."""
    event, credits = r["details"].get("eventType") or "", r.get("credits", [])
    if event.startswith("stolen_base") and not _stole(r):  # a base more on the throw: the error is on another row
        at = r["details"].get("playIndex")
        credits = [c for x in moves if x["details"].get("playIndex") == at for c in x.get("credits", [])]
        return _error(credits)
    if event.startswith("pickoff_error"):
        return _error(credits) or "E"
    if event.startswith(("caught_stealing", "pickoff")):  # someone else was out, or an error kept him safe
        return _error(credits)
    return _why(event) or (_error(credits) if r["movement"]["start"] else "")


def _stole(r: dict[str, Any]) -> bool:
    d = r["details"]
    safe = not r["movement"]["isOut"]
    return safe and (d.get("eventType") or "").startswith("stolen_base") and d.get("movementReason") != "r_adv_play"


def _code(play: dict[str, Any], batter: int) -> str:
    """The shorthand for how a plate appearance ended."""
    event = play["result"].get("eventType", "")
    moves = [r for r in play["runners"] if r["details"].get("eventType") == event]
    own: list[dict[str, Any]] = next(
        (r.get("credits", []) for r in moves if r["details"]["runner"]["id"] == batter), []
    )
    if event in HITS:
        at = next((c["position"]["code"] for c in own if c["credit"] == "f_fielded_ball"), "")
        return HITS[event] if event == "home_run" or not at else f"{HITS[event]} {at}"
    if event in STRIKEOUTS:
        return "K"
    if event in WALKS:
        return "IBB" if event == "intent_walk" else "BB"
    if event == "hit_by_pitch":
        return "HBP"
    if event == "catcher_interf":
        return "CI"
    if "error" in event:
        return _error([c for r in moves for c in r.get("credits", [])]) or "E"
    chain = _squeeze([p for r in moves if r["movement"]["isOut"] for p in _positions(r.get("credits", []))])
    if "triple_play" in event:
        return "TP " + "-".join(chain)
    if "double_play" in event and event not in SAC_FLIES | SAC_BUNTS:
        return "DP " + "-".join(chain)
    if event in ("force_out", "fielders_choice", "fielders_choice_out"):
        return "FC"
    mine = _positions(own)
    if event in SAC_FLIES | SAC_BUNTS and not mine and _error(own):  # he reached on the error
        return f"{'SF' if event in SAC_FLIES else 'SH'} {_error(own)}"
    if event in SAC_FLIES:
        return "SF" + "-".join(mine or chain[:1])
    if event in SAC_BUNTS:
        return "SH " + "-".join(mine or chain) if mine or chain else "SH"
    if len(mine) == 1:
        hit = next((e["hitData"].get("trajectory", "") for e in reversed(play["playEvents"]) if e.get("hitData")), "")
        if hit in FLIGHT:
            return FLIGHT[hit] + mine[0]
        return mine[0] + "U" if hit else mine[0]  # older games: the feed names the fielder, not the kind of hit
    return "-".join(mine) or ("out" if event == "field_out" else event.replace("_", " "))  # no fielder is named


def _charged(play: dict[str, Any], before: int | None) -> tuple[int, int]:
    """The batter and the pitcher the plate appearance belongs to when either was replaced during it.

    A strikeout is the first batter's when he left with two strikes (rule 9.15(b)); a walk is the first pitcher's when
    he left behind in the count (rule 9.16(h)). ``before`` is the pitcher of the play before, for the feeds that do not
    name who left.
    """
    batter, pitcher = play["matchup"]["batter"]["id"], play["matchup"]["pitcher"]["id"]
    event = play["result"].get("eventType")
    count = {"balls": 0, "strikes": 0}
    for e in play["playEvents"]:
        change = (e.get("details") or {}).get("eventType")
        gone = (e.get("replacedPlayer") or {}).get("id")
        two_strikes = event in STRIKEOUTS and count["strikes"] == 2
        if change == "offensive_substitution" and two_strikes and gone and e["player"]["id"] == batter:
            batter = gone
        if change == "pitching_substitution" and event in WALKS and (count["balls"], count["strikes"]) in BEHIND:
            pitcher = gone or before or pitcher
        count = e.get("count") or count
    return batter, pitcher


def _lineup(team: dict[str, Any]) -> tuple[dict[int, list[dict[str, Any]]], dict[int, int]]:
    """The players of each batting slot in the order they entered, and the slot of each player."""
    slots: dict[int, list[dict[str, Any]]] = defaultdict(list)
    where: dict[int, int] = {}
    for p in team["players"].values():
        if not p.get("battingOrder"):
            continue
        order, who = int(p["battingOrder"]), p["person"]["id"]
        where[who] = order // 100
        played = p.get("allPositions") or [p["position"]]
        slots[order // 100].append(
            {
                "id": who,
                "name": p["person"]["fullName"],
                "order": order,
                "positions": "-".join(x["abbreviation"] for x in played),
            }
        )
    return {s: sorted(v, key=lambda x: x["order"]) for s, v in sorted(slots.items())}, where


def _slot(slots: dict[int, int], who: int) -> int:
    """The spot in the batting order a player's cells go in: a cell with nowhere to go is an error, never left out."""
    if who not in slots:
        raise InputError(f"player {who} batted or ran, but the feed's box score gives him no spot in the batting order")
    return slots[who]


def _move(half: Half, own: Cell, r: dict[str, Any], moves: list[dict[str, Any]], mound: int) -> None:
    """Put one runner's movement on his cell and in the half's counts."""
    who, m, d, credits = r["details"]["runner"]["id"], r["movement"], r["details"], r.get("credits", [])
    event = d.get("eventType") or ""
    if m["isOut"]:
        own.out = m["outNumber"]
        half.outs_by[mound] += 1
        if m["start"] or m["originBase"]:
            own.out_at = BASES.get(m["outBase"] or "", own.base + 1)
            own.out_code = " ".join(x for x in (_why(event), _putout(credits)) if x)
    elif m["end"]:
        base = BASES[m["end"]]
        if base <= own.base:  # a row the feed repeats: he is there already
            return
        own.steps.append(Step(base, _how(r, moves)))
        if base == 4:
            half.runs[who] += 1
            owner = (d.get("responsiblePitcher") or {}).get("id") or mound
            half.charged[owner] += 1
            half.earned[owner] += bool(d.get("earned"))
    half.stolen[who] += _stole(r)
    if "caught_stealing" in event and (m["isOut"] or _error(credits)):  # also when an error kept him safe
        half.caught[who] += 1


def read(feed: Mapping[str, Any]) -> dict[str, Half]:
    """The two halves of the card, keyed "away" and "home"."""
    live, teams = feed["liveData"], feed["gameData"]["teams"]
    halves: dict[str, Half] = {}
    where: dict[str, dict[int, int]] = {}
    for side in ("away", "home"):
        lineup, where[side] = _lineup(live["boxscore"]["teams"][side])
        halves[side] = Half(teams[side]["id"], teams[side]["name"], lineup)

    last: dict[str, int] = {}  # the side's pitcher faced in the play before
    now: tuple[str, int] | None = None
    trip: dict[int, Cell] = {}  # whose cell a runner is on, this half inning
    used: Counter[int] = Counter()  # trips by slot this half inning: a second one takes a second column

    def place(half: Half, cell: Cell) -> None:
        cell.column = used[cell.slot]
        used[cell.slot] += 1
        half.cells.append(cell)

    for play in live["plays"]["allPlays"]:
        side = "away" if play["about"]["isTopInning"] else "home"
        half, inning, slots = halves[side], play["about"]["inning"], where[side]
        if (side, inning) != now:
            now, trip, used = (side, inning), {}, Counter()
        batter, mound = play["matchup"]["batter"]["id"], play["matchup"]["pitcher"]["id"]

        for e in play["playEvents"]:
            change = (e.get("details") or {}).get("eventType")
            if change == "runner_placed":  # extra innings: a trip nobody batted for
                who = e["player"]["id"]
                placed = Cell(
                    _slot(slots, who), inning, who, mound, change, mound, code="auto", pa=False, runners=[who]
                )
                placed.steps.append(Step(2, "auto"))
                trip[who] = placed
                place(half, placed)
            elif change == "offensive_substitution":
                own = trip.get((e.get("replacedPlayer") or {}).get("id", 0))
                if own and own.stranded and e["player"]["id"] not in trip:
                    trip[e["player"]["id"]] = own
                    own.runners.append(e["player"]["id"])

        event = play["result"].get("eventType") or ""
        charged_batter, pitcher = _charged(play, last.get(side))
        last[side] = mound
        cell = Cell(_slot(slots, batter), inning, charged_batter, pitcher, event, mound, runners=[batter])
        cell.rbi = play["result"].get("rbi", 0)
        cell.pitches = sum(e["isPitch"] for e in play["playEvents"])
        cell.pa = bool(event) and play["about"].get("isComplete", True) and not event.startswith(NO_PLATE_APPEARANCE)
        if cell.pa:
            cell.code = _code(play, batter)
            cell.called = event in STRIKEOUTS and "called out on strikes" in play["result"].get("description", "")
        moves = sorted(play["runners"], key=lambda r: r["details"].get("playIndex") or 0)
        for r in moves:
            who = r["details"]["runner"]["id"]
            _move(half, cell if who == batter else trip[who], r, moves, mound)
        if cell.pa or batter not in trip:
            trip[batter] = cell
        place(half, cell)
        half.on[play["atBatIndex"]] = {c.base: c.runners[-1] for c in half.inning(inning) if c.stranded}
    return halves


def batting(half: Half) -> dict[int, Counter[str]]:
    """Each batter's line, added up from the cells and keyed as the box score's batting stats."""
    lines: dict[int, Counter[str]] = defaultdict(Counter)
    for c in half.cells:
        if not c.pa:
            continue
        line, e = lines[c.batter], c.event
        line["plateAppearances"] += 1
        line["atBats"] += e not in WALKS | SAC_FLIES | SAC_BUNTS | {"hit_by_pitch", "catcher_interf"}
        line["hits"] += e in HITS
        line["doubles"] += e == "double"
        line["triples"] += e == "triple"
        line["homeRuns"] += e == "home_run"
        line["rbi"] += c.rbi
        line["baseOnBalls"] += e in WALKS
        line["intentionalWalks"] += e == "intent_walk"
        line["strikeOuts"] += e in STRIKEOUTS
        line["hitByPitch"] += e == "hit_by_pitch"
        line["sacFlies"] += e in SAC_FLIES
        line["sacBunts"] += e in SAC_BUNTS
        line["groundIntoDoublePlay"] += e in TWIN_KILLINGS
    for stat, counts in (("runs", half.runs), ("stolenBases", half.stolen), ("caughtStealing", half.caught)):
        for who, n in counts.items():
            lines[who][stat] = n
    return lines


def pitching(half: Half) -> dict[int, Counter[str]]:
    """Each pitcher's line against this half's batters, keyed as the box score's pitching stats."""
    lines: dict[int, Counter[str]] = defaultdict(Counter)
    for c in half.cells:
        if not c.pa:
            continue
        line = lines[c.pitcher]
        line["battersFaced"] += 1
        line["hits"] += c.event in HITS
        line["homeRuns"] += c.event == "home_run"
        line["baseOnBalls"] += c.event in WALKS
        line["strikeOuts"] += c.event in STRIKEOUTS
    for stat, counts in (("outs", half.outs_by), ("runs", half.charged), ("earnedRuns", half.earned)):
        for who, n in counts.items():
            lines[who][stat] = n
    return lines
