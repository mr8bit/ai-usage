"""Tiny synchronous HTTP client built on urllib (no third-party deps)."""
from __future__ import annotations

import json as _json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> Any:
        if not self.body:
            return None
        return _json.loads(self.body.decode("utf-8"))


def request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | dict[str, str] | None = None,
    timeout: float = 15.0,
) -> Response:
    encoded_body: bytes | None = None
    request_headers = dict(headers or {})

    if isinstance(body, dict):
        encoded_body = urllib.parse.urlencode(body).encode("utf-8")
        request_headers.setdefault("content-type", "application/x-www-form-urlencoded")
    elif isinstance(body, (bytes, bytearray)):
        encoded_body = bytes(body)
    elif body is None:
        encoded_body = None
    else:
        raise TypeError(f"Unsupported body type: {type(body)}")

    req = urllib.request.Request(url, data=encoded_body, method=method.upper())
    for key, value in request_headers.items():
        req.add_header(key, value)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content = resp.read()
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return Response(status=resp.status, headers=hdrs, body=content)
    except urllib.error.HTTPError as err:
        content = err.read() if err.fp else b""
        hdrs = {k.lower(): v for k, v in (err.headers or {}).items()}
        return Response(status=err.code, headers=hdrs, body=content)
