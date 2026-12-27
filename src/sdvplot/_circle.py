"""Round headshots: a photo clipped to a circle, over a tinted disc and inside a ring when a color is given.

The framing is sdvplotR's and sdvplot-js's (``clip = "circle"``): the photo is 1.15 circles tall with its top just above
the circle's, so the head fills the circle and its edge cuts the shoulders. The image adapters draw the round picture;
the web adapters embed it as a data URI, because a chart library's image mark cannot clip one it links.
"""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sdvplot._errors import InputError
from sdvplot._normalize import _is_na
from sdvplot._resolve import _scalar, _unpack

if TYPE_CHECKING:
    from PIL import Image

CLIPS: tuple[str, ...] = ("none", "circle")
MIN_PX, MAX_PX = 240, 480  # the round picture's side: the photo's own detail, within these
_PHOTO = 1.15  # the photo's height, and
_ABOVE = 0.025  # how far its top sits above the circle's, in circles
_TINT = 0.35  # the disc: the ring's color at this strength over white
_SUPERSAMPLE = 4  # the circle's edges are drawn this much larger, then averaged down, so they are smooth


@dataclass(frozen=True)
class Circle:
    """How one headshot is clipped: the ring's color (None draws the photo alone) and its width, in circles."""

    ring: str | None
    ring_width: float


def check_clip(clip: Any) -> str:
    """``clip``, or InputError unless it is one of CLIPS."""
    if clip not in CLIPS:
        raise InputError(f"clip must be one of {list(CLIPS)}, got {clip!r}")
    return str(clip)


def _color(value: Any) -> str | None:
    from PIL import ImageColor

    if _is_na(value) or (isinstance(value, float) and math.isnan(value)):
        return None
    try:
        ImageColor.getrgb(value)
    except (AttributeError, TypeError, ValueError):
        raise InputError(f"ring must be a hex or CSS color name, or one per player, got {value!r}") from None
    return str(value)


def circles(clip: Any, ring: Any, ring_width: Any, n: int) -> list[Circle | None]:
    """The Circle of each of ``n`` points (all None for ``clip="none"``), or InputError for a bad argument."""
    real = isinstance(ring_width, numbers.Real) and not isinstance(ring_width, bool)
    if not real or not math.isfinite(ring_width) or not 0 <= ring_width < 0.5:
        raise InputError(f"ring_width is a fraction of the circle's diameter in [0, 0.5), got {ring_width!r}")
    if check_clip(clip) == "none":
        if ring is not None:
            raise InputError('ring draws a ring around a round headshot: pass clip="circle" with it')
        return [None] * n
    one, ring = _scalar(ring)
    if one or _is_na(ring):
        return [Circle(_color(ring), float(ring_width))] * n
    try:
        colors, _ = _unpack(ring)
    except TypeError:
        raise InputError(f"ring must be a color, or one per player, got {type(ring).__name__}") from None
    if len(colors) != n:
        raise InputError(f"ring has {len(colors)} colors but there are {n} players")
    return [Circle(_color(c), float(ring_width)) for c in colors]


def _disc(px: int, radius: float) -> Image.Image:
    """An antialiased mask: white inside ``radius`` of the centre of a ``px`` square."""
    from PIL import Image, ImageDraw

    s = _SUPERSAMPLE
    mask = Image.new("L", (px * s, px * s), 0)
    lo, hi = (px / 2 - radius) * s, (px / 2 + radius) * s - 1
    if hi >= lo:  # a radius under half a supersampled pixel covers nothing
        ImageDraw.Draw(mask).ellipse((lo, lo, hi, hi), fill=255)
    return mask.resize((px, px), Image.Resampling.BOX)


def round_image(photo: Image.Image, circle: Circle) -> Image.Image:
    """``photo`` clipped to ``circle``, as a square RGBA image that is clear outside the circle."""
    from PIL import Image, ImageChops, ImageColor

    px = min(MAX_PX, max(MIN_PX, round(photo.height / _PHOTO)))
    tall = round(_PHOTO * px)
    face = photo.convert("RGBA").resize((max(1, round(photo.width * tall / photo.height)), tall),
                                        Image.Resampling.LANCZOS)  # fmt: skip
    placed = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    placed.paste(face, ((px - face.width) // 2, -round(_ABOVE * px)))
    edge = _disc(px, px / 2)
    if circle.ring is None:
        placed.putalpha(ImageChops.multiply(placed.getchannel("A"), edge))
        return placed
    rgb = ImageColor.getrgb(circle.ring)[:3]
    out = Image.new("RGBA", (px, px), (*(round(255 - _TINT * (255 - c)) for c in rgb), 255))
    out.alpha_composite(placed)
    if circle.ring_width > 0:
        inside = _disc(px, px / 2 - circle.ring_width * px)
        out = Image.composite(out, Image.new("RGBA", (px, px), (*rgb, 255)), inside)
    out.putalpha(edge)
    return out
