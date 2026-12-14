"""Offline IR evaluation metrics (Recall@k, MRR, nDCG@k) for Archipelago Inference v2."""

from __future__ import annotations

from collections.abc import Iterable
import math


def recall_at_k(ranked_doc_ids: list[str], relevant_doc_ids: set[str], k: int) -> float:
    """Compute Recall@k for one query (0.0 when no relevant documents exist)."""
    if k <= 0 or not relevant_doc_ids:
        return 0.0
    hits = len({doc for doc in ranked_doc_ids[:k] if doc in relevant_doc_ids})
    return round(hits / len(relevant_doc_ids), 6)


def reciprocal_rank(ranked_doc_ids: list[str], relevant_doc_ids: set[str]) -> float:
    """Compute reciprocal rank (1 / 1-based rank of first relevant hit)."""
    for idx, doc in enumerate(ranked_doc_ids, start=1):
        if doc in relevant_doc_ids:
            return round(1.0 / idx, 6)
    return 0.0


def ndcg_at_k(ranked_doc_ids: list[str], graded_qrels: dict[str, float], k: int) -> float:
    """Compute binary or graded nDCG@k using log2(rank + 1) discounting."""
    if k <= 0 or not graded_qrels:
        return 0.0
    dcg = 0.0
    seen: set[str] = set()
    for idx, doc in enumerate(ranked_doc_ids[:k], start=1):
        if doc in seen:
            continue
        seen.add(doc)
        rel = float(graded_qrels.get(doc, 0.0))
        if rel > 0:
            dcg += rel / math.log2(idx + 1)
    ideal_rels = sorted((float(v) for v in graded_qrels.values() if float(v) > 0), reverse=True)[:k]
    idcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(ideal_rels, start=1))
    return round(dcg / idcg, 6) if idcg > 0 else 0.0


def evaluate_ir_batch(
    queries: Iterable[dict[str, object]],
    *,
    k: int = 5,
) -> dict[str, object]:
    """Evaluate a batch of ``{"query_id", "ranked_doc_ids", "qrels"}`` records."""
    recalls: list[float] = []
    mrrs: list[float] = []
    ndcgs: list[float] = []
    per_query: list[dict[str, object]] = []
    for item in queries:
        qid = str(item.get("query_id") or "")
        ranked = [str(d) for d in (item.get("ranked_doc_ids") or [])]  # type: ignore[union-attr]
        raw_qrels = dict(item.get("qrels") or {})  # type: ignore[arg-type]
        graded = {str(d): float(v) for d, v in raw_qrels.items()}
        rel_set = {d for d, v in graded.items() if v > 0}
        rec = recall_at_k(ranked, rel_set, k)
        rr = reciprocal_rank(ranked, rel_set)
        nd = ndcg_at_k(ranked, graded, k)
        recalls.append(rec)
        mrrs.append(rr)
        ndcgs.append(nd)
        per_query.append(
            {"query_id": qid, f"recall@{k}": rec, "mrr": rr, f"ndcg@{k}": nd}
        )
    n = len(per_query) or 1
    return {
        "query_count": len(per_query),
        "k": k,
        f"mean_recall@{k}": round(sum(recalls) / n, 6),
        "mrr": round(sum(mrrs) / n, 6),
        f"mean_ndcg@{k}": round(sum(ndcgs) / n, 6),
        "per_query": per_query,
    }


__all__ = ["evaluate_ir_batch", "ndcg_at_k", "recall_at_k", "reciprocal_rank"]
