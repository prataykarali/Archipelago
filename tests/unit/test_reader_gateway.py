"""Unit tests for Archipelago Reader Gateway (/open/ and /read/), PDF.js reader, and Pearson redirect."""

from __future__ import annotations

import os

import pytest

from archipelago import supabase_auth
from chat_server import app


def _fake_student_principal(request):
    principal = supabase_auth.AuthPrincipal(
        user_id="test-user-id",
        username="gateway-tester",
        role="student",
        access_token="unit-test-token",
    )
    return principal, None


@pytest.fixture
def client(monkeypatch):
    """Test client with an explicitly verified Supabase-style principal."""
    app.config["TESTING"] = True
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "1")
    monkeypatch.setattr(supabase_auth, "authenticate_request", _fake_student_principal)
    with app.test_client() as client:
        yield client


@pytest.fixture
def anon_client(monkeypatch):
    """Test client on the real unauthenticated code path (no session at all)."""
    app.config["TESTING"] = True
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "1")
    with app.test_client() as client:
        yield client


def test_reader_gateway_hf_textbook_redirects_to_internal_reader(client):
    """HF textbook -> /open/<id> redirects to /read/<id>."""
    # Use authenticated cookie
    client.set_cookie("archipelago_user", "authenticated")
    resp = client.get("/open/book_math_for_machine_learning_2020")
    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/read/book_math_for_machine_learning_2020")


def test_reader_gateway_hf_paper_redirects_to_internal_reader(client):
    """HF paper -> /open/<id> redirects to /read/<id>."""
    client.set_cookie("archipelago_user", "authenticated")
    resp = client.get("/open/paper_attention_is_all_you_need_2017")
    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/read/paper_attention_is_all_you_need_2017")


def test_reader_gateway_exact_page_navigation(client):
    """HF PDF -> /open/<id>?page=25 preserves page query param for PDF.js."""
    client.set_cookie("archipelago_user", "authenticated")
    resp = client.get("/open/book_math_for_machine_learning_2020?page=25")
    assert resp.status_code == 302
    assert "page=25" in resp.headers["Location"]
    assert resp.headers["Location"].startswith("/read/book_math_for_machine_learning_2020?page=25")


def test_reader_gateway_book_prefix_handled(client):
    """Path with /open/book/<id> handles prefix cleanly."""
    client.set_cookie("archipelago_user", "authenticated")
    resp = client.get("/open/book/book_math_for_machine_learning_2020?page=42")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/read/book_math_for_machine_learning_2020?page=42"


def test_reader_ui_serves_html(client):
    """GET /read/<id> serves the PDF.js reader application HTML."""
    client.set_cookie("archipelago_user", "authenticated")
    resp = client.get("/read/book_math_for_machine_learning_2020?page=25")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "pdfjsLib" in html
    assert "Archipelago Document Reader" in html
    assert "pdf-canvas" in html


def test_reader_info_api_for_hf_resource(client):
    """GET /api/reader/info/<id> returns metadata and streaming PDF URL."""
    resp = client.get("/api/reader/info/book_math_for_machine_learning_2020?page=15")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["provider"] == "huggingface"
    assert "Mathematics for Machine Learning" in data["title"]
    assert data["pdf_url"].startswith("/pdfs/")
    assert data["page"] == 15


def test_reader_gateway_pearson_book_opens_new_tab(client):
    """Pearson book -> /open/<id> returns new-tab HTML redirect shell with credentials."""
    client.set_cookie("archipelago_user", "authenticated")
    # Tanenbaum Computer Networks 6e
    resp = client.get("/open/0fcd531f-3ba1-495e-9c9e-b43b034b88d9?page=10")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "window.open" in html
    assert "_blank" in html
    assert "ebooks.elibrary.in.pearson.com" in html
    assert "0fcd531f-3ba1-495e-9c9e-b43b034b88d9" in html
    # The gateway points to the exact book/page without exposing shared credentials.
    assert "page/10" in html
    # SEC-1: compare against the CONFIGURED credential rather than embedding the
    # real one in a tracked file. Skips cleanly when the env is not configured.
    _user = os.environ.get("PEARSON_ACCOUNT_USERNAME") or os.environ.get("PEARSON_USERNAME") or ""
    _password = (
        os.environ.get("PEARSON_ACCOUNT_PASSWORD") or os.environ.get("PEARSON_PASSWORD") or ""
    )
    if _user:
        assert _user not in html
    if _password:
        assert _password not in html


def test_reader_ui_pearson_redirects_to_open_gateway(client):
    """If /read/<id> is accessed for a Pearson book, it redirects to /open/<id>."""
    client.set_cookie("archipelago_user", "authenticated")
    resp = client.get("/read/0fcd531f-3ba1-495e-9c9e-b43b034b88d9?page=5")
    assert resp.status_code == 302
    assert "/open/0fcd531f-3ba1-495e-9c9e-b43b034b88d9" in resp.headers["Location"]


def test_reading_routes_are_open_to_anonymous_visitors(anon_client):
    """Chat, library, and the reader are open knowledge, not gated pages."""
    # No cookies set, no verified session.
    assert anon_client.get("/chat").status_code == 200
    assert anon_client.get("/library").status_code == 200

    reader = anon_client.get("/read/book_math_for_machine_learning_2020?page=5")
    assert reader.status_code == 200
    assert "pdfjsLib" in reader.get_data(as_text=True)


def test_unauthenticated_cannot_fetch_catalogs_or_pearson_metadata(anon_client):
    for path in (
        "/api/library/data",
        "/api/catalog/all",
        "/data/catalogs/pearson_bookshelf.json",
    ):
        response = anon_client.get(path)
        assert response.status_code == 401, path


def test_unauthenticated_cannot_use_chat_or_reader_apis(anon_client):
    responses = (
        anon_client.post("/api/chat", json={"query": "RAG"}),
        anon_client.get("/api/page-view?doc_id=paper.pdf&page=1"),
        anon_client.get("/api/reader/info/paper.pdf"),
    )
    assert [response.status_code for response in responses] == [401, 401, 401]
