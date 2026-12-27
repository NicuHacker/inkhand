"""Owner-only mode: with a password set, only whoever signs in can use the API."""
import pytest

from inkhand_api import owner

PASSWORD = "a long test password"


@pytest.fixture
def private(make_client):
    return make_client(owner_password=PASSWORD, cookie_secure=False)    # the test client talks plain http


def test_without_a_password_everything_is_open(client):
    assert client.get("/api/session").json() == {"required": False, "owner": True}
    assert client.get("/api/config").json()["private"] is False
    assert client.get("/api/libraries/demo").status_code == 200


def test_visitors_see_only_the_public_endpoints(private):
    assert private.get("/api/healthz").status_code == 200
    cfg = private.get("/api/config").json()
    assert cfg["private"] is True and cfg["demo_library"] == "demo"
    assert private.get("/api/session").json() == {"required": True, "owner": False}
    for method, url in [("GET", "/api/libraries/demo"), ("GET", "/api/libraries/demo/glyphs"),
                        ("POST", "/api/render"), ("POST", "/api/worksheets"), ("GET", "/api/jobs/x"),
                        ("GET", "/api/libraries/demo/glyphs/u0061_0.png")]:
        r = private.request(method, url)
        assert r.status_code == 401 and "sign in" in r.json()["detail"], url


def test_signing_in_opens_everything_and_signing_out_closes_it(private):
    r = private.post("/api/session", json={"password": PASSWORD})
    assert r.status_code == 204
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Path=/api" in cookie and PASSWORD not in cookie
    assert private.get("/api/session").json()["owner"] is True
    r = private.post("/api/render", json={"library_id": "demo", "text": "salut"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    private.delete("/api/session")
    assert private.get("/api/libraries/demo").status_code == 401


def test_a_wrong_or_forged_cookie_does_not_open_it(private):
    assert private.post("/api/session", json={"password": "nope"}).status_code == 401
    private.cookies.set(owner.COOKIE, owner.session_token("another password"), path="/api")
    assert private.get("/api/libraries/demo").status_code == 401


def test_the_sign_in_cookie_is_https_only_by_default(make_client):
    c = make_client(owner_password=PASSWORD)
    assert "Secure" in c.post("/api/session", json={"password": PASSWORD}).headers["set-cookie"]


def test_too_many_wrong_passwords_are_refused_for_a_while(private):
    for _ in range(owner.MAX_FAILS_PER_CLIENT):
        assert private.post("/api/session", json={"password": "guess"}).status_code == 401
    r = private.post("/api/session", json={"password": PASSWORD})
    assert r.status_code == 429 and "Wait" in r.json()["detail"]
