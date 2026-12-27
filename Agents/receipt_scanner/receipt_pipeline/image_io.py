"""Safe image loading.

``load_image`` accepts a file path, raw bytes, a PIL image or a numpy array and
always returns a ``LoadResult``. It never raises: problems are reported in
``LoadResult.error`` as a readable sentence so the app can show it to the user.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .logging_utils import get_logger

logger = get_logger(__name__)

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
MIN_SIDE_PX = 32  # Anything smaller cannot contain readable receipt text.

HEIC_HELP = (
    "This looks like an iPhone HEIC photo, and HEIC support is not installed. "
    "Either run `pip install pillow-heif`, or convert the photo to JPG first "
    "(iPhone: Settings > Camera > Formats > Most Compatible; or open it and 'Save as JPEG')."
)

ImageSource = Union[str, Path, bytes, bytearray, Image.Image, np.ndarray]


@dataclass
class LoadResult:
    """Outcome of loading an image."""

    image: Optional[np.ndarray] = None  # BGR uint8, or None if loading failed
    error: Optional[str] = None
    warnings: list[str] = field(default_factory=list)
    source_path: Optional[Path] = None
    original_format: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.image is not None and self.error is None


def _try_enable_heic() -> bool:
    """Register the HEIC opener if ``pillow-heif`` is installed. Returns True on success."""
    try:
        import pillow_heif  # type: ignore[import-not-found]

        pillow_heif.register_heif_opener()
        return True
    except Exception:  # ImportError, or a broken native library
        return False


def _looks_like_heic(data: bytes) -> bool:
    """HEIC files carry an ``ftyp`` box with a HEIF brand near the start."""
    header = data[:32]
    return b"ftyp" in header and any(brand in header for brand in (b"heic", b"heix", b"mif1", b"msf1", b"hevc"))


def _pil_to_bgr(pil_image: Image.Image) -> np.ndarray:
    """Convert any PIL image (RGBA, palette, 16-bit, CMYK ...) to BGR uint8."""
    # Phone photos often store "rotate 90°" in EXIF instead of rotating pixels.
    try:
        pil_image = ImageOps.exif_transpose(pil_image)
    except Exception:
        # Broken EXIF data should not stop us from reading the pixels.
        pass
    if getattr(pil_image, "n_frames", 1) > 1:
        pil_image.seek(0)  # Multi-page TIFF / animated WEBP: use the first frame.
    if pil_image.mode in ("RGBA", "LA") or (pil_image.mode == "P" and "transparency" in pil_image.info):
        # Put transparent areas on white paper instead of black.
        rgba = pil_image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        pil_image = Image.alpha_composite(background, rgba)
    if pil_image.mode in ("I;16", "I;16B", "I;16L", "I"):
        array = np.asarray(pil_image, dtype=np.float32)
        array = cv2.normalize(array, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        return cv2.cvtColor(array, cv2.COLOR_GRAY2BGR)
    rgb = np.asarray(pil_image.convert("RGB"), dtype=np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _numpy_to_bgr(array: np.ndarray) -> np.ndarray:
    """Normalize a numpy image (gray, BGR, BGRA, float) to BGR uint8."""
    if array.dtype != np.uint8:
        array = array.astype(np.float32)
        if array.size and float(array.max()) <= 1.0:
            array = array * 255.0  # Float images in [0, 1].
        array = np.clip(array, 0, 255).astype(np.uint8)
    if array.ndim == 2:
        return cv2.cvtColor(array, cv2.COLOR_GRAY2BGR)
    if array.ndim == 3 and array.shape[2] == 1:
        return cv2.cvtColor(array[:, :, 0], cv2.COLOR_GRAY2BGR)
    if array.ndim == 3 and array.shape[2] == 4:
        return cv2.cvtColor(array, cv2.COLOR_BGRA2BGR)
    if array.ndim == 3 and array.shape[2] == 3:
        return np.ascontiguousarray(array)
    raise ValueError(f"Unsupported array shape {array.shape}")


def _decode_bytes(data: bytes, result: LoadResult) -> Optional[np.ndarray]:
    """Decode image bytes with Pillow first (EXIF aware), then OpenCV as a fallback."""
    if _looks_like_heic(data) and not _try_enable_heic():
        result.error = HEIC_HELP
        return None
    try:
        with Image.open(io.BytesIO(data)) as pil_image:
            result.original_format = pil_image.format
            pil_image.load()
            return _pil_to_bgr(pil_image)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        logger.debug("Pillow could not decode image: %s", exc)
    # OpenCV can sometimes read files Pillow rejects (and vice versa).
    buffer = np.frombuffer(data, dtype=np.uint8)
    decoded = cv2.imdecode(buffer, cv2.IMREAD_COLOR) if buffer.size else None
    if decoded is None:
        result.error = "The file is not a readable image (it may be corrupted or not a photo)."
        return None
    return decoded


def load_image(source: ImageSource, max_file_mb: float = 15.0) -> LoadResult:
    """Load an image from a path, bytes, PIL image or numpy array.

    Args:
        source: Where the image comes from.
        max_file_mb: Files or byte strings larger than this are rejected.

    Returns:
        A ``LoadResult``. Check ``result.ok``; on failure ``result.error`` explains why.
    """
    result = LoadResult()
    try:
        image: Optional[np.ndarray] = None
        max_bytes = int(max_file_mb * 1024 * 1024)

        if isinstance(source, (str, Path)):
            path = Path(source).expanduser()
            result.source_path = path
            if not path.exists():
                result.error = f"Image file not found: {path}"
                return result
            if not path.is_file():
                result.error = f"Not a file: {path}"
                return result
            size = path.stat().st_size
            if size == 0:
                result.error = "The image file is empty (0 bytes)."
                return result
            if size > max_bytes:
                result.error = f"The image is too large ({size / 1e6:.1f} MB). The limit is {max_file_mb:.0f} MB."
                return result
            suffix = path.suffix.lower()
            if suffix and suffix not in SUPPORTED_EXTENSIONS:
                result.warnings.append(f"Unusual file extension '{suffix}'; trying to read it anyway.")
            image = _decode_bytes(path.read_bytes(), result)

        elif isinstance(source, (bytes, bytearray)):
            data = bytes(source)
            if len(data) == 0:
                result.error = "The uploaded image is empty (0 bytes)."
                return result
            if len(data) > max_bytes:
                result.error = f"The image is too large ({len(data) / 1e6:.1f} MB). The limit is {max_file_mb:.0f} MB."
                return result
            image = _decode_bytes(data, result)

        elif isinstance(source, Image.Image):
            image = _pil_to_bgr(source)

        elif isinstance(source, np.ndarray):
            image = _numpy_to_bgr(source)

        else:
            result.error = f"Unsupported image input type: {type(source).__name__}"
            return result

        if image is None:
            if result.error is None:
                result.error = "The image could not be read."
            return result
        height, width = image.shape[:2]
        if height == 0 or width == 0:
            result.error = "The image has zero width or height."
            return result
        if height < MIN_SIDE_PX or width < MIN_SIDE_PX:
            result.error = f"The image is too small ({width}x{height} px) to contain readable text."
            return result
        result.image = np.ascontiguousarray(image, dtype=np.uint8)
        return result
    except Exception as exc:  # Last line of defence: never leak an exception.
        logger.exception("Unexpected error while loading image")
        result.image = None
        result.error = f"The image could not be read ({type(exc).__name__}: {exc})."
        return result


def describe_source(source: Any) -> str:
    """Short human-readable description of an image source (for logs)."""
    if isinstance(source, (str, Path)):
        return str(source)
    if isinstance(source, (bytes, bytearray)):
        return f"<{len(source)} bytes>"
    if isinstance(source, np.ndarray):
        return f"<array {source.shape}>"
    if isinstance(source, Image.Image):
        return f"<PIL {source.size}>"
    return f"<{type(source).__name__}>"
