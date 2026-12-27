"""Health and public configuration."""
from __future__ import annotations

from fastapi import APIRouter

from .. import __version__
from ..store import DEMO_ID
from . import Ctx

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "version": __version__}


@router.get("/config")
def config(ctx: Ctx) -> dict:
    """What the frontend needs to know: the demo library (if any) and the limits it should enforce too."""
    s = ctx.settings
    return {
        "version": __version__,
        "demo_library": DEMO_ID if ctx.store.demo_lib else None,
        "demo_editable": bool(ctx.store.demo_lib) and s.demo_editable,
        "max_upload_mb": s.max_upload_mb,
        "max_text_chars": s.max_text_chars,
        "ttl_days": s.ttl_days,
        "formats": ["png", "jpeg", "pdf"],
        "private": bool(s.owner_password),
    }
