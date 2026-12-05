"""Secondary Stage-2 paper enrichment helpers (OpenAIRE, arXiv, DataCite)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import UTC, datetime
import threading
from typing import Any

import requests

from archipelago.scholarly.discovery.resilient_http import reliability_client
from archipelago.scholarly.intelligence.enrichment_http import (
    DEFAULT_TIMEOUT_SECONDS,
    _attach_provenance,
    _safe_json,
)

HTTP_OK = 200
HTTP_NOT_FOUND = 404


def has_provider_provenance(paper: dict[str, Any], prov: str) -> bool:
    """Return True if paper already carries provenance from the given provider."""
    return any(p.get("source_type") == prov for p in (paper.get("provenance") or []))


def enrich_secondary_repositories(
    papers: list[dict[str, Any]],
    *,
    client: requests.Session,
    headers: dict[str, str],
    ttl: float,
    retries: int,
    is_real: bool,
    max_per_provider: int | None,
    audit: dict[str, dict[str, Any]],
    secondary_matches: dict[str, int],
    lock: threading.Lock | None = None,
) -> None:
    """Enrich OpenAIRE, arXiv, and DataCite records concurrently without 12-paper caps."""
    rel_client = reliability_client()
    guard = lock or threading.Lock()

    def _slice(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return items if max_per_provider is None else items[: max(0, max_per_provider)]

    def _run_openaire() -> None:
        for p in _slice(
            [p for p in papers if p.get("doi") and not has_provider_provenance(p, "openaire")]
        ):
            doi = p["doi"].strip()
            with guard:
                audit["openaire"]["attempts"] += 1
            resp, err = rel_client.get(
                client,
                "openaire",
                "https://api.openaire.eu/graph/v1/researchProducts",
                params={"pid": doi, "pageSize": 1},
                headers={"Accept": "application/json"},
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=retries,
                use_circuit_breaker=is_real,
            )
            now = datetime.now(UTC).isoformat()
            if resp is not None and getattr(resp, "ok", False):
                items = _safe_json(resp).get("results") or []
                if items:
                    item = items[0]
                    oaire_id = str(item.get("id") or "").strip() or None
                    url = (
                        f"https://explore.openaire.eu/search/publication?pid={oaire_id}"
                        if oaire_id
                        else None
                    )
                    with guard:
                        ids = p.setdefault("identifiers", {})
                        if oaire_id and not ids.get("openaire_id"):
                            ids["openaire_id"] = oaire_id
                        _attach_provenance(p, "openaire", oaire_id or doi, url, now)
                        audit["openaire"]["successes"] += 1
                        secondary_matches["openaire"] += 1
            else:
                with guard:
                    audit["openaire"]["failures"].append(
                        {
                            "entity_id": p["paper_id"],
                            "error": err
                            or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                        }
                    )

    def _run_arxiv() -> None:
        arx_targets = _slice(
            [
                p
                for p in papers
                if (p.get("identifiers") or {}).get("arxiv_id")
                and not has_provider_provenance(p, "arxiv")
            ]
        )
        for p in arx_targets:
            arx_id = (
                str(p["identifiers"]["arxiv_id"]).strip().removeprefix("https://arxiv.org/abs/")
            )
            with guard:
                audit["arxiv"]["attempts"] += 1
            resp, err = rel_client.get(
                client,
                "arxiv",
                "https://export.arxiv.org/api/query",
                params={"id_list": arx_id},
                headers=headers,
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=retries,
                use_circuit_breaker=is_real,
            )
            now = datetime.now(UTC).isoformat()
            if (
                resp is not None
                and getattr(resp, "ok", False)
                and b"<entry>" in getattr(resp, "content", b"")
            ):
                with guard:
                    _attach_provenance(p, "arxiv", arx_id, f"https://arxiv.org/abs/{arx_id}", now)
                    audit["arxiv"]["successes"] += 1
                    secondary_matches["arxiv"] += 1
            elif resp is None or not getattr(resp, "ok", False):
                with guard:
                    audit["arxiv"]["failures"].append(
                        {
                            "entity_id": p["paper_id"],
                            "error": err
                            or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                        }
                    )

    def _run_datacite() -> None:
        dc_targets = _slice(
            [
                p
                for p in papers
                if p.get("doi")
                and not has_provider_provenance(p, "datacite")
                and (
                    p["doi"].startswith("10.5281/")
                    or p["doi"].startswith("10.48550/")
                    or (p.get("identifiers") or {}).get("datacite_doi")
                )
            ]
        )
        for p in dc_targets:
            doi = p["doi"].strip()
            with guard:
                audit["datacite"]["attempts"] += 1
            resp, err = rel_client.get(
                client,
                "datacite",
                f"https://api.datacite.org/dois/{doi}",
                headers={"Accept": "application/json"},
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=retries,
                use_circuit_breaker=is_real,
            )
            now = datetime.now(UTC).isoformat()
            if resp is not None and getattr(resp, "ok", False):
                with guard:
                    _attach_provenance(p, "datacite", doi, f"https://doi.org/{doi}", now)
                    audit["datacite"]["successes"] += 1
                    secondary_matches["datacite"] += 1
            elif resp is None or getattr(resp, "status_code", 0) not in (HTTP_OK, HTTP_NOT_FOUND):
                with guard:
                    audit["datacite"]["failures"].append(
                        {
                            "entity_id": p["paper_id"],
                            "error": err
                            or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                        }
                    )

    if is_real:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(fn) for fn in (_run_openaire, _run_arxiv, _run_datacite)]
            for fut in futures:
                fut.result()
    else:
        with nullcontext():
            _run_openaire()
            _run_arxiv()
            _run_datacite()
