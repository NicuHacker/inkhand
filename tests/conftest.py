"""Shared fixtures. Everything runs on a synthetic handwriting library: no personal sample data needed."""
import json

import cv2
import numpy as np
import pytest

SP = 74.0
CHARS = "abcdefghijklmnopqrstuvwxyzăâîșțABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:!?-()"


@pytest.fixture(scope="session")
def lib_dir(tmp_path_factory):
    """Draw each character 3 times with OpenCV's Hershey font as a stand-in for real glyphs."""
    d = tmp_path_factory.mktemp("lib")
    (d / "glyphs").mkdir()
    fonts = [cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, cv2.FONT_HERSHEY_SIMPLEX, cv2.FONT_HERSHEY_DUPLEX]
    meta = {"source_line_spacing": SP, "glyphs": {}}
    for ch in CHARS:
        label = ch.encode("ascii", "replace").decode()
        for v, font in enumerate(fonts):
            img = np.zeros((110, 90), np.uint8)
            cv2.putText(img, label, (10, 75), font, 1.6, 255, 3, cv2.LINE_AA)
            ys, xs = np.nonzero(img)
            crop = img[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            fn = f"glyphs/u{ord(ch):04x}_{v}.png"
            cv2.imwrite(str(d / fn), crop)
            meta["glyphs"].setdefault(ch, []).append({"file": fn, "baseline": float(75 - ys.min()), "sp": SP})
    json.dump(meta, open(d / "lib.json", "w", encoding="utf-8"), ensure_ascii=False)
    return d


INK = np.array((150, 70, 35), np.float32)                 # blue ballpoint (BGR)


@pytest.fixture(scope="session")
def draw_page(lib_dir):
    """Draw a guided page: `lines` written on a ruled notebook page with a pink margin line.

    Each character is written 3 times with a gap after each group. Characters the synthetic set
    lacks (Ă, Ș...) are drawn with another glyph: the reader goes by position, not by shape.
    """
    meta = json.loads((lib_dir / "lib.json").read_text(encoding="utf-8"))

    def draw(lines, sp=60, rules=True, width=1400, columns=1, ink=INK):
        """`columns=2` writes the first half of the lines on the left, the rest on the right."""
        per = -(-len(lines) // columns)
        h = int(sp * (per + 5))
        page = np.full((h, width, 3), 246, np.float32)
        if rules:
            for k in range(1, h // sp):
                cv2.line(page, (0, k * sp), (width, k * sp), (228, 196, 160), 2)
            cv2.line(page, (int(0.1 * width), 0), (int(0.1 * width), h), (150, 130, 230), 2)
        scale = sp / meta["source_line_spacing"] * 0.8
        ink = np.asarray(ink, np.float32)
        for i, line in enumerate(lines):
            col, row = divmod(i, per)
            base, x = (row + 2) * sp, int((0.15 + 0.45 * col) * width)
            for ch in line:
                for v in range(3):
                    g = meta["glyphs"].get(ch, meta["glyphs"]["o"])[v]
                    a = cv2.imread(str(lib_dir / g["file"]), cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255
                    a = cv2.resize(a, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    top = int(base - g["baseline"] * scale)
                    gh, gw = a.shape
                    region = page[top:top + gh, x:x + gw]
                    region[:] = region * (1 - a[..., None]) + ink * a[..., None]
                    x += gw + int(0.12 * sp)
                x += int(0.9 * sp)
        return page.astype(np.uint8)
    return draw
