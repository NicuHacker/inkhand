"""POST /api/render."""
from .helpers import decode


def render(client, text="Salut lume", **kw):
    style = kw.pop("style", {})
    return client.post("/api/render", json={"library_id": "demo", "text": text,
                                            "style": {"dpi": 60, **style}, **kw})


def test_png_is_a_page_with_ink(client):
    r = render(client)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    img = decode(r.content)
    assert img.shape[:2] == (int(297 / 25.4 * 60), int(210 / 25.4 * 60))
    b, red = img[..., 0].astype(int), img[..., 2].astype(int)
    assert ((b - red) > 40).sum() > 50                          # blue ink
    assert r.headers["x-page-count"] == "1" and r.headers["x-page-index"] == "0"
    assert r.headers["cache-control"] == "no-store"


def test_same_seed_gives_identical_bytes_whatever_was_rendered_before(client):
    first = render(client, "aceeași pagină", style={"seed": 11}).content
    render(client, "something else, to disturb any shared state", style={"seed": 3})
    assert render(client, "aceeași pagină", style={"seed": 11}).content == first


def test_a_different_seed_changes_the_writing(client):
    assert render(client, style={"seed": 1}).content != render(client, style={"seed": 2}).content


def test_jpeg_and_pdf(client):
    assert render(client, format="jpeg").content[:3] == b"\xff\xd8\xff"
    r = render(client, format="pdf")
    assert r.content[:5] == b"%PDF-" and "attachment" in r.headers["content-disposition"]


def test_long_text_pages_through(client):
    text = ("cuvinte multe pe pagină " * 60).strip()
    r = render(client, text, style={"page": "a5", "line_mm": 14})
    pages = int(r.headers["x-page-count"])
    assert pages >= 2
    second = render(client, text, style={"page": "a5", "line_mm": 14}, page=1)
    assert second.status_code == 200 and second.content != r.content
    past_the_end = render(client, text, style={"page": "a5", "line_mm": 14}, page=pages + 3)
    assert past_the_end.status_code == 200 and past_the_end.headers["x-page-index"] == str(pages - 1)


def test_empty_text_gives_a_blank_page(client):
    r = render(client, "")
    assert r.status_code == 200 and r.headers["x-page-count"] == "1"


def test_reports_characters_the_library_cannot_write(client):
    r = render(client, "abc ж ✓")
    assert set(r.headers["x-missing-chars"].split(",")) == {"U+0436", "U+2713"}
    assert render(client, "abc").headers["x-missing-chars"] == ""


def test_validation(client):
    assert render(client, style={"dpi": 600}).status_code == 422
    assert render(client, style={"ink": "blue"}).status_code == 422
    assert render(client, style={"paper": "../../etc/passwd"}).status_code == 422   # never a file path
    assert render(client, style={"unknown": 1}).status_code == 422
    assert render(client, "x" * 2001).status_code == 413


def test_unknown_or_malformed_library(client):
    for lib in ("0" * 32, "../../data/lib", "not-an-id"):
        r = client.post("/api/render", json={"library_id": lib, "text": "a"})
        assert r.status_code == 404, lib
