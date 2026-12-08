"""Evidence-qualified relationship schema (D14-N Workstream D, G2).

Every edge carries its own evidence, provenance and review state. The point is
that a relationship is never "true" merely because both endpoints are.

Direction convention — the single stored convention
---------------------------------------------------
Every edge is stored with ``source_concept_id`` in the *semantically prior* role
and ``target_concept_id`` in the *semantically posterior* role, and the direction
field is always ``RoleDirection.SOURCE_TO_TARGET`` for typed edges. Concretely:

    PREREQUISITE_OF     source is the prerequisite, target is the dependent
    PART_OF             source is the part, target is the whole
    EXTENDS             source extends target
    USES                source uses target
    VARIANT_OF          source is a variant of target
    RELATED_TO          symmetric; ordering is only for determinism
    CONTRASTS_WITH      symmetric; ordering is only for determinism

Reverse navigation is a *derived view* (see ``okf.evidence_bounds.graph``), never
a second stored edge. Storing both directions is how contradictory duplicate
relations get created, so this module refuses to emit them.

Vocabulary conflict, recorded deliberately
------------------------------------------
The repository already contains two incompatible relation vocabularies:

    1. ``okf/config.py::VALID_RELATIONS`` — six lowercase strings, no
       prerequisite/downstream, used by the LLM relation prompt.
    2. ``extraction_schema.json`` — twelve lowercase values including
       ``prerequisite`` and ``downstream``, referenced by no Python code.
    3. ``archipelago/scholarly/contracts/okf_models.py::RelationTypeEnum`` —
       uppercase, citation-oriented, no prerequisite/related_to.

This module introduces one canonical enum for the evidence-bounds feature and
provides explicit, tested adapters in both directions rather than pretending the
vocabularies agree. Reconciliation of the legacy vocabularies is out of scope.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from okf.evidence_bounds.states import (
    UNSPECIFIED_SNAPSHOT,
    EvidenceSpan,
    HumanReviewStatus,
    ProvenanceKind,
)

# An edge ID plus concept IDs plus an evidence pointer should stay small enough to
# inspect in a log line; these are validation bounds, not formatting choices.
MAX_IDENTIFIER_LENGTH = 128
MIN_IDENTIFIER_LENGTH = 1
MAX_SPANS_PER_EDGE = 32


class RelationshipType(StrEnum):
    """Canonical typed relationships for evidence-bounded navigation."""

    PREREQUISITE_OF = "PREREQUISITE_OF"
    RELATED_TO = "RELATED_TO"
    CONTRASTS_WITH = "CONTRASTS_WITH"
    USES = "USES"
    EXTENDS = "EXTENDS"
    EVALUATED_BY = "EVALUATED_BY"
    VARIANT_OF = "VARIANT_OF"
    PART_OF = "PART_OF"


#: Relationship types whose reversed reading means something different, so a
#: mirrored duplicate is a contradiction rather than a harmless redundancy.
ASYMMETRIC_TYPES: frozenset[RelationshipType] = frozenset(
    {
        RelationshipType.PREREQUISITE_OF,
        RelationshipType.PART_OF,
        RelationshipType.EXTENDS,
        RelationshipType.USES,
        RelationshipType.EVALUATED_BY,
        RelationshipType.VARIANT_OF,
    }
)

#: Types where a -> b and b -> a describe the same fact.
SYMMETRIC_TYPES: frozenset[RelationshipType] = frozenset(
    {RelationshipType.RELATED_TO, RelationshipType.CONTRASTS_WITH}
)

LEGACY_VALID_RELATIONS_TO_CANONICAL: Mapping[str, RelationshipType] = {
    "contrasts_with": RelationshipType.CONTRASTS_WITH,
    "uses": RelationshipType.USES,
    "extends": RelationshipType.EXTENDS,
    "evaluated_by": RelationshipType.EVALUATED_BY,
    "variant_of": RelationshipType.VARIANT_OF,
    "part_of": RelationshipType.PART_OF,
}

#: Canonical -> V5 spelling. The two vocabularies do not agree by simple
#: lowercasing: PREREQUISITE_OF is spelled "prerequisite" in the V5 schema, so
#: ``str(type).lower()`` yields the invalid value "prerequisite_of". This table is
#: the only sanctioned translation.
CANONICAL_TO_V5_TYPE: Mapping[RelationshipType, str] = {
    RelationshipType.PREREQUISITE_OF: "prerequisite",
    RelationshipType.RELATED_TO: "related_to",
    RelationshipType.CONTRASTS_WITH: "contrasts_with",
    RelationshipType.USES: "uses",
    RelationshipType.EXTENDS: "extends",
    RelationshipType.EVALUATED_BY: "evaluated_by",
    RelationshipType.VARIANT_OF: "variant_of",
    RelationshipType.PART_OF: "part_of",
}

V5_SCHEMA_TYPE_TO_CANONICAL: Mapping[str, RelationshipType] = {
    "prerequisite": RelationshipType.PREREQUISITE_OF,
    "related_to": RelationshipType.RELATED_TO,
    "contrasts_with": RelationshipType.CONTRASTS_WITH,
    "uses": RelationshipType.USES,
    "extends": RelationshipType.EXTENDS,
    "evaluated_by": RelationshipType.EVALUATED_BY,
    "variant_of": RelationshipType.VARIANT_OF,
    "part_of": RelationshipType.PART_OF,
}

#: ``downstream`` is the inverse statement of ``prerequisite``: A downstream_of B
#: means B is a prerequisite of A. Keeping it explicit avoids a silent inversion.
V5_DOWNSTREAM = "downstream"


class RoleDirection(StrEnum):
    """Stored direction. Typed edges are always stored SOURCE_TO_TARGET."""

    SOURCE_TO_TARGET = "source_to_target"
    UNDIRECTED = "undirected"


class EvidenceClass(StrEnum):
    """The four relationship provenance classes the brief requires keeping apart.

    Source support does not establish pedagogical prerequisite validity, which is
    why ``SOURCE_EXPLICIT`` and ``INDEPENDENTLY_REVIEWED_PEDAGOGICAL`` are distinct.
    """

    SOURCE_EXPLICIT = "A_SOURCE_EXPLICIT"
    MODEL_INFERRED = "B_MODEL_INFERRED"
    INDEPENDENTLY_REVIEWED_PEDAGOGICAL = "C_REVIEWED_PEDAGOGICAL"
    NO_ESTABLISHED_EVIDENCE = "D_NO_ESTABLISHED_EVIDENCE"


@dataclass(frozen=True)
class EvidenceQualifiedEdge:
    """One relationship with its evidence, provenance and review state attached."""

    edge_id: str
    source_concept_id: str
    target_concept_id: str
    relationship_type: RelationshipType
    direction: RoleDirection
    candidate_passage_ids: tuple[str, ...] = ()
    supporting_spans: tuple[EvidenceSpan, ...] = ()
    extraction_method: ProvenanceKind = ProvenanceKind.UNKNOWN
    is_inferred: bool = True
    review_status: HumanReviewStatus = HumanReviewStatus.PENDING_REVIEW
    corpus_snapshot_id: str = UNSPECIFIED_SNAPSHOT
    graph_version: str = ""

    @property
    def evidence_class(self) -> EvidenceClass:
        """Classify provenance. Review outranks inference outranks source support."""
        if self.review_status is HumanReviewStatus.REVIEWED_SUPPORTED:
            return EvidenceClass.INDEPENDENTLY_REVIEWED_PEDAGOGICAL
        if self.is_inferred:
            return EvidenceClass.MODEL_INFERRED
        verified = any(span.quote_verified for span in self.supporting_spans)
        if self.extraction_method is ProvenanceKind.SOURCE_EXPLICIT and verified:
            return EvidenceClass.SOURCE_EXPLICIT
        return EvidenceClass.NO_ESTABLISHED_EVIDENCE

    @property
    def is_validated_guidance(self) -> bool:
        """True only when a human has reviewed it, or the source states it plainly.

        A model-inferred prerequisite is never validated guidance, however
        plausible it looks.
        """
        return self.evidence_class in {
            EvidenceClass.INDEPENDENTLY_REVIEWED_PEDAGOGICAL,
            EvidenceClass.SOURCE_EXPLICIT,
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialise deterministically for storage and hashing."""
        return {
            "edge_id": self.edge_id,
            "source_concept_id": self.source_concept_id,
            "target_concept_id": self.target_concept_id,
            "relationship_type": str(self.relationship_type),
            "direction": str(self.direction),
            "candidate_passage_ids": list(self.candidate_passage_ids),
            "supporting_spans": [
                {
                    "passage_id": span.passage_id,
                    "source_id": span.source_id,
                    "span_text": span.span_text,
                    "quote_verified": span.quote_verified,
                    "char_start": span.char_start,
                    "char_end": span.char_end,
                }
                for span in self.supporting_spans
            ],
            "extraction_method": str(self.extraction_method),
            "is_inferred": self.is_inferred,
            "review_status": str(self.review_status),
            "evidence_class": str(self.evidence_class),
            "corpus_snapshot_id": self.corpus_snapshot_id,
            "graph_version": self.graph_version,
        }


def validate_edge(edge: EvidenceQualifiedEdge) -> list[str]:
    """Return structural problems with one edge. Empty list means well-formed.

    This validates shape and internal consistency only. It makes no claim about
    whether the relationship is true or pedagogically sound.
    """
    problems: list[str] = []

    for field_name, value in (
        ("edge_id", edge.edge_id),
        ("source_concept_id", edge.source_concept_id),
        ("target_concept_id", edge.target_concept_id),
    ):
        if not (MIN_IDENTIFIER_LENGTH <= len(value) <= MAX_IDENTIFIER_LENGTH):
            problems.append(
                f"{field_name} length {len(value)} outside "
                f"[{MIN_IDENTIFIER_LENGTH}, {MAX_IDENTIFIER_LENGTH}]"
            )

    if edge.source_concept_id == edge.target_concept_id:
        problems.append("self-loop: source_concept_id equals target_concept_id")

    if edge.direction is not RoleDirection.SOURCE_TO_TARGET:
        problems.append(
            f"typed edge stored with direction {edge.direction!r}; the single stored "
            "convention is SOURCE_TO_TARGET. Reverse views are derived, not stored."
        )

    if len(edge.supporting_spans) > MAX_SPANS_PER_EDGE:
        problems.append(
            f"{len(edge.supporting_spans)} supporting spans exceeds {MAX_SPANS_PER_EDGE}"
        )

    if edge.is_inferred and edge.extraction_method is ProvenanceKind.SOURCE_EXPLICIT:
        problems.append("contradiction: is_inferred=True but extraction_method=source_explicit")

    if not edge.is_inferred and edge.extraction_method is ProvenanceKind.MODEL_INFERRED:
        problems.append("contradiction: is_inferred=False but extraction_method=model_inferred")

    span_passages = {span.passage_id for span in edge.supporting_spans}
    orphaned = span_passages - set(edge.candidate_passage_ids)
    if edge.candidate_passage_ids and orphaned:
        problems.append(
            "supporting spans reference passages not listed in candidate_passage_ids: "
            f"{sorted(orphaned)}"
        )

    if edge.is_validated_guidance and not edge.candidate_passage_ids:
        problems.append(
            "VALIDATED_GUIDANCE_WITHOUT_EVIDENCE: an edge cannot be validated guidance "
            "and carry no candidate passage"
        )

    return problems


def from_v5_record(record: Mapping[str, Any]) -> EvidenceQualifiedEdge:
    """Adapt a V5 ``extraction_schema.json`` relationship object.

    ``downstream`` is inverted into ``PREREQUISITE_OF`` so that reversal is an
    explicit, auditable transformation rather than an accident.
    """
    raw_type = str(record.get("relationship_type", ""))
    if raw_type == V5_DOWNSTREAM:
        canonical = RelationshipType.PREREQUISITE_OF
        source_id = str(record.get("target_concept_id", ""))
        target_id = str(record.get("source_concept_id", ""))
    else:
        canonical = V5_SCHEMA_TYPE_TO_CANONICAL.get(raw_type, RelationshipType.RELATED_TO)
        source_id = str(record.get("source_concept_id", ""))
        target_id = str(record.get("target_concept_id", ""))

    is_inferred = bool(record.get("is_inferred", True))
    method_raw = str(record.get("extraction_method", ""))
    method = (
        ProvenanceKind.SOURCE_EXPLICIT
        if method_raw == "source_extracted"
        else ProvenanceKind.MODEL_INFERRED
    )

    spans = tuple(
        EvidenceSpan(
            passage_id=str(record.get("passage_id", "")),
            source_id=str(record.get("source_id", "")),
            span_text=str(candidate.get("evidence_text", "")),
            quote_verified=bool(candidate.get("evidence_span")),
        )
        for candidate in record.get("evidence_candidates", [])
    )

    return EvidenceQualifiedEdge(
        edge_id=str(record.get("relationship_id", "")),
        source_concept_id=source_id,
        target_concept_id=target_id,
        relationship_type=canonical,
        direction=RoleDirection.SOURCE_TO_TARGET,
        candidate_passage_ids=tuple({span.passage_id for span in spans if span.passage_id}),
        supporting_spans=spans,
        extraction_method=method,
        is_inferred=is_inferred,
        review_status=HumanReviewStatus.PENDING_REVIEW,
        corpus_snapshot_id=str(record.get("corpus_snapshot_id", UNSPECIFIED_SNAPSHOT)),
    )


def to_v5_record(edge: EvidenceQualifiedEdge) -> dict[str, Any]:
    """Render an edge back into the V5 relationship shape for storage."""
    return {
        "relationship_id": edge.edge_id,
        "source_concept_id": edge.source_concept_id,
        "target_concept_id": edge.target_concept_id,
        "relationship_type": CANONICAL_TO_V5_TYPE[edge.relationship_type],
        "direction": str(edge.direction),
        "extraction_method": (
            "source_extracted"
            if edge.extraction_method is ProvenanceKind.SOURCE_EXPLICIT
            else "llm_inferred"
        ),
        "is_inferred": edge.is_inferred,
        "source_extracted": not edge.is_inferred,
        "evidence_candidates": [
            {
                "evidence_text": span.span_text,
                "evidence_span": span.span_text if span.quote_verified else None,
            }
            for span in edge.supporting_spans
        ],
        "review_status": str(edge.review_status),
        "corpus_snapshot_id": edge.corpus_snapshot_id,
    }


def edges_from_records(records: Iterable[Mapping[str, Any]]) -> list[EvidenceQualifiedEdge]:
    """Adapt many V5 relationship records, ordered deterministically by edge_id."""
    return sorted((from_v5_record(record) for record in records), key=lambda e: e.edge_id)


GRAPH_EVIDENCE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft-07/schema#",
    "$id": "https://archipelago.ai/schemas/d14n/graph_evidence_schema.json",
    "title": "D14-N evidence-qualified relationship",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "edge_id",
        "source_concept_id",
        "target_concept_id",
        "relationship_type",
        "direction",
        "candidate_passage_ids",
        "supporting_spans",
        "extraction_method",
        "is_inferred",
        "review_status",
        "evidence_class",
        "corpus_snapshot_id",
        "graph_version",
    ],
    "properties": {
        "edge_id": {
            "type": "string",
            "minLength": MIN_IDENTIFIER_LENGTH,
            "maxLength": MAX_IDENTIFIER_LENGTH,
        },
        "source_concept_id": {"type": "string", "minLength": MIN_IDENTIFIER_LENGTH},
        "target_concept_id": {"type": "string", "minLength": MIN_IDENTIFIER_LENGTH},
        "relationship_type": {"type": "string", "enum": [str(t) for t in RelationshipType]},
        "direction": {"type": "string", "enum": [str(d) for d in RoleDirection]},
        "candidate_passage_ids": {"type": "array", "items": {"type": "string"}},
        "supporting_spans": {
            "type": "array",
            "maxItems": MAX_SPANS_PER_EDGE,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["passage_id", "source_id", "span_text", "quote_verified"],
                "properties": {
                    "passage_id": {"type": "string"},
                    "source_id": {"type": "string"},
                    "span_text": {"type": "string"},
                    "quote_verified": {"type": "boolean"},
                    "char_start": {"type": ["integer", "null"]},
                    "char_end": {"type": ["integer", "null"]},
                },
            },
        },
        "extraction_method": {"type": "string", "enum": [str(p) for p in ProvenanceKind]},
        "is_inferred": {"type": "boolean"},
        "review_status": {"type": "string", "enum": [str(r) for r in HumanReviewStatus]},
        "evidence_class": {"type": "string", "enum": [str(c) for c in EvidenceClass]},
        "corpus_snapshot_id": {"type": "string"},
        "graph_version": {"type": "string"},
    },
}
