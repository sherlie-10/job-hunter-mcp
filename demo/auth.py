"""Optional single-owner Google OIDC login. No Gmail scope or tokens retained."""
import os
import secrets
import time
import hashlib
from collections import deque
from threading import Lock
from datetime import timedelta
from flask import abort, redirect, render_template, request, session

PUBLIC_ORIGIN = "https://job-hunter-mcp.onrender.com"
KEYS = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "WORKSPACE_OWNER_EMAIL", "WORKSPACE_SESSION_KEY", "WORKSPACE_ACCESS_PASSWORD")


def install_auth(app, settings=None, oauth_client=None):
    values = {k: (settings if settings is not None else os.environ).get(k, "").strip() for k in KEYS}
    # Partial configuration fails closed rather than silently exposing the owner interface.
    google_requested = any(values[k] for k in KEYS[:3])
    configured = all(values[k] for k in KEYS[:4]) and len(values["WORKSPACE_SESSION_KEY"]) >= 32
    password = values["WORKSPACE_ACCESS_PASSWORD"]
    password_ready = not google_requested and len(password) >= 20 and len(values["WORKSPACE_SESSION_KEY"]) >= 32
    requested = any(values.values())
    mode = "google" if configured else "password" if password_ready else "locked" if requested else "device"
    app.config.update(WORKSPACE_AUTH=mode,
                      SECRET_KEY=values["WORKSPACE_SESSION_KEY"] or secrets.token_hex(32),
                      SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
    if configured and oauth_client is None:
        from authlib.integrations.flask_client import OAuth
        oauth = OAuth(app)
        oauth_client = oauth.register(name="google", client_id=values["GOOGLE_CLIENT_ID"],
                                     client_secret=values["GOOGLE_CLIENT_SECRET"],
                                     server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
                                     client_kwargs={"scope": "openid email", "code_challenge_method": "S256"})
    owner = values["WORKSPACE_OWNER_EMAIL"].casefold()
    password_fingerprint = hashlib.sha256(password.encode()).hexdigest()
    attempts, lock = deque(), Lock()

    def signed_in():
        return (configured and session.get("owner") == owner and bool(session.get("subject"))) or (
            password_ready and session.get("password_fingerprint") == password_fingerprint)

    @app.before_request
    def require_workspace():
        if request.path == "/workspace" and requested and not signed_in():
            return redirect("/login")

    @app.get("/login")
    def login():
        if signed_in():
            return redirect("/workspace?hours=336&track=ai_engineer&location=india&unclear=1")
        if password_ready:
            session["login_csrf"] = secrets.token_urlsafe(32)
        return render_template("login.html", mode=mode, csrf=session.get("login_csrf", ""))

    @app.post("/login")
    def password_login():
        if not password_ready:
            abort(503)
        expected = session.pop("login_csrf", "")
        supplied = request.form.get("csrf", "")
        if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
            abort(403)
        with lock:
            now = time.monotonic()
            while attempts and now - attempts[0] >= 60:
                attempts.popleft()
            if len(attempts) >= 8:
                return render_template("login.html", mode=mode, error="Too many attempts. Wait a minute, then reload."), 429
            attempts.append(now)
        candidate = request.form.get("password", "")
        if len(candidate) > 200 or not secrets.compare_digest(candidate.encode(), password.encode()):
            session["login_csrf"] = secrets.token_urlsafe(32)
            return render_template("login.html", mode=mode, csrf=session["login_csrf"], error="Invalid access code."), 403
        session.clear()
        session.permanent = True
        session["password_fingerprint"] = password_fingerprint
        session["logout_csrf"] = secrets.token_urlsafe(32)
        return redirect("/workspace?hours=336&track=ai_engineer&location=india&unclear=1")

    @app.get("/auth/google")
    def google_login():
        if not configured:
            abort(503)
        session.clear()
        try:
            return oauth_client.authorize_redirect(PUBLIC_ORIGIN + "/auth/callback")
        except Exception:
            return render_template("login.html", mode="google", error="Sign-in is temporarily unavailable."), 503

    @app.get("/auth/callback")
    def callback():
        if not configured:
            abort(503)
        try:
            # Authlib validates OAuth state, OIDC nonce, signature, audience and expiry.
            token = oauth_client.authorize_access_token()
            info = token.get("userinfo") or {}
            if info.get("email_verified") is not True or str(info.get("email", "")).casefold() != owner or not info.get("sub"):
                session.clear()
                return render_template("login.html", mode="google", error="This account is not authorized."), 403
            session.clear()
            session.permanent = True
            session["owner"] = owner
            session["subject"] = str(info["sub"])
            session["logout_csrf"] = secrets.token_urlsafe(32)
            return redirect("/workspace?hours=336&track=ai_engineer&location=india&unclear=1")
        except Exception:
            session.clear()
            return render_template("login.html", mode="google", error="Sign-in could not be verified. Please try again."), 403

    @app.post("/logout")
    def logout():
        expected = session.get("logout_csrf", "")
        supplied = request.form.get("csrf", "")
        if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
            abort(403)
        session.clear()
        return redirect("/")
