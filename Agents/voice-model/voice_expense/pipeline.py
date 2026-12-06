"""The public entry points: `process_text` and `process_audio`.

WHY a thin pipeline module:
    The CLI, the REST API, the Gradio demo, the smoke test and the evaluation
    all call exactly these two functions, so they all behave the same way.
    Each stage is timed (asr, normalize, extract, total) because the project
    proposal asks us to report how long processing takes.

Nothing is saved here. The result is a *draft*; only `storage.save_confirmed`
(called after the user confirms) writes to the database.
"""
from __future__ import annotations

import os
import time
from datetime import datetime
from typing import Optional

from .asr import ASRResult, transcribe
from .config import Settings, get_settings, resolve_now
from .currency import find_currencies
from .extractor import FIELDS, ExtractionOutcome, extract
from .llm_extractor import LLMExtractor
from .multi import share_context, split_expenses
from .normalize import normalize_text, tokenize
from .schemas import ExpenseDraft, InputSource, Timings


def _make_draft(text: str, out: ExtractionOutcome, now: datetime, warnings: list[str],
                timings: Timings) -> ExpenseDraft:
    needs_review = list(out.needs_review)
    if not text.strip():
        needs_review = [f for f in FIELDS if f != "note"]
    f = out.fields
    return ExpenseDraft(
        transaction_type=f["transaction_type"],
        amount=f["amount"],
        currency=f["currency"],
        merchant=f["merchant"],
        category=f["category"],
        date=f["date"],
        time=f["time"],
        payment_method=f["payment_method"],
        note=f["note"],
        confidence={k: round(float(v), 2) for k, v in out.confidence.items()},
        needs_review=needs_review,
        language=out.language,  # type: ignore[arg-type]
        transcript=text,
        normalized_text=out.normalized_text,
        extraction_method=out.method,  # type: ignore[arg-type]
        warnings=warnings,
        timings_ms=timings,
        reference_time=now,
        category_candidates=out.category_candidates,
        field_sources=out.field_sources,
    )


def _share_context(pieces: list[str], outs: list[ExtractionOutcome]) -> None:
    """Apply multi.share_context to extraction outcomes (in place)."""
    items = []
    for piece, out in zip(pieces, outs):
        tokens = tokenize(normalize_text(piece))
        items.append({
            "fields": out.fields,
            "confidence": out.confidence,
            "needs_review": out.needs_review,
            "date_explicit": out.debug.get("date_source", "default") != "default" or out.field_sources.get("date") == "llm",
            "currency_explicit": bool(find_currencies(tokens)) or out.field_sources.get("currency") == "llm",
        })
    share_context(items)


def _build_draft(text: str, now: datetime, settings: Settings, mode: Optional[str],
                 llm: Optional[LLMExtractor], asr: Optional[ASRResult], t_start: float) -> ExpenseDraft:
    t0 = time.perf_counter()
    normalized = normalize_text(text)  # timed separately; extract() normalizes again internally (cheap)
    t_norm = (time.perf_counter() - t0) * 1000
    t1 = time.perf_counter()
    pieces = split_expenses(text, now) if settings.multi_expense and text.strip() else [text]
    outs = [extract(p, now, settings=settings, mode=mode, llm=llm) for p in pieces]
    if len(outs) > 1:
        _share_context(pieces, outs)
    t_extract = (time.perf_counter() - t1) * 1000
    base_warnings = list(asr.warnings if asr else []) + list(settings.warnings)
    total = (time.perf_counter() - t_start) * 1000
    timings = Timings(
        asr=round(asr.asr_ms, 1) if asr else 0.0,
        normalize=round(t_norm, 2),
        extract=round(t_extract, 2),
        total=round(total, 1),
        model_load=round(asr.model_load_ms, 1) if asr else 0.0,
    )
    items = [_make_draft(p, o, now, base_warnings + list(o.warnings), timings) for p, o in zip(pieces, outs)]
    top = items[0].model_copy(deep=True)
    top.transcript = text
    top.normalized_text = normalized
    top.expense_count = len(items)
    if len(items) > 1:
        top.warnings = list(dict.fromkeys(top.warnings + [
            f"{len(items)} expenses found in one recording; each one is in `items`. Review and confirm them one by one."
        ]))
    top.items = items
    return top


def _draft_score(draft: ExpenseDraft) -> tuple[int, int, float]:
    """Higher is better: every expense has an amount, then fewer fields to review, then more confidence."""
    items = draft.items or [draft]
    return (
        int(all(d.amount is not None for d in items)),
        -sum(len(d.needs_review) for d in items),
        sum(sum(d.confidence.values()) for d in items),
    )


def _pick_hypothesis(hypotheses: list[str], now: datetime, settings: Settings) -> int:
    """Index of the recognizer guess the rules understand best; the first (the recognizer's own pick) on a tie.

    Only the rules run here (about 1 ms per guess), so an LLM is never called once per guess.
    """
    scores = [_draft_score(_build_draft(h, now, settings, "rules", None, None, time.perf_counter()))
              for h in hypotheses]
    return max(range(len(hypotheses)), key=lambda i: (scores[i], -i))


def _flag_low_speech_confidence(draft: ExpenseDraft, speech_confidence: Optional[float],
                                settings: Settings) -> None:
    if speech_confidence is None or speech_confidence >= settings.speech_review_confidence:
        return
    note = f"The speech recognizer was unsure of what it heard (confidence {speech_confidence:.2f}). Check the amount."
    for d in [draft] + draft.items:
        if "amount" not in d.needs_review:
            d.needs_review.append("amount")
        d.warnings = list(dict.fromkeys(d.warnings + [note]))


def process_text(text: str, now: Optional[datetime | str] = None, extractor: Optional[str] = None,
                 settings: Optional[Settings] = None, llm: Optional[LLMExtractor] = None,
                 source: InputSource = "typed", alternatives: Optional[list[str]] = None,
                 speech_confidence: Optional[float] = None) -> ExpenseDraft:
    """Turn typed text, or text from the phone's speech recognizer, into an ExpenseDraft.

    now:               reference time for relative dates (default: current Cairo time)
    extractor:         "rules" | "llm" | "hybrid" (default: EXTRACTOR_MODE setting)
    source:            "typed" or "speech" (the phone's recognizer wrote `text`)
    alternatives:      the recognizer's other guesses, best first; the one the rules understand best is used
    speech_confidence: the recognizer's confidence in `text` (0..1); below SPEECH_REVIEW_CONFIDENCE the amount
                       is flagged for review
    """
    t_start = time.perf_counter()
    settings = settings or get_settings()
    ref = resolve_now(now, settings.timezone_name)
    text = text or ""
    hypotheses = list(dict.fromkeys(h for h in [text, *(alternatives or [])] if h.strip()))
    chosen = _pick_hypothesis(hypotheses, ref, settings) if len(hypotheses) > 1 else 0
    if chosen:
        text = hypotheses[chosen]
        speech_confidence = None  # the recognizer's confidence was for its first guess, not this one
    draft = _build_draft(text, ref, settings, extractor, llm, None, t_start)
    for d in [draft] + draft.items:
        d.input_source = source
    if chosen:
        note = f"Used the speech recognizer's guess #{chosen + 1}, which gave a more complete expense."
        for d in [draft] + draft.items:
            d.warnings = list(dict.fromkeys(d.warnings + [note]))
    _flag_low_speech_confidence(draft, speech_confidence, settings)
    return draft


def process_audio(path: str | os.PathLike[str], now: Optional[datetime | str] = None,
                  language: Optional[str] = None, extractor: Optional[str] = None,
                  asr_backend: Optional[str] = None, settings: Optional[Settings] = None,
                  llm: Optional[LLMExtractor] = None) -> ExpenseDraft:
    """Transcribe an audio file, then extract. Raises asr.AudioValidationError for bad files only."""
    t_start = time.perf_counter()
    settings = settings or get_settings()
    ref = resolve_now(now, settings.timezone_name)
    asr = transcribe(path, language=language, settings=settings, backend=asr_backend)
    draft = _build_draft(asr.text, ref, settings, extractor, llm, asr, t_start)
    note = f"ASR backend: {asr.backend}"
    for d in [draft] + draft.items:
        d.input_source = "audio"
        d.warnings = list(dict.fromkeys(d.warnings + [note]))
    return draft
