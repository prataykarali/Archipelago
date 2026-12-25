"""Configurable daily provider request budgets with Supabase + local fallback.

Prevents runaway API usage or unexpected billing by reserving daily provider
budget before external enrichment requests. When a provider budget is
exhausted, enrichment pauses cleanly instead of making further calls.
"""

from __future__ import annotations

from datetime import UTC, datetime
import os
import threading
from typing import Any

import requests

from .http_pool import pooled_session

DEFAULT_PROVIDER_LIMITS: dict[str, int] = {
    "openalex": 2000,
    "semantic_scholar": 500,
    "opencitations": 500,
    "icite": 500,
    "europe_pmc": 500,
    "mendeley": 300,
    "altmetric": 200,
    "datacite": 500,
    "crossref": 1000,
}
DEFAULT_FALLBACK_LIMIT = 500
BUDGET_RPC = "reserve_bibliometric_budget"
BUDGET_TABLE = "bibliometric_provider_budgets"
BUDGET_TIMEOUT_SECONDS = 5

_LOCK = threading.Lock()
_LOCAL_USAGE: dict[tuple[str, str], int] = {}


def _today_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def provider_daily_limit(provider: str) -> int:
    """Read configurable hard daily request limit for a provider."""
    key = f"RESEARCH_DAILY_BUDGET_{provider.upper()}"
    raw = os.getenv(key, "").strip()
    if raw.isdigit():
        return int(raw)
    return DEFAULT_PROVIDER_LIMITS.get(provider.lower(), DEFAULT_FALLBACK_LIMIT)


def _supabase_creds() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (
        os.getenv("SUPABASE_SECRET_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    return (url, key) if url and key and key != "[SENSITIVE]" else None


def reserve_budget(
    provider: str,
    cost: int = 1,
    session: requests.Session | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Atomically reserve ``cost`` requests against today's provider budget."""
    norm = provider.strip().lower()
    limit = provider_daily_limit(norm)
    step = max(1, int(cost))
    if limit <= 0:
        return False, {"provider": norm, "used": 0, "limit": 0, "remaining": 0, "mode": "disabled"}

    creds = _supabase_creds()
    if creds and os.getenv("RESEARCH_BUDGET_LOCAL_ONLY") != "1":
        url, key = creds
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        try:
            resp = (session or pooled_session()).post(
                f"{url}/rest/v1/rpc/{BUDGET_RPC}",
                headers=headers,
                json={"p_provider": norm, "p_cost": step, "p_limit": limit},
                timeout=BUDGET_TIMEOUT_SECONDS,
            )
            if resp.ok:
                rows = resp.json()
                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    row = rows[0]
                    used = int(row.get("requests_used") or 0)
                    lim = int(row.get("daily_limit") or limit)
                    allowed = bool(row.get("allowed"))
                    return allowed, {
                        "provider": norm,
                        "used": used,
                        "limit": lim,
                        "remaining": max(0, lim - used),
                        "mode": "supabase",
                    }
        except (requests.RequestException, ValueError):
            pass

    today = _today_utc()
    with _LOCK:
        used = _LOCAL_USAGE.get((today, norm), 0)
        if used + step > limit:
            return False, {
                "provider": norm,
                "used": used,
                "limit": limit,
                "remaining": max(0, limit - used),
                "mode": "local",
            }
        used += step
        _LOCAL_USAGE[(today, norm)] = used
        return True, {
            "provider": norm,
            "used": used,
            "limit": limit,
            "remaining": max(0, limit - used),
            "mode": "local",
        }


def budget_snapshot(session: requests.Session | None = None) -> dict[str, dict[str, Any]]:
    """Return non-secret daily budget consumption per provider."""
    today = _today_utc()
    snapshot: dict[str, dict[str, Any]] = {}
    for prov in DEFAULT_PROVIDER_LIMITS:
        limit = provider_daily_limit(prov)
        with _LOCK:
            used = _LOCAL_USAGE.get((today, prov), 0)
        snapshot[prov] = {
            "used": used,
            "limit": limit,
            "remaining": max(0, limit - used),
            "exhausted": used >= limit,
        }
    creds = _supabase_creds()
    if creds and os.getenv("RESEARCH_BUDGET_LOCAL_ONLY") != "1":
        url, key = creds
        try:
            resp = (session or pooled_session()).get(
                f"{url}/rest/v1/{BUDGET_TABLE}",
                headers={"apikey": key, "Authorization": f"Bearer {key}"},
                params={"budget_date": f"eq.{today}", "select": "provider,requests_used,daily_limit"},
                timeout=BUDGET_TIMEOUT_SECONDS,
            )
            if resp.ok and isinstance(resp.json(), list):
                for row in resp.json():
                    prov = str(row.get("provider") or "").lower()
                    if not prov:
                        continue
                    used = int(row.get("requests_used") or 0)
                    lim = int(row.get("daily_limit") or provider_daily_limit(prov))
                    snapshot[prov] = {
                        "used": used,
                        "limit": lim,
                        "remaining": max(0, lim - used),
                        "exhausted": used >= lim,
                    }
        except (requests.RequestException, ValueError):
            pass
    return snapshot


def reset_local_budgets() -> None:
    """Reset in-memory budget counters (for unit tests)."""
    with _LOCK:
        _LOCAL_USAGE.clear()
