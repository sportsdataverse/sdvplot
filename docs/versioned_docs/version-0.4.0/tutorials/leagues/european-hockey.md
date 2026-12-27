---
title: "European hockey tutorial"
sidebar_label: "European hockey"
sidebar_position: 44
description: "Sweden's SHL and France's Ligue Magnus with their teams' logos and colors: a table built from the games, the points race, goals for and against, and a recipe for when a top-six place is safe."
---

# European hockey

Four charts and tables from the 2025-26 seasons of Sweden's SHL and France's Ligue Magnus, read from the leagues' own
data services through sportsdataverse-py, with no key. sdvplot also has the logos of Finland's Liiga, Germany's DEL,
Switzerland's National League, the Czech Extraliga, Austria's ICEHL, Denmark's Metal Ligaen, Britain's EIHL and
Sweden's HockeyAllsvenskan.

It ends with a [recipe](#recipe-when-is-a-top-six-place-safe) for fans who want to book the quarterfinal early. The R
version of the charts is sdvplotR's
[European Hockey Visualizations](https://sdvplotR.sportsdataverse.org/articles/euro-hockey-viz.html).

```python
import matplotlib.pyplot as plt
import polars as pl
from sportsdataverse.hockey import magnus, shl

import sdvplot

SEASON = 2026  # the 2025-26 season, named by the year it ends
```

## 1. Build the SHL table from the games

The SHL gives three points for a win in regulation, two for a win in overtime or a shootout, and one for losing there.
Turn each game into two rows, one per team, then add them up. The schedule's team codes (`SKE`, `FHC`, `ÖRE`) are the
index's `team_id`.

```python
GAMES = 52  # each team's regular season


def team_games(season):
    played = shl.shl_schedule(season).filter(pl.col("state") == "post-game")
    extra = pl.col("overtime") | pl.col("shootout")
    sides = pl.concat(
        played.select(
            season=pl.lit(season),
            start="start_date_time",
            team=f"{us}_team_names_code",
            name=f"{us}_team_names_long",
            gf=f"{us}_team_score",
            ga=f"{them}_team_score",
            extra=extra,
        )
        for us, them in [("home", "away"), ("away", "home")]
    )
    won = pl.col("gf") > pl.col("ga")
    return (
        sides.sort("team", "start")
        .with_columns(
            game=pl.int_range(1, pl.len() + 1).over("team"),
            points=pl.when(won & ~pl.col("extra")).then(3).when(won).then(2).when(pl.col("extra")).then(1).otherwise(0),
        )
        .filter(pl.col("game") <= GAMES)
        .with_columns(total=pl.col("points").cum_sum().over("team"))
    )


season = team_games(SEASON)
won, extra = pl.col("gf") > pl.col("ga"), pl.col("extra")
table = (
    season.group_by("team")
    .agg(
        name=pl.col("name").first(),
        gp=pl.len(),
        w=(won & ~extra).sum(),
        otw=(won & extra).sum(),
        otl=(~won & extra).sum(),
        l=(~won & ~extra).sum(),
        pts=pl.col("points").sum(),
        gf=pl.col("gf").sum(),
        ga=pl.col("ga").sum(),
    )
    .with_columns(diff=pl.col("gf") - pl.col("ga"))
    .sort("pts", "diff", descending=True)
    .with_row_index("rank", offset=1)
)
assert table.height == 14 and (table["gp"] == GAMES).all()
assert None not in sdvplot.resolve(table["team"].to_list(), "shl", id_system="team_id")
```

## 2. The SHL's final table

`gt_cutline` marks the two places that matter. The top six go straight to the quarterfinals, and the next four play
for the last two spots.

```python
from great_tables import GT

from sdvplot.great_tables import gt_cutline, gt_sdv_logos, gt_theme_athletic

gt = (
    GT(
        table.select(
            "rank", pl.col("team").alias("logo"), "name", "gp", "w", "otw", "otl", "l", "pts", "gf", "ga", "diff"
        )
    )
    .tab_header("SHL standings, 2025-26", "Final regular season, built from all 364 games")
    .cols_label(
        rank="",
        logo="",
        name="Team",
        gp="GP",
        w="W",
        otw="OTW",
        otl="OTL",
        l="L",
        pts="PTS",
        gf="GF",
        ga="GA",
        diff="DIFF",
    )
    .tab_source_note("Data: SHL via sportsdataverse-py")
)
gt = gt_theme_athletic(gt_sdv_logos(gt, "logo", league="shl", id_system="team_id", height=24)).cols_align(
    "left", "name"
)
gt_cutline(gt, [6, 10])
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/european-hockey/5_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 3. The points race

One line per team in its own color. The logos stand past the last game at each team's final total, in four columns so
close finishers don't cover each other.

```python
fig, ax = plt.subplots(figsize=(10, 6.5))
colors = dict(zip(table["team"], sdvplot.team_colors("shl", table["team"].to_list(), id_system="team_id"), strict=True))
for (team,), line in season.group_by("team"):
    ax.plot(line["game"], line["total"], color=colors[team], lw=1.8, alpha=0.85)
columns = [GAMES + 3 + 4 * (i % 4) for i in range(table.height)]
sdvplot.add_logos(ax, columns, table["pts"], table["team"], league="shl", id_system="team_id", height=0.065)
ax.set_xlim(1, GAMES + 18)
ax.set_xticks([1, 13, 26, 39, 52])
ax.set_xlabel("Game")
ax.set_ylabel("Points")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("The SHL points race, 2025-26", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: SHL via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](european-hockey_files/european-hockey_7_0.png)

</div>

## 4. Goals for and against

Goals a game each way, with dashed lines at the league average. The y axis is flipped so better defenses sit higher.

```python
rates = table.with_columns(scored=pl.col("gf") / GAMES, allowed=pl.col("ga") / GAMES)
fig, ax = plt.subplots(figsize=(8, 6))
ax.scatter(rates["scored"], rates["allowed"], alpha=0)
ax.axvline(rates["scored"].mean(), color="#999999", ls="--", lw=1)
ax.axhline(rates["allowed"].mean(), color="#999999", ls="--", lw=1)
sdvplot.add_logos(ax, rates["scored"], rates["allowed"], rates["team"], league="shl", id_system="team_id", height=0.09)
ax.margins(0.08)
ax.invert_yaxis()
ax.set_xlabel("Goals scored per game")
ax.set_ylabel("Goals allowed per game")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("SHL goals for and against, 2025-26", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: SHL via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](european-hockey_files/european-hockey_9_0.png)

</div>

## 5. Ligue Magnus points in team colors

The French league has a table to read directly. It asks for the phase of the season by number, and 560 is the 2025-26
regular season.

```python
france = magnus.magnus_standings(phase_id=560).sort("points")
ids = france["team_id"].cast(pl.String).to_list()
fig, ax = plt.subplots(figsize=(8, 5.5))
rows = list(range(france.height))
ax.barh(rows, france["points"], color=sdvplot.team_colors("magnus", ids, id_system="team_id"), height=0.75)
sdvplot.add_logos(ax, (france["points"] + 5).to_list(), rows, ids, league="magnus", id_system="team_id", height=0.075)
ax.set_yticks(rows, france["team"].str.to_titlecase())
ax.tick_params(axis="y", length=0)
ax.set_xlim(0, france["points"].max() + 12)
ax.set_xlabel("Points")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title("Ligue Magnus points, 2025-26 regular season", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: FFHG via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](european-hockey_files/european-hockey_11_0.png)

</div>

## Recipe: When is a top-six place safe?

**The brief:** your SHL team is fourth at the halfway point. Sixth or better means a week off and a place in the
quarterfinals. You'd like to book the trip now, while it's cheap. How often does a team in fourth hold on?

### 1. Get the seasons before this one

The function from section 1 works for any season. Take the seven before 2025-26, and keep 2025-26 out to check the
answer on:

```python
past = pl.concat(team_games(year) for year in range(SEASON - 7, SEASON))
past.group_by("season").agg(
    teams=pl.col("team").n_unique(), games=pl.len() // 2, last_game=pl.col("start").max().str.slice(0, 10)
).sort("season")
```

<div class="sdv-output">

| season | teams | games | last_game  |
|--------|-------|-------|------------|
| 2019   | 14    | 364   | 2019-03-14 |
| 2020   | 14    | 364   | 2020-03-12 |
| 2021   | 14    | 364   | 2021-04-03 |
| 2022   | 14    | 364   | 2022-03-24 |
| 2023   | 14    | 364   | 2023-03-09 |
| 2024   | 14    | 364   | 2024-03-12 |
| 2025   | 14    | 364   | 2025-03-11 |

</div>

### 2. Rank everyone after every game

A place in the table after a team's 26th game, and where that team finished. Points first, then goal difference:

```python
def places(rows):
    rows = rows.sort("season", "team", "game").with_columns(
        goals=(pl.col("gf") - pl.col("ga")).cum_sum().over("season", "team")
    )
    rows = rows.with_columns(
        place=pl.struct("total", "goals").rank("ordinal", descending=True).over("season", "game").cast(pl.Int64)
    )
    final = rows.filter(pl.col("game") == GAMES).select("season", "team", finish="place")
    return rows.join(final, on=["season", "team"]).with_columns(made_it=pl.col("finish") <= 6)


past = places(past)
halfway = (
    past.filter(pl.col("game") == GAMES // 2)
    .group_by("place")
    .agg(teams=pl.len(), top_six=pl.col("made_it").sum(), worst_finish=pl.col("finish").max())
    .sort("place")
)
halfway.head(10)
```

<div class="sdv-output">

| place | teams | top_six | worst_finish |
|-------|-------|---------|--------------|
| 1     | 7     | 7       | 2            |
| 2     | 7     | 7       | 5            |
| 3     | 7     | 6       | 7            |
| 4     | 7     | 4       | 8            |
| 5     | 7     | 4       | 9            |
| 6     | 7     | 4       | 11           |
| 7     | 7     | 4       | 8            |
| 8     | 7     | 3       | 12           |
| 9     | 7     | 3       | 10           |
| 10    | 7     | 0       | 13           |

</div>

### 3. Look at the cushion, not the place

A place says nothing about how close the next team is. So take every top-six team from its 20th game on, and count its
points over the team in seventh. Each cell is how often such a team was still in the top six at the end:

```python
seventh = past.filter(pl.col("place") == 7).select("season", "game", seventh="total")
race = (
    past.filter((pl.col("place") <= 6) & pl.col("game").is_between(20, 46))
    .join(seventh, on=["season", "game"])
    .with_columns(cushion=pl.col("total") - pl.col("seventh"))
    .with_columns(
        clear_by=pl.when(pl.col("cushion") <= 3)
        .then(pl.lit("0 to 3 points"))
        .when(pl.col("cushion") <= 6)
        .then(pl.lit("4 to 6"))
        .when(pl.col("cushion") <= 9)
        .then(pl.lit("7 to 9"))
        .otherwise(pl.lit("10 or more")),
        stage=pl.when(pl.col("game") <= 28)
        .then(pl.lit("games 20 to 28"))
        .when(pl.col("game") <= 37)
        .then(pl.lit("games 29 to 37"))
        .otherwise(pl.lit("games 38 to 46")),
    )
    .sort("game", "cushion")
)
race.sort("cushion").pivot(
    "stage",
    index="clear_by",
    values="made_it",
    aggregate_function=(100 * pl.element().mean()).round(0),
    on_columns=["games 20 to 28", "games 29 to 37", "games 38 to 46"],
)
```

<div class="sdv-output">

| clear_by      | games 20 to 28 | games 29 to 37 | games 38 to 46 |
|---------------|----------------|----------------|----------------|
| 0 to 3 points | 55.0           | 62.0           | 65.0           |
| 4 to 6        | 85.0           | 84.0           | 87.0           |
| 7 to 9        | 78.0           | 90.0           | 96.0           |
| 10 or more    | 90.0           | 92.0           | 99.0           |

</div>

The same teams come back game after game, so count how many different team-seasons are behind each cell:

```python
race.sort("cushion").with_columns(who=pl.format("{} {}", "season", "team")).pivot(
    "stage",
    index="clear_by",
    values="who",
    aggregate_function=pl.element().n_unique(),
    on_columns=["games 20 to 28", "games 29 to 37", "games 38 to 46"],
)
```

<div class="sdv-output">

| clear_by      | games 20 to 28 | games 29 to 37 | games 38 to 46 |
|---------------|----------------|----------------|----------------|
| 0 to 3 points | 34             | 30             | 34             |
| 4 to 6        | 34             | 26             | 29             |
| 7 to 9        | 25             | 22             | 23             |
| 10 or more    | 17             | 23             | 23             |

</div>

### 4. The chart

Bars for the seven past seasons, and on top the 2025-26 teams in the places they held at halfway. The faded logos are
the ones that missed the top six:

```python
now = places(season).filter(pl.col("game") == GAMES // 2).sort("place")
share = (100 * halfway["top_six"] / halfway["teams"]).to_list()
fig, ax = plt.subplots(figsize=(10, 5.5))
ax.bar(halfway["place"], share, color=["#1d3557" if p <= 6 else "#b9c4d0" for p in halfway["place"]], width=0.7)
for made_it, alpha in [(True, 1.0), (False, 0.3)]:
    group = now.filter(pl.col("made_it") == made_it)
    sdvplot.add_logos(
        ax,
        group["place"],
        [share[p - 1] + 9 for p in group["place"]],
        group["team"],
        league="shl",
        id_system="team_id",
        height=0.09,
        alpha=alpha,
    )
ax.axvline(6.5, color="#e63946", lw=1.5, ls="--")
ax.set_xticks(halfway["place"])
ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
ax.set_ylim(0, 118)
ax.set_xlabel("Place in the table after 26 of 52 games")
ax.set_ylabel("Finished in the top six")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Halfway places in the SHL, and who held on", loc="left", fontweight="bold")
fig.text(
    0.99,
    0.01,
    "Bars: 2018-19 to 2024-25. Logos: 2025-26. Data: SHL via sportsdataverse-py",
    ha="right",
    fontsize=8,
    color="grey",
)
plt.show()
```

<div class="sdv-output">

![png](european-hockey_files/european-hockey_21_0.png)

</div>

```python
now.join(
    places(season).filter((pl.col("place") == 7) & (pl.col("game") == 26)).select(seventh="total"), how="cross"
).select("place", "team", "total", cushion=pl.col("total") - pl.col("seventh"), finish="finish").head(10)
```

<div class="sdv-output">

| place | team | total | cushion | finish |
|-------|------|-------|---------|--------|
| 1     | FHC  | 64    | 25      | 2      |
| 2     | SKE  | 51    | 12      | 1      |
| 3     | RBK  | 49    | 10      | 4      |
| 4     | VLH  | 47    | 8       | 3      |
| 5     | DIF  | 42    | 3       | 9      |
| 6     | MIF  | 41    | 2       | 8      |
| 7     | FBK  | 39    | 0       | 5      |
| 8     | TIK  | 37    | -2      | 12     |
| 9     | BIF  | 34    | -5      | 6      |
| 10    | ÖRE  | 34    | -5      | 10     |

</div>

**The answer:** look at seventh place before you book. Fourth at halfway finished in the top six in four seasons of
seven, no better than fifth, sixth or even seventh. The cushion tells you more. In games 20 to 28, teams within three
points of seventh stayed up 55% of the time, and teams further clear did so 78% to 90% of the time. Four points or more
is a fair bet; less than that is close to a coin flip.

2025-26 went the same way. The four teams at least eight points clear at halfway all finished in the top six. The two
within three points of seventh, Djurgården and Malmö, finished ninth and eighth.

**Before you rely on it:** each bar is seven teams, one a season. The cushion figures for games 20 to 28 rest on 17 to 34
team-seasons each, so don't read much into 78% against 85%, and even a cushion of ten points or more was lost about one
time in ten. Teams are compared after the same number of games, so the table on a given date can look a little different.
Level teams are ranked by goal difference here.

## Run it yourself

<a href="pathname:///notebooks/leagues/european-hockey.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/european-hockey.ipynb).
