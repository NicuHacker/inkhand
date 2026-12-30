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


class Curve:
    """A ruled line that may bend: y sampled on a shared grid of x positions, linear in between.

    Curves on the same grid can be shifted (`c + dy`) and blended (`a.blend(b, t)`), which is how
    missing lines are filled in between, above and below the ones that were found.
    """

    def __init__(self, xs: np.ndarray, ys: np.ndarray, seen: np.ndarray | None = None):
        self.xs, self.ys = np.asarray(xs, float), np.asarray(ys, float)
        #: Where the line was actually seen in the photo (per x sample); None for a line filled in.
        self.seen = None if seen is None else np.asarray(seen, bool)

    def __call__(self, x):
        return np.interp(x, self.xs, self.ys)

    def __add__(self, dy: float) -> Curve:
        return Curve(self.xs, self.ys + dy)

    def __sub__(self, dy: float) -> Curve:
        return Curve(self.xs, self.ys - dy)

    def blend(self, other: Curve, t: float) -> Curve:
        return Curve(self.xs, self.ys + (other.ys - self.ys) * t)


def notebook_rule_curves(src: str | np.ndarray, ink: np.ndarray, spacing: float, x0: int, x1: int,
                         strip: int = 60, background: np.ndarray | None = None) -> list[Curve]:
    """Follow each light-blue ruled line across the page, strip by strip, as a `Curve` (top to bottom).

    Unlike `notebook_rules`, nothing assumes the lines are straight or gently curved: each line is
    traced from one strip to the next, so pages that bend near the spine or bulge at the bottom work.
    `spacing` is the approximate distance between the lines in pixels.
    """
    img = _read(src).astype(np.float32)
    n = img / np.maximum(paper_background(img) if background is None else background, 1)
    cyan = np.clip((n[:, :, 0] - n[:, :, 2]) * 6, 0, 1)
    cyan[ink > 0.3] = 0
    centers = np.arange(x0 + strip // 2, x1 - strip // 2, strip // 2)
    peaks: list[np.ndarray] = []
    for c in centers:
        prof = cv2.GaussianBlur(cyan[:, c - strip // 2:c + strip // 2].sum(1).reshape(-1, 1), (1, 5), 0).ravel()
        top = prof.max()
        found = find_peaks(prof, distance=max(3, int(0.6 * spacing)), height=top * 0.25)[0] if top > 0 else []
        peaks.append(np.asarray(found, float))
    S = len(centers)
    used = [np.zeros(len(p), bool) for p in peaks]
    tol, max_miss = 0.22 * spacing, 4

    def follow(s0: int, y0: float) -> np.ndarray:
        ys = np.full(S, np.nan)
        ys[s0] = y0
        for step in (1, -1):
            y, slope, miss, s = y0, 0.0, 0, s0 + step
            while 0 <= s < S and miss < max_miss:
                pred = y + slope * step
                p = peaks[s]
                j = int(np.argmin(np.abs(p - pred))) if len(p) else -1
                if j >= 0 and abs(p[j] - pred) < tol:
                    slope = 0.7 * slope + 0.3 * (p[j] - y) * step
                    y, miss = p[j], 0
                    ys[s] = y
                    used[s][j] = True
                else:
                    y, miss = pred, miss + 1
                s += step
        return ys

    tracks: list[np.ndarray] = []
    order = sorted(range(S), key=lambda s: (-len(peaks[s]), abs(s - S // 2)))
    for s in order:                                  # seed from the richest strips first
        for j in range(len(peaks[s])):
            if used[s][j]:
                continue
            used[s][j] = True
            ys = follow(s, peaks[s][j])
            if np.count_nonzero(~np.isnan(ys)) >= max(6, 0.4 * S):
                tracks.append(ys)

    curves: list[Curve] = []
    for ys in tracks:
        ok = ~np.isnan(ys)
        filled = np.interp(np.arange(S), np.nonzero(ok)[0], ys[ok])
        # A three-point median removes a stray peak without flattening the line's bends.
        sm = filled.copy()
        sm[1:-1] = np.median(np.stack([filled[:-2], filled[1:-1], filled[2:]]), 0)
        curves.append(Curve(centers, sm, seen=ok))
    curves.sort(key=lambda c: float(np.median(c.ys)))
    out: list[Curve] = []
    for c in curves:                                 # the same line traced twice
        if out and np.median(np.abs(c.ys - out[-1].ys)) < 0.35 * spacing:
            continue
        out.append(c)
    return out
