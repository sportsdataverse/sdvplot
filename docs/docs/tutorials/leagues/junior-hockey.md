---
title: "Junior hockey tutorial"
sidebar_label: "Junior hockey"
sidebar_position: 45
description: "Fifteen junior hockey leagues with every team's logo: standings, CHL rinks and back-to-back nights, plus a recipe for what a second game in two nights costs."
---

# Junior hockey

Fifteen junior leagues, from the three that make up the CHL to the ones that feed them, all read through one set of
functions. sdvplot has a logo for all 248 teams that played in them in 2025-26.

The [recipe](#recipe-what-does-a-second-game-in-two-nights-cost) is about the calendar. Junior teams play on weekends,
so they often play two nights running. How much does the second night cost? The R version of the charts is sdvplotR's
[Junior Hockey Visualizations](https://sdvplotR.sportsdataverse.org/articles/junior-hockey-viz.html). The AHL and the
ECHL are on [their own page](hockeytech.md).

```python
from concurrent.futures import ThreadPoolExecutor

import matplotlib.pyplot as plt
import numpy as np
import polars as pl
import sportsdataverse as sdv

import sdvplot

SEASON = 2026  # the season that ended in 2026
LEAGUES = {
    "ohl": "Ontario (OHL)",
    "whl": "Western (WHL)",
    "qmjhl": "Quebec Maritimes (QMJHL)",
    "ushl": "United States (USHL)",
    "bchl": "British Columbia (BCHL)",
    "ajhl": "Alberta (AJHL)",
    "sjhl": "Saskatchewan (SJHL)",
    "mjhl": "Manitoba (MJHL)",
    "ojhl": "Ontario Junior A (OJHL)",
    "cchl": "Central Canada (CCHL)",
    "nojhl": "Northern Ontario (NOJHL)",
    "mhl": "Maritime (MHL)",
    "gojhl": "Greater Ontario (GOJHL)",
    "vijhl": "Vancouver Island (VIJHL)",
    "kijhl": "Kootenay (KIJHL)",
}
```

## 1. Five seasons of every league

Each league's functions share a pattern: `ohl_season_id()` lists the seasons and `ohl_schedule()` returns one with its
scores. Four requests at a time keeps it quick and polite. Schedules also list a few guests from other leagues and
showcase teams, so keep the teams that played at least 20 games.

```python
def league_games(league):
    """Every regular-season game from 2021-22 to 2025-26, one row per game."""
    seasons = getattr(sdv, f"{league}_season_id")().filter(
        pl.col("season_yr").is_between(SEASON - 4, SEASON),
        pl.col("game_type_label") == "regular",
        pl.col("career") == "1",
        pl.col("playoff") == "0",
    )
    schedule = getattr(sdv, f"{league}_schedule")
    return pl.concat(
        schedule(season_id=season_id).select(
            league=pl.lit(league),
            season=pl.lit(year),
            game_id=pl.lit(league) + pl.col("game_id").cast(pl.String),
            date=pl.col("game_date").str.head(10).str.to_date(),
            done=pl.col("game_status").str.starts_with("Final"),
            home_id=pl.col("home_team_id").cast(pl.String),
            away_id=pl.col("away_team_id").cast(pl.String),
            home="home_team",
            away="away_team",
            home_goals=pl.col("home_score").cast(pl.Int64, strict=False),
            away_goals=pl.col("away_score").cast(pl.Int64, strict=False),
        )
        for season_id, year in seasons.select("season_id", "season_yr").iter_rows()
    )


with ThreadPoolExecutor(4) as pool:
    games = pl.concat(pool.map(league_games, LEAGUES)).filter(
        pl.col("done"), pl.col("home_goals") != pl.col("away_goals")
    )

sides = pl.concat(
    [
        games.select(
            "league",
            "season",
            "game_id",
            "date",
            team_id="home_id",
            team="home",
            home=pl.lit(1),
            goals="home_goals",
            against="away_goals",
        ),
        games.select(
            "league",
            "season",
            "game_id",
            "date",
            team_id="away_id",
            team="away",
            home=pl.lit(0),
            goals="away_goals",
            against="home_goals",
        ),
    ]
).filter(pl.len().over("league", "season", "team_id") >= 20)
now = sides.filter(pl.col("season") == SEASON)
print(f"{games.height:,} finished games. Teams with 20 or more in a season: {sides.n_unique(['league', 'team_id'])}")
print(f"In 2025-26: {now.n_unique(['league', 'team_id'])} teams in {now['league'].n_unique()} leagues")
```

<div class="sdv-output">

```text
35,146 finished games. Teams with 20 or more in a season: 284
In 2025-26: 248 teams in 15 leagues
```

</div>

## 2. Fifteen leagues of logos

Team ids are each league's own, and `id_system="team_id"` reads them. Use the ids and not the names: a few clubs have
moved or been renamed, and the id follows them.

```python
fig, ax = plt.subplots(figsize=(11, 11))
for row, (league, name) in enumerate(LEAGUES.items()):
    teams = now.filter(pl.col("league") == league)["team_id"].unique().sort().to_list()
    shown = teams[:10]
    sdvplot.add_logos(
        ax, range(len(shown)), [-row] * len(shown), shown, league=league, id_system="team_id", height=0.05
    )
    ax.text(-0.9, -row, f"{name}\n{len(teams)} teams", ha="right", va="center", fontsize=9)
ax.set_xlim(-4, 9.6)
ax.set_ylim(-len(LEAGUES) + 0.4, 0.6)
ax.axis("off")
ax.set_title("Junior hockey in 2025-26, up to ten teams a league", loc="left", fontweight="bold")
plt.show()
```

<div class="sdv-output">

![png](junior-hockey_files/junior-hockey_5_0.png)

</div>

## 3. A standings table

Any league's table comes from the same rows. Here is British Columbia's, from the results alone. The league gives a
point for an overtime loss, which a final score doesn't show, so this one sorts by the share of games won.

```python
from great_tables import GT

from sdvplot.great_tables import gt_sdv_logos, gt_theme_athletic

bchl = (
    now.filter(pl.col("league") == "bchl")
    .group_by("team_id")
    .agg(
        pl.col("team").last(),
        gp=pl.len(),
        w=(pl.col("goals") > pl.col("against")).sum(),
        gf=pl.col("goals").sum(),
        ga=pl.col("against").sum(),
    )
    .with_columns(l=pl.col("gp") - pl.col("w"), pct=pl.col("w") / pl.col("gp"), diff=pl.col("gf") - pl.col("ga"))
    .sort("pct", "diff", descending=True)
    .select("team_id", "team", "gp", "w", "l", "pct", "gf", "ga", "diff")
    .head(10)
)
gt = (
    GT(bchl)
    .tab_header("The BCHL's top ten, 2025-26", "Regular season, overtime and shootout losses counted as losses")
    .fmt_number("pct", decimals=3)
    .fmt_number("diff", decimals=0, force_sign=True)
    .cols_label(team_id="", team="Team", gp="GP", w="W", l="L", pct="Win share", gf="GF", ga="GA", diff="DIFF")
    .tab_source_note("Data: HockeyTech via sportsdataverse-py")
)
gt_theme_athletic(gt_sdv_logos(gt, "team_id", league="bchl", id_system="team_id", height=28)).cols_align("left", "team")
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/junior-hockey/7_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 4. Home ice

`surface()` has a rink for each of the CHL's three leagues and for the USHL. The team's logo goes at center ice.

```python
fig, axes = plt.subplots(3, 1, figsize=(8, 11))
best = (
    now.group_by("league", "team_id")
    .agg(pl.col("team").last(), pct=(pl.col("goals") > pl.col("against")).mean())
    .sort("pct", descending=True)
    .unique("league", keep="first")
)
for ax, league in zip(axes, ["ohl", "whl", "qmjhl"], strict=True):
    team = best.filter(pl.col("league") == league)["team"].item()
    sdvplot.surface(league, team, center_logo=True, ax=ax)
    team = team.replace(",", "")  # the QMJHL's feed writes "Moncton, Wildcats"
    ax.set_title(f"{league.upper()}: {team}, the best win share in 2025-26", fontsize=10, loc="left", fontweight="bold")
plt.show()
```

<div class="sdv-output">

![png](junior-hockey_files/junior-hockey_9_0.png)

</div>

## 5. Who plays on back-to-back nights?

The share of each league's team games that came the night after another one. That sets up the recipe.

```python
KEYS = ["league", "season", "team_id"]
sides = sides.sort(*KEYS, "date", "game_id").with_columns(
    last=(pl.col("date") - pl.col("date").shift(1).over(KEYS)).dt.total_days(),
    before=(pl.col("date") - pl.col("date").shift(2).over(KEYS)).dt.total_days(),
)
sides = sides.with_columns(
    legs=pl.when(pl.col("last") == 0)
    .then(pl.lit("same day"))
    .when(pl.col("before") == 2, pl.col("last") == 1)
    .then(pl.lit("third in three"))
    .when(pl.col("last") == 1)
    .then(pl.lit("second in two"))
    .otherwise(pl.lit("rested"))
)
tired = (
    sides.filter(pl.col("season") == SEASON)
    .group_by("league")
    .agg(
        second=(pl.col("legs") == "second in two").mean() * 100,
        third=(pl.col("legs") == "third in three").mean() * 100,
    )
    .with_columns(both=pl.col("second") + pl.col("third"))
    .sort("both")
)
fig, ax = plt.subplots(figsize=(9, 6))
names = [LEAGUES[league] for league in tired["league"]]
ax.barh(names, tired["second"], color="#4a7ba6", label="Second game in two nights")
ax.barh(names, tired["third"], left=tired["second"], color="#c8553d", label="Third in three")
for y, share in enumerate(tired["both"]):
    ax.text(share + 0.6, y, f"{share:.0f}%", va="center", fontsize=9)
ax.legend(frameon=False, loc="lower right")
ax.set_xticks([])
ax.tick_params(axis="y", length=0)
ax.spines[["top", "right", "bottom", "left"]].set_visible(False)
ax.set_title("Share of games played the night after another, 2025-26", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: HockeyTech via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](junior-hockey_files/junior-hockey_11_0.png)

</div>

## Recipe: What does a second game in two nights cost?

**The brief:** it's Saturday, and you're writing the preview. The visitors played last night, two hours down the road,
and the home team didn't. Everyone in the building will say tired legs. You'd like to give your readers a number: how
many goals is a night off worth, and how much does it move the odds?

### 1. Line up both teams

One row per game, with how rested each side was. The few games where a team had already played that day are left out.

```python
pairs = (
    sides.filter(pl.col("home") == 1)
    .join(sides.filter(pl.col("home") == 0).select("game_id", away_legs="legs"), on="game_id")
    .filter(pl.col("legs") != "same day", pl.col("away_legs") != "same day")
    .with_columns(
        margin=pl.col("goals") - pl.col("against"),
        home_tired=pl.col("legs") != "rested",
        away_tired=pl.col("away_legs") != "rested",
    )
)
WHO = {
    (False, False): "Neither",
    (False, True): "Only the visitors",
    (True, False): "Only the home team",
    (True, True): "Both",
}
order = pl.DataFrame([{"home_tired": h, "away_tired": a, "played last night": who} for (h, a), who in WHO.items()])
odds = order.join(
    pairs.group_by("home_tired", "away_tired").agg(
        games=pl.len(), home_won=(pl.col("margin") > 0).mean(), margin=pl.col("margin").mean()
    ),
    on=["home_tired", "away_tired"],
    maintain_order="left",
)
odds.select("played last night", "games", pl.col("home_won").round(3), pl.col("margin").round(2))
```

<div class="sdv-output">

| played last night  | games | home_won | margin |
|--------------------|-------|----------|--------|
| Neither            | 19670 | 0.546    | 0.38   |
| Only the visitors  | 5084  | 0.577    | 0.62   |
| Only the home team | 2789  | 0.5      | 0.02   |
| Both               | 7445  | 0.545    | 0.33   |

</div>

There's a pattern, and it points the way you'd expect. But schedules aren't dealt at random. If weak teams play more
back-to-backs, that alone would draw this picture.

### 2. Take the teams out of it

So give each team a rating before every game: its goal difference so far that season, spread over its games plus ten
more, which holds the early-season ratings near zero. Then fit one line with four numbers: home ice, the gap in ratings,
and what a second and a third night cost. It uses only what you'd know on the day.

```python
HOLD = 10  # extra even games in every rating
form = sides.with_columns(edge=pl.col("goals") - pl.col("against")).with_columns(
    rating=(pl.col("edge").cum_sum().over(KEYS) - pl.col("edge")) / (pl.int_range(pl.len()).over(KEYS) + HOLD)
)
rated = pairs.join(form.filter(pl.col("home") == 1).select("game_id", home_rating="rating"), on="game_id").join(
    form.filter(pl.col("home") == 0).select("game_id", away_rating="rating"), on="game_id"
)
TERMS = ["home ice", "rating gap", "second in two", "third in three"]


def terms(rows):
    """What each side brings: positive helps the home team."""
    return np.column_stack(
        [
            np.ones(rows.height),
            rows["home_rating"] - rows["away_rating"],
            *(
                (rows["away_legs"] == legs).cast(pl.Int8) - (rows["legs"] == legs).cast(pl.Int8)
                for legs in ["second in two", "third in three"]
            ),
        ]
    )


def fit(rows):
    x, y = terms(rows), rows["margin"].to_numpy()
    worth = np.linalg.lstsq(x, y, rcond=None)[0]
    noise = (y - x @ worth).var(ddof=x.shape[1])
    return worth, np.sqrt(np.diag(np.linalg.inv(x.T @ x)) * noise)


learn, unseen = rated.filter(pl.col("season") < SEASON), rated.filter(pl.col("season") == SEASON)
worth, error = fit(learn)
pl.DataFrame({"goals for": TERMS, "worth": worth.round(2), "give or take": (2 * error).round(2)})
```

<div class="sdv-output">

| goals for      | worth | give or take |
|----------------|-------|--------------|
| home ice       | 0.36  | 0.03         |
| rating gap     | 1.15  | 0.02         |
| second in two  | 0.28  | 0.07         |
| third in three | 0.35  | 0.16         |

</div>

A second night costs about 0.28 goals against a team of the same rating, give or take 0.07. Home ice is worth 0.36, so
a home team that played last night, facing one that didn't, keeps little of its edge. A third night in a row looks a
bit worse again, but there are far fewer of them and the range is wide, so the numbers can't separate it from a second.

### 3. Test it on a season it hasn't seen

Everything above came from 2021-22 to 2024-25. Now fit 2025-26 alone. If the cost is real, it should come back:

```python
again, again_error = fit(unseen)
pl.DataFrame(
    {
        "goals for": TERMS,
        "four seasons": worth.round(2),
        f"{unseen.height:,} games in 2025-26": again.round(2),
        "give or take": (2 * again_error).round(2),
    }
)
```

<div class="sdv-output">

| goals for      | four seasons | 6,979 games in 2025-26 | give or take |
|----------------|--------------|------------------------|--------------|
| home ice       | 0.36         | 0.37                   | 0.07         |
| rating gap     | 1.15         | 1.2                    | 0.05         |
| second in two  | 0.28         | 0.27                   | 0.15         |
| third in three | 0.35         | 0.17                   | 0.39         |

</div>

And does it help you call a game? Forecast each 2025-26 margin with the four earlier seasons' numbers, with and without
the rest terms, then look at how the games went where rest was uneven:

```python
x, margins = terms(unseen), unseen["margin"].to_numpy()
plain = np.linalg.lstsq(terms(learn)[:, :2], learn["margin"].to_numpy(), rcond=None)[0]
without, with_rest = x[:, :2] @ plain, x @ worth
gain = (margins - without) ** 2 - (margins - with_rest) ** 2
missed, missed_with_rest = (((margins - forecast) ** 2).mean() ** 0.5 for forecast in (without, with_rest))
print(f"Typical miss: {missed:.3f} goals without rest, {missed_with_rest:.3f} with it")
print(f"Average gain in squared error {gain.mean():.3f}, give or take {2 * gain.std() / len(gain) ** 0.5:.3f}")

unseen.with_columns(
    forecast=pl.Series(without), leg_up=pl.col("away_tired").cast(pl.Int8) - pl.col("home_tired").cast(pl.Int8)
).group_by("leg_up").agg(
    games=pl.len(),
    forecast_without_rest=pl.col("forecast").mean().round(2),
    what_happened=pl.col("margin").mean().round(2),
).sort("leg_up").with_columns(
    pl.col("leg_up").replace_strict({-1: "home team tired", 0: "even", 1: "visitors tired"}, return_dtype=pl.String)
)
```

<div class="sdv-output">

```text
Typical miss: 2.870 goals without rest, 2.867 with it
Average gain in squared error 0.014, give or take 0.019
```

| leg_up          | games | forecast_without_rest | what_happened |
|-----------------|-------|-----------------------|---------------|
| home team tired | 568   | 0.38                  | 0.1           |
| even            | 5404  | 0.4                   | 0.39          |
| visitors tired  | 1007  | 0.3                   | 0.54          |

</div>

Without rest, the forecasts are off in the direction you'd expect: too kind to tired home teams, too harsh on rested
ones. But the typical miss barely moves. One junior game lands almost three goals from any forecast, and next to that a
quarter of a goal is small.

### 4. The chart

How often the home team won, by who had played the night before. The bars show the range that this many games leaves
open.

```python
fig, ax = plt.subplots(figsize=(9, 4.5))
shown = odds.sort("home_won")
for y, (who, count, won) in enumerate(shown.select("played last night", "games", "home_won").iter_rows()):
    half = 1.96 * (won * (1 - won) / count) ** 0.5
    color = {"Only the visitors": "#2a7f62", "Only the home team": "#c8553d"}.get(who, "#6b7280")
    ax.plot([100 * (won - half), 100 * (won + half)], [y, y], color=color, lw=6, alpha=0.3, solid_capstyle="round")
    ax.plot(100 * won, y, "o", color=color, ms=11)
    ax.text(100 * won, y + 0.24, f"{100 * won:.1f}% of {count:,}", ha="center", fontsize=9)
ax.axvline(50, color="#bbbbbb", lw=1, ls="--")
ax.set_yticks(range(4), shown["played last night"])
ax.set_ylim(-0.5, 3.6)
ax.set_xlabel("Home team won (%)")
ax.tick_params(axis="y", length=0)
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title("Who played last night?", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "15 junior leagues, 2021-22 to 2025-26. Data: HockeyTech", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](junior-hockey_files/junior-hockey_21_0.png)

</div>

### 5. Who got the rough end of the calendar?

Turn it into something for a season review. For each 2025-26 team, count the games when only the other side had played
the night before, take away the games when only they had, and price each one at what a second night costs.

```python
legs = sides.filter(pl.col("season") == SEASON, pl.col("legs") != "same day").with_columns(
    tired=pl.col("legs") != "rested"
)
calendar = (
    legs.join(legs.select("game_id", other="tired", other_id="team_id"), on="game_id")
    .filter(pl.col("team_id") != pl.col("other_id"))
    .group_by("league", "team_id")
    .agg(
        pl.col("team").last(),
        helped=(pl.col("other") & ~pl.col("tired")).sum(),
        hurt=(pl.col("tired") & ~pl.col("other")).sum(),
    )
    .with_columns(goals=(pl.col("helped").cast(pl.Int64) - pl.col("hurt").cast(pl.Int64)) * worth[2])
    .sort("goals", "team", descending=[True, False])
)
ends = pl.concat([calendar.head(8), calendar.tail(8)])[::-1]
spots = [y + (1 if y > 7 else 0) for y in range(16)]
fig, ax = plt.subplots(figsize=(9, 8))
ax.barh(spots, ends["goals"], color=["#2a7f62" if goals > 0 else "#c8553d" for goals in ends["goals"]], height=0.7)
for (league, team_id, goals), y in zip(ends.select("league", "team_id", "goals").iter_rows(), spots, strict=True):
    sdvplot.add_logos(
        ax, [goals + (0.25 if goals > 0 else -0.25)], [y], [team_id], league=league, id_system="team_id", height=0.045
    )
ax.set_yticks(spots, [f"{team} ({league.upper()})" for team, league in ends.select("team", "league").iter_rows()])
ax.axvline(0, color="#333333", lw=0.8)
ax.margins(x=0.1)
ax.tick_params(axis="y", length=0)
ax.set_xlabel("Goals the rest schedule was worth over the season")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title("The calendar's winners and losers, 2025-26", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: HockeyTech via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](junior-hockey_files/junior-hockey_23_0.png)

</div>

**The answer:** about a quarter of a goal. Home teams won 54.6% of the time when nobody had played the night before,
57.7% when only the visitors had, and 50.0% when only they had themselves. So for your preview: tired visitors add
about three points to the home team's chances, and a tired home team loses its home edge. The cost came back in
2025-26, a season the numbers hadn't seen. Over a whole season the calendar gave its luckiest teams about three goals
and took about as many from its unluckiest.

**Before you rely on it:** this is a nudge to a forecast and never a reason on its own to pick a side. The schedule
doesn't say who slept at home, so a second night on the road mixes tired legs with a bus trip, and it doesn't say who
was in goal, so a rested backup's bad night counts too. All fifteen leagues share one number here, and yours may
differ. Margins include overtime winners and empty-net goals.

## Run it yourself

<a href="pathname:///notebooks/leagues/junior-hockey.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/junior-hockey.ipynb).
