"""The only module that imports the inkhand engine. Routers call these functions and nothing else."""
from __future__ import annotations

import io
import json
import threading
from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from inkhand import Hand, PageStyle, blank_page, render_pages
from inkhand.extract import extract_sheet, merge_raw
from inkhand.guided import GUIDE, VARIANTS, read_guided_sheet
from inkhand.library import REQUIRED, build_library
from inkhand.paper import find_sheet, whole_photo, write_on_sheet
from inkhand.rules import PrintedLine, printed_lines
from inkhand.worksheet import FilledPage, Picture, fill_page

PAGE_MM = {"a4": (210.0, 297.0), "a5": (148.0, 210.0), "letter": (215.9, 279.4)}
MEDIA = {"png": "image/png", "jpeg": "image/jpeg", "pdf": "application/pdf"}


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


# -- libraries ---------------------------------------------------------------------------------
class HandCache:
    """Decoded libraries kept in memory (decoding the glyph PNGs is the slow part of loading).

    Keyed by folder + lib.json mtime, so a rebuilt library is picked up. Callers always render
    with `hand.fresh(...)`, never with the cached object itself.
    """

    def __init__(self, size: int = 8):
        self.size, self._items, self._lock = size, OrderedDict(), threading.Lock()

    def get(self, lib_dir: Path) -> Hand:
        lib_dir = Path(lib_dir)
        key = (str(lib_dir.resolve()), (lib_dir / "lib.json").stat().st_mtime_ns)
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        hand = Hand(lib_dir)
        with self._lock:
            self._items[key] = hand
            while len(self._items) > self.size:
                self._items.popitem(last=False)
        return hand


def library_index(lib_dir: Path) -> dict:
    """lib.json as the engine writes it: {source_line_spacing, glyphs: {char: [{file, baseline, sp}]}, missing}."""
    return json.loads((Path(lib_dir) / "lib.json").read_text(encoding="utf-8"))


def variant_id(entry: dict) -> str:
    return Path(entry["file"]).stem


def coverage(index: dict, disabled: set[str]) -> dict:
    glyphs = index["glyphs"]
    usable = {ch for ch, vs in glyphs.items() if any(variant_id(v) not in disabled for v in vs)}
    return {
        "char_count": len(glyphs),
        "glyph_count": sum(len(vs) for vs in glyphs.values()),
        "enabled_count": sum(variant_id(v) not in disabled for vs in glyphs.values() for v in vs),
        "missing": [c for c in REQUIRED if c not in usable],
    }


GUIDE_PREFIX = "guide-"


def guide() -> dict:
    """What to write on each page of the writing guide."""
    return {"variants": VARIANTS,
            "pages": [{"page": p, "layout_id": f"{GUIDE_PREFIX}{p}", "lines": lines} for p, lines in GUIDE.items()]}


def guided_layout(layout_id: str) -> dict | None:
    """The built-in layout for page N of the guide (`guide-N`), or None for any other id."""
    if layout_id.startswith(GUIDE_PREFIX) and layout_id[len(GUIDE_PREFIX):].isdigit():
        page = int(layout_id[len(GUIDE_PREFIX):])
        if page in GUIDE:
            return {"guided_page": page, "_comment": f"Page {page} of the writing guide, on any lined paper: "
                                                     "no measuring needed."}
    return None


def build(sheets: list, workdir: Path, report) -> dict:
    """Read every sheet, merge their glyphs and build one library into workdir/lib.

    `sheets` is a list of (photo, layout): the photo as a BGR array or a function returning one (so only
    one photo is in memory at a time), the layout a layout file's contents or `guided_layout(...)`.
    """
    reports, raws = [], []
    for i, (photo, layout) in enumerate(sheets):
        which = f" {i + 1} of {len(sheets)}" if len(sheets) > 1 else ""
        report(f"reading photo{which}", 0.05 + 0.55 * i / len(sheets))
        out = workdir / "sheets" / str(i)
        img = photo() if callable(photo) else photo
        try:
            if "guided_page" in layout:
                meta = read_guided_sheet(img, layout["guided_page"], out)
            else:
                meta = extract_sheet(img, layout, str(out))
        except (KeyError, IndexError, TypeError) as e:
            raise ValueError(f"Photo{which} does not match the chosen layout: its ruled lines or rows are not "
                             "where the layout expects them.") from e
        if not meta["glyphs"]:
            raise ValueError(f"No handwriting was found on the ruled lines of photo{which}." if "guided_page" in layout
                             else "No handwriting was found where the layout expects it.")
        reports.append(meta.get("report"))
        raws.append((out, layout.get("skip_variants", [])))
    report("cleaning glyphs and building missing characters", 0.6)
    # The first sheet keeps its indices through the merge, so its skips go to build_library as before
    # (which also leaves skipped variants available as sources for Ș/ș); later sheets are skipped here.
    first_skip = raws[0][1]
    merge_raw([(raws[0][0], [])] + raws[1:], workdir / "raw")
    lib = build_library(workdir / "raw", workdir / "lib", skip=first_skip)
    report("done", 1.0)
    return {"char_count": len(lib["glyphs"]), "glyph_count": sum(len(v) for v in lib["glyphs"].values()),
            "missing": lib["missing"], "sheets": reports}


def tinted_glyph(path: Path, ink: str) -> bytes:
    """A glyph PNG as ink on a transparent background (RGBA), for showing it in a browser.

    Stored glyphs are 8-bit alpha masks (255 = ink); shown as-is they would look like white ink on black.
    """
    alpha = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if alpha is None:
        raise FileNotFoundError(path.name)
    r, g, b = hex_to_rgb(ink)
    bgra = np.dstack([np.full_like(alpha, b), np.full_like(alpha, g), np.full_like(alpha, r), alpha])
    return encode([bgra], "png", dpi=72, rgb=False)


# -- rendering ---------------------------------------------------------------------------------
def page_style(style) -> PageStyle:
    return PageStyle(dpi=style.dpi, page_mm=PAGE_MM[style.page], line_mm=style.line_mm, size=style.size,
                     paper=style.paper, ink=hex_to_rgb(style.ink), bold=style.bold, indent=style.indent)


def missing_chars(hand: Hand, text: str) -> list[str]:
    return sorted({c for c in text if not c.isspace() and not hand.has(c)})


def render(hand: Hand, text: str, style) -> list[np.ndarray]:
    """RGB pages. An empty or unwritable text gives one blank page, so a live preview always has a page."""
    ps = page_style(style)
    return render_pages(hand, text, ps, seed=style.seed) or [blank_page(ps)]


def encode(pages: list[np.ndarray], fmt: str, dpi: int, page: int = 0, rgb: bool = True) -> bytes:
    """PDF gets every page; PNG/JPEG get page `page`. `rgb=False` means the arrays are BGR (OpenCV order)."""
    if fmt == "pdf":
        ims = [Image.fromarray(p if rgb else cv2.cvtColor(p, cv2.COLOR_BGR2RGB)) for p in pages]
        buf = io.BytesIO()
        ims[0].save(buf, format="PDF", save_all=True, append_images=ims[1:], resolution=dpi)
        return buf.getvalue()
    img = cv2.cvtColor(pages[page], cv2.COLOR_RGB2BGR) if rgb else pages[page]
    params = [cv2.IMWRITE_JPEG_QUALITY, 92] if fmt == "jpeg" else []
    ok, data = cv2.imencode(".png" if fmt == "png" else ".jpg", img, params)
    if not ok:
        raise RuntimeError("image encoding failed")
    return data.tobytes()


# -- worksheets --------------------------------------------------------------------------------
def detect_lines(photo: np.ndarray) -> list[PrintedLine]:
    return printed_lines(photo)


def fill(photo: np.ndarray, hand: Hand, sections: list[dict], pictures: list[tuple[np.ndarray, list, float]],
         page_quad, ink: str, seed: int, up: int) -> FilledPage:
    try:
        return fill_page(photo, hand, sections, np.random.default_rng(seed), up=up, ink=hex_to_rgb(ink),
                         pictures=[Picture(img, quad, inset) for img, quad, inset in pictures],
                         page_quad=page_quad)
    except ValueError as e:                     # fit_on_lines: does not fit, even at the smallest size
        raise ValueError("The text does not fit on the chosen lines, even written small. "
                         "Pick more lines or shorten the text.") from e


# -- blank paper -------------------------------------------------------------------------------
SHEET_SIZE = 0.85      # writing on a sheet: the Write page's letter size x this (1.12 -> 0.95, like worksheets)


def sheet_corners(photo: np.ndarray) -> list[list[float]] | None:
    return find_sheet(photo)


def write_on_paper(photo: np.ndarray, hand: Hand, text: str, quad, style) -> np.ndarray:
    """BGR photo with `text` written across the sheet `quad` (default: the whole photo)."""
    up = 2 if max(photo.shape[:2]) < 2000 else 1          # small photos are upscaled for crisp ink
    out, _ = write_on_sheet(photo, hand, text, quad or whole_photo(photo), np.random.default_rng(style.seed),
                            page_mm=PAGE_MM[style.page], line_mm=style.line_mm, size=style.size * SHEET_SIZE,
                            ink=hex_to_rgb(style.ink), indent=style.indent, up=up)
    return out
