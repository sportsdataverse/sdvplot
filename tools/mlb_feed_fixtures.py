"""Rebuild the MLB game feeds under tests/fixtures/mlb_feeds: the parts sdvplot.scorecard reads, from the live feed.

    uv run --frozen python tools/mlb_feed_fixtures.py

Each file is one answer of the MLB Stats API's ``/api/v1.1/game/{gamePk}/feed/live``, cut to the fields below (whole
feeds run to megabytes of pitch tracking) and otherwise as served. ``timecode`` asks for the feed as it stood at that
moment, which is how the games in progress were captured.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import requests

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "mlb_feeds"
URL = "https://statsapi.mlb.com/api/v1.1/game/{}/feed/live"
GAMES: list[tuple[int, str | None]] = [  # gamePk, timecode
    (813024, None), (194676, None), (776222, None), (196147, None), (210199, None), (663001, None), (630895, None),
    (663157, None), (778566, None), (633171, None), (194809, None), (194819, None), (209682, None),
    (776800, "20250810_152055"), (776800, "20250810_205842"), (777000, "20250727_004440"),
]  # fmt: skip
PERSON = {"id": True, "fullName": True}
STATS = {"batting": True, "pitching": True}
KEEP: dict[str, Any] = {
    "gamePk": True,
    "gameData": {
        "datetime": {"officialDate": True},
        "status": True,
        "teams": {"*": {"id": True, "name": True}},
        "venue": {"name": True},
    },
    "liveData": {
        "plays": {
            "allPlays": {
                "result": True,
                "about": True,
                "count": True,
                "matchup": {
                    "batter": PERSON, "pitcher": PERSON, "postOnFirst": PERSON, "postOnSecond": PERSON,
                    "postOnThird": PERSON,
                },
                "runners": {
                    "movement": True,
                    "details": {
                        "eventType": True, "runner": PERSON, "responsiblePitcher": {"id": True}, "earned": True,
                        "playIndex": True, "movementReason": True,
                    },
                    "credits": {"position": {"code": True}, "credit": True},
                },
                "playEvents": {
                    "details": {"eventType": True}, "count": True, "isPitch": True, "player": {"id": True},
                    "replacedPlayer": {"id": True}, "hitData": {"trajectory": True},
                },
                "atBatIndex": True,
            },
        },
        "linescore": {"inningState": True, "scheduledInnings": True, "innings": True},
        "boxscore": {
            "teams": {
                "*": {
                    "players": {
                        "*": {
                            "person": PERSON, "battingOrder": True, "stats": STATS,
                            "position": {"abbreviation": True}, "allPositions": {"abbreviation": True},
                        }
                    }
                }
            }
        },
    },
}  # fmt: skip


def cut(value: Any, keep: Any) -> Any:
    """``value`` with the keys ``keep`` names, through every list on the way."""
    if keep is True or not isinstance(value, (dict, list)):
        return value
    if isinstance(value, list):
        return [cut(v, keep) for v in value]
    return {k: cut(v, keep.get(k, keep.get("*"))) for k, v in value.items() if k in keep or "*" in keep}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for game, timecode in GAMES:
        r = requests.get(URL.format(game), params={"timecode": timecode} if timecode else {}, timeout=60)
        r.raise_for_status()
        body = json.dumps(cut(r.json(), KEEP), ensure_ascii=False, separators=(",", ":")).encode()
        name = f"{game}_{timecode}" if timecode else str(game)
        (OUT / f"{name}.json.gz").write_bytes(gzip.compress(body, 9, mtime=0))
        print(name, len(body))


if __name__ == "__main__":
    main()
