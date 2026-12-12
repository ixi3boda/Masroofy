"""Render realistic synthetic receipts (English, Arabic, mixed) with ground truth.

For each receipt ``<id>`` three files are written:

* ``<id>.png``  the (possibly degraded) receipt photo
* ``<id>.json`` the ground truth: merchant, date, total, items, ...
* ``<id>.txt``  the true text lines in reading order (used ONLY by the
  sidecar engine for offline tests)

Arabic is drawn correctly (shaped, right-to-left) using arabic-reshaper +
python-bidi, or Pillow's own libraqm support. If no Arabic-capable font is
found, only English receipts are generated and a one-line warning is printed.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw

from receipt_pipeline.text_render import ArabicTextRenderer, arabic_rendering_mode

from . import fonts
from .merchants_data import CASHIER_NAMES, ITEMS, KIND_TO_CATEGORY, MERCHANTS, ItemProfile, MerchantProfile
from .noise import NOISE_LEVELS, apply_noise

LANGUAGES = ("en", "ar", "mixed")
RECEIPT_WIDTH = 576  # pixels: the width of a common 80 mm thermal printer
MARGIN = 22
FONT_SIZE = 22
TITLE_SIZE = 34
DATE_RANGE_START = dt.date(2025, 1, 1)
DATE_RANGE_DAYS = 545  # up to 2026-06-29: always in the past

# Arabic-Indic digits with the Arabic decimal (٫) and thousands (٬) separators.
_ARABIC_DIGITS = str.maketrans("0123456789.,", "٠١٢٣٤٥٦٧٨٩٫٬")
_AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
_warned_no_arabic = False

LABELS = {
    "en": {
        "branch": "Branch: {}", "tel": "Tel: {}", "tax": "Tax Reg No: {}", "invoice": "Invoice No: {}",
        "date": "Date: {}", "time": "Time: {}", "cashier": "Cashier: {}",
        "columns": "Item          Qty  Price   Total",
        "subtotal": "Subtotal", "discount": "Discount", "service": "Service 12%", "vat": "VAT 14%",
        "total": "TOTAL", "cash": "Cash", "change": "Change", "card": "Visa ****{}",
        "footer": "Thank you for your visit", "currency": "EGP",
    },
    "ar": {
        "branch": "فرع: {}", "tel": "تليفون: {}", "tax": "رقم التسجيل الضريبي: {}", "invoice": "رقم الفاتورة: {}",
        "date": "التاريخ: {}", "time": "الوقت: {}", "cashier": "الكاشير: {}",
        "columns": "الصنف    الكمية    السعر    الإجمالي",
        "subtotal": "المجموع", "discount": "خصم", "service": "خدمة 12%", "vat": "ضريبة القيمة المضافة 14%",
        "total": "الإجمالي", "cash": "نقدي", "change": "الباقي", "card": "فيزا ****{}",
        "footer": "شكرا\u064b لزيارتكم", "currency": "ج.م",
    },
}


@dataclass
class Line:
    """One printed line: what to draw and what the true text is."""

    kind: str  # title | center | pair | item | rule
    text: str = ""  # logical text for the .txt sidecar ("" = not written)
    left: str = ""
    right: str = ""
    middle: str = ""
    rtl: bool = False
    big: bool = False


@dataclass
class GeneratedReceipt:
    """Paths and ground truth of one generated receipt."""

    receipt_id: str
    image_path: Path
    json_path: Path
    txt_path: Path
    truth: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def arabic_available() -> bool:
    """True if Arabic receipts can be rendered correctly on this machine."""
    return fonts.find_arabic_font() is not None and arabic_rendering_mode() != "none"


def _money(value: float, arabic_digits: bool) -> str:
    text = f"{value:,.2f}" if value >= 1000 else f"{value:.2f}"
    return text.translate(_ARABIC_DIGITS) if arabic_digits else text


def _digits(text: str, arabic_digits: bool) -> str:
    return text.translate(_ARABIC_DIGITS) if arabic_digits else text


def _round_price(value: float) -> float:
    """Shops price in 0.25 / 0.50 steps."""
    return round(round(value * 4) / 4.0, 2)


def _format_date(date: dt.date, time_text: str, language: str, rng: np.random.Generator, arabic_digits: bool) -> str:
    """A date string in one of the formats Egyptian receipts use (always day-first when numeric)."""
    if language == "ar":
        options = ["%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "ar_text"]
    else:
        options = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%Y-%m-%d", "%d %b %Y", "%B %d, %Y"]
    choice = options[int(rng.integers(0, len(options)))]
    if choice == "ar_text":
        text = f"{date.day} {_AR_MONTHS[date.month - 1]} {date.year}"
    else:
        text = date.strftime(choice)
    return _digits(text, arabic_digits)


# ---------------------------------------------------------------------------
# Content generation
# ---------------------------------------------------------------------------
def _build_content(language: str, rng: np.random.Generator) -> tuple[list[Line], dict[str, Any]]:
    """Choose merchant, items and totals; return printable lines + ground truth."""
    merchant: MerchantProfile = MERCHANTS[int(rng.integers(0, len(MERCHANTS)))]
    category = KIND_TO_CATEGORY[merchant.kind]
    arabic_digits = language == "ar" and rng.random() < 0.35
    # mixed: Arabic labels with English items, or English labels with Arabic items.
    if language == "mixed":
        label_lang = "ar" if rng.random() < 0.5 else "en"
        item_lang = "en" if label_lang == "ar" else "ar"
    else:
        label_lang = item_lang = language
    labels = LABELS[label_lang]
    rtl = label_lang == "ar"
    item_rtl = item_lang == "ar"
    lines: list[Line] = []

    # ---- Header -------------------------------------------------------------
    if language == "en":
        names = [merchant.name_en]
    elif language == "ar":
        names = [merchant.name_ar]
    else:
        names = [merchant.name_ar, merchant.name_en] if rtl else [merchant.name_en, merchant.name_ar]
    for i, name in enumerate(names):
        lines.append(Line("title" if i == 0 else "center", text=name, middle=name, big=i == 0))
    branch = merchant.branch_ar if label_lang == "ar" else merchant.branch_en
    lines.append(Line("center", text=labels["branch"].format(branch), middle=labels["branch"].format(branch)))
    if rng.random() < 0.5:
        phone = f"0{int(rng.integers(2, 4))}-{int(rng.integers(2000000, 5999999))}"
    else:
        phone = f"01{int(rng.choice([0, 1, 2, 5]))}{int(rng.integers(10000000, 99999999))}"
    tel = labels["tel"].format(_digits(phone, arabic_digits))
    lines.append(Line("center", text=tel, middle=tel))
    tax_id = f"{int(rng.integers(100, 999))}-{int(rng.integers(100, 999))}-{int(rng.integers(100, 999))}"
    tax_line = labels["tax"].format(_digits(tax_id, arabic_digits))
    lines.append(Line("center", text=tax_line, middle=tax_line))
    lines.append(Line("rule"))

    invoice = labels["invoice"].format(_digits(f"{int(rng.integers(1000, 999999)):06d}", arabic_digits))
    lines.append(Line("pair", text=invoice, left=invoice, rtl=rtl))
    date = DATE_RANGE_START + dt.timedelta(days=int(rng.integers(0, DATE_RANGE_DAYS)))
    time_text = f"{int(rng.integers(8, 23)):02d}:{int(rng.integers(0, 60)):02d}"
    date_text = _format_date(date, time_text, label_lang, rng, arabic_digits)
    date_label = labels["date"].format(date_text)
    time_label = labels["time"].format(_digits(time_text, arabic_digits))
    lines.append(Line("pair", text=f"{date_label} {time_label}", left=date_label, right=time_label, rtl=rtl))
    if rng.random() < 0.6:
        cashier = CASHIER_NAMES[int(rng.integers(0, len(CASHIER_NAMES)))]
        cashier_line = labels["cashier"].format(cashier[1] if label_lang == "ar" else cashier[0])
        lines.append(Line("pair", text=cashier_line, left=cashier_line, rtl=rtl))
    lines.append(Line("rule"))
    lines.append(Line("pair", text=labels["columns"], left=labels["columns"], rtl=rtl))

    # ---- Items ----------------------------------------------------------------
    pool: list[ItemProfile] = ITEMS[merchant.kind]
    count = int(rng.integers(2, min(8, len(pool)) + 1))
    chosen = [pool[i] for i in rng.choice(len(pool), size=count, replace=False)]
    items_truth = []
    for profile in chosen:
        name = profile.name_ar if item_lang == "ar" else profile.name_en
        unit_price = _round_price(rng.uniform(profile.price_min, profile.price_max))
        if profile.unit == "kg":
            quantity = round(float(rng.integers(250, 2500)) / 1000.0, 3)
            qty_text = f"{quantity:.3f} " + ("كجم" if item_lang == "ar" else "kg")
        elif profile.unit == "liter":
            quantity = round(float(rng.integers(10, 41)), 2)
            qty_text = f"{quantity:.2f} " + ("لتر" if item_lang == "ar" else "L")
        else:
            quantity = float(rng.choice([1, 1, 1, 2, 2, 3]))
            qty_text = f"{int(quantity)}"
        line_total = round(quantity * unit_price, 2)
        middle = f"{_digits(qty_text, arabic_digits)} x {_money(unit_price, arabic_digits)}"
        total_text = _money(line_total, arabic_digits)
        lines.append(Line("item", text=f"{name} {middle} {total_text}", left=name, middle=middle, right=total_text, rtl=item_rtl))
        items_truth.append({"name": name, "quantity": quantity, "unit_price": unit_price, "line_total": line_total})
    lines.append(Line("rule"))

    # ---- Totals ------------------------------------------------------------------
    subtotal = round(sum(item["line_total"] for item in items_truth), 2)
    discount = 0.0
    service = 0.0
    if merchant.kind == "supermarket" and rng.random() < 0.4:
        discount = round(subtotal * float(rng.choice([0.05, 0.10])), 2)
    if merchant.kind == "restaurant" and rng.random() < 0.7:
        service = round((subtotal - discount) * 0.12, 2)
    vat = round((subtotal - discount + service) * 0.14, 2)
    total = round(subtotal - discount + service + vat, 2)
    currency_printed = rng.random() < 0.8

    def pair(label: str, value: float, with_currency: bool = False) -> None:
        amount = _money(value, arabic_digits)
        if with_currency:
            amount = f"{amount} {labels['currency']}"
        lines.append(Line("pair", text=f"{label} {amount}", left=label, right=amount, rtl=rtl, big=label == labels["total"]))

    pair(labels["subtotal"], subtotal)
    if discount:
        pair(labels["discount"], discount)
    if service:
        pair(labels["service"], service)
    pair(labels["vat"], vat)
    pair(labels["total"], total, with_currency=currency_printed)

    if rng.random() < 0.6:
        cash = float(math.ceil(total / 50.0) * 50)
        if cash - total < 0.01:
            cash += 50
        pair(labels["cash"], cash)
        pair(labels["change"], round(cash - total, 2))
    else:
        card = labels["card"].format(_digits(f"{int(rng.integers(1000, 9999))}", arabic_digits))
        lines.append(Line("pair", text=f"{card} {_money(total, arabic_digits)}", left=card,
                          right=_money(total, arabic_digits), rtl=rtl))
    lines.append(Line("rule"))
    footer = labels["footer"] if language != "mixed" else f"{LABELS['ar']['footer']} / Thank you"
    lines.append(Line("center", text=footer, middle=footer))

    truth = {
        "merchant": merchant.canonical or names[0],
        "merchant_aliases": sorted(set(names + ([merchant.canonical] if merchant.canonical else []))),
        "merchant_in_dictionary": merchant.canonical is not None,
        "date": date.isoformat(),
        "time": time_text,
        "total": total,
        "currency": "EGP",
        "currency_printed": currency_printed,
        "category": category,
        "items": items_truth,
        "subtotal": subtotal,
        "tax": vat,
        "service": service or None,
        "discount": discount or None,
        "arabic_digits": arabic_digits,
        "label_language": label_lang,
        "item_language": item_lang,
    }
    return lines, truth


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _render(lines: Sequence[Line], rng: np.random.Generator) -> np.ndarray:
    """Draw the lines on thermal-paper-coloured background; returns BGR."""
    arabic_path = fonts.find_arabic_font()
    mono_path = fonts.find_mono_font() or arabic_path or fonts.find_any_font()
    arabic_font = ArabicTextRenderer(str(arabic_path) if arabic_path else (str(mono_path) if mono_path else None), FONT_SIZE)
    latin_font = ArabicTextRenderer(str(mono_path) if mono_path else None, FONT_SIZE)
    arabic_title = ArabicTextRenderer(str(arabic_path) if arabic_path else (str(mono_path) if mono_path else None), TITLE_SIZE)
    latin_title = ArabicTextRenderer(str(mono_path) if mono_path else None, TITLE_SIZE)

    def font_for(text: str, big: bool) -> ArabicTextRenderer:
        from receipt_pipeline.text_normalize import has_arabic

        if has_arabic(text):
            return arabic_title if big else arabic_font
        return latin_title if big else latin_font

    line_height = int(FONT_SIZE * 1.6)
    title_height = int(TITLE_SIZE * 1.5)
    height = MARGIN * 2 + sum(title_height if line.big else line_height for line in lines) + 40
    paper_tone = int(rng.integers(238, 250))
    ink = int(rng.integers(20, 55))
    image = Image.new("L", (RECEIPT_WIDTH, height), paper_tone)
    draw = ImageDraw.Draw(image)
    left_x, right_x, center_x = MARGIN, RECEIPT_WIDTH - MARGIN, RECEIPT_WIDTH / 2
    y = MARGIN + 10
    for line in lines:
        if line.kind == "rule":
            dash_y = y + line_height // 2
            for x in range(left_x, right_x, 12):
                draw.line([(x, dash_y), (x + 6, dash_y)], fill=ink, width=2)
            y += line_height
            continue
        if line.kind in ("title", "center"):
            font = font_for(line.middle, line.big)
            font.draw_center(draw, center_x, y, line.middle, ink)
            y += title_height if line.kind == "title" else line_height
            continue
        if line.kind == "pair":
            big = line.big
            first_font = font_for(line.left, big)
            if line.rtl:
                first_font.draw_right(draw, right_x, y, line.left, ink)
                if line.right:
                    font_for(line.right, big).draw(draw, (left_x, y), line.right, ink)
            else:
                first_font.draw(draw, (left_x, y), line.left, ink)
                if line.right:
                    font_for(line.right, big).draw_right(draw, right_x, y, line.right, ink)
            y += title_height if big else line_height
            continue
        if line.kind == "item":
            name_font = font_for(line.left, False)
            mid_font = font_for(line.middle, False)
            total_font = font_for(line.right, False)
            if line.rtl:
                name_font.draw_right(draw, right_x, y, line.left, ink)
                mid_font.draw(draw, (left_x + 120, y), line.middle, ink)
                total_font.draw(draw, (left_x, y), line.right, ink)
            else:
                name_font.draw(draw, (left_x, y), line.left, ink)
                mid_font.draw_right(draw, right_x - 120, y, line.middle, ink)
                total_font.draw_right(draw, right_x, y, line.right, ink)
            y += line_height
    gray = np.asarray(image, dtype=np.uint8)
    # A little paper grain so even "clean" images are not perfectly flat.
    grain = rng.normal(0, 2.0, gray.shape)
    gray = np.clip(gray.astype(np.float32) + grain, 0, 255).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def generate_receipt(
    out_dir: Path,
    receipt_id: str,
    language: str = "en",
    noise_level: str = "clean",
    seed: int = 0,
) -> GeneratedReceipt:
    """Generate one receipt and write ``<id>.png``, ``<id>.json`` and ``<id>.txt``."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {LANGUAGES}")
    if noise_level not in NOISE_LEVELS:
        raise ValueError(f"noise_level must be one of {NOISE_LEVELS}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    lines, truth = _build_content(language, rng)
    clean = _render(lines, rng)
    degraded = apply_noise(clean, noise_level, seed + 7919)

    image_path = out_dir / f"{receipt_id}.png"
    json_path = out_dir / f"{receipt_id}.json"
    txt_path = out_dir / f"{receipt_id}.txt"
    cv2.imwrite(str(image_path), degraded)
    truth.update({
        "id": receipt_id,
        "language": language,
        "noise": noise_level,
        "seed": seed,
        "image": image_path.name,
        "arabic_rendering": arabic_rendering_mode() if language != "en" else "n/a",
    })
    json_path.write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_path.write_text("\n".join(line.text for line in lines if line.text) + "\n", encoding="utf-8")
    return GeneratedReceipt(receipt_id, image_path, json_path, txt_path, truth)


def generate_dataset(
    out_dir: Path,
    n: int,
    seed: int = 42,
    languages: Sequence[str] = LANGUAGES,
    noise_levels: Sequence[str] = NOISE_LEVELS,
) -> list[GeneratedReceipt]:
    """Generate ``n`` receipts, cycling evenly through language x noise combinations.

    If Arabic cannot be rendered on this machine, ``ar`` and ``mixed`` are
    dropped (with a one-line warning) and only English receipts are made.
    """
    global _warned_no_arabic
    languages = list(languages)
    if any(language != "en" for language in languages) and not arabic_available():
        if not _warned_no_arabic:
            print(f"WARNING: {fonts.FONT_INSTALL_HELP}")
            _warned_no_arabic = True
        languages = ["en"]
    combos = [(language, noise) for noise in noise_levels for language in languages]
    receipts = []
    for index in range(n):
        language, noise = combos[index % len(combos)]
        receipt_id = f"{index:03d}_{language}_{noise}"
        receipts.append(generate_receipt(Path(out_dir), receipt_id, language, noise, seed=seed * 1000 + index))
    return receipts
