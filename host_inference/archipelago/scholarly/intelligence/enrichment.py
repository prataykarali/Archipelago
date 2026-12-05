"""Batched, cached, rate-limit-aware Stage-2 scholarly enrichment facade."""

from __future__ import annotations

from archipelago.scholarly.intelligence.enrichment_authors import (
    AUTHOR_ID,
    BATCH_SIZE,
    DEFAULT_AUTHOR_BATCHES,
    DEFAULT_AUTHOR_PASS_BUDGET,
    ORCID_RE,
    apply_author_collision_statuses,
    detect_author_collisions,
    enrich_authors,
    enrich_orcid_authors,
    enrich_s2_authors,
    orcid_author_observations,
    retry_enrichment_queue,
)
from archipelago.scholarly.intelligence.enrichment_http import (
    _AUTHOR_CACHE,
    _ORCID_CACHE,
    _S2_AUTHOR_CACHE,
    _VENUE_CACHE,
    DEFAULT_TIMEOUT_SECONDS,
    MAX_RETRIES,
    TTLCache,
    _attach_provenance,
    _get_json_with_retry,
    _record_citation_obs,
    _safe_json,
    clear_enrichment_caches,
)
from archipelago.scholarly.intelligence.enrichment_papers import enrich_papers_multi_provider
from archipelago.scholarly.intelligence.enrichment_venues import (
    SOURCE_ID,
    classify_venue_category,
    enrich_venues,
    venue_observation,
)

__all__ = [
    "AUTHOR_ID",
    "BATCH_SIZE",
    "DEFAULT_AUTHOR_BATCHES",
    "DEFAULT_AUTHOR_PASS_BUDGET",
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_RETRIES",
    "ORCID_RE",
    "SOURCE_ID",
    "_AUTHOR_CACHE",
    "_ORCID_CACHE",
    "_S2_AUTHOR_CACHE",
    "_VENUE_CACHE",
    "TTLCache",
    "_attach_provenance",
    "_get_json_with_retry",
    "_record_citation_obs",
    "_safe_json",
    "apply_author_collision_statuses",
    "classify_venue_category",
    "clear_enrichment_caches",
    "detect_author_collisions",
    "enrich_authors",
    "enrich_orcid_authors",
    "enrich_papers_multi_provider",
    "enrich_s2_authors",
    "enrich_venues",
    "orcid_author_observations",
    "retry_enrichment_queue",
    "venue_observation",
]
