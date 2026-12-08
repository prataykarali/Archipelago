"""Relationship-level mapping and graph-schema validation helpers for V5 extraction."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from okf.evidence_bounds.legacy_mapping import (
    AdaptedEdge,
    LegacyVocabulary,
    adapt_legacy_edge,
)
from okf.evidence_bounds.schema import (
    EvidenceQualifiedEdge,
    RelationshipType,
    RoleDirection,
    validate_edge,
)
from okf.evidence_bounds.states import EvidenceSpan, HumanReviewStatus, ProvenanceKind
from okf.evidence_bounds.tokenizer_alignment import (
    sanitize_pdf_control_chars,
    validate_char_span,
)


@dataclass(frozen=True)
class RelationshipValidationBatch:
    """Outputs of validating all relationships in a single V5 extraction record."""

    adapted: tuple[AdaptedEdge, ...]
    edges: tuple[EvidenceQualifiedEdge, ...]
    candidates: tuple[Any, ...]
    reasons: tuple[str, ...]


def validate_relationships_batch(
    *,
    relationships: Sequence[Mapping[str, Any]],
    concept_ids: set[str],
    passage_id: str,
    passage_text: str,
    source_id: str,
    corpus_snapshot_id: str,
    candidate_disposition_cls: Any,
    candidate_record_cls: Any,
) -> RelationshipValidationBatch:
    """Validate and adapt extracted relationships into graph candidates and edges."""
    adapted: list[AdaptedEdge] = []
    edges: list[EvidenceQualifiedEdge] = []
    candidates: list[Any] = []
    reasons: list[str] = []

    def _record(
        relationship_id: str,
        relationship_type: str,
        disposition: Any,
        reason: str,
        raw: Mapping[str, Any],
    ) -> None:
        candidates.append(
            candidate_record_cls(
                relationship_id=relationship_id,
                relationship_type=relationship_type,
                disposition=disposition,
                reason=reason,
                raw=raw,
            )
        )

    sanitized_passage = sanitize_pdf_control_chars(passage_text)
    normalized_passage = " ".join(sanitized_passage.split()).casefold()

    for relationship in relationships:
        mapping = adapt_legacy_edge(
            legacy_edge_id=relationship["relationship_id"],
            vocabulary=LegacyVocabulary.V5_SCHEMA,
            legacy_value=relationship["relationship_type"],
            source_concept_id=relationship["source_concept_id"],
            target_concept_id=relationship["target_concept_id"],
            legacy_metadata={"raw_type": relationship["relationship_type"]},
        )
        adapted.append(mapping)
        if mapping.quarantined or mapping.canonical is None:
            reason = f"{mapping.mapping_status} ({mapping.legacy_value})"
            reasons.append(f"relationship {mapping.legacy_edge_id}: {reason}")
            _record(
                mapping.legacy_edge_id,
                str(mapping.legacy_value),
                candidate_disposition_cls.QUARANTINED_UNRESOLVED,
                reason,
                relationship,
            )
            continue
        if (
            mapping.source_concept_id not in concept_ids
            or mapping.target_concept_id not in concept_ids
        ):
            reason = (
                f"unresolved concept endpoint "
                f"({mapping.source_concept_id} -> {mapping.target_concept_id})"
            )
            reasons.append(f"relationship {mapping.legacy_edge_id}: {reason}")
            _record(
                mapping.legacy_edge_id,
                str(mapping.legacy_value),
                candidate_disposition_cls.QUARANTINED_UNRESOLVED,
                reason,
                relationship,
            )
            continue
        if relationship["direction"] == "target_to_source" and mapping.canonical in {
            RelationshipType.PREREQUISITE_OF,
            RelationshipType.PART_OF,
        }:
            reason = "reversed direction declared for an asymmetric relation; not reinterpreted"
            reasons.append(f"relationship {mapping.legacy_edge_id}: {reason}")
            _record(
                mapping.legacy_edge_id,
                str(mapping.legacy_value),
                candidate_disposition_cls.INVALID_MODEL_OUTPUT,
                reason,
                relationship,
            )
            continue

        def _is_span_verified(candidate: Mapping[str, Any]) -> bool:
            span_text = str(candidate["evidence_span"])
            start_c = candidate.get("start_char")
            end_c = candidate.get("end_char")
            if isinstance(start_c, int) and isinstance(end_c, int):
                return validate_char_span(
                    sanitized_passage,
                    start_c,
                    end_c,
                    expected_surface=sanitize_pdf_control_chars(span_text),
                ).valid
            return (
                " ".join(sanitize_pdf_control_chars(span_text).split()).casefold()
                in normalized_passage
            )

        spans = tuple(
            EvidenceSpan(
                passage_id=passage_id,
                source_id=source_id,
                span_text=candidate["evidence_span"],
                quote_verified=_is_span_verified(candidate),
            )
            for candidate in relationship["evidence_candidates"]
        )
        if not spans:
            _record(
                mapping.legacy_edge_id,
                str(mapping.legacy_value),
                candidate_disposition_cls.AWAITING_EVIDENCE,
                "no verbatim supporting span; retained as a candidate, excluded from the graph",
                relationship,
            )
            continue

        edge = EvidenceQualifiedEdge(
            edge_id=mapping.legacy_edge_id,
            source_concept_id=mapping.source_concept_id,
            target_concept_id=mapping.target_concept_id,
            relationship_type=mapping.canonical,
            direction=RoleDirection.SOURCE_TO_TARGET,
            candidate_passage_ids=tuple(sorted({span.passage_id for span in spans})),
            supporting_spans=spans,
            extraction_method=(
                ProvenanceKind.SOURCE_EXPLICIT
                if relationship["extraction_method"] == "source_extracted"
                else ProvenanceKind.MODEL_INFERRED
            ),
            is_inferred=relationship["is_inferred"],
            review_status=HumanReviewStatus.PENDING_REVIEW,
            corpus_snapshot_id=corpus_snapshot_id,
        )
        problems = validate_edge(edge)
        if problems:
            reasons.extend(f"edge {edge.edge_id}: {problem}" for problem in problems)
            _record(
                mapping.legacy_edge_id,
                str(mapping.legacy_value),
                candidate_disposition_cls.INVALID_MODEL_OUTPUT,
                "; ".join(problems),
                relationship,
            )
            continue
        edges.append(edge)
        _record(
            mapping.legacy_edge_id,
            str(mapping.legacy_value),
            candidate_disposition_cls.SUPPORTED,
            "",
            relationship,
        )

    return RelationshipValidationBatch(
        adapted=tuple(adapted),
        edges=tuple(edges),
        candidates=tuple(candidates),
        reasons=tuple(reasons),
    )
