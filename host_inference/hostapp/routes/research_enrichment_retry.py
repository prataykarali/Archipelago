"""Route handler for retrying ENRICHMENT_PENDING and failed enrichment records."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from typing import Any
import uuid

from flask import Flask, jsonify
from flask.typing import ResponseReturnValue
import requests

from ..context import AppContext
from .research_intelligence import _principal, _run

LOGGER = logging.getLogger(__name__)
DEFAULT_RETRY_BUDGET = 200


def _retry_run_enrichment(run: dict[str, Any]) -> dict[str, Any]:
    from archipelago.scholarly.intelligence.enrichment import (
        apply_author_collision_statuses,
        detect_author_collisions,
        enrich_venues,
        retry_enrichment_queue,
        venue_observation,
    )
    from archipelago.scholarly.intelligence.enrichment_metrics import (
        enrich_author_observations_with_bibliometrics,
        enrich_papers_with_citation_metrics,
    )
    from archipelago.scholarly.intelligence.institution_enrichment import enrich_institutions

    session = requests.Session()
    try:
        queue_stats = retry_enrichment_queue(run, session=session, max_items=DEFAULT_RETRY_BUDGET)
        papers = list(run.get("papers") or [])
        author_obs = list(run.get("author_observations") or [])
        retrieved_at = datetime.now(UTC).isoformat()
        reporting_year = datetime.now(UTC).year

        enriched_venues = enrich_venues(papers, session=session)
        for row in papers:
            if enriched_venues:
                obs = venue_observation(row, retrieved_at, enriched_venues)
                if obs is not None:
                    row["venue_details"] = obs
        collisions = detect_author_collisions(papers)
        apply_author_collision_statuses(author_obs, collisions)
        enrich_papers_with_citation_metrics(
            papers, reporting_year=reporting_year, retrieved_at=retrieved_at
        )
        enrich_author_observations_with_bibliometrics(
            papers,
            author_obs,
            session=session,
            reporting_year=reporting_year,
            retrieved_at=retrieved_at,
            fetch_work_inventories=True,
        )
        run["author_observations"] = author_obs
        run["author_collisions"] = collisions
        run["institutions"] = enrich_institutions(papers, author_obs=author_obs, session=session)
        run["enrichment_retried_at"] = retrieved_at
        return queue_stats
    finally:
        session.close()


def register(app: Flask, _ctx: AppContext) -> None:
    """Register POST /api/research/intelligence/runs/<run_id>/retry-enrichment."""

    @app.post("/api/research/intelligence/runs/<uuid:run_id>/retry-enrichment")  # type: ignore[misc]
    def intelligence_retry_enrichment(run_id: uuid.UUID) -> ResponseReturnValue:
        from archipelago.scholarly.intelligence.storage import hosted_store

        try:
            run = _run(run_id)
        except (OSError, RuntimeError):
            LOGGER.exception("Research run read unavailable during retry")
            return jsonify({"error": "research_storage_unavailable"}), 503
        if not run:
            return jsonify({"error": "not_found"}), 404

        try:
            stats = _retry_run_enrichment(run)
            owner_id = str(_principal()["id"])
            store = hosted_store()
            persisted_run_id = store.update_run(str(run_id), owner_id, run)
        except (OSError, RuntimeError):
            LOGGER.exception("Research enrichment retry unavailable")
            return jsonify({"error": "research_retry_unavailable"}), 503

        return jsonify(
            {
                "run_id": persisted_run_id,
                "previous_run_id": str(run_id),
                "processed": stats["processed"],
                "resolved": stats["resolved"],
                "remaining_pending": stats["remaining_pending"],
                "author_count": len(run.get("author_observations") or []),
                "institution_count": len(run.get("institutions") or []),
                "enrichment_queue": run.get("enrichment_queue") or [],
            }
        )
