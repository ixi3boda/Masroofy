"""Split one transcript that mentions several expenses into one piece per expense.

"دفعت 200 جنيه في كارفور و 50 جنيه في أوبر امبارح" -> two drafts:
    200 EGP Carrefour (yesterday)   and   50 EGP Uber (yesterday)

HOW (rules only, offline, ~1 ms per piece):
1. Candidate cut points are connector words ("و", "and", "وبعدين", "then", "كمان", ...),
   a verb that says money moved ("دفعت", "اشتريت", "اداني", "سلفت", ...: see type_words.py; also with "و"
   glued on: "ودفعت"; a subject just before it moves the cut: "وماما ادتني") and punctuation between tokens.
2. A connector between two parts of one number is not a cut point:
   "ألف و خمسمية", "100 جنيه و نص", "two hundred and fifty".
3. Each piece must have its OWN money amount; a piece without one (e.g. "اشتريت عيش"
   in "اشتريت عيش و جبنة بـ 45") is glued back onto its neighbour. A small count
   right before an item ("2 قهوة", "3 shirts") is a quantity, not an amount.
4. Fewer than two pieces with an amount -> the text is returned unchanged.

Shared context ("امبارح" said once at the end, one currency, one payment method)
is copied to the pieces that did not say it themselves; see `share_context`.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from .currency import find_currencies
from .normalize import Token, normalize_text, prefix_variants, tokenize
from .numbers import INCOME_VERBS, PAY_VERBS, find_numbers, is_number_word
from .rule_extractor import extract_rules

# Folded forms (see normalize.fold).
CONNECTORS = {
    "و", "and", "w", "then", "also", "plus", "ثم", "بعدين", "وبعدين", "كمان", "وكمان", "برضه", "وبرضه",
    "بعدها", "وبعدها", "وبعد", "كذلك", "وكذلك", "ba3dein", "kaman",
}
_PUNCT = re.compile(r"[,،.;؛!?\n]")
_VERBS = PAY_VERBS | INCOME_VERBS


def _verb_with_glued_and(fold: str) -> bool:
    """"ودفعت", "واشتريت": "and" written together with a paying verb."""
    return fold.startswith("و") and fold[1:] in _VERBS
_PRONOUNS = {"انا", "وانا", "احنا", "واحنا", "هو", "وهو", "هي", "وهي", "هما", "وهما"}


def _is_subject(tok: Token) -> bool:
    """A word before a verb that belongs to it: a pronoun, or a noun with "و" glued on ("وماما", "وصاحبي")."""
    if tok.fold in _PRONOUNS:
        return True
    return (tok.is_arabic and len(tok.fold) >= 4 and tok.fold.startswith("و") and not is_number_word(tok.fold)
            and tok.fold not in CONNECTORS and tok.fold[1:] not in _VERBS)


# A small count right before an item is a quantity ("2 قهوة", "3 shirts"), unless a preposition follows.
_QUANTITY_MAX = 10
_AFTER_AMOUNT_OK = {"على", "علي", "في", "ف", "من", "عند", "لل", "ل", "for", "on", "at", "in", "to", "from",
                    "f", "fi", "3la", "3ala", "men"}


def _is_numeric(tok: Token) -> bool:
    return tok.is_number or is_number_word(tok.fold)


def _cut_points(normalized: str, tokens: list[Token]) -> list[int]:
    """Token indices where a new piece may start."""
    currency_idx = {k for s in find_currencies(tokens) for k in range(s.start, s.end)}
    cuts: list[int] = []
    for i in range(1, len(tokens)):
        t = tokens[i]
        if _PUNCT.search(normalized[tokens[i - 1].end:t.start]):
            cuts.append(i)
            continue
        # A new paying verb starts a new expense: "... من Carrefour ودفعت Uber 50", "... دفعت 50 لأوبر".
        if t.fold in _VERBS or _verb_with_glued_and(t.fold):
            # The subject said before the verb starts the new phrase: "... وصاحبي رجعلي 100", "... وانا سلفته".
            if i >= 2 and _is_subject(tokens[i - 1]) and (not cuts or cuts[-1] != i - 1):
                cuts.append(i - 1)
            else:
                cuts.append(i)
            continue
        # "...بألف جنيه وجزمة من باتا بسبعمية": "و" glued to a noun right after "amount + currency" starts the
        # next item. Number words are excluded ("جنيه ونص" is one amount); a piece without its own amount is
        # glued back in split_expenses anyway.
        if ((i - 1) in currency_idx and len(t.fold) >= 3 and t.fold.startswith("و") and t.is_arabic
                and not is_number_word(t.fold) and t.fold not in CONNECTORS):
            cuts.append(i)
            continue
        if t.fold not in CONNECTORS or i == len(tokens) - 1:
            continue
        prev, nxt = tokens[i - 1], tokens[i + 1]
        # "ألف و خمسمية", "100 جنيه و نص", "two hundred and fifty": one number, not two expenses.
        if (_is_numeric(prev) or (i - 1) in currency_idx) and not nxt.is_number and is_number_word(nxt.fold):
            continue
        cuts.append(i)
    return cuts


def _strip_connector(piece: str) -> str:
    """Drop leading connectors and edge punctuation: "و 50 جنيه في أوبر،" -> "50 جنيه في أوبر"."""
    piece = piece.strip(" ,،.;؛!?\n")
    while True:
        toks = tokenize(piece)
        if len(toks) >= 2 and toks[-1].fold in CONNECTORS:  # "... for coffee then" -> "... for coffee"
            piece = piece[:toks[-1].start].strip(" ,،.;؛!?\n")
            continue
        if toks and (_verb_with_glued_and(toks[0].fold) or (_is_subject(toks[0]) and toks[0].fold.startswith("و"))):
            return piece[toks[0].start + 1:]  # "ودفعت Uber 50" -> "دفعت Uber 50", "وماما ادتني 200" -> "ماما ادتني 200"
        if len(toks) < 2 or toks[0].fold not in CONNECTORS:
            return piece
        piece = piece[toks[0].end:].strip(" ,،.;؛!?\n")


def _starts_with_connector(piece: str) -> bool:
    toks = tokenize(piece.strip(" ,،.;؛!?\n"))
    return bool(toks) and (toks[0].fold in CONNECTORS or _verb_with_glued_and(toks[0].fold))


def _has_own_amount(piece: str, now: datetime) -> bool:
    """True when the piece names a money amount (not just a quantity like "2 قهوة")."""
    text = _strip_connector(piece)
    res = extract_rules(text, now)
    amount = res.fields.get("amount")
    if amount is None:
        return False
    if amount > _QUANTITY_MAX or res.confidence.get("amount", 0) >= 0.85:
        return True
    tokens = tokenize(normalize_text(text))
    currency_idx = {k for s in find_currencies(tokens) for k in range(s.start, s.end)}
    for span in find_numbers(tokens):
        if span.value != amount:
            continue
        if span.end >= len(tokens) or span.end in currency_idx:
            return True
        nxt = tokens[span.end]
        if nxt.fold in _AFTER_AMOUNT_OK or any(p for p, _ in prefix_variants(nxt.fold) if p in ("ل", "لل", "ب", "بال")):
            return True
        return False  # "2 قهوة": a count of items
    return True


def split_expenses(text: str, now: datetime) -> list[str]:
    """Return one text piece per expense (the original text when there is only one)."""
    normalized = normalize_text(text or "")
    tokens = tokenize(normalized)
    if len(tokens) < 4:
        return [text]
    cuts = _cut_points(normalized, tokens)
    if not cuts:
        return [text]
    bounds = [0] + [tokens[i].start for i in cuts] + [len(normalized)]
    pieces = [normalized[a:b] for a, b in zip(bounds, bounds[1:]) if normalized[a:b].strip()]

    segments: list[str] = []
    pending = ""
    for k, piece in enumerate(pieces):
        if _has_own_amount(piece, now):
            segments.append(pending + piece)
            pending = ""
        elif segments and not pending and not (_starts_with_connector(piece) and k < len(pieces) - 1):
            segments[-1] += piece  # trailing context ("امبارح", "كاش") belongs to the expense before it
        else:
            # leading words without an amount ("اشتريت عيش" in "... و جبنة بـ 45"), or a piece that starts with
            # "and" ("..., and the internet bill, 300 pounds"): they introduce the NEXT expense
            pending += piece
    if len(segments) < 2:
        return [text]
    if pending:
        segments[-1] += pending
    return [_strip_connector(s) for s in segments]


def share_context(items: list[dict[str, Any]]) -> None:
    """Copy what was said once to the expenses that did not say it themselves (in place).

    Each item is {"fields", "confidence", "needs_review", "date_explicit", "currency_explicit"}.
    A value is shared only when exactly one distinct explicit value exists, so
    "50 امبارح و 30 النهارده" keeps two different dates.
    """
    def shared(field: str, explicit_key: str) -> Any:
        values = {repr(it["fields"][field]): it for it in items if it[explicit_key]}
        if len(values) != 1:
            return None
        return next(iter(values.values()))

    src = shared("date", "date_explicit")
    if src is not None:
        for it in items:
            if not it["date_explicit"]:
                it["fields"]["date"] = src["fields"]["date"]
                it["confidence"]["date"] = src["confidence"]["date"]
                if "date" in it["needs_review"] and "date" not in src["needs_review"]:
                    it["needs_review"].remove("date")
    src = shared("currency", "currency_explicit")
    if src is not None:
        for it in items:
            if not it["currency_explicit"]:
                it["fields"]["currency"] = src["fields"]["currency"]
                it["confidence"]["currency"] = src["confidence"]["currency"]
                if "currency" in it["needs_review"]:
                    it["needs_review"].remove("currency")
    paid = {it["fields"]["payment_method"] for it in items if it["fields"]["payment_method"] != "unknown"}
    if len(paid) == 1:
        method = paid.pop()
        conf = max(it["confidence"]["payment_method"] for it in items if it["fields"]["payment_method"] == method)
        for it in items:
            if it["fields"]["payment_method"] == "unknown":
                it["fields"]["payment_method"] = method
                it["confidence"]["payment_method"] = conf
