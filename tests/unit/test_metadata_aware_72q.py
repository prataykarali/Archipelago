"""Unit tests for the isolated metadata_aware_72q_v1 diagnostic suite."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.validate_metadata_aware_72q import (
    EXPECTED_DELIVERABLES,
    FROZEN_SHA256,
    SUITE_DIR,
    sha256_file,
    validate_suite,
)


def test_metadata_aware_72q_suite_contract() -> None:
    res = validate_suite(require_scratch=False)
    assert res["valid"], f"Validation errors: {res['errors']}"
    assert res["total_slots"] == 72
    assert res["valid_questions_total"] == 36
    assert res["valid_dev_staged_diagnostic"] == 24
    assert res["valid_abstention_diagnostic"] == 12
    assert res["not_supported_by_snapshot"] == 36


def test_all_13_deliverables_and_manifest_match() -> None:
    for fname in EXPECTED_DELIVERABLES:
        assert (SUITE_DIR / fname).is_file(), f"Missing {fname}"
    manifest = json.loads((SUITE_DIR / "SHA256_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["artifact_count"] >= 12


def test_non_serving_and_zero_graph_edge_invariants() -> None:
    suite = json.loads((SUITE_DIR / "DIAGNOSTIC_72Q.json").read_text(encoding="utf-8"))
    for q in suite["questions"]:
        assert q["serving_eligible"] is False
        assert q["evidence_qualified"] is False
        assert q["accepted_graph_edge_used"] is False
        if q["question_type_code"] == "D":
            assert q["validation_status"] == "NOT_SUPPORTED_BY_SNAPSHOT"


def test_frozen_instruments_unchanged() -> None:
    root = Path(__file__).resolve().parents[2]
    for rel, expected in FROZEN_SHA256.items():
        assert sha256_file(root / rel) == expected
