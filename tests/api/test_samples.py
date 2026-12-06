"""Uploads, layouts, expiry, health and config."""
import io
import time

import numpy as np
from PIL import Image

from inkhand_api.store import Store

from .helpers import decode, png_bytes, upload, worksheet_image


def test_upload_is_stored_without_metadata(client, settings):
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"                              # camera make; GPS would be stripped the same way
    buf = io.BytesIO()
    Image.fromarray(np.full((300, 400, 3), 200, np.uint8)).save(buf, "JPEG", exif=exif)
    r = upload(client, "/api/samples", buf.getvalue(), "sheet.jpg", "image/jpeg")
    assert r.status_code == 201
    sid = r.json()["sample_id"]
    assert r.json()["width"] == 400 and r.json()["height"] == 300 and len(sid) == 32
    stored = settings.store_dir / "samples" / sid / "photo.png"
    assert len(Image.open(stored).getexif()) == 0
    small = client.get(f"/api/samples/{sid}/photo?max_width=100")
    assert decode(small.content).shape[:2] == (75, 100)


def test_rejects_non_images_and_oversized_files(client):
    assert upload(client, "/api/samples", b"hello, not an image", "x.png").status_code == 415
    noise = np.random.default_rng(0).integers(0, 255, (800, 800, 3), dtype=np.uint8)
    assert upload(client, "/api/samples", png_bytes(noise)).status_code == 413          # > 1 MB


def test_rejects_too_many_pixels_before_decoding(make_client):
    c = make_client(max_pixels=10_000)
    assert upload(c, "/api/samples", png_bytes(worksheet_image())).status_code == 413


def test_delete_sample(client):
    sid = upload(client, "/api/samples", png_bytes(worksheet_image())).json()["sample_id"]
    assert client.delete(f"/api/samples/{sid}").status_code == 204
    assert client.get(f"/api/samples/{sid}").status_code == 404


def test_items_expire(settings, lib_dir):
    store = Store(settings.store_dir, ttl_s=60, demo_lib=lib_dir)
    sid, _ = store.create("samples", width=1, height=1)
    store.disabled("demo")                                  # creates the demo overlay folder
    assert store.sweep(now=time.time() + 30) == 0
    assert store.sweep(now=time.time() + 120) == 1          # the sample, never the demo
    assert not (settings.store_dir / "samples" / sid).exists()
    assert (settings.store_dir / "libraries" / "demo").exists()


def test_layouts(client):
    layouts = client.get("/api/layouts").json()
    assert layouts[0] == {"id": "test_sheet", "description": "test layout", "image_size": [800, 600]}
    assert [layout["id"] for layout in layouts[1:]] == ["guide-1", "guide-2"]
    assert all("guide" in layout["description"] and layout["image_size"] is None for layout in layouts[1:])


def test_health_config_and_privacy_headers(client):
    r = client.get("/api/healthz")
    assert r.json()["status"] == "ok"
    assert r.headers["x-robots-tag"].startswith("noindex") and r.headers["referrer-policy"] == "no-referrer"
    cfg = client.get("/api/config").json()
    assert cfg["demo_library"] == "demo" and cfg["max_text_chars"] == 2000


def test_cors_exposes_the_render_headers(client):
    r = client.options("/api/render", headers={"Origin": "http://localhost:5173",
                                               "Access-Control-Request-Method": "POST"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    r = client.post("/api/render", json={"library_id": "demo", "text": "a", "style": {"dpi": 50}},
                    headers={"Origin": "http://localhost:5173"})
    assert "X-Page-Count" in r.headers["access-control-expose-headers"]
