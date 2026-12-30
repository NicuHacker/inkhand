"""Guided pages: handwriting on lined paper in a known order, read without a layout file.

The pages are drawn from the synthetic glyph set (conftest.py) onto a ruled notebook page with a
pink margin line, so no personal data is needed.
"""
import json

import cv2
import numpy as np
import pytest

from inkhand.extract import merge_raw
from inkhand.guided import GUIDE, MISSING, NO_RULES, OK, SP, read_guided_sheet
from inkhand.library import REQUIRED, build_library

LINES = ["Aa", "Bb", "Cc", "Dd", "Ee", "Gg", "Hh", "Ii", "Pp", "Ss", "01", "23", ".?", "()"]
def statuses(meta):
    return [line["status"] for line in meta["report"]["lines"]]


def test_reads_every_group_of_a_clean_page(draw_page, tmp_path):
    meta = read_guided_sheet(draw_page(LINES), 0, tmp_path, lines=LINES)
    assert statuses(meta) == [OK] * len(LINES)
    assert meta["source_line_spacing"] == SP
    assert {ch: len(v) for ch, v in meta["glyphs"].items()} == {ch: 3 for ch in "".join(LINES)}
    tops = [line["box"][1] for line in meta["report"]["lines"]]
    assert tops == sorted(tops)                                  # lines read top to bottom
    margin = int(0.1 * 1400)
    for line in meta["report"]["lines"]:
        xs = [g["box"][0] for g in line["groups"]]
        assert xs == sorted(xs) and min(xs) > margin            # groups left to right, margin ignored


def test_a_tilted_smaller_photo_reads_the_same(draw_page, tmp_path):
    page = draw_page(LINES, sp=70)
    h, w = page.shape[:2]
    turn = cv2.getRotationMatrix2D((w / 2, h / 2), 1.5, 0.55)
    turn[:, 2] += (0.6 * w / 2 - w / 2, 0.6 * h / 2 - h / 2)        # keep the page centred in the photo
    photo = cv2.warpAffine(page, turn, (int(w * 0.6), int(h * 0.6)), borderValue=(246, 246, 246))
    meta = read_guided_sheet(photo, 0, tmp_path, lines=LINES)
    assert statuses(meta) == [OK] * len(LINES)
    assert all(len(v) == 3 for v in meta["glyphs"].values())


def test_lines_not_written_are_reported_missing(draw_page, tmp_path):
    meta = read_guided_sheet(draw_page(LINES[:5]), 0, tmp_path, lines=LINES[:7])
    assert statuses(meta) == [OK] * 5 + [MISSING] * 2
    assert sorted(meta["missing"]) == sorted("GgHh")


def test_extra_lines_are_left_out_with_a_note(draw_page, tmp_path):
    meta = read_guided_sheet(draw_page(LINES[:6]), 0, tmp_path, lines=LINES[:4])
    assert statuses(meta) == [OK] * 4
    assert meta["report"]["extra_lines"] == 2 and meta["report"]["warnings"]


def test_a_page_without_ruled_lines_is_refused(draw_page, tmp_path):
    with pytest.raises(ValueError, match="No ruled lines"):
        read_guided_sheet(draw_page(LINES, rules=False), 0, tmp_path, lines=LINES)
    assert NO_RULES.startswith("No ruled lines")


def test_reading_is_deterministic(draw_page, tmp_path):
    page = draw_page(LINES[:6])
    a = read_guided_sheet(page, 0, tmp_path / "a", lines=LINES[:6])
    b = read_guided_sheet(page, 0, tmp_path / "b", lines=LINES[:6])
    assert a == b
    for ch, variants in a["glyphs"].items():
        for v in variants:
            assert (tmp_path / "a" / v["file"]).read_bytes() == (tmp_path / "b" / v["file"]).read_bytes(), ch


def test_a_page_written_in_two_columns_is_read_column_by_column(draw_page, tmp_path):
    meta = read_guided_sheet(draw_page(LINES, columns=2), 0, tmp_path, lines=LINES)
    assert statuses(meta) == [OK] * len(LINES)
    lines = meta["report"]["lines"]
    half = len(LINES) // 2
    assert max(line["box"][2] for line in lines[:half]) < min(line["box"][0] for line in lines[half:])
    assert {ch: len(v) for ch, v in meta["glyphs"].items()} == {ch: 3 for ch in "".join(LINES)}


def test_one_column_is_not_split_at_a_wide_gap_between_groups(draw_page, tmp_path):
    page = draw_page(LINES)
    meta = read_guided_sheet(page, 0, tmp_path, lines=LINES)
    assert statuses(meta) == [OK] * len(LINES)
    assert all(len(line["groups"]) == 2 for line in meta["report"]["lines"])


def _on_a_desk(page: np.ndarray, spine: bool = True) -> np.ndarray:
    """The page photographed on a speckled grey-blue desk, with the shadow of the spine beside it."""
    rng = np.random.default_rng(7)
    h, w = page.shape[:2]
    desk = np.full((h + 400, w + 400, 3), (120, 110, 100), np.float32)
    for _ in range(6000):                                       # light and dark speckles, like stone
        y, x = int(rng.integers(0, h + 400)), int(rng.integers(0, w + 400))
        cv2.ellipse(desk, (x, y), (int(rng.integers(3, 14)), int(rng.integers(1, 4))), float(rng.uniform(0, 180)),
                    0, 360, (190, 195, 200) if rng.random() < 0.5 else (70, 65, 60), -1)
    desk[200:200 + h, 200:200 + w] = page
    if spine:
        cv2.line(desk, (200 + w - 30, 220), (200 + w - 5, 180 + h), (90, 90, 90), 4)
    return desk.astype(np.uint8)


def test_the_desk_and_the_spine_around_the_page_are_not_read(draw_page, tmp_path):
    meta = read_guided_sheet(_on_a_desk(draw_page(LINES, columns=2)), 0, tmp_path, lines=LINES)
    assert statuses(meta) == [OK] * len(LINES)
    assert meta["report"]["extra_lines"] == 0
    assert {ch: len(v) for ch, v in meta["glyphs"].items()} == {ch: 3 for ch in "".join(LINES)}


def test_a_pale_pen_still_gives_whole_letters(draw_page, tmp_path):
    pale = (200, 140, 130)                                       # a light blue ballpoint (BGR)
    meta = read_guided_sheet(draw_page(LINES, ink=pale), 0, tmp_path, lines=LINES)
    assert statuses(meta) == [OK] * len(LINES)
    dark = read_guided_sheet(draw_page(LINES), 0, tmp_path / "dark", lines=LINES)
    for ch in "ABH":                                             # the same letters, about as much of them
        for p, d in zip(meta["glyphs"][ch], dark["glyphs"][ch], strict=True):
            pale_ink = np.count_nonzero(cv2.imread(str(tmp_path / p["file"]), cv2.IMREAD_GRAYSCALE) > 60)
            dark_ink = np.count_nonzero(cv2.imread(str(tmp_path / "dark" / d["file"]), cv2.IMREAD_GRAYSCALE) > 60)
            assert pale_ink > 0.7 * dark_ink, ch


def test_unknown_guide_page_is_explained(tmp_path):
    with pytest.raises(ValueError, match="no page 9"):
        read_guided_sheet(np.zeros((10, 10, 3), np.uint8), 9, tmp_path)


def test_guide_covers_every_character_the_library_needs():
    written = set("".join(line for lines in GUIDE.values() for line in lines))
    assert set(REQUIRED) - written == set(",;:„”")        # these are built from the writer's own strokes
    for lines in GUIDE.values():
        assert len(lines) <= 22                            # fits on one ordinary notebook page


def _raw(folder, sp, glyphs):
    (folder / "raw").mkdir(parents=True)
    meta = {"source_line_spacing": sp, "glyphs": {}, "missing": []}
    for ch, n in glyphs.items():
        for i in range(n):
            img = np.zeros((20, 10), np.uint8)
            img[2:18, 3:7] = 255
            fn = f"raw/u{ord(ch):04x}_{i}.png"
            cv2.imwrite(str(folder / fn), img)
            meta["glyphs"].setdefault(ch, []).append({"file": fn, "baseline": 18.0, "sp": sp})
    (folder / "glyphs.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder


def test_merging_sheets_rescales_and_skips(tmp_path):
    a = _raw(tmp_path / "a", 74.0, {"a": 2, "b": 1})
    b = _raw(tmp_path / "b", 37.0, {"a": 1})
    meta = merge_raw([(a, [["a", 1]]), (b, [])], tmp_path / "merged")
    assert meta["source_line_spacing"] == 74.0
    assert [v["file"] for v in meta["glyphs"]["a"]] == ["raw/u0061_0.png", "raw/u0061_1.png"]
    second = cv2.imread(str(tmp_path / "merged" / "raw" / "u0061_1.png"), cv2.IMREAD_GRAYSCALE)
    assert second.shape == (40, 20) and meta["glyphs"]["a"][1]["baseline"] == 36.0   # doubled to 74 px lines


def test_written_comma_letters_are_not_synthesised_again(tmp_path):
    raw = _raw(tmp_path / "raw", 74.0, {"S": 3, "Ș": 3})
    t = np.zeros((70, 30), np.uint8)
    t[5:50, 13:17] = 255                                    # Ț: a stem on the baseline (y=50)...
    t[56:64, 12:16] = 255                                   # ...and its comma below it
    cv2.imwrite(str(raw / "raw" / "u021a_0.png"), t)
    meta = json.loads((raw / "glyphs.json").read_text(encoding="utf-8"))
    meta["glyphs"]["Ț"] = [{"file": "raw/u021a_0.png", "baseline": 50.0, "sp": 74.0}]
    (raw / "glyphs.json").write_text(json.dumps(meta), encoding="utf-8")
    lib = build_library(raw, tmp_path / "lib")
    assert "," in lib["glyphs"]                             # the comma was lifted from Ț
    assert len(lib["glyphs"]["Ș"]) == 3                     # but the written Ș were kept as they are
