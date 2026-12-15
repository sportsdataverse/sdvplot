import re
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

pytest.importorskip("great_tables")
import great_tables  # noqa: E402
from great_tables import GT  # noqa: E402

import sdvplot.great_tables as sgt  # noqa: E402
from sdvplot.great_tables import _gt_shortcuts, _layout, _marks, _themes  # noqa: E402
from tests.gt_html import normalize  # noqa: E402

ROWS = {"conf": ["AFC West", "AFC West", "NFC West"], "team": ["LV", "KC", "LAR"], "w": [8, 15, 10], "l": [9, 2, 7]}
# wave A's two themes are tested there; these are this module's
THEMES = sorted(
    n
    for n in sgt.__all__
    if n.startswith("gt_theme_")
    and n not in ("gt_theme_preview", "gt_theme_sdv", "gt_theme_sdv_team", "gt_theme_source")
    and n not in _gt_shortcuts.__all__  # the registry shortcuts are tested in test_gt_source_themes.py
)


def table(data=None, **gt_kwargs):
    """A table with every part a theme styles: heading, spanner, row groups, source note; id "tid"."""
    data = pl.DataFrame(ROWS) if data is None else data
    gt_kwargs = {"groupname_col": "conf", "id": "tid", **gt_kwargs}
    return GT(data, **gt_kwargs).tab_header("Title", "Sub").tab_source_note("Src").tab_spanner("Record", ["w", "l"])


def rule(html, selector):
    """The declarations great_tables wrote for ``#tid <selector>``."""
    html = normalize(html)
    m = re.search(rf"#tid {re.escape(selector)} \{{([^}}]*)\}}", html)
    assert m, f"no CSS rule for {selector}"
    return m.group(1)


def cell(html, text):
    """The inline style of the cell whose text is ``text`` ("" when it has none)."""
    html = normalize(html)
    m = re.search(rf"<t[dh]\b([^>]*)>\s*(?:<span[^>]*>)?{re.escape(text)}(?:</span>)?\s*</t[dh]>", html)
    assert m, f"no cell {text!r}"
    style = re.search(r'style="([^"]*)"', m.group(1))
    return style.group(1) if style else ""


def spanner(html, spanner_id="Record"):
    """The inline style of a spanner's header cell."""
    m = re.search(rf'<th\b[^>]*?style="([^"]*)"[^>]*id="tid-{spanner_id}"', html)
    assert m, f"no styled spanner {spanner_id!r}"
    return m.group(1)


def table_font(html):
    html = normalize(html)
    return re.search(r"#tid table \{\s*font-family: ([^;]*);", html).group(1)


# --- helpers ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("color", "steps", "r"),
    [
        # gt::adjust_luminance() in R 4.6.1 / gt 1.3.0, 2026-10-04
        ("#123F5E", 0.9, "#516E8B"),
        ("#123F5E", -0.7, "#00294D"),
        ("#F4E8C1", -0.6, "#E4D8B1"),
        ("#F4E8C1", 0.5, "#FDF0CA"),
        ("#E31837", 0.9, "#FF6676"),
        ("#E31837", -0.7, "#AF0000"),
        ("#123F5E", -2, "#C60000"),  # out of gamut, clamped as R clamps
        ("#0A0A0A", 0.9, "#141414"),  # L below 8: the linear branch of Luv
        ("#100008", 2, "#1D1519"),
        ("#000000", 0.9, "#000000"),
    ],
)
def test_adjust_luminance_matches_r(color, steps, r):
    assert _themes._adjust_luminance(color, steps) == r.lower()


def test_adjust_luminance_keeps_white_where_r_returns_na():
    assert _themes._adjust_luminance("#FFFFFF", -0.6) == "#ffffff"


@pytest.mark.parametrize(
    ("ground", "ink", "r"),
    [("#123F5E", "#ffffff", "#94A9B7"), ("#F4E8C1", "#000000", "#6E6857"), ("#E31837", "#ffffff", "#FFFFFF")],
)
def test_secondary_on_matches_r(ground, ink, r):
    # sdvplotR .theme_secondary_on(); the last never clears 4.5:1, so it falls back to the ink
    assert _themes._secondary_on(ground, ink) == r.lower()


@pytest.mark.parametrize("module", [_marks, _layout, _themes], ids=lambda m: m.__name__)
@pytest.mark.parametrize(
    ("ground", "ink", "r"),
    # sdvplotR .theme_secondary_on() (R/utils-theme.R at f1c8efe, R 4.6.1), 2026-10-04. R's seq(0.45, 1, by = 0.05)
    # weighs 0.6000000000000001 and 0.8500000000000001, not 0.6 and 0.85, and that rounds one channel the other way
    [("#2587BE", "#000000", "#06141C"), ("#0A8F8E", "#000000", "#011515"), ("#EA410A", "#000000", "#230A01")],
)
def test_every_table_module_blends_muted_text_at_r_weights(module, ground, ink, r):
    assert module._secondary_on(ground, ink) == r.lower()


def test_scale_output_rescales_text_sizes_and_size_options():
    gt = GT(pl.DataFrame(ROWS)).tab_style(great_tables.style.text(size="12px"), great_tables.loc.column_labels())
    assert _themes._scale_output(gt, "comfortable") is gt
    compact = _themes._scale_output(gt, "compact")
    sizes = {s.size for info in compact._styles for s in info.styles}
    assert sizes == {"10.8px"}  # label role: 12 * 9/10
    assert compact._options.table_font_size.value == "13.7px"  # great_tables' 16px default, body role 12/14
    assert compact._options.data_row_padding.value == "4px"  # 8px, pad role 3/6
    assert compact._options.source_notes_font_size.value == "90%"  # not px: left alone


def test_font_import_asks_for_every_weight():
    stmt = _themes._font("Barlow Condensed").make_import_stmt()
    assert stmt.startswith("@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:ital,wght@0,100;")
    assert "1,900&display=swap');" in stmt and ".." not in stmt


def test_private_great_tables_attributes_the_themes_read():
    gt = GT(pl.DataFrame(ROWS), id="x").tab_spanner("S", ["w"])
    assert gt._options.table_id.value == "x"
    assert gt._tbl_data is not None
    assert [s.spanner_id for s in gt._spanners] == ["S"]
    assert isinstance(gt._styles, list) and hasattr(gt, "_replace")
    assert issubclass(_themes._Font, great_tables._helpers.GoogleFont)


# --- every theme -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", THEMES)
def test_pandas_and_polars_tables_theme_the_same(name):
    theme = getattr(sgt, name)
    pandas_html = theme(table(pd.DataFrame(ROWS, index=[10, 11, 12]))).as_raw_html()
    assert pandas_html == theme(table()).as_raw_html()


@pytest.mark.parametrize("name", THEMES)
def test_a_theme_takes_a_gt_not_raw_data(name):
    with pytest.raises(TypeError, match="wrap it in great_tables.GT"):
        getattr(sgt, name)(pl.DataFrame(ROWS))


@pytest.mark.parametrize("name", THEMES)
def test_density_must_be_a_known_scale(name):
    with pytest.raises(ValueError, match="density must be"):
        getattr(sgt, name)(table(), density="cozy")


@pytest.mark.parametrize("name", THEMES)
def test_the_callers_options_win(name):
    html = getattr(sgt, name)(table(), table_background_color="#123456").as_raw_html()
    assert "background-color: #123456" in rule(html, ".gt_table")


@pytest.mark.parametrize("name", THEMES)
def test_theme_css_is_scoped_to_the_tables_id(name):
    theme = getattr(sgt, name)
    kept = theme(GT(pl.DataFrame(ROWS), id="mine")).as_raw_html()
    assert "#mine td" in kept or "#mine tbody tr:last-child" in kept
    assigned = theme(GT(pl.DataFrame(ROWS)))
    table_id = assigned._options.table_id.value
    assert table_id and f"#{table_id} " in assigned.as_raw_html()
    # a second theme on top reuses the id rather than orphaning the first theme's CSS
    assert theme(assigned)._options.table_id.value == table_id


@pytest.mark.parametrize("name", THEMES)
def test_a_theme_stays_light_on_a_dark_page(name):
    # great_tables >= 1.3 scopes a dark palette to dark hosts (VS Code, JupyterLab, Quarto) for a table that sets no
    # background; a theme's fixed palette is for a light table
    assert "vscode-dark" not in getattr(sgt, name)(table()).as_raw_html()


@pytest.mark.parametrize("name", THEMES)
def test_one_row_and_empty_tables_theme_cleanly(name):
    theme = getattr(sgt, name)
    one = theme(table(pl.DataFrame(ROWS).head(1))).as_raw_html()
    assert "LV" in one and "border-bottom: 1px solid" not in cell(one, "LV")
    theme(table(pl.DataFrame(ROWS).head(0))).as_raw_html()


@pytest.mark.parametrize("name", THEMES)
def test_spanners_are_styled_and_a_table_without_them_is_fine(name):
    html = getattr(sgt, name)(table()).as_raw_html()
    if name not in ("gt_theme_athletic", "gt_theme_tier"):  # these two leave spanners alone, as in R
        assert "font-size" in spanner(html)
    getattr(sgt, name)(GT(pl.DataFrame(ROWS), id="tid")).as_raw_html()


@pytest.mark.parametrize("name", THEMES)
def test_theme_fonts_load_every_weight(name):
    imports = re.findall(r"@import url\('([^']*)'\)", getattr(sgt, name)(table()).as_raw_html())
    assert imports and all(":ital,wght@0,100;" in url for url in imports)


# --- print and editorial themes --------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["gt_theme_almanac", "gt_theme_broadsheet", "gt_theme_swiss", "gt_theme_tufte"])
def test_a_color_that_is_not_hex_raises_naming_the_argument(name):
    with pytest.raises(ValueError, match="accent must be a hex color"):
        getattr(sgt, name)(table(), accent="red")
    html = getattr(sgt, name)(table(), accent="#abc").as_raw_html()
    assert "#aabbcc" in html


def test_almanac():
    html = sgt.gt_theme_almanac(table()).as_raw_html()
    assert table_font(html).startswith("'Zilla Slab', system-ui, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif")
    assert "border-top-color: #8c2f1e" in rule(html, ".gt_table")
    assert "background-color: #f1f1ef" in rule(html, ".gt_striped")
    assert 'class="gt_row gt_left gt_striped"' in html
    assert "font-family: Archivo Narrow" in cell(html, "AFC West") and "color: #8c2f1e" in cell(html, "AFC West")
    assert "font-size: 12px" in cell(html, "LV")  # compact by default
    assert "#tid .gt_col_heading, #tid .gt_column_spanner { letter-spacing: 0.05em; }" in html
    plain = sgt.gt_theme_almanac(table(), stripe=None).as_raw_html()
    assert "gt_striped" not in plain.split("<tbody", 1)[1]


def test_booktabs():
    html = sgt.gt_theme_booktabs(table(), accent="#1F3A5F").as_raw_html()
    assert table_font(html).startswith("Tinos, system-ui")
    labels = rule(html, ".gt_col_headings")
    assert "border-top-width: 2px; border-top-color: #1f3a5f" in labels and "border-bottom-color: #1f3a5f" in labels
    assert "border-bottom-width: 2px; border-bottom-color: #1f3a5f" in rule(html, ".gt_table_body")
    assert "font-style: italic" in cell(html, "Sub")
    assert "#tid .gt_sourcenote { padding-top: 10px; }" in html


def test_broadsheet():
    html = sgt.gt_theme_broadsheet(table()).as_raw_html()
    assert table_font(html).startswith("'Source Serif 4', system-ui")
    assert "background-color: #FBFAF7" in rule(html, ".gt_table")
    assert "font-family: Newsreader" in cell(html, "Title")
    assert "#tid .gt_group_heading_row + tr td { padding-top: 4px; }" in html  # gt's .gt_row_group_first
    salmon = sgt.gt_theme_broadsheet(table(), paper="salmon").as_raw_html()
    assert "background-color: #FFF1E5" in rule(salmon, ".gt_table")
    assert "background-color: #102030" in rule(
        sgt.gt_theme_broadsheet(table(), paper="#102030").as_raw_html(), ".gt_table"
    )
    with pytest.raises(ValueError, match="paper must be a hex color"):
        sgt.gt_theme_broadsheet(table(), paper="pink")


def test_swiss():
    html = sgt.gt_theme_swiss(table(), accent="#E30613").as_raw_html()
    assert table_font(html).startswith("Archivo, system-ui")
    assert "border-bottom-color: #e30613" in rule(html, ".gt_col_headings")
    assert "padding-top: 11px" in rule(html, ".gt_row")  # space instead of rules: pad 6 + 5
    assert "border-top-style: none" in rule(html, ".gt_row")


def test_tufte():
    html = sgt.gt_theme_tufte(table(), accent="#A0522D").as_raw_html()
    assert table_font(html).startswith("'EB Garamond', system-ui")
    assert "background-color: #FFFFF8" in rule(html, ".gt_table")
    assert "font-style: italic" in cell(html, "team") and "color: #6F6A60" in cell(html, "team")
    assert "color: #a0522d" in cell(html, "AFC West")
    assert "border-bottom-color: #C9C4B8" in rule(html, ".gt_table_body")


# --- bold and dark themes --------------------------------------------------------------------------------------------


def test_brutalist():
    html = sgt.gt_theme_brutalist(table()).as_raw_html()
    frame = rule(html, ".gt_table")
    for side in ("top", "right", "bottom", "left"):
        assert f"border-{side}-style: solid; border-{side}-width: 3px; border-{side}-color: #000000" in frame
    assert "color: #FFFFFF" in cell(html, "team")  # knocked out of the black label bar
    assert "background-color: #000000" in rule(html, ".gt_col_heading")
    assert "font-family: Archivo Black" in cell(html, "Title")
    assert "color: #ff3b00" in cell(html, "AFC West")


def test_drench_derives_its_colors_like_r():
    html = sgt.gt_theme_drench(table()).as_raw_html()
    assert "background-color: #123f5e" in rule(html, ".gt_table")
    assert "color: #ffffff" in cell(html, "LV")
    assert "color: #94a9b7" in cell(html, "team")  # muted ink, R's .theme_secondary_on
    assert "border-bottom-color: #516e8b" in rule(html, ".gt_col_headings")  # rule: adjust_luminance(+0.9)
    assert "background-color: #00294d" in cell(html, "AFC West")  # band: adjust_luminance(-0.7)
    assert "#tid td, #tid th { line-height: 1.55; }" in html


def test_drench_flips_to_dark_type_on_a_pale_color():
    html = sgt.gt_theme_drench(table(), color="#F4E8C1").as_raw_html()
    assert "color: #000000" in cell(html, "LV")
    assert "color: #6e6857" in cell(html, "team")
    assert "border-bottom-color: #e4d8b1" in rule(html, ".gt_col_headings")
    assert "line-height: 1.55" not in html


def test_midnight():
    html = sgt.gt_theme_midnight(table()).as_raw_html()
    assert "background-color: #0C0D10" in rule(html, ".gt_table") and "color: #FFFFFF" in rule(html, ".gt_table")
    assert "background-color: #16181D" in rule(html, ".gt_col_heading")
    assert "color: #E8E9ED" in cell(html, "LV") and "color: #5b8def" in cell(html, "AFC West")
    assert "border-top-color: #5b8def" in rule(html, ".gt_table")


def test_pal_midnight_reads_on_the_dark_grounds():
    from sdvplot._contrast import contrast

    # sdvplotR R/gt_theme_midnight.R, best to worst
    assert sgt.pal_midnight == ("#3FBF87", "#8FD9A8", "#D8D6A0", "#E8996B", "#E0645C")
    for ground in ("#0C0D10", "#0F1115"):  # gt_theme_midnight, gt_theme_terminal
        assert all(contrast(color, ground) >= 4.5 for color in sgt.pal_midnight)


def test_scoreboard_labels_read_on_the_accent():
    html = sgt.gt_theme_scoreboard(table()).as_raw_html()
    assert "background-color: #0e1621" in rule(html, ".gt_col_heading")
    assert "color: #ffffff" in cell(html, "team") and "font-family: Barlow Condensed" in cell(html, "team")
    gold = sgt.gt_theme_scoreboard(table(), accent="#FFC20E").as_raw_html()
    assert "color: #000000" in cell(gold, "team")
    assert "border-bottom-width: 2px; border-bottom-color: #ffc20e" in rule(gold, ".gt_table_body")


def test_terminal():
    html = sgt.gt_theme_terminal(table(), accent="#7EE787").as_raw_html()
    assert table_font(html).startswith("'JetBrains Mono', system-ui")
    assert "background-color: #0F1115" in rule(html, ".gt_table")
    assert "color: #7ee787" in cell(html, "team") and "text-transform: uppercase" in cell(html, "team")
    assert "border-top-color: #7ee787" in rule(html, ".gt_table")


@pytest.mark.parametrize(
    ("name", "arg"),
    [
        ("gt_theme_brutalist", "accent"),
        ("gt_theme_drench", "color"),
        ("gt_theme_midnight", "accent"),
        ("gt_theme_scoreboard", "accent"),
        ("gt_theme_terminal", "accent"),
    ],
)
def test_a_bold_theme_color_that_is_not_hex_raises(name, arg):
    with pytest.raises(ValueError, match=f"{arg} must be a hex color"):
        getattr(sgt, name)(table(), **{arg: "navy"})


# --- site themes (density rescales the finished table) ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "density", "table_font_size", "label_size", "row_padding"),
    [
        # sdvplotR's .theme_scale_output() on R 4.6.1 / gt 1.3.0, 2026-10-04
        ("gt_theme_athletic", "compact", "10.3px", "10.8px", "4px"),
        ("gt_theme_athletic", "social", "14.6px", "14.4px", "12px"),
        ("gt_theme_gtutils", "compact", "13.7px", "12.6px", "0.5px"),
        ("gt_theme_kenpom", "social", "19.4px", "16.8px", "3px"),
        ("gt_theme_ncaa", "compact", "13.7px", "12.6px", "1px"),
        ("gt_theme_pl", "social", "19.4px", "15.6px", "3px"),
    ],
)
def test_density_rescales_site_themes_like_sdvplotr(name, density, table_font_size, label_size, row_padding):
    themed = getattr(sgt, name)(table(), density=density)
    assert themed._options.table_font_size.value == table_font_size
    assert themed._options.data_row_padding.value == row_padding
    assert f"font-size: {label_size}" in cell(themed.as_raw_html(), "team")


def test_athletic():
    html = sgt.gt_theme_athletic(table()).as_raw_html()
    assert table_font(html).startswith("'Spline Sans Mono', system-ui")
    assert "border-top: 1.5px dotted black" in cell(html, "LV")
    assert "background-color: black" in cell(html, "AFC West") and "color: white" in cell(html, "AFC West")
    assert 'class="gt_row gt_center"' in html
    # column rules on every column but the first data column (here the row-group column, as R does)
    assert "border-left: 0.5px solid black" in cell(html, "LV")
    plain = sgt.gt_theme_athletic(GT(pl.DataFrame(ROWS).drop("conf"), id="tid")).as_raw_html()
    assert "border-left" not in cell(plain, "LV") and "border-left: 0.5px solid black" in cell(plain, "8")


def test_gtutils():
    html = sgt.gt_theme_gtutils(table()).as_raw_html()
    assert "background-color: #FFFDF5" in rule(html, ".gt_table")
    assert "border-bottom: 1px solid #8A817C" in cell(html, "LV")
    assert "border-bottom: 1px solid #8A817C" not in cell(html, "LAR")  # the last row
    assert "background-color: #8A817C" in cell(html, "AFC West")


def test_kenpom_bands_rows_and_hides_its_spanner_row():
    html = sgt.gt_theme_kenpom(table()).as_raw_html()
    # a stylesheet rule, not a cell style: odd data rows as drawn (group headings skipped) pale, even rows blue
    assert "background-color" not in cell(html, "LV") and "background-color" not in cell(html, "KC")
    assert f"#tid {KENPOM_ROWS.format('odd')} {{ background-color: #F2FAFD; }}" in html
    assert f"#tid {KENPOM_ROWS.format('even')} {{ background-color: #e5ecf9; }}" in html
    assert "color: #02b" in cell(html, "team") and "background-color: #c3d9ff" in cell(html, "team")
    # sdvplotR's hidden spanner over every column, stacked here over the table's own "Record" spanner
    assert '<span class="gt_column_spanner"><span class="sdvplot-hidden-spanner"></span></span>' in html
    assert "#tid th:has(.sdvplot-hidden-spanner) { display: none; }" in html
    assert 'id="tid-Record"' in html
    # themed twice: one hidden spanner, not a "spanner id already exists" error
    twice = sgt.gt_theme_kenpom(sgt.gt_theme_kenpom(table()))
    assert [s.spanner_id for s in twice._spanners].count("toss_out_spanner_dev") == 1
    # R's seq(2, 1, 2) errors on a one-row table; the port bands its only row
    one = sgt.gt_theme_kenpom(table(pl.DataFrame(ROWS).head(1))).as_raw_html()
    assert f"#tid {KENPOM_ROWS.format('odd')} {{ background-color: #F2FAFD; }}" in one


KENPOM_ROWS = (
    ".gt_table_body > tr:nth-child({} of :not(.gt_group_heading_row, :has(> .gt_summary_row, > .gt_grand_summary_row)))"
    " > td.gt_row"
)


@pytest.mark.parametrize("order", ["fill, then theme", "theme, then fill"])
@pytest.mark.parametrize(
    "fill",
    [
        lambda gt: gt.tab_style(great_tables.style.fill(color="#FF00FF"), great_tables.loc.body(columns="w")),
        lambda gt: gt.data_color(columns="w", palette=["#FF00FF", "#FF00FF"]),
        lambda gt: sgt.gt_color_results(gt, "res", win_color="#FF00FF", loss_color="#FF00FF"),
    ],
    ids=["tab_style", "data_color", "gt_color_results"],
)
def test_kenpom_bands_leave_cell_fills_alone(fill, order):
    # the bands were !important cell fills: themed after a fill they replaced it, and a plain fill after them lost
    base = table(pl.DataFrame({**ROWS, "res": ["L", "W", "W"]}))
    gt = sgt.gt_theme_kenpom(fill(base)) if order == "fill, then theme" else fill(sgt.gt_theme_kenpom(base))
    for html in (gt.as_raw_html(), gt.as_raw_html(all_important=True)):  # the second is the notebook repr's
        style = cell(html, "15")
        assert "#ff00ff" in style.lower() and "#e5ecf9" not in style and "#F2FAFD" not in style
        assert f"{KENPOM_ROWS.format('even')} {{ background-color: #e5ecf9; }}" in html  # no !important


def test_ncaa():
    html = sgt.gt_theme_ncaa(table()).as_raw_html()
    assert "background-color: #000000" in cell(html, "team") and "color: white" in cell(html, "team")
    assert "font-family: Open Sans" in cell(html, "LV")
    assert "#tid .gt_row { padding: 5px 5px 5px 25px; }" in html
    assert "gt_striped" in html.split("<tbody", 1)[1]
    assert "font-family: Almarai" in cell(html, "Src")


def test_pl():
    html = sgt.gt_theme_pl(table()).as_raw_html()
    assert "color: #37003c" in cell(html, "LV") and "border-top: 1px solid #37003c" in cell(html, "LV")
    assert "color: #87668a" in cell(html, "team")
    assert "background-color: #C0BACA" in cell(html, "AFC West")
    assert "border-top-color: #37003c" in rule(html, ".gt_table_body")


# --- remaining site themes and the preview ---------------------------------------------------------------------------


def test_savant():
    html = sgt.gt_theme_savant(table()).as_raw_html()
    assert "font-family: Roboto Condensed" in cell(html, "LV")
    assert "background-color: #000000" in cell(html, "AFC West") and "color: #FFFDF5" in cell(html, "AFC West")
    assert "text-align: center" in rule(html, ".gt_heading")
    assert "gt_striped" in html.split("<tbody", 1)[1]


def test_sofa_light_and_dark():
    light = sgt.gt_theme_sofa(table()).as_raw_html()
    assert "background-color: #F0EAD6" in rule(light, ".gt_table") and "color: #333333" in rule(light, ".gt_table")
    dark = sgt.gt_theme_sofa(table(), style="dark").as_raw_html()
    assert "background-color: #1c2632" in rule(dark, ".gt_table")
    assert "color: #FFFFFF" in rule(dark, ".gt_table")  # great_tables picks light text on the dark ground
    with pytest.raises(ValueError, match="style must be"):
        sgt.gt_theme_sofa(table(), style="navy")


def test_tier_dark_and_light():
    dark = sgt.gt_theme_tier(table()).as_raw_html()
    assert "background-color: #1a1a17" in rule(dark, ".gt_table") and "color: #FFFFFF" in rule(dark, ".gt_table")
    assert table_font(dark).startswith("Oswald, system-ui")
    assert "border-bottom: 1px solid black" in cell(dark, "LV")
    light = sgt.gt_theme_tier(table(), style="light").as_raw_html()
    assert "background-color: #ffffff" in rule(light, ".gt_table")


@pytest.mark.parametrize(
    ("name", "kwargs"),
    [
        ("gt_theme_drench", {}),
        ("gt_theme_midnight", {}),
        ("gt_theme_terminal", {}),
        ("gt_theme_sofa", {"style": "dark"}),
        ("gt_theme_tier", {"style": "dark"}),
    ],
)
def test_dark_grounds_switch_the_text_to_white(name, kwargs):
    # neither R nor the port sets the table's text color: gt and great_tables pick it from the background
    assert "color: #FFFFFF" in rule(getattr(sgt, name)(table(), **kwargs).as_raw_html(), ".gt_table")


def test_all_eighteen_themes_are_exported():
    assert len(THEMES) == 18


def test_preview_shows_every_theme_by_default():
    tables = sgt.gt_theme_preview(pl.DataFrame(ROWS))
    assert list(tables) == sorted([*THEMES, "gt_theme_sdv", "gt_theme_sdv_team"])
    assert all(isinstance(t, GT) for t in tables.values())
    for t in tables.values():
        t.as_raw_html()


def test_preview_picks_themes_rows_and_density():
    tables = sgt.gt_theme_preview(table(pd.DataFrame(ROWS)), themes="gt_theme_kenpom", n=2)
    assert list(tables) == ["gt_theme_kenpom"]
    kenpom = tables["gt_theme_kenpom"]
    assert kenpom._options.table_font_size.value == "13.7px"  # density="compact" reached the theme
    html = kenpom.as_raw_html()
    assert "KC" in html and "LAR" not in html
    natural = sgt.gt_theme_preview(pl.DataFrame(ROWS), themes=["gt_theme_kenpom"], density=None)
    assert natural["gt_theme_kenpom"]._options.table_font_size.value == "16px"


def test_preview_rejects_bad_input():
    with pytest.raises(ValueError, match="No such theme: gt_theme_nope"):
        sgt.gt_theme_preview(pl.DataFrame(ROWS), themes=["gt_theme_kenpom", "gt_theme_nope"])
    with pytest.raises(ValueError, match="no rows"):
        sgt.gt_theme_preview(pl.DataFrame(ROWS).head(0))
    with pytest.raises(TypeError, match="DataFrame or a GT"):
        sgt.gt_theme_preview([1, 2, 3])
    with pytest.raises(ValueError, match="density must be"):
        sgt.gt_theme_preview(pl.DataFrame(ROWS), density="cozy")


@pytest.mark.parametrize("n", [0, -1, True, 2.5, "3", None])
def test_preview_n_is_a_positive_whole_number_of_rows(n):
    # R's utils::head(data, n) takes any n (-1 drops the last row, 0 none); a preview needs rows
    with pytest.raises(ValueError, match=r"n must be a positive whole number of rows, got"):
        sgt.gt_theme_preview(pl.DataFrame(ROWS), themes="gt_theme_kenpom", n=n)


def test_preview_n_takes_a_numpy_integer():
    np = pytest.importorskip("numpy")
    html = sgt.gt_theme_preview(pl.DataFrame(ROWS), themes="gt_theme_kenpom", n=np.int64(1))["gt_theme_kenpom"]
    assert "LV" in html.as_raw_html() and "KC" not in html.as_raw_html()


def test_every_theme_has_a_ported_row_in_the_parity_table():
    text = (Path(__file__).resolve().parents[1] / "docs" / "PARITY_TABLES.md").read_text(encoding="utf-8")
    for name in [*THEMES, "gt_theme_preview", "pal_midnight"]:
        rows = [line for line in text.splitlines() if line.startswith(f"| `{name}` |")]
        assert rows, f"{name} has no row in docs/PARITY_TABLES.md"
        assert any(row.rstrip(" |").split("|")[-1].strip().startswith("ported") for row in rows), name


DEFAULT_FONTS = GT(pl.DataFrame(ROWS))._options.table_font_names.value
FONT_THEMES = [
    n for n in [*THEMES, "gt_theme_sdv"] if getattr(sgt, n)(table())._options.table_font_names.value != DEFAULT_FONTS
]


@pytest.mark.parametrize("name", FONT_THEMES)
def test_a_theme_replaces_the_table_font_list_rather_than_stacking_on_it(name):
    theme = getattr(sgt, name)
    once = theme(table())
    fonts = once._options.table_font_names.value
    css = table_font(once.as_raw_html()).split(", ")
    assert len(css) == len(set(css))  # each font once in the CSS
    assert theme(theme(table()))._options.table_font_names.value == fonts  # re-theming changes nothing
    other = sgt.gt_theme_athletic if name == "gt_theme_kenpom" else sgt.gt_theme_kenpom
    # the earlier theme's font is not left behind as the next one's fallback
    assert theme(other(table()))._options.table_font_names.value == fonts
    assert table_font(theme(other(table())).as_raw_html()) == table_font(once.as_raw_html())


@pytest.mark.parametrize("name", FONT_THEMES)
def test_a_font_the_caller_set_survives_the_theme_behind_its_fonts(name):
    # as in R, where opt_table_font(add = TRUE) prepends the theme's fonts to the caller's
    theme = getattr(sgt, name)
    themed = theme(table().opt_table_font(font="Comic Neue"))
    fonts = themed._options.table_font_names.value
    theme_fonts = theme(table())._options.table_font_names.value
    assert fonts[: fonts.index("Comic Neue")] == theme_fonts[: fonts.index("Comic Neue")]  # the theme's come first
    assert fonts[fonts.index("Comic Neue") - 1] == "Noto Color Emoji"  # right after gt's default_fonts()
    twice = sgt.gt_theme_kenpom(theme(table().opt_table_font(font="Comic Neue")))
    assert (
        twice._options.table_font_names.value
        == sgt.gt_theme_kenpom(table().opt_table_font(font="Comic Neue"))._options.table_font_names.value
    )  # a second theme swaps the first one's fonts, keeps the caller's


def test_a_font_set_between_two_themes_survives_the_second():
    between = sgt.gt_theme_kenpom(sgt.gt_theme_tufte(table()).opt_table_font(font="Comic Neue"))
    direct = sgt.gt_theme_kenpom(table().opt_table_font(font="Comic Neue"))
    assert between._options.table_font_names.value == direct._options.table_font_names.value
    assert "EB Garamond" not in between._options.table_font_names.value  # tufte's font went with tufte
