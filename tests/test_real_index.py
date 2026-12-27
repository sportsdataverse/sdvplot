"""Pins against the SHIPPED index (R46): a data refresh that drops a join or a curated row fails here. No network,
except the gated live test at the end."""

import os
import re
import warnings
from pathlib import Path

import polars as pl
import pytest

import sdvplot
from sdvplot import _index
from sdvplot._resolve import EXPLICIT_ONLY, PRIORITY, resolve_marks

pytestmark = pytest.mark.real_index


def test_this_module_reads_the_shipped_index():
    assert _index.index_version() != "fixture" and sdvplot.teams().height > 5000


def test_the_readme_and_get_started_examples():
    assert sdvplot.resolve(["LV", "OAK", "Las Vegas Raiders"], "nfl") == ["13", "13", "13"]
    assert sdvplot.palette("nfl", teams=["LV", "KC"]) == {"LV": "#000000", "KC": "#e31837"}
    # logo_url("OAK", season=2010) picks the Oakland mark through its dated mark alias
    oak = _index.alias_table().filter((pl.col("id_system") == "mark") & (pl.col("value") == "espn:OAK"))
    assert oak.select("team_id", "valid_from", "valid_to").rows() == [("13", 1960, 2019)]


def test_palette_never_merges_teams_that_share_an_abbreviation():  # DEP: DePaul (342), DePauw (1286)
    with pytest.warns(sdvplot.SdvplotWarning, match="BOIS, DEP, HPU, LIN, LUC, MER, PAC, VAL") as w:
        p = sdvplot.palette("ncaa_baseball")
    assert len(w) == 1
    assert len(p) == sdvplot.teams("ncaa_baseball")["color_primary"].is_not_null().sum()
    assert "DEP" not in p and p["342"] == "#2d649c" and p["1286"] == "#ffce34"  # 1286: its logo's gold


@pytest.mark.parametrize("id_system", PRIORITY + EXPLICIT_ONLY)
def test_every_id_system_has_aliases(id_system):  # build_index skips an empty or missing source silently
    assert _index.alias_table().filter(pl.col("id_system") == id_system).height > 0


@pytest.mark.parametrize(
    ("code", "season", "team"),
    [
        ("OAK", None, "13"),
        ("OAK", 2010, "13"),
        ("OAK", 1975, "13"),
        ("LV", 2020, "13"),
        ("SD", None, "24"),
        ("SD", 2010, "24"),
        ("LAC", 2020, "24"),
        ("STL", None, "14"),
        ("STL", 2010, "14"),
        ("LA", 2020, "14"),
        ("LA", None, "14"),
    ],
)
def test_nfl_relocation_codes_with_and_without_seasons(code, season, team):
    assert sdvplot.resolve(code, "nfl", season=season) == team


@pytest.mark.parametrize(("code", "team"), [("KCR", "7"), ("TBR", "30"), ("SDP", "25"), ("SFG", "26"), ("WSN", "20")])
def test_fangraphs_codes(code, team):
    assert sdvplot.resolve(code, "mlb", id_system="fangraphs") == sdvplot.resolve(code, "mlb") == team


@pytest.mark.parametrize(("code", "team"), [("KCR", "7"), ("TBR", "30")])
def test_baseball_reference_codes(code, team):
    assert sdvplot.resolve(code, "mlb", id_system="bref") == team


@pytest.mark.parametrize(
    ("code", "season", "team"),
    [
        ("KCA", 1960, "11"),  # the Kansas City Athletics (1955-67): the Athletics
        ("KCA", 1990, "7"),  # from 1968 the Royals' (MLB Stats teamCode, Lahman, sdvplotR)
        ("KCA", 2025, "7"),
        ("KCA", None, "7"),  # no season: the code's current holder
        ("PHA", 1930, "11"),  # the Philadelphia Athletics (1901-54)
        ("PHA", None, "11"),
        ("BSN", 1948, "15"),  # the Boston Braves
        ("MLN", 1957, "15"),  # the Milwaukee Braves (Baseball-Reference)
        ("BRO", 1955, "19"),  # the Brooklyn Dodgers
        ("NYG", 1954, "26"),  # the New York Giants
        ("SEP", 1969, "8"),  # the Seattle Pilots: the Brewers
        ("SLB", 1944, "1"),  # the St. Louis Browns: the Orioles
        ("MLA", 1901, "1"),  # the 1901 Milwaukee Brewers: the Orioles too, not today's Brewers
        ("WS1", 1924, "9"),  # the Senators who became the Twins (an MLB Stats API teamCode)
        ("WS2", 1965, "13"),  # ... and the ones who became the Rangers
        ("WAS", 1924, "9"),
        ("WAS", 1950, "9"),  # the Senators who became the Twins
        ("WAS", 1965, "13"),  # the Senators who became the Rangers
        ("WAS", 2024, "20"),  # from 2005 the Nationals (MLB Stats teamCode "was", Lahman, sdvplotR)
        ("WAS", None, "20"),
        ("WSA", 1965, "13"),
        ("MON", 1994, "20"),
        ("CAL", 1980, "3"),
        ("ANA", 2002, "3"),
        ("FLA", 2003, "28"),
        ("TBD", 2005, "30"),
        ("OAK", 1990, "11"),
        ("MIL", 1960, "15"),  # today's ESPN codes another franchise held first: the Milwaukee Braves
        ("MIL", 1901, "1"),
        ("MIL", 1990, "8"),
        ("MIL", None, "8"),
        ("SEA", 1969, "8"),  # the Seattle Pilots
        ("SEA", None, "12"),
        ("WSH", 1950, "9"),  # Baseball-Reference's first Senators
        ("WSH", 2010, "20"),
    ],
)
def test_mlb_historical_codes_reach_their_franchise(code, season, team):
    assert sdvplot.resolve(code, "mlb", season=season) == team


def test_mlb_stats_codes_carry_the_seasons_the_api_used_them():  # the Royals' teamCode is "kca" from 1968
    assert sdvplot.resolve("KCA", "mlb", season=1960, id_system="mlbstats") == "11"
    assert sdvplot.resolve("KCA", "mlb", season=1990, id_system="mlbstats") == "7"
    assert sdvplot.resolve("WAS", "mlb", season=2010, id_system="mlbstats") == "20"


def test_baseball_reference_codes_go_to_the_franchise_not_a_namesake():
    assert sdvplot.resolve("MLA", "mlb", id_system="bref") == "1"  # was today's Brewers (8) by name
    assert sdvplot.resolve("WSH", "mlb", season=1950, id_system="bref") == "9"  # Baseball-Reference's first Senators


def test_cfbd_school_names():
    assert sdvplot.resolve(["Alabama", "Miami (OH)"], "cfb", id_system="cfbd") == ["333", "193"]
    assert sdvplot.resolve(["Alabama", "Miami (OH)"], "cfb") == ["333", "193"]


def test_nba_api_ids():
    assert sdvplot.resolve([1610612747, "1610612747"], "nba") == ["13", "13"]  # the Lakers
    assert sdvplot.resolve(1610612747, "nba", id_system="nba_api") == "13"


def test_provider_crosswalk_ids():
    # data-raw/provider_ids.csv, from the sportsdataverse-data crosswalk releases
    counts = dict(
        _index.alias_table()
        .filter(pl.col("id_system").is_in(["ncaa", "nba_api"]))
        .group_by(pl.concat_str("league", "id_system", separator="/"))
        .len()
        .iter_rows()
    )
    assert counts == {"cfb/ncaa": 3224, "mbb/ncaa": 6699, "wbb/ncaa": 6658, "ncaa_baseball/ncaa": 5255,
                      "ncaa_softball/ncaa": 333, "nba/nba_api": 60, "wnba/nba_api": 34}  # fmt: skip
    # stats.ncaa.org org ids: Duke (193) in both basketball leagues; LSU (365) under ESPN's baseball and softball ids
    assert sdvplot.resolve([193, "193"], "mbb", id_system="ncaa") == ["150", "150"]
    assert sdvplot.resolve(193, "wbb", id_system="ncaa") == "150"
    assert sdvplot.resolve(365, "ncaa_baseball", id_system="ncaa") == "85"
    assert sdvplot.resolve(365, "ncaa_softball", id_system="ncaa") == "497"
    # WNBA Stats team ids and tricodes: the Aces' franchise id (Utah in 2002, under another ESPN id) and LVA
    assert sdvplot.resolve([1611661319, "LVA"], "wnba", id_system="nba_api") == ["17", "17"]
    assert sdvplot.resolve([1611661319, "LVA"], "wnba") == ["17", "17"]


def test_auto_never_reads_a_number_as_an_ncaa_id():
    # ESPN's 513 is Dakota Wesleyan, outside the index; the NCAA's 513 is Notre Dame (87)
    with pytest.warns(
        sdvplot.SdvplotWarning, match=r"'513' \(unknown\); if they are NCAA ids, pass id_system=\"ncaa\""
    ):
        assert sdvplot.resolve(["513", "87"], "mbb") == [None, "87"]
    assert sdvplot.resolve("513", "mbb", id_system="ncaa") == "87"
    with pytest.raises(sdvplot.UnresolvedTeamError, match='id_system="ncaa"'):
        sdvplot.resolve("513", "wbb", strict=True)
    with pytest.warns(sdvplot.SdvplotWarning) as caught:
        assert sdvplot.resolve("nobody", "mbb") is None
    assert "NCAA" not in str(caught[0].message)


def test_team_alias_ids():
    # data-raw/provider_ids.csv, from sdv-reference-data's {league}_team_aliases (the {league}_groups releases): one
    # alias per id and window
    systems = ["fox", "yahoo", "cbs", "sports247", "on3", "kenpom", "torvik"]
    counts = dict(
        _index.alias_table()
        .filter(pl.col("id_system").is_in(systems))
        .group_by(pl.concat_str("league", "id_system", separator="/"))
        .len()
        .iter_rows()
    )
    assert counts == {
        "nfl/fox": 32, "nfl/yahoo": 32, "nfl/cbs": 32,
        "cfb/fox": 963, "cfb/yahoo": 1390, "cfb/cbs": 312, "cfb/sports247": 532, "cfb/on3": 151,
        "nba/fox": 31, "nba/yahoo": 30, "nba/cbs": 30,
        "wnba/fox": 15, "wnba/yahoo": 15,
        "mbb/fox": 397, "mbb/yahoo": 1015, "mbb/sports247": 730, "mbb/on3": 344, "mbb/kenpom": 393, "mbb/torvik": 375,
        "wbb/fox": 374, "wbb/yahoo": 367, "wbb/sports247": 363, "wbb/on3": 342, "wbb/torvik": 361,
        "mlb/fox": 30, "mlb/yahoo": 30, "mlb/cbs": 30,
        "nhl/fox": 32, "nhl/yahoo": 32, "nhl/cbs": 32,
    }  # fmt: skip
    # Fox 25 is Ohio State; under "auto" 25 stays ESPN's California, as Fox / CBS / 247 / On3 are explicit-only
    assert sdvplot.resolve("25", "cfb") == "25"
    assert sdvplot.resolve("25", "cfb", id_system="fox") == "194"
    # one Yahoo id per league resolves under "auto" (dotted: no other system's)
    yahoo = {"nfl": ("nfl.t.1", "1"), "cfb": ("ncaaf.t.1", "228"), "nba": ("nba.t.1", "1"),
             "wnba": ("wnba.t.10", "3"), "mbb": ("ncaab.t.10", "2016"), "wbb": ("ncaaw.t.10", "2016"),
             "mlb": ("mlb.t.1", "1"), "nhl": ("nhl.t.1", "1")}  # fmt: skip
    for league, (value, team) in yahoo.items():
        assert sdvplot.resolve(value, league) == team, league
    assert sdvplot.resolve("Boston College", "mbb", id_system="kenpom") == "103"


@pytest.mark.skipif(os.environ.get("SDVPLOT_LIVE_TESTS") != "1", reason="network: set SDVPLOT_LIVE_TESTS=1")
def test_live_readme_logo_examples(tmp_path, monkeypatch):
    from sdvplot import _manifest

    monkeypatch.setenv("SDVPLOT_CACHE_DIR", str(tmp_path))
    _manifest._read.cache_clear()
    oak = sdvplot.marks("OAK", "nfl", season=2010)  # the README's "Oakland-era mark"
    assert sdvplot.logo_url("OAK", "nfl", season=2010) == oak.filter(oak["entity_id"] == "OAK")["archive_url"][0]
    assert max(sdvplot.logo_image("LV", "nfl", size=128).size) == 128


def test_wnba_san_antonio_codes_carry_their_own_eras():  # M6: sdvplotR's Silver Stars / Stars eras
    a = _index.alias_table().filter(
        (pl.col("league") == "wnba")
        & pl.col("id_system").is_in(["espn_abbr", "mark"])
        & pl.col("value").is_in(["SAS", "SA", "espn:SAS", "espn:SA"])
    )
    assert sorted(a.select("value", "team_id", "valid_from", "valid_to").rows()) == [
        ("SA", "17", 2014, 2017),
        ("SAS", "17", 2003, 2013),
        ("espn:SA", "17", 2014, 2017),
        ("espn:SAS", "17", 2003, 2013),
    ]


def test_nhl_stats_ids_answer_only_when_named():  # R49: NHL ids 1-28 are other teams' ESPN ids
    with pytest.warns(sdvplot.SdvplotWarning, match="'24'"):
        assert sdvplot.resolve(24, "nhl") is None  # ESPN 24, the inactive Coyotes: never Anaheim (NHL id 24)
    with pytest.warns(sdvplot.SdvplotWarning):
        assert sdvplot.resolve([1, 6, 52, 55], "nhl") == ["1", "6", None, None]  # ESPN ids, as before R43
    assert sdvplot.resolve(1, "nhl", id_system="nhl_id") == "11"  # NHL id 1: the Devils
    assert sdvplot.resolve([1, 6, 52, 55], "nhl", id_system="nhl_id") == ["11", "1", "28", "124292"]
    assert sdvplot.resolve("NJD", "nhl") == "11"  # tri-codes stay under auto


# The NHL stats API files the original Jets (team 33, WIN, 1979-80 to 1995-96) under today's Jets' franchise. The team
# that played those seasons became the Coyotes (1996) and its line is Utah's, as sdvplotR's resolve_historical_abbr()
# says; today's Jets are the relocated Thrashers (2011-12 on). Seasons are the year they end, as everywhere in the index.
@pytest.mark.parametrize(
    ("value", "id_system", "season", "team"),
    [
        ("WIN", "auto", 1980, "129764"),  # the original Jets' first season: Utah's line
        ("WIN", "auto", 1990, "129764"),
        ("WIN", "auto", 1996, "129764"),  # their last
        ("WIN", "auto", 2012, "28"),  # today's Jets' first season
        ("WIN", "auto", 2015, "28"),
        ("WIN", "auto", None, "28"),  # no season: the code's current holder (the KCA / WAS rule)
        ("WPG", "auto", 1990, "28"),  # today's code is never the original Jets'
        ("33", "nhl_id", 1990, "129764"),  # the NHL's team id for the original Jets, dated the same way
        ("33", "nhl_id", 2015, "28"),
        ("33", "nhl_id", None, "28"),
    ],
)
def test_the_original_winnipeg_jets_resolve_by_season(value, id_system, season, team):
    assert sdvplot.resolve(value, "nhl", season=season, id_system=id_system) == team


def test_the_original_jets_marks_reach_utah_over_their_seasons():  # the archive's nhl:33 logos, 1980-1996
    from sdvplot._marks import select_mark

    m = _index.alias_table().filter((pl.col("id_system") == "mark") & (pl.col("value") == "nhl:33"))
    assert m.select("team_id", "valid_from", "valid_to").rows() == [("129764", 1980, 1996)]
    assert select_mark("WIN", "nhl", 1985)["entity_id"] == "33"
    assert select_mark("WPG", "nhl", 2020)["entity_id"] != "33"


@pytest.mark.parametrize("value", ["UTRGV", "TEXAS-RIO GRANDE VALLEY", "UT Rio Grande Valley", "RGV"])
def test_utrgv_resolves_in_college_football(value):  # ESPN's cfb teams list omits 292; its per-team endpoint says RGV
    assert sdvplot.resolve(value, "cfb") == "292"


def test_coyotes_marks_reach_utah_with_their_own_ranges():  # R50
    m = _index.alias_table().filter((pl.col("id_system") == "mark") & pl.col("value").is_in(["nhl:27", "nhl:53"]))
    assert sorted(m.select("value", "team_id", "valid_from", "valid_to").rows()) == [
        ("nhl:27", "129764", None, None),
        ("nhl:53", "129764", None, None),
    ]


@pytest.mark.parametrize(
    ("league", "codes", "ids"),
    [
        ("ncaa_baseball", ["NCSU", "MIZ", "UCR", "KENN"], ["95", "91", "67", "307"]),
        ("ncaa_softball", ["AF", "UPST", "WGA", "QUC"], ["567", "807", "129696", "1254"]),
    ],
)
def test_espn_college_abbreviations_from_the_team_endpoint(league, codes, ids):  # the teams list says NCST, MIZZ, ...
    assert sdvplot.resolve(codes, league) == ids


def test_espn_team_endpoint_abbreviations_never_name_another_team():
    """Every abbreviation of data-raw/espn_abbrs.csv resolves to its team, or to the team ESPN's teams list gives it
    (the per-team endpoint calls LSU Alexandria "LSU"), or to None where ESPN gives it to several teams."""
    raw = pl.read_csv(Path(__file__).parents[1] / "data-raw" / "espn_abbrs.csv", infer_schema_length=0)
    listed = pl.read_csv(Path(__file__).parents[1] / "data-raw" / "espn_teams.csv", infer_schema_length=0)
    for (league,), rows in raw.group_by("league"):
        holder = {
            (r["abbreviation"] or "").upper(): r["team_id"]
            for r in listed.filter(pl.col("league") == league).iter_rows(named=True)
        }
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", sdvplot.SdvplotWarning)
            got = sdvplot.resolve(rows["abbreviation"], league)
        for r, g in zip(rows.iter_rows(named=True), got, strict=True):
            assert g in (r["team_id"], holder.get(r["abbreviation"].upper()), None), (league, r, g)


@pytest.mark.parametrize(
    ("league", "code", "season", "team"),
    [
        ("ufl", "BIR", 2024, "126073"),  # the 2024-25 codes, from ESPN's scoreboards (its teams list is 2026's)
        ("ufl", "ARL", 2025, "112647"),
        ("ufl", "MEM", 2024, "129043"),
        ("ufl", "MIC", 2025, "125957"),
        ("ufl", "SA", 2024, "126746"),
        ("ufl", "HOU", 2024, "126075"),
        ("ufl", "Houston Roughnecks", 2025, "126075"),
        ("xfl", "DC", 2020, "112646"),
        ("xfl", "DAL", 2020, "112647"),
        ("xfl", "ARL", 2023, "112647"),
        ("xfl", "HOU", 2023, "112648"),
        ("xfl", "LA", 2020, "112649"),
        ("xfl", "NY", 2020, "112650"),
        ("xfl", "STL", 2023, "112651"),
        ("xfl", "SEA", 2020, "112652"),
        ("xfl", "TB", 2020, "112653"),
        ("xfl", "SA", 2023, "126746"),
        ("xfl", "VGS", 2023, "126747"),
        ("xfl", "ORL", 2023, "126748"),
    ],
)
def test_ufl_and_xfl_season_codes(league, code, season, team):
    assert sdvplot.resolve(code, league, season=season) == team


def test_ufl_season_codes_carry_their_seasons():
    a = _index.alias_table().filter(
        (pl.col("league") == "ufl") & (pl.col("id_system") == "espn_abbr") & (pl.col("value") == "ARL")
    )
    assert a.select("team_id", "valid_from", "valid_to").rows() == [("112647", 2024, 2025)]


def test_utah_marks_split_at_the_mammoth():  # NHL seasons are end years: 2025 is 2024-25
    a = _index.alias_table().filter(
        (pl.col("league") == "nhl") & (pl.col("id_system") == "mark") & pl.col("value").is_in(["nhl:59", "nhl:68"])
    )
    assert sorted(a.select("value", "team_id", "valid_from", "valid_to").rows()) == [
        ("nhl:59", "129764", None, None),  # the Utah Hockey Club's marks keep the archive's 2025-2025
        ("nhl:68", "129764", 2026, None),  # the Utah Mammoth's start in 2025-26, not 2024-25 as the NHL dates them
    ]


@pytest.mark.skipif(os.environ.get("SDVPLOT_LIVE_TESTS") != "1", reason="network: set SDVPLOT_LIVE_TESTS=1")
def test_live_utah_logo_by_season(tmp_path, monkeypatch):
    from sdvplot import _manifest
    from sdvplot._marks import select_mark

    monkeypatch.setenv("SDVPLOT_CACHE_DIR", str(tmp_path))
    _manifest._read.cache_clear()
    for variant in ("default", "dark"):
        assert select_mark("UTA", "nhl", 2025, variant)["entity_id"] == "59"  # the Utah Hockey Club, 2024-25
        assert select_mark("UTA", "nhl", 2026, variant)["entity_id"] == "68"  # the Utah Mammoth, 2025-26 on


def test_womens_college_hockey_ids_espn_game_data_uses():  # ESPN scoreboards use ids its teams list lacks
    assert sdvplot.resolve(["24059", 24059, "2364"], "ncaa_whockey") == ["2364"] * 3  # Minnesota State's second id
    assert sdvplot.resolve(["48", "DEL", "Delaware Blue Hens"], "ncaa_whockey") == ["48"] * 3
    delaware = sdvplot.teams("ncaa_whockey").filter(pl.col("team_id") == "48").row(0, named=True)
    assert (delaware["name"], delaware["abbr"]) == ("Delaware Blue Hens", "DEL")
    assert sdvplot.logo_url("48", "ncaa_whockey").endswith(".png")  # ESPN's ncaa/500/48.png, captured 2026-11


def test_mens_college_hockey_ids_espn_game_data_uses():  # SUNY Morrisville and Maryville play listed teams
    assert sdvplot.resolve(["126813", "132633"], "ncaa_mhockey") == ["126813", "132633"]
    assert sdvplot.resolve("Maryville (Mo) Saints", "ncaa_mhockey") == "132633"
    assert sdvplot.resolve("SUNY Morrisville Mustangs", "ncaa_mhockey") == "126813"
    for team in ("126813", "132633"):  # NCAA.com SVGs (morrisville-st, maryville-mo), captured 2026-11
        assert sdvplot.logo_url(team, "ncaa_mhockey").endswith(".svg")


# Team colors by source, measured on the October 2026 snapshots: (published, i.e. nflverse or ESPN; logo-derived) per
# league. A refresh that loses a source's rows fails here.
COLOR_FLOORS = {
    "aaf": (0, 8), "ahl": (0, 61), "cfb": (383, 304), "cricket": (0, 111), "echl": (0, 59), "mbb": (356, 10),
    "milb": (0, 286), "mlb": (30, 0), "nba": (30, 0), "nbagl": (29, 3), "ncaa_baseball": (370, 44),
    "ncaa_mhockey": (53, 55), "ncaa_softball": (358, 57), "ncaa_whockey": (30, 18), "nfl": (32, 0), "nhl": (32, 0),
    "ohl": (0, 27), "phf": (0, 8), "pwhl": (0, 12), "qmjhl": (0, 26), "soccer": (2125, 506), "ufl": (11, 0),
    "usfl": (0, 9), "ushl": (0, 17), "wbb": (354, 10), "whl": (0, 23), "wnba": (15, 0), "xfl": (7, 4),
    # the leagues of the 2026-11-03 capture (published: ESPN or OpenF1)
    "ajhl": (0, 17), "bchl": (0, 23), "cchl": (0, 13), "cebl": (0, 15), "cfl": (0, 9), "chl": (0, 41), "easl": (0, 12),
    "f1": (14, 17), "fiba": (24, 6), "gojhl": (0, 45), "iihf": (0, 16), "kijhl": (0, 23), "lba": (0, 24), "mhl": (0, 13),
    "mjhl": (0, 19), "nbl": (10, 0), "nojhl": (0, 27), "ojhl": (0, 28), "sjhl": (0, 13), "sphl": (0, 16),
    "vijhl": (0, 12),
    # the ESPN leagues of the 2026-12-23 capture: NRL has no ESPN colors
    "afl": (18, 0), "ncaa_fieldhockey": (80, 4), "ncaa_mlacrosse": (72, 5), "ncaa_mvolleyball": (40, 15),
    "ncaa_mwaterpolo": (7, 1), "ncaa_wlacrosse": (128, 6), "ncaa_wvolleyball": (330, 17), "ncaa_wwaterpolo": (8, 1),
    "nll": (14, 0), "nrl": (0, 19), "pll": (8, 12), "rugby": (65, 70), "tgl": (7, 0), "wtgl": (5, 0),
}  # fmt: skip


def test_colors_are_hex_and_a_secondary_is_a_second_color():
    t = sdvplot.teams()
    assert set(t["color_source"]) == {"nflverse", "espn", "openf1", "logo"}  # every team: a source has colors
    assert t["color_primary"].str.contains(r"^#[0-9a-f]{6}$").all()
    assert t["color_secondary"].drop_nulls().str.contains(r"^#[0-9a-f]{6}$").all()
    assert t.filter(pl.col("color_secondary") == pl.col("color_primary")).height == 0


@pytest.mark.parametrize("league", sorted(COLOR_FLOORS))
def test_color_coverage_per_league(league):
    published, logo = COLOR_FLOORS[league]
    source = sdvplot.teams(league)["color_source"]
    assert source.is_in(["nflverse", "espn", "openf1"]).sum() >= published
    assert (source != "fallback").sum() >= published + logo


def test_a_fallback_color_only_where_no_source_has_one():
    # every team has a source: SUNY Morrisville and Maryville (Mo), scoreboard-only until the 2026-11 capture, now
    # have NCAA.com logos
    fallback = sdvplot.teams().filter(pl.col("color_source") == "fallback")
    assert fallback.select("league", "team_id").rows() == []


@pytest.mark.parametrize(
    ("league", "team", "colors"),
    [
        ("soccer", "10", ("#c60000", "#000000", "espn")),  # Huracán, from ESPN's per-team endpoint
        ("ncaa_mhockey", "103", ("#8c2232", "#dbcca6", "espn")),  # Boston College: its school id in basketball
        ("ncaa_baseball", "102", ("#ce0e2d", "#ffffff", "espn")),  # Rutgers: baseball's list says black; by name
        ("soccer", "10207", ("#c92639", "#cda922", "logo")),  # Al Ahly: ESPN's stand-in black and red
        ("cfb", "2097", ("#ff4713", "#2e1811", "logo")),  # Campbell: ESPN's black alone in every sport
        ("ohl", "7", ("#fcb721", "#1e242f", "logo")),  # Barrie Colts: HockeyTech publishes no colors
    ],
)
def test_colors_by_source(league, team, colors):
    row = sdvplot.teams(league).filter(pl.col("team_id") == team)
    assert row.select("color_primary", "color_secondary", "color_source").row(0) == colors


def test_espn_colors_from_another_sport_come_only_from_school_keyed_leagues():
    # college baseball and softball number their own teams: an id there is not the school's id in football
    ec = pl.read_csv(Path(__file__).parents[1] / "data-raw" / "espn_colors.csv", infer_schema_length=0)
    cross = ec.filter(pl.col("league") != pl.col("espn_league"))
    school = {"cfb", "mbb", "wbb", "ncaa_mhockey", "ncaa_whockey", "ncaa_mlacrosse", "ncaa_wlacrosse",
              "ncaa_mvolleyball", "ncaa_wvolleyball", "ncaa_fieldhockey", "ncaa_mwaterpolo", "ncaa_wwaterpolo"}  # fmt: skip
    assert cross.height > 0 and set(cross["league"]) <= school and set(cross["espn_league"]) <= school


def test_logo_colors_agree_with_published_ones_where_both_exist():
    """The logo method, measured where a team also has published colors: its primary is within RGB distance 60 of
    one of them for 68% of 5,019 teams, and 94% of the 139 in the five big leagues (ESPN's small-college and soccer
    colors are often a shade the logo does not use). Rugby union is measured apart: ESPN gives its teams one coarse
    web-safe shade each (Leinster #0000ff, Harlequins #cccccc), which says nothing about the logo method."""
    logo = pl.read_csv(Path(__file__).parents[1] / "data-raw" / "logo_colors.csv", infer_schema_length=0)
    both = (
        sdvplot.teams().filter(pl.col("color_source").is_in(["nflverse", "espn"])).join(logo, on=["league", "team_id"])
    )
    rugby = both.filter(pl.col("league") == "rugby")
    assert rugby["color_primary"].str.contains(r"^#(00|33|66|99|cc|ff){3}$").mean() > 0.95
    both = both.filter(pl.col("league") != "rugby")

    def rgb(c):
        return [int(c[i : i + 2], 16) for i in (1, 3, 5)]

    def near(a, b):
        return b is not None and sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b), strict=True)) < 60**2

    ok = pl.Series([near(r["primary"], r["color_primary"]) or near(r["primary"], r["color_secondary"])
                    for r in both.iter_rows(named=True)])  # fmt: skip
    big = both["league"].is_in(["nfl", "nba", "mlb", "nhl", "wnba"])
    assert both.height >= 4200 and ok.mean() >= 0.67 and ok.filter(big).mean() >= 0.94


def test_team_colors_and_palette_read_nhl_stats_ids_when_named():  # S11: once wrong colors, silently
    devils_bruins_leafs = sdvplot.team_colors("nhl", ["NJD", "BOS", "TOR"])
    assert sdvplot.team_colors("nhl", [1, 6, 10], id_system="nhl_id") == devils_bruins_leafs
    assert sdvplot.palette("nhl", [1, 6, 10], id_system="nhl_id") == dict(
        zip([1, 6, 10], devils_bruins_leafs, strict=True)
    )
    assert sdvplot.team_colors("nhl", [1, 6, 10]) != devils_bruins_leafs  # "auto" reads them as ESPN ids


def test_the_plotnine_scales_and_pygal_style_read_nhl_stats_ids_when_named():  # re-audit F1
    pytest.importorskip("plotnine")
    pytest.importorskip("pygal")
    from sdvplot.plotnine import scale_color_sdv, scale_fill_sdv
    from sdvplot.pygal import team_style

    devils_bruins_leafs = sdvplot.team_colors("nhl", ["NJD", "BOS", "TOR"])
    ids = ["1", "6", "10"]
    for scale in (scale_color_sdv, scale_fill_sdv):
        assert scale("nhl", id_system="nhl_id").map(ids, limits=ids) == devils_bruins_leafs
        with pytest.raises(TypeError):  # which is keyword-only, as in palette() and team_colors()
            scale("nhl", "secondary")
    assert list(team_style(ids, league="nhl", id_system="nhl_id").colors[:3]) == devils_bruins_leafs
    with pytest.raises(sdvplot.UnresolvedTeamError):
        team_style(["NOPE"], league="nhl", strict=True)


def test_merge_stack_keeps_missouris_gold_readable_as_sdvplotr_does():  # sdvplotR #55's test, on the shipped index
    pytest.importorskip("great_tables")
    from great_tables import GT

    from sdvplot._contrast import contrast
    from sdvplot.great_tables import gt_merge_stack_team_color, gt_theme_midnight, gt_theme_terminal

    def inks(gt):
        return re.findall(r"font-weight:bold;color:(#[0-9a-fA-F]{6});font-size:12px", gt.as_raw_html())

    df = pl.DataFrame({"team": ["MIZ", "WVU"], "mascot": ["Tigers", "Mountaineers"]})
    # Missouri's gold primary measures 1.8:1 on white; its black secondary passes
    light = inks(gt_merge_stack_team_color(GT(df), "team", "mascot", "team", league="cfb"))
    assert light[0] == sdvplot.team_colors("cfb", "MIZ", which="secondary") == "#000000"
    assert light[1] == sdvplot.team_colors("cfb", "WVU", which="secondary") == "#002855"
    # on a dark table the golds pass and stay
    dark = gt_merge_stack_team_color(GT(df), "team", "mascot", "team", league="cfb", background="#1e1e1e")
    assert inks(dark) == ["#f1b82d", "#eaaa00"] == sdvplot.team_colors("cfb", ["MIZ", "WVU"])
    # a theme applied first sets the background the ink is checked against
    for theme in (gt_theme_midnight, gt_theme_terminal):
        tbl = theme(GT(df))
        bg = str(tbl._options.table_background_color.value)
        got = inks(gt_merge_stack_team_color(tbl, "team", "mascot", "team", league="cfb"))
        assert got == ["#f1b82d", "#eaaa00"] and all(contrast(i, bg) >= 4.5 for i in got)


RAW = Path(__file__).parents[1] / "data-raw"


# Share of each college league's teams with a conference (sdv-reference-data's ESPN-keyed groups): the ESPN lists
# also hold non-D-I and defunct programs, which stay null. Set from the 2026-11-02 build (0.775 / 0.766 / 0.582 / 0.979)
CONFERENCE_FLOORS = {"ncaa_baseball": 0.75, "ncaa_softball": 0.75, "ncaa_mhockey": 0.55, "ncaa_whockey": 0.95}


@pytest.mark.parametrize("league", sorted(CONFERENCE_FLOORS))
def test_college_teams_carry_their_conference(league):  # plan gap (c): baseball, softball, college hockey
    teams = sdvplot.teams(league)
    assert teams["conference"].is_not_null().mean() >= CONFERENCE_FLOORS[league]
    assert (teams["conference_id"].is_null() == teams["conference"].is_null()).all()
    rows = sdvplot.teams(league, include_conferences=True).filter(pl.col("program") == "conference")
    unrowed = set(teams["conference_id"].drop_nulls()) - set(rows["conference_id"].drop_nulls())
    assert sorted(unrowed) == []  # every conference a team carries has a row (the hockey-only ones since 2026-11)


# The conference and league rows (sdvplotR's include_conferences, parity audit gap #2): sdvplotR's 89 college
# conferences, the AFC, NFC and NFL, then the pro leagues, their conferences, the NHL's division marks, the NCAA's, and
# the college baseball, softball and men's hockey conferences that reuse an mbb / wbb mark; the NHL's Eastern and
# Western Conference Final marks; cfb's D-II / D-III conferences (Wayback-pinned site logos), five of which baseball
# and softball reuse; the hockey-only conferences (Wayback-pinned site logos); the CFL; the December 2026 leagues and F1
COUNTS = [("aaf", 1), ("afl", 1), ("cfb", 70), ("cfl", 1), ("f1", 1), ("mbb", 33), ("mlb", 3), ("nba", 3),
          ("ncaa_baseball", 34), ("ncaa_mhockey", 9), ("ncaa_softball", 37), ("ncaa_whockey", 6), ("nfl", 3),
          ("nhl", 11), ("nll", 1), ("nrl", 1), ("pll", 1), ("tgl", 1), ("wbb", 33), ("wnba", 3), ("wtgl", 1)]  # fmt: skip


def test_conference_rows_are_sdvplotrs_opt_in_and_never_teams():
    everything = sdvplot.teams(include_conferences=True)
    conf = everything.filter(pl.col("program").is_in(_index.NON_TEAM))
    assert conf.group_by("league").len().sort("league").rows() == COUNTS and conf.height == 254
    assert set(conf["program"]) == {
        "conference",
        "league",
    }  # a division mark's row is a "conference" one
    leagues = conf.filter(pl.col("program") == "league").select("league", "abbr").sort("league").rows()
    assert leagues == [("aaf", "AAF"), ("afl", "AFL"), ("cfb", "NCAA"), ("cfl", "CFL"), ("f1", "F1"), ("mbb", "NCAA"),
                       ("mlb", "MLB"), ("nba", "NBA"), ("ncaa_baseball", "NCAA"), ("ncaa_mhockey", "NCAA"),
                       ("ncaa_softball", "NCAA"), ("ncaa_whockey", "NCAA"), ("nfl", "NFL"), ("nhl", "NHL"),
                       ("nll", "NLL"), ("nrl", "NRL"), ("pll", "PLL"), ("tgl", "TGL"), ("wbb", "NCAA"),
                       ("wnba", "WNBA"), ("wtgl", "WTGL")]  # fmt: skip
    assert sdvplot.teams().height + conf.height == everything.height and sdvplot.teams("cfb").height == 688
    assert not sdvplot.teams()["program"].is_in(_index.NON_TEAM).any()
    # the id is the row's key (the short name), never a team id; a team's conference_id is its conference row's
    assert conf["team_id"].str.contains(r"^[0-9]+$").sum() == 0 and (conf["team_id"] == conf["abbr"]).all()
    sec = conf.filter((pl.col("league") == "cfb") & (pl.col("abbr") == "SEC")).row(0, named=True)
    assert sec["conference_id"] == "cfb:sec" and sec["conference"] == "Southeastern Conference"
    assert sdvplot.teams("cfb").filter(pl.col("conference_id") == "cfb:sec").height == 16
    al = conf.filter((pl.col("league") == "mlb") & (pl.col("abbr") == "AL")).row(0, named=True)
    assert al["conference_id"] == "mlb:al" and sdvplot.teams("mlb").filter(pl.col("conference_id") == "mlb:al").height
    no_slug = conf.filter((pl.col("program") == "conference") & pl.col("conference_id").is_null())
    # the WAC is retired (ESPN: UAC now); no cfb team plays in the CNE; the NHL's division marks join no team row
    assert no_slug.select("league", "abbr").sort("league", "abbr").rows() == [
        ("cfb", "CNE"), ("cfb", "WAC"), ("mbb", "WAC"), ("nhl", "Atlantic"), ("nhl", "Central"), ("nhl", "HGS"),
        ("nhl", "MAT"), ("nhl", "MCD"), ("nhl", "MKN"), ("nhl", "Metropolitan"), ("nhl", "Pacific"), ("wbb", "WAC"),
    ]  # fmt: skip
    # opt-in everywhere: the only aliases are "mark" and "conference" ones (id systems resolve() never reads), so no
    # resolution and no palette key; cfb's MAC is still Macalester
    ca = _index.alias_table().join(conf.select("league", "team_id"), on=["league", "team_id"], how="semi")
    assert set(ca["id_system"]) == {"mark", "conference"}
    marks = ca.filter(pl.col("id_system") == "mark")
    assert (
        marks.height == 290 and marks.select("league", "team_id").unique().height == conf.height
    )  # MLB: 2; +32 cfbplotr
    with pytest.warns(sdvplot.SdvplotWarning, match="'SEC'"):
        assert sdvplot.resolve("SEC", "cfb") is None
    assert sdvplot.resolve("MAC", "cfb") == "2359" and "SEC" not in sdvplot.palette("cfb")
    assert set(everything["color_source"]) == {
        "nflverse",
        "espn",
        "openf1",
        "logo",
        "cbbplotR",
        "fallback",
    }
    assert everything["color_primary"].str.contains(r"^#[0-9a-f]{6}$").all()
    assert everything.filter(pl.col("color_secondary") == pl.col("color_primary")).height == 0


def test_conference_colors_are_the_curated_cbbplotr_values():  # sdvplotR's logo_ref values, frozen in the curated file
    r = pl.read_csv(RAW / "curated" / "non_team_rows.csv", infer_schema_length=0).select(
        "league", "team_id", pl.col("program").alias("r_type"),
        pl.col("color_primary").str.to_lowercase().alias("r1"), pl.col("color_secondary").str.to_lowercase().alias("r2"),
    ).unique()  # fmt: skip
    conf = sdvplot.teams(include_conferences=True).filter(pl.col("program").is_in(_index.NON_TEAM))
    j = conf.join(r, on=["league", "team_id"], how="inner")
    assert j.height == conf.height == 254 and (j["program"] == j["r_type"]).all()
    colored = j.filter(pl.col("r1").is_not_null())
    assert colored.height == 147 and (colored["color_source"] == "cbbplotR").all()
    assert (colored["color_primary"] == colored["r1"]).all()
    assert (colored["color_secondary"] == colored.select(pl.when(pl.col("r2") != pl.col("r1")).then("r2"))["r2"]).all()
    none = j.filter(pl.col("r1").is_null())  # the AFC, NFC, NFL, the independents, the MVFC, the Pioneer, the new rows
    assert (
        none.height == 107 and (none["color_source"] == "fallback").all() and none["color_primary"].is_not_null().all()
    )


def test_conference_mark_aliases_name_the_manifests_own_rows():
    conf = sdvplot.teams(include_conferences=True).filter(pl.col("program").is_in(_index.NON_TEAM))
    ca = _index.alias_table().filter(pl.col("id_system") == "mark")
    ca = ca.join(conf.select("league", "team_id"), on=["league", "team_id"], how="semi")
    keys = ca.group_by(pl.concat_str("league", "team_id", separator="/").alias("k")).agg(pl.col("value").sort())
    key = dict(keys.rows())
    assert len(key) == 254
    # ESPN files one conference logo under each league with its own group id; the row names its own league's
    assert (key["cfb/SEC"], key["mbb/SEC"], key["wbb/SEC"]) == (["conference:cfb:cfbplotr-legacy:8", "conference:cfb:espn:8"], ["conference:mbb:espn:23"], ["conference:wbb:espn:23"])  # fmt: skip
    assert (
        key["cfb/WAC"] == key["mbb/WAC"] == ["conference:ncaa:cfbplotr-legacy:wac", "conference:ncaa:espn:wac"]
    )  # filed once, under "ncaa"
    assert (key["nfl/AFC"], key["nfl/NFL"]) == (
        ["conference:nfl:espn:AFC"],
        ["league:nfl:espn:NFL"],
    )
    assert key["mlb/MLB"] == ["league:mlb:espn:MLB", "league:mlb:mlbstatic:1"]
    assert key["nhl/NHL"] == ["league:nhl:espn:NHL", "league:nhl:nhl:99"]
    assert key["nba/East"] == ["conference:nba:espn:East"] and key["wnba/East"] == ["conference:wnba:espn:East"]
    assert key["nhl/Metropolitan"] == ["division:nhl:nhl:88"]
    assert key["ncaa_softball/NCAA"] == key["cfb/NCAA"] == ["league:ncaa:cfbplotr-legacy:NCAA", "league:ncaa:espn:NCAA"]
    assert ca["value"].str.contains(r"^(conference|league|division):[a-z0-9_]+:[a-z.-]+:").all()  # cfbplotr-legacy too
    # the 2024 All-Star Game's captains' teams (the NHL files them as division marks 7801-7804) are dated 2024
    dated = ca.filter(pl.col("valid_from").is_not_null() | pl.col("valid_to").is_not_null())
    assert sorted(dated.select("team_id", "valid_from", "valid_to").rows()) == [
        (t, 2024, 2024) for t in ("HGS", "MAT", "MCD", "MKN")
    ]


def test_every_conference_and_league_row_draws_a_mark():
    # every row has a mark the archive holds (data-raw/manifest_conferences.csv: the CDN manifest's non-team rows), and
    # the mark functions reach the row by its own key; only cfb's MAC needs id_system="team_id" (Macalester's code)
    conf = sdvplot.teams(include_conferences=True).filter(pl.col("program").is_in(_index.NON_TEAM))
    m = pl.read_csv(RAW / "manifest_conferences.csv", infer_schema_length=0)
    archived = m.select(pl.concat_str("level", "league", "source", "entity_id", separator=":"))["level"].to_list()
    ca = _index.alias_table().filter(pl.col("id_system") == "mark")
    ca = ca.join(conf.select("league", "team_id"), on=["league", "team_id"], how="semi")
    drawn = ca.filter(pl.col("value").is_in(archived)).select("league", "team_id").unique()
    assert conf.join(drawn, on=["league", "team_id"], how="anti").select("league", "team_id").rows() == []
    rows = conf.select("league", "team_id").rows()
    assert [(lg, t) for lg, t in rows if resolve_marks(t, lg, id_system="team_id") != t] == []
    assert [(lg, t) for lg, t in rows if resolve_marks(t, lg) != t] == [("cfb", "MAC")]


def test_sdvplotr_conference_keys_reach_their_rows_for_marks_only():
    # sdvplotR's abbr_mapping keys whose canon is a conference or league row: 367 (cfb 116, mbb 125, wbb 120, nfl 6),
    # less each row's own key and its case variants, and none names two rows of a league; plus each marked row's full
    # name and the conference names its league's teams carry (conference_name_aliases), and the curated keys
    # (data-raw/curated/conference_aliases.csv: cfb's "Big South")
    ca = _index.alias_table().filter(pl.col("id_system") == "conference")
    assert ca.group_by("league").len().sort("league").rows() == [
        ("aaf", 1), ("afl", 1), ("cfb", 156), ("cfl", 1), ("f1", 1), ("mbb", 94), ("mlb", 3), ("nba", 3),
        ("ncaa_baseball", 36), ("ncaa_mhockey", 10), ("ncaa_softball", 39), ("ncaa_whockey", 7), ("nfl", 3),
        ("nhl", 11), ("nll", 1), ("nrl", 1), ("pll", 1), ("wbb", 89), ("wnba", 3),  # TGL and WTGL: the name is the key
    ]  # fmt: skip
    # a team's conference value draws its conference's logo in every college league that has one
    for league in ("ncaa_baseball", "ncaa_softball", "ncaa_mhockey", "ncaa_whockey"):
        carried = set(_index.team_table().filter(pl.col("league") == league)["conference"].drop_nulls())
        assert [c for c in carried if resolve_marks(c, league) is None] == [], league
    pairs = [("Southeastern Conference", "SEC", "cfb"), ("B1G", "Big Ten", "cfb"), ("B10", "Big Ten", "mbb"),
             ("Pac-10", "Pac-12", "wbb"), ("American Football Conference", "AFC", "nfl"),
             ("National Football League", "NFL", "nfl")]  # fmt: skip
    for key, row, league in pairs:
        assert resolve_marks(key, league) == resolve_marks(row, league) == row, (key, league)
        with pytest.warns(sdvplot.SdvplotWarning, match="did not resolve"):
            assert sdvplot.resolve(key, league) is None
    # a team's code stays the team's, for resolve() and for the mark functions; the conference's long name is the
    # conference's (it resolved to Macalester through sdvplotR's MAC canon before)
    assert sdvplot.resolve("MAC", "cfb") == resolve_marks("MAC", "cfb") == "2359"
    assert resolve_marks("Mid-American Conference", "cfb") == "MAC"
    with pytest.warns(sdvplot.SdvplotWarning, match="did not resolve"):
        assert sdvplot.resolve("Mid-American Conference", "cfb") is None
    with pytest.raises(ValueError, match="unknown id_system 'conference'"):
        sdvplot.resolve("B10", "mbb", id_system="conference")
    assert all(tid in sdvplot.teams("mbb")["team_id"] for tid, _ in sdvplot.suggest("Big Ten Conferenc", "mbb"))


@pytest.mark.parametrize(
    ("league", "code", "team"),
    [("mbb", "LIN", "2815"), ("mbb", "QUC", "2511"), ("mbb", "SFPA", "2598"), ("mbb", "USI", "88"),
     ("wbb", "MERC", "2385"), ("wbb", "SFPA", "2598")],
)  # fmt: skip
def test_core_api_abbreviations_of_the_teams_espns_lists_omit(league, code, team):
    assert sdvplot.resolve(code, league) == team
    assert sdvplot.teams(league).filter(pl.col("team_id") == team)["abbr"].item() == code  # sdvplotR shows it


def test_abbr_falls_back_to_the_current_espn_abbrs_code():  # the teams ESPN's lists omit; the list's code wins
    abbr = dict(sdvplot.teams().select(pl.concat_str("league", "team_id", separator="/"), "abbr").rows())
    assert (abbr["cfb/292"], abbr["ncaa_baseball/1189"]) == ("RGV", "LOR")
    assert sdvplot.teams("ncaa_baseball").filter(pl.col("team_id") == "1286")["abbr"].item() == "DEP"  # not DPU
    # NC State: the teams list and the per-team endpoint both give NCSU since the 2026-11-03 refresh
    assert sdvplot.teams("ncaa_baseball").filter(pl.col("team_id") == "95")["abbr"].item() == "NCSU"


@pytest.mark.skipif(os.environ.get("SDVPLOT_LIVE_TESTS") != "1", reason="network: set SDVPLOT_LIVE_TESTS=1")
def test_live_every_conference_row_has_an_archived_logo(tmp_path, monkeypatch):
    from sdvplot import _manifest

    monkeypatch.setenv("SDVPLOT_CACHE_DIR", str(tmp_path))
    _manifest._read.cache_clear()
    conf = sdvplot.teams(include_conferences=True).filter(pl.col("program").is_in(_index.NON_TEAM))
    urls = [sdvplot.logo_url(tid, lg, strict=True) for lg, tid in conf.select("league", "team_id").rows()]
    assert len(urls) == 254 and all(u and u.startswith(_manifest.MANIFEST_URL.rsplit("/", 2)[0]) for u in urls)
    sec = sdvplot.marks("SEC", "cfb")  # the dark variant beside the listed file
    assert set(sec["variant"]) == {"default", "dark"} and sec["level"].to_list() == ["conference"] * sec.height
    assert sdvplot.logo_url("SEC", "cfb", variant="dark") != sdvplot.logo_url("SEC", "cfb")
    assert sdvplot.logo_url("NFL", "nfl", variant="dark") != sdvplot.logo_url("NFL", "nfl")
    afc = sdvplot.marks("AFC", "nfl")  # ESPN's dark AFC file is the default one (one sha): same archive URL
    assert set(afc["variant"]) == {"default", "dark"} and afc["sha256"].n_unique() == 1
    assert sdvplot.logo_url("WAC", "wbb") == sdvplot.logo_url("WAC", "cfb")  # filed once, under "ncaa"
    assert sdvplot.resolve("MAC", "cfb") == "2359" and sdvplot.logo_url("MAC", "cfb") == sdvplot.logo_url("2359", "cfb")
    # sdvplotR's long names and other keys draw the conference's logo (id system "conference")
    assert sdvplot.logo_url("Southeastern Conference", "cfb") == sdvplot.logo_url("SEC", "cfb")
    assert sdvplot.logo_url("B10", "mbb") == sdvplot.logo_url("Big Ten", "mbb")
    assert sdvplot.logo_url("Mid-American Conference", "cfb") == sdvplot.logo_url("MAC", "cfb", id_system="team_id")


NEW_LEAGUES_2026_11 = {  # league: teams, from the archive's 2026-11-03 capture
    "sphl": 16, "chl": 41, "bchl": 23, "ajhl": 17, "sjhl": 13, "ojhl": 28, "cchl": 13, "gojhl": 45, "mhl": 13,
    "nojhl": 27, "vijhl": 12, "kijhl": 23, "mjhl": 19, "nbl": 10, "fiba": 30, "iihf": 16, "cfl": 9, "cebl": 15,
    "easl": 12, "lba": 24, "f1": 31,
}  # fmt: skip


NEW_LEAGUES_2026_12 = {  # the archive's 2026-12-15 capture; sihf holds the National League clubs only
    "tpbl": 7, "cba": 20, "plg": 8, "nl": 14, "sihf": 14, "liiga": 17, "del": 14, "icehl": 14, "eihl": 10, "metal": 9,
}  # fmt: skip


NEW_ESPN_LEAGUES_2026_12 = {  # sdv-assets' espn_more source (sdv-assets#38): the sports sportsdataverse-py added
    "afl": 18, "ncaa_fieldhockey": 84, "ncaa_mlacrosse": 77, "ncaa_mvolleyball": 55, "ncaa_mwaterpolo": 8,
    "ncaa_wlacrosse": 134, "ncaa_wvolleyball": 347, "ncaa_wwaterpolo": 9, "nll": 14, "nrl": 19, "pll": 20,
    "rugby": 135, "tgl": 7, "wtgl": 5,
}  # fmt: skip
NEW_LEAGUES = NEW_LEAGUES_2026_11 | NEW_LEAGUES_2026_12 | NEW_ESPN_LEAGUES_2026_12


@pytest.mark.parametrize("league", sorted(NEW_LEAGUES))
def test_the_new_leagues_draw_every_team(league):
    t = sdvplot.teams(league)
    assert t.height >= NEW_LEAGUES[league]
    assert all(sdvplot.logo_url(team, league) for team in t["team_id"])


@pytest.mark.parametrize(
    ("league", "value", "team"),
    [("nrl", "Brisbane Broncos", "BRI"), ("nrl", "Broncos", "BRI"), ("pll", "Boston Cannons", "CAN"),
     ("afl", "Sydney Swans", "SYD"), ("rugby", "Leinster", "LEI"), ("tgl", "Atlanta Drive GC", "ATL"),
     ("nll", "Buffalo Bandits", "BUF"), ("ncaa_mlacrosse", "Duke", "DUKE"), ("ncaa_wvolleyball", "NEB", "NEB")],
)  # fmt: skip
def test_the_new_espn_leagues_resolve_names_and_codes(league, value, team):
    # ESPN's NRL list names clubs by nickname alone: the full names are data-raw/curated/full_names.csv
    team_id = sdvplot.resolve(value, league)
    assert team_id is not None
    assert sdvplot.teams(league).filter(pl.col("team_id") == team_id)["abbr"].item() == team


def test_a_code_two_new_league_teams_share_resolves_to_neither():
    for league, code in (("nrl", "NEW"), ("nrl", "CAN"), ("pll", "AUS"), ("rugby", "ENG")):
        with pytest.warns(sdvplot.SdvplotWarning, match="did not resolve"):
            assert sdvplot.resolve(code, league) is None, (league, code)


def test_no_new_espn_league_name_keeps_espns_null_nickname():  # "Seattle University null"
    names = sdvplot.teams().filter(pl.col("league").is_in(list(NEW_ESPN_LEAGUES_2026_12)))["name"]
    assert names.str.contains(r"\bnull$").sum() == 0 and names.null_count() == 0


def test_a_team_espn_stopped_listing_keeps_its_identity():  # data-raw/curated/departed_espn_teams.csv
    # ESPN's 2026-12-22 WNBA list has the Houston Comets and no Connecticut Sun, whose seasons ran to 2026
    assert sdvplot.resolve(["CON", "Connecticut Sun", "Connecticut", "18"], "wnba", season=2026) == ["18"] * 4
    assert sdvplot.resolve("CON", "wnba", season=2010, id_system="bref") == "18"
    assert sdvplot.palette("wnba")["CON"] == "#f05023"


def test_names_espn_misspells_are_corrected_and_still_resolve():  # data-raw/curated/name_corrections.csv
    fixes = pl.read_csv(RAW / "curated" / "name_corrections.csv", infer_schema_length=0)
    teams = sdvplot.teams()
    names = {(r["league"], r["team_id"]): r for r in teams.iter_rows(named=True)}
    for league, team, column, _, correct, reason in fixes.iter_rows():
        assert names[(league, team)][column] == correct and reason, (league, team)
    assert not teams["name"].str.contains("MInute|Muskateer").any()
    assert (teams["name"] == teams["name"].str.strip_chars()).all()  # ESPN's "Sydney FC "
    # both spellings resolve; the men's and women's soccer teams no longer share "Minutewomen"
    assert sdvplot.resolve(["Xavier Muskateers", "Xavier Musketeers"], "ncaa_wlacrosse") == ["2752", "2752"]
    assert sdvplot.resolve(["Massachusetts Minutewomen", "Massachusetts Minutemen"], "ncaa_mlacrosse") == ["113"] * 2
    assert sdvplot.resolve(["Massachusetts Minutewomen", "Massachusetts Minutemen"], "soccer") == ["20411", "5687"]


def test_the_usual_ways_to_write_a_team_resolve():  # data-raw/curated/full_names.csv
    names = pl.read_csv(RAW / "curated" / "full_names.csv", infer_schema_length=0)
    for league, system, value, team in names.iter_rows():
        assert sdvplot.resolve(value, league, id_system=system) == team, (league, value)
        assert sdvplot.resolve(value, league) == team, (league, value)
    # ESPN's list says "LA Clippers"; its 2001 schedule and most prose write the city out
    assert sdvplot.logo_url("Los Angeles Clippers", "nba") == sdvplot.logo_url("LA Clippers", "nba") is not None


@pytest.mark.parametrize(
    ("league", "value", "name"),
    [("nba", "LA Lakers", "Los Angeles Lakers"), ("nba", "N.Y. Knicks", "New York Knicks"),
     ("nfl", "LA Rams", "Los Angeles Rams"), ("nfl", "NY Giants", "New York Giants"),
     ("mlb", "L.A. Dodgers", "Los Angeles Dodgers"), ("nhl", "LA Kings", "Los Angeles Kings"),
     ("wnba", "NY Liberty", "New York Liberty"), ("soccer", "Los Angeles FC", "LAFC"),
     ("soccer", "New York Red Bulls", "Red Bull New York"), ("shl", "SAIK", "Skellefteå AIK"),
     ("shl", "OHK", "Örebro Hockey"), ("ha", "MORA", "Mora IK"), ("ha", "NVIF", "Nybro Vikings"),
     ("ha", "ÖIK", "Östersund IK"), ("lkl", "Jonavos Hipocredit", "Hipocredit"),
     ("nfl", "Washington Redskins", "Washington Commanders"), ("nfl", "Houston Oilers", "Tennessee Titans"),
     ("nfl", "St. Louis Cardinals", "Arizona Cardinals"), ("mlb", "St. Louis Cardinals", "St. Louis Cardinals"),
     ("nfl", "New York Giants", "New York Giants"), ("mlb", "New York Giants", "San Francisco Giants"),
     ("mlb", "Cleveland Indians", "Cleveland Guardians"), ("nba", "Buffalo Braves", "LA Clippers"),
     ("wnba", "Orlando Miracle", "Connecticut Sun")],
)  # fmt: skip
def test_a_curated_name_goes_to_the_right_team(league, value, name):
    team_id = sdvplot.resolve(value, league)
    assert sdvplot.teams(league).filter(pl.col("team_id") == team_id)["name"].to_list() == [name]


@pytest.mark.parametrize(
    ("league", "names"),
    # names other than today's, by ESPN team id, in the schedules sportsdataverse-data publishes (espn_nba_schedules
    # 2001-2027, espn_wnba_schedules 2001-2026). Left out: all-star and folded teams, two whom ESPN gave another id then
    # (the 2001-02 Charlotte Hornets, under New Orleans, and the 2001-02 Utah Starzz, 15), and the 2006 file's "NO/Oklahoma
    # City Hornets", which has a line break in the middle and still does not resolve
    [("nba", {"12": ["Los Angeles Clippers"], "17": ["New Jersey Nets"], "25": ["Seattle SuperSonics"],
              "29": ["Vancouver Grizzlies"], "30": ["Charlotte Bobcats"],
              "3": ["New Orleans Hornets", "NO/Oklahoma City Hornets"]}),
     ("wnba", {"3": ["Detroit Shock", "Tulsa Shock"], "17": ["San Antonio Silver Stars", "San Antonio Stars"]})],
)  # fmt: skip
def test_the_names_in_past_schedules_draw_the_franchises_logo(league, names):
    for team, old in names.items():
        assert sdvplot.resolve(old, league) == [team] * len(old), (league, old)


@pytest.mark.parametrize(
    ("league", "name", "code"),
    [("mlb", "Oakland Athletics", "OAK"), ("mlb", "Montreal Expos", "MON"), ("mlb", "Florida Marlins", "FLA"),
     ("nba", "Seattle SuperSonics", "SEA"), ("nba", "Vancouver Grizzlies", "VAN"), ("nba", "Washington Bullets", "WSB"),
     ("nfl", "Oakland Raiders", "OAK"), ("nfl", "San Diego Chargers", "SD"), ("nfl", "St. Louis Rams", "STL"),
     ("nhl", "Arizona Coyotes", "ARI"), ("nhl", "Atlanta Thrashers", "ATL"), ("nhl", "Hartford Whalers", "HFD"),
     ("wnba", "Tulsa Shock", "TUL"), ("wnba", "San Antonio Stars", "SAS"), ("wnba", "Utah Starzz", "UTA")],
)  # fmt: skip
def test_a_former_name_and_its_old_code_are_one_team(league, name, code):
    assert sdvplot.resolve(name, league) == sdvplot.resolve(code, league) is not None


def test_a_former_name_two_franchises_had_resolves_to_neither():  # the 1901-60 Twins and the 1961-71 Rangers
    with pytest.warns(sdvplot.SdvplotWarning, match="did not resolve"):
        assert sdvplot.resolve("Washington Senators", "mlb") is None
    assert sdvplot.resolve("Milwaukee Brewers", "mlb") == sdvplot.resolve("MIL", "mlb")  # not the 1901 Orioles


def test_replaced_names_and_codes_still_resolve():  # data-raw/curated/former_aliases.csv
    for league, old, new, team in [
        ("ncaa_baseball", "EMPO", "EMP", "830"),
        ("cfb", "EORE", "EOU", "2202"),
        ("cfb", "West Texas", "West Texas A&M", "2704"),
        ("pwhl", "PWHL Detroit", "Detroit Clutch", "10"),
        ("soccer", "CSU Craiova", "Universitatea Craiova", "8089"),
    ]:
        assert sdvplot.resolve([old, new], league) == [team, team], (league, old)
    former = pl.read_csv(RAW / "curated" / "former_aliases.csv", infer_schema_length=0)
    for league, system, value, team in former.iter_rows():
        assert sdvplot.resolve(value, league, id_system=system) == team, (league, value)


@pytest.mark.parametrize("league", ["mjhl", "qmjhl"])
def test_hockeytech_interleague_opponents_are_not_teams(league):  # data-raw/curated/excluded_marks.csv
    names = sdvplot.teams(league)["name"]
    assert not names.str.contains("(", literal=True).any(), names.filter(names.str.contains("(", literal=True))


def test_national_teams_resolve_by_espn_id_and_never_by_a_shared_code():
    assert sdvplot.logo_url("16036", "fiba") and sdvplot.logo_url("17483", "fiba")  # USA men, USA women
    assert set(sdvplot.teams("fiba")["program"]) == {"mens", "womens", "national"}
    assert set(sdvplot.teams("iihf")["program"]) == {"national"}
    with pytest.warns(sdvplot.SdvplotWarning):
        assert sdvplot.resolve("AUS", "fiba") is None  # the men's 104882 and the women's 17472
    assert sdvplot.resolve(["79", "BCL"], "cfl") == ["79", "79"]  # BC Lions: ESPN id and abbreviation


def test_f1_constructors_by_jolpica_id_with_marks_by_season():
    assert sdvplot.logo_url("ferrari", "f1", season=2025) and sdvplot.logo_url("red_bull", "f1", season=2019)
    assert sdvplot.logo_url("audi", "f1", season=2026)
    assert sdvplot.resolve("RB F1 Team", "f1") == "rb"
    assert sdvplot.team_colors("f1", "mclaren") == "#f47600"  # OpenF1's team_colour


# Soccer stays one pooled league of ESPN club ids (plan gap (h)): a club's conference is its domestic league, its
# competitions are "competition" aliases, and the World Cups' teams are national teams
LEAGUE_SIZES = {"eng.1": 20, "esp.1": 20, "ger.1": 18, "ita.1": 20, "fra.1": 18, "usa.1": 30, "usa.nwsl": 16}


def test_soccer_clubs_carry_their_domestic_league_and_competitions():
    clubs = sdvplot.teams("soccer")
    sizes = dict(clubs.group_by("conference_id").len().rows())
    assert all(sizes[slug] >= n for slug, n in LEAGUE_SIZES.items()), sizes
    assert clubs.filter(pl.col("conference_id") == "eng.1")["conference"].unique().to_list() == [
        "English Premier League"
    ]
    assert clubs["conference_id"].is_not_null().sum() >= 1600
    national = clubs.filter(pl.col("program") == "national")
    assert national.height >= 80 and national["conference_id"].is_null().all()
    comp = _index.alias_table().filter((pl.col("league") == "soccer") & (pl.col("id_system") == "competition"))
    assert comp.filter(pl.col("value") == "uefa.champions").height == 36
    assert comp.filter(pl.col("value") == "fifa.world")["team_id"].is_in(national["team_id"].to_list()).all()
    # a slug names many clubs: resolve() never reads it and suggest() never offers it
    with pytest.warns(sdvplot.SdvplotWarning, match="'eng.1'"):
        assert sdvplot.resolve("eng.1", "soccer") is None
    assert sdvplot.suggest("eng.1", "soccer") == []


def test_cfbplotr_spellings_and_the_settled_names_resolve():
    # cfbplotR's team_name_mapping (data-raw/cfbplotr_names.csv) and own_name_wins: "Charlotte" is the 49ers, not
    # Faith NC's Charlotte Saints (location "Charlotte"); a key another team holds is never taken
    cfb = {
        "Charlotte": "2429", "CHARLOTTE": "2429", "UT San Antonio": "2636", "NC St.": "152",
        "North Carolina State": "152", "Presbyterian College": "2506", "St Francis (PA)": "2598", "VA TECH": "259",
        "Miami": "2390",
    }  # fmt: skip
    assert dict(zip(cfb, sdvplot.resolve(list(cfb), "cfb"), strict=True)) == cfb
    assert sdvplot.resolve("Charlotte", "cfb", id_system="name") == "2429"
    # "Big South" is the OVC row (the Big South-OVC Football Association) for cfb marks only; mbb keeps its own row
    assert resolve_marks(["Big South", "Big South-OVC"], "cfb") == ["OVC", "OVC"]
    assert resolve_marks("Big South", "mbb") == "Big South"
    with pytest.warns(sdvplot.SdvplotWarning):
        assert sdvplot.resolve("Big South", "cfb") is None


def test_cfb_teams_carry_their_ncaa_division():
    t = sdvplot.teams("cfb")
    counts = dict(t.group_by("division").len().iter_rows())
    assert set(counts) == {"FBS", "FCS", "DII", "DIII", None} and counts["FBS"] >= 130 and counts["FCS"] >= 120
    div = dict(t.select("team_id", "division").iter_rows())
    assert (div["333"], div["2429"], div["2506"], div["3253"]) == ("FBS", "FBS", "FCS", None)
    assert set(sdvplot.teams("nfl")["division"]) == {None}
    assert set(sdvplot.teams("mbb")["division"].drop_nulls()) == {"DI"}


def test_plain_spellings_of_latin_letters_resolve():  # sdvplotR#70: the index holds "HB Køge", providers write "Koge"
    assert sdvplot.resolve(["HB Koge", "HB Køge", "Brondby IF", "F.C. Kobenhavn"], "soccer") == [
        "21127",
        "21127",
        "575",
        "909",
    ]
    assert sdvplot.resolve("Sherbrooke, Phoenix", "qmjhl") == sdvplot.resolve("Sherbrooke, Phœnix", "qmjhl") == "60"
