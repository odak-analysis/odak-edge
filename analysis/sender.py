"""Build, validate and send aggregate payloads to the central server (ODK-53).

The edge token comes only from the environment; it is never logged or written.
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import math
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

import jsonschema

from .aggregates import HourlyTotals

TOKEN_VARIABLE = "ODAK_EDGE_TOKEN"
DEFAULT_SEND_INTERVAL_SECONDS = 60.0
DEFAULT_TIMEOUT_SECONDS = 10.0
_SERVER_KEYS = frozenset({"url", "send_interval_seconds"})
_TRANSIENT_STATUSES = frozenset({408, 429})
_SCHEMA = json.loads((Path(__file__).parent / "schemas" / "aggregate-v1.schema.json")
                     .read_text(encoding="utf-8"))
_VALIDATOR = jsonschema.Draft202012Validator(_SCHEMA, format_checker=jsonschema.FormatChecker())


def _is_local_host(host: str | None) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class ServerConfig:
    url: str
    send_interval_seconds: float = DEFAULT_SEND_INTERVAL_SECONDS

    def __post_init__(self) -> None:
        if not isinstance(self.url, str):
            raise ValueError(f"server url must be a string, got {self.url!r}")
        parts = urlsplit(self.url)
        if parts.scheme == "https" and parts.hostname:
            pass
        elif parts.scheme == "http" and _is_local_host(parts.hostname):
            pass
        else:
            raise ValueError("server url must use https; plain http is allowed only for "
                             f"localhost, got {self.url!r}")
        interval = self.send_interval_seconds
        if (isinstance(interval, bool) or not isinstance(interval, (int, float))
                or not math.isfinite(interval) or interval <= 0):
            raise ValueError(f"send_interval_seconds must be a positive number, got {interval!r}")


def load_server_config(path: Path) -> ServerConfig:
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    table = data.get("server")
    if not isinstance(table, dict):
        raise ValueError("the configuration needs a [server] table")
    unknown = sorted(set(table) - _SERVER_KEYS)
    if unknown:
        raise ValueError(f"unknown [server] setting(s): {', '.join(unknown)}")
    if "url" not in table:
        raise ValueError("[server] url is missing")
    interval = table.get("send_interval_seconds", DEFAULT_SEND_INTERVAL_SECONDS)
    return ServerConfig(table["url"], float(interval) if isinstance(interval, int)
                        and not isinstance(interval, bool) else interval)


def read_token(environ: Mapping[str, str]) -> str:
    token = environ.get(TOKEN_VARIABLE, "").strip()
    if not token:
        raise ValueError(f"set the {TOKEN_VARIABLE} environment variable to the store's edge token")
    return token


def build_payload(store_id: str, totals: HourlyTotals, sent_at: datetime) -> dict[str, Any]:
    payload = {"version": 1, "store_id": store_id, "sent_at": sent_at.isoformat(),
               "records": totals.records()}
    validate_payload(payload)
    return payload


def validate_payload(payload: Mapping[str, Any]) -> None:
    """Raise ``jsonschema.ValidationError`` for a payload the v1 schema rejects."""
    _VALIDATOR.validate(payload)


class SendOutcome(Enum):
    OK = "ok"
    TRANSIENT = "transient"
    PERMANENT = "permanent"


@dataclass(frozen=True)
class SendResult:
    outcome: SendOutcome
    status: int | None = None
    detail: str = ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # the token must never follow a redirect to another address


class AggregateSender:
    def __init__(self, url: str, token: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._url = url
        self._token = token
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def send(self, payload: Mapping[str, Any]) -> SendResult:
        request = urllib.request.Request(
            self._url, data=json.dumps(payload).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self._token}"})
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                return SendResult(SendOutcome.OK, response.status)
        except urllib.error.HTTPError as error:
            return self._rejected(error)
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as error:
            return SendResult(SendOutcome.TRANSIENT, None, type(error).__name__)

    def _rejected(self, error: urllib.error.HTTPError) -> SendResult:
        status = error.code
        detail = _detail(error)
        transient = status >= 500 or status in _TRANSIENT_STATUSES
        return SendResult(SendOutcome.TRANSIENT if transient else SendOutcome.PERMANENT,
                          status, detail)


def _detail(error: urllib.error.HTTPError) -> str:
    try:
        body = json.loads(error.read().decode("utf-8"))
        text = body.get("detail") if isinstance(body, dict) else None
    except (ValueError, OSError, http.client.HTTPException):
        text = None
    return text if isinstance(text, str) and text else (error.reason or f"HTTP {error.code}")
