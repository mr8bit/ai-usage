"""Formatting helpers for the UI."""
from __future__ import annotations

from datetime import datetime, timezone


def parse_iso(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None


def format_full_datetime(target_iso: str | None) -> str:
    target = parse_iso(target_iso)
    if not target:
        return "—"
    target = target.astimezone()
    return target.strftime("%a, %d %b %H:%M")


def humanize_until(target_iso: str | None, now: datetime | None = None) -> str:
    if not target_iso:
        return "—"
    target = parse_iso(target_iso)
    if not target:
        return "—"
    now = now or datetime.now(timezone.utc)
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    delta = target - now
    seconds = int(delta.total_seconds())
    if seconds <= 0:
        return "now"
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m"
    return "<1m"


def humanize_ago(target: datetime | None, now: datetime | None = None) -> str:
    if not target:
        return "never"
    now = now or datetime.now(timezone.utc)
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    delta = now - target
    seconds = int(delta.total_seconds())
    if seconds < 5:
        return "just now"
    if seconds < 60:
        return f"{seconds}s ago"
    minutes, _ = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m ago"
    hours, _ = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h ago"
    days, _ = divmod(hours, 24)
    return f"{days}d ago"


def status_class(used_pct: float) -> str:
    """Return 'ok'/'warn'/'crit' based on USED percentage (high used = bad)."""
    if used_pct >= 80:
        return "crit"
    if used_pct >= 60:
        return "warn"
    return "ok"


ERROR_LABELS = {
    "missing_creds": "Credentials not found",
    "parse_error": "Cannot parse credentials",
    "auth_expired": "Authentication expired",
    "rate_limited": "Rate limited — try later",
    "schema_changed": "API schema changed",
    "network_error": "Network error",
    "partial_data": "Partial data returned",
}


def error_label(code: str | None) -> str:
    return ERROR_LABELS.get(code or "", "Unknown error")
