"""Render plain text as handwritten pages (blank, ruled, or a custom background)."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image

from .compose import BALLPOINT_BLUE, accumulate, ink_on_white, pen
from .hand import Hand, Variation, word_glyphs


@dataclass
class PageStyle:
    dpi: int = 300
    page_mm: tuple[float, float] = (210, 297)            # A4
    margins_mm: tuple[float, float, float, float] = (25, 20, 15, 18)   # left, top, right, bottom
    first_line_mm: float = 30
    line_mm: float = 8.0
    size: float = 1.12          # writer's natural letter size relative to the line (the sheet was written smaller)
    paper: str = "ruled"        # "ruled" | "blank" | path to a background image
    background: np.ndarray | None = None   # RGB image used as the paper; overrides `paper` (no file access)
    ink: tuple[int, int, int] = BALLPOINT_BLUE
    bold: int = 1
    indent: bool = True
    variation: Variation = field(default_factory=Variation)

    @property
    def px_per_mm(self) -> float:
        return self.dpi / 25.4


def _paper(style: PageStyle, w: int, h: int, line_px: float, first_y: float, margin_l: float) -> np.ndarray:
    if style.background is not None:
        return cv2.resize(style.background, (w, h)).astype(np.float32)
    if style.paper not in ("ruled", "blank") and os.path.exists(style.paper):
        bg = cv2.cvtColor(cv2.imread(style.paper), cv2.COLOR_BGR2RGB)
        return cv2.resize(bg, (w, h)).astype(np.float32)
    img = np.full((h, w, 3), 255, np.float32)
    if style.paper == "ruled":
        y = first_y
        while y < h - 10:
            cv2.line(img, (0, int(y)), (w, int(y)), (150, 190, 225), 2)
            y += line_px
        x = int(margin_l - 0.4 * line_px)
        cv2.line(img, (x, 0), (x, h), (225, 120, 140), 2)
    return img


def blank_page(style: PageStyle | None = None) -> np.ndarray:
    """An empty page in `style`: the paper and its rules, nothing written. RGB uint8."""
    style = style or PageStyle()
    k = style.px_per_mm
    W, H = int(style.page_mm[0] * k), int(style.page_mm[1] * k)
    return _paper(style, W, H, style.line_mm * k, style.first_line_mm * k, style.margins_mm[0] * k).astype(np.uint8)


def layout(hand: Hand, text: str, style: PageStyle, rng: np.random.Generator):
    """Word-wrap text into pages. Returns a list of pages, each a list of (alpha, x, y_top)."""
    k = style.px_per_mm
    W, H = int(style.page_mm[0] * k), int(style.page_mm[1] * k)
    L, T, R, B = (m * k for m in style.margins_mm)
    line_px, first_y = style.line_mm * k, style.first_line_mm * k
    v = style.variation
    pages, cur, y = [], [], first_y

    def new_line():
        nonlocal y, cur
        y += line_px
        if y > H - B:
            pages.append(cur)
            cur, y = [], first_y

    for para in text.replace("\r", "").split("\n"):
        if not para.strip():
            new_line()
            continue
        x = L + (0.9 * line_px if style.indent else 0)
        line_start = x
        phase, tilt = rng.uniform(0, 2 * math.pi), rng.normal(0, 0.006)
        for word in para.split():
            sp = next(iter(hand.glyphs.values()))[0].sp
            gs = word_glyphs(hand, word, line_px / sp * style.size, rng, v)
            if not gs:
                continue
            shift = rng.normal(0, v.word_shift * line_px)
            placed, wx = [], 0.0
            for a, bl in gs:
                placed.append((a, wx, bl, shift + rng.normal(0, v.baseline_jitter * line_px)))
                wx += a.shape[1] + rng.normal(v.letter_gap, v.letter_gap_jitter) * line_px
            if x + wx > W - R and x > line_start + 1:
                new_line()
                x = line_start = L
                phase, tilt = rng.uniform(0, 2 * math.pi), rng.normal(0, 0.006)
            for a, ox, bl, dy in placed:
                gx = x + ox
                drift = 0.03 * line_px * math.sin(phase + gx / (9 * line_px)) + tilt * (gx - L)
                cur.append((a, int(gx), int(y - bl + dy + drift)))
            x += wx + v.word_space * line_px * rng.normal(1.0, v.word_space_jitter)
        new_line()
    pages.append(cur)
    return [p for p in pages if p], (W, H, line_px, first_y, L)


def render_pages(hand: Hand, text: str, style: PageStyle | None = None, seed: int = 1) -> list[np.ndarray]:
    """Render `text` as handwritten pages, in memory. Returns one RGB uint8 array per page."""
    style = style or PageStyle()
    rng = np.random.default_rng(seed)
    pages, (W, H, line_px, first_y, L) = layout(hand, text, style, rng)
    imgs = []
    for items in pages:
        bg = _paper(style, W, H, line_px, first_y, L)
        alpha = pen(accumulate((H, W), items), rng, bold=style.bold)
        imgs.append(ink_on_white(bg, alpha, style.ink))
    return imgs


def save_pages(imgs: list[np.ndarray], out: str, dpi: int = 300) -> list[str]:
    """Write pages to PNG/JPG (one file per page) or a multi-page PDF, chosen by `out`'s extension."""
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    stem, ext = os.path.splitext(out)
    if ext.lower() == ".pdf":
        ims = [Image.fromarray(i) for i in imgs]
        ims[0].save(out, save_all=True, append_images=ims[1:], resolution=dpi)
        return [out]
    params = [cv2.IMWRITE_JPEG_QUALITY, 95] if ext.lower() in (".jpg", ".jpeg") else []
    files = []
    for n, img in enumerate(imgs):
        fn = out if len(imgs) == 1 else f"{stem}_{n + 1}{ext}"
        cv2.imwrite(fn, cv2.cvtColor(img, cv2.COLOR_RGB2BGR), params)
        files.append(fn)
    return files


def render_text(hand: Hand, text: str, out: str, style: PageStyle | None = None, seed: int = 1) -> list[str]:
    """Render `text` to PNG/JPG (one file per page) or a multi-page PDF, chosen by `out`'s extension."""
    style = style or PageStyle()
    return save_pages(render_pages(hand, text, style, seed), out, style.dpi)
