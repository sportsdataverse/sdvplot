"""Helpers for the great_tables cell tests: build the same data in pandas or polars, read rendered body cells."""

import re

import pandas as pd
import polars as pl
from great_tables._data_color.palettes import GradientPalette

TD = re.compile(r'<td (?:style="([^"]*)" )?class="gt_row[^"]*"[^>]*>(.*?)</td>', re.S)
STUB = re.compile(r'<th (?:style="([^"]*)" )?class="gt_row[^"]*gt_stub[^"]*"[^>]*>(.*?)</th>', re.S)

# great_tables >= 1.1 ties body cells to their headings for screen readers: headers= on each <td>, scope="row" and an id
# on each stub <th>, scope="colgroup" and an id on each row-group heading
A11Y = re.compile(r' (?:headers="[^"]*"|scope="(?:row|colgroup)" id="[^"]*")')
# great_tables >= 1.3 follows each literal text and border color with its dark-mode blend, `color: #X; color:
# light-dark(#X, color-mix(...));` (inert in its default light mode, where light-dark() picks #X)
DARK = re.compile(
    r" ?(?<![\w-])(?:border-(?:top|right|bottom|left)-)?color: light-dark\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\);"
)
# ... and gives a cell filled with style.fill() and no text color of its own the table's ink for that fill, first in
# its inline style (not inert: it sets the text color; stripped so a test compares the styles sdvplot wrote)
FILL_INK = re.compile(r'(?<=style=")color: (?:light-dark\(currentcolor, )?var\(--_gt-text-(?:dark|light)\)\)?; ?')
# ... and writes its options as CSS custom properties, `--gt-table-background-color: #X;` read through `var()`
CUSTOM = re.compile(r"(?<![\w-])(--[\w-]+):\s*([^;{}]*);")


FUNC = re.compile(r"(?<![\w-])(var|light-dark)\(")


def _resolve_vars(text, declared):
    """``text`` with each ``var(--name, fallback)`` replaced by the value the table declares for it, else its
    fallback, and each ``light-dark(light, dark)`` by its light value, recursively."""
    out, i = [], 0
    while m := FUNC.search(text, i):
        k, depth, comma = m.end(), 1, None
        while depth:
            c = text[k]
            depth += {"(": 1, ")": -1}.get(c, 0)
            comma = k if c == "," and depth == 1 and comma is None else comma
            k += 1
        first, rest = (text[m.end() : comma], text[comma + 1 : k - 1]) if comma else (text[m.end() : k - 1], "")
        value = declared.get(first.strip(), rest.strip()) if m.group(1) == "var" else first.strip()
        out += [text[i : m.start()], _resolve_vars(value, declared)]
        i = k
    return "".join(out) + text[i:]


def normalize(html):
    """great_tables' HTML as a test can match it on any version: without the ``A11Y`` attributes, the ``FILL_INK``
    colors or the ``DARK`` blends, and with every ``var()`` resolved (one table per page; light mode)."""
    html = DARK.sub("", FILL_INK.sub("", A11Y.sub("", html)))
    return _resolve_vars(html, dict(CUSTOM.findall(html))) if "--gt-" in html else html


def raw_html(gt, **kwargs):
    """``gt.as_raw_html(**kwargs)``, ``normalize``-d."""
    return normalize(gt.as_raw_html(**kwargs))


def ramp(a, b, t):
    """The color ``t`` of the way from ``a`` to ``b`` on great_tables' ``data_color`` gradient, which sdvplot's ramps
    follow: sRGB before great_tables 1.1, CIELAB (R's ``scales::col_numeric``) from 1.1. ``test_gt_cells_colors`` pins
    both against literal colors."""
    return GradientPalette([a, b])([t])[0]


def frame(lib, data):
    """``data`` as a polars frame, or a pandas frame with a non-default index (positions must not use labels)."""
    if lib == "pandas":
        n = len(next(iter(data.values())))
        return pd.DataFrame(data, index=[10 * (i + 1) for i in range(n)])
    return pl.DataFrame(data, strict=False)


def body_rows(gt, pattern=TD):
    """One list per rendered body row of ``(style, text)`` for each body cell (``STUB`` reads the stub instead)."""
    html = raw_html(gt)
    body = html[html.index("<tbody") : html.index("</tbody>")]
    rows = [pattern.findall(tr) for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S)]
    return [r for r in rows if r]
