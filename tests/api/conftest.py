"""API test fixtures: a fresh app per test, backed by a temp store and the synthetic library as the demo."""
import json

import pytest

pytest.importorskip("fastapi", reason="install the api extra: pip install -e '.[dev,api]'")

from fastapi.testclient import TestClient  # noqa: E402

from inkhand_api.config import Settings  # noqa: E402
from inkhand_api.main import create_app  # noqa: E402


@pytest.fixture
def settings(tmp_path, lib_dir):
    layouts = tmp_path / "layouts"
    layouts.mkdir()
    (layouts / "test_sheet.json").write_text(json.dumps({"_comment": "test layout", "image_size": [800, 600]}))
    return Settings(store_dir=tmp_path / "var", layouts_dir=layouts, demo_lib=lib_dir, demo_editable=True,
                    max_upload_mb=1, max_pixels=4_000_000, max_text_chars=2000, workers=1)


@pytest.fixture
def make_client(settings):
    clients = []

    def make(**overrides):
        s = Settings(**{**settings.__dict__, **overrides})
        c = TestClient(create_app(s))
        c.__enter__()
        clients.append(c)
        return c
    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()
