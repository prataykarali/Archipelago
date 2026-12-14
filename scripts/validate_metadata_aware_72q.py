#!/usr/bin/env python3
"""Read-only validator for research/diagnostics/metadata_aware_72q_v1/.

Checks all 15 Section 9 invariants without mutating any corpus, graph,
frozen evaluation artifact, or deployment target.
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SUITE_DIR = REPO_ROOT / "research" / "diagnostics" / "metadata_aware_72q_v1"
SCRATCH_DIR = Path(
    "/home/pratay-karali/.gemini/antigravity/brain/"
    "7d8b48c4-2805-4dd7-8a1e-6309dea36642/scratch"
)
PASSAGES_JSONL = SCRATCH_DIR / "dl" / "PASSAGES__11f7p0Lg__cumulative_passages.jsonl"
SAFE_INDEX_JSONL = (
    SCRATCH_DIR / "ref" / "graphier" / "sigir2027_verified_v5"
    / "indexes" / "safe_passage_row_index.jsonl"
)

EXPECTED_DELIVERABLES = [
    "RELEASE_AND_METADATA_AUDIT.md",
    "RELEASE_METADATA_RECEIPT.json",
    "DOMAIN_SOURCE_COVERAGE.csv",
    "DIAGNOSTIC_72Q.csv",
    "DIAGNOSTIC_72Q.json",
    "EXPECTED_EVIDENCE_RUBRICS.json",
    "QUESTION_VALIDATION_REPORT.md",
    "QUESTION_COVERAGE_MATRIX.csv",
    "UNSUPPORTED_QUESTION_SLOTS.csv",
    "FINAL_50Q_BENCHMARK_DESIGN.md",
    "COHORT_SEPARATION_AND_LEAKAGE_PLAN.md",
    "SHA256_MANIFEST.json",
    "README.md",
]

REQUIRED_23_FIELDS = [
    "question_id",
    "domain",
    "question_text",
    "question_type",
    "intended_test_dimension",
    "source_document_ids",
    "source_titles",
    "source_revision_or_identity",
    "source_rights_status",
    "evidence_passage_ids",
    "evidence_page_numbers",
    "evidence_hashes",
    "expected_answerability_class",
    "expected_answer_components",
    "expected_citations",
    "expected_relation_type",
    "expected_relation_direction",
    "required_number_of_evidence_sources",
    "expected_abstention_reason",
    "known_limitations",
    "question_authoring_provenance",
    "snapshot_release_id",
    "validation_status",
]

CANONICAL_DOMAIN_NAMES = {
    "Operating Systems",
    "Database Systems",
    "Data Structures and Algorithms",
    "Computer Networks",
    "Compiler Design",
    "Automata and Formal Languages",
    "Mathematics",
    "Probability and Statistics",
    "Cybersecurity",
    "Artificial Intelligence and Machine Learning",
    "Software Engineering",
    "Computer Architecture",
}

FROZEN_SHA256 = {
    "tests/evaluation/golden_queries.yaml": "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3",
    "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv": "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99",
    "tests/evaluation/diagnostic_24q.yaml": "c796d8f450c62e0fadccb63e99a8e457abc58434ccaab0f215f722335e51b4ae",
    "research/d5_sigir_evaluation/queries_heldout_50.json": "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a",
    "research/d5_sigir_evaluation/passage_qrels.json": "b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2",
    "research/d5_sigir_evaluation/qrels.tsv": "ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1",
    "host_inference/fixtures/okf_graph.json": "9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76",
    "host_inference/fixtures/okf_graph_v2_d14.json": "4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac",
    "host_inference/fixtures/okf_graph_metadata_v4_3.json": "939cc30a68cb0d0aed6e0ad0f69e29af0d7943ac263ad2f74c349e15dbaaefed",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm_tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def validate_suite(
    suite_dir: Path = SUITE_DIR,
    *,
    require_scratch: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Deliverables presence
    for name in EXPECTED_DELIVERABLES:
        if not (suite_dir / name).is_file():
            errors.append(f"Missing deliverable: {name}")

    if errors:
        return {"valid": False, "errors": errors, "warnings": warnings}

    # 2. Load JSON + CSV + Rubrics
    suite_json = json.loads((suite_dir / "DIAGNOSTIC_72Q.json").read_text(encoding="utf-8"))
    questions: list[dict[str, Any]] = suite_json.get("questions", [])
    rubrics_doc = json.loads((suite_dir / "EXPECTED_EVIDENCE_RUBRICS.json").read_text(encoding="utf-8"))
    rubrics: dict[str, Any] = rubrics_doc.get("rubrics", {})

    with (suite_dir / "DIAGNOSTIC_72Q.csv").open(encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))

    if len(questions) != 72:
        errors.append(f"Expected 72 question slots in JSON, got {len(questions)}")
    if len(csv_rows) != 72:
        errors.append(f"Expected 72 question slots in CSV, got {len(csv_rows)}")

    # 3. Unique IDs, domain assignments, required 23 fields, CSV<->JSON parity
    qids = [q.get("question_id") for q in questions]
    if len(qids) != len(set(qids)):
        errors.append("Duplicate question_id detected")
    if [r.get("question_id") for r in csv_rows] != qids:
        errors.append("CSV question_id ordering/values differ from JSON")

    dom_counts = collections.Counter(q.get("domain") for q in questions)
    if set(dom_counts.keys()) != CANONICAL_DOMAIN_NAMES or any(v != 6 for v in dom_counts.values()):
        errors.append(f"Domain assignment mismatch (expected 6 per 12 domains): {dict(dom_counts)}")

    for q in questions:
        qid = q.get("question_id", "UNKNOWN")
        for field in REQUIRED_23_FIELDS:
            if field not in q:
                errors.append(f"{qid}: missing required field {field}")
        if q.get("serving_eligible") is not False:
            errors.append(f"{qid}: serving_eligible must be False")
        if q.get("evidence_qualified") is not False:
            errors.append(f"{qid}: evidence_qualified must be False")
        if q.get("accepted_graph_edge_used") is not False:
            errors.append(f"{qid}: accepted_graph_edge_used must be False")

        st = q.get("validation_status")
        qtype_code = q.get("question_type_code")
        if qtype_code == "D" and st != "NOT_SUPPORTED_BY_SNAPSHOT":
            errors.append(f"{qid}: Type D graph question must be NOT_SUPPORTED_BY_SNAPSHOT when accepted edges = 0")

        if st == "VALID_DEV_STAGED_DIAGNOSTIC":
            if qid not in rubrics:
                errors.append(f"{qid}: missing rubric entry")
            if not q.get("evidence_passage_ids"):
                errors.append(f"{qid}: valid dev-staged question missing evidence_passage_ids")
            if len(q["evidence_passage_ids"]) != len(q.get("evidence_hashes", [])):
                errors.append(f"{qid}: evidence_passage_ids length != evidence_hashes length")
            if len(q["evidence_passage_ids"]) != len(q.get("evidence_page_numbers", [])):
                errors.append(f"{qid}: evidence_passage_ids length != evidence_page_numbers length")
            if qtype_code == "E":
                if len(set(q["evidence_passage_ids"])) < 2:
                    errors.append(f"{qid}: Type E multi-hop must cite >= 2 distinct passages")
                if not str(q.get("multi_hop_necessity_rationale") or "").strip():
                    errors.append(f"{qid}: Type E missing multi_hop_necessity_rationale")
            if qtype_code == "C" and len(set(q.get("source_document_ids", []))) < 2:
                errors.append(f"{qid}: Type C comparison must cite >= 2 distinct verified sources")
        elif st == "VALID_ABSTENTION_DIAGNOSTIC":
            if qid not in rubrics:
                errors.append(f"{qid}: missing rubric entry")
            if not str(q.get("expected_abstention_reason") or "").strip():
                errors.append(f"{qid}: Type F abstention missing expected_abstention_reason")
            if rubrics.get(qid, {}).get("should_abstain") is not True:
                errors.append(f"{qid}: Type F rubric should_abstain must be True")

    # 4. Rubrics completeness
    for qid, rub in rubrics.items():
        for rk in (
            "atomic_claims",
            "forbidden_claims",
            "incorrect_citation_criteria",
            "direction_error_criteria",
            "unsupported_reasoning_criteria",
        ):
            if rk not in rub or not rub[rk]:
                errors.append(f"Rubric {qid}: missing or empty {rk}")

    # 5. Identity reconciliation verification (from tracked PHASE4_IDENTITY_RECONCILIATION.csv & PHASE4_RIGHTS_REVIEW.csv)
    with (REPO_ROOT / "PHASE4_IDENTITY_RECONCILIATION.csv").open(encoding="utf-8") as f:
        id_by_src = {}
        for r in csv.DictReader(f):
            if r["source_id"] not in id_by_src:
                id_by_src[r["source_id"]] = r["resolution_status"]
    with (REPO_ROOT / "PHASE4_RIGHTS_REVIEW.csv").open(encoding="utf-8") as f:
        rights_by_src = {r["source_id"]: r for r in csv.DictReader(f)}

    for q in questions:
        if q.get("validation_status") != "VALID_DEV_STAGED_DIAGNOSTIC":
            continue
        for sid in q.get("source_ids", []):
            res_st = id_by_src.get(sid)
            if res_st not in ("ALREADY_HAS_DOCUMENT_ID", "PROPOSED_EXACT_SHA_BACKFILL"):
                errors.append(f"{q['question_id']}: source {sid} lacks verified pinned document identity ({res_st})")
            cat = rights_by_src.get(sid, {}).get("fix01h_category")
            if cat in (None, "UNRESOLVED_SOURCE_SCOPE", "MATERIAL_OR_EDITION_REVIEW", "HAILPERIN_DERIVATIVE_CONDITIONAL"):
                errors.append(f"{q['question_id']}: source {sid} has blocking rights category {cat}")

    # 6. Protected 50Q disjointness check (never outputs 50Q text)
    q50 = json.loads((REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json").read_text(encoding="utf-8"))
    qrels50 = json.loads((REPO_ROOT / "research/d5_sigir_evaluation/passage_qrels.json").read_text(encoding="utf-8"))
    q50_texts = [str(x.get("query") or x.get("question") or "") for x in q50]
    q50_lower = {t.strip().lower() for t in q50_texts}
    q50_toks = [_norm_tokens(t) for t in q50_texts]
    q50_pids: set[str] = set()
    for k, v in qrels50.items():
        if k == "metadata":
            continue
        if isinstance(v, dict):
            q50_pids.update(v.keys())
        elif isinstance(v, list):
            for x in v:
                q50_pids.add(x["passage_id"] if isinstance(x, dict) else str(x))

    for q in questions:
        if q.get("validation_status") == "NOT_SUPPORTED_BY_SNAPSHOT":
            continue
        qt = q["question_text"].strip().lower()
        if qt in q50_lower:
            errors.append(f"{q['question_id']}: exact match with Protected 50Q")
        rtok = _norm_tokens(qt)
        for idx, pt in enumerate(q50_toks):
            j = len(rtok & pt) / (len(rtok | pt) or 1)
            if j >= 0.50:
                errors.append(f"{q['question_id']}: high Jaccard ({j:.2f}) against Protected 50Q[{idx}]")
        overlap_pids = set(q.get("evidence_passage_ids", [])) & q50_pids
        if overlap_pids:
            errors.append(f"{q['question_id']}: overlaps Protected 50Q passage_qrels IDs")

    # 7. Private scratch verification (passage existence, safe_pids, page & hash parity, zero 60-char text leak)
    scratch_verified = False
    if PASSAGES_JSONL.is_file() and SAFE_INDEX_JSONL.is_file():
        scratch_verified = True
        safe_pids = {
            json.loads(line)["passage_id"]
            for line in SAFE_INDEX_JSONL.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        needed_pids = {
            pid
            for q in questions
            if q.get("validation_status") == "VALID_DEV_STAGED_DIAGNOSTIC"
            for pid in q.get("evidence_passage_ids", [])
        }
        found_passages: dict[str, dict[str, Any]] = {}
        all_suite_text = "\n".join(
            (suite_dir / name).read_text(encoding="utf-8")
            for name in EXPECTED_DELIVERABLES
        )
        # Scan cumulative_passages for exact needed pids AND >=60-char verbatim snippet leaks
        leak_chunks: list[tuple[str, str]] = []
        with PASSAGES_JSONL.open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                pid = r["passage_id"]
                if pid in needed_pids:
                    found_passages[pid] = r
                # Check middle 70-char window from passage text against tracked suite files
                txt = re.sub(r"\s+", " ", r.get("text", "")).strip()
                if len(txt) >= 120:
                    mid = len(txt) // 2
                    probe = txt[mid - 30 : mid + 35]
                    if len(probe) >= 60 and probe in all_suite_text:
                        leak_chunks.append((pid, r["source_id"]))

        if leak_chunks:
            errors.append(f"Verbatim source passage substring detected in tracked deliverables: {leak_chunks[:5]}")

        for q in questions:
            if q.get("validation_status") != "VALID_DEV_STAGED_DIAGNOSTIC":
                continue
            qid = q["question_id"]
            for pid, pg, h in zip(
                q["evidence_passage_ids"],
                q["evidence_page_numbers"],
                q["evidence_hashes"],
                strict=True,
            ):
                if pid not in safe_pids:
                    errors.append(f"{qid}: passage {pid} is NOT in safe_passage_row_index (quarantined)")
                pr = found_passages.get(pid)
                if not pr:
                    errors.append(f"{qid}: passage {pid} not found in pinned cumulative_passages.jsonl")
                    continue
                if int(pr["page"]) != int(pg):
                    errors.append(f"{qid}: passage {pid} page mismatch ({pg} != {pr['page']})")
                if str(pr["text_sha256"]) != str(h):
                    errors.append(f"{qid}: passage {pid} text_sha256 mismatch")
    else:
        if require_scratch:
            errors.append("Local scratch corpus files missing while require_scratch=True")
        else:
            warnings.append("Scratch PASSAGES JSONL absent; skipped raw passage hash & leak scan")

    # 8. SHA256_MANIFEST.json parity
    manifest = json.loads((suite_dir / "SHA256_MANIFEST.json").read_text(encoding="utf-8"))
    m_files: dict[str, dict[str, Any]] = manifest.get("files", {})
    for name in EXPECTED_DELIVERABLES:
        if name == "SHA256_MANIFEST.json":
            continue
        rel = str((suite_dir / name).relative_to(REPO_ROOT))
        if rel not in m_files:
            errors.append(f"SHA256_MANIFEST missing {rel}")
            continue
        actual_sha = sha256_file(suite_dir / name)
        if m_files[rel].get("sha256") != actual_sha:
            errors.append(f"SHA256_MANIFEST mismatch on {rel}")

    # 9. Frozen evaluation & OKF SHA-256 verification
    for rel, exp in FROZEN_SHA256.items():
        actual = sha256_file(REPO_ROOT / rel)
        if actual != exp:
            errors.append(f"Frozen artifact modified: {rel}")

    valid_n = sum(1 for q in questions if q.get("validation_status") != "NOT_SUPPORTED_BY_SNAPSHOT")
    dev_n = sum(1 for q in questions if q.get("validation_status") == "VALID_DEV_STAGED_DIAGNOSTIC")
    ab_n = sum(1 for q in questions if q.get("validation_status") == "VALID_ABSTENTION_DIAGNOSTIC")
    unsup_n = sum(1 for q in questions if q.get("validation_status") == "NOT_SUPPORTED_BY_SNAPSHOT")

    return {
        "valid": len(errors) == 0,
        "suite_dir": str(suite_dir),
        "total_slots": len(questions),
        "valid_questions_total": valid_n,
        "valid_dev_staged_diagnostic": dev_n,
        "valid_abstention_diagnostic": ab_n,
        "not_supported_by_snapshot": unsup_n,
        "scratch_verified": scratch_verified,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate metadata_aware_72q_v1 diagnostic suite")
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    parser.add_argument("--require-scratch", action="store_true", help="Fail if private scratch passages are unavailable")
    args = parser.parse_args()

    res = validate_suite(require_scratch=args.require_scratch)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"valid={res['valid']} total={res['total_slots']} valid_q={res['valid_questions_total']} unsupported={res['not_supported_by_snapshot']} errors={len(res['errors'])}")
        for e in res["errors"]:
            print(f"ERROR: {e}", file=sys.stderr)
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
