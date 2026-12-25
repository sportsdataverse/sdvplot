---
title: save_figure
sidebar_label: save_figure
sidebar_position: 44
---

# save_figure

<div class="sdv-signature">

```python
save_figure(
    fig: Any,
    path: str | pathlib.Path,
    record: sdvplot._figures.FigureRecord,
    *,
    formats: str | collections.abc.Sequence[str] = (),
    rows: bool = True,
    **kwargs: Any,
) -> pathlib.Path
```

</div>

Save a figure with its record beside it, so anyone can see later what it plots.

``chart.png`` gets ``chart.fig.json`` (the record) and ``chart.rows.csv`` (the rows plotted). When a rebuild
gives the same image and rows, the record keeps its date and git sees no change. A matplotlib PDF or SVG differs at
every save unless you fix its date (and an SVG's ``svg.hashsalt``), so its record does too.

## Arguments

| Name | Type | Description |
|---|---|---|
| `fig` | `Any` | A matplotlib Figure or Axes, seaborn grid, plotnine, Plotly, Altair or great_tables object, or a function that takes a path and writes the file. |
| `path` | `str \| pathlib.Path` | Where to save the image; its suffix is the format. The folder is made when it is missing. |
| `record` | `sdvplot._figures.FigureRecord` | What ``figure_record`` returned for the rows plotted. |
| `formats` | `str \| collections.abc.Sequence[str]` | More formats to save beside ``path``, such as ``["pdf"]``. |
| `rows` | `bool` | Also write the rows. Pass False for data you may not share: the record then keeps their fingerprint only, and a ``.rows.csv`` beside the image is removed. |
| `**kwargs` | `Any` | Passed to the library's own save function (``dpi=300``). |

## Returns

`Path` — The record's path.

## Raises

- `TypeError`: If ``record`` is not what ``figure_record`` returns.
- `ValueError`: If ``path`` has no suffix, or an image would take the name of the record or the rows file.
- `UnsupportedTargetError`: (a TypeError) If ``fig`` is an object sdvplot does not know how to save.

## Example

```python
import matplotlib.pyplot as plt
import polars as pl
import sdvplot

plotted = pl.DataFrame({"team": ["KC", "BUF"], "epa": [0.11, 0.17]})
record = sdvplot.figure_record(
    plotted, source="load_nfl_pbp(seasons=[2025])", scope="NFL 2025", metric="EPA per play"
)
fig, ax = plt.subplots()
ax.bar(plotted["team"], plotted["epa"])
fig.text(0.01, 0.01, record.caption, size=7)
sdvplot.save_figure(fig, "figures/epa.png", record, formats=["pdf"], dpi=200)
```

## See also

- sdvplot.figure_record: describe the rows a figure plots
- sdvplot.check_figure: check a saved figure against its record
