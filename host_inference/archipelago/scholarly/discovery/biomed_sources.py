"""Tier C domain-specific scholarly providers: Europe PMC, ORCID (+ PubMed re-export)."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
from typing import Any

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.pubmed_source import (
    PUBMED_SEARCH_URL,
    PUBMED_SUMMARY_URL,
    search_pubmed,
)
from archipelago.scholarly.discovery.resilient_http import (
    DEFAULT_MAX_RETRIES,
    reliability_client,
)

TIMEOUT_SECONDS = 15
ORCID_TIMEOUT_SECONDS = 8
CACHE_TTL_SECONDS = 900.0
ORCID_TTL_SECONDS = 3600.0
MAX_BIOMED_RESULTS = 500
EPMC_PAGE_SIZE = 100
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429

EPMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
ORCID_PERSON_URL = "https://pub.orcid.org/v3.0/{orcid}/person"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _prov(source: str, rec_id: str | None, url: str | None, sha: str) -> ProvenancePointer:
    return ProvenancePointer(
        source_type=source,
        artifact_sha256=sha,
        source_record_id=rec_id,
        source_url=url,
        fetched_at=_now_iso(),
    )


def search_europe_pmc(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Query Europe PMC REST API with cursorMark pagination and reliability client."""
    target = max(1, min(limit, MAX_BIOMED_RESULTS))
    is_real_session = isinstance(session, requests.Session)
    ttl = CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    client = reliability_client()

    records: list[dict[str, Any]] = []
    pages_fetched = 0
    cursor_mark = "*"
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None

    while len(records) < target:
        cur_size = min(target - len(records), EPMC_PAGE_SIZE)
        resp, err = client.get(
            session,
            "europe_pmc",
            EPMC_URL,
            params={
                "query": query,
                "format": "json",
                "resultType": "core",
                "pageSize": cur_size,
                "cursorMark": cursor_mark,
            },
            headers={"Accept": "application/json"},
            timeout=TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if resp is None:
            if pages_fetched == 0:
                is_rl = bool(err and "429" in err)
                return {
                    "status": "rate_limited" if is_rl else "request_failed",
                    "http_status": None,
                    "error": err or "request_failed",
                    "rate_limited": is_rl,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        last_status = resp.status_code
        last_body = resp.content
        last_sha = hashlib.sha256(resp.content).hexdigest()
        if resp.status_code == HTTP_TOO_MANY_REQUESTS:
            if pages_fetched == 0:
                return {
                    "status": "rate_limited",
                    "http_status": HTTP_TOO_MANY_REQUESTS,
                    "error": "http_429",
                    "rate_limited": True,
                    "raw_sha256": last_sha,
                    "raw_body": last_body,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        resp.raise_for_status()
        payload = resp.json()
        items = (payload.get("resultList") or {}).get("result") or []
        pages_fetched += 1
        if not items:
            break
        for item in items:
            title = str(item.get("title") or "").strip().rstrip(".")
            if not title:
                continue
            pmid = str(item.get("pmid") or "").strip() or None
            pmcid = str(item.get("pmcid") or "").strip() or None
            doi = str(item.get("doi") or "").strip() or None
            authors = [
                PaperAuthor(
                    name=str(a.get("fullName")).strip(),
                    institutions=[str(a.get("affiliation")).strip()]
                    if a.get("affiliation")
                    else [],
                )
                for a in ((item.get("authorList") or {}).get("author") or [])
                if isinstance(a, dict) and a.get("fullName")
            ]
            full_urls = (item.get("fullTextUrlList") or {}).get("fullTextUrl") or []
            oa_url = next(
                (u.get("url") for u in full_urls if isinstance(u, dict) and u.get("url")), None
            )
            pdf_url = next(
                (
                    u.get("url")
                    for u in full_urls
                    if isinstance(u, dict)
                    and str(u.get("documentStyle") or "").lower() == "pdf"
                    and u.get("url")
                ),
                None,
            )
            url = oa_url or (f"https://europepmc.org/article/MED/{pmid}" if pmid else None)
            pub_type_raw = str(item.get("pubType") or "").casefold()
            pub_types = [
                str(pt).casefold()
                for pt in ((item.get("pubTypeList") or {}).get("pubType") or [])
                if pt
            ]
            combined_types = f"{pub_type_raw} {' '.join(pub_types)}"
            is_preprint = "preprint" in combined_types or (doi or "").startswith(
                ("10.21203/rs.", "10.1101/", "10.48550/arxiv.")
            )
            is_retracted = (
                True
                if ("retracted publication" in combined_types or "retraction of" in combined_types)
                else None
            )
            is_corrected = (
                True if ("erratum" in combined_types or "corrigendum" in combined_types) else None
            )
            grants = [
                {
                    "funder_name": g.get("agency"),
                    "award_id": g.get("grantId"),
                    "provider": "europe_pmc",
                }
                for g in ((item.get("grantsList") or {}).get("grant") or [])
                if isinstance(g, dict) and (g.get("agency") or g.get("grantId"))
            ]
            paper = PaperRecord(
                title=title,
                identifiers=PaperIdentifiers(doi=doi, pmid=pmid, pmcid=pmcid),
                abstract=str(item.get("abstractText") or "").strip() or None,
                authors=authors,
                venue=str(item.get("journalTitle") or "").strip() or None,
                publication_date=(
                    str(item.get("firstPublicationDate") or item.get("pubYear") or "").strip()
                    or None
                ),
                publication_type="preprint" if is_preprint else "journal-article",
                is_open_access=(str(item.get("isOpenAccess") or "").upper() == "Y"),
                oa_url=oa_url,
            )
            records.append(
                {
                    "source": "europe_pmc",
                    "paper": paper,
                    "provenance": _prov("europe_pmc", pmid or pmcid or doi, url, last_sha),
                    "citation_count": item.get("citedByCount"),
                    "pdf_url": pdf_url or oa_url,
                    "source_metadata": {
                        "pmid": pmid,
                        "pmcid": pmcid,
                        "volume": str(item.get("journalVolume") or "").strip() or None,
                        "issue": str(item.get("issue") or "").strip() or None,
                        "pages": str(item.get("pageInfo") or "").strip() or None,
                        "has_fulltext": item.get("hasPDF") == "Y" or item.get("inEPMC") == "Y",
                        "grants": grants,
                        "retraction_status": is_retracted,
                        "correction_status": is_corrected,
                        "landing_page_url": url,
                    },
                }
            )
        next_cursor = str(payload.get("nextCursorMark") or "").strip()
        if len(items) < cur_size or not next_cursor or next_cursor == cursor_mark:
            break
        cursor_mark = next_cursor
    return {
        "status": "live" if records else "live_empty",
        "http_status": last_status,
        "raw_sha256": last_sha,
        "raw_body": last_body,
        "pages_fetched": pages_fetched,
        "records": records[:target],
    }


def fetch_orcid_record(session: requests.Session, orcid_id: str) -> dict[str, Any] | None:
    """Fetch public ORCID person metadata for an already-verified ORCID identifier."""
    clean = orcid_id.strip().rsplit("/", 1)[-1]
    if not clean:
        return None
    is_real_session = isinstance(session, requests.Session)
    ttl = ORCID_TTL_SECONDS if is_real_session else 0.0
    retries = 1 if is_real_session else 0
    resp, _err = reliability_client().get(
        session,
        "orcid",
        ORCID_PERSON_URL.format(orcid=clean),
        headers={"Accept": "application/json"},
        timeout=ORCID_TIMEOUT_SECONDS,
        ttl_seconds=ttl,
        max_retries=retries,
        use_circuit_breaker=is_real_session,
    )
    if resp is None or getattr(resp, "status_code", None) != HTTP_OK:
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    name_obj = data.get("name") or {}
    given = ((name_obj.get("given-names") or {}).get("value") or "").strip()
    family = ((name_obj.get("family-name") or {}).get("value") or "").strip()
    return {
        "orcid": clean,
        "verified_name": f"{given} {family}".strip() or None,
        "source": "orcid_public_api",
    }


__all__ = [
    "EPMC_URL",
    "ORCID_PERSON_URL",
    "PUBMED_SEARCH_URL",
    "PUBMED_SUMMARY_URL",
    "fetch_orcid_record",
    "search_europe_pmc",
    "search_pubmed",
]
