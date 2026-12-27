"""Signing in to an owner-only server (see owner.py)."""
from __future__ import annotations

import hmac

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..owner import COOKIE, MAX_AGE_S, client_of, is_owner, session_token
from . import Ctx


class SignIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


router = APIRouter(prefix="/api", tags=["session"])


@router.get("/session")
def session(ctx: Ctx, request: Request) -> dict:
    """Whether a password is needed, and whether this browser is signed in."""
    password = ctx.settings.owner_password
    return {"required": bool(password), "owner": is_owner(request, password)}


@router.post("/session", status_code=204)
def sign_in(ctx: Ctx, request: Request, body: SignIn, response: Response) -> None:
    password = ctx.settings.owner_password
    if not password:
        return
    client = client_of(request)
    if ctx.throttle.blocked(client):
        raise HTTPException(429, "Too many wrong passwords. Wait a few minutes and try again.")
    if not hmac.compare_digest(body.password.encode(), password.encode()):
        ctx.throttle.fail(client)
        raise HTTPException(401, "That password is not right.")
    response.set_cookie(COOKIE, session_token(password), max_age=MAX_AGE_S, path="/api", httponly=True,
                        secure=ctx.settings.cookie_secure, samesite="lax")


@router.delete("/session", status_code=204)
def sign_out(ctx: Ctx, response: Response) -> None:
    response.delete_cookie(COOKIE, path="/api", httponly=True, secure=ctx.settings.cookie_secure, samesite="lax")
