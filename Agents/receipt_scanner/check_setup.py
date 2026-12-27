"""Diagnose the environment and print exactly how to fix each problem.

    python check_setup.py

✅ = good, ⚠\ufe0f = optional/limited, ❌ = needed for the demo/tests to work.
"""

from __future__ import annotations

import importlib
import os
import platform
import shutil
import socket
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

OK, WARN, FAIL = "✅", "⚠\ufe0f ", "❌"


def ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def detect_os() -> str:
    """colab | ubuntu | macos | windows | linux"""
    if "google.colab" in sys.modules or Path("/content").is_dir() and os.environ.get("COLAB_RELEASE_TAG"):
        return "colab"
    system = platform.system()
    if system == "Darwin":
        return "macos"
    if system == "Windows":
        return "windows"
    if Path("/etc/debian_version").exists():
        return "ubuntu"
    return "linux"


OS_NAME = detect_os()

FIXES = {
    "tesseract": {
        "colab": "!apt-get -qq install -y tesseract-ocr tesseract-ocr-ara",
        "ubuntu": "sudo apt-get install -y tesseract-ocr tesseract-ocr-ara",
        "linux": "install 'tesseract' and its Arabic data with your package manager",
        "macos": "brew install tesseract tesseract-lang",
        "windows": "Install from https://github.com/UB-Mannheim/tesseract/wiki (tick Arabic), then: "
                   "setx TESSERACT_CMD \"C:\\Program Files\\Tesseract-OCR\\tesseract.exe\" (open a new terminal after)",
    },
    "ara": {
        "colab": "!apt-get -qq install -y tesseract-ocr-ara",
        "ubuntu": "sudo apt-get install -y tesseract-ocr-ara",
        "linux": "install the Tesseract Arabic language pack (ara.traineddata)",
        "macos": "brew install tesseract-lang",
        "windows": "Re-run the UB Mannheim installer and tick 'Arabic' under 'Additional language data'",
    },
    "font": {
        "colab": "!apt-get -qq install -y fonts-noto-core fonts-dejavu-core",
        "ubuntu": "sudo apt-get install -y fonts-noto-core fonts-dejavu-core",
        "linux": "install the Noto or DejaVu fonts",
        "macos": "Download 'Noto Naskh Arabic' from fonts.google.com, install it, or set RECEIPT_FONT_PATH",
        "windows": "Arial/Tahoma normally support Arabic; otherwise install Noto Naskh Arabic or set RECEIPT_FONT_PATH",
    },
}

problems = 0


def report(status: str, label: str, detail: str = "", fix: str = "") -> None:
    global problems
    print(f"{status} {label}" + (f": {detail}" if detail else ""))
    if fix:
        print(f"     fix: {fix}")
    if status == FAIL:
        problems += 1


def pip_fix(package: str, requirements: str) -> str:
    prefix = "!" if OS_NAME == "colab" else ""
    if not requirements:
        return f"{prefix}pip install {package}"
    return f"{prefix}pip install {package}   (or: {prefix}pip install -r {requirements})"


def check_python() -> None:
    version = sys.version_info
    detail = platform.python_version()
    if (3, 10) <= (version.major, version.minor) <= (3, 12):
        report(OK, "Python", detail)
    elif (version.major, version.minor) > (3, 12):
        report(WARN, "Python", f"{detail} (tested design target is 3.10-3.12; newer usually works)")
    else:
        report(FAIL, "Python", f"{detail} is too old", "install Python 3.10, 3.11 or 3.12")


def check_package(module: str, package: str, requirements: str, required: bool) -> bool:
    try:
        mod = importlib.import_module(module)
        report(OK, package, getattr(mod, "__version__", "installed"))
        return True
    except Exception as exc:
        status = FAIL if required else WARN
        detail = "missing" if isinstance(exc, ImportError) else f"broken ({type(exc).__name__})"
        report(status, package, detail + ("" if required else " (optional)"), pip_fix(package, requirements))
        return False


def check_paddle_speed() -> None:
    """Report the paddlepaddle version and whether the fast oneDNN path will be used."""
    try:
        from receipt_pipeline.config import PipelineConfig
        from receipt_pipeline.ocr.paddle_engine import paddle_version, resolve_mkldnn
    except Exception as exc:
        report(WARN, "PaddleOCR speed", f"could not check ({exc})")
        return
    version = paddle_version()
    if version is None:
        report(WARN, "paddlepaddle", "missing or unknown version", pip_fix('"paddlepaddle>=3.0,<3.3"', "requirements-ocr.txt"))
        return
    on = resolve_mkldnn(PipelineConfig.from_env().paddle_enable_mkldnn, version)
    label = f"{version[0]}.{version[1]}, oneDNN={'on' if on else 'off'}"
    if on:
        report(OK, "paddlepaddle", label + " (fast CPU path)")
    else:
        report(WARN, "paddlepaddle", label + " (slow CPU path; 3.3 has a oneDNN bug)",
               'pip install "paddlepaddle>=3.0,<3.3"')


def check_tesseract() -> None:
    try:
        from receipt_pipeline.config import PipelineConfig
        from receipt_pipeline.ocr.tesseract_engine import TesseractEngine
    except Exception as exc:
        report(FAIL, "Tesseract check", f"could not import the project ({exc})")
        return
    engine = TesseractEngine(PipelineConfig.from_env())
    available, reason = engine.is_available()
    if not available:
        report(WARN, "Tesseract OCR", reason, FIXES["tesseract"][OS_NAME])
        return
    report(OK, "Tesseract OCR", f"version {engine.version}")
    for lang in ("eng", "ara"):
        if lang in engine.languages:
            report(OK, f"Tesseract language '{lang}'", "installed")
        else:
            fix = FIXES["ara"][OS_NAME] if lang == "ara" else FIXES["tesseract"][OS_NAME]
            report(WARN, f"Tesseract language '{lang}'", "missing", fix)


def check_internet() -> None:
    try:
        with socket.create_connection(("pypi.org", 443), timeout=3):
            pass
        report(OK, "Internet", "reachable (EasyOCR/PaddleOCR can download models)")
    except OSError:
        report(WARN, "Internet", "not reachable: EasyOCR/PaddleOCR cannot download models on first use (Tesseract is fine)")


def check_cloud_keys() -> None:
    """Show whether the optional Google engines can be used (keys are never printed)."""
    keys = {
        "Gemini (GEMINI_API_KEY)": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "Google Cloud Vision (GOOGLE_VISION_API_KEY)": bool(os.environ.get("GOOGLE_VISION_API_KEY")),
    }
    for label, present in keys.items():
        if present:
            report(OK, label, "key is set (photos will be sent to Google when this engine is used)")
        else:
            variable = label.split("(")[1].rstrip(")")
            fix = f'$env:{variable}="your-key"' if OS_NAME == "windows" else f"export {variable}=your-key"
            report(WARN, label, "no key (optional cloud engine)", fix)


def check_gpu() -> None:
    """Is there an NVIDIA GPU, and can PaddleOCR (main engine) and EasyOCR use it?"""
    import shutil
    import subprocess

    name = None
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                                 capture_output=True, text=True, timeout=10)
            name = out.stdout.strip().splitlines()[0] if out.returncode == 0 and out.stdout.strip() else None
        except Exception:
            name = None
    if name is None:
        report(WARN, "GPU", "no NVIDIA GPU found: everything runs on CPU (fine, just slower). "
               "Colab: Runtime > Change runtime type > T4 GPU")
        return
    report(OK, "GPU", f"{name} (name, driver)")
    try:
        from receipt_pipeline.ocr.paddle_engine import paddle_gpu_available

        import paddle  # type: ignore[import-not-found]  # noqa: F401
        if paddle_gpu_available():
            report(OK, "PaddleOCR on GPU", "yes (paddlepaddle-gpu sees the GPU)")
        else:
            report(WARN, "PaddleOCR on GPU", "no: the CPU build of paddlepaddle is installed",
                   'pip uninstall -y paddlepaddle && pip install paddlepaddle-gpu==3.2.0 '
                   '-i https://www.paddlepaddle.org.cn/packages/stable/cu126/')
    except ImportError:
        report(WARN, "PaddleOCR on GPU", "paddlepaddle not installed")
    try:
        import torch  # type: ignore[import-not-found]

        report(OK if torch.cuda.is_available() else WARN, "EasyOCR on GPU",
               "yes" if torch.cuda.is_available() else "no (torch without CUDA)")
    except Exception:
        pass  # EasyOCR is optional


def check_font() -> None:
    try:
        from receipt_pipeline.text_render import arabic_rendering_mode
        from synthetic.fonts import find_arabic_font
    except Exception as exc:
        report(FAIL, "Arabic font", f"check failed ({exc})")
        return
    font = find_arabic_font()
    if font is None:
        report(WARN, "Arabic font", "none found: synthetic receipts will be English only", FIXES["font"][OS_NAME])
    else:
        report(OK, "Arabic font", str(font))
    mode = arabic_rendering_mode()
    if mode == "reshaper_bidi":
        report(OK, "Arabic shaping", "arabic-reshaper + python-bidi")
    elif mode == "raqm":
        report(WARN, "Arabic shaping", "using Pillow's libraqm (arabic-reshaper/python-bidi not installed)",
               pip_fix("arabic-reshaper python-bidi", "requirements-core.txt"))
    else:
        report(WARN, "Arabic shaping", "unavailable: Arabic would be drawn reversed, so it is skipped",
               pip_fix("arabic-reshaper python-bidi", "requirements-core.txt"))


def check_outputs() -> None:
    outputs = PROJECT_ROOT / "outputs"
    try:
        outputs.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=outputs, delete=True) as handle:
            handle.write(b"ok")
        report(OK, "Write access", str(outputs))
    except Exception as exc:
        report(FAIL, "Write access", f"cannot write to {outputs} ({exc})", "run the project from a folder you own")


def main() -> int:
    ensure_utf8()
    print(f"Environment check  (detected OS: {OS_NAME})\n")
    print("-- Python and core packages --")
    check_python()
    for module, package in [("numpy", "numpy"), ("cv2", "opencv-python-headless"), ("PIL", "Pillow")]:
        check_package(module, package, "requirements-core.txt", required=True)
    for module, package in [("arabic_reshaper", "arabic-reshaper"), ("bidi", "python-bidi")]:
        check_package(module, package, "requirements-core.txt", required=False)
    check_package("rapidfuzz", "rapidfuzz", "", required=False)  # optional speed-up only
    check_package("pytest", "pytest", "requirements-dev.txt", required=False)

    print("\n-- OCR engines (optional; the demo works without them) --")
    check_package("pytesseract", "pytesseract", "requirements-ocr.txt", required=False)
    check_tesseract()
    check_package("easyocr", "easyocr", "requirements-ocr.txt", required=False)
    if check_package("paddleocr", "paddleocr", "requirements-ocr.txt", required=False):
        check_paddle_speed()

    print("\n-- Google cloud engines (optional) --")
    check_cloud_keys()

    print("\n-- API (optional) --")
    check_package("fastapi", "fastapi", "requirements-api.txt", required=False)
    check_package("uvicorn", "uvicorn", "requirements-api.txt", required=False)

    print("\n-- System --")
    check_internet()
    check_gpu()
    check_font()
    check_outputs()
    if shutil.which("git") is None:
        report(WARN, "git", "not found (only needed to clone the code)")

    print()
    if problems:
        print(f"{FAIL} {problems} required item(s) missing. Fix them, then run this script again.")
        return 1
    print(f"{OK} Ready. Next: python demo.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
