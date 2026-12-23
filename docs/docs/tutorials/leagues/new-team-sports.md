---
title: "Lacrosse, footy, rugby & volleyball tutorial"
sidebar_label: "Lacrosse, footy, rugby & volleyball"
sidebar_position: 59
description: "Lacrosse, Australian football, rugby, college volleyball, field hockey, water polo and indoor golf: a logo wall of 14 new leagues, standings, a team's logo on a lacrosse field, and a recipe on what home ground is worth in the AFL and NRL."
---

# Lacrosse, Australian football, rugby & college volleyball

sdvplot now knows the teams of 14 more leagues: pro and college lacrosse, Australian football, rugby league and rugby
union, college volleyball, field hockey and water polo, and the two indoor golf leagues. This page draws them all once,
then makes four charts and tables from their 2026 seasons.

It ends with a [recipe](#recipe-what-is-home-ground-worth) for anyone who picks games: what is home ground worth, and
when is it worth nothing? The surfaces these sports play on have
[their own page](lacrosse-tennis-volleyball-curling.md). The R version of the charts is sdvplotR's
[Lacrosse, Footy, Rugby and Volleyball Visualizations](https://sdvplotR.sportsdataverse.org/articles/new-team-sports-viz.html).

```python
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
import requests
from sportsdataverse import lacrosse

import sdvplot

SEASON = 2026
ESPN = "https://site.api.espn.com/apis"


def espn(path, **params):
    """One of ESPN's public pages, for the leagues sportsdataverse-py 0.2.0 has no function for yet."""
    answer = requests.get(f"{ESPN}/{path}", params=params, timeout=60)
    answer.raise_for_status()
    return answer.json()
```

## 1. Fourteen leagues at a glance

Every one of these leagues uses ESPN's team ids, so an id from any ESPN page works with `id_system="team_id"`. Up to
ten teams from each:

```python
NEW = {
    "pll": "Premier Lacrosse League",
    "nll": "National Lacrosse League",
    "ncaa_mlacrosse": "Men's college lacrosse",
    "ncaa_wlacrosse": "Women's college lacrosse",
    "afl": "Australian Football League",
    "nrl": "National Rugby League",
    "rugby": "Rugby union",
    "ncaa_mvolleyball": "Men's college volleyball",
    "ncaa_wvolleyball": "Women's college volleyball",
    "ncaa_fieldhockey": "College field hockey",
    "ncaa_mwaterpolo": "Men's college water polo",
    "ncaa_wwaterpolo": "Women's college water polo",
    "tgl": "TGL",
    "wtgl": "WTGL",
}
teams = sdvplot.teams().filter(pl.col("league").is_in(list(NEW)))

fig, ax = plt.subplots(figsize=(10, 11))
for row, (league, name) in enumerate(NEW.items()):
    here = teams.filter(pl.col("league") == league)
    ten = here.sort("name").head(10)["team_id"].to_list()
    sdvplot.add_logos(ax, range(len(ten)), [row] * len(ten), ten, league=league, id_system="team_id", height=0.045)
    ax.text(-0.8, row, f"{name}\n{here.height} teams", ha="right", va="center", fontsize=9)
ax.set_xlim(-0.7, 9.7)
ax.set_ylim(len(NEW) - 0.4, -0.6)
ax.set_axis_off()
ax.set_title("Fourteen leagues new to sdvplot", loc="left", fontweight="bold")
fig.subplots_adjust(left=0.27)
plt.show()
```

<div class="sdv-output">

![png](new-team-sports_files/new-team-sports_3_0.png)

</div>

## 2. The NLL table

sportsdataverse-py reads the box lacrosse standings from ESPN, and the logos join on `team_id`.

```python
from great_tables import GT

from sdvplot.great_tables import gt_sdv_logos, gt_theme_athletic

nll = lacrosse.espn_lacrosse_standings(league="nll", season=SEASON)
table = nll.sort("win_percent", "point_differential", descending=True).select(
    pl.col("team_id").cast(pl.String).alias("logo"),
    pl.col("team_display_name").alias("team"),
    pl.col("wins", "losses").cast(pl.Int64),
    "win_percent",
    pl.col("points_for", "points_against", "point_differential").cast(pl.Int64),
)
gt = (
    GT(table)
    .tab_header("NLL standings, 2025-26", "Regular season")
    .fmt_number("win_percent", decimals=3)
    .fmt_number("point_differential", decimals=0, force_sign=True)
    .cols_label(
        logo="",
        team="Team",
        wins="W",
        losses="L",
        win_percent="PCT",
        points_for="GF",
        points_against="GA",
        point_differential="DIFF",
    )
    .tab_source_note("Data: ESPN via sportsdataverse-py")
)
gt_theme_athletic(gt_sdv_logos(gt, "logo", league="nll", id_system="team_id", height=26)).cols_align("left", "team")
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/new-team-sports/5_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 3. The AFL ladder's tiebreak

Teams level on points in Australian football are split by percentage: points scored for every 100 allowed. The bars
are in club colors and start at 100, where a team scores as much as it concedes.

```python
def standings(path):
    """One row per team from ESPN's standings, with every stat it lists as text."""
    page = espn(f"v2/sports/{path}/standings", season=SEASON)
    return pl.DataFrame(
        [
            {"team_id": entry["team"]["id"], "team": entry["team"]["displayName"]}
            | {stat["name"]: stat.get("displayValue") for stat in entry["stats"]}
            for group in page.get("children") or [page]
            for entry in group["standings"].get("entries", [])
        ],
        infer_schema_length=None,
    )


ladder = (
    standings("australian-football/afl")
    .with_columns(pl.col("rank").cast(pl.Int64), pl.col("percentage").cast(pl.Float64))
    .sort("rank")
)
fig, ax = plt.subplots(figsize=(8, 8))
places = ladder["rank"].to_list()
over = (ladder["percentage"] - 100).to_list()
ids = ladder["team_id"].to_list()
ax.barh(places, over, left=100, height=0.7, color=sdvplot.team_colors("afl", ids, id_system="team_id"))
sdvplot.add_logos(
    ax, [100 + o + (4 if o >= 0 else -4) for o in over], places, ids, league="afl", id_system="team_id", height=0.05
)
ax.axvline(100, color="#333333", lw=0.8)
ax.set_ylim(18.6, 0.4)
ax.set_xlim(56, 144)
ax.set_yticks(places)
ax.set_ylabel("Place on the ladder")
ax.set_xlabel("Percentage (points scored per 100 allowed)")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title(f"AFL ladder and percentage, {SEASON}", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ESPN", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](new-team-sports_files/new-team-sports_7_0.png)

</div>

## 4. Where volleyball's best teams won

The 12 best records in Division I women's volleyball going into the NCAA tournament, split by where the wins came.

```python
PLACES = {"homeWins": ("Home", "#1b4965"), "roadWins": ("Away", "#5fa8d3"), "neutralWins": ("Neutral", "#cae9ff")}
volleyball = standings("volleyball/womens-college-volleyball").with_columns(
    pl.col("wins", "losses", *PLACES).cast(pl.Int64)
)
best = (
    volleyball.with_columns(pct=pl.col("wins") / (pl.col("wins") + pl.col("losses")))
    .sort("pct", "wins", descending=True)
    .head(12)
)
x = list(range(best.height))
fig, ax = plt.subplots(figsize=(10, 5.2))
base = pl.zeros(best.height, dtype=pl.Int64, eager=True)
for column, (label, color) in PLACES.items():
    ax.bar(x, best[column], bottom=base, color=color, width=0.75, label=label)
    base = base + best[column]
schools = best["team_id"].to_list()
sdvplot.add_logos(ax, x, (base + 2.2).to_list(), schools, league="ncaa_wvolleyball", id_system="team_id", height=0.09)
ax.set_xticks(x, [f"{won}-{lost}" for won, lost in best.select("wins", "losses").iter_rows()])
ax.set_ylim(0, base.max() + 5)
ax.set_ylabel("Matches won")
ax.legend(frameon=False, ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.08))
ax.spines[["top", "right"]].set_visible(False)
ax.set_title(f"The best records before the NCAA tournament, women's volleyball {SEASON}", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ESPN", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](new-team-sports_files/new-team-sports_9_0.png)

</div>

## 5. A team's logo on a lacrosse field

The four lacrosse leagues also work as [surfaces](lacrosse-tennis-volleyball-curling.md), so they take a
team. The grass stays green, as it does for soccer and baseball, and `center_logo=True` puts the team's logo at midfield.

```python
fields = [("pll", "New York Atlas"), ("ncaa_mlacrosse", "Notre Dame")]
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
for ax, (league, team) in zip(axes, fields, strict=True):
    sdvplot.surface(league, team, center_logo=True, ax=ax)
    ax.set_title(f"surface({league!r}, {team!r}, center_logo=True)", fontsize=9)
plt.show()
```

<div class="sdv-output">

![png](new-team-sports_files/new-team-sports_11_0.png)

</div>

## Recipe: What is home ground worth?

**The brief:** you run the office tipping competition. Everyone gives the home team a few points, every week, in every
game. But Melbourne's clubs share two grounds, so in nearly a third of the Victorian clubs' home games the "visitors"
are at home too. When should you count
home ground, and for how much?

There are two ideas to test: that it's the *trip* that hurts visitors, or that it's playing on a *ground that isn't
yours*. Australia is a good place to tell them apart, because so many clubs share a city.

### 1. Get the seasons

One request a season for the AFL and for rugby league's NRL. Leave out 2020 and 2021, when the pandemic moved clubs
away from home for weeks at a time, and keep the regular season only. That gives eight AFL seasons, since ESPN's start
in 2017, and ten in the NRL.

```python
YEARS = [year for year in range(2015, SEASON + 1) if year not in (2020, 2021)]


def results(path, league):
    """One row per regular-season game."""
    rows = []
    for year in YEARS:
        for event in espn(f"site/v2/sports/{path}/scoreboard", dates=year, limit=1000)["events"]:
            game = event["competitions"][0]
            side = {team["homeAway"]: team for team in game["competitors"]}
            if "reg" in event["season"]["slug"] and event["status"]["type"]["completed"]:
                rows.append(
                    {
                        "league": league,
                        "season": year,
                        "date": event["date"],
                        "ground": game.get("venue", {}).get("fullName"),
                        "home": side["home"]["team"]["displayName"],
                        "away": side["away"]["team"]["displayName"],
                        "margin": int(side["home"]["score"]) - int(side["away"]["score"]),
                    }
                )
    return pl.DataFrame(rows)


games = pl.concat([results("australian-football/afl", "AFL"), results("rugby-league/3", "NRL")])
games.group_by("league", maintain_order=True).agg(
    seasons=pl.col("season").n_unique(),
    games=pl.len(),
    home_won_pct=(100 * (pl.col("margin") > 0).mean()).round(1),
    home_margin=pl.col("margin").mean().round(1),
)
```

<div class="sdv-output">

| league | seasons | games | home_won_pct | home_margin |
|--------|---------|-------|--------------|-------------|
| AFL    | 8       | 1620  | 57.2         | 6.1         |
| NRL    | 10      | 1984  | 55.6         | 2.2         |

</div>

### 2. Ask whose ground it is

No list of stadiums needed: a ground is a club's own if it hosted three or more games there that season. Then every game
is one of three kinds. The *ground is shared* when it's the visitors' own too. Otherwise the visitors are either
*from the same city or state* or they *traveled*. Games moved to a ground that isn't the home club's own are left out.

```python
AFL_STATES = {
    "Adelaide Crows": "SA",
    "Port Adelaide": "SA",
    "Brisbane Lions": "QLD",
    "Gold Coast SUNS": "QLD",
    "Fremantle": "WA",
    "West Coast Eagles": "WA",
    "GWS GIANTS": "NSW",
    "Sydney Swans": "NSW",
}  # the other ten clubs are in Victoria
SYDNEY = ["Bulldogs", "Dragons", "Eels", "Panthers", "Rabbitohs", "Roosters", "Sea Eagles", "Sharks", "Wests Tigers"]
KINDS = ["ground is shared", "visitors are local", "visitors traveled"]


def area(club):
    """The AFL club's state; Sydney or Brisbane for an NRL club, else the club itself, the only one in its city."""
    afl = pl.col(club).replace_strict(AFL_STATES, default="VIC")
    nrl = (
        pl.when(pl.col(club).is_in(SYDNEY))
        .then(pl.lit("Sydney"))
        .when(pl.col(club).is_in(["Broncos", "Dolphins"]))
        .then(pl.lit("Brisbane"))
        .otherwise(pl.col(club))
    )
    return pl.when(pl.col("league") == "AFL").then(afl).otherwise(nrl)


own = games.group_by("league", "season", "ground", club="home").len().filter(pl.col("len") >= 3).drop("len")
at = ["league", "season", "ground"]
games = (
    games.join(own, left_on=[*at, "home"], right_on=[*at, "club"], how="semi")
    .join(own.with_columns(shared=True), left_on=[*at, "away"], right_on=[*at, "club"], how="left")
    .with_columns(
        kind=pl.when(pl.col("shared"))
        .then(pl.lit(KINDS[0]))
        .when(area("home") == area("away"))
        .then(pl.lit(KINDS[1]))
        .otherwise(pl.lit(KINDS[2]))
    )
    .sort("date")
)
games.group_by("league", "kind").len("games").sort("league", "kind")
```

<div class="sdv-output">

| league | kind               | games |
|--------|--------------------|-------|
| AFL    | ground is shared   | 273   |
| AFL    | visitors are local | 231   |
| AFL    | visitors traveled  | 984   |
| NRL    | ground is shared   | 70    |
| NRL    | visitors are local | 451   |
| NRL    | visitors traveled  | 1218  |

</div>

### 3. Take out who was playing

Good clubs win everywhere, so give each club a strength for each season and fit it at the same time as the three home
numbers. What's left is what the ground itself was worth. The range is two standard errors either way.

```python
def home_worth(rows):
    """Points the home side gains in each kind of game, with every club's strength that season held equal."""
    clubs = pl.concat([rows.select("season", club=side) for side in ("home", "away")]).unique().sort("season", "club")
    column = {key: i for i, key in enumerate(clubs.iter_rows())}
    design = np.zeros((rows.height, len(column) + len(KINDS)))
    for i, (season, home, away, kind) in enumerate(rows.select("season", "home", "away", "kind").iter_rows()):
        design[i, column[season, home]] = 1
        design[i, column[season, away]] = -1
        design[i, len(column) + KINDS.index(kind)] = 1
    margin = rows["margin"].to_numpy()
    fit = np.linalg.lstsq(design, margin, rcond=None)[0]
    left = margin - design @ fit
    spread = left @ left / (rows.height - np.linalg.matrix_rank(design))
    error = np.sqrt(np.diag(np.linalg.pinv(design.T @ design))[-3:] * spread)
    return pl.DataFrame({"kind": KINDS, "worth": fit[-3:], "give_or_take": 2 * error})


worth = pl.concat(
    [home_worth(games.filter(pl.col("league") == name)).with_columns(league=pl.lit(name)) for name in ("AFL", "NRL")]
)
worth.select("league", "kind", pl.col("worth", "give_or_take").round(1))
```

<div class="sdv-output">

| league | kind               | worth | give_or_take |
|--------|--------------------|-------|--------------|
| AFL    | ground is shared   | -1.3  | 3.9          |
| AFL    | visitors are local | 7.4   | 4.3          |
| AFL    | visitors traveled  | 8.1   | 2.0          |
| NRL    | ground is shared   | 1.0   | 4.0          |
| NRL    | visitors are local | 4.0   | 1.6          |
| NRL    | visitors traveled  | 2.5   | 1.0          |

</div>

### 4. The chart

If the trip mattered, the bottom row would sit well to the right of the middle one. It doesn't in either league. In the
AFL the row that stands apart is the top one, where the visitors know the ground as well as the home side. NRL margins
are about half the size of AFL ones, so compare rows, not panels.

```python
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
for ax, name, color in zip(axes, ("AFL", "NRL"), ("#0a4c92", "#1a7f37"), strict=True):
    rows = worth.filter(pl.col("league") == name)
    ax.axvline(0, color="#999999", lw=1, ls="--")
    ax.errorbar(rows["worth"], KINDS, xerr=rows["give_or_take"], fmt="o", ms=9, lw=2.5, color=color)
    for kind, points in rows.select("kind", "worth").iter_rows():
        ax.annotate(f"{points:+.1f}", (points, kind), xytext=(0, 10), textcoords="offset points", ha="center")
    sdvplot.add_logos(ax, [0.08], [0.16], [name], league=name.lower(), height=0.17, transform=ax.transAxes)
    ax.set_xlabel("Points home ground was worth")
    ax.spines[["top", "right"]].set_visible(False)
axes[0].margins(y=0.25)
axes[0].invert_yaxis()
fig.suptitle("Visitors from down the road do no better than those who traveled", x=0.01, ha="left", fontweight="bold")
fig.tight_layout()
plt.show()
```

<div class="sdv-output">

![png](new-team-sports_files/new-team-sports_19_0.png)

</div>

### 5. Test it on seasons it hasn't seen

First, does the AFL pattern repeat? Fit the seasons up to 2024 and the two since separately:

```python
afl = games.filter(pl.col("league") == "AFL")
spans = {"up to 2024": pl.col("season") <= 2024, "2025 and 2026": pl.col("season") > 2024}
pl.DataFrame({"kind": KINDS} | {span: home_worth(afl.filter(rows))["worth"].round(1) for span, rows in spans.items()})
```

<div class="sdv-output">

| kind               | up to 2024 | 2025 and 2026 |
|--------------------|------------|---------------|
| ground is shared   | -2.1       | 1.0           |
| visitors are local | 7.0        | 8.6           |
| visitors traveled  | 8.0        | 8.4           |

</div>

It does. Then the question that matters in a tipping competition: does knowing it win tips? Learn from the seasons up
to 2024 and forecast 2025 and 2026 game by game. A club's strength is its average margin so far that season, pulled
towards zero early on when there's little to go by. Three tipsters use it: one ignores home ground, one gives every home
team the same points, and one gives points only when the ground isn't shared.

```python
def with_form(rows):
    """Add the gap in average margin between the two clubs before each game, starting afresh each season."""
    so_far, gaps = {}, []
    for season, home, away, margin in rows.select("season", "home", "away", "margin").iter_rows():
        past = [so_far.setdefault((season, club), []) for club in (home, away)]
        gaps.append(sum(past[0]) / (len(past[0]) + 4) - sum(past[1]) / (len(past[1]) + 4))
        past[0].append(margin)
        past[1].append(-margin)
    return rows.with_columns(form=pl.Series(gaps))


afl = with_form(afl)
learn, unseen = afl.filter(pl.col("season") <= 2024), afl.filter(pl.col("season") > 2024)
TIPSTERS = {
    "ignores home ground": [],
    "same points every game": [pl.lit(1.0)],
    "only if the ground isn't shared": [(pl.col("kind") != KINDS[0]).cast(pl.Float64)],
}


def inputs(rows, extra):
    return rows.select("form", *(column.alias(f"home{i}") for i, column in enumerate(extra))).to_numpy()


scores = []
for tipster, extra in TIPSTERS.items():
    weights = np.linalg.lstsq(inputs(learn, extra), learn["margin"].to_numpy(), rcond=None)[0]
    tips = unseen.with_columns(tip=pl.Series(inputs(unseen, extra) @ weights))
    right = ((pl.col("tip") > 0) == (pl.col("margin") > 0)) & (pl.col("margin") != 0)
    miss = (pl.col("tip") - pl.col("margin")).abs()
    scores.append(
        tips.select(
            tipster=pl.lit(tipster),
            games=pl.len(),
            tips_right=right.sum(),
            average_miss=miss.mean().round(2),
            miss_on_shared_grounds=miss.filter(pl.col("kind") == KINDS[0]).mean().round(2),
        )
    )
pl.concat(scores)
```

<div class="sdv-output">

| tipster                         | games | tips_right | average_miss | miss_on_shared_grounds |
|---------------------------------|-------|------------|--------------|------------------------|
| ignores home ground             | 372   | 234        | 28.25        | 24.49                  |
| same points every game          | 372   | 249        | 27.58        | 24.18                  |
| only if the ground isn't shared | 372   | 251        | 27.57        | 24.37                  |

</div>

### 6. Who really plays at home?

Every AFL club was the home side 11 or 12 times in 2026. The bars count the games on its own ground: in color against a
club that doesn't also call it home, in grey against one that does. Games moved elsewhere aren't drawn.

```python
crowd = (
    afl.filter(pl.col("season") == SEASON)
    .group_by(club="home")
    .agg(real=(pl.col("kind") != KINDS[0]).sum(), shared=(pl.col("kind") == KINDS[0]).sum())
    .sort("real", "club", descending=[True, False])
)
x = list(range(crowd.height))
fig, ax = plt.subplots(figsize=(11, 4.6))
ax.bar(x, crowd["real"], color=sdvplot.team_colors("afl", crowd["club"].to_list()), width=0.75)
ax.bar(x, crowd["shared"], bottom=crowd["real"], color="#e3e3e3", width=0.75, label="shared with the visitors")
sdvplot.add_logos(
    ax, x, (crowd["real"] + crowd["shared"] + 1).to_list(), crowd["club"].to_list(), league="afl", height=0.1
)
ax.set_xticks([])
ax.set_ylim(0, 14)
ax.set_ylabel("Games on the club's own ground")
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.02))
ax.spines[["top", "right", "bottom"]].set_visible(False)
ax.set_title(f"Not every home game is one: AFL, {SEASON}", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ESPN", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](new-team-sports_files/new-team-sports_25_0.png)

</div>

**The answer:** in the AFL, home ground is worth about 8 points, and about nothing when the visitors share the ground.
How far the visitors came makes no difference you can see: a trip within the state cost them about 7 points and one
from another state about 8. So give the home side its points in 2026's Fremantle and Brisbane games, and hold them back
when Carlton hosts Collingwood at the MCG. In the NRL a home game is worth 2 to 4 points
when the visitors don't share the ground, and distance doesn't add to it there either.

Don't expect it to win the competition. Counting home ground at all was worth 15 more correct tips out of 372 in
2025 and 2026. Knowing which grounds are shared added two more, which is luck-sized, and it didn't make the forecasts of
the shared-ground games any closer.

**Before you rely on it:**

- The ranges are wide. In the AFL the gap between shared grounds and the rest is clear of chance; the gap between local
  and traveling visitors isn't, so the honest reading is "no sign of a travel effect", not "travel costs nothing".
- The NRL has only 70 shared-ground games in ten seasons, too few to say whether its shared grounds work the same way.
- A shared ground also means a split crowd. These numbers can't tell knowing the ground from having the fans.
- Nearly nine in ten of the AFL's shared-ground games were at the MCG or Marvel Stadium, so this is mostly a finding about
  Melbourne.
- "Own ground" is a rule of thumb, three or more home games there in a season. The games it drops, one in ten, were at
  grounds the home club rarely uses.

## Run it yourself

<a href="pathname:///notebooks/leagues/new-team-sports.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/new-team-sports.ipynb).
