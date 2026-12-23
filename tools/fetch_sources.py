"""Snapshot every source the team index is built from into data-raw/*.csv. Runs on the droplet (network, the
CFBD key, and the private Sports Reference manifest); CI only runs the pure build (tools/build_index.py).

Usage:
    CFBD_API_KEY=... uv run python tools/fetch_sources.py \
        --sr-manifest /mnt/sdv_repos/sdv-assets-private/manifest/sr_team_seasons.csv \
        --ncaa-xwalk /mnt/sdv_repos/ncaa-mfb-football-raw/mfb/xwalk/espn_team_id.json
    uv run python tools/fetch_sources.py --colors-only   # espn_colors.csv and logo_colors.csv alone
    uv run python tools/fetch_sources.py --groups-only   # groups_latest.csv alone
    uv run python tools/fetch_sources.py --teams-only    # the archive's and ESPN's teams and f1_teams.csv alone
    uv run python tools/fetch_sources.py --crosswalks-only   # provider_ids.csv alone
    uv run python tools/fetch_sources.py --f1-headshots-only   # src/sdvplot/data/f1_headshots.csv alone
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html as html_lib
import io
import json
import os
import re
import shutil
import time
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import requests

if TYPE_CHECKING:
    import polars as pl
    from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "data-raw"
UA = {"User-Agent": "sdvplot-build (+https://github.com/sportsdataverse/sdvplot)"}
MANIFEST_URL = "https://sdv.nyc3.cdn.digitaloceanspaces.com/assets/public/manifest/marks.csv"
# sdv-assets' soccer side manifest: every (competition, season, club) its ESPN soccer capture saw, with ESPN's name for
# the competition; tools/build_index.py derives each club's domestic league and "competition" aliases from it
SOCCER_COMPETITIONS_URL = "https://sdv.nyc3.cdn.digitaloceanspaces.com/assets/public/manifest/soccer_competitions.csv"
SOCCER_COMPETITION_COLUMNS = ["competition", "season", "team_id", "competition_name"]
NHL_TEAM_URL = "https://api.nhle.com/stats/rest/en/team"
# manifest rows that are not their league's own teams (each with its reason): dropped before any snapshot is written
EXCLUDED_MARKS = OUT / "curated" / "excluded_marks.csv"
NHL_FRANCHISE_URL = "https://api.nhle.com/stats/rest/en/franchise"
ESPN_HOSTS = ["site.web.api.espn.com", "site.api.espn.com"]
# manifest sources whose entity_id IS the canonical team id (Ruling R19); mlbstatic counts only in milb
IDENTITY_SOURCES = {
    "espn",
    "ncaa.com",
    "wayback",
    "hockeytech",
    "aaf-strip-crop",
    "aaf.com",
    "fox",
    "cricinfo",
    "shiftstats",
    "cfl",  # content.cfl.ca marks keyed by the teams' ESPN ids
    "cebl",  # CEBL team_id
    "datacore",  # the EASL's DataCore teamId
    "legabasket",  # LBA club_id
    "formula1.com",  # F1 constructors by Jolpica constructor_id
    # international basketball and European hockey (sdv-assets, 2026-11-25), each keyed by the id sdv-py's family uses
    "euroleague",  # EuroLeague club code
    "sportpress",  # BNXT uu_team_id
    "abaliga",  # ABA League club id
    "ibba",  # Israeli league team_uid (the club)
    "kzs",  # Slovenian league club_id
    "lkl",  # LKL team id
    "sportality",  # Basketligaen (dbl) Genius team id
    "nbl_rosetta",  # nbl_au / wnbl DataCore team UUIDs (ESPN's ids stay league nbl)
    "kbl",  # KBL team_code (keeps its leading zero)
    "bleague",  # B.LEAGUE TeamID
    "shl",  # SHL StatNet team code
    "hockeyallsvenskan",  # HockeyAllsvenskan (ha) team_statnet_id
    "hockeyfrance",  # Ligue Magnus team_id
    "hokej.cz",  # Czech Extraliga (elh) hokej.cz team id
    "acb",  # ACB club_id
    "feb",  # FEB team-season id
    "scb",  # bbl / dbbl SCB team id
    "infobasket",  # VTB United League Infobasket TeamID
    "wjbl",  # W League franchise team_id
    # the leagues sdv-assets#29 held back (sdv-assets, 2026-12-15)
    "cbaleague",  # CBA teamId
    "pleague",  # P. LEAGUE+ (plg) club id
    "nationalleague",  # National League clubs by SIHF team id, as rows of league nl and of league sihf
    "liiga",  # Liiga team id (the number before the colon)
    "penny-del",  # DEL eSports team id
    "hokejovyzapis",  # ICE Hockey League (icehl) and Metal Ligaen (metal) eSports team ids
    "eliteleague",  # EIHL eSports team id
    "tpbl",  # TPBL team id (sdv-assets#36)
}
# sources whose entity_id is a team's ESPN id but which name no team and add none: tools/build_index.py keys their marks
# to the team (mark_aliases) and follows their conference marks' ESPN keys (conference_mark_aliases), while
# manifest_team_rows and espn_color_targets leave them out, so a team's name and colors never come from them.
# cfbplotr-legacy: the college wordmarks cfbplotR served, which sdv-assets keeps as an owner-approved exception
MARKS_ONLY_SOURCES = {"cfbplotr-legacy"}
# sources whose entity_id is the canonical team id in one league only: mlbstatic (MLB Stats ids; mlb's teams are ESPN
# ids) and wikimedia-commons (the 2002-2015 F1 constructor logos, by Jolpica constructor_id)
LEAGUE_IDENTITY_SOURCES = {"mlbstatic": "milb", "wikimedia-commons": "f1"}
NFLVERSE_TEAMS_URL = "https://github.com/nflverse/nflverse-data/releases/download/teams/teams_colors_logos.csv"
GROUPS_URL = (
    "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/{league}_groups/{league}_{table}.parquet"
)
SDV_DATA_URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/{tag}/{name}"
# The stats.ncaa.org -> ESPN team crosswalks in the {league}_crosswalk releases, as (sdv league, asset, NCAA org id
# column, NCAA season team id column). ESPN numbers college baseball and softball teams apart from the school, so each
# sport has its own. College hockey has none (its groups releases key teams by ESPN id alone), and no release maps G
# League Stats team ids.
NCAA_CROSSWALKS = [
    ("mbb", "ncaa_espn_team_crosswalk", "ncaa_org_id", "ncaa_team_id"),
    ("wbb", "ncaa_espn_team_crosswalk", "ncaa_org_id", "ncaa_team_id"),
    ("ncaa_baseball", "ncaa_baseball_espn_team_crosswalk", "ncaa_team_id", "ncaa_season_team_id"),
    ("ncaa_softball", "ncaa_softball_espn_team_crosswalk", "ncaa_team_id", "ncaa_season_team_id"),
]
PROVIDER_ID_COLUMNS = ["league", "id_system", "kind", "value", "team_id", "first_season", "last_season"]
# The {league}_groups releases' team_aliases (sdv-reference-data CONTRACT.md): each source's id, or for the name-only
# KenPom and Torvik its team name, becomes that source's id_system. Its other sources reach the index another way:
# ncaa (NCAA_CROSSWALKS), nba_stats / wnba_stats (nba_api), mlb (mlbstats), nhl (nhl_id), and cfbd, whose ids are ESPN's
TEAM_ALIAS_LEAGUES = ["nfl", "cfb", "nba", "wnba", "mbb", "wbb", "mlb", "nhl"]
TEAM_ALIAS_SOURCES = ["fox", "yahoo", "cbs", "sports247", "on3", "kenpom", "torvik"]
# (sdv league, ESPN sport, ESPN league) — the sdv-assets ESPN_LEAGUES list plus the college sports
ESPN_LEAGUES = [
    ("nfl", "football", "nfl"),
    ("nba", "basketball", "nba"),
    ("wnba", "basketball", "wnba"),
    ("mlb", "baseball", "mlb"),
    ("nhl", "hockey", "nhl"),
    ("cfb", "football", "college-football"),
    ("mbb", "basketball", "mens-college-basketball"),
    ("wbb", "basketball", "womens-college-basketball"),
    ("ufl", "football", "ufl"),
    ("nbagl", "basketball", "nba-development"),
    ("ncaa_baseball", "baseball", "college-baseball"),
    ("ncaa_softball", "baseball", "college-softball"),
    ("ncaa_mhockey", "hockey", "mens-college-hockey"),
    ("ncaa_whockey", "hockey", "womens-college-hockey"),
    ("cfl", "football", "cfl"),
    ("nbl", "basketball", "nbl"),
    # national teams, pooled by sport: an id two lists share is one team, its first list's row kept (the Olympic lists
    # name each team's gender; ESPN's fiba list repeats them and names none)
    ("fiba", "basketball", "mens-olympics-basketball"),
    ("fiba", "basketball", "womens-olympics-basketball"),
    ("fiba", "basketball", "fiba"),
    ("iihf", "hockey", "olympics-mens-ice-hockey"),
    ("iihf", "hockey", "olympics-womens-ice-hockey"),
    ("pll", "lacrosse", "pll"),
    ("nll", "lacrosse", "nll"),
    ("afl", "australian-football", "afl"),
    ("nrl", "rugby-league", "3"),
    ("tgl", "golf", "tgl"),
    ("wtgl", "golf", "wtgl"),
    ("ncaa_mlacrosse", "lacrosse", "mens-college-lacrosse"),
    ("ncaa_wlacrosse", "lacrosse", "womens-college-lacrosse"),
    ("ncaa_mvolleyball", "volleyball", "mens-college-volleyball"),
    ("ncaa_wvolleyball", "volleyball", "womens-college-volleyball"),
    ("ncaa_fieldhockey", "field-hockey", "womens-college-field-hockey"),
    ("ncaa_mwaterpolo", "water-polo", "mens-college-water-polo"),
    ("ncaa_wwaterpolo", "water-polo", "womens-college-water-polo"),
]
# Leagues whose ESPN site list is short or empty (college lacrosse, field hockey, water polo) though the archive holds
# their teams: Core v2's list completes them, as sdv-assets' espn_more capture does (fetch_espn_list)
ESPN_CORE_LISTED = {
    "pll", "nll", "afl", "nrl", "tgl", "wtgl", "ncaa_mlacrosse", "ncaa_wlacrosse", "ncaa_mvolleyball",
    "ncaa_wvolleyball", "ncaa_fieldhockey", "ncaa_mwaterpolo", "ncaa_wwaterpolo",
}  # fmt: skip
ESPN_CORE = "https://sports.core.api.espn.com/v2/sports"
# The college baseball and softball releases carry ESPN-keyed rows (team_id_source "espn") through sdv-reference-data's
# NCAA -> ESPN crosswalks; college hockey's conference ids are the reference data's group ids (USCHO-derived)
GROUP_LEAGUES = [
    "nfl",
    "nba",
    "wnba",
    "mlb",
    "nhl",
    "cfb",
    "mbb",
    "wbb",
    "ncaa_baseball",
    "ncaa_softball",
    "ncaa_mhockey",
    "ncaa_whockey",
]
MILB_SPORT_IDS = [11, 12, 13, 14, 16]
# Leagues whose teams list abbreviations differ from the ones ESPN's per-team endpoint, scores and standings use
# (college baseball: NCST in the list, NCSU everywhere else): espn_abbrs.csv keeps the per-team ones
ESPN_TEAM_ENDPOINT_LEAGUES = ["ncaa_baseball", "ncaa_softball"]
# Teams the archive holds that ESPN's teams list omits, whose per-team endpoint has the abbreviation ESPN uses
# elsewhere (UTRGV, college football from 2025: RGV): (sdv league, ESPN sport, ESPN league, team id)
ESPN_TEAM_ENDPOINT_TEAMS = [("cfb", "football", "college-football", "292")]
# Teams the archive holds that ESPN's men's or women's college basketball teams list omits (and so had no abbreviation
# alias), whose abbreviation comes from ESPN's Core API per season (sports.core.api.espn.com .../seasons/{year}/teams/
# {id}; ESPN's season is its ending year, 2026 = 2025-26), asked for the seasons ending in the calendar year before,
# of and after the run: an October 2026 run asks 2025-2027, 2027 (2026-27) being the current season. Measured
# 2026-10-12 (abbreviation; the season's group, from the team's `groups` $ref, and that group's parent):
#   mbb 2815 Lindenwood        LIN   2025-2027 Ohio Valley Conference, NCAA Division I
#   mbb 2511 Queens            QUC   2025-2027 Atlantic Sun Conference, NCAA Division I
#   mbb 2598 Saint Francis     SFPA  2025-2026 Northeast Conference, NCAA Division I; 2027 Non-NCAA Division I
#   mbb 88   Southern Indiana  USI   2025-2027 Ohio Valley Conference, NCAA Division I
#   wbb 2385 Mercyhurst        MERC  2025-2027 Northeast Conference, NCAA Division I (2022-2024 Non-NCAA Division I)
#   wbb 2598 Saint Francis     SFPA  2025-2026 Northeast Conference, NCAA Division I; 2027 Non-NCAA Division I
# Every team kept its abbreviation across the three seasons, so the rows are open-ended. The other list carries each
# of them (wbb lists Lindenwood, Queens, Southern Indiana; mbb lists Mercyhurst), Saint Francis in neither.
ESPN_CORE_TEAMS = [
    ("mbb", "basketball", "mens-college-basketball", "2815"),
    ("mbb", "basketball", "mens-college-basketball", "2511"),
    ("mbb", "basketball", "mens-college-basketball", "2598"),
    ("mbb", "basketball", "mens-college-basketball", "88"),
    ("wbb", "basketball", "womens-college-basketball", "2385"),
    ("wbb", "basketball", "womens-college-basketball", "2598"),
]
ESPN_CORE_TEAM_URL = "https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{el}/seasons/{season}/teams/{team_id}"
ESPN_ABBR_COLUMNS = ["league", "team_id", "abbreviation", "display_name", "valid_from", "valid_to"]
# Leagues whose earlier seasons' codes the teams list no longer shows (UFL 2024-25's BIR, ARL; the defunct XFL's):
# (sdv league, ESPN sport, ESPN league, first season, last season or None for the current year)
ESPN_SEASON_LEAGUES = [("ufl", "football", "ufl", 2024, None), ("xfl", "football", "xfl", 2020, 2023)]
# Leagues whose scoreboards use teams the index would lack, missing from ESPN's teams list (women's college hockey:
# Minnesota State as 24059 beside the listed 2364, Delaware) or from the archive (men's: SUNY Morrisville):
# espn_unlisted_teams.csv keeps those teams. Seasons as in ESPN_SEASON_LEAGUES.
ESPN_UNLISTED_LEAGUES = [
    ("ncaa_whockey", "hockey", "womens-college-hockey", 2025, None),
    ("ncaa_mhockey", "hockey", "mens-college-hockey", 2023, None),
]
ESPN_TEAM_COLUMNS = [
    "league",
    "team_id",
    "abbreviation",
    "display_name",
    "short_display_name",
    "location",
    "nickname",
    "color",
    "alternate_color",
]
# The per-team endpoint of the archive's ESPN-keyed teams the teams list gives no color (espn_colors.csv): the list
# leagues, plus soccer and rugby union (one id space each; "all" answers for any team) and the defunct XFL. ESPN's
# cricket team endpoints answer 400 for every league, so cricket has none.
ESPN_COLOR_SLUGS = {league: (sport, el) for league, sport, el in reversed(ESPN_LEAGUES)} | {  # a league's first
    "soccer": ("soccer", "all"),
    "rugby": ("rugby", "all"),
    "xfl": ("football", "xfl"),
}
# ESPN's college sports, in the order the build asks them for a school's colors (by exact name: tools/build_index.py)
ESPN_NEW_COLLEGE = [
    "ncaa_mlacrosse", "ncaa_wlacrosse", "ncaa_mvolleyball", "ncaa_wvolleyball", "ncaa_fieldhockey", "ncaa_mwaterpolo",
    "ncaa_wwaterpolo",
]  # fmt: skip
ESPN_COLLEGE = [
    "cfb", "mbb", "wbb", "ncaa_baseball", "ncaa_softball", "ncaa_mhockey", "ncaa_whockey", *ESPN_NEW_COLLEGE,
]  # fmt: skip
# The ones that key a team by its school, one id across them (Boston College is 103 in each): of the ids two of these
# lists share, 95-100% name the same location (October 2026). College baseball and softball number their own teams: of
# the 182, 107 and 108 ids they share with football and the basketball lists, none names the same location. A school
# with no color in its own sport is asked in the others, and the build keeps a color only from the same location.
# Lacrosse, volleyball, field hockey and water polo key by school too: of the 689 of their ids another college list
# has, 685 name the same location, and the other four spell one school two ways (December 2026).
ESPN_SCHOOL_IDS = ["cfb", "mbb", "wbb", "ncaa_mhockey", "ncaa_whockey", *ESPN_NEW_COLLEGE]
ESPN_COLOR_COLUMNS = ["league", "team_id", "espn_league", "display_name", "location", "color", "alternate_color"]
LOGO_COLOR_COLUMNS = ["league", "team_id", "primary", "secondary", "sha256"]
# F1 (f1_teams.csv): constructors by Jolpica's constructor_id (sdv-py's F1 key), named as Jolpica's latest season with
# each, colored by OpenF1's team_colour from its latest session. OpenF1 names teams, so the crosswalk is curated: an
# OpenF1 team name it lacks fails the fetch (never match by name). OpenF1 starts in 2023, so the 2019-2022-only
# constructors (racing_point, renault, toro_rosso) take their logo's colors.
JOLPICA_CONSTRUCTORS_URL = "https://api.jolpi.ca/ergast/f1/{year}/constructors.json?limit=100"
OPENF1_URL = "https://api.openf1.org/v1/{table}"
OPENF1_CONSTRUCTORS = {
    "Alfa Romeo": "alfa",
    "AlphaTauri": "alphatauri",
    "Alpine": "alpine",
    "Aston Martin": "aston_martin",
    "Audi": "audi",
    "Cadillac": "cadillac",
    "Ferrari": "ferrari",
    "Haas F1 Team": "haas",
    "Kick Sauber": "sauber",
    "McLaren": "mclaren",
    "Mercedes": "mercedes",
    "RB": "rb",
    "Racing Bulls": "rb",
    "Red Bull Racing": "red_bull",
    "Williams": "williams",
}
F1_COLUMNS = ["team_id", "name", "color"]
# F1 driver headshots (src/sdvplot/data/f1_headshots.csv, --f1-headshots-only): formula1.com's photos are not free to
# reuse, so each Jolpica driver since 2002 (the F1 marks' first season) takes the image Wikidata gives his Wikipedia
# article (P18), on Wikimedia Commons, when that file carries a free license; the license and its required attribution
# are kept for credit. Only URLs robots.txt allows: article pages, Special:EntityData/*.json and Commons file pages
# (never /w/api.php). Sequential, one request a second; a 403 or 429 stops the fetch.
JOLPICA_DRIVERS_URL = "https://api.jolpi.ca/ergast/f1/{year}/drivers.json?limit=100"
F1_HEADSHOT_FIRST_SEASON = 2002  # the index's first F1 season
WIKIDATA_ENTITY_URL = "https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
COMMONS_FILE_URL = "https://commons.wikimedia.org/wiki/File:{name}"
COMMONS_THUMB_URL = "https://upload.wikimedia.org/wikipedia/commons/thumb/{a}/{ab}/{name}/{width}px-{name}"
F1_HEADSHOT_WIDTH = 330  # one of Wikimedia's standard thumbnail widths
F1_HEADSHOT_COLUMNS = ["driver_id", "name", "url", "license", "artist", "file"]
FREE_LICENSE = re.compile(r"^(CC0( 1\.0)?|Public domain|CC BY(-SA)? [0-9.]+( [A-Za-z-]+)?)$")
PACKAGE_DATA = Path(__file__).resolve().parents[1] / "src" / "sdvplot" / "data"


def _write(name: str, rows: list[dict], columns: list[str], out: Path) -> None:
    if not rows:
        raise RuntimeError(f"{name}: source returned no rows; refusing to write an empty snapshot")
    out.mkdir(exist_ok=True)
    rows = sorted(rows, key=lambda r: tuple(str(r.get(c, "")) for c in columns))
    with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{name}.csv: {len(rows)} rows")


def espn_team_row(league: str, t: dict) -> dict:
    """One ESPN team object as an espn_teams.csv row (ESPN names a team with no nickname "Seattle University null")."""
    return {
        "league": league,
        "team_id": str(t["id"]),
        "abbreviation": t.get("abbreviation"),
        "display_name": re.sub(r"\s+null$", "", t.get("displayName") or "") or None,
        "short_display_name": t.get("shortDisplayName"),
        "location": t.get("location"),
        "nickname": t.get("name"),
        "color": t.get("color"),
        "alternate_color": t.get("alternateColor"),
    }


def espn_rows(league: str, payload: dict) -> list[dict]:
    return [espn_team_row(league, t["team"]) for t in payload["sports"][0]["leagues"][0]["teams"]]


def fetch_espn_list(s: requests.Session, hosts: list[str], league: str, sport: str, el: str) -> list[dict]:
    """One ESPN league's teams list as espn_teams.csv rows. An ESPN_CORE_LISTED league also takes each team only Core
    v2 lists, from its own Core resource. A negative id is a bracket placeholder ("TBD"), never a team. ``hosts`` loses
    a host that answers 403 (R7: site.web.* may from some networks)."""
    while True:
        r = s.get(f"https://{hosts[0]}/apis/site/v2/sports/{sport}/{el}/teams?limit=1000", timeout=60)
        if r.status_code != 403 or len(hosts) == 1:
            break
        print(f"ESPN host {hosts[0]} returned 403; falling back to {hosts[1]}")
        hosts.pop(0)
    r.raise_for_status()
    rows = espn_rows(league, r.json())
    if league in ESPN_CORE_LISTED:
        known = {row["team_id"] for row in rows}
        teams = f"{ESPN_CORE}/{sport}/leagues/{el}/teams"
        ids = [re.search(r"/teams/(-?\d+)", i["$ref"]).group(1) for i in _get(s, f"{teams}?limit=1000").json()["items"]]
        for team_id in ids:
            if team_id not in known and not team_id.startswith("-"):
                rows.append(espn_team_row(league, _get(s, f"{teams}/{team_id}").json()))
    return [row for row in rows if not row["team_id"].startswith("-")]


def fetch_espn_rugby(s: requests.Session, hosts: list[str]) -> list[dict]:
    """Every rugby union team ESPN lists: clubs and countries share one id space over its competitions (league ids are
    numbers), so they are one ``rugby`` league, as soccer's clubs are. A competition with no season answers 404."""
    refs = [i["$ref"] for i in _get(s, f"{ESPN_CORE}/rugby/leagues?limit=1000").json()["items"]]
    rows = []
    for el in (ref.split("/leagues/")[1].split("?")[0] for ref in refs):
        r = s.get(f"https://{hosts[0]}/apis/site/v2/sports/rugby/{el}/teams?limit=1000", timeout=60)
        if r.status_code != 404:
            r.raise_for_status()
            rows += [row for row in espn_rows("rugby", r.json()) if not row["team_id"].startswith("-")]
    return rows


def espn_team_abbr_row(league: str, payload: dict) -> dict | None:
    """One per-team endpoint payload as an espn_abbrs.csv row (current: no seasons); None for a placeholder team
    with no abbreviation (ESPN's "TBD")."""
    t = payload["team"]
    if not t.get("abbreviation"):
        return None
    return {"league": league, "team_id": str(t["id"]), "abbreviation": t["abbreviation"],
            "display_name": t.get("displayName"), "valid_from": "", "valid_to": ""}  # fmt: skip


def espn_season_abbr_rows(league: str, scoreboards: dict[int, dict]) -> list[dict]:
    """The team codes and names in a league's scoreboards, one row per (team, abbreviation, name) with the first and
    last season it appears in."""
    seen: dict[tuple, list[int]] = {}
    for season, payload in scoreboards.items():
        for event in payload.get("events", []):
            for c in event["competitions"][0]["competitors"]:
                t = c["team"]
                seen.setdefault((str(t["id"]), t.get("abbreviation"), t.get("displayName")), []).append(season)
    return [
        dict(zip(ESPN_ABBR_COLUMNS, (league, *key, min(s), max(s)), strict=True)) for key, s in seen.items() if key[1]
    ]


def fetch_espn_season_abbrs(s: requests.Session, host: str) -> list[dict]:
    """espn_season_abbr_rows for every ESPN_SEASON_LEAGUES league, from each season's scoreboard."""
    rows = []
    for league, sport, el, first, last in ESPN_SEASON_LEAGUES:
        url = f"https://{host}/apis/site/v2/sports/{sport}/{el}/scoreboard?dates={{}}&limit=1000"
        seasons = range(first, (last or dt.date.today().year) + 1)
        got = espn_season_abbr_rows(league, {y: _get(s, url.format(y)).json() for y in seasons})
        if not got:
            raise RuntimeError(f"espn: no scoreboard teams for {league}")
        rows += got
    return rows


def unlisted_team_ids(scoreboards: list[dict], listed: set[str]) -> list[str]:
    """The team ids scoreboards use that ``listed`` lacks (ESPN's "TBD" placeholders, ids <= 0, aside)."""
    ids = {
        c["team"]["id"]
        for payload in scoreboards
        for event in payload.get("events", [])
        for c in event["competitions"][0]["competitors"]
    }
    return sorted(i for i in ids if i.isdigit() and int(i) > 0 and i not in listed)


def fetch_espn_unlisted_teams(s: requests.Session, host: str, espn: list[dict], archived: list[dict]) -> list[dict]:
    """espn_teams.csv rows, from the per-team endpoint, for the ESPN_UNLISTED_LEAGUES teams the scoreboards use that
    ESPN's teams list (``espn``) or the archive (``archived``, manifest_team_rows) lacks."""
    rows = []
    for league, sport, el, first, last in ESPN_UNLISTED_LEAGUES:
        base = f"https://{host}/apis/site/v2/sports/{sport}/{el}"
        boards = [  # one month at a time: a year of men's college hockey passes the scoreboard's 1,000-event cap
            _get(s, f"{base}/scoreboard?dates={y}{m:02d}&limit=1000").json()
            for y in range(first, (last or dt.date.today().year) + 1)
            for m in range(1, 13)
        ]
        listed = {t["team_id"] for t in espn if t["league"] == league}
        listed &= {t["team_id"] for t in archived if t["league"] == league}
        rows += [
            espn_team_row(league, _get(s, f"{base}/teams/{i}").json()["team"])
            for i in unlisted_team_ids(boards, listed)
        ]
    return rows


def fetch_espn_team_abbrs(s: requests.Session, host: str, espn: list[dict]) -> list[dict]:
    """The per-team endpoint's abbreviation of every ESPN_TEAM_ENDPOINT_LEAGUES team in ``espn`` and of each
    ESPN_TEAM_ENDPOINT_TEAMS team (one request each)."""
    slugs = {league: (sport, el) for league, sport, el in ESPN_LEAGUES}
    wanted = [
        (t["league"], *slugs[t["league"]], t["team_id"]) for t in espn if t["league"] in ESPN_TEAM_ENDPOINT_LEAGUES
    ]
    rows = []
    for league, sport, el, team_id in [*wanted, *ESPN_TEAM_ENDPOINT_TEAMS]:
        payload = _get(s, f"https://{host}/apis/site/v2/sports/{sport}/{el}/teams/{team_id}").json()
        rows.append(espn_team_abbr_row(league, payload))
    return [r for r in rows if r is not None]


def espn_core_abbr_rows(league: str, team_id: str, seasons: dict[int, dict | None]) -> list[dict]:
    """One team's Core API payloads by season (None: no such season) as espn_abbrs.csv rows, one per run of
    consecutive seasons with the same (abbreviation, name), as mlbstats_history_rows: a code used, dropped and used
    again is two runs, never one spanning the other code. A run that reaches the first or last season that answered
    stays open on that side: the code is the team's beyond the seasons asked."""
    got = {y: (t["abbreviation"], t.get("displayName")) for y, t in seasons.items() if t and t.get("abbreviation")}
    if not got:
        return []
    runs: dict[tuple, list[list[int]]] = {}
    for y in sorted(got):
        spans = runs.setdefault(got[y], [])
        if spans and spans[-1][1] == y - 1:
            spans[-1][1] = y
        else:
            spans.append([y, y])
    first, last = min(got), max(got)
    return [
        {"league": league, "team_id": team_id, "abbreviation": abbr, "display_name": name,
         "valid_from": "" if lo == first else lo, "valid_to": "" if hi == last else hi}
        for (abbr, name), spans in runs.items() for lo, hi in spans
    ]  # fmt: skip


def fetch_espn_core_abbrs(s: requests.Session) -> list[dict]:
    """espn_core_abbr_rows for each ESPN_CORE_TEAMS team, from the seasons ending in the calendar year before, of and
    after today's (ESPN's ending-year seasons: an October 2026 run asks 2025-2027, 2027 the current season), one at a
    time (Core v2 answers bursts with 403s). A 404 is a season ESPN does not have yet."""
    year = dt.date.today().year
    rows = []
    for league, sport, el, team_id in ESPN_CORE_TEAMS:
        seasons: dict[int, dict | None] = {}
        for season in range(year - 1, year + 2):
            r = s.get(ESPN_CORE_TEAM_URL.format(sport=sport, el=el, season=season, team_id=team_id), timeout=60)
            if r.status_code != 404:
                r.raise_for_status()
            seasons[season] = r.json() if r.ok else None
        got = espn_core_abbr_rows(league, team_id, seasons)
        if not got:
            raise RuntimeError(f"espn core: no abbreviation for {league} {team_id}")
        rows += got
    return rows


# ESPN's stand-in colors, not a team's: black alone (317 college football teams, 61 college baseball, 60 softball, 25
# women's and 15 men's basketball, all newer or smaller programs) or black with its stock red (282 soccer clubs from the
# per-team endpoint; 157 more black on black), measured October 2026. tools/build_index.py drops them the same way.
ESPN_PLACEHOLDER = ("000000", {"", "000000", "c60000"})  # (primary, the secondaries it comes with; "" = none)


def _hex6(color: str | None) -> str:
    """A color as six lowercase hex digits, or "" when it is not one."""
    c = str(color or "").strip().lstrip("#").lower()
    return c if re.fullmatch(r"[0-9a-f]{6}", c) else ""


def espn_has_color(color: str | None, alternate: str | None) -> bool:
    """Whether ESPN gives a team a color of its own: a valid primary that is not ESPN_PLACEHOLDER."""
    primary, alts = ESPN_PLACEHOLDER
    return bool(_hex6(color)) and not (_hex6(color) == primary and _hex6(alternate) in alts)


def espn_color_targets(manifest: list[dict], unlisted: list[dict], listed: list[dict]) -> list[tuple[str, str]]:
    """(league, team_id) of the archive's and the scoreboards' (``unlisted``) ESPN-keyed teams in an ESPN_COLOR_SLUGS
    league that ESPN's teams list (``listed``) or the scoreboard snapshot gives no color. ESPN-keyed: an ESPN mark with
    a numeric id, or a scoreboard team. An id another identity source also keys in the league (an ncaa.com id) may be
    a different team, so it is left out."""
    teams = {(r["league"], r["team_id"]) for r in [*manifest_team_rows(manifest), *unlisted]}
    marks = [r for r in manifest if _is_team_row(r)]
    keyed = {(r["league"], r["entity_id"]) for r in marks if r["source"] == "espn" and r["entity_id"].isdigit()}
    keyed |= {(r["league"], r["team_id"]) for r in unlisted}
    other = {(r["league"], r["entity_id"]) for r in marks if r["source"] in IDENTITY_SOURCES - {"espn"}}
    colored = {
        (r["league"], r["team_id"]) for r in [*listed, *unlisted] if espn_has_color(r["color"], r["alternate_color"])
    }
    return sorted(k for k in teams & keyed - other - colored if k[0] in ESPN_COLOR_SLUGS)


def espn_color_row(league: str, team_id: str, espn_league: str, t: dict) -> dict:
    """One per-team endpoint payload's team as an espn_colors.csv row."""
    return {
        "league": league,
        "team_id": team_id,
        "espn_league": espn_league,
        "display_name": t.get("displayName"),
        "location": t.get("location"),
        "color": t.get("color"),
        "alternate_color": t.get("alternateColor"),
    }


def fetch_espn_colors(s: requests.Session, host: str, targets: list[tuple[str, str]]) -> list[dict]:
    """The per-team endpoint's row for each target in its own league, and for a team of an ESPN_SCHOOL_IDS league it
    gives no color, the same id's row in the others until one has a color. A team its own league does not know stops
    there (no school to compare with); a 400/404 elsewhere is a sport the school does not play."""
    from concurrent.futures import ThreadPoolExecutor

    def one(target: tuple[str, str]) -> list[dict]:
        league, team_id = target
        rows = []
        for lg in [league, *(c for c in ESPN_SCHOOL_IDS if c != league and league in ESPN_SCHOOL_IDS)]:
            sport, el = ESPN_COLOR_SLUGS[lg]
            url = f"https://{host}/apis/site/v2/sports/{sport}/{el}/teams/{team_id}"
            for wait in (2, 4, 8, 16, 0):  # ESPN's edge answers a burst with a passing 403 or 429
                r = s.get(url, timeout=60)
                if r.status_code not in (403, 429) and r.status_code < 500 or not wait:
                    break
                time.sleep(wait)
            if r.status_code not in (400, 404):
                r.raise_for_status()
            t = r.json().get("team") if r.ok else None  # site.web answers some unknown ids 200 with no team
            if not t or str(t.get("id")) != team_id:  # no such team here; never another team's colors
                if lg == league:
                    break
                continue
            rows.append(espn_color_row(league, team_id, lg, t))
            if espn_has_color(t.get("color"), t.get("alternateColor")):
                break
        return rows

    with ThreadPoolExecutor(2) as pool:  # Site v2 tolerates a couple at once; Core v2 would not
        return [row for rows in pool.map(one, targets) for row in rows]


LOGO_SIZE = 128  # px, longest side: enough pixels to count colors, small enough to decode thousands
LOGO_ALPHA = 200  # opaque enough to be the mark, not an anti-aliased edge
LOGO_MIN_SHARE = 0.03  # a cluster smaller than this share of the opaque pixels is an edge blend, not a team color
LOGO_MIN_DISTANCE = 64  # RGB distance below which two clusters are shades of one color


def logo_colors(img: Image.Image) -> tuple[str, str | None] | None:
    """A logo's two dominant colors as "#rrggbb". The opaque pixels are median-cut to 12 colors and the clusters of at
    least LOGO_MIN_SHARE ranked: colors first, then dark and mid neutrals (black, grays), then near-white, each by pixel
    count. The primary is the first; the secondary the next one LOGO_MIN_DISTANCE or more from it (None if none is).
    None for an image with no opaque pixel."""
    from PIL import Image

    px = [p[:3] for p in img.convert("RGBA").get_flattened_data() if p[3] >= LOGO_ALPHA]
    if not px:
        return None
    strip = Image.new("RGB", (len(px), 1))
    strip.putdata(px)
    q = strip.quantize(colors=12, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette() or []
    clusters = [(n, tuple(pal[3 * i : 3 * i + 3])) for n, i in q.getcolors() or [] if n >= LOGO_MIN_SHARE * len(px)]

    def rank(c: tuple[int, tuple]) -> tuple:
        n, rgb = c
        hi, lo = max(rgb), min(rgb)
        neutral = hi < 40 or (hi - lo) < 0.2 * hi  # HSV value under 0.15, or saturation under 0.2
        return (neutral and lo > 230, neutral, -n, rgb)

    ranked = [rgb for _, rgb in sorted(clusters, key=rank)]
    if not ranked:
        return None
    primary = ranked[0]
    far = (c for c in ranked[1:] if sum((a - b) ** 2 for a, b in zip(c, primary, strict=True)) >= LOGO_MIN_DISTANCE**2)
    secondary = next(far, None)
    return "#{:02x}{:02x}{:02x}".format(*primary), ("#{:02x}{:02x}{:02x}".format(*secondary) if secondary else None)


def fetch_logo_colors(teams: list[tuple[str, str]], before: list[dict] | None = None) -> list[dict]:
    """logo_colors of each team's current default logo, the mark logo_image() draws (through the bundled index, so a
    team newer than it waits for the next run). Every archived team with a logo gets a row, published colors or not: the
    build only reaches for one when no source publishes colors, and the others measure the method (tests).

    ``before`` is the committed logo_colors.csv: an image already measured (same sha256) keeps its colors. The quantizer
    splits close clusters differently from one machine to the next, which moved 136 teams' colors on an unchanged logo
    (2026-12-22). To measure every logo again after changing logo_colors(), delete the file first."""
    import warnings
    from concurrent.futures import ThreadPoolExecutor

    from sdvplot._images import load_mark_image
    from sdvplot._index import _leagues, data_dir
    from sdvplot._marks import select_mark

    known = _leagues(str(data_dir()))  # a league the bundled index lacks would raise: it waits for the next run too
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # a team with no logo: a warning and None
        chosen = {key: select_mark(key[1], key[0]) for key in teams if key[0] in known}
    found = {r["sha256"]: (r["primary"], r["secondary"]) for r in before or []}
    marks = {row["sha256"]: row for row in chosen.values() if row and row["sha256"] not in found}

    # one decode per mark, never two threads on one file (teams share marks; Windows refuses replacing an open file)
    with ThreadPoolExecutor(8) as pool:  # the archive CDN: content-addressed, cached
        found |= zip(marks, pool.map(lambda r: logo_colors(load_mark_image(r, LOGO_SIZE)), marks.values()), strict=True)
    return [
        {"league": league, "team_id": team_id, "primary": got[0], "secondary": got[1] or "", "sha256": row["sha256"]}
        for (league, team_id), row in chosen.items()
        if row and (got := found[row["sha256"]])
    ]


def fetch_colors(s: requests.Session, host: str, manifest: list[dict], listed: list[dict], unlisted: list[dict],
                 write: Callable[[str, list[dict], list[str]], None]) -> None:  # fmt: skip
    """espn_colors.csv and logo_colors.csv (``--colors-only`` refreshes just these two)."""
    write("espn_colors", fetch_espn_colors(s, host, espn_color_targets(manifest, unlisted, listed)), ESPN_COLOR_COLUMNS)
    teams = sorted({(r["league"], r["team_id"]) for r in manifest_team_rows(manifest)})
    committed = OUT / "logo_colors.csv"
    before = list(csv.DictReader(io.StringIO(committed.read_text(encoding="utf-8")))) if committed.exists() else []
    write("logo_colors", fetch_logo_colors(teams, before), LOGO_COLOR_COLUMNS)


def publish_staged(stage: Path, out: Path) -> None:
    """Move every staged snapshot into `out` (only called once every source has succeeded)."""
    out.mkdir(exist_ok=True)
    for f in sorted(stage.glob("*.csv")):
        shutil.move(str(f), out / f.name)  # stage is on /tmp: a different filesystem, so no os.replace


def _get(s: requests.Session, url: str, **kw) -> requests.Response:
    r = s.get(url, timeout=kw.pop("timeout", 60), **kw)
    r.raise_for_status()
    return r


def drop_excluded(rows: list[dict], excluded: list[dict]) -> list[dict]:
    """The manifest without data-raw/curated/excluded_marks.csv's (league, source, entity_id) rows: the interleague and
    exhibition opponents HockeyTech lists on a league's season team lists."""
    drop = {(e["league"], e["source"], e["entity_id"]) for e in excluded}
    return [r for r in rows if (r["league"], r["source"], r["entity_id"]) not in drop]


def _is_team_row(r: dict) -> bool:
    return r["level"] == "team"


def _name_rank(r: dict) -> tuple:
    """Current name wins: open-ended valid_to, then latest valid_to, latest last_seen, then the name."""
    return (r["valid_to"] == "", r["valid_to"], r["last_seen"], r["entity_name"])


def manifest_team_rows(rows: list[dict]) -> list[dict]:
    latest: dict[tuple[str, str], dict] = {}
    for r in rows:
        identity = r["source"] in IDENTITY_SOURCES or LEAGUE_IDENTITY_SOURCES.get(r["source"]) == r["league"]
        if r["source"] == "espn" and not r["entity_id"].isdigit():
            identity = False  # abbreviation-keyed historic logo rows: marks only, not teams
        if not _is_team_row(r) or not identity:
            continue
        key = (r["league"], r["entity_id"])
        if key not in latest or _name_rank(r) > _name_rank(latest[key]):
            latest[key] = r
    return [
        {"league": lg, "team_id": tid, "name": r["entity_name"], "program": r["program"]}
        for (lg, tid), r in sorted(latest.items())
    ]


MARK_COLUMNS = ["league", "source", "entity_id", "entity_name", "valid_from", "valid_to"]


def manifest_mark_rows(rows: list[dict]) -> list[dict]:
    seen = {tuple(r[c] for c in MARK_COLUMNS) for r in rows if _is_team_row(r)}
    return [dict(zip(MARK_COLUMNS, k, strict=True)) for k in sorted(seen)]


# The conference, league and division marks (the NHL files its division marks as "division"), with the source URL the
# archive copied: tools/build_index.py checks that every mark data-raw/curated/non_team_rows.csv names is one of them
CONFERENCE_MARK_COLUMNS = ["level", "league", "source", "entity_id", "entity_name", "url"]
NON_TEAM_LEVELS = ("conference", "league", "division")


def manifest_conference_rows(rows: list[dict]) -> list[dict]:
    seen = {tuple(r[c] for c in CONFERENCE_MARK_COLUMNS) for r in rows if r["level"] in NON_TEAM_LEVELS}
    return [dict(zip(CONFERENCE_MARK_COLUMNS, k, strict=True)) for k in sorted(seen)]


def nhl_rows(teams_payload: dict, franchise_payload: dict) -> list[dict]:
    fran = {f["id"]: f for f in franchise_payload["data"]}
    out = []
    for t in teams_payload["data"]:
        f = fran.get(t.get("franchiseId"), {})
        out.append(
            {
                "nhl_id": str(t["id"]),
                "franchise_id": str(t.get("franchiseId") or ""),
                "tri_code": t.get("triCode"),
                "full_name": t.get("fullName"),
                "franchise_full_name": f.get("fullName"),
                "franchise_common_name": f.get("teamCommonName"),
            }
        )
    return out


def ncaa_rows(xwalk: dict[str, str]) -> list[dict]:
    return [{"league": "cfb", "ncaa_id": str(k), "team_id": str(v)} for k, v in xwalk.items()]


SR_COLUMNS = ["league", "team_code", "team_name", "valid_from", "valid_to"]


def sr_code_rows(rows: list[dict]) -> list[dict]:
    """One row per (league, team_code): its latest Sports Reference team name and the seasons SR used it. The
    per-season capture is private (R47); only this aggregate, all the build needs, is written."""
    seasons: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for r in rows:
        seasons.setdefault((r["league"], r["team_code"]), []).append((int(r["season"]), r["team_name"]))
    return [
        {"league": lg, "team_code": code, "team_name": max(s)[1], "valid_from": min(s)[0], "valid_to": max(s)[0]}
        for (lg, code), s in seasons.items()
    ]


SR_RUN_COLUMNS = ["league", "team_code", "valid_from", "valid_to"]


def sr_logo_run_rows(rows: list[dict]) -> list[dict]:
    """One row per (league, team_code): the seasons of the latest logo Sports Reference shows for the code, from
    sdv-assets-private's manifest/sr_logo_change_points.csv. Only the season window is written, never the image or
    its checksum (R47); tools/build_index.py dates each team's current mark with it."""
    latest: dict[tuple[str, str], tuple[int, int]] = {}
    for r in rows:
        k, run = (r["league"], r["team_code"]), (int(r["season_from"]), int(r["season_to"]))
        latest[k] = max(latest.get(k, run), run)
    return [
        {"league": lg, "team_code": code, "valid_from": a, "valid_to": b}
        for (lg, code), (a, b) in sorted(latest.items())
    ]


MLB_HISTORY_COLUMNS = ["mlbstats_id", "abbreviation", "team_code", "name", "valid_from", "valid_to"]
MLB_FIRST_SEASON = 1901


def mlbstats_history_rows(seasons: dict[int, list[dict]]) -> list[dict]:
    """The MLB Stats API codes of today's franchises over time: one row per run of consecutive seasons with the same
    (id, abbreviation, teamCode, name). API team ids are franchise ids (the 1960 Kansas City Athletics are 133, the
    Athletics today), so a code maps to the franchise that used it. Clubs absent from the latest season (the Negro
    League and Federal League teams sportId=1 also lists) have no ESPN team and are left out."""
    current = {t["id"] for t in seasons[max(seasons)]}
    runs: dict[tuple, list[list[int]]] = {}
    for season in sorted(seasons):
        for t in seasons[season]:
            if t["id"] not in current:
                continue
            key = (str(t["id"]), t.get("abbreviation"), t.get("teamCode"), t.get("name"))
            spans = runs.setdefault(key, [])
            if spans and spans[-1][1] == season - 1:
                spans[-1][1] = season
            else:
                spans.append([season, season])
    return [
        dict(zip(MLB_HISTORY_COLUMNS, (*key, lo, hi), strict=True)) for key, spans in runs.items() for lo, hi in spans
    ]


def fetch_mlbstats_seasons(s: requests.Session, last: int) -> dict[int, list[dict]]:
    """Every big-league season's teams, MLB_FIRST_SEASON to ``last`` (plain http: see fetch_all)."""
    out = {}
    for season in range(MLB_FIRST_SEASON, last + 1):
        r = s.get(f"http://statsapi.mlb.com/api/v1/teams?sportId=1&season={season}", timeout=60)
        r.raise_for_status()
        out[season] = r.json().get("teams", [])
        if not out[season]:
            raise RuntimeError(f"mlbstats: no teams for season {season}")
    return out


def main() -> None:
    import tempfile

    p = argparse.ArgumentParser()
    p.add_argument(
        "--sr-manifest",
        type=Path,
        help="sdv-assets-private manifest/sr_team_seasons.csv (its sr_logo_change_points.csv is read beside it)",
    )
    p.add_argument("--ncaa-xwalk", type=Path, help="ncaa-mfb-football-raw mfb/xwalk/espn_team_id.json")
    only = p.add_mutually_exclusive_group()  # each refreshes one part; two would silently run just the first
    only.add_argument(
        "--colors-only",
        action="store_true",
        help="refresh only espn_colors.csv and logo_colors.csv, from the committed ESPN team snapshots (no CFBD key)",
    )
    only.add_argument(
        "--teams-only",
        action="store_true",
        help="refresh only the archive's snapshots (manifest_*.csv), ESPN's teams lists (espn_teams.csv) and "
        "f1_teams.csv (Jolpica, OpenF1): no CFBD key",
    )
    only.add_argument(
        "--groups-only",
        action="store_true",
        help="refresh only groups_latest.csv, from the sportsdataverse-data {league}_groups releases",
    )
    only.add_argument(
        "--crosswalks-only",
        action="store_true",
        help="refresh only provider_ids.csv, from the sportsdataverse-data NCAA and WNBA crosswalk releases and the "
        "{league}_groups team_aliases",
    )
    only.add_argument(
        "--f1-headshots-only",
        action="store_true",
        help="refresh only src/sdvplot/data/f1_headshots.csv (Jolpica drivers, Wikidata images, Commons licenses)",
    )
    args = p.parse_args()
    if args.f1_headshots_only:  # package data, not a data-raw snapshot: headshot_url reads it at runtime
        s = requests.Session()
        s.headers.update(UA)
        _write("f1_headshots", fetch_f1_headshots(s), F1_HEADSHOT_COLUMNS, PACKAGE_DATA)
        return
    stage = Path(tempfile.mkdtemp(prefix="sdvplot-fetch-"))
    try:
        fetch_all(args, stage)
        publish_staged(stage, OUT)  # all sources succeeded
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def fetch_all(args: argparse.Namespace, stage: Path) -> None:
    def write(name: str, rows: list[dict], columns: list[str]) -> None:
        _write(name, rows, columns, stage)

    s = requests.Session()
    s.headers.update(UA)
    if args.groups_only or args.crosswalks_only:
        (fetch_groups if args.groups_only else fetch_crosswalks)(s, write)
        return

    text = _get(s, MANIFEST_URL, timeout=120).text
    manifest = drop_excluded(
        list(csv.DictReader(io.StringIO(text))),
        list(csv.DictReader(io.StringIO(EXCLUDED_MARKS.read_text(encoding="utf-8")))),
    )
    if args.colors_only:
        listed, unlisted = (
            list(csv.DictReader(io.StringIO((OUT / f"{n}.csv").read_text(encoding="utf-8"))))
            for n in ("espn_teams", "espn_unlisted_teams")
        )
        fetch_colors(s, ESPN_HOSTS[0], manifest, listed, unlisted, write)
        return
    archived = manifest_team_rows(manifest)
    write("manifest_teams", archived, ["league", "team_id", "name", "program"])
    write("manifest_marks", manifest_mark_rows(manifest), MARK_COLUMNS)
    write("manifest_conferences", manifest_conference_rows(manifest), CONFERENCE_MARK_COLUMNS)
    if not args.teams_only:  # --teams-only refreshes the manifest, ESPN and F1 team snapshots only
        soccer = list(csv.DictReader(io.StringIO(_get(s, SOCCER_COMPETITIONS_URL).text)))
        write("soccer_competitions", soccer, SOCCER_COMPETITION_COLUMNS)

    espn: list[dict] = []
    hosts = list(ESPN_HOSTS)
    for league, sport, el in ESPN_LEAGUES:
        got = fetch_espn_list(s, hosts, league, sport, el)
        if not got:
            raise RuntimeError(f"espn: no teams for {league} ({el})")
        espn += got
    rugby = fetch_espn_rugby(s, hosts)
    if not rugby:
        raise RuntimeError("espn: no rugby teams")
    espn += rugby
    espn = list({(t["league"], t["team_id"]): t for t in reversed(espn)}.values())  # a repeated id: its first row
    print(f"ESPN host used: {hosts[0]}")
    write("espn_teams", espn, ESPN_TEAM_COLUMNS)
    write("f1_teams", fetch_f1_teams(s, manifest), F1_COLUMNS)
    if args.teams_only:
        return
    unlisted = fetch_espn_unlisted_teams(s, hosts[0], espn, archived)
    write("espn_unlisted_teams", unlisted, ESPN_TEAM_COLUMNS)
    abbrs = fetch_espn_team_abbrs(s, hosts[0], espn) + fetch_espn_season_abbrs(s, hosts[0]) + fetch_espn_core_abbrs(s)
    write("espn_abbrs", abbrs, ESPN_ABBR_COLUMNS)
    fetch_colors(s, hosts[0], manifest, espn, unlisted, write)

    nfl = list(csv.DictReader(io.StringIO(_get(s, NFLVERSE_TEAMS_URL).text)))
    write("nflverse_teams", nfl, ["team_abbr", "team_name", "team_nick", "team_color", "team_color2", "team_logo_espn"])

    key = os.environ["CFBD_API_KEY"]
    cfbd = _get(s, "https://api.collegefootballdata.com/teams", headers={"Authorization": f"Bearer {key}"}).json()
    write(
        "cfbd_teams",
        [
            {
                "team_id": str(t["id"]),
                "school": t["school"],
                "abbreviation": t.get("abbreviation"),
                "alternate_names": "|".join(t.get("alternateNames") or []),
            }
            for t in cfbd
        ],
        ["team_id", "school", "abbreviation", "alternate_names"],
    )

    from nba_api.stats.static import teams as nba_teams

    write(
        "nba_api_teams",
        [
            {
                "nba_api_id": str(t["id"]),
                "abbreviation": t["abbreviation"],
                "nickname": t["nickname"],
                "full_name": t["full_name"],
            }
            for t in nba_teams.get_teams()
        ],
        ["nba_api_id", "abbreviation", "nickname", "full_name"],
    )

    nhl = nhl_rows(_get(s, NHL_TEAM_URL).json(), _get(s, NHL_FRANCHISE_URL).json())
    write(
        "nhl_teams",
        nhl,
        ["nhl_id", "franchise_id", "tri_code", "full_name", "franchise_full_name", "franchise_common_name"],
    )

    mlb: list[dict] = []
    direct = requests.Session()  # plain http, no proxy (the MLB Stats API https endpoint is blocked here)
    direct.trust_env = False
    direct.headers.update(UA)
    season = dt.date.today().year
    for sport_id in [1, *MILB_SPORT_IDS]:
        r = direct.get(f"http://statsapi.mlb.com/api/v1/teams?sportId={sport_id}&season={season}", timeout=60)
        r.raise_for_status()
        teams = r.json().get("teams", [])
        if not teams:
            raise RuntimeError(f"mlbstats: no teams for sportId={sport_id}")
        for t in teams:
            mlb.append(
                {
                    "sport_id": sport_id,
                    "mlbstats_id": str(t["id"]),
                    "abbreviation": t.get("abbreviation"),
                    "team_code": t.get("teamCode"),
                    "file_code": t.get("fileCode"),
                    "team_name": t.get("teamName"),
                    "name": t.get("name"),
                }
            )
    write(
        "mlbstats_teams",
        mlb,
        ["sport_id", "mlbstats_id", "abbreviation", "team_code", "file_code", "team_name", "name"],
    )
    write("mlbstats_history", mlbstats_history_rows(fetch_mlbstats_seasons(direct, season)), MLB_HISTORY_COLUMNS)
    fetch_groups(s, write)
    fetch_crosswalks(s, write)

    if args.ncaa_xwalk:
        xwalk = json.loads(args.ncaa_xwalk.read_text(encoding="utf-8"))
        write("ncaa_cfb_xwalk", ncaa_rows(xwalk), ["league", "ncaa_id", "team_id"])
    if args.sr_manifest:
        with open(args.sr_manifest, newline="", encoding="utf-8") as f:
            sr = list(csv.DictReader(f))
        write("sr_codes", sr_code_rows(sr), SR_COLUMNS)
        with open(args.sr_manifest.parent / "sr_logo_change_points.csv", newline="", encoding="utf-8") as f:
            write("sr_logo_runs", sr_logo_run_rows(list(csv.DictReader(f))), SR_RUN_COLUMNS)


def f1_team_rows(
    archived: list[dict], seasons: dict[int, dict], drivers: list[dict], meetings: list[dict]
) -> list[dict]:
    """f1_teams.csv: each archived F1 constructor's name in the latest Jolpica season (``seasons``: year -> its
    constructors.json payload) that lists it, and its OpenF1 team_colour from the latest session (``drivers``, the
    OpenF1 drivers table; ``meetings`` date each session) of a team OPENF1_CONSTRUCTORS maps to it."""
    names: dict[str, str] = {}
    for year in sorted(seasons):
        for c in seasons[year]["MRData"]["ConstructorTable"]["Constructors"]:
            names[c["constructorId"]] = c["name"]
    ids = sorted(r["team_id"] for r in archived if r["league"] == "f1")
    missing = [i for i in ids if i not in names]
    if missing:
        raise RuntimeError(f"f1: no Jolpica constructor for {missing}")
    unknown = sorted({d["team_name"] for d in drivers if d.get("team_name")} - set(OPENF1_CONSTRUCTORS))
    if unknown:
        raise RuntimeError(f"f1: OpenF1 teams with no constructor_id in OPENF1_CONSTRUCTORS: {unknown}")
    year = {m["meeting_key"]: m["year"] for m in meetings}
    orphans = sorted({d["meeting_key"] for d in drivers if d.get("team_name")} - set(year))
    if orphans:  # an unknown meeting would sort as year 0 and let an older session's color win
        raise RuntimeError(f"f1: OpenF1 driver rows for meetings missing from /meetings: {orphans}")
    color: dict[str, tuple] = {}
    for d in drivers:
        if not d.get("team_name") or not _hex6(d.get("team_colour")):
            continue
        cid, when = OPENF1_CONSTRUCTORS[d["team_name"]], (year[d["meeting_key"]], d["session_key"])
        if cid not in color or when > color[cid][0]:
            color[cid] = (when, _hex6(d["team_colour"]))
    return [{"team_id": i, "name": names[i], "color": color[i][1] if i in color else ""} for i in ids]


def fetch_f1_teams(s: requests.Session, manifest: list[dict]) -> list[dict]:
    """f1_team_rows over the Jolpica seasons from the archive's first F1 mark season to this year."""
    first = min(int(r["valid_from"]) for r in manifest if r["league"] == "f1" and r["valid_from"])
    seasons = {}
    for year in range(first, dt.date.today().year + 1):
        seasons[year] = _get(s, JOLPICA_CONSTRUCTORS_URL.format(year=year)).json()
        time.sleep(2)  # Jolpica answers 429 under its documented burst limit when other jobs share the IP
    drivers, meetings = (_get(s, OPENF1_URL.format(table=t), timeout=120).json() for t in ("drivers", "meetings"))
    return f1_team_rows(manifest_team_rows(manifest), seasons, drivers, meetings)


def commons_thumb_url(file: str, width: int = F1_HEADSHOT_WIDTH) -> str:
    """The upload.wikimedia.org thumbnail of a Commons file (its path is the md5 of the underscored name)."""
    name = file.replace(" ", "_")
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()  # noqa: S324  (Commons' path scheme, not a security use)
    q = urllib.parse.quote(name)
    return COMMONS_THUMB_URL.format(a=digest[0], ab=digest[:2], name=q, width=width)


def commons_license(html: str) -> tuple[str, str] | None:
    """The first free license on a Commons file page's machine-readable license spans, and the attribution given
    with it (the licensetpl_attr in its block: after the previous license's short name, before the next one's)."""
    us = r"(?:_|&#95;)"  # Commons writes the class names' underscores as entities
    shorts = list(re.finditer(rf'class="licensetpl{us}short"[^>]*>([^<]+)<', html))
    for i, short in enumerate(shorts):
        name = html_lib.unescape(short.group(1)).strip()
        if FREE_LICENSE.match(name):
            start, end = shorts[i - 1].end() if i else 0, shorts[i + 1].start() if i + 1 < len(shorts) else len(html)
            attr = re.search(rf'class="licensetpl{us}attr"[^>]*>(.*?)</(?:span|div)>', html[start:end], re.S)
            text = html_lib.unescape(re.sub(r"<[^>]+>", "", attr.group(1))) if attr else ""
            return name, re.sub(r"\s+", " ", text).strip()
    return None


def p18_file(entity: dict) -> str | None:
    """The first non-deprecated image (P18) of a Special:EntityData payload."""
    claims = next(iter(entity["entities"].values())).get("claims", {})
    files = [c["mainsnak"]["datavalue"]["value"] for c in claims.get("P18", [])
             if c.get("rank") != "deprecated" and "datavalue" in c["mainsnak"]]  # fmt: skip
    return files[0] if files else None


def f1_headshot_row(driver: dict, file: str | None, file_page: str | None) -> dict | None:
    """One driver's row from his Wikidata image and its Commons file page; None without a free license."""
    lic = commons_license(file_page) if file and file_page else None
    if lic is None:
        return None
    return {
        "driver_id": driver["driverId"],
        "name": f"{driver['givenName']} {driver['familyName']}",
        "url": commons_thumb_url(file),
        "license": lic[0],
        "artist": lic[1],
        "file": file,
    }


def _get_or_none(s: requests.Session, url: str) -> requests.Response | None:
    r = s.get(url, timeout=60)
    time.sleep(1)  # one request a second, sequentially
    if r.status_code == 404:
        return None
    r.raise_for_status()  # a 403 or 429 stops the fetch
    return r


def fetch_f1_headshots(s: requests.Session) -> list[dict]:
    """f1_headshot_row for each Jolpica driver since F1_HEADSHOT_FIRST_SEASON: article -> Wikidata item -> P18 file."""
    drivers: dict[str, dict] = {}
    for year in range(F1_HEADSHOT_FIRST_SEASON, dt.date.today().year + 1):
        for d in _get(s, JOLPICA_DRIVERS_URL.format(year=year)).json()["MRData"]["DriverTable"]["Drivers"]:
            drivers[d["driverId"]] = d
        time.sleep(2)  # Jolpica answers 429 under its documented burst limit when other jobs share the IP
    rows = []
    for did in sorted(drivers):
        wiki = drivers[did].get("url", "").replace("http://", "https://")
        page = _get_or_none(s, wiki) if wiki.startswith("https://en.wikipedia.org/wiki/") else None
        qid = re.search(r'"wgWikibaseItemId":"(Q\d+)"', page.text) if page else None
        entity = _get_or_none(s, WIKIDATA_ENTITY_URL.format(qid=qid.group(1))) if qid else None
        file = p18_file(entity.json()) if entity else None
        file_page = (
            _get_or_none(s, COMMONS_FILE_URL.format(name=urllib.parse.quote(file.replace(" ", "_")))) if file else None
        )
        row = f1_headshot_row(drivers[did], file, file_page.text if file_page else None)
        print(f"{did}: {row['license'] if row else 'no free image'}", flush=True)
        if row:
            rows.append(row)
    return rows


def fetch_groups(s: requests.Session, write: Callable[[str, list[dict], list[str]], None]) -> None:
    """groups_latest.csv: each ESPN-keyed team's latest conference, and that season's subdivision (cfb's cfb:fbs,
    cfb:fcs, cfb:d2, cfb:d3: build_index.py's ``division``), in sdv-reference-data's {league}_groups release, for the
    GROUP_LEAGUES (``--groups-only`` refreshes just this one)."""
    import polars as pl

    groups: list[dict] = []
    for league in GROUP_LEAGUES:
        tgs, gs = (
            pl.read_parquet(io.BytesIO(_get(s, GROUPS_URL.format(league=league, table=t), timeout=120).content))
            for t in ("team_group_seasons", "group_seasons")
        )
        latest = (
            tgs.filter(pl.col("team_id_source") == "espn")
            .sort("season")
            .group_by("team_id")
            .last()
            .join(
                gs.select("group_id", "season", "name"),
                left_on=["conference_id", "season"],
                right_on=["group_id", "season"],
                how="left",
            )
        )
        if latest.height == 0:
            raise RuntimeError(f"groups: no espn-keyed rows for {league}")
        for r in latest.iter_rows(named=True):
            groups.append(
                {
                    "league": league,
                    "team_id": r["team_id"],
                    "season": r["season"],
                    "conference_id": r["conference_id"],
                    "conference": r["name"],
                    "subdivision_id": r.get("subdivision_id"),
                }
            )
    write("groups_latest", groups, ["league", "team_id", "season", "conference_id", "conference", "subdivision_id"])


def provider_id_rows(league: str, id_system: str, kind: str, df: pl.DataFrame) -> list[dict]:
    """One provider_ids.csv row per (value, team_id) of a per-season crosswalk ``df`` (value, team_id, season), with
    the first and last season the source pairs them. Ids are integers or strings, never floats ("123.0")."""
    import polars as pl

    for c in ("value", "team_id"):
        assert not df.schema[c].is_float(), f"{league} {kind}: a float {c} would stringify as '123.0'"
    return (
        df.drop_nulls(["value", "team_id"])
        .group_by(pl.col("value").cast(pl.String), pl.col("team_id").cast(pl.String))
        .agg(pl.col("season").min().alias("first_season"), pl.col("season").max().alias("last_season"))
        .with_columns(league=pl.lit(league), id_system=pl.lit(id_system), kind=pl.lit(kind))
        .to_dicts()
    )


def fetch_crosswalks(s: requests.Session, write: Callable[[str, list[dict], list[str]], None]) -> None:
    """provider_ids.csv: other providers' team ids for ESPN teams, from the sportsdataverse-data crosswalk releases
    (``--crosswalks-only`` refreshes just this one). id_system "ncaa": each NCAA_CROSSWALKS league's stats.ncaa.org
    school (org) ids and season team ids; "nba_api": the WNBA Stats team ids and tricodes of every season wehoop's
    wnba_team_crosswalk covers; and each TEAM_ALIAS_LEAGUES league's team_aliases (team_alias_rows). A season is its end
    year ("2015-16" is 2016)."""
    import polars as pl

    def read(tag: str, name: str) -> pl.DataFrame:
        return pl.read_parquet(io.BytesIO(_get(s, SDV_DATA_URL.format(tag=tag, name=name), timeout=120).content))

    season = pl.col("season").cast(pl.String)
    end_year = (
        pl.when(season.str.contains("-"))
        .then(season.str.slice(0, 4).cast(pl.Int32) + 1)
        .otherwise(season.cast(pl.Int32))
        .alias("season")
    )
    rows: list[dict] = []
    for league, asset, org, team in NCAA_CROSSWALKS:
        x = read(f"{league}_crosswalk", f"{asset}.parquet")
        for kind, col in (("org", org), ("team", team)):
            df = x.select(pl.col(col).alias("value"), pl.col("espn_team_id").alias("team_id"), end_year)
            rows += provider_id_rows(league, "ncaa", kind, df)
    listing = _get(s, SDV_DATA_URL.format(tag="wnba_crosswalk", name="wnba_team_crosswalk_in_data_repo.csv")).text
    cols = ["season", "espn_team_id", "wnba_team_id", "wnba_team_tricode"]
    wnba = pl.concat(
        [read("wnba_crosswalk", f"wnba_team_crosswalk_{r['season']}.parquet").select(cols)
         for r in csv.DictReader(io.StringIO(listing))],
        how="vertical_relaxed",
    )  # fmt: skip
    for kind, col in (("id", "wnba_team_id"), ("tricode", "wnba_team_tricode")):
        df = wnba.select(pl.col(col).alias("value"), pl.col("espn_team_id").alias("team_id"), end_year)
        rows += provider_id_rows("wnba", "nba_api", kind, df)
    for league in TEAM_ALIAS_LEAGUES:
        rows += team_alias_rows(league, read(f"{league}_groups", f"{league}_team_aliases.parquet"))
    write("provider_ids", rows, PROVIDER_ID_COLUMNS)


def team_alias_rows(league: str, a: pl.DataFrame) -> list[dict]:
    """provider_ids.csv rows from one league's team_aliases: per TEAM_ALIAS_SOURCES source and id kind (``team`` or
    ``school``; ``name`` for a name-only source), one row per (value, team, window). Windows stay apart, so a value two
    teams took turns holding is not read as an overlap; an undated window (CBS college football) leaves both seasons
    blank."""
    import polars as pl

    return (
        a.filter(pl.col("source").is_in(TEAM_ALIAS_SOURCES))
        .select(
            pl.lit(league).alias("league"),
            pl.col("source").alias("id_system"),
            pl.when(pl.col("source_id").is_null()).then(pl.col("name_kind")).otherwise(pl.col("id_kind")).alias("kind"),
            pl.coalesce("source_id", "value").alias("value"),
            "team_id",
            pl.col("valid_from").alias("first_season"),
            pl.col("valid_to").alias("last_season"),
        )
        .unique(maintain_order=True)  # an id with a name and an abbreviation is two team_aliases rows
        .to_dicts()
    )


if __name__ == "__main__":
    main()
