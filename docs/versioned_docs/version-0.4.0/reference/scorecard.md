---
title: scorecard
sidebar_label: scorecard
sidebar_position: 43
---

# scorecard

<div class="sdv-signature">

```python
scorecard(
    feed: collections.abc.Mapping[str, Any],
    *,
    away_color: str | None = None,
    home_color: str | None = None,
) -> sdvplot._scorecard.Scorecard
```

</div>

A traditional baseball scorecard of one MLB game, drawn from its play-by-play as a single SVG page.

Each team has its card: a row per spot in the batting order and a column per inning, with a cell for every trip to
the plate. A cell shows how it ended in scorer's shorthand (6-3, F8, K, backward for called out looking), the bases
the batter reached and how he took each, which out he made or where he was put out, and the pitches he saw. Below
are each inning's runs, hits and runners left on base, and the line of every pitcher faced. A key at the foot
explains the marks. Teams wear their colors from the index (a past season's team its franchise's color today); one
the index does not hold, such as an All-Star team, is blue as the visitor and red at home.

A game in progress is drawn as far as it has gone. In older seasons the feed often names the fielder of an out and
not the kind of hit, so the card prints his number alone.

## Arguments

| Name | Type | Description |
|---|---|---|
| `feed` | `collections.abc.Mapping[str, Any]` | The MLB Stats API's live feed of the game, as a dict: ``mlb_pbp(game_pk, return_parsed=False)`` in sportsdataverse, or the JSON of ``https://statsapi.mlb.com/api/v1.1/game/{game_pk}/feed/live``. sdvplot does not download it. |
| `away_color` | `str \| None` | A hex color for the visitors' card instead of the index's. |
| `home_color` | `str \| None` | A hex color for the home team's card instead of the index's. |

## Returns

`Scorecard` — ``svg`` (str) and ``title`` (str, the score line). A notebook shows the card as a cell's last line; ``.save(path, scale=2)`` writes it as ``.svg``, or as ``.png`` with the ``svg`` extra (``scale`` is the pixels per SVG pixel).

## Raises

- `TypeError`: If ``feed`` is not a mapping (a parsed play-by-play frame, a path, a JSON string).
- `InputError`: (a ValueError) If ``feed`` is not a live feed, holds no plays yet, or has a batter who is in no spot of the batting order, or if a color is not an opaque hex color. ``.save`` raises it for another file type or a ``scale`` out of range, and OptionalDependencyError for a PNG without the ``svg`` extra.

## Example

```python
import sdvplot
from sportsdataverse.mlb.mlb_api import mlb_pbp

card = sdvplot.scorecard(mlb_pbp(813024, return_parsed=False))   # Game 7 of the 2025 World Series
card.title   # 'Los Angeles Dodgers 5, Toronto Blue Jays 4 (11 innings)'
card.save("game-7.svg")
```

## See also

- sdvplot.save_figure: save it with a record of its source (``save_figure(card.save, path, record)``)
- [sdv-py](https://py.sportsdataverse.org/)
- [Benjamin Crom's baseball, whose one-page SVG scorecard the layout follows](https://github.com/benjamincrom/baseball)
