"""Shared application state, handed to routers through FastAPI dependencies."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from .config import Settings
from .engine import HandCache
from .jobs import Jobs
from .owner import Throttle
from .store import Store


@dataclass
class AppContext:
    settings: Settings
    store: Store
    jobs: Jobs
    hands: HandCache
    throttle: Throttle
    library_problem: str | None = None         # why the demo library could not be fetched, if it couldn't

    @classmethod
    def create(cls, settings: Settings) -> AppContext:
        return cls(settings, Store(settings.store_dir, settings.ttl_s, settings.demo_lib), Jobs(settings.workers),
                   HandCache(), Throttle())


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
