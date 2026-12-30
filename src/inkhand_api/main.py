"""The FastAPI application.

    inkhand-api --demo-lib data/lib --demo-editable --reload    # dev server on :8000, docs at /docs
    uvicorn inkhand_api.main:create_app --factory
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .config import Settings
from .deps import AppContext
from .owner import is_owner, needs_owner, refuse
from .remote_lib import fetch_library
from .routers import libraries, meta, render, samples, session, worksheets
from .store import NotFound

log = logging.getLogger("inkhand_api")
LIBRARY_RETRY_S = 300
EXPOSED_HEADERS = ["X-Page-Count", "X-Page-Index", "X-Missing-Chars", "X-Fill-Log", "Content-Disposition"]


async def _sweep_forever(ctx: AppContext) -> None:
    while True:
        await asyncio.sleep(ctx.settings.sweep_interval_s)
        n = await asyncio.to_thread(ctx.store.sweep)
        if n:
            log.info("deleted %d expired item(s)", n)


def _fetch_demo(ctx: AppContext) -> None:
    s = ctx.settings
    lib, ctx.library_problem = fetch_library(s.demo_lib_url or "", s.demo_lib_token, s.store_dir / "demo_lib")
    ctx.store.set_demo_lib(lib)


async def _fetch_until_found(ctx: AppContext) -> None:
    """Free hosting restarts rarely: a library that failed to download is tried again every few minutes."""
    while ctx.store.demo_lib is None:
        await asyncio.sleep(LIBRARY_RETRY_S)
        await asyncio.to_thread(_fetch_demo, ctx)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    ctx = AppContext.create(settings)
    remote = settings.demo_lib is None and bool(settings.demo_lib_url)
    if remote:
        _fetch_demo(ctx)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ctx.store.sweep()
        tasks = [asyncio.create_task(_sweep_forever(ctx))]
        if remote and ctx.store.demo_lib is None:
            tasks.append(asyncio.create_task(_fetch_until_found(ctx)))
        yield
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        ctx.jobs.shutdown()

    app = FastAPI(title="inkhand API", version=__version__, lifespan=lifespan,
                  description="Handwriting synthesis from phone photos. A thin layer over the `inkhand` engine.")
    app.state.ctx = ctx
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"],
                       allow_headers=["*"], expose_headers=EXPOSED_HEADERS)

    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):
        if needs_owner(request) and not is_owner(request, settings.owner_password):
            response = refuse()
        else:
            response = await call_next(request)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"      # ids in URLs are capabilities
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound):
        return JSONResponse({"detail": "Not found (unknown or expired id)."}, status_code=404)

    for module in (meta, session, samples, libraries, render, worksheets):
        app.include_router(module.router)
    return app


def run(argv: list[str] | None = None) -> None:
    import uvicorn

    p = argparse.ArgumentParser(prog="inkhand-api", description="Run the inkhand web API.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true", help="restart on code changes (development)")
    p.add_argument("--demo-lib", help="serve this library folder as the demo (sets INKHAND_DEMO_LIB)")
    p.add_argument("--demo-editable", action="store_true", help="allow toggling demo variants (local use only)")
    a = p.parse_args(argv)
    if a.demo_lib:                              # via the environment, so --reload's worker process sees it too
        os.environ["INKHAND_DEMO_LIB"] = a.demo_lib
    if a.demo_editable:
        os.environ["INKHAND_DEMO_EDITABLE"] = "1"
    uvicorn.run("inkhand_api.main:create_app", factory=True, host=a.host, port=a.port, reload=a.reload)


if __name__ == "__main__":
    run()
