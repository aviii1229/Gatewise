import importlib
import secrets
import sys
import time

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MODE", "live")
    monkeypatch.setenv("DB_KEY", secrets.token_hex(32))
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    for v in ["ADMIN", "VIEWER"]:
        monkeypatch.setenv(v + "_HASH", PasswordHasher().hash("test"))
    sys.modules.pop("app", None)
    app = importlib.import_module("app")
    with TestClient(app.app, base_url="https://testserver") as c:
        yield c, app


headers = {"X-Gatewise": "1"}


def test_security(client):
    c, app = client
    assert c.get("/api/state").status_code == 401
    assert c.post("/api/login", json={}).status_code == 403
    for role in ["viewer", "admin"]:
        assert (
            c.post(
                "/api/login", json={"role": role, "password": "test"}, headers=headers
            ).status_code
            == 200
        )
        assert c.get("/api/state").json()["role"] == role
        assert c.get("/api/config").status_code == (200 if role == "admin" else 403)
        assert c.post("/api/demo", headers=headers).status_code == 403
        if role == "viewer":
            assert c.get("/api/camera/0").status_code == 403
            assert c.post("/api/close/1", headers=headers).status_code == 403
        with app.db.tx():
            app.db.run("UPDATE auth SET expires=0")
        assert c.get("/api/state").status_code == 401


def test_receipt(client):
    c, app = client
    with app.db.tx():
        app.db.finish(time.time())
        app.db.run(
            "UPDATE deliveries SET token='example',expires=? WHERE report=1",
            time.time() + 30,
        )
    assert c.get("/receive/example").status_code == 200
    assert c.post("/receive/example", headers=headers).content.startswith(b"%PDF")
    with app.db.tx():
        app.db.run("UPDATE deliveries SET expires=0")
    assert c.get("/receive/example").status_code == 410


def test_background_rollover(client):
    c, app = client
    with app.db.tx():
        app.db.run("UPDATE shifts SET stop=?", time.time())
    until = time.time() + 7
    while time.time() < until:
        with app.db.lock:
            if (
                app.db.active()["id"] == 2
                and app.db.one(
                    "SELECT count(*) n FROM deliveries WHERE state='delivered'"
                )["n"]
                == 2
            ):
                return
        time.sleep(0.2)
    pytest.fail("scheduler or notifier missed the cutoff")
