"""Nobody sees data without signing in, and only admins can replace the data file."""
import io
import re

import pytest
from flask import Flask
from werkzeug.security import generate_password_hash

from competitors import auth, config, schema, upload

PASSWORD = "correct horse battery"


@pytest.fixture
def client(monkeypatch, tmp_path):
    pw = generate_password_hash(PASSWORD, method="pbkdf2:sha256:1000")
    monkeypatch.setenv("DASHBOARD_USERS", f"boss={pw};viewer={pw}")
    monkeypatch.setattr(config, "ADMINS", {"boss"})
    monkeypatch.setattr(config, "SECRET_KEY", "test")
    monkeypatch.setattr(config, "ON_RENDER", False)
    monkeypatch.setattr(config, "PICKLE", tmp_path / "competitor_data.pkl")
    auth._failures.clear()
    server = Flask(__name__)
    auth.init_auth(server)
    upload.init_upload(server)
    server.add_url_rule("/", "home", lambda: "secret numbers")
    return server.test_client()


def _token(page):
    return re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)


def _sign_in(client, user="boss", password=PASSWORD, **kw):
    return client.post("/login", data={"csrf": _token(client.get("/login")), "username": user, "password": password}, **kw)


def _send(client, raw):
    return client.post("/admin/data", data={"csrf": _token(client.get("/admin/data")), "datafile": (io.BytesIO(raw), "x.pkl")})


def test_signed_out_visitors_get_the_login_page(client):
    assert client.get("/").headers["Location"] == "/login"
    assert client.get("/admin/data").headers["Location"] == "/login"
    assert client.get("/_dash-layout").status_code == 401
    assert client.post("/_dash-update-component", json={}).status_code == 401


def test_sign_in_and_out(client):
    assert _sign_in(client).headers["Location"] == "/"
    assert client.get("/").text == "secret numbers"
    client.get("/logout")
    assert client.get("/").status_code == 302


@pytest.mark.parametrize("user, password", [("boss", "wrong"), ("nobody", PASSWORD), ("", "")])
def test_wrong_logins_are_refused(client, user, password):
    assert _sign_in(client, user, password).status_code == 401
    assert client.get("/").status_code == 302


def test_a_form_from_another_site_is_refused(client):
    client.get("/login")
    assert client.post("/login", data={"csrf": "made up", "username": "boss", "password": PASSWORD}).status_code == 400


def test_too_many_wrong_passwords_pause_sign_in(client):
    for _ in range(5):
        _sign_in(client, password="wrong")
    assert _sign_in(client).status_code == 429


def test_changing_address_does_not_give_endless_tries(client):
    for i in range(30):
        _sign_in(client, password="wrong", headers={"X-Forwarded-For": f"10.0.0.{i}"})
    assert _sign_in(client, headers={"X-Forwarded-For": "10.9.9.9"}).status_code == 429


def test_nobody_gets_in_when_no_users_are_set(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_USERS", "")
    assert _sign_in(client).status_code == 401


def test_only_admins_can_change_the_data(client, bundle):
    _sign_in(client, "viewer")
    assert client.get("/").status_code == 200
    assert client.get("/admin/data").status_code == 403
    assert client.post("/admin/data", data={"datafile": (io.BytesIO(b"x"), "x.pkl")}).status_code == 403


def test_admin_uploads_a_valid_file(client, bundle, tmp_path):
    schema.save(bundle, tmp_path / "new.pkl")
    _sign_in(client)
    assert _send(client, (tmp_path / "new.pkl").read_bytes()).status_code == 200
    assert len(schema.load(config.PICKLE)["tables"]["reviews"]) == len(bundle["tables"]["reviews"])


class _RunsCode:
    def __reduce__(self):
        import os
        return os.system, ("echo unsafe",)


def test_bad_uploads_change_nothing(client):
    import pickle
    _sign_in(client)
    for raw in (b"not a pickle", pickle.dumps({"format": "other"}), pickle.dumps(_RunsCode())):
        assert _send(client, raw).status_code == 400
    assert not config.PICKLE.exists()


def test_no_uploads_where_the_file_would_be_lost(client, monkeypatch):
    monkeypatch.setattr(config, "CAN_UPLOAD", False)
    _sign_in(client)
    assert "secret file" in client.get("/admin/data").text
    client.post("/admin/data", data={"datafile": (io.BytesIO(b"x"), "x.pkl")})
    assert not config.PICKLE.exists()
