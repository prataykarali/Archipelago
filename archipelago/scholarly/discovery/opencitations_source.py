"""OpenCitations citation count and citation edge client."""

from __future__ import annotations

from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.resilient_http import (
    DEFAULT_MAX_RETRIES,
    reliability_client,
)

OPENCITATIONS_COUNT_URL = "https://api.opencitations.net/index/v2/citation-count/doi:"
OPENCITATIONS_CITING_URL = "https://api.opencitations.net/index/v2/citations/doi:"
OPENCITATIONS_REFS_URL = "https://api.opencitations.net/index/v2/references/doi:"
OPENCITATIONS_TIMEOUT_SECONDS = 8
OPENCITATIONS_TTL_SECONDS = 900.0
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429


def fetch_opencitations_for_dois(
    session: requests.Session,
    dois: list[str],
    max_dois: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Fetch external OpenCitations citation counts for DOI-linked papers without hard caps."""
    out: dict[str, dict[str, Any]] = {}
    is_real_session = isinstance(session, requests.Session)
    ttl = OPENCITATIONS_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    seen: set[str] = set()
    targets: list[str] = []
    for raw in dois:
        clean = raw.strip().lower()
        if clean and clean not in seen:
            seen.add(clean)
            targets.append(clean)
    if max_dois is not None:
        targets = targets[: max(0, max_dois)]

    client = reliability_client()
    for clean in targets:
        resp, err = client.get(
            session,
            "opencitations",
            f"{OPENCITATIONS_COUNT_URL}{clean}",
            timeout=OPENCITATIONS_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if resp is None:
            is_rl = bool(err and "429" in err)
            out[clean] = {
                "provider": "opencitations",
                "count": None,
                "status": "rate_limited" if is_rl else "request_failed",
                "field_status": (
                    FieldStatus.RATE_LIMITED.value if is_rl else FieldStatus.FETCH_FAILED.value
                ),
            }
            if is_rl:
                break
            continue
        status_code = getattr(resp, "status_code", HTTP_OK)
        if status_code == HTTP_TOO_MANY_REQUESTS:
            out[clean] = {
                "provider": "opencitations",
                "count": None,
                "status": "rate_limited",
                "field_status": FieldStatus.RATE_LIMITED.value,
            }
            break
        if status_code != HTTP_OK:
            out[clean] = {
                "provider": "opencitations",
                "count": None,
                "status": "http_error",
                "field_status": FieldStatus.FETCH_FAILED.value,
            }
            continue
        try:
            payload = resp.json()
        except ValueError:
            out[clean] = {
                "provider": "opencitations",
                "count": None,
                "status": "parse_failed",
                "field_status": FieldStatus.FETCH_FAILED.value,
            }
            continue
        if isinstance(payload, list) and payload and payload[0].get("count") is not None:
            try:
                count = int(payload[0]["count"])
            except (TypeError, ValueError):
                count = None
            if count is not None and count >= 0:
                out[clean] = {
                    "provider": "opencitations",
                    "count": count,
                    "status": "live",
                    "field_status": FieldStatus.VERIFIED.value,
                }
                continue
        out[clean] = {
            "provider": "opencitations",
            "count": None,
            "status": FieldStatus.NOT_REPORTED.value,
            "field_status": FieldStatus.NOT_REPORTED.value,
        }
    return out


def fetch_opencitations_edges(
    session: requests.Session,
    doi: str,
    *,
    max_edges: int | None = None,
) -> dict[str, Any]:
    """Fetch incoming (citing) and outgoing (referenced) DOI edges from OpenCitations."""
    clean = doi.strip().lower()
    if not clean:
        return {
            "provider": "opencitations",
            "incoming": [],
            "outgoing": [],
            "field_status": FieldStatus.NOT_APPLICABLE.value,
        }
    is_real_session = isinstance(session, requests.Session)
    ttl = OPENCITATIONS_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    client = reliability_client()

    def _query(base_url: str, key: str) -> tuple[list[str], str]:
        resp, err = client.get(
            session,
            "opencitations",
            f"{base_url}{clean}",
            timeout=OPENCITATIONS_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if resp is None:
            return [], (
                FieldStatus.RATE_LIMITED.value
                if err and "429" in err
                else FieldStatus.FETCH_FAILED.value
            )
        status_code = getattr(resp, "status_code", HTTP_OK)
        if status_code == HTTP_TOO_MANY_REQUESTS:
            return [], FieldStatus.RATE_LIMITED.value
        if status_code != HTTP_OK:
            return [], FieldStatus.FETCH_FAILED.value
        try:
            payload = resp.json()
        except ValueError:
            return [], FieldStatus.FETCH_FAILED.value
        if not isinstance(payload, list) or not payload:
            return [], FieldStatus.NOT_REPORTED.value
        edges: list[str] = []
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            val = str(entry.get(key) or "").strip()
            if val:
                edges.append(val)
                if max_edges is not None and len(edges) >= max_edges:
                    break
        return edges, (FieldStatus.VERIFIED.value if edges else FieldStatus.NOT_REPORTED.value)

    incoming, in_status = _query(OPENCITATIONS_CITING_URL, "citing")
    outgoing, out_status = _query(OPENCITATIONS_REFS_URL, "cited")
    status = FieldStatus.VERIFIED.value if (incoming or outgoing) else in_status
    return {
        "provider": "opencitations",
        "incoming": incoming,
        "outgoing": outgoing,
        "incoming_status": in_status,
        "outgoing_status": out_status,
        "field_status": status,
    }
