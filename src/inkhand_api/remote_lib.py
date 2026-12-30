"""Fetch the demo library from private storage when the server starts.

Free hosting keeps no files between restarts, and the owner's handwriting must never be in the
repository or the image. So the library is kept as a zip (lib.json + glyphs/*.png, made with
`scripts/pack_library.py`) somewhere private, and downloaded and unpacked at start-up. For example a
file in a private GitHub repository, read with a fine-grained token that may only read that repository:

    INKHAND_DEMO_LIB_URL=https://api.github.com/repos/<owner>/<repo>/contents/lib.zip
    INKHAND_DEMO_LIB_TOKEN=<the token>

or an object in a private Supabase Storage bucket (the token is a key that may read it):

    INKHAND_DEMO_LIB_URL=https://<project>.supabase.co/storage/v1/object/<bucket>/lib.zip
"""
from __future__ import annotations

import io
import logging
import re
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

log = logging.getLogger("inkhand_api")
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
ALLOWED = {".json", ".png"}


GITHUB_PAGE = re.compile(r"^https://github\.com/([^/]+)/([^/]+?)(?:\.git)?(?:/(?:blob|raw)/([^/]+)/(.+))?/?$")
GITHUB_RAW = re.compile(r"^https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)$")


def clean(value: str | None) -> str | None:
    """A pasted setting without the spaces, line breaks and quotes that copying tends to add."""
    value = (value or "").strip().strip("\"'").strip()
    return value or None


def api_url(url: str) -> str:
    """Any link to a file in a GitHub repository, as the contents-API URL a token can read.

    Accepts the page of the file (github.com/<o>/<r>/blob/<branch>/<path>), its raw link, or just the
    repository (then the file is lib.zip). Other URLs are returned as they are.
    """
    if m := GITHUB_PAGE.match(url):
        owner, repo, ref, path = m.groups()
        query = f"?ref={ref}" if ref else ""
        return f"https://api.github.com/repos/{owner}/{repo}/contents/{path or 'lib.zip'}{query}"
    if m := GITHUB_RAW.match(url):
        owner, repo, ref, path = m.groups()
        return f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={ref}"
    return url


def problem(e: Exception) -> str:
    """Why the download failed, in words that point at the setting to fix and contain no secret."""
    if isinstance(e, urllib.error.HTTPError):
        hint = {401: "the token is wrong or has expired (INKHAND_DEMO_LIB_TOKEN)",
                403: "the token may not read that repository's contents (INKHAND_DEMO_LIB_TOKEN)",
                404: "the file is not there, or the token cannot see that repository "
                     "(INKHAND_DEMO_LIB_URL / INKHAND_DEMO_LIB_TOKEN)"}.get(e.code, "")
        return f"HTTP {e.code} from the library URL" + (f": {hint}" if hint else "")
    if isinstance(e, urllib.error.URLError):
        return "could not connect to the library URL (INKHAND_DEMO_LIB_URL)"
    if isinstance(e, zipfile.BadZipFile):
        return "the library URL did not return a zip file (INKHAND_DEMO_LIB_URL)"
    if isinstance(e, ValueError):
        return str(e)
    return f"{type(e).__name__} while fetching the library"


GITHUB_CONTENTS = re.compile(r"^https://api\.github\.com/repos/([^/]+)/([^/]+)/contents/([^?]+)")


def _status(url: str, token: str | None) -> int:
    """The HTTP status GitHub answers for this URL with this token (0 if it can't be reached)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=request_headers(url, token)), timeout=20):
            return 200
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:                           # noqa: BLE001
        return 0


def github_diagnosis(url: str, token: str | None) -> str | None:
    """After a 404 from GitHub's contents API, find out which setting is wrong.

    GitHub answers 404 both for a missing file and for a repository the token may not see, so this asks
    about the token and the repository separately. The answer names the repository and the file (to catch
    typos), never the token.
    """
    m = GITHUB_CONTENTS.match(url)
    if not m:
        return None
    owner, repo, path = m.groups()
    if not token:
        return f"{owner}/{repo} is private, so INKHAND_DEMO_LIB_TOKEN must be set"
    if _status("https://api.github.com/user", token) == 401:
        return "GitHub does not accept the token: paste it again into INKHAND_DEMO_LIB_TOKEN"
    if _status(f"https://api.github.com/repos/{owner}/{repo}", token) != 200:
        return (f"the token in INKHAND_DEMO_LIB_TOKEN cannot see {owner}/{repo}. On GitHub, give that token "
                f"access to {repo} (Repository access: Only select repositories), and check that Render has "
                "the same token you edited")
    return (f"the token can see {owner}/{repo} but cannot read {path}. Give it Contents: Read-only, "
            f"or check the file name in INKHAND_DEMO_LIB_URL")


def request_headers(url: str, token: str | None) -> dict[str, str]:
    """The token as each host wants it; GitHub's contents API also needs to be asked for the raw file."""
    host = urlparse(url).hostname or ""
    headers = {"User-Agent": "inkhand-api"}
    if host == "api.github.com":
        headers["Accept"] = "application/vnd.github.raw+json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
        if host.endswith(".supabase.co"):
            headers["apikey"] = token
    return headers


def download(url: str, token: str | None = None, timeout: float = 60) -> bytes:
    headers = request_headers(url, token)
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


def fetch_library(url: str, token: str | None, dest: Path) -> tuple[Path | None, str | None]:
    """Download and unpack the library. Returns (its folder, None), or (None, why) on any failure: a missing
    library must not stop the server."""
    url, token = api_url(clean(url) or ""), clean(token)
    try:
        lib = unpack(download(url, token), dest)
    except Exception as e:                      # noqa: BLE001
        why = problem(e)
        if isinstance(e, urllib.error.HTTPError) and e.code == 404 and (detail := github_diagnosis(url, token)):
            why = f"HTTP 404 from GitHub: {detail}"
        log.error("could not fetch the demo library: %s", why)
        return None, why
    log.warning("demo library fetched into %s", lib)
    return lib, None
