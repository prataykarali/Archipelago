"""NCBI PubMed E-utilities client with retstart pagination and resilience."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import os
from typing import Any

import requests

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.resilient_http import (
    DEFAULT_MAX_RETRIES,
    reliability_client,
)

PUBMED_SEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_SUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
TIMEOUT_SECONDS = 15
CACHE_TTL_SECONDS = 900.0
MAX_PUBMED_RESULTS = 500
PUBMED_PAGE_SIZE = 100
DATE_PREFIX_LENGTH = 10
HTTP_TOO_MANY_REQUESTS = 429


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


def search_pubmed(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Query NCBI PubMed E-utilities with retstart pagination and reliability client."""
    target = max(1, min(limit, MAX_PUBMED_RESULTS))
    api_key = os.getenv("NCBI_API_KEY", "").strip()
    is_real_session = isinstance(session, requests.Session)
    ttl = CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    client = reliability_client()

    id_list: list[str] = []
    pages_fetched = 0
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None

    while len(id_list) < target:
        retstart = len(id_list)
        cur_max = min(target - retstart, PUBMED_PAGE_SIZE)
        params: dict[str, Any] = {
            "db": "pubmed",
            "term": query,
            "retmode": "json",
            "retmax": cur_max,
            "retstart": retstart,
        }
        if api_key:
            params["api_key"] = api_key
        s_resp, err = client.get(
            session,
            "pubmed",
            PUBMED_SEARCH_URL,
            params=params,
            timeout=TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if s_resp is None:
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
        last_status = s_resp.status_code
        last_body = s_resp.content
        last_sha = hashlib.sha256(s_resp.content).hexdigest()
        if s_resp.status_code == HTTP_TOO_MANY_REQUESTS:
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
        s_resp.raise_for_status()
        batch_ids = [
            str(pid) for pid in ((s_resp.json().get("esearchresult") or {}).get("idlist") or [])
        ]
        pages_fetched += 1
        if not batch_ids:
            break
        id_list.extend(batch_ids)
        if len(batch_ids) < cur_max:
            break

    id_list = id_list[:target]
    if not id_list:
        return {
            "status": "live_empty",
            "http_status": last_status,
            "raw_sha256": last_sha,
            "raw_body": last_body,
            "pages_fetched": pages_fetched,
            "records": [],
        }

    records: list[dict[str, Any]] = []
    for start in range(0, len(id_list), PUBMED_PAGE_SIZE):
        chunk_ids = id_list[start : start + PUBMED_PAGE_SIZE]
        sum_params: dict[str, Any] = {"db": "pubmed", "id": ",".join(chunk_ids), "retmode": "json"}
        if api_key:
            sum_params["api_key"] = api_key
        sum_resp, err = client.get(
            session,
            "pubmed",
            PUBMED_SUMMARY_URL,
            params=sum_params,
            timeout=TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real_session,
        )
        if sum_resp is None:
            if not records:
                is_rl = bool(err and "429" in err)
                return {
                    "status": "rate_limited" if is_rl else "request_failed",
                    "http_status": None,
                    "error": err or "request_failed",
                    "rate_limited": is_rl,
                    "pages_fetched": pages_fetched,
                    "records": [],
                }
            break
        last_status = sum_resp.status_code
        last_body = sum_resp.content
        last_sha = hashlib.sha256(sum_resp.content).hexdigest()
        if sum_resp.status_code == HTTP_TOO_MANY_REQUESTS:
            if not records:
                return {
                    "status": "rate_limited",
                    "http_status": HTTP_TOO_MANY_REQUESTS,
                    "error": "http_429",
                    "rate_limited": True,
                    "raw_sha256": last_sha,
                    "raw_body": last_body,
                    "pages_fetched": pages_fetched,
                    "records": [],
                }
            break
        sum_resp.raise_for_status()
        result_map = sum_resp.json().get("result") or {}
        for pmid in chunk_ids:
            item = result_map.get(str(pmid))
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip().rstrip(".")
            if not title:
                continue
            doi = next(
                (
                    str(aid.get("value")).strip()
                    for aid in (item.get("articleids") or [])
                    if isinstance(aid, dict) and aid.get("idtype") == "doi" and aid.get("value")
                ),
                None,
            )
            authors = [
                PaperAuthor(name=str(a.get("name")).strip())
                for a in (item.get("authors") or [])
                if isinstance(a, dict) and a.get("name")
            ]
            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            langs = item.get("lang") or []
            language = str(langs[0]).strip().lower() if isinstance(langs, list) and langs else "en"
            pubtypes = [str(pt).casefold() for pt in (item.get("pubtype") or []) if pt]
            is_preprint = any("preprint" in pt for pt in pubtypes)
            paper = PaperRecord(
                title=title,
                identifiers=PaperIdentifiers(doi=doi, pmid=str(pmid)),
                authors=authors,
                venue=str(item.get("fulljournalname") or item.get("source") or "").strip() or None,
                publication_date=str(item.get("pubdate") or "").strip()[:DATE_PREFIX_LENGTH]
                or None,
                publication_type="preprint" if is_preprint else "journal-article",
                language=language,
            )
            records.append(
                {
                    "source": "pubmed",
                    "paper": paper,
                    "provenance": _prov("pubmed", str(pmid), url, last_sha),
                    "citation_count": None,
                    "source_metadata": {
                        "pmid": str(pmid),
                        "volume": str(item.get("volume") or "").strip() or None,
                        "issue": str(item.get("issue") or "").strip() or None,
                        "pages": str(item.get("pages") or "").strip() or None,
                        "retraction_status": (
                            True
                            if any("retracted" in pt or "retraction" in pt for pt in pubtypes)
                            else None
                        ),
                        "correction_status": (
                            True if any("erratum" in pt for pt in pubtypes) else None
                        ),
                        "landing_page_url": url,
                    },
                }
            )
    return {
        "status": "live" if records else "live_empty",
        "http_status": last_status,
        "raw_sha256": last_sha,
        "raw_body": last_body,
        "pages_fetched": pages_fetched,
        "records": records[:target],
    }
