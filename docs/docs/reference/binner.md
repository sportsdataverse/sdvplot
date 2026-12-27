---
title: binner
sidebar_label: binner
sidebar_position: 36
---

# binner

<div class="sdv-signature">

```python
binner(
    *,
    shape: Literal['hex', 'square'] | None = None,
    radius: float | None = None,
    side: float | None = None,
    equal_area: bool = False,
    origin: tuple[float, float] = (0.0, 0.0),
) -> sdvplot._bins.Binner
```

</div>

One binning API for both lattices, the port of sdvplot-js ``binner``.

``binner(side=15)`` is squares, ``binner(shape="hex", radius=15)`` d3-hexbin's lattice, and
``binner(shape="square", radius=15)`` squares of side ``15 * sqrt(3 * sqrt(3) / 2)`` (about 24.18), each the area
of a radius-15 hexagon, so a hex and a square chart of the same data compare cell for cell.

Up to sdvplot 0.3.0 the default was hexagons. ``radius`` without a ``shape`` now draws the equal-area squares, with
a warning that says so.

## Arguments

| Name | Type | Description |
|---|---|---|
| `shape` | `Literal['hex', 'square'] \| None` | ``"square"`` (the default) or ``"hex"``. |
| `radius` | `float \| None` | The hexagon's circumradius; for squares, in place of ``side``, the circumradius of the hexagon whose area each square has. |
| `side` | `float \| None` | The square's side. |
| `equal_area` | `bool` | Insists that squares are sized by ``radius``. Giving ``radius`` is enough, so it is rarely needed. |
| `origin` | `tuple[float, float]` | The point a cell centre falls on (default ``(0.0, 0.0)``): a hoop-centred lattice, origin = the basket's coordinates; as in ``hexbin``. |

## Returns

`Binner` — ``shape``, ``size`` (the circumradius, or the side), ``origin``, ``lattice`` (the resolved options: ``{"shape": "hex", "radius": r}`` or ``{"shape": "square", "side": s}``, plus ``"origin"`` when it is not (0, 0)), ``bins(x, y, *, ids=None, weights=None)`` (as ``hexbin`` / ``squarebin``) and ``cell_points(size=None)``.

## Raises

- `InputError`: If ``shape`` is not ``"hex"`` or ``"square"``, the size is missing or not a finite number > 0, ``origin`` is not two finite numbers, or the options do not name one lattice (a hexagon with ``side``, a square with both ``side`` and ``radius``, or ``equal_area=True`` with no ``radius``).

## Example

```python
import sdvplot

b = sdvplot.binner(shape="square", radius=10)
b.size   # 16.11854897735313: the side of a square with a radius-10 hexagon's area
[(c.id, c.count) for c in b.bins([0, -1, -44], [0, 7, 252])]
```

## See also

- [hexbin](https://sdvplot.sportsdataverse.org/docs/reference/hexbin)
- [squarebin](https://sdvplot.sportsdataverse.org/docs/reference/squarebin)
