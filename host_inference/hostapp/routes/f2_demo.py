"""Public zero-login SIGIR 2027 Archipelago F2 Demo & OKF Graph routes.

Serves `/demo` (logged-out, incognito-ready) and `/api/v1/*` backed by the
open-license 235-record canonical SQLite bundle with session-scoped mutable
copies under `/tmp`. Never touches Supabase auth or private `Library_books`.
"""

from __future__ import annotations

import os
import re
import secrets
import sqlite3
from typing import Any

from f2.session_runtime import get_f2_runtime, sanitize_session_id
from f2.storage.schema import stable_id
from flask import Flask, Response, jsonify, make_response, request, send_from_directory

from ..config import UI
from ..context import AppContext

DEMO_PAGE_FILE = "demo.html"
MAX_QUERY_CHARS = 512
MIN_TOP_K = 1
MAX_TOP_K = 30
DEFAULT_TOP_K = 10
MAX_GRAPH_NODES_LIMIT = 180
DEFAULT_GRAPH_NODES = 96
DEFAULT_UI_ARM = "ARCHIPELAGO_F2"
ALLOWED_UI_ARMS = frozenset({"ARCHIPELAGO_F2", "HYBRID_RRF_UI", "STATIC_PROVENANCE_UI"})
ALLOWED_ARCH_MODES = frozenset({"R-B+G1..G4", "R-B", "R-A", "Hybrid_RRF_Rerank"})
ALLOWED_ABLATIONS = frozenset({"FULL_F2", "ABL-06_NO_QUARANTINE"})
ALLOWED_MODALITIES = frozenset(
    {
        "OPEN_TEXTBOOK",
        "SCHOLARLY_PAPER",
        "OER_LECTURE_NOTE",
        "TECH_WEB_DOC",
        "LIBRARY_HOLDING_METADATA_ONLY",
    }
)
ALLOWED_ACTIONS = frozenset({"QUARANTINED", "REINSTATED"})
EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_RE = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")


def _scrub_pii(text: str) -> str:
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text or "")
    return PHONE_RE.sub("[REDACTED_PHONE]", text)


def _session_from_request(payload: dict[str, Any] | None = None) -> str:
    raw = (
        (payload or {}).get("session_id")
        or request.args.get("session_id")
        or request.headers.get("X-Demo-Session")
    )
    return sanitize_session_id(str(raw) if raw is not None else None)


def register(app: Flask, _ctx: AppContext) -> None:
    """Register zero-login Archipelago F2 demo routes on ``app``."""

    @app.get("/demo")
    @app.get("/demo/")
    def f2_demo_page() -> Response:
        resp = make_response(send_from_directory(UI, DEMO_PAGE_FILE))
        resp.headers["Cache-Control"] = "public, max-age=60"
        return resp

    @app.get("/api/v1/epoch")
    def f2_epoch() -> tuple[Response, int]:
        runtime = get_f2_runtime()
        return jsonify(runtime.get_epoch_status(_session_from_request())), 200

    @app.post("/api/v1/query")
    def f2_query() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        query = str(payload.get("query") or "").strip()
        if not query or len(query) > MAX_QUERY_CHARS:
            return jsonify({"error": "invalid_query", "detail": "Query must be 1..512 chars."}), 400
        ui_arm = str(payload.get("ui_arm") or DEFAULT_UI_ARM)
        if ui_arm not in ALLOWED_UI_ARMS:
            ui_arm = DEFAULT_UI_ARM
        arch_mode = str(payload.get("architecture_mode") or "R-B+G1..G4")
        if arch_mode not in ALLOWED_ARCH_MODES:
            arch_mode = "R-B+G1..G4"
        ablation = str(payload.get("ablation_profile_id") or "FULL_F2")
        if ablation not in ALLOWED_ABLATIONS:
            ablation = "FULL_F2"
        try:
            top_k = max(MIN_TOP_K, min(MAX_TOP_K, int(payload.get("top_k", DEFAULT_TOP_K))))
        except (TypeError, ValueError):
            top_k = DEFAULT_TOP_K
        modality_filter = payload.get("modality_filter")
        modality = (
            str(modality_filter)
            if isinstance(modality_filter, str) and modality_filter in ALLOWED_MODALITIES
            else None
        )
        result = get_f2_runtime().run_query(
            query_text=_scrub_pii(query),
            architecture_mode=arch_mode,
            ablation_profile_id=ablation,
            ui_arm=ui_arm,
            top_k=top_k,
            modality_filter=modality,
            session_id=_session_from_request(payload),
        )
        return jsonify(result), 200

    @app.post("/api/v1/quarantine")
    def f2_quarantine() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        rel_id = str(payload.get("relationship_id") or "").strip()
        action = str(payload.get("action") or "").strip().upper()
        if not rel_id or action not in ALLOWED_ACTIONS:
            return jsonify(
                {"error": "invalid_request", "detail": "relationship_id and valid action required."}
            ), 400
        actor = str(payload.get("actor") or "sigir_reviewer_demo")[:64]
        reason = str(payload.get("reason") or "Interactive SIGIR demo governance toggle")[:240]
        try:
            res = get_f2_runtime().mutate_quarantine(
                relationship_id=rel_id,
                action=action,
                actor=actor,
                reason=reason,
                session_id=_session_from_request(payload),
            )
            return jsonify(res), 200
        except KeyError as exc:
            return jsonify({"error": "not_found", "detail": str(exc)}), 404
        except (ValueError, sqlite3.IntegrityError) as exc:
            return jsonify({"error": "conflict", "detail": str(exc)}), 409

    @app.post("/api/v1/reset")
    def f2_reset() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        status = get_f2_runtime().reset_session(_session_from_request(payload))
        return jsonify({"status": "RESET_OK", **status}), 200

    @app.get("/api/v1/graph/okf")
    def f2_okf_graph() -> tuple[Response, int]:
        focus = request.args.get("focus") or None
        domain = request.args.get("domain") or None
        include_q = request.args.get("include_quarantined", "1").strip().lower() not in {
            "0",
            "false",
            "no",
        }
        try:
            max_nodes = max(
                10,
                min(MAX_GRAPH_NODES_LIMIT, int(request.args.get("max_nodes", DEFAULT_GRAPH_NODES))),
            )
        except (TypeError, ValueError):
            max_nodes = DEFAULT_GRAPH_NODES
        graph = get_f2_runtime().build_okf_graph_slice(
            session_id=_session_from_request(),
            focus_concept=focus,
            domain_filter=domain,
            include_quarantined=include_q,
            max_nodes=max_nodes,
        )
        return jsonify(graph), 200

    @app.post("/api/v1/irb/session")
    def f2_irb_create() -> tuple[Response, int]:
        if os.getenv("VERCEL") and os.getenv("ARCHIPELAGO_IRB_ENABLED") != "1":
            return jsonify(
                {
                    "error": "irb_disabled_on_serverless",
                    "detail": "IRB session logging is disabled on ephemeral serverless demo hosts.",
                }
            ), 501
        payload = request.get_json(silent=True) or {}
        code = str(payload.get("participant_code") or "").strip()
        if len(code) < 2 or len(code) > 64:
            return jsonify({"error": "invalid_participant_code"}), 400
        ui_arm = str(payload.get("ui_arm") or DEFAULT_UI_ARM)
        if ui_arm not in ALLOWED_UI_ARMS:
            return jsonify({"error": "invalid_ui_arm"}), 400
        persona = str(payload.get("persona_task_id") or "")[:64]
        pseudo = stable_id("part", _scrub_pii(code))
        sid = f"sess_{secrets.token_hex(12)}"
        get_f2_runtime().create_irb_session(pseudo, sid, ui_arm, persona)
        return jsonify(
            {
                "session_id": sid,
                "participant_pseudonym": pseudo,
                "ui_arm": ui_arm,
                "pii_scrubbed": True,
            }
        ), 200

    @app.delete("/api/v1/irb/session/<session_id>")
    def f2_irb_erase(session_id: str) -> tuple[Response, int]:
        if os.getenv("VERCEL") and os.getenv("ARCHIPELAGO_IRB_ENABLED") != "1":
            return jsonify(
                {
                    "error": "irb_disabled_on_serverless",
                    "detail": "IRB session erasure is only active when persistent IRB storage is enabled.",
                }
            ), 501
        get_f2_runtime().erase_irb_session(session_id)
        return jsonify({"status": "ERASED", "session_id": session_id}), 200
