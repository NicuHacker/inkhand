"""Alphabet-sheet photos, and the layouts that say where each character sits on them."""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import Response

from .. import engine
from ..schemas import GuideOut, LayoutOut, SampleOut
from ..uploads import image_response, read_image, save_image
from . import Ctx

router = APIRouter(prefix="/api", tags=["samples"])
LAYOUT_ID = re.compile(r"^[a-z0-9_-]{1,64}$")


@router.post("/samples", status_code=201)
def upload_sample(ctx: Ctx, file: UploadFile) -> SampleOut:
    """Upload a photo of an alphabet sheet. It is stored without its metadata and expires after the TTL."""
    img = read_image(file, ctx.settings)
    sid, d = ctx.store.create("samples", width=img.shape[1], height=img.shape[0])
    save_image(img, d / "photo.png")
    return SampleOut(sample_id=sid, width=img.shape[1], height=img.shape[0],
                     expires_at=ctx.store.expires_at("samples", sid))


@router.get("/samples/{sample_id}")
def get_sample(ctx: Ctx, sample_id: str) -> SampleOut:
    m = ctx.store.meta("samples", sample_id)
    return SampleOut(sample_id=sample_id, width=m["width"], height=m["height"],
                     expires_at=ctx.store.expires_at("samples", sample_id))


@router.get("/samples/{sample_id}/photo", response_class=Response)
def sample_photo(ctx: Ctx, sample_id: str, max_width: int | None = Query(None, ge=64, le=4096)):
    return image_response(ctx.store.path("samples", sample_id) / "photo.png", max_width)


@router.delete("/samples/{sample_id}", status_code=204)
def delete_sample(ctx: Ctx, sample_id: str) -> None:
    ctx.store.delete("samples", sample_id)


def load_layout(ctx, layout_id: str) -> dict:
    guided = engine.guided_layout(layout_id)
    if guided is not None:
        return guided
    path = ctx.settings.layouts_dir / f"{layout_id}.json"
    if not LAYOUT_ID.match(layout_id) or not path.is_file():
        raise HTTPException(404, f"Unknown layout: {layout_id}")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/layouts")
def list_layouts(ctx: Ctx) -> list[LayoutOut]:
    """Built-in layouts. A layout matches one way of filling in an alphabet sheet; `guide-<page>` reads a
    page of the writing guide (see /api/guide) on any lined paper."""
    out = []
    for path in sorted(ctx.settings.layouts_dir.glob("*.json")):
        if not LAYOUT_ID.match(path.stem):
            continue
        layout = json.loads(path.read_text(encoding="utf-8"))
        out.append(LayoutOut(id=path.stem, description=layout.get("_comment", ""),
                             image_size=layout.get("image_size")))
    for page in engine.guide()["pages"]:
        out.append(LayoutOut(id=page["layout_id"], description=engine.guided_layout(page["layout_id"])["_comment"]))
    return out


@router.get("/guide")
def get_guide() -> GuideOut:
    """What to write, page by page and line by line, so a photo can be read without a layout file."""
    return GuideOut(**engine.guide())
