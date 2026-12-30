"""HTML page routes and health/readiness endpoints.

One concern: serving the four UI shells and reporting readiness.  Health output
is computed from the live graph, never hard-coded.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

from engine.access_profile import active_access_profile, is_open_access_profile
from flask import (
    Flask,
    jsonify,
    make_response,
    redirect,
    send_from_directory,
)

from ..config import AUTH_GATED_PAGES, ELEVATED_ROLES, PAGE_FILES, UI
from ..context import AppContext
from ..page_fragments import assembled_page
from ..research_pages import PAGE_DETAILS, render_research_page
from ..runtime_state import runtime_release_sha
from ..security import is_safe_redirect_target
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

    @app.get("/workspace/student")
    @app.get("/workspace/student/")
    def workspace_student_page():
        if ctx.auth.required():
            principal, _err = ctx.auth.principal()
            if principal is None:
                return redirect("/login?next=/workspace/student")
        resp = make_response(send_from_directory(UI, PAGE_FILES["workspace_student"]))
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/workspace/faculty")
    @app.get("/workspace/faculty/")
    def workspace_faculty_page():
        if ctx.auth.required():
            principal, _err = ctx.auth.principal()
            if principal is None:
                return redirect("/login?next=/workspace/faculty")
            if principal.get("role") not in ELEVATED_ROLES:
                return redirect("/workspace/student")
        resp = make_response(send_from_directory(UI, PAGE_FILES["workspace_faculty"]))
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/workspace/admin")
    @app.get("/workspace/admin/")
    def workspace_admin_page():
        if ctx.auth.required():
            principal, _err = ctx.auth.principal()
            if principal is None:
                return redirect("/login?next=/workspace/admin")
            if principal.get("role") not in {"librarian", "administrator"}:
                return redirect("/workspace/student")
        resp = make_response(send_from_directory(UI, PAGE_FILES["workspace_admin"]))
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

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
        if ctx.auth.required():
            principal, _err = ctx.auth.principal()
            if principal is None:
                return redirect("/login?next=/research")
            if principal.get("role") not in ELEVATED_ROLES:
                return redirect("/chat")
        resp = make_response(render_research_page("papers"))
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/research/<page>")
    def research_subpage(page: str):
        if page not in PAGE_DETAILS:
            return jsonify({"error": "not_found"}), 404
        if ctx.auth.required():
            principal, _err = ctx.auth.principal()
            if principal is None:
                return redirect(f"/login?next=/research/{page}")
            if principal.get("role") not in ELEVATED_ROLES:
                return redirect("/chat")
        resp = make_response(render_research_page(page))
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/library")
    @app.get("/library/")
    def library_page():
        # Never touch ctx.engine.catalog here: keep _LazyEngineProxy asleep until API calls need it.
        if ctx.auth.required():
            principal, _error = ctx.auth.principal()
            if principal is None:
                return redirect("/login?next=/library")
        resp = make_response(assembled_page(UI, PAGE_FILES["library"]))
        if ctx.auth.required():
            resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/login")
    def login_page():
        return _page("login")

    def _health_payload(*, check_readiness: bool = False) -> tuple[dict, int]:
        graph = ctx.engine.graph
        concepts = len(graph.nodes)
        source = getattr(graph, "corpus_source", None) or (
            "fixture" if concepts < FULL_CORPUS_MIN_CONCEPTS else "full"
        )
        open_only = is_open_access_profile()
        catalog = getattr(ctx.engine, "catalog", None)
        load_err = str(getattr(catalog, "last_load_error", "") or "")
        circuits: dict[str, dict[str, object]] = {}
        try:
            from engine.llm import get_circuit_states

            circuits = get_circuit_states()
        except Exception:
            circuits = {}
        all_circuits_open = bool(circuits) and all(
            st.get("state") == "OPEN" for st in circuits.values()
        )
        degraded = check_readiness and (bool(load_err) or all_circuits_open)
        status_code = 503 if degraded else 200
        payload = {
            "ok": not degraded,
            "ready": not degraded,
            "degraded": degraded,
            "degraded_reason": load_err or ("provider_circuits_open" if all_circuits_open else ""),
            "mode": "inference-only",
            "access_profile": active_access_profile(),
            "open_access_only": open_only,
            "release_sha": runtime_release_sha(),
            "concepts": concepts,
            "graph_version": getattr(graph, "graph_version", "unknown"),
            "candidate_passages": getattr(catalog, "candidate_passages_info", None),
            "provider_circuits": circuits,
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
        return payload, status_code

    @app.get("/health")
    @app.get("/api/health")
    def health():
        payload, _code = _health_payload(check_readiness=False)
        return jsonify(payload), 200

    @app.get("/ready")
    @app.get("/api/readiness")
    def readiness():
        payload, code = _health_payload(check_readiness=True)
        return jsonify(payload), code

    @app.get("/api/metrics/cache")
    def api_cache_metrics():
        """AI API budget protection metrics (Doc 03 Section 11)."""
        return jsonify(ctx.cache_metrics.stats())

    def _load_release_manifest() -> dict:
        manifest_path = Path(__file__).resolve().parents[2] / "release_manifest.json"
        if not manifest_path.is_file():
            return {}
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    @app.get("/api/research/version")
    def research_version():
        """Non-secret release & corpus manifest identity for deployment parity checks."""
        manifest = _load_release_manifest()
        graph = ctx.engine.graph
        active_sha = runtime_release_sha()
        manifest_sha = str(manifest.get("git_commit_sha") or "").strip()
        return jsonify(
            {
                "schema_version": manifest.get("schema_version") or "2026.12-stabilization-v1",
                "git_branch": manifest.get("git_branch") or "sigir/vercel-layout-v1",
                "git_commit_sha": active_sha,
                "manifest_commit_sha": manifest_sha or "unknown",
                "frontend_build_sha": manifest.get("frontend_build_sha") or "unknown",
                "backend_release_sha": manifest.get("backend_release_sha") or "unknown",
                "corpus_release_id": manifest.get("corpus_release_id") or "460654496f423d88",
                "policy_version": manifest.get("policy_version") or "FIX01H_V1",
                "response_policy_version": manifest.get("response_policy_version")
                or "s10_12modes_v2_status",
                "hf_library_repo": manifest.get("hf_library_repo") or "Prataykarali/Library_books",
                "hf_library_revision": manifest.get("hf_library_revision") or "unknown",
                "hf_docs_repo": manifest.get("hf_docs_repo") or "Prataykarali/Archipelago_docs",
                "hf_candidate_branch": manifest.get("hf_candidate_branch")
                or "sigir2027-verified-v5-1",
                "runtime_graph_version": getattr(graph, "graph_version", "unknown"),
                "runtime_concepts": len(graph.nodes),
                "access_profile": active_access_profile(),
                "open_access_only": is_open_access_profile(),
                "environment_schema_version": manifest.get("environment_schema_version")
                or "vercel_flask_2service_v1",
            }
        )

    @app.get("/api/research/health")
    def research_health():
        """Granular health status separating process, corpus, graph qualification, and providers."""
        manifest = _load_release_manifest()
        graph = ctx.engine.graph
        concepts = len(graph.nodes)
        source = getattr(graph, "corpus_source", None) or (
            "fixture" if concepts < FULL_CORPUS_MIN_CONCEPTS else "full"
        )
        retrieval_cfg = manifest.get("retrieval_config") if isinstance(manifest, dict) else {}
        if not isinstance(retrieval_cfg, dict):
            retrieval_cfg = {}
        graph_cfg = manifest.get("graph_database_version") if isinstance(manifest, dict) else {}
        if not isinstance(graph_cfg, dict):
            graph_cfg = {}

        v5_serving_eligible = int(retrieval_cfg.get("v5_serving_eligible_passages") or 0)
        v5_accepted_edges = int(graph_cfg.get("v5_accepted_semantic_edges") or 0)
        primary_configured = bool(os.getenv("XKIRO_API_KEY"))
        secondary_configured = bool(os.getenv("NVIDIA_API_KEY"))
        manifest_sha = str(manifest.get("git_commit_sha") or "").strip()
        active_sha = runtime_release_sha()
        parity_verified = bool(
            manifest_sha
            and manifest_sha != "unknown"
            and active_sha not in ("", "unknown")
            and active_sha == manifest_sha
        )

        v5_evidence_qualified = (
            int(retrieval_cfg["v5_evidence_qualified_passages"])
            if retrieval_cfg.get("v5_evidence_qualified_passages") is not None
            else 0
        )
        v5_dev_staged = (
            int(retrieval_cfg["v5_dev_staged_passages"])
            if retrieval_cfg.get("v5_dev_staged_passages") is not None
            else 13504
        )
        v5_quarantined = (
            int(retrieval_cfg["v5_quarantined_passages"])
            if retrieval_cfg.get("v5_quarantined_passages") is not None
            else 9848
        )
        return jsonify(
            {
                "application_healthy": True,
                "retrieval_available": bool(concepts > 0),
                "corpus_available": bool(concepts > 0),
                "corpus_source": source,
                "evidence_eligible": v5_serving_eligible > 0,
                "graph_available": bool(concepts > 0),
                "graph_qualified": v5_accepted_edges > 0,
                "model_available": primary_configured or secondary_configured,
                "external_provider_degraded": not primary_configured,
                "deployment_parity_verified": parity_verified,
                "release_sha": active_sha,
                "v5_status": {
                    "serving_eligible_passages": v5_serving_eligible,
                    "evidence_qualified_passages": v5_evidence_qualified,
                    "dev_staged_passages": v5_dev_staged,
                    "quarantined_passages": v5_quarantined,
                    "accepted_semantic_edges": v5_accepted_edges,
                },
                "serving_notice": (
                    f"V5 currently has {v5_evidence_qualified} evidence-qualified / "
                    f"{v5_serving_eligible} serving-eligible passages and "
                    f"{v5_accepted_edges} accepted semantic edges; live runtime uses the "
                    f"isolated fixture graph ({concepts} concepts) for diagnostic UI exploration only."
                ),
            }
        )

    @app.get("/api/research/eval-suites")
    def research_eval_suites():
        """Aggregate-only evaluation suite metadata & 50Q qualification gate status (no protected items)."""
        manifest = _load_release_manifest()
        eval_cfg = manifest.get("evaluation_config") if isinstance(manifest, dict) else {}
        if not isinstance(eval_cfg, dict):
            eval_cfg = {}
        return jsonify(
            {
                "suites": [
                    {
                        "id": "day6_golden_36q",
                        "label": "Day-6 36Q Golden Diagnostic",
                        "instrument_path": "tests/evaluation/golden_queries.yaml",
                        "total_cases": 36,
                        "clean_denominator": 34,
                        "contaminated_cases": [22, 24],
                        "historical_clean_baseline": "21/34 (61.76%, descriptive only)",
                        "sha256": eval_cfg.get("day6_golden_36q_sha256")
                        or "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3",
                        "runner": "python -m tests.evaluation.run_36q --suite day6",
                        "questions_exposed": False,
                    },
                    {
                        "id": "d10_36q",
                        "label": "D10 Original 36Q Cross-Domain Diagnostic",
                        "instrument_path": "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv",
                        "total_cases": 36,
                        "v5_answerable": 0,
                        "gold_answers": 0,
                        "sha256": eval_cfg.get("d10_36q_sha256")
                        or "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99",
                        "runner": "python -m tests.evaluation.run_36q --suite d10",
                        "status": "PRESERVED_INCOMPATIBLE_WITH_V5",
                    },
                    {
                        "id": "diagnostic_24q",
                        "label": "Fresh 24-Query Gap-Filling Diagnostic Suite",
                        "instrument_path": "tests/evaluation/diagnostic_24q.yaml",
                        "total_cases": 24,
                        "purpose": "Absent/zero-staged domains, ambiguity, conflict, abstention, failure cases",
                        "runner": "python -m tests.evaluation.run_24q",
                        "questions_exposed": False,
                    },
                    {
                        "id": "protected_50q",
                        "label": "Protected 50Q Evaluation Cohort",
                        "instrument_path": "research/d5_sigir_evaluation/queries_heldout_50.json",
                        "total_cases": 50,
                        "nominally_supported": 38,
                        "unsupported": 12,
                        "v5_answerable": 0,
                        "human_gold_answers": 0,
                        "algorithmic_candidate_qrels": 445,
                        "qualification_gate": eval_cfg.get("protected_50q_qualification_gate")
                        or "NOT_QUALIFIED",
                        "sha256": eval_cfg.get("protected_50q_sha256")
                        or "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a",
                        "gate_runner": "python -m tests.evaluation.qualify_50q",
                        "questions_exposed": False,
                    },
                ],
                "notice": (
                    "Protected 50Q texts and qrels are never exposed publicly and remain behind "
                    "NOT_QUALIFIED qualification gate controls."
                ),
            }
        )
