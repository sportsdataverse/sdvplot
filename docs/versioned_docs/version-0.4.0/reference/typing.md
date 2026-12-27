---
title: sdvplot.typing
sidebar_label: sdvplot.typing
sidebar_position: 50
---

# sdvplot.typing

Types for annotating code that calls sdvplot: the ``Literal`` aliases of its closed argument vocabularies.

| Name | What it is |
|---|---|
| [AxisMarkType](#axismarktype) | The values it accepts (a `Literal` alias). |
| [BinShape](#binshape) | The values it accepts (a `Literal` alias). |
| [BinValue](#binvalue) | The values it accepts (a `Literal` alias). |
| [Clip](#clip) | The values it accepts (a `Literal` alias). |
| [HeadshotIdSystem](#headshotidsystem) | The values it accepts (a `Literal` alias). |
| [IdSystem](#idsystem) | The values it accepts (a `Literal` alias). |
| [MarkType](#marktype) | The values it accepts (a `Literal` alias). |
| [Which](#which) | The values it accepts (a `Literal` alias). |

## AxisMarkType

<div class="sdv-signature">

```python
AxisMarkType = Literal['logo', 'wordmark', 'headshot']
```

</div>

## BinShape

<div class="sdv-signature">

```python
BinShape = Literal['hex', 'square']
```

</div>

## BinValue

<div class="sdv-signature">

```python
BinValue = Literal['count', 'weight']
```

</div>

## Clip

<div class="sdv-signature">

```python
Clip = Literal['none', 'circle']
```

</div>

## HeadshotIdSystem

<div class="sdv-signature">

```python
HeadshotIdSystem = Literal['espn', 'gsis', 'league', 'fox', 'yahoo', 'cbs', 'kenpom', 'ncaa', 'nba_stats', 'wnba_stats']
```

</div>

## IdSystem

<div class="sdv-signature">

```python
IdSystem = Literal['auto', 'team_id', 'espn', 'espn_abbr', 'nhl', 'nflverse', 'mlbstats', 'nba_api', 'hockeytech', 'pff', 'cricinfo', 'cfbd', 'bref', 'sportsipy', 'fangraphs', 'yahoo', 'kenpom', 'torvik', 'sdvplotr', 'name', 'nhl_id', 'ncaa', 'fox', 'cbs', 'sports247', 'on3']
```

</div>

## MarkType

<div class="sdv-signature">

```python
MarkType = Literal['logo', 'wordmark']
```

</div>

## Which

<div class="sdv-signature">

```python
Which = Literal['primary', 'secondary']
```

</div>
