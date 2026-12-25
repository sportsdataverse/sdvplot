---
title: check_figure
sidebar_label: check_figure
sidebar_position: 45
---

# check_figure

<div class="sdv-signature">

```python
check_figure(
    path: str | pathlib.Path,
    data: Any = None,
) -> list[str]
```

</div>

Check a saved figure against its record, and against the rows a rebuild gives.

## Arguments

| Name | Type | Description |
|---|---|---|
| `path` | `str \| pathlib.Path` | The image, or its ``.fig.json`` record. |
| `data` | `Any` | The rows as they come out today, to see whether the figure is out of date; None checks the files only. Row order and column order count. |

## Returns

`list[str]` — One line per problem: a missing record, image or rows file, an image or rows file that is not the one recorded, or ``data`` that differs from the rows plotted. Empty when all is well.

## Raises

- `TypeError`: If ``data`` is not a data frame, or a column holds nested values.
- `ValueError`: If ``data`` has no rows.

## Example

```python
import sdvplot

sdvplot.check_figure("figures/epa.png")   # [] when the files match, else ['epa.fig.json is missing ...']
```

## See also

- sdvplot.figure_record: describe the rows a figure plots
- sdvplot.save_figure: save the chart with its record
