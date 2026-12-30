"""On-disk storage for uploads and built libraries.

Every item lives in its own folder named by a random 128-bit id. The id is the only way to reach
an item (there is deliberately no listing endpoint), and everything expires after the TTL:

    var/samples/<id>/photo.png       alphabet-sheet photo, re-encoded (EXIF and GPS dropped)
    var/libraries/<id>/raw, lib      output of extract + build
    var/libraries/<id>/disabled.json variant ids switched off by the user
    var/worksheets/<id>/photo.png    worksheet page + pictures/<pid>.png

The optional demo library is served from its own folder read-only; only its overlay
(var/libraries/demo/disabled.json) is written, and it never expires.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

ID_RE = re.compile(r"^[0-9a-f]{32}$")
DEMO_ID = "demo"
KINDS = ("samples", "libraries", "worksheets")


class NotFound(Exception):
    """Unknown, malformed or expired id. Mapped to HTTP 404."""


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)                       # atomic: readers never see half a file


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


class Store:
    def __init__(self, root: Path, ttl_s: float, demo_lib: Path | None = None):
        self.root, self.ttl_s = Path(root), ttl_s
        self.demo_lib = None
        self.set_demo_lib(demo_lib)
        self._lock = threading.Lock()
        for kind in KINDS:
            (self.root / kind).mkdir(parents=True, exist_ok=True)

    def set_demo_lib(self, demo_lib: Path | None) -> None:
        """Serve this ready library as "demo" (ignored unless it holds a lib.json)."""
        if demo_lib and (Path(demo_lib) / "lib.json").exists():
            self.demo_lib = Path(demo_lib)

    # -- items -------------------------------------------------------------------------------
    def _is_demo(self, kind: str, item_id: str) -> bool:
        return kind == "libraries" and item_id == DEMO_ID and self.demo_lib is not None

    def create(self, kind: str, **meta) -> tuple[str, Path]:
        item_id = secrets.token_hex(16)
        d = self.root / kind / item_id
        d.mkdir()
        write_json(d / "meta.json", {"created": time.time(), **meta})
        return item_id, d

    def path(self, kind: str, item_id: str) -> Path:
        """Folder of an existing item. Ids are validated before they touch the filesystem."""
        if self._is_demo(kind, item_id):
            d = self.root / kind / DEMO_ID
            d.mkdir(exist_ok=True)
            return d
        if kind not in KINDS or not ID_RE.match(item_id):
            raise NotFound(item_id)
        d = self.root / kind / item_id
        if not (d / "meta.json").exists() or self._expired(d):
            raise NotFound(item_id)
        return d

    def meta(self, kind: str, item_id: str) -> dict:
        if self._is_demo(kind, item_id):
            return {"created": None, "status": "ready"}
        return read_json(self.path(kind, item_id) / "meta.json", {})

    def update_meta(self, kind: str, item_id: str, **changes) -> None:
        with self._lock:
            d = self.path(kind, item_id)
            write_json(d / "meta.json", {**read_json(d / "meta.json", {}), **changes})

    def expires_at(self, kind: str, item_id: str) -> float | None:
        created = self.meta(kind, item_id).get("created")
        return None if created is None else created + self.ttl_s

    def delete(self, kind: str, item_id: str) -> None:
        d = self.path(kind, item_id)
        shutil.rmtree(d, ignore_errors=True)

    def _expired(self, d: Path, now: float | None = None) -> bool:
        created = (read_json(d / "meta.json", {}) or {}).get("created")
        return created is not None and (now or time.time()) - created > self.ttl_s

    def sweep(self, now: float | None = None) -> int:
        """Delete every expired item. Returns how many were removed."""
        n = 0
        for kind in KINDS:
            for d in (self.root / kind).iterdir():
                if d.name != DEMO_ID and d.is_dir() and self._expired(d, now):
                    shutil.rmtree(d, ignore_errors=True)
                    n += 1
        return n

    # -- libraries ---------------------------------------------------------------------------
    def lib_dir(self, lib_id: str) -> Path:
        """Folder holding lib.json + glyphs/ for a library."""
        if self._is_demo("libraries", lib_id):
            return self.demo_lib
        return self.path("libraries", lib_id) / "lib"

    def is_demo(self, lib_id: str) -> bool:
        return self._is_demo("libraries", lib_id)

    def disabled(self, lib_id: str) -> set[str]:
        return set(read_json(self.path("libraries", lib_id) / "disabled.json", []))

    def set_enabled(self, lib_id: str, variant_id: str, enabled: bool) -> set[str]:
        with self._lock:
            f = self.path("libraries", lib_id) / "disabled.json"
            off = set(read_json(f, []))
            (off.discard if enabled else off.add)(variant_id)
            write_json(f, sorted(off))
            return off
