"""Build the Vercel WSGI app with configurable guards and lazy engine hydration."""

from __future__ import annotations

import logging
import os
import re
from urllib.parse import urlsplit

from flask import Flask, Response
from hostapp.factory import build_context, create_app
from hostapp.runtime_state import install_shutdown_handlers

logger = logging.getLogger(__name__)

RESEARCH_SUPABASE_URL = "https://edokbtmhztkhndmxetpy.supabase.co"
RESEARCH_PROJECT_ID = "edokbtmhztkhndmxetpy"
_SAFE_SHA_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def resolve_release_sha() -> str:
    """Resolve the deployed release SHA from explicit or Vercel Git env vars."""
    for env_key in ("ARCHIPELAGO_RELEASE_SHA", "VERCEL_GIT_COMMIT_SHA"):
        candidate = (os.environ.get(env_key) or "").strip()
        if candidate and _SAFE_SHA_RE.fullmatch(candidate):
            return candidate
    return "unversioned"


def _supabase_project_ref(url: str) -> str:
    """Extract the Supabase project ref subdomain from a ``*.supabase.co`` URL."""
    hostname = (urlsplit(url).hostname or "").lower()
    if hostname.endswith(".supabase.co"):
        return hostname.split(".", 1)[0]
    return ""


def _validate_vercel_environment() -> None:
    """Enforce optional Supabase pinning env vars without blocking alternate branches."""
    if not os.environ.get("VERCEL"):
        return
    required_supabase = os.environ.get("ARCHIPELAGO_REQUIRED_SUPABASE_URL", "").strip().rstrip("/")
    current_supabase = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    if required_supabase:
        if current_supabase != required_supabase:
            raise RuntimeError(
                "Release blocked: SUPABASE_URL does not match ARCHIPELAGO_REQUIRED_SUPABASE_URL"
            )
    else:
        current_ref = _supabase_project_ref(current_supabase) or "unset"
        logger.info(
            "ARCHIPELAGO_REQUIRED_SUPABASE_URL unset; allowing Supabase project ref=%s "
            "(staging default=%s)",
            current_ref,
            RESEARCH_PROJECT_ID,
        )

    required_project_id = os.environ.get("ARCHIPELAGO_REQUIRED_SUPABASE_PROJECT_ID", "").strip()
    if not required_project_id and required_supabase:
        required_project_id = _supabase_project_ref(required_supabase)
    research_dsn = os.environ.get("ARCHIPELAGO_RESEARCH_DATABASE_URL", "")
    if research_dsn and required_project_id and required_project_id not in research_dsn:
        raise RuntimeError(
            "Release blocked: research database URL is not scoped to the required project"
        )
    if os.environ.get("ARCHIPELAGO_AUTH_REQUIRED", "1") != "0" and not os.environ.get("ARCHIPELAGO_CSRF_SECRET", "").strip():
        logger.warning("ARCHIPELAGO_CSRF_SECRET is unset on Vercel; cookie CSRF token signing requires it")


def create_vercel_app() -> Flask:
    """Build the hosted Flask app without eagerly hydrating the corpus engine."""
    _validate_vercel_environment()
    os.environ["ARCHIPELAGO_ENV"] = "production"
    install_shutdown_handlers()
    context = build_context()
    expected_graph = os.environ.get("ARCHIPELAGO_EXPECTED_GRAPH_VERSION", "").strip()
    if expected_graph and context.engine.graph.graph_version != expected_graph:
        raise RuntimeError(
            "Release blocked: hosted graph version differs from approved publication"
        )
    app = create_app(context)
    app.debug = False
    app.config["DEBUG"] = False

    @app.after_request
    def release_headers(response: Response) -> Response:
        response.headers["X-Archipelago-Release"] = resolve_release_sha()
        return response

    return app
