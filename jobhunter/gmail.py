"""Create Gmail DRAFTS with the CV attached. Never sends: you review and press Send.

One-time setup: Google Cloud Console -> new project -> enable Gmail API -> OAuth consent
(External, add yourself as test user) -> Credentials -> OAuth client ID (Desktop app)
-> download as credentials.json into this folder. First run opens a browser to authorise.
Scope is gmail.compose only (cannot read your inbox).
"""
from __future__ import annotations
import base64
import mimetypes
from email.message import EmailMessage
from pathlib import Path
from .config import resolve

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def build_message(to: str, subject: str, body: str, attachment: Path | None) -> EmailMessage:
    msg = EmailMessage()
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    if attachment and attachment.exists():
        ctype = mimetypes.guess_type(attachment.name)[0] or "application/octet-stream"
        main, sub = ctype.split("/", 1)
        msg.add_attachment(attachment.read_bytes(), maintype=main, subtype=sub, filename=attachment.name)
    return msg


def _service(cfg: dict):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    g = cfg["gmail"]
    token, creds_file = resolve(g["token_file"]), resolve(g["credentials_file"])
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            creds = InstalledAppFlow.from_client_secrets_file(str(creds_file), SCOPES).run_local_server(port=0)
        token.write_text(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def create_draft(cfg: dict, to: str, subject: str, body: str, cv_path: str | None = None) -> str:
    """cv_path: the CV for this job's track (None = no attachment)."""
    msg = build_message(to, subject, body, resolve(cv_path) if cv_path else None)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    draft = _service(cfg).users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
    return draft["id"]
