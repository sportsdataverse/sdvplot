---
title: "Headshots tutorial"
sidebar_label: "Headshots"
sidebar_position: 4
description: "Build player headshot urls from ESPN athlete ids and NFL gsis ids, show one in matplotlib, and draw round headshots in team colors."
---

# Headshots

`headshot_url` builds a player headshot url from an id. ESPN athlete ids work directly; other id systems are
translated through a table (for NFL, nflverse's gsis ids).

```python
import sdvplot
```

## Headshot urls

An ESPN athlete id works as is; an NFL gsis id goes through the nflverse player table.

```python
sdvplot.headshot_url(3139477, "nfl")
```

<div class="sdv-output">

```text
'https://a.espncdn.com/combiner/i?img=/i/headshots/nfl/players/full/3139477.png'
```

</div>

```python
sdvplot.headshot_url("00-0033873", "nfl", id_system="gsis")
```

<div class="sdv-output">

```text
'https://static.www.nfl.com/image/upload/t_headshot_desktop/f_auto/league/wdckwtob1lybvkmxnf7p.png'
```

</div>

## Show a headshot

The url is an ordinary image link. Here the gsis one is downloaded and shown.

```python
import io

import matplotlib.pyplot as plt
import requests
from PIL import Image

url = sdvplot.headshot_url("00-0033873", "nfl", id_system="gsis")
img = Image.open(io.BytesIO(requests.get(url, timeout=30).content))
plt.imshow(img)
plt.axis("off")
plt.show()
```

<div class="sdv-output">

![png](04_headshots_files/04_headshots_6_0.png)

</div>

## Other leagues

Other leagues use their ESPN athlete id the same way, for example a men's college basketball player:

```python
sdvplot.headshot_url(4433134, "mbb")
```

## Round headshots

`add_headshots()` puts photos on a chart. With `clip="circle"` each one is cut to a circle `height` tall, framed so the
head fills it. `ring` takes a color, or one per player, for a ring at the edge and a light tint behind the photo.

```python
players = ["3149391", "4433403", "4433730", "2998928"]  # A'ja Wilson, Caitlin Clark, Paige Bueckers, Breanna Stewart
teams = ["LV", "IND", "DAL", "NY"]

fig, ax = plt.subplots(figsize=(8, 2.4))
ax.set_xlim(0, 4)
ax.axis("off")
sdvplot.add_headshots(
    ax,
    [0.5, 1.5, 2.5, 3.5],
    [0.5] * 4,
    players,
    league="wnba",
    height=0.8,
    clip="circle",
    ring=sdvplot.team_colors("wnba", teams),
)
plt.show()
```

<div class="sdv-output">

![png](04_headshots_files/04_headshots_9_0.png)

</div>

It works the same on Plotly, Altair, Bokeh, HoloViews, folium, pygal and plotnine, where you can also map `fill` to
the team and add `scale_fill_sdv()`. The web charts embed the round picture, so the photo downloads when you make the
chart. In a table, `gt_sdv_headshots()` and `reactable_sdv_headshots()` take `clip="circle"` too.

## Run it yourself

<a href="pathname:///notebooks/04_headshots.ipynb" download>Download the notebook</a> (outputs cleared) or [open it on GitHub](https://github.com/sportsdataverse/sdvplot/blob/main/examples/notebooks/04_headshots.ipynb).
