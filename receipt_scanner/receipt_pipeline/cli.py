"""Command-line interface.

Examples::

    python -m receipt_pipeline.cli scan path/to/receipt.jpg --engine tesseract --json
    python -m receipt_pipeline.cli generate --n 12 --out outputs/synthetic
    python -m receipt_pipeline.cli eval --n 30
    python -m receipt_pipeline.cli engines
"""

from __future__ import annotations

import argparse
import runpy
import sys
from pathlib import Path
from typing import Optional, Sequence

from .config import PROJECT_ROOT, PipelineConfig
from .console import display, wrap_display
from .ocr.registry import list_engines
from .pipeline import ReceiptPipeline


def _ensure_utf8_output() -> None:
    """Windows terminals default to a legacy code page that cannot print Arabic."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def cmd_scan(args: argparse.Namespace) -> int:
    config = PipelineConfig.from_env(engine=args.engine, check_duplicates=not args.no_duplicates)
    result = ReceiptPipeline(config).scan(args.image)
    if args.json:
        print(result.to_json())
    else:
        fields = result.fields
        print(f"Status:   {result.status}   (engine: {result.ocr.engine}, variant: {result.ocr.variant})")
        print(f"Merchant: {display(fields.merchant.value)}  [{fields.merchant.confidence:.2f}]")
        print(f"Date:     {fields.date.value} {fields.date.time or ''}  [{fields.date.confidence:.2f}]")
        total = f"{fields.total.value:.2f}" if fields.total.value is not None else "None"
        print(f"Total:    {total} {fields.currency.value}  [{fields.total.confidence:.2f}]")
        print(f"Category: {fields.category.value} / {display(fields.category.value_ar)}")
        print(f"Items:    {len(result.items)}   Consistency: {result.consistency.status}")
        for reason in result.review_reasons:
            print(f"  review [{reason.field}]: {reason.en}")
            for line in wrap_display(reason.ar, 70):
                print(f"      {line}")
        for error in result.errors:
            print(f"  ERROR: {error}")
    if args.annotate:
        from .visualize import save_annotated

        path = save_annotated(result, args.annotate)
        print(f"Annotated image written to {path}")
    return 0 if result.status != "failed" else 1


def cmd_generate(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(PROJECT_ROOT))
    from synthetic.generator import generate_dataset

    receipts = generate_dataset(Path(args.out), args.n, seed=args.seed)
    for receipt in receipts:
        print(receipt.image_path)
    print(f"Generated {len(receipts)} receipts in {args.out}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    return run_evaluate(list(args.rest))


def run_evaluate(extra_args: list[str]) -> int:
    """Run evaluate.py with the given arguments (e.g. ``["--n", "30"]``)."""
    script = PROJECT_ROOT / "evaluate.py"
    sys.argv = [str(script)] + extra_args
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exit_signal:
        return int(exit_signal.code or 0)
    return 0


def cmd_engines(args: argparse.Namespace) -> int:
    for status in list_engines(PipelineConfig.from_env()):
        mark = "OK " if status.available else "-- "
        print(f"{mark} {status.name:10s} {status.reason}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="receipt_pipeline", description="Receipt scanning pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Scan one receipt image")
    scan.add_argument("image", help="Path to a receipt photo")
    scan.add_argument("--engine", default=None, help="auto | tesseract | easyocr | paddleocr | sidecar")
    scan.add_argument("--json", action="store_true", help="Print the full JSON result")
    scan.add_argument("--annotate", default=None, help="Write an annotated PNG to this path")
    scan.add_argument("--no-duplicates", action="store_true", help="Skip duplicate detection")
    scan.set_defaults(func=cmd_scan)

    generate = sub.add_parser("generate", help="Generate synthetic receipts")
    generate.add_argument("--n", type=int, default=12)
    generate.add_argument("--seed", type=int, default=42)
    generate.add_argument("--out", default=str(PROJECT_ROOT / "outputs" / "synthetic"))
    generate.set_defaults(func=cmd_generate)

    evaluate = sub.add_parser("eval", help="Run evaluate.py (extra arguments are passed through)")
    evaluate.add_argument("rest", nargs=argparse.REMAINDER)
    evaluate.set_defaults(func=cmd_eval)

    engines = sub.add_parser("engines", help="Show which OCR engines are available")
    engines.set_defaults(func=cmd_engines)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _ensure_utf8_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "eval":
        # Pass everything after "eval" straight to evaluate.py (argparse would
        # otherwise try to interpret options like --n itself).
        return run_evaluate(argv[1:])
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
