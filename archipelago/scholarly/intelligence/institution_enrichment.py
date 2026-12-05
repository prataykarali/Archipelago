"""OpenAlex batch institution enrichment for resolved author and paper affiliations."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
import re
from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.intelligence.enrichment_http import (
    _INSTITUTION_CACHE,
    _get_json_with_retry,
)

INSTITUTION_ID_RE = re.compile(r"^(?:https://openalex\.org/)?(I\d+)$")
BATCH_SIZE = 50
MAX_CONCEPTS = 8
MAX_YEARLY_OUTPUT = 10


def _short_inst_id(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    match = INSTITUTION_ID_RE.fullmatch(raw.strip())
    return match.group(1) if match else None


def _build_oa_institution_record(item: dict[str, Any], observed_at: str) -> dict[str, Any]:
    raw_id = str(item.get("id") or "")
    short_id = raw_id.rsplit("/", 1)[-1]
    stats = item.get("summary_stats") or {}
    domains = [
        t.get("display_name")
        for t in (item.get("topics") or item.get("x_concepts") or [])
        if isinstance(t, dict) and t.get("display_name")
    ][:MAX_CONCEPTS]
    yearly = [
        {
            "year": row.get("year"),
            "works_count": row.get("works_count"),
            "cited_by_count": row.get("cited_by_count"),
        }
        for row in (item.get("counts_by_year") or [])[:MAX_YEARLY_OUTPUT]
        if isinstance(row, dict) and isinstance(row.get("year"), int)
    ]
    assoc = [
        {
            "id": a.get("id"),
            "name": a.get("display_name"),
            "relationship": a.get("relationship"),
            "country_code": a.get("country_code"),
        }
        for a in (item.get("associated_institutions") or [])[:MAX_CONCEPTS]
        if isinstance(a, dict) and a.get("display_name")
    ]
    return {
        "institution_id": f"inst:{short_id}",
        "id": raw_id or f"https://openalex.org/{short_id}",
        "openalex_id": raw_id or f"https://openalex.org/{short_id}",
        "name": item.get("display_name"),
        "ror_id": item.get("ror"),
        "website_url": item.get("homepage_url"),
        "institution_type": item.get("type"),
        "country_code": item.get("country_code"),
        "research_domains": domains,
        "publication_count": item.get("works_count"),
        "citation_count": item.get("cited_by_count"),
        "institution_h_index": stats.get("h_index"),
        "yearly_output": yearly,
        "collaboration_networks": assoc,
        "field_status": FieldStatus.VERIFIED.value,
        "provider": "openalex",
        "retrieved_at": observed_at,
    }


def enrich_institutions(
    papers: Sequence[dict[str, Any]],
    author_obs: Sequence[Any] | None = None,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """Batch-enrich OpenAlex institutions in 50-ID chunks and preserve fallback records."""
    client = session or requests.Session()
    observed_at = datetime.now(UTC).isoformat()
    by_id: dict[str, dict[str, Any]] = {}
    to_fetch: list[str] = []
    name_fallbacks: dict[str, dict[str, Any]] = {}

    def _register_candidate(inst_obj: Any) -> None:
        if isinstance(inst_obj, str):
            name = inst_obj.strip()
            if name and name.casefold() not in name_fallbacks:
                name_fallbacks[name.casefold()] = {
                    "name": name,
                    "field_status": FieldStatus.PARTIAL_COVERAGE.value,
                    "provider": "paper_metadata",
                    "retrieved_at": observed_at,
                }
            return
        if not isinstance(inst_obj, dict):
            return
        sid = _short_inst_id(inst_obj.get("institution_id") or inst_obj.get("id"))
        if sid:
            cached = _INSTITUTION_CACHE.get(sid)
            if cached is not None:
                by_id[sid] = cached
            elif sid not in to_fetch:
                to_fetch.append(sid)
            return
        name = str(inst_obj.get("institution") or inst_obj.get("name") or "").strip()
        if name and name.casefold() not in name_fallbacks:
            name_fallbacks[name.casefold()] = {
                "name": name,
                "ror_id": inst_obj.get("ror"),
                "country_code": inst_obj.get("country_code"),
                "institution_type": inst_obj.get("type"),
                "field_status": FieldStatus.PARTIAL_COVERAGE.value,
                "provider": "paper_metadata",
                "retrieved_at": observed_at,
            }

    for paper in papers:
        for inst_list in paper.get("author_institutions") or []:
            for entry in inst_list if isinstance(inst_list, list) else []:
                _register_candidate(entry)
        for author in paper.get("authors") or []:
            if isinstance(author, dict):
                for inst in author.get("institutions") or []:
                    _register_candidate(inst)

    for obs in author_obs or []:
        if not isinstance(obs, dict):
            continue
        for aff in (obs.get("affiliations") or []) + (obs.get("current_affiliations") or []):
            _register_candidate(aff)

    for start in range(0, len(to_fetch), BATCH_SIZE):
        chunk = to_fetch[start : start + BATCH_SIZE]
        data, _err = _get_json_with_retry(
            client,
            "https://api.openalex.org/institutions",
            params={"filter": f"openalex_id:{'|'.join(chunk)}", "per-page": len(chunk)},
            provider="openalex",
        )
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            continue
        for item in data["results"]:
            if not isinstance(item, dict):
                continue
            sid = _short_inst_id(item.get("id"))
            if not sid:
                continue
            rec = _build_oa_institution_record(item, observed_at)
            _INSTITUTION_CACHE.set(sid, rec)
            by_id[sid] = rec

    resolved_names = {
        str(rec.get("name") or "").strip().casefold() for rec in by_id.values() if rec.get("name")
    }
    records = list(by_id.values())
    for key, fb in name_fallbacks.items():
        if key not in resolved_names:
            records.append(fb)
    return records
