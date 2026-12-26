"""Worksheet mode: line detection on upload, filling, frames, page flattening."""
import cv2
import numpy as np

from .helpers import SHEET, decode, png_bytes, sheet_photo, upload, worksheet_image

QUAD = [[20, 20], [880, 20], [880, 580], [20, 580]]


def new_worksheet(client):
    r = upload(client, "/api/worksheets", png_bytes(worksheet_image()))
    assert r.status_code == 201
    return r.json()


def fill(client, wid, **body):
    body = {"library_id": "demo", "sections": [{"lines": [0, 1, 2], "text": ["scris pe linii"]}], "upscale": 1,
            **body}
    return client.post(f"/api/worksheets/{wid}/fill", json=body)


def test_upload_detects_printed_lines(client):
    ws = new_worksheet(client)
    assert (ws["width"], ws["height"]) == (900, 600) and len(ws["lines"]) == 3
    ys = [ln["y0"] for ln in ws["lines"]]
    assert ys == sorted(ys) and abs(ys[0] - 150) < 3
    assert client.get(f"/api/worksheets/{ws['worksheet_id']}").json() == ws


def test_fill_writes_on_the_page(client):
    ws = new_worksheet(client)
    r = fill(client, ws["worksheet_id"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    out = decode(r.content)
    assert out.shape[:2] == (600, 900) and out.mean() < worksheet_image().mean()
    assert "3 lines" in r.headers["x-fill-log"]


def test_explicit_lines_and_indices_in_any_order(client):
    ws = new_worksheet(client)
    wid = ws["worksheet_id"]
    assert fill(client, wid, sections=[{"lines": [2, 0, 1], "text": ["ordine"]}]).status_code == 200
    line_list = [{"x0": 70, "x1": 830, "k": [0.0, 150.0]}]
    assert fill(client, wid, sections=[{"line_list": line_list, "text": ["o linie"]}]).status_code == 200


def test_detected_and_drawn_lines_mix_and_are_written_top_to_bottom(client):
    wid = new_worksheet(client)["worksheet_id"]
    drawn_above = {"x0": 70, "x1": 830, "k": [0.0, 80.0]}                   # above every detected line
    one = fill(client, wid, sections=[{"lines": [2], "line_list": [drawn_above], "text": ["sus", "jos"]}],
               seed=3)
    assert one.status_code == 200 and "2 lines" in one.headers["x-fill-log"]
    same = fill(client, wid, sections=[{"line_list": [drawn_above], "lines": [2], "text": ["sus", "jos"]}],
                seed=3)
    assert same.content == one.content                                      # order given doesn't matter


def test_frames_scan_and_a4(client):
    wid = new_worksheet(client)["worksheet_id"]
    pic = upload(client, f"/api/worksheets/{wid}/pictures", png_bytes(np.zeros((100, 160, 3), np.uint8)))
    assert pic.status_code == 201
    frame = {"picture_id": pic.json()["picture_id"], "quad": [[100, 380], [500, 380], [500, 560], [100, 560]]}
    a4 = fill(client, wid, frames=[frame], page_quad=QUAD, output="a4")
    assert decode(a4.content).shape[:2] == (3508, 2480)
    scan = fill(client, wid, page_quad=QUAD, output="scan", format="png")
    assert scan.headers["content-type"] == "image/png"
    assert fill(client, wid, page_quad=QUAD, output="a4", format="pdf").content[:5] == b"%PDF-"


def test_fill_errors_are_explained(client):
    wid = new_worksheet(client)["worksheet_id"]
    r = fill(client, wid, sections=[{"lines": [0, 7], "text": ["x"]}])
    assert r.status_code == 422 and "3 detected lines" in r.json()["detail"]
    assert fill(client, wid, output="a4").status_code == 422                       # needs page_quad
    assert fill(client, wid, sections=[{"lines": [], "text": ["x"]}]).status_code == 422          # no lines at all
    assert fill(client, wid, sections=[{"text": ["x"]}]).status_code == 422
    r = fill(client, wid, sections=[{"lines": [0], "text": ["cuvânt " * 400]}])
    assert r.status_code == 422 and "does not fit" in r.json()["detail"]
    bad_frame = {"picture_id": "../photo", "quad": QUAD}
    assert fill(client, wid, frames=[bad_frame]).status_code == 404


def test_delete_worksheet(client):
    wid = new_worksheet(client)["worksheet_id"]
    assert client.delete(f"/api/worksheets/{wid}").status_code == 204
    assert client.get(f"/api/worksheets/{wid}/photo").status_code == 404


def new_sheet(client):
    r = upload(client, "/api/worksheets", png_bytes(sheet_photo()))
    assert r.status_code == 201
    return r.json()


def test_upload_finds_the_corners_of_a_blank_sheet(client):
    ws = new_sheet(client)
    assert ws["lines"] == [] and np.abs(np.array(ws["sheet"]) - SHEET).max() <= 4
    assert new_worksheet(client)["sheet"] is None                  # a page filling the photo has none


def test_write_puts_text_on_the_sheet_and_nowhere_else(client):
    ws = new_sheet(client)
    body = {"library_id": "demo", "text": "Scris pe foaie.\nAl doilea rand @.", "style": {"line_mm": 10}}
    r = client.post(f"/api/worksheets/{ws['worksheet_id']}/write", json=body)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["x-missing-chars"] == "U+0040"
    out = decode(r.content)
    assert out.shape[:2] == (1320, 1000)                            # small photos come back at twice the size
    photo = cv2.resize(sheet_photo(), (1000, 1320), interpolation=cv2.INTER_CUBIC)
    ink = np.abs(out.astype(int) - photo.astype(int)).sum(2) > 60
    desk = np.ones(ink.shape, np.uint8)
    cv2.fillConvexPoly(desk, np.int32(np.array(SHEET) * 2), 0)
    assert ink.sum() > 300 and not (ink & (desk > 0)).any()


def test_write_as_pdf_and_with_given_corners(client):
    ws = new_sheet(client)
    body = {"library_id": "demo", "text": "pdf", "format": "pdf", "page_quad": SHEET}
    r = client.post(f"/api/worksheets/{ws['worksheet_id']}/write", json=body)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_write_says_when_the_text_does_not_fit(client):
    ws = new_sheet(client)
    body = {"library_id": "demo", "text": " ".join(["cuvant"] * 280), "style": {"line_mm": 16}}
    r = client.post(f"/api/worksheets/{ws['worksheet_id']}/write", json=body)
    assert r.status_code == 422 and "does not fit" in r.json()["detail"]
