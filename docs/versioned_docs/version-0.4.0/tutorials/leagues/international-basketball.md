---
title: "International basketball tutorial"
sidebar_label: "International basketball"
sidebar_position: 24
description: "The EuroLeague, Liga ACB, ABA League, KBL and B.League with their clubs' logos and colors: standings, point differential, offense against defense, and a recipe that tests whether a good start is real."
---

# International basketball

Four charts and tables from the 2025-26 seasons of five leagues outside North America: the EuroLeague, Spain's Liga
ACB, the ABA League, Korea's KBL and Japan's B.League. sportsdataverse-py reads each one from the league's own site,
with no key, and sdvplot knows their clubs by the ids those sites use.

It ends with a [recipe](#recipe-is-a-good-start-real) for a question every club asks in January. The R version of the
charts is sdvplotR's
[International Basketball Visualizations](https://sdvplotR.sportsdataverse.org/articles/intl-basketball-viz.html).

```python
import matplotlib.pyplot as plt
import polars as pl
from sportsdataverse.basketball import aba, acb, bleague, euroleague, kbl

import sdvplot

SEASON = 2026  # the 2025-26 season, named by the year it ends
NAMES = {"euroleague": "EuroLeague", "acb": "Liga ACB", "aba": "ABA League", "kbl": "KBL", "bleague": "B.League"}
```

## 1. Five leagues, one shape

Each league names its columns its own way, so put them in the same four first. The ids need no translation: the
index's `team_id` for these leagues is the id the league itself uses, such as the EuroLeague's club codes. Keep them as
text, because the KBL's have leading zeros (`"06"`).

The EuroLeague is the one league here that wants its season by the year it starts, as `"E2025"`.

```python
euro = euroleague.euroleague_standings("E", "E2025", "38").with_columns(
    points_difference=pl.col("points_for") - pl.col("points_against")  # the feed's own is text: "+262"
)
spain = acb.acb_standings(season=SEASON)
adriatic = aba.aba_standings(season=SEASON).filter(pl.col("table").str.starts_with("Regular Season"))
korea = kbl.kbl_standings(season=SEASON)
japan = bleague.bleague_standings(season=SEASON, tab=1).filter(pl.col("section_en").is_in(["East", "West"]))


def tidy(table, league, team, wins, losses):
    return table.select(
        league=pl.lit(league),
        team=pl.col(team).cast(pl.String),
        wins=pl.col(wins).cast(pl.Int64),
        losses=pl.col(losses).cast(pl.Int64),
    )


records = pl.concat(
    [
        tidy(euro, "euroleague", "club_code", "games_won", "games_lost"),
        tidy(spain, "acb", "club_id", "wins", "losses"),
        tidy(adriatic, "aba", "team_id", "wins", "losses"),
        tidy(korea, "kbl", "team_code", "wins", "losses"),
        tidy(japan, "bleague", "team_id", "wins", "losses"),
    ]
).with_columns(pct=pl.col("wins") / (pl.col("wins") + pl.col("losses")))

for (league,), clubs in records.group_by("league"):
    assert None not in sdvplot.resolve(clubs["team"].to_list(), league, id_system="team_id"), league
records.group_by("league", maintain_order=True).agg(
    clubs=pl.len(), games=(pl.col("wins") + pl.col("losses")).max(), best=pl.col("pct").max().round(3)
)
```

<div class="sdv-output">

| league     | clubs | games | best  |
|------------|-------|-------|-------|
| euroleague | 20    | 38    | 0.684 |
| acb        | 18    | 34    | 0.765 |
| aba        | 18    | 16    | 0.938 |
| kbl        | 10    | 54    | 0.667 |
| bleague    | 26    | 60    | 0.783 |

</div>

## 2. EuroLeague point differential in club colors

`team_colors` gives one color per club and `add_logos` puts the crest at the end of its bar. No one publishes color
codes for these leagues, so the index measures them from each club's logo.

```python
diff = euro.sort("points_difference", descending=True)
x = list(range(diff.height))
fig, ax = plt.subplots(figsize=(10, 5.2))
ax.bar(x, diff["points_difference"], color=sdvplot.team_colors("euroleague", diff["club_code"].to_list()), width=0.75)
ax.axhline(0, color="#333333", lw=0.8)
sdvplot.add_logos(
    ax,
    x,
    [d + (24 if d >= 0 else -24) for d in diff["points_difference"]],
    diff["club_code"].to_list(),
    league="euroleague",
    height=0.08,
)
ax.set_xticks([])
ax.margins(y=0.12)
ax.set_ylabel("Point differential")
ax.spines[["top", "right", "bottom"]].set_visible(False)
ax.set_title("EuroLeague point differential, 2025-26 regular season", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: EuroLeague via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](international-basketball_files/international-basketball_5_0.png)

</div>

## 3. The B.League by conference

A great_tables standings table. The club names are the league's own, in Japanese, and the logos join on `team_id`.

```python
from great_tables import GT

from sdvplot.great_tables import gt_sdv_logos, gt_theme_athletic

table = japan.sort("section_en", "rank").select(
    "section_en",
    "rank",
    pl.col("team_id").alias("logo"),
    "team",
    "wins",
    "losses",
    "win_pct",
    "games_behind",
    "point_diff",
)
gt = (
    GT(table, groupname_col="section_en")
    .tab_header("B.League standings, 2025-26", "B1, final regular season, by conference")
    .fmt_number("win_pct", decimals=3)
    .sub_missing("games_behind", missing_text="-")
    .cols_label(
        rank="", logo="", team="Team", wins="W", losses="L", win_pct="PCT", games_behind="GB", point_diff="DIFF"
    )
    .tab_source_note("Data: B.LEAGUE via sportsdataverse-py")
)
gt_theme_athletic(gt_sdv_logos(gt, "logo", league="bleague", id_system="team_id", height=24)).cols_align("left", "team")
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/international-basketball/7_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 4. The top of five leagues

Each league's six best records on one scale. The ABA League's 18 clubs play in two groups of nine, so its records come
from 16 games, less than half as many as the others'. A call to `add_logos` draws one league, so each panel makes its own.

```python
top = records.sort("pct", descending=True).group_by("league", maintain_order=True).head(6)
fig, axes = plt.subplots(1, 5, figsize=(12, 4), sharey=True)
for ax, (league, name) in zip(axes, NAMES.items(), strict=True):
    six = top.filter(pl.col("league") == league)
    places = list(range(1, 7))
    ax.bar(places, 100 * six["pct"], color="#d9d9d9", width=0.7)
    sdvplot.add_logos(
        ax,
        places,
        (100 * six["pct"] + 7).to_list(),
        six["team"].to_list(),
        league=league,
        id_system="team_id",
        height=0.1,
    )
    ax.set_title(name, fontweight="bold", fontsize=11)
    ax.set_xticks(places)
    ax.set_xlim(0.3, 6.7)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylim(0, 112)
axes[0].set_ylabel("Games won (%)")
fig.supxlabel("Place", fontsize=10)
fig.suptitle("The six best records in five leagues, 2025-26", x=0.01, ha="left", fontweight="bold")
fig.tight_layout()
plt.show()
```

<div class="sdv-output">

![png](international-basketball_files/international-basketball_9_0.png)

</div>

## 5. Liga ACB: offense against defense

Points scored and allowed a game, with dashed lines at the league average. The y axis is flipped so the best defenses
are at the top, which puts the best teams in the top right.

```python
rates = spain.with_columns(
    scored=pl.col("points_for") / (pl.col("wins") + pl.col("losses")),
    allowed=pl.col("points_against") / (pl.col("wins") + pl.col("losses")),
)
fig, ax = plt.subplots(figsize=(8, 6))
ax.scatter(rates["scored"], rates["allowed"], alpha=0)
ax.axvline(rates["scored"].mean(), color="#999999", ls="--", lw=1)
ax.axhline(rates["allowed"].mean(), color="#999999", ls="--", lw=1)
sdvplot.add_logos(
    ax,
    rates["scored"],
    rates["allowed"],
    rates["club_id"].cast(pl.String),
    league="acb",
    id_system="team_id",
    height=0.08,
)
ax.margins(0.08)
ax.invert_yaxis()
ax.set_xlabel("Points scored per game")
ax.set_ylabel("Points allowed per game")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Liga ACB offense and defense, 2025-26", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ACB via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](international-basketball_files/international-basketball_11_0.png)

</div>

## Recipe: Is a good start real?

**The brief:** it's January, and your EuroLeague club is halfway through its season. You're near the top of the table, but
you keep winning by three and losing by twenty. The owner asks whether to spend on another player or trust the record.

Past seasons can answer that. Cut each one in half and ask which says more about a club's second half: the games it won
in the first, or the points it won them by?

### 1. Get nine seasons

One request a season. Leave out 2019-20, which stopped in March 2020, and the three Russian clubs in 2021-22, whose
results were struck from the table.

```python
games = pl.concat(
    [
        euroleague.euroleague_games("E", f"E{year}").with_columns(season=pl.lit(year + 1))
        for year in range(SEASON - 10, SEASON)
        if year != 2019
    ],
    how="diagonal_relaxed",
).filter((pl.col("phase_type_code") == "RS") & pl.col("played"))
russian = pl.any_horizontal(pl.col("local_club_code", "road_club_code").is_in(["CSK", "DYR", "UNK"]))
games = games.filter(~((pl.col("season") == 2022) & russian))

margin = pl.col("local_score") - pl.col("road_score")
sides = pl.concat(
    [
        games.select("season", "utc_date", team="local_club_code", margin=margin),
        games.select("season", "utc_date", team="road_club_code", margin=-margin),
    ]
).sort("season", "team", "utc_date")
print(games.height, "games")
```

<div class="sdv-output">

```text
2534 games
```

</div>

### 2. Split each season in two

One row per club per season: how often it won in each half, and its average margin in the first.

```python
key = ["season", "team"]
sides = sides.with_columns(first=pl.int_range(pl.len()).over(key) < pl.len().over(key) // 2)
won = 100 * (pl.col("margin") > 0)
halves = (
    sides.group_by(key)
    .agg(
        games=pl.col("first").sum(),
        first_pct=won.filter(pl.col("first")).mean(),
        first_margin=pl.col("margin").filter(pl.col("first")).mean(),
        second_pct=won.filter(~pl.col("first")).mean(),
    )
    .sort(key)
)
halves.filter(pl.col("season") == SEASON).sort("first_pct", descending=True).head(8)
```

<div class="sdv-output">

| season | team | games | first_pct | first_margin | second_pct |
|--------|------|-------|-----------|--------------|------------|
| 2026   | HTA  | 19    | 68.421053 | 4.736842     | 52.631579  |
| 2026   | PAM  | 19    | 68.421053 | 4.789474     | 63.157895  |
| 2026   | ULK  | 19    | 68.421053 | 2.894737     | 57.894737  |
| 2026   | BAR  | 19    | 63.157895 | 2.210526     | 47.368421  |
| 2026   | MCO  | 19    | 63.157895 | 7.157895     | 52.631579  |
| 2026   | PAN  | 19    | 63.157895 | 2.789474     | 52.631579  |
| 2026   | MAD  | 19    | 57.894737 | 2.0          | 68.421053  |
| 2026   | OLY  | 19    | 57.894737 | 3.315789     | 78.947368  |

</div>

### 3. Make them predict seasons they haven't seen

Fit a straight line from each measure to the second half on the older seasons, then use it on the last three. The error
is how far off the forecast was, in games out of 19:

```python
import numpy as np

older, recent = halves.filter(pl.col("season") <= SEASON - 3), halves.filter(pl.col("season") > SEASON - 3)


def misses(measure):
    line = np.polyfit(older[measure], older["second_pct"], 1)
    return np.abs(np.polyval(line, recent[measure]) - recent["second_pct"].to_numpy()) * 19 / 100


wins_miss, margin_miss = misses("first_pct"), misses("first_margin")
flat_miss = np.abs(older["second_pct"].mean() - recent["second_pct"].to_numpy()) * 19 / 100
pl.DataFrame(
    {
        "forecast_from": ["nothing: everyone gets the average", "first-half wins", "first-half margin"],
        "average_miss_in_games": [round(float(m.mean()), 2) for m in (flat_miss, wins_miss, margin_miss)],
        "correlation": [
            None,
            round(float(np.corrcoef(halves["first_pct"], halves["second_pct"])[0, 1]), 2),
            round(float(np.corrcoef(halves["first_margin"], halves["second_pct"])[0, 1]), 2),
        ],
    }
)
```

<div class="sdv-output">

| forecast_from                      | average_miss_in_games | correlation |
|------------------------------------|-----------------------|-------------|
| nothing: everyone gets the average | 2.57                  | null        |
| first-half wins                    | 2.26                  | 0.57        |
| first-half margin                  | 2.16                  | 0.62        |

</div>

### 4. What happens to the lucky ones?

Now the owner's question. A club's margin says how many games it would normally have won. Call the difference its luck,
and see what came next for the clubs whose record was at least one win better or worse than their margin:

```python
slope, start = np.polyfit(halves["first_margin"], halves["first_pct"], 1)
halves = halves.with_columns(expected_pct=start + slope * pl.col("first_margin")).with_columns(
    luck=(pl.col("first_pct") - pl.col("expected_pct")) * pl.col("games") / 100
)
halves = halves.with_columns(
    record=pl.when(pl.col("luck") >= 1)
    .then(pl.lit("a win or more too good"))
    .when(pl.col("luck") <= -1)
    .then(pl.lit("a win or more too poor"))
    .otherwise(pl.lit("about right"))
)
halves.group_by("record").agg(
    clubs=pl.len(),
    first_half=pl.col("first_pct").mean().round(1),
    margin_said=pl.col("expected_pct").mean().round(1),
    second_half=pl.col("second_pct").mean().round(1),
).sort("first_half", descending=True)
```

<div class="sdv-output">

| record                 | clubs | first_half | margin_said | second_half |
|------------------------|-------|------------|-------------|-------------|
| a win or more too good | 35    | 58.1       | 48.4        | 48.8        |
| about right            | 85    | 51.4       | 51.0        | 51.5        |
| a win or more too poor | 35    | 38.3       | 48.9        | 47.7        |

</div>

### 5. The chart

Halfway through 2025-26, with every club's crest at its margin and its wins. Crests above the line had a better record
than their margin; crests below it had a worse one. Hapoel Tel Aviv is
hidden behind Valencia: the two were level on wins and almost level on margin.

```python
now = halves.filter(pl.col("season") == SEASON)
fig, ax = plt.subplots(figsize=(8, 6.5))
ax.scatter(now["first_margin"], now["first_pct"], alpha=0)
ends = np.array([now["first_margin"].min() - 1, now["first_margin"].max() + 1])
ax.plot(ends, start + slope * ends, color="#999999", lw=1.5, zorder=0)
sdvplot.add_logos(ax, now["first_margin"], now["first_pct"], now["team"], league="euroleague", height=0.075)
ax.margins(0.08)
ax.set_xlabel("Average margin in the first half of the season (points)")
ax.set_ylabel("Games won in the first half of the season (%)")
ax.text(0.02, 0.97, "record better than the margin", transform=ax.transAxes, va="top", color="#777777")
ax.text(0.98, 0.03, "record worse than the margin", transform=ax.transAxes, ha="right", color="#777777")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Whose first half was real? EuroLeague, 2025-26", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: EuroLeague via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](international-basketball_files/international-basketball_21_0.png)

</div>

```python
now.sort("luck", descending=True).select("team", "first_pct", "expected_pct", "luck", "second_pct").with_columns(
    pl.selectors.float().round(1)
)
```

<div class="sdv-output">

| team | first_pct | expected_pct | luck | second_pct |
|------|-----------|--------------|------|------------|
| ULK  | 68.4      | 59.0         | 1.8  | 57.9       |
| PAR  | 31.6      | 23.7         | 1.5  | 52.6       |
| ASV  | 31.6      | 24.5         | 1.3  | 10.5       |
| BAR  | 63.2      | 56.8         | 1.2  | 47.4       |
| PAN  | 63.2      | 58.6         | 0.9  | 52.6       |
| …    | …         | …            | …    | …          |
| RED  | 57.9      | 60.6         | -0.5 | 52.6       |
| BAS  | 31.6      | 37.3         | -1.1 | 36.8       |
| ZAL  | 57.9      | 65.9         | -1.5 | 63.2       |
| MCO  | 63.2      | 72.1         | -1.7 | 52.6       |
| PRS  | 31.6      | 42.9         | -2.1 | 47.4       |

</div>

**The answer:** trust the margin. Thirty-five clubs had won at least a game more than their margin said. They won 58% of
the first half and 49% of the second, almost exactly what the margin had pointed to. The 35 unlucky clubs went the other
way, from 38% to 48%. So a team winning close and losing big should expect to slip back, and the owner should judge the
squad by its points.

2025-26 mostly agrees. Fenerbahçe and Barcelona were ahead of their margins and won fewer games in the second half, and
Paris was well behind its own and won more. But Partizan was ahead of its margin and got better, and Monaco was behind
and got worse.

**Before you rely on it:** as a forecast the margin is only a little better than the record (an average miss of 2.16
games against 2.26), and both are usually off by about two games in 19. It knows nothing about injuries, transfers or
who is left to play.

## Run it yourself

<a href="pathname:///notebooks/leagues/international-basketball.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/international-basketball.ipynb).
