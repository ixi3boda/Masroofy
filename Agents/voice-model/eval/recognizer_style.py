"""Rewrite the evaluation datasets the way a phone speech recognizer set to Egyptian Arabic (ar-EG) writes text.

Why: the app's main voice path is the phone's recognizer, whose accuracy we cannot measure without a phone or a
Google Cloud key. What we can check on a computer is the step after it: do the rules still extract the right
fields from text written in the recognizer's style? Expected fields stay the same, so any drop is the rules' fault.

Rewrites (Arabic and mixed sentences):
    * brand names in Latin letters -> the merchant's Arabic spelling from merchants.json ("Uber" -> "اوبر")
    * Western digits -> Arabic-Indic digits, without thousands separators, "." decimal -> "٫" ("1,500" -> "١٥٠٠")
    * punctuation removed
English sentences keep their words (an ar-EG recognizer's output for English speech cannot be predicted) but get
the same punctuation removal. Franco sentences ("dafa3t 100 fel uber") are left out: they only exist when typed.

Usage:
    python eval/recognizer_style.py                       # writes eval/dataset/recognizer_style/*.jsonl (git-ignored)
    python eval/evaluate.py --mode text --extractor rules --dataset eval/dataset/recognizer_style/phrases.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ("phrases", "challenge_unseen", "holdout_v2", "multi_expense")
ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
ARABIC_LETTER = re.compile(r"[؀-ۿ]")
PUNCTUATION = re.compile(r"[.,!?؟،:;\"'()]+(?=\s|$)|(?<=\s)[.,!?؟،:;\"'()]+|^[.,!?؟،:;\"'()]+")


def latin_to_arabic_aliases() -> list[tuple[re.Pattern[str], str]]:
    """Latin alias -> the merchant's Arabic spelling, longest first so "uber eats" wins over "uber".

    An ambiguous Latin alias (a normal word too, like "booking") maps to an ambiguous Arabic one when there is one,
    so the rewrite never turns a normal word into an unmistakable brand name.
    """
    data = json.loads((ROOT / "voice_expense" / "data" / "merchants.json").read_text(encoding="utf-8"))
    pairs = []
    for m in data["merchants"]:
        regular, ambiguous = m.get("aliases", []), m.get("ambiguous_aliases", [])
        arabic = next((a for a in regular + ambiguous if ARABIC_LETTER.search(a)), None)
        if not arabic:
            continue
        arabic_ambiguous = next((a for a in ambiguous if ARABIC_LETTER.search(a)), arabic)
        for alias in {m["name"], *regular}:
            if not ARABIC_LETTER.search(alias):
                pairs.append((alias, arabic))
        for alias in ambiguous:
            if not ARABIC_LETTER.search(alias):
                pairs.append((alias, arabic_ambiguous))
    pairs.sort(key=lambda p: -len(p[0]))
    return [(re.compile(rf"(?<![\w']){re.escape(a)}(?![\w'])", re.IGNORECASE), ar) for a, ar in pairs]


def _number(match: re.Match[str]) -> str:
    raw = match.group(0)
    if re.fullmatch(r"\d{1,3}([,.]\d{3})+", raw):  # thousands separators: "1,500" / "1.500"
        raw = re.sub(r"[,.]", "", raw)
    return raw.replace(".", "٫").replace(",", "٫").translate(ARABIC_DIGITS)


def rewrite(text: str, lang_group: str, aliases: list[tuple[re.Pattern[str], str]]) -> str:
    if lang_group in ("ar", "mixed"):
        for pattern, arabic in aliases:
            text = pattern.sub(arabic, text)
        text = re.sub(r"\d+(?:[.,]\d+)*", _number, text)
    text = PUNCTUATION.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "eval" / "dataset" / "recognizer_style"))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    aliases = latin_to_arabic_aliases()
    for name in DATASETS:
        src = ROOT / "eval" / "dataset" / f"{name}.jsonl"
        if not src.is_file():
            continue
        rows, changed = [], 0
        for line in src.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("lang_group") == "franco":
                continue
            new = rewrite(row["text"], row.get("lang_group", "ar"), aliases)
            changed += new != row["text"]
            rows.append({**row, "original_text": row["text"], "text": new})
        (out / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(f"{name}: {len(rows)} sentences, {changed} rewritten -> {out / (name + '.jsonl')}")


if __name__ == "__main__":
    main()
