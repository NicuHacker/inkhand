"""HTTP routes, one module per resource."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException

from inkhand import Hand

from ..deps import AppContext, get_ctx

Ctx = Annotated[AppContext, Depends(get_ctx)]


def ready_hand(ctx: AppContext, lib_id: str) -> Hand:
    """A request-private copy of a built library, with the user's disabled variants applied."""
    status = ctx.store.meta("libraries", lib_id).get("status")
    if status != "ready":
        raise HTTPException(409, f"This library is not ready (status: {status}).")
    return ctx.hands.get(ctx.store.lib_dir(lib_id)).fresh(ctx.store.disabled(lib_id))
