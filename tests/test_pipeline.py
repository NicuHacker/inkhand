"""Tests run on a synthetic handwriting library, so they need none of the personal sample data."""
import json

import cv2
import numpy as np
import pytest

from inkhand import Hand, PageStyle, render_text
from inkhand.hand import transform
from inkhand.ink import ink_mask
from inkhand.rules import PrintedLine
from inkhand.worksheet import fit_on_lines, paste_in_quad

SP = 74.0
CHARS = "abcdefghijklmnopqrstuvwxyzăâîșțABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:!?-()"


@pytest.fixture(scope="module")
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


def test_pick_never_repeats_a_variant_twice_in_a_row(lib_dir):
    hand, rng = Hand(lib_dir), np.random.default_rng(0)
    picks = [id(hand.pick("a", rng)) for _ in range(200)]
    assert all(a != b for a, b in zip(picks, picks[1:], strict=False))


def test_aliases_resolve_cedilla_forms(lib_dir):
    hand = Hand(lib_dir)
    assert hand.has("ş") and hand.has("ţ")      # cedilla variants map to the comma-below letters


def test_transform_keeps_baseline_with_identity():
    img = np.zeros((40, 20), np.float32)
    img[5:30, 8:12] = 1
    out, bl = transform(img, 30, 1.0, 0.0, 0.0)
    ys = np.nonzero(out > 0.5)[0]
    assert abs(ys.max() + 1 - bl) <= 1.5


def test_render_text_produces_ink(lib_dir, tmp_path):
    out = tmp_path / "page.png"
    files = render_text(Hand(lib_dir), "Hello world 123.", str(out), PageStyle(dpi=100), seed=3)
    img = cv2.imread(files[0])
    assert img is not None and img.shape[:2] == (int(297 / 25.4 * 100), int(210 / 25.4 * 100))
    b, g, r = cv2.split(img.astype(int))
    assert ((b - r) > 40).sum() > 200          # blue ink present


def test_render_is_deterministic_for_a_seed(lib_dir, tmp_path):
    a = render_text(Hand(lib_dir), "same text", str(tmp_path / "a.png"), PageStyle(dpi=80), seed=5)
    b = render_text(Hand(lib_dir), "same text", str(tmp_path / "b.png"), PageStyle(dpi=80), seed=5)
    assert np.array_equal(cv2.imread(a[0]), cv2.imread(b[0]))


def test_long_text_breaks_into_pages(lib_dir, tmp_path):
    text = ("lorem ipsum dolor sit amet " * 400).strip()
    files = render_text(Hand(lib_dir), text, str(tmp_path / "long.png"), PageStyle(dpi=60), seed=1)
    assert len(files) >= 2


def test_fit_on_lines_shrinks_until_it_fits(lib_dir):
    lines = [PrintedLine(0, 1000, (0.0, 60 + 40 * i)) for i in range(4)]
    items, size, free = fit_on_lines(Hand(lib_dir), lines, ["word " * 60], 40.0, np.random.default_rng(1))
    assert items and size < 0.95 and free >= 0


def test_ink_mask_ignores_light_blue_rules():
    img = np.full((200, 300, 3), (225, 225, 225), np.uint8)
    cv2.line(img, (0, 100), (300, 100), (235, 205, 170), 2)       # light-blue ruled line (BGR)
    cv2.putText(img, "Ab", (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 2, (120, 40, 30), 4)   # navy ink
    m, _ = ink_mask(img)
    assert m[100, 250] < 0.2                     # rule is not ink
    assert m.max() > 0.9                         # writing is


def test_paste_in_quad_keeps_page_size():
    page = np.full((400, 600, 3), 230, np.uint8)
    pic = np.zeros((100, 250, 3), np.uint8)
    out = paste_in_quad(page, pic, [[50, 50], [550, 60], [545, 350], [55, 340]], inset=10)
    assert out.shape == page.shape and out.mean() < page.mean()
