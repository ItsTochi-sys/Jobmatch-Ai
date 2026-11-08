"""
Visitor feedback and change requests.

Every valid submission is first appended to a local JSON-lines file
(data/feedback/feedback.jsonl, git-ignored) so nothing is lost, and is
then emailed to the site owner's Gmail when email is configured.

Email settings live in .streamlit/secrets.toml (git-ignored):

    [feedback]
    gmail_address = "you@gmail.com"
    gmail_app_password = "abcd efgh ijkl mnop"   # Google App Password
    send_to = "you@gmail.com"                    # optional; defaults to gmail_address
"""
from __future__ import annotations

import json
import re
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

KINDS = ("Feedback", "Change request", "Bug report")

MAX_NAME = 100
MAX_EMAIL = 200
MIN_MESSAGE = 10
MAX_MESSAGE = 3000

DEFAULT_LOG = Path(__file__).resolve().parents[1] / "data" / "feedback" / "feedback.jsonl"

_EMAIL_RE = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[A-Za-z]{2,}$")


def _one_line(value: str) -> str:
    return " ".join(str(value or "").split())


def validate_feedback(kind: str, name: str, email: str, message: str) -> List[str]:
    errors = []
    if kind not in KINDS:
        errors.append("Choose a feedback type.")
    if len(_one_line(name)) > MAX_NAME:
        errors.append(f"Name must be at most {MAX_NAME} characters.")
    email = _one_line(email)
    if email and (len(email) > MAX_EMAIL or not _EMAIL_RE.match(email)):
        errors.append("Enter a valid email address, or leave it empty.")
    text = str(message or "").strip()
    if len(text) < MIN_MESSAGE:
        errors.append(f"Message must be at least {MIN_MESSAGE} characters.")
    if len(text) > MAX_MESSAGE:
        errors.append(f"Message must be at most {MAX_MESSAGE} characters.")
    return errors


def make_entry(kind: str, name: str, email: str, message: str) -> Dict[str, str]:
    return {
        "received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": kind,
        "name": _one_line(name),
        "email": _one_line(email),
        "message": str(message or "").strip(),
    }


def save_entry(entry: Dict[str, str], log_path: Path = DEFAULT_LOG) -> None:
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_email(entry: Dict[str, str], sender: str, recipient: str) -> EmailMessage:
    preview = _one_line(entry["message"])[:60]
    msg = EmailMessage()
    msg["Subject"] = f"[JobMatch AI] {entry['kind']}: {preview}"
    msg["From"] = formataddr(("JobMatch AI", sender))
    msg["To"] = recipient
    if entry.get("email"):
        msg["Reply-To"] = entry["email"]
    msg.set_content(
        "New message from the JobMatch AI website\n"
        "\n"
        f"Type:     {entry['kind']}\n"
        f"Name:     {entry.get('name') or '(not given)'}\n"
        f"Email:    {entry.get('email') or '(not given)'}\n"
        f"Received: {entry['received_at']}\n"
        "\n"
        "Message:\n"
        f"{entry['message']}\n"
    )
    return msg


def email_settings(config: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """Return usable Gmail settings, or None when email is not configured."""
    if not config:
        return None
    sender = str(config.get("gmail_address", "")).strip()
    password = str(config.get("gmail_app_password", "")).replace(" ", "").strip()
    recipient = str(config.get("send_to", "") or sender).strip()
    if not sender or not password or not recipient:
        return None
    return {"sender": sender, "password": password, "recipient": recipient}


def send_email(
    entry: Dict[str, str],
    settings: Dict[str, str],
    smtp_factory: Callable[..., Any] = smtplib.SMTP_SSL,
) -> None:
    msg = build_email(entry, settings["sender"], settings["recipient"])
    with smtp_factory("smtp.gmail.com", 465, timeout=20) as smtp:
        smtp.login(settings["sender"], settings["password"])
        smtp.send_message(msg)


def submit_feedback(
    kind: str,
    name: str,
    email: str,
    message: str,
    config: Optional[Dict[str, Any]],
    log_path: Path = DEFAULT_LOG,
    smtp_factory: Callable[..., Any] = smtplib.SMTP_SSL,
) -> Dict[str, Any]:
    """
    Validate, save locally, then email. Returns
    {"ok", "errors", "saved", "emailed", "email_error"}.
    """
    result = {"ok": False, "errors": [], "saved": False, "emailed": False, "email_error": ""}

    errors = validate_feedback(kind, name, email, message)
    if errors:
        result["errors"] = errors
        return result

    entry = make_entry(kind, name, email, message)

    try:
        save_entry(entry, log_path)
        result["saved"] = True
    except OSError as exc:
        result["email_error"] = f"local save failed: {exc}"

    settings = email_settings(config)
    if settings is None:
        if not result["email_error"]:
            result["email_error"] = "email is not configured"
    else:
        try:
            send_email(entry, settings, smtp_factory)
            result["emailed"] = True
        except Exception as exc:  # network, auth or SMTP errors
            result["email_error"] = f"{type(exc).__name__}: {exc}"

    result["ok"] = result["saved"] or result["emailed"]
    return result
