"""Staff research questions queued for the user's local GPU workstation."""

from __future__ import annotations

import logging
from typing import Any
import uuid

from flask import Flask, Response, jsonify, request
from flask.typing import ResponseReturnValue
import requests

from ..context import AppContext
from ..research_access import audit_action
from ..research_job_store import (
    enqueue_job,
    get_job,
    get_paper_okf,
    latest_job,
    list_job_okf,
    list_job_papers,
    worker_status,
)

DEFAULT_PAPERS = 25
MIN_PAPERS = 1
MAX_PAPERS = 500
MIN_TOPIC_CHARS = 3
MAX_TOPIC_CHARS = 200
HTTP_BAD_REQUEST = 400
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403
HTTP_NOT_FOUND = 404
HTTP_CONFLICT = 409
HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVICE_UNAVAILABLE = 503
HTTP_ACCEPTED = 202

STAFF_ROLES = frozenset({"faculty", "librarian", "administrator"})
MANAGER_ROLES = frozenset({"librarian", "administrator"})
LOGGER = logging.getLogger(__name__)
RATE_ERRORS = {
    "invalid_research_job": (
        HTTP_BAD_REQUEST,
        "Choose a topic and 1 to 500 papers for local ingestion.",
    ),
    "research_rate_limited": (HTTP_TOO_MANY_REQUESTS, "Research limit reached. Try again later."),
    "research_job_in_progress": (
        HTTP_CONFLICT,
        "Your previous research job is still queued or running.",
    ),
    "research_queue_full": (
        HTTP_SERVICE_UNAVAILABLE,
        "The research queue is full. Try again later.",
    ),
}


def _resolve_principal(ctx: AppContext | None = None) -> dict[str, str] | None:
    principal = getattr(request, "archipelago_principal", None)
    if principal is None and ctx is not None and getattr(ctx, "auth", None) is not None:
        principal, _err = ctx.auth.principal()
        if isinstance(principal, dict) and principal.get("id"):
            request.archipelago_principal = principal  # type: ignore[attr-defined]
    if not isinstance(principal, dict) or not str(principal.get("id") or "").strip():
        return None
    return principal


def _principal() -> dict[str, str]:
    resolved = _resolve_principal()
    if resolved is None:
        raise PermissionError("unauthorized")
    return resolved


def _authorized_job(job_id: str) -> dict[str, Any] | None:
    job = get_job(job_id)
    principal = _principal()
    if job and (str(job["user_id"]) == str(principal["id"]) or principal["role"] in MANAGER_ROLES):
        return dict(job)
    return None


def register(app: Flask, _ctx: AppContext) -> None:
    """Expose enqueue, progress, worker health, and completed paper results."""

    @app.before_request  # type: ignore[misc]
    def jobs_auth_guard() -> ResponseReturnValue | None:
        if not request.path.startswith("/api/research/jobs"):
            return None
        principal = _resolve_principal(_ctx)
        if principal is None:
            return jsonify({"error": "unauthorized"}), HTTP_UNAUTHORIZED
        if str(principal.get("role") or "") not in STAFF_ROLES:
            return jsonify({"error": "forbidden"}), HTTP_FORBIDDEN
        return None

    @app.after_request  # type: ignore[misc]
    def jobs_private_cache_headers(response: Response) -> Response:
        if request.path.startswith("/api/research/jobs"):
            response.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Vary"] = "Authorization, Cookie"
        return response

    @app.post("/api/research/jobs")  # type: ignore[misc]
    def create_research_job() -> ResponseReturnValue:
        payload = request.get_json(silent=True)
        topic = str(payload.get("topic") or "").strip() if isinstance(payload, dict) else ""
        limit = payload.get("paper_limit", DEFAULT_PAPERS) if isinstance(payload, dict) else 0
        if (
            not MIN_TOPIC_CHARS <= len(topic) <= MAX_TOPIC_CHARS
            or not isinstance(limit, int)
            or isinstance(limit, bool)
        ):
            return jsonify({"error": "invalid_research_request"}), HTTP_BAD_REQUEST
        if not MIN_PAPERS <= limit <= MAX_PAPERS:
            return jsonify({"error": "invalid_paper_limit"}), HTTP_BAD_REQUEST
        principal = _principal()
        try:
            job = enqueue_job(str(principal["id"]), str(principal["role"]), topic, limit)
            worker = worker_status()
        except ValueError as exc:
            code, detail = RATE_ERRORS.get(
                str(exc), (HTTP_BAD_REQUEST, "Invalid research request.")
            )
            return jsonify({"error": str(exc), "detail": detail}), code
        except (requests.RequestException, RuntimeError):
            LOGGER.exception("Research queue unavailable")
            return jsonify({"error": "research_queue_unavailable"}), HTTP_SERVICE_UNAVAILABLE
        audit_action(
            user_id=str(principal["id"]),
            role=str(principal["role"]),
            action="job_create",
            result="queued",
            research_job_id=str(job["job_id"]),
            topic=topic,
        )
        return jsonify({"job": job, "worker": worker}), HTTP_ACCEPTED

    @app.get("/api/research/jobs/worker")  # type: ignore[misc]
    def research_worker_status() -> ResponseReturnValue:
        try:
            return jsonify(worker_status())
        except (requests.RequestException, RuntimeError, ValueError):
            LOGGER.exception("Research worker status unavailable")
            return jsonify(
                {"online": False, "state": "status_unavailable"}
            ), HTTP_SERVICE_UNAVAILABLE

    @app.get("/api/research/jobs/latest")  # type: ignore[misc]
    def research_latest_job() -> ResponseReturnValue:
        try:
            principal = _principal()
            job = latest_job(None if principal["role"] in MANAGER_ROLES else str(principal["id"]))
            return jsonify({"job": job, "worker": worker_status()})
        except (requests.RequestException, RuntimeError, ValueError):
            LOGGER.exception("Research job lookup unavailable")
            return jsonify({"error": "research_queue_unavailable"}), HTTP_SERVICE_UNAVAILABLE

    @app.get("/api/research/jobs/<uuid:job_id>")  # type: ignore[misc]
    def research_job(job_id: uuid.UUID) -> ResponseReturnValue:
        try:
            job = _authorized_job(str(job_id))
            if not job:
                return jsonify({"error": "not_found"}), HTTP_NOT_FOUND
            return jsonify({"job": job, "worker": worker_status()})
        except (requests.RequestException, RuntimeError, ValueError):
            LOGGER.exception("Research job read unavailable")
            return jsonify({"error": "research_queue_unavailable"}), HTTP_SERVICE_UNAVAILABLE

    @app.get("/api/research/jobs/<uuid:job_id>/papers")  # type: ignore[misc]
    def research_job_papers(job_id: uuid.UUID) -> ResponseReturnValue:
        try:
            if not _authorized_job(str(job_id)):
                return jsonify({"error": "not_found"}), HTTP_NOT_FOUND
            return jsonify({"papers": list_job_papers(str(job_id))})
        except (requests.RequestException, RuntimeError, ValueError):
            LOGGER.exception("Research paper results unavailable")
            return jsonify({"error": "research_queue_unavailable"}), HTTP_SERVICE_UNAVAILABLE

    @app.get("/api/research/jobs/<uuid:job_id>/export")  # type: ignore[misc]
    def research_job_export(job_id: uuid.UUID) -> ResponseReturnValue:
        """Return a complete, authorized OKF bundle for one ingestion session."""
        try:
            job = _authorized_job(str(job_id))
            if not job:
                return jsonify({"error": "not_found"}), HTTP_NOT_FOUND
            papers = list_job_okf(str(job_id))
            return jsonify(
                {
                    "schema": "archipelago-research-session-v1",
                    "job": job,
                    "paper_count": len(papers),
                    "papers": papers,
                }
            )
        except (requests.RequestException, RuntimeError, ValueError):
            LOGGER.exception("Research session export unavailable")
            return jsonify({"error": "research_queue_unavailable"}), HTTP_SERVICE_UNAVAILABLE

    @app.get("/api/research/jobs/<uuid:job_id>/papers/<uuid:paper_id>/okf")  # type: ignore[misc]
    def research_job_okf(job_id: uuid.UUID, paper_id: uuid.UUID) -> ResponseReturnValue:
        try:
            if not _authorized_job(str(job_id)):
                return jsonify({"error": "not_found"}), HTTP_NOT_FOUND
            okf = get_paper_okf(str(job_id), str(paper_id))
            return jsonify(okf) if okf else (jsonify({"error": "not_found"}), HTTP_NOT_FOUND)
        except (requests.RequestException, RuntimeError, ValueError):
            LOGGER.exception("Research OKF result unavailable")
            return jsonify({"error": "research_queue_unavailable"}), HTTP_SERVICE_UNAVAILABLE
