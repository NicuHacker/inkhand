"""Worksheet mode: upload a page photo, get its printed lines, write on chosen lines, paste pictures."""
from __future__ import annotations

import secrets

import numpy as np
from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import Response

from .. import engine
from ..schemas import FillIn, LineOut, PictureOut, WorksheetOut, WriteIn
from ..store import ID_RE, read_json, write_json
from ..uploads import image_response, load_image, read_image, save_image
from . import Ctx, ready_hand

router = APIRouter(prefix="/api", tags=["worksheets"])
X0_PAD, X1_PAD = 4, 6            # same defaults the job-file format uses for detected lines


def _mid_y(line: dict) -> float:
    k, x = line["k"], (line["x0"] + line["x1"]) / 2
    return k[0] * x + k[1]


def _worksheet_out(ctx: Ctx, wid: str) -> WorksheetOut:
    d = ctx.store.path("worksheets", wid)
    meta = ctx.store.meta("worksheets", wid)
    lines = read_json(d / "lines.json", [])
    return WorksheetOut(worksheet_id=wid, width=meta["width"], height=meta["height"],
                        lines=[LineOut(**ln) for ln in lines], sheet=read_json(d / "sheet.json", None),
                        expires_at=ctx.store.expires_at("worksheets", wid))


@router.post("/worksheets", status_code=201)
def upload_worksheet(ctx: Ctx, file: UploadFile) -> WorksheetOut:
    """Upload a photographed worksheet page. The printed answer lines are detected right away."""
    img = read_image(file, ctx.settings)
    wid, d = ctx.store.create("worksheets", width=img.shape[1], height=img.shape[0])
    save_image(img, d / "photo.png")
    (d / "pictures").mkdir()
    lines = [{"index": i, "x0": L.x0, "x1": L.x1, "y0": L.y(L.x0), "y1": L.y(L.x1), "k": L.k}
             for i, L in enumerate(engine.detect_lines(img))]
    write_json(d / "lines.json", lines)
    write_json(d / "sheet.json", engine.sheet_corners(img))
    return _worksheet_out(ctx, wid)


@router.get("/worksheets/{worksheet_id}")
def get_worksheet(ctx: Ctx, worksheet_id: str) -> WorksheetOut:
    return _worksheet_out(ctx, worksheet_id)


@router.get("/worksheets/{worksheet_id}/photo", response_class=Response)
def worksheet_photo(ctx: Ctx, worksheet_id: str, max_width: int | None = Query(None, ge=64, le=4096)):
    return image_response(ctx.store.path("worksheets", worksheet_id) / "photo.png", max_width)


@router.post("/worksheets/{worksheet_id}/pictures", status_code=201)
def upload_picture(ctx: Ctx, worksheet_id: str, file: UploadFile) -> PictureOut:
    """Upload a picture to glue into a frame on this worksheet."""
    d = ctx.store.path("worksheets", worksheet_id) / "pictures"
    img = read_image(file, ctx.settings)
    pid = secrets.token_hex(16)
    save_image(img, d / f"{pid}.png")
    return PictureOut(picture_id=pid, width=img.shape[1], height=img.shape[0])


@router.post("/worksheets/{worksheet_id}/fill", response_class=Response, responses={200: {"content": {
    "image/jpeg": {}, "image/png": {}, "application/pdf": {}}}})
def fill_worksheet(ctx: Ctx, worksheet_id: str, body: FillIn) -> Response:
    """Write the sections onto the page and return it as a photo, a flattened scan, or an A4 page."""
    d = ctx.store.path("worksheets", worksheet_id)
    detected = read_json(d / "lines.json", [])
    hand = ready_hand(ctx, body.library_id)

    sections = []
    for n, sec in enumerate(body.sections):
        bad = [i for i in sec.lines or [] if not 0 <= i < len(detected)]
        if bad:
            raise HTTPException(422, f"Section {n}: line(s) {bad} do not exist; "
                                     f"this page has {len(detected)} detected lines.")
        line_list = [{"x0": detected[i]["x0"] + X0_PAD, "x1": detected[i]["x1"] - X1_PAD, "k": detected[i]["k"]}
                     for i in sorted(set(sec.lines or []))]
        line_list += [ln.model_dump() for ln in sec.line_list or []]
        line_list.sort(key=_mid_y)                      # written top to bottom, however they were picked
        sections.append({"line_list": line_list, "text": sec.text, "indent": sec.indent, "hang": sec.hang,
                         "spacing_scale": sec.spacing_scale})

    pictures = []
    for f in body.frames:
        path = d / "pictures" / f"{f.picture_id}.png"
        if not ID_RE.match(f.picture_id) or not path.is_file():
            raise HTTPException(404, f"Unknown picture: {f.picture_id}")
        pictures.append((load_image(path), [list(p) for p in f.quad], f.inset))

    try:
        page = engine.fill(load_image(d / "photo.png"), hand, sections, pictures, body.page_quad, body.ink,
                           body.seed, body.upscale)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    if body.output == "a4":
        img, rgb = np.asarray(page.a4), True             # PIL image, RGB
    else:
        img, rgb = (page.photo if body.output == "photo" else page.flat), False   # OpenCV, BGR
    data = engine.encode([img], body.format, dpi=300, rgb=rgb)
    headers = {"Cache-Control": "no-store", "X-Fill-Log": " | ".join(page.log)}
    if body.format == "pdf":
        headers["Content-Disposition"] = 'attachment; filename="worksheet.pdf"'
    return Response(data, media_type=engine.MEDIA[body.format], headers=headers)


@router.post("/worksheets/{worksheet_id}/write", response_class=Response, responses={200: {"content": {
    "image/jpeg": {}, "image/png": {}, "application/pdf": {}}}})
def write_on_sheet(ctx: Ctx, worksheet_id: str, body: WriteIn) -> Response:
    """Write text across a photographed blank sheet, following its perspective and lighting.

    Lines are invisible and spaced like the Write page's `line_mm` on a page of size `style.page`; the
    writing shrinks a little if needed. Header `X-Missing-Chars` as for /render.
    """
    if len(body.text) > ctx.settings.max_text_chars:
        raise HTTPException(413, f"The text is longer than {ctx.settings.max_text_chars} characters.")
    d = ctx.store.path("worksheets", worksheet_id)
    hand = ready_hand(ctx, body.library_id)
    quad = [list(p) for p in body.page_quad] if body.page_quad else read_json(d / "sheet.json", None)
    try:
        img = engine.write_on_paper(load_image(d / "photo.png"), hand, body.text, quad, body.style)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    data = engine.encode([img], body.format, dpi=300, rgb=False)
    missing = ",".join(f"U+{ord(c):04X}" for c in engine.missing_chars(hand, body.text))
    headers = {"Cache-Control": "no-store", "X-Missing-Chars": missing}
    if body.format == "pdf":
        headers["Content-Disposition"] = 'attachment; filename="paper.pdf"'
    return Response(data, media_type=engine.MEDIA[body.format], headers=headers)


@router.delete("/worksheets/{worksheet_id}", status_code=204)
def delete_worksheet(ctx: Ctx, worksheet_id: str) -> None:
    ctx.store.delete("worksheets", worksheet_id)
