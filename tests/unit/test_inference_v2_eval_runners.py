"""Unit tests for Gate E offline IR, grounding proxy, and selective-QA evaluation runners."""

from __future__ import annotations

import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from eval_grounding_abstention import (  # noqa: E402
    compute_selective_qa_metrics,
    evaluate_grounding_batch,
)
from eval_retrieval_ir import (  # noqa: E402
    evaluate_ir_batch,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
)
from run_inference_v2_smoke_eval import run_smoke_eval  # noqa: E402


def test_ir_metric_calculations_exact() -> None:
    assert recall_at_k(["d1", "d2", "d3"], {"d2", "d4"}, 3) == 0.5
    assert reciprocal_rank(["d1", "d2", "d3"], {"d2", "d3"}) == 0.5
    assert ndcg_at_k(["d1", "d2"], {"d1": 1.0, "d2": 1.0}, 2) == 1.0

    batch = evaluate_ir_batch(
        [
            {"query_id": "q1", "ranked_doc_ids": ["a", "b"], "qrels": {"a": 1.0}},
            {"query_id": "q2", "ranked_doc_ids": ["x", "b"], "qrels": {"b": 1.0}},
        ],
        k=2,
    )
    assert batch["mean_recall@2"] == 1.0
    assert batch["mrr"] == 0.75


def test_selective_qa_aurc_and_ece_exact() -> None:
    metrics = compute_selective_qa_metrics(
        [
            {"confidence": 0.95, "abstained": False, "correct": True},
            {"confidence": 0.90, "abstained": False, "correct": True},
            {"confidence": 0.60, "abstained": True, "correct": True},
            {"confidence": 0.20, "abstained": False, "correct": False},
        ]
    )
    assert metrics["coverage"] == 0.75
    assert metrics["aurc"] >= 0.0
    assert 0.0 <= metrics["ece"] <= 1.0

    gb = evaluate_grounding_batch(
        [{"confidence": 0.9, "abstained": False, "correct": True, "lexical_entailment_score": 0.8}]
    )
    assert gb["entailment_method"] == "lexical_entailment_proxy_v1"
    assert gb["human_verified"] is False


def test_smoke_eval_receipt_synthetic_only(tmp_path: Path) -> None:
    out_file = tmp_path / "smoke.json"
    receipt = run_smoke_eval(output_path=out_file)
    assert out_file.is_file()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["dataset_tier"] == "SYNTHETIC_TEST_FIXTURE_ONLY"
    assert loaded["human_verified"] is False
    assert loaded["protected_50q_accessed"] is False
    assert loaded["entailment_method"] == "lexical_entailment_proxy_v1"
    assert len(receipt["cases"]) == 6
    assert all(case["correct"] is True for case in receipt["cases"])
