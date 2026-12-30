"""Glyph libraries: build one from an uploaded sheet, inspect its variants, switch variants on and off."""
from __future__ import annotations

import re
from functools import partial

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response

from .. import engine
from ..schemas import CharOut, JobOut, LibraryCreate, LibraryCreated, LibraryOut, SheetReport, VariantOut, VariantPatch
from ..uploads import load_image
from . import Ctx
from .samples import load_layout

router = APIRouter(prefix="/api", tags=["libraries"])
VARIANT_ID = re.compile(r"^u[0-9a-f]{4,6}_\d{1,3}$")


@router.post("/libraries", status_code=202)
def create_library(ctx: Ctx, body: LibraryCreate) -> LibraryCreated:
    """Start building a library from uploaded sheets (alphabet sheets or guide pages). Poll the returned job."""
    store = ctx.store
    sheets = body.sheet_list()
    loaded = [(store.path("samples", s.sample_id) / "photo.png", load_layout(ctx, s.layout_id)) for s in sheets]
    lib_id, workdir = store.create("libraries", status="building", sheets=[s.model_dump() for s in sheets])

    def work(report):
        return engine.build([(partial(load_image, path), layout) for path, layout in loaded], workdir, report)

    job = ctx.jobs.submit(
        "build_library", work,
        on_done=lambda result: store.update_meta("libraries", lib_id, status="ready", result=result),
        on_error=lambda message: store.update_meta("libraries", lib_id, status="failed", error=message),
    )
    store.update_meta("libraries", lib_id, job_id=job.id)
    return LibraryCreated(library_id=lib_id, job_id=job.id)


@router.get("/jobs/{job_id}")
def get_job(ctx: Ctx, job_id: str) -> JobOut:
    job = ctx.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Unknown job (jobs are kept for a day and do not survive a restart).")
    return JobOut(id=job.id, kind=job.kind, state=job.state, step=job.step, progress=job.progress,
                  message=job.message, result=job.result)


@router.get("/libraries/{lib_id}")
def get_library(ctx: Ctx, lib_id: str) -> LibraryOut:
    store = ctx.store
    meta = store.meta("libraries", lib_id)
    out = LibraryOut(id=lib_id, status=meta.get("status", "building"), error=meta.get("error"),
                     is_demo=store.is_demo(lib_id), expires_at=store.expires_at("libraries", lib_id))
    if out.status == "ready":
        index = engine.library_index(store.lib_dir(lib_id))
        out = out.model_copy(update={**engine.coverage(index, store.disabled(lib_id)),
                                     "source_line_spacing": index.get("source_line_spacing"),
                                     "sheets": _sheet_reports(meta)})
    return out


def _sheet_reports(meta: dict) -> list[SheetReport]:
    reports = (meta.get("result") or {}).get("sheets") or []
    out = []
    for sheet, report in zip(meta.get("sheets", []), reports, strict=False):
        report = report or {}
        out.append(SheetReport(**sheet, lines=report.get("lines", []), warnings=report.get("warnings", [])))
    return out


def _ready_index(ctx: Ctx, lib_id: str) -> dict:
    status = ctx.store.meta("libraries", lib_id).get("status")
    if status != "ready":
        raise HTTPException(409, f"This library is not ready (status: {status}).")
    return engine.library_index(ctx.store.lib_dir(lib_id))


def _find_variant(index: dict, variant_id: str) -> tuple[str, dict]:
    if VARIANT_ID.match(variant_id):
        for ch, variants in index["glyphs"].items():
            for v in variants:
                if engine.variant_id(v) == variant_id:
                    return ch, v
    raise HTTPException(404, f"Unknown glyph variant: {variant_id}")


def _variant_out(lib_id: str, entry: dict, shape: tuple[int, int], disabled: set[str]) -> VariantOut:
    vid = engine.variant_id(entry)
    return VariantOut(id=vid, url=f"/api/libraries/{lib_id}/glyphs/{vid}.png", baseline=entry["baseline"],
                      sp=entry["sp"], width=shape[1], height=shape[0], enabled=vid not in disabled)


@router.get("/libraries/{lib_id}/glyphs")
def list_glyphs(ctx: Ctx, lib_id: str) -> list[CharOut]:
    """Every character with all of its variants, in library order."""
    index = _ready_index(ctx, lib_id)
    disabled = ctx.store.disabled(lib_id)
    hand = ctx.hands.get(ctx.store.lib_dir(lib_id))
    shapes = {g.id: g.alpha.shape for gs in hand.glyphs.values() for g in gs}
    return [CharOut(char=ch, codepoint=f"U+{ord(ch):04X}",
                    variants=[_variant_out(lib_id, v, shapes[engine.variant_id(v)], disabled) for v in variants])
            for ch, variants in index["glyphs"].items()]


@router.get("/libraries/{lib_id}/glyphs/{variant_id}.png", response_class=FileResponse)
def glyph_png(ctx: Ctx, lib_id: str, variant_id: str,
              ink: str | None = Query(None, pattern=r"^[0-9a-fA-F]{6}$",
                                      description="hex colour without #: returns ink on transparent (RGBA)")):
    """One variant: the stored 8-bit alpha mask (255 = ink), or with `ink`, coloured ink on transparent."""
    _, entry = _find_variant(_ready_index(ctx, lib_id), variant_id)
    path = ctx.store.lib_dir(lib_id) / entry["file"]
    headers = {"Cache-Control": "private, max-age=86400"}
    if ink:
        return Response(engine.tinted_glyph(path, f"#{ink}"), media_type="image/png", headers=headers)
    return FileResponse(path, media_type="image/png", headers=headers)


@router.patch("/libraries/{lib_id}/glyphs/{variant_id}")
def set_variant(ctx: Ctx, lib_id: str, variant_id: str, body: VariantPatch) -> VariantOut:
    """Switch a variant on or off. Disabled variants are never used when writing."""
    if ctx.store.is_demo(lib_id) and not ctx.settings.demo_editable:
        raise HTTPException(403, "The demo library is read-only here. Build your own library to edit it.")
    index = _ready_index(ctx, lib_id)
    _, entry = _find_variant(index, variant_id)
    disabled = ctx.store.set_enabled(lib_id, variant_id, body.enabled)
    shape = next(g.alpha.shape for gs in ctx.hands.get(ctx.store.lib_dir(lib_id)).glyphs.values()
                 for g in gs if g.id == variant_id)
    return _variant_out(lib_id, entry, shape, disabled)


@router.delete("/libraries/{lib_id}", status_code=204)
def delete_library(ctx: Ctx, lib_id: str) -> None:
    """Delete a library and everything built for it, now rather than at expiry."""
    if ctx.store.is_demo(lib_id):
        raise HTTPException(403, "The demo library cannot be deleted.")
    ctx.store.delete("libraries", lib_id)
