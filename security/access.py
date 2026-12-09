"""
Temporary open access for the shared copy.

Open-PublicDemo.ps1 writes an end time (ISO 8601, UTC) to
data/open_access_until.txt. Until then, visitors get in without the
password. The app checks on every page load, so the password comes back by
itself when the time is up, without a restart.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

OPEN_ACCESS_FILE = Path(__file__).resolve().parents[1] / "data" / "open_access_until.txt"


def open_access_until(now: datetime | None = None,
                      path: Path | None = None) -> datetime | None:
    """The end of the current open-access window, or None if there is none
    (no file, an unreadable time, or a time already past)."""
    try:
        raw = (path or OPEN_ACCESS_FILE).read_text(encoding="utf-8-sig").strip()
        until = datetime.fromisoformat(raw)
    except (OSError, ValueError):
        return None
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return until if now < until else None
