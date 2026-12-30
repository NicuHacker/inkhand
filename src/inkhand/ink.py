"""Separate pen ink from paper in a phone photo.

The photo is flattened by dividing it by a heavily median-blurred copy of
itself (an estimate of the paper and its lighting). Ink is what stays dark
after that, measured mostly in the green and red channels: blue ballpoint ink
absorbs them strongly, while the light-blue notebook rules barely do, so the
rules drop out without any extra step.
"""
from __future__ import annotations

import cv2
import numpy as np


def paper_background(img: np.ndarray, ksize: int = 51) -> np.ndarray:
    """Per-channel estimate of the bare paper (lighting + paper tint)."""
    return np.stack(
        [cv2.medianBlur(img[:, :, c].astype(np.uint8), ksize).astype(np.float32) for c in range(3)], -1
    )


def ink_mask(src: str | np.ndarray, lo: float = 0.30, hi: float = 0.58,
             background: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (mask, image). mask is float32 in [0, 1]: 1 = solid ink, 0 = paper.

    `lo`/`hi` set the soft threshold on normalised darkness. The soft edge keeps
    the pressure variation of the pen stroke, which makes rendered glyphs look
    like ink rather than a binary stamp. `background` is `paper_background(image)`, if already known.
    """
    img = cv2.imread(src) if isinstance(src, str) else src
    if img is None:
        raise FileNotFoundError(src)
    img = img.astype(np.float32)
    return np.clip((ink_darkness(img, background) - lo) / (hi - lo), 0, 1), img


def ink_darkness(img: np.ndarray, background: np.ndarray | None = None) -> np.ndarray:
    """How much darker than the bare paper each pixel is (0 = paper), mostly in green and red."""
    img = img.astype(np.float32)
    bg = paper_background(img) if background is None else background
    norm = np.clip(img / np.maximum(bg, 1), 0, 1.2)
    return 1 - (0.6 * norm[:, :, 1] + 0.4 * norm[:, :, 2])      # BGR: G and R channels
