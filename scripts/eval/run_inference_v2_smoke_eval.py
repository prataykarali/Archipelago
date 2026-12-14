#!/usr/bin/env python3
"""Run offline Inference v2 smoke evaluation over explicit SYNTHETIC_TEST_FIXTURE_ONLY data.

NEVER reads ``queries_heldout_50.json`` or claims human-verified benchmark scores.
Writes deterministic ``research/architecture/inference_v2/smoke_eval_receipt.json``.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
for p in (str(HOST_INF), str(EVAL_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from engine.envelope import (  # noqa: E402
    SUFFICIENCY_CONFLICTED,
    SUFFICIENCY_INSUFFICIENT,
    SUFFICIENCY_PARTIAL,
    SUFFICIENCY_RETRIEVAL_ERROR,
    SUFFICIENCY_SUFFICIENT,
    SUFFICIENCY_UNVERIFIABLE,
)
from engine.pipeline import InferencePipeline  # noqa: E402
from eval_grounding_abstention import evaluate_grounding_batch  # noqa: E402
from eval_retrieval_ir import evaluate_ir_batch  # noqa: E402


class _SyntheticCatalog:
    def __init__(self, passages: list[dict[str, Any]], *, last_load_error: str = "") -> None:
        self.passages = passages
        self.last_load_error = last_load_error

    def get_retriever(self):
        return None


def _synthetic_passages() -> list[dict[str, Any]]:
    return [
        {
            "doc_id": "ostep/08_paging.pdf",
            "source_id": "ostep_08",
            "source_title": "OSTEP Paging",
            "passage_id": "syn_p1",
            "page": 4,
            "text": "Paging divides virtual memory into fixed-size pages mapped via page tables.",
            "domain": "Operating Systems",
        },
        {
            "doc_id": "ostep/09_tlbs.pdf",
            "source_id": "ostep_09",
            "source_title": "OSTEP TLBs",
            "passage_id": "syn_p2",
            "page": 3,
            "text": "The translation lookaside buffer caches frequent virtual-to-physical page translations.",
            "domain": "Operating Systems",
        },
        {
            "doc_id": "papers/idx_bounds_a.pdf",
            "source_id": "syn_idx_a",
            "source_title": "Index Bounds A",
            "passage_id": "syn_p3",
            "page": 2,
            "text": "Balanced search indexes guarantee logarithmic lookup complexity and never exceed bounded tree depth.",
            "domain": "Database Systems",
        },
        {
            "doc_id": "papers/idx_bounds_b.pdf",
            "source_id": "syn_idx_b",
            "source_title": "Index Bounds B",
            "passage_id": "syn_p4",
            "page": 6,
            "text": "Balanced search indexes guarantee logarithmic lookup complexity and can exceed bounded tree depth on splits.",
            "domain": "Database Systems",
        },
    ]


def run_smoke_eval(
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Execute offline synthetic verification scenarios and persist JSON receipt."""
    cat = _SyntheticCatalog(_synthetic_passages())
    broken_cat = _SyntheticCatalog([], last_load_error="synthetic_io_failure")

    cases = [
        {
            "query_id": "SYN-01",
            "query": "How does paging translate virtual memory using page tables?",
            "expected_state": SUFFICIENCY_SUFFICIENT,
            "qrels": {"ostep/08_paging.pdf": 1.0},
            "catalog": cat,
        },
        {
            "query_id": "SYN-02",
            "query": "How does paging work with page tables and how does quantum annealing optimize?",
            "expected_state": SUFFICIENCY_PARTIAL,
            "qrels": {"ostep/08_paging.pdf": 1.0},
            "catalog": cat,
        },
        {
            "query_id": "SYN-03",
            "query": "How do unknown hyperdimensional zebra protocols route packets?",
            "expected_state": SUFFICIENCY_INSUFFICIENT,
            "qrels": {},
            "catalog": cat,
        },
        {
            "query_id": "SYN-04",
            "query": "How do balanced search indexes behave?",
            "expected_state": SUFFICIENCY_CONFLICTED,
            "qrels": {"papers/idx_bounds_a.pdf": 1.0, "papers/idx_bounds_b.pdf": 1.0},
            "catalog": cat,
        },
        {
            "query_id": "SYN-05",
            "query": "What should I learn before paging as a prerequisite?",
            "expected_state": SUFFICIENCY_UNVERIFIABLE,
            "qrels": {"ostep/08_paging.pdf": 1.0},
            "catalog": cat,
        },
        {
            "query_id": "SYN-06",
            "query": "How does the translation lookaside buffer work?",
            "expected_state": SUFFICIENCY_RETRIEVAL_ERROR,
            "qrels": {},
            "catalog": broken_cat,
        },
    ]

    ir_inputs: list[dict[str, object]] = []
    qa_inputs: list[dict[str, object]] = []
    case_results: list[dict[str, Any]] = []

    for c in cases:
        _txt, env = InferencePipeline.run(c["query"], catalog=c["catalog"])
        observed_state = env.verification_report.final_state
        correct = observed_state == c["expected_state"]
        ranked_docs = [item.doc_id for item in env.qualified_evidence]
        if c["qrels"]:
            ir_inputs.append(
                {"query_id": c["query_id"], "ranked_doc_ids": ranked_docs, "qrels": c["qrels"]}
            )
        qa_inputs.append(
            {
                "query_id": c["query_id"],
                "abstained": env.policy_decision.is_operational,
                "correct": correct,
                "confidence": 0.9 if not env.policy_decision.is_operational else 0.85,
                "lexical_entailment_score": env.verification_report.lexical_entailment_score,
            }
        )
        case_results.append(
            {
                "query_id": c["query_id"],
                "expected_state": c["expected_state"],
                "observed_state": observed_state,
                "template_id": env.policy_decision.template_id,
                "correct": correct,
                "verified_hops": env.sufficiency_assessment.verified_hops,
                "lexical_entailment_score": env.verification_report.lexical_entailment_score,
            }
        )

    receipt = {
        "dataset_tier": "SYNTHETIC_TEST_FIXTURE_ONLY",
        "human_verified": False,
        "entailment_method": "lexical_entailment_proxy_v1",
        "protected_50q_accessed": False,
        "cases": case_results,
        "ir_metrics": evaluate_ir_batch(ir_inputs, k=3),
        "grounding_selective_qa": evaluate_grounding_batch(qa_inputs),
    }

    target = output_path or (
        REPO_ROOT / "research" / "architecture" / "inference_v2" / "smoke_eval_receipt.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    summary = run_smoke_eval()
    print(json.dumps({"dataset_tier": summary["dataset_tier"], "cases": len(summary["cases"])}))
