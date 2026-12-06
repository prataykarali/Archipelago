"""Service-role queue for browser-independent bibliometric work.

Each saved run is admitted as four idempotent jobs: papers, authors, venues and
citations. A job is claimed with a lease, advanced in bounded batches, and
checkpointed after every provider batch, so a function termination never loses
inventory progress. Only verified provider exhaustion marks a class complete.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import os
from typing import Any

import requests

from .inventory_enrichment import (
    advance_inventory,
    advance_opencitations,
    advance_semantic_scholar,
)
from .storage import hosted_store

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
        result = advance_inventory(run, kinds={"venue"})
        if result.get("status") == "complete":
            from .venue_metric_registry import upsert_openalex_venue_metrics

            try:
                result = {**result, "venue_registry": upsert_openalex_venue_metrics(run)}
            except (RuntimeError, requests.RequestException, ValueError) as exc:
                result = {**result, "venue_registry": {"status": "unavailable",
                                                       "error": type(exc).__name__}}
        return result
    if job_class == "papers":
        return advance_semantic_scholar(run)
    if job_class == "citations":
        return advance_opencitations(run)
    # Legacy single job admitted before the four-class split.
    inventory = advance_inventory(run, max_pages=2)
    if inventory.get("status") == "complete":
        opencitations = advance_opencitations(run, max_papers=3)
        return (advance_semantic_scholar(run)
                if opencitations.get("status") == "complete" else opencitations)
    return inventory


def tick(max_steps: int = 12) -> dict[str, Any]:
    """Claim one due job and run bounded steps until it completes or must yield."""
    url, headers = _client()
    response = requests.post(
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
        steps = 0
        result: dict[str, Any] = {"status": "pending"}
        for _ in range(max(1, min(max_steps, MAX_STEPS))):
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
