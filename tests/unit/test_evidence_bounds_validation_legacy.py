"""Unit tests for V5 extraction validation and legacy relation mapping (D14-N.2).

Covers the ten mandated extraction cases plus the non-destructive mapping
guarantees: nothing is reinterpreted silently, and unmappable legacy
relationships are quarantined rather than coerced.
"""

from __future__ import annotations

import json

import pytest

from okf.evidence_bounds.graph import EvidenceQualifiedGraph
from okf.evidence_bounds.legacy_mapping import (
    LegacyVocabulary,
    MappingStatus,
    adapt_legacy_edge,
    map_legacy,
)
from okf.evidence_bounds.schema import RelationshipType
from okf.evidence_bounds.validation import (
    IngestionConfig,
    validate_raw_extraction,
)

pytestmark = pytest.mark.unit

CONFIG = IngestionConfig(
    corpus_snapshot_id="snapshot_test_001",
    source_id="src_dev",
    extraction_utc="2026-11-29T00:00:00+00:00",
    domain_hint="Operating Systems",
)
PASSAGE_ID = "pass_os_02"
PASSAGE_TEXT = "Virtual memory divides the address space into pages. A page fault occurs."
KNOWN = ("c_page_table", "c_virtual_memory", "c_page_fault")


def _concept(concept_id: str, name: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "concept_id": concept_id,
        "concept_name": name,
        "definition": "a definition stated in the text",
        "definition_provenance": "source_extracted",
        "definition_evidence_candidates": [
            {
                "evidence_text": "Virtual memory divides the address space into pages",
                "evidence_span": "Virtual memory divides the address space into pages",
            }
        ],
        "concept_type": "definition",
        "difficulty": "foundational",
        "source_extracted": True,
        "review_status": "PENDING_REVIEW",
    }
    base.update(overrides)
    return base


def _relationship(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "relationship_id": "r1",
        "source_concept_id": "c_page_table",
        "target_concept_id": "c_virtual_memory",
        "relationship_type": "part_of",
        "direction": "source_to_target",
        "extraction_method": "llm_inferred",
        "is_inferred": True,
        "evidence_candidates": [
            {"evidence_text": "A page table maps pages", "evidence_span": None}
        ],
        "source_extracted": False,
        "review_status": "PENDING_REVIEW",
    }
    base.update(overrides)
    return base


def _payload(concepts=None, relationships=None) -> str:
    return json.dumps(
        {
            "passage_id": PASSAGE_ID,
            "concepts": concepts
            if concepts is not None
            else [_concept("c_page_table", "Page Table")],
            "relationships": relationships if relationships is not None else [],
        }
    )


def _run(raw: str):
    return validate_raw_extraction(
        raw,
        passage_id=PASSAGE_ID,
        passage_text=PASSAGE_TEXT,
        known_concepts=KNOWN,
        config=CONFIG,
    )


# -- the ten mandated cases -------------------------------------------------
def test_valid_output_is_accepted() -> None:
    outcome = _run(_payload())
    assert outcome.accepted is True, outcome.reasons
    assert outcome.record is not None
    assert outcome.record["review"]["status"] == "PENDING_REVIEW"


def test_invalid_json_is_quarantined_and_raw_preserved() -> None:
    outcome = _run('{"concepts": [{"concept_name": "cut off')
    assert outcome.accepted is False
    assert outcome.raw_output.startswith('{"concepts"')
    assert any("parse failed" in reason for reason in outcome.reasons)


def test_missing_required_field_is_quarantined() -> None:
    outcome = _run(_payload(concepts=[{"concept_id": "c1", "concept_type": "definition"}]))
    assert outcome.accepted is False
    assert any("missing required concept_name" in reason for reason in outcome.reasons)


def test_unknown_relationship_type_is_quarantined_not_coerced() -> None:
    outcome = _run(_payload(relationships=[_relationship(relationship_type="causes_chaos")]))
    assert outcome.accepted is False
    # The V5 schema enum rejects it before the mapping table is consulted; either
    # rejection is acceptable, silently coercing it is not.
    assert any(
        "relationship_type" in reason or "QUARANTINED" in reason for reason in outcome.reasons
    ), outcome.reasons
    assert outcome.edges == ()


def test_reversed_prerequisite_direction_is_quarantined() -> None:
    outcome = _run(
        _payload(
            relationships=[
                _relationship(relationship_type="prerequisite", direction="target_to_source")
            ]
        )
    )
    assert outcome.accepted is False
    assert any("reversed direction" in reason for reason in outcome.reasons)


def test_unresolved_concept_endpoint_is_quarantined() -> None:
    outcome = _run(
        _payload(
            concepts=[_concept("c_page_table", "Page Table")],
            relationships=[
                _relationship(source_concept_id="c_page_table", target_concept_id="c_missing")
            ],
        )
    )
    assert outcome.accepted is False
    assert any("unresolved concept endpoint" in reason for reason in outcome.reasons)


def test_fabricated_passage_identity_is_rejected() -> None:
    raw = json.dumps({"passage_id": "pass_invented_99", "concepts": [], "relationships": []})
    outcome = _run(raw)
    assert outcome.accepted is False
    assert any("fabricated passage identity" in reason for reason in outcome.reasons)


def test_missing_evidence_is_accepted_but_counted() -> None:
    outcome = _run(
        _payload(
            concepts=[_concept("c_page_table", "Page Table", definition_evidence_candidates=[])],
            relationships=[_relationship()],
        )
    )
    assert outcome.accepted is True, outcome.reasons
    assert outcome.evidence_missing_count >= 1


def test_empty_relationship_list_is_accepted() -> None:
    outcome = _run(_payload(relationships=[]))
    assert outcome.accepted is True, outcome.reasons
    assert outcome.record is not None
    assert outcome.record["relationships"] == []


def test_conflicting_evidence_surfaces_as_graph_inconsistency() -> None:
    outcome = _run(
        _payload(
            relationships=[
                # Both carry a verbatim span, so they reach the graph and the
                # contradiction is what is under test - not the evidence policy.
                _relationship(
                    relationship_id="r1",
                    relationship_type="prerequisite",
                    evidence_candidates=[
                        {
                            "evidence_text": "A page fault occurs",
                            "evidence_span": "A page fault occurs",
                        }
                    ],
                ),
                _relationship(
                    relationship_id="r2",
                    relationship_type="prerequisite",
                    source_concept_id="c_virtual_memory",
                    target_concept_id="c_page_table",
                    evidence_candidates=[
                        {
                            "evidence_text": "A page fault occurs",
                            "evidence_span": "A page fault occurs",
                        }
                    ],
                ),
            ]
        )
    )
    # Each edge is individually well-formed; the contradiction is a graph-level fact.
    assert outcome.accepted is True, outcome.reasons
    graph = EvidenceQualifiedGraph.from_edges(outcome.edges, known_concept_ids=KNOWN)
    report = graph.integrity_report()
    assert report.direction_inconsistencies, "reversed pair must be reported"
    assert len(graph.edges) == 2, "contradiction must not be resolved by deletion"


# -- legacy mapping ---------------------------------------------------------
def test_okf_config_relations_map_cleanly() -> None:
    mapping = map_legacy(LegacyVocabulary.OKF_CONFIG, "part_of")
    assert mapping.status is MappingStatus.MAPPED
    assert mapping.canonical is RelationshipType.PART_OF
    assert mapping.is_safe_to_apply is True


def test_unlocks_requires_a_derived_view_not_a_stored_edge() -> None:
    mapping = map_legacy(LegacyVocabulary.KUZU_EDGE, "UNLOCKS")
    assert mapping.status is MappingStatus.DERIVED_VIEW_REQUIRED
    assert mapping.canonical is None
    assert mapping.is_safe_to_apply is False


def test_scholarly_citation_relations_are_quarantined() -> None:
    mapping = map_legacy(LegacyVocabulary.SCHOLARLY_ENUM, "CITES")
    assert mapping.status is MappingStatus.QUARANTINED_UNRESOLVED
    assert mapping.canonical is None


def test_downstream_inverts_endpoints_and_preserves_legacy_id() -> None:
    adapted = adapt_legacy_edge(
        legacy_edge_id="legacy_42",
        vocabulary=LegacyVocabulary.V5_SCHEMA,
        legacy_value="downstream",
        source_concept_id="dependent",
        target_concept_id="prerequisite",
        legacy_metadata={"origin": "v5_record"},
    )
    assert adapted.mapping_status is MappingStatus.INVERSION_REQUIRED
    assert adapted.source_concept_id == "prerequisite"
    assert adapted.target_concept_id == "dependent"
    assert adapted.legacy_edge_id == "legacy_42"
    assert adapted.legacy_metadata == {"origin": "v5_record"}


def test_quarantined_edge_keeps_original_endpoints_and_metadata() -> None:
    adapted = adapt_legacy_edge(
        legacy_edge_id="legacy_99",
        vocabulary=LegacyVocabulary.SCHOLARLY_ENUM,
        legacy_value="CONTRADICTS",
        source_concept_id="paper_a",
        target_concept_id="paper_b",
        legacy_metadata={"page": 4},
    )
    assert adapted.quarantined is True
    assert adapted.source_concept_id == "paper_a"
    assert adapted.target_concept_id == "paper_b"
    assert adapted.canonical is None


def test_unknown_legacy_value_is_quarantined_not_guessed() -> None:
    mapping = map_legacy(LegacyVocabulary.KUZU_EDGE, "MYSTERY_EDGE")
    assert mapping.status is MappingStatus.QUARANTINED_UNRESOLVED
    assert mapping.canonical is None
