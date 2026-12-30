"""Health and public configuration."""
from __future__ import annotations

from fastapi import APIRouter

from .. import __version__
from ..store import DEMO_ID
from . import Ctx

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/healthz")
def healthz(ctx: Ctx) -> dict:
    """Up or not, and whether the handwriting library is there (and if not, which setting to look at)."""
    s = ctx.settings
    library = ("loaded" if ctx.store.demo_lib else "missing" if (s.demo_lib or s.demo_lib_url) else "none")
    return {"status": "ok", "version": __version__, "library": library, "library_problem": ctx.library_problem}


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
        "library_problem": ctx.library_problem,
    }
