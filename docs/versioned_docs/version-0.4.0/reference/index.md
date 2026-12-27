---
title: API reference
sidebar_label: Overview
sidebar_position: 0
---

# API reference

Every public function, grouped by what it works with. Each top-level function has a page, and each public submodule (the library adapters, the table helpers, `sdvplot.testing` and `sdvplot.typing`) has one page with a section per name. Each gives the signature, the arguments and what the function returns and raises.

## Teams

| Function | What it does |
|---|---|
| [resolve](resolve.md) | Canonical team_id(s) for team values in one league. |
| [suggest](suggest.md) | Up to n (team_id, name) candidates for a value that did not resolve, best first. |
| [teams](teams.md) | The bundled team index: one row per (league, team_id), with names, abbreviation, conference and colors. |
| [aliases](aliases.md) | Every team name, abbreviation and provider id the bundled index resolves, one row per alias. |
| [clean_names](clean_names.md) | One display name per team value, for joins and labels (cfbplotR's ``clean_school_names()``). |
| [team_factor](team_factor.md) | The team values as an ordered categorical, its categories ordered by each team's abbreviation. |

## Colors

| Function | What it does |
|---|---|
| [palette](palette.md) | A ``{team: "#hex"}`` dict for a league, ready for seaborn, Plotly, Altair, Bokeh or PyPalettes. |
| [team_colors](team_colors.md) | One "#hex" (or None) per team value, in the same container the values came in. |

## Logos and headshots

| Function | What it does |
|---|---|
| [logo_url](logo_url.md) | The CDN URL of a team's logo or wordmark, chosen for the season. |
| [logo_image](logo_image.md) | The team's mark as a PIL image (downloaded once, then cached). |
| [marks](marks.md) | Every archived mark for one team, best first. |
| [headshot_url](headshot_url.md) | A headshot URL for one player. |
| [add_athlete_id](add_athlete_id.md) | Add each player's ESPN athlete id to a data frame of player names, matched to published rosters. |

## Plots and tables

| Function | What it does |
|---|---|
| [add_logos](add_logos.md) | Add team logos to a plot or table of any supported library. |
| [add_wordmarks](add_wordmarks.md) | Add team wordmarks to a plot or table of any supported library. |
| [add_headshots](add_headshots.md) | Add player headshots to a plot or table of any supported library. |
| [axis_logos](axis_logos.md) | Replace an axis' team labels with team logos (or a player axis' with headshots) on any supported library. |
| [surface](surface.md) | Draw the league's playing surface with sportypy, in a team's colors. |
| [court_coords](court_coords.md) | Convert stats.nba.com / stats.wnba.com (or Euroleague) shot locations to the court frame sportypy draws. |
| [pitch_coords](pitch_coords.md) | Convert soccer event coordinates from any provider's frame to the pitch ``surface("soccer")`` draws. |

| Submodule | What it holds |
|---|---|
| [sdvplot.matplotlib](matplotlib.md) | The matplotlib adapter: logos, wordmarks and headshots on Axes, single-Axes Figures and seaborn grids. |
| [sdvplot.plotnine](plotnine.md) | The plotnine adapter: logo, wordmark, headshot and image geoms, axis logos, team color scales and reference lines. |
| [sdvplot.plotly](plotly.md) | The Plotly adapter: logos, wordmarks, headshots and axis logos as layout images on a Plotly Figure. |
| [sdvplot.altair](altair.md) | The Altair adapter: logos, wordmarks and headshots as a native Vega-Lite image layer. |
| [sdvplot.bokeh](bokeh.md) | The Bokeh adapter: logos, wordmarks and headshots as one ``image_url`` glyph per call on a Bokeh figure. |
| [sdvplot.holoviews](holoviews.md) | The HoloViews adapter: a Bokeh plot hook that draws the marks through the Bokeh adapter when the element renders. |
| [sdvplot.folium](folium.md) | The Folium adapter: logos, wordmarks and headshots as map markers with image icons. |
| [sdvplot.pygal](pygal.md) | The pygal adapter: logos, wordmarks and headshots on pygal XY charts, plus team colors as a pygal Style. |
| [sdvplot.pydeck](pydeck.md) | The pydeck adapter: team logos, team-colored arcs and sportypy playing surfaces as pydeck layer props. |
| [sdvplot.great_tables](great_tables.md) | great_tables helpers (``pip install sdvplot[tables]``), ported from sdvplotR's ``gt_*`` functions. |
| [sdvplot.reactable](reactable.md) | reactable-py columns (``pip install sdvplot[reactable]``), ported from sdvplotR's ``reactable_sdv_*`` functions, plus reactablefmtr's cell formatters (data bars, color tiles and scales, pills, icons, merged columns, highlights, bubbles). |
| [sdvplot.plottable](plottable.md) | plottable columns of team logos, wordmarks and player headshots. |
| [sdvplot.itables](itables.md) | itables styling (``pip install sdvplot[itables]``): a surveyed table theme as DataTables CSS and ``show`` options. |
| [sdvplot.perspective](perspective.md) | Perspective (``pip install sdvplot[perspective]``, Python 3.11+): team colors, registry fonts and a logo column for a Perspective viewer. |

## Bins

| Function | What it does |
|---|---|
| [add_bins](add_bins.md) | Draw square or hexagonal bins, colored by count or weight, on a plot of any library that has a binned form. |
| [binner](binner.md) | One binning API for both lattices, the port of sdvplot-js ``binner``. |
| [hexbin](hexbin.md) | Bin points into pointy-top hexagons of circumradius ``radius``, in the points' own units. |
| [squarebin](squarebin.md) | Bin points into axis-aligned squares of side ``side``, in the points' own units. |
| [cell_points](cell_points.md) | A cell's vertices around (0, 0), in the points' units, to outline a bin as a polygon. |
| [bin_ids](bin_ids.md) | Each point's bin id: the column that links a point layer or a table row to the cell it is drawn in. |

## Table themes

| Function | What it does |
|---|---|
| [table_theme_spec](table_theme_spec.md) | Resolve a surveyed table theme (e.g. ``datagolf``, ``wikipedia``, ``nejm``) by its source name. |
| [sdv_table_themes](sdv_table_themes.md) | List the surveyed table themes, optionally only those usable in a mode or in one category. |

## Scorecards

| Function | What it does |
|---|---|
| [scorecard](scorecard.md) | A traditional baseball scorecard of one MLB game, drawn from its play-by-play as a single SVG page. |

## Figure records

| Function | What it does |
|---|---|
| [figure_record](figure_record.md) | Describe the rows a figure plots, and write its caption from the same facts. |
| [save_figure](save_figure.md) | Save a figure with its record beside it, so anyone can see later what it plots. |
| [check_figure](check_figure.md) | Check a saved figure against its record, and against the rows a rebuild gives. |

## Housekeeping

| Function | What it does |
|---|---|
| [versions](versions.md) | What a bug report needs: the package version, the bundled-index version, and the cached manifest's date. |
| [clear_cache](clear_cache.md) | Delete everything sdvplot has cached (manifest, images, rasters, nflverse, URL images such as headshots). |

| Submodule | What it holds |
|---|---|
| [sdvplot.testing](testing.md) | Shared behaviour every adapter must have. Adapter test suites call check_adapter_contract(). |
| [sdvplot.typing](typing.md) | Types for annotating code that calls sdvplot: the ``Literal`` aliases of its closed argument vocabularies. |

## Errors and warnings

[Errors and warnings](errors.md): the warning sdvplot emits and the errors it raises, with what each means.
