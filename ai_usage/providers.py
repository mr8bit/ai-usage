"""Claude and Codex usage providers — port of brainusage's JS providers."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import http_client
from .normalize import normalize_claude_usage, normalize_codex_usage


CLAUDE_REFRESH_ENDPOINT = "https://platform.claude.com/v1/oauth/token"
CLAUDE_USAGE_ENDPOINT = "https://api.anthropic.com/api/oauth/usage"
CLAUDE_OAUTH_BETA_HEADER = "oauth-2025-04-20"
CLAUDE_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
CLAUDE_CREDENTIALS_PATH = "~/.claude/.credentials.json"

CODEX_REFRESH_ENDPOINT = "https://auth.openai.com/oauth/token"
CODEX_USAGE_ENDPOINT = "https://chatgpt.com/backend-api/wham/usage"
CODEX_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
CODEX_CREDENTIALS_PATH = "~/.codex/auth.json"


@dataclass
class ProviderResult:
    ok: bool
    data: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None


def _ok(data: dict[str, Any]) -> ProviderResult:
    return ProviderResult(ok=True, data=data)


def _fail(code: str, message: str, data: dict[str, Any] | None = None) -> ProviderResult:
    return ProviderResult(ok=False, error_code=code, error_message=message, data=data)


def _map_status(status: int) -> str:
    if status in (401, 403):
        return "auth_expired"
    if status == 404:
        return "schema_changed"
    if status == 429:
        return "rate_limited"
    return "network_error"


def _read_credentials(path: str) -> dict[str, Any] | ProviderResult:
    expanded = os.path.expanduser(path)
    file_path = Path(expanded)
    if not file_path.exists():
        return _fail("missing_creds", f"Missing credentials at {expanded}")
    try:
        return json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _fail("parse_error", f"Unable to parse credentials JSON at {expanded}")
    except OSError as err:
        return _fail("missing_creds", f"Cannot read {expanded}: {err}")


def _is_token_expired(creds: dict[str, Any]) -> bool:
    expiry = (
        creds.get("expiresAt")
        or creds.get("expires_at")
        or creds.get("expiry")
    )
    if expiry is None:
        return False
    if isinstance(expiry, (int, float)):
        millis = expiry if expiry > 1e12 else expiry * 1000
        return time.time() * 1000 >= millis
    try:
        from datetime import datetime
        parsed = datetime.fromisoformat(str(expiry).replace("Z", "+00:00"))
        return time.time() >= parsed.timestamp()
    except ValueError:
        return False


# ---------------- Claude ----------------

def _claude_refresh(refresh_token: str | None) -> ProviderResult:
    if not refresh_token:
        return _fail("auth_expired", "OAuth refresh token is missing")
    try:
        resp = http_client.request(
            "POST",
            CLAUDE_REFRESH_ENDPOINT,
            body={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": CLAUDE_CLIENT_ID,
            },
        )
    except Exception as err:  # noqa: BLE001 — network errors are intentional catch-all
        return _fail("network_error", f"Claude refresh failed: {err}")

    if not resp.ok:
        return _fail(_map_status(resp.status), f"Refresh request failed with status {resp.status}")

    try:
        payload = resp.json()
    except json.JSONDecodeError:
        return _fail("schema_changed", "Refresh endpoint returned invalid JSON")

    access = payload.get("accessToken") or payload.get("access_token") or payload.get("token")
    if not access:
        return _fail("auth_expired", "Refresh response did not include an access token")

    return _ok({
        "access_token": access,
        "expires_at": payload.get("expiresAt") or payload.get("expires_at"),
    })


def _claude_fetch_usage(access_token: str) -> ProviderResult:
    try:
        resp = http_client.request(
            "GET",
            CLAUDE_USAGE_ENDPOINT,
            headers={
                "authorization": f"Bearer {access_token}",
                "anthropic-beta": CLAUDE_OAUTH_BETA_HEADER,
            },
        )
    except Exception as err:  # noqa: BLE001
        return _fail("network_error", f"Claude usage fetch failed: {err}")

    if not resp.ok:
        return _fail(_map_status(resp.status), f"Usage request failed with status {resp.status}")

    try:
        return _ok(resp.json())
    except json.JSONDecodeError:
        return _fail("schema_changed", "Usage endpoint returned invalid JSON")


def get_claude_usage() -> ProviderResult:
    creds_or_err = _read_credentials(CLAUDE_CREDENTIALS_PATH)
    if isinstance(creds_or_err, ProviderResult):
        return creds_or_err

    oauth = creds_or_err.get("claudeAiOauth")
    if not oauth:
        return _fail("missing_creds", "Missing claudeAiOauth in credentials JSON")

    access = oauth.get("accessToken") or oauth.get("access_token") or oauth.get("token")
    refresh = oauth.get("refreshToken") or oauth.get("refresh_token")

    if not access or _is_token_expired(oauth):
        refreshed = _claude_refresh(refresh)
        if not refreshed.ok:
            return refreshed
        access = refreshed.data["access_token"]

    usage = _claude_fetch_usage(access)
    if not usage.ok and usage.error_code == "auth_expired":
        refreshed = _claude_refresh(refresh)
        if not refreshed.ok:
            return refreshed
        usage = _claude_fetch_usage(refreshed.data["access_token"])

    if not usage.ok:
        return usage

    normalized = normalize_claude_usage(usage.data)
    if not normalized["has_session_usage"] and not normalized["has_weekly_usage"]:
        return _fail("schema_changed", "Usage payload missing utilization fields")
    if not normalized["has_session_usage"] or not normalized["has_weekly_usage"]:
        return _fail("partial_data", "Usage payload missing one utilization field", normalized["data"])

    return _ok(normalized["data"])


# ---------------- Codex ----------------

def _codex_refresh(refresh_token: str | None) -> ProviderResult:
    if not refresh_token:
        return _fail("auth_expired", "OAuth refresh token is missing")
    try:
        resp = http_client.request(
            "POST",
            CODEX_REFRESH_ENDPOINT,
            body={
                "grant_type": "refresh_token",
                "client_id": CODEX_CLIENT_ID,
                "refresh_token": refresh_token,
            },
        )
    except Exception as err:  # noqa: BLE001
        return _fail("network_error", f"Codex refresh failed: {err}")

    if not resp.ok:
        return _fail(_map_status(resp.status), f"Refresh request failed with status {resp.status}")

    try:
        payload = resp.json()
    except json.JSONDecodeError:
        return _fail("schema_changed", "Refresh endpoint returned invalid JSON")

    access = payload.get("access_token")
    if not access:
        return _fail("auth_expired", "Refresh response did not include an access token")

    return _ok({"access_token": access})


def _codex_fetch_usage(access_token: str, account_id: str | None) -> ProviderResult:
    headers = {"authorization": f"Bearer {access_token}"}
    if account_id:
        headers["ChatGPT-Account-Id"] = account_id

    try:
        resp = http_client.request("GET", CODEX_USAGE_ENDPOINT, headers=headers)
    except Exception as err:  # noqa: BLE001
        return _fail("network_error", f"Codex usage fetch failed: {err}")

    if not resp.ok:
        return _fail(_map_status(resp.status), f"Usage request failed with status {resp.status}")

    try:
        return _ok(resp.json())
    except json.JSONDecodeError:
        return _fail("schema_changed", "Usage endpoint returned invalid JSON")


def get_codex_usage() -> ProviderResult:
    creds_or_err = _read_credentials(CODEX_CREDENTIALS_PATH)
    if isinstance(creds_or_err, ProviderResult):
        return creds_or_err

    tokens = creds_or_err.get("tokens") or {}
    access = tokens.get("access_token")
    refresh = tokens.get("refresh_token")
    account_id = tokens.get("account_id")

    if not access and not refresh:
        return _fail("missing_creds", "Missing tokens.access_token and tokens.refresh_token")

    if not access:
        refreshed = _codex_refresh(refresh)
        if not refreshed.ok:
            return refreshed
        access = refreshed.data["access_token"]

    usage = _codex_fetch_usage(access, account_id)
    if not usage.ok and usage.error_code == "auth_expired":
        refreshed = _codex_refresh(refresh)
        if not refreshed.ok:
            return refreshed
        usage = _codex_fetch_usage(refreshed.data["access_token"], account_id)

    if not usage.ok:
        return usage

    normalized = normalize_codex_usage(usage.data)
    if not normalized["has_primary_window"] and not normalized["has_secondary_window"]:
        return _fail("schema_changed", "Usage payload missing rate_limit windows")
    if normalized["has_partial_data"]:
        return _fail("partial_data", "Usage payload missing one window", normalized["data"])

    return _ok(normalized["data"])


PROVIDERS = {
    "claude": ("Claude", get_claude_usage),
    "codex": ("Codex", get_codex_usage),
}
