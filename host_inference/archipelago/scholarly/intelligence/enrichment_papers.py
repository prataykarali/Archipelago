"""Uncapped Stage-2 cross-provider paper metadata enrichment."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import os
import threading
from typing import Any

import requests

from archipelago.scholarly.discovery.resilient_http import reliability_client
from archipelago.scholarly.intelligence.enrichment_http import (
    DEFAULT_TIMEOUT_SECONDS,
    PAPER_CACHE_TTL_SECONDS,
    _attach_provenance,
    _record_citation_obs,
    _safe_json,
)
from archipelago.scholarly.intelligence.enrichment_paper_extras import (
    enrich_secondary_repositories,
    has_provider_provenance,
)

BATCH_SIZE = 50
MAX_CROSSREF_REFS = 50
MAX_OPENALEX_TOPICS = 5
HTTP_NOT_FOUND = 404
HTTP_TOO_MANY_REQUESTS = 429
ENRICHMENT_PROVIDERS = (
    "openalex",
    "crossref",
    "semantic_scholar",
    "openaire",
    "arxiv",
    "datacite",
)


def _format_oa_pages(biblio: dict[str, Any]) -> str | None:
    first = str(biblio.get("first_page") or "").strip()
    last = str(biblio.get("last_page") or "").strip()
    if first and last:
        return f"{first}-{last}"
    return first or last or None


def _apply_openalex_work(p: dict[str, Any], item: dict[str, Any], now: str) -> None:
    oa_id = item.get("id")
    p.setdefault("identifiers", {})["openalex_id"] = p["identifiers"].get("openalex_id") or oa_id
    meta = p.setdefault("source_metadata", {})
    if item.get("fwci") is not None and p.get("fwci") is None:
        p["fwci"] = item.get("fwci")
    if (
        item.get("citation_normalized_percentile") is not None
        and p.get("citation_normalized_percentile") is None
    ):
        p["citation_normalized_percentile"] = item["citation_normalized_percentile"]
    if isinstance(item.get("referenced_works"), list):
        p["reference_count"] = len(item["referenced_works"])
        if not p.get("references"):
            p["references"] = item["referenced_works"]
    prim_loc = item.get("primary_location") or {}
    src_obj = prim_loc.get("source") or {}
    if not meta.get("venue_id") and src_obj.get("id"):
        meta["venue_id"] = src_obj.get("id")
    biblio = item.get("biblio") or {}
    if not p.get("volume") and biblio.get("volume"):
        p["volume"] = str(biblio["volume"]).strip()
    if not p.get("issue") and biblio.get("issue"):
        p["issue"] = str(biblio["issue"]).strip()
    if not p.get("pages") and (pages := _format_oa_pages(biblio)):
        p["pages"] = pages
    if not meta.get("author_openalex_ids"):
        meta["author_openalex_ids"] = [
            (a.get("author") or {}).get("id") for a in (item.get("authorships") or [])
        ]
    if isinstance(item.get("counts_by_year"), list) and not p.get("counts_by_year"):
        p["counts_by_year"] = item["counts_by_year"]
    if item.get("authorships") and not p.get("author_institutions"):
        p["author_institutions"] = [
            [
                {
                    "name": inst.get("display_name"),
                    "id": inst.get("id"),
                    "ror": inst.get("ror"),
                    "country_code": inst.get("country_code"),
                    "type": inst.get("type"),
                }
                for inst in (authorship.get("institutions") or [])
                if isinstance(inst, dict) and (inst.get("display_name") or inst.get("id"))
            ]
            for authorship in (item.get("authorships") or [])
        ]
    if not p.get("topics"):
        p["topics"] = [
            t.get("display_name")
            for t in (item.get("topics") or [])[:MAX_OPENALEX_TOPICS]
            if t.get("display_name")
        ]
    _record_citation_obs(
        p, "openalex", item.get("cited_by_count"), source_url=oa_id, retrieved_at=now
    )
    _attach_provenance(p, "openalex", oa_id, oa_id, now)


def _apply_crossref_work(p: dict[str, Any], msg: dict[str, Any], doi: str, now: str) -> None:
    meta = p.setdefault("source_metadata", {})
    if not meta.get("publisher") and msg.get("publisher"):
        meta["publisher"] = msg.get("publisher")
        p["publisher"] = p.get("publisher") or msg.get("publisher")
    if not meta.get("venue_issn") and msg.get("ISSN"):
        meta["venue_issn"] = msg.get("ISSN")
    if not meta.get("venue_provider"):
        meta["venue_provider"] = "crossref"
    if not p.get("venue") and msg.get("container-title"):
        p["venue"] = msg["container-title"][0]
    if not p.get("volume") and msg.get("volume"):
        p["volume"] = str(msg["volume"]).strip()
    if not p.get("issue") and msg.get("issue"):
        p["issue"] = str(msg["issue"]).strip()
    if not p.get("pages") and (msg.get("page") or msg.get("article-number")):
        p["pages"] = str(msg.get("page") or msg.get("article-number")).strip()
    if not p.get("license") and msg.get("license"):
        p["license"] = (msg["license"][0] or {}).get("URL")
    if msg.get("funder"):
        grants = list(p.get("grants") or [])
        for f in msg["funder"]:
            if isinstance(f, dict) and f.get("name"):
                grants.append(
                    {
                        "funder_name": f.get("name"),
                        "funder_id": f.get("DOI"),
                        "award_id": "; ".join(f.get("award") or []) or None,
                        "provider": "crossref",
                    }
                )
        p["grants"] = grants
    if msg.get("reference") and not p.get("references"):
        refs = [r.get("DOI") for r in msg["reference"] if isinstance(r, dict) and r.get("DOI")]
        if refs:
            p["references"] = refs[:MAX_CROSSREF_REFS]
    if p.get("reference_count") is None and isinstance(msg.get("reference-count"), int):
        p["reference_count"] = msg["reference-count"]
    cr_authors = msg.get("author") or []
    for idx, ba in enumerate(p.get("authors") or []):
        if idx < len(cr_authors) and not ba.get("orcid") and cr_authors[idx].get("ORCID"):
            ba["orcid"] = cr_authors[idx]["ORCID"]
    _record_citation_obs(
        p,
        "crossref",
        msg.get("is-referenced-by-count"),
        source_url=f"https://doi.org/{doi}",
        retrieved_at=now,
    )
    _attach_provenance(p, "crossref", doi, f"https://doi.org/{doi}", now)


def enrich_papers_multi_provider(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_per_provider: int | None = None,
) -> dict[str, Any]:
    """Perform Stage-2 cross-provider enrichment for all selected papers without 12-paper caps."""
    client = session or requests.Session()
    is_real = isinstance(client, requests.Session)
    ttl = PAPER_CACHE_TTL_SECONDS if is_real else 0.0
    retries = 1 if is_real else 0
    email = os.getenv("ARCHIPELAGO_CONTACT_EMAIL", "researcher@archipelago.local")
    headers = {"User-Agent": f"Archipelago-Research/2.0 (mailto:{email})"}
    rel_client = reliability_client()

    audit: dict[str, dict[str, Any]] = {
        prov: {"attempts": 0, "successes": 0, "failures": []} for prov in ENRICHMENT_PROVIDERS
    }
    secondary_matches: dict[str, int] = dict.fromkeys(audit, 0)

    def _slice(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return items if max_per_provider is None else items[: max(0, max_per_provider)]

    # 1. Batched OpenAlex DOI enrichment
    oa_targets = _slice(
        [p for p in papers if p.get("doi") and not has_provider_provenance(p, "openalex")]
    )
    for start in range(0, len(oa_targets), BATCH_SIZE):
        chunk = oa_targets[start : start + BATCH_SIZE]
        dois_filter = "|".join(f"https://doi.org/{p['doi'].strip().lower()}" for p in chunk)
        audit["openalex"]["attempts"] += len(chunk)
        resp, err = rel_client.get(
            client,
            "openalex",
            "https://api.openalex.org/works",
            params={"filter": f"doi:{dois_filter}", "per-page": len(chunk)},
            headers=headers,
            timeout=DEFAULT_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=retries,
            use_circuit_breaker=is_real,
        )
        now = datetime.now(UTC).isoformat()
        if resp is not None and getattr(resp, "ok", False):
            by_doi: dict[str, dict[str, Any]] = {}
            for item in _safe_json(resp).get("results") or []:
                d = str(item.get("doi") or "").lower().removeprefix("https://doi.org/")
                if d:
                    by_doi[d] = item
            for p in chunk:
                item = by_doi.get(p["doi"].strip().lower())
                if item:
                    _apply_openalex_work(p, item, now)
                    audit["openalex"]["successes"] += 1
                    secondary_matches["openalex"] += 1
        else:
            audit["openalex"]["failures"].append(
                {
                    "entity_id": f"batch_doi_{start}",
                    "error": err
                    or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                }
            )

    lock = threading.Lock()

    def _run_crossref() -> None:
        for p in _slice(
            [p for p in papers if p.get("doi") and not has_provider_provenance(p, "crossref")]
        ):
            doi = p["doi"].strip()
            with lock:
                audit["crossref"]["attempts"] += 1
            resp, err = rel_client.get(
                client,
                "crossref",
                f"https://api.crossref.org/works/{doi}",
                headers=headers,
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=retries,
                use_circuit_breaker=is_real,
            )
            now = datetime.now(UTC).isoformat()
            if resp is not None and getattr(resp, "ok", False):
                msg = _safe_json(resp).get("message") or {}
                with lock:
                    _apply_crossref_work(p, msg, doi, now)
                    audit["crossref"]["successes"] += 1
                    secondary_matches["crossref"] += 1
            elif resp is None or getattr(resp, "status_code", 0) != HTTP_NOT_FOUND:
                with lock:
                    audit["crossref"]["failures"].append(
                        {
                            "entity_id": p["paper_id"],
                            "error": err
                            or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                        }
                    )

    def _run_s2() -> None:
        s2_headers: dict[str, str] = {"User-Agent": "Archipelago-Research/2.0"}
        if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
            s2_headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
        s2_targets = _slice(
            [
                p
                for p in papers
                if not has_provider_provenance(p, "semantic_scholar")
                and (p.get("doi") or (p.get("identifiers") or {}).get("arxiv_id"))
            ]
        )
        for p in s2_targets:
            ids = p.get("identifiers") or {}
            lookup_id = f"DOI:{p['doi']}" if p.get("doi") else f"ARXIV:{ids['arxiv_id']}"
            with lock:
                audit["semantic_scholar"]["attempts"] += 1
            resp, err = rel_client.get(
                client,
                "semantic_scholar",
                f"https://api.semanticscholar.org/graph/v1/paper/{lookup_id}",
                params={
                    "fields": (
                        "paperId,citationCount,influentialCitationCount,referenceCount,"
                        "fieldsOfStudy,isOpenAccess,openAccessPdf,authors.authorId,authors.name,url"
                    )
                },
                headers=s2_headers,
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=retries,
                use_circuit_breaker=is_real,
            )
            now = datetime.now(UTC).isoformat()
            if resp is not None and getattr(resp, "ok", False):
                item = _safe_json(resp)
                s2_pid = item.get("paperId")
                if s2_pid:
                    with lock:
                        p_ids = p.setdefault("identifiers", {})
                        p_ids["semantic_scholar_id"] = p_ids.get("semantic_scholar_id") or s2_pid
                        meta = p.setdefault("source_metadata", {})
                        if not meta.get("author_s2_ids"):
                            meta["author_s2_ids"] = [
                                a.get("authorId") for a in (item.get("authors") or [])
                            ]
                        if item.get("influentialCitationCount") is not None:
                            p["influential_citations"] = item["influentialCitationCount"]
                        if p.get("reference_count") is None and isinstance(
                            item.get("referenceCount"), int
                        ):
                            p["reference_count"] = item["referenceCount"]
                        pdf = item.get("openAccessPdf") or {}
                        if not p.get("oa_url") and pdf.get("url"):
                            p["oa_url"] = pdf["url"]
                        _record_citation_obs(
                            p,
                            "semantic_scholar",
                            item.get("citationCount"),
                            source_url=item.get("url"),
                            retrieved_at=now,
                        )
                        _attach_provenance(p, "semantic_scholar", s2_pid, item.get("url"), now)
                        audit["semantic_scholar"]["successes"] += 1
                        secondary_matches["semantic_scholar"] += 1
            else:
                is_rl = bool(
                    (resp is not None and getattr(resp, "status_code", 0) == HTTP_TOO_MANY_REQUESTS)
                    or (err and "429" in err)
                )
                with lock:
                    audit["semantic_scholar"]["failures"].append(
                        {
                            "entity_id": p["paper_id"],
                            "error": (
                                "HTTP 429 rate_limited"
                                if is_rl
                                else (
                                    err
                                    or (
                                        f"HTTP {resp.status_code}"
                                        if resp is not None
                                        else "unavailable"
                                    )
                                )
                            ),
                        }
                    )
                if is_rl:
                    break

    def _run_secondary() -> None:
        enrich_secondary_repositories(
            papers,
            client=client,
            headers=headers,
            ttl=ttl,
            retries=retries,
            is_real=is_real,
            max_per_provider=max_per_provider,
            audit=audit,
            secondary_matches=secondary_matches,
            lock=lock,
        )

    if is_real:
        with ThreadPoolExecutor(max_workers=3) as pool:
            for fut in [pool.submit(fn) for fn in (_run_crossref, _run_s2, _run_secondary)]:
                fut.result()
    else:
        _run_crossref()
        _run_s2()
        _run_secondary()
    return {"providers": audit, "secondary_matches": secondary_matches}
