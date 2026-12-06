"""Turn raw extracted glyphs into the final handwriting library.

Steps:
  1. drop broken variants (width far from the character's median, or listed in `skip_variants`);
  2. clean loose ink crumbs that were cropped together with a letter;
  3. build characters that were missing on the sheet from the writer's own strokes:
     the comma is lifted from under Ț/ț, Ș/ș = S/s + that comma (when not written), `:` and `;` are
     stacked real dots/commas, Romanian quotes „ ” come from the writer's `"`.

Output: `<out>/lib.json` + `<out>/glyphs/*.png`.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

KEEP_MARKS = set("ijĂÂÎăâîȘȚșț!?:;\"„”%'")
REQUIRED = "abcdefghijklmnopqrstuvwxyzăâîșțABCDEFGHIJKLMNOPQRSTUVWXYZĂÂÎȘȚ0123456789.,;:!?-()\"'„”/+=%"


def clean(ch: str, img: np.ndarray, sp: float) -> np.ndarray:
    """Remove small detached specks far from the letter body (keeps dots and accents)."""
    if ch in KEEP_MARKS:
        return img
    n, lab, st, _ = cv2.connectedComponentsWithStats((img > 40).astype(np.uint8), 8)
    if n <= 2:
        return img
    main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    total = st[1:, cv2.CC_STAT_AREA].sum()
    dist = cv2.distanceTransform((lab != main).astype(np.uint8), cv2.DIST_L2, 3)
    out = img.copy()
    for i in range(1, n):
        if i == main:
            continue
        far = dist[lab == i].min() > 0.06 * sp
        thin = st[i, cv2.CC_STAT_HEIGHT] <= 6 and st[i, cv2.CC_STAT_WIDTH] >= 2 * st[i, cv2.CC_STAT_HEIGHT]
        above = st[i, cv2.CC_STAT_TOP] + st[i, cv2.CC_STAT_HEIGHT] < st[main, cv2.CC_STAT_TOP] + 4
        a = st[i, cv2.CC_STAT_AREA]
        if far and (a < 0.04 * total or (a < 0.15 * total and (thin or above)) and ch not in "-–=+"):
            out[cv2.dilate((lab == i).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 0
    return out


def _tight(a: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(a > 20)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _compose(base_img, base_bl, mark, dx, dy_top):
    """Place `mark` relative to a base glyph; dy_top = mark's top edge relative to the baseline."""
    h, w = base_img.shape
    mh, mw = mark.shape
    top = int(base_bl + dy_top)
    off = -min(0, top)
    out = np.zeros((max(h, top + mh) + off + 2, max(w, dx + mw) + 2), np.uint8)
    out[off:off + h, :w] = base_img
    y = off + top
    out[y:y + mh, dx:dx + mw] = np.maximum(out[y:y + mh, dx:dx + mw], mark)
    return out, base_bl + off


def build_library(raw_dir: str | Path, out_dir: str | Path, skip: list | None = None, seed: int = 3) -> dict:
    raw_dir, out_dir = Path(raw_dir), Path(out_dir)
    (out_dir / "glyphs").mkdir(parents=True, exist_ok=True)
    meta = json.load(open(raw_dir / "glyphs.json", encoding="utf-8"))
    src, sp = meta["glyphs"], meta["source_line_spacing"]
    skip = {tuple(s) for s in (skip or [])}
    lib: dict[str, list] = {}

    def load(g):
        return cv2.imread(str(raw_dir / g["file"]), 0), g["baseline"]

    def put(ch, img, baseline):
        img = clean(ch, img, sp)
        ys, xs = np.nonzero(img > 20)
        if not len(ys):
            return
        y0, x0 = max(ys.min() - 2, 0), max(xs.min() - 2, 0)
        img = img[y0:ys.max() + 3, x0:xs.max() + 3]
        fn = f"glyphs/u{ord(ch):04x}_{len(lib.get(ch, []))}.png"
        cv2.imwrite(str(out_dir / fn), img)
        lib.setdefault(ch, []).append({"file": fn, "baseline": round(float(baseline - y0), 1), "sp": sp})

    # 1) regular variants
    for ch, gs in src.items():
        gs = [g for k, g in enumerate(gs) if (ch, k) not in skip]
        if not gs:
            continue
        ws = np.array([load(g)[0].shape[1] for g in gs])
        med = np.median(ws)
        for g, w in zip(gs, ws, strict=True):
            if len(gs) >= 3 and ch.isalnum() and not (0.62 * med <= w <= 1.45 * med):
                continue
            img, bl = load(g)
            if ch in "()":                                      # trim strokes that belong to slashes below
                img = img.copy()
                img[int(bl + 0.22 * sp):, :] = 0
            put(ch, img, bl)

    # 2) comma = the hand-drawn tick under Ț/ț
    commas = []
    for ch in "Țț":
        for g in src.get(ch, []):
            img, bl = load(g)
            part = img.copy()
            part[:int(bl + 2), :] = 0
            if np.count_nonzero(part > 20) < 8:
                continue
            c = cv2.resize(_tight(part), None, fx=0.72, fy=0.72, interpolation=cv2.INTER_AREA)
            commas.append(c)
            put(",", np.pad(c, 3), 3 - 0.02 * sp)

    # 3) Ș ș = S s + comma, unless the sheet has them written out (a guided page does)
    rng = np.random.default_rng(seed)
    if commas:
        for base, tgt in (("S", "Ș"), ("s", "ș")):
            if len(lib.get(tgt, [])) >= 2:
                continue
            for g in src.get(base, []):
                img, bl = load(g)
                c = commas[rng.integers(len(commas))]
                xs = np.nonzero(img[:int(bl)] > 20)[1]
                o, nb = _compose(img, bl, c, max(int(np.median(xs)) - c.shape[1] // 2, 0), 0.07 * sp)
                put(tgt, o, nb)

    # 4) : and ; from real dots and commas
    dots = [load(g)[0] for g in src.get(".", [])]
    if dots and commas:
        gap = int(0.28 * sp)
        for i in range(3):
            a, b = _tight(dots[i % len(dots)]), _tight(dots[(i + 1) % len(dots)])
            for second, ch in ((b, ":"), (commas[i % len(commas)], ";")):
                W = max(a.shape[1], second.shape[1]) + 4
                col = np.zeros((a.shape[0] + gap + second.shape[0] + 4, W), np.uint8)
                col[2:2 + a.shape[0], 2:2 + a.shape[1]] = a
                y = 2 + a.shape[0] + gap
                col[y:y + second.shape[0], 2:2 + second.shape[1]] = second
                put(ch, col, col.shape[0] - 2 if ch == ":" else y + int(0.25 * second.shape[0]))

    # 5) Romanian quotes and dashes
    for g in src.get('"', []):
        img, bl = load(g)
        put("”", img, bl)
        put("„", img, np.nonzero(img > 20)[0].max() - 0.12 * sp)    # low quote sits on the line
    for g in src.get("-", []):
        img, bl = load(g)
        put("–", img, bl - 0.12 * sp)
    for v in lib.get("-", []):
        v["baseline"] = round(v["baseline"] - 0.12 * sp, 1)          # dash sits mid x-height

    missing = [c for c in REQUIRED if c not in lib]
    out = {"source_line_spacing": sp, "glyphs": lib, "missing": missing}
    json.dump(out, open(out_dir / "lib.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out
