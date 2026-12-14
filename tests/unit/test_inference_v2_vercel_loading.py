"""Regression tests for Vercel static caching, lazy library hydration, auth latency, and Inspector defaults."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace

from flask import Flask, jsonify
import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
HOST_ROOT = ROOT / "host_inference"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

from hostapp import security, session_store  # noqa: E402
from hostapp.middleware import register_middleware  # noqa: E402
from hostapp.routes import pages as pages_routes  # noqa: E402
from hostapp.routes import static as static_routes  # noqa: E402


class _FakeAuth:
    def __init__(self, required: bool = False, principal=None):
        self._required = required
        self._principal = principal

    def required(self) -> bool:
        return self._required

    def principal(self):
        return (self._principal, None if self._principal else "login required")


class _FakeLimiter:
    def check_api(self):
        return (False, 0)

    def check_chat(self):
        return (False, 0)


class _StrictLazyEngine:
    @property
    def catalog(self):
        raise AssertionError("Lazy engine proxy should not be hydrated during GET /library")


def _build_jwt(exp: int = 4_000_000_000) -> str:
    def _enc(obj: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    return f"{_enc({'alg': 'HS256'})}.{_enc({'exp': exp})}.sig"


def test_static_assets_keep_public_cdn_cache_even_with_auth_cookie() -> None:
    app = Flask(__name__)
    ctx = SimpleNamespace(
        auth=_FakeAuth(required=True, principal={"id": "u1", "role": "student"}),
        limiter=_FakeLimiter(),
        engine=_StrictLazyEngine(),
    )
    register_middleware(app, ctx)
    static_routes.register(app, ctx)

    @app.get("/api/ping")
    def api_ping():
        return jsonify({"ok": True})

    @app.get("/chat")
    def chat_dummy():
        return "<html>chat</html>"

    client = app.test_client()
    client.set_cookie("archipelago_token", "fake-cookie-token")

    js_resp = client.get("/auth_bridge.js")
    assert js_resp.status_code == 200
    assert "public" in js_resp.headers.get("Cache-Control", "")
    assert "s-maxage=86400" in js_resp.headers.get("CDN-Cache-Control", "")

    css_resp = client.get("/library_showcase_3d.js")
    assert css_resp.status_code == 200
    assert "public" in css_resp.headers.get("Cache-Control", "")

    api_resp = client.get("/api/ping")
    assert api_resp.status_code == 200
    assert "no-store" in api_resp.headers.get("Cache-Control", "")
    assert "no-store" in api_resp.headers.get("CDN-Cache-Control", "")

    chat_resp = client.get("/chat")
    assert chat_resp.status_code == 200
    assert "no-store" in chat_resp.headers.get("Cache-Control", "")


def test_get_library_does_not_hydrate_lazy_engine_proxy() -> None:
    app = Flask(__name__)
    ctx = SimpleNamespace(
        auth=_FakeAuth(required=False),
        limiter=_FakeLimiter(),
        engine=_StrictLazyEngine(),
        cache=SimpleNamespace(stats=lambda: {}),
        started_at=time.monotonic(),
    )
    pages_routes.register(app, ctx)

    resp = app.test_client().get("/library")
    assert resp.status_code == 200


def test_hosted_principal_runs_profile_and_session_concurrently_and_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "1")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "public-test-key")
    monkeypatch.setattr(security.time, "time", lambda: 200.0)

    seen_threads: dict[str, int] = {}

    class _FakeResp:
        def __init__(self, status_code: int, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    def fake_get(url: str, **kwargs):
        if url.endswith("/auth/v1/user"):
            return _FakeResp(200, {"id": "user-123"})
        if url.endswith("/rest/v1/profiles"):
            seen_threads["profile"] = threading.get_ident()
            return _FakeResp(200, [{"username": "sigirguest", "role": "student"}])
        raise AssertionError(f"Unexpected GET {url}")

    def fake_session_action(*args, **kwargs):
        seen_threads["session"] = threading.get_ident()
        return {"status": "active"}

    monkeypatch.setattr(security, "hosted_runtime", lambda: True)
    monkeypatch.setattr(security, "_pooled_get", fake_get)
    monkeypatch.setattr(security, "verified_session_ids", lambda token, uid: ("sid-1", "tok-1"))
    monkeypatch.setattr(security, "session_action", fake_session_action)
    monkeypatch.setattr(session_store, "session_action", fake_session_action)

    guard = security.AuthGuard()
    token = _build_jwt()
    app = Flask(__name__)
    with app.test_request_context("/api/auth/me", headers={"Authorization": f"Bearer {token}"}):
        principal, err = guard.principal()

    assert err is None
    assert principal == {"id": "user-123", "role": "student", "username": "sigirguest", "token": token}
    assert "profile" in seen_threads and "session" in seen_threads

    # Fail-closed when profile lookup returns non-200
    def fail_profile_get(url: str, **kwargs):
        if url.endswith("/auth/v1/user"):
            return _FakeResp(200, {"id": "user-123"})
        return _FakeResp(503, {})

    monkeypatch.setattr(security, "_pooled_get", fail_profile_get)
    guard2 = security.AuthGuard()
    with app.test_request_context("/api/auth/me", headers={"Authorization": f"Bearer {token}"}):
        principal2, err2 = guard2.principal()
    assert principal2 is None
    assert err2 is not None

    # Fail-closed when session_action raises RuntimeError
    monkeypatch.setattr(security, "hosted_runtime", lambda: True)
    monkeypatch.setattr(security, "_pooled_get", fake_get)

    def fail_session(*args, **kwargs):
        raise RuntimeError("rpc unavailable")

    monkeypatch.setattr(security, "session_action", fail_session)
    guard3 = security.AuthGuard()
    with app.test_request_context("/api/auth/me", headers={"Authorization": f"Bearer {token}"}):
        principal3, err3 = guard3.principal()
    assert principal3 is None
    assert err3 == "Durable session verification is unavailable."


def test_inspector_graph_tab_initial_details_and_nonblocking_auth_bridge() -> None:
    ops_html = (ROOT / "host_inference/ui/fragments/chat-operations.html").read_text(encoding="utf-8")
    for tab_id in ("inspector-tab-btn-books", "inspector-tab-btn-graph", "inspector-tab-btn-trace"):
        assert tab_id in ops_html
    books_tag = ops_html.split('id="inspector-pane-books"')[1].split(">")[0]
    assert 'class="hidden"' not in books_tag
    assert "hidden " not in books_tag
    assert "UNVERIFIED FIXTURE" in ops_html

    inspector_js = (ROOT / "host_inference/ui/js/15-inspector.js").read_text(encoding="utf-8")
    assert "const TAB_IDS = ['books', 'graph', 'trace'];" in inspector_js
    assert "initInspectorDefaults" in inspector_js
    assert "Active Index" in inspector_js
    assert "Ready for query" in inspector_js

    bridge_js = (ROOT / "host_inference/ui/auth_bridge.js").read_text(encoding="utf-8")
    install_idx = bridge_js.index("window.fetch = async (input, init) => {")
    ready_idx = bridge_js.index("window.archipelagoAuthReady = (async () => {")
    assert install_idx < ready_idx
    assert "await loadSupabaseCreateClient()" not in bridge_js
    assert "void loadSupabaseCreateClient().then(" in bridge_js


def test_coa_automata_removed_and_library_3d_showcase_safely_boots() -> None:
    ops_html = (ROOT / "host_inference/ui/fragments/chat-operations.html").read_text(encoding="utf-8")
    assert 'data-filter="aut"' not in ops_html
    assert 'data-filter="coa"' not in ops_html

    chat_js = (ROOT / "host_inference/ui/js/04-start-new-chat.js").read_text(encoding="utf-8")
    dom_section_block = chat_js.split("const DOM_SECTIONS = [")[1].split("];")[0]
    assert "key: 'aut'" not in dom_section_block
    assert "key: 'coa'" not in dom_section_block

    library_html = (ROOT / "host_inference/ui/library.html").read_text(encoding="utf-8")
    for removed_id in ("journals-search", "subj-summary-search", "subj-detail-search"):
        assert f"document.getElementById('{removed_id}').oninput" not in library_html
    assert "d.key !== 'aut' && d.key !== 'coa'" in library_html
    assert "Artificial Intelligence: A New Synthesis" not in library_html
    assert 'id="library-bg-video"' in library_html
    assert 'preload="metadata"' in library_html
    assert "const _mountLibraryAuth = () => {" in library_html
    assert "window.addEventListener('DOMContentLoaded', _mountLibraryAuth);" in library_html

    import re as _re

    ids_in_dom = set(_re.findall(r'\bid=["\']([^"\']+)["\']', library_html))
    unguarded_ids = set(
        _re.findall(r"document\.getElementById\(['\"]([^'\"]+)['\"]\)\.(?!\?)[A-Za-z_]+", library_html)
    )
    assert unguarded_ids <= ids_in_dom, f"Unguarded missing DOM IDs: {sorted(unguarded_ids - ids_in_dom)}"

    showcase_js = (ROOT / "host_inference/ui/library_showcase_3d.js").read_text(encoding="utf-8")
    for symbol in (
        "window.LibraryShowcase3D",
        "PMREMGenerator",
        "ACESFilmicToneMapping",
        "sRGBEncoding",
        "ensureBookInstance",
        "setBooks",
        "selectBookIndex",
        "openBook",
        "closeBook",
    ):
        assert symbol in showcase_js


def test_auth_guard_falls_back_to_valid_cookie_when_bearer_header_is_stale(monkeypatch) -> None:
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "1")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "public-test-key")
    monkeypatch.setattr(security.time, "time", lambda: 500.0)
    monkeypatch.setattr(security, "hosted_runtime", lambda: False)

    stale_bearer = _build_jwt(exp=100)  # expired header token
    valid_cookie = _build_jwt(exp=999_999_9999)

    class _FakeResp:
        def __init__(self, status_code: int, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    def fake_requests_get(url: str, headers=None, **kwargs):
        auth_hdr = (headers or {}).get("Authorization", "")
        if url.endswith("/auth/v1/user"):
            if stale_bearer in auth_hdr:
                return _FakeResp(401, {"error": "expired"})
            if valid_cookie in auth_hdr:
                return _FakeResp(200, {"id": "11111111-1111-1111-1111-111111111111"})
            return _FakeResp(401, {})
        if url.endswith("/rest/v1/profiles"):
            return _FakeResp(200, [{"username": "sigirguest", "role": "student"}])
        raise AssertionError(f"Unexpected GET {url}")

    monkeypatch.setattr(security.requests, "get", fake_requests_get)

    guard = security.AuthGuard()
    app = Flask(__name__)

    # On /api/chat, expired Authorization falls back cleanly to valid archipelago_token cookie.
    with app.test_request_context(
        "/api/chat",
        method="POST",
        headers={
            "Authorization": f"Bearer {stale_bearer}",
            "Cookie": f"archipelago_token={valid_cookie}",
        },
    ):
        principal, err = guard.principal()
    assert err is None
    assert principal is not None
    assert principal["username"] == "sigirguest"
    assert principal["token"] == valid_cookie

    # On POST /api/auth/session, never fall back to an existing cookie if Authorization failed.
    with app.test_request_context(
        "/api/auth/session",
        method="POST",
        headers={
            "Authorization": f"Bearer {stale_bearer}",
            "Cookie": f"archipelago_token={valid_cookie}",
        },
    ):
        principal_reg, err_reg = guard.principal()
    assert principal_reg is None
    assert err_reg is not None

    # When both header and cookie are expired, fail closed.
    with app.test_request_context(
        "/api/auth/me",
        method="GET",
        headers={
            "Authorization": f"Bearer {stale_bearer}",
            "Cookie": f"archipelago_token={stale_bearer}",
        },
    ):
        principal_both, err_both = guard.principal()
    assert principal_both is None
    assert security.auth_failure_code(err_both) == "jwt_expired"


def test_frontend_auth_purges_stale_supabase_storage_and_avoids_stale_bearer() -> None:
    bridge_js = (ROOT / "host_inference/ui/auth_bridge.js").read_text(encoding="utf-8")
    assert "function purgeStaleSupabaseLocalStorage()" in bridge_js
    assert "persistSession: false, autoRefreshToken: false" in bridge_js
    assert 'credentials: init.credentials || "same-origin"' in bridge_js
    assert "if (!csrfCookie) {" in bridge_js

    for rel in ("host_inference/ui/login.html", "host_inference/ui/landing.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "/^sb-.*-auth-token/i.test(k)" in html
        assert "localStorage.removeItem(k);" in html

