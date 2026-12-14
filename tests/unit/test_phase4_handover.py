"""Unit tests for Phase 4 identity, domain, blinding, and evaluation metrics."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


@pytest.mark.unit
def test_phase4_identity_reconciliation_invariants() -> None:
    """Identity reconciliation sums cleanly to 23,352 with zero guessed backfills."""
    ver = json.loads((REPO_ROOT / "PHASE4_IDENTITY_VERIFICATION.json").read_text(encoding="utf-8"))
    rec = ver["identity_reconciliation"]
    assert ver["applied_to_authoritative_corpus"] is False
    assert ver["reconciles_to_23352"] is True
    assert rec["total_passages"] == 23352
    counts = rec["status_counts"]
    assert counts["ALREADY_HAS_DOCUMENT_ID"] == 5452
    assert counts["PROPOSED_EXACT_SHA_BACKFILL"] == 10044
    assert counts["UNRESOLVED_EDITION_DRIFT"] == 2864
    assert counts["UNRESOLVED_UNMANIFESTED_SOURCE"] == 4992
    assert sum(counts.values()) == 23352


@pytest.mark.unit
def test_phase4_domain_coverage_no_silent_ai_fallback() -> None:
    """Domain normalization reconciles 23,352 passages and keeps empty/isolated domains explicit."""
    cov = json.loads((REPO_ROOT / "PHASE4_DOMAIN_COVERAGE.json").read_text(encoding="utf-8"))
    assert cov["reconciles_to_23352"] is True
    assert cov["total_ingested_passages"] == 23352
    assert cov["empty_ingested_canonical_domains"] == ["cmp", "aut", "sec"]
    assert "Distributed Systems" in cov["unresolved_or_isolated_raw_domains"]
    assert cov["unresolved_or_isolated_raw_domains"]["Distributed Systems"]["passages"] == 1607
    assert "Information Retrieval" in cov["unresolved_or_isolated_raw_domains"]


@pytest.mark.unit
def test_phase4_track_a_blinding_and_disjoint_splits() -> None:
    """Track A handover CSV strips model scores, leaves human fields blank, and splits disjointly."""
    gpath = REPO_ROOT / "HUMAN_TESTING_GRAPH_SET.csv"
    with gpath.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = set(reader.fieldnames or [])
        rows = list(reader)
    assert len(rows) == 864
    assert not (cols & {"raw_nli_max_entailment", "raw_cpl_requires_probability", "queue_lane"})
    assert all(r["human_label"] == "" and r["reviewer_id"] == "" for r in rows)

    bman = json.loads((REPO_ROOT / "HUMAN_TESTING_BLINDING_MANIFEST.json").read_text(encoding="utf-8"))
    stats = bman["track_a_stats"]
    assert stats["unique_pairs"] == 72
    assert stats["shared_pairs_across_splits"] == 0
    assert stats["shared_passages_across_splits"] == 0


@pytest.mark.unit
def test_phase4_track_b_query_pack_excludes_protected_50q_and_leaks() -> None:
    """Track B query pack contains 92 clean queries and zero Protected 50Q leakage."""
    qpath = REPO_ROOT / "HUMAN_TESTING_QUERY_SET.csv"
    with qpath.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 92
    assert all(r["expected_response_mode_1_to_12"] == "" and r["reviewer_id"] == "" for r in rows)

    bman = json.loads((REPO_ROOT / "HUMAN_TESTING_BLINDING_MANIFEST.json").read_text(encoding="utf-8"))
    orig_ids = {v["original_id"] for v in bman["track_b_blind_map"].values()}
    assert "DAY6-22" not in orig_ids
    assert "DAY6-24" not in orig_ids
    assert "DIAG24-08" not in orig_ids
    assert "DIAG24-14" not in orig_ids


@pytest.mark.unit
def test_phase4_eval_metrics_synthetic_scoring() -> None:
    """Synthetic-fixture unit test verifying kappa, AC1, alpha, Wilson CI, and macro-F1 math."""
    import phase4_eval_metrics as m

    synth_a = [
        {"blind_item_id": "1", "pair_cluster_id": "P1", "candidate_relation": "REQUIRES", "human_label": "ENTAILED_STATED_DIRECTION", "direction_judgement": "A_TO_B"},
        {"blind_item_id": "2", "pair_cluster_id": "P1", "candidate_relation": "REQUIRES", "human_label": "IRRELEVANT_EVIDENCE", "direction_judgement": "NONE"},
        {"blind_item_id": "3", "pair_cluster_id": "P2", "candidate_relation": "USES", "human_label": "IRRELEVANT_EVIDENCE", "direction_judgement": "NONE"},
        {"blind_item_id": "4", "pair_cluster_id": "P2", "candidate_relation": "USES", "human_label": "IRRELEVANT_EVIDENCE", "direction_judgement": "NONE"},
    ]
    synth_b = [
        {"blind_item_id": "1", "pair_cluster_id": "P1", "candidate_relation": "REQUIRES", "human_label": "ENTAILED_STATED_DIRECTION", "direction_judgement": "A_TO_B"},
        {"blind_item_id": "2", "pair_cluster_id": "P1", "candidate_relation": "REQUIRES", "human_label": "RELATED_NOT_ENTAILED", "direction_judgement": "NONE"},
        {"blind_item_id": "3", "pair_cluster_id": "P2", "candidate_relation": "USES", "human_label": "IRRELEVANT_EVIDENCE", "direction_judgement": "NONE"},
        {"blind_item_id": "4", "pair_cluster_id": "P2", "candidate_relation": "USES", "human_label": "IRRELEVANT_EVIDENCE", "direction_judgement": "NONE"},
    ]
    res_a = m.score_track_a_rows(synth_a, synth_b)
    assert res_a["raw_agreement"] == 0.75
    assert res_a["gwets_ac1"] > res_a["cohens_kappa"]
    assert res_a["positive_f1"] == 1.0

    lo, hi = m.wilson_ci(21, 34)
    assert 0.44 < lo < 0.47 and 0.76 < hi < 0.78

    tb = m.score_track_b_runs({"Q1": "1", "Q2": "11"}, {"Q1": "1", "Q2": "11"})
    assert tb["exact_mode_accuracy"] == 1.0
    assert tb["mode_macro_f1"] == 1.0
