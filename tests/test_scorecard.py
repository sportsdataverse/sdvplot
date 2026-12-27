"""scorecard on real MLB feeds (tests/fixtures/mlb_feeds): the cards add up to the official box score, and draw."""

import copy
import gzip
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

import sdvplot
from sdvplot import _scorecard, _scorecard_feed

FEEDS = Path(__file__).parent / "fixtures" / "mlb_feeds"
WORLD_SERIES, ALL_STAR, NOT_STARTED = "813024", "778566", "776800_20250810_152055"
BASES_LOADED = "777000_20250727_004440"  # bottom 7, two out, the bases loaded and a batter at the plate
BATTING = (
    "plateAppearances", "atBats", "runs", "hits", "doubles", "triples", "homeRuns", "rbi", "baseOnBalls",
    "intentionalWalks", "strikeOuts", "hitByPitch", "sacFlies", "sacBunts", "groundIntoDoublePlay", "stolenBases",
    "caughtStealing",
)  # fmt: skip
PITCHING = ("battersFaced", "outs", "hits", "runs", "earnedRuns", "homeRuns", "baseOnBalls", "strikeOuts")


def load(name):
    with gzip.open(FEEDS / f"{name}.json.gz") as f:
        return json.load(f)


ALL = sorted(p.name.removesuffix(".json.gz") for p in FEEDS.glob("*.json.gz"))


def differences(feed):
    """How many of the feed's own numbers the cells were compared with, and each one they do not add up to."""
    live, halves, compared, wrong = feed["liveData"], _scorecard_feed.read(feed), 0, []

    def same(what, mine, theirs):
        nonlocal compared
        if theirs is not None:
            compared += 1
            if mine != theirs:
                wrong.append(f"{what}: cards {mine}, feed {theirs}")

    for play in live["plays"]["allPlays"]:
        at, m = play["atBatIndex"], play["matchup"]
        if play["count"]["outs"] == 3 or not play["about"]["isComplete"]:  # the feed empties the bases on the third out
            continue
        on = halves["away" if play["about"]["isTopInning"] else "home"].on[at]
        for base, name in ((1, "First"), (2, "Second"), (3, "Third")):
            same(f"play {at} runner on {base}", on.get(base, 0), (m.get(f"postOn{name}") or {}).get("id", 0))
    unfinished = {side: _scorecard._unfinished(feed, side) for side in ("away", "home")}
    box = live["boxscore"]["teams"]
    for side, other in (("away", "home"), ("home", "away")):
        half = halves[side]
        for players, lines, group, keys in (
            (box[side]["players"], _scorecard_feed.batting(half), "batting", BATTING),
            (box[other]["players"], _scorecard_feed.pitching(half), "pitching", PITCHING),
        ):
            for p in players.values():
                stats, mine = p["stats"].get(group) or {}, lines.get(p["person"]["id"], Counter())
                for k in keys if stats or mine else ():
                    same(f"{p['person']['fullName']} {group} {k}", mine[k], stats.get(k))
        for inning in live["linescore"]["innings"]:
            cells, line, where = half.inning(inning["num"]), inning[side], f"{side} inning {inning['num']}"
            same(f"{where} runs", sum(c.base == 4 for c in cells), line.get("runs"))
            same(f"{where} hits", sum(c.event in _scorecard_feed.HITS for c in cells), line.get("hits"))
            if inning["num"] != unfinished[side]:  # nobody is left on base yet: the feed says 0, the card nothing
                same(f"{where} left on base", sum(c.stranded for c in cells), line.get("leftOnBase"))
    return compared, wrong


@pytest.mark.parametrize("name", ALL)
def test_the_cells_add_up_to_the_official_box_score(name):
    compared, wrong = differences(load(name))
    assert wrong == []
    assert compared > (300 if name != NOT_STARTED else 0)


def texts(svg):
    return [t.text for t in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")]


@pytest.mark.parametrize("name", ALL)
def test_every_feed_draws_a_well_formed_page_inside_its_width(name):
    card = sdvplot.scorecard(load(name))
    root = ET.fromstring(card.svg)
    width = float(root.get("width"))
    for t in root.iter("{http://www.w3.org/2000/svg}text"):
        if t.get("text-anchor") == "start" and t.get("font-size") == "11":  # the key and the pitchers' numbers
            assert float(t.get("x")) + _scorecard._width(t.text, 11) <= width
    assert card._repr_svg_() == card.svg


def test_the_world_series_card_says_what_happened():
    card = sdvplot.scorecard(load(WORLD_SERIES))
    assert card.title == "Los Angeles Dodgers 5, Toronto Blue Jays 4 (11 innings)"
    said = texts(card.svg)
    assert said[:3] == [card.title, "November 1, 2025, Rogers Centre", "Los Angeles Dodgers"]
    assert {"DP 6-3", "CS 2-4", "SH 1-4", "IBB", "2B 7", "PR", "P7"} <= set(said)
    assert said.count("HR") == 4 + 2  # Rojas, Smith, Muncy and Bichette, and the two pitching tables' column
    assert card.svg.count("scale(-1 1)") == 2  # called out looking: Smith in the 9th, Guerrero in the 1st


def test_a_game_in_progress_is_drawn_as_far_as_it_has_gone():
    feed = load(BASES_LOADED)
    card = sdvplot.scorecard(feed)
    assert card.title == "Tampa Bay Rays 2, Cincinnati Reds 2 (Bottom 7)"
    home = _scorecard_feed.read(feed)["home"]
    assert sum(c.stranded for c in home.inning(7)) == 3 and _scorecard._unfinished(feed, "home") == 7
    left = [texts(card.svg)[i:] for i, t in enumerate(texts(card.svg)) if t == "Left on base"]
    assert left[0][1:9] == ["0", "2", "1", "0", "0", "1", "2", "Pitching against"]  # Tampa Bay: seven innings done
    assert left[1][1:8] == ["1", "0", "1", "0", "0", "2", None]  # Cincinnati: the 7th still going


def trip(name, side, inning, slot):
    return next(c for c in _scorecard_feed.read(load(name))[side].inning(inning) if c.slot == slot)


def _took(cell):
    return [(s.base, s.why) for s in cell.steps]


def took(name, side, inning, slot):
    return _took(trip(name, side, inning, slot))


def test_a_base_is_labeled_by_what_gave_it_to_him():
    assert took("633171", "home", 6, 7) == [(1, ""), (2, "SB"), (3, "E2"), (4, "")]  # one steal, then the bad throw
    # Palmeiro is out stealing home while the two behind him move up: only he was caught
    assert took("196147", "home", 6, 6)[-1] == (3, "") and took("196147", "home", 6, 8)[-1] == (2, "")
    assert trip("196147", "home", 6, 5).out_code == "CS 2U"
    assert (2, "E2") in [step for c in _scorecard_feed.read(load("209682"))["home"].inning(4) for step in _took(c)]
    assert trip("210199", "home", 5, 4).code == "SF E9"  # he reached on the error


def test_a_row_the_feed_repeats_scores_once():
    feed = load("194819")
    play = next(p for p in feed["liveData"]["plays"]["allPlays"] if p["result"]["eventType"] == "home_run")
    play["runners"] += copy.deepcopy(play["runners"])
    assert differences(feed)[1] == []


def test_an_out_with_no_fielder_named_is_an_out():
    feed = load(WORLD_SERIES)
    play = next(p for p in feed["liveData"]["plays"]["allPlays"] if p["result"]["eventType"] == "field_out")
    for r in play["runners"]:
        r["credits"] = []
    play["playEvents"] = [{k: v for k, v in e.items() if k != "hitData"} for e in play["playEvents"]]
    assert "out" in [c.code for h in _scorecard_feed.read(feed).values() for c in h.cells]


def _drawn(**kw):
    """The texts of a made-up cell: (text, x, size)."""
    cell = _scorecard_feed.Cell(slot=1, inning=1, batter=1, pitcher=2, event="", mound=2, runners=[1], **kw)
    root = ET.fromstring(f"<g>{_scorecard._cell(cell, 0, 0, 74, '#000000')}</g>")
    return {t.text: (float(t.get("x")), int(t.get("font-size"))) for t in root.iter("text")}


def test_long_codes_and_labels_stay_clear_of_the_circle_and_the_pitch_count():
    first, wild = _scorecard_feed.Step(1), _scorecard_feed.Step(1, "WP")
    out = {"out": 3, "out_at": 2}
    assert _drawn(code="1B 7", steps=[first], out_code="CS 2-4", **out)["CS 2-4"][1] == 10
    assert _drawn(code="1B 7", steps=[first], out_code="CS 1-3-4-2-6", **out)["CS 1-3-4-2-6"][1] == 8
    assert _drawn(code="K", steps=[wild])["WP"][0] == 67 and _drawn(code="K", steps=[wild], **out)["WP"][0] == 54
    assert _drawn(code="1B 7", steps=[first])["1B 7"][1] == 12
    assert _drawn(code="DP 4-2-3-4", steps=[first])["DP 4-2-3-4"][1] == 10


@pytest.mark.parametrize(
    ("name", "side", "inning", "code", "bar", "legs"),
    [
        ("194809", "home", 1, "PO 1-3", (74, 36), 0),  # Young, picked off first: the bar is on the bag
        ("194819", "home", 4, "7-2", (44, 46), 2),  # Samuel, from second to an out at home: past third, halfway home
        (WORLD_SERIES, "away", 7, "3-6", (64, 26), 1),  # Ohtani, forced at second
    ],
)
def test_the_bar_is_where_he_was_put_out(name, side, inning, code, bar, legs):
    cell = next(c for c in _scorecard_feed.read(load(name))[side].inning(inning) if c.out_code == code)
    root = ET.fromstring(f"<g>{''.join(_scorecard._diamond(cell, 0, 0, 74, '#000000'))}</g>")
    *path, cross = [[float(e.get(k)) for k in ("x1", "y1", "x2", "y2")] for e in root.iter("line")]
    assert ((cross[0] + cross[2]) / 2, (cross[1] + cross[3]) / 2) == bar
    assert len(path) == legs and all(tuple(p[2:]) == bar for p in path[-1:])  # it runs on from his last base to the bar


def test_before_the_first_pitch_the_card_is_the_two_lineups():
    card = sdvplot.scorecard(load(NOT_STARTED))
    assert card.title == "Philadelphia Phillies at Texas Rangers"
    assert "Trea Turner" in card.svg and "<polygon" not in card.svg


def _colors(card):
    root = ET.fromstring(card.svg)
    return [t.get("fill") for t in root.iter("{http://www.w3.org/2000/svg}text") if t.get("font-size") == "18"]


@pytest.mark.real_index
def test_teams_wear_their_index_colors_and_others_the_defaults():
    dodgers, jays = sdvplot.team_colors("mlb", ["LAD", "TOR"])
    assert _colors(sdvplot.scorecard(load(WORLD_SERIES))) == [dodgers, jays]
    assert _colors(sdvplot.scorecard(load(ALL_STAR))) == list(_scorecard.DEFAULT_COLORS.values())
    given = sdvplot.scorecard(load(WORLD_SERIES), away_color="#123", home_color="#ABCDEF")
    assert _colors(given) == ["#112233", "#abcdef"]


@pytest.mark.real_index
def test_every_mlb_team_gets_a_color_that_reads_on_white():
    ids = {110: "BAL", 146: "MIA", 147: "NYY", 158: "MIL"}  # MLBAM ids; Miami's primary is too light on white
    colors = {code: _scorecard._color(i, "away", None) for i, code in ids.items()}
    primary, secondary = sdvplot.palette("mlb"), sdvplot.palette("mlb", which="secondary")
    assert colors == {c: (secondary if c == "MIA" else primary)[c] for c in ids.values()}


def test_a_long_name_gives_way_to_the_positions():
    assert _scorecard._fit("Shohei Ohtani", 150) == "Shohei Ohtani"
    assert _scorecard._fit("Christian Encarnacion-Strand", 150) == "C. Encarnacion-Strand"
    assert _scorecard._fit("Ichiro", 10) == "Ichiro"


def test_save_writes_svg_and_png(tmp_path):
    pytest.importorskip("resvg_py")
    from PIL import Image

    card = sdvplot.scorecard(load(WORLD_SERIES))
    svg = card.save(tmp_path / "new" / "game.svg")
    assert svg.read_text(encoding="utf-8") == card.svg
    width = float(ET.fromstring(card.svg).get("width"))
    assert Image.open(card.save(tmp_path / "game.PNG", scale=0.5)).size[0] == round(width / 2)
    for bad in (0, -1, 100, "2", float("nan")):
        with pytest.raises(sdvplot.InputError, match="scale must be above 0"):
            card.save(tmp_path / "bad.png", scale=bad)
    with pytest.raises(sdvplot.InputError, match=r"\.svg or \.png, got 'game\.pdf'"):
        card.save(tmp_path / "game.pdf")


def test_save_figure_records_a_scorecard(tmp_path):
    import polars as pl

    card = sdvplot.scorecard(load(WORLD_SERIES))
    record = sdvplot.figure_record(
        pl.DataFrame({"game_pk": [813024]}), source="mlb_pbp(813024)", scope=card.title, metric="Scorecard"
    )
    path = sdvplot.save_figure(card.save, tmp_path / "game.svg", record)
    assert sdvplot.check_figure(path) == []


def test_what_is_not_a_game_feed_is_refused():
    feed = load(WORLD_SERIES)
    for wrong in ("813024", None, [feed]):
        with pytest.raises(TypeError, match="game feed as a dict"):
            sdvplot.scorecard(wrong)
    for wrong in ({}, feed["liveData"], {**feed, "liveData": {"plays": feed["liveData"]["plays"]}}):
        with pytest.raises(sdvplot.InputError, match="not an MLB Stats API game feed"):
            sdvplot.scorecard(wrong)
    unplayed = copy.deepcopy(feed)
    unplayed["liveData"]["plays"]["allPlays"] = []
    with pytest.raises(sdvplot.InputError, match="has no plays"):
        sdvplot.scorecard(unplayed)
    with pytest.raises(sdvplot.InputError, match="home_color must be a hex color"):
        sdvplot.scorecard(feed, home_color="red")


def test_a_batter_outside_the_batting_order_is_an_error_not_a_missing_cell():
    feed = load(WORLD_SERIES)
    ohtani = feed["liveData"]["boxscore"]["teams"]["away"]["players"]["ID660271"]
    del ohtani["battingOrder"]
    with pytest.raises(sdvplot.InputError, match="player 660271 batted or ran"):
        sdvplot.scorecard(feed)


@pytest.mark.real_index
def test_the_docs_page_shows_the_card_the_code_draws():
    shown = Path(__file__).parents[1] / "docs" / "static" / "img" / "scorecards" / "2025-world-series-game-7.svg"
    assert shown.read_text(encoding="utf-8") == sdvplot.scorecard(load(WORLD_SERIES)).svg
