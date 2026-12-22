"""Upload on a real gunicorn server, started the way Render starts it (with --preload)."""
from __future__ import annotations

import http.cookiejar
import os
import pickle
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import pytest
from werkzeug.security import generate_password_hash

from competitors import config

pytest.importorskip("fcntl", reason="gunicorn does not run on Windows")
pytest.importorskip("gunicorn")


class Browser:
    def __init__(self, base: str):
        self.base = base
        # like a browser on localhost: send the Secure session cookie over plain http too
        policy = http.cookiejar.DefaultCookiePolicy(secure_protocols=("http", "https"))
        jar = http.cookiejar.CookieJar(policy)
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def get(self, path: str, data: bytes | None = None, headers: dict | None = None) -> tuple[str, str]:
        with self.http.open(urllib.request.Request(self.base + path, data, headers or {}), timeout=30) as r:
            return r.geturl().removeprefix(self.base), r.read().decode()

    def csrf(self, path: str) -> str:
        return re.search(r'name="csrf" value="([^"]+)"', self.get(path)[1]).group(1)

    def login(self, user: str, password: str) -> None:
        form = {"csrf": self.csrf("/login"), "username": user, "password": password}
        self.get("/login", urllib.parse.urlencode(form).encode())

    def upload(self, raw: bytes) -> str:
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n{self.csrf("/admin/data")}\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="datafile"; filename="competitor_data.pkl"\r\n\r\n'
                ).encode() + raw + f"\r\n--{b}--\r\n".encode()
        return self.get("/admin/data", body, {"Content-Type": f"multipart/form-data; boundary={b}"})[1]


@pytest.fixture
def site(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = os.environ | {"RENDER": "true", "COMPETITOR_DATA_DIR": str(tmp_path), "SECRET_KEY": "test",
                        "DASHBOARD_USERS": f"ana={generate_password_hash('a-long-password')}", "DASHBOARD_ADMINS": "ana",
                        "GUNICORN_CMD_ARGS": "--preload --access-logfile -"}
    proc = subprocess.Popen([sys.executable, "-m", "gunicorn", "wsgi:app", "--workers", "1", "--threads", "4",
                             "--bind", f"127.0.0.1:{port}"], cwd=config.ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    browser = Browser(f"http://127.0.0.1:{port}")
    try:
        for _ in range(60):
            try:
                browser.get("/login")
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.5)
        yield browser
    finally:
        proc.send_signal(signal.SIGTERM)
        proc.wait(15)


def wait_for(check, seconds: int = 30) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            if check():
                return True
        except (urllib.error.URLError, ConnectionError):
            pass                                     # the worker is restarting
        time.sleep(0.5)
    return False


def test_dashboard_replaces_the_upload_page_and_later_uploads_show(site):
    raw = config.PICKLE.read_bytes()
    site.login("ana", "a-long-password")
    assert site.get("/")[0] == "/admin/data"         # no data yet
    assert "Uploaded" in site.upload(raw)
    assert wait_for(lambda: site.get("/")[0] == "/"), "still on the upload page after the upload"

    second = pickle.loads(raw)
    second["built"] = "SECOND UPLOAD"
    assert "Uploaded" in site.upload(pickle.dumps(second, protocol=4))
    assert wait_for(lambda: "SECOND UPLOAD" in site.get("/_dash-layout")[1]), "still shows the first file"
