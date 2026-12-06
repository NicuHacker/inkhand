"""Cut individual glyphs out of a photographed alphabet sheet.

Input: a photo of a notebook page where each character is written several times
in a row ("AAA aaa"), plus a layout file (layouts/*.json) saying which character
sits in which column range of which ruled row.

Output: `<out>/glyphs.json` + one PNG per glyph variant. Each PNG is an 8-bit
ink-alpha mask (255 = ink), and each entry records the glyph's baseline
(pixels from the top of the PNG) and the source line spacing `sp`, which is the
unit everything is later scaled by.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .ink import ink_mask
from .rules import notebook_rules

DESCENDERS = set("gjpqyfȚț")          # their baseline comes from the ruled line, not the glyph bottom
MARKS = set("ijĂÂÎăâîȚț!?%\"'")       # glyphs whose small detached pieces (dots, accents) are real


def _window(ch: str) -> tuple[float, float]:
    """How far above/below the baseline (in line spacings) a component's centroid may be."""
    up = (1.38 if ch == "Ă" else 1.2 if ch in "ÂÎ" else 1.0 if ch in "ăâîij" else 0.8 if ch in "gpqy"
          else 0.72 if ch in "acemnorsuvwxz" else 1.0)
    down = 0.55 if ch in DESCENDERS else 0.12
    return up, down


def save_glyph(out_dir: Path, lib: dict, m: np.ndarray, ch: str, part: np.ndarray, baseline: float,
               sp: float) -> None:
    """Write one variant (the ink of `m` under the boolean `part`) as out_dir/raw/u<code>_<n>.png into `lib`."""
    ys, xs = np.nonzero(part)
    if len(ys) < 15:
        return
    y0, y1, x0, x1 = max(ys.min() - 3, 0), ys.max() + 3, max(xs.min() - 3, 0), xs.max() + 3
    region = cv2.dilate(part.astype(np.uint8), np.ones((3, 3), np.uint8))[y0:y1 + 1, x0:x1 + 1]
    alpha = (m[y0:y1 + 1, x0:x1 + 1] * region * 255).astype(np.uint8)
    fn = f"raw/u{ord(ch):04x}_{len(lib.get(ch, []))}.png"
    cv2.imwrite(str(out_dir / fn), alpha)
    lib.setdefault(ch, []).append({"file": fn, "baseline": round(float(baseline - y0), 1), "sp": sp})


class Cutter:
    """Connected ink components of a sheet, and how to cut one group of them into k variants.

    Subclasses set `m` (soft ink mask), `lab`, `st`, `cen` (cv2.connectedComponentsWithStats) and `area`.
    """
    m: np.ndarray
    lab: np.ndarray
    st: np.ndarray
    cen: np.ndarray
    area: np.ndarray

    def _split(self, ids, k):
        """Split one group's components into k variants: by component when possible, else by projection."""
        area, st, cen, lab = self.area, self.st, self.cen, self.lab
        big = [i for i in ids if area[i] >= 0.2 * max(area[j] for j in ids)]
        ivs = sorted([[st[i][0], st[i][0] + st[i][2], [i]] for i in big])
        while len(ivs) > k:                                     # merge the most overlapping neighbours
            gaps = [ivs[j + 1][0] - ivs[j][1] for j in range(len(ivs) - 1)]
            j = int(np.argmin(gaps))
            a, c = ivs[j], ivs.pop(j + 1)
            a[0], a[1], a[2] = min(a[0], c[0]), max(a[1], c[1]), a[2] + c[2]
        if len(ivs) == k:
            parts = [np.isin(lab, iv[2]) for iv in ivs]
            for i in ids:
                if i in big:
                    continue
                cx = cen[i][0]
                d = [0 if iv[0] <= cx <= iv[1] else min(abs(cx - iv[0]), abs(cx - iv[1])) for iv in ivs]
                parts[int(np.argmin(d))] |= lab == i
            return parts
        return self._split_projection(ids, k)

    def _split_projection(self, ids, k):
        mask = np.isin(self.lab, ids)
        ys, xs = np.nonzero(mask)
        x0, x1 = xs.min(), xs.max()
        prof = np.convolve(np.bincount(xs - x0, minlength=x1 - x0 + 1).astype(float), np.ones(5) / 5, "same")
        W = x1 - x0
        cuts = []
        for f in [i / k for i in range(1, k)]:
            lo, hi = int(W * (f - 0.13)), int(W * (f + 0.13))
            cuts.append(x0 + lo + int(np.argmin(prof[lo:hi + 1])))
        parts = [np.zeros_like(mask) for _ in range(k)]
        for i in ids:
            cm = self.lab == i
            cys, cxs = np.nonzero(cm)
            spans = np.searchsorted(cuts, cxs)
            frac = np.bincount(spans, minlength=k) / len(cxs)
            if frac.max() < 0.8 and self.area[i] > 150:         # touching letters: cut at the valley
                for s in range(k):
                    parts[s][cys[spans == s], cxs[spans == s]] = True
            else:
                parts[np.searchsorted(cuts, self.cen[i][0])] |= cm
        return parts


class SheetExtractor(Cutter):
    def __init__(self, image: str | np.ndarray, layout: dict):
        self.L = layout
        self.S = layout["scale"]
        self.SP = layout["line_spacing_px"]
        self.m, _ = ink_mask(image)
        self.rules = notebook_rules(image, self.m)
        off, n_ok = layout["rule_index_offset"], layout["reliable_rule_rows"]
        self.row_line = {k: self.rules[k + off] for k in range(1, n_ok + 1) if k + off < len(self.rules)}
        self.fixed = {int(k): v for k, v in layout.get("fixed_baselines", {}).items()}
        self._segment()

    # -- geometry -------------------------------------------------------------
    def base_at(self, row: int, x: float) -> float:
        return float(self.row_line[row](x)) if row in self.row_line else float(self.fixed[row])

    def _segment(self):
        S, SP, wa = self.S, self.SP, self.L["work_area"]
        b = (self.m > 0.42).astype(np.uint8)
        b[:, :wa["x0"]] = 0
        b[:, wa["x1"]:] = 0
        b[wa["y1"]:, :] = 0
        # Cut thin bridges between rows (an F's stem touching the G below, a q's tail touching an r).
        for row, groups in self.L["rows"].items():
            for ch, dx0, dx1 in groups:
                for x in range(int(dx0 * S), int(dx1 * S)):
                    y = int(round(self.base_at(int(row), x) + (0.62 * SP if ch in DESCENDERS else 3)))
                    b[y:y + 2, x] = 0
        self.n, self.lab, self.st, self.cen = cv2.connectedComponentsWithStats(b, 8)
        self.area = self.st[:, cv2.CC_STAT_AREA]
        W, H = self.st[:, cv2.CC_STAT_WIDTH], self.st[:, cv2.CC_STAT_HEIGHT]

        def near_rule(i):
            cx, cy = self.cen[i]
            return min(abs(cy - p(cx)) for p in self.rules) < 4
        # Short flat fragments sitting exactly on a ruled line are leftovers of the line, not ink.
        self.remnant = np.array([False] + [bool(H[i] <= 5 and W[i] >= 3 * H[i] and near_rule(i))
                                           for i in range(1, self.n)])

    # -- grouping ------------------------------------------------------------------
    def _drop_strays(self, ch, ids):
        if ch in MARKS or len(ids) < 2:
            return ids
        mx = max(self.area[j] for j in ids)
        big = [i for i in ids if self.area[i] >= 0.15 * mx]
        top = min(self.st[i][1] for i in big)
        return [i for i in ids if i in big or self.st[i][1] + self.st[i][3] > top + 3]

    # -- output ---------------------------------------------------------------------
    def run(self, out_dir: str | Path) -> dict:
        out_dir = Path(out_dir)
        (out_dir / "raw").mkdir(parents=True, exist_ok=True)
        S, SP, k = self.S, self.SP, self.L.get("variants_per_group", 3)
        lib: dict[str, list] = {}

        def save(ch, part, baseline):
            save_glyph(out_dir, lib, self.m, ch, part, baseline, SP)

        missing = []
        for row_s, groups in self.L["rows"].items():
            row = int(row_s)
            for ch, dx0, dx1 in groups:
                base = self.base_at(row, (dx0 + dx1) / 2 * S)
                up, down = _window(ch)

                def pick(base, dx0=dx0, dx1=dx1, up=up, down=down):
                    return [i for i in range(1, self.n)
                            if dx0 * S <= self.cen[i][0] <= dx1 * S
                            and base - up * SP <= self.cen[i][1] <= base + down * SP
                            and self.area[i] >= 6 and not self.remnant[i]]
                ids = self._drop_strays(ch, pick(base))
                if not ids:
                    missing.append(ch)
                    continue
                if ch not in DESCENDERS and row not in self.row_line:
                    # Bottom of the page curves: re-estimate the baseline from the letters themselves.
                    big = [i for i in ids if self.area[i] > 0.25 * max(self.area[j] for j in ids)]
                    yb = np.percentile(np.nonzero(np.isin(self.lab, big))[0], 99)
                    if abs(yb - base) < 0.45 * SP:
                        ids = pick(yb)
                for part in self._split(ids, k):
                    ys, xs = np.nonzero(part)
                    if not len(ys):
                        continue
                    bl = self.base_at(row, xs.mean()) if ch in DESCENDERS else np.percentile(ys, 99)
                    save(ch, part, bl)

        for p in self.L.get("punctuation", []):
            ch, (x0, y0, x1, y1), row = p["char"], p["box"], p["row"]
            ids = [i for i in range(1, self.n)
                   if x0 * S <= self.cen[i][0] <= x1 * S and y0 * S <= self.cen[i][1] <= y1 * S]
            if not ids:
                missing.append(ch)
                continue
            for part in self._split(ids, p.get("count", k)):
                ys, xs = np.nonzero(part)
                if not len(ys):
                    continue
                if row in self.row_line:
                    bl = self.base_at(row, xs.mean())
                else:
                    bl = np.percentile(ys, 99) + (0.12 * SP if ch in "+=" else 0)
                save(ch, part, bl)

        meta = {"source_line_spacing": SP, "glyphs": lib, "missing": missing}
        json.dump(meta, open(out_dir / "glyphs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return meta


def extract_sheet(image: str | np.ndarray, layout: str | dict, out_dir: str) -> dict:
    """Cut the glyphs out of an alphabet-sheet photo (path or BGR array) using a layout (path or dict)."""
    if not isinstance(layout, dict):
        layout = json.load(open(layout, encoding="utf-8"))
    return SheetExtractor(image, layout).run(out_dir)


def merge_raw(sheets: list[tuple[Path, list]], out_dir: str | Path) -> dict:
    """Merge the raw glyphs of several sheets into one raw folder (out_dir/glyphs.json + out_dir/raw/).

    `sheets` is a list of (raw folder, skip_variants). Skipped variants are left out here, so their
    indices refer to the sheet they came from. Glyphs are rescaled to the first sheet's line spacing,
    because a library has one source line spacing.
    """
    out_dir = Path(out_dir)
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    lib: dict[str, list] = {}
    sp0, missing = None, []
    for raw_dir, skip in sheets:
        raw_dir, skip = Path(raw_dir), {tuple(s) for s in (skip or [])}
        meta = json.loads((raw_dir / "glyphs.json").read_text(encoding="utf-8"))
        sp = meta["source_line_spacing"]
        sp0 = sp0 or sp
        k = sp0 / sp
        missing += meta.get("missing", [])
        for ch, variants in meta["glyphs"].items():
            for i, v in enumerate(variants):
                if (ch, i) in skip:
                    continue
                img, bl = cv2.imread(str(raw_dir / v["file"]), cv2.IMREAD_GRAYSCALE), v["baseline"]
                if abs(k - 1) > 1e-3:
                    img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
                    bl *= k
                fn = f"raw/u{ord(ch):04x}_{len(lib.get(ch, []))}.png"
                cv2.imwrite(str(out_dir / fn), img)
                lib.setdefault(ch, []).append({"file": fn, "baseline": round(float(bl), 1), "sp": sp0})
    meta = {"source_line_spacing": sp0, "glyphs": lib, "missing": sorted({c for c in missing if c not in lib})}
    (out_dir / "glyphs.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta
