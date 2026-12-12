"""Draw Arabic text correctly with Pillow.

Arabic letters change shape depending on their neighbours (initial, medial,
final, isolated) and are written right-to-left. Plain Pillow draws them as
disconnected letters in the wrong order ("reversed Arabic"). Two fixes:

1. ``arabic-reshaper`` + ``python-bidi`` (in requirements-core.txt): reshape
   the letters and reorder the string, then draw it with Pillow's BASIC layout.
2. Pillow built with libraqm: Pillow shapes and orders the text itself.

``ArabicTextRenderer`` picks whichever is available. If neither is, Arabic
cannot be drawn correctly and ``arabic_rendering_mode()`` returns ``"none"``.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from PIL import ImageDraw, ImageFont, features

from .text_normalize import has_arabic


@lru_cache(maxsize=1)
def arabic_rendering_mode() -> str:
    """``"reshaper_bidi"``, ``"raqm"`` or ``"none"``."""
    try:
        import arabic_reshaper  # type: ignore[import-not-found]  # noqa: F401
        from bidi.algorithm import get_display  # type: ignore[import-not-found]  # noqa: F401

        return "reshaper_bidi"
    except Exception:
        pass
    try:
        if features.check("raqm"):
            return "raqm"
    except Exception:
        pass
    return "none"


def shape_for_display(text: str) -> str:
    """Reshape + reorder Arabic for BASIC-layout drawing (no-op for Latin text)."""
    if not has_arabic(text) or arabic_rendering_mode() != "reshaper_bidi":
        return text
    import arabic_reshaper  # type: ignore[import-not-found]
    from bidi.algorithm import get_display  # type: ignore[import-not-found]

    return get_display(arabic_reshaper.reshape(text))


class ArabicTextRenderer:
    """A font plus the right Arabic handling for this machine."""

    def __init__(self, font_path: Optional[str], size: int) -> None:
        self.mode = arabic_rendering_mode()
        self.size = size
        if font_path is None:
            self.font = ImageFont.load_default()
            self.mode = "none"
            return
        # reshaper_bidi already reorders the text, so Pillow must NOT reorder it
        # again (BASIC layout). raqm mode lets Pillow do the shaping.
        layout = ImageFont.Layout.RAQM if self.mode == "raqm" else ImageFont.Layout.BASIC
        self.font = ImageFont.truetype(font_path, size, layout_engine=layout)

    def prepare(self, text: str) -> str:
        """Text as it should be passed to ``draw.text``."""
        if self.mode == "reshaper_bidi":
            return shape_for_display(text)
        return text

    def width(self, text: str) -> float:
        """Rendered width in pixels."""
        try:
            return float(self.font.getlength(self.prepare(text)))
        except Exception:
            box = self.font.getbbox(self.prepare(text))
            return float(box[2] - box[0])

    def draw(self, draw: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, fill: int | tuple[int, ...]) -> None:
        """Draw ``text`` with its left edge at ``xy``."""
        draw.text(xy, self.prepare(text), font=self.font, fill=fill)

    def draw_right(self, draw: ImageDraw.ImageDraw, right_x: float, y: float, text: str, fill: int | tuple[int, ...]) -> None:
        """Draw ``text`` so it ends at ``right_x`` (for right-aligned Arabic)."""
        self.draw(draw, (right_x - self.width(text), y), text, fill)

    def draw_center(self, draw: ImageDraw.ImageDraw, center_x: float, y: float, text: str, fill: int | tuple[int, ...]) -> None:
        """Draw ``text`` centred on ``center_x``."""
        self.draw(draw, (center_x - self.width(text) / 2.0, y), text, fill)
