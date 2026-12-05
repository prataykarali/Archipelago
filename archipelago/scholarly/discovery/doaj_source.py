"""DOAJ (Directory of Open Access Journals) article and journal metadata client."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import re
from typing import Any
import urllib.parse

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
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

DOAJ_ARTICLES_URL = "https://doaj.org/api/search/articles/{query}"
DOAJ_JOURNALS_URL = "https://doaj.org/api/search/journals/issn:{issn}"
DOAJ_TIMEOUT_SECONDS = 15
DOAJ_CACHE_TTL_SECONDS = 900.0
DOAJ_JOURNAL_TTL_SECONDS = 3600.0
DOAJ_PAGE_SIZE = 100
MAX_DOAJ_RESULTS = 500
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429
ISSN_RE = re.compile(r"^(\d{4})-?(\d{3}[\dX])$", re.I)


def normalize_issn(raw: str | None) -> str | None:
    """Normalize an ISSN or eISSN to canonical XXXX-XXXX format."""
    if not raw:
        return None
    cleaned = raw.strip().upper()
    match = ISSN_RE.fullmatch(cleaned)
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _extract_pages(bib: dict[str, Any]) -> str | None:
    start = str(bib.get("start_page") or "").strip()
    end = str(bib.get("end_page") or "").strip()
    if start and end:
        return f"{start}-{end}"
    return start or end or None


def _parse_doaj_article(item: dict[str, Any], raw_sha256: str) -> dict[str, Any] | None:
    bib = item.get("bibjson") or {}
    title = str(bib.get("title") or "").strip()
    if not title:
        return None
    doi: str | None = None
    issns: list[str] = []
    for ident in bib.get("identifier") or []:
        if not isinstance(ident, dict):
            continue
        itype = str(ident.get("type") or "").lower()
        ival = str(ident.get("id") or "").strip()
        if itype == "doi" and ival and not doi:
            doi = ival
        elif (
            itype in {"pissn", "eissn", "issn"}
            and (norm := normalize_issn(ival))
            and norm not in issns
        ):
            issns.append(norm)

    journal = bib.get("journal") or {}
    for j_issn in journal.get("issns") or []:
        if (norm := normalize_issn(str(j_issn))) and norm not in issns:
            issns.append(norm)

    authors = [
        PaperAuthor(
            name=str(a.get("name")).strip(),
            institutions=[str(a.get("affiliation")).strip()] if a.get("affiliation") else [],
        )
        for a in (bib.get("author") or [])
        if isinstance(a, dict) and a.get("name")
    ]
    links = bib.get("link") or []
    fulltext_url = next(
        (
            str(lk.get("url")).strip()
            for lk in links
            if isinstance(lk, dict)
            and str(lk.get("type") or "").lower() == "fulltext"
            and lk.get("url")
        ),
        None,
    )
    licenses = bib.get("license") or []
    license_str = (
        str((licenses[0] or {}).get("url") or (licenses[0] or {}).get("type") or "").strip()
        if licenses and isinstance(licenses[0], dict)
        else None
    )
    year = str(bib.get("year") or "").strip() or None
    month = str(bib.get("month") or "").strip()
    pub_date = f"{year}-{month.zfill(2)}-01" if year and month.isdigit() else year
    rec_id = str(item.get("id") or doi or "").strip() or None
    source_url = fulltext_url or (f"https://doi.org/{doi}" if doi else None)
    keywords = [str(kw).strip() for kw in (bib.get("keywords") or []) if str(kw).strip()]
    subjects = [
        str(s.get("term")).strip()
        for s in (bib.get("subject") or [])
        if isinstance(s, dict) and s.get("term")
    ]
    paper = PaperRecord(
        title=title,
        identifiers=PaperIdentifiers(doi=doi),
        abstract=str(bib.get("abstract") or "").strip() or None,
        authors=authors,
        venue=str(journal.get("title") or "").strip() or None,
        publication_date=pub_date,
        publication_type="journal-article",
        is_open_access=True,
        oa_url=fulltext_url or source_url,
        license=license_str or None,
    )
    return {
        "source": "doaj",
        "paper": paper,
        "provenance": ProvenancePointer(
            source_type="doaj",
            artifact_sha256=raw_sha256,
            source_record_id=rec_id,
            source_url=source_url,
            fetched_at=_now_iso(),
        ),
        "citation_count": None,
        "pdf_url": fulltext_url
        if (fulltext_url and fulltext_url.lower().endswith(".pdf"))
        else None,
        "source_metadata": {
            "publisher": str(journal.get("publisher") or "").strip() or None,
            "venue_issn": issns,
            "venue_is_oa": True,
            "venue_type": "journal",
            "volume": str(journal.get("volume") or "").strip() or None,
            "issue": str(journal.get("number") or "").strip() or None,
            "pages": _extract_pages(bib),
            "oa_status": "gold",
            "keywords": keywords,
            "topics": subjects or keywords,
            "peer_review_status": "peer_reviewed",
            "landing_page_url": source_url,
        },
    }


def search_doaj_articles(session: requests.Session, query: str, limit: int) -> dict[str, Any]:
    """Search DOAJ open-access articles API with pagination and resilience."""
    target = max(1, min(limit, MAX_DOAJ_RESULTS))
    is_real_session = isinstance(session, requests.Session)
    ttl = DOAJ_CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    client = reliability_client()
    encoded_q = urllib.parse.quote(query.strip(), safe="")
    url = DOAJ_ARTICLES_URL.format(query=encoded_q)

    records: list[dict[str, Any]] = []
    pages_fetched = 0
    page = 1
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None

    while len(records) < target:
        cur_size = min(target - len(records), DOAJ_PAGE_SIZE)
        resp, err = client.get(
            session,
            "doaj",
            url,
            params={"page": page, "pageSize": cur_size},
            headers={"Accept": "application/json"},
            timeout=DOAJ_TIMEOUT_SECONDS,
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
        last_status = getattr(resp, "status_code", HTTP_OK)
        last_body = getattr(resp, "content", b"")
        last_sha = hashlib.sha256(last_body).hexdigest()
        if last_status == HTTP_TOO_MANY_REQUESTS:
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
        if last_status != HTTP_OK:
            if pages_fetched == 0:
                return {
                    "status": "http_error",
                    "http_status": last_status,
                    "error": f"HTTP {last_status}",
                    "rate_limited": False,
                    "raw_sha256": last_sha,
                    "raw_body": last_body,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        payload = resp.json()
        items = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            if pages_fetched == 0:
                return {
                    "status": "parse_failed",
                    "http_status": last_status,
                    "error": "invalid_json_structure",
                    "rate_limited": False,
                    "raw_sha256": last_sha,
                    "raw_body": last_body,
                    "pages_fetched": 0,
                    "records": [],
                }
            break
        pages_fetched += 1
        if not items:
            break
        for item in items:
            if isinstance(item, dict) and (parsed := _parse_doaj_article(item, last_sha)):
                records.append(parsed)
        if len(items) < cur_size:
            break
        page += 1
    return {
        "status": "live" if records else "live_empty",
        "http_status": last_status,
        "raw_sha256": last_sha,
        "raw_body": last_body,
        "pages_fetched": pages_fetched,
        "records": records[:target],
    }


def lookup_doaj_journal(session: requests.Session, issn: str) -> dict[str, Any]:
    """Verify DOAJ journal indexing, OA model, APC, and peer-review policy by ISSN."""
    norm = normalize_issn(issn)
    if not norm:
        return {
            "provider": "doaj",
            "in_doaj": None,
            "field_status": FieldStatus.NOT_APPLICABLE.value,
            "error": "invalid_issn",
        }
    is_real_session = isinstance(session, requests.Session)
    ttl = DOAJ_JOURNAL_TTL_SECONDS if is_real_session else 0.0
    retries = 1 if is_real_session else 0
    url = DOAJ_JOURNALS_URL.format(issn=norm)
    resp, err = reliability_client().get(
        session,
        "doaj",
        url,
        headers={"Accept": "application/json"},
        timeout=DOAJ_TIMEOUT_SECONDS,
        ttl_seconds=ttl,
        max_retries=retries,
        use_circuit_breaker=is_real_session,
    )
    if resp is None:
        is_rl = bool(err and "429" in err)
        return {
            "provider": "doaj",
            "issn": norm,
            "in_doaj": None,
            "field_status": (
                FieldStatus.RATE_LIMITED.value if is_rl else FieldStatus.FETCH_FAILED.value
            ),
            "error": err or "request_failed",
        }
    status_code = getattr(resp, "status_code", HTTP_OK)
    if status_code == HTTP_TOO_MANY_REQUESTS:
        return {
            "provider": "doaj",
            "issn": norm,
            "in_doaj": None,
            "field_status": FieldStatus.RATE_LIMITED.value,
        }
    if status_code != HTTP_OK:
        return {
            "provider": "doaj",
            "issn": norm,
            "in_doaj": None,
            "field_status": FieldStatus.FETCH_FAILED.value,
        }
    payload = resp.json()
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list) or not results:
        return {
            "provider": "doaj",
            "issn": norm,
            "in_doaj": False,
            "field_status": FieldStatus.VERIFIED.value,
            "source_url": url,
        }
    bib = (results[0] or {}).get("bibjson") or {}
    apc = bib.get("apc") or {}
    review = (bib.get("editorial") or {}).get("review_process") or []
    licenses = bib.get("license") or []
    return {
        "provider": "doaj",
        "issn": norm,
        "in_doaj": True,
        "journal_title": bib.get("title"),
        "publisher": (bib.get("publisher") or {}).get("name"),
        "eissn": bib.get("eissn"),
        "pissn": bib.get("pissn"),
        "oa_model": "gold_oa",
        "has_apc": apc.get("has_apc"),
        "peer_review_policy": ", ".join(str(r) for r in review if r) or None,
        "license": (
            (licenses[0] or {}).get("type") if licenses and isinstance(licenses[0], dict) else None
        ),
        "oa_start_year": (bib.get("oa_start") or None),
        "field_status": FieldStatus.VERIFIED.value,
        "source_url": url,
    }
