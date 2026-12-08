"""Canonical relation contract and non-destructive legacy adapters (D14-N.2 Task 2).

The repository carries three mutually incompatible relation vocabularies plus the
Kuzu edge tables. This module does **not** rewrite any of them. It defines one
canonical vocabulary, maps each legacy vocabulary explicitly, and marks anything
it cannot justify as quarantined rather than guessing.

Every mapping records:
    source vocabulary, legacy value, canonical result, mapping status, rationale

Nothing here mutates a graph artifact. Original edge ids and legacy metadata are
carried through untouched so historical relationships remain traceable.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from okf.evidence_bounds.schema import RelationshipType, RoleDirection


class LegacyVocabulary(StrEnum):
    """The vocabularies that actually exist in this repository."""

    OKF_CONFIG = "okf_config_valid_relations"
    V5_SCHEMA = "extraction_schema_json"
    SCHOLARLY_ENUM = "scholarly_RelationTypeEnum"
    KUZU_EDGE = "kuzu_edge_table"


class MappingStatus(StrEnum):
    """How confidently a legacy value maps onto the canonical vocabulary."""

    MAPPED = "MAPPED"
    INVERSION_REQUIRED = "INVERSION_REQUIRED"
    DERIVED_VIEW_REQUIRED = "DERIVED_VIEW_REQUIRED"
    QUARANTINED_UNRESOLVED = "QUARANTINED_UNRESOLVED"


@dataclass(frozen=True)
class LegacyMapping:
    """One legacy value and what may safely be done with it."""

    vocabulary: LegacyVocabulary
    legacy_value: str
    canonical: RelationshipType | None
    status: MappingStatus
    invert_endpoints: bool
    rationale: str

    @property
    def is_safe_to_apply(self) -> bool:
        """Only a plain mapping may be applied without further human decision."""
        return self.status is MappingStatus.MAPPED and self.canonical is not None


#: okf/config.py::VALID_RELATIONS - six lowercase values used by the relation prompt.
OKF_CONFIG_MAP: Mapping[str, LegacyMapping] = {
    value: LegacyMapping(
        vocabulary=LegacyVocabulary.OKF_CONFIG,
        legacy_value=value,
        canonical=canonical,
        status=MappingStatus.MAPPED,
        invert_endpoints=False,
        rationale="same semantic relation, case and spelling differ only",
    )
    for value, canonical in (
        ("contrasts_with", RelationshipType.CONTRASTS_WITH),
        ("uses", RelationshipType.USES),
        ("extends", RelationshipType.EXTENDS),
        ("evaluated_by", RelationshipType.EVALUATED_BY),
        ("variant_of", RelationshipType.VARIANT_OF),
        ("part_of", RelationshipType.PART_OF),
    )
}

#: extraction_schema.json relationship_type enum.
V5_SCHEMA_MAP: Mapping[str, LegacyMapping] = {
    "prerequisite": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "prerequisite",
        RelationshipType.PREREQUISITE_OF,
        MappingStatus.MAPPED,
        False,
        "canonical direction is prerequisite -> dependent; v5 'prerequisite' means target is the "
        "prerequisite, so endpoints follow the v5 source/target fields unchanged only when the "
        "producer documented that convention; see inversion note in the contract",
    ),
    "downstream": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "downstream",
        RelationshipType.PREREQUISITE_OF,
        MappingStatus.INVERSION_REQUIRED,
        True,
        "A downstream_of B means B is a prerequisite of A, so endpoints must be swapped",
    ),
    "related_to": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "related_to",
        RelationshipType.RELATED_TO,
        MappingStatus.MAPPED,
        False,
        "symmetric relation; ordering is presentational only",
    ),
    "contrasts_with": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "contrasts_with",
        RelationshipType.CONTRASTS_WITH,
        MappingStatus.MAPPED,
        False,
        "symmetric relation",
    ),
    "uses": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "uses",
        RelationshipType.USES,
        MappingStatus.MAPPED,
        False,
        "same relation",
    ),
    "extends": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "extends",
        RelationshipType.EXTENDS,
        MappingStatus.MAPPED,
        False,
        "same relation",
    ),
    "evaluated_by": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "evaluated_by",
        RelationshipType.EVALUATED_BY,
        MappingStatus.MAPPED,
        False,
        "same relation",
    ),
    "variant_of": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "variant_of",
        RelationshipType.VARIANT_OF,
        MappingStatus.MAPPED,
        False,
        "same relation",
    ),
    "part_of": LegacyMapping(
        LegacyVocabulary.V5_SCHEMA,
        "part_of",
        RelationshipType.PART_OF,
        MappingStatus.MAPPED,
        False,
        "same relation",
    ),
}

#: Kuzu edge tables from tests/graph_fixtures.py.
KUZU_EDGE_MAP: Mapping[str, LegacyMapping] = {
    "REQUIRES": LegacyMapping(
        LegacyVocabulary.KUZU_EDGE,
        "REQUIRES",
        RelationshipType.PREREQUISITE_OF,
        MappingStatus.MAPPED,
        False,
        "okf/graph/evidence/part03_get_evidence_for_concept.py documents REQUIRES as "
        "source -> target (prerequisite first), which matches the canonical convention",
    ),
    "UNLOCKS": LegacyMapping(
        LegacyVocabulary.KUZU_EDGE,
        "UNLOCKS",
        None,
        MappingStatus.DERIVED_VIEW_REQUIRED,
        False,
        "UNLOCKS is the reverse reading of REQUIRES. Importing it as its own edge would create "
        "a mirrored duplicate, which is exactly the contradiction this design forbids. It must "
        "be served as a derived view, not stored.",
    ),
    "RELATED": LegacyMapping(
        LegacyVocabulary.KUZU_EDGE,
        "RELATED",
        RelationshipType.RELATED_TO,
        MappingStatus.MAPPED,
        False,
        "undirected association; symmetric",
    ),
}

#: RelationTypeEnum values (upper case, citation-oriented). None has a canonical analogue.
SCHOLARLY_ENUM_VALUES: tuple[str, ...] = (
    "CITES",
    "ASSERTS",
    "SUPPORTED_BY",
    "REFUTED_BY",
    "USES",
    "USES_DATASET",
    "EVALUATED_ON",
    "COMPARES_AGAINST",
    "EXTENDS",
    "SUPPORTS",
    "CONTRADICTS",
    "REPLICATES",
    "INTRODUCES",
)

SCHOLARLY_ENUM_MAP: Mapping[str, LegacyMapping] = {
    value: LegacyMapping(
        vocabulary=LegacyVocabulary.SCHOLARLY_ENUM,
        legacy_value=value,
        canonical=None,
        status=MappingStatus.QUARANTINED_UNRESOLVED,
        invert_endpoints=False,
        rationale=(
            "scholarly citation relation, not a pedagogical concept relation. Mapping it onto "
            "the concept-graph vocabulary would conflate two different graphs, so it is "
            "quarantined rather than coerced."
        ),
    )
    for value in SCHOLARLY_ENUM_VALUES
}

ALL_MAPPINGS: Mapping[tuple[LegacyVocabulary, str], LegacyMapping] = {
    **{(LegacyVocabulary.OKF_CONFIG, key): value for key, value in OKF_CONFIG_MAP.items()},
    **{(LegacyVocabulary.V5_SCHEMA, key): value for key, value in V5_SCHEMA_MAP.items()},
    **{(LegacyVocabulary.KUZU_EDGE, key): value for key, value in KUZU_EDGE_MAP.items()},
    **{(LegacyVocabulary.SCHOLARLY_ENUM, key): value for key, value in SCHOLARLY_ENUM_MAP.items()},
}


def map_legacy(vocabulary: LegacyVocabulary, legacy_value: str) -> LegacyMapping:
    """Look up a legacy value. Unknown values are quarantined, never guessed."""
    key = (vocabulary, legacy_value)
    if key in ALL_MAPPINGS:
        return ALL_MAPPINGS[key]
    return LegacyMapping(
        vocabulary=vocabulary,
        legacy_value=legacy_value,
        canonical=None,
        status=MappingStatus.QUARANTINED_UNRESOLVED,
        invert_endpoints=False,
        rationale="value absent from the documented vocabulary; mapping unresolved",
    )


@dataclass(frozen=True)
class AdaptedEdge:
    """A legacy edge carried forward without loss, plus its mapping decision."""

    legacy_edge_id: str
    vocabulary: LegacyVocabulary
    legacy_value: str
    source_concept_id: str
    target_concept_id: str
    canonical: RelationshipType | None
    direction: RoleDirection
    mapping_status: MappingStatus
    quarantined: bool
    legacy_metadata: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "legacy_edge_id": self.legacy_edge_id,
            "vocabulary": str(self.vocabulary),
            "legacy_value": self.legacy_value,
            "source_concept_id": self.source_concept_id,
            "target_concept_id": self.target_concept_id,
            "canonical": str(self.canonical) if self.canonical else None,
            "direction": str(self.direction),
            "mapping_status": str(self.mapping_status),
            "quarantined": self.quarantined,
            "legacy_metadata": dict(self.legacy_metadata),
        }


def adapt_legacy_edge(
    *,
    legacy_edge_id: str,
    vocabulary: LegacyVocabulary,
    legacy_value: str,
    source_concept_id: str,
    target_concept_id: str,
    legacy_metadata: Mapping[str, Any] | None = None,
) -> AdaptedEdge:
    """Adapt one legacy edge without destroying its identity.

    Endpoint inversion happens **only** where the mapping explicitly requires it.
    A quarantined edge keeps its original endpoints so nothing is lost.
    """
    mapping = map_legacy(vocabulary, legacy_value)
    source = source_concept_id
    target = target_concept_id
    if mapping.invert_endpoints and mapping.status is not MappingStatus.QUARANTINED_UNRESOLVED:
        source, target = target, source
    return AdaptedEdge(
        legacy_edge_id=legacy_edge_id,
        vocabulary=vocabulary,
        legacy_value=legacy_value,
        source_concept_id=source,
        target_concept_id=target,
        canonical=mapping.canonical,
        direction=RoleDirection.SOURCE_TO_TARGET,
        mapping_status=mapping.status,
        quarantined=mapping.status is MappingStatus.QUARANTINED_UNRESOLVED,
        legacy_metadata=dict(legacy_metadata or {}),
    )
