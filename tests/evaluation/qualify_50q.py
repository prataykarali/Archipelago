"""Protected 50Q qualification gate checker (non-mutating; never exposes raw 50Q text).

Usage:
    python -m tests.evaluation.qualify_50q
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = REPO_ROOT / "docs" / "stabilization" / "runs"

PROTECTED_50Q_PATH = REPO_ROOT / "research" / "d5_sigir_evaluation" / "queries_heldout_50.json"
PROTECTED_50Q_SHA256 = "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a"

PASSAGE_QRELS_PATH = REPO_ROOT / "research" / "d5_sigir_evaluation" / "passage_qrels.json"
PASSAGE_QRELS_SHA256 = "b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2"

QRELS_TSV_PATH = REPO_ROOT / "research" / "d5_sigir_evaluation" / "qrels.tsv"
QRELS_TSV_SHA256 = "ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1"

DAY6_PATH = REPO_ROOT / "tests" / "evaluation" / "golden_queries.yaml"
D10_PATH = REPO_ROOT / "docs" / "sigir" / "D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv"
DIAG24_PATH = REPO_ROOT / "tests" / "evaluation" / "diagnostic_24q.yaml"
MANIFEST_PATH = REPO_ROOT / "host_inference" / "release_manifest.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text.lower())).strip()


def evaluate_qualification() -> dict[str, Any]:
    """Run all protected 50Q qualification gates and return structured status."""
    q50_sha = _sha256(PROTECTED_50Q_PATH)
    pq_sha = _sha256(PASSAGE_QRELS_PATH)
    tsv_sha = _sha256(QRELS_TSV_PATH)
    hashes_ok = (
        q50_sha == PROTECTED_50Q_SHA256
        and pq_sha == PASSAGE_QRELS_SHA256
        and tsv_sha == QRELS_TSV_SHA256
    )

    q50 = json.loads(PROTECTED_50Q_PATH.read_text(encoding="utf-8"))
    pqrels = json.loads(PASSAGE_QRELS_PATH.read_text(encoding="utf-8"))
    q50_norms = {_norm(str(item.get("query") or "")) for item in q50 if isinstance(item, dict)}

    day6_norms = {
        _norm(str(item.get("question") or ""))
        for item in yaml.safe_load(DAY6_PATH.read_text(encoding="utf-8"))
        if isinstance(item, dict)
    }
    with D10_PATH.open("r", encoding="utf-8", newline="") as handle:
        d10_norms = {_norm(str(row.get("query") or "")) for row in csv.DictReader(handle)}
    diag24_norms = (
        {
            _norm(str(item.get("query") or ""))
            for item in (yaml.safe_load(DIAG24_PATH.read_text(encoding="utf-8")) or {}).get(
                "queries", []
            )
            if isinstance(item, dict)
        }
        if DIAG24_PATH.is_file()
        else set()
    )

    overlap_day6 = len(q50_norms & day6_norms)
    overlap_d10 = len(q50_norms & d10_norms)
    overlap_diag24 = len(q50_norms & diag24_norms)

    # Also detect documented near-duplicate/entity overlaps (IDs audited) & production UI verbatim leaks
    documented_near_overlaps = {
        "day6_contaminated_ids": ["DAY6-22", "DAY6-24"],
        "diag24_near_overlap_ids": ["DIAG24-08", "DIAG24-14"],
    }
    ui_sugg_path = REPO_ROOT / "host_inference" / "ui" / "js" / "22-welcome-suggestions.js"
    ui_verbatim_leaks = 0
    if ui_sugg_path.is_file():
        ui_norm = _norm(ui_sugg_path.read_text(encoding="utf-8"))
        ui_verbatim_leaks = sum(1 for q in q50_norms if q and q in ui_norm)

    has_gold_answer = sum(1 for item in q50 if isinstance(item, dict) and item.get("gold_answer"))
    has_gold_cites = sum(1 for item in q50 if isinstance(item, dict) and item.get("gold_citations"))
    supported_count = sum(1 for item in q50 if isinstance(item, dict) and item.get("is_supported"))
    unsupported_count = len(q50) - supported_count
    qrels_pos_count = int(
        (pqrels.get("metadata") or {}).get("total_positive_labels")
        if isinstance(pqrels, dict)
        else len(pqrels)
    )

    manifest = (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.is_file() else {}
    )
    retrieval_cfg = manifest.get("retrieval_config") if isinstance(manifest, dict) else {}
    graph_cfg = manifest.get("graph_database_version") if isinstance(manifest, dict) else {}
    serving_eligible_passages = int((retrieval_cfg or {}).get("v5_serving_eligible_passages") or 0)
    accepted_edges = int((graph_cfg or {}).get("v5_accepted_semantic_edges") or 0)

    gates = {
        "frozen_hashes_intact": hashes_ok,
        "zero_diagnostic_leakage": (
            overlap_day6
            + overlap_d10
            + overlap_diag24
            + ui_verbatim_leaks
            + len(documented_near_overlaps["day6_contaminated_ids"])
            + len(documented_near_overlaps["diag24_near_overlap_ids"])
        )
        == 0,
        "zero_ui_verbatim_leakage": ui_verbatim_leaks == 0,
        "v5_corpus_serving_eligible": serving_eligible_passages > 0,
        "human_gold_answers_complete": has_gold_answer == len(q50),
        "human_gold_citations_complete": has_gold_cites == len(q50),
        "human_qrels_available": False,  # 445 algorithmic candidate qrels only
        "arm_d_qualified_graph_available": accepted_edges > 0,
    }

    blocking_reasons = []
    if not gates["frozen_hashes_intact"]:
        blocking_reasons.append("FROZEN_HASH_MISMATCH")
    if not gates["zero_diagnostic_leakage"]:
        blocking_reasons.append("DIAGNOSTIC_SET_OVERLAP_DETECTED")
    if not gates["v5_corpus_serving_eligible"]:
        blocking_reasons.append("ZERO_V5_SERVING_ELIGIBLE_PASSAGES")
    if not gates["human_gold_answers_complete"]:
        blocking_reasons.append(f"MISSING_HUMAN_GOLD_ANSWERS ({has_gold_answer}/{len(q50)})")
    if not gates["human_gold_citations_complete"]:
        blocking_reasons.append(f"MISSING_HUMAN_GOLD_CITATIONS ({has_gold_cites}/{len(q50)})")
    if not gates["human_qrels_available"]:
        blocking_reasons.append(f"ALGORITHMIC_QRELS_ONLY ({qrels_pos_count} positive labels)")
    if not gates["arm_d_qualified_graph_available"]:
        blocking_reasons.append("ARM_D_UNAVAILABLE_ZERO_ACCEPTED_GRAPH_EDGES")

    status = "QUALIFIED" if all(gates.values()) else "NOT_QUALIFIED"
    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "status": status,
        "instrument_hashes": {
            "queries_heldout_50.json": {"actual": q50_sha, "expected": PROTECTED_50Q_SHA256},
            "passage_qrels.json": {"actual": pq_sha, "expected": PASSAGE_QRELS_SHA256},
            "qrels.tsv": {"actual": tsv_sha, "expected": QRELS_TSV_SHA256},
        },
        "counts": {
            "total_questions": len(q50),
            "nominally_supported": supported_count,
            "unsupported": unsupported_count,
            "v5_answerable": 0,
            "human_gold_answers": has_gold_answer,
            "human_gold_citations": has_gold_cites,
            "algorithmic_candidate_qrels": qrels_pos_count,
            "v5_serving_eligible_passages": serving_eligible_passages,
            "v5_accepted_semantic_edges": accepted_edges,
        },
        "exact_normalized_overlaps": {
            "with_day6_36q": overlap_day6,
            "with_d10_36q": overlap_d10,
            "with_diagnostic_24q": overlap_diag24,
        },
        "experimental_arms": {
            "A_ordinary_abstention": "IMPLEMENTED_DIAGNOSTIC_ONLY",
            "B_unrestricted_graph_sim": "BLOCKED_FROM_SERVING",
            "C_related_concept_retry": "IMPLEMENTED_FIXTURE_ONLY",
            "D_evidence_qualified_post_abstention": (
                "UNAVAILABLE" if accepted_edges == 0 else "AVAILABLE"
            ),
        },
        "gates": gates,
        "blocking_reasons": blocking_reasons,
    }


def main() -> int:
    result = evaluate_qualification()
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RUNS_DIR / f"qualify_50q_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"50Q Qualification Gate: {result['status']}")
    print(f"Blocking reasons: {result['blocking_reasons']}")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
