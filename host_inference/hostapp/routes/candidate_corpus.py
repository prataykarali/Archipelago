"""Expose the active bounded corpus without legacy library records."""

from __future__ import annotations

from collections import Counter
import random
import re
from typing import Any

VERSION_PREFIX = "corpus_v4_3_"
DOMAIN_KEYS = {
    "AI & Machine Learning": "ai",
    "Database Systems": "dbms",
    "Information Security": "sec",
    "Operating Systems": "os",
    "Software Engineering": "se",
}
def _domain_key(domain: str) -> str:
    """Map a dataset domain label to a stable key.

    DOMAIN_KEYS only covers domains that existed in the bounded V4.3 corpus. Hard-indexing
    it (or defaulting to 'ai') either raised KeyError or silently filed unknown domains
    under AI, so any label outside that map now gets a deterministic slug.
    """
    known = DOMAIN_KEYS.get(domain)
    if known:
        return known
    return re.sub(r"[^a-z0-9]+", "_", domain.lower()).strip("_") or "other"


QUESTIONS = (
    "How does multi-head attention work?",
    "How does PostgreSQL transaction isolation work?",
    "What is SQLite write-ahead logging?",
    "How does virtual memory address translation work?",
    "How should encryption keys be managed?",
    "How does scaled dot-product attention compute context weights?",
    "Why does multi-version concurrency control prevent read locks in PostgreSQL?",
    "How does SQLite recover committed pages after a crash using the WAL file?",
    "What is the role of the translation lookaside buffer during paging?",
    "How does CPU scheduling balance turnaround time and response time?",
    "What cryptographic properties distinguish symmetric ciphers from asymmetric signatures?",
    "How do modular interfaces reduce coupling in software architecture?",
)


def active_passages(catalog: Any) -> list[dict[str, Any]] | None:
    """Return checked V4.3 records, or None for a different runtime corpus."""
    info = getattr(catalog, "candidate_passages_info", {}) or {}
    if not str(info.get("corpus_version") or "").startswith(VERSION_PREFIX):
        return None
    if not info.get("checksum_verified"):
        return []
    return list(getattr(catalog, "passages", []))


def catalog_payload(passages: list[dict[str, Any]], version: str, sha256: str) -> dict:
    """Build source cards from the actual loaded, checksum-verified passages."""
    documents = []
    seen = set()
    counts = Counter(p["domain"] for p in passages)
    for passage in passages:
        doc_id = passage["doc_id"]
        if doc_id in seen:
            continue
        seen.add(doc_id)
        domain = passage["domain"]
        documents.append(
            {
                "id": doc_id,
                "title": passage["source_title"],
                "authors": passage["authors"],
                "dom": _domain_key(domain),
                "dom_label": domain,
                "collection": version,
                "book_type": "reference",
                "source_kind": "verified_full_text_passage",
                "evidence_state": "retrieved_unassessed",
                "source_url": passage["source_url"],
                "open_url": passage["source_url"],
                "license_name": passage["license"],
                "license_url": passage["license_url"],
                "attribution_notice": passage["attribution_notice"],
                "clickable": True,
                "topics": [domain],
            }
        )
    return {
        "corpus_version": version,
        "corpus_sha256": sha256,
        "documents": documents,
        "total": len(documents),
        "domains": [
            {
                "key": _domain_key(domain),
                "label": domain,
                "count": sum(d["dom_label"] == domain for d in documents),
                "passage_count": count,
            }
            for domain, count in sorted(counts.items())
        ],
        "evidence_scope": "bounded_passages_only",
    }


def corpus_transparency_summary(graph: Any = None, legacy_version: str = "", legacy_docs: int = 0, legacy_passages: int = 0) -> dict[str, Any]:
    """Return explicit multi-tier corpus & graph eligibility counts without conflating populations."""
    graph_nodes = len(getattr(graph, "nodes", {}) or {})
    return {
        "legacy_candidate_corpus": {
            "version": legacy_version or "corpus_v4_3_minimum_retest_candidate",
            "documents": legacy_docs,
            "passages": legacy_passages,
            "status": "LEGACY_BOUNDED_CANDIDATE",
        },
        "v5_candidate_corpus": {
            "release_id": "460654496f423d88",
            "declared_pdfs": 105,
            "ingested_sources": 80,
            "candidate_passages": 23352,
            "dev_staged_passages": 13504,
            "quarantined_passages": 9848,
        },
        "rights_qualified_sources": 61,
        "evidence_qualified_passages": 0,
        "serving_eligible_passages": 0,
        "accepted_semantic_edges": 0,
        "isolated_fixture_graph": {
            "version": getattr(graph, "graph_artifact_version", "graph_v2_d14"),
            "concepts": graph_nodes,
            "active_edges": 1766,
            "human_verified_edges": 0,
        },
        "notice": (
            f"Active chat retrieval uses {legacy_passages} legacy bounded passages across "
            f"{legacy_docs} documents. The V5 corpus (23,352 candidate passages / 80 ingested "
            "sources / 105 declared PDFs) currently has 0 evidence-qualified passages, "
            "0 serving-eligible passages, and 0 accepted semantic graph edges."
        ),
    }


def suggestions_payload(
    passages: list[dict[str, Any]],
    version: str,
    sha256: str,
    graph: Any,
    *,
    seed: int | None = None,
    count: int = 5,
) -> dict:
    """Show only evidenced domains and deterministic-shuffled bounded dev questions."""
    counts = Counter(p["domain"] for p in passages)
    doc_count = len({p["doc_id"] for p in passages})
    pool = list(QUESTIONS)
    if seed is not None:
        random.Random(seed).shuffle(pool)
    selected_questions = pool[: max(0, min(count, len(pool)))] if seed is not None else pool
    return {
        "corpus_version": version,
        "corpus_sha256": sha256,
        "graph_version": getattr(graph, "graph_artifact_version", "unknown"),
        "graph_sha256": getattr(graph, "graph_sha256", ""),
        "total_concepts": len(getattr(graph, "nodes", {})),
        "total_open_docs": doc_count,
        "knowledge_areas": [
            {
                "label": domain,
                "passage_count": count,
                "coverage_tier": "bounded_full_text",
            }
            for domain, count in sorted(counts.items())
        ],
        "corpus_transparency": corpus_transparency_summary(
            graph=graph,
            legacy_version=version,
            legacy_docs=doc_count,
            legacy_passages=len(passages),
        ),
        "suggested_questions": selected_questions,
        "evidence_scope": (
            f"{len(counts)} domains with {len(passages)} legacy bounded passages "
            "(V5: 23,352 candidate passages, 0 serving-eligible, 0 accepted semantic edges)"
        ),
    }
