"""The FastAPI application.

    inkhand-api --reload                         # dev server on http://127.0.0.1:8000, docs at /docs
    uvicorn inkhand_api.main:create_app --factory
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .config import Settings
from .deps import AppContext
from .routers import libraries, meta, render, samples, worksheets
from .store import NotFound

log = logging.getLogger("inkhand_api")
EXPOSED_HEADERS = ["X-Page-Count", "X-Page-Index", "X-Missing-Chars", "X-Fill-Log", "Content-Disposition"]


async def _sweep_forever(ctx: AppContext) -> None:
    while True:
        await asyncio.sleep(ctx.settings.sweep_interval_s)
        n = await asyncio.to_thread(ctx.store.sweep)
        if n:
            log.info("deleted %d expired item(s)", n)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    ctx = AppContext.create(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ctx.store.sweep()
        sweeper = asyncio.create_task(_sweep_forever(ctx))
        yield
        sweeper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper
        ctx.jobs.shutdown()

    app = FastAPI(title="inkhand API", version=__version__, lifespan=lifespan,
                  description="Handwriting synthesis from phone photos. A thin layer over the `inkhand` engine.")
    app.state.ctx = ctx
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"],
                       allow_headers=["*"], expose_headers=EXPOSED_HEADERS)

    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"      # ids in URLs are capabilities
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound):
        return JSONResponse({"detail": "Not found (unknown or expired id)."}, status_code=404)

    for module in (meta, samples, libraries, render, worksheets):
        app.include_router(module.router)
    return app


def run(argv: list[str] | None = None) -> None:
    import uvicorn

    p = argparse.ArgumentParser(prog="inkhand-api", description="Run the inkhand web API.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true", help="restart on code changes (development)")
    a = p.parse_args(argv)
    uvicorn.run("inkhand_api.main:create_app", factory=True, host=a.host, port=a.port, reload=a.reload)


if __name__ == "__main__":
    run()
