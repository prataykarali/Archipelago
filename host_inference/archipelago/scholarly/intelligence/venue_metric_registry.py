"""Read and persist rights-tagged venue metrics in production Supabase."""

from __future__ import annotations

from datetime import date
import hashlib
import json
import math
import re
from typing import Any

import requests

from .inventory_enrichment import _cache_headers, _credentials

TABLE = "venue_metric_registry"
OPENALEX_MEAN = "Two-year mean citedness"
OPENALEX_RIGHTS = {"license": "CC0", "reference": "https://help.openalex.org/api/"}
MAX_REGISTRY_ROWS = 100
MAX_REGISTRY_SCAN = 800
ISSN_PATTERN = r"^(\d{4})-?(\d{3}[\dXx])$"


def _venue_id(details: dict[str, Any]) -> str:
    return str(details.get("short_id") or details.get("id") or "").rsplit("/", 1)[-1]


def upsert_openalex_venue_metrics(
    run: dict[str, Any], session: requests.Session | None = None,
) -> dict[str, Any]:
    """Store provider-observed two-year mean citedness with its source snapshot."""
    creds = _credentials()
    if not creds:
        raise RuntimeError("venue_registry_not_configured")
    rows: dict[str, dict[str, Any]] = {}
    for paper in run.get("papers") or []:
        venue = paper.get("venue_details") or {}
        source_id = _venue_id(venue)
        value = venue.get("openalex_2yr_mean_citedness")
        if (venue.get("provider") != "openalex" or not source_id.startswith("S")
                or isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0):
            continue
        retrieved = str(venue.get("retrieved_at") or run.get("retrieved_at") or "")
        if not retrieved[:4].isdigit():
            continue
        year = int(retrieved[:4])
        issns = venue.get("issn") or []
        observation = {
            "provider": "openalex", "source_id": source_id,
            "issn": str(issns[0]) if isinstance(issns, list) and issns else None,
            "issn_l": venue.get("issn_l"),
            "venue_name": str(venue.get("name") or source_id),
            "reporting_year": year, "subject_category": "",
            "metric_name": OPENALEX_MEAN, "metric_value": float(value),
            "source_url": str(venue.get("source_metadata_url") or f"https://openalex.org/{source_id}"),
            "dataset_version": f"openalex-source-profile-{year}",
            "retrieved_at": retrieved,
            "rights_metadata": OPENALEX_RIGHTS,
        }
        digest = json.dumps(observation, sort_keys=True, separators=(",", ":")).encode()
        observation["dataset_hash"] = hashlib.sha256(digest).hexdigest()
        rows[source_id] = observation
    if not rows:
        return {"status": "complete", "upserted": 0}
    url, key = creds
    response = (session or requests.Session()).post(
        f"{url}/rest/v1/{TABLE}",
        headers={**_cache_headers(key), "Prefer": "resolution=merge-duplicates,return=minimal"},
        params={"on_conflict": "provider,source_id,reporting_year,subject_category,metric_name"},
        json=list(rows.values())[:MAX_REGISTRY_ROWS], timeout=15,
    )
    response.raise_for_status()
    return {"status": "complete", "upserted": len(rows), "http_status": response.status_code}


def load_openalex_venue_metrics(
    run: dict[str, Any], session: requests.Session | None = None,
) -> dict[str, dict[str, Any]]:
    """Read the current run's source IDs and reporting year from Supabase."""
    creds = _credentials()
    if not creds:
        raise RuntimeError("venue_registry_not_configured")
    ids = list(dict.fromkeys(
        source_id for paper in run.get("papers") or []
        if re.fullmatch(r"S\d+", (source_id := _venue_id(paper.get("venue_details") or {})))
    ))
    if not ids:
        return {}
    year = str(run.get("retrieved_at") or "")[:4]
    if not year.isdigit():
        year = str(date.today().year)
    url, key = creds
    from .http_pool import pooled_session

    sess = session or pooled_session()
    out: dict[str, dict[str, Any]] = {}
    for start in range(0, len(ids), 50):
        chunk = ids[start : start + 50]
        response = sess.get(
            f"{url}/rest/v1/{TABLE}", headers=_cache_headers(key),
            params={"provider": "eq.openalex", "source_id": f"in.({','.join(chunk)})",
                    "reporting_year": f"eq.{year}", "metric_name": f"eq.{OPENALEX_MEAN}",
                    "select": "source_id,metric_value,source_url,dataset_version,dataset_hash,retrieved_at", "limit": MAX_REGISTRY_ROWS},
            timeout=10,
        )
        response.raise_for_status()
        for row in response.json():
            if isinstance(row, dict) and row.get("source_id"):
                out[str(row["source_id"])] = row
    return out


def normalize_issn(raw: object) -> str | None:
    """Return a canonical hyphenated ISSN when the provider supplied one."""
    match = re.match(ISSN_PATTERN, str(raw or "").strip())
    return f"{match.group(1)}-{match.group(2).upper()}" if match else None


def _run_issns(run: dict[str, Any]) -> list[str]:
    """Collect the ISSNs of every venue referenced by this saved run."""
    values: set[str] = set()
    for paper in run.get("papers") or []:
        venue = paper.get("venue_details") or {}
        for key in ("issn_l", "issn"):
            raw = venue.get(key)
            candidates = raw if isinstance(raw, list) else [raw]
            for candidate in candidates:
                issn = normalize_issn(candidate)
                if issn:
                    values.add(issn)
                    break
    return sorted(values)


def load_registry_venue_metrics(
    run: dict[str, Any], session: requests.Session | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Read every imported venue metric for this run's ISSNs from the registry.

    The registry is populated by ``scripts/import_venue_metrics.py``. Licensed
    sources (JCR, Scopus, SCImago, CWTS) only appear here after an authorized
    import, so a missing metric stays labelled instead of becoming a zero.
    """
    creds = _credentials()
    if not creds:
        raise RuntimeError("venue_registry_not_configured")
    issns = _run_issns(run)
    if not issns:
        return {}
    url, key = creds
    filters = ",".join(
        f"{column}.in.({','.join(issns)})" for column in ("issn_l", "issn")
    )
    response = (session or requests.Session()).get(
        f"{url}/rest/v1/{TABLE}",
        headers=_cache_headers(key),
        params={
            "or": f"({filters})",
            "select": (
                "provider,source_id,issn,issn_l,venue_name,reporting_year,"
                "subject_category,metric_name,metric_value,source_url,"
                "dataset_version,dataset_hash,retrieved_at"
            ),
            "order": "reporting_year.desc",
            "limit": MAX_REGISTRY_SCAN,
        },
        timeout=10,
    )
    response.raise_for_status()
    payload = response.json()
    registry: dict[str, dict[str, dict[str, Any]]] = {}
    for row in payload if isinstance(payload, list) else []:
        if not isinstance(row, dict) or not row.get("metric_name"):
            continue
        keys = {normalize_issn(row.get("issn")), normalize_issn(row.get("issn_l"))}
        for issn in keys - {None}:
            metrics = registry.setdefault(str(issn), {})
            # Rows arrive newest-first, so the first observation per metric wins.
            metrics.setdefault(str(row["metric_name"]), {**row, "issn_key": issn})
    return registry
