"""Dynamic tray icon: dual concentric ring chart.

Outer ring  → Claude  5h-session usage (Anthropic orange brand)
Inner ring  → Codex   5h-session usage (Codex green brand)

Each ring shifts toward red as its provider crosses 60% / 80%, so a glance
at the icon tells you both providers' state without reading the label.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "ai-usage"

# Two alternating filenames so AppIndicator picks up changes.
_FILES = ("indicator-a.svg", "indicator-b.svg")
_index = 0

# Brand-tinted palettes per provider, transitioning to red at high usage.
PALETTES = {
    "claude": {
        "ok":   ("#f59e0b", "#fbbf24"),  # warm amber/orange
        "warn": ("#ea580c", "#f97316"),  # deeper orange
        "crit": ("#dc2626", "#ef4444"),  # red
    },
    "codex": {
        "ok":   ("#16a34a", "#22c55e"),  # emerald green
        "warn": ("#ca8a04", "#eab308"),  # mustard
        "crit": ("#dc2626", "#ef4444"),  # red
    },
}


def _status_for(used: float) -> str:
    if used >= 80:
        return "crit"
    if used >= 60:
        return "warn"
    return "ok"


def _arc(cx: float, cy: float, r: float, used: float, color: str, width: float) -> str:
    used = max(0.0, min(100.0, float(used)))
    if used <= 0.0:
        return ""
    circumference = 2 * math.pi * r
    filled = circumference * used / 100.0
    rest = circumference - filled
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
        f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
        f'stroke-dasharray="{filled:.3f} {rest:.3f}" '
        f'transform="rotate(-90 {cx} {cy})"/>'
    )


def render_indicator(claude_used: float | None, codex_used: float | None) -> str:
    """Write a dual-ring SVG icon to disk and return its absolute path."""
    global _index
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    cx = cy = 12.0
    outer_r = 9.0
    inner_r = 5.0
    outer_w = 3.0
    inner_w = 3.0
    track_opacity = 0.30

    c_used = float(claude_used) if claude_used is not None else 0.0
    x_used = float(codex_used) if codex_used is not None else 0.0

    c_palette = PALETTES["claude"][_status_for(c_used)] if claude_used is not None else (None, None)
    x_palette = PALETTES["codex"][_status_for(x_used)] if codex_used is not None else (None, None)

    parts: list[str] = []

    # Outer track + Claude ring
    parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{outer_r}" fill="none" '
        f'stroke="currentColor" stroke-opacity="{track_opacity}" stroke-width="{outer_w}"/>'
    )
    if claude_used is not None:
        c_dark, c_light = c_palette
        parts.append(
            f'<defs><linearGradient id="claudeRing" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0%" stop-color="{c_light}"/>'
            f'<stop offset="100%" stop-color="{c_dark}"/></linearGradient></defs>'
        )
        parts.append(_arc(cx, cy, outer_r, c_used, "url(#claudeRing)", outer_w))

    # Inner track + Codex ring
    parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{inner_r}" fill="none" '
        f'stroke="currentColor" stroke-opacity="{track_opacity}" stroke-width="{inner_w}"/>'
    )
    if codex_used is not None:
        x_dark, x_light = x_palette
        parts.append(
            f'<defs><linearGradient id="codexRing" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0%" stop-color="{x_light}"/>'
            f'<stop offset="100%" stop-color="{x_dark}"/></linearGradient></defs>'
        )
        parts.append(_arc(cx, cy, inner_r, x_used, "url(#codexRing)", inner_w))

    body = "\n  ".join(parts)
    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  {body}
</svg>
"""
    path = CACHE_DIR / _FILES[_index]
    path.write_text(svg, encoding="utf-8")
    _index = 1 - _index
    return str(path)
