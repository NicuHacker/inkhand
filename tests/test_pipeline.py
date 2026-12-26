"""Engine tests. They run on the synthetic library from conftest.py, so they need no personal sample data."""
import cv2
import numpy as np

from inkhand import Hand, PageStyle, render_pages, render_text
from inkhand.hand import transform
from inkhand.ink import ink_mask
from inkhand.paper import find_sheet, write_on_sheet
from inkhand.rules import PrintedLine, printed_lines
from inkhand.worksheet import fill_page, fit_on_lines, paste_in_quad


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


def test_transform_keeps_a_dash_that_floats_above_the_baseline():
    dash = np.zeros((12, 26), np.float32)       # like a real "-": short, and 18 px above its baseline
    dash[4:8, 2:24] = 1
    for scale in (0.7, 1.0, 1.5):
        out, bl = transform(dash, 30, scale, 1.2, 0.03)
        assert out.shape[1] >= 20 * scale and bl > out.shape[0]     # whole dash kept, still above the baseline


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


def test_render_pages_matches_render_text(lib_dir, tmp_path):
    style = PageStyle(dpi=80)
    pages = render_pages(Hand(lib_dir), "în memorie", style, seed=4)
    files = render_text(Hand(lib_dir), "în memorie", str(tmp_path / "p.png"), style, seed=4)
    assert len(pages) == len(files) == 1
    assert np.array_equal(pages[0], cv2.cvtColor(cv2.imread(files[0]), cv2.COLOR_BGR2RGB))


def test_fresh_hand_output_depends_only_on_the_seed(lib_dir):
    hand, style = Hand(lib_dir), PageStyle(dpi=60)
    first = render_pages(hand.fresh(), "abc abc", style, seed=9)[0]
    render_pages(hand, "something else entirely", style, seed=1)     # leaves variant memory on `hand`
    again = render_pages(hand.fresh(), "abc abc", style, seed=9)[0]
    assert np.array_equal(first, again)


def test_disabled_variants_are_never_picked(lib_dir):
    hand = Hand(lib_dir).fresh(disabled={"u0061_0", "u0061_2"})
    rng = np.random.default_rng(0)
    assert {hand.pick("a", rng).id for _ in range(50)} == {"u0061_1"}
    assert len(hand.glyphs["a"]) == 3                                   # still listed


def test_character_with_every_variant_disabled_counts_as_missing(lib_dir):
    hand = Hand(lib_dir, disabled={"u0021_0", "u0021_1", "u0021_2"})    # "!"
    assert not hand.has("!") and hand.has("?")


def test_printed_lines_accepts_an_array(tmp_path):
    img = np.full((400, 800, 3), 235, np.uint8)
    for y in (100, 160, 220):
        cv2.line(img, (60, y), (740, y + 4), (40, 40, 40), 2)
    cv2.imwrite(str(tmp_path / "ws.png"), img)
    from_array, from_path = printed_lines(img), printed_lines(str(tmp_path / "ws.png"))
    assert len(from_array) == 3 and from_array == from_path


def test_fill_page_writes_on_explicit_lines(lib_dir):
    photo = np.full((400, 800, 3), 235, np.uint8)
    lines = [{"x0": 60, "x1": 740, "k": [0.0, float(y)]} for y in (100, 160, 220)]
    sections = [{"line_list": lines, "text": ["scris pe linii"], "indent": False}]
    quad = [[20, 20], [780, 20], [780, 380], [20, 380]]
    page = fill_page(photo, Hand(lib_dir), sections, np.random.default_rng(2), up=1, page_quad=quad)
    assert page.photo.shape == photo.shape and page.photo.mean() < photo.mean()     # ink went down
    assert page.flat is not None and page.a4.size == (2480, 3508)


def _sheet_on_a_desk(quad):
    """A light sheet lying askew on a dark, noisy desk, lit unevenly."""
    rng = np.random.default_rng(1)
    img = np.full((1000, 760, 3), (40, 60, 90), np.uint8)
    img = cv2.add(img, rng.integers(0, 25, img.shape, dtype=np.uint8))
    cv2.fillConvexPoly(img, np.int32(quad), (235, 238, 240))
    return (img * np.linspace(1.0, 0.8, img.shape[1])[None, :, None]).astype(np.uint8)


SHEET = [[90, 60], [680, 85], [660, 940], [70, 915]]


def test_find_sheet_finds_the_corners_of_a_sheet_on_a_desk():
    q = find_sheet(_sheet_on_a_desk(SHEET))
    assert q is not None and np.abs(np.array(q) - SHEET).max() <= 4


def test_find_sheet_gives_up_when_the_paper_fills_the_photo():
    assert find_sheet(np.full((800, 600, 3), 235, np.uint8)) is None


def test_write_on_sheet_keeps_the_ink_inside_the_sheet(lib_dir):
    photo = _sheet_on_a_desk(SHEET)
    out, size = write_on_sheet(photo, Hand(lib_dir), "Scris pe foaie.\nAl doilea rand.", SHEET,
                               np.random.default_rng(3), line_mm=9)
    ink = np.abs(out.astype(int) - photo.astype(int)).sum(2) > 30
    assert out.shape == photo.shape and ink.sum() > 300 and size == 0.95
    outside = np.ones(photo.shape[:2], np.uint8)
    cv2.fillConvexPoly(outside, np.int32(SHEET), 0)
    assert not (ink & (outside > 0)).any()


def test_write_on_sheet_shrinks_the_writing_then_says_when_it_cannot_fit(lib_dir):
    hand, photo, sizes = Hand(lib_dir), _sheet_on_a_desk(SHEET), []
    for n in range(10, 400, 10):                        # more and more words, until they no longer fit
        try:
            sizes.append(write_on_sheet(photo, hand, " ".join(["cuvant"] * n), SHEET,
                                        np.random.default_rng(3), line_mm=16)[1])
        except ValueError as e:
            assert "does not fit" in str(e)
            break
    assert sizes[0] == 0.95 and min(sizes) < 0.95 and len(sizes) < 39
