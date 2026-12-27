"""Draw OCR boxes and the detected fields on the receipt image.

The annotated PNG shows:
* every OCR line box (gray),
* the merchant, date and total lines in colour, with a label,
* a side panel listing the extracted fields (Arabic drawn correctly when an
  Arabic-capable font is available).

The sidecar engine has no boxes, so only the side panel is drawn for it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .schemas import ScanResult
from .text_render import ArabicTextRenderer

# BGR colours
COLOURS = {"merchant": (200, 120, 0), "date": (0, 150, 0), "total": (0, 0, 220), "line": (170, 170, 170)}
PANEL_WIDTH = 520


def _find_font() -> Optional[str]:
    """Use the synthetic package's font finder if available (it searches all OSes)."""
    try:
        from synthetic.fonts import find_any_font

        font = find_any_font()
        return str(font) if font else None
    except Exception:
        return None


def _panel_lines(result: ScanResult) -> list[tuple[str, tuple[int, int, int]]]:
    fields = result.fields
    total = f"{fields.total.value:.2f} {fields.currency.value}" if fields.total.value is not None else "-"
    lines = [
        (f"Status: {result.status}   Language: {result.language}", (0, 0, 0)),
        (f"Engine: {result.ocr.engine} ({result.ocr.variant})", (0, 0, 0)),
        ("", (0, 0, 0)),
        (f"Merchant: {fields.merchant.value or '-'}  [{fields.merchant.confidence:.2f}]", COLOURS["merchant"]),
        (f"Date: {fields.date.value or '-'} {fields.date.time or ''}  [{fields.date.confidence:.2f}]", COLOURS["date"]),
        (f"Total: {total}  [{fields.total.confidence:.2f}]", COLOURS["total"]),
        (f"Category: {fields.category.value}", (0, 0, 0)),
        (f"Items: {len(result.items)}   Consistency: {result.consistency.status}", (0, 0, 0)),
        (f"Review required: {'yes' if result.review_required else 'no'}", (0, 0, 180) if result.review_required else (0, 120, 0)),
        ("", (0, 0, 0)),
    ]
    for item in result.items[:12]:
        lines.append((f"- {item.name[:24]}  {item.quantity:g} x {item.unit_price or 0:.2f} = {item.line_total or 0:.2f}", (60, 60, 60)))
    for reason in result.review_reasons[:6]:
        lines.append((f"! {reason.en[:58]}", (0, 0, 180)))
    return lines


def annotate(result: ScanResult, image: Optional[np.ndarray] = None) -> np.ndarray:
    """Return a BGR image with boxes and a field summary panel.

    Args:
        result: The scan result (its OCR boxes refer to ``result.debug_image``).
        image: Image to draw on; defaults to ``result.debug_image``.
    """
    base = image if image is not None else result.debug_image
    if base is None:
        base = np.full((800, 600), 255, dtype=np.uint8)
    canvas = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR) if base.ndim == 2 else base.copy()

    highlighted = {
        result.fields.merchant.line_index: "merchant",
        result.fields.date.line_index: "date",
        result.fields.total.line_index: "total",
    }
    for index, line in enumerate(result.ocr.lines):
        x1, y1, x2, y2 = (int(v) for v in line["bbox"])
        if x2 <= x1 or y2 <= y1:
            continue  # no box (sidecar engine)
        role = highlighted.get(index)
        colour = COLOURS[role] if role else COLOURS["line"]
        cv2.rectangle(canvas, (x1, y1), (x2, y2), colour, 3 if role else 1)
        if role:
            cv2.putText(canvas, role.upper(), (x1, max(15, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2, cv2.LINE_AA)

    # Side panel drawn with Pillow so Arabic merchant names render properly.
    height = max(canvas.shape[0], 700)
    panel = Image.new("RGB", (PANEL_WIDTH, height), (250, 250, 250))
    draw = ImageDraw.Draw(panel)
    renderer = ArabicTextRenderer(_find_font(), 18)
    y = 14
    for text, (b, g, r) in _panel_lines(result):
        if text:
            renderer.draw(draw, (12, y), text, (r, g, b))
        y += 26
        if y > height - 30:
            break
    panel_bgr = cv2.cvtColor(np.asarray(panel), cv2.COLOR_RGB2BGR)
    if canvas.shape[0] < height:
        pad = np.full((height - canvas.shape[0], canvas.shape[1], 3), 255, dtype=np.uint8)
        canvas = np.vstack([canvas, pad])
    return np.hstack([canvas, panel_bgr])


def save_annotated(result: ScanResult, out_path: Union[str, Path], image: Optional[np.ndarray] = None) -> Path:
    """Draw and save the annotated PNG. Works with non-ASCII paths on Windows."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    picture = annotate(result, image)
    ok, encoded = cv2.imencode(".png", picture)
    if not ok:
        raise RuntimeError("Could not encode annotated image")
    out_path.write_bytes(encoded.tobytes())
    return out_path
