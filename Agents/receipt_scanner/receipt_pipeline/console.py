"""Show Arabic correctly in terminals that do not support right-to-left text.

Many terminals (VS Code's terminal, Windows Terminal, cmd, PowerShell) draw
each character in its own cell from left to right. Arabic is stored in
reading order (right-to-left), so it appears reversed and with broken letter
joining. For those terminals we convert Arabic to *visual* order with
``arabic-reshaper`` (picks the joined letter shapes) + ``python-bidi``
(reorders right-to-left runs) before printing.

This is ONLY for printing. JSON files and API responses always keep the
normal (logical) text, which editors, browsers and phones display correctly.

Control it with the environment variable ``RECEIPT_CONSOLE_RTL``:
    auto (default)  on for Windows and the VS Code terminal, off elsewhere
                    (macOS Terminal, Colab and most Linux terminals handle RTL)
    on              always convert
    off             never convert (use this if Arabic now looks reversed)
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from typing import Callable, Optional

from .text_normalize import has_arabic

INSTALL_HINT = "Tip: run `pip install arabic-reshaper python-bidi` to show Arabic correctly in this terminal."
_hint_shown = False


def rtl_enabled() -> bool:
    """Should Arabic be converted to visual order before printing?"""
    setting = os.environ.get("RECEIPT_CONSOLE_RTL", "auto").strip().lower()
    if setting in ("1", "on", "true", "yes"):
        return True
    if setting in ("0", "off", "false", "no"):
        return False
    if "google.colab" in sys.modules:
        return False  # Colab output cells are web pages: they handle RTL themselves
    return os.name == "nt" or os.environ.get("TERM_PROGRAM", "").lower() == "vscode"


@lru_cache(maxsize=1)
def _converter() -> Optional[Callable[[str], str]]:
    """Return a function that turns logical Arabic into visual order, or None."""
    try:
        import arabic_reshaper  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        from bidi.algorithm import get_display  # type: ignore[import-not-found]  # python-bidi 0.4 and 0.5+
    except ImportError:
        try:
            from bidi import get_display  # type: ignore[import-not-found,no-redef]  # python-bidi 0.5+
        except ImportError:
            return None

    def convert(text: str) -> str:
        return get_display(arabic_reshaper.reshape(text))

    return convert


def display(text: object) -> str:
    """Text ready for ``print``: Arabic in visual order when the terminal needs it."""
    global _hint_shown
    value = "" if text is None else str(text)
    if not value or not has_arabic(value) or not rtl_enabled():
        return value
    convert = _converter()
    if convert is None:
        if not _hint_shown:
            print(INSTALL_HINT)
            _hint_shown = True
        return value
    try:
        return convert(value)
    except Exception:
        return value  # never let display problems break the program


def wrap_display(text: str, width: int = 70) -> list[str]:
    """Split long text into lines of at most ``width`` characters, then convert each line.

    Converting AFTER splitting matters: if the terminal wrapped a converted
    right-to-left line itself, the end of the sentence would appear first.
    """
    words = str(text).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return [display(line) for line in lines] or [""]
