"""V5 extraction validation pipeline (D14-N.2 Task 3).

Enforces ``extraction_schema.json`` between raw model output and the graph, which
the active ingestion pipeline previously did not do.

Pipeline, each stage recorded:

    RAW_PRESERVED -> PARSED -> SCHEMA_VALIDATED -> ENRICHED
                  -> RELATION_MAPPED -> GRAPH_SCHEMA_VALIDATED -> ACCEPTED|QUARANTINED

Principles enforced in code:

*   the raw prediction is retained whatever happens downstream;
*   deterministic metadata (ids, snapshot, review status) is assigned only where
    it is derivable, never invented;
*   a required *semantic* field that the model omitted causes quarantine rather
    than a fabricated default — there is no "difficulty" to guess;
*   empty relationship lists are legitimate and accepted;
*   every edge reaching the graph carries PENDING_REVIEW.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
import hashlib
import json
from pathlib import Path
from typing import Any

from okf.evidence_bounds._relationship_validation import validate_relationships_batch
from okf.evidence_bounds.legacy_mapping import AdaptedEdge
from okf.evidence_bounds.parsing import recover_json_object
from okf.evidence_bounds.schema import EvidenceQualifiedEdge, RoleDirection
from okf.evidence_bounds.states import HumanReviewStatus

SCHEMA_VERSION = "v5"
CONCEPT_NAME_MAX = 50
VALID_CONCEPT_TYPES = frozenset(
    {"method", "metric", "technique", "theory", "tool", "dataset", "result", "definition"}
)
VALID_DIFFICULTIES = frozenset({"foundational", "intermediate", "advanced", "expert"})
DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "extraction_schema.json"


class Stage(StrEnum):
    """Pipeline stages, in order."""

    RAW_PRESERVED = "raw_preserved"
    PARSED = "parsed"
    SCHEMA_VALIDATED = "schema_validated"
    ENRICHED = "enriched"
    RELATION_MAPPED = "relation_mapped"
    GRAPH_SCHEMA_VALIDATED = "graph_schema_validated"
    ACCEPTED = "accepted"
    QUARANTINED = "quarantined"


class CandidateDisposition(StrEnum):
    """What happened to one relationship candidate.

    The four categories are deliberately distinct. Collapsing "awaiting evidence"
    into "invalid" would erase a legitimate research object; collapsing
    "quarantined" into "invalid" would hide a mapping decision.
    """

    SUPPORTED = "SUPPORTED_DIRECTLY"
    AWAITING_EVIDENCE = "AWAITING_EVIDENCE"
    INVALID_MODEL_OUTPUT = "INVALID_MODEL_OUTPUT"
    QUARANTINED_UNRESOLVED = "QUARANTINED_UNRESOLVED"


@dataclass(frozen=True)
class CandidateRecord:
    """A relationship candidate preserved for audit, whatever its disposition.

    ``raw`` holds the enriched relationship verbatim so a rejected candidate can be
    inspected later. AWAITING_EVIDENCE candidates never reach the graph, so they
    can never appear as authoritative navigation.
    """

    relationship_id: str
    relationship_type: str
    disposition: CandidateDisposition
    reason: str
    raw: Mapping[str, Any]


@dataclass(frozen=True)
class IngestionConfig:
    """Deterministic inputs to enrichment. No clock, no randomness."""

    corpus_snapshot_id: str
    source_id: str
    extraction_utc: str
    domain_hint: str = "unclassified"
    schema_path: Path = DEFAULT_SCHEMA_PATH


@dataclass(frozen=True)
class ValidationOutcome:
    """Result for one raw prediction. The raw text is always retained."""

    raw_output: str
    stages: tuple[Stage, ...]
    accepted: bool
    reasons: tuple[str, ...] = ()
    record: Mapping[str, Any] | None = None
    edges: tuple[EvidenceQualifiedEdge, ...] = ()
    adapted: tuple[AdaptedEdge, ...] = ()
    evidence_missing_count: int = 0
    candidates: tuple[CandidateRecord, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def quarantined(self) -> bool:
        return not self.accepted


def load_schema(path: Path = DEFAULT_SCHEMA_PATH) -> dict[str, Any]:
    """Load the V5 extraction schema. Raises rather than silently skipping."""
    return json.loads(path.read_text())


def _validator(schema: dict[str, Any]) -> Any:
    from jsonschema import Draft7Validator

    return Draft7Validator(schema)


def _evidence_candidates(entries: Any) -> tuple[list[dict[str, Any]], int]:
    """Copy evidence candidates verbatim; count how many are absent."""
    if not isinstance(entries, list):
        return [], 0
    kept: list[dict[str, Any]] = []
    missing = 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("evidence_text") or "").strip()
        span = entry.get("evidence_span")
        if not isinstance(span, str) or not span.strip():
            # The V5 schema types evidence_span as a string, so a candidate with no
            # verbatim span cannot be represented. Inventing one would be
            # fabrication and coercing "" would fake verification. Drop the
            # candidate and count it; missing evidence is still visible in the
            # outcome and the raw prediction is preserved upstream.
            missing += 1
            continue
        kept.append({"evidence_text": text, "evidence_span": span})
    return kept, missing


def enrich_record(
    parsed: Mapping[str, Any],
    *,
    passage_id: str,
    passage_text: str,
    config: IngestionConfig,
) -> tuple[dict[str, Any] | None, list[str], int]:
    """Build a V5 record deterministically. Never fabricates semantic fields."""
    reasons: list[str] = []
    evidence_missing = 0

    concepts_out: list[dict[str, Any]] = []
    seen_ids: dict[str, str] = {}
    raw_concepts = parsed.get("concepts")
    if not isinstance(raw_concepts, list):
        return None, ["concepts is not a list"], evidence_missing

    for index, item in enumerate(raw_concepts):
        if not isinstance(item, dict):
            reasons.append(f"concept {index} is not an object")
            continue
        name = " ".join(str(item.get("concept_name") or "").split())
        if not name:
            reasons.append(f"concept {index} missing required concept_name")
            continue
        if len(name) > CONCEPT_NAME_MAX:
            reasons.append(f"concept {index} concept_name exceeds {CONCEPT_NAME_MAX} characters")
            continue
        concept_type = str(item.get("concept_type") or "").strip().lower()
        if concept_type not in VALID_CONCEPT_TYPES:
            reasons.append(
                f"concept {name!r} has concept_type {concept_type!r} outside the schema enum; "
                "refusing to invent a required semantic field"
            )
            continue
        difficulty = str(item.get("difficulty") or "").strip().lower()
        if difficulty not in VALID_DIFFICULTIES:
            reasons.append(
                f"concept {name!r} has difficulty {difficulty!r} outside the schema enum; "
                "refusing to invent a required semantic field"
            )
            continue

        # Prefer the producer's own id so relationships resolve; fall back to a
        # stable digest. ``hash()`` must never be used here - it varies per process.
        supplied_id = str(item.get("concept_id") or "").strip()
        concept_id = supplied_id or (
            "c_" + hashlib.sha256(name.casefold().encode()).hexdigest()[:12]
        )
        seen_ids[name.casefold()] = concept_id
        candidates, missing = _evidence_candidates(item.get("definition_evidence_candidates"))
        evidence_missing += missing
        definition = item.get("definition")
        concepts_out.append(
            {
                "concept_id": concept_id,
                "concept_name": name,
                "definition": definition if definition else "missing",
                "definition_provenance": ("source_extracted" if definition else "missing"),
                "definition_evidence_candidates": candidates,
                "concept_type": concept_type,
                "difficulty": difficulty,
                "source_extracted": bool(item.get("source_extracted", bool(definition))),
                "review_status": HumanReviewStatus.PENDING_REVIEW.value,
            }
        )

    relationships_out: list[dict[str, Any]] = []
    raw_relationships = parsed.get("relationships")
    if raw_relationships is None:
        raw_relationships = []
    if not isinstance(raw_relationships, list):
        reasons.append("relationships is not a list")
        raw_relationships = []

    for index, item in enumerate(raw_relationships, start=1):
        if not isinstance(item, dict):
            reasons.append(f"relationship {index} is not an object")
            continue
        source_id = str(item.get("source_concept_id") or "").strip()
        target_id = str(item.get("target_concept_id") or "").strip()
        if not source_id or not target_id:
            reasons.append(f"relationship {index} missing source or target concept id")
            continue
        candidates, missing = _evidence_candidates(item.get("evidence_candidates"))
        # A relationship with no evidence candidates at all is also missing
        # evidence. Counting only dropped span-less entries would under-report it.
        evidence_missing += missing if (candidates or missing) else 1
        relationships_out.append(
            {
                "relationship_id": str(item.get("relationship_id") or f"r{index}"),
                "source_concept_id": source_id,
                "target_concept_id": target_id,
                "relationship_type": str(item.get("relationship_type") or "").strip(),
                "direction": str(item.get("direction") or RoleDirection.SOURCE_TO_TARGET.value),
                "extraction_method": str(item.get("extraction_method") or "llm_inferred"),
                "is_inferred": bool(item.get("is_inferred", True)),
                "evidence_candidates": candidates,
                "source_extracted": bool(item.get("source_extracted", False)),
                "review_status": HumanReviewStatus.PENDING_REVIEW.value,
            }
        )

    record = {
        "record_id": f"rec_{config.source_id}_{passage_id}",
        "schema_version": SCHEMA_VERSION,
        "corpus_snapshot_id": config.corpus_snapshot_id,
        "source_id": config.source_id,
        "passage_id": passage_id,
        "domain_hint": config.domain_hint,
        "extraction_utc": config.extraction_utc,
        "concepts": concepts_out,
        "relationships": relationships_out,
        "review": {
            "status": HumanReviewStatus.PENDING_REVIEW.value,
            "reviewer_id": "",
            "reviewed_at_utc": "",
        },
    }
    del passage_text  # recorded upstream; enrichment adds no semantic content
    return record, reasons, evidence_missing


def validate_raw_extraction(
    raw_output: str,
    *,
    passage_id: str,
    passage_text: str,
    known_concepts: Sequence[str],
    config: IngestionConfig,
    schema: dict[str, Any] | None = None,
) -> ValidationOutcome:
    """Run the full pipeline for one raw prediction."""
    stages: list[Stage] = [Stage.RAW_PRESERVED]
    reasons: list[str] = []

    parse = recover_json_object(raw_output)
    if parse.payload is None:
        return ValidationOutcome(
            raw_output=raw_output,
            stages=(*stages, Stage.QUARANTINED),
            accepted=False,
            reasons=(f"parse failed: {parse.error}",),
        )
    stages.append(Stage.PARSED)

    parsed_passage = str(parse.payload.get("passage_id") or "").strip()
    if parsed_passage and parsed_passage != passage_id:
        return ValidationOutcome(
            raw_output=raw_output,
            stages=(*stages, Stage.QUARANTINED),
            accepted=False,
            reasons=(
                f"fabricated passage identity: model asserted {parsed_passage!r} "
                f"but the passage is {passage_id!r}",
            ),
        )

    record, enrich_reasons, evidence_missing = enrich_record(
        parse.payload,
        passage_id=passage_id,
        passage_text=passage_text,
        config=config,
    )
    reasons.extend(enrich_reasons)
    if record is None:
        return ValidationOutcome(
            raw_output=raw_output,
            stages=(*stages, Stage.QUARANTINED),
            accepted=False,
            reasons=tuple(reasons),
        )
    stages.append(Stage.ENRICHED)

    active_schema = schema if schema is not None else load_schema(config.schema_path)
    validator = _validator(active_schema)
    errors = sorted(validator.iter_errors(record), key=lambda error: list(error.path))
    if errors:
        for error in errors[:5]:
            reasons.append(
                f"schema: {'/'.join(str(part) for part in error.path) or '<root>'} {error.message}"
            )
        stages.extend([Stage.SCHEMA_VALIDATED, Stage.QUARANTINED])
        return ValidationOutcome(
            raw_output=raw_output,
            stages=tuple(stages),
            accepted=False,
            reasons=tuple(reasons),
            record=record,
            evidence_missing_count=evidence_missing,
        )
    stages.append(Stage.SCHEMA_VALIDATED)

    known = set(known_concepts)
    concept_ids = {concept["concept_id"] for concept in record["concepts"]} | known
    batch = validate_relationships_batch(
        relationships=record["relationships"],
        concept_ids=concept_ids,
        passage_id=passage_id,
        passage_text=passage_text,
        source_id=config.source_id,
        corpus_snapshot_id=config.corpus_snapshot_id,
        candidate_disposition_cls=CandidateDisposition,
        candidate_record_cls=CandidateRecord,
    )
    reasons.extend(batch.reasons)

    stages.append(Stage.RELATION_MAPPED)
    stages.append(Stage.GRAPH_SCHEMA_VALIDATED)

    accepted = not reasons
    stages.append(Stage.ACCEPTED if accepted else Stage.QUARANTINED)
    return ValidationOutcome(
        raw_output=raw_output,
        stages=tuple(stages),
        accepted=accepted,
        reasons=tuple(reasons),
        record=record,
        edges=batch.edges,
        adapted=batch.adapted,
        candidates=batch.candidates,
        evidence_missing_count=evidence_missing,
        notes=("empty relationship list accepted" if not record["relationships"] else "",),
    )
