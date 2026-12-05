"""Dual-target HTTP and Flask WSGI client for opaque-box E2E tests."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http import HTTPStatus
import json
import os
import time
from typing import Any
from urllib.parse import urlencode

from flask import Flask
import requests

DEFAULT_TIMEOUT_SEC = 30.0
DEFAULT_WAIT_TIMEOUT_SEC = 30.0
DEFAULT_POLL_INTERVAL_SEC = 0.25
STATUS_OK = int(HTTPStatus.OK)
MAX_BODY_PREVIEW_CHARS = 300
TERMINAL_CLIENT_STATUSES: frozenset[int] = frozenset(
    {
        int(HTTPStatus.BAD_REQUEST),
        int(HTTPStatus.UNAUTHORIZED),
        int(HTTPStatus.FORBIDDEN),
    }
)
FAILED_SEARCH_STATUSES: frozenset[str] = frozenset({"failed", "error"})


@dataclass(frozen=True)
class E2EResponse:
    """Normalized HTTP response returned by ResearchE2EClient."""

    status_code: int
    headers: dict[str, str]
    content: bytes

    @property
    def ok(self) -> bool:
        """Return True when HTTP status code is in the 2xx range."""
        return HTTPStatus.OK <= self.status_code < HTTPStatus.MULTIPLE_CHOICES

    @property
    def text(self) -> str:
        """Decode body bytes as UTF-8 with replacement on invalid sequences."""
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        """Parse response body bytes as JSON."""
        return json.loads(self.content.decode("utf-8"))

    def header(self, name: str, default: str | None = None) -> str | None:
        """Case-insensitive lookup for an HTTP response header."""
        target = name.casefold()
        for key, value in self.headers.items():
            if key.casefold() == target:
                return value
        return default


class ResearchE2EClient:
    """Dual-mode client targeting either live E2E_BASE_URL or local Flask app."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        flask_app: Flask | None = None,
        auth_token: str | None = None,
        local_http_url: str | None = None,
        local_http_url_factory: Callable[[], str] | None = None,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
    ) -> None:
        resolved_base = (base_url or os.environ.get("E2E_BASE_URL", "")).strip().rstrip("/")
        if not resolved_base and flask_app is None:
            raise ValueError("ResearchE2EClient requires either base_url or flask_app")
        self._live_base_url = resolved_base
        self._local_http_url = (local_http_url or "").strip().rstrip("/")
        self._local_http_url_factory = local_http_url_factory
        self._flask_app = flask_app
        self._test_client = flask_app.test_client() if flask_app is not None else None
        self._timeout_sec = timeout_sec
        self._auth_token = (
            auth_token
            or os.environ.get("E2E_AUTH_TOKEN", "")
            or os.environ.get("ARCHIPELAGO_TOKEN", "")
        ).strip()
        self._session: requests.Session | None = requests.Session() if resolved_base else None
        if self._session is not None and self._auth_token:
            self._session.headers.update({"Authorization": f"Bearer {self._auth_token}"})

    @property
    def is_live(self) -> bool:
        """Return True when targeting an external E2E_BASE_URL."""
        return bool(self._live_base_url)

    @property
    def base_url(self) -> str:
        """Return the base HTTP URL for browser or external HTTP calls (resolved on demand)."""
        if self._live_base_url:
            return self._live_base_url
        if not self._local_http_url and self._local_http_url_factory is not None:
            self._local_http_url = self._local_http_url_factory().strip().rstrip("/")
        return self._local_http_url

    def set_local_http_url(self, url: str) -> None:
        """Attach an ephemeral local Werkzeug HTTP server URL for browser tests."""
        self._local_http_url = url.strip().rstrip("/")

    def _build_headers(self, headers: Mapping[str, str] | None) -> dict[str, str]:
        merged: dict[str, str] = {}
        if self._auth_token:
            merged["Authorization"] = f"Bearer {self._auth_token}"
        if headers:
            merged.update(headers)
        return merged

    def _normalize_path(self, path: str) -> str:
        return path if path.startswith("/") else f"/{path}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_payload: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> E2EResponse:
        rel_path = self._normalize_path(path)
        req_headers = self._build_headers(headers)
        if self._session is not None:
            url = f"{self._live_base_url}{rel_path}"
            resp = self._session.request(
                method=method,
                url=url,
                params=dict(params) if params else None,
                json=dict(json_payload) if json_payload is not None else None,
                headers=req_headers,
                timeout=self._timeout_sec,
            )
            return E2EResponse(
                status_code=int(resp.status_code),
                headers=dict(resp.headers),
                content=bytes(resp.content),
            )

        assert self._test_client is not None
        query = urlencode(params, doseq=True) if params else ""
        full_path = f"{rel_path}?{query}" if query else rel_path
        flask_resp = self._test_client.open(
            full_path,
            method=method,
            json=dict(json_payload) if json_payload is not None else None,
            headers=req_headers,
        )
        return E2EResponse(
            status_code=int(flask_resp.status_code),
            headers=dict(flask_resp.headers),
            content=bytes(flask_resp.get_data()),
        )

    def get(
        self,
        path: str,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> E2EResponse:
        """Issue an HTTP GET request."""
        return self._request("GET", path, params=params, headers=headers)

    def post_json(
        self,
        path: str,
        payload: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> E2EResponse:
        """Issue an HTTP POST request with a JSON body."""
        return self._request("POST", path, json_payload=payload or {}, headers=headers)

    def get_bytes(
        self,
        path: str,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> bytes:
        """Issue an HTTP GET request, assert HTTP 200 OK, and return raw bytes."""
        resp = self.get(path, params=params, headers=headers)
        if resp.status_code != STATUS_OK:
            preview = resp.text[:MAX_BODY_PREVIEW_CHARS]
            raise AssertionError(
                f"GET {path} returned HTTP {resp.status_code} instead of {STATUS_OK}: {preview}"
            )
        return resp.content

    def wait_for_search(
        self,
        request_id: str,
        timeout_sec: float = DEFAULT_WAIT_TIMEOUT_SEC,
        poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
    ) -> dict[str, Any]:
        """Poll /api/research/intelligence/search-status/<request_id> until completed or failed."""
        deadline = time.monotonic() + timeout_sec
        path = f"/api/research/intelligence/search-status/{request_id}"
        while time.monotonic() < deadline:
            resp = self.get(path)
            if resp.status_code in TERMINAL_CLIENT_STATUSES:
                preview = resp.text[:MAX_BODY_PREVIEW_CHARS]
                raise AssertionError(f"GET {path} failed with HTTP {resp.status_code}: {preview}")
            if resp.status_code == STATUS_OK:
                data = resp.json()
                if isinstance(data, dict):
                    status_val = str(data.get("status") or "").strip().lower()
                    if status_val == "completed":
                        return data
                    if status_val in FAILED_SEARCH_STATUSES or bool(data.get("error")):
                        raise RuntimeError(f"Search request {request_id} failed: {data!r}")
            time.sleep(poll_interval_sec)
        raise TimeoutError(f"Search request {request_id} did not complete within {timeout_sec}s")

    def check_readiness(self) -> dict[str, Any]:
        """Verify GET /api/readiness returns HTTP 200 and ok is True."""
        resp = self.get("/api/readiness")
        if resp.status_code != STATUS_OK:
            preview = resp.text[:MAX_BODY_PREVIEW_CHARS]
            raise AssertionError(
                f"GET /api/readiness failed with HTTP {resp.status_code}: {preview}"
            )
        data = resp.json()
        if not isinstance(data, dict) or data.get("ok") is not True:
            raise AssertionError(f"GET /api/readiness missing ok=True: {data!r}")
        return data

    def close(self) -> None:
        """Release underlying HTTP session resources."""
        if self._session is not None:
            self._session.close()
            self._session = None
