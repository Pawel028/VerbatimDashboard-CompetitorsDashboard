"""Production entry point: gunicorn wsgi:app

Starts even when there is no data on the server yet (first deploy on Render): then only the sign-in
and /admin/data work. The dashboard loads once the data is there: a secret file on the free plan
(added in Render's own pages), or an upload when the service has a disk.
"""
from __future__ import annotations

from flask import Flask, redirect

from competitors import config


def _waiting_for_data() -> Flask:
    from competitors import auth, upload

    server = Flask(__name__, static_folder=str(config.ROOT / "assets"), static_url_path="/assets")
    auth.init_auth(server)
    upload.init_upload(server)
    server.add_url_rule("/", "home", lambda: redirect("/admin/data"))
    return server


if config.has_data():
    from app import server as app
else:
    app = _waiting_for_data()        # new data restarts the server, which then takes the branch above
