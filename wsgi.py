"""Production entry point: gunicorn wsgi:app

Starts even when there is no data on the server yet (first deploy on Render): then only the sign-in
and /admin/data work. The dashboard loads once the data is there: a secret file on the free plan
(added in Render's own pages), or an upload when the service has a disk.

The dashboard is built inside the worker process, at its first request, and not when this file is
imported. Render starts gunicorn with --preload, which imports this file once in the main process;
anything loaded at that point would survive the restart of the workers after an upload.
"""
from __future__ import annotations

import threading

from flask import Flask, redirect

from competitors import config


def _waiting_for_data() -> Flask:
    from competitors import auth, upload

    server = Flask(__name__, static_folder=str(config.ROOT / "assets"), static_url_path="/assets")
    auth.init_auth(server)
    upload.init_upload(server)
    server.add_url_rule("/", "home", lambda: redirect("/admin/data"))
    return server


_server: Flask | None = None
_lock = threading.Lock()


def _build() -> Flask:
    if config.has_data():
        from app import server
        return server
    return _waiting_for_data()       # an upload restarts the workers, which then take the branch above


def app(environ, start_response):
    global _server
    if _server is None:
        with _lock:
            if _server is None:
                _server = _build()
    return _server(environ, start_response)
