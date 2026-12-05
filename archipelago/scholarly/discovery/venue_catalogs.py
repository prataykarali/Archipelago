"""Permitted SCImago, CORE rankings, and env-gated Scopus / Clarivate venue connectors."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.core_source import CORE_WORKS_URL, search_core_works
from archipelago.scholarly.discovery.doaj_source import normalize_issn
from archipelago.scholarly.discovery.resilient_http import reliability_client

SCOPUS_SERIAL_URL = "https://api.elsevier.com/content/serial/title/issn/{issn}"
CLARIVATE_JCR_URL = "https://api.clarivate.com/apis/wos-journals/v1/journals"

TIMEOUT_SECONDS = 15
VENUE_TTL_SECONDS = 3600.0
SNIFF_BYTES = 512
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403


def _load_catalog_rows(path_str: str) -> list[dict[str, Any]]:
    path = Path(path_str)
    if not path.is_file():
        return []
    if path.suffix.lower() == ".json":
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return [r for r in loaded if isinstance(r, dict)] if isinstance(loaded, list) else []
    sample = path.read_text(encoding="utf-8")[:SNIFF_BYTES]
    delim = ";" if path.suffix.lower() == ".csv" and ";" in sample else ","
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle, delimiter=delim)]


def lookup_scimago_catalog(
    issn_list: list[str],
    catalog_path: str | None = None,
) -> dict[str, Any]:
    """Lookup SCImago SJR and SJR quartile from a permitted catalog file by normalized ISSN."""
    path_str = (catalog_path or os.getenv("ARCHIPELAGO_SCIMAGO_CATALOG_PATH") or "").strip()
    if not path_str:
        return {
            "provider": "scimago",
            "sjr": None,
            "sjr_quartile": None,
            "sjr_category": None,
            "sjr_year": None,
            "field_status": FieldStatus.LICENSE_RESTRICTED.value,
        }
    targets = {norm for raw in issn_list if (norm := normalize_issn(raw))}
    if not targets:
        return {
            "provider": "scimago",
            "sjr": None,
            "sjr_quartile": None,
            "sjr_category": None,
            "sjr_year": None,
            "field_status": FieldStatus.NOT_APPLICABLE.value,
        }
    for row in _load_catalog_rows(path_str):
        raw_issns = str(row.get("Issn") or row.get("issn") or "")
        row_issns = {
            norm for tok in raw_issns.replace(";", ",").split(",") if (norm := normalize_issn(tok))
        }
        if not (targets & row_issns):
            continue
        raw_sjr = str(row.get("SJR") or row.get("sjr") or "").replace(",", ".").strip()
        try:
            sjr_val: float | None = float(raw_sjr) if raw_sjr else None
        except ValueError:
            sjr_val = None
        return {
            "provider": "scimago",
            "sjr": sjr_val,
            "sjr_quartile": (
                str(row.get("SJR Best Quartile") or row.get("quartile") or "").strip() or None
            ),
            "sjr_category": str(row.get("Categories") or row.get("category") or "").strip() or None,
            "sjr_year": row.get("Year") or row.get("year") or None,
            "field_status": FieldStatus.VERIFIED.value,
        }
    return {
        "provider": "scimago",
        "sjr": None,
        "sjr_quartile": None,
        "sjr_category": None,
        "sjr_year": None,
        "field_status": FieldStatus.NOT_REPORTED.value,
    }


def lookup_core_conference_rank(
    venue_name: str | None,
    year: int | None = None,
    catalog_path: str | None = None,
) -> dict[str, Any]:
    """Lookup CORE conference classification from a configured CORE rankings file."""
    path_str = (catalog_path or os.getenv("ARCHIPELAGO_CORE_RANKINGS_PATH") or "").strip()
    if not path_str:
        return {
            "provider": "core_rankings",
            "core_rank": None,
            "core_year": None,
            "field_status": FieldStatus.NOT_REPORTED.value,
        }
    needle = " ".join((venue_name or "").casefold().split())
    if not needle:
        return {
            "provider": "core_rankings",
            "core_rank": None,
            "core_year": None,
            "field_status": FieldStatus.NOT_APPLICABLE.value,
        }
    for row in _load_catalog_rows(path_str):
        acronym = str(row.get("Acronym") or row.get("acronym") or "").casefold().strip()
        title = " ".join(str(row.get("Title") or row.get("title") or "").casefold().split())
        if not (acronym and acronym in needle) and not (title and title == needle):
            continue
        row_year = row.get("Year") or row.get("year")
        if (
            year is not None
            and row_year is not None
            and str(row_year).isdigit()
            and int(str(row_year)) != year
        ):
            continue
        return {
            "provider": "core_rankings",
            "core_rank": str(row.get("Rank") or row.get("rank") or "").strip() or None,
            "core_year": int(str(row_year)) if str(row_year or "").isdigit() else None,
            "field_status": FieldStatus.VERIFIED.value,
        }
    return {
        "provider": "core_rankings",
        "core_rank": None,
        "core_year": None,
        "field_status": FieldStatus.NOT_REPORTED.value,
    }


def fetch_scopus_venue_metrics(session: requests.Session, issn: str) -> dict[str, Any]:
    """Fetch Scopus CiteScore/SNIP/SJR when ELSEVIER_API_KEY is configured; else LICENSE_RESTRICTED."""
    api_key = os.getenv("ELSEVIER_API_KEY", "").strip()
    norm = normalize_issn(issn)
    if not api_key:
        return {
            "provider": "scopus",
            "issn": norm,
            "citescore": None,
            "snip": None,
            "sjr": None,
            "scopus_indexed": None,
            "field_status": FieldStatus.LICENSE_RESTRICTED.value,
        }
    if norm is None:
        return {
            "provider": "scopus",
            "issn": None,
            "citescore": None,
            "snip": None,
            "sjr": None,
            "scopus_indexed": None,
            "field_status": FieldStatus.NOT_APPLICABLE.value,
        }
    headers = {"X-ELS-APIKey": api_key, "Accept": "application/json"}
    if inst_token := os.getenv("ELSEVIER_INST_TOKEN", "").strip():
        headers["X-ELS-Insttoken"] = inst_token
    is_real_session = isinstance(session, requests.Session)
    resp, _err = reliability_client().get(
        session,
        "scopus",
        SCOPUS_SERIAL_URL.format(issn=norm),
        headers=headers,
        timeout=TIMEOUT_SECONDS,
        ttl_seconds=VENUE_TTL_SECONDS if is_real_session else 0.0,
        max_retries=1 if is_real_session else 0,
        use_circuit_breaker=is_real_session,
    )
    if resp is None:
        return {
            "provider": "scopus",
            "issn": norm,
            "citescore": None,
            "snip": None,
            "sjr": None,
            "scopus_indexed": None,
            "field_status": FieldStatus.FETCH_FAILED.value,
        }
    status_code = getattr(resp, "status_code", HTTP_OK)
    if status_code in {HTTP_UNAUTHORIZED, HTTP_FORBIDDEN}:
        return {
            "provider": "scopus",
            "issn": norm,
            "citescore": None,
            "snip": None,
            "sjr": None,
            "scopus_indexed": None,
            "field_status": FieldStatus.LICENSE_RESTRICTED.value,
        }
    if status_code != HTTP_OK:
        return {
            "provider": "scopus",
            "issn": norm,
            "citescore": None,
            "snip": None,
            "sjr": None,
            "scopus_indexed": None,
            "field_status": FieldStatus.FETCH_FAILED.value,
        }
    entries = ((resp.json().get("serial-metadata-response") or {}).get("entry")) or []
    entry = entries[0] if entries and isinstance(entries[0], dict) else {}
    cs_info = entry.get("citeScoreYearInfoList") or {}
    snip_list = (entry.get("SNIPList") or {}).get("SNIP") or []
    sjr_list = (entry.get("SJRList") or {}).get("SJR") or []
    return {
        "provider": "scopus",
        "issn": norm,
        "citescore": cs_info.get("citeScoreCurrentMetric"),
        "citescore_year": cs_info.get("citeScoreCurrentMetricYear"),
        "snip": snip_list[0].get("$") if snip_list and isinstance(snip_list[0], dict) else None,
        "sjr": sjr_list[0].get("$") if sjr_list and isinstance(sjr_list[0], dict) else None,
        "scopus_indexed": bool(entry),
        "field_status": FieldStatus.VERIFIED.value if entry else FieldStatus.NOT_REPORTED.value,
    }


def fetch_clarivate_journal_metrics(session: requests.Session, issn: str) -> dict[str, Any]:
    """Fetch Clarivate JCR official JIF/JCR quartile when CLARIVATE_API_KEY is configured."""
    api_key = os.getenv("CLARIVATE_API_KEY", "").strip()
    norm = normalize_issn(issn)
    if not api_key:
        return {
            "provider": "clarivate_jcr",
            "issn": norm,
            "official_jif": None,
            "five_year_jif": None,
            "jcr_quartile": None,
            "wos_indexed": None,
            "field_status": FieldStatus.LICENSE_RESTRICTED.value,
        }
    if norm is None:
        return {
            "provider": "clarivate_jcr",
            "issn": None,
            "official_jif": None,
            "five_year_jif": None,
            "jcr_quartile": None,
            "wos_indexed": None,
            "field_status": FieldStatus.NOT_APPLICABLE.value,
        }
    is_real_session = isinstance(session, requests.Session)
    resp, _err = reliability_client().get(
        session,
        "clarivate",
        CLARIVATE_JCR_URL,
        params={"q": norm},
        headers={"X-ApiKey": api_key, "Accept": "application/json"},
        timeout=TIMEOUT_SECONDS,
        ttl_seconds=VENUE_TTL_SECONDS if is_real_session else 0.0,
        max_retries=1 if is_real_session else 0,
        use_circuit_breaker=is_real_session,
    )
    if resp is None:
        return {
            "provider": "clarivate_jcr",
            "issn": norm,
            "official_jif": None,
            "five_year_jif": None,
            "jcr_quartile": None,
            "wos_indexed": None,
            "field_status": FieldStatus.FETCH_FAILED.value,
        }
    status_code = getattr(resp, "status_code", HTTP_OK)
    if status_code in {HTTP_UNAUTHORIZED, HTTP_FORBIDDEN}:
        return {
            "provider": "clarivate_jcr",
            "issn": norm,
            "official_jif": None,
            "five_year_jif": None,
            "jcr_quartile": None,
            "wos_indexed": None,
            "field_status": FieldStatus.LICENSE_RESTRICTED.value,
        }
    if status_code != HTTP_OK:
        return {
            "provider": "clarivate_jcr",
            "issn": norm,
            "official_jif": None,
            "five_year_jif": None,
            "jcr_quartile": None,
            "wos_indexed": None,
            "field_status": FieldStatus.FETCH_FAILED.value,
        }
    hits = (resp.json().get("hits")) or []
    hit = hits[0] if hits and isinstance(hits[0], dict) else {}
    metrics = hit.get("metrics") or {}
    impact = metrics.get("impactMetrics") or {}
    ranks = hit.get("ranks") or {}
    jcr_cats = ranks.get("jif") or []
    return {
        "provider": "clarivate_jcr",
        "issn": norm,
        "official_jif": impact.get("jif"),
        "five_year_jif": impact.get("jif5Years"),
        "jcr_quartile": (
            jcr_cats[0].get("quartile") if jcr_cats and isinstance(jcr_cats[0], dict) else None
        ),
        "jcr_category": (
            jcr_cats[0].get("category") if jcr_cats and isinstance(jcr_cats[0], dict) else None
        ),
        "jcr_year": impact.get("jcrYear"),
        "wos_indexed": bool(hit),
        "field_status": FieldStatus.VERIFIED.value if hit else FieldStatus.NOT_REPORTED.value,
    }


__all__ = [
    "CLARIVATE_JCR_URL",
    "CORE_WORKS_URL",
    "SCOPUS_SERIAL_URL",
    "fetch_clarivate_journal_metrics",
    "fetch_scopus_venue_metrics",
    "lookup_core_conference_rank",
    "lookup_scimago_catalog",
    "search_core_works",
]
