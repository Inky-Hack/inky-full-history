"""Websites open in the browser must not read Inky's data, and requests can't invent devices."""
from fastapi.testclient import TestClient

from server.main import app
from server.session import session

EVIL = {"Origin": "https://evil.example"}


def test_no_cors_for_other_sites():
    c = TestClient(app)   # no lifespan: nothing warms models
    for path in ("/state", "/proof"):
        r = c.get(path, headers=EVIL)
        assert r.status_code == 200
        assert "access-control-allow-origin" not in r.headers
    pre = c.options("/event", headers={**EVIL, "Access-Control-Request-Method": "POST",
                                       "Access-Control-Request-Headers": "content-type"})
    assert "access-control-allow-origin" not in pre.headers


def test_unknown_device_rejected_at_the_door():
    r = TestClient(app).post("/event", json={"device": "tablet", "app": "Chrome", "title": "x"})
    assert r.status_code == 422


def test_session_never_creates_devices_from_request_data():
    before = set(session.devs)
    assert session.on_event({"device": "toaster-%d" % 1, "app": "Chrome", "title": "x"}) == "neutral"
    assert set(session.devs) == before
