"""Figure records: a small JSON file beside a saved chart that says what it plots, and the check that reads it back."""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from sdvplot._errors import UnsupportedTargetError

FORMAT = "sdvplot-figure/1"
RECORD_SUFFIX = ".fig.json"
ROWS_SUFFIX = ".rows.csv"
_NO_UNCERTAINTY = "none shown"


@dataclass(frozen=True)
class FigureRecord:
    """What ``figure_record`` returns: the caption, the record's fields, and the plotted rows as CSV bytes."""

    caption: str
    fields: Mapping[str, Any]
    rows_csv: bytes


def _cell(value: Any, column: str) -> str:
    """One value as text, the same from pandas and polars and on every machine."""
    from sdvplot._placement import _missing

    if type(value).__module__ == "numpy" and hasattr(value, "item"):
        value = value.item()
    if isinstance(value, (list, tuple, dict, set, bytes)) or hasattr(value, "to_list"):
        raise TypeError(f"column {column!r} holds {type(value).__name__} values; a record keeps plain values only")
    if _missing(value):
        return ""
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (str, bool, int, Decimal, timedelta)):
        return str(value)
    raise TypeError(f"column {column!r} holds {type(value).__name__} values; a record keeps plain values only")


def _rows_csv(data: Any) -> tuple[bytes, int, list[str]]:
    """``data`` as CSV bytes, its row count and its column names."""
    import narwhals as nw

    try:
        frame = nw.from_native(data, eager_only=True)
    except TypeError as e:
        raise TypeError(f"data must be a pandas or polars DataFrame, got {type(data).__name__}") from e
    columns = [str(c) for c in frame.columns]
    if not columns or not len(frame):
        raise ValueError("data has no rows: pass the rows the figure plots")
    cells = [[_cell(v, c) for v in frame.get_column(c).to_list()] for c in frame.columns]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(zip(*cells, strict=True))
    return out.getvalue().encode("utf-8"), len(frame), columns


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string, got {value!r}")
    return value.strip()


def _versions() -> dict[str, str]:
    """The installed versions of the packages a SportsDataverse figure rests on."""
    from sdvplot import __version__

    out = {"sdvplot": __version__}
    with contextlib.suppress(PackageNotFoundError):
        out["sportsdataverse"] = version("sportsdataverse")
    return out


def figure_record(
    data: Any, *, source: str | Sequence[str], scope: str, metric: str, uncertainty: str | None = None
) -> FigureRecord:
    """Describe the rows a figure plots, and write its caption from the same facts.

    Pass the frame you hand to the plotting library, after every filter and aggregation, so the row count and the
    fingerprint are those of the figure itself. Put ``.caption`` on the chart, then save both with ``save_figure``. A
    figure with no uncertainty says so in its caption.

    Args:
        data: The rows plotted: a pandas or polars DataFrame of plain values (numbers, text, dates, booleans).
        source: Where the rows come from, best as the loader call that got them
            (``"load_nfl_pbp(seasons=[2025])"``); several as a list.
        scope: What was kept, in words: league, seasons and filters (``"NFL 2025, at least 200 dropbacks"``).
        metric: What the figure shows (``"EPA per dropback"``).
        uncertainty: The uncertainty drawn (``"95% bootstrap interval"``), or None when the figure shows none.

    Returns:
        FigureRecord: ``caption`` (str), ``fields`` (what the JSON record holds) and ``rows_csv`` (the rows as CSV
        bytes, whose SHA-256 is ``fields["rows_sha256"]``).

    Raises:
        TypeError: If ``data`` is not a data frame, or a column holds lists, structs or other nested values.
        ValueError: If ``data`` has no rows, or ``source``, ``scope``, ``metric`` or ``uncertainty`` is blank.

    Example:
        ::

            import polars as pl
            import sdvplot

            plotted = pl.DataFrame({"team": ["KC", "BUF"], "epa": [0.11, 0.17]})
            record = sdvplot.figure_record(
                plotted, source="load_nfl_pbp(seasons=[2025])", scope="NFL 2025", metric="EPA per play"
            )
            record.caption
            # 'EPA per play. NFL 2025. n = 2. Uncertainty: none shown. Source: load_nfl_pbp(seasons=[2025])'

    See Also:
        sdvplot.save_figure: save the chart with its record ;
        sdvplot.check_figure: check a saved chart against its record
    """
    sources = [_text(s, "source") for s in ([source] if isinstance(source, str) else source)]
    if not sources:
        raise ValueError("source must name at least one source")
    scope, metric = _text(scope, "scope"), _text(metric, "metric")
    shown = None if uncertainty is None else _text(uncertainty, "uncertainty")
    rows, n, columns = _rows_csv(data)
    fields = {
        "source": sources,
        "scope": scope,
        "metric": metric,
        "uncertainty": shown,
        "n": n,
        "columns": columns,
        "rows_sha256": hashlib.sha256(rows).hexdigest(),
        "versions": _versions(),
    }
    parts = [metric, scope, f"n = {n:,}", f"Uncertainty: {shown or _NO_UNCERTAINTY}", f"Source: {'; '.join(sources)}"]
    return FigureRecord(caption=". ".join(p.rstrip(".") for p in parts), fields=fields, rows_csv=rows)


def _saver(fig: Any) -> Callable[..., Any]:
    """The function that writes ``fig`` to a path: the library's own, or ``fig`` itself when it is a function."""
    if hasattr(fig, "savefig"):  # a matplotlib Figure, a seaborn grid
        return fig.savefig
    if hasattr(getattr(fig, "figure", None), "savefig"):  # a matplotlib Axes
        return fig.figure.savefig
    if hasattr(fig, "write_image") and hasattr(fig, "write_html"):  # Plotly

        def write(path: Path, **kwargs: Any) -> None:
            (fig.write_html if path.suffix.lower() in (".html", ".htm") else fig.write_image)(path, **kwargs)

        return write
    for name in ("gtsave", "save"):  # great_tables; plotnine and Altair
        if callable(getattr(fig, name, None)):
            return getattr(fig, name)
    if callable(fig):
        return fig
    raise UnsupportedTargetError(
        f"save_figure cannot save a {type(fig).__name__}: pass a function that takes the path and writes the file"
    )


def _stem(path: Path) -> str:
    name = path.name
    return name[: -len(RECORD_SUFFIX)] if name.endswith(RECORD_SUFFIX) else path.stem


def _read_record(path: Path) -> dict[str, Any] | None:
    """The record at ``path``; None when there is none or it is not one."""
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) and record.get("format") == FORMAT else None


def save_figure(
    fig: Any,
    path: str | Path,
    record: FigureRecord,
    *,
    formats: str | Sequence[str] = (),
    rows: bool = True,
    **kwargs: Any,
) -> Path:
    """Save a figure with its record beside it, so anyone can see later what it plots.

    ``chart.png`` gets ``chart.fig.json`` (the record) and ``chart.rows.csv`` (the rows plotted). When a rebuild
    gives the same image and rows, the record keeps its date and git sees no change. A matplotlib PDF or SVG differs at
    every save unless you fix its date (and an SVG's ``svg.hashsalt``), so its record does too.

    Args:
        fig: A matplotlib Figure or Axes, seaborn grid, plotnine, Plotly, Altair or great_tables object, or a function
            that takes a path and writes the file.
        path: Where to save the image; its suffix is the format. The folder is made when it is missing.
        record: What ``figure_record`` returned for the rows plotted.
        formats: More formats to save beside ``path``, such as ``["pdf"]``.
        rows: Also write the rows. Pass False for data you may not share: the record then keeps their fingerprint
            only, and a ``.rows.csv`` beside the image is removed.
        **kwargs: Passed to the library's own save function (``dpi=300``).

    Returns:
        Path: The record's path.

    Raises:
        TypeError: If ``record`` is not what ``figure_record`` returns.
        ValueError: If ``path`` has no suffix, or an image would take the name of the record or the rows file.
        UnsupportedTargetError: (a TypeError) If ``fig`` is an object sdvplot does not know how to save.

    Example:
        ::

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

    See Also:
        sdvplot.figure_record: describe the rows a figure plots ;
        sdvplot.check_figure: check a saved figure against its record
    """
    if not isinstance(record, FigureRecord):
        raise TypeError(f"record must be what figure_record() returns, got {type(record).__name__}")
    path = Path(path)
    if not path.suffix or path.name.endswith(RECORD_SUFFIX):
        raise ValueError(f"path must name an image, such as {_stem(path)}.png, not {path.name}")
    save = _saver(fig)
    path.parent.mkdir(parents=True, exist_ok=True)
    stem = _stem(path)
    images = [path] + [
        path.with_name(f"{stem}.{f.lstrip('.')}") for f in ([formats] if isinstance(formats, str) else formats)
    ]
    images = list(dict.fromkeys(images))
    record_path, rows_path = path.with_name(stem + RECORD_SUFFIX), path.with_name(stem + ROWS_SUFFIX)
    taken = [i.name for i in images if i.name.lower() in (record_path.name.lower(), rows_path.name.lower())]
    if taken:
        raise ValueError(
            f"{taken[0]} is the name of the figure's record or rows file: save the image as another format"
        )
    for image in images:
        save(image, **kwargs)

    old = _read_record(record_path) or {}
    if rows:
        rows_path.write_bytes(record.rows_csv)
    else:  # by its name, not by what the old record says: that record may be gone or damaged
        rows_path.unlink(missing_ok=True)
    new = {
        "format": FORMAT,
        "created": date.today().isoformat(),
        "caption": record.caption,
        **record.fields,
        "rows_file": rows_path.name if rows else None,
        "images": [{"file": i.name, "sha256": hashlib.sha256(i.read_bytes()).hexdigest()} for i in images],
    }
    if {**old, "created": None} == {**new, "created": None}:
        new["created"] = old.get("created") or new["created"]
    record_path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return record_path


def _check_file(folder: Path, name: Any, sha256: Any, what: str) -> list[str]:
    """What is wrong with one file a record names."""
    if not isinstance(name, str) or Path(name).name != name or "\\" in name or "\0" in name:
        return [f"the record names its {what} {name!r}, which is not a file name"]
    try:
        content = (folder / name).read_bytes()
    except OSError:
        return [f"{name} is missing"]
    return [] if hashlib.sha256(content).hexdigest() == sha256 else [f"{name} is not the {what} that was recorded"]


def check_figure(path: str | Path, data: Any = None) -> list[str]:
    """Check a saved figure against its record, and against the rows a rebuild gives.

    Args:
        path: The image, or its ``.fig.json`` record.
        data: The rows as they come out today, to see whether the figure is out of date; None checks the files only.
            Row order and column order count.

    Returns:
        list[str]: One line per problem: a missing record, image or rows file, an image or rows file that is not the
        one recorded, or ``data`` that differs from the rows plotted. Empty when all is well.

    Raises:
        TypeError: If ``data`` is not a data frame, or a column holds nested values.
        ValueError: If ``data`` has no rows.

    Example:
        ::

            import sdvplot

            sdvplot.check_figure("figures/epa.png")   # [] when the files match, else ['epa.fig.json is missing ...']

    See Also:
        sdvplot.figure_record: describe the rows a figure plots ;
        sdvplot.save_figure: save the chart with its record
    """
    path = Path(path)
    record_path = path.with_name(_stem(path) + RECORD_SUFFIX)
    record = _read_record(record_path)
    if record is None:
        return [f"{record_path.name} is missing or is not a {FORMAT} record"]
    found: list[str] = []
    listed: Any = record.get("images")
    if not isinstance(listed, list):
        listed = []
    images = [i for i in listed if isinstance(i, dict)]
    if not images or len(images) != len(listed):
        found.append(f"{record_path.name} does not list its images as it should")
    if path != record_path and path.name not in [i.get("file") for i in images]:
        found.append(f"{path.name} is not an image the record names")
    for image in images:
        found += _check_file(path.parent, image.get("file"), image.get("sha256"), "image")
    if record.get("rows_file") is not None:
        found += _check_file(path.parent, record["rows_file"], record.get("rows_sha256"), "rows file")
    if data is not None:
        rows, n, _ = _rows_csv(data)
        if hashlib.sha256(rows).hexdigest() != record.get("rows_sha256"):
            found.append(f"data is not the rows the figure plots ({record.get('n')} rows recorded, {n} now)")
    return found
