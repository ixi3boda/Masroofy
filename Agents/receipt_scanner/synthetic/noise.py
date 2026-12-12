"""Realistic photo degradations for synthetic receipts.

All functions take a numpy random generator, so the same seed always gives
the same "photo". Levels:

* ``clean``: the rendered receipt as is.
* ``medium``: on a table, slight rotation (±4°), Gaussian blur, mild noise, JPEG 60.
* ``heavy``: faded print, crumple-like waves, on a table with perspective,
  rotation (±10°), uneven shadow, motion blur, salt-and-pepper noise, JPEG 35.
"""

from __future__ import annotations

import cv2
import numpy as np

NOISE_LEVELS = ("clean", "medium", "heavy")


def fade(image: np.ndarray, strength: float) -> np.ndarray:
    """Make ink lighter, like old thermal paper (0 = no change, 1 = invisible)."""
    paper = np.full_like(image, 245)
    return cv2.addWeighted(image, 1.0 - strength, paper, strength, 0)


def wavy(image: np.ndarray, rng: np.random.Generator, amplitude: float, background: int) -> np.ndarray:
    """Bend the paper with gentle sine waves (crumpled or curled receipt)."""
    height, width = image.shape[:2]
    period_x = rng.uniform(250, 450)
    period_y = rng.uniform(300, 600)
    phase = rng.uniform(0, 2 * np.pi)
    ys, xs = np.indices((height, width), dtype=np.float32)
    map_x = xs + amplitude * np.sin(2 * np.pi * ys / period_y + phase)
    map_y = ys + amplitude * 0.6 * np.sin(2 * np.pi * xs / period_x + phase)
    # The border colour must be given per channel; a single number would only
    # fill the blue channel of a BGR image.
    border = (background, background, background)
    return cv2.remap(image, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def place_on_table(image: np.ndarray, rng: np.random.Generator, margin_ratio: float) -> np.ndarray:
    """Put the paper on a darker, slightly textured background (a table)."""
    height, width = image.shape[:2]
    margin = int(max(height, width) * margin_ratio)
    tone = int(rng.integers(70, 140))
    table = np.full((height + 2 * margin, width + 2 * margin, 3), tone, dtype=np.uint8)
    texture = rng.normal(0, 6, table.shape[:2]).astype(np.float32)
    texture = cv2.GaussianBlur(texture, (0, 0), 3)
    table = np.clip(table.astype(np.float32) + texture[..., None], 0, 255).astype(np.uint8)
    table[margin:margin + height, margin:margin + width] = image
    return table


def rotate(image: np.ndarray, angle: float, background: tuple[int, int, int]) -> np.ndarray:
    """Rotate around the centre, enlarging the canvas so nothing is cut off."""
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_w, new_h = int(height * sin + width * cos), int(height * cos + width * sin)
    matrix[0, 2] += new_w / 2 - width / 2
    matrix[1, 2] += new_h / 2 - height / 2
    return cv2.warpAffine(image, matrix, (new_w, new_h), flags=cv2.INTER_LINEAR, borderValue=background)


def perspective(image: np.ndarray, rng: np.random.Generator, strength: float) -> np.ndarray:
    """Simulate a photo taken at an angle by moving the corners inwards randomly."""
    height, width = image.shape[:2]
    dx, dy = width * strength, height * strength * 0.5
    source = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    target = np.float32([
        [rng.uniform(0, dx), rng.uniform(0, dy)],
        [width - rng.uniform(0, dx), rng.uniform(0, dy)],
        [width - rng.uniform(0, dx), height - rng.uniform(0, dy)],
        [rng.uniform(0, dx), height - rng.uniform(0, dy)],
    ])
    matrix = cv2.getPerspectiveTransform(source, target)
    border = tuple(int(v) for v in image[0, 0])
    return cv2.warpPerspective(image, matrix, (width, height), borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def shadow(image: np.ndarray, rng: np.random.Generator, darkness: float) -> np.ndarray:
    """Darken one side with a smooth gradient (a hand or phone casting a shadow)."""
    height, width = image.shape[:2]
    angle = rng.uniform(0, 2 * np.pi)
    ys, xs = np.indices((height, width), dtype=np.float32)
    projection = (xs - width / 2) * np.cos(angle) + (ys - height / 2) * np.sin(angle)
    projection = (projection - projection.min()) / max(1e-6, projection.max() - projection.min())
    mask = 1.0 - darkness * projection
    return np.clip(image.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)


def motion_blur(image: np.ndarray, rng: np.random.Generator, length: int) -> np.ndarray:
    """Blur along a random direction (hand shake)."""
    kernel = np.zeros((length, length), dtype=np.float32)
    kernel[length // 2, :] = 1.0
    angle = rng.uniform(0, 180)
    matrix = cv2.getRotationMatrix2D((length / 2 - 0.5, length / 2 - 0.5), angle, 1.0)
    kernel = cv2.warpAffine(kernel, matrix, (length, length))
    kernel /= max(1e-6, kernel.sum())
    return cv2.filter2D(image, -1, kernel)


def gaussian_noise(image: np.ndarray, rng: np.random.Generator, sigma: float) -> np.ndarray:
    """Camera sensor noise."""
    noise = rng.normal(0, sigma, image.shape).astype(np.float32)
    return np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def salt_and_pepper(image: np.ndarray, rng: np.random.Generator, amount: float) -> np.ndarray:
    """Random black and white specks (dust, paper fibres)."""
    output = image.copy()
    mask = rng.random(image.shape[:2])
    output[mask < amount / 2] = 0
    output[mask > 1 - amount / 2] = 255
    return output


def jpeg(image: np.ndarray, quality: int) -> np.ndarray:
    """Re-encode as JPEG to add compression artefacts."""
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        return image
    decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    return decoded if decoded is not None else image


def apply_noise(image: np.ndarray, level: str, seed: int) -> np.ndarray:
    """Degrade a clean BGR receipt image according to ``level`` (deterministic per seed)."""
    if level not in NOISE_LEVELS:
        raise ValueError(f"Unknown noise level {level!r}; choose from {NOISE_LEVELS}")
    if level == "clean":
        return image.copy()
    rng = np.random.default_rng(seed)
    if level == "medium":
        output = place_on_table(image, rng, margin_ratio=0.05)
        background = tuple(int(v) for v in output[0, 0])
        output = rotate(output, rng.uniform(-4, 4), background)
        output = cv2.GaussianBlur(output, (0, 0), rng.uniform(0.6, 1.1))
        output = gaussian_noise(output, rng, sigma=6)
        return jpeg(output, 60)

    # heavy
    output = fade(image, rng.uniform(0.35, 0.5))
    output = wavy(output, rng, amplitude=rng.uniform(3, 6), background=245)
    output = place_on_table(output, rng, margin_ratio=0.08)
    output = perspective(output, rng, strength=0.06)
    background = tuple(int(v) for v in output[0, 0])
    output = rotate(output, rng.uniform(-10, 10), background)
    output = shadow(output, rng, darkness=rng.uniform(0.3, 0.5))
    output = motion_blur(output, rng, length=int(rng.integers(3, 6)))
    output = gaussian_noise(output, rng, sigma=10)
    output = salt_and_pepper(output, rng, amount=0.004)
    return jpeg(output, 35)
