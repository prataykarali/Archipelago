"""Service-role queue for browser-independent bibliometric inventory work."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import os
from typing import Any

import requests

from .inventory_enrichment import (
    advance_inventory, advance_opencitations, advance_semantic_scholar,
)
from .storage import hosted_store

TABLE = "bibliometric_enrichment_jobs"


def _client() -> tuple[str, dict[str, str]]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY", "").strip()
           or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip())
    if not url or not key or key == "[SENSITIVE]":
        raise RuntimeError("enrichment_queue_not_configured")
    return url, {"apikey": key, "Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"}


def enqueue(run_id: str, owner_id: str) -> None:
    """Idempotently register a saved run for subsequent cron processing."""
    url, headers = _client()
    response = requests.post(
        f"{url}/rest/v1/{TABLE}", params={"on_conflict": "job_key"},
        headers={**headers, "Prefer": "resolution=ignore-duplicates,return=minimal"},
        json={"job_key": f"inventory:{run_id}", "run_id": run_id,
              "owner_id": owner_id}, timeout=10,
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


def tick(max_steps: int = 8) -> dict[str, Any]:
    """Atomically claim one run and make bounded, resumable progress."""
    url, headers = _client()
    response = requests.post(
        f"{url}/rest/v1/rpc/claim_bibliometric_enrichment_job",
        headers=headers, json={}, timeout=10,
    )
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or not rows:
        return {"status": "idle", "steps": 0}
    job = rows[0]
    key = str(job["job_key"])
    try:
        run = hosted_store().get_run(str(job["run_id"]), str(job["owner_id"]))
        if not run:
            _update(key, status="FAILED", last_error="saved_run_missing", lease_until=None)
            return {"status": "failed", "error": "saved_run_missing"}
        result: dict[str, Any] = {}
        steps = 0
        for _ in range(max(1, min(max_steps, 12))):
            inventory = advance_inventory(run, max_pages=2)
            if inventory.get("status") == "complete":
                from .venue_metric_registry import upsert_openalex_venue_metrics
                registry_result = upsert_openalex_venue_metrics(run)
                oc_result = advance_opencitations(run, max_papers=3)
                result = (advance_semantic_scholar(run)
                          if oc_result.get("status") == "complete" else oc_result)
            else:
                result = inventory
            steps += 1
            if result.get("status") == "complete":
                _update(key, status="COMPLETE", lease_until=None, last_error=None)
                return {"status": "complete", "steps": steps, "inventory": inventory,
                        "paper_enrichment": result,
                        "venue_registry": registry_result if inventory.get("status") == "complete" else None}
            if result.get("status") in {"PROVIDER_UNAVAILABLE", "PARTIAL", "rate_limited", "provider_unavailable"}:
                break
        retry = min(60, 2 ** min(int(job.get("attempts") or 1), 6))
        _update(key, status="PENDING", lease_until=None,
                next_attempt_at=(datetime.now(UTC) + timedelta(minutes=retry)).isoformat(),
                last_error=(result.get("error") or result.get("status"))
                if result.get("status") in {"PROVIDER_UNAVAILABLE", "provider_unavailable", "rate_limited"} else None)
        return {"status": "pending", "steps": steps, "inventory": result,
                "retry_minutes": retry}
    except Exception as exc:
        retry = min(60, 2 ** min(int(job.get("attempts") or 1), 6))
        _update(key, status="PENDING", lease_until=None,
                next_attempt_at=(datetime.now(UTC) + timedelta(minutes=retry)).isoformat(),
                last_error=type(exc).__name__)
        raise
