---
title: Figure records
sidebar_label: Figure records
description: "Save a chart with a record of what it plots: the source, the row count, a fingerprint of the rows, and a check that they still match."
---

# Figure records

A chart that leaves your notebook loses the code behind it. A figure record keeps the facts beside the image: the
source, what was kept, how many rows are plotted, whether any uncertainty is shown, and a fingerprint of the rows.

```python
import matplotlib.pyplot as plt
import polars as pl
import sdvplot

# the four best offenses of 2024, from nflverse play-by-play
plotted = pl.DataFrame({"team": ["BAL", "BUF", "DET", "WAS"], "epa": [0.218, 0.1885, 0.1698, 0.1393]})
record = sdvplot.figure_record(
    plotted,
    source="load_nfl_pbp(seasons=[2024])",
    scope="NFL 2024 regular season, pass and run plays, top four offenses",
    metric="EPA per play",
)

fig, ax = plt.subplots()
ax.bar(plotted["team"], plotted["epa"])
fig.text(0.01, 0.01, record.caption, size=7)
sdvplot.save_figure(fig, "figures/epa.png", record, dpi=200)
```

Pass the rows as plotted, after every filter and aggregation, and sort them: the fingerprint follows the row order, and
a polars `group_by` does not promise one.

## What is saved

| File | Holds |
| --- | --- |
| `epa.png` | The image, and one more for each of `formats=["pdf"]` |
| `epa.fig.json` | The record |
| `epa.rows.csv` | The rows plotted |

The record's fields:

| Field | Meaning |
| --- | --- |
| `format` | `sdvplot-figure/1` |
| `created` | The date it was saved, kept when a rebuild gives the same image and rows |
| `caption` | The caption, written from the fields below |
| `source`, `scope`, `metric` | What you passed; `source` is a list |
| `uncertainty` | What the figure shows, or `null`; the caption then says "none shown" |
| `n`, `columns` | The number of rows plotted, and their columns |
| `rows_sha256` | The SHA-256 of the rows as CSV, the same from pandas and polars when the column types agree (pandas turns whole numbers with gaps into decimals) |
| `rows_file` | The rows file, or `null` |
| `images` | Each image's file name and SHA-256 |
| `versions` | The installed sdvplot, and sportsdataverse where it is installed |

Data you may not share: `save_figure(..., rows=False)` writes no rows file, and the record keeps the fingerprint alone.

## The caption in other libraries

`record.caption` is plain text, so it goes wherever the library takes a note: `labs(caption=record.caption)` in
plotnine, `tab_source_note(record.caption)` in great_tables. `save_figure` saves matplotlib, seaborn, plotnine, Plotly,
Altair and great_tables objects, and takes a function that writes the file for anything else.

## Checking a figure

`check_figure` returns one line per problem, and an empty list when there is none:

```python
sdvplot.check_figure("figures/epa.png")  # []
sdvplot.check_figure("figures/epa.png", plotted.head(2))
# ['data is not the rows the figure plots (4 rows recorded, 2 now)']
```

The first call says that the files are the ones that were saved together; the second compares them with the rows a
rebuild gives. Neither says that the numbers are right, or that
the source is the one named: those are your words.
