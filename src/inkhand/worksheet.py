"""Fill in a photographed worksheet: handwriting on its printed lines, images pasted into frames,
then flatten and crop each page so it prints like a scan.

Driven by a job file (see examples/genealogy-lab/job.json):

    {
      "upscale": 2,                       # work at 2x the photo resolution for crisp ink
      "ink": [22, 30, 104],               # RGB
      "seed": 7,
      "pages": [
        {
          "name": "page_99",
          "image": "data/worksheets/page_99.jpg",
          "sections": [
            {"lines": [0, 9], "x0": 128, "x1_pad": 4, "indent": true, "text": ["paragraph", "..."]}
          ],
          "images": [{"file": "tree.jpg", "quad": [[x,y],[x,y],[x,y],[x,y]], "inset": 14}],
          "page_quad": [[x,y],[x,y],[x,y],[x,y]]     # page corners TL, TR, BR, BL (photo pixels)
        }
      ]
    }

Coordinates are in the original photo's pixels; detected line indices refer to
`rules.printed_lines(image)` sorted top to bottom (`inkhand lines <image>` draws them).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .compose import DARK_BLUE, accumulate, ink_on_photo
from .hand import Hand, Variation, word_glyphs
from .rules import PrintedLine, printed_lines

SIZES = (0.95, 0.9, 0.85, 0.8, 0.76, 0.72)     # tried in order until the text fits its lines


def write_on_lines(hand: Hand, lines: list[PrintedLine], paragraphs: list[str], spacing: float,
                   rng: np.random.Generator, size: float = 0.95, indent: bool = True, hang: bool = False):
    """Place paragraphs along the given lines. Returns (items, free_lines) or None if it doesn't fit."""
    var = Variation(rotation_deg=1.3, pressure=(0.85, 1.0))
    sp_src = next(iter(hand.glyphs.values()))[0].sp
    scale = spacing / sp_src * size
    items, li = [], 0
    for para in paragraphs:
        if li >= len(lines):
            return None
        L = lines[li]
        x = L.x0 + (0.9 * spacing if indent else 0)
        phase = rng.uniform(0, 2 * math.pi)
        for word in para.split():
            gs = word_glyphs(hand, word, scale, rng, var)
            width = sum(a.shape[1] for a, _ in gs) + 0.018 * spacing * (len(gs) - 1)
            if x + width > L.x1 and x > L.x0 + spacing:
                li += 1
                if li >= len(lines):
                    return None
                L = lines[li]
                x = L.x0 + (0.55 * spacing if hang else 0)
                phase = rng.uniform(0, 2 * math.pi)
            ang = -math.degrees(math.atan(L.slope))                  # follow the line's tilt in the photo
            wdy = rng.normal(0, 0.03 * spacing)
            for a, bl in gs:
                if abs(ang) > 0.2:
                    M = cv2.getRotationMatrix2D((a.shape[1] / 2, bl), ang, 1.0)
                    a = cv2.warpAffine(a, M, (a.shape[1], a.shape[0] + 4), flags=cv2.INTER_LINEAR)
                cx = x + a.shape[1] / 2
                base = L.y(cx) - 0.07 * spacing + wdy + 0.035 * spacing * math.sin(phase + cx / (8 * spacing))
                items.append((a, int(x), int(base - bl + rng.normal(0, 0.015 * spacing))))
                x += a.shape[1] + rng.normal(0.018, 0.014) * spacing
            x += 0.42 * spacing * rng.normal(1.0, 0.15)
        li += 1
    return items, len(lines) - li


def fit_on_lines(hand, lines, paragraphs, spacing, rng, **kw):
    """Shrink the writing step by step until the text fits; keeps the result reproducible."""
    for size in SIZES:
        state = rng.bit_generator.state
        r = write_on_lines(hand, lines, paragraphs, spacing, rng, size=size, **kw)
        if r is not None:
            return r[0], size, r[1]
        rng.bit_generator.state = state
    raise ValueError(f"text does not fit on {len(lines)} lines: {paragraphs[0][:40]}...")


def line_spacing(lines: list[PrintedLine]) -> float:
    ys = [L.y((L.x0 + L.x1) / 2) for L in lines]
    return float(np.median(np.diff(ys))) if len(ys) > 1 else 34.0


def paste_in_quad(page: np.ndarray, picture: np.ndarray, quad, inset: float, border: int = 30) -> np.ndarray:
    """Paste a picture inside a (perspective) frame like a glued-in photo: aspect kept, soft shadow, page lighting."""
    picture = cv2.copyMakeBorder(picture, border, border, border, border, cv2.BORDER_CONSTANT, value=(252, 252, 252))
    Q = np.float32(quad)

    def lerp(u, v):
        top, bot = Q[0] + (Q[1] - Q[0]) * u, Q[3] + (Q[2] - Q[3]) * u
        return top + (bot - top) * v
    fw, fh = np.linalg.norm(Q[1] - Q[0]), np.linalg.norm(Q[3] - Q[0])
    mu, mv = inset / fw, inset / fh
    ta, fa = picture.shape[1] / picture.shape[0], (fw - 2 * inset) / (fh - 2 * inset)
    if ta < fa:
        r = ta / fa
        u0, u1, v0, v1 = 0.5 - (0.5 - mu) * r, 0.5 + (0.5 - mu) * r, mv, 1 - mv
    else:
        r = fa / ta
        u0, u1, v0, v1 = mu, 1 - mu, 0.5 - (0.5 - mv) * r, 0.5 + (0.5 - mv) * r
    h, w = picture.shape[:2]
    H = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
                                    np.float32([lerp(u0, v0), lerp(u1, v0), lerp(u1, v1), lerp(u0, v1)]))
    size = (page.shape[1], page.shape[0])
    warped = cv2.warpPerspective(picture, H, size, flags=cv2.INTER_AREA)
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), H, size)
    shadow = cv2.GaussianBlur(np.roll(np.roll(mask, 6, 0), 4, 1), (0, 0), 5)
    light = cv2.GaussianBlur(cv2.cvtColor(page, cv2.COLOR_BGR2GRAY), (0, 0), 40).astype(np.float32)
    light = (light / np.percentile(light, 99))[..., None]
    base = page.astype(np.float32) * (1 - 0.22 * shadow[..., None] / 255.0)
    m = (mask / 255.0)[..., None]
    return np.clip(base * (1 - m) + warped * np.clip(light * 1.03, 0, 1) * m, 0, 255).astype(np.uint8)


def remove_fingers(img: np.ndarray) -> np.ndarray:
    """Paint large skin-coloured blobs (fingers holding the book) with the surrounding paper colour."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    skin = (((h <= 22) | (h >= 170)) & (s > 45) & (v > 60)).astype(np.uint8)
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(skin, 8)
    keep = np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > 1500]).astype(np.uint8)
    if not keep.any():
        return img
    keep = cv2.dilate(keep, np.ones((25, 25), np.uint8))
    out = img.copy()
    out[keep > 0] = cv2.medianBlur(img, 61)[keep > 0]
    return out


def whiten(img: np.ndarray) -> np.ndarray:
    """Flatten lighting so the paper turns white, like a scan; ink and print keep their colour."""
    bg = cv2.GaussianBlur(cv2.medianBlur(img, 51), (0, 0), 25).astype(np.float32)
    return np.clip(img.astype(np.float32) / np.maximum(bg, 1) * 255 * 0.97, 0, 255).astype(np.uint8)


def flatten_page(img: np.ndarray, quad) -> np.ndarray:
    """Perspective-correct the page given its corners (TL, TR, BR, BL) and crop to it."""
    Q = np.float32(quad)
    w = int((np.linalg.norm(Q[1] - Q[0]) + np.linalg.norm(Q[2] - Q[3])) / 2)
    h = int((np.linalg.norm(Q[3] - Q[0]) + np.linalg.norm(Q[2] - Q[1])) / 2)
    M = cv2.getPerspectiveTransform(Q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    flat = cv2.warpPerspective(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return whiten(remove_fingers(flat))


def on_a4(img_bgr: np.ndarray, margin_px: int = 59, dpi: int = 300) -> Image.Image:
    A4 = (round(210 / 25.4 * dpi), round(297 / 25.4 * dpi))
    im = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
    s = min((A4[0] - 2 * margin_px) / im.width, (A4[1] - 2 * margin_px) / im.height)
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    page = Image.new("RGB", A4, "white")
    page.paste(im, ((A4[0] - im.width) // 2, (A4[1] - im.height) // 2))
    return page


def _section_lines(sec: dict, detected: list[PrintedLine], up: int) -> list[PrintedLine]:
    if "line" in sec:                                   # a single line given explicitly
        ln = sec["line"]
        return [PrintedLine(ln["x0"], ln["x1"], tuple(ln["k"])).scaled(up)]
    if "line_list" in sec:                              # explicit lines, top to bottom (e.g. picked in a browser)
        return [PrintedLine(ln["x0"], ln["x1"], tuple(ln["k"])).scaled(up) for ln in sec["line_list"]]
    a, b = sec["lines"]
    out = []
    for i in range(a, b + 1):
        L = detected[i]
        o = sec.get("overrides", {}).get(str(i - a), {})
        x0 = o.get("x0", sec.get("x0", L.x0 + sec.get("x0_pad", 4)))
        x1 = o.get("x1", sec.get("x1", L.x1 - sec.get("x1_pad", 6)))
        out.append(L.with_span(x0, x1).scaled(up))
    return out


@dataclass
class Picture:
    """A picture to glue into a frame: BGR image, frame corners TL, TR, BR, BL (photo pixels), inset (px)."""
    image: np.ndarray
    quad: list
    inset: float = 14


@dataclass
class FilledPage:
    name: str
    photo: np.ndarray                 # BGR, upscaled, with handwriting and pictures
    flat: np.ndarray | None = None    # perspective-corrected, whitened scan look (if a page quad was given)
    a4: Image.Image | None = None     # `flat` centred on an A4 page at 300 dpi
    log: list[str] = field(default_factory=list)


def fill_page(photo: np.ndarray, hand: Hand, sections: list[dict], rng: np.random.Generator, *, up: int = 2,
              ink=DARK_BLUE, pictures: list[Picture] = (), page_quad=None, name: str = "page") -> FilledPage:
    """Write `sections` onto one photographed worksheet page (BGR array). Coordinates are photo pixels."""
    detected = printed_lines(photo)
    big = cv2.resize(photo, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    items, log = [], []
    for sec in sections:
        lines = _section_lines(sec, detected, up)
        spacing = sec.get("line_spacing", line_spacing(lines) / up) * up * sec.get("spacing_scale", 1.0)
        it, size, free = fit_on_lines(hand, lines, sec["text"], spacing, rng,
                                      indent=sec.get("indent", True), hang=sec.get("hang", False))
        log.append(f"{name}: {len(lines)} lines, size {size}, {free} left empty")
        items += it
    alpha = accumulate(big.shape[:2], items)
    alpha = cv2.GaussianBlur(cv2.dilate(alpha, np.ones((2, 2), np.float32)), (3, 3), 0.9) ** 0.8
    alpha = np.clip(alpha * (1 - 0.12 * rng.random(alpha.shape, dtype=np.float32)), 0, 1)
    big = ink_on_photo(big, alpha, ink)
    for pic in pictures:
        big = paste_in_quad(big, pic.image, np.float32(pic.quad) * up, pic.inset * up)
    page = FilledPage(name, big, log=log)
    if page_quad is not None:
        page.flat = flatten_page(big, np.float32(page_quad) * up)
        page.a4 = on_a4(page.flat)
    return page


def run_job(job_path: str, hand: Hand, out_dir: str, log=print) -> list[str]:
    job_path = Path(job_path)
    job = json.load(open(job_path, encoding="utf-8"))
    root = Path(job.get("root", ".")).resolve() if job.get("root") else Path.cwd()
    up = job.get("upscale", 2)
    ink = tuple(job.get("ink", DARK_BLUE))
    rng = np.random.default_rng(job.get("seed", 7))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    a4_pages, files = [], []
    for pg in job["pages"]:
        pictures = [Picture(cv2.imread(str(root / im["file"])), im["quad"], im.get("inset", 14))
                    for im in pg.get("images", [])]
        page = fill_page(cv2.imread(str(root / pg["image"])), hand, pg.get("sections", []), rng, up=up, ink=ink,
                         pictures=pictures, page_quad=pg.get("page_quad"), name=pg["name"])
        for line in page.log:
            log(f"  {line}")
        full = out / f"{pg['name']}.jpg"
        cv2.imwrite(str(full), page.photo, [cv2.IMWRITE_JPEG_QUALITY, 94])
        files.append(str(full))
        if page.flat is not None:
            cv2.imwrite(str(out / f"{pg['name']}_flat.jpg"), page.flat, [cv2.IMWRITE_JPEG_QUALITY, 95])
            page.a4.save(out / f"{pg['name']}_A4.jpg", quality=95, dpi=(300, 300))
            a4_pages.append(page.a4)
            files += [str(out / f"{pg['name']}_flat.jpg"), str(out / f"{pg['name']}_A4.jpg")]
    if a4_pages:
        pdf = out / f"{job.get('name', 'worksheet')}.pdf"
        a4_pages[0].save(pdf, save_all=True, append_images=a4_pages[1:], resolution=300)
        files.append(str(pdf))
    return files
