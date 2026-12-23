---
title: "Golf, tennis, UFC & NASCAR tutorial"
sidebar_label: "Golf, tennis, UFC & NASCAR"
sidebar_position: 61
description: "Player photos for golf, tennis, MMA and racing: the PGA Tour's repeat winners, the ATP top ten, a UFC card and the NASCAR top ten, plus a recipe for how safe a 54-hole golf lead is."
---

# Golf, tennis, UFC and NASCAR

These sports have players instead of teams, so there are no logos or team colors to draw. What sdvplot has is the
players' photos: pass an ESPN athlete id and `league="golf"`, `"tennis"`, `"mma"` or `"racing"` to any headshot
function.
Formula 1 has teams as well as photos, so it has [its own page](formula-1.md).

It ends with a [recipe](#recipe-how-safe-is-a-54-hole-lead) that asks how often the golfer leading on Saturday night
wins on Sunday. The R version of the charts is sdvplotR's
[Golf, Tennis, UFC and NASCAR Visualizations](https://sdvplotR.sportsdataverse.org/articles/individual-sports-viz.html).

```python
import matplotlib.pyplot as plt
import polars as pl
import requests
from sportsdataverse.golf import espn_golf_scoreboard

import sdvplot

SEASON = 2026


def espn(path, **params):
    """One of ESPN's public JSON pages, as a dict."""
    reply = requests.get(f"https://site.api.espn.com/apis/{path}", params=params, timeout=60)
    reply.raise_for_status()
    return reply.json()
```

## 1. From an id to a photo

`headshot_url` turns an id into an image address. The same number can be a different person in another sport, so the
league matters:

```python
[
    sdvplot.headshot_url("9478", "golf"),  # Scottie Scheffler
    sdvplot.headshot_url("3782", "tennis"),  # Carlos Alcaraz
    sdvplot.headshot_url("4705658", "mma"),  # Alex Pereira
    sdvplot.headshot_url("4539", "racing"),  # Kyle Larson
]
```

<div class="sdv-output">

```text
['https://a.espncdn.com/combiner/i?img=/i/headshots/golf/players/full/9478.png',
 'https://a.espncdn.com/combiner/i?img=/i/headshots/tennis/players/full/3782.png',
 'https://a.espncdn.com/combiner/i?img=/i/headshots/mma/players/full/4705658.png',
 'https://a.espncdn.com/combiner/i?img=/i/headshots/rpm/players/full/4539.png']
```

</div>

An address is not a promise that ESPN has the photo. Drawing one that isn't there stops with a `DownloadError`, so check
first when a player might be missing:

```python
def has_photo(player_id, league):
    return requests.head(sdvplot.headshot_url(player_id, league), timeout=30).ok


{"Carlos Alcaraz": has_photo("3782", "tennis"), "Ben Shelton": has_photo("9250", "tennis")}
```

<div class="sdv-output">

```text
{'Carlos Alcaraz': True, 'Ben Shelton': False}
```

</div>

## 2. Golf: who won more than once

`espn_golf_scoreboard` returns every player at every PGA Tour event of a year in one call. `sort_order` is the finishing
order, with playoffs settled, so the winner is the player at 1. Leave out the team events, the qualifying school and the
unofficial Hero World Challenge:

```python
golf = espn_golf_scoreboard(league="pga", dates=SEASON)
wins = (
    golf.filter(
        (pl.col("sort_order") == 1)
        & ~pl.col("event_name").str.contains("Presidents Cup|Zurich|Q-School|Hero World Challenge")
    )
    .group_by("player_id", "player_name")
    .agg(wins=pl.len())
    .filter(pl.col("wins") >= 2)
    .sort("wins", "player_name", descending=[False, True])
)

fig, ax = plt.subplots(figsize=(8, 5.5))
rows = list(range(wins.height))
ax.barh(rows, wins["wins"], color="#2a6f4e", height=0.6)
sdvplot.add_headshots(ax, wins["wins"] + 0.2, rows, wins["player_id"], league="golf", height=0.12)
ax.set_yticks(rows, wins["player_name"])
ax.tick_params(axis="y", length=0)
ax.set_xticks(range(wins["wins"].max() + 1))
ax.set_xlim(0, wins["wins"].max() + 0.5)
ax.set_xlabel("Wins")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title(f"More than one PGA Tour win in {SEASON}", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ESPN via sportsdataverse-py", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](individual-sports_files/individual-sports_7_0.png)

</div>

## 3. Tennis: the ATP top ten, and players with no photo

ESPN has no photo for several of today's best players. A flag can stand in: the rankings carry one for every player, and
`add_images` draws any image from its address.

```python
from sdvplot.matplotlib import add_images

ranking = espn("site/v2/sports/tennis/atp/rankings")["rankings"][0]
atp = pl.DataFrame(
    {
        "player_id": r["athlete"]["id"],
        "player": r["athlete"]["displayName"],
        "points": r["points"],
        "flag": r["athlete"]["flag"],
    }
    for r in ranking["ranks"][:10]
).reverse()


atp = atp.with_columns(photo=pl.Series([has_photo(i, "tennis") for i in atp["player_id"]])).with_row_index("row")
photo, no_photo = atp.filter("photo"), atp.filter(~pl.col("photo"))

fig, ax = plt.subplots(figsize=(8, 6.5))
ax.barh(atp["row"], atp["points"], color="#3b6ea8", height=0.6)
gap = atp["points"].max() * 0.06
sdvplot.add_headshots(ax, photo["points"] + gap, photo["row"], photo["player_id"], league="tennis", height=0.09)
add_images(ax, no_photo["points"] + gap, no_photo["row"], no_photo["flag"], height=0.075)
ax.set_yticks(atp["row"], atp["player"])
ax.tick_params(axis="y", length=0)
ax.set_xlim(0, atp["points"].max() * 1.13)
ax.xaxis.set_major_formatter("{x:,.0f}")
ax.set_xlabel("Ranking points")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.set_title(f"ATP top ten, {ranking['update'][:10]}", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ESPN", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](individual-sports_files/individual-sports_9_0.png)

</div>

## 4. UFC: a fight card as a table

The main card of UFC 335, the last numbered event of 2026. The ids go in their own columns, and `gt_sdv_headshots`
turns them into photos. ESPN's feed spells the result `Unofficial Winner Kotko`, so look up a readable one:

```python
from great_tables import GT

from sdvplot.great_tables import gt_sdv_headshots, gt_theme_athletic

RESULTS = {"Kotko": "KO/TKO", "Submission": "Submission", "Decision": "Decision"}

card = espn("site/v2/sports/mma/ufc/scoreboard", dates="20261212")["events"][0]
fights = []
for bout in card["competitions"][-5:][::-1]:  # the feed runs from the first fight of the night to the main event
    winner, loser = sorted(bout["competitors"], key=lambda c: not c["winner"])
    result = next(d["type"]["text"].split()[-1] for d in bout["details"] if "Unofficial Winner" in d["type"]["text"])
    fights.append(
        {
            "weight": bout["type"]["abbreviation"],
            "winner_photo": winner["id"],
            "winner": winner["athlete"]["displayName"],
            "loser_photo": loser["id"],
            "loser": loser["athlete"]["displayName"],
            "result": RESULTS[result],
            "round": bout["status"]["period"],
            "time": bout["status"]["displayClock"],
        }
    )

gt = (
    GT(pl.DataFrame(fights))
    .tab_header(card["name"], "Main card, December 12, 2026")
    .cols_label(
        weight="",
        winner_photo="",
        winner="Winner",
        loser_photo="",
        loser="Loser",
        result="Result",
        round="Round",
        time="Time",
    )
    .tab_source_note("Data: ESPN")
)
gt = gt_sdv_headshots(gt, ["winner_photo", "loser_photo"], league="mma", height=44)
gt_theme_athletic(gt).cols_align("left", ["weight", "winner", "loser", "result"])
```

<div class="sdv-output">

<iframe class="sdv-frame" src="/outputs/tutorials/leagues/individual-sports/11_0.html" title="HTML output" height="480" loading="lazy"></iframe>

</div>

## 5. NASCAR: how the top ten finished their races

Racing works the same way with `league="racing"`. ESPN has photos of the leading Cup Series drivers but of few in
IndyCar, so check with `has_photo` first there. Formula 1 drivers have their own key, `league="f1"`.

A win is also a top-five, and a top-five is also a top-ten, so subtract to stack them:

```python
standings = espn("v2/sports/racing/nascar-premier/standings", season=SEASON)["children"][0]["standings"]["entries"]
cup = (
    pl.DataFrame(
        {"driver_id": e["athlete"]["id"], "driver": e["athlete"]["displayName"]}
        | {s["name"]: s["value"] for s in e["stats"] if s.get("name") in ("rank", "wins", "top5", "top10")}
        for e in standings
    )
    .filter(pl.col("rank") <= 10)
    .sort("rank")
    .with_row_index("x")
    .with_columns(fives=pl.col("top5") - pl.col("wins"), tens=pl.col("top10") - pl.col("top5"))
)

fig, ax = plt.subplots(figsize=(11, 6))
bottom = pl.Series([0.0] * cup.height)
for column, label, color in [
    ("wins", "Wins", "#8a1c1c"),
    ("fives", "Other top-fives", "#d9705f"),
    ("tens", "Other top-tens", "#f0c9bf"),
]:
    ax.bar(cup["x"], cup[column], bottom=bottom, color=color, width=0.65, label=label)
    bottom = bottom + cup[column]
sdvplot.add_headshots(ax, cup["x"], cup["top10"] + 1.7, cup["driver_id"], league="racing", height=0.12)
ax.set_xticks(cup["x"], [name.split()[-1] for name in cup["driver"]])
ax.tick_params(axis="x", length=0)
ax.set_ylim(0, cup["top10"].max() + 4)
ax.set_ylabel("Races")
ax.legend(frameon=False, ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.07))
ax.spines[["top", "right"]].set_visible(False)
ax.set_title(f"The NASCAR Cup Series top ten, {SEASON}, in order of the final standings", loc="left", fontweight="bold")
fig.text(0.99, 0.01, "Data: ESPN", ha="right", fontsize=8, color="grey")
plt.show()
```

<div class="sdv-output">

![png](individual-sports_files/individual-sports_13_0.png)

</div>

## Recipe: How safe is a 54-hole lead?

**The brief:** it's Saturday night and your golfer leads by three with one round to play. Do you clear Sunday afternoon
for a win, or for a collapse? How big does the lead have to be?

### 1. Get the seasons before this one

Eleven years of PGA Tour events, 2015 to 2025, one call each. Keep 2026 out to check the answer on. Scores are read
against par, because some events send players to courses with different pars.

Some events have to go: pairs golf (Zurich), points instead of strokes (Barracuda), the TOUR Championship, where players
started with different scores for some years, the qualifying school and the unofficial Hero World Challenge. Asking for
25 players with four rounds drops team cups, exhibitions and events cut short.

```python
SKIP = r"(?i)zurich|barracuda|tour championship|hero world|q-school"


def to_par(n):
    return pl.col(f"round_{n}_to_par").replace("E", "0").str.strip_prefix("+").cast(pl.Int64, strict=False)


def four_rounds(year):
    return (
        espn_golf_scoreboard(league="pga", dates=year)
        .filter(~pl.col("event_name").str.contains(SKIP))
        .select(
            "event_id",
            "event_name",
            "player_id",
            "player_name",
            season=pl.lit(year),
            after3=to_par(1) + to_par(2) + to_par(3),
            sunday=to_par(4),
            won=pl.col("sort_order") == 1,
        )
        .drop_nulls(["after3", "sunday"])
        .filter(pl.len().over("event_id") >= 25)
    )


scores = pl.concat(four_rounds(year) for year in range(SEASON - 11, SEASON + 1))
total = pl.col("after3") + pl.col("sunday")
winners = scores.filter((total == total.min().over("event_id")) & pl.col("won"))
assert winners.height == scores["event_id"].n_unique()  # every winner also had the lowest total
scores.group_by("season").agg(events=pl.col("event_id").n_unique(), rounds=4 * pl.len()).sort("season")
```

<div class="sdv-output">

| season | events | rounds |
|--------|--------|--------|
| 2015   | 42     | 12128  |
| 2016   | 42     | 12084  |
| 2017   | 44     | 12708  |
| 2018   | 43     | 12580  |
| 2019   | 45     | 12896  |
| …      | …      | …      |
| 2022   | 43     | 12240  |
| 2023   | 41     | 11632  |
| 2024   | 43     | 11964  |
| 2025   | 43     | 11984  |
| 2026   | 42     | 11852  |

</div>

### 2. Find the leader after three rounds

Sort each event by the score after 54 holes. The lead is the gap to the next player. A shared lead is nobody's lead, so
set those events aside and count them:

```python
saturday = (
    scores.sort("event_id", "after3")
    .group_by("season", "event_id", "event_name", maintain_order=True)
    .agg(
        player_id=pl.col("player_id").first(),
        leader=pl.col("player_name").first(),
        lead=pl.col("after3").get(1) - pl.col("after3").get(0),
        won=pl.col("won").first(),
    )
)
alone = saturday.filter(pl.col("lead") > 0).with_columns(shots=pl.col("lead").clip(1, 5))
past = alone.filter(pl.col("season") < SEASON)
now = alone.filter(pl.col("season") == SEASON)
{"events": saturday.height, "shared leads": saturday.height - alone.height, "past": past.height, "2026": now.height}
```

<div class="sdv-output">

```text
{'events': 503, 'shared leads': 117, 'past': 351, '2026': 35}
```

</div>

### 3. Count how often the lead held

The last row is five shots or more:

```python
held = past.group_by("shots").agg(leaders=pl.len(), won=pl.col("won").sum(), rate=pl.col("won").mean()).sort("shots")
held.with_columns(pl.col("rate").round(2))
```

<div class="sdv-output">

| shots | leaders | won | rate |
|-------|---------|-----|------|
| 1     | 161     | 49  | 0.3  |
| 2     | 76      | 34  | 0.45 |
| 3     | 50      | 25  | 0.5  |
| 4     | 37      | 30  | 0.81 |
| 5     | 27      | 23  | 0.85 |

</div>

The big step is between three shots and four. Does knowing the lead help in a season these numbers haven't seen? Hold out
one season at a time, 2026 last. Give each of its leaders the rate the other seasons had for that lead, and compare with
a plain guess that gives every leader the same chance. The numbers are the average squared miss (the Brier score), so
lower is better:

```python
def test(season):
    """Average miss for one season, by lead size and by plain guess, learned from every other season."""
    seen, unseen = alone.filter(pl.col("season") != season), alone.filter(pl.col("season") == season)
    rates = seen.group_by("shots").agg(rate=pl.col("won").mean())
    scored = unseen.join(rates, on="shots").with_columns(outcome=pl.col("won").cast(pl.Float64))
    return {
        "season": season,
        "leaders": scored.height,
        "by lead size": ((scored["rate"] - scored["outcome"]) ** 2).mean(),
        "plain guess": ((seen["won"].mean() - scored["outcome"]) ** 2).mean(),
    }


tests = pl.DataFrame([test(season) for season in range(2015, SEASON + 1)])
with pl.Config(tbl_rows=12):
    display(tests.with_columns(pl.col("by lead size", "plain guess").round(3)))
```

<div class="sdv-output">

| season | leaders | by lead size | plain guess |
|--------|---------|--------------|-------------|
| 2015   | 28      | 0.194        | 0.238       |
| 2016   | 35      | 0.253        | 0.246       |
| 2017   | 35      | 0.18         | 0.246       |
| 2018   | 30      | 0.199        | 0.256       |
| 2019   | 40      | 0.248        | 0.267       |
| 2020   | 26      | 0.168        | 0.236       |
| 2021   | 28      | 0.2          | 0.237       |
| 2022   | 30      | 0.23         | 0.243       |
| 2023   | 31      | 0.316        | 0.267       |
| 2024   | 33      | 0.208        | 0.267       |
| 2025   | 35      | 0.194        | 0.248       |
| 2026   | 35      | 0.181        | 0.243       |

</div>

### 4. The chart

Bars for the eleven past seasons. The photos are the 2026 leaders by two or more, faded if they lost. There were too many
one-shot leaders to draw, so that row is a count:

```python
faces = now.filter(pl.col("shots") >= 2).sort("shots", "won", "leader", descending=[False, True, False])
faces = faces.with_columns(
    seat=pl.int_range(pl.len()).over("shots"),
    photo=pl.Series([has_photo(i, "golf") for i in faces["player_id"]]),
)

fig, (bars, seats) = plt.subplots(1, 2, figsize=(12, 6), width_ratios=[1, 1.9], sharey=True)
bars.barh(held["shots"], 100 * held["rate"], color=["#b9c9bf"] * 3 + ["#2a6f4e"] * 2, height=0.6)
for shots, leaders, rate in held.select("shots", "leaders", "rate").iter_rows():
    bars.text(100 * rate + 2, shots, f"{100 * rate:.0f}% of {leaders}", va="center", fontsize=10)
bars.set_yticks(range(1, 6), ["1 shot", "2 shots", "3 shots", "4 shots", "5 or more"])
bars.set_xlim(0, 118)
bars.set_xticks([0, 50, 100], ["0%", "50%", "100%"])
bars.invert_yaxis()
bars.set_title("Leaders who won, 2015 to 2025", loc="left", fontsize=11)

for won, alpha in [(True, 1.0), (False, 0.3)]:
    group = faces.filter((pl.col("won") == won) & pl.col("photo"))
    sdvplot.add_headshots(
        seats, group["seat"], group["shots"], group["player_id"], league="golf", height=0.12, alpha=alpha
    )
for seat, shots, name in faces.filter(~pl.col("photo")).select("seat", "shots", "leader").iter_rows():
    seats.text(seat, shots, name.replace(" ", "\n"), ha="center", va="center", fontsize=8, color="#999999")
one = now.filter(pl.col("shots") == 1)
seats.text(-0.45, 1, f"{one['won'].sum()} of {one.height} one-shot leaders won", va="center", fontsize=10)
seats.set_xlim(-0.6, faces["seat"].max() + 0.6)
seats.set_xticks([])
seats.set_title(f"The {SEASON} leaders (faded: lost)", loc="left", fontsize=11)
for ax in (bars, seats):
    ax.tick_params(axis="y", length=0)
    ax.spines[["top", "right", "left"]].set_visible(False)
seats.spines["bottom"].set_visible(False)
fig.suptitle("How safe is a 54-hole lead?", x=0.01, ha="left", fontweight="bold", fontsize=14)
fig.text(0.99, 0.01, "PGA Tour stroke play. Data: ESPN via sportsdataverse-py", ha="right", fontsize=8, color="grey")
fig.tight_layout()
plt.show()
```

<div class="sdv-output">

![png](individual-sports_files/individual-sports_23_0.png)

</div>

**The answer:** three shots has been a coin flip. At four the odds turn clearly your way. From 2015 to 2025 a leader by three won 25
times in 50. A leader by four won 30 times in 37, and by five or more 23 in 27. One shot is worse than it feels: 49 wins
in 161, so the field beats the leader about seven times in ten.

2026 went the same way. All six leaders by five or more won, and only five of the 24 who led by one or two did.

**Before you rely on it:** four shots or more came up 64 times in eleven years, so "about four in five" could easily be
seven in ten or nine in ten, and the true step from three shots to four is probably gentler than these bars. Lead size
beat the plain guess in ten of the twelve seasons, not in 2016 or 2023. It is all this looks at: it doesn't know how
good the leader is, who is chasing, or how many are close. Shared leads (110 of 461 past events) are left out. One of
them wasn't shared: Jon Rahm led the 2021 Memorial by six but withdrew before the last round, and only players with four
rounds count here. And big leads do go: Dustin Johnson led by six in Shanghai in 2017 and lost.

These counts are from December 23, 2026. ESPN's old scoreboards sometimes come back a few events short, so your own run
can differ by two or three leaders.

## Run it yourself

<a href="pathname:///notebooks/leagues/individual-sports.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/leagues/individual-sports.ipynb).
