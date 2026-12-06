"""Transcribe the evaluation clips with Google Cloud Speech-to-Text, for comparison with Whisper.

Google Cloud is the closest stand-in we can run on a computer for the phone's speech recognizer (the app's main
voice path). It is Google's speech technology but not exactly the engine Android uses, so treat the result as an
estimate; the real number needs a phone.

Usage:
    # once: enable "Cloud Speech-to-Text API" in a Google Cloud project, create an API key, then in .env:
    #   GOOGLE_API_KEY=...
    python eval/google_stt.py --manifest eval/audio/synthetic/manifest.csv
    python eval/evaluate.py --mode audio --asr-backend mock --manifest eval/audio/google/manifest.csv

How it plugs into the evaluation: for every clip it writes a link to the audio and Google's best transcript as a
sidecar file (<clip>.txt) in --out, plus a manifest. The mock ASR backend reads sidecars, so evaluate.py scores
Google's text exactly like Whisper's (WER/CER, exact match, precision/recall/F1). Every guess and its confidence
also go to google_results.jsonl.

Uses the V1 API (its 60 free minutes a month apply; the 100 clips are about 6 minutes). Clips are already
generated and nothing else is sent. Existing results are skipped, so you can stop and resume.
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

API_URL = "https://speech.googleapis.com/v1/speech:recognize"
SAMPLE_RATE = 16000


def _load_key() -> str:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not key:
        sys.exit("GOOGLE_API_KEY is not set. Put GOOGLE_API_KEY=... in .env (see the top of this file).")
    return key


def _pcm16(path: Path) -> bytes:
    """Any audio file -> 16 kHz mono 16-bit PCM, decoded with PyAV (installed with faster-whisper; no ffmpeg needed)."""
    import av

    pcm = bytearray()
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    with av.open(str(path)) as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                pcm += out.to_ndarray().tobytes()
    for out in resampler.resample(None):  # flush
        pcm += out.to_ndarray().tobytes()
    return bytes(pcm)


def recognize(path: Path, key: str, language: str, retries: int = 4) -> dict[str, Any]:
    body = json.dumps({
        "config": {
            "encoding": "LINEAR16",
            "sampleRateHertz": SAMPLE_RATE,
            "languageCode": language,
            "maxAlternatives": 5,
        },
        "audio": {"content": base64.b64encode(_pcm16(path)).decode("ascii")},
    }).encode("utf-8")
    for attempt in range(retries + 1):
        req = urllib.request.Request(API_URL, data=body, method="POST", headers={
            "Content-Type": "application/json", "X-Goog-Api-Key": key})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                answer = json.loads(resp.read().decode("utf-8"))
            answer["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            return answer
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            if exc.code in (429, 500, 503) and attempt < retries:
                time.sleep(2 ** attempt)
                continue
            try:
                message = json.loads(detail)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = detail[:300]
            sys.exit(f"Google answered {exc.code}: {message}")
    raise AssertionError("unreachable")


def guesses(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """Google splits long audio into results; join them per guess rank. Rank 0 is Google's best."""
    results = answer.get("results", [])
    if not results:
        return []
    ranks = max(len(r.get("alternatives", [])) for r in results)
    out = []
    for rank in range(ranks):
        parts = [r["alternatives"][rank] for r in results if len(r.get("alternatives", [])) > rank]
        text = " ".join(p.get("transcript", "").strip() for p in parts).strip()
        if text:
            conf = [p["confidence"] for p in parts if "confidence" in p]
            out.append({"text": text, "confidence": round(sum(conf) / len(conf), 3) if conf else None})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=str(ROOT / "eval" / "audio" / "synthetic" / "manifest.csv"))
    ap.add_argument("--out", default=str(ROOT / "eval" / "audio" / "google"))
    ap.add_argument("--language", default="ar-EG", help="BCP-47 code, as the app sets on the phone recognizer")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]

    key = _load_key()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(args.manifest, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))[: args.limit]
    results_path = out / "google_results.jsonl"
    done = {}
    if results_path.is_file():
        for line in results_path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            done[rec["id"]] = rec
    new_rows = []
    with open(results_path, "a", encoding="utf-8") as results:
        for i, row in enumerate(rows, 1):
            src = (ROOT / row["path"]).resolve()
            link = out / src.name
            if not link.exists():
                link.symlink_to(src)
            if row["id"] not in done:
                answer = recognize(src, key, args.language)
                rec = {"id": row["id"], "lang_group": row.get("lang_group"), "reference": row.get("text"),
                       "guesses": guesses(answer), "latency_ms": answer["latency_ms"]}
                results.write(json.dumps(rec, ensure_ascii=False) + "\n")
                results.flush()
                done[row["id"]] = rec
            best = done[row["id"]]["guesses"][0]["text"] if done[row["id"]]["guesses"] else ""
            Path(str(link) + ".txt").write_text(best, encoding="utf-8")
            new_rows.append({**row, "path": str(link.relative_to(ROOT)) if link.is_relative_to(ROOT) else str(link)})
            print(f"  [{i}/{len(rows)}] {row['id']}: {best}")
    with open(out / "manifest.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(new_rows)
    latencies = [done[r["id"]]["latency_ms"] for r in rows]
    print(f"\nDone: {len(rows)} clips, mean Google latency {sum(latencies) / len(latencies):.0f} ms.")
    print(f"Next: python eval/evaluate.py --mode audio --asr-backend mock --manifest {out / 'manifest.csv'}")


if __name__ == "__main__":
    main()
