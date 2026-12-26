"""Write on a photo of a blank sheet of paper.

1. `find_sheet` finds the sheet's four corners: the largest bright four-sided shape in the photo.
2. `write_on_sheet` lays the text out on invisible lines of a flat page the size of the sheet (A4 by
   default), then warps that ink onto the photo. Multiplied into the photo, the writing follows the
   sheet's perspective and takes on its shadows, like ink that was really there.
"""
from __future__ import annotations

import cv2
import numpy as np

from .compose import DARK_BLUE, accumulate, ink_on_photo
from .hand import Hand
from .rules import PrintedLine
from .worksheet import SIZES, write_on_lines

PX_PER_MM = 10                     # resolution of the flat page the text is laid out on
MARGINS_MM = (22, 14, 22, 14)      # left, right, top, bottom
MIN_SHEET = 0.2                    # the sheet must cover at least this share of the photo


def order_corners(pts) -> np.ndarray:
    """Four points as TL, TR, BR, BL."""
    p = np.float32(pts).reshape(4, 2)
    s, d = p.sum(1), np.diff(p, axis=1).ravel()
    return np.float32([p[s.argmin()], p[d.argmin()], p[s.argmax()], p[d.argmax()]])


def find_sheet(photo: np.ndarray) -> list[list[float]] | None:
    """Corners (TL, TR, BR, BL, photo pixels) of a sheet of paper lying on a darker surface, or None."""
    h, w = photo.shape[:2]
    f = 1000 / max(h, w)
    small = cv2.resize(photo, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    _, bright = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    c = max(contours, key=cv2.contourArea)
    if cv2.contourArea(c) < MIN_SHEET * small.shape[0] * small.shape[1]:
        return None
    hull = cv2.convexHull(c)
    for eps in (0.01, 0.02, 0.03, 0.05):
        quad = cv2.approxPolyDP(hull, eps * cv2.arcLength(hull, True), True)
        if len(quad) == 4:
            q = order_corners(quad)
            sh, sw = small.shape[:2]
            on_edge = (q[:, 0] < 0.01 * sw) | (q[:, 0] > 0.99 * sw) | (q[:, 1] < 0.01 * sh) | (q[:, 1] > 0.99 * sh)
            if on_edge.sum() >= 2:          # the paper runs off the photo: these are not the sheet's corners
                return None
            return (q / f).round(1).tolist()
    return None


def whole_photo(photo: np.ndarray) -> list[list[float]]:
    """The photo's own corners: for a sheet photographed so closely that it fills the frame."""
    h, w = photo.shape[:2]
    return [[0.0, 0.0], [w - 1.0, 0.0], [w - 1.0, h - 1.0], [0.0, h - 1.0]]


def _lines(page_mm: tuple[float, float], line_mm: float) -> list[PrintedLine]:
    left, right, top, bottom = (m * PX_PER_MM for m in MARGINS_MM)
    w, h = page_mm[0] * PX_PER_MM, page_mm[1] * PX_PER_MM
    sp = line_mm * PX_PER_MM
    return [PrintedLine(left, w - right, (0.0, float(y))) for y in np.arange(top, h - bottom + 1, sp)]


def write_on_sheet(photo: np.ndarray, hand: Hand, text: str, quad, rng: np.random.Generator, *,
                   page_mm: tuple[float, float] = (210.0, 297.0), line_mm: float = 7.0, size: float = 0.95,
                   ink=DARK_BLUE, indent: bool = True, up: int = 1) -> tuple[np.ndarray, float]:
    """Write `text` (one paragraph per line) inside the sheet `quad`. Returns (BGR photo x `up`, size used).

    The writing shrinks step by step below `size` if it would not fit on the sheet; if it does not fit
    even at the smallest size, a ValueError says so.
    """
    paragraphs = [p.strip() for p in text.replace("\r", "").split("\n") if p.strip()]
    if not paragraphs:
        raise ValueError("There is no text to write.")
    q = order_corners(quad)
    if np.linalg.norm(q[1] - q[0]) > np.linalg.norm(q[3] - q[0]):     # the sheet lies sideways in the photo
        page_mm = (max(page_mm), min(page_mm))
    lines, sp = _lines(page_mm, line_mm), line_mm * PX_PER_MM
    for s in [size] + [s for s in SIZES if s < size]:
        state = rng.bit_generator.state
        placed = write_on_lines(hand, lines, paragraphs, sp, rng, size=s, indent=indent)
        if placed is not None:
            break
        rng.bit_generator.state = state
    else:
        raise ValueError("The text does not fit on one sheet, even written small. "
                         "Shorten it or choose a smaller line spacing.")

    W, H = round(page_mm[0] * PX_PER_MM), round(page_mm[1] * PX_PER_MM)
    alpha = accumulate((H, W), placed[0])
    alpha = cv2.GaussianBlur(cv2.dilate(alpha, np.ones((2, 2), np.float32)), (3, 3), 0.9) ** 0.8
    alpha = np.clip(alpha * (1 - 0.12 * rng.random(alpha.shape, dtype=np.float32)), 0, 1)

    big = photo if up == 1 else cv2.resize(photo, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    # shrink the flat page to about the sheet's size in the photo first: warping interpolates, it does
    # not average, so thin strokes would break up if the warp itself had to shrink them a lot
    f = min(1.0, max(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[3])) * up / W)
    if f < 1:
        alpha = cv2.resize(alpha, (round(W * f), round(H * f)), interpolation=cv2.INTER_AREA)
    h, w = alpha.shape
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), q * up)
    warped = cv2.warpPerspective(alpha, M, (big.shape[1], big.shape[0]), flags=cv2.INTER_LINEAR)
    return ink_on_photo(big, np.clip(warped, 0, 1), ink), s
