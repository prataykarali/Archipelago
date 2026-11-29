"""HTML page routes and health/readiness endpoints.

One concern: serving the four UI shells and reporting readiness.  Health output
is computed from the live graph, never hard-coded.
"""

from __future__ import annotations

import importlib.util
import os

from engine.access_profile import active_access_profile, is_open_access_profile
from flask import (
    Flask,
    jsonify,
    make_response,
    redirect,
    render_template_string,
    send_from_directory,
)

from ..config import AUTH_GATED_PAGES, ELEVATED_ROLES, PAGE_FILES, UI
from ..context import AppContext
from ..page_fragments import assembled_page
from ..research_pages import PAGE_DETAILS, render_research_page
from ..runtime_state import runtime_release_sha
from ..security import is_safe_redirect_target
from .candidate_corpus import active_passages, catalog_payload
from .ingest import _worker_available

GRAPH_PAGE_FILE = "graph.html"

#: Concept count below which the deployment is provably running the tracked
#: fixture rather than the library's full corpus.  The fixture is ~59 concepts;
#: the real corpus is 500+.  Kept here so the readiness report and the threshold
#: that produced it are stated together.
FULL_CORPUS_MIN_CONCEPTS = 200


def register(app: Flask, ctx: AppContext) -> None:
    """Register page and health routes on ``app``."""

    def _page(name: str):
        if name in AUTH_GATED_PAGES and ctx.auth.required():
            principal, _error = ctx.auth.principal()
            if principal is None:
                next_path = f"/{name}"
                if not is_safe_redirect_target(next_path):
                    next_path = "/chat"
                return redirect(f"/login?next={next_path}")
        if name in {"chat", "library"}:
            resp = make_response(assembled_page(UI, PAGE_FILES[name]))
        else:
            resp = make_response(send_from_directory(UI, PAGE_FILES[name]))
        if name in AUTH_GATED_PAGES or name == "login":
            resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/")
    @app.get("/landing")
    def landing():
        return _page("landing")

    @app.get("/chat")
    @app.get("/chat/")
    def chat_page():
        return _page("chat")

    @app.get("/graph")
    def graph_page():
        if ctx.auth.required():
            principal, _error = ctx.auth.principal()
            if principal is None:
                return redirect("/login?next=/graph")
            if principal.get("role") not in ELEVATED_ROLES:
                return redirect("/chat")
        return redirect("/academic/graph")

    @app.get("/research")
    @app.get("/research/")
    def research_page():
        return render_research_page("papers")

    @app.get("/research/<page>")
    def research_subpage(page: str):
        if page not in PAGE_DETAILS:
            return jsonify({"error": "not_found"}), 404
        return render_research_page(page)

    @app.get("/library")
    @app.get("/library/")
    def library_page():
        candidate = active_passages(getattr(ctx.engine, "catalog", None))
        if candidate is not None:
            if ctx.auth.required() and ctx.auth.principal()[0] is None:
                return redirect("/login?next=/library")
            info = ctx.engine.catalog.candidate_passages_info
            payload = catalog_payload(candidate, str(info["corpus_version"]), str(info["sha256"]))
            response = make_response(
                render_template_string(
                    (UI / "candidate_library.html").read_text(encoding="utf-8"),
                    catalog=payload,
                )
            )
            response.headers["Cache-Control"] = "private, no-store"
            return response
        # The catalogue details page is a public entry point even when chat
        # sessions are required elsewhere in the deployment.
        return assembled_page(UI, PAGE_FILES["library"])

    @app.get("/login")
    def login_page():
        return _page("login")

    @app.get("/health")
    @app.get("/ready")
    @app.get("/api/health")
    @app.get("/api/readiness")
    def health():
        # ``ok`` means the process is up and serving — it must stay true for the
        # platform's health check to pass. Whether the *corpus* is the full one is
        # reported separately in ``corpus``, because a deployment running the
        # tracked fixture is healthy and yet answering a much narrower library,
        # and an operator must be able to tell those apart from outside.
        graph = ctx.engine.graph
        concepts = len(graph.nodes)
        # Read the marker defensively: tests and alternate engines supply their
        # own graph objects, and readiness must never be the thing that 500s.
        source = getattr(graph, "corpus_source", None) or (
            "fixture" if concepts < FULL_CORPUS_MIN_CONCEPTS else "full"
        )
        open_only = is_open_access_profile()
        return jsonify(
            {
                "ok": True,
                "mode": "inference-only",
                "access_profile": active_access_profile(),
                "open_access_only": open_only,
                "release_sha": runtime_release_sha(),
                "concepts": concepts,
                "graph_version": getattr(graph, "graph_version", "unknown"),
                "candidate_passages": getattr(
                    getattr(ctx.engine, "catalog", None), "candidate_passages_info", None
                ),
                "corpus": {
                    "concepts": concepts,
                    "full": source == "full",
                    "source": source,
                },
                "pearson_books": 0 if open_only else len(ctx.engine.books),
                "cache": ctx.engine.cache_info.get("source"),
                "ingestion": _worker_available(),
                "research_intake": {
                    "enabled": bool(
                        os.getenv("SUPABASE_URL")
                        and (
                            os.getenv("SUPABASE_SECRET_KEY")
                            or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
                        )
                    ),
                    "scope": "scholarly_metadata_and_institutional_html",
                },
                "research_intelligence": {
                    "runtime_packaged": importlib.util.find_spec("archipelago") is not None,
                    "durable_storage_configured": bool(
                        os.getenv("ARCHIPELAGO_RESEARCH_DATABASE_URL")
                        or (
                            os.getenv("SUPABASE_URL")
                            and (
                                os.getenv("SUPABASE_SECRET_KEY")
                                or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
                            )
                        )
                    ),
                },
                "cache_metrics": ctx.cache_metrics.stats(),
            }
        )

    @app.get("/api/metrics/cache")
    def api_cache_metrics():
        """AI API budget protection metrics (Doc 03 Section 11)."""
        return jsonify(ctx.cache_metrics.stats())
