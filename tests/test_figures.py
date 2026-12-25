"""figure_record, save_figure and check_figure on real rows: the 2024 NFL offense by team (nfl_2024_team_epa.csv)."""

import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

import sdvplot
from sdvplot import _figures

CSV = Path(__file__).parent / "fixtures" / "nfl_2024_team_epa.csv"
EPA = pl.read_csv(CSV)
FACTS = {
    "source": "load_nfl_pbp(seasons=[2024])",
    "scope": "NFL 2024 regular season, pass and run plays",
    "metric": "EPA per play",
}


@pytest.fixture
def plt():
    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    import matplotlib.pyplot as plt

    yield plt
    plt.close("all")


def _bars(plt, data=EPA):
    fig, ax = plt.subplots()
    ax.bar(data["posteam"].to_list(), data["epa_per_play"].to_list())
    return fig


def test_the_caption_states_the_facts_and_the_missing_uncertainty():
    record = sdvplot.figure_record(EPA, **FACTS)
    assert record.caption == (
        "EPA per play. NFL 2024 regular season, pass and run plays. n = 32. Uncertainty: none shown. "
        "Source: load_nfl_pbp(seasons=[2024])"
    )
    assert record.fields["n"] == 32 and record.fields["uncertainty"] is None
    assert record.fields["columns"] == ["posteam", "plays", "epa_per_play", "success_rate"]


def test_the_caption_names_the_uncertainty_and_every_source():
    facts = FACTS | {"source": ["load_nfl_pbp(seasons=[2024])", "load_nfl_teams()"]}
    record = sdvplot.figure_record(EPA, **facts, uncertainty="95% bootstrap interval.")
    assert (
        "Uncertainty: 95% bootstrap interval. Source: load_nfl_pbp(seasons=[2024]); load_nfl_teams()" in record.caption
    )


def test_the_rows_are_the_csv_they_were_read_from():
    """The fixture is a plain CSV, so the record's rows are that file byte for byte (with LF line ends)."""
    record = sdvplot.figure_record(EPA, **FACTS)
    assert record.rows_csv == CSV.read_bytes().replace(b"\r\n", b"\n")
    assert record.fields["rows_sha256"] == hashlib.sha256(record.rows_csv).hexdigest()


def test_pandas_and_polars_rows_have_one_fingerprint():
    a, b = sdvplot.figure_record(EPA, **FACTS), sdvplot.figure_record(pd.read_csv(CSV), **FACTS)
    assert a.fields == b.fields and a.caption == b.caption


def test_dates_nulls_and_booleans_read_the_same_in_both_libraries():
    day, clock = dt.date(2024, 9, 5), dt.datetime(2024, 9, 5, 20, 20)
    cols = {"day": [day, None], "kickoff": [clock, None], "epa": [0.1, None], "home": [True, False], "s": ["a,b", None]}
    a = sdvplot.figure_record(pl.DataFrame(cols), **FACTS)
    b = sdvplot.figure_record(pd.DataFrame(cols), **FACTS)
    assert a.rows_csv == b.rows_csv
    assert a.rows_csv.decode().splitlines()[1:] == ['2024-09-05,2024-09-05T20:20:00,0.1,True,"a,b"', ",,,False,"]


def test_numbered_pandas_columns_are_named_by_their_number():
    record = sdvplot.figure_record(pd.DataFrame([[0.218, 1039], [0.1885, 1005]]), **FACTS)
    assert record.rows_csv == b"0,1\n0.218,1039\n0.1885,1005\n"


def test_a_changed_value_or_order_changes_the_fingerprint():
    base = sdvplot.figure_record(EPA, **FACTS).fields["rows_sha256"]
    moved = EPA.with_columns(pl.col("epa_per_play") + 0.0001)
    assert sdvplot.figure_record(moved, **FACTS).fields["rows_sha256"] != base
    assert sdvplot.figure_record(EPA.reverse(), **FACTS).fields["rows_sha256"] != base


@pytest.mark.parametrize("name", ["source", "scope", "metric", "uncertainty"])
def test_a_blank_fact_is_refused(name):
    with pytest.raises(ValueError, match=name):
        sdvplot.figure_record(EPA, **(FACTS | {name: "  "}))


def test_bad_rows_are_refused():
    with pytest.raises(TypeError, match="DataFrame, got LazyFrame"):
        sdvplot.figure_record(EPA.lazy(), **FACTS)
    with pytest.raises(ValueError, match="no rows"):
        sdvplot.figure_record(EPA.clear(), **FACTS)
    with pytest.raises(ValueError, match="at least one source"):
        sdvplot.figure_record(EPA, **(FACTS | {"source": []}))
    nested = EPA.group_by("plays").agg("posteam")
    with pytest.raises(TypeError, match="'posteam' holds"):
        sdvplot.figure_record(nested, **FACTS)


def test_save_and_check_round_trip(plt, tmp_path):
    record = sdvplot.figure_record(EPA, **FACTS)
    out = sdvplot.save_figure(_bars(plt), tmp_path / "figs" / "epa.png", record, formats=["pdf"], dpi=60)
    assert out == tmp_path / "figs" / "epa.fig.json"
    assert sorted(p.name for p in out.parent.iterdir()) == ["epa.fig.json", "epa.pdf", "epa.png", "epa.rows.csv"]
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["format"] == "sdvplot-figure/1" and saved["caption"] == record.caption
    assert saved["versions"]["sdvplot"] == sdvplot.__version__
    assert [i["file"] for i in saved["images"]] == ["epa.png", "epa.pdf"]
    for path in (out, out.with_name("epa.png"), out.with_name("epa.pdf")):
        assert sdvplot.check_figure(path, EPA) == []
    assert pl.read_csv(out.with_name("epa.rows.csv")).equals(EPA)


def test_saving_an_unchanged_figure_again_keeps_its_date(plt, tmp_path, monkeypatch):
    path, record = tmp_path / "epa.png", sdvplot.figure_record(EPA, **FACTS)
    out = sdvplot.save_figure(_bars(plt), path, record)
    old = json.loads(out.read_text(encoding="utf-8")) | {"created": "2025-01-02"}
    out.write_text(json.dumps(old), encoding="utf-8")
    sdvplot.save_figure(_bars(plt), path, record)
    assert json.loads(out.read_text(encoding="utf-8"))["created"] == "2025-01-02"
    sdvplot.save_figure(_bars(plt), path, sdvplot.figure_record(EPA.head(8), **FACTS))
    assert json.loads(out.read_text(encoding="utf-8"))["created"] == dt.date.today().isoformat()


def test_rows_false_keeps_the_fingerprint_and_removes_the_rows(plt, tmp_path):
    path, record = tmp_path / "epa.png", sdvplot.figure_record(EPA, **FACTS)
    out = sdvplot.save_figure(_bars(plt), path, record)
    assert (tmp_path / "epa.rows.csv").exists()
    sdvplot.save_figure(_bars(plt), path, record, rows=False)
    assert not (tmp_path / "epa.rows.csv").exists()
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["rows_file"] is None and saved["rows_sha256"] == record.fields["rows_sha256"]
    assert sdvplot.check_figure(path, EPA) == []


def test_check_finds_what_changed(plt, tmp_path):
    path = tmp_path / "epa.png"
    assert "epa.fig.json is missing" in sdvplot.check_figure(path)[0]
    out = sdvplot.save_figure(_bars(plt), path, sdvplot.figure_record(EPA, **FACTS))
    assert sdvplot.check_figure(path, EPA.head(8)) == [
        "data is not the rows the figure plots (32 rows recorded, 8 now)"
    ]
    path.write_bytes(path.read_bytes() + b"x")
    (tmp_path / "epa.rows.csv").unlink()
    assert sdvplot.check_figure(path) == ["epa.png is not the image that was recorded", "epa.rows.csv is missing"]
    (tmp_path / "epa.svg").write_text("<svg/>")
    assert "epa.svg is not an image the record names" in sdvplot.check_figure(tmp_path / "epa.svg")
    out.write_text("[1, 2]", encoding="utf-8")
    assert "is not a sdvplot-figure/1 record" in sdvplot.check_figure(path)[0]


@pytest.mark.parametrize("name", ["../secret.txt", "a\\b.png", "/etc/hosts", 3, None])
def test_check_reads_no_file_outside_the_records_folder(tmp_path, name):
    out = tmp_path / "epa.fig.json"
    out.write_text(json.dumps({"format": _figures.FORMAT, "images": [{"file": name, "sha256": ""}]}), encoding="utf-8")
    assert "which is not a file name" in sdvplot.check_figure(out)[0]


def test_other_libraries_save_through_their_own_function(plt, tmp_path):
    record = sdvplot.figure_record(EPA, **FACTS)
    alt, px, p9 = (pytest.importorskip(m) for m in ("altair", "plotly.express", "plotnine"))
    figs = {
        "altair.html": alt.Chart(EPA).mark_bar().encode(x="posteam", y="epa_per_play"),
        "plotly.html": px.bar(x=EPA["posteam"].to_list(), y=EPA["epa_per_play"].to_list()),
        "plotnine.png": p9.ggplot(EPA, p9.aes("posteam", "epa_per_play")) + p9.geom_col(),
        "axes.svg": _bars(plt).axes[0],
        "function.txt": lambda path: path.write_text(record.caption, encoding="utf-8"),
    }
    for name, fig in figs.items():
        kwargs = {"verbose": False} if name == "plotnine.png" else {}
        sdvplot.save_figure(fig, tmp_path / name, record, **kwargs)
        assert (tmp_path / name).stat().st_size > 0 and sdvplot.check_figure(tmp_path / name, EPA) == []


def test_a_table_saves_through_gtsave(tmp_path, monkeypatch):
    """The real GT object's gtsave is called with the path; the render itself needs a browser."""
    gt = pytest.importorskip("great_tables")
    calls = []

    def fake(self, path, **kwargs):
        calls.append((Path(path).name, kwargs))
        Path(path).write_bytes(b"png")

    monkeypatch.setattr(gt.GT, "gtsave", fake)
    sdvplot.save_figure(gt.GT(EPA), tmp_path / "t.png", sdvplot.figure_record(EPA, **FACTS), zoom=2)
    assert calls == [("t.png", {"zoom": 2})]


def test_bad_arguments_are_refused(plt, tmp_path):
    record = sdvplot.figure_record(EPA, **FACTS)
    with pytest.raises(sdvplot.UnsupportedTargetError, match="cannot save a int"):
        sdvplot.save_figure(3, tmp_path / "a.png", record)
    with pytest.raises(TypeError, match="figure_record"):
        sdvplot.save_figure(_bars(plt), tmp_path / "a.png", (record.caption, {}))
    for name in ("a", "a.fig.json"):
        with pytest.raises(ValueError, match="must name an image, such as a.png"):
            sdvplot.save_figure(_bars(plt), tmp_path / name, record)
    assert [p for p in tmp_path.iterdir() if p.is_file()] == []


def test_an_image_never_takes_the_name_of_the_record_or_the_rows(plt, tmp_path):
    record = sdvplot.figure_record(EPA, **FACTS)
    for path, formats in (("a.png", "fig.json"), ("a.png", ["pdf", ".rows.csv"]), ("a.png", "ROWS.csv")):
        with pytest.raises(ValueError, match="record or rows file"):
            sdvplot.save_figure(_bars(plt), tmp_path / path, record, formats=formats)
    assert [p for p in tmp_path.iterdir() if p.is_file()] == []


@pytest.mark.parametrize("damage", ["delete", "break"])
def test_rows_false_removes_the_rows_even_when_the_old_record_is_unreadable(plt, tmp_path, damage):
    record = sdvplot.figure_record(EPA, **FACTS)
    path = sdvplot.save_figure(_bars(plt), tmp_path / "a.png", record)
    if damage == "delete":
        path.unlink()
    else:
        path.write_text("{", encoding="utf-8")
    sdvplot.save_figure(_bars(plt), tmp_path / "a.png", record, rows=False)
    assert not (tmp_path / "a.rows.csv").exists()
    assert sdvplot.check_figure(tmp_path / "a.png", EPA) == []


def test_a_damaged_record_is_a_problem_not_an_error(plt, tmp_path):
    path = sdvplot.save_figure(_bars(plt), tmp_path / "a.png", sdvplot.figure_record(EPA, **FACTS))
    good = json.loads(path.read_text(encoding="utf-8"))
    image = good["images"][0]
    for change in (
        {"images": []},
        {"images": None},
        {"images": 3},
        {"images": "a.png"},
        {"images": [image, "a.png"]},
        {"images": [{**image, "file": "a\0.png"}]},
        {"rows_file": "a\0.csv"},
    ):
        path.write_text(json.dumps({**good, **change}), encoding="utf-8")
        assert sdvplot.check_figure(path), change
    path.write_text(json.dumps({k: v for k, v in good.items() if k != "images"}), encoding="utf-8")
    assert sdvplot.check_figure(path) == ["a.fig.json does not list its images as it should"]
