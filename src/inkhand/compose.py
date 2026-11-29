"""Lay glyph alphas onto a page and turn them into pen ink."""
from __future__ import annotations

import cv2
import numpy as np

BALLPOINT_BLUE = (34, 42, 120)       # RGB, measured from the writer's photos (slightly more saturated)
DARK_BLUE = (22, 30, 104)


def accumulate(shape: tuple[int, int], items) -> np.ndarray:
    """Union of glyph alphas placed at (x, y_top). Overlapping strokes combine like real ink."""
    acc = np.zeros(shape, np.float32)
    for a, x, y in items:
        h, w = a.shape
        y0, x0, y1, x1 = max(y, 0), max(x, 0), min(y + h, shape[0]), min(x + w, shape[1])
        if y1 <= y0 or x1 <= x0:
            continue
        sub = a[y0 - y:y1 - y, x0 - x:x1 - x]
        acc[y0:y1, x0:x1] = 1 - (1 - acc[y0:y1, x0:x1]) * (1 - sub)
    return acc


def pen(acc: np.ndarray, rng: np.random.Generator, bold: int = 1, blur: float = 0.7, grain: float = 0.12):
    """Ballpoint look: slightly thicker stroke, soft edge, uneven ink deposit."""
    if bold:
        acc = cv2.dilate(acc, np.ones((2 * bold + 1, 2 * bold + 1), np.float32))
    acc = cv2.GaussianBlur(acc, (3, 3), blur) ** 0.8
    return np.clip(acc * 1.08 * (1 - grain * rng.random(acc.shape, dtype=np.float32)), 0, 1)


def ink_on_white(page_rgb: np.ndarray, alpha: np.ndarray, color=BALLPOINT_BLUE) -> np.ndarray:
    """Composite ink over a clean (synthetic) page. Thin strokes come out a bit lighter, as with a real pen."""
    a = alpha[..., None]
    col = np.array(color, np.float32) + (1 - a) * 40
    return np.clip(page_rgb * (1 - a) + col * a, 0, 255).astype(np.uint8)


def ink_on_photo(page_bgr: np.ndarray, alpha: np.ndarray, color=DARK_BLUE) -> np.ndarray:
    """Multiply ink into a photographed page, so it inherits the paper's shadows and texture."""
    ink = np.array(color[::-1], np.float32) / 255.0
    mult = 1 - alpha[..., None] * (1 - ink)
    return np.clip(page_bgr.astype(np.float32) * mult, 0, 255).astype(np.uint8)
