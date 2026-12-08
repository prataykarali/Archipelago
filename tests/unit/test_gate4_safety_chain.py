"""Unit and property-based tests for Gate 4 Wave 1 safety chain (FIX01/02/04/07/A02D)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
import pytest

from archipelago.corpus.passage_rights_gate import (
    REASON_MANIFEST_MISSING,
    REASON_PARTIAL_QUARANTINE_UNRESOLVED,
    REASON_PASSAGE_QUARANTINED,
    REASON_PRODUCTION_HOLD,
    REASON_SOURCE_QUARANTINED,
    PassageRightsGate,
)
from archipelago.inference.citation_renderer import render_citation_from_payload
from archipelago.inference.suppression_guard import (
    MODE_CORPUS_ONLY,
    STATUS_ABSTAINED,
    STATUS_CORPUS_ONLY_FALLBACK,
    STATUS_CORPUS_READY,
    STATUS_DENIED,
    SuppressionOverlay,
    UnifiedSafetyFilterChain,
    project_corpus,
)
from host_inference.engine.v4_citations import build_v4_catalog_citation
from okf.evidence_bounds.tokenizer_alignment import (
    MISMATCH_NONE,
    MISMATCH_OFFSET_DRIFT,
    MISMATCH_WHITESPACE_ONLY,
    audit_fast_slow_offsets,
    sanitize_pdf_control_chars,
    validate_char_span,
)
from okf.graph.d14_concept_resolver import ConceptResolver

pytestmark = pytest.mark.unit


def _sample_fix01h_manifest(tmp_path: Path) -> Path:
    manifest = {
        "release": "460654496f423d88",  # pragma: allowlist secret
        "production_authorized": False,
        "source_count": 3,
        "sources": {
            "ACL-BERT-2019": {
                "source_id": "ACL-BERT-2019",
                "category": "PUBLISHER_TEXT_CONDITIONAL",
                "conditional_candidates": 42,
                "quarantined_passages": 0,
                "excluded_physical_pages": [99],
                "production_authorized": False,
                "artifact_decisions": {"production_answer_exposure": "HOLD"},
            },
            "ERICKSON-ALGORITHMS": {
                "source_id": "ERICKSON-ALGORITHMS",
                "category": "MATERIAL_OR_EDITION_REVIEW",
                "conditional_candidates": 0,
                "quarantined_passages": 1116,
                "excluded_physical_pages": [],
                "production_authorized": False,
                "artifact_decisions": {"production_answer_exposure": "HOLD"},
            },
            "LEVIN-DMOI3-2021": {
                "source_id": "LEVIN-DMOI3-2021",
                "category": "GENERAL_TEXT_CONDITIONAL",
                "conditional_candidates": 769,
                "quarantined_passages": 3,
                "excluded_physical_pages": [],
                "production_authorized": False,
                "artifact_decisions": {"production_answer_exposure": "HOLD"},
            },
        },
    }
    path = tmp_path / "fix01h_manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_fix01_rights_gate_fail_closed_when_missing(tmp_path: Path) -> None:
    gate = PassageRightsGate.from_manifest_file(tmp_path / "does_not_exist.json")
    dec = gate.check_passage({"source_id": "ACL-BERT-2019", "passage_id": "p1", "page": 1})
    assert not dec.allowed
    assert dec.reason == REASON_MANIFEST_MISSING


def test_fix01_production_mode_blocks_all_hold_sources(tmp_path: Path) -> None:
    manifest = _sample_fix01h_manifest(tmp_path)
    gate = PassageRightsGate.from_manifest_file(manifest, production_mode=True)
    dec = gate.check_passage({"source_id": "ACL-BERT-2019", "passage_id": "p1", "page": 2})
    assert not dec.allowed
    assert dec.reason == REASON_PRODUCTION_HOLD


def test_fix01_dev_mode_quarantine_and_levin_partial_split(tmp_path: Path) -> None:
    manifest = _sample_fix01h_manifest(tmp_path)
    # Without per-passage quarantine set, partial source LEVIN fails closed
    gate_no_list = PassageRightsGate.from_manifest_file(manifest, production_mode=False)
    assert gate_no_list.check_passage(
        {"source_id": "ACL-BERT-2019", "passage_id": "p1", "page": 2}
    ).allowed
    assert not gate_no_list.check_passage(
        {"source_id": "ACL-BERT-2019", "passage_id": "p2", "page": 99}
    ).allowed
    dec_erickson = gate_no_list.check_passage(
        {"source_id": "ERICKSON-ALGORITHMS", "passage_id": "e1", "page": 10}
    )
    assert not dec_erickson.allowed
    assert dec_erickson.reason == REASON_SOURCE_QUARANTINED

    dec_levin_unresolved = gate_no_list.check_passage(
        {"source_id": "LEVIN-DMOI3-2021", "passage_id": "lev_ok", "page": 5}
    )
    assert not dec_levin_unresolved.allowed
    assert dec_levin_unresolved.reason == REASON_PARTIAL_QUARANTINE_UNRESOLVED

    # Passing only 1 ID when quarantined_passages==3 MUST still fail closed (C3)
    gate_incomplete = PassageRightsGate.from_manifest_file(
        manifest,
        production_mode=False,
        quarantined_passages_by_source={"LEVIN-DMOI3-2021": {"lev_q1"}},
    )
    assert (
        gate_incomplete.check_passage(
            {"source_id": "LEVIN-DMOI3-2021", "passage_id": "lev_ok", "page": 5}
        ).reason
        == REASON_PARTIAL_QUARANTINE_UNRESOLVED
    )

    # With complete per-source quarantine set (>=3), LEVIN allows non-quarantined & blocks quarantined
    gate_with_list = PassageRightsGate.from_manifest_file(
        manifest,
        production_mode=False,
        quarantined_passages_by_source={"LEVIN-DMOI3-2021": {"lev_q1", "lev_q2", "lev_q3"}},
    )
    assert gate_with_list.check_passage(
        {"source_id": "LEVIN-DMOI3-2021", "passage_id": "lev_ok", "page": 5}
    ).allowed
    dec_lev_blocked = gate_with_list.check_passage(
        {"source_id": "LEVIN-DMOI3-2021", "passage_id": "lev_q2", "page": 5}
    )
    assert not dec_lev_blocked.allowed
    assert dec_lev_blocked.reason == REASON_PASSAGE_QUARANTINED
    # Stringified excluded page blocked; bool page ignored safely
    assert not gate_with_list.check_passage(
        {"source_id": "ACL-BERT-2019", "passage_id": "p_str", "page": "99"}
    ).allowed
    assert gate_with_list.check_passage(
        {"source_id": "ACL-BERT-2019", "passage_id": "p_bool", "page": True}
    ).allowed


def test_fix07_project_corpus_contract() -> None:
    text = "Attention maps a query and a set of key-value pairs to an output."
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    record = {
        "evidence_id": "EV-1",
        "source_id": "ACL-BERT-2019",
        "document_sha256": "a" * 64,
        "passage_key": "ACL-BERT-2019::p1",
        "passage_id": "p1",
        "page": 3,
        "page_text_sha256": "b" * 64,
        "start_char": 0,
        "end_char": len(text),
        "text_sha256": digest,
        "text": text,
        "candidate_relation_score": 0.99,  # must be stripped
    }
    ok = project_corpus({"mode": MODE_CORPUS_ONLY, "evidence_ids": ["EV-1"]}, {"EV-1": record})
    assert ok["status"] == STATUS_CORPUS_READY
    assert ok["graph_used"] is False
    assert ok["semantic_edges"] == []
    assert "candidate_relation_score" not in ok["passages"][0]

    tampered = dict(record, text="Tampered passage")
    denied = project_corpus(
        {"mode": MODE_CORPUS_ONLY, "evidence_ids": ["EV-1"]}, {"EV-1": tampered}
    )
    assert denied["status"] == STATUS_DENIED
    assert denied["reason"] == "EVIDENCE_TEXT_DIGEST_MISMATCH"


def test_unified_safety_chain_precedence_and_abstention(tmp_path: Path) -> None:
    manifest = _sample_fix01h_manifest(tmp_path)
    rights = PassageRightsGate.from_manifest_file(
        manifest, production_mode=False, quarantined_passage_ids={"lev_q1"}
    )
    suppression = SuppressionOverlay(
        suppressed_passage_ids=frozenset({"3854", "7675", "10008"}),
        human_gold_qualified=False,
    )
    chain = UnifiedSafetyFilterChain(
        rights_gate=rights,
        suppression=suppression,
        excluded_citation_passage_ids=frozenset({"fix02b_excl_1"}),
    )

    candidates = [
        {"source_id": "ERICKSON-ALGORITHMS", "passage_id": "q_src", "page": 1, "text": "x"},
        {"source_id": "ACL-BERT-2019", "passage_id": "3854", "page": 2, "text": "wscore wend"},
        {"source_id": "ACL-BERT-2019", "passage_id": "fix02b_excl_1", "page": 3, "text": "excl"},
        {"source_id": "ACL-BERT-2019", "passage_id": "safe_1", "page": 4, "text": "verified"},
    ]
    res = chain.apply(
        candidates,
        semantic_edges=[{"edge_id": "e1", "human_approved": True}],
        graph_requested=True,
    )
    assert res.status == STATUS_CORPUS_ONLY_FALLBACK
    assert not res.abstained
    assert [p["passage_id"] for p in res.passages] == ["safe_1"]
    assert res.blocked_by_rights == 1
    assert res.blocked_by_suppression == 1
    assert res.blocked_by_citation_exclusion == 1
    assert res.blocked_semantic_edges == 1
    assert res.semantic_edges == ()
    assert res.graph_used is False

    abstained = chain.apply(candidates[:3], graph_requested=True)
    assert abstained.status == STATUS_ABSTAINED
    assert abstained.abstained is True
    assert abstained.abstention_reason == "ALL_CANDIDATES_BLOCKED_BY_MULTIPLE_SAFETY_GATES"
    assert abstained.passages == ()


def test_fix02_v5_citation_and_renderer_fail_closed() -> None:
    valid_v5 = {
        "corpus_version": "460654496f423d88",  # pragma: allowlist secret
        "source_id": "ACL-BERT-2019",
        "doc_id": "ACL-BERT-2019",
        "document_sha256": "c" * 64,
        "passage_id": "p_100",
        "page": 4,
        "start_char": 10,
        "end_char": 85,
        "source_title": "BERT: Pre-training of Deep Bidirectional Transformers",
        "source_url": "https://aclanthology.org/N19-1423.pdf",
        "corpus_checksum_verified": True,
        "license": "CC-BY-4.0",
        "attribution_notice": "Devlin et al., NAACL 2019, CC-BY-4.0",
        "text": "Masked language modeling enables deep bidirectional representations.",
    }
    cit = build_v4_catalog_citation(
        valid_v5,
        "bert",
        1,
        retrieval_method="hybrid_bm25_dense_rrf",
        retrieval_score=0.91,
        passage_char_limit=400,
    )
    assert cit is not None
    assert cit["citation_verified"] is True
    assert cit["provenance_status"] == "v5_exact_locator_verified"
    assert cit["start_char"] == 10 and cit["end_char"] == 85

    # FIX02B excluded passage fails closed
    excluded = build_v4_catalog_citation(
        valid_v5,
        "bert",
        1,
        retrieval_method="bm25_lexical",
        retrieval_score=0.5,
        passage_char_limit=400,
        excluded_passage_ids={"p_100"},
    )
    assert excluded is not None
    assert excluded["citation_verified"] is False
    assert excluded["text_passage"] == ""

    # Missing document_sha256 fails closed for V5
    bad_v5 = dict(valid_v5, document_sha256="")
    broken = build_v4_catalog_citation(
        bad_v5,
        "bert",
        1,
        retrieval_method="bm25_lexical",
        retrieval_score=0.5,
        passage_char_limit=400,
    )
    assert broken is not None
    assert broken["citation_verified"] is False
    assert broken["reader_resolvable"] is False

    # Both renderers fail closed on unverified citation (C1 / H2)
    from archipelago.inference.citations.part03_render import (
        render_citation_from_payload as live_render_citation,
    )

    rendered = render_citation_from_payload(broken)
    assert "Citation unavailable" in rendered
    assert "/api/page-view" not in rendered
    live_rendered = live_render_citation(broken)
    assert "Citation unavailable" in live_rendered
    assert "/api/page-view" not in live_rendered


def test_fix04_concept_resolver_preserves_held_case_variants() -> None:
    graph_data = {
        "nodes": [
            {
                "id": "eccentricity_lower",
                "label": "eccentricity",
                "domain": "graph_theory",
                "lexical_identity_hold": True,
            },
            {
                "id": "eccentricity_upper",
                "label": "Eccentricity",
                "domain": "geometry",
                "lexical_identity_hold": True,
            },
            {
                "id": "binary_search",
                "label": "Binary Search",
                "domain": "algorithms",
                "aliases": ["binsearch"],
            },
        ],
        "edges": [],
    }
    resolver = ConceptResolver(graph_data)
    res_lower = resolver.resolve_query("Explain graph eccentricity bounds")
    assert [a.cid for a in res_lower.anchors] == ["eccentricity_lower"]

    res_upper = resolver.resolve_query("Compute conic Eccentricity formula")
    assert [a.cid for a in res_upper.anchors] == ["eccentricity_upper"]

    # Non-held concepts remain case-insensitive
    res_normal = resolver.resolve_query("How does BINARY SEARCH work?")
    assert [a.cid for a in res_normal.anchors] == ["binary_search"]


def test_academic02d_tokenizer_alignment_audit() -> None:
    raw = "Let \x10x\x11 = 1  for all x."
    sanitized = sanitize_pdf_control_chars(raw)
    assert len(sanitized) == len(raw)
    assert "\x10" not in sanitized and "\x11" not in sanitized

    span_ok = validate_char_span(sanitized, 0, 3, expected_surface="Let")
    assert span_ok.valid

    # Whitespace boundary drift is canonical-safe
    ws_rep = audit_fast_slow_offsets("alpha  beta", [(0, 5), (6, 11)], [(0, 5), (7, 11)])
    assert not ws_rep.aligned
    assert ws_rep.canonical_safe
    assert ws_rep.mismatch_kind == MISMATCH_WHITESPACE_ONLY
    assert ws_rep.canonical_spans == ((0, 5), (7, 11))

    # Substantive drift fails canonical_safe
    bad_rep = audit_fast_slow_offsets("alpha beta", [(0, 5), (6, 10)], [(0, 4), (6, 10)])
    assert not bad_rep.aligned
    assert not bad_rep.canonical_safe
    assert bad_rep.mismatch_kind == MISMATCH_OFFSET_DRIFT

    exact_rep = audit_fast_slow_offsets("alpha beta", [(0, 5), (6, 10)], [(0, 5), (6, 10)])
    assert exact_rep.aligned and exact_rep.canonical_safe
    assert exact_rep.mismatch_kind == MISMATCH_NONE

    # Whitespace-only vs empty span must NOT falsely pass canonical_safe (H3)
    empty_rep = audit_fast_slow_offsets(" alpha", [(0, 1)], [(1, 1)])
    assert not empty_rep.canonical_safe
    assert empty_rep.mismatch_kind == MISMATCH_OFFSET_DRIFT


@given(st.text(min_size=0, max_size=200))
def test_hypothesis_sanitize_preserves_exact_unicode_length(text: str) -> None:
    cleaned = sanitize_pdf_control_chars(text)
    assert len(cleaned) == len(text)
