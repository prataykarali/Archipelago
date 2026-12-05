"""OAI-PMH 2.0 institutional repository harvester and institutional repo coordinator."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import os
import re
from typing import Any
import xml.etree.ElementTree as ET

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

OAI_NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/",
    "dc": "http://purl.org/dc/elements/1.1/",
}
TIMEOUT_SECONDS = 15
CACHE_TTL_SECONDS = 900.0
MAX_OAIPMH_RESULTS = 500
MAX_OAIPMH_PAGES = 5
DOI_IN_TEXT_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;\"'<>]+)", re.I)
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _extract_doi(identifiers: list[str]) -> str | None:
    for ident in identifiers:
        if match := DOI_IN_TEXT_RE.search(ident):
            return match.group(1).rstrip(".")
    return None


def _matches_query(query: str, title: str, abstract: str | None) -> bool:
    tokens = [tok.casefold() for tok in query.split() if len(tok) > 1]
    if not tokens:
        return True
    haystack = f"{title} {abstract or ''}".casefold()
    return any(tok in haystack for tok in tokens)


def search_oai_pmh(
    session: requests.Session,
    query: str,
    limit: int,
    *,
    repo_urls: list[str] | None = None,
) -> dict[str, Any]:
    """Harvest institutional/conference repositories via OAI-PMH 2.0 ListRecords."""
    configured = repo_urls or [
        url.strip() for url in os.getenv("ARCHIPELAGO_OAIPMH_REPOS", "").split(",") if url.strip()
    ]
    if not configured:
        return {
            "status": "not_configured",
            "http_status": None,
            "error": "no_oaipmh_repos_configured",
            "rate_limited": False,
            "pages_fetched": 0,
            "records": [],
        }

    target = max(1, min(limit, MAX_OAIPMH_RESULTS))
    is_real_session = isinstance(session, requests.Session)
    ttl = CACHE_TTL_SECONDS if is_real_session else 0.0
    retries = DEFAULT_MAX_RETRIES if is_real_session else 0
    client = reliability_client()

    records: list[dict[str, Any]] = []
    pages_fetched = 0
    last_sha: str | None = None
    last_body: bytes | None = None
    last_status: int | None = None

    for base_url in configured:
        if len(records) >= target:
            break
        resumption_token: str | None = None
        for page_idx in range(MAX_OAIPMH_PAGES):
            if len(records) >= target:
                break
            params: dict[str, Any] = (
                {"verb": "ListRecords", "resumptionToken": resumption_token}
                if resumption_token
                else {"verb": "ListRecords", "metadataPrefix": "oai_dc"}
            )
            resp, err = client.get(
                session,
                "oai_pmh",
                base_url,
                params=params,
                headers={"Accept": "application/xml, text/xml"},
                timeout=TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=retries,
                use_circuit_breaker=is_real_session,
            )
            if resp is None:
                if pages_fetched == 0:
                    return {
                        "status": "rate_limited" if err and "429" in err else "request_failed",
                        "http_status": None,
                        "error": err or "request_failed",
                        "rate_limited": bool(err and "429" in err),
                        "pages_fetched": 0,
                        "records": [],
                    }
                break
            last_status = getattr(resp, "status_code", HTTP_OK)
            last_body = getattr(resp, "content", b"")
            last_sha = hashlib.sha256(last_body).hexdigest()
            if last_status == HTTP_TOO_MANY_REQUESTS:
                break
            if last_status != HTTP_OK:
                break
            try:
                root = ET.fromstring(last_body)
            except ET.ParseError:
                break
            pages_fetched += 1
            for rec_el in root.findall(".//oai:ListRecords/oai:record", OAI_NS):
                header = rec_el.find("oai:header", OAI_NS)
                if header is not None and header.attrib.get("status") == "deleted":
                    continue
                dc_el = rec_el.find(".//oai_dc:dc", OAI_NS)
                if dc_el is None:
                    continue
                title = " ".join((dc_el.findtext("dc:title", "", OAI_NS) or "").split())
                if not title:
                    continue
                desc = (
                    " ".join((dc_el.findtext("dc:description", "", OAI_NS) or "").split()) or None
                )
                if not _matches_query(query, title, desc):
                    continue
                creators = [
                    PaperAuthor(name=el.text.strip())
                    for el in dc_el.findall("dc:creator", OAI_NS)
                    if el.text and el.text.strip()
                ]
                raw_ids = [
                    el.text.strip()
                    for el in dc_el.findall("dc:identifier", OAI_NS)
                    if el.text and el.text.strip()
                ]
                doi = _extract_doi(raw_ids)
                oai_id = (
                    header.findtext("oai:identifier", "", OAI_NS).strip()
                    if header is not None
                    else ""
                ) or None
                source_url = next((i for i in raw_ids if i.startswith("http")), None)
                pub_date = (dc_el.findtext("dc:date", "", OAI_NS) or "").strip() or None
                publisher = (dc_el.findtext("dc:publisher", "", OAI_NS) or "").strip() or None
                paper = PaperRecord(
                    title=title,
                    identifiers=PaperIdentifiers(doi=doi),
                    abstract=desc,
                    authors=creators,
                    venue=publisher,
                    publication_date=pub_date,
                    publication_type="report",
                    is_open_access=True if source_url else None,
                    oa_url=source_url,
                )
                records.append(
                    {
                        "source": "oai_pmh",
                        "paper": paper,
                        "provenance": ProvenancePointer(
                            source_type="oai_pmh",
                            artifact_sha256=last_sha,
                            source_record_id=oai_id or doi,
                            source_url=source_url,
                            fetched_at=_now_iso(),
                        ),
                        "citation_count": None,
                        "source_metadata": {
                            "oai_identifier": oai_id,
                            "repository_url": base_url,
                            "publisher": publisher,
                            "landing_page_url": source_url,
                        },
                    }
                )
                if len(records) >= target:
                    break
            tok_el = root.find(".//oai:ListRecords/oai:resumptionToken", OAI_NS)
            next_tok = (tok_el.text or "").strip() if tok_el is not None else ""
            if not next_tok or page_idx >= MAX_OAIPMH_PAGES - 1:
                break
            resumption_token = next_tok
    return {
        "status": "live" if records else "live_empty",
        "http_status": last_status,
        "raw_sha256": last_sha,
        "raw_body": last_body,
        "pages_fetched": pages_fetched,
        "records": records[:target],
    }
