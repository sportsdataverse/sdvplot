---
title: "CFL tutorial"
sidebar_label: "CFL"
sidebar_position: 13
description: "The CFL's nine teams on their own field, standings, and each team's change from 2021 to 2022, plus a recipe that asks whether a CFL lead is less safe than an NFL lead."
---

# The CFL

Canada's nine teams, drawn from the two seasons ESPN has: 2021 and 2022. ESPN's CFL pages stop there, so treat this as
a way to work with the league's logos, colors and field, and not as this season's table.

The [recipe](#recipe-is-a-cfl-lead-less-safe-than-an-nfl-lead) tests something football fans north and south of the
border say: no lead is safe in the CFL. The R version of the charts is sdvplotR's
[CFL Visualizations](https://sdvplotR.sportsdataverse.org/articles/cfl-viz.html), and the American spring leagues have
[their own page](spring-football.md).

```python
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
import sportsdataverse as sdv

import sdvplot

SEASONS = [2021, 2022]  # all ESPN has
```

## 1. Nine teams on their own field

A CFL field is 110 yards by 65, with end zones 20 yards deep. `surface("cfl")` draws it with sportypy, and the logos go
on like points, in the field's own yards with midfield at zero.

```python
WEST = {
    "79": "BC Lions",
    "80": "Calgary Stampeders",
    "81": "Edmonton Elks",
    "84": "Saskatchewan Roughriders",
    "86": "Winnipeg Blue Bombers",
}
EAST = {"82": "Hamilton Tiger-Cats", "83": "Montreal Alouettes", "87": "Ottawa Redblacks", "85": "Toronto Argonauts"}

fig, ax = plt.subplots(figsize=(12, 6))
sdvplot.surface("cfl", ax=ax)
for teams, x in [(WEST, [-44, -44, -27, -12, -12]), (EAST, [12, 12, 40, 40])]:
    y = [15, -15, 0, 15, -15] if len(teams) == 5 else [15, -15, 15, -15]
    sdvplot.add_logos(ax, x, y, list(teams), league="cfl", id_system="team_id", height=0.2, zorder=30)
ax.set_title("The CFL's West (left) and East (right)", loc="left", fontweight="bold")
plt.show()
```

<div class="sdv-output">

![png](cfl_files/cfl_3_0.png)

</div>

## 2. The 2022 standings, from the games

One request brings a whole season. A win is worth two points, and each row's games add up to the table. BC and Calgary
finished level, and BC is second because it won two of their three games:

```python
def season_games(league, year):
    """One row per finished game, with the points each side scored in each quarter."""
    board = getattr(sdv, f"espn_{league}_scoreboard")(dates=year, return_parsed=False)
    rows = []
    for event in board["events"]:
        game = event["competitions"][0]
        side = {team["homeAway"]: team for team in game["competitors"]}
        if event["status"]["type"]["completed"]:
            rows.append(
                {
                    "season": event["season"]["year"],
                    "stage": event["season"]["slug"],
                    "game_id": event["id"],
                    "home_id": side["home"]["team"]["id"],
                    "away_id": side["away"]["team"]["id"],
                    "home": side["home"]["team"]["displayName"],
                    "away": side["away"]["team"]["displayName"],
                    "home_score": int(side["home"]["score"]),
                    "away_score": int(side["away"]["score"]),
                    "home_quarters": [quarter["value"] for quarter in side["home"].get("linescores", [])],
                    "away_quarters": [quarter["value"] for quarter in side["away"].get("linescores", [])],
                }
            )
    return pl.DataFrame(
        rows, schema_overrides={"home_quarters": pl.List(pl.Float64), "away_quarters": pl.List(pl.Float64)}
    )


cfl = pl.concat(season_games("cfl", year) for year in SEASONS)
cfl.group_by("season", "stage").len("games").sort("season", "stage")
```

<div class="sdv-output">

| season | stage          | games |
|--------|----------------|-------|
| 2021   | post-season    | 5     |
| 2021   | regular-season | 63    |
| 2022   | post-season    | 5     |
| 2022   | regular-season | 81    |

</div>

```python
from great_tables import GT

from sdvplot.great_tables import gt_sdv_logos, gt_theme_athletic

regular = cfl.filter(pl.col("stage") == "regular-season")
sides = pl.concat(
    [
        regular.select(
            "season", team_id="home_id", team="home", rival="away_id", scored="home_score", allowed="away_score"
        ),
        regular.select(
            "season", team_id="away_id", team="away", rival="home_id", scored="away_score", allowed="home_score"
        ),
    ]
)
standings = (
    sides.group_by("season", "team_id", "team")
    .agg(
        gp=pl.len(),
        w=(pl.col("scored") > pl.col("allowed")).sum(),
        l=(pl.col("scored") < pl.col("allowed")).sum(),
        pf=pl.col("scored").sum(),
        pa=pl.col("allowed").sum(),
    )
    .with_columns(
        points=2 * pl.col("gp") - 2 * pl.col("l") - (pl.col("gp") - pl.col("w") - pl.col("l")),
        diff=pl.col("pf") - pl.col("pa"),
        division=pl.when(pl.col("team_id").is_in(list(WEST))).then(pl.lit("West")).otherwise(pl.lit("East")),
    )
)
# teams level on points are ranked by the games between them, then by point difference
level = standings.select("season", "division", "points", "team_id")
between = (
    sides.join(level, on=["season", "team_id"])
    .join(level.rename({"team_id": "rival"}), on=["season", "division", "points", "rival"])
    .group_by("season", "team_id")
    .agg(between=(pl.col("scored") > pl.col("allowed")).mean())
)
standings = standings.join(between, on=["season", "team_id"], how="left").sort(
    "season", "division", "points", "between", "diff", descending=[False, True, True, True, True], nulls_last=True
)
table = standings.filter(pl.col("season") == 2022)
gt = (
    GT(
        table.select("division", "team_id", "team", "gp", "w", "l", "points", "pf", "pa", "diff"),
        groupname_col="division",
    )
    .tab_header("CFL standings, 2022", "Regular season")
    .fmt_number("diff", decimals=0, force_sign=True)
    .cols_label(team_id="", team="Team", gp="GP", w="W", l="L", points="PTS", pf="PF", pa="PA", diff="DIFF")
    .tab_source_note("Data: ESPN via sportsdataverse-py")
)
gt_theme_athletic(gt_sdv_logos(gt, "team_id", league="cfl", id_system="team_id", height=28)).cols_align("left", "team")
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/cfl/6_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 3. How each team changed in a year

Points scored and allowed a game, with a line from 2021 (faded) to 2022. Up and to the right is better.

```python
rates = standings.with_columns(scored=pl.col("pf") / pl.col("gp"), allowed=pl.col("pa") / pl.col("gp"))
colors = sdvplot.palette("cfl", [*WEST, *EAST], id_system="team_id")
fig, ax = plt.subplots(figsize=(8.5, 8))
ax.axline((20, 20), slope=1, color="#bbbbbb", lw=1, ls="--")
for team, color in colors.items():
    line = rates.filter(pl.col("team_id") == team).sort("season")
    ax.plot(line["scored"], line["allowed"], color=color, lw=2.5, alpha=0.6)
for year, alpha, height in [(2021, 0.35, 0.055), (2022, 1.0, 0.085)]:
    at = rates.filter(pl.col("season") == year)
    sdvplot.add_logos(
        ax, at["scored"], at["allowed"], at["team_id"], league="cfl", id_system="team_id", height=height, alpha=alpha
    )
ax.margins(0.1)
ax.invert_yaxis()
ax.set_xlabel("Points scored a game")
ax.set_ylabel("Points allowed a game")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("CFL teams from 2021 (faded) to 2022", loc="left", fontweight="bold")
fig.text(
    0.99,
    0.01,
    "Dashed: scored as many as allowed. Data: ESPN via sportsdataverse-py",
    ha="right",
    fontsize=8,
    color="grey",
)
plt.show()
```

<div class="sdv-output">

![png](cfl_files/cfl_8_0.png)

</div>

## 4. A CFL field next to an NFL one

Give `surface()` a team and the end zones take its color. Drawn to one scale, the Canadian field is 30 yards longer
from back line to back line and nearly 12 yards wider.

```python
fields = [("cfl", "Winnipeg Blue Bombers"), ("nfl", "GB")]
fig, axes = plt.subplots(2, 1, figsize=(10, 10))
for ax, (league, team) in zip(axes, fields, strict=True):
    sdvplot.surface(league, team, center_logo=True, ax=ax)
    ax.set_xlim(-82, 82)
    ax.set_ylim(-40, 40)
    ax.set_title(f"surface({league!r}, {team!r}, center_logo=True)", fontsize=9)
plt.show()
```

<div class="sdv-output">

![png](cfl_files/cfl_10_0.png)

</div>

## Recipe: Is a CFL lead less safe than an NFL lead?

**The brief:** your team is up six after three quarters. In the CFL, that's when someone at the bar says "no lead is
safe". The league has three downs instead of four, a clock that lets the trailing team get more plays in the last three
minutes, and a single point for kicks that aren't returned. Is a lead there really worth less than the same lead in the
NFL?

### 1. Get both leagues

The two CFL seasons from section 2, playoffs included, and eleven NFL regular seasons to measure them against. What we
need is the margin after three quarters and who won, so the ten NFL games that ended tied are left out. ESPN files games
by calendar year, so a season's January games come with the next year's.

```python
def leads(games):
    """The games with a leader after three quarters: how big the lead was, and whether it held."""
    return (
        games.filter(pl.col("home_quarters").list.len() >= 4)
        .with_columns(
            after_three=pl.col("home_quarters").list.head(3).list.sum()
            - pl.col("away_quarters").list.head(3).list.sum(),
            end=pl.col("home_score") - pl.col("away_score"),
        )
        .filter(pl.col("after_three") != 0, pl.col("end") != 0)
        .select("season", lead=pl.col("after_three").abs(), held=pl.col("after_three").sign() == pl.col("end").sign())
    )


nfl = pl.concat(season_games("nfl", year) for year in range(2015, 2027)).filter(
    pl.col("stage") == "regular-season", pl.col("season").is_between(2015, 2025)
)
print(f"{cfl.height} CFL games and {nfl.height:,} NFL games")
both = {"CFL": leads(cfl), "NFL": leads(nfl)}
pl.concat(
    d.select(
        league=pl.lit(name), games=pl.len(), leader_won=pl.col("held").sum(), pct=(100 * pl.col("held").mean()).round(1)
    )
    for name, d in both.items()
)
```

<div class="sdv-output">

```text
154 CFL games and 2,895 NFL games
```

| league | games | leader_won | pct  |
|--------|-------|------------|------|
| CFL    | 146   | 112        | 76.7 |
| NFL    | 2724  | 2270       | 83.3 |

</div>

CFL leaders won less often, by six or seven points in a hundred. But a league with smaller leads would show that too, so
compare leads of the same size.

### 2. Compare like with like

```python
SIZES = ["1 to 4", "5 to 8", "9 to 16", "17 or more"]
sized = pl.concat(
    d.with_columns(league=pl.lit(name), size=pl.col("lead").cut([4, 8, 16], labels=SIZES).cast(pl.String))
    for name, d in both.items()
)
by_size = (
    sized.group_by("league", "size")
    .agg(games=pl.len(), held=pl.col("held").sum())
    .with_columns(share=pl.col("held") / pl.col("games"))
    .sort(pl.col("size").replace_strict(SIZES, range(4)), "league")
)
by_size.with_columns(share=(100 * pl.col("share")).round(0))
```

<div class="sdv-output">

| league | size       | games | held | share |
|--------|------------|-------|------|-------|
| CFL    | 1 to 4     | 37    | 20   | 54.0  |
| NFL    | 1 to 4     | 683   | 432  | 63.0  |
| CFL    | 5 to 8     | 31    | 19   | 61.0  |
| NFL    | 5 to 8     | 601   | 480  | 80.0  |
| CFL    | 9 to 16    | 54    | 49   | 91.0  |
| NFL    | 9 to 16    | 818   | 745  | 91.0  |
| CFL    | 17 or more | 24    | 24   | 100.0 |
| NFL    | 17 or more | 622   | 613  | 99.0  |

</div>

The gap is all in leads of one score. From nine points up, a CFL lead held as often as an NFL one. But the CFL rows
are 24 to 54 games each, so ask how surprising that is.

### 3. Give the CFL the NFL's odds

Fit one curve to the NFL games, the chance that a lead of any size holds. Then hand each CFL lead to that curve. If the
leagues were alike, how many of the CFL leaders should have won?

```python
def steepness(lead, held):
    """The one number b that makes 1 / (1 + exp(-b * lead)) fit the games best, by Newton's method."""
    lead, held, b = lead.to_numpy(), held.to_numpy().astype(float), 0.1
    for _ in range(50):
        chance = 1 / (1 + np.exp(-b * lead))
        b += (lead * (held - chance)).sum() / (lead**2 * chance * (1 - chance)).sum()
    return b


def holds(lead, b):
    return 1 / (1 + np.exp(-b * np.asarray(lead)))


b_nfl = steepness(both["NFL"]["lead"], both["NFL"]["held"])
chance = holds(both["CFL"]["lead"], b_nfl)
expected, give_or_take = chance.sum(), np.sqrt((chance * (1 - chance)).sum())
print(f"At the NFL's odds, CFL leaders win {expected:.0f} of {len(chance)}, give or take {give_or_take:.0f}.")
print(f"They won {both['CFL']['held'].sum()}.")
luck = np.random.default_rng(7).random((100_000, len(chance))) < chance
as_far = (abs(luck.sum(axis=1) - expected) >= abs(expected - both["CFL"]["held"].sum())).mean()
print(f"Luck alone lands that far out, on either side, {as_far:.1%} of the time.")
```

<div class="sdv-output">

```text
At the NFL's odds, CFL leaders win 120 of 146, give or take 4.
They won 112.
Luck alone lands that far out, on either side, 6.3% of the time.
```

</div>

Eight wins short, where luck alone moves the count by about four either way. That's a hint and not proof: two leagues
with the same odds would show a gap this wide, in one direction or the other, about one time in sixteen.

### 4. The chart

The curve is the NFL. The dots are the CFL, with a bar for the range you'd expect from so few games.

```python
def wilson(held, games):
    """The 95% range for a share, which behaves at 0% and 100%."""
    z, share = 1.96, held / games
    middle = (share + z**2 / (2 * games)) / (1 + z**2 / games)
    half = z * np.sqrt(share * (1 - share) / games + z**2 / (4 * games**2)) / (1 + z**2 / games)
    return middle - half, middle + half


fig, ax = plt.subplots(figsize=(9, 5.5))
points = np.linspace(1, 28, 100)
ax.plot(points, 100 * holds(points, b_nfl), color="#013369", lw=3)
ax.text(28.2, 100 * holds(28, b_nfl), "NFL", color="#013369", fontweight="bold", va="center")
middles = sized.filter(pl.col("league") == "CFL").group_by("size").agg(pl.col("lead").mean())
for size, games, held, lead in (
    by_size.filter(pl.col("league") == "CFL")
    .join(middles, on="size")
    .select("size", "games", "held", "lead")
    .iter_rows()
):
    low, high = wilson(held, games)
    ax.plot([lead, lead], [100 * low, 100 * high], color="#c8102e", lw=2.5, alpha=0.5)
    ax.plot(lead, 100 * held / games, "o", color="#c8102e", ms=10)
    ax.annotate(
        f"{size}\n{held} of {games}",
        (lead, 100 * held / games),
        xytext=(9, -22),
        textcoords="offset points",
        fontsize=8.5,
    )
ax.set_ylim(30, 104)
ax.set_xlim(0, 30)
ax.set_yticks([40, 60, 80, 100], ["40%", "60%", "80%", "100%"])
ax.set_xlabel("Points ahead after three quarters")
ax.set_ylabel("How often the lead held")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("CFL leads (red) against the NFL's odds", loc="left", fontweight="bold")
fig.text(
    0.99,
    -0.03,
    "CFL 2021 and 2022, NFL 2015 to 2025. Data: ESPN via sportsdataverse-py",
    ha="right",
    fontsize=8,
    color="grey",
)
plt.show()
```

<div class="sdv-output">

![png](cfl_files/cfl_18_0.png)

</div>

### 5. Test it on a season it hasn't seen

The practical question is which odds to use for a CFL game. Learn a curve from the CFL's 2021 games alone, borrow the
NFL's, or give every leader the same chance, and see which came closest in 2022. The score is the average squared miss,
so lower is better.

```python
learn, unseen = (both["CFL"].filter(pl.col("season") == year) for year in SEASONS)
odds = {
    "the CFL's own 2021 games": holds(unseen["lead"], steepness(learn["lead"], learn["held"])),
    "borrowed from the NFL": holds(unseen["lead"], b_nfl),
    "the same for every lead": np.full(unseen.height, learn["held"].mean()),
}
pl.DataFrame(
    [
        {"odds": name, "games": unseen.height, "score": round(float(((p - unseen["held"].to_numpy()) ** 2).mean()), 3)}
        for name, p in odds.items()
    ]
)
```

<div class="sdv-output">

| odds                     | games | score |
|--------------------------|-------|-------|
| the CFL's own 2021 games | 82    | 0.149 |
| borrowed from the NFL    | 82    | 0.15  |
| the same for every lead  | 82    | 0.185 |

</div>

**The answer:** a big one isn't, and a small one might be. CFL teams nine or more points ahead after three quarters
won 73 of 78, which is what NFL teams would have done. Up by eight or less they won 39 of 68, or 57%, where the NFL's
number is 71%. So the bar has half a point, about one-score leads. For a forecast, though, the NFL's curve did as well
in 2022 as one learned from the CFL's own games, and either beat calling every lead the same.

**Before you rely on it:** the one-score gap was found by looking at four groups and picking out two, which makes gaps
look bigger than they are. It rests on 68 games from two seasons, and ESPN has no more CFL seasons to check it on. And
the count can't say why: three downs, the last three minutes and home crowds are all in there together.

## Run it yourself

<a href="pathname:///notebooks/leagues/cfl.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/cfl.ipynb).
