"""Read a guided alphabet page: handwriting on any lined notebook page, written in a fixed order.

The guide (`GUIDE`) says what goes on each line of each page: every character three times, with a
clear gap between the groups ("AAA   aaa"). Nothing about the page is measured by hand:

1. the photo is scaled so that its ruled lines are `SP` pixels apart, like the original sheet;
2. the page is told apart from the desk by texture, and the ruled lines are traced across it
   (`notebook_rule_curves`), with gaps in them filled in;
3. the ink mask is tuned to the pen (a pale ballpoint is about as dark as the ruled lines, so
   those are blanked out where they run);
4. every piece of ink is given to the ruled line it sits on; accents above a capital (Ă), the
   commas under Ș/Ț and the loose ends of looped descenders go with the letter they belong to;
5. a page written in two columns is split at the gutter between them, and the lines that carry
   writing are matched, column by column and top to bottom, with the lines of the guide;
6. each line is split into its groups at its widest gaps, and each group into its three versions.

A line that does not split cleanly is reported instead of guessed, so a person can check it.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from scipy.signal import find_peaks

from .extract import DESCENDERS, Cutter, save_glyph
from .ink import ink_darkness, ink_mask, paper_background
from .rules import Curve, notebook_rule_curves

SP = 74.0                 # line spacing every guided page is scaled to (that of the original sheet), px
VARIANTS = 3              # each character is written this many times

#: What to write, page by page and line by line. Each string is one line: every character in it is
#: written VARIANTS times, with a clear gap after each group.
GUIDE: dict[int, list[str]] = {
    1: ["Aa", "Ăă", "Ââ", "Bb", "Cc", "Dd", "Ee", "Ff", "Gg", "Hh", "Ii", "Îî", "Jj", "Kk", "Ll", "Mm",
        "01", "23", "45", "67", "89"],
    2: ["Nn", "Oo", "Pp", "Qq", "Rr", "Ss", "Șș", "Tt", "Țț", "Uu", "Vv", "Ww", "Xx", "Yy", "Zz",
        ".?", "!-", "()", "\"'", "/+", "=%"],
}

BELOW_MARKS = set("ȘșȚț")                         # a separate mark sits under the baseline
ON_RULE = DESCENDERS | BELOW_MARKS | set(".,;:!?-()\"'/+=%")   # baseline = the ruled line itself

# Status of a guide line after reading.
OK, UNSURE, UNCLEAR, MISSING = "ok", "unsure", "unclear", "missing"

DARK_PEN = 0.65            # darkness of a typical dark ballpoint's strokes (75th percentile)
INK_HIGH, INK_LOW = 0.42, 0.25   # ink mask thresholds: clear ink, and faint ink joined to it
GUTTER = 1.2              # the narrowest gap between two columns of writing, in line spacings
Line = tuple[int, int]    # a written line: (column, ruled line)


def guide_lines(page: int) -> list[str]:
    if page not in GUIDE:
        raise ValueError(f"The guide has pages {', '.join(map(str, GUIDE))}; there is no page {page}.")
    return GUIDE[page]


def _cyan(img: np.ndarray, ink: np.ndarray, background: np.ndarray) -> np.ndarray:
    """How strongly each pixel looks like a light-blue ruled line (ink removed)."""
    n = img.astype(np.float32) / np.maximum(background, 1)
    cyan = np.clip((n[:, :, 0] - n[:, :, 2]) * 6, 0, 1)
    cyan[ink > 0.3] = 0
    return cyan


def _reddish(img: np.ndarray, background: np.ndarray) -> np.ndarray:
    """Pixels that are clearly red or pink (margin lines), as opposed to blue or black ink."""
    n = img.astype(np.float32) / np.maximum(background, 1)
    return (n[:, :, 2] - n[:, :, 0]) > 0.12


def _long_lines(ink: np.ndarray) -> np.ndarray:
    """A mask of straight, nearly vertical lines running down most of the page (margin lines).

    No letter is taller than about two line spacings, so a straight line that covers a large part of
    the page's height, even broken where the ruled lines cross it, is not handwriting. For each small
    tilt, ink pixels are sheared upright and counted per 3-pixel column (rows covered, not pixels).
    """
    h, w = ink.shape
    ys, xs = np.nonzero(ink > 0.2)
    out = np.zeros((h, w), bool)
    if not len(xs):
        return out
    for deg in np.arange(-4.0, 4.01, 0.5):
        t = np.tan(np.radians(deg))
        cols = np.round(xs - t * (ys - h / 2)).astype(int) // 3
        ok = (cols >= 0) & (cols < w // 3 + 1)
        pairs = np.unique(cols[ok] * h + ys[ok])                 # distinct (column, row) pairs
        rows = np.bincount(pairs // h, minlength=w // 3 + 1)
        for c in np.nonzero(rows > 0.45 * h)[0]:
            near = ok & (np.abs(cols - c) <= 2)
            out[ys[near], xs[near]] = True
    return out


def _paper(img: np.ndarray) -> np.ndarray:
    """Where the page is, as opposed to the desk around it.

    Brightness alone cannot tell them apart (a light, speckled desk is as bright as paper in shadow),
    but texture can: blank paper is smooth even in shadow, while wood, stone or fabric is grainy at
    every scale. Writing is grainy too, but it lies inside the page, so the page is taken as the
    outline (convex hull) around the large smooth areas.
    """
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(w // 4, 1), max(h // 4, 1)), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(g, (5, 5))
    sd = np.sqrt(np.maximum(cv2.blur(g * g, (5, 5)) - mu * mu, 0))
    grain = np.clip(sd / np.maximum(mu, 1) * 1000, 0, 255).astype(np.uint8)   # in 0.1 % of brightness
    grain = cv2.medianBlur(grain, 21)                    # about one line spacing: rules and ink drop out
    sh, sw = g.shape
    centre = float(np.median(g[sh // 4:3 * sh // 4, sw // 4:3 * sw // 4]))
    bright = cv2.medianBlur(g.astype(np.uint8), 21) > 0.45 * centre
    smooth = ((grain < 60) & bright).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(smooth, 8)
    if n <= 1:
        return np.ones((h, w), bool)
    areas = st[1:, cv2.CC_STAT_AREA]
    big = 1 + np.nonzero(areas >= 0.15 * areas.max())[0]          # both pages of an open notebook
    ys, xs = np.nonzero(np.isin(lab, big))
    hull = cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32))
    page = np.zeros((sh, sw), np.uint8)
    cv2.fillConvexPoly(page, hull, 1)
    page = cv2.resize(page, (w, h), interpolation=cv2.INTER_NEAREST)
    page = cv2.erode(page, np.ones((45, 45), np.uint8))   # keep away from the page's edge
    return page.astype(bool)


def _pen_mask(darkness: np.ndarray, paper: np.ndarray) -> np.ndarray:
    """The soft ink mask, with its thresholds set by how dark this pen writes.

    The fixed thresholds of `ink_mask` suit a dark blue or black ballpoint. A light pen leaves
    strokes so pale that letters fall apart under them, so the thresholds are scaled down by how
    pale the writing is (judged by its darker strokes), never below where the ruled lines start.
    """
    inky = darkness[paper & (darkness > 0.25)]
    pen = float(np.percentile(inky, 75)) if inky.size > 100 else DARK_PEN
    scale = min(1.0, pen / DARK_PEN)
    lo, hi = max(0.24, 0.30 * scale), max(0.40, 0.58 * scale)
    return np.clip((darkness - lo) / (hi - lo), 0, 1)


def _line_spacing(img: np.ndarray) -> float | None:
    """Rough spacing of the ruled lines, from the row profile of a central strip of the page."""
    bg = paper_background(img.astype(np.float32))
    ink, _ = ink_mask(img, background=bg)
    cyan = _cyan(img, ink, bg)
    w = cyan.shape[1]
    prof = cv2.GaussianBlur(cyan[:, int(0.35 * w):int(0.65 * w)].sum(1).reshape(-1, 1), (1, 5), 0).ravel()
    if prof.max() <= 0:
        return None
    peaks, _ = find_peaks(prof, distance=12, height=prof.max() * 0.25)
    if len(peaks) < 5:
        return None
    gaps = np.diff(peaks)
    sp = float(np.median(gaps))
    # Keep only the gaps close to the typical one (a missed line doubles a gap) and average them.
    near = gaps[np.abs(gaps - sp) < 0.25 * sp]
    return float(near.mean()) if len(near) >= 3 else sp


NO_RULES = ("No ruled lines were found in this photo. Write on lined notebook paper, and photograph the "
            "whole page from above in good light.")


def normalize(img: np.ndarray) -> tuple[np.ndarray, float]:
    """Scale a photo so its ruled lines are SP pixels apart. Returns (image, factor applied)."""
    f0 = 1512 / img.shape[1]
    small = cv2.resize(img, None, fx=f0, fy=f0, interpolation=cv2.INTER_AREA if f0 < 1 else cv2.INTER_CUBIC)
    sp0 = _line_spacing(small)
    if sp0 is None or sp0 < 18:
        raise ValueError(NO_RULES)
    f = f0 * SP / sp0
    if not 0.05 < f < 6:
        raise ValueError(NO_RULES)
    out = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    return out, f


def _complete(rules: list[Curve], height: int) -> list[Curve]:
    """Drop near-duplicate rules, fill in the ones that were missed, and extend them to the page edges."""
    def mid(c: Curve) -> float:
        return float(np.median(c.ys))
    rules = sorted(rules, key=mid)
    kept: list[Curve] = []
    for c in rules:
        if not kept or mid(c) - mid(kept[-1]) > 0.6 * SP:
            kept.append(c)
    if not kept:
        return []
    out = [kept[0]]
    for c in kept[1:]:
        a = out[-1]
        k = int(round((mid(c) - mid(a)) / SP))
        for j in range(1, k):                   # lines missed between two found ones
            out.append(a.blend(c, j / k))
        out.append(c)
    while out[0].ys.min() - SP > 0.3 * SP:       # up to the top of the photo
        out.insert(0, out[0] - SP)
    while out[-1].ys.max() + SP < height - 0.1 * SP:  # and down to the bottom
        out.append(out[-1] + SP)
    return out


class GuidedSheet(Cutter):
    """One photographed page of the guide. `run()` cuts out the glyphs and reports every line."""

    def __init__(self, image: str | np.ndarray, lines: list[str], variants: int = VARIANTS):
        src = cv2.imread(image) if isinstance(image, str) else image
        if src is None:
            raise FileNotFoundError(image)
        self.lines, self.k = lines, variants
        self.img, self.f = normalize(src)
        bg = paper_background(self.img.astype(np.float32))
        paper = _paper(self.img)
        dark = ink_darkness(self.img, bg)
        self.m = np.clip((dark - 0.30) / 0.28, 0, 1)     # what is read: ink_mask's thresholds
        self.alpha = _pen_mask(dark, paper)              # what is cut out: tuned to this pen
        not_writing = _long_lines(self.m) | _reddish(self.img, bg) | ~paper   # margin lines, pink, the desk
        self.m[not_writing] = 0
        self.alpha[not_writing] = 0
        h, w = self.m.shape
        found = notebook_rule_curves(self.img, self.m, SP, x0=int(0.04 * w), x1=int(0.96 * w), background=bg)
        self.rules = _complete(found, h)
        if len(self.rules) < 3:
            raise ValueError(NO_RULES)
        # Writing sits on the ruled part of the page: nothing far above its first line or below its last.
        top = min(found, key=lambda c: float(np.median(c.ys)))
        bottom = max(found, key=lambda c: float(np.median(c.ys)))
        self.ruled = (top - 1.5 * SP, bottom + 1.2 * SP)
        # A pale pen is about as dark as the ruled lines, so the pen-tuned mask leaves them out.
        band = np.zeros((h, w), np.uint8)
        xs = np.arange(w)
        for c in self.rules:
            ys = np.round(c(xs)).astype(np.int32)
            cv2.polylines(band, [np.stack([xs, ys], 1)], False, 1, thickness=7)
        self.alpha[(band > 0) & (self.m <= INK_HIGH)] = 0
        # From here on letters are read with it too, but only where they hold some clearly dark ink:
        # a pale pen's strokes join up, while lines on the facing page and shadows stay out.
        self.seed = self.m > INK_HIGH
        self.m = self.alpha
        self._components()
        self._assign()
        self._split_columns()
        self._join_hanging_pieces()

    # -- ink ---------------------------------------------------------------------------------
    def _rule_y(self, r: int, x: float) -> float:
        return float(self.rules[r](x))

    def _components(self):
        n, lab = cv2.connectedComponents((self.m > INK_HIGH).astype(np.uint8), connectivity=8)
        seeded = np.zeros(n, bool)
        seeded[np.unique(lab[self.seed])] = True
        seeded[0] = False
        b = seeded[lab].astype(np.uint8)
        self.n, self.lab, self.st, self.cen = cv2.connectedComponentsWithStats(b, 8)
        self.area = self.st[:, cv2.CC_STAT_AREA]
        h, w = self.m.shape
        keep = np.zeros(self.n, bool)
        for i in range(1, self.n):
            x, y, cw, ch, a = self.st[i]
            if a < 6 or ch > 2.6 * SP or cw > 8 * SP:            # crumbs, margin lines, page edges
                continue
            if x <= 1 or y <= 1 or x + cw >= w - 1 or y + ch >= h - 1:   # cut off by the photo's edge
                continue
            cx, cy = self.cen[i]
            if not self.ruled[0](cx) <= cy <= self.ruled[1](cx):
                continue                                         # off the ruled part of the page
            if ch <= 2 or (ch <= 5 and cw >= 2 * ch and min(abs(cy - p(cx)) for p in self.rules) < 0.12 * SP):
                continue                                         # a leftover of a ruled line (pen strokes are thicker)
            if max(cw, ch) < 0.06 * SP or (cw <= 2 and ch >= 0.5 * SP):
                continue                                         # a speck, or a sliver of a margin line
            keep[i] = True
        self.ids = np.nonzero(keep)[0]

    def _box(self, i):
        x, y, w, h = self.st[i][:4]
        return x, y, x + w, y + h

    def _assign(self):
        """Give every component the index of the ruled line it sits on (its baseline rule)."""
        tall = [i for i in self.ids if self.st[i][3] >= 0.3 * SP]
        med = float(np.median(self.area[tall])) if tall else 1.0
        self.small = {i for i in self.ids if self.area[i] < 0.3 * med and self.st[i][3] < 0.4 * SP}
        self.rule_of: dict[int, int] = {}
        for i in self.ids:
            x0, y0, x1, y1 = self._box(i)
            cx, ref = (x0 + x1) / 2, y0 + 0.25 * (y1 - y0)       # the upper body: robust to descenders
            r = sum(self._rule_y(j, cx) <= ref for j in range(len(self.rules)))
            if r < len(self.rules):
                self.rule_of[i] = r
        # A small piece goes with the nearest letter just above or below it: accents above a letter
        # can reach over the ruled line above it (the breve of Ă), and the end of a looped descender
        # (f, g) can come loose below the ruled line its letter sits on.
        for s in self.small:
            if s not in self.rule_of:
                continue
            sx0, sy0, sx1, sy1 = self._box(s)
            best, gap = None, 0.4 * SP
            for c in self.ids:
                if c in self.small or c not in self.rule_of:
                    continue
                cx0, cy0, cx1, cy1 = self._box(c)
                if cx1 < sx0 - 0.1 * SP or cx0 > sx1 + 0.1 * SP:
                    continue
                below, above = cy0 - sy1, sy0 - cy1        # s above letter c / s hanging under letter c
                for g, limit in ((below, 0.4 * SP), (above, 0.2 * SP)):
                    if -0.1 * SP <= g < min(gap, limit):
                        best, gap = c, g
            if best is not None:
                self.rule_of[s] = self.rule_of[best]

    def _join_hanging_pieces(self):
        """A ruled line with almost no ink of its own, all of it hanging just under the letters of
        the line above (the loose ends of looped f and g descenders, a comma under Ț), is part of
        that line, not a line of writing."""
        ink: dict[Line, int] = {}
        for i in self.rule_of:
            line = self.line_of(i)
            ink[line] = ink.get(line, 0) + int(self.area[i])
        if len(ink) < 2:
            return
        typical = float(np.median(list(ink.values())))
        for col, r in sorted(ink):
            if ink[(col, r)] >= 0.25 * typical or (col, r - 1) not in ink:
                continue
            pieces, above = self._ids((col, r)), self._ids((col, r - 1))
            moves = {}
            for s in pieces:
                sx0, sy0, sx1, _ = self._box(s)
                for c in above:
                    cx0, _, cx1, cy1 = self._box(c)
                    if cx1 >= sx0 - 0.1 * SP and cx0 <= sx1 + 0.1 * SP and -0.1 * SP <= sy0 - cy1 <= 0.35 * SP:
                        moves[s] = r - 1
                        break
            if len(moves) == len(pieces):
                self.rule_of.update(moves)

    def _split_columns(self):
        """Find columns of writing: a small notebook page often holds the guide in two columns.

        A gutter is a band at least `GUTTER` wide that no writing crosses. Splitting there must also
        bring the number of written lines closer to the number the guide asks for: on a page written
        in one column the same lines would only be cut in two, and that never helps.
        """
        self.gutters: list[float] = []
        body = [i for i in self.rule_of if i not in self.small]
        if len(body) < 2:
            return
        x0 = min(int(self.st[i][0]) for i in body)
        x1 = max(int(self.st[i][0] + self.st[i][2]) for i in body)
        cover = np.zeros(x1 - x0 + 1, int)
        for i in body:
            cover[self.st[i][0] - x0:self.st[i][0] + self.st[i][2] - x0] += 1
        empty = np.concatenate([[0], (cover == 0).astype(int), [0]])
        starts, ends = np.nonzero(np.diff(empty) == 1)[0], np.nonzero(np.diff(empty) == -1)[0]
        gaps = [x0 + (a + b) / 2 for a, b in zip(starts, ends, strict=True) if b - a >= GUTTER * SP]

        # A narrow strip at either edge (the shadow at the spine, a smudge) is not writing: on each
        # line, a column of the guide is at least two groups wide.
        cols = sorted({self._col(i, gaps) for i in body})
        for c in {cols[0], cols[-1]} if len(cols) > 1 else ():
            strip = [i for i in body if self._col(i, gaps) == c]
            spans = [max(self.st[i][0] + self.st[i][2] for i in strip if self.rule_of[i] == r)
                     - min(self.st[i][0] for i in strip if self.rule_of[i] == r)
                     for r in {self.rule_of[i] for i in strip}]
            if float(np.median(spans)) < 1.0 * SP:
                for i in [i for i in self.rule_of if self._col(i, gaps) == c]:
                    del self.rule_of[i]
        body = [i for i in self.rule_of if i not in self.small]
        left = min(self.st[i][0] for i in body)
        right = max(self.st[i][0] + self.st[i][2] for i in body)
        gaps = [g for g in gaps if left < g < right]

        def split(gutters):
            """(written lines, fewest lines in a column) for these gutters."""
            cols = {self._col(i, gutters) for i in body}
            rules = [{self.rule_of[i] for i in body if self._col(i, gutters) == c} for c in cols]
            return sum(map(len, rules)), min(map(len, rules))

        want = len(self.lines)
        best, best_off = [], abs(split([])[0] - want)
        for g in [[g] for g in gaps] + ([gaps] if len(gaps) > 1 else []):
            n, thinnest = split(g)
            if thinnest >= 3 and abs(n - want) < best_off:
                best, best_off = g, abs(n - want)
        self.gutters = best

    @staticmethod
    def _col_at(x: float, gutters: list[float]) -> int:
        return sum(x > g for g in gutters)

    def _col(self, i: int, gutters: list[float] | None = None) -> int:
        x, _, w, _ = self.st[i][:4]
        return self._col_at(x + w / 2, self.gutters if gutters is None else gutters)

    def line_of(self, i: int) -> Line | None:
        """The written line a component belongs to: (column, ruled line), or None."""
        r = self.rule_of.get(i)
        return None if r is None else (self._col(i), r)

    def _ids(self, line: Line) -> list[int]:
        return [i for i in self.rule_of if self.line_of(i) == line]

    def _attach_marks_below(self, line: Line):
        """Move the commas under Ș/Ț (they sit below the ruled line) back to `line`."""
        col, r = line
        for s in self.small:
            if self.line_of(s) != (col, r + 1):
                continue
            sx0, sy0, sx1, _ = self._box(s)
            cx = (sx0 + sx1) / 2
            if not -0.1 * SP <= sy0 - self._rule_y(r, cx) <= 0.6 * SP:
                continue
            for c in self.ids:
                if c in self.small or self.line_of(c) != line:
                    continue
                cx0, _, cx1, cy1 = self._box(c)
                if cx1 >= sx0 - 0.15 * SP and cx0 <= sx1 + 0.15 * SP and -0.1 * SP <= sy0 - cy1 < 0.5 * SP:
                    self.rule_of[s] = r
                    break

    # -- lines and groups ----------------------------------------------------------------
    def written_lines(self) -> list[Line]:
        """The lines that carry writing: column by column, each top to bottom."""
        ink: dict[Line, int] = {}
        for i in self.rule_of:
            line = self.line_of(i)
            ink[line] = ink.get(line, 0) + int(self.area[i])
        if not ink:
            return []
        floor = max(0.03 * SP * SP, 0.12 * float(np.median(list(ink.values()))))
        return sorted(line for line, a in ink.items() if a >= floor)

    def _groups(self, line: Line, n: int) -> tuple[list[list[int]], str]:
        """Split the ink of `line` into n groups of about `k` letters each.

        The ink is first gathered into clusters (pieces that overlap left to right, so dots and
        accents stay with their letter). Then a small dynamic programme picks the cuts: every group
        should hold `k` letters (a wide cluster counts as several touching letters), and cuts should
        fall in wide gaps.
        """
        comps = sorted(self._ids(line), key=lambda i: self.st[i][0])
        clusters: list[list] = []                    # [x0, x1, ids]
        for i in comps:
            x0, _, x1, _ = self._box(i)
            if clusters and x0 <= clusters[-1][1]:
                clusters[-1][1] = max(clusters[-1][1], x1)
                clusters[-1][2].append(i)
            else:
                clusters.append([x0, x1, [i]])
        clusters = self._drop_specks(clusters)
        m = len(clusters)
        if m < n:
            return [], UNCLEAR
        widths = np.array([max(cl[1] - cl[0], 1) for cl in clusters], float)
        letters = self._letter_counts(widths, n * self.k)
        gaps = np.array([clusters[j + 1][0] - clusters[j][1] for j in range(m - 1)], float)
        csum = np.concatenate([[0], np.cumsum(letters)])

        clear_cuts = self._clear_cuts(gaps, n)
        if clear_cuts is not None:                   # the gaps between groups stand out: cut there
            starts = [0] + [j + 1 for j in clear_cuts]
            bounds = list(zip(starts, starts[1:] + [m], strict=True))
            return self._finish(clusters, bounds, gaps, csum)

        def cost(i, j):                              # clusters i..j-1 as one group
            return float((csum[j] - csum[i] - self.k) ** 2)

        INF = float("inf")
        best = np.full((n + 1, m + 1), INF)
        back = np.zeros((n + 1, m + 1), int)
        best[0][0] = 0.0
        for g in range(1, n + 1):
            for j in range(g, m - (n - g) + 1):
                for i in range(g - 1, j):
                    if best[g - 1][i] == INF:
                        continue
                    bonus = 2.0 * gaps[i - 1] / SP if i > 0 else 0.0
                    v = best[g - 1][i] + cost(i, j) - bonus
                    if v < best[g][j]:
                        best[g][j], back[g][j] = v, i
        bounds, j = [], m
        for g in range(n, 0, -1):
            i = int(back[g][j])
            bounds.append((i, j))
            j = i
        bounds.reverse()
        return self._finish(clusters, bounds, gaps, csum)

    @staticmethod
    def _clear_cuts(gaps: np.ndarray, n: int) -> list[int] | None:
        """The n-1 widest gaps, when they are wide and clearly wider than every other gap.

        A thin pen breaks letters into many small pieces, which makes counting letters by width
        unreliable; the gaps a writer leaves between groups are a steadier sign.
        """
        if n < 2 or len(gaps) < n - 1:
            return None
        order = np.argsort(-gaps, kind="stable")
        widest = gaps[order[n - 2]]                  # the narrowest of the cuts
        rest = gaps[order[n - 1]] if len(gaps) > n - 1 else 0.0
        if widest < 0.5 * SP or widest < 1.6 * rest:
            return None
        return sorted(int(j) for j in order[:n - 1])

    def _finish(self, clusters, bounds, gaps, csum) -> tuple[list[list[int]], str]:
        groups = [[i for cl in clusters[a:b] for i in cl[2]] for a, b in bounds]
        cuts = [gaps[a - 1] for a, _ in bounds[1:]]
        inside = [gaps[t] for a, b in bounds for t in range(a, b - 1)]
        counts_ok = all(csum[b] - csum[a] == self.k for a, b in bounds)
        clear = not cuts or not inside or min(cuts) > 1.1 * float(np.median(inside))
        return groups, OK if counts_ok and clear else UNSURE

    @staticmethod
    def _letter_counts(widths: np.ndarray, total: int) -> np.ndarray:
        """How many touching letters each cluster holds, judged by its width.

        The letter width that makes the counts add up to `total` is used when there is one (the
        middle of the range of such widths); otherwise the median cluster width.
        """
        def counts(typical):
            return np.maximum(1, np.round(widths / typical))
        cands = sorted({w / j for w in widths for j in range(1, 6)})
        fits = [t for t in cands if counts(t).sum() == total]
        typical = float(np.sqrt(fits[0] * fits[-1])) if fits else float(np.median(widths))
        if fits and counts(typical).sum() != total:
            typical = fits[len(fits) // 2]
        return counts(typical)

    def _drop_specks(self, clusters: list[list]) -> list[list]:
        """Leave out tiny bits of ink standing apart from the writing (dirt, a stray dot, a shadow)."""
        if len(clusters) < 3:
            return clusters
        areas = np.array([sum(int(self.area[i]) for i in cl[2]) for cl in clusters], float)
        tiny = areas < 0.15 * float(np.median(areas))
        keep = np.ones(len(clusters), bool)
        j = 0
        while j < len(clusters):
            if not tiny[j]:
                j += 1
                continue
            e = j
            while e + 1 < len(clusters) and tiny[e + 1]:
                e += 1
            left = clusters[j][0] - clusters[j - 1][1] if j else np.inf
            right = clusters[e + 1][0] - clusters[e][1] if e + 1 < len(clusters) else np.inf
            total, med = areas[j:e + 1].sum(), float(np.median(areas))
            if total < 0.15 * med or (min(left, right) > 0.8 * SP and total < 0.3 * med):
                keep[j:e + 1] = False
            j = e + 1
        return [cl for cl, k in zip(clusters, keep, strict=True) if k]

    def _local(self, ids) -> tuple[Cutter, int, int]:
        """The components `ids` in a crop around them (cutting full-page masks per letter is slow)."""
        x0, y0, x1, y1 = self._union(ids)
        x0, y0 = max(x0 - 4, 0), max(y0 - 4, 0)
        c = Cutter()
        c.m, c.lab = self.m[y0:y1 + 4, x0:x1 + 4], self.lab[y0:y1 + 4, x0:x1 + 4]
        c.alpha = self.alpha[y0:y1 + 4, x0:x1 + 4]
        c.st = self.st.copy()
        c.st[:, 0] -= x0
        c.st[:, 1] -= y0
        c.cen, c.area = self.cen - [x0, y0], self.area
        return c, x0, y0

    @staticmethod
    def _with_faint_ink(m: np.ndarray, part: np.ndarray) -> np.ndarray:
        """A variant's ink plus the faint strokes that continue it (a light ballpoint, a pen running
        dry), so the letter does not fall apart. Only faint ink touching the variant and close to it
        is added: not the ruled lines, and not a neighbour."""
        near = cv2.dilate(part.astype(np.uint8), np.ones((13, 13), np.uint8)) > 0
        n, lab = cv2.connectedComponents(((m > INK_LOW) & near).astype(np.uint8), connectivity=8)
        touching = np.zeros(n, bool)
        touching[np.unique(lab[part > 0])] = True
        touching[0] = False
        return (part > 0) | touching[lab]

    def _baseline(self, ch: str, r: int, part: np.ndarray, ox: int = 0, oy: int = 0) -> float:
        """Baseline of one variant, in the coordinates of `part` (a crop at ox, oy)."""
        ys, xs = np.nonzero(part)
        rule = self._rule_y(r, float(xs.mean()) + ox) - oy
        if ch in ON_RULE:
            return rule
        bottom = float(np.percentile(ys, 99))
        return bottom if abs(bottom - rule) < 0.3 * SP else rule

    def _orig(self, box) -> list[int]:
        """A box in normalized pixels, in the pixels of the photo as uploaded."""
        return [int(round(v / self.f)) for v in box]

    def run(self, out_dir: str | Path) -> dict:
        out_dir = Path(out_dir)
        (out_dir / "raw").mkdir(parents=True, exist_ok=True)
        lib: dict[str, list] = {}
        written = self.written_lines()
        report_lines, missing = [], []
        for li, chars in enumerate(self.lines):
            if li >= len(written):
                report_lines.append({"chars": chars, "status": MISSING, "box": None, "groups": []})
                missing += list(chars)
                continue
            line = written[li]
            r = line[1]
            if set(chars) & BELOW_MARKS:
                self._attach_marks_below(line)
            groups, status = self._groups(line, len(chars))
            line_ids = self._ids(line)
            line_box = self._union(line_ids)
            out_groups = []
            if status == UNCLEAR:
                missing += list(chars)
            for ch, ids in zip(chars, groups, strict=False):
                local, ox, oy = self._local(ids)
                parts = [self._with_faint_ink(local.alpha, p) for p in local._split(ids, self.k) if p.any()]
                for part in parts:
                    save_glyph(out_dir, lib, local.alpha, ch, part, self._baseline(ch, r, part, ox, oy), SP)
                out_groups.append({"char": ch, "box": self._orig(self._union(ids)), "variants": len(parts)})
            report_lines.append({"chars": chars, "status": status, "box": self._orig(line_box) if line_box else None,
                                 "groups": out_groups})
        extra = max(0, len(written) - len(self.lines))
        warnings = []
        if extra:
            warnings.append(f"{extra} more line{'s' if extra > 1 else ''} with writing than the guide asks "
                            "for; the extra lines were left out.")
        report = {"line_spacing": SP, "scale": self.f, "lines": report_lines, "extra_lines": extra,
                  "warnings": warnings}
        meta = {"source_line_spacing": SP, "glyphs": lib, "missing": missing, "report": report}
        (out_dir / "glyphs.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return meta

    def _union(self, ids) -> tuple[int, int, int, int] | None:
        if not len(ids):
            return None
        boxes = np.array([self._box(i) for i in ids])
        return (int(boxes[:, 0].min()), int(boxes[:, 1].min()), int(boxes[:, 2].max()), int(boxes[:, 3].max()))


def read_guided_sheet(image: str | np.ndarray, page: int, out_dir: str | Path,
                      lines: list[str] | None = None) -> dict:
    """Cut the glyphs out of a photo of guide page `page` (or of a sheet written as `lines`)."""
    return GuidedSheet(image, lines if lines is not None else guide_lines(page)).run(out_dir)


def draw_report(image: str | np.ndarray, report: dict) -> np.ndarray:
    """The photo with every group outlined and named: green = read, orange = check it, red = not read."""
    img = cv2.imread(image) if isinstance(image, str) else image.copy()
    colours = {OK: (60, 160, 40), UNSURE: (0, 140, 255), UNCLEAR: (40, 40, 220)}
    t = max(1, round(img.shape[1] / 900))
    for line in report["lines"]:
        colour = colours.get(line["status"], (40, 40, 220))
        if line["status"] == UNCLEAR and line["box"]:
            x0, y0, x1, y1 = line["box"]
            cv2.rectangle(img, (x0, y0), (x1, y1), colour, t)
        for g in line["groups"]:
            x0, y0, x1, y1 = g["box"]
            cv2.rectangle(img, (x0, y0), (x1, y1), colour, t)
            label = g["char"].encode("ascii", "replace").decode()
            cv2.putText(img, f"{label}{g['variants']}", (x0, max(y0 - 4 * t, 10)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.5 * t, colour, t, cv2.LINE_AA)
    return img
