"""/admin/data: signed-in admins upload a new data file (Data/competitor_data.pkl).

The file is loaded safely and checked before it replaces the current one, so a bad file changes
nothing. It never goes into git: on Render it is kept on the persistent disk (COMPETITOR_DATA_DIR).
Only the user names in DASHBOARD_ADMINS may upload, and only where the file survives a restart.
"""
from __future__ import annotations

import hmac
import os
import secrets
import signal
from datetime import datetime
from html import escape

from flask import Flask, request, session

from . import config, schema

MAX_MB = 50


def _page(body: str) -> str:
    return PAGE_HTML.format(body=body)


def _form(message: str = "", ok: bool = False) -> str:
    token = session.setdefault("upload_csrf", secrets.token_urlsafe(24))     # one per session, so two open tabs both work
    if config.PICKLE.exists():
        now = f"The dashboard uses the file saved on {datetime.fromtimestamp(config.PICKLE.stat().st_mtime):%d %b %Y at %H:%M} (server time)."
    else:
        now = "There is no data on the server yet. Upload the data file to start the dashboard."
    note = f'<div class="{"login-ok" if ok else "login-error"}" role="alert">{message}</div>' if message else ""
    return _page(f"""<h2>Dashboard data</h2><p class="login-sub">{now}</p>{note}
      <form method="post" enctype="multipart/form-data" class="upload-form">
        <input type="hidden" name="csrf" value="{token}">
        <label for="datafile">Data file (competitor_data.pkl)</label>
        <input id="datafile" name="datafile" type="file" accept=".pkl" required>
        <button type="submit">Check and upload</button>
      </form>
      <p class="login-foot"><a href="/">Back to the dashboard</a> · <a href="/logout">Sign out</a></p>""")


def _reload_workers() -> bool:
    """Under gunicorn, ask the master process to restart its workers so that they load the new file."""
    if "gunicorn" not in request.environ.get("SERVER_SOFTWARE", ""):
        return False
    os.kill(os.getppid(), signal.SIGHUP)
    return True


def init_upload(server: Flask) -> None:
    server.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024

    @server.route("/admin/data", methods=["GET", "POST"])
    def admin_data():
        if session.get("user") not in config.ADMINS:
            return _page('<h2>Not allowed</h2><p class="login-sub">Your login can view the dashboard but not change its data.</p>'
                         '<p class="login-foot"><a href="/">Back</a> · <a href="/logout">Sign out</a></p>'), 403
        if not config.CAN_UPLOAD:
            return _page('<h2>Data on Render</h2><p class="login-sub">This server has no disk, so its data comes from a secret file. In Render, open '
                         'the service, then Environment, Secret Files, and add or replace <b>competitor_data.txt</b>.</p>'
                         '<p class="login-foot"><a href="/">Back to the dashboard</a> · <a href="/logout">Sign out</a></p>')
        if request.method == "GET":
            return _form()
        if not hmac.compare_digest(request.form.get("csrf", ""), session.get("upload_csrf", "")):
            return _form("The form expired. Please try again."), 400
        file = request.files.get("datafile")
        if not file or not file.filename:
            return _form("Please choose the data file."), 400
        raw = file.read()
        try:
            bundle = schema.read(raw)
        except ValueError as e:
            return _form(f"Not accepted, nothing was changed. The file {escape(str(e)[:900])}"), 400
        config.PICKLE.parent.mkdir(parents=True, exist_ok=True)
        tmp = config.PICKLE.with_name(f".upload-{secrets.token_hex(6)}.tmp")
        tmp.write_bytes(raw)
        if config.PICKLE.exists():                       # keep the previous file next to the new one
            os.replace(config.PICKLE, config.PICKLE.with_suffix(".previous.pkl"))
        os.replace(tmp, config.PICKLE)
        n = {k: len(v) for k, v in bundle["tables"].items()}
        after = "The dashboard loads it within half a minute." if _reload_workers() else "Restart the app to load it."
        return _form(f"Uploaded {n['reviews']:,} reviews of {n['hotels']} hotels, built {escape(str(bundle['built']))}. {after}", ok=True)


PAGE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data · Competitor Insights</title>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/style.css"><link rel="icon" href="/assets/favicon.svg">
</head><body class="login-body"><main class="login-panel"><div class="login-form">{body}</div></main></body></html>"""
