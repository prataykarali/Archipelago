"""Expose the active bounded corpus without legacy library records."""

from __future__ import annotations

from collections import Counter
from typing import Any

VERSION_PREFIX = "corpus_v4_3_"
DOMAIN_KEYS = {
    "AI & Machine Learning": "ai",
    "Database Systems": "dbms",
    "Information Security": "sec",
    "Operating Systems": "os",
    "Software Engineering": "se",
}
QUESTIONS = (
    "How does multi-head attention work?",
    "How does PostgreSQL transaction isolation work?",
    "What is SQLite write-ahead logging?",
    "How does virtual memory address translation work?",
    "How should encryption keys be managed?",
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
                "dom": DOMAIN_KEYS.get(domain, "ai"),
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
                "key": DOMAIN_KEYS[domain],
                "label": domain,
                "count": sum(d["dom_label"] == domain for d in documents),
                "passage_count": count,
            }
            for domain, count in sorted(counts.items())
        ],
        "evidence_scope": "bounded_passages_only",
    }


def suggestions_payload(
    passages: list[dict[str, Any]], version: str, sha256: str, graph: Any
) -> dict:
    """Show only evidenced domains and bounded development questions."""
    counts = Counter(p["domain"] for p in passages)
    return {
        "corpus_version": version,
        "corpus_sha256": sha256,
        "graph_version": getattr(graph, "graph_artifact_version", "unknown"),
        "graph_sha256": getattr(graph, "graph_sha256", ""),
        "total_concepts": len(getattr(graph, "nodes", {})),
        "total_open_docs": len({p["doc_id"] for p in passages}),
        "knowledge_areas": [
            {
                "label": f"{domain} — {count} passages",
                "passage_count": count,
                "coverage_tier": "bounded_full_text",
            }
            for domain, count in sorted(counts.items())
        ],
        "suggested_questions": list(QUESTIONS),
        "evidence_scope": "5 domains with bounded passages; graph concepts outside this scope remain unsupported",
    }
