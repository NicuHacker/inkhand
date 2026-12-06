"""Libraries: the demo library, variant toggles, and building a library from uploaded sheets."""
import hashlib
import shutil

import cv2
import numpy as np

from inkhand_api import engine

from .helpers import decode, png_bytes, upload, wait_for_job, worksheet_image


def test_demo_library_summary(client):
    lib = client.get("/api/libraries/demo").json()
    assert lib["status"] == "ready" and lib["is_demo"] and lib["expires_at"] is None
    assert lib["char_count"] == 76 and lib["glyph_count"] == lib["enabled_count"] == 228
    assert "Ă" in lib["missing"]                            # the synthetic set has no capital diacritics


def test_glyph_listing_and_png(client):
    chars = client.get("/api/libraries/demo/glyphs").json()
    a = next(c for c in chars if c["char"] == "a")
    assert a["codepoint"] == "U+0061" and [v["id"] for v in a["variants"]] == ["u0061_0", "u0061_1", "u0061_2"]
    v = a["variants"][1]
    assert v["enabled"] and v["width"] > 0 and v["sp"] == 74.0
    png = client.get(v["url"])
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert decode(png.content).shape[:2] == (v["height"], v["width"])


def test_glyph_png_in_ink_colour(client):
    raw = client.get("/api/libraries/demo/glyphs/u0061_0.png")
    tinted = client.get("/api/libraries/demo/glyphs/u0061_0.png?ink=a3262a")
    assert tinted.status_code == 200 and tinted.headers["content-type"] == "image/png"
    rgba = cv2.imdecode(np.frombuffer(tinted.content, np.uint8), cv2.IMREAD_UNCHANGED)
    mask = cv2.imdecode(np.frombuffer(raw.content, np.uint8), cv2.IMREAD_GRAYSCALE)
    assert rgba.shape == (*mask.shape, 4)
    assert np.array_equal(rgba[..., 3], mask)                               # alpha is the glyph itself
    ink = rgba[mask > 200][0]
    assert tuple(int(c) for c in ink[:3]) == (0x2a, 0x26, 0xa3)              # BGR of #a3262a
    assert client.get("/api/libraries/demo/glyphs/u0061_0.png?ink=red").status_code == 422


def test_bad_variant_ids(client):
    assert client.get("/api/libraries/demo/glyphs/u9999_0.png").status_code == 404
    assert client.get("/api/libraries/demo/glyphs/..%2Flib.png").status_code == 404
    assert client.patch("/api/libraries/demo/glyphs/lib", json={"enabled": False}).status_code == 404


def test_disabling_variants_changes_what_gets_written(client, lib_dir):
    before = hashlib.sha256((lib_dir / "lib.json").read_bytes()).hexdigest()
    for v in ("u0061_0", "u0061_1", "u0061_2"):
        r = client.patch(f"/api/libraries/demo/glyphs/{v}", json={"enabled": False})
        assert r.status_code == 200 and r.json()["enabled"] is False
    lib = client.get("/api/libraries/demo").json()
    assert lib["enabled_count"] == 225 and "a" in lib["missing"]
    r = client.post("/api/render", json={"library_id": "demo", "text": "a b", "style": {"dpi": 50}})
    assert r.headers["x-missing-chars"] == "U+0061"
    client.patch("/api/libraries/demo/glyphs/u0061_1", json={"enabled": True})
    assert "a" not in client.get("/api/libraries/demo").json()["missing"]
    assert hashlib.sha256((lib_dir / "lib.json").read_bytes()).hexdigest() == before   # never written


def test_demo_is_read_only_unless_enabled(make_client):
    c = make_client(demo_editable=False)
    assert c.patch("/api/libraries/demo/glyphs/u0061_0", json={"enabled": False}).status_code == 403
    assert c.get("/api/config").json()["demo_editable"] is False
    assert c.delete("/api/libraries/demo").status_code == 403


def test_build_job_lifecycle(client, lib_dir, monkeypatch):
    def fake_build(sheets, workdir, report):
        (photo, layout), = sheets
        assert photo().shape == (600, 900, 3) and layout["_comment"] == "test layout"
        report("pretending", 0.5)
        shutil.copytree(lib_dir, workdir / "lib")
        return {"char_count": 76, "glyph_count": 228, "missing": [], "sheets": [None]}
    monkeypatch.setattr(engine, "build", fake_build)

    sid = upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"]
    r = client.post("/api/libraries", json={"sample_id": sid, "layout_id": "test_sheet"})
    assert r.status_code == 202
    lib_id, job_id = r.json()["library_id"], r.json()["job_id"]
    job = wait_for_job(client, job_id)
    assert job["state"] == "done" and job["progress"] == 1.0 and job["result"]["glyph_count"] == 228

    lib = client.get(f"/api/libraries/{lib_id}").json()
    assert lib["status"] == "ready" and not lib["is_demo"] and lib["expires_at"] is not None
    render = client.post("/api/render", json={"library_id": lib_id, "text": "merge", "style": {"dpi": 50}})
    assert render.status_code == 200

    assert client.delete(f"/api/libraries/{lib_id}").status_code == 204
    assert client.get(f"/api/libraries/{lib_id}").status_code == 404


def test_failed_build_is_reported_in_words(client, monkeypatch):
    def broken(sheets, workdir, report):
        raise ValueError("No handwriting was found where the layout expects it.")
    monkeypatch.setattr(engine, "build", broken)
    sid = upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"]
    r = client.post("/api/libraries", json={"sample_id": sid, "layout_id": "test_sheet"}).json()
    job = wait_for_job(client, r["job_id"])
    assert job["state"] == "failed" and "No handwriting" in job["message"]
    lib = client.get(f"/api/libraries/{r['library_id']}").json()
    assert lib["status"] == "failed" and "No handwriting" in lib["error"]
    assert client.post("/api/render", json={"library_id": r["library_id"], "text": "a"}).status_code == 409


def test_unexpected_errors_stay_generic(client, monkeypatch):
    def crash(sheets, workdir, report):
        raise RuntimeError(f"secret internal path {workdir}")
    monkeypatch.setattr(engine, "build", crash)
    sid = upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"]
    job = wait_for_job(client, client.post("/api/libraries", json={"sample_id": sid, "layout_id": "test_sheet"})
                       .json()["job_id"])
    assert job["state"] == "failed" and "secret" not in job["message"]


def test_build_needs_a_real_sample_and_layout(client):
    sid = upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"]
    assert client.post("/api/libraries", json={"sample_id": "f" * 32, "layout_id": "test_sheet"}).status_code == 404
    assert client.post("/api/libraries", json={"sample_id": sid, "layout_id": "../secrets"}).status_code == 404
    assert client.post("/api/libraries", json={"sample_id": sid, "layout_id": "nope"}).status_code == 404


def test_unknown_job(client):
    assert client.get("/api/jobs/" + "a" * 32).status_code == 404


def test_a_library_from_guide_pages(client, draw_page):
    """The real engine, end to end: two photographed guide pages become one library."""
    guide = client.get("/api/guide").json()
    assert guide["variants"] == 3 and [p["layout_id"] for p in guide["pages"]] == ["guide-1", "guide-2"]
    sheets = []
    for page in guide["pages"]:
        r = upload(client, "/api/samples", png_bytes(draw_page(page["lines"])))
        assert r.status_code == 201
        sheets.append({"sample_id": r.json()["sample_id"], "layout_id": page["layout_id"]})
    r = client.post("/api/libraries", json={"sheets": sheets})
    assert r.status_code == 202
    job = wait_for_job(client, r.json()["job_id"], timeout=60)
    assert job["state"] == "done", job["message"]

    lib = client.get(f"/api/libraries/{r.json()['library_id']}").json()
    # The synthetic Ț has no comma under it to lift, so only the comma family can be missing.
    assert lib["status"] == "ready" and set(lib["missing"]) <= set(",;:")
    assert [s["layout_id"] for s in lib["sheets"]] == ["guide-1", "guide-2"]
    for sheet, page in zip(lib["sheets"], guide["pages"], strict=True):
        assert [line["chars"] for line in sheet["lines"]] == page["lines"]
        assert {line["status"] for line in sheet["lines"]} <= {"ok", "unsure"}
        assert all(g["variants"] == 3 for line in sheet["lines"] for g in line["groups"])
    render = client.post("/api/render", json={"library_id": lib["id"], "text": "Șir de țări", "style": {"dpi": 50}})
    assert render.status_code == 200


def test_several_sheets_reach_the_engine_in_order(client, monkeypatch, lib_dir):
    seen = []

    def fake_build(sheets, workdir, report):
        seen.extend(layout.get("guided_page") for _, layout in sheets)
        shutil.copytree(lib_dir, workdir / "lib")
        return {"char_count": 76, "glyph_count": 228, "missing": [], "sheets": [
            {"lines": [{"chars": "Aa", "status": "ok", "box": [1, 2, 3, 4],
                        "groups": [{"char": "A", "box": [1, 2, 3, 4], "variants": 3}]}], "warnings": []},
            None]}
    monkeypatch.setattr(engine, "build", fake_build)
    a, b = (upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"] for _ in range(2))
    r = client.post("/api/libraries", json={"sheets": [{"sample_id": a, "layout_id": "guide-2"},
                                                       {"sample_id": b, "layout_id": "test_sheet"}]})
    assert wait_for_job(client, r.json()["job_id"])["state"] == "done"
    assert seen == [2, None]
    sheets = client.get(f"/api/libraries/{r.json()['library_id']}").json()["sheets"]
    assert sheets[0]["lines"][0]["groups"][0]["char"] == "A"
    assert sheets[1] == {"sample_id": b, "layout_id": "test_sheet", "lines": [], "warnings": []}


def test_build_request_takes_one_form(client):
    sid = upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"]
    one = {"sample_id": sid, "layout_id": "test_sheet"}
    assert client.post("/api/libraries", json={}).status_code == 422
    assert client.post("/api/libraries", json={"sample_id": sid}).status_code == 422
    assert client.post("/api/libraries", json={**one, "sheets": [one]}).status_code == 422
    assert client.post("/api/libraries", json={"sheets": []}).status_code == 422
    assert client.post("/api/libraries", json={"sheets": [one] * 7}).status_code == 422
    assert client.post("/api/libraries", json={"sheets": [{**one, "layout_id": "guide-9"}]}).status_code == 404
    assert client.post("/api/libraries", json={"sheets": [{**one, "layout_id": "guide-01x"}]}).status_code == 404
