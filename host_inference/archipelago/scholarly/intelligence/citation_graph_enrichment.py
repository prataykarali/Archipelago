"""Resumable Semantic Scholar batch and OpenCitations citation-edge enrichment."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import json
import logging
import os
from typing import Any

import requests

from .budget_guard import reserve_budget
from .http_pool import bulk_upsert_cache, pooled_session

LOGGER = logging.getLogger(__name__)
MAX_OPENCITATIONS_BYTES = 5_000_000
S2_BATCH_SIZE = 100
OC_MAX_PER_STEP = 5
HTTP_TIMEOUT_S2 = 20
HTTP_TIMEOUT_OC = 15
CACHE_READ_LIMIT = 50
CACHE_TIMEOUT = 10
S2_TERMINAL_STATUSES = frozenset({"COMPLETE", "NOT_FOUND", "IDENTITY_MISMATCH"})


def _opencitations_dois(run: dict[str, Any]) -> list[str]:
    return list(
        dict.fromkeys(
            doi
            for paper in run.get("papers") or []
            if (doi := str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/"))
        )
    )


def _load_doi_cache(
    kind: str,
    run: dict[str, Any],
    session: requests.Session | None = None,
) -> dict[str, dict[str, Any]]:
    from .inventory_enrichment import CACHE_TABLE, _cache_headers, _cache_key, _credentials

    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    dois = _opencitations_dois(run)
    if not dois:
        return {}
    url, key = creds
    keys = [_cache_key(kind, doi) for doi in dois]
    response = (session or pooled_session()).get(
        f"{url}/rest/v1/{CACHE_TABLE}",
        headers=_cache_headers(key),
        params={
            "cache_key": f"in.({','.join(keys)})",
            "select": "cache_key,response,expires_at",
            "limit": CACHE_READ_LIMIT,
        },
        timeout=CACHE_TIMEOUT,
    )
    response.raise_for_status()
    now = datetime.now(UTC)
    by_key: dict[str, dict[str, Any]] = {}
    payload = response.json()
    for row in payload if isinstance(payload, list) else []:
        try:
            expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if expiry > now and isinstance(row.get("response"), dict):
            by_key[row["cache_key"]] = row["response"]
    return {
        doi: by_key[_cache_key(kind, doi)]
        for doi in dois
        if _cache_key(kind, doi) in by_key
    }


def load_opencitations_states(
    run: dict[str, Any], session: requests.Session | None = None
) -> dict[str, dict[str, Any]]:
    """Read provider-scoped DOI citation classifications from the shared cache."""
    return _load_doi_cache("paper_oc", run, session)


def load_semantic_scholar_states(
    run: dict[str, Any], session: requests.Session | None = None
) -> dict[str, dict[str, Any]]:
    """Read identifier-verified batch observations without changing saved runs."""
    return _load_doi_cache("paper_s2", run, session)


def advance_semantic_scholar(
    run: dict[str, Any], session: requests.Session | None = None
) -> dict[str, Any]:
    """Retry unresolved DOI IDs through the official 500-ID batch API."""
    from .inventory_enrichment import CACHE_TABLE, _cache_headers, _credentials, build_cache_row

    client = session or pooled_session()
    target_dois = _opencitations_dois(run)
    states = load_semantic_scholar_states(run, client)
    pending = [
        doi
        for doi in target_dois
        if (states.get(doi) or {}).get("status") not in S2_TERMINAL_STATUSES
    ]
    if not pending:
        return {
            "status": "complete",
            "completed": len(states),
            "total": len(target_dois),
            "identity_mismatches": sum(
                s.get("status") == "IDENTITY_MISMATCH" for s in states.values()
            ),
        }
    allowed, _budget = reserve_budget("semantic_scholar", cost=1, session=client)
    if not allowed:
        return {"status": "budget_exhausted", "completed": len(states), "total": len(target_dois)}
    headers = {"Accept": "application/json"}
    if key := os.getenv("SEMANTIC_SCHOLAR_API_KEY", "").strip():
        headers["x-api-key"] = key
    try:
        response = client.post(
            "https://api.semanticscholar.org/graph/v1/paper/batch",
        params={
            "fields": "paperId,externalIds,citationCount,influentialCitationCount,referenceCount,url,openAccessPdf,authors.authorId"
        },
            headers=headers,
            json={"ids": [f"DOI:{doi}" for doi in pending[:S2_BATCH_SIZE]]},
            timeout=HTTP_TIMEOUT_S2,
        )
        if response.status_code == 429:
            return {
                "status": "rate_limited",
                "http_status": 429,
                "completed": len(states),
                "total": len(target_dois),
            }
        response.raise_for_status()
        items = response.json()
        if not isinstance(items, list) or len(items) != min(len(pending), S2_BATCH_SIZE):
            raise ValueError("invalid_semantic_scholar_batch")
    except (requests.RequestException, ValueError) as exc:
        return {
            "status": "provider_unavailable",
            "error": type(exc).__name__,
            "completed": len(states),
            "total": len(target_dois),
        }
    rows_to_save: list[dict[str, Any]] = []
    for doi, item in zip(pending[:S2_BATCH_SIZE], items, strict=True):
        state: dict[str, Any] = {
            "provider": "semantic_scholar",
            "doi": doi,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "http_status": response.status_code,
        }
        if isinstance(item, dict) and item.get("paperId"):
            returned = (
                str((item.get("externalIds") or {}).get("DOI") or "")
                .lower()
                .removeprefix("https://doi.org/")
            )
            if returned != doi:
                state.update({"status": "IDENTITY_MISMATCH", "returned_doi": returned})
            else:
                pdf = item.get("openAccessPdf") or {}
                state.update(
                    {
                        "status": "COMPLETE",
                        "paper_id": item["paperId"],
                        "citation_count": item.get("citationCount"),
                        "influential_citations": item.get("influentialCitationCount"),
                        "reference_count": item.get("referenceCount"),
                        "source_url": item.get("url"),
                        "oa_url": pdf.get("url") if isinstance(pdf, dict) else None,
                        "author_s2_ids": [
                            a.get("authorId")
                            for a in (item.get("authors") or [])
                            if isinstance(a, dict)
                        ],
                    }
                )
        else:
            state["status"] = "NOT_FOUND"
        rows_to_save.append(build_cache_row("paper_s2", doi, state))
        states[doi] = state
    if rows_to_save:
        creds = _credentials()
        if not creds:
            raise RuntimeError("metric_cache_not_configured")
        bulk_upsert_cache(creds[0], _cache_headers(creds[1]), CACHE_TABLE, rows_to_save, session=client)
    completed = sum(
        (states.get(doi) or {}).get("status") in S2_TERMINAL_STATUSES
        for doi in target_dois
    )
    return {
        "status": "complete" if completed == len(target_dois) else "pending",
        "completed": completed,
        "total": len(target_dois),
    }


def advance_opencitations(
    run: dict[str, Any],
    session: requests.Session | None = None,
    max_papers: int = 3,
) -> dict[str, Any]:
    """Fetch bounded incoming edges; do not mix OpenCitations counts with OpenAlex."""
    from .inventory_enrichment import CACHE_TABLE, _cache_headers, _credentials, build_cache_row

    client = session or pooled_session()
    dois = _opencitations_dois(run)
    states = load_opencitations_states(run, client)
    pending = [
        doi
        for doi in dois
        if (states.get(doi) or {}).get("status") not in {"COMPLETE", "NOT_FOUND", "BULK_REQUIRED"}
    ]
    if not pending:
        return {
            "status": "complete",
            "completed": sum(state.get("status") == "COMPLETE" for state in states.values()),
            "total": len(dois),
        }
    processed = 0
    rows_to_save: list[dict[str, Any]] = []
    try:
        for doi in pending[: max(1, min(max_papers, OC_MAX_PER_STEP))]:
            allowed, _budget = reserve_budget("opencitations", cost=1, session=client)
            if not allowed:
                return {
                    "status": "budget_exhausted",
                    "completed": len(states),
                    "total": len(dois),
                    "processed": processed,
                }
            state: dict[str, Any] = {
                "provider": "opencitations",
                "doi": doi,
                "retrieved_at": datetime.now(UTC).isoformat(),
            }
            try:
                from urllib.parse import quote

                if not doi.startswith("10.") or any(ch in doi for ch in ("..", "?", "#")):
                    state["status"] = "NOT_FOUND"
                    rows_to_save.append(build_cache_row("paper_oc", doi, state))
                    states[doi] = state
                    processed += 1
                    continue
                with client.get(
                    f"https://api.opencitations.net/index/v2/citations/doi:{quote(doi, safe='')}",
                    headers={"Accept": "application/json"},
                    timeout=HTTP_TIMEOUT_OC,
                    stream=True,
                ) as response:
                    state["http_status"] = response.status_code
                    chunks: list[bytes] = []
                    total_bytes = 0
                    too_large = False
                    for chunk in response.iter_content(chunk_size=65536):
                        if not chunk:
                            continue
                        total_bytes += len(chunk)
                        if total_bytes > MAX_OPENCITATIONS_BYTES:
                            too_large = True
                            break
                        chunks.append(chunk)
                    if too_large:
                        state["status"] = "BULK_REQUIRED"
                        state["reason"] = "opencitations_payload_exceeds_serverless_limit"
                        rows_to_save.append(build_cache_row("paper_oc", doi, state))
                        states[doi] = state
                        processed += 1
                        continue
                    body = b"".join(chunks)
                    state["response_sha256"] = hashlib.sha256(body).hexdigest()
                    if response.status_code == 429:
                        return {
                            "status": "rate_limited",
                            "completed": len(states),
                            "total": len(dois),
                            "processed": processed,
                        }
                    if response.status_code == 404:
                        state["status"] = "NOT_FOUND"
                    else:
                        response.raise_for_status()
                        edges = json.loads(body.decode("utf-8"))
                        if not isinstance(edges, list):
                            raise ValueError("invalid_opencitations_response")
                        classes = [
                            str(edge.get("author_sc") or "").lower()
                            for edge in edges
                            if isinstance(edge, dict)
                        ]
                        state.update(
                            {
                                "status": "COMPLETE",
                                "incoming_citation_count": len(edges),
                                "author_self_count": classes.count("yes"),
                                "author_nonself_count": classes.count("no"),
                                "classification_complete": len(classes) == len(edges)
                                and all(value in {"yes", "no"} for value in classes),
                                "scope": "OpenCitations indexed incoming edges only",
                            }
                        )
            except (requests.RequestException, ValueError) as exc:
                return {
                    "status": "provider_unavailable",
                    "error": type(exc).__name__,
                    "completed": len(states),
                    "total": len(dois),
                    "processed": processed,
                }
            rows_to_save.append(build_cache_row("paper_oc", doi, state))
            states[doi] = state
            processed += 1
    finally:
        if rows_to_save:
            try:
                creds = _credentials()
                if creds:
                    bulk_upsert_cache(
                        creds[0],
                        _cache_headers(creds[1]),
                        CACHE_TABLE,
                        rows_to_save,
                        session=client,
                    )
            except (RuntimeError, requests.RequestException, ValueError):
                LOGGER.warning("OpenCitations cache persist failed", exc_info=True)
    terminal_oc = {"COMPLETE", "NOT_FOUND", "BULK_REQUIRED"}
    completed_count = sum(state.get("status") in terminal_oc for state in states.values())
    return {
        "status": "complete" if completed_count >= len(dois) else "pending",
        "completed": completed_count,
        "total": len(dois),
        "processed": processed,
    }
