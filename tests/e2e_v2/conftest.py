"""Shared pytest markers and dual-target fixtures for tests/e2e_v2/."""

from __future__ import annotations

from collections.abc import Iterator
import importlib
import os
from pathlib import Path
import sys
import threading
from typing import Any

from flask import Flask
import pytest
from werkzeug.serving import make_server

from tests.e2e_v2.browser_harness import BrowserHarness
from tests.e2e_v2.client import ResearchE2EClient
from tests.e2e_v2.stub_providers import StubProviderServer, create_stub_provider_server

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INFERENCE_DIR = REPO_ROOT / "host_inference"
E2E_LOCAL_USER_ID = "00000000-0000-0000-0000-00000000e2e1"
SERVER_SHUTDOWN_TIMEOUT_SEC = 5.0
CLEARED_ENV_VARS: tuple[str, ...] = (
    "VERCEL",
    "ARCHIPELAGO_RESEARCH_DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_SERVICE_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
)


def pytest_configure(config: pytest.Config) -> None:
    """Register custom markers for the 4-tier E2E test suite."""
    markers = (
        "tier1: Feature coverage E2E tests (primary behaviors)",
        "tier2: Boundary, corner-case, and fault-injection E2E tests",
        "tier3: Cross-feature pairwise integration E2E tests",
        "tier4: Real-world end-to-end user workflow and browser tests",
        "browser: Headless Playwright UI tests (opt-in via RUN_PLAYWRIGHT=1)",
        "live_only: Live deployment tests requiring E2E_BASE_URL",
    )
    for marker in markers:
        config.addinivalue_line("markers", marker)


def _is_truthy(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"1", "true", "yes"}


def _ensure_host_inference_on_path() -> None:
    target = str(HOST_INFERENCE_DIR)
    if target not in sys.path:
        sys.path.insert(0, target)


def _boot_local_hostapp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    """Instantiate hostapp.create_app() with isolated SQLite DB and faculty principal."""
    _ensure_host_inference_on_path()
    for var in CLEARED_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "0")
    monkeypatch.setenv("ARCHIPELAGO_RESEARCH_DB", str(tmp_path / "research_e2e.sqlite3"))
    monkeypatch.setenv("ARCHIPELAGO_QUOTA_DB", str(tmp_path / "quota_e2e.sqlite3"))

    hostapp_mod = importlib.import_module("hostapp")
    context_key = str(hostapp_mod.CONTEXT_KEY)
    app: Flask = hostapp_mod.create_app()
    ctx = app.extensions[context_key]
    principal = {
        "id": E2E_LOCAL_USER_ID,
        "role": "faculty",
        "username": "e2e-faculty",
        "token": "local-e2e-token",
    }
    ctx.auth.principal = lambda: (dict(principal), None)
    ctx.limiter.check_api = lambda: (False, 0)
    ctx.limiter.check_chat = lambda: (False, 0)
    ctx.limiter.check_auth = lambda: (False, 0)
    return app


@pytest.fixture
def stub_provider_server() -> Iterator[StubProviderServer]:
    """Start local ThreadingHTTPServer + fail-closed requests routing."""
    server = create_stub_provider_server()
    with server.transport_routing():
        try:
            yield server
        finally:
            server.close()


@pytest.fixture
def local_flask_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    """Create a local Flask hostapp instance backed by tmp_path SQLite storage."""
    return _boot_local_hostapp(tmp_path, monkeypatch)


@pytest.fixture
def live_base_url(request: pytest.FixtureRequest) -> Iterator[str]:
    """Return E2E_BASE_URL or lazily boot an ephemeral local Werkzeug HTTP server."""
    live = os.environ.get("E2E_BASE_URL", "").strip().rstrip("/")
    if live:
        yield live
        return

    request.getfixturevalue("stub_provider_server")
    app: Flask = request.getfixturevalue("local_flask_app")
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(
        target=server.serve_forever,
        name="e2e-v2-flask-http",
        daemon=True,
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=SERVER_SHUTDOWN_TIMEOUT_SEC)


@pytest.fixture
def e2e_client(request: pytest.FixtureRequest) -> Iterator[ResearchE2EClient]:
    """Provide a dual-target ResearchE2EClient with on-demand local live_base_url resolution."""
    live = os.environ.get("E2E_BASE_URL", "").strip().rstrip("/")
    if live:
        client = ResearchE2EClient(base_url=live)
        try:
            yield client
        finally:
            client.close()
        return

    request.getfixturevalue("stub_provider_server")
    app: Flask = request.getfixturevalue("local_flask_app")
    client = ResearchE2EClient(
        flask_app=app,
        local_http_url_factory=lambda: str(request.getfixturevalue("live_base_url")),
    )
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def browser_harness(live_base_url: str) -> Iterator[BrowserHarness]:
    """Provide a Playwright BrowserHarness when RUN_PLAYWRIGHT=1."""
    if not _is_truthy(os.environ.get("RUN_PLAYWRIGHT")):
        pytest.skip("Set RUN_PLAYWRIGHT=1 to run Playwright browser tests")
    harness = BrowserHarness(base_url=live_base_url)
    try:
        yield harness
    finally:
        harness.close()


@pytest.fixture
def browser_page(browser_harness: BrowserHarness, live_base_url: str) -> Any:
    """Open the /research entry page in Playwright and return the Page object."""
    return browser_harness.open_page(f"{live_base_url}/research")
