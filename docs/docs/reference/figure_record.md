---
title: figure_record
sidebar_label: figure_record
sidebar_position: 43
---

# figure_record

<div class="sdv-signature">

```python
figure_record(
    data: Any,
    *,
    source: str | collections.abc.Sequence[str],
    scope: str,
    metric: str,
    uncertainty: str | None = None,
) -> sdvplot._figures.FigureRecord
```

</div>

Describe the rows a figure plots, and write its caption from the same facts.

Pass the frame you hand to the plotting library, after every filter and aggregation, so the row count and the
fingerprint are those of the figure itself. Put ``.caption`` on the chart, then save both with ``save_figure``. A
figure with no uncertainty says so in its caption.

## Arguments

| Name | Type | Description |
|---|---|---|
| `data` | `Any` | The rows plotted: a pandas or polars DataFrame of plain values (numbers, text, dates, booleans). |
| `source` | `str \| collections.abc.Sequence[str]` | Where the rows come from, best as the loader call that got them (``"load_nfl_pbp(seasons=[2025])"``); several as a list. |
| `scope` | `str` | What was kept, in words: league, seasons and filters (``"NFL 2025, at least 200 dropbacks"``). |
| `metric` | `str` | What the figure shows (``"EPA per dropback"``). |
| `uncertainty` | `str \| None` | The uncertainty drawn (``"95% bootstrap interval"``), or None when the figure shows none. |

## Returns

`FigureRecord` — ``caption`` (str), ``fields`` (what the JSON record holds) and ``rows_csv`` (the rows as CSV bytes, whose SHA-256 is ``fields["rows_sha256"]``).

## Raises

- `TypeError`: If ``data`` is not a data frame, or a column holds lists, structs or other nested values.
- `ValueError`: If ``data`` has no rows, or ``source``, ``scope``, ``metric`` or ``uncertainty`` is blank.

## Example

```python
import polars as pl
import sdvplot

plotted = pl.DataFrame({"team": ["KC", "BUF"], "epa": [0.11, 0.17]})
record = sdvplot.figure_record(
    plotted, source="load_nfl_pbp(seasons=[2025])", scope="NFL 2025", metric="EPA per play"
)
record.caption
# 'EPA per play. NFL 2025. n = 2. Uncertainty: none shown. Source: load_nfl_pbp(seasons=[2025])'
```

## See also

- sdvplot.save_figure: save the chart with its record
- sdvplot.check_figure: check a saved chart against its record
