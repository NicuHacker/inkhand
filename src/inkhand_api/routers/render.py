"""Text in, handwriting out."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from .. import engine
from ..schemas import RenderIn
from . import Ctx, ready_hand

router = APIRouter(prefix="/api", tags=["render"])


@router.post("/render", response_class=Response, responses={200: {"content": {
    "image/png": {}, "image/jpeg": {}, "application/pdf": {}}}})
def render(ctx: Ctx, body: RenderIn) -> Response:
    """Render text in a library's handwriting.

    PNG and JPEG return one page (`page`); PDF returns every page. Response headers:
    `X-Page-Count`, `X-Page-Index`, and `X-Missing-Chars` (comma-separated code points of characters
    the library cannot write, e.g. `U+00E9`). Empty text gives a blank page.
    """
    if len(body.text) > ctx.settings.max_text_chars:
        raise HTTPException(413, f"The text is longer than {ctx.settings.max_text_chars} characters.")
    hand = ready_hand(ctx, body.library_id)
    pages = engine.render(hand, body.text, body.style)
    if body.format != "pdf" and body.page >= len(pages):
        raise HTTPException(422, f"Page {body.page} does not exist; the text fills {len(pages)} page(s).")
    data = engine.encode(pages, body.format, body.style.dpi, body.page)
    missing = ",".join(f"U+{ord(c):04X}" for c in engine.missing_chars(hand, body.text))
    headers = {"X-Page-Count": str(len(pages)), "X-Page-Index": str(body.page), "X-Missing-Chars": missing,
               "Cache-Control": "no-store"}
    if body.format == "pdf":
        headers["Content-Disposition"] = 'attachment; filename="inkhand.pdf"'
    return Response(data, media_type=engine.MEDIA[body.format], headers=headers)
