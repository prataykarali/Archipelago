"""Venue metadata enrichment with strict separation of OA, SCImago, CORE, and licensed metrics."""

from __future__ import annotations

from datetime import UTC, datetime
import re
from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.doaj_source import lookup_doaj_journal
from archipelago.scholarly.discovery.venue_catalogs import (
    fetch_clarivate_journal_metrics,
    fetch_scopus_venue_metrics,
    lookup_core_conference_rank,
    lookup_scimago_catalog,
)
from archipelago.scholarly.intelligence.enrichment_http import (
    _VENUE_CACHE,
    _get_json_with_retry,
)

SOURCE_ID = re.compile(r"^(?:https://openalex\.org/)?(S\d+)$")
BATCH_SIZE = 50
MAX_VENUE_COUNTS_BY_YEAR = 10
MAX_VENUE_TOPICS = 8


def classify_venue_category(name: str | None, venue_type: str | None = None) -> str:
    """Strictly distinguish peer-reviewed venues, workshops, preprint repositories, and institutional listings."""
    low_name = (name or "").casefold()
    low_type = (venue_type or "").casefold()
    if low_type == "repository" or any(
        repo in low_name
        for repo in ("arxiv", "biorxiv", "medrxiv", "ssrn", "preprint", "zenodo", "osf")
    ):
        return "preprint_repository"
    if "workshop" in low_name or low_type == "workshop":
        return "workshop"
    if "google research" in low_name or low_type == "institution":
        return "institutional_listing"
    if low_type == "journal":
        return "peer_reviewed_journal"
    if low_type == "conference" or any(
        tok in low_name for tok in ("conference", "proceedings", "symposium")
    ):
        return "peer_reviewed_conference"
    return "unknown"


def _enrich_external_venue_catalogs(
    record: dict[str, Any],
    session: requests.Session,
    *,
    is_real_session: bool,
) -> None:
    issns = [str(i) for i in (record.get("issn") or []) if i]
    if record.get("issn_l") and record["issn_l"] not in issns:
        issns.append(str(record["issn_l"]))

    if issns and is_real_session:
        doaj = lookup_doaj_journal(session, issns[0])
        if doaj.get("field_status") == FieldStatus.VERIFIED.value:
            record["doaj_verified"] = doaj.get("in_doaj")
            if doaj.get("in_doaj"):
                record["is_in_doaj"] = True
                record["oa_model"] = doaj.get("oa_model")
                record["peer_review_policy"] = doaj.get("peer_review_policy")

    scimago = lookup_scimago_catalog(issns)
    if scimago.get("sjr") is not None:
        record["sjr"] = scimago["sjr"]
        record["sjr_quartile"] = scimago.get("sjr_quartile")
        record["sjr_category"] = scimago.get("sjr_category")
        record["sjr_year"] = scimago.get("sjr_year")
        record["sjr_provider"] = "scimago"
    else:
        record["sjr_status"] = scimago.get("field_status", FieldStatus.LICENSE_RESTRICTED.value)

    if record.get("venue_category") in {"peer_reviewed_conference", "workshop"}:
        core = lookup_core_conference_rank(record.get("name"))
        if core.get("core_rank"):
            record["core_rank"] = core["core_rank"]
            record["core_year"] = core.get("core_year")
            record["core_rank_status"] = FieldStatus.VERIFIED.value
        else:
            record["core_rank_status"] = core.get("field_status", FieldStatus.NOT_REPORTED.value)

    if issns:
        scopus = fetch_scopus_venue_metrics(session, issns[0])
        if scopus.get("citescore") is not None:
            record["citescore"] = scopus["citescore"]
            record["snip"] = scopus.get("snip")
            record["scopus_indexed"] = scopus.get("scopus_indexed")
            record["citescore_status"] = FieldStatus.VERIFIED.value
        else:
            record["citescore_status"] = scopus.get(
                "field_status", FieldStatus.LICENSE_RESTRICTED.value
            )

        clarivate = fetch_clarivate_journal_metrics(session, issns[0])
        if clarivate.get("official_jif") is not None:
            record["impact_factor"] = clarivate["official_jif"]
            record["five_year_jif"] = clarivate.get("five_year_jif")
            record["jcr_quartile"] = clarivate.get("jcr_quartile")
            record["jcr_category"] = clarivate.get("jcr_category")
            record["jcr_year"] = clarivate.get("jcr_year")
            record["wos_indexed"] = clarivate.get("wos_indexed")
            record["jif_status"] = FieldStatus.VERIFIED.value
            record["licensed_metrics_status"] = FieldStatus.VERIFIED.value
        else:
            record["jif_status"] = clarivate.get(
                "field_status", FieldStatus.LICENSE_RESTRICTED.value
            )


def enrich_venues(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
) -> dict[str, dict[str, Any]]:
    """Batch-enrich OpenAlex source/venue records without conflating licensed metrics."""
    client = session or requests.Session()
    is_real_session = isinstance(client, requests.Session)
    by_id: dict[str, dict[str, Any]] = {}
    to_fetch: list[str] = []
    for paper in papers:
        vid = (paper.get("source_metadata") or {}).get("venue_id")
        match = SOURCE_ID.fullmatch(vid) if isinstance(vid, str) else None
        if not match:
            continue
        sid = match.group(1)
        cached = _VENUE_CACHE.get(sid)
        if cached is not None:
            by_id[sid] = cached
        elif sid not in to_fetch:
            to_fetch.append(sid)

    for start in range(0, len(to_fetch), BATCH_SIZE):
        chunk = to_fetch[start : start + BATCH_SIZE]
        observed_at = datetime.now(UTC).isoformat()
        data, _err = _get_json_with_retry(
            client,
            "https://api.openalex.org/sources",
            params={"filter": f"openalex_id:{'|'.join(chunk)}", "per-page": len(chunk)},
        )
        if not data or not isinstance(data.get("results"), list):
            continue
        for item in data["results"]:
            sid = str(item.get("id") or "").rsplit("/", 1)[-1]
            if not sid:
                continue
            stats = item.get("summary_stats") or {}
            record: dict[str, Any] = {
                "id": f"https://openalex.org/{sid}",
                "short_id": sid,
                "name": item.get("display_name"),
                "alternate_titles": item.get("alternate_titles") or [],
                "type": item.get("type"),
                "venue_category": classify_venue_category(
                    item.get("display_name"), item.get("type")
                ),
                "publisher": item.get("host_organization_name"),
                "issn": item.get("issn") or [],
                "issn_l": item.get("issn_l"),
                "url": item.get("homepage_url"),
                "source_metadata_url": f"https://openalex.org/{sid}",
                "open_access": item.get("is_oa"),
                "is_in_doaj": item.get("is_in_doaj"),
                "works_count": item.get("works_count"),
                "cited_by_count": item.get("cited_by_count"),
                "h_index": stats.get("h_index"),
                "i10_index": stats.get("i10_index"),
                "openalex_2yr_mean_citedness": stats.get("2yr_mean_citedness"),
                "counts_by_year": (item.get("counts_by_year") or [])[:MAX_VENUE_COUNTS_BY_YEAR],
                "topics": [
                    t.get("display_name") for t in item.get("topics") or [] if t.get("display_name")
                ][:MAX_VENUE_TOPICS],
                "provider": "openalex",
                "retrieved_at": observed_at,
                "impact_factor": None,
                "five_year_jif": None,
                "citescore": None,
                "sjr": None,
                "snip": None,
                "jcr_quartile": None,
                "sjr_quartile": None,
                "core_rank": None,
                "licensed_metrics_status": FieldStatus.LICENSE_RESTRICTED.value,
            }
            _enrich_external_venue_catalogs(record, client, is_real_session=is_real_session)
            _VENUE_CACHE.set(sid, record)
            by_id[sid] = record
    return by_id


def venue_observation(
    paper: dict[str, Any],
    retrieved_at: str,
    enriched_venues: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Retain provider-supplied venue facts and mark licensed metrics explicitly restricted."""
    metadata = paper.get("source_metadata") or {}
    name = paper.get("venue")
    if not name:
        return None
    venue_id = metadata.get("venue_id")
    short = venue_id.rsplit("/", 1)[-1] if isinstance(venue_id, str) else None
    if short and enriched_venues and short in enriched_venues:
        rec = dict(enriched_venues[short])
        if not rec.get("publisher") and metadata.get("publisher"):
            rec["publisher"] = metadata["publisher"]
        if not rec.get("issn") and metadata.get("venue_issn"):
            rec["issn"] = metadata["venue_issn"]
        if metadata.get("venue_provider") and metadata["venue_provider"] != rec.get("provider"):
            rec["contributing_venue_providers"] = sorted(
                {p for p in (rec.get("provider"), metadata.get("venue_provider")) if p}
            )
        return rec
    provider = (
        "openalex"
        if venue_id
        else (
            metadata.get("venue_provider") or paper.get("source") or paper.get("citation_provider")
        )
    )
    vtype = metadata.get("venue_type")
    issns = metadata.get("venue_issn") or (
        [metadata["venue_issn_l"]] if metadata.get("venue_issn_l") else []
    )
    scimago = lookup_scimago_catalog([str(i) for i in issns if i]) if issns else {}
    return {
        "id": venue_id,
        "name": name,
        "type": vtype,
        "venue_category": classify_venue_category(name, vtype),
        "publisher": metadata.get("publisher"),
        "issn": metadata.get("venue_issn"),
        "issn_l": metadata.get("venue_issn_l"),
        "url": metadata.get("venue_url"),
        "source_metadata_url": (
            venue_id if isinstance(venue_id, str) and venue_id.startswith("http") else None
        ),
        "open_access": metadata.get("venue_is_oa"),
        "provider": provider,
        "retrieved_at": retrieved_at,
        "impact_factor": None,
        "five_year_jif": None,
        "citescore": None,
        "sjr": scimago.get("sjr"),
        "sjr_quartile": scimago.get("sjr_quartile"),
        "jcr_quartile": None,
        "core_rank": None,
        "licensed_metrics_status": FieldStatus.LICENSE_RESTRICTED.value,
    }
