"""Read a guided alphabet page: handwriting on any lined notebook page, written in a fixed order.

The guide (`GUIDE`) says what goes on each line of each page: every character three times, with a
clear gap between the groups ("AAA   aaa"). Nothing about the page is measured by hand:

1. the photo is scaled so that its ruled lines are `SP` pixels apart, like the original sheet;
2. the ruled lines are found (`notebook_rules`), and gaps in them are filled in;
3. every piece of ink is given to the ruled line it sits on; accents above a capital (Ă) and the
   commas under Ș/Ț are moved to the letter they belong to;
4. the lines that carry writing are matched, top to bottom, with the lines of the guide;
5. each line is split into its groups at its widest gaps, and each group into its three versions.

A line that does not split cleanly is reported instead of guessed, so a person can check it.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from scipy.signal import find_peaks

from .extract import DESCENDERS, Cutter, save_glyph
from .ink import ink_mask, paper_background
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
    """Where the page is: bright, smooth background, as opposed to a desk or the gap at the spine."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    bg = cv2.medianBlur(g, 51).astype(np.float32)
    h, w = g.shape
    ref = float(np.median(bg[h // 4:3 * h // 4, w // 4:3 * w // 4]))
    paper = (bg > 0.45 * ref).astype(np.uint8)          # shadowed paper stays well above a desk
    paper = cv2.erode(paper, np.ones((25, 25), np.uint8))   # keep away from the page's edge
    return paper.astype(bool)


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
        self.m, _ = ink_mask(self.img, background=bg)
        self.m[_long_lines(self.m)] = 0                  # margin lines and page edges are not writing
        self.m[_reddish(self.img, bg)] = 0               # nor is anything red or pink
        self.m[~_paper(self.img)] = 0                    # nor the desk around the page
        h, w = self.m.shape
        found = notebook_rule_curves(self.img, self.m, SP, x0=int(0.04 * w), x1=int(0.96 * w), background=bg)
        self.rules = _complete(found, h)
        if len(self.rules) < 3:
            raise ValueError(NO_RULES)
        self._components()
        self._assign()

    # -- ink ---------------------------------------------------------------------------------
    def _rule_y(self, r: int, x: float) -> float:
        return float(self.rules[r](x))

    def _components(self):
        b = (self.m > 0.42).astype(np.uint8)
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
        # Accents above a letter can reach over the ruled line above it (the breve of Ă):
        # a small mark just above a letter belongs to that letter's line.
        for s in self.small:
            if s not in self.rule_of:
                continue
            sx0, _, sx1, sy1 = self._box(s)
            best, gap = None, 0.4 * SP
            for c in self.ids:
                if c in self.small or c not in self.rule_of:
                    continue
                cx0, cy0, cx1, _ = self._box(c)
                if cx1 < sx0 - 0.1 * SP or cx0 > sx1 + 0.1 * SP:
                    continue
                g = cy0 - sy1
                if -0.1 * SP <= g < gap:
                    best, gap = c, g
            if best is not None:
                self.rule_of[s] = self.rule_of[best]

    def _attach_marks_below(self, r: int):
        """Move the commas under Ș/Ț (they sit below the ruled line) back to line r."""
        for s in self.small:
            if self.rule_of.get(s) != r + 1:
                continue
            sx0, sy0, sx1, _ = self._box(s)
            cx = (sx0 + sx1) / 2
            if not -0.1 * SP <= sy0 - self._rule_y(r, cx) <= 0.6 * SP:
                continue
            for c in self.ids:
                if c in self.small or self.rule_of.get(c) != r:
                    continue
                cx0, _, cx1, cy1 = self._box(c)
                if cx1 >= sx0 - 0.15 * SP and cx0 <= sx1 + 0.15 * SP and -0.1 * SP <= sy0 - cy1 < 0.5 * SP:
                    self.rule_of[s] = r
                    break

    # -- lines and groups ----------------------------------------------------------------
    def written_rules(self) -> list[int]:
        """Indices of the ruled lines that carry writing, top to bottom."""
        ink: dict[int, int] = {}
        for i, r in self.rule_of.items():
            ink[r] = ink.get(r, 0) + int(self.area[i])
        if not ink:
            return []
        floor = max(0.03 * SP * SP, 0.12 * float(np.median(list(ink.values()))))
        return sorted(r for r, a in ink.items() if a >= floor)

    def _groups(self, r: int, n: int) -> tuple[list[list[int]], str]:
        """Split the ink on rule r into n groups of about `k` letters each.

        The ink is first gathered into clusters (pieces that overlap left to right, so dots and
        accents stay with their letter). Then a small dynamic programme picks the cuts: every group
        should hold `k` letters (a wide cluster counts as several touching letters), and cuts should
        fall in wide gaps.
        """
        comps = sorted((i for i, rr in self.rule_of.items() if rr == r), key=lambda i: self.st[i][0])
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
        c.st = self.st.copy()
        c.st[:, 0] -= x0
        c.st[:, 1] -= y0
        c.cen, c.area = self.cen - [x0, y0], self.area
        return c, x0, y0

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
        written = self.written_rules()
        report_lines, missing = [], []
        for li, chars in enumerate(self.lines):
            if li >= len(written):
                report_lines.append({"chars": chars, "status": MISSING, "box": None, "groups": []})
                missing += list(chars)
                continue
            r = written[li]
            if set(chars) & BELOW_MARKS:
                self._attach_marks_below(r)
            groups, status = self._groups(r, len(chars))
            line_ids = [i for i, rr in self.rule_of.items() if rr == r]
            line_box = self._union(line_ids)
            out_groups = []
            if status == UNCLEAR:
                missing += list(chars)
            for ch, ids in zip(chars, groups, strict=False):
                local, ox, oy = self._local(ids)
                parts = [p for p in local._split(ids, self.k) if p.any()]
                for part in parts:
                    save_glyph(out_dir, lib, local.m, ch, part, self._baseline(ch, r, part, ox, oy), SP)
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
