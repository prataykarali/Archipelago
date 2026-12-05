"""Additional public scholarly APIs for hosted research discovery."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
import os
import re
from typing import Any
from xml.etree import ElementTree

import requests

from archipelago.scholarly.discovery.resilient_http import reliability_client

SOURCE_TIMEOUT_SECONDS = 10
DEFAULT_SOURCE_RESULTS = 50
MAX_SOURCE_RESULTS = 500
CACHE_TTL_SECONDS = 900.0
MAX_ABSTRACT_CHARS = 12000
MAX_TITLE_CHARS = 300
MAX_URL_CHARS = 500
MAX_ID_CHARS = 100
MAX_DATE_CHARS = 10
SPACE = re.compile(r"\s+")
ARXIV_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


def _plain(value: object, limit: int = MAX_ABSTRACT_CHARS) -> str:
    return SPACE.sub(" ", str(value or "")).strip()[:limit]


def _clamp_limit(limit: int) -> int:
    return min(max(1, limit), MAX_SOURCE_RESULTS)


def _record(
    *,
    provider: str,
    identifier: str,
    title: str,
    source_url: str,
    abstract: str,
    topic: str,
    user_id: str | None,
    published: str | None,
    doi: str = "",
    pdf_url: str | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, object] | None:
    if not title or not source_url.startswith("https://"):
        return None
    normalized = doi.lower().removeprefix("https://doi.org/") or identifier
    return {
        "record_key": sha256(f"paper:{normalized.lower()}".encode()).hexdigest(),
        "kind": "paper",
        "title": _plain(title, MAX_TITLE_CHARS),
        "source_url": source_url,
        "source_name": provider,
        "topic": topic,
        "content": _plain(abstract),
        "published_at": published,
        "metadata": {
            **(extra_metadata or {}),
            "doi": doi,
            "open_access_pdf": pdf_url,
            "has_abstract": bool(abstract),
            "source_timestamp": datetime.now(UTC).isoformat(),
        },
        "updated_by": user_id,
    }


def arxiv_papers(
    topic: str,
    user_id: str | None,
    limit: int = DEFAULT_SOURCE_RESULTS,
) -> list[dict[str, object]]:
    """Find engineering and science preprints through arXiv's Atom API."""
    response, err = reliability_client().get(
        requests.Session(),
        "arxiv",
        "https://export.arxiv.org/api/query",
        params={
            "search_query": f"all:{topic}",
            "start": 0,
            "max_results": _clamp_limit(limit),
            "sortBy": "relevance",
            "sortOrder": "descending",
        },
        headers={"User-Agent": "ArchipelagoResearch/1.0 (academic discovery)"},
        timeout=SOURCE_TIMEOUT_SECONDS,
        ttl_seconds=CACHE_TTL_SECONDS,
    )
    if response is None:
        raise requests.RequestException(err or "arxiv_request_failed")
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    records: list[dict[str, object]] = []
    for entry in root.findall("atom:entry", ARXIV_NS):
        identifier = _plain(
            entry.findtext("atom:id", default="", namespaces=ARXIV_NS), MAX_URL_CHARS
        )
        source_url = identifier.replace("http://", "https://", 1)
        pdf_url = next(
            (
                link.get("href", "").replace("http://", "https://", 1)
                for link in entry.findall("atom:link", ARXIV_NS)
                if link.get("type") == "application/pdf"
            ),
            None,
        )
        published = _plain(
            entry.findtext("atom:published", default="", namespaces=ARXIV_NS), MAX_DATE_CHARS
        )
        record = _record(
            provider="arXiv",
            identifier=source_url,
            source_url=source_url,
            title=entry.findtext("atom:title", default="", namespaces=ARXIV_NS),
            abstract=entry.findtext("atom:summary", default="", namespaces=ARXIV_NS),
            topic=topic,
            user_id=user_id,
            published=published or None,
            doi=_plain(
                entry.findtext("arxiv:doi", default="", namespaces=ARXIV_NS), MAX_TITLE_CHARS
            ),
            pdf_url=pdf_url,
            extra_metadata={
                "arxiv_id": source_url.rstrip("/").rsplit("/", 1)[-1],
                "authors": [
                    {"name": author.findtext("atom:name", default="", namespaces=ARXIV_NS)}
                    for author in entry.findall("atom:author", ARXIV_NS)
                ],
                "revision_dates": [
                    _plain(entry.findtext("atom:updated", default="", namespaces=ARXIV_NS))
                ],
            },
        )
        if record:
            records.append(record)
    return records


def europe_pmc_papers(
    topic: str,
    user_id: str | None,
    limit: int = DEFAULT_SOURCE_RESULTS,
) -> list[dict[str, object]]:
    """Find biomedical papers and open-access full-text links."""
    response, err = reliability_client().get(
        requests.Session(),
        "europe_pmc",
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        params={
            "query": topic,
            "format": "json",
            "pageSize": _clamp_limit(limit),
            "resultType": "core",
        },
        headers={"User-Agent": "ArchipelagoResearch/1.0 (academic discovery)"},
        timeout=SOURCE_TIMEOUT_SECONDS,
        ttl_seconds=CACHE_TTL_SECONDS,
    )
    if response is None:
        raise requests.RequestException(err or "europe_pmc_request_failed")
    response.raise_for_status()
    payload = response.json()
    items = payload.get("resultList", {}).get("result", [])
    if not isinstance(items, list):
        raise ValueError("Unexpected Europe PMC response")
    records: list[dict[str, object]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        doi = _plain(item.get("doi"), MAX_TITLE_CHARS)
        identifier = f"{item.get('source', 'MED')}/{item.get('id', '')}"
        source_url = (
            f"https://doi.org/{doi}" if doi else f"https://europepmc.org/article/{identifier}"
        )
        full_text = item.get("fullTextUrlList") or {}
        links = full_text.get("fullTextUrl", []) if isinstance(full_text, dict) else []
        pdf_url = next(
            (
                link.get("url")
                for link in links
                if isinstance(link, dict)
                and link.get("documentStyle") == "pdf"
                and link.get("availability") == "Open access"
            ),
            None,
        )
        record = _record(
            provider="Europe PMC",
            identifier=identifier,
            source_url=source_url,
            title=_plain(item.get("title"), MAX_TITLE_CHARS),
            abstract=_plain(item.get("abstractText")),
            topic=topic,
            user_id=user_id,
            published=_plain(item.get("firstPublicationDate"), MAX_DATE_CHARS) or None,
            doi=doi,
            pdf_url=pdf_url,
            extra_metadata={
                "authors": [{"name": _plain(item.get("authorString"))}]
                if item.get("authorString")
                else [],
                "venue": item.get("journalTitle"),
                "volume": item.get("journalVolume"),
                "issue": item.get("issue"),
                "pages": item.get("pageInfo"),
                "paper_type": item.get("pubType"),
                "citation_count": item.get("citedByCount"),
                "is_open_access": (
                    item.get("isOpenAccess") == "Y"
                    if item.get("isOpenAccess") in {"Y", "N"}
                    else None
                ),
            },
        )
        if record:
            records.append(record)
    return records


def semantic_scholar_papers(
    topic: str,
    user_id: str | None,
    limit: int = DEFAULT_SOURCE_RESULTS,
) -> list[dict[str, object]]:
    """Query Semantic Scholar when a server-side API key is configured."""
    key = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "").strip()
    if not key:
        return []
    response, err = reliability_client().get(
        requests.Session(),
        "semantic_scholar",
        "https://api.semanticscholar.org/graph/v1/paper/search",
        params={
            "query": topic,
            "limit": _clamp_limit(limit),
            "fields": (
                "title,abstract,year,externalIds,openAccessPdf,url,authors,"
                "citationCount,referenceCount,influentialCitationCount,publicationTypes,journal,isOpenAccess"
            ),
        },
        headers={"User-Agent": "ArchipelagoResearch/1.0", "x-api-key": key},
        timeout=SOURCE_TIMEOUT_SECONDS,
        ttl_seconds=CACHE_TTL_SECONDS,
    )
    if response is None:
        raise requests.RequestException(err or "semantic_scholar_request_failed")
    response.raise_for_status()
    payload = response.json()
    items = payload.get("data", [])
    if not isinstance(items, list):
        raise ValueError("Unexpected Semantic Scholar response")
    records: list[dict[str, object]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        ids: dict[str, Any] = item.get("externalIds") or {}
        doi = _plain(ids.get("DOI"), MAX_TITLE_CHARS)
        paper_id = _plain(item.get("paperId"), MAX_ID_CHARS)
        pdf = item.get("openAccessPdf") or {}
        raw_journal = item.get("journal")
        journal: dict[str, Any] = raw_journal if isinstance(raw_journal, dict) else {}
        record = _record(
            provider="Semantic Scholar",
            identifier=paper_id,
            source_url=f"https://doi.org/{doi}" if doi else _plain(item.get("url"), MAX_URL_CHARS),
            title=_plain(item.get("title"), MAX_TITLE_CHARS),
            abstract=_plain(item.get("abstract")),
            topic=topic,
            user_id=user_id,
            published=f"{item['year']}-01-01" if isinstance(item.get("year"), int) else None,
            doi=doi,
            pdf_url=pdf.get("url") if isinstance(pdf, dict) else None,
            extra_metadata={
                "authors": [
                    {"name": author.get("name"), "id": author.get("authorId")}
                    for author in item.get("authors") or []
                    if isinstance(author, dict)
                ],
                "citation_count": item.get("citationCount"),
                "reference_count": item.get("referenceCount"),
                "influential_citations": item.get("influentialCitationCount"),
                "venue": journal.get("name"),
                "volume": journal.get("volume"),
                "pages": journal.get("pages"),
                "paper_type": item.get("publicationTypes"),
                "is_open_access": item.get("isOpenAccess"),
            },
        )
        if record:
            records.append(record)
    return records
