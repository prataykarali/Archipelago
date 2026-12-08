"""Integration tests for Gate 4 Waves 2-4: FIX08 Kuzu, FIX09 5-arm, Auth boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import kuzu
import numpy as np
import pytest

from archipelago.corpus.passage_rights_gate import PassageRightsGate
from archipelago.inference.dense_retriever import DensePassageEncoder, get_profile_identity
from archipelago.inference.five_arm_retrieval import (
    ALL_FIVE_ARMS,
    ARM_DENSE_ONLY,
    ARM_GRAPH_ASSISTED,
    ARM_GRAPH_DISABLED,
    FiveArmRetrievalRunner,
)
from archipelago.inference.suppression_guard import SuppressionOverlay, UnifiedSafetyFilterChain
from okf.graph.v5_readonly_adapter import V5ReadOnlyGraphAdapter

pytestmark = pytest.mark.integration


def _dir_sha256(path: Path) -> str:
    """Hash a file or directory tree deterministically to prove zero mutation."""
    hasher = hashlib.sha256()
    if path.is_file():
        hasher.update(path.read_bytes())
        return hasher.hexdigest()
    for child in sorted(p for p in path.rglob("*") if p.is_file()):
        hasher.update(str(child.relative_to(path)).encode("utf-8"))
        hasher.update(child.read_bytes())
    return hasher.hexdigest()


def _build_recovery06_kuzu_fixture(db_path: Path) -> None:
    """Create an ephemeral RECOVERY-06 6-table Kuzu 0.11.3 fixture DB."""
    db = kuzu.Database(str(db_path))
    conn = kuzu.Connection(db)
    conn.execute("CREATE NODE TABLE CandidateConcept(concept_id STRING, PRIMARY KEY(concept_id))")
    conn.execute("CREATE NODE TABLE EvidencePassage(passage_id STRING, PRIMARY KEY(passage_id))")
    conn.execute("CREATE NODE TABLE CandidatePair(pair_id STRING, PRIMARY KEY(pair_id))")
    conn.execute("CREATE REL TABLE MENTIONED_IN(FROM CandidateConcept TO EvidencePassage)")
    conn.execute("CREATE REL TABLE PAIR_CONTEXT(FROM CandidatePair TO EvidencePassage)")
    conn.execute(
        "CREATE REL TABLE CANDIDATE_SLOT("
        "FROM CandidateConcept TO CandidateConcept, "
        "slot_id STRING, relation_type STRING, approved BOOLEAN)"
    )
    conn.execute("CREATE (:CandidateConcept {concept_id: 'attention'})")
    conn.execute("CREATE (:CandidateConcept {concept_id: 'softmax'})")
    conn.execute("CREATE (:CandidateConcept {concept_id: 'transformer'})")
    conn.execute("CREATE (:EvidencePassage {passage_id: 'p_safe_1'})")
    conn.execute("CREATE (:CandidatePair {pair_id: 'pair_1'})")
    conn.execute(
        "MATCH (a:CandidateConcept {concept_id: 'attention'}), "
        "(p:EvidencePassage {passage_id: 'p_safe_1'}) "
        "CREATE (a)-[:MENTIONED_IN]->(p)"
    )
    conn.execute(
        "MATCH (pr:CandidatePair {pair_id: 'pair_1'}), "
        "(p:EvidencePassage {passage_id: 'p_safe_1'}) "
        "CREATE (pr)-[:PAIR_CONTEXT]->(p)"
    )
    conn.execute(
        "MATCH (a:CandidateConcept {concept_id: 'attention'}), "
        "(b:CandidateConcept {concept_id: 'softmax'}) "
        "CREATE (a)-[:CANDIDATE_SLOT {slot_id: 's_unapproved', relation_type: 'REQUIRES', approved: false}]->(b)"
    )
    conn.execute(
        "MATCH (a:CandidateConcept {concept_id: 'transformer'}), "
        "(b:CandidateConcept {concept_id: 'attention'}) "
        "CREATE (a)-[:CANDIDATE_SLOT {slot_id: 's_approved_test', relation_type: 'REQUIRES', approved: true}]->(b)"
    )
    del conn
    del db


def test_fix08_readonly_kuzu_zero_mutation_and_restart_parity(tmp_path: Path) -> None:
    db_path = tmp_path / "r06_fixture.kuzu"
    _build_recovery06_kuzu_fixture(db_path)
    before_hash = _dir_sha256(db_path)

    adapter = V5ReadOnlyGraphAdapter(db_path, graph_enabled=True, human_gold_qualified=False)
    assert adapter.is_open
    counts_1 = adapter.table_counts()
    assert counts_1 == {
        "CandidateConcept": 3,
        "EvidencePassage": 1,
        "CandidatePair": 1,
        "MENTIONED_IN": 1,
        "PAIR_CONTEXT": 1,
        "CANDIDATE_SLOT": 2,
    }
    assert adapter.approved_slot_count() == 1

    # With human_gold_qualified=False, ZERO edges are emitted even when graph_enabled=True
    hold_res = adapter.query_qualified_neighbors("transformer")
    assert hold_res.graph_used is False
    assert hold_res.accepted_semantic_edges == 0
    assert hold_res.neighbors == ()
    adapter.close()

    # Reopen after close (restart parity) + explicit human_gold_qualified=True
    adapter_2 = V5ReadOnlyGraphAdapter(db_path, graph_enabled=True, human_gold_qualified=True)
    assert adapter_2.table_counts() == counts_1
    unapproved_res = adapter_2.query_qualified_neighbors("attention")
    assert unapproved_res.neighbors == ()  # s_unapproved has approved=false
    approved_res = adapter_2.query_qualified_neighbors("transformer")
    assert len(approved_res.neighbors) == 1
    assert approved_res.neighbors[0].target_concept_id == "attention"
    adapter_2.close()

    # Exact byte parity proves read_only=True never mutated the DB
    after_hash = _dir_sha256(db_path)
    assert after_hash == before_hash


def test_fix09_five_arm_retrieval_zero_leakage_and_ablation_parity(tmp_path: Path) -> None:
    manifest_path = tmp_path / "fix01h.json"
    manifest_path.write_text(
        json.dumps(
            {
                "release": "460654496f423d88",  # pragma: allowlist secret
                "sources": {
                    "ACL-BERT-2019": {
                        "source_id": "ACL-BERT-2019",
                        "conditional_candidates": 10,
                        "quarantined_passages": 0,
                        "excluded_physical_pages": [],
                        "production_authorized": False,
                        "artifact_decisions": {"production_answer_exposure": "HOLD"},
                    },
                    "ERICKSON-ALGORITHMS": {
                        "source_id": "ERICKSON-ALGORITHMS",
                        "conditional_candidates": 0,
                        "quarantined_passages": 1116,
                        "excluded_physical_pages": [],
                        "production_authorized": False,
                        "artifact_decisions": {"production_answer_exposure": "HOLD"},
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    db_path = tmp_path / "r06_arm.kuzu"
    _build_recovery06_kuzu_fixture(db_path)
    adapter = V5ReadOnlyGraphAdapter(db_path, graph_enabled=True, human_gold_qualified=False)

    rights = PassageRightsGate.from_manifest_file(manifest_path, production_mode=False)
    suppression = SuppressionOverlay(
        suppressed_passage_ids=frozenset({"3854"}),
        human_gold_qualified=False,
    )
    chain = UnifiedSafetyFilterChain(
        rights_gate=rights,
        suppression=suppression,
        excluded_citation_passage_ids=frozenset({"excl_42"}),
    )

    passages: list[dict[str, Any]] = [
        {
            "source_id": "ERICKSON-ALGORITHMS",
            "passage_id": "q_blocked",
            "page": 1,
            "text": "Attention softmax scaled dot product transformer.",
        },
        {
            "source_id": "ACL-BERT-2019",
            "passage_id": "3854",
            "page": 2,
            "text": "Attention wscore wend suppressed passage.",
        },
        {
            "source_id": "ACL-BERT-2019",
            "passage_id": "excl_42",
            "page": 3,
            "text": "Attention transformer excluded locator passage.",
        },
        {
            "source_id": "ACL-BERT-2019",
            "passage_id": "safe_attn",
            "page": 4,
            "text": "Scaled dot product attention computes softmax weights over keys and values.",
        },
        {
            "source_id": "ACL-BERT-2019",
            "passage_id": "safe_mlm",
            "page": 5,
            "text": "Masked language modeling pre-trains deep bidirectional transformer encoders.",
        },
    ]

    def _toy_neural_encode(texts: list[str]) -> np.ndarray:
        vecs = []
        for t in texts:
            tl = t.lower()
            vecs.append(
                [
                    1.0 if "attention" in tl or "softmax" in tl else 0.1,
                    1.0 if "masked" in tl or "bidirectional" in tl else 0.1,
                    0.5 if "transformer" in tl else 0.1,
                ]
            )
        return np.asarray(vecs, dtype=np.float32)

    identity = get_profile_identity("experimental_baseline")
    encoder = DensePassageEncoder.from_identity(identity, encode_fn=_toy_neural_encode)
    runner = FiveArmRetrievalRunner(
        passages,
        safety_chain=chain,
        encoder_identity=identity,
        dense_encoder=encoder,
        graph_adapter=adapter,
    )

    results = runner.run_all_arms(
        "scaled dot product attention softmax",
        top_k=5,
        anchor_concept_id="transformer",
    )
    assert tuple(results.keys()) == ALL_FIVE_ARMS
    forbidden = {"q_blocked", "3854", "excl_42"}
    for arm, res in results.items():
        hit_ids = {str(h.passage["passage_id"]) for h in res.hits}
        assert hit_ids.isdisjoint(forbidden), f"Leakage in arm {arm}: {hit_ids & forbidden}"
        assert res.dense_model == identity.model_id
        assert res.dense_revision == identity.revision
        assert res.accepted_semantic_edges == 0
        assert res.human_gold_qualified is False

    # With human_gold_qualified=False, graph_assisted == graph_disabled_ablation
    g_on = results[ARM_GRAPH_ASSISTED]
    g_off = results[ARM_GRAPH_DISABLED]
    assert g_on.graph_expansion_operations == 0
    assert [h.passage["passage_id"] for h in g_on.hits] == [
        h.passage["passage_id"] for h in g_off.hits
    ]
    adapter.close()

    # Honest dense_only abstention when local encoder weights are unavailable
    offline_encoder = DensePassageEncoder.from_identity(
        identity, encode_fn=None, local_files_only=True
    )
    offline_encoder._init_attempted = True
    offline_encoder._available = False
    offline_runner = FiveArmRetrievalRunner(
        passages,
        safety_chain=chain,
        encoder_identity=identity,
        dense_encoder=offline_encoder,
    )
    dense_res = offline_runner.run_arm(ARM_DENSE_ONLY, "attention softmax")
    assert dense_res.abstained is True
    assert dense_res.dense_available is False
    assert dense_res.method == "dense_unavailable"
    assert dense_res.abstention_reason == "DENSE_ENCODER_UNAVAILABLE_LOCAL_ONLY"

    # C3: FiveArmRetrievalRunner filters graph neighbors via suppression_guard when qualified
    qual_adapter = V5ReadOnlyGraphAdapter(db_path, graph_enabled=True, human_gold_qualified=True)
    qual_chain = UnifiedSafetyFilterChain(
        rights_gate=rights,
        suppression=SuppressionOverlay(
            quarantined_slot_ids=frozenset({"s_approved_test"}),
            human_gold_qualified=True,
        ),
    )
    qual_runner = FiveArmRetrievalRunner(
        passages,
        safety_chain=qual_chain,
        encoder_identity=identity,
        dense_encoder=encoder,
        graph_adapter=qual_adapter,
    )
    blocked_graph_res = qual_runner.run_arm(
        ARM_GRAPH_ASSISTED, "attention softmax", anchor_concept_id="transformer"
    )
    assert blocked_graph_res.graph_used is False
    assert blocked_graph_res.blocked_semantic_edges >= 1

    # Live evidence_selection.select_catalog_passages honors safety_chain (C1)
    from types import SimpleNamespace

    from host_inference.engine.evidence_selection import select_catalog_passages

    fake_catalog = SimpleNamespace(passages=passages)
    selected = select_catalog_passages(
        fake_catalog,
        "scaled dot product attention softmax",
        safety_chain=chain,
    )
    selected_ids = {str(r.get("chunk_id") or "") for r in selected}
    assert selected_ids.isdisjoint(forbidden)
    qual_adapter.close()


def test_auth_boundary_and_page_view_rights_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify ARCHIPELAGO_TOKEN 401/200 enforcement + page-view rights gate 403."""
    from flask import Flask, jsonify

    from archipelago.auth import require_librarian

    token_val = "gate4-boundary-check-value"
    monkeypatch.setenv("ARCHIPELAGO_TOKEN", token_val)
    monkeypatch.delenv("ARCHIPELAGO_LIBRARIAN_TOKEN", raising=False)

    auth_app = Flask("gate4_auth_boundary_test")

    @auth_app.route("/api/readiness", methods=["GET"])
    def _ready() -> Any:
        return jsonify({"ready": True}), 200

    @auth_app.route("/api/protected/mutate", methods=["POST"])
    @require_librarian
    def _protected() -> Any:
        return jsonify({"ok": True}), 200

    client = auth_app.test_client()
    assert client.get("/api/readiness").status_code == 200
    assert client.post("/api/protected/mutate").status_code == 401
    assert (
        client.post(
            "/api/protected/mutate",
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code
        == 401
    )
    ok_resp = client.post(
        "/api/protected/mutate",
        headers={"Authorization": f"Bearer {token_val}"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.get_json() == {"ok": True}

    # Page-view enforces PassageRightsGate (403 on quarantined source)
    from archipelago.inference import state as inf_state
    import archipelago.inference.routes_page_view  # noqa: F401

    manifest = tmp_path / "fix01h_pv.json"
    manifest.write_text(
        json.dumps(
            {
                "release": "460654496f423d88",  # pragma: allowlist secret
                "sources": {
                    "ERICKSON-ALGORITHMS": {
                        "source_id": "ERICKSON-ALGORITHMS",
                        "conditional_candidates": 0,
                        "quarantined_passages": 1116,
                        "excluded_physical_pages": [],
                        "production_authorized": False,
                        "artifact_decisions": {"production_answer_exposure": "HOLD"},
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    gate = PassageRightsGate.from_manifest_file(manifest, production_mode=True)
    monkeypatch.setattr(inf_state, "passage_rights_gate", gate, raising=False)
    inf_client = inf_state.app.test_client()
    resp = inf_client.get("/api/page-view?doc_id=ERICKSON-ALGORITHMS&page=1")
    assert resp.status_code == 403
    payload = resp.get_json()
    assert payload["error"] == "blocked_by_rights_gate"
    assert payload["passage"] == ""
