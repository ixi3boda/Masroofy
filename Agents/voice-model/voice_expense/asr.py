"""Speech-to-text (ASR) behind one small interface, with pluggable backends.

WHY several backends:
    * faster_whisper  - best default: runs Whisper on CPU (int8) or GPU (float16)
                        without torch, and decodes audio files itself.
    * openai_api      - cloud transcription; only used if OPENAI_API_KEY is set.
    * mock            - reads a text file next to the audio ("clip.wav" ->
                        "clip.txt" or "clip.wav.txt"). It needs nothing, so the
                        WHOLE pipeline, the tests and the smoke test run offline.

`ASR_BACKEND=auto` tries them in that order and says which one it picked and
why. If a backend fails at runtime (e.g. the model cannot be downloaded
because there is no internet) auto mode falls back to the next one with a
warning instead of crashing.

Language (ASR_LANGUAGE, default "ar_en"): Whisper's language detection, limited
to Arabic and English. Forcing "ar" (the old default) wrote English speech in
Arabic letters ("spent" -> "سبنت"); plain "auto" sometimes picked Persian for
short Egyptian clips. On the synthetic test set, ar_en sent every Arabic and
code-switched clip to Arabic and every English clip to English. The Arabic
initial prompt (see config) nudges Whisper to keep brand names in Latin and
numbers as digits; English audio gets its own prompt (empty by default).
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from .config import Settings, get_settings

logger = logging.getLogger("voice_expense.asr")

SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".mp4", ".aac", ".opus", ".oga"}

# Phrases Whisper is known to invent on silence or music (from subtitle training data).
HALLUCINATIONS = [
    "ترجمة نانسي قنقر", "نانسي قنقر", "اشتركوا في القناة", "اشترك في القناة", "شكرا للمشاهدة",
    "شكراً للمشاهدة", "thanks for watching", "thank you for watching", "subscribe to",
    "please subscribe", "subtitles by", "amara.org", "[music]", "(music)", "♪",
]


class AudioValidationError(ValueError):
    """Bad input file. `error_code` is returned by the API."""

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class ASRBackendError(RuntimeError):
    """A backend could not run (missing package, model download failed...)."""


@dataclass
class ASRResult:
    text: str
    language: Optional[str]
    duration_s: Optional[float]
    asr_ms: float
    backend: str
    segments: list[dict[str, Any]] = field(default_factory=list)
    model_load_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
def audio_duration(path: Path) -> Optional[float]:
    """Duration in seconds, or None if we cannot tell without heavy libraries."""
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                frames = w.getnframes()
                rate = w.getframerate() or 1
                return frames / float(rate)
        except (wave.Error, EOFError, OSError):
            pass
    try:
        import soundfile as sf  # type: ignore

        return float(sf.info(str(path)).duration)
    except Exception:
        return None


def validate_audio(audio_path: str | os.PathLike[str], max_duration_s: float = 60.0) -> tuple[Path, Optional[float]]:
    """Check the file exists, has a supported extension, is not empty and not too long."""
    path = Path(audio_path)
    if not path.is_file():
        raise AudioValidationError("audio_not_found", f"Audio file not found: {path}")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise AudioValidationError(
            "unsupported_audio_format",
            f"Unsupported audio format '{path.suffix}'. Use one of: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )
    if path.stat().st_size == 0:
        raise AudioValidationError("empty_audio", "The audio file is empty (0 bytes).")
    duration = audio_duration(path)
    if duration is not None:
        if duration <= 0.05:
            raise AudioValidationError("empty_audio", "The recording has no audio (duration is 0 s).")
        if duration > max_duration_s:
            raise AudioValidationError(
                "audio_too_long", f"Recording is {duration:.1f} s; the limit is {max_duration_s:.0f} s."
            )
    return path, duration


def _clean_hallucinations(text: str) -> tuple[str, list[str]]:
    warnings: list[str] = []
    cleaned = text
    low = cleaned.lower()
    for phrase in HALLUCINATIONS:
        if phrase.lower() in low:
            idx = low.find(phrase.lower())
            cleaned = cleaned[:idx] + cleaned[idx + len(phrase):]
            low = cleaned.lower()
            warnings.append(f"Removed a typical Whisper hallucination: '{phrase}'")
    return " ".join(cleaned.split()).strip(" .،,"), warnings


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------
class MockBackend:
    """Reads the transcript from a sidecar .txt file. Always available."""

    name = "mock"

    def transcribe(self, path: Path, language: Optional[str], settings: Settings) -> ASRResult:
        t0 = time.perf_counter()
        candidates = [path.with_suffix(".txt"), Path(str(path) + ".txt")]
        for c in candidates:
            if c.is_file():
                text = c.read_text(encoding="utf-8").strip()
                return ASRResult(text, language, None, (time.perf_counter() - t0) * 1000, self.name)
        return ASRResult(
            "", language, None, (time.perf_counter() - t0) * 1000, self.name,
            warnings=[f"Mock ASR: no transcript file found next to the audio (expected {candidates[0].name})."],
        )


_FW_MODELS: dict[tuple, Any] = {}
_FW_LOCK = threading.Lock()
_GPU_BROKEN = False  # set once a GPU run failed because CUDA libraries are missing
_GPU_LIB_HINTS = ("cublas", "cudnn", "cuda", "libcu", "cufft", "nvrtc", ".dll")


def _looks_like_missing_gpu_libs(message: str) -> bool:
    low = message.lower()
    return any(h in low for h in _GPU_LIB_HINTS)


def _cuda_available() -> bool:
    try:
        import ctranslate2  # type: ignore  # installed with faster-whisper

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def decode_audio_16k(path: Path) -> Any:
    """Decode any audio file to a 16 kHz mono float32 numpy array using PyAV.

    WHY we do this ourselves: faster-whisper 1.2.x calls `av.open(..., metadata_errors=...)`,
    an argument that newer PyAV versions (15+) removed, so it crashes on every file.
    Decoding here with plain `av.open(path)` works with old and new PyAV, and faster-whisper
    accepts the decoded array directly.
    """
    import av  # type: ignore  # installed with faster-whisper
    import numpy as np  # type: ignore

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks: list[Any] = []
    container = av.open(str(path), mode="r")
    try:
        for frame in container.decode(audio=0):
            frame.pts = None
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray())
        for out in resampler.resample(None):  # flush what is left in the resampler
            chunks.append(out.to_ndarray())
    finally:
        container.close()
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    pcm = np.concatenate([c.reshape(-1) for c in chunks])
    return pcm.astype(np.float32) / 32768.0


AR_EN = "ar_en"


def _pick_ar_or_en(model: Any, audio: Any, en_margin: float) -> str:
    """Whisper language detection, limited to Arabic and English.

    WHY: plain detection sometimes picks Persian or Urdu for short Egyptian clips and then writes
    Persian letters ("رسید" for "رصيد"); forcing Arabic turns English speech into Arabic letters
    ("spent" -> "سبنت"). Comparing only P(ar) and P(en) avoids both. English must beat Arabic by
    `en_margin`, because a sentence with a few English words is still Arabic speech.
    """
    try:
        _, _, probs = model.detect_language(audio=audio, vad_filter=True)
    except Exception as exc:  # pragma: no cover - depends on the faster-whisper version
        logger.info("Language detection failed (%s); using Arabic.", exc)
        return "ar"
    p = dict(probs)
    return "en" if p.get("en", 0.0) > p.get("ar", 0.0) + en_margin else "ar"


def _prompt_for(lang: Optional[str], settings: Settings) -> Optional[str]:
    """The initial prompt for the decoding language.

    WHY per language: the default prompt is an Arabic sentence. Given English audio, large-v3-turbo
    answered it with "اشتركوا في القناة" (a YouTube-subtitle hallucination, which we then delete),
    so six of thirty English test clips came back empty. English gets its own prompt (empty by default).
    """
    prompt = settings.asr_initial_prompt_en if lang == "en" else settings.asr_initial_prompt
    return prompt or None


class FasterWhisperBackend:
    name = "faster_whisper"

    def __init__(self) -> None:
        try:
            import faster_whisper  # type: ignore  # noqa: F401
        except Exception as exc:
            raise ASRBackendError(f"faster-whisper not installed ({exc}); pip install -r requirements-asr.txt")

    def _load(self, settings: Settings, force_device: Optional[str] = None) -> tuple[Any, float, str]:
        from faster_whisper import WhisperModel  # type: ignore

        device = force_device or settings.whisper_device
        if device == "auto":
            device = "cpu" if _GPU_BROKEN else ("cuda" if _cuda_available() else "cpu")
        compute_type = "float16" if device == "cuda" else "int8"
        key = (settings.whisper_model, device, compute_type, settings.whisper_cpu_threads)
        with _FW_LOCK:  # a preload thread and the first request must not load the model twice
            if key in _FW_MODELS:
                return _FW_MODELS[key], 0.0, device
            return self._load_locked(settings, WhisperModel, key, device, compute_type)

    def _load_locked(self, settings: Settings, WhisperModel: Any, key: tuple, device: str,
                     compute_type: str) -> tuple[Any, float, str]:
        t0 = time.perf_counter()
        try:
            extra = {"cpu_threads": settings.whisper_cpu_threads} if settings.whisper_cpu_threads else {}
            model = WhisperModel(settings.whisper_model, device=device, compute_type=compute_type, **extra)
        except Exception as exc:
            if device == "cuda" and _looks_like_missing_gpu_libs(str(exc)):
                raise ASRBackendError(f"CUDA libraries missing: {exc}")
            raise ASRBackendError(
                f"could not load Whisper model '{settings.whisper_model}' on {device} "
                f"(first use downloads it from the internet): {exc}"
            )
        _FW_MODELS[key] = model
        return model, (time.perf_counter() - t0) * 1000, device

    def transcribe(self, path: Path, language: Optional[str], settings: Settings) -> ASRResult:
        try:
            return self._transcribe(path, language, settings, None)
        except ASRBackendError as exc:
            if not _looks_like_missing_gpu_libs(str(exc)):
                raise
            # A GPU is visible but CUDA/cuBLAS/cuDNN are not installed (very common on Windows laptops).
            # Remember that, and run the same model on the CPU instead.
            global _GPU_BROKEN
            _GPU_BROKEN = True
            logger.warning("GPU libraries missing (%s); retrying faster-whisper on CPU.", exc)
            res = self._transcribe(path, language, settings, "cpu")
            res.warnings.append(
                "GPU found but its CUDA 12 libraries (cuBLAS/cuDNN) are not installed, so Whisper ran on the CPU. "
                "Set WHISPER_DEVICE=cpu in .env to skip the GPU attempt."
            )
            return res

    def _transcribe(self, path: Path, language: Optional[str], settings: Settings,
                    force_device: Optional[str]) -> ASRResult:
        model, load_ms, device = self._load(settings, force_device)
        t0 = time.perf_counter()
        lang = None if language in (None, "auto", AR_EN) else language
        audio_input: Any = str(path)
        decoded_duration: Optional[float] = None
        try:
            audio_input = decode_audio_16k(path)
            decoded_duration = len(audio_input) / 16000.0
        except Exception as exc:  # fall back to letting faster-whisper open the file itself
            logger.info("Own audio decoding failed (%s); passing the file path to faster-whisper.", exc)
        if decoded_duration is not None:
            if decoded_duration < 0.05:
                return ASRResult("", lang, decoded_duration, (time.perf_counter() - t0) * 1000,
                                 f"{self.name}:{settings.whisper_model}:{device}", model_load_ms=load_ms,
                                 warnings=["The recording contains no audio samples."])
            if decoded_duration > settings.asr_max_duration_s:
                raise AudioValidationError(
                    "audio_too_long",
                    f"Recording is {decoded_duration:.1f} s; the limit is {settings.asr_max_duration_s:.0f} s.")
            if language == AR_EN:
                lang = _pick_ar_or_en(model, audio_input, settings.asr_en_margin)
        elif language == AR_EN:
            lang = "ar"  # could not decode the audio ourselves, so we cannot run detection: keep the safe choice
        try:
            segments_iter, info = model.transcribe(
                audio_input,
                language=lang,
                beam_size=settings.whisper_beam_size,
                vad_filter=True,
                condition_on_previous_text=False,  # recordings are short; also avoids repeated-text loops
                initial_prompt=_prompt_for(lang, settings),
            )
            segments = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments_iter]
        except Exception as exc:
            raise ASRBackendError(f"faster-whisper failed to transcribe {path.name}: {exc}")
        text = " ".join(s["text"] for s in segments).strip()
        return ASRResult(
            text=text,
            language=getattr(info, "language", lang),
            duration_s=decoded_duration if decoded_duration is not None else getattr(info, "duration", None),
            asr_ms=(time.perf_counter() - t0) * 1000,
            backend=f"{self.name}:{settings.whisper_model}:{device}",
            segments=segments,
            model_load_ms=load_ms,
        )


class OpenAIAPIBackend:
    name = "openai_api"

    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise ASRBackendError("OPENAI_API_KEY is not set")
        try:
            import openai  # type: ignore  # noqa: F401
        except Exception as exc:
            raise ASRBackendError(f"package 'openai' not installed ({exc}); pip install -r requirements-llm.txt")

    def transcribe(self, path: Path, language: Optional[str], settings: Settings) -> ASRResult:
        import openai  # type: ignore

        kwargs: dict[str, Any] = {"api_key": settings.openai_api_key, "timeout": 60.0}
        if settings.openai_base_url:
            kwargs["base_url"] = settings.openai_base_url
        client = openai.OpenAI(**kwargs)
        t0 = time.perf_counter()
        try:
            with open(path, "rb") as fh:
                params: dict[str, Any] = {"model": settings.openai_asr_model, "file": fh}
                if language not in (None, "auto", AR_EN):
                    params["language"] = language
                prompt = _prompt_for(language, settings)
                if prompt:
                    params["prompt"] = prompt
                resp = client.audio.transcriptions.create(**params)
        except Exception as exc:
            raise ASRBackendError(f"OpenAI transcription failed: {exc}")
        return ASRResult(
            text=str(getattr(resp, "text", "")).strip(),
            language=language,
            duration_s=None,
            asr_ms=(time.perf_counter() - t0) * 1000,
            backend=f"{self.name}:{settings.openai_asr_model}",
        )


def _make(name: str, settings: Settings) -> Any:
    if name == "mock":
        return MockBackend()
    if name == "faster_whisper":
        return FasterWhisperBackend()
    if name == "openai_api":
        return OpenAIAPIBackend(settings)
    raise ASRBackendError(f"unknown ASR backend '{name}'")


def backend_chain(settings: Settings, requested: Optional[str] = None) -> tuple[list[Any], list[str]]:
    """Backends to try, in order, plus messages explaining the choice."""
    name = (requested or settings.asr_backend or "auto").lower()
    messages: list[str] = []
    if name != "auto":
        try:
            return [_make(name, settings)], [f"ASR backend '{name}' selected by setting."]
        except ASRBackendError as exc:
            messages.append(f"ASR backend '{name}' unavailable: {exc}. Falling back to mock.")
            return [MockBackend()], messages
    chain: list[Any] = []
    for candidate in ("faster_whisper", "openai_api"):
        try:
            chain.append(_make(candidate, settings))
        except ASRBackendError as exc:
            messages.append(f"auto: skipped {candidate} ({exc})")
    chain.append(MockBackend())
    messages.append(f"auto: using {chain[0].name}" + (" (no real ASR available)" if chain[0].name == "mock" else ""))
    return chain, messages


def preload(settings: Optional[Settings] = None, background: bool = True) -> Optional[threading.Thread]:
    """Load the Whisper model now so the first recording does not wait for it.

    Servers call this at start-up. It does nothing when ASR_PRELOAD=0 or when the
    backend that would run is not faster-whisper. Errors are only logged: the
    first real request reports them properly.
    """
    settings = settings or get_settings()
    if not settings.asr_preload:
        return None
    try:
        chain, _ = backend_chain(settings)
    except Exception:  # pragma: no cover - backend_chain never raises today
        return None
    first = chain[0]
    if not isinstance(first, FasterWhisperBackend):
        return None

    def run() -> None:
        t0 = time.perf_counter()
        try:
            first._load(settings)
            logger.warning("Whisper model '%s' preloaded in %.1f s.", settings.whisper_model, time.perf_counter() - t0)
        except Exception as exc:
            logger.warning("Preloading Whisper failed (%s); it will be retried on the first recording.", exc)

    if not background:
        run()
        return None
    th = threading.Thread(target=run, name="whisper-preload", daemon=True)
    th.start()
    return th


def describe_backend(settings: Optional[Settings] = None) -> str:
    """Name of the backend that `transcribe` would try first (for /health)."""
    settings = settings or get_settings()
    chain, _ = backend_chain(settings)
    return chain[0].name


def transcribe(audio_path: str | os.PathLike[str], language: Optional[str] = None,
               settings: Optional[Settings] = None, backend: Optional[str] = None) -> ASRResult:
    """Validate the file and transcribe it. Raises AudioValidationError for bad input only."""
    settings = settings or get_settings()
    path, duration = validate_audio(audio_path, settings.asr_max_duration_s)
    lang = (language or settings.asr_language or AR_EN).lower()
    chain, messages = backend_chain(settings, backend)
    for m in messages:
        logger.info(m)
    warnings: list[str] = [m for m in messages if "unavailable" in m]
    if chain[0].name == "mock" and (backend or settings.asr_backend or "auto").lower() == "auto":
        # Say clearly WHY no real speech-to-text ran (the usual cause: requirements-asr.txt
        # was installed into a different Python environment than the one running the app).
        warnings.append(
            "No real speech-to-text is installed in THIS Python environment, so the mock backend was used. "
            f"Fix: run '{sys.executable} -m pip install -r requirements-asr.txt' and restart. Details: "
            + "; ".join(m for m in messages if m.startswith("auto: skipped"))
        )
    for b in chain:
        try:
            res = b.transcribe(path, lang, settings)
        except ASRBackendError as exc:
            warnings.append(f"{b.name} failed: {exc}. Trying next backend.")
            logger.warning("ASR backend %s failed: %s", b.name, exc)
            continue
        if res.duration_s is None:
            res.duration_s = duration
        if res.duration_s is not None and res.duration_s > settings.asr_max_duration_s:
            raise AudioValidationError("audio_too_long",
                                       f"Recording is {res.duration_s:.1f} s; the limit is {settings.asr_max_duration_s:.0f} s.")
        cleaned, hw = _clean_hallucinations(res.text)
        res.text = cleaned
        res.warnings = warnings + res.warnings + hw
        if not res.text:
            res.warnings.append("ASR returned no speech (silence, noise or a very short clip).")
        return res
    # Unreachable in practice because MockBackend never raises, kept for safety.
    return ASRResult("", lang, duration, 0.0, "none", warnings=warnings + ["No ASR backend could run."])
