---
title: "Formula 1 tutorial"
sidebar_label: "Formula 1"
sidebar_position: 62
description: "The 2026 Formula 1 season in constructor logos and driver photos: the title race, the top ten and places gained, plus a recipe that tests whether the circuit decides how much qualifying matters."
---

# Formula 1

sdvplot knows 31 Formula 1 constructors by the ids that Jolpica, the open results database, uses. So its results join to
logos and team colors with nothing to look up, and its driver ids lead to photos. This page draws the 2026 season,
all 23 races, then answers a question.

The [recipe](#recipe-does-the-circuit-decide-how-much-qualifying-matters) is for anyone who writes previews or plays
fantasy: should qualifying count for more at some circuits than others? The R version of the charts is sdvplotR's
[Formula 1 Visualizations](https://sdvplotR.sportsdataverse.org/articles/formula-1-viz.html).

```python
import time

import matplotlib.pyplot as plt
import polars as pl
import requests
from requests.adapters import HTTPAdapter
from sportsdataverse.f1 import parse_f1_mrdata
from urllib3.util import Retry

import sdvplot

SEASON, ROUNDS = 2026, 23
```

## 1. Every result since 2014

`sportsdataverse.f1` has a function for one race's results. For whole seasons it's kinder to the free server to ask for
100 rows at a time and hand the answer to the same parser. That's five or six requests a season, spaced out to stay
under Jolpica's limit of four a second. When it still answers "too many requests", the session waits and asks again.
2014 is when the hybrid engines arrived, a fair place to start.

```python
jolpica = requests.Session()
jolpica.mount("https://", HTTPAdapter(max_retries=Retry(total=7, backoff_factor=2, status_forcelist=[429])))


def season_results(year):
    """One row per driver and race, from Jolpica's season results."""
    pages, offset, total = [], 0, 1
    while offset < total:
        answer = jolpica.get(
            f"https://api.jolpi.ca/ergast/f1/{year}/results.json", params={"limit": 100, "offset": offset}, timeout=60
        )
        answer.raise_for_status()
        total = int(answer.json()["MRData"]["total"])
        pages.append(parse_f1_mrdata(answer.json()))
        offset += 100
        time.sleep(0.5)
    return pl.concat(pages, how="diagonal_relaxed").select(
        pl.col("season", "race_round", "grid", "position", "laps").cast(pl.Int64),
        pl.col("points").cast(pl.Float64),
        "race_name",
        "position_text",
        "status",
        circuit="race_circuit_id",
        team_id="constructor_id",
        driver_id="driver_id",
        driver=pl.format("{} {}", "driver_given_name", "driver_family_name"),
    )


results = pl.concat(season_results(year) for year in range(2014, SEASON + 1)).filter(
    (pl.col("season") < SEASON) | (pl.col("race_round") <= ROUNDS)
)
now = results.filter(pl.col("season") == SEASON)
pl.DataFrame(
    {
        "seasons": results["season"].n_unique(),
        "races": results.n_unique(["season", "race_round"]),
        "rows": results.height,
    }
)
```

<div class="sdv-output">

| seasons | races | rows |
|---------|-------|------|
| 13      | 275   | 5611 |

</div>

## 2. The race for the constructors' title

One line per team in the color Formula 1 gives it on screen, with the logo where the line ends. The points are from the
Grands Prix alone. Sprint races are a separate feed, so the totals run a little under the official ones.

```python
race = (
    now.group_by("team_id", "race_round")
    .agg(pl.col("points").sum())
    .sort("team_id", "race_round")
    .with_columns(total=pl.col("points").cum_sum().over("team_id"))
)
final = race.filter(pl.col("race_round") == ROUNDS).sort("total", descending=True)
colors = sdvplot.palette("f1", final["team_id"].to_list(), id_system="team_id")
spots, floor = [], -22
for total in final["total"][::-1]:  # from the last team up, keep each logo clear of the one below
    floor = max(total, floor + 34)
    spots.insert(0, floor)

fig, ax = plt.subplots(figsize=(10, 6.5))
for team, total, spot in zip(final["team_id"], final["total"], spots, strict=True):
    line = race.filter(pl.col("team_id") == team)
    ax.plot(line["race_round"], line["total"], color=colors[team], lw=2.5)
    ax.plot([ROUNDS, ROUNDS + 1], [total, spot], color=colors[team], lw=1, alpha=0.5)
    ax.text(ROUNDS + 2.6, spot, f"{total:.0f}", va="center", fontsize=9)
sdvplot.add_logos(
    ax, [ROUNDS + 1.7] * len(spots), spots, final["team_id"].to_list(), league="f1", id_system="team_id", height=0.045
)
ax.set_xlim(1, ROUNDS + 3.5)
ax.set_ylim(0, max(spots) + 30)
ax.set_xticks(range(1, ROUNDS + 1, 2))
ax.set_xlabel("Round")
ax.set_ylabel("Points in Grands Prix")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title(f"The constructors' race, {SEASON}", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: Jolpica via sportsdataverse-py. Sprints not included", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](formula-1_files/formula-1_5_0.png)

</div>

## 3. The drivers, with photos

Jolpica's driver ids work with `id_system="league"` in the headshot helpers. The photos come from Wikimedia Commons,
each under its own free license, and the photographer's credit is in the package's
[`f1_headshots.csv`](https://github.com/sportsdataverse/sdvplot/blob/main/src/sdvplot/data/f1_headshots.csv). Print the
credits when you publish a chart with these photos.

```python
from great_tables import GT

from sdvplot.great_tables import gt_sdv_headshots, gt_sdv_logos, gt_theme_athletic

drivers = (
    now.sort("race_round")
    .group_by("driver_id")
    .agg(
        pl.col("driver", "team_id").last(),
        pl.col("points").sum(),
        wins=(pl.col("position") == 1).sum(),
        podiums=(pl.col("position") <= 3).sum(),
        poles=(pl.col("grid") == 1).sum(),
        out=(~pl.col("position_text").str.contains(r"^\d+$")).sum(),
    )
    .sort("points", "wins", descending=True)
    .head(10)
)
gt = (
    GT(drivers.select("driver_id", "driver", "team_id", "points", "wins", "podiums", "poles", "out"))
    .tab_header(f"Formula 1's top ten, {SEASON}", f"Grands Prix only, after round {ROUNDS}")
    .fmt_number("points", decimals=0)
    .cols_label(
        driver_id="",
        driver="Driver",
        team_id="",
        points="PTS",
        wins="Wins",
        podiums="Podiums",
        poles="First on grid",
        out="Not classified",
    )
    .tab_source_note("Data: Jolpica via sportsdataverse-py. Photos: Wikimedia Commons")
)
gt = gt_sdv_logos(gt, "team_id", league="f1", id_system="team_id", height=22)
gt_theme_athletic(gt_sdv_headshots(gt, "driver_id", league="f1", id_system="league", height=34)).cols_align(
    "left", "driver"
)
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/formula-1/7_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 4. Who gains places on Sunday?

The average gap between where a driver started and finished, counting only the races they finished. A driver who
stops in the last few laps still gets a position, so the filter asks for the status too. Drivers near the front have
little to gain, so read this with the grid in mind: the label shows each one's average start.

```python
at_the_flag = pl.col("position_text").str.contains(r"^\d+$") & pl.col("status").str.contains("Finished|Lap")
moves = (
    now.filter(at_the_flag, pl.col("grid") > 0)
    .group_by("driver_id")
    .agg(
        pl.col("driver", "team_id").last(),
        gained=(pl.col("grid") - pl.col("position")).mean(),
        start=pl.col("grid").mean(),
        races=pl.len(),
    )
    .filter(pl.col("races") >= 10)
    .sort("gained", "driver_id")
)
rows = list(range(moves.height))
teams = moves["team_id"].to_list()
fig, ax = plt.subplots(figsize=(9, 8))
ax.barh(rows, moves["gained"], color=sdvplot.team_colors("f1", teams, id_system="team_id"), height=0.7)
ax.axvline(0, color="#333333", lw=0.8)
sdvplot.add_logos(
    ax,
    [g + (0.3 if g >= 0 else -0.3) for g in moves["gained"]],
    rows,
    teams,
    league="f1",
    id_system="team_id",
    height=0.032,
)
ax.set_yticks(rows, [f"{name} ({start:.0f})" for name, start in moves.select("driver", "start").iter_rows()])
ax.tick_params(axis="y", length=0)
ax.margins(x=0.12, y=0.02)
ax.set_xlabel("Average places gained from the grid, in races finished")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title(f"Who gains places on Sunday, {SEASON}", loc="left", fontweight="bold")
fig.text(
    0.99, 0.01, "In brackets: average start. Data: Jolpica via sportsdataverse-py", ha="right", fontsize=8, color="grey"
)
plt.show()
```

<div class="sdv-output">

![png](formula-1_files/formula-1_9_0.png)

</div>

## Recipe: Does the circuit decide how much qualifying matters?

**The brief:** you write the Friday preview. Everyone says qualifying is everything in Monaco and nothing much at Spa,
so you'd like a number for each circuit: how closely does the finish follow the grid here? Then you'd lean on
qualifying where the number is high. Is that number real?

### 1. One number for each race

Rank the starters by grid and by result, and correlate the two ranks. A race that finishes in grid order scores 1, and
one where the grid told you nothing scores 0. Drivers who started from the pit lane go to the back of the grid, and
those who withdrew before the start are left out. So is Spa in 2021, which counted after a few laps behind the safety
car and finished exactly as it started.

```python
starters = (
    results.filter(pl.col("position_text") != "W", pl.col("laps").max().over("season", "race_round") > 10)
    .with_columns(grid=pl.when(pl.col("grid") == 0).then(99).otherwise(pl.col("grid")))
    .with_columns(pl.col("grid", "position").rank().over("season", "race_round").name.suffix("_rank"))
)
races = (
    starters.group_by("season", "race_round", "circuit", "race_name")
    .agg(follows=pl.corr("grid_rank", "position_rank"))
    .sort("season", "race_round")
)
races.select(
    races=pl.len(),
    average=pl.col("follows").mean().round(2),
    lowest=pl.col("follows").min().round(2),
    highest=pl.col("follows").max().round(2),
)
```

<div class="sdv-output">

| races | average | lowest | highest |
|-------|---------|--------|---------|
| 274   | 0.62    | -0.07  | 0.96    |

</div>

### 2. The table everyone wants

Average it for each circuit that held a race before 2023, and the preview seems to write itself:

```python
KNOWN = 2022  # learn from the seasons up to here, and test on the ones after
known = races.filter(pl.col("season") <= KNOWN)
circuits = known.group_by("circuit").agg(races=pl.len(), then=pl.col("follows").mean()).sort("then", descending=True)
circuits.filter(pl.col("races") >= 5).with_columns(pl.col("then").round(2))
```

<div class="sdv-output">

| circuit    | races | then |
|------------|-------|------|
| shanghai   | 6     | 0.73 |
| rodriguez  | 7     | 0.72 |
| monaco     | 8     | 0.69 |
| yas_marina | 9     | 0.68 |
| suzuka     | 7     | 0.68 |
| …          | …     | …    |
| sochi      | 8     | 0.56 |
| spa        | 8     | 0.53 |
| marina_bay | 7     | 0.53 |
| americas   | 8     | 0.47 |
| baku       | 6     | 0.45 |

</div>

### 3. Test it on seasons it hasn't seen

If those numbers belong to the circuits, they should come back. Take every race from 2023 on at a circuit with at least
one earlier race, and forecast how closely it would follow the grid in three ways: the circuit's own average, one number
for every race, and a mix that trusts a circuit's average more the more races are behind it.

```python
everywhere = known["follows"].mean()
own = known.join(circuits, on="circuit")
noise = ((own["follows"] - own["then"]) ** 2).sum() / (own.height - circuits.height)
spread = ((circuits["then"] - everywhere) ** 2 * circuits["races"]).sum() / (circuits.height - 1)
real = max((spread - noise) / circuits["races"].mean(), 0)  # what's left between circuits once race-to-race luck is out
weight = pl.col("races") / (pl.col("races") + noise / real)
circuits = circuits.with_columns(mix=everywhere + (pl.col("then") - everywhere) * weight)

test = races.filter(pl.col("season") > KNOWN).join(circuits, on="circuit")
misses = {
    "one number for every race": pl.lit(everywhere),
    "the circuit's own average": pl.col("then"),
    "a mix of the two": pl.col("mix"),
}
print(f"{test.height} races. Race-to-race spread {noise**0.5:.2f}, circuit-to-circuit {real**0.5:.2f}")
pl.concat(
    test.select(forecast=pl.lit(name), typical_miss=((pl.col("follows") - guess) ** 2).mean().sqrt().round(3))
    for name, guess in misses.items()
)
```

<div class="sdv-output">

```text
88 races. Race-to-race spread 0.20, circuit-to-circuit 0.04
```

| forecast                  | typical_miss |
|---------------------------|--------------|
| one number for every race | 0.198        |
| the circuit's own average | 0.215        |
| a mix of the two          | 0.197        |

</div>

```python
worse = (test["follows"] - test["then"]) ** 2 - (test["follows"] - everywhere) ** 2
give_or_take = 2 * worse.std() / len(worse) ** 0.5
print(f"The circuit's average misses by {worse.mean():.3f} more squared, give or take {give_or_take:.3f}")
```

<div class="sdv-output">

```text
The circuit's average misses by 0.007 more squared, give or take 0.009
```

</div>

The circuit's own average does no better than one number for everywhere. If anything it's a touch worse, though that
gap is within luck. The mix does no better either, because there's little to mix in: races at one track differ from each
other by about five times as much as the tracks do.

Retirements could be hiding the pattern, since a blown engine has nothing to do with overtaking. So count only the
drivers who finished:

```python
finished = (
    starters.filter(at_the_flag)
    .with_columns(pl.col("grid", "position").rank().over("season", "race_round").name.suffix("_rank"))
    .group_by("season", "race_round", "circuit")
    .agg(follows=pl.corr("grid_rank", "position_rank"))
)
before = finished.filter(pl.col("season") <= KNOWN)
check = finished.filter(pl.col("season") > KNOWN).join(
    before.group_by("circuit").agg(then=pl.col("follows").mean()), on="circuit"
)
check.select(
    average=before["follows"].mean(),
    miss_one_number=((pl.col("follows") - before["follows"].mean()) ** 2).mean().sqrt(),
    miss_own_average=((pl.col("follows") - pl.col("then")) ** 2).mean().sqrt(),
).select(pl.all().round(3))
```

<div class="sdv-output">

| average | miss_one_number | miss_own_average |
|---------|-----------------|------------------|
| 0.774   | 0.149           | 0.16             |

</div>

### 4. The chart

Each dot is a circuit. If circuits had a lasting number, the dots would climb along the dashed line. They make a cloud.

```python
again = (
    test.group_by("circuit")
    .agg(pl.col("then").first(), pl.col("races").first(), after=pl.col("follows").mean(), later=pl.len())
    .filter(pl.col("races") >= 3, pl.col("later") >= 3)
    .sort("then")
)
NAMES = {
    "monaco": "Monaco",
    "spa": "Spa",
    "monza": "Monza",
    "hungaroring": "Hungaroring",
    "silverstone": "Silverstone",
    "suzuka": "Suzuka",
    "marina_bay": "Singapore",
    "interlagos": "Interlagos",
    "catalunya": "Barcelona",
    "bahrain": "Bahrain",
    "albert_park": "Melbourne",
    "red_bull_ring": "Austria",
    "americas": "Austin",
    "rodriguez": "Mexico City",
    "baku": "Baku",
    "villeneuve": "Montreal",
    "shanghai": "Shanghai",
    "yas_marina": "Abu Dhabi",
    "imola": "Imola",
    "zandvoort": "Zandvoort",
    "jeddah": "Jeddah",
}
fig, ax = plt.subplots(figsize=(8, 7))
ax.axline((0.6, 0.6), slope=1, color="#999999", ls="--", lw=1)
ax.scatter(
    again["then"], again["after"], s=60, color=["#e10600" if c == "monaco" else "#38383f" for c in again["circuit"]]
)
for circuit, then, after in again.select("circuit", "then", "after").iter_rows():
    left, below = circuit in ("monza", "catalunya", "villeneuve"), circuit in ("monaco", "bahrain", "rodriguez")
    ax.annotate(
        NAMES[circuit],
        (then, after),
        xytext=(-7 if left else 7, -10 if below else 4),
        textcoords="offset points",
        ha="right" if left else "left",
        fontsize=8.5,
    )
ax.set_xlabel(f"How closely races followed the grid, 2014 to {KNOWN}")
ax.set_ylabel(f"The same circuits, {KNOWN + 1} to {SEASON}")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("A circuit's past says little about its next race", loc="left", fontweight="bold")
fig.text(
    0.99, 0.01, "Circuits with three or more races on both sides. Data: Jolpica", ha="right", fontsize=8, color="grey"
)
plt.show()
print(f"{again.height} circuits, correlation {again.select(pl.corr('then', 'after')).item():.2f}")
```

<div class="sdv-output">

![png](formula-1_files/formula-1_20_0.png)

```text
18 circuits, correlation 0.19
```

</div>

### 5. What the grid is worth everywhere

Drop the circuits, and the grid turns out to be steady enough to use. This is how often each starting place won, reached
the podium and scored, in the nine seasons before 2023 and in the four since:

```python
def worth(rows):
    return rows.group_by("grid").agg(
        won=(100 * (pl.col("position") == 1).mean()).round(0),
        podium=(100 * (pl.col("position") <= 3).mean()).round(0),
        top_ten=(100 * (pl.col("position") <= 10).mean()).round(0),
    )


slots = starters.filter(pl.col("grid") <= 12)
worth(slots.filter(pl.col("season") <= KNOWN)).join(
    worth(slots.filter(pl.col("season") > KNOWN)), on="grid", suffix="_since"
).sort("grid")
```

<div class="sdv-output">

| grid | won  | podium | top_ten | won_since | podium_since | top_ten_since |
|------|------|--------|---------|-----------|--------------|---------------|
| 1    | 52.0 | 81.0   | 90.0    | 60.0      | 83.0         | 94.0          |
| 2    | 25.0 | 71.0   | 88.0    | 21.0      | 73.0         | 95.0          |
| 3    | 11.0 | 58.0   | 91.0    | 8.0       | 44.0         | 84.0          |
| 4    | 4.0  | 34.0   | 85.0    | 4.0       | 42.0         | 91.0          |
| 5    | 2.0  | 15.0   | 76.0    | 2.0       | 24.0         | 84.0          |
| …    | …    | …      | …       | …         | …            | …             |
| 8    | 1.0  | 4.0    | 62.0    | 0.0       | 1.0          | 69.0          |
| 9    | 0.0  | 3.0    | 60.0    | 1.0       | 2.0          | 57.0          |
| 10   | 2.0  | 4.0    | 55.0    | 0.0       | 2.0          | 55.0          |
| 11   | 0.0  | 2.0    | 47.0    | 0.0       | 1.0          | 42.0          |
| 12   | 0.0  | 1.0    | 39.0    | 0.0       | 2.0          | 24.0          |

</div>

And here is 2026 against it: the bars are how often each place on the grid won from 2014 to 2025, and each logo is one
of this season's winners, stacked on the place they started from.

```python
past = worth(starters.filter(pl.col("season") < SEASON, pl.col("grid") <= 20)).sort("grid")
winners = (
    now.filter(pl.col("position") == 1)
    .sort("grid", "team_id")
    .with_columns(stack=pl.int_range(pl.len()).over("grid"))
    .join(past.select("grid", "won"), on="grid")
)
fig, ax = plt.subplots(figsize=(10, 7))
ax.bar(past["grid"], past["won"], color="#d9d9de", width=0.8)
sdvplot.add_logos(
    ax,
    winners["grid"].to_list(),
    (winners["won"] + 5 + 5.5 * winners["stack"]).to_list(),
    winners["team_id"].to_list(),
    league="f1",
    id_system="team_id",
    height=0.04,
)
ax.set_xticks(past["grid"], [f"{place}\n{won:.0f}%" for place, won in past.select("grid", "won").iter_rows()])
ax.set_ylim(0, max(winners["won"] + 5.5 * winners["stack"]) + 11)
ax.set_yticks([])
ax.set_xlabel("Place on the grid, and how often it won")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title(f"Where the winners started: 2014 to 2025 (bars) and {SEASON} (logos)", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: Jolpica via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](formula-1_files/formula-1_24_0.png)

</div>

**The answer:** not in a way you can use. Over eighteen circuits, how closely races followed the grid from 2014 to 2022
says little about the seasons since (a correlation of 0.19), and forecasting a race from its circuit's own history
missed by as much as using one number everywhere. Monaco was above the middle both times, but so were Barcelona and
Abu Dhabi. So write the same thing for every track: pole has won a little over half the time, the front row about four
times in five, and a driver starting seventh or lower reaches the podium less than one time in ten. In 2026 pole won
15 of the 23. It's never certain, though: Andrea Kimi Antonelli won at Monza from 19th.

**Before you rely on it:** each circuit has one race a year, so this test could miss a small real difference.
It measures how the finish follows the grid, which isn't the same as how hard it is to overtake: at a track with no passing, a safety car or a wall still shuffles the order. Penalties are in the grid
already. The front row's record also belongs partly to the cars, since the fastest car tends to start first.

## Run it yourself

<a href="pathname:///notebooks/leagues/formula-1.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/formula-1.ipynb).
