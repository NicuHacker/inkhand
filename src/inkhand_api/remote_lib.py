"""Fetch the demo library from private storage when the server starts.

Free hosting keeps no files between restarts, and the owner's handwriting must never be in the
repository or the image. So the library is kept as a zip (lib.json + glyphs/*.png, made with
`scripts/pack_library.py`) in a private bucket, and downloaded and unpacked at start-up:

    INKHAND_DEMO_LIB_URL=https://<project>.supabase.co/storage/v1/object/<bucket>/lib.zip
    INKHAND_DEMO_LIB_TOKEN=<a key that may read that bucket>     # sent as Bearer token and apikey
"""
from __future__ import annotations

import io
import logging
import shutil
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

log = logging.getLogger("inkhand_api")
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
ALLOWED = {".json", ".png"}


def download(url: str, token: str | None = None, timeout: float = 60) -> bytes:
    headers = {"Authorization": f"Bearer {token}", "apikey": token} if token else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        data = r.read(MAX_ZIP_BYTES + 1)
    if len(data) > MAX_ZIP_BYTES:
        raise ValueError("the library zip is too large")
    return data


def unpack(data: bytes, dest: Path) -> Path:
    """Unpack a library zip into dest (replacing it). Returns the folder holding lib.json.

    Only .json and .png files are written, and only inside dest: entries with absolute paths or `..`
    are refused, as is a zip that would unpack to more than MAX_UNPACKED_BYTES.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = [m for m in z.infolist() if not m.is_dir()]
        if sum(m.file_size for m in members) > MAX_UNPACKED_BYTES:
            raise ValueError("the library zip unpacks to too much data")
        for m in members:
            p = PurePosixPath(m.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in m.filename:
                raise ValueError(f"unsafe path in the library zip: {m.filename!r}")
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        for m in members:
            p = PurePosixPath(m.filename)
            if p.suffix.lower() not in ALLOWED:
                continue
            target = dest.joinpath(*p.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(m))
    found = sorted(dest.rglob("lib.json"), key=lambda f: len(f.parts))
    if not found:
        raise ValueError("the library zip has no lib.json")
    return found[0].parent


def fetch_library(url: str, token: str | None, dest: Path) -> Path | None:
    """Download and unpack the library; on any failure log why and return None (the server still starts)."""
    try:
        lib = unpack(download(url, token), dest)
    except Exception as e:                      # noqa: BLE001 - a missing demo must not stop the server
        log.error("could not fetch the demo library: %s", e)
        return None
    log.info("demo library fetched into %s", lib)
    return lib
