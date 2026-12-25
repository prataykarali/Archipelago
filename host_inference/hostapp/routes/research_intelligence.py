"""Authenticated metadata search, snapshots, graph and Excel export."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date
from http import HTTPStatus
import importlib.util
import logging
import os
import re
import time
from typing import Any, cast
import uuid

from flask import Flask, jsonify, request, send_file
from flask.typing import ResponseReturnValue

from ..context import AppContext
from ..user_traffic import record_user_action

LOGGER = logging.getLogger(__name__)
MANAGER_ROLES = frozenset({"librarian", "administrator"})
MONITOR_ROLES = frozenset({"faculty", "librarian", "administrator"})
CURRENT_EXPORT_FORMAT = "bibliometric83.v2"
COMPACT_EXPORT_FORMAT = "bibliometric30.v1"
EXPORT_FORMATS = {
    "standard": CURRENT_EXPORT_FORMAT,
    "compact": COMPACT_EXPORT_FORMAT,
}
ALLOWED_SEARCH_ROLES = frozenset({"student", "faculty", "librarian", "administrator"})
PUBLIC_RESEARCH_PATHS = frozenset(
    {
        "/api/research/intake/metrics",
        "/api/research/intake/activity",
    }
)
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_IMPORT_CONTENT_CHARS = 500_000
MAX_CELL_CHARS = 32000
MAX_INVENTORY_STEPS = 24
INVENTORY_STEP_BUDGET_SECONDS = 10.0
INVENTORY_STEP_WORKERS = 6
OPENCITATIONS_STEP_MAX_PAPERS = 2
EXPORT_INVENTORY_BUDGET_SECONDS = 12.0
EXPORT_INVENTORY_MAX = 4
_TERMINAL_STEP_STATUSES = frozenset(
    {
        "complete",
        "PROVIDER_UNAVAILABLE",
        "BUDGET_EXHAUSTED",
        "budget_exhausted",
    }
)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_.\-]")


def _retired_run(run: dict[str, Any] | None) -> bool:
    """Keep saved runs accessible across versions and users."""
    return False


def _retired_response() -> tuple[Any, int]:
    return jsonify(
        {
            "error": "legacy_run_retired",
            "message": "Run a fresh topic search to use the current Excel format.",
        }
    ), HTTPStatus.GONE


def _safe_workbook_cell(value: Any) -> Any:
    """Prevent spreadsheet formula execution from untrusted metadata."""
    if value is None or isinstance(value, (int, float, bool, date)):
        return value
    text = str(value)[:MAX_CELL_CHARS]
    stripped = text.lstrip(" \t\r\n")
    if text.startswith(_FORMULA_PREFIXES) or stripped.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _install_workbook_cell_guard() -> None:
    try:
        from archipelago.scholarly.intelligence import workbook

        workbook.safe_cell = _safe_workbook_cell
    except Exception:
        LOGGER.warning("Could not install workbook.safe_cell guard", exc_info=True)


_install_workbook_cell_guard()


def _sanitize_export_value(value: Any) -> Any:
    """Recursively neutralize formula-leading strings while keeping numeric/bool values intact."""
    if isinstance(value, str):
        return _safe_workbook_cell(value)
    if isinstance(value, list):
        return [_sanitize_export_value(item) for item in value]
    if isinstance(value, dict):
        return {k: _sanitize_export_value(v) for k, v in value.items()}
    return value


def _advance_before_export(run: dict[str, Any]) -> int:
    """Checkpoint a bounded number of inventories before building the workbook.

    The export still reads persisted state only: every iteration resumes from a
    saved provider cursor and writes the next checkpoint. A full author history
    is never held inside one request.
    """
    try:
        from archipelago.scholarly.intelligence.inventory_enrichment import advance_inventory
    except Exception:
        LOGGER.warning("Inventory enrichment module unavailable before export", exc_info=True)
        return 0
    deadline = time.monotonic() + EXPORT_INVENTORY_BUDGET_SECONDS
    advanced = 0
    while advanced < EXPORT_INVENTORY_MAX and time.monotonic() < deadline:
        try:
            result = advance_inventory(run, max_pages=1)
        except (OSError, RuntimeError, ValueError):
            break
        advanced += 1
        if result.get("status") in {"complete", "BULK_REQUIRED", "PROVIDER_UNAVAILABLE"}:
            break
    return advanced


def _prepare_run_for_workbook(run: dict[str, Any]) -> dict[str, Any]:
    """Sanitize strings while preserving every paper in the saved run."""
    return cast(dict[str, Any], _sanitize_export_value(run))


def _resolve_principal(ctx: AppContext | None = None) -> dict[str, str] | None:
    principal = getattr(request, "archipelago_principal", None)
    if principal is None and ctx is not None and getattr(ctx, "auth", None) is not None:
        principal, _err = ctx.auth.principal()
        if isinstance(principal, dict):
            request.archipelago_principal = principal  # type: ignore[attr-defined]
    if principal is not None and isinstance(principal, dict):
        if not str(principal.get("id") or "").strip():
            if ctx is not None and getattr(ctx, "auth", None) is not None and ctx.auth.required():
                return None
            principal["id"] = "00000000-0000-0000-0000-000000000000"
            request.archipelago_principal = principal
        return cast(dict[str, str], principal)
    if ctx is not None and getattr(ctx, "auth", None) is not None and not ctx.auth.required():
        fallback: dict[str, str] = {
            "id": "00000000-0000-0000-0000-000000000000",
            "role": "student",
            "username": "guest",
            "token": "",
        }
        request.archipelago_principal = fallback  # type: ignore[attr-defined]
        return fallback
    return None


def _principal() -> dict[str, str]:
    resolved = _resolve_principal()
    if resolved is None:
        return {
            "id": "00000000-0000-0000-0000-000000000000",
            "role": "student",
            "username": "guest",
            "token": "",
        }
    return resolved


def _run(run_id: uuid.UUID) -> dict[str, Any] | None:
    from archipelago.scholarly.intelligence.storage import hosted_store

    principal = _resolve_principal()
    owner_id = str(principal["id"]) if principal and principal.get("id") else None
    role = str(principal.get("role") or "") if principal else ""
    return hosted_store().get_run(str(run_id), owner_id, manager=(role in MANAGER_ROLES))


def register(app: Flask, _ctx: AppContext) -> None:
    """Register S5 routes without touching research intake or academic upload."""

    @app.before_request  # type: ignore[misc]
    def intelligence_runtime_guard() -> ResponseReturnValue | None:
        if not request.path.startswith("/api/research/intelligence/"):
            return None
        principal = _resolve_principal(_ctx)
        if principal is None:
            if not _ctx.auth.required():
                request.archipelago_principal = {  # type: ignore[attr-defined]
                    "id": "00000000-0000-0000-0000-000000000000",
                    "role": "student",
                    "username": "guest",
                    "token": "",
                }
                return None
            return jsonify({"error": "unauthorized"}), 401
        role = str(principal.get("role") or "")
        if role not in ALLOWED_SEARCH_ROLES:
            return jsonify({"error": "forbidden"}), 403
        if (
            request.path.startswith("/api/research/intelligence/monitors")
            or request.path == "/api/research/intelligence/updates"
        ) and role not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        if importlib.util.find_spec("archipelago") is None:
            return jsonify({"error": "research_runtime_unavailable"}), 503
        from archipelago.scholarly.intelligence.storage import durable_storage_configured

        if os.getenv("VERCEL") and not durable_storage_configured():
            return jsonify({"error": "research_storage_not_configured"}), 503
        return None

    @app.after_request  # type: ignore[misc]
    def research_private_cache_headers(response):
        if request.path.startswith("/api/research/") and request.path not in PUBLIC_RESEARCH_PATHS:
            response.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Vary"] = "Authorization, Cookie"
        return response

    @app.get("/api/research/intelligence/readiness")  # type: ignore[misc]
    def intelligence_readiness() -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.postgres_storage import PostgresResearchStore
        from archipelago.scholarly.intelligence.storage import durable_storage_configured

        if not durable_storage_configured():
            return jsonify({"ready": False, "error": "research_storage_not_configured"}), 503
        try:
            ready = PostgresResearchStore().check_ready()
        except Exception:
            LOGGER.exception("Research storage readiness failed")
            return jsonify({"ready": False, "error": "research_storage_unavailable"}), 503
        return (
            (jsonify({"ready": True}), 200)
            if ready
            else (jsonify({"ready": False, "error": "research_schema_missing"}), 503)
        )

    @app.post("/api/research/intelligence/search")  # type: ignore[misc]
    def intelligence_search() -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.search import discover
        from archipelago.scholarly.intelligence.storage import hosted_store

        payload = request.get_json(silent=True)
        record_user_action(
            "research_search",
            str((payload or {}).get("topic") or "") if isinstance(payload, dict) else "",
        )
        try:
            request_id = (
                str(uuid.UUID(str(payload.get("client_request_id"))))
                if isinstance(payload, dict) and payload.get("client_request_id")
                else None
            )
            result = discover(payload if isinstance(payload, dict) else {})
            if not any(
                source["status"] in {"live", "live_partial", "live_empty"}
                for source in result["sources"]
            ):
                return jsonify(
                    {"error": "providers_unavailable", "sources": result["sources"]}
                ), 503
            if request_id:
                result["client_request_id"] = request_id
            run_id = hosted_store().save_run(str(_principal()["id"]), result)
            try:
                from archipelago.scholarly.intelligence.enrichment_jobs import enqueue

                enqueue(run_id, str(_principal()["id"]))
            except Exception:
                LOGGER.exception("Research run saved, but bibliometric queue admission failed")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except (OSError, RuntimeError):
            LOGGER.exception("Research intelligence search unavailable")
            return jsonify({"error": "search_unavailable"}), 503
        return jsonify({"run_id": run_id, **result})

    @app.get("/api/research/intelligence/runs")  # type: ignore[misc]
    def intelligence_runs() -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store

        try:
            principal = _resolve_principal(_ctx)
            owner_id = str(principal["id"]) if principal and principal.get("id") else None
            runs = hosted_store().list_runs(owner_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research runs read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return jsonify({"runs": runs})

    @app.get("/api/research/intelligence/search-status/<uuid:request_id>")  # type: ignore[misc]
    def intelligence_search_status(request_id: uuid.UUID) -> ResponseReturnValue:
        """Locate a completed search after its browser request was interrupted."""
        from archipelago.scholarly.intelligence.storage import hosted_store

        store = hosted_store()
        principal = _resolve_principal(_ctx)
        owner = str(principal["id"]) if principal and principal.get("id") else None
        run_id = store.find_run_id_by_client_request_id(owner, str(request_id))
        if run_id:
            return jsonify({"status": "completed", "run_id": run_id})
        return jsonify({"status": "pending"})

    @app.get("/api/research/intelligence/runs/<uuid:run_id>")  # type: ignore[misc]
    def intelligence_run(run_id: uuid.UUID) -> ResponseReturnValue:
        try:
            run = _run(run_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research run read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if _retired_run(run):
            return _retired_response()
        return jsonify(run) if run else (jsonify({"error": "not_found"}), 404)

    @app.get("/api/research/intelligence/runs/<uuid:run_id>/graph")  # type: ignore[misc]
    def intelligence_graph(run_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.graph import build_graph

        try:
            run = _run(run_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research graph read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if _retired_run(run):
            return _retired_response()
        return jsonify(build_graph(run)) if run else (jsonify({"error": "not_found"}), 404)

    @app.get("/api/research/intelligence/runs/<uuid:run_id>/xlsx")  # type: ignore[misc]
    def intelligence_xlsx(run_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence import workbook
        from archipelago.scholarly.intelligence.inventory_enrichment import hydrate_run

        mode = (request.args.get("mode") or "standard").strip().lower()
        if mode not in EXPORT_FORMATS:
            return jsonify({"error": "invalid_export_mode"}), 400
        workbook.safe_cell = _safe_workbook_cell
        try:
            run = _run(run_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research workbook read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if _retired_run(run):
            return _retired_response()
        if not run:
            return jsonify({"error": "not_found"}), 404
        topic = str((run.get("options") or {}).get("topic") or "research")
        slug = re.sub(r"[^a-z0-9]+", "-", topic.casefold()).strip("-")[:48] or "research"
        date_str = _SAFE_FILENAME_RE.sub("_", str(run.get("retrieved_at") or "")[:10] or "export")
        safe_name = _SAFE_FILENAME_RE.sub("_", f"archipelago-{slug}-{date_str}-{mode}.xlsx")
        advanced = _advance_before_export(run) if request.args.get("warm") == "1" else 0
        hydrated = hydrate_run(run)
        stream = workbook.build_workbook(_prepare_run_for_workbook(hydrated), mode=mode)
        response = send_file(
            stream,
            mimetype=XLSX_MIME,
            as_attachment=True,
            download_name=safe_name,
        )
        response.headers["X-Archipelago-Export-Schema"] = EXPORT_FORMATS[mode]
        response.headers["X-Archipelago-Inventories-Advanced"] = str(advanced)
        response.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Vary"] = "Authorization, Cookie"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/research/intelligence/runs/<uuid:run_id>/preview")  # type: ignore[misc]
    def intelligence_preview(run_id: uuid.UUID) -> ResponseReturnValue:
        """Return the three bibliometric sheets for the run owner."""
        from archipelago.scholarly.intelligence.inventory_enrichment import hydrate_run
        from archipelago.scholarly.intelligence.ranking_preview import preview_run

        try:
            run = _run(run_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research preview read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if _retired_run(run):
            return _retired_response()
        return jsonify(preview_run(hydrate_run(run))) if run else (jsonify({"error": "not_found"}), 404)

    @app.get("/api/research/intelligence/metric-registry")  # type: ignore[misc]
    def intelligence_metric_registry() -> ResponseReturnValue:
        """Return the machine-readable 83-metric specification and daily budget snapshot."""
        from archipelago.scholarly.intelligence.budget_guard import budget_snapshot
        from archipelago.scholarly.intelligence.metric_registry import export_registry_payload

        return jsonify({**export_registry_payload(), "budgets": budget_snapshot()})

    @app.get("/api/research/intelligence/runs/<uuid:run_id>/enrichment-status")  # type: ignore[misc]
    def intelligence_enrichment_status(run_id: uuid.UUID) -> ResponseReturnValue:
        """Return durable per-class enrichment completion state for the run owner."""
        from archipelago.scholarly.intelligence.enrichment_jobs import run_enrichment_status

        run = _run(run_id)
        if not run:
            return jsonify({"error": "not_found"}), 404
        return jsonify(run_enrichment_status(str(run_id), str(_principal()["id"])))

    @app.post("/api/research/intelligence/runs/<uuid:run_id>/cancel-enrichment")  # type: ignore[misc]
    def intelligence_cancel_enrichment(run_id: uuid.UUID) -> ResponseReturnValue:
        """Cancel pending or running enrichment jobs for the run owner."""
        from archipelago.scholarly.intelligence.enrichment_jobs import cancel_run_jobs

        run = _run(run_id)
        if not run:
            return jsonify({"error": "not_found"}), 404
        try:
            return jsonify(cancel_run_jobs(str(run_id), str(_principal()["id"])))
        except (OSError, RuntimeError):
            LOGGER.exception("Enrichment cancellation unavailable")
            return jsonify({"error": "enrichment_queue_unavailable"}), 503

    @app.post("/api/research/intelligence/runs/<uuid:run_id>/inventory-step")  # type: ignore[misc]
    def intelligence_inventory_step(run_id: uuid.UUID) -> ResponseReturnValue:
        """Advance cached venue aggregates, paper extras, and author/venue inventories."""
        from archipelago.scholarly.intelligence.identity_recovery import (
            advance_identity_recovery,
            hydrate_identity_recovery,
        )
        from archipelago.scholarly.intelligence.inventory_enrichment import (
            advance_inventory_batch,
            advance_opencitations,
            advance_semantic_scholar,
            load_states,
        )
        from archipelago.scholarly.intelligence.supplementary_enrichment import (
            advance_paper_extras,
            advance_venue_aggregates,
        )

        requested = request.args.get("steps", type=int)
        steps = requested if requested is not None and 1 <= requested <= MAX_INVENTORY_STEPS else 1
        deadline = time.monotonic() + INVENTORY_STEP_BUDGET_SECONDS
        result: dict[str, Any] = {"status": "idle"}
        processed = 0
        try:
            run = _run(run_id)
            if not run:
                return jsonify({"error": "not_found"}), 404
            hydrate_identity_recovery(run)

            def _run_author_inventory() -> tuple[dict[str, Any], int]:
                preloaded = load_states(run)
                step_result: dict[str, Any] = {"status": "idle"}
                count = 0
                for _ in range(steps):
                    if time.monotonic() >= deadline:
                        break
                    step_result = advance_inventory_batch(
                        run,
                        max_entities=4,
                        max_pages=2,
                        kinds={"author", "venue"},
                        preloaded_states=preloaded,
                    )
                    count += int(step_result.get("processed") or 0)
                    if step_result.get("status") in _TERMINAL_STEP_STATUSES:
                        break
                return step_result, count

            executor = ThreadPoolExecutor(max_workers=INVENTORY_STEP_WORKERS)
            futures = {
                "identity_recovery": executor.submit(advance_identity_recovery, run),
                "venue_aggregates": executor.submit(advance_venue_aggregates, run),
                "paper_extras": executor.submit(advance_paper_extras, run),
                "semantic_scholar": executor.submit(advance_semantic_scholar, run),
                "opencitations": executor.submit(
                    advance_opencitations, run, max_papers=OPENCITATIONS_STEP_MAX_PAPERS
                ),
                "author": executor.submit(_run_author_inventory),
            }
            done, _not_done = wait(futures.values(), timeout=max(0.0, deadline - time.monotonic()))
            executor.shutdown(wait=False, cancel_futures=True)

            def _resolve(name: str, default: Any) -> Any:
                fut = futures[name]
                if fut not in done:
                    return default
                try:
                    return fut.result()
                except (OSError, RuntimeError, ValueError):
                    LOGGER.exception("Inventory step task %s unavailable", name)
                    return {"status": "unavailable"} if name != "author" else ({"status": "unavailable"}, 0)

            id_recovery = _resolve("identity_recovery", {"status": "deferred"})
            venue_agg = _resolve("venue_aggregates", {"status": "deferred"})
            paper_extras = _resolve("paper_extras", {"status": "deferred"})
            s2_res = _resolve("semantic_scholar", {"status": "deferred"})
            oc_res = _resolve("opencitations", {"status": "deferred"})
            result, processed = _resolve("author", ({"status": "deferred"}, 0))
            sub_statuses = [
                str(id_recovery.get("status") or ""),
                str(result.get("status") or ""),
                str(venue_agg.get("status") or ""),
                str(paper_extras.get("status") or ""),
                str(s2_res.get("status") or ""),
                str(oc_res.get("status") or ""),
            ]
            if all(st == "complete" for st in sub_statuses):
                overall_status = "complete"
            elif any(st in {"budget_exhausted", "BUDGET_EXHAUSTED"} for st in sub_statuses):
                overall_status = "budget_exhausted"
            elif any(st in {"pending", "deferred", "IN_PROGRESS"} for st in sub_statuses):
                overall_status = "pending"
            elif any(st == "rate_limited" for st in sub_statuses):
                overall_status = "rate_limited"
            elif any(st in {"provider_unavailable", "PROVIDER_UNAVAILABLE", "unavailable"} for st in sub_statuses):
                overall_status = "provider_unavailable"
            else:
                overall_status = str(result.get("status") or "complete")
        except (OSError, RuntimeError):
            LOGGER.exception("Research inventory cache unavailable")
            return jsonify({"error": "inventory_cache_unavailable"}), 503
        except Exception:
            LOGGER.exception("Research inventory step failed")
            return jsonify({"error": "inventory_step_failed"}), 503
        return jsonify(
            {
                **result,
                "status": overall_status,
                "inventories_advanced": processed,
                "identity_recovery": id_recovery,
                "venue_aggregates": venue_agg,
                "paper_extras": paper_extras,
                "semantic_scholar": s2_res,
                "opencitations": oc_res,
            }
        )

    @app.get("/api/research/intelligence/runs/<uuid:run_id>/dossier")  # type: ignore[misc]
    def intelligence_dossier(run_id: uuid.UUID) -> ResponseReturnValue:
        """Return aligned topic and paper details for the run."""
        from archipelago.scholarly.intelligence.inventory_enrichment import hydrate_run
        from archipelago.scholarly.intelligence.run_dossier import build_run_dossier

        try:
            run = _run(run_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research dossier read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if _retired_run(run):
            return _retired_response()
        return jsonify(build_run_dossier(hydrate_run(run))) if run else (jsonify({"error": "not_found"}), 404)

    @app.post("/api/research/intelligence/monitors")  # type: ignore[misc]
    def intelligence_monitor() -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.search import validate_options
        from archipelago.scholarly.intelligence.storage import (
            DEFAULT_CADENCE_HOURS,
            hosted_store,
            validate_cadence,
        )

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        payload = request.get_json(silent=True)
        record_user_action(
            "research_search",
            str((payload or {}).get("topic") or "") if isinstance(payload, dict) else "",
        )
        try:
            options = validate_options(payload if isinstance(payload, dict) else {})
            cadence_hours = validate_cadence(
                payload.get("cadence_hours", DEFAULT_CADENCE_HOURS)
                if isinstance(payload, dict)
                else DEFAULT_CADENCE_HOURS
            )
            monitor_id = hosted_store().save_monitor(str(_principal()["id"]), options, cadence_hours)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except (OSError, RuntimeError):
            LOGGER.exception("Research monitor creation unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return jsonify({"monitor_id": monitor_id, "enabled": False}), 201

    @app.get("/api/research/intelligence/monitors")  # type: ignore[misc]
    def intelligence_monitors() -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        try:
            monitors = hosted_store().list_monitors(str(_principal()["id"]))
        except (OSError, RuntimeError):
            LOGGER.exception("Research monitors read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return jsonify({"monitors": monitors})

    @app.patch("/api/research/intelligence/monitors/<uuid:monitor_id>")  # type: ignore[misc]
    def intelligence_monitor_activation(monitor_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store, validate_cadence

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        payload = request.get_json(silent=True)
        record_user_action(
            "research_search",
            str((payload or {}).get("topic") or "") if isinstance(payload, dict) else "",
        )
        if not isinstance(payload, dict):
            return jsonify({"error": "invalid_monitor_update"}), 400
        store = hosted_store()
        owner = str(_principal()["id"])
        try:
            if "cadence_hours" in payload:
                try:
                    cadence = validate_cadence(payload["cadence_hours"])
                except ValueError as exc:
                    return jsonify({"error": str(exc)}), 400
                if not store.set_monitor_cadence(str(monitor_id), owner, cadence):
                    return jsonify({"error": "not_found"}), 404
            if "enabled" in payload:
                if not isinstance(payload["enabled"], bool):
                    return jsonify({"error": "invalid_enabled"}), 400
                if not store.set_monitor_enabled(str(monitor_id), owner, payload["enabled"]):
                    return jsonify({"error": "not_found"}), 404
        except (OSError, RuntimeError):
            LOGGER.exception("Research monitor update unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if not any(key in payload for key in ("enabled", "cadence_hours")):
            return jsonify({"error": "invalid_monitor_update"}), 400
        return jsonify({"monitor_id": str(monitor_id), "updated": True})

    @app.delete("/api/research/intelligence/monitors/<uuid:monitor_id>")  # type: ignore[misc]
    def intelligence_monitor_delete(monitor_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        try:
            deleted = hosted_store().delete_monitor(str(monitor_id), str(_principal()["id"]))
        except (OSError, RuntimeError):
            LOGGER.exception("Research monitor delete unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return (
            (jsonify({"deleted": True}), 200) if deleted else (jsonify({"error": "not_found"}), 404)
        )

    @app.get("/api/research/intelligence/monitors/<uuid:monitor_id>/history")  # type: ignore[misc]
    def intelligence_monitor_history(monitor_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        store = hosted_store()
        owner = str(_principal()["id"])
        try:
            if not any(row["id"] == str(monitor_id) for row in store.list_monitors(owner)):
                return jsonify({"error": "not_found"}), 404
            history = store.list_history(str(monitor_id), owner)
        except (OSError, RuntimeError):
            LOGGER.exception("Research monitor history unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return jsonify({"history": history})

    @app.get("/api/research/intelligence/updates")  # type: ignore[misc]
    def intelligence_updates() -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        try:
            updates = hosted_store().list_events(str(_principal()["id"]))
        except (OSError, RuntimeError):
            LOGGER.exception("Research updates read unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return jsonify({"updates": updates})

    @app.post("/api/research/intelligence/monitors/<uuid:monitor_id>/run")  # type: ignore[misc]
    def intelligence_monitor_run(monitor_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.monitor import run_monitor
        from archipelago.scholarly.intelligence.storage import hosted_store

        if _principal()["role"] not in MONITOR_ROLES:
            return jsonify({"error": "forbidden"}), 403
        store = hosted_store()
        try:
            if not store.make_monitor_due(str(monitor_id), str(_principal()["id"])):
                return jsonify({"error": "not_found_or_disabled"}), 404
            result = run_monitor(str(monitor_id), store)
        except (OSError, RuntimeError):
            LOGGER.exception("Research monitor execution unavailable")
            return jsonify({"error": "research_storage_unavailable"}), 503
        return jsonify(result), 200 if result["status"] != "failed" else 503

    @app.post("/api/research/intelligence/import")  # type: ignore[misc]
    def intelligence_import() -> ResponseReturnValue:
        from archipelago.scholarly.discovery.scholar_import import import_scholar_citations

        payload = request.get_json(silent=True)
        record_user_action(
            "research_search",
            str((payload or {}).get("topic") or "") if isinstance(payload, dict) else "",
        ) or {}
        if not isinstance(payload, dict) or not str(payload.get("content") or "").strip():
            return jsonify({"error": "empty_import_payload"}), 400
        raw_content = str(payload["content"])
        if len(raw_content) > MAX_IMPORT_CONTENT_CHARS:
            return jsonify({"error": "import_payload_too_large"}), 413
        fmt = str(payload.get("format") or "auto")[:32]
        res = import_scholar_citations(raw_content, fmt=fmt)
        status = 200 if res.get("records") else 400
        return jsonify(res), status
