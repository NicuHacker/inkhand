"""Runtime settings, read from INKHAND_* environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@dataclass(frozen=True)
class Settings:
    store_dir: Path = Path("var")              # uploads, built libraries, overlays (git-ignored)
    layouts_dir: Path = Path("layouts")        # built-in alphabet-sheet layouts
    demo_lib: Path | None = None               # a ready library served as id "demo" (its files are never written)
    demo_lib_url: str | None = None            # or: download the demo library (a zip) from here at start-up
    demo_lib_token: str | None = None          # key for that download (remote_lib.py)
    demo_editable: bool = False                # allow toggling demo variants; keep off on a public server,
                                               # where every visitor shares the demo's toggles
    cors_origins: tuple[str, ...] = DEFAULT_ORIGINS
    ttl_days: float = 7.0                      # uploads and libraries are deleted after this
    max_upload_mb: float = 15.0
    max_pixels: int = 40_000_000               # refuse decompression bombs before decoding
    max_text_chars: int = 20_000
    workers: int = 2                           # concurrent library builds
    owner_password: str | None = None          # set: the API serves only whoever signs in with it (owner.py)
    cookie_secure: bool = True                 # send the sign-in cookie over HTTPS only
    sweep_interval_s: int = 3600

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)

    @property
    def ttl_s(self) -> float:
        return self.ttl_days * 86400

    @classmethod
    def from_env(cls) -> Settings:
        e = os.environ.get
        origins = e("INKHAND_CORS_ORIGINS")
        return cls(
            store_dir=Path(e("INKHAND_STORE", "var")),
            layouts_dir=Path(e("INKHAND_LAYOUTS", "layouts")),
            demo_lib=Path(e("INKHAND_DEMO_LIB")) if e("INKHAND_DEMO_LIB") else None,
            demo_lib_url=e("INKHAND_DEMO_LIB_URL") or None,
            demo_lib_token=e("INKHAND_DEMO_LIB_TOKEN") or None,
            demo_editable=e("INKHAND_DEMO_EDITABLE", "0").lower() in ("1", "true", "yes"),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()) if origins else DEFAULT_ORIGINS,
            ttl_days=float(e("INKHAND_TTL_DAYS", "7")),
            max_upload_mb=float(e("INKHAND_MAX_UPLOAD_MB", "15")),
            max_pixels=int(e("INKHAND_MAX_PIXELS", "40000000")),
            max_text_chars=int(e("INKHAND_MAX_TEXT_CHARS", "20000")),
            workers=int(e("INKHAND_WORKERS", "2")),
            owner_password=e("INKHAND_OWNER_PASSWORD") or None,
            cookie_secure=e("INKHAND_COOKIE_SECURE", "1").lower() in ("1", "true", "yes"),
        )
