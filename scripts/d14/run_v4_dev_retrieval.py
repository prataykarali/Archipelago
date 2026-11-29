"""Record exposed development-query lexical retrieval against the current V4 draft."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from archipelago.inference.dense_retriever import HybridPassageRetriever

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
SPEC = ROOT / "docs/reports/d14/D14_10_EIGHT_QUERY_DEV_CHALLENGE_NEW_V1.json"
OUT = CORPUS / "eight_query_dev_retrieval_NEW_V2.json"
TOP_K = 5


def main() -> None:
    """Write retrieval hits and exact corpus identity without support judgments."""
    manifest = json.loads((CORPUS / "manifest.json").read_text())
    passages_bytes = (CORPUS / "passages.jsonl").read_bytes()
    actual_sha = hashlib.sha256(passages_bytes).hexdigest()
    if actual_sha != manifest["passages_sha256"]:
        raise ValueError("V4 draft checksum mismatch")
    passages = [json.loads(line) for line in passages_bytes.splitlines()]
    spec = json.loads(SPEC.read_text())
    retriever = HybridPassageRetriever(
        passages,
        corpus_version=manifest["corpus_version"],
        enable_dense=False,
    )
    results = []
    for query in spec["queries"]:
        retrieval = retriever.retrieve(query["query"], top_k=TOP_K, mode="bm25")
        hits = [
            {
                "rank": rank,
                "passage_id": hit.passage["passage_id"],
                "doc_id": hit.passage["doc_id"],
                "domain": hit.passage["domain"],
                "source_title": hit.passage["source_title"],
                "score": hit.score,
            }
            for rank, hit in enumerate(retrieval.hits, 1)
        ]
        results.append(
            {
                "id": query["id"],
                "query": query["query"],
                "target_domain": query["domain"],
                "target_domain_hits_top5": sum(hit["domain"] == query["domain"] for hit in hits),
                "method": retrieval.method,
                "top5": hits,
            }
        )
    report = {
        "status": "EXPOSED_DEVELOPMENT_RETRIEVAL_ONLY",
        "corpus_sha256": actual_sha,
        "checksum_verified": True,
        "dense_available": False,
        "heldout_used": False,
        "human_judgments": False,
        "method": "bm25_lexical",
        "limitations": [
            "Top-five domain hits do not establish semantic support or answer quality.",
            "This does not test generation, citation rendering, or hosted behavior.",
            "The V4 corpus is a draft and is not authorized for staging.",
        ],
        "results": results,
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
