"""Find fonts that can draw Arabic (and a monospace font for the thermal look).

Search order for the Arabic-capable font:
1. The ``RECEIPT_FONT_PATH`` environment variable.
2. Noto Naskh Arabic, Noto Sans Arabic, DejaVu Sans, Arial, Tahoma, Amiri
   in the usual font folders of Linux, Windows and macOS.

A font only counts if it really has Arabic glyphs: we draw a few Arabic
letters and compare them with the "missing glyph" box.
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ARABIC_FONT_NAMES = [
    "NotoNaskhArabic-Regular", "NotoNaskhArabic", "NotoSansArabic-Regular", "NotoSansArabic",
    "DejaVuSans", "arial", "Arial", "tahoma", "Tahoma", "Amiri-Regular", "Amiri",
]
# Liberation Mono first: its plain zero is closer to receipt-printer fonts
# than DejaVu Sans Mono's dotted zero (which blur turns into a 6 or 8).
MONO_FONT_NAMES = [
    "LiberationMono-Regular", "DejaVuSansMono", "NotoSansMono-Regular", "cour", "Courier New",
    "consola", "Menlo", "Monaco",
]
FONT_INSTALL_HELP = (
    "No Arabic-capable font found, so only English synthetic receipts will be generated. "
    "Fix: `sudo apt-get install -y fonts-noto-core fonts-dejavu-core` (Linux/Colab), "
    "or download 'Noto Naskh Arabic' from fonts.google.com and set RECEIPT_FONT_PATH=/path/to/font.ttf."
)


def font_directories() -> list[Path]:
    """Folders where fonts usually live on Linux, Windows and macOS."""
    home = Path.home()
    folders = [
        Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".fonts", home / ".local/share/fonts",
        Path("/Library/Fonts"), Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
        home / "Library/Fonts",
    ]
    windir = os.environ.get("WINDIR", r"C:\Windows")
    folders.append(Path(windir) / "Fonts")
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            folders.append(Path(local) / "Microsoft/Windows/Fonts")
    return [folder for folder in folders if folder.is_dir()]


@lru_cache(maxsize=1)
def _all_font_files() -> tuple[Path, ...]:
    """Every .ttf/.otf file in the font folders (searched once)."""
    files: list[Path] = []
    for folder in font_directories():
        try:
            for path in folder.rglob("*"):
                if path.suffix.lower() in (".ttf", ".otf") and path.is_file():
                    files.append(path)
        except (PermissionError, OSError):
            continue  # some system folders are not readable
    return tuple(files)


def _find_by_names(names: list[str]) -> list[Path]:
    """Font files whose file name (without extension) matches, in the given order."""
    files = _all_font_files()
    found: list[Path] = []
    for name in names:
        for path in files:
            if path.stem.lower() == name.lower() and path not in found:
                found.append(path)
    return found


def _render(font: ImageFont.FreeTypeFont, text: str) -> np.ndarray:
    image = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(image).text((8, 8), text, font=font, fill=255)
    return np.asarray(image)


@lru_cache(maxsize=32)
def font_supports_arabic(path: str) -> bool:
    """True if the font draws real glyphs for Arabic letters (not empty boxes)."""
    try:
        font = ImageFont.truetype(path, 28, layout_engine=ImageFont.Layout.BASIC)
    except Exception:
        return False
    missing = _render(font, "\ue000")  # a private-use char: drawn as the missing-glyph box
    for letter in "بجعمه":
        drawn = _render(font, letter)
        if not drawn.any() or np.array_equal(drawn, missing):
            return False
    return True


def find_arabic_font() -> Optional[Path]:
    """Path of an Arabic-capable TTF/OTF font, or None."""
    env_path = os.environ.get("RECEIPT_FONT_PATH", "").strip()
    if env_path and Path(env_path).is_file() and font_supports_arabic(env_path):
        return Path(env_path)
    for path in _find_by_names(ARABIC_FONT_NAMES):
        if font_supports_arabic(str(path)):
            return path
    return None


def find_mono_font() -> Optional[Path]:
    """A monospace font for the receipt-printer look (None if not found)."""
    found = _find_by_names(MONO_FONT_NAMES)
    return found[0] if found else None


def find_any_font() -> Optional[Path]:
    """Any usable TrueType font: Arabic-capable first, then monospace, then anything."""
    for candidate in (find_arabic_font(), find_mono_font()):
        if candidate is not None:
            return candidate
    files = _all_font_files()
    return files[0] if files else None
