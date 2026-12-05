"""Local ThreadingHTTPServer and fail-closed requests routing for scholarly stubs."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import sys
import threading
from typing import Any
from urllib.parse import urlsplit

import requests

from tests.e2e_v2.stub_payloads import JSON_CT, StubPayloadRouter

STUB_PREFIX = "/_stub/"
LOCAL_PASS_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
STUBBED_HOSTS: frozenset[str] = frozenset(
    {
        "api.openalex.org",
        "api.semanticscholar.org",
        "api.crossref.org",
        "pub.orcid.org",
        "export.arxiv.org",
        "arxiv.org",
        "api.datacite.org",
        "api.openaire.eu",
        "dblp.org",
        "www.ebi.ac.uk",
        "eutils.ncbi.nlm.nih.gov",
        "api.opencitations.net",
        "doaj.org",
        "api.core.ac.uk",
        "api.elsevier.com",
        "api.clarivate.com",
        "research.google",
    }
)
DEFAULT_SHUTDOWN_TIMEOUT_SEC = 5.0


@dataclass
class FaultRule:
    """Configurable HTTP fault response for a stubbed provider host."""

    status_code: int
    body: bytes = b'{"error":"injected_fault"}'
    content_type: str = JSON_CT
    headers: dict[str, str] = field(default_factory=dict)
    remaining: int | None = None


class _StubHTTPHandler(BaseHTTPRequestHandler):
    """HTTP handler forwarding /_stub/<host>/<path> requests to StubProviderServer."""

    server: _StubThreadingHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress BaseHTTPRequestHandler stderr logging during pytest runs."""
        del format, args

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def _handle(self, method: str) -> None:
        parsed = urlsplit(self.path)
        raw_path = parsed.path
        if not raw_path.startswith(STUB_PREFIX):
            self._write_response(
                int(HTTPStatus.NOT_FOUND),
                JSON_CT,
                b'{"error":"missing_stub_prefix"}',
                {},
            )
            return
        remainder = raw_path[len(STUB_PREFIX) :]
        if "/" in remainder:
            host, target_path = remainder.split("/", 1)
            target_path = "/" + target_path
        else:
            host, target_path = remainder, "/"

        status, content_type, body, extra_headers = self.server.owner.handle_request(
            method=method,
            host=host,
            path=target_path,
            query=parsed.query,
            headers=dict(self.headers),
        )
        self._write_response(status, content_type, body, extra_headers)

    def _write_response(
        self,
        status: int,
        content_type: str,
        body: bytes,
        extra_headers: dict[str, str],
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in extra_headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)


class _StubThreadingHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer bound to a StubProviderServer owner."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], owner: StubProviderServer) -> None:
        self.owner = owner
        super().__init__(server_address, _StubHTTPHandler)


def reset_scholarly_caches() -> None:
    """Clear ProviderReliabilityClient and enrichment TTLCache instances across loaded modules."""
    for mod_name in (
        "archipelago.scholarly.discovery.resilient_http",
        "host_inference.archipelago.scholarly.discovery.resilient_http",
    ):
        mod = sys.modules.get(mod_name)
        if mod is None and mod_name.startswith("archipelago."):
            try:
                mod = importlib.import_module(mod_name)
            except ImportError:
                mod = None
        if mod is not None and hasattr(mod, "reliability_client"):
            mod.reliability_client().clear_cache()

    for mod_name in (
        "archipelago.scholarly.intelligence.enrichment_http",
        "host_inference.archipelago.scholarly.intelligence.enrichment_http",
        "archipelago.scholarly.intelligence.enrichment",
        "host_inference.archipelago.scholarly.intelligence.enrichment",
    ):
        mod = sys.modules.get(mod_name)
        if mod is None and mod_name == "archipelago.scholarly.intelligence.enrichment_http":
            try:
                mod = importlib.import_module(mod_name)
            except ImportError:
                mod = None
        if mod is None:
            continue
        clear_fn = getattr(mod, "clear_enrichment_caches", None)
        if callable(clear_fn):
            clear_fn()
        for attr in ("_AUTHOR_CACHE", "_S2_AUTHOR_CACHE", "_ORCID_CACHE", "_VENUE_CACHE"):
            cache = getattr(mod, attr, None)
            if cache is not None and hasattr(cache, "clear"):
                cache.clear()


class StubProviderServer:
    """Real local HTTP server + fail-closed requests transport hook for scholarly stubs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._router = StubPayloadRouter()
        self._faults: dict[str, FaultRule] = {}
        self.requests_log: list[dict[str, Any]] = []
        self._httpd = _StubThreadingHTTPServer(("127.0.0.1", 0), self)
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="e2e-v2-stub-providers",
            daemon=True,
        )
        self._thread.start()
        self._orig_send: Any = None

    @property
    def port(self) -> int:
        """Return the ephemeral TCP port bound on 127.0.0.1."""
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        """Return base HTTP URL of the stub server."""
        return f"http://127.0.0.1:{self.port}"

    def stub_url(self, host: str, path: str = "/") -> str:
        """Return the direct /_stub/<host><path> URL on the local server."""
        norm_path = path if path.startswith("/") else f"/{path}"
        return f"{self.base_url}{STUB_PREFIX}{host}{norm_path}"

    def set_fault(
        self,
        host: str,
        status_code: int,
        *,
        body: bytes = b'{"error":"injected_fault"}',
        content_type: str = JSON_CT,
        headers: dict[str, str] | None = None,
        remaining: int | None = None,
    ) -> None:
        """Configure a fault response for a stubbed upstream host."""
        with self._lock:
            self._faults[host.lower().strip()] = FaultRule(
                status_code=status_code,
                body=body,
                content_type=content_type,
                headers=dict(headers or {}),
                remaining=remaining,
            )

    def clear_faults(self) -> None:
        """Remove all injected faults."""
        with self._lock:
            self._faults.clear()

    def clear_log(self) -> None:
        """Clear recorded HTTP requests."""
        with self._lock:
            self.requests_log.clear()

    def reset(self) -> None:
        """Reset faults, request logs, and scholarly caches."""
        self.clear_faults()
        self.clear_log()
        reset_scholarly_caches()

    def handle_request(
        self,
        *,
        method: str,
        host: str,
        path: str,
        query: str,
        headers: dict[str, str],
    ) -> tuple[int, str, bytes, dict[str, str]]:
        """Process an incoming stubbed request, applying faults if configured."""
        norm_host = host.lower().strip()
        fault_hit: FaultRule | None = None
        with self._lock:
            rule = self._faults.get(norm_host)
            if rule is not None:
                fault_hit = FaultRule(
                    status_code=rule.status_code,
                    body=rule.body,
                    content_type=rule.content_type,
                    headers=dict(rule.headers),
                    remaining=rule.remaining,
                )
                if rule.remaining is not None:
                    rule.remaining -= 1
                    if rule.remaining <= 0:
                        del self._faults[norm_host]

        if fault_hit is not None:
            response = (
                fault_hit.status_code,
                fault_hit.content_type,
                fault_hit.body,
                fault_hit.headers,
            )
        else:
            response = self._router.dispatch(norm_host, path, query)

        with self._lock:
            self.requests_log.append(
                {
                    "method": method,
                    "host": norm_host,
                    "path": path,
                    "query": query,
                    "headers": headers,
                    "status_code": response[0],
                }
            )
        return response

    def start_transport_routing(self) -> None:
        """Route requests.Session.send for stubbed hosts and fail closed on external hosts."""
        if self._orig_send is not None:
            return
        orig_send = requests.Session.send
        self._orig_send = orig_send
        port = self.port

        def _routed_send(
            session: requests.Session,
            request: requests.PreparedRequest,
            **kwargs: Any,
        ) -> requests.Response:
            raw_url = request.url or ""
            parts = urlsplit(raw_url)
            host = (parts.hostname or "").lower()
            if host in LOCAL_PASS_HOSTS:
                return orig_send(session, request, **kwargs)
            if host in STUBBED_HOSTS:
                path_part = parts.path or "/"
                query_part = f"?{parts.query}" if parts.query else ""
                request.url = f"http://127.0.0.1:{port}{STUB_PREFIX}{host}{path_part}{query_part}"
                return orig_send(session, request, **kwargs)
            raise requests.ConnectionError(
                f"Blocked unstubbed external host in local E2E mode: {host!r} ({raw_url})"
            )

        session_cls: Any = requests.Session
        session_cls.send = _routed_send

    def stop_transport_routing(self) -> None:
        """Restore original requests.Session.send."""
        if self._orig_send is not None:
            session_cls: Any = requests.Session
            session_cls.send = self._orig_send
            self._orig_send = None

    @contextmanager
    def transport_routing(self) -> Iterator[StubProviderServer]:
        """Context manager installing fail-closed local stub routing."""
        reset_scholarly_caches()
        self.start_transport_routing()
        try:
            yield self
        finally:
            self.stop_transport_routing()
            reset_scholarly_caches()

    def close(self) -> None:
        """Stop transport routing and shut down the local HTTP server."""
        self.stop_transport_routing()
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=DEFAULT_SHUTDOWN_TIMEOUT_SEC)


def create_stub_provider_server() -> StubProviderServer:
    """Create and return a running StubProviderServer instance."""
    return StubProviderServer()


__all__ = [
    "LOCAL_PASS_HOSTS",
    "STUBBED_HOSTS",
    "FaultRule",
    "StubProviderServer",
    "create_stub_provider_server",
    "reset_scholarly_caches",
]
