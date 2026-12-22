"""Session login in front of the whole app.

Every request except the login page and its static files needs a signed-in session. Passwords
are stored only as hashes (see set_password.py). With no users set up, nobody gets in.
"""
from __future__ import annotations

import hmac
import secrets
import time
from datetime import timedelta
from html import escape

from flask import Flask, jsonify, redirect, request, session
from werkzeug.security import check_password_hash

from . import config

# Failed attempts in 5 minutes: 5 per client address, and 30 per user name because an
# address can be faked. After that, sign-in pauses.
_MAX_TRIES, _MAX_TRIES_USER, _LOCK_SECONDS = 5, 30, 300
_failures: dict[str, list[float]] = {}

PUBLIC_PATHS = ("/login", "/assets/", "/favicon.ico")

# A dummy hash so unknown user names take as long to check as known ones.
_DUMMY_HASH = "pbkdf2:sha256:600000$x$" + "0" * 64


def _client() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()


def _locked(key: str, limit: int) -> bool:
    now = time.time()
    recent = [t for t in _failures.get(key, []) if now - t < _LOCK_SECONDS]
    if recent:
        _failures[key] = recent
    else:
        _failures.pop(key, None)
    return len(recent) >= limit


def _login_page(error: str = "", user: str = "") -> str:
    token = secrets.token_urlsafe(24)
    session["csrf"] = token
    err = f'<div class="login-error" role="alert">{escape(error)}</div>' if error else ""
    return LOGIN_HTML.format(error=err, csrf=token, user=escape(user))


def init_auth(server: Flask) -> None:
    secret = config.SECRET_KEY
    if not secret:
        secret = secrets.token_hex(32)
        print("WARNING: SECRET_KEY is not set; sessions end when the app restarts. "
              "Run `python set_password.py` to create one.")
    server.secret_key = secret
    server.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.ON_RENDER,   # HTTPS only when hosted
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=config.SESSION_MINUTES),
    )
    if not config.users():
        print("WARNING: no DASHBOARD_USERS configured, nobody can sign in. "
              "Run `python set_password.py` first.")

    @server.before_request
    def _require_login():
        path = request.path
        if path.startswith(PUBLIC_PATHS):
            return None
        if session.get("user"):
            session.permanent = True
            return None
        if path.startswith("/_dash") or request.method != "GET":
            return jsonify(error="Signed out. Reload the page to sign in."), 401
        return redirect("/login")

    @server.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            if session.get("user"):
                return redirect("/")
            return _login_page("" if config.users() else "No logins are set up yet. Run python set_password.py, then start the dashboard again.")

        client = _client()
        user = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "")):
            return _login_page("Your sign-in form expired. Please try again.", user), 400
        if _locked("ip " + client, _MAX_TRIES) or _locked("user " + user, _MAX_TRIES_USER):
            return _login_page("Too many attempts. Please wait a few minutes and try again.", user), 429

        stored = config.users().get(user)
        ok = check_password_hash(stored or _DUMMY_HASH, password) and stored is not None
        if not ok:
            for key in ("ip " + client, *(["user " + user] if stored else [])):
                _failures.setdefault(key, []).append(time.time())
            return _login_page("That user name and password don't match.", user), 401

        _failures.pop("ip " + client, None)
        session.clear()
        session["user"] = user
        session.permanent = True
        return redirect("/")

    @server.route("/logout")
    def logout():
        session.clear()
        return redirect("/login")


LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Sign in · Competitor Insights</title>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/style.css">
<link rel="icon" href="/assets/favicon.svg">
</head>
<body class="login-body">
<main class="login-panel">
  <form method="post" action="/login" class="login-form" autocomplete="on">
    <h2>Competitor Insights</h2>
    <p class="login-sub">Sign in to the dashboard</p>
    {error}
    <input type="hidden" name="csrf" value="{csrf}">
    <label for="username">User name</label>
    <input id="username" name="username" type="text" value="{user}" required autofocus autocomplete="username">
    <label for="password">Password</label>
    <input id="password" name="password" type="password" required autocomplete="current-password">
    <button type="submit">Sign in</button>
  </form>
</main>
</body>
</html>
"""
