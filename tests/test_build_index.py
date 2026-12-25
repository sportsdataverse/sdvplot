import importlib.util
from pathlib import Path

import polars as pl
import pytest

from sdvplot import _index

spec = importlib.util.spec_from_file_location("build_index", Path(__file__).parents[1] / "tools" / "build_index.py")
bi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bi)


def _raw(tmp_path):
    raw = tmp_path / "data-raw"
    (raw / "curated").mkdir(parents=True, exist_ok=True)
    files = {
        "manifest_teams.csv": "league,team_id,name,program\nnfl,13,Las Vegas Raiders,pro\nohl,7,Kitchener Rangers,junior\n"
        "mlb,7,Kansas City Royals,pro\n",
        "manifest_marks.csv": "league,source,entity_id,entity_name,valid_from,valid_to\n"
        "nfl,espn,13,Las Vegas Raiders,,\nnfl,nflverse,OAK,Oakland Raiders,,\nnfl,espn,99,Nobody,,\n",
        "espn_teams.csv": "league,team_id,abbreviation,display_name,short_display_name,location,nickname,color,alternate_color\n"
        "nfl,13,LV,Las Vegas Raiders,Raiders,Las Vegas,Raiders,000000,a5acaf\n"
        "mlb,7,KC,Kansas City Royals,Royals,Kansas City,Royals,004687,NULL\n",
        "nflverse_teams.csv": "team_abbr,team_name,team_nick,team_color,team_color2,team_logo_espn\n"
        "LV,Las Vegas Raiders,Raiders,#000000,#A5ACAF,https://a.espncdn.com/i/teamlogos/nfl/500/lv.png\n"
        "OAK,Oakland Raiders,Raiders,#000000,#A5ACAF,https://a.espncdn.com/i/teamlogos/nfl/500/lv.png\n",
        "cfbd_teams.csv": "team_id,school,abbreviation,alternate_names\n",
        "nba_api_teams.csv": "nba_api_id,abbreviation,nickname,full_name\n",
        "nhl_teams.csv": "nhl_id,franchise_id,tri_code,full_name,franchise_full_name,franchise_common_name\n",
        "mlbstats_teams.csv": "sport_id,mlbstats_id,abbreviation,team_code,file_code,team_name,name\n",
        "mlbstats_history.csv": "mlbstats_id,abbreviation,team_code,name,valid_from,valid_to\n",
        "groups_latest.csv": "league,team_id,season,conference_id,conference\nnfl,13,2026,nfl:afc-west,AFC West\n",
        "curated/historical_abbrs.csv": "league,id_system,value,canonical,valid_from,valid_to\nnfl,nflverse,OAK,LV,,2019\n",
        "curated/fangraphs_abbrs.csv": "fangraphs,espn_abbr\n",
        # the curated conference and league rows, one line per mark: the AFC, and the NFL with the shield filed under
        # "nfl" and its dark copy filed only under "ncaa" (no colors: nflplotR has none)
        "curated/non_team_rows.csv": "league,team_id,name,short_name,program,conference_id,color_primary,color_secondary,"
        "color_source,level,mark_league,source,entity_id,valid_from,valid_to\n"
        "nfl,AFC,American Football Conference,AFC,conference,,,,,conference,nfl,espn,AFC,,\n"
        "nfl,NFL,National Football League,NFL,league,,,,,league,nfl,espn,NFL,,\n"
        "nfl,NFL,National Football League,NFL,league,,,,,league,ncaa,espn,nfl_dark,,\n",
        # the manifest's conference and league rows (tools/fetch_sources.py manifest_conference_rows): the AFC's two
        # ESPN files and nflverse's, the NFL shield once under "nfl" and, as ESPN files a shared logo, once under "ncaa"
        "manifest_conferences.csv": "level,league,source,entity_id,entity_name,url\n"
        "conference,nfl,espn,AFC,AFC,https://a.espncdn.com/i/teamlogos/nfl/500/afc.png\n"
        "conference,nfl,espn,AFC,AFC,https://a.espncdn.com/i/teamlogos/nfl/500-dark/afc.png\n"
        "conference,nfl,nflverse,AFC,AFC,https://github.com/nflverse/nflverse-pbp/raw/master/AFC.png\n"
        "league,nfl,espn,NFL,NFL,https://a.espncdn.com/i/teamlogos/leagues/500/nfl.png\n"
        "league,ncaa,espn,NFL,NFL,https://a.espncdn.com/i/teamlogos/leagues/500/nfl.png\n"
        "league,ncaa,espn,nfl_dark,NFL,https://a.espncdn.com/i/teamlogos/leagues/500-dark/nfl.png\n",
    }
    for name, text in files.items():
        (raw / name).write_text(text, encoding="utf-8", newline="")  # LF on every OS, like the eol=lf checkout
    return raw


def test_build_produces_the_runtime_schema_and_resolvable_aliases(tmp_path):
    teams, aliases, version = bi.build(_raw(tmp_path))
    assert teams.schema == pl.Schema(_index.TEAM_SCHEMA) and aliases.schema == pl.Schema(_index.ALIAS_SCHEMA)
    lv = teams.filter(pl.col("team_id") == "13").row(0, named=True)
    assert (lv["abbr"], lv["color_primary"], lv["color_source"], lv["conference"]) == (
        "LV",
        "#000000",
        "nflverse",
        "AFC West",
    )
    oak = aliases.filter(pl.col("value") == "OAK").row(0, named=True)
    assert (oak["team_id"], oak["valid_to"]) == ("13", 2019)
    assert {"team_id", "espn", "espn_abbr", "name", "nflverse", "mark"} <= set(aliases["id_system"])
    marks = aliases.filter((pl.col("id_system") == "mark") & ~pl.col("value").str.contains(":espn:"))  # teams' only
    # R36: a relocation-derived mark alias carries the curated range; an identity one has none
    assert sorted(marks.select("value", "team_id", "valid_from", "valid_to").rows()) == [
        ("espn:13", "13", None, None),
        ("nflverse:OAK", "13", None, 2019),
    ]
    assert len(version) == 12


def test_teams_without_source_colors_get_a_flagged_deterministic_fallback(tmp_path):
    teams, _, _ = bi.build(_raw(tmp_path))
    kit = teams.filter(pl.col("league") == "ohl").row(0, named=True)
    assert kit["color_source"] == "fallback" and kit["color_primary"].startswith("#")
    assert kit["color_secondary"].startswith("#") and kit["color_secondary"] != kit["color_primary"]
    # R38: a source primary never gets an invented secondary
    kc = teams.filter(pl.col("league") == "mlb").row(0, named=True)
    assert (kc["color_source"], kc["color_primary"], kc["color_secondary"]) == ("espn", "#004687", None)
    assert bi.build(_raw(tmp_path))[0].equals(teams)  # deterministic


def test_hex_nulls_placeholders_and_lowercases():
    df = pl.DataFrame({"c": ["NULL", None, "A5ACAF", "#000000", "zzzzzz", "fff"]})
    assert df.select(bi._hex("c")).to_series().to_list() == [None, None, "#a5acaf", "#000000", None, None]


def test_check_mode_detects_drift(tmp_path, monkeypatch):
    raw = _raw(tmp_path)
    out = tmp_path / "data"
    assert bi.main(["--raw", str(raw), "--out", str(out)]) == 0
    assert bi.main(["--raw", str(raw), "--out", str(out), "--check"]) == 0
    (raw / "manifest_teams.csv").write_text("league,team_id,name,program\nnfl,13,Raiders,pro\n")
    assert bi.main(["--raw", str(raw), "--out", str(out), "--check"]) == 1


def test_check_mode_detects_dtype_only_drift(tmp_path):  # equals() alone calls Int32 == Int64 the same
    raw = _raw(tmp_path)
    out = tmp_path / "data"
    assert bi.main(["--raw", str(raw), "--out", str(out)]) == 0
    aliases = pl.read_parquet(out / "aliases.parquet")
    aliases.with_columns(pl.col("valid_from").cast(pl.Int64)).write_parquet(out / "aliases.parquet")
    assert bi.main(["--raw", str(raw), "--out", str(out), "--check"]) == 1


# The mark crosswalk (Ruling R19 build half, R25): one test per source rule
MARK_COLS = ["league", "source", "entity_id", "entity_name", "valid_from", "valid_to"]
NHL_COLS = ["nhl_id", "franchise_id", "tri_code", "full_name", "franchise_full_name", "franchise_common_name"]


def _text(rows, cols):
    return pl.DataFrame(rows, schema=dict.fromkeys(cols, pl.String), orient="row")


def _crosswalk(marks, teams, aliases=(), nhl=(), espn=(), ranges=False):
    out = bi.mark_aliases(
        _text(marks, MARK_COLS),
        _text(teams, ["league", "team_id"]),
        pl.DataFrame(list(aliases), schema=_index.ALIAS_SCHEMA, orient="row"),
        _text(nhl, NHL_COLS),
        _text(espn, ["league", "team_id", "nickname"]),
    )
    if ranges:
        return {r[0]: r[1:] for r in out.select("value", "team_id", "valid_from", "valid_to").rows()}
    return dict(out.select("value", "team_id").rows())


def test_mark_identity_rows_map_to_their_own_id_when_the_team_exists():
    got = _crosswalk(
        [
            ("nfl", "espn", "13", "Las Vegas Raiders", None, None),
            ("milb", "mlbstatic", "102", "Round Rock Express", None, None),
            ("ohl", "hockeytech", "7", "Kitchener Rangers", None, None),
            ("nfl", "espn", "99", "Nobody", None, None),
        ],
        [("nfl", "13"), ("milb", "102"), ("ohl", "7")],
    )
    assert got == {"espn:13": "13", "mlbstatic:102": "102", "hockeytech:7": "7", "espn:99": None}


def test_mark_espn_abbreviation_rows_map_through_nflverse_or_curated_espn_abbr():
    got = _crosswalk(
        [
            ("nfl", "espn", "OAK", "OAK", None, None),
            ("wnba", "espn", "DET", "DET", None, None),
            ("wnba", "espn", "HOU", "HOU", None, None),
        ],
        [("nfl", "13"), ("wnba", "3")],
        aliases=[("nfl", "nflverse", "OAK", "13", None, 2019), ("wnba", "espn_abbr", "DET", "3", 1998, 2009)],
    )
    assert got == {"espn:OAK": "13", "espn:DET": "3", "espn:HOU": None}
    # R36: one key, two ranges for the same team -> their union
    split = [("wnba", "espn_abbr", "DET", "3", 1998, 2003), ("wnba", "espn_abbr", "DET", "3", 2004, 2009)]
    got = _crosswalk([("wnba", "espn", "DET", "DET", None, None)], [("wnba", "3")], aliases=split, ranges=True)
    assert got == {"espn:DET": ("3", 1998, 2009)}


def test_mark_nflverse_rows_map_through_nflverse_aliases():
    aliases = [
        ("nfl", "nflverse", "LV", "13", None, None),
        ("nfl", "nflverse", "LA", "14", None, None),  # the current abbreviation, as the build writes it
        ("nfl", "nflverse", "LA", "14", 2016, None),
        ("nfl", "nflverse", "LA", "13", 1982, 1994),
        ("nfl", "nflverse", "STL", "14", None, 2015),
    ]
    teams = [("nfl", "13"), ("nfl", "14")]
    # no range: the current abbreviation decides ("LA" today is the Rams)
    got = _crosswalk([("nfl", "nflverse", c, c, None, None) for c in ("LV", "LA", "STL")], teams, aliases)
    assert got == {"nflverse:LV": "13", "nflverse:LA": "14", "nflverse:STL": "14"}
    # R36: current abbreviations keep a null range; a relocation code carries its alias range
    got = _crosswalk([("nfl", "nflverse", c, c, None, None) for c in ("LA", "STL")], teams, aliases, ranges=True)
    assert got == {"nflverse:LA": ("14", None, None), "nflverse:STL": ("14", None, 2015)}
    # a range: the relocation aliases over that range decide
    assert _crosswalk([("nfl", "nflverse", "LA", "Los Angeles Raiders", "1982", "1994")], teams, aliases) == {
        "nflverse:LA": "13"
    }


def test_mark_mlbstatic_in_mlb_maps_through_mlbstats_ids_never_raw():
    got = _crosswalk(
        [("mlb", "mlbstatic", "147", "New York Yankees", None, None), ("mlb", "mlbstatic", "1", "Nobody", None, None)],
        [("mlb", "1"), ("mlb", "10")],
        aliases=[("mlb", "mlbstats", "147", "10", None, None), ("mlb", "mlbstats", "NYY", "10", None, None)],
    )
    assert got == {"mlbstatic:147": "10", "mlbstatic:1": None}  # "1" is the Orioles' ESPN id, not an MLB Stats id


def test_mark_nhl_rows_map_through_the_franchise_common_name():
    got = _crosswalk(
        [
            ("nhl", "nhl", "1", "NJD", None, None),
            ("nhl", "nhl", "32", "QUE", None, None),
            ("nhl", "nhl", "53", "ARI", None, None),
            ("nhl", "nhl", "EDM", "EDM", None, None),
        ],
        [("nhl", "1"), ("nhl", "11"), ("nhl", "17"), ("nhl", "6")],
        nhl=[
            ("1", "23", "NJD", "New Jersey Devils", "New Jersey Devils", "Devils"),
            ("32", "27", "QUE", "Quebec Nordiques", "Colorado Avalanche", "Avalanche"),
            ("53", "28", "ARI", "Arizona Coyotes", "Arizona Coyotes", "Coyotes"),
            ("22", "25", "EDM", "Edmonton Oilers", "Edmonton Oilers", "Oilers"),
        ],
        espn=[("nhl", "1", "Bruins"), ("nhl", "11", "Devils"), ("nhl", "17", "Avalanche"), ("nhl", "6", "Oilers")],
    )
    # NHL id 1 is New Jersey (ESPN 11), never ESPN 1 (Boston); the Coyotes have no ESPN team
    assert got == {"nhl:1": "11", "nhl:32": "17", "nhl:53": None, "nhl:EDM": "6"}


def test_mark_nwhl_rows_map_by_name():
    got = _crosswalk(
        [
            ("phf", "nwhl.co", "6335", "Boston Pride", "2016", "2016"),
            ("phf", "nwhl.co", "6338", "New York Riveters", "2016", "2016"),
        ],
        [("phf", "61638")],
        aliases=[("phf", "name", "Boston Pride", "61638", None, None)],
    )
    assert got == {"nwhl.co:6335": "61638", "nwhl.co:6338": None}


def test_mark_unknown_source_gets_no_alias():
    got = _crosswalk(
        [("nfl", "somewhere", "13", "Las Vegas Raiders", None, None)],
        [("nfl", "13")],
        aliases=[("nfl", "team_id", "13", "13", None, None), ("nfl", "name", "Las Vegas Raiders", "13", None, None)],
    )
    assert got == {"somewhere:13": None}


def test_mark_key_mapping_to_two_teams_gets_no_alias():
    got = _crosswalk(
        [
            ("nfl", "nflverse", "LA", "Los Angeles Rams", "2016", "2025"),
            ("nfl", "nflverse", "LA", "Los Angeles Raiders", "1982", "1994"),
            ("phf", "nwhl.co", "9", "Metropolitan Riveters", None, None),
        ],
        [("nfl", "13"), ("nfl", "14"), ("phf", "61636"), ("phf", "124984")],
        aliases=[
            ("nfl", "nflverse", "LA", "14", 2016, None),
            ("nfl", "nflverse", "LA", "13", 1982, 1994),
            ("phf", "name", "Metropolitan Riveters", "61636", None, None),
            ("phf", "name", "Metropolitan Riveters", "124984", None, None),
        ],
    )
    assert got == {"nflverse:LA": None, "nwhl.co:9": None}


def test_index_version_is_a_digest_of_the_built_frames(tmp_path):
    # R37: the stamp follows the content, not the input bytes
    teams, aliases, version = bi.build(_raw(tmp_path))
    assert version == bi.stamp(teams, aliases) == bi.stamp(teams.clone(), aliases.clone())
    changed = aliases.with_columns(
        pl.when(pl.col("value") == "OAK").then(pl.lit(2018)).otherwise("valid_to").alias("valid_to")
    )
    assert bi.stamp(teams, changed) != version
    raw = _raw(tmp_path)
    for f in raw.rglob("*.csv"):  # a Windows autocrlf checkout: same frames, same stamp
        f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    assert bi.build(raw)[2] == version


def test_mark_espn_abbreviation_rows_outside_nfl_map_only_through_dated_aliases():
    # R40: "CHA" is a current team's abbreviation, but an old CHA logo must not land on it with an open range
    got = _crosswalk(
        [("wnba", "espn", "CHA", "CHA", None, None), ("wnba", "espn", "DET", "DET", None, None)],
        [("wnba", "3"), ("wnba", "99")],
        aliases=[("wnba", "espn_abbr", "CHA", "99", None, None), ("wnba", "espn_abbr", "DET", "3", 1998, 2009)],
    )
    assert got == {"espn:CHA": None, "espn:DET": "3"}


def _royals_and_athletics(raw):
    """The Royals (MLB Stats 118, ESPN 7) and the Athletics (133, ESPN 11), with the API's codes over time."""
    _add(raw, "manifest_teams.csv", "mlb,11,Athletics,pro")
    _add(raw, "espn_teams.csv", "mlb,11,ATH,Athletics,Athletics,Athletics,Athletics,003831,efb21e")
    _add(raw, "mlbstats_teams.csv", "1,118,KC,kca,kc,Royals,Kansas City Royals")
    _add(raw, "mlbstats_teams.csv", "1,133,ATH,ath,ath,Athletics,Athletics")
    for line in (
        "118,KC,kca,Kansas City Royals,1968,2026",
        "133,PHA,pha,Philadelphia Athletics,1901,1954",
        "133,KCA,kc1,Kansas City Athletics,1955,1967",
        "133,OAK,oak,Oakland Athletics,1968,2024",
        "133,ATH,ath,Athletics,2025,2026",
    ):
        _add(raw, "mlbstats_history.csv", line)


def test_sr_codes_are_read_in_their_aggregated_form(tmp_path):  # F5 (R47)
    raw = _raw(tmp_path)
    _royals_and_athletics(raw)
    (raw / "sr_codes.csv").write_text(
        "league,team_code,team_name,valid_from,valid_to\n"
        "mlb,KCR,Kansas City Royals,1969,2025\nmlb,KCA,Kansas City Athletics,1955,1967\n"
        "mlb,MLA,Milwaukee Brewers,1901,1901\n"
    )
    _, aliases, _ = bi.build(raw)
    for system in ("bref", "sportsipy"):  # MLB codes reach their franchise through the MLB Stats API history
        got = aliases.filter(pl.col("id_system") == system).select("value", "team_id", "valid_from", "valid_to")
        assert sorted(got.rows()) == [("KCA", "11", 1955, 1967), ("KCR", "7", 1969, 2025)]  # no franchise for MLA here


def test_mlb_stats_codes_are_dated_and_a_team_code_never_shadows_an_abbreviation(tmp_path):
    raw = _raw(tmp_path)
    _royals_and_athletics(raw)
    (raw / "sdvplotr_abbr_mapping.csv").write_text("sport,key,canon\nmlb,KCA,KC\nmlb,KCR,KC\n")
    (raw / "sdvplotr_historical.csv").write_text("sport,key,canon\n")
    _, aliases, _ = bi.build(raw)
    got = aliases.filter((pl.col("league") == "mlb") & (pl.col("id_system") == "mlbstats"))
    assert sorted(got.select("value", "team_id", "valid_from", "valid_to").rows(), key=str) == sorted(
        [
            ("118", "7", None, None),  # franchise ids and fileCodes: undated
            ("133", "11", None, None),
            ("kc", "7", None, None),
            ("ath", "11", None, None),
            ("KC", "7", 1968, None),  # a run that reaches the latest season stays open
            ("ATH", "11", 2025, None),
            ("ath", "11", 2025, None),
            ("PHA", "11", 1901, 1954),
            ("pha", "11", 1901, 1954),
            ("KCA", "11", 1955, 1967),
            ("kc1", "11", 1955, 1967),
            ("kca", "7", 1968, None),  # the Royals' teamCode spells the Athletics' KCA, but only after it
            ("OAK", "11", 1968, 2024),
            ("oak", "11", 1968, 2024),
        ],
        key=str,
    )
    sdvr = aliases.filter(pl.col("id_system") == "sdvplotr").select("value", "team_id", "valid_from").rows()
    assert sorted(sdvr) == [("KCA", "7", 1968), ("KCR", "7", None)]  # sdvplotR's KCA starts after the Athletics'


def test_a_team_code_that_overlaps_another_franchises_abbreviation_is_dropped(tmp_path):
    raw = _raw(tmp_path)
    _royals_and_athletics(raw)
    _add(raw, "mlbstats_history.csv", "118,KC,pha,Kansas City Royals,1950,1950")  # made up: in a PHA season
    _, aliases, _ = bi.build(raw)
    pha = aliases.filter((pl.col("id_system") == "mlbstats") & (pl.col("value") == "pha"))
    assert pha.select("team_id", "valid_from", "valid_to").rows() == [("11", 1901, 1954)]  # the Royals' 1950 "pha": no


def _add(raw, name, line):
    with open(raw / name, "a") as f:
        f.write(line + "\n")


def test_nflverse_dark_logo_urls_join_to_their_espn_team(tmp_path):  # M5: CAR's nflverse logo is /nfl/500-dark/
    raw = _raw(tmp_path)
    _add(raw, "manifest_teams.csv", "nfl,29,Carolina Panthers,pro")
    _add(raw, "espn_teams.csv", "nfl,29,CAR,Carolina Panthers,Panthers,Carolina,Panthers,0085ca,000000")
    _add(
        raw,
        "nflverse_teams.csv",
        "CAR,Carolina Panthers,Panthers,#0085CA,#101820,https://a.espncdn.com/i/teamlogos/nfl/500-dark/car.png",
    )
    teams, _, _ = bi.build(raw)
    car = teams.filter(pl.col("team_id") == "29").row(0, named=True)
    assert (car["color_source"], car["color_secondary"]) == ("nflverse", "#101820")


def test_a_current_nflverse_team_with_no_espn_team_fails_the_build(tmp_path):  # M5
    raw = _raw(tmp_path)
    _add(raw, "nflverse_teams.csv", "CAR,Carolina Panthers,Panthers,#0085CA,#101820,https://example.com/car.png")
    with pytest.raises(AssertionError, match="CAR"):
        bi.build(raw)


def test_nhl_tri_codes_answer_under_auto_and_numeric_ids_only_by_name(tmp_path):  # F1 (R43), R49
    raw = _raw(tmp_path)
    _add(raw, "manifest_teams.csv", "nhl,11,New Jersey Devils,pro")
    _add(raw, "espn_teams.csv", "nhl,11,NJ,New Jersey Devils,Devils,New Jersey,Devils,ce1126,000000")
    for row in (
        "1,23,NJD,New Jersey Devils,New Jersey Devils,Devils",
        "53,28,ARI,Arizona Coyotes,Arizona Coyotes,Coyotes",
    ):
        _add(raw, "nhl_teams.csv", row)
    _, aliases, _ = bi.build(raw)
    got = aliases.filter(pl.col("id_system").is_in(["nhl", "nhl_id"]))
    # the Coyotes have no ESPN team; NHL id 1 is another team's ESPN id, so it sits in nhl_id, outside PRIORITY
    assert sorted(got.select("id_system", "value", "team_id", "valid_from", "valid_to").rows()) == [
        ("nhl", "NJD", "11", None, None),
        ("nhl_id", "1", "11", None, None),
    ]


def test_sdvplotr_keys_map_through_their_canonical_abbreviation(tmp_path):  # F1 (R43)
    raw = _raw(tmp_path)
    for tid, abbr, name in (("14", "LAR", "Los Angeles Rams"), ("24", "LAC", "Los Angeles Chargers")):
        _add(raw, "manifest_teams.csv", f"nfl,{tid},{name},pro")
        _add(
            raw,
            "espn_teams.csv",
            f"nfl,{tid},{abbr},{name},{name.split()[-1]},Los Angeles,{name.split()[-1]},000000,ffffff",
        )
    (raw / "sdvplotr_abbr_mapping.csv").write_text(
        "sport,key,canon\nnfl,LVR,LV\nnfl,LAS VEGAS,LV\nnfl,XYZ,NOPE\nnfl,LOS ANGELES,LAR\nnba,LVR,LV\n"
    )
    (raw / "sdvplotr_historical.csv").write_text("sport,key,canon\nnfl,OAK,LV\nnfl,RAI,LVR\nnfl,LVR,LAC\n")
    _, aliases, _ = bi.build(raw)
    got = aliases.filter(pl.col("id_system") == "sdvplotr").select("league", "value", "team_id").rows()
    # XYZ: no team; LOS ANGELES: two teams by name (sdvplotR keeps the first, sdvplot never guesses); nba: no team;
    # historical: OAK; RAI through abbr_mapping's LVR; LVR is the relocation table's, over abbr_mapping's (sdvplotR #55)
    assert sorted(got) == [("nfl", "LAS VEGAS", "13"), ("nfl", "LVR", "24"), ("nfl", "OAK", "13"), ("nfl", "RAI", "13")]
    assert aliases.filter(pl.col("id_system") == "sdvplotr")["valid_from"].is_null().all()


def test_mark_nhl_rows_of_a_franchise_without_an_espn_team_follow_its_tri_code():  # R50
    # the Coyotes franchise has no ESPN team; its tri-codes resolve to Utah through the user-facing aliases
    # (sdvplotR's ARI/PHX), so its marks join Utah's with no alias range: each keeps its manifest range
    got = _crosswalk(
        [
            ("nhl", "nhl", "53", "ARI", "2015", "2021"),
            ("nhl", "nhl", "27", "PHX", "1997", "1999"),
            ("nhl", "nhl", "45", "SLE", "1934", "1935"),
        ],
        [("nhl", "129764")],
        aliases=[("nhl", "sdvplotr", "ARI", "129764", None, None), ("nhl", "sdvplotr", "PHX", "129764", None, None)],
        nhl=[
            ("53", "28", "ARI", "Arizona Coyotes", "Arizona Coyotes", "Coyotes"),
            ("27", "28", "PHX", "Phoenix Coyotes", "Arizona Coyotes", "Coyotes"),
            ("45", "3", "SLE", "St. Louis Eagles", "St. Louis Eagles", "Eagles"),
        ],
        espn=[("nhl", "129764", "Mammoth")],
        ranges=True,
    )
    assert got == {"nhl:53": ("129764", None, None), "nhl:27": ("129764", None, None), "nhl:45": (None, None, None)}


def test_a_current_espn_code_another_team_held_earlier_starts_after_it():
    rows = [
        ("mlb", "espn_abbr", "MIL", "8", None, None),  # today's Brewers
        ("mlb", "mlbstats", "MIL", "15", 1953, 1965),  # the Milwaukee Braves
        ("mlb", "mlbstats", "MIL", "8", 1970, None),
        ("mlb", "espn_abbr", "KC", "7", None, None),  # nobody else's: untouched
        ("wnba", "espn_abbr", "DET", "3", 1998, 2009),  # already dated: untouched
        ("mlb", "sdvplotr", "KCA", "7", None, None),  # sdvplotR's keys follow the same rule
        ("mlb", "mlbstats", "KCA", "11", 1955, 1967),
        ("nhl", "nhl", "WIN", "28", None, None),  # the NHL stats API's codes and ids too: the original Jets'
        ("nhl", "nhl_id", "33", "28", None, None),
        ("nhl", "nhl", "WIN", "129764", 1980, 1996),  # curated to the Coyotes' line
        ("nhl", "nhl_id", "33", "129764", 1980, 1996),
        ("nhl", "nhl", "WPG", "28", None, None),  # nobody else's: untouched
    ]
    a = pl.DataFrame(rows, schema=_index.ALIAS_SCHEMA, orient="row")
    got = bi.date_reused_codes(a).filter(pl.col("valid_to").is_null())
    assert sorted(got.select("value", "team_id", "valid_from").rows()) == [
        ("33", "28", 1997),
        ("KC", "7", None),
        ("KCA", "7", 1968),
        ("MIL", "8", 1966),
        ("MIL", "8", 1970),
        ("WIN", "28", 1997),
        ("WPG", "28", None),
    ]
    assert (
        bi.date_reused_codes(a)
        .filter(pl.col("valid_to").is_not_null())
        .equals(a.filter(pl.col("valid_to").is_not_null()))
    )


def test_espn_team_endpoint_abbreviations_add_to_the_list_but_never_take_a_listed_one(tmp_path):
    raw = _raw(tmp_path)
    for tid, abbr, name in (("95", "NCST", "NC State Wolfpack"), ("497", "LSU", "LSU Tigers")):
        _add(raw, "manifest_teams.csv", f"ncaa_baseball,{tid},{name},college")
        _add(raw, "espn_teams.csv", f"ncaa_baseball,{tid},{abbr},{name},{name},{name},{name},,")
    _add(raw, "manifest_teams.csv", "ncaa_baseball,890,LSU Alexandria,college")
    _add(raw, "espn_teams.csv", "ncaa_baseball,890,LSUA,LSU Alexandria,LSU Alexandria,LSU Alexandria,Generals,,")
    _add(raw, "manifest_teams.csv", "ncaa_baseball,302,Valparaiso Beacons,college")
    _add(raw, "espn_teams.csv", "ncaa_baseball,302,VALP,Valparaiso Beacons,Valparaiso,Valparaiso,Beacons,,")
    (raw / "espn_abbrs.csv").write_text(
        "league,team_id,abbreviation,display_name,valid_from,valid_to\n"
        "ncaa_baseball,95,NCSU,NC State Wolfpack,,\nncaa_baseball,890,LSU,LSU Alexandria,,\n"
        "ncaa_baseball,497,LSU,LSU Tigers,,\nncaa_baseball,302,VAL,Valparaiso Beacons,,\n"
        "ncaa_baseball,851,VAL,Valdosta State Blazers,,\n"  # 851 is not in the index; VAL still names two teams
    )
    _, aliases, _ = bi.build(raw)
    got = aliases.filter((pl.col("league") == "ncaa_baseball") & (pl.col("id_system") == "espn_abbr"))
    assert sorted(got.select("value", "team_id").rows()) == [
        ("LSU", "497"),  # the list's LSU; LSU Alexandria's per-team "LSU" is left out
        ("LSUA", "890"),
        ("NCST", "95"),
        ("NCSU", "95"),  # added beside the list's NCST
        ("VALP", "302"),
    ]


def test_curated_mark_ranges_date_their_key_and_fail_on_an_unknown_one():
    mark = pl.DataFrame(
        {"league": ["nhl", "nhl"], "id_system": ["mark"] * 2, "value": ["nhl:59", "nhl:68"], "team_id": ["129764"] * 2,
         "valid_from": [None, None], "valid_to": [None, None]},
        schema_overrides={"valid_from": pl.Int32, "valid_to": pl.Int32},
    )  # fmt: skip
    curated = pl.DataFrame({"league": ["nhl"], "mark": ["nhl:68"], "valid_from": ["2026"], "valid_to": [None]})
    got = bi.curated_mark_ranges(mark, curated)
    assert got.columns == mark.columns
    assert sorted(got.select("value", "valid_from", "valid_to").rows()) == [
        ("nhl:59", None, None),
        ("nhl:68", 2026, None),
    ]
    with pytest.raises(AssertionError, match="nhl:99"):
        bi.curated_mark_ranges(mark, curated.with_columns(pl.lit("nhl:99").alias("mark")))


def test_sr_logo_runs_date_a_teams_current_marks_after_its_relocation_marks():
    def frame(rows, cols):
        return pl.DataFrame(rows, schema=cols, orient="row")

    a = ["league", "id_system", "value", "team_id", "valid_from", "valid_to"]
    i32 = {"valid_from": pl.Int32, "valid_to": pl.Int32}
    mark = frame(
        [
            ("nfl", "mark", "espn:13", "13", None, None),  # the Raiders' current mark
            ("nfl", "mark", "espn:oak", "13", 1995, 2019),  # their Oakland mark, through a relocation alias
            ("nba", "mark", "espn:28", "28", None, None),
            ("nba", "mark", "espn:5", "5", None, None),  # two current codes that disagree: left undated
            ("nba", "mark", "conference:nba:espn:28", "28", None, None),  # a conference key is never a team's
            ("mbb", "mark", "espn:150", "150", None, None),
            ("wnba", "mark", "espn:3", "3", None, None),  # two teams one SR code reaches: neither is dated
            ("wnba", "mark", "espn:4", "4", None, None),
        ],
        a,
    ).cast(i32)
    aliases = frame(
        [
            ("nfl", "bref", "rai", "13", 1960, None),
            ("nba", "bref", "TOR", "28", 1996, None),
            ("nba", "bref", "CLE", "5", 1971, None),
            ("nba", "bref", "CLV", "5", 1971, None),
            ("mbb", "name", "Duke", "150", None, None),
            ("wnba", "bref", "DUP", "3", 2000, None),  # one display name, two ESPN teams
            ("wnba", "bref", "DUP", "4", 2000, None),
        ],
        a,
    ).cast(i32)
    runs = frame(
        [
            ("nfl", "rai", "1995", "2026"),
            ("nba", "TOR", "2021", "2027"),
            ("nba", "CLE", "2023", "2027"),
            ("nba", "CLV", "2011", "2027"),
            ("nba", "SEA", "2002", "2008"),  # not current: it ends before the league's latest season
            ("mbb", "duke", "1971", "2026"),
            ("wnba", "DUP", "2010", "2026"),
        ],
        ["league", "team_code", "valid_from", "valid_to"],
    )
    codes = frame(
        [("mbb", "duke", "Duke", "1906", "2026")], ["league", "team_code", "team_name", "valid_from", "valid_to"]
    )
    got = bi.sr_mark_dates(mark, runs, codes, aliases)
    assert got.columns == mark.columns
    assert sorted(got.select("value", "valid_from", "valid_to").rows(), key=str) == sorted(
        [
            ("espn:13", 2020, None),  # the run starts in 1995, but the Oakland mark keeps 1995-2019
            ("espn:oak", 1995, 2019),
            ("espn:28", 2021, None),
            ("espn:5", None, None),
            ("conference:nba:espn:28", None, None),
            ("espn:150", 1971, None),  # college: the SR name resolves to one team
            ("espn:3", None, None),
            ("espn:4", None, None),
        ],
        key=str,
    )


def test_unlisted_espn_teams_are_a_second_id_or_a_new_team(tmp_path):
    raw = _raw(tmp_path)
    _add(raw, "manifest_teams.csv", "ncaa_whockey,2364,Minnesota State Mavericks,womens")
    _add(
        raw,
        "espn_teams.csv",
        "ncaa_whockey,2364,MNST,Minnesota State Mavericks,Minnesota State,Minnesota State,Mavericks,,",
    )
    (raw / "espn_unlisted_teams.csv").write_text(
        "league,team_id,abbreviation,display_name,short_display_name,location,nickname,color,alternate_color\n"
        "ncaa_whockey,24059,MNST,Minnesota State Mavericks,Minnesota St,Minnesota State,Mavericks,,\n"
        "ncaa_whockey,48,DEL,Delaware Blue Hens,Delaware,Delaware,Blue Hens,,\n"
    )
    teams, aliases, _ = bi.build(raw)
    got = teams.filter(pl.col("league") == "ncaa_whockey").select("team_id", "abbr", "name", "program", "color_source")
    assert sorted(got.rows()) == [
        ("2364", "MNST", "Minnesota State Mavericks", "womens", "fallback"),
        ("48", "DEL", "Delaware Blue Hens", "womens", "fallback"),  # identity only: no archive row, no mark
    ]
    espn = aliases.filter((pl.col("league") == "ncaa_whockey") & (pl.col("id_system") == "espn"))
    assert sorted(espn.select("value", "team_id").rows()) == [("2364", "2364"), ("24059", "2364"), ("48", "48")]
    assert aliases.filter((pl.col("id_system") == "mark") & (pl.col("team_id") == "48")).height == 0


def test_a_scoreboard_team_espn_lists_but_the_archive_lacks_joins_the_index(tmp_path):
    raw = _raw(tmp_path)
    line = "ncaa_mhockey,126813,NYMS,SUNY Morrisville Mustangs,SUNY Morrisville,SUNY Morrisville,Mustangs,,"
    _add(raw, "manifest_teams.csv", "ncaa_mhockey,2364,Minnesota State Mavericks,mens")
    _add(
        raw,
        "espn_teams.csv",
        "ncaa_mhockey,2364,MNST,Minnesota State Mavericks,Minnesota St,Minnesota State,Mavericks,,",
    )
    _add(raw, "espn_teams.csv", line)  # listed by ESPN, not in the archive manifest
    (raw / "espn_unlisted_teams.csv").write_text(
        "league,team_id,abbreviation,display_name,short_display_name,location,nickname,color,alternate_color\n"
        "ncaa_mhockey,126813,SUNYM,SUNY Morrisville SUNY Morrisville,SUNY Morrisville,SUNY Morrisville,SUNY Morrisville,,\n"
    )
    teams, aliases, _ = bi.build(raw)
    got = teams.filter(pl.col("team_id") == "126813").select("abbr", "name", "program").rows()
    assert got == [("NYMS", "SUNY Morrisville Mustangs", "mens")]  # a listed team keeps its list row
    espn = aliases.filter((pl.col("id_system") == "espn") & (pl.col("value") == "126813"))
    assert espn["team_id"].to_list() == ["126813"]


def test_a_departed_team_keeps_its_list_row_until_espn_lists_it_again(tmp_path):
    raw = _raw(tmp_path)
    header = "league,team_id,abbreviation,display_name,short_display_name,location,nickname,color,alternate_color\n"
    _add(raw, "manifest_teams.csv", "wnba,18,Connecticut Sun,pro")
    (raw / bi.DEPARTED).parent.mkdir(exist_ok=True)
    (raw / bi.DEPARTED).write_text(header + "wnba,18,CON,Connecticut Sun,Sun,Connecticut,Sun,f05023,0a2240\n")

    def sun():
        return bi.build(raw)[0].filter(pl.col("league") == "wnba").select("team_id", "abbr", "color_primary").rows()

    assert sun() == [("18", "CON", "#f05023")]
    _add(raw, "espn_teams.csv", "wnba,18,CONN,Connecticut Sun,Sun,Connecticut,Sun,ff0000,0a2240")
    assert sun() == [("18", "CONN", "#ff0000")]  # listed again: the list's row


def test_a_former_alias_never_takes_a_value_a_team_has_now():
    a = pl.DataFrame(
        [("cfb", "espn_abbr", "EOU", "2202"), ("cfb", "name", "wt", "9"), ("cfb", "name", "West Texas A&M", "2704")],
        schema=["league", "id_system", "value", "team_id"], orient="row",
    )  # fmt: skip
    former = pl.DataFrame(
        [
            ("cfb", "espn_abbr", "EORE", "2202"),
            ("cfb", "espn_abbr", "eou", "2202"),  # the team's own today
            ("cfb", "espn_abbr", "WT", "2704"),  # another team's name: "auto" would give 2704 first
            ("cfb", "name", "West Texas", "2704"),
        ],
        schema=a.schema, orient="row",
    )  # fmt: skip
    got = bi.former_aliases(former, a).select("id_system", "value", "team_id").rows()
    assert sorted(got) == [("espn_abbr", "EORE", "2202"), ("name", "West Texas", "2704")]
    with pytest.raises(AssertionError, match="names teams the index lacks"):
        bi.former_aliases(former, a.filter(pl.col("team_id") != "2202"))
    with pytest.raises(AssertionError, match=r"^curated/full_names\.csv names teams the index lacks"):
        bi.former_aliases(former, a.filter(pl.col("team_id") != "2202"), bi.FULL_NAMES)


def test_a_name_correction_replaces_only_the_spelling_it_was_written_for(tmp_path):
    (tmp_path / "curated").mkdir()
    path = tmp_path / bi.NAME_CORRECTIONS
    t = pl.DataFrame(
        [("soccer", "5712", "Xavier Muskateers", None), ("soccer", "20285", "Sydney FC ", None)],
        schema=dict.fromkeys(["league", "team_id", "name", "short_name"], pl.String), orient="row",
    )  # fmt: skip
    assert bi.correct_names(tmp_path, t)["name"].to_list() == ["Xavier Muskateers", "Sydney FC"]  # no file
    line = "soccer,5712,name,Xavier Muskateers,Xavier Musketeers,misspelled\n"
    path.write_text("league,team_id,column,value,correct,reason\n" + line)
    assert bi.correct_names(tmp_path, t)["name"].to_list() == ["Xavier Musketeers", "Sydney FC"]
    fixed = t.with_columns(pl.col("name").str.replace("Muskateers", "Musketeers"))
    with pytest.raises(AssertionError, match="names the sources no longer give"):  # ESPN fixed it: drop the line
        bi.correct_names(tmp_path, fixed)


# Colors beyond the teams list: ESPN's per-team endpoint, then logo-derived (data-raw/espn_colors.csv, logo_colors.csv)
ESPN_COLORS = "league,team_id,espn_league,display_name,location,color,alternate_color\n"
LOGO_COLORS = "league,team_id,primary,secondary,sha256\n"


def _colors(tmp_path, espn_colors="", logo_colors="", teams=()):
    raw = _raw(tmp_path)
    for line in teams:
        _add(raw, "manifest_teams.csv", line)
    (raw / "espn_colors.csv").write_text(ESPN_COLORS + espn_colors, encoding="utf-8", newline="")
    (raw / "logo_colors.csv").write_text(LOGO_COLORS + logo_colors, encoding="utf-8", newline="")
    teams, _, _ = bi.build(raw)
    return {
        (r["league"], r["team_id"]): (r["color_source"], r["color_primary"], r["color_secondary"])
        for r in teams.iter_rows(named=True)
    }


def test_a_college_team_takes_its_schools_espn_color_from_another_sport_by_id_and_location(tmp_path):
    got = _colors(
        tmp_path,
        "ncaa_mhockey,103,ncaa_mhockey,Boston College Falcons,Boston College,,\n"  # ESPN hockey's names vary
        "ncaa_mhockey,103,mbb,Boston College Eagles,Boston College,8C2232,dbcca6\n"
        "ncaa_mhockey,5,ncaa_mhockey,Alpha Owls,Alpha,,\n"
        "ncaa_mhockey,5,cfb,Beta Bears,Beta,123456,654321\n"  # the same id at another location: not this school
        "ncaa_mhockey,6,mbb,Gamma Goats,Gamma,abcdef,\n",  # no row in its own league: nothing to compare with
        teams=[
            "ncaa_mhockey,103,Boston College Eagles,mens",
            "ncaa_mhockey,5,Alpha Owls,mens",
            "ncaa_mhockey,6,Gamma Goats,mens",
        ],  # fmt: skip
    )
    assert got["ncaa_mhockey", "103"] == ("espn", "#8c2232", "#dbcca6")
    assert got["ncaa_mhockey", "5"][0] == got["ncaa_mhockey", "6"][0] == "fallback"


def test_a_teams_own_espn_endpoint_color_comes_before_another_sports(tmp_path):
    got = _colors(
        tmp_path,
        "ncaa_baseball,9,ncaa_baseball,Delta Dogs,Delta,0000ff,\nncaa_baseball,9,cfb,Delta Dogs,Delta,ff0000,00ff00\n",
        teams=["ncaa_baseball,9,Delta Dogs,mens"],
    )
    assert got["ncaa_baseball", "9"] == ("espn", "#0000ff", None)  # R38: its own source's null secondary


def test_color_sources_by_precedence_and_never_mixed(tmp_path):
    got = _colors(
        tmp_path,
        # LV has nflverse colors, KC ESPN's list primary without a secondary
        "nfl,13,nfl,Las Vegas Raiders,Las Vegas,111111,222222\nmlb,7,mlb,Kansas City Royals,Kansas City,333333,444444\n"
        "soccer,10,soccer,Huracan,Buenos Aires,c60000,000000\n",
        "nfl,13,a1a1a1,b2b2b2,s\nmlb,7,a1a1a1,b2b2b2,s\nsoccer,10,a1a1a1,b2b2b2,s\nohl,7,c3c3c3,d4d4d4,s\n",
        teams=["soccer,10,Huracan,"],
    )
    assert got["nfl", "13"] == ("nflverse", "#000000", "#a5acaf")
    assert got["mlb", "7"] == ("espn", "#004687", None)  # never the endpoint's or the logo's secondary
    assert got["soccer", "10"] == ("espn", "#c60000", "#000000")
    assert got["ohl", "7"] == ("logo", "#c3c3c3", "#d4d4d4")


def test_new_color_rows_are_validated_and_a_secondary_differs_from_its_primary(tmp_path):
    got = _colors(
        tmp_path,
        "soccer,10,soccer,Huracan,Buenos Aires,zzzzzz,000000\n",  # no valid primary: the endpoint gives nothing
        "soccer,10,123abc,123ABC,s\nohl,7,NULL,d4d4d4,s\n",
        teams=["soccer,10,Huracan,"],
    )
    assert got["soccer", "10"] == ("logo", "#123abc", None)  # the same color twice is one color
    assert got["ohl", "7"][0] == "fallback"


def test_espns_stand_in_colors_are_no_colors(tmp_path):  # black alone, or with ESPN's stock red
    raw = _raw(tmp_path)
    for line in ("cfb,2,Campbell Fighting Camels,football", "cfb,3,Army Black Knights,football", "soccer,4,Some FC,"):
        _add(raw, "manifest_teams.csv", line)
    for line in ("cfb,2,CAM,Campbell Fighting Camels,Campbell,Campbell,Fighting Camels,000000,NULL",
                 "cfb,3,ARMY,Army Black Knights,Army,Army,Black Knights,000000,ffffff"):  # fmt: skip
        _add(raw, "espn_teams.csv", line)
    (raw / "espn_colors.csv").write_text(
        ESPN_COLORS + "cfb,2,mbb,Campbell Fighting Camels,Campbell,ff7900,000000\n"
        "cfb,2,cfb,Campbell Fighting Camels,Campbell,000000,\nsoccer,4,soccer,Some FC,Some,000000,C60000\n",
        encoding="utf-8",
    )
    (raw / "logo_colors.csv").write_text(LOGO_COLORS + "soccer,4,123abc,,s\n", encoding="utf-8")
    teams, _, _ = bi.build(raw)
    got = {r[0]: r[1:] for r in teams.select("team_id", "color_source", "color_primary", "color_secondary").rows()}
    assert got["2"] == ("espn", "#ff7900", "#000000")  # the school's color from another sport, not the black
    assert got["3"] == ("espn", "#000000", "#ffffff")  # black beside a second color is a team's
    assert got["4"] == ("logo", "#123abc", None)


def test_college_baseball_reaches_its_school_by_a_unique_exact_name_never_by_id(tmp_path):
    # ESPN numbers college baseball and softball teams apart from the school: Rutgers is 102 in baseball, 164 elsewhere
    raw = _raw(tmp_path)
    for line in ("ncaa_baseball,102,Rutgers Scarlet Knights,mens", "ncaa_baseball,371,Rowan Profs,mens",
                 "ncaa_baseball,5,Concordia Golden Bears,mens", "ncaa_baseball,6,Delta Dogs,mens"):  # fmt: skip
        _add(raw, "manifest_teams.csv", line)
    for line in (
        "ncaa_baseball,102,RUTG,Rutgers Scarlet Knights,Rutgers,Rutgers,Scarlet Knights,000000,",  # a stand-in
        "cfb,164,RUTG,Rutgers Scarlet Knights,Rutgers,Rutgers,Scarlet Knights,ce0e2d,ffffff",
        "ncaa_baseball,371,ROW,Rowan Profs,Rowan,Rowan,Profs,,",
        "wbb,371,RN,Rutgers-Newark Raiders,Rutgers-Newark,Rowan,Raiders,ff0000,",  # same id, same place: not by id
        "ncaa_baseball,5,CON,Concordia Golden Bears,Concordia,Concordia,Golden Bears,,",
        "cfb,50,CON,Concordia Golden Bears,Concordia,Concordia,Golden Bears,123456,",
        "cfb,51,CON,Concordia Golden Bears,Concordia,Concordia,Golden Bears,654321,",  # two of that name: neither
        "ncaa_baseball,6,DEL,Delta Dogs,Delta,Delta,Dogs,,",
        "mbb,60,DEL,Delta Dogs,Delta,Delta State,Dogs,abcdef,",  # the same name at another location
    ):
        _add(raw, "espn_teams.csv", line)
    teams, _, _ = bi.build(raw)
    got = {r[0]: r[1:] for r in teams.filter(pl.col("league") == "ncaa_baseball").select(
        "team_id", "color_source", "color_primary", "color_secondary").rows()}  # fmt: skip
    assert got["102"] == ("espn", "#ce0e2d", "#ffffff")
    assert got["371"][0] == got["5"][0] == got["6"][0] == "fallback"


def test_conference_rows_join_the_index_with_mark_aliases_only(tmp_path):  # sdvplotR include_conferences
    teams, aliases, _ = bi.build(_raw(tmp_path))
    conf = teams.filter(pl.col("program").is_in(_index.NON_TEAM))
    cols = [
        "league",
        "team_id",
        "abbr",
        "name",
        "short_name",
        "location",
        "conference_id",
        "conference",
        "color_source",
    ]
    assert conf.select(cols).rows() == [
        (
            "nfl",
            "AFC",
            "AFC",
            "American Football Conference",
            "AFC",
            None,
            None,
            "American Football Conference",
            "fallback",
        ),
        ("nfl", "NFL", "NFL", "National Football League", "NFL", None, None, None, "fallback"),
    ]
    assert teams.schema == pl.Schema(_index.TEAM_SCHEMA) and teams.height == 5  # the three teams, then the two rows
    assert conf["color_primary"].str.starts_with("#").all() and (conf["color_secondary"] != conf["color_primary"]).all()
    # their aliases are "mark" ones, the manifest keys the curated lines name (the NFL's dark shield is filed only
    # under "ncaa"; nflverse's AFC is not named), and "conference" ones for each row's full name
    ca = aliases.join(conf.select("league", "team_id"), on=["league", "team_id"], how="semi")
    assert set(ca["id_system"]) == {"mark", "conference"} and ca["valid_from"].is_null().all()
    names = ca.filter(pl.col("id_system") == "conference").select("team_id", "value").sort("value").rows()
    assert names == [("AFC", "American Football Conference"), ("NFL", "National Football League")]
    ca = ca.filter(pl.col("id_system") == "mark")
    assert ca.select("team_id", "value").sort("value").rows() == [
        ("AFC", "conference:nfl:espn:AFC"),
        ("NFL", "league:ncaa:espn:nfl_dark"),
        ("NFL", "league:nfl:espn:NFL"),
    ]


def test_abbr_falls_back_to_the_current_espn_abbrs_code(tmp_path):
    # a team ESPN's teams lists omit (UTRGV, the Core API basketball teams) takes its open-ended espn_abbrs.csv code;
    # the list's own code wins, a dated code is not current, and two current codes give none
    raw = _raw(tmp_path)
    for line in ("cfb,292,UT Rio Grande Valley Vaqueros,football", "cfb,293,Dated,football", "cfb,294,Twice,football"):
        _add(raw, "manifest_teams.csv", line)
    (raw / "espn_abbrs.csv").write_text(
        "league,team_id,abbreviation,display_name,valid_from,valid_to\ncfb,292,RGV,UT Rio Grande Valley Vaqueros,,\n"
        "mlb,7,KCR,Kansas City Royals,,\ncfb,293,DAT,Dated,2020,2021\ncfb,294,TWA,Twice,,\ncfb,294,TWB,Twice,,\n",
        encoding="utf-8",
    )
    teams, _, _ = bi.build(raw)
    got = dict(teams.select(pl.concat_str("league", "team_id", separator="/"), "abbr").rows())
    assert got["cfb/292"] == "RGV" and got["mlb/7"] == "KC" and got["nfl/13"] == "LV"
    assert got["cfb/293"] is None and got["cfb/294"] is None and got["ohl/7"] is None


def test_sdvplotr_conference_keys_become_conference_aliases_not_team_ones(tmp_path):
    # sdvplotR's abbr_mapping rows whose canon is a conference or league row: id system "conference", the row's key
    raw = _raw(tmp_path)
    (raw / "sdvplotr_abbr_mapping.csv").write_text(
        '"sport","key","canon"\n"nfl","AFC","AFC"\n"nfl","afc ","AFC"\n"nfl","AMERICAN FOOTBALL CONFERENCE","AFC"\n'
        '"nfl","NATIONAL FOOTBALL LEAGUE","NFL"\n"nfl","SHIELD","AFC"\n"nfl","SHIELD","NFL"\n"nfl","RAIDERS","LV"\n',
        encoding="utf-8",
    )
    (raw / "sdvplotr_historical.csv").write_text('"sport","key","canon"\n', encoding="utf-8")
    _, aliases, _ = bi.build(raw)
    ca = aliases.filter(pl.col("id_system") == "conference")
    # the row's own key (any case) adds nothing; SHIELD names two rows, so neither; RAIDERS is a team's
    assert ca.select("value", "team_id").sort("value").rows() == [
        ("AMERICAN FOOTBALL CONFERENCE", "AFC"),
        ("NATIONAL FOOTBALL LEAGUE", "NFL"),
    ]
    assert ca["valid_from"].is_null().all() and ca["valid_to"].is_null().all()
    sdvr = aliases.filter(pl.col("id_system") == "sdvplotr")
    assert sdvr.select("value", "team_id").rows() == [("RAIDERS", "13")]  # a conference key is never a team's


def test_a_conference_key_never_reaches_a_team_through_a_shared_code(tmp_path):
    # cfb's MAC is Macalester's ESPN code and the Mid-American Conference's key: sdvplotR's MID-AMERICAN CONFERENCE
    # (canon MAC) is the conference's, never Macalester's
    raw = _raw(tmp_path)
    _add(raw, "manifest_teams.csv", "cfb,2359,Macalester Scots,football")
    _add(raw, "espn_teams.csv", "cfb,2359,MAC,Macalester Scots,Macalester,Macalester,Scots,c51230,")
    _add(
        raw,
        "curated/non_team_rows.csv",
        "cfb,MAC,Mid-American Conference,Mid-American,conference,,,,,conference,cfb,espn,15,,",
    )
    _add(
        raw, "manifest_conferences.csv", "conference,cfb,espn,15,Mid-American Conference,https://a.espncdn.com/mac.png"
    )
    (raw / "sdvplotr_abbr_mapping.csv").write_text(
        '"sport","key","canon"\n"cfb","MAC","MAC"\n"cfb","MID-AMERICAN CONFERENCE","MAC"\n', encoding="utf-8"
    )
    (raw / "sdvplotr_historical.csv").write_text('"sport","key","canon"\n', encoding="utf-8")
    _, aliases, _ = bi.build(raw)
    cfb = aliases.filter((pl.col("league") == "cfb") & pl.col("id_system").is_in(["sdvplotr", "conference"]))
    assert cfb.select("id_system", "value", "team_id").rows() == [("conference", "MID-AMERICAN CONFERENCE", "MAC")]


def test_a_conference_mark_the_archive_lacks_fails_the_build(tmp_path):
    raw = _raw(tmp_path)
    path = raw / "manifest_conferences.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("league,ncaa,espn,nfl_dark", "league,ncaa,espn,nfl_drk"))
    with pytest.raises(AssertionError, match="no copy of.*nfl_dark"):
        bi.build(raw)
    path.unlink()  # without the snapshot the rows join with no alias at all (the sdist build)
    teams, aliases, _ = bi.build(raw)
    conf = teams.filter(pl.col("program").is_in(_index.NON_TEAM))
    assert conf.height == 2 and aliases.join(conf, on=["league", "team_id"], how="semi").height == 0


def test_curated_rows_check_their_conference_ids_and_agree_across_lines(tmp_path):
    raw = _raw(tmp_path)
    path = raw / "curated" / "non_team_rows.csv"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("conference,,,,,conference,nfl", "conference,nfl:afc-east,,,,conference,nfl"))
    with pytest.raises(AssertionError, match="conference_id no team row carries"):
        bi.build(raw)
    path.write_text(text.replace("league,,,,,league,ncaa", "league,,#000000,,,league,ncaa"))
    with pytest.raises(AssertionError, match="lines disagree"):
        bi.build(raw)
    path.write_text(text.replace("conference,,,,,conference,nfl", "conference,nfl:afc-west,,,,conference,nfl"))
    teams, _, _ = bi.build(raw)  # a slug the team rows carry (the Raiders' AFC West) is kept
    assert teams.filter(pl.col("team_id") == "AFC")["conference_id"].item() == "nfl:afc-west"


def test_f1_constructors_take_jolpica_names_and_openf1_colors_before_their_logos(tmp_path):
    raw = _raw(tmp_path)
    _add(raw, "manifest_teams.csv", "f1,red_bull,Red Bull Racing,pro")
    _add(raw, "manifest_teams.csv", "f1,renault,Renault,pro")
    (raw / "f1_teams.csv").write_text("team_id,name,color\nred_bull,Red Bull,4781D7\nrenault,Renault,\n", newline="")
    (raw / "logo_colors.csv").write_text(LOGO_COLORS + "f1,red_bull,111111,222222,s\nf1,renault,f5d000,,s\n")
    teams, aliases, _ = bi.build(raw)
    got = {r[0]: r[1:] for r in teams.filter(pl.col("league") == "f1").select(
        "team_id", "name", "color_source", "color_primary", "color_secondary").rows()}  # fmt: skip
    assert got["red_bull"] == ("Red Bull", "openf1", "#4781d7", None)  # one color, never the logo's secondary
    assert got["renault"] == ("Renault", "logo", "#f5d000", None)  # OpenF1 starts in 2023
    names = aliases.filter((pl.col("league") == "f1") & (pl.col("id_system") == "name"))
    assert {"Red Bull", "Red Bull Racing"} <= set(names["value"])


def test_soccer_clubs_take_their_latest_domestic_league_competition_aliases_and_national_teams(tmp_path):  # plan (h)
    raw = _raw(tmp_path)
    for line in ("soccer,359,Arsenal,", "soccer,19973,Arsenal,", "soccer,660,United States,", "soccer,9,Twin FC,"):
        _add(raw, "manifest_teams.csv", line)
    (raw / "soccer_competitions.csv").write_text(
        "competition,season,team_id,competition_name\n"
        "eng.1,2026,359,English Premier League\neng.fa,2026,359,English FA Cup\n"
        "uefa.champions,2026,359,UEFA Champions League\neng.2,2025,359,English League Championship\n"
        "eng.w.1,2026,19973,English Women's Super League\nfifa.w.champions_cup,2027,19973,FIFA Women's Champions Cup\n"
        "fifa.worldq.concacaf,2024,660,FIFA World Cup Qualifying - Concacaf\n"
        "usa.nwsl,2026,9,NWSL\nmex.w.1,2026,9,Mexican Liga BBVA MX Femenil\n"  # two leagues in one season: none
        "eng.1,2026,404,English Premier League\n",  # a club the index lacks: no alias
        encoding="utf-8",
    )
    teams, aliases, _ = bi.build(raw)
    got = {r[0]: r[1:] for r in teams.filter(pl.col("league") == "soccer").select(
        "team_id", "conference_id", "conference", "program").rows()}  # fmt: skip
    assert got == {
        "359": ("eng.1", "English Premier League", None),  # a cup, the UCL and an older season's league are not it
        "19973": ("eng.w.1", "English Women's Super League", None),  # a later-season cup does not hide its league
        "660": (None, None, "national"),
        "9": (None, None, None),
    }
    comp = aliases.filter(pl.col("id_system") == "competition")
    assert comp.filter(pl.col("team_id") == "359").select("value", "valid_from", "valid_to").sort("value").rows() == [
        ("eng.1", 2026, 2026), ("eng.2", 2025, 2025), ("eng.fa", 2026, 2026), ("uefa.champions", 2026, 2026)
    ]  # fmt: skip
    assert "404" not in comp["team_id"].to_list()


def test_provider_aliases_open_the_source_seasons_and_drop_overlaps():
    p = pl.DataFrame(
        [
            ("wnba", "nba_api", "id", "1611661319", "15", "2002", "2002"),  # Utah, then Las Vegas under a new ESPN id
            ("wnba", "nba_api", "id", "1611661319", "17", "2003", "2026"),
            ("wnba", "nba_api", "tricode", "LVA", "17", "2018", "2026"),  # one team: no range
            ("mbb", "ncaa", "org", "9", "1", "2010", "2015"),  # two teams in overlapping seasons: dropped
            ("mbb", "ncaa", "org", "9", "2", "2015", "2027"),
        ],
        schema=["league", "id_system", "kind", "value", "team_id", "first_season", "last_season"],
        orient="row",
    )
    got = bi.provider_aliases(p)
    assert got.schema == _index.ALIAS_SCHEMA
    assert sorted(got.select("value", "team_id", "valid_from", "valid_to").rows()) == [
        ("1611661319", "15", None, 2002), ("1611661319", "17", 2003, None), ("LVA", "17", None, None)
    ]  # fmt: skip


def _aliases(rows):
    return pl.DataFrame(
        [(*r, None, None) if len(r) == 4 else r for r in rows], schema=_index.ALIAS_SCHEMA, orient="row"
    )


def _teams(rows):
    return _text(rows, ["league", "team_id", "name", "short_name"])


def test_a_teams_own_name_wins_over_another_teams_location():
    teams = _teams([
        ("cfb", "2429", "Charlotte 49ers", "Charlotte"), ("cfb", "3253", "Charlotte Saints", "Faith NC"),
        ("cfb", "1", "Bethany Bison", "Bethany"), ("cfb", "2", "Bethany Swedes", "Bethany"),
        ("ncaa_softball", "1285", "Wofford Terriers", "Wofford"), ("ncaa_softball", "620", "Wofford Terriers", None),
        ("ncaa_baseball", "1", "San José State Spartans", "San José St"),  # one school, spelled two ways
        ("ncaa_baseball", "2", "SAN JOSE STATE SPARTANS", None),
    ])  # fmt: skip
    a = _aliases([
        ("cfb", "name", "Charlotte", "2429"), ("cfb", "name", "Charlotte", "3253"),  # 3253's location
        ("cfb", "cfbd", "Charlotte", "2429"), ("cfb", "cfbd", "Charlotte", "3253"),  # CFBD's school for both
        ("cfb", "name", "Charlotte", "3253", 1990, 1995),  # dated: never competes, kept
        ("cfb", "espn_abbr", "CLT", "2429"), ("cfb", "espn_abbr", "CLT", "3253"),  # not a name system: untouched
        ("cfb", "name", "Bethany", "1"), ("cfb", "name", "Bethany", "2"),  # both teams' own name: stays ambiguous
        ("ncaa_softball", "name", "Wofford", "1285"), ("ncaa_softball", "name", "Wofford", "620"),  # one school
        ("ncaa_baseball", "name", "San Jose St", "1"), ("ncaa_baseball", "name", "San Jose St", "2"),  # still one
    ])  # fmt: skip
    out = bi.own_name_wins(a, teams)
    gone = a.join(out, on=list(_index.ALIAS_SCHEMA), how="anti", nulls_equal=True)
    assert sorted(gone.select("id_system", "value", "team_id").rows()) == [
        ("cfbd", "Charlotte", "3253"),
        ("name", "Charlotte", "3253"),
    ]
    assert out.height == a.height - 2


def test_cfbplotr_spellings_fill_gaps_and_never_take_a_held_key(tmp_path, capsys):
    raw = tmp_path / "data-raw"
    raw.mkdir()
    (raw / "cfbplotr_names.csv").write_text(
        "alternate,school,type,espn_id\n"
        "VA TECH,Virginia Tech,P5,259\n"  # by the ESPN id in cfbplotR's logo URL
        "Adams St.,Adams State,DII,\n"  # no ESPN logo: the team the school's name resolves to
        "Virginia Tech,Virginia Tech,P5,259\n"  # a key the index already has for that team: nothing new
        "LIU,LIU,FCS,112358\n"  # 112358 is no index team; the school's name resolves to 2341, which holds LIU
        "Hokies,Virginia Tech,P5,259\n"  # held by another team: never taken
        "UTSA Roadrunners,UTSA,hoopR,2636\n"  # a basketball-only school: league mbb
        "Big South,Big South,Conference,\n"  # a conference: not a team alias
        "VT/ASU,Virginia Tech,P5,259\n"  # two schools, one by its ESPN id and one by its name: neither wins
        "VT/ASU,Adams State,DII,\n"
        "Old Dom.,Old Dominion,FCS,\n"  # a name two teams held: resolve() reads today's holder, so does the build
        "Nowhere St.,Nowhere State,DIII,\n",  # no team
        encoding="utf-8",
    )
    teams = _text(
        [("cfb", "259"), ("cfb", "2341"), ("cfb", "99"), ("cfb", "7"), ("cfb", "5"), ("cfb", "6"), ("mbb", "2636")],
        ["league", "team_id"],
    )
    a = _aliases([
        ("cfb", "name", "Virginia Tech", "259"), ("cfb", "name", "Adams State", "99"), ("cfb", "cfbd", "LIU", "2341"),
        ("cfb", "name", "Hokies", "7"),
        ("cfb", "name", "Old Dominion", "5", 1990, 2000), ("cfb", "name", "Old Dominion", "6", 2001, 2025),
    ])  # fmt: skip
    out = bi.cfbplotr_aliases(raw, teams, a)
    assert out.schema == pl.Schema(_index.ALIAS_SCHEMA)
    assert sorted(out.select("league", "id_system", "value", "team_id").rows()) == [
        ("cfb", "name", "Adams St.", "99"),
        ("cfb", "name", "Old Dom.", "6"),
        ("cfb", "name", "VA TECH", "259"),
        ("mbb", "name", "UTSA Roadrunners", "2636"),
    ]
    printed = capsys.readouterr().out
    assert "cfb 'Hokies': cfbplotR 259, held by 7" in printed and "1 cfbplotR gives two teams" in printed


def test_division_comes_from_the_groups_subdivision(tmp_path):
    raw = _raw(tmp_path)
    assert bi.groups_latest(raw)["division"].to_list() == [None]  # a file from before the column
    (raw / "groups_latest.csv").write_text(
        "league,team_id,season,conference_id,conference,subdivision_id\nnfl,13,2026,nfl:afc-west,AFC West,\n"
        "cfb,1,2026,cfb:sec,SEC,cfb:fbs\ncfb,2,2026,cfb:ovc,OVC,cfb:fcs\ncfb,3,2025,cfb:gliac,GLIAC,cfb:d2\n"
        "mbb,4,2026,mbb:sec,SEC,mbb:d1\ncfb,5,2026,cfb:x,X,cfb:naia\n",
        encoding="utf-8",
    )
    assert bi.groups_latest(raw)["division"].to_list() == [None, "FBS", "FCS", "DII", "DI", None]
    teams, _, _ = bi.build(raw)
    assert teams.columns[-1] == "division" and teams["division"].is_null().all()  # the fixture's teams: none in cfb


def test_a_marks_only_source_keys_team_and_conference_marks_by_espn_ids(tmp_path):
    # cfbplotr-legacy (fetch_sources.MARKS_ONLY_SOURCES): a team wordmark keyed by the ESPN id maps to the team, and a
    # conference mark filed under ESPN's key follows the curated ESPN line to the AFC row
    raw = _raw(tmp_path)
    with (raw / "manifest_marks.csv").open("a", encoding="utf-8", newline="") as f:
        f.write("nfl,cfbplotr-legacy,13,Raiders wordmark,,\nnfl,cfbplotr-legacy,404,No such team,,\n")
    with (raw / "manifest_conferences.csv").open("a", encoding="utf-8", newline="") as f:
        f.write("conference,nfl,cfbplotr-legacy,AFC,AFC,https://example.org/afc.png\n")
    (raw / "curated" / "conference_aliases.csv").write_text(
        "league,value,team_id,reason\nnfl,The AFC,AFC,a test key\n", encoding="utf-8"
    )
    teams, aliases, _ = bi.build(raw)
    assert set(teams["team_id"]) == {"13", "7", "AFC", "NFL"}  # the source adds no team (manifest_teams names them)
    mark = aliases.filter(pl.col("id_system") == "mark").select("value", "team_id").rows()
    assert ("cfbplotr-legacy:13", "13") in mark and not any(v == "cfbplotr-legacy:404" for v, _ in mark)
    assert ("conference:nfl:cfbplotr-legacy:AFC", "AFC") in mark
    conf = aliases.filter(pl.col("id_system") == "conference").select("value", "team_id").rows()
    assert ("The AFC", "AFC") in conf
    (raw / "curated" / "conference_aliases.csv").write_text(
        "league,value,team_id,reason\nnfl,American Football Conference,AFC,already the row's name\n", encoding="utf-8"
    )
    with pytest.raises(AssertionError, match="keys a row already answers to"):
        bi.build(raw)
    (raw / "curated" / "conference_aliases.csv").write_text(
        "league,value,team_id,reason\nnfl,The AFC,AFC,a test key\nnfl,THE AFC,NFL,the same key for another row\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="a key naming several rows"):
        bi.build(raw)
