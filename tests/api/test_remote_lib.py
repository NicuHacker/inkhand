"""Fetching the demo library from private storage at start-up."""
import io
import zipfile
from importlib import util
from pathlib import Path

import pytest

from inkhand_api import remote_lib
from inkhand_api.remote_lib import api_url, clean, github_diagnosis, request_headers, unpack

ROOT = Path(__file__).resolve().parents[2]
spec = util.spec_from_file_location("pack_library", ROOT / "scripts" / "pack_library.py")
pack_library = util.module_from_spec(spec)
spec.loader.exec_module(pack_library)


def zipped(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_the_server_starts_with_a_library_fetched_from_a_url(make_client, lib_dir, tmp_path):
    packed = tmp_path / "lib.zip"
    assert pack_library.pack(lib_dir, packed) > 1
    c = make_client(demo_lib=None, demo_lib_url=packed.as_uri())
    assert c.get("/api/config").json()["demo_library"] == "demo"
    lib = c.get("/api/libraries/demo").json()
    assert lib["status"] == "ready" and lib["char_count"] > 50
    assert c.post("/api/render", json={"library_id": "demo", "text": "salut"}).status_code == 200


def test_a_failed_download_still_starts_the_server_and_says_why(make_client, tmp_path):
    c = make_client(demo_lib=None, demo_lib_url=(tmp_path / "missing.zip").as_uri(), demo_lib_token="secret-t0ken")
    health = c.get("/api/healthz").json()
    assert health["library"] == "missing" and "INKHAND_DEMO_LIB_URL" in health["library_problem"]
    assert "secret-t0ken" not in str(health) and "missing.zip" not in str(health)
    assert c.get("/api/config").json()["demo_library"] is None


def test_health_tells_whether_the_library_is_there(client, make_client):
    assert client.get("/api/healthz").json()["library"] == "loaded"
    assert make_client(demo_lib=None).get("/api/healthz").json() | {"version": ""} == {
        "status": "ok", "version": "", "library": "none", "library_problem": None}


def test_pasted_settings_and_github_links_are_tidied():
    assert clean('  "github_pat_x"\n') == "github_pat_x" and clean("  ") is None
    api = "https://api.github.com/repos/me/hand/contents/lib.zip"
    assert api_url(api) == api
    assert api_url("https://github.com/me/hand") == api
    assert api_url("https://github.com/me/hand/blob/main/lib.zip") == api + "?ref=main"
    assert api_url("https://raw.githubusercontent.com/me/hand/main/lib.zip") == api + "?ref=main"
    assert api_url("https://abc.supabase.co/storage/v1/object/b/lib.zip").startswith("https://abc.supabase.co")


def test_unpack_finds_lib_json_in_a_folder_and_keeps_only_glyph_files(tmp_path):
    data = zipped({"lib/lib.json": b"{}", "lib/glyphs/u0061_0.png": b"png", "lib/run.sh": b"rm -rf /"})
    lib = unpack(data, tmp_path / "demo")
    assert lib == tmp_path / "demo" / "lib"
    assert (lib / "glyphs" / "u0061_0.png").read_bytes() == b"png" and not (lib / "run.sh").exists()


@pytest.mark.parametrize("name", ["../evil.json", "/etc/evil.json", "glyphs\\..\\..\\evil.png"])
def test_unpack_refuses_paths_that_leave_the_folder(tmp_path, name):
    with pytest.raises(ValueError, match="unsafe path"):
        unpack(zipped({"lib.json": b"{}", name: b"x"}), tmp_path / "demo")
    assert not (tmp_path / "evil.json").exists()


def test_each_host_gets_the_token_its_way():
    gh = request_headers("https://api.github.com/repos/me/hand/contents/lib.zip", "t0k")
    assert gh["Authorization"] == "Bearer t0k" and gh["Accept"] == "application/vnd.github.raw+json"
    assert "apikey" not in gh
    sb = request_headers("https://abc.supabase.co/storage/v1/object/private/lib.zip", "t0k")
    assert sb["apikey"] == "t0k" and "Accept" not in sb
    assert "Authorization" not in request_headers("https://example.org/lib.zip", None)


LIB = "https://api.github.com/repos/me/hand/contents/lib.zip"


@pytest.mark.parametrize("answers, expected", [
    ({"user": 401}, "does not accept the token"),
    ({"user": 200, "repo": 404}, "cannot see me/hand"),
    ({"user": 200, "repo": 200}, "can see me/hand but cannot read lib.zip"),
])
def test_a_github_404_is_narrowed_down_to_the_setting_to_fix(monkeypatch, answers, expected):
    def status(url, token):
        return answers["user"] if url.endswith("/user") else answers["repo"]
    monkeypatch.setattr(remote_lib, "_status", status)
    why = github_diagnosis(LIB, "secret-t0ken")
    assert expected in why and "secret-t0ken" not in why


def test_a_github_404_without_a_token_asks_for_one():
    assert "must be set" in github_diagnosis(LIB, None)
    assert github_diagnosis("https://example.org/lib.zip", "t") is None


def test_unpack_needs_a_lib_json(tmp_path):
    with pytest.raises(ValueError, match="no lib.json"):
        unpack(zipped({"glyphs/u0061_0.png": b"png"}), tmp_path / "demo")
