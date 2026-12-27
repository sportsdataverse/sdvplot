---
title: Baseball scorecards
sidebar_label: Scorecards
description: "Draw any MLB game as a traditional scorecard on one page, from its play-by-play: how to get the feed, how to read the card, and what it leaves out."
---

# Baseball scorecards

`scorecard()` draws one MLB game the way a fan would score it on paper, from the game's play-by-play. It takes the MLB
Stats API's live feed as a dict, so get that first; sportsdataverse has a function for it.

```python
import sdvplot
from sportsdataverse.mlb.mlb_api import mlb_pbp

feed = mlb_pbp(813024, return_parsed=False)  # Game 7 of the 2025 World Series
card = sdvplot.scorecard(feed)
card.save("game-7.svg")
```

In a notebook, `card` as the last line of a cell shows the page.

![Scorecard of Game 7 of the 2025 World Series: Los Angeles Dodgers 5, Toronto Blue Jays 4, in 11 innings](/img/scorecards/2025-world-series-game-7.svg)

## Reading a cell

| On the card | Means |
| --- | --- |
| `6-3`, `F8`, `L7`, `P4`, `3U` | An out by the fielders' numbers: shortstop to first, a fly to center, a line drive to left, a popup to second, first baseman unassisted |
| `K`, and `K` backward | Struck out swinging, called out looking |
| `1B 8`, `2B 7`, `HR` | A hit, and the fielder who picked it up |
| `BB`, `IBB`, `HBP`, `FC`, `E6`, `CI` | Walk, intentional walk, hit by pitch, fielder's choice, error by the shortstop, catcher's interference |
| `SF8`, `SH 1-3`, `SH E1`, `DP 6-4-3` | Sacrifice fly, sacrifice bunt, one he reached on by an error, double play |
| The colored path | The bases the batter reached. A shaded diamond is a run |
| `SB`, `WP`, `PB`, `BK`, `DI`, `E5` beside a corner | How he took that base when the batter behind him did not move him: steal, wild pitch, passed ball, balk, defensive indifference, error. A teammate's caught stealing moves him with no label |
| A short bar across the path | Where he was put out: on a base he held, or halfway to the one he was going to, with the fielders below it (`CS 2-4`: caught stealing) |
| The circled number | Which out of the inning |
| Dots | Runs batted in |
| The small number | Pitches |
| A thick line on top | A new pitcher, numbered as in the table below the card |
| A dashed left edge | A new batter in that spot of the order |
| `auto` | The runner placed on second in extra innings |

An inning in which the order comes round again takes a second column, headed `1 again`.

## Which games

- Any game whose feed has its plays: MLB, the minor leagues, spring training, the World Baseball Classic.
- A game in progress is drawn as far as it has gone; ask for the feed again and draw it again.
- Older seasons often record an out as "out to left fielder" with no kind of hit. The card prints the fielder's number
  alone there, and `out` where the feed names no fielder either.
- Teams wear their colors from the [index](colors.md), a past season's team its franchise's color today. Pass
  `away_color=` or `home_color=` for another.

## Saving

`.save("game.svg")` needs nothing else. `.save("game.png", scale=2)` needs the `svg` extra
(`pip install sdvplot[svg]`) and draws the text in a sans-serif font installed on your machine.

## Is it right?

The cells are read from the plays alone and then added back up. In the tests, every batter's and pitcher's line, each
inning's runs, hits and runners left on base, and who stands on each base after each play equal the feed's own totals.
In about a thousand games from 1950 to 2026 tried while writing it, two numbers differed: a double play the feed labels
two ways, and the runners on base when rain ended an inning. They are not checked against a card scored by a person: the codes follow the feed's event names and fielding credits.

## Credit

The one-page SVG scorecard follows Benjamin Crom's [baseball](https://github.com/benjamincrom/baseball) (MIT). No code
was copied. The data is MLB's: its terms apply to what you make from it.
