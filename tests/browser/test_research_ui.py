"""Layer 4 Browser & UI surface tests (runs offline WSGI checks + Playwright if binary available)."""

from __future__ import annotations

import os
from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "host_inference") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "host_inference"))

from hostapp.factory import create_app  # noqa: E402


def test_ui_pages_and_research_diagnostics_render(monkeypatch):
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "0")
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        for path in ("/", "/chat", "/library", "/research", "/academic/graph"):
            resp = client.get(path)
            assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        graph_redir = client.get("/graph")
        assert graph_redir.status_code == 302
        assert "/academic/graph" in graph_redir.headers.get("Location", "")
        version_resp = client.get("/api/research/version")
        assert version_resp.status_code == 200
        health_resp = client.get("/api/research/health")
        assert health_resp.status_code == 200
        suites_resp = client.get("/api/research/eval-suites")
        assert suites_resp.status_code == 200


@pytest.mark.skipif(
    not os.getenv("ARCHIPELAGO_PREVIEW_URL"),
    reason="Live Playwright browser verification requires ARCHIPELAGO_PREVIEW_URL and Chromium binary",
)
def test_live_preview_playwright_smoke():
    from playwright.sync_api import sync_playwright

    base_url = os.environ["ARCHIPELAGO_PREVIEW_URL"].rstrip("/")
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception as exc:
            pytest.skip(f"Playwright Chromium binary unavailable: {exc}")
        page = browser.new_page()
        page.goto(f"{base_url}/", wait_until="domcontentloaded", timeout=30000)
        assert page.title()
        page.goto(f"{base_url}/library", wait_until="domcontentloaded", timeout=30000)
        page.goto(f"{base_url}/research", wait_until="domcontentloaded", timeout=30000)
        browser.close()
