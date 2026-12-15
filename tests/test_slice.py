"""Contract 6 acceptance tests for Archipelago Mini Vertical Slice (v1.1.2-aligned)."""

from __future__ import annotations

import json
import re

import kuzu
import pytest
import yaml

from archipelago.slice.config import SliceConfig, ThreeModelContractError, load_slice_config
from archipelago.slice.experiments import SLICE_ARMS, run_single_infer
from archipelago.slice.schemas import (
    EDGE_ENDPOINT_CONSTRAINTS,
    VALID_EDGE_STATUSES,
    SchemaConstraintError,
    SliceEdge,
    validate_edge_contract,
)

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def cfg() -> SliceConfig:
    return load_slice_config()


@pytest.fixture(scope="module")
def artifacts(cfg: SliceConfig) -> dict:
    seg = json.loads((cfg.artifacts_dir / "segment.json").read_text(encoding="utf-8"))
    ext = json.loads((cfg.artifacts_dir / "extract.json").read_text(encoding="utf-8"))
    adj = json.loads((cfg.artifacts_dir / "adjudicate.json").read_text(encoding="utf-8"))
    exp = json.loads((cfg.artifacts_dir / "experiment_results.json").read_text(encoding="utf-8"))
    traces = {
        qid: json.loads((cfg.artifacts_dir / f"inference_trace_{qid}.json").read_text(encoding="utf-8"))
        for qid in ("Q1", "Q2", "Q3")
    }
    return {
        "segment": seg,
        "passages_by_id": {p["passage_id"]: p for p in seg["passages"]},
        "extract": ext,
        "adjudicate": adj,
        "experiments": exp,
        "traces": traces,
    }


def test_01_schema_integrity_and_endpoint_enforcement(cfg: SliceConfig, artifacts: dict) -> None:
    """Every Kùzu edge has >=1 resolvable evidence_ref, confidence in [0,1], valid status & endpoints."""
    passages_by_id = artifacts["passages_by_id"]
    db = kuzu.Database(str(cfg.kuzu_db), read_only=True)
    conn = kuzu.Connection(db)
    total_edges = 0

    for rel, (allowed_src, allowed_tgt) in EDGE_ENDPOINT_CONSTRAINTS.items():
        res = conn.execute(
            f"MATCH (s)-[e:{rel}]->(t) "
            "RETURN label(s), label(t), e.evidence_refs, e.confidence, e.status, e.relation_type"
        )
        while res.has_next():
            total_edges += 1
            src_lbl, tgt_lbl, ev_raw, conf, status, rtype = res.get_next()
            assert src_lbl in allowed_src
            assert tgt_lbl in allowed_tgt
            assert rtype == rel
            assert 0.0 <= float(conf) <= 1.0
            assert status in VALID_EDGE_STATUSES
            ev_refs = json.loads(ev_raw)
            assert len(ev_refs) >= 1
            resolvable = 0
            for ref in ev_refs:
                if (ref.get("kind") == "passage_ref" and ref.get("passage_id") in passages_by_id) or (
                    ref.get("kind") == "structured_ref" and ref.get("record_id") and ref.get("title")
                ):
                    resolvable += 1
            assert resolvable >= 1

    conn.close()
    db.close()
    assert total_edges >= 5

    # Verify negative enforcement: bad endpoint types and zero evidence refs are rejected.
    bad_endpoint = SliceEdge(
        edge_id="bad_ep",
        relation_type="cites",
        source_id="c1",
        source_type="Concept",
        target_id="p1",
        target_type="Paper",
        evidence_refs=[{"kind": "structured_ref", "record_id": "r1", "title": "T", "authors": ["A"]}],
        confidence=0.9,
        status="verified",
        snapshot_id=cfg.snapshot_id,
        verifier_model="test",
    )
    with pytest.raises(SchemaConstraintError):
        validate_edge_contract(bad_endpoint, passages_by_id)

    zero_ev = SliceEdge(
        edge_id="bad_ev",
        relation_type="prerequisite_of",
        source_id="c1",
        source_type="Concept",
        target_id="c2",
        target_type="Concept",
        evidence_refs=[],
        confidence=0.9,
        status="verified",
        snapshot_id=cfg.snapshot_id,
        verifier_model="test",
    )
    with pytest.raises(SchemaConstraintError):
        validate_edge_contract(zero_ev, passages_by_id)


def test_02_three_model_contract(cfg: SliceConfig) -> None:
    """model_b != model_a and model_b != model_c per config."""
    assert cfg.model_b != cfg.model_a
    assert cfg.model_b != cfg.model_c
    assert cfg.model_a != cfg.model_c

    bad_cfg = SliceConfig(**{**cfg.__dict__, "model_b": cfg.model_a})
    with pytest.raises(ThreeModelContractError):
        bad_cfg.validate()


def test_03_seed_order_and_provenance(artifacts: dict) -> None:
    """Q1/Q2 record primary seeds before dense retrieval and discovered seeds after (or fallback)."""
    for qid in ("Q1", "Q2"):
        ret = artifacts["traces"][qid]["e4_trace"]["retrieval"]
        assert "primary_seeds" in ret
        assert "discovered_seeds" in ret
        assert "dense_candidates_before_filter" in ret
        for s in ret["primary_seeds"]:
            assert s["provenance"] == "primary_query"
        for s in ret["discovered_seeds"]:
            assert s["provenance"] == "discovered_top_dense"
        if ret["seeds_resolved"] == 0:
            assert ret["dense_fallback_only"] is True

    # Q3 (Boeing 747) checks zero-seed / dense-fallback logging when nothing matches
    q3_ret = artifacts["traces"]["Q3"]["e4_trace"]["retrieval"]
    if q3_ret["seeds_resolved"] == 0:
        assert q3_ret["dense_fallback_only"] is True


def test_04_retrieval_qualification_rule_honored(cfg: SliceConfig, artifacts: dict) -> None:
    """No traversed edge in any qualified trace has confidence < tau_e or status != verified."""
    for qid in ("Q1", "Q2", "Q3"):
        for arm_name in ("E2-mini", "E4-mini", "F3-mini", "F4-mini"):
            ret = artifacts["traces"][qid]["all_arms"][arm_name]["retrieval"]
            for edge in ret["traversed_edges"]:
                assert edge["confidence"] >= cfg.edge_confidence_threshold
                assert edge["status"] == "verified"


def test_05_filtering_scope_never_removes_dense_candidates(artifacts: dict) -> None:
    """Dense candidate set before filtering equals after filtering in every trace."""
    for qid in ("Q1", "Q2", "Q3"):
        for arm_name, arm_data in artifacts["traces"][qid]["all_arms"].items():
            if arm_name == "BM25":
                continue
            ret = arm_data["retrieval"]
            assert ret["filter_contract_violation"] is False
            assert ret["dense_candidates_before_filter"] == ret["dense_candidates_after_filter"]
            assert "filtering_recall_impact" in ret


def test_06_fusion_at_passage_level(artifacts: dict) -> None:
    """Fused rankings contain only resolvable passage IDs, no duplicates, and F4 differs from F1."""
    passages_by_id = artifacts["passages_by_id"]
    differs_found = False

    for qid in ("Q1", "Q2", "Q3"):
        arms = artifacts["traces"][qid]["all_arms"]
        for arm_name, arm_data in arms.items():
            if arm_name == "BM25":
                continue
            ranked = arm_data["retrieval"]["ranked_passage_ids"]
            assert len(ranked) == len(set(ranked))
            assert all(pid in passages_by_id for pid in ranked)

        if qid in ("Q1", "Q2"):
            f1 = arms["F1-mini"]["retrieval"]["ranked_passage_ids"]
            f4 = arms["F4-mini"]["retrieval"]["ranked_passage_ids"]
            if f1 != f4:
                differs_found = True

    assert differs_found, "F4-mini ordering must differ from F1-mini for at least one of Q1/Q2"


def test_07_per_claim_verification_cycle(cfg: SliceConfig, artifacts: dict) -> None:
    """Q1/Q2 verify claims BEFORE prose; kept claims >= tau_a; Q3 abstains or zero unsupported."""
    for qid in ("Q1", "Q2"):
        ver = artifacts["traces"][qid]["e4_trace"]["verification"]
        assert ver["rounds"], f"{qid} must record verification rounds"
        assert ver["rounds"][0]["phase"] == "initial_verify"
        assert ver["revision_rounds_used"] <= cfg.revision_rounds_max
        for claim in ver["kept_claims"]:
            assert claim["support_score"] >= cfg.claim_support_threshold

    q3_ver = artifacts["traces"]["Q3"]["e4_trace"]["verification"]
    assert q3_ver["status"] in {"ABSTAIN", "PARTIAL"}
    if q3_ver["status"] == "PARTIAL":
        assert all(
            c["support_score"] >= cfg.claim_support_threshold for c in q3_ver["kept_claims"]
        )


def test_08_citation_validity(artifacts: dict) -> None:
    """Every passage citation resolves and quote-matches; structured refs validate metadata."""
    passages_by_id = artifacts["passages_by_id"]
    srefs_by_id: dict[str, dict] = {}
    for edge in artifacts["adjudicate"]["edges"]:
        for ref in edge["evidence_refs"]:
            if ref.get("kind") == "structured_ref":
                srefs_by_id[ref["record_id"]] = ref

    for qid in ("Q1", "Q2", "Q3"):
        ver = artifacts["traces"][qid]["e4_trace"]["verification"]
        assert ver["validation"]["valid"] is True
        for claim in ver["kept_claims"]:
            pids = claim.get("passage_ids") or []
            rids = claim.get("structured_ref_ids") or []
            assert pids or rids
            for pid in pids:
                assert pid in passages_by_id
            if pids and claim.get("quote"):
                joined = " ".join(
                    re.sub(r"[^a-z0-9\s]", "", passages_by_id[p]["text"].lower()) for p in pids
                )
                q_norm = re.sub(r"[^a-z0-9\s]", "", claim["quote"].lower())
                words = [w for w in q_norm.split() if len(w) > 3]
                assert q_norm in joined or sum(1 for w in words if w in joined) >= 3
            for rid in rids:
                assert rid in srefs_by_id
                assert srefs_by_id[rid].get("title")


def test_09_verifier_exercised_at_both_levels(cfg: SliceConfig, artifacts: dict) -> None:
    """Model B runs at both edge-level ingestion and claim-level inference."""
    expected_prefix = f"{cfg.model_b}@{cfg.model_b_revision[:8]}"
    assert artifacts["adjudicate"]["verifier_model"] == expected_prefix
    nli_edges = [
        e
        for e in artifacts["adjudicate"]["edges"]
        if e["relation_type"] in {"prerequisite_of", "method_of"}
    ]
    assert nli_edges
    assert all(e["verifier_model"] == expected_prefix for e in nli_edges)

    checked_claims = 0
    for qid in ("Q1", "Q2"):
        ver = artifacts["traces"][qid]["e4_trace"]["verification"]
        for rnd in ver["rounds"]:
            for v in rnd["verifications"]:
                checked_claims += 1
                assert v["verifier_model"] == expected_prefix
    assert checked_claims > 0


def test_10_evidence_adjudication_separation(artifacts: dict) -> None:
    """Model A self-reported confidence appears nowhere in extraction logs or edge confidences."""
    for rel in artifacts["extract"]["raw_relations"]:
        assert "confidence" not in rel
        assert "self_confidence" not in rel

    for edge in artifacts["adjudicate"]["edges"]:
        if edge["relation_type"] in {"prerequisite_of", "method_of"}:
            assert edge["verifier_model"].startswith("facebook/bart-large-mnli")
            assert edge["confidence"] == max(
                ref["nli_entailment"] for ref in edge["evidence_refs"]
            )


def test_11_arm_consistency(artifacts: dict) -> None:
    """All mini-arms used identical corpus, query set, and retrieval budgets."""
    harness_cfg = artifacts["experiments"]["harness_config"]
    expected_arms = [a.name for a in SLICE_ARMS]
    assert harness_cfg["arms"] == expected_arms

    for qid in ("Q1", "Q2", "Q3"):
        arms = artifacts["traces"][qid]["all_arms"]
        for arm_name in expected_arms:
            assert arm_name in arms
            assert arms[arm_name]["config_dump"] == harness_cfg


def test_12_degraded_mode_verifier_outage(cfg: SliceConfig) -> None:
    """Simulated verifier outage returns verification_unavailable=true, never silent verified."""
    q_doc = yaml.safe_load(cfg.queries_file.read_text(encoding="utf-8"))
    q1 = q_doc["queries"][0]["query"]
    out = run_single_infer(cfg, q1, arm_name="E4-mini", simulate_verifier_outage=True)
    ver = out["verification"]
    assert ver["verification_unavailable"] is True
    assert ver["status"] in {"DEGRADED_UNVERIFIED", "ABSTAIN"}
    assert ver["kept_claims"] == []
