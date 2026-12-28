"""Public zero-login SIGIR 2027 Archipelago F2 JSON API routes.

Serves `/api/v1/*` backed by the open-license 235-record canonical SQLite bundle
with session-scoped mutable copies under `/tmp`. Never touches Supabase auth or
private `Library_books`.
"""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import sqlite3
from typing import Any

from f2.ephemeral_state import (
    EPHEMERAL_STATE_COOKIE,
    EPHEMERAL_STATE_HEADER,
    default_ephemeral_state,
    parse_ephemeral_state,
    serialize_cookie_state,
)
from f2.inference.live_llm import get_llm_status, synthesize_f2_answer
from f2.inference.personalized_quiz import evaluate_personalized_quiz, generate_personalized_quiz
from f2.session_runtime import CANONICAL_DB_PATH, get_f2_runtime, sanitize_session_id
from f2.storage.schema import stable_id
from flask import Flask, Response, jsonify, request

from ..context import AppContext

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


def _ephemeral_state_from_request() -> dict[str, Any] | None:
    return parse_ephemeral_state(
        request.headers.get(EPHEMERAL_STATE_HEADER),
        request.cookies.get(EPHEMERAL_STATE_COOKIE),
    )


def _json_no_store(
    payload: dict[str, Any],
    status: int = 200,
    cookie_state: dict[str, Any] | None = None,
) -> tuple[Response, int]:
    resp = jsonify(payload)
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    if cookie_state is not None:
        resp.set_cookie(
            EPHEMERAL_STATE_COOKIE,
            serialize_cookie_state(cookie_state),
            path="/",
            samesite="Lax",
            httponly=False,
        )
    return resp, status


SYNTHETIC_CATALOG_IDS = frozenset(
    {
        "res_dc00b90b3c516f1e",
        "res_f83d39ef6dfc380c",
        "res_679fd9a7cd21b34a",
        "res_0ced4525811e0a5c",
    }
)
DOMAIN_MAP_PUBLIC = {
    "IR_ML": "ai_ml",
    "AI_ML": "ai_ml",
    "ML": "ai_ml",
    "NLP": "ai_ml",
    "DB": "dbms",
    "DBMS": "dbms",
    "DS": "distributed_systems",
    "DISTRIBUTED_SYSTEMS": "distributed_systems",
    "OS": "os",
    "DSA": "dsa",
    "NETWORKS": "networks",
    "MATH": "math",
    "PROB": "prob",
    "COMPILERS": "compilers",
    "SECURITY": "security",
    "SE": "se",
}
D2L_RAW_MD_RE = re.compile(
    r"^https?://raw\.githubusercontent\.com/d2l-ai/d2l-en/(?:master|main)/(.+)\.md$", re.I
)


def _normalize_catalog_url(loc: str) -> str:
    raw = str(loc or "").strip()
    m = D2L_RAW_MD_RE.match(raw)
    if m:
        return f"https://d2l.ai/{m.group(1)}.html"
    return raw if raw.startswith(("http://", "https://")) else ""


def register(app: Flask, _ctx: AppContext) -> None:
    """Register Archipelago F2 API routes on ``app``."""

    @app.get("/api/v1/catalog")
    def f2_public_catalog() -> tuple[Response, int]:
        docs: list[dict[str, Any]] = []
        try:
            with contextlib.closing(
                sqlite3.connect(f"file:{CANONICAL_DB_PATH}?mode=ro", uri=True)
            ) as con:
                con.row_factory = sqlite3.Row
                rows = con.execute(
                    "SELECT r.resource_id, r.source_id, r.resource_type, r.title, "
                    "r.canonical_locator, s.domain, s.spdx_license "
                    "FROM resources r JOIN sources s ON r.source_id = s.source_id "
                    "ORDER BY s.domain, r.title"
                ).fetchall()
            for row in rows:
                rid = str(row["resource_id"] or "")
                sid = str(row["source_id"] or "")
                if rid in SYNTHETIC_CATALOG_IDS or sid.startswith(("adv:", "poison:")):
                    continue
                loc = str(row["canonical_locator"] or "")
                if "/adv-" in loc or "arxiv.org/abs/2601.99999" in loc:
                    continue
                rtype = str(row["resource_type"] or "")
                raw_dom = str(row["domain"] or "").upper()
                open_url = _normalize_catalog_url(loc)
                docs.append({
                    "id": rid,
                    "book_id": rid,
                    "title": str(row["title"] or rid),
                    "authors": f"Open-License ({row['spdx_license'] or 'OPEN'})",
                    "year": 2025,
                    "cat": "textbook" if rtype == "OPEN_TEXTBOOK" else "paper",
                    "dom": DOMAIN_MAP_PUBLIC.get(raw_dom, "ai_ml"),
                    "collection": "open_source",
                    "is_pearson": False,
                    "book_type": "html" if open_url else "record",
                    "page_verified": True,
                    "open_url": open_url,
                    "canonical_locator": loc,
                    "topics": [raw_dom or "OPEN"],
                })
        except Exception:
            return jsonify({"documents": [], "total": 0, "error": "catalog_unavailable"}), 500
        resp = jsonify({
            "documents": docs,
            "total": len(docs),
            "corpus_profile": "open_access_f2",
        })
        resp.headers["Cache-Control"] = "public, max-age=120, stale-while-revalidate=3600"
        resp.headers["CDN-Cache-Control"] = "public, s-maxage=300, stale-while-revalidate=3600"
        return resp, 200

    @app.get("/api/v1/epoch")
    def f2_epoch() -> tuple[Response, int]:
        runtime = get_f2_runtime()
        data = runtime.get_epoch_status(
            _session_from_request(),
            ephemeral_state=_ephemeral_state_from_request(),
        )
        return _json_no_store(data)

    @app.get("/api/v1/llm/status")
    def f2_llm_status() -> tuple[Response, int]:
        return jsonify(get_llm_status()), 200

    @app.post("/api/v1/quiz/generate")
    def f2_quiz_generate() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        topic = str(payload.get("topic") or "").strip()
        if not topic or len(topic) > MAX_QUERY_CHARS:
            return jsonify({"error": "invalid_topic", "detail": "Topic must be 1..512 chars."}), 400
        try:
            num_q = max(1, min(5, int(payload.get("num_questions", 3))))
        except (TypeError, ValueError):
            num_q = 3
        query_result = payload.get("query_result")
        if not isinstance(query_result, dict):
            query_result = get_f2_runtime().run_query(
                query_text=_scrub_pii(topic),
                architecture_mode="R-B+G1..G4",
                ablation_profile_id="FULL_F2",
                ui_arm=DEFAULT_UI_ARM,
                top_k=DEFAULT_TOP_K,
                modality_filter=None,
                session_id=_session_from_request(payload),
                ephemeral_state=_ephemeral_state_from_request(),
            )
        return jsonify(
            generate_personalized_quiz(
                _scrub_pii(topic), query_result=query_result, num_questions=num_q
            )
        ), 200

    @app.post("/api/v1/quiz/evaluate")
    def f2_quiz_evaluate() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        topic = str(payload.get("topic") or "Topic").strip()[:MAX_QUERY_CHARS]
        target_concept = str(payload.get("target_concept") or "").strip()[:120] or None
        questions = payload.get("questions")
        answers = payload.get("answers")
        if not isinstance(questions, list) or not questions:
            return jsonify({"error": "invalid_questions", "detail": "Non-empty questions list required."}), 400
        ans_dict = answers if isinstance(answers, dict) else {}
        return jsonify(
            evaluate_personalized_quiz(
                _scrub_pii(topic),
                questions=questions,
                answers=ans_dict,
                target_concept=_scrub_pii(target_concept) if target_concept else None,
            )
        ), 200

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
            ephemeral_state=_ephemeral_state_from_request(),
        )
        if bool(payload.get("synthesize", True)):
            result["llm_synthesis"] = synthesize_f2_answer(result)
        return _json_no_store(result)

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
                ephemeral_state=_ephemeral_state_from_request(),
            )
            return _json_no_store(res, cookie_state=res.get("state"))
        except KeyError as exc:
            return jsonify({"error": "not_found", "detail": str(exc)}), 404
        except (ValueError, sqlite3.IntegrityError) as exc:
            return jsonify({"error": "conflict", "detail": str(exc)}), 409

    @app.post("/api/v1/snapshot")
    def f2_snapshot() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        raw_mode = str(payload.get("mode") or "base_3").strip()
        mode = "curated_r6" if raw_mode == "curated_r6" else "base_3"
        status = get_f2_runtime().switch_snapshot(mode, _session_from_request(payload))
        return _json_no_store({"status": "OK", **status}, cookie_state=status.get("state"))

    @app.post("/api/v1/reset")
    def f2_reset() -> tuple[Response, int]:
        payload = request.get_json(silent=True) or {}
        status = get_f2_runtime().reset_session(_session_from_request(payload))
        return _json_no_store({"status": "RESET_OK", **status}, cookie_state=default_ephemeral_state())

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
            ephemeral_state=_ephemeral_state_from_request(),
        )
        return _json_no_store(graph)

    @app.post("/api/v1/irb/session")
    def f2_irb_create() -> tuple[Response, int]:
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
        ephemeral = bool(os.getenv("VERCEL") and os.getenv("ARCHIPELAGO_IRB_ENABLED") != "1")
        if not ephemeral:
            get_f2_runtime().create_irb_session(pseudo, sid, ui_arm, persona)
        return jsonify(
            {
                "session_id": sid,
                "participant_pseudonym": pseudo,
                "ui_arm": ui_arm,
                "pii_scrubbed": True,
                "ephemeral_demo_session": ephemeral,
            }
        ), 200

    @app.delete("/api/v1/irb/session/<session_id>")
    def f2_irb_erase(session_id: str) -> tuple[Response, int]:
        ephemeral = bool(os.getenv("VERCEL") and os.getenv("ARCHIPELAGO_IRB_ENABLED") != "1")
        if not ephemeral:
            get_f2_runtime().erase_irb_session(session_id)
        return _json_no_store(
            {
                "status": "ERASED",
                "session_id": session_id,
                "ephemeral_demo_session": ephemeral,
            },
            cookie_state=default_ephemeral_state(),
        )
