"""Service-role queue for browser-independent bibliometric work.

Each saved run is admitted as four idempotent jobs: papers, authors, venues and
citations. A job is claimed with a lease, advanced in bounded batches, and
checkpointed after every provider batch, so a function termination never loses
inventory progress. Only verified provider exhaustion marks a class complete.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import logging
import os
import time
from typing import Any

import requests

from .budget_guard import budget_snapshot
from .inventory_enrichment import (
    advance_inventory,
    advance_opencitations,
    advance_semantic_scholar,
)
from .storage import hosted_store
from .supplementary_enrichment import advance_paper_extras, advance_venue_aggregates

LOGGER = logging.getLogger(__name__)

TABLE = "bibliometric_enrichment_jobs"
JOB_CLASSES = ("papers", "authors", "venues", "citations")
LEGACY_CLASS = "inventory"
MAX_STEPS = 48
MAX_ATTEMPTS_EXPONENT = 6
MAX_RETRY_MINUTES = 60


def _client() -> tuple[str, dict[str, str]]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY", "").strip()
           or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip())
    if not url or not key or key == "[SENSITIVE]":
        raise RuntimeError("enrichment_queue_not_configured")
    return url, {"apikey": key, "Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"}


def enqueue(run_id: str, owner_id: str) -> None:
    """Idempotently register one saved run for every enrichment class."""
    url, headers = _client()
    rows = [
        {"job_key": f"{job_class}:{run_id}", "run_id": run_id, "owner_id": owner_id}
        for job_class in JOB_CLASSES
    ]
    response = requests.post(
        f"{url}/rest/v1/{TABLE}", params={"on_conflict": "job_key"},
        headers={**headers, "Prefer": "resolution=ignore-duplicates,return=minimal"},
        json=rows, timeout=10,
    )
    response.raise_for_status()


def _update(job_key: str, **values: Any) -> None:
    url, headers = _client()
    response = requests.patch(
        f"{url}/rest/v1/{TABLE}", params={"job_key": f"eq.{job_key}"},
        headers={**headers, "Prefer": "return=minimal"},
        json={**values, "updated_at": datetime.now(UTC).isoformat()}, timeout=10,
    )
    response.raise_for_status()


def _job_class(job_key: str) -> str:
    """Return the work class encoded in an idempotency key."""
    prefix = job_key.split(":", 1)[0]
    return prefix if prefix in {*JOB_CLASSES, LEGACY_CLASS} else LEGACY_CLASS


def _retry_minutes(attempts: int) -> int:
    return min(MAX_RETRY_MINUTES, 2 ** min(max(attempts, 1), MAX_ATTEMPTS_EXPONENT))


def _step(run: dict[str, Any], job_class: str) -> dict[str, Any]:
    """Advance one bounded batch for the class this job owns."""
    if job_class == "authors":
        return advance_inventory(run, kinds={"author"})
    if job_class == "venues":
        agg = advance_venue_aggregates(run)
        if agg.get("status") != "complete":
            return agg
        result = advance_inventory(run, kinds={"venue"})
        if result.get("status") == "complete":
            from .venue_metric_registry import upsert_openalex_venue_metrics

            try:
                result = {**result, "venue_registry": upsert_openalex_venue_metrics(run)}
            except (RuntimeError, requests.RequestException, ValueError) as exc:
                result = {**result, "venue_registry": {"status": "unavailable",
                                                       "error": type(exc).__name__}}
        return {**result, "venue_aggregates": agg}
    if job_class == "papers":
        s2 = advance_semantic_scholar(run)
        if s2.get("status") != "complete":
            return s2
        extras = advance_paper_extras(run)
        return {**extras, "semantic_scholar": s2}
    if job_class == "citations":
        return advance_opencitations(run)
    # Legacy single job admitted before the four-class split.
    inventory = advance_inventory(run, max_pages=2)
    if inventory.get("status") == "complete":
        opencitations = advance_opencitations(run, max_papers=3)
        return (advance_semantic_scholar(run)
                if opencitations.get("status") == "complete" else opencitations)
    return inventory


def run_enrichment_status(run_id: str, owner_id: str) -> dict[str, Any]:
    """Return durable per-class enrichment progress and budget status for a run."""
    classes = {cls: {"status": "PENDING", "attempts": 0, "last_error": None} for cls in JOB_CLASSES}
    try:
        url, headers = _client()
        resp = requests.get(
            f"{url}/rest/v1/{TABLE}",
            headers=headers,
            params={
                "run_id": f"eq.{run_id}",
                "owner_id": f"eq.{owner_id}",
                "select": "job_key,status,attempts,last_error,updated_at",
            },
            timeout=10,
        )
        resp.raise_for_status()
        for row in resp.json() if isinstance(resp.json(), list) else []:
            cls = _job_class(str(row.get("job_key") or ""))
            if cls in classes:
                classes[cls] = {
                    "status": row.get("status") or "PENDING",
                    "attempts": int(row.get("attempts") or 0),
                    "last_error": row.get("last_error"),
                    "updated_at": row.get("updated_at"),
                }
    except (RuntimeError, requests.RequestException, ValueError):
        pass
    completed = sum(1 for item in classes.values() if item["status"] == "COMPLETE")
    cancelled = any(item["status"] == "CANCELLED" for item in classes.values())
    overall = (
        "CANCELLED"
        if cancelled
        else "COMPLETE"
        if completed == len(JOB_CLASSES)
        else "IN_PROGRESS"
    )
    return {
        "run_id": run_id,
        "overall_status": overall,
        "completed_classes": completed,
        "total_classes": len(JOB_CLASSES),
        "classes": classes,
        "budgets": budget_snapshot(),
    }


def cancel_run_jobs(run_id: str, owner_id: str) -> dict[str, Any]:
    """Cancel pending or running enrichment jobs owned by ``owner_id``."""
    url, headers = _client()
    resp = requests.patch(
        f"{url}/rest/v1/{TABLE}",
        headers={**headers, "Prefer": "return=representation"},
        params={
            "run_id": f"eq.{run_id}",
            "owner_id": f"eq.{owner_id}",
            "status": "in.(PENDING,RUNNING)",
        },
        json={
            "status": "CANCELLED",
            "lease_until": None,
            "last_error": "cancelled_by_owner",
            "updated_at": datetime.now(UTC).isoformat(),
        },
        timeout=10,
    )
    resp.raise_for_status()
    rows = resp.json() if isinstance(resp.json(), list) else []
    return {"run_id": run_id, "cancelled": len(rows), "status": "CANCELLED"}


def tick(max_steps: int = 12, wall_budget_seconds: float = 220.0) -> dict[str, Any]:
    """Claim one due job and run bounded steps until it completes, hits wall budget, or yields."""
    from .identity_recovery import advance_identity_recovery, hydrate_identity_recovery
    from .inventory_enrichment import pooled_session

    deadline = time.monotonic() + wall_budget_seconds
    url, headers = _client()
    client = pooled_session()
    response = client.post(
        f"{url}/rest/v1/rpc/claim_bibliometric_enrichment_job",
        headers=headers, json={}, timeout=10,
    )
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or not rows:
        return {"status": "idle", "steps": 0, "job_classes": list(JOB_CLASSES)}
    job = rows[0]
    key = str(job["job_key"])
    job_class = _job_class(key)
    try:
        run = hosted_store().get_run(str(job["run_id"]), str(job["owner_id"]))
        if not run:
            _update(key, status="FAILED", last_error="saved_run_missing", lease_until=None)
            return {"status": "failed", "error": "saved_run_missing", "job_class": job_class}
        try:
            advance_identity_recovery(run, session=client)
            hydrate_identity_recovery(run, session=client)
        except (OSError, RuntimeError, ValueError):
            LOGGER.warning("Identity recovery skipped during enrichment tick", exc_info=True)
        steps = 0
        result: dict[str, Any] = {"status": "pending"}
        for _ in range(max(1, min(max_steps, MAX_STEPS))):
            if time.monotonic() >= deadline:
                break
            result = _step(run, job_class)
            steps += 1
            if result.get("status") == "complete":
                _update(key, status="COMPLETE", lease_until=None, last_error=None)
                return {"status": "complete", "job_class": job_class, "steps": steps,
                        "result": result}
            if result.get("status") in {
                "PROVIDER_UNAVAILABLE",
                "provider_unavailable",
                "rate_limited",
                "BULK_REQUIRED",
                "budget_exhausted",
                "BUDGET_EXHAUSTED",
            }:
                break
        retry = _retry_minutes(int(job.get("attempts") or 1))
        _update(key, status="PENDING", lease_until=None,
                next_attempt_at=(datetime.now(UTC) + timedelta(minutes=retry)).isoformat(),
                last_error=(result.get("error") or result.get("status")))
        return {"status": "pending", "job_class": job_class, "steps": steps,
                "result": result, "retry_minutes": retry}
    except Exception as exc:
        retry = _retry_minutes(int(job.get("attempts") or 1))
        _update(key, status="PENDING", lease_until=None,
                next_attempt_at=(datetime.now(UTC) + timedelta(minutes=retry)).isoformat(),
                last_error=type(exc).__name__)
        raise
