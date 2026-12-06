"""Research-only discovery from domain-selected machine-readable scholarly sources."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from archipelago.scholarly.discovery.canonicalizer import Canonicalizer
from archipelago.scholarly.discovery.live_sources import LiveResearchSources
from archipelago.scholarly.discovery.provider_selector import select_providers

RESEARCH_SOURCES = ("openalex", "crossref", "arxiv", "semantic_scholar")
MAX_CONCURRENT_PROVIDERS = 7


class DiscoveryOrchestrator:
    """Search official APIs while retaining exact source status and skip provenance."""

    def __init__(self, sources: LiveResearchSources | None = None) -> None:
        self.sources = sources or LiveResearchSources()
        self.canonicalizer = Canonicalizer()
        self.last_selection: dict[str, Any] = {}

    def discover_with_status(
        self,
        query: str,
        limit_per_source: int = 10,
        explicit_sources: list[str] | None = None,
        resolved_domain: str | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return canonical candidates and source summaries without fake success."""
        plan = select_providers(
            query, explicit_sources=explicit_sources, resolved_domain=resolved_domain
        )
        active = plan["selected"] or list(RESEARCH_SOURCES)
        with ThreadPoolExecutor(max_workers=min(len(active), MAX_CONCURRENT_PROVIDERS)) as executor:
            futures = [
                executor.submit(self.sources.search, source, query, limit_per_source)
                for source in active
            ]
            responses = [future.result() for future in futures]
        raw = [item for response in responses for item in response.records]
        candidates = self.canonicalizer.canonicalize_candidates(raw)
        # Canonicalization keeps the selected providers' retrieval order. A
        # relevance score must not silently reorder the exported records.

        waterfall: dict[str, dict[str, Any]] = {}
        for response in responses:
            waterfall[response.source] = {
                "raw_records": len(response.records),
                "normalized_records": len(response.records),
                "pages_fetched": response.pages_fetched,
                "matched_to_existing": 0,
                "unique_primary": 0,
                "http_status": response.http_status,
                "status": response.status,
            }
        for cand in candidates:
            psrc = cand.get("source")
            disc = [psrc] if psrc else []
            if psrc in waterfall:
                waterfall[psrc]["unique_primary"] += 1
            for m in cand.get("merge_history") or []:
                msrc = m.get("source")
                if msrc and msrc not in disc:
                    disc.append(msrc)
                if msrc in waterfall:
                    waterfall[msrc]["matched_to_existing"] += 1
            cand["discovered_by"] = disc

        summaries = [response.summary() for response in responses]
        for skipped in plan["skipped"]:
            summaries.append(
                {
                    "source": skipped["source"],
                    "requested_at": None,
                    "status": "skipped",
                    "record_count": 0,
                    "raw_sha256": None,
                    "request_id": None,
                    "http_status": None,
                    "error": skipped["reason"],
                    "rate_limited": False,
                }
            )
        self.last_selection = {
            "domain": plan["domain"],
            "detected_domain": plan.get("detected_domain", plan["domain"]),
            "providers_queried": active,
            "providers_skipped": plan["skipped"],
            "candidate_count": len(raw),
            "deduplicated_count": len(candidates),
            "waterfall": waterfall,
        }
        return candidates, summaries

    def discover_topic(
        self,
        query: str,
        limit: int = 10,
        include_preprints: bool = True,
    ) -> list[dict[str, Any]]:
        """Return relevant metadata candidates; this does not create a job."""
        candidates, _sources = self.discover_with_status(query, limit_per_source=limit)
        if not include_preprints:
            candidates = [item for item in candidates if item.get("source") != "arxiv"]
        return candidates[:limit]
