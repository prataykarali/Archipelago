"""Canonicalization & Deduplication Engine.

Merges multi-source candidate records into authoritative canonical paper objects
using exact identifier matching and conservative title/author normalization.
"""

from __future__ import annotations

import logging
import re
from typing import Any
import uuid

from archipelago.scholarly.contracts.okf_models import PaperIdentifiers, PaperRecord
from archipelago.scholarly.discovery.canonical_merge import (
    ARXIV_DOI_PREFIX,
    ARXIV_VERSION_RE,
    canonical_arxiv_id,
    canonical_paper_identity,
    evaluate_citation_conflicts,
    merge_records,
    norm_doi,
    norm_openalex,
    provider_snapshot,
    record_citation_observation,
)

logger = logging.getLogger("archipelago.scholarly.canonicalizer")

DEFAULT_TITLE_THRESHOLD = 0.90
TITLE_FUZZY_JACCARD_THRESHOLD = 0.96
MIN_FUZZY_TITLE_WORDS = 3
MIN_JACCARD_TOKEN_COUNT = 5
YEAR_PREFIX_LENGTH = 4
SECONDARY_ID_FIELDS: tuple[str, ...] = (
    "pmid",
    "pmcid",
    "dblp_key",
    "openaire_id",
    "datacite_doi",
)
CONFLICT_CHECK_ID_FIELDS: tuple[str, ...] = (
    "doi",
    "arxiv_id",
    "openalex_id",
    "semantic_scholar_id",
    *SECONDARY_ID_FIELDS,
)

_provider_snapshot = provider_snapshot


def normalize_title(title: str) -> str:
    """Normalize paper title for fuzzy token comparison."""
    clean = re.sub(r"[^\w\s]", "", title.lower())
    return " ".join(clean.split())


def _author_surnames(paper: PaperRecord) -> set[str]:
    surnames: set[str] = set()
    for author in paper.authors:
        parts = re.findall(r"[a-z]+", (author.name or "").lower())
        if parts:
            surnames.add(parts[-1])
    return surnames


def _extract_year(pub_date: str | None) -> int | None:
    if pub_date and len(pub_date) >= YEAR_PREFIX_LENGTH and pub_date[:YEAR_PREFIX_LENGTH].isdigit():
        return int(pub_date[:YEAR_PREFIX_LENGTH])
    return None


class Canonicalizer:
    """Multi-source canonicalizer with conservative merging rules."""

    def __init__(self, title_threshold: float = DEFAULT_TITLE_THRESHOLD) -> None:
        self.title_threshold = title_threshold

    def canonicalize_candidates(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Deduplicate and merge a list of discovered candidate dictionaries."""
        canonical_pool: list[dict[str, Any]] = []

        for candidate in candidates:
            match_index, signals = self._find_match(candidate, canonical_pool)
            if match_index is not None:
                canonical_pool[match_index] = self._merge_records(
                    canonical_pool[match_index], candidate, signals
                )
            else:
                candidate_copy = dict(candidate)
                src = candidate.get("source")
                prov = candidate.get("provenance")
                prov_meta = {
                    "source_api": src,
                    "source_url": getattr(prov, "source_url", None),
                    "source_timestamp": getattr(prov, "fetched_at", None),
                }
                candidate_copy["source_metadata_sources"] = {
                    key: dict(prov_meta)
                    for key, value in (candidate.get("source_metadata") or {}).items()
                    if value is not None
                }
                candidate_copy["paper"] = candidate["paper"].model_copy(deep=True)
                p = candidate_copy["paper"]
                candidate_copy["primary_provider"] = src
                candidate_copy["contributing_providers"] = [src] if src else []
                candidate_copy["provider_records"] = (
                    {src: provider_snapshot(candidate_copy)} if src else {}
                )
                candidate_copy["field_provenance"] = {
                    fname: dict(prov_meta)
                    for fname, fval in (
                        ("title", p.title),
                        ("abstract", p.abstract),
                        ("authors", p.authors),
                        ("venue", p.venue),
                        ("publication_date", p.publication_date),
                        ("doi", p.identifiers.doi),
                        ("license", p.license),
                        ("oa_url", p.oa_url),
                        ("citation_count", candidate.get("citation_count")),
                    )
                    if fval
                }
                candidate_copy["conflicting_observations"] = []
                candidate_copy["version_relationships"] = []
                candidate_copy["identity_match_confidence"] = "single_provider"
                candidate_copy["merge_history"] = []
                candidate_copy["citation_observations"] = list(
                    candidate.get("citation_observations") or []
                )
                record_citation_observation(
                    candidate_copy,
                    src,
                    candidate.get("citation_count"),
                    source_url=getattr(prov, "source_url", None),
                    fetched_at=getattr(prov, "fetched_at", None),
                )
                evaluate_citation_conflicts(candidate_copy)
                candidate_copy["identity_review"] = self._possible_matches(
                    candidate, canonical_pool
                )
                candidate_copy["paper"].paper_id = self._stable_id(candidate_copy)
                canonical_pool.append(candidate_copy)

        return canonical_pool

    def _find_match(
        self, candidate: dict[str, Any], pool: list[dict[str, Any]]
    ) -> tuple[int | None, dict[str, Any]]:
        """Merge by reliable identity evidence with no conflicting known identifier."""
        cand_paper: PaperRecord = candidate["paper"]
        cand_ids = cand_paper.identifiers
        cand_doi = norm_doi(cand_ids.doi)
        cand_oa = norm_openalex(cand_ids.openalex_id)
        cand_title = normalize_title(cand_paper.title)
        cand_surnames = _author_surnames(cand_paper)
        cand_year = _extract_year(cand_paper.publication_date)

        for idx, existing in enumerate(pool):
            exist_paper: PaperRecord = existing["paper"]
            exist_ids = exist_paper.identifiers

            if self._conflicting_ids(cand_ids, exist_ids):
                continue
            exist_doi = norm_doi(exist_ids.doi)
            if cand_doi and exist_doi and cand_doi == exist_doi:
                return idx, {
                    "decision": "merge",
                    "reason": "exact_doi_match",
                    "confidence": "exact_doi",
                    "doi": cand_doi,
                }

            clean_cand_arx = canonical_arxiv_id(cand_ids)
            clean_exist_arx = canonical_arxiv_id(exist_ids)
            if clean_cand_arx and clean_exist_arx and clean_cand_arx == clean_exist_arx:
                return idx, {
                    "decision": "merge",
                    "reason": "exact_arxiv_match",
                    "confidence": "exact_arxiv",
                    "arxiv_id": clean_cand_arx,
                }

            exist_oa = norm_openalex(exist_ids.openalex_id)
            if cand_oa and exist_oa and cand_oa == exist_oa:
                return idx, {
                    "decision": "merge",
                    "reason": "exact_openalex_id_match",
                    "confidence": "exact_openalex_id",
                    "openalex_id": cand_oa,
                }

            if (
                cand_ids.semantic_scholar_id
                and exist_ids.semantic_scholar_id
                and cand_ids.semantic_scholar_id.strip() == exist_ids.semantic_scholar_id.strip()
            ):
                return idx, {
                    "decision": "merge",
                    "reason": "exact_semantic_scholar_id_match",
                    "confidence": "exact_s2_id",
                    "semantic_scholar_id": cand_ids.semantic_scholar_id,
                }

            for field_name in SECONDARY_ID_FIELDS:
                cval, eval_ = getattr(cand_ids, field_name), getattr(exist_ids, field_name)
                if cval and eval_ and cval.lower().strip() == eval_.lower().strip():
                    return idx, {
                        "decision": "merge",
                        "reason": f"exact_{field_name}_match",
                        "confidence": f"exact_{field_name}",
                        field_name: cval,
                    }

            exist_title = normalize_title(exist_paper.title)
            if cand_title and exist_title and len(cand_title.split()) >= MIN_FUZZY_TITLE_WORDS:
                title_exact = cand_title == exist_title
                if not title_exact:
                    ctoks, etoks = set(cand_title.split()), set(exist_title.split())
                    if (
                        len(ctoks) >= MIN_JACCARD_TOKEN_COUNT
                        and len(etoks) >= MIN_JACCARD_TOKEN_COUNT
                    ):
                        jaccard = len(ctoks & etoks) / len(ctoks | etoks)
                        title_exact = jaccard >= TITLE_FUZZY_JACCARD_THRESHOLD
                if title_exact:
                    exist_surnames = _author_surnames(exist_paper)
                    shared_authors = bool(
                        cand_surnames and exist_surnames and (cand_surnames & exist_surnames)
                    )
                    exist_year = _extract_year(exist_paper.publication_date)
                    year_ok = (
                        cand_year is not None
                        and exist_year is not None
                        and abs(cand_year - exist_year) <= 1
                    )
                    if shared_authors and year_ok:
                        return idx, {
                            "decision": "merge",
                            "reason": "verified_title_author_year_match",
                            "confidence": "verified_title_author_year",
                            "shared_surnames": sorted(cand_surnames & exist_surnames),
                        }

        return None, {}

    @staticmethod
    def _conflicting_ids(left: PaperIdentifiers, right: PaperIdentifiers) -> bool:
        """Reject a merge when an identifier type has two different values."""
        for name in CONFLICT_CHECK_ID_FIELDS:
            a, b = getattr(left, name), getattr(right, name)
            if not a or not b:
                continue
            if name == "doi" and norm_doi(a) == norm_doi(b):
                continue
            if name == "openalex_id" and norm_openalex(a) == norm_openalex(b):
                continue
            if a.lower().strip() == b.lower().strip():
                continue
            if name != "arxiv_id" or ARXIV_VERSION_RE.sub("", a.lower()) != ARXIV_VERSION_RE.sub(
                "", b.lower()
            ):
                return True
        return False

    @staticmethod
    def _stable_id(candidate: dict[str, Any]) -> str:
        paper: PaperRecord = candidate["paper"]
        ids = paper.identifiers
        identity = canonical_paper_identity(ids)
        if not identity:
            provenance = candidate.get("provenance")
            identity = f"{candidate.get('source')}:{getattr(provenance, 'source_record_id', '')}"
        if not identity.endswith(":"):
            return str(uuid.uuid5(uuid.NAMESPACE_URL, identity.lower().strip()))
        return paper.paper_id

    def _possible_matches(self, candidate: dict[str, Any], pool: list[dict[str, Any]]) -> list[str]:
        """Queue ambiguous title and author matches for later human review."""
        paper: PaperRecord = candidate["paper"]
        title = normalize_title(paper.title)
        authors = {author.name.lower().strip() for author in paper.authors}
        review: list[str] = []
        for existing in pool:
            other: PaperRecord = existing["paper"]
            other_authors = {author.name.lower().strip() for author in other.authors}
            if title and title == normalize_title(other.title) and authors & other_authors:
                review.append(other.paper_id)
        return review

    def _merge_records(
        self, base: dict[str, Any], incoming: dict[str, Any], signals: dict[str, Any]
    ) -> dict[str, Any]:
        """Merge incoming candidate into base canonical record while preserving all provider evidence."""
        return merge_records(base, incoming, signals)


__all__ = [
    "ARXIV_DOI_PREFIX",
    "Canonicalizer",
    "_provider_snapshot",
    "canonical_arxiv_id",
    "canonical_paper_identity",
    "normalize_title",
]
