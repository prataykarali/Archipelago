"""Row deduplication, citation conflict preservation, and deterministic sorting."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from archipelago.scholarly.discovery.canonical_merge import (
    evaluate_citation_conflicts,
    record_citation_observation,
    valid_citation_count,
)
from archipelago.scholarly.discovery.canonicalizer import normalize_title
from archipelago.scholarly.intelligence.search_eligibility import _version_key

COMPARABLE_CITATION_PROVIDER = "openalex"


def _provider_citation_count(row: dict[str, Any], provider: str) -> int | None:
    """Read one provider's observed count without mixing citation corpora."""
    for observation in row.get("citation_observations") or []:
        count = valid_citation_count(observation.get("count"))
        if observation.get("provider") == provider and count is not None:
            return count
    return None


def _verified_metadata_fields(row: dict[str, Any]) -> int:
    """Count fields with actual evidence before choosing a bounded paper set."""
    metadata = row.get("source_metadata") or {}
    present = (
        bool(row.get("abstract")),
        bool(row.get("doi")),
        bool(row.get("authors")),
        isinstance(row.get("year"), int),
        row.get("citation_count") is not None,
        row.get("fwci") is not None,
        row.get("citation_normalized_percentile") is not None,
        row.get("is_open_access") is not None,
        bool(row.get("methods")),
        bool(row.get("benchmark_performance")),
        bool(row.get("references")) or row.get("reference_count") is not None,
        bool(row.get("code_repo_urls")) or bool(row.get("dataset_repo_urls")),
        bool(metadata.get("author_openalex_ids")),
        bool(metadata.get("venue_id")),
    )
    return sum(present)


def _merge_collapsed_row(keeper: dict[str, Any], dropped: dict[str, Any]) -> None:
    alt_dois = list(keeper.get("alternate_dois") or [])
    for d in (keeper.get("doi"), dropped.get("doi")):
        if d and d not in alt_dois:
            alt_dois.append(d)
    keeper["alternate_dois"] = alt_dois
    keeper["provenance"] = list(keeper.get("provenance") or []) + list(
        dropped.get("provenance") or []
    )
    if not keeper.get("abstract") and dropped.get("abstract"):
        keeper["abstract"] = dropped["abstract"]
    for obs in dropped.get("citation_observations") or []:
        record_citation_observation(
            keeper,
            obs.get("provider"),
            obs.get("count"),
            source_url=obs.get("source_url"),
            fetched_at=obs.get("retrieved_at"),
        )
    keeper["conflicting_observations"] = list(keeper.get("conflicting_observations") or []) + list(
        dropped.get("conflicting_observations") or []
    )
    keeper["provider_records"] = {
        **dict(dropped.get("provider_records") or {}),
        **dict(keeper.get("provider_records") or {}),
    }
    contribs = list(keeper.get("contributing_providers") or [])
    for prov in dropped.get("contributing_providers") or []:
        if prov and prov not in contribs:
            contribs.append(prov)
    keeper["contributing_providers"] = contribs
    evaluate_citation_conflicts(keeper)


def deduplicate_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse explicit DOI versions and same-work preprint/published pairs cleanly."""
    versioned: dict[tuple[str, str, str, int | None], dict[str, Any]] = {}
    unique: list[dict[str, Any]] = []
    for row in rows:
        key = _version_key(row)
        if key is None:
            unique.append(row)
            continue
        prior = versioned.get(key)
        if prior is None:
            versioned[key] = row
        elif (row.get("doi") or "") > (prior.get("doi") or ""):
            _merge_collapsed_row(row, prior)
            versioned[key] = row
        else:
            _merge_collapsed_row(prior, row)
    dedup_rows = unique + list(versioned.values())

    by_work: dict[tuple[str, str], dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for row in dedup_rows:
        authors = row.get("authors") or []
        ntitle = normalize_title(row.get("title") or "")
        if not ntitle or not authors:
            out.append(row)
            continue
        wkey = (ntitle, authors[0]["name"].casefold().strip())
        existing = by_work.get(wkey)
        if existing is None:
            by_work[wkey] = row
            out.append(row)
            continue
        if (
            existing.get("published_vs_preprint") == "preprint"
            and row.get("published_vs_preprint") == "published"
        ):
            idx = out.index(existing)
            _merge_collapsed_row(row, existing)
            by_work[wkey] = row
            out[idx] = row
            continue
        _merge_collapsed_row(existing, row)
    return out


def sort_rows(rows: list[dict[str, Any]], sort_mode: str) -> None:
    """Sort rows deterministically in-place according to validated sort_mode."""
    if sort_mode == "newest":
        rows.sort(key=lambda row: (row["publication_date"] or "", row["paper_id"]), reverse=True)
    elif sort_mode in {"citations", "foundational"}:
        rows.sort(
            key=lambda row: (
                _provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) is not None,
                _provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) or -1,
                row["fwci"] if row.get("fwci") is not None else -1.0,
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "relevance":
        rows.sort(
            key=lambda row: (
                (row.get("relevance_classification") or {}).get("confidence", 0.0),
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "citations_per_year":
        now_year = datetime.now(UTC).year
        rows.sort(
            key=lambda row: (
                _provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) is not None,
                (_provider_citation_count(row, COMPARABLE_CITATION_PROVIDER) or 0)
                / max(1, now_year - (row.get("year") or now_year) + 1),
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "fwci":
        rows.sort(
            key=lambda row: (
                row["fwci"] is not None,
                row["fwci"] if row.get("fwci") is not None else -1.0,
                row["publication_date"] or "",
            ),
            reverse=True,
        )
    elif sort_mode == "open_access":
        rows.sort(
            key=lambda row: (row["is_open_access"] is True, row["publication_date"] or ""),
            reverse=True,
        )
    elif sort_mode == "evidence_completeness":
        rows.sort(
            key=lambda row: (
                row.get("standard_eligible") is True,
                _verified_metadata_fields(row),
                (row.get("relevance_classification") or {}).get("confidence", 0.0),
                row["publication_date"] or "",
            ),
            reverse=True,
        )
