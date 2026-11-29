"""Find lines on paper: the notebook's ruled lines and the answer lines printed in worksheets."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy.signal import find_peaks

from .ink import paper_background


def _read(src: str | np.ndarray) -> np.ndarray:
    img = cv2.imread(src) if isinstance(src, str) else src
    if img is None:
        raise FileNotFoundError(src)
    return img


def notebook_rules(src: str | np.ndarray, ink: np.ndarray, x0: int = 200, x1: int = 1360, strip: int = 80,
                   min_gap: int = 45) -> list[np.poly1d]:
    """Fit each light-blue ruled line of a notebook photo as y = f(x) (linear or quadratic).

    The page is cut into vertical strips; in each strip the row profile of
    "blue minus red" peaks on the rules. Peaks are then chained across strips and
    fitted robustly, which copes with the gentle curve of a page lying on a desk.
    """
    img = _read(src).astype(np.float32)
    n = img / np.maximum(paper_background(img), 1)
    cyan = np.clip((n[:, :, 0] - n[:, :, 2]) * 6, 0, 1)
    cyan[ink > 0.3] = 0                                         # ink would create false peaks
    pts = []
    for xs in range(x0, x1 - strip, strip // 2):
        prof = cv2.GaussianBlur(cyan[:, xs:xs + strip].sum(1).reshape(-1, 1), (1, 7), 0).ravel()
        peaks, _ = find_peaks(prof, distance=min_gap, height=prof.max() * 0.25)
        pts += [(xs + strip / 2, p) for p in peaks]
    pts = np.array(pts, float)

    lines, used = [], np.zeros(len(pts), bool)
    for i in np.argsort(pts[:, 1]):
        if used[i]:
            continue
        sel = np.abs(pts[:, 1] - pts[i, 1]) < 40
        cand = pts[sel & ~used]
        if len(cand) < 6:
            used[sel] = True
            continue
        a = np.polyfit(cand[:, 0], cand[:, 1], 1)
        for _ in range(3):
            near = (np.abs(np.polyval(a, pts[:, 0]) - pts[:, 1]) < 9) & ~used
            if near.sum() < 6:
                break
            a = np.polyfit(pts[near, 0], pts[near, 1], 2 if near.sum() > 12 else 1)
        used |= np.abs(np.polyval(a, pts[:, 0]) - pts[:, 1]) < 12
        lines.append(np.poly1d(a))
    lines.sort(key=lambda p: p(800))
    out: list[np.poly1d] = []
    for p in lines:                                             # drop near-duplicates
        if not out or p(800) - out[-1](800) > 30:
            out.append(p)
    return out


@dataclass
class PrintedLine:
    """A straight printed line in a photo: y = k[0] * x + k[1], spanning x0..x1 (pixels)."""
    x0: float
    x1: float
    k: tuple[float, float]

    def y(self, x: float) -> float:
        return float(np.polyval(self.k, x))

    @property
    def slope(self) -> float:
        return self.k[0]

    def scaled(self, f: float) -> PrintedLine:
        return PrintedLine(self.x0 * f, self.x1 * f, (self.k[0], self.k[1] * f))

    def with_span(self, x0: float | None = None, x1: float | None = None) -> PrintedLine:
        return PrintedLine(self.x0 if x0 is None else x0, self.x1 if x1 is None else x1, self.k)


def printed_lines(src: str | np.ndarray, min_width: int = 250) -> list[PrintedLine]:
    """Detect the long dark answer lines printed on a photographed worksheet (path or BGR array), top to bottom."""
    img = _read(src)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bg = cv2.medianBlur(g.astype(np.uint8), 41).astype(np.float32)
    dark = (np.clip((bg - g) / np.maximum(bg, 1), 0, 1) > 0.18).astype(np.uint8)
    hor = cv2.morphologyEx(dark, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (60, 1)))
    hor = cv2.dilate(hor, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(hor, 8)
    found = []
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if w < min_width or h > 25:
            continue
        ys, xs = np.nonzero((lab == i) & (dark > 0))
        k = np.polyfit(xs, ys, 1)
        found.append(PrintedLine(float(xs.min()), float(xs.max()), (float(k[0]), float(k[1]))))
    found.sort(key=lambda L: L.y((L.x0 + L.x1) / 2))
    return found
