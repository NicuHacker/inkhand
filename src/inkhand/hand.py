"""A loaded handwriting: picks glyph variants and applies natural per-letter variation."""
from __future__ import annotations

import json
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

ALIASES = {"ş": "ș", "ţ": "ț", "Ş": "Ș", "Ţ": "Ț", "“": "”", "«": "„", "»": "”", "—": "–",
           "’": "'", "‘": "'", "…": "."}


@dataclass
class Glyph:
    alpha: np.ndarray      # float32 [0,1], 1 = ink
    baseline: float        # px from top of `alpha`
    sp: float              # line spacing of the source sheet, px
    id: str = ""           # variant id = PNG file stem, e.g. "u0041_1"


class Hand:
    """The writer's glyph library. `pick` never returns the same variant of a letter twice in a row.

    `disabled` holds variant ids that are never picked (a character whose variants are all disabled
    counts as missing). `glyphs` always lists every variant, disabled or not.
    """

    def __init__(self, lib_dir: str | Path, disabled: Iterable[str] = ()):
        lib_dir = Path(lib_dir)
        meta = json.load(open(lib_dir / "lib.json", encoding="utf-8"))
        self.glyphs: dict[str, list[Glyph]] = {
            ch: [Glyph(cv2.imread(str(lib_dir / v["file"]), 0).astype(np.float32) / 255.0, v["baseline"], v["sp"],
                       Path(v["file"]).stem)
                 for v in vs]
            for ch, vs in meta["glyphs"].items()
        }
        self._set_disabled(disabled)

    def _set_disabled(self, disabled: Iterable[str]) -> None:
        self.disabled = frozenset(disabled)
        self._pool = {ch: kept for ch, vs in self.glyphs.items()
                      if (kept := [g for g in vs if g.id not in self.disabled])}
        self._last: dict[str, int] = {}

    def fresh(self, disabled: Iterable[str] | None = None) -> Hand:
        """A copy that shares the decoded glyph images but has its own variant memory.

        Rendering with a fresh copy makes the output depend only on the seed, not on what was written
        before, and lets concurrent renders share one loaded library safely.
        """
        h = object.__new__(Hand)
        h.glyphs = self.glyphs
        h._set_disabled(self.disabled if disabled is None else disabled)
        return h

    @property
    def sp(self) -> float:
        """Line spacing of the source sheet (px); all glyph metrics are relative to it."""
        return next(iter(self.glyphs.values()))[0].sp

    def has(self, ch: str) -> bool:
        return self._resolve(ch) is not None

    def _resolve(self, ch: str):
        if ch in self._pool:
            return self._pool[ch]
        base = unicodedata.normalize("NFD", ch)[0]
        return self._pool.get(ALIASES.get(ch, base))

    def pick(self, ch: str, rng: np.random.Generator) -> Glyph | None:
        vs = self._resolve(ch)
        if not vs:
            return None
        i = int(rng.integers(len(vs)))
        if len(vs) > 1 and self._last.get(ch) == i:
            i = (i + 1 + int(rng.integers(len(vs) - 1))) % len(vs)
        self._last[ch] = i
        return vs[i]


def transform(img: np.ndarray, bl: float, scale: float, angle_deg: float, shear: float):
    """Scale, rotate and shear a glyph around its baseline. Returns (alpha, new_baseline) or None."""
    h, w = img.shape
    pad = int(0.25 * max(h, w)) + 4
    img = np.pad(img, pad)
    cx, cy = img.shape[1] / 2, pad + bl
    M = cv2.getRotationMatrix2D((cx, cy), angle_deg, scale)
    M[0, 1] += shear * scale
    M[0, 2] -= shear * scale * cy
    H, W = img.shape
    Wo, Ho = int(W * scale) + 2, int(H * scale) + 2
    # keep the glyph's own centre in the middle of the canvas: centring on the baseline would push
    # marks that float above it (dashes, hyphens) off the canvas
    gx, gy = M @ np.array([cx, pad + h / 2, 1.0])
    M[0, 2] += Wo / 2 - gx
    M[1, 2] += Ho / 2 - gy
    out = cv2.warpAffine(img, M, (Wo, Ho), flags=cv2.INTER_CUBIC)
    newbl = M[1, 0] * cx + M[1, 1] * cy + M[1, 2]
    ys, xs = np.nonzero(out > 0.04)
    if not len(ys):
        return None
    y0, x0 = ys.min(), xs.min()
    return np.clip(out[y0:ys.max() + 1, x0:xs.max() + 1], 0, 1), newbl - y0


@dataclass
class Variation:
    """How much a single handwritten letter wanders. Units: fraction of line spacing / degrees."""
    size_jitter: float = 0.035
    rotation_deg: float = 1.4
    shear: float = 0.03
    pressure: tuple[float, float] = (0.82, 1.0)
    letter_gap: float = 0.012
    letter_gap_jitter: float = 0.015
    word_space: float = 0.42
    word_space_jitter: float = 0.18
    baseline_jitter: float = 0.018
    word_shift: float = 0.025


def word_glyphs(hand: Hand, word: str, scale: float, rng: np.random.Generator, var: Variation):
    """Prepare the transformed glyphs of one word: list of (alpha, baseline)."""
    out = []
    for ch in word:
        g = hand.pick(ch, rng)
        if g is None:
            continue
        t = transform(g.alpha, g.baseline, scale * rng.normal(1.0, var.size_jitter),
                      rng.normal(0, var.rotation_deg), rng.normal(0, var.shear))
        if t is None:
            continue
        a, bl = t
        out.append((a * rng.uniform(*var.pressure), bl))
    return out
