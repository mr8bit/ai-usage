from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any


def _clamp_percent(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    if value < 0:
        return 0.0
    if value > 100:
        return 100.0
    return value


def _unix_to_iso(value: Any) -> str | None:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(seconds):
        return None
    return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat()


def normalize_claude_usage(payload: dict[str, Any] | None) -> dict[str, Any]:
    payload = payload or {}
    five = payload.get("five_hour") or {}
    seven = payload.get("seven_day") or {}

    try:
        session_util = float(five.get("utilization"))
        has_session = math.isfinite(session_util)
    except (TypeError, ValueError):
        session_util = 0.0
        has_session = False

    try:
        weekly_util = float(seven.get("utilization"))
        has_weekly = math.isfinite(weekly_util)
    except (TypeError, ValueError):
        weekly_util = 0.0
        has_weekly = False

    return {
        "data": {
            "session_used_pct": _clamp_percent(session_util) if has_session else 0.0,
            "weekly_used_pct": _clamp_percent(weekly_util) if has_weekly else 0.0,
            "session_resets_at_iso": five.get("resets_at"),
            "weekly_resets_at_iso": seven.get("resets_at"),
        },
        "has_session_usage": has_session,
        "has_weekly_usage": has_weekly,
    }


def normalize_codex_usage(payload: dict[str, Any] | None) -> dict[str, Any]:
    payload = payload or {}
    rate_limit = payload.get("rate_limit") or {}
    primary = rate_limit.get("primary_window")
    secondary = rate_limit.get("secondary_window")

    def used_pct(window: dict[str, Any] | None) -> float:
        if not window:
            return 0.0
        try:
            return float(window.get("used_percent"))
        except (TypeError, ValueError):
            return 0.0

    return {
        "data": {
            "session_used_pct": _clamp_percent(used_pct(primary)) if primary else 0.0,
            "weekly_used_pct": _clamp_percent(used_pct(secondary)) if secondary else 0.0,
            "session_resets_at_iso": _unix_to_iso((primary or {}).get("reset_at")),
            "weekly_resets_at_iso": _unix_to_iso((secondary or {}).get("reset_at")),
        },
        "has_primary_window": bool(primary),
        "has_secondary_window": bool(secondary),
        "has_partial_data": not primary or not secondary,
    }
