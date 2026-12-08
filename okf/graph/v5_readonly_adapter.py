"""Read-only Kuzu adapter for V5 structural candidate graphs (FIX08 / C1).

Unlike legacy ``okf/graph/evidence/part02_evidence_return.py`` (which opens Kuzu
read-write and runs ``_create_schema`` / ``_migrate_schema`` on an incompatible
``Document/Chunk/Concept`` schema), this adapter:

1. Always opens Kuzu with ``read_only=True`` and never issues DDL or writes.
2. Reads the exact V5 candidate graph six-table schema:
   ``CandidateConcept``, ``EvidencePassage``, ``CandidatePair``,
   ``MENTIONED_IN``, ``PAIR_CONTEXT``, ``CANDIDATE_SLOT``.
3. Enforces an explicit ``graph_enabled`` toggle (default ``False``, fail-closed)
   and the ``accepted_semantic_edges == 0`` invariant unless independent human
   qualification is explicitly attested.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

ENV_V5_GRAPH_ENABLED = "ARCHIPELAGO_V5_GRAPH_ENABLED"
DEFAULT_MAX_NEIGHBORS = 10
TRUTHY_VALUES: frozenset[str] = frozenset({"1", "true", "yes", "on"})

# Explicitly exclude RELATED_TO from post-abstention navigation (egm-design H2)
# so Arm 4 never collapses into Arm 3 (CourseMapper related-concept retry).
NAVIGATION_ALLOWED_RELATIONS: frozenset[str] = frozenset(
    {"REQUIRES", "ENABLES", "USES", "PART_OF", "CONTRASTS_WITH"}
)

RECOVERY06_NODE_TABLES: tuple[str, ...] = (
    "CandidateConcept",
    "EvidencePassage",
    "CandidatePair",
)
RECOVERY06_REL_TABLES: tuple[str, ...] = (
    "MENTIONED_IN",
    "PAIR_CONTEXT",
    "CANDIDATE_SLOT",
)


def parse_graph_enabled(explicit: bool | None = None) -> bool:
    """Resolve the explicit graph_enabled contract (default False, fail-closed)."""
    if explicit is not None:
        return bool(explicit)
    raw = os.environ.get(ENV_V5_GRAPH_ENABLED, "0").strip().lower()
    return raw in TRUTHY_VALUES


@dataclass(frozen=True)
class GraphNeighbor:
    """One verified typed neighbor returned by the read-only V5 graph adapter."""

    source_concept_id: str
    target_concept_id: str
    relation_type: str
    slot_id: str
    approved: bool


@dataclass(frozen=True)
class GraphExpansionResult:
    """Result of a read-only V5 graph lookup with explicit ablation telemetry."""

    graph_enabled: bool
    graph_used: bool
    human_gold_qualified: bool
    expansion_operations: int
    accepted_semantic_edges: int
    neighbors: tuple[GraphNeighbor, ...]
    reason: str


class V5ReadOnlyGraphAdapter:
    """Strictly read-only Kuzu adapter for RECOVERY-06 V5 candidate graphs."""

    def __init__(
        self,
        db_path: str | Path | None,
        *,
        graph_enabled: bool | None = None,
        human_gold_qualified: bool = False,
    ) -> None:
        self.db_path = Path(db_path) if db_path is not None else None
        self.graph_enabled = parse_graph_enabled(graph_enabled)
        self.human_gold_qualified = bool(human_gold_qualified)
        self._db: Any = None
        self._conn: Any = None
        self._open_error: str | None = None

        if self.db_path is not None:
            self._open_readonly(self.db_path)

    def _open_readonly(self, path: Path) -> None:
        """Open an existing Kuzu DB strictly read-only without running DDL."""
        if not path.exists():
            self._open_error = "KUZU_DB_PATH_MISSING"
            return
        try:
            import kuzu

            self._db = kuzu.Database(str(path), read_only=True)
            self._conn = kuzu.Connection(self._db)
        except Exception as exc:
            LOGGER.exception("Failed to open Kuzu database read-only at %s", path)
            self._db = None
            self._conn = None
            self._open_error = f"KUZU_READONLY_OPEN_FAILED:{type(exc).__name__}"

    @property
    def is_open(self) -> bool:
        """Return True when a read-only Kuzu connection is active."""
        return self._conn is not None

    @property
    def open_error(self) -> str | None:
        """Return the open failure reason if the read-only open failed."""
        return self._open_error

    def close(self) -> None:
        """Release Kuzu connection and database handles cleanly."""
        self._conn = None
        self._db = None

    def table_counts(self) -> dict[str, int]:
        """Return exact row counts for all six RECOVERY-06 tables (read-only)."""
        if self._conn is None:
            return {}
        counts: dict[str, int] = {}
        for table in RECOVERY06_NODE_TABLES:
            counts[table] = self._scalar_count(f"MATCH (n:{table}) RETURN COUNT(n)")
        for rel in RECOVERY06_REL_TABLES:
            counts[rel] = self._scalar_count(f"MATCH ()-[r:{rel}]->() RETURN COUNT(r)")
        return counts

    def _scalar_count(self, cypher: str) -> int:
        """Execute a read-only COUNT query, returning 0 if table is unavailable."""
        if self._conn is None:
            return 0
        try:
            result = self._conn.execute(cypher)
            if result.has_next():
                row = result.get_next()
                return int(row[0])
        except Exception:
            LOGGER.exception("Read-only Kuzu scalar count query failed: %s", cypher)
            return 0
        return 0

    def _slot_columns(self) -> set[str]:
        """Inspect actual CANDIDATE_SLOT columns via read-only CALL table_info."""
        if self._conn is None:
            return set()
        cols: set[str] = set()
        try:
            res = self._conn.execute("CALL table_info('CANDIDATE_SLOT') RETURN *")
            while res.has_next():
                row = res.get_next()
                if len(row) > 1 and isinstance(row[1], str):
                    cols.add(row[1])
        except Exception:
            LOGGER.exception("Failed to inspect CANDIDATE_SLOT schema read-only")
        return cols

    def approved_slot_count(self) -> int:
        """Count CANDIDATE_SLOT rows approved for graph promotion and expansion."""
        if self._conn is None:
            return 0
        cols = self._slot_columns()
        if {"graph_promotion_approved", "graph_expansion_allowed", "semantic_verified"} <= cols:
            return self._scalar_count(
                "MATCH ()-[r:CANDIDATE_SLOT]->() "
                "WHERE r.graph_promotion_approved = true "
                "AND r.graph_expansion_allowed = true "
                "AND r.semantic_verified = true "
                "RETURN COUNT(r)"
            )
        if "approved" in cols:
            return self._scalar_count(
                "MATCH ()-[r:CANDIDATE_SLOT]->() WHERE r.approved = true RETURN COUNT(r)"
            )
        return 0

    def query_qualified_neighbors(
        self,
        concept_id: str,
        *,
        limit: int = DEFAULT_MAX_NEIGHBORS,
        allowed_relations: frozenset[str] = NAVIGATION_ALLOWED_RELATIONS,
    ) -> GraphExpansionResult:
        """Return approved semantic neighbors only when graph & human gold are active."""
        if not self.graph_enabled:
            return GraphExpansionResult(
                graph_enabled=False,
                graph_used=False,
                human_gold_qualified=self.human_gold_qualified,
                expansion_operations=0,
                accepted_semantic_edges=0,
                neighbors=(),
                reason="GRAPH_DISABLED_BY_CONFIG",
            )
        if not self.human_gold_qualified:
            return GraphExpansionResult(
                graph_enabled=True,
                graph_used=False,
                human_gold_qualified=False,
                expansion_operations=0,
                accepted_semantic_edges=0,
                neighbors=(),
                reason="HUMAN_GOLD_NOT_QUALIFIED_HOLD",
            )
        if self._conn is None:
            return GraphExpansionResult(
                graph_enabled=True,
                graph_used=False,
                human_gold_qualified=True,
                expansion_operations=0,
                accepted_semantic_edges=0,
                neighbors=(),
                reason=self._open_error or "KUZU_CONNECTION_UNAVAILABLE",
            )

        safe_limit = max(1, int(limit))
        cols = self._slot_columns()
        if {"graph_promotion_approved", "graph_expansion_allowed", "semantic_verified"} <= cols:
            cypher = (
                "MATCH (src:CandidateConcept)-[r:CANDIDATE_SLOT]->(dst:CandidateConcept) "
                "WHERE src.concept_id = $cid "
                "AND r.graph_promotion_approved = true "
                "AND r.graph_expansion_allowed = true "
                "AND r.semantic_verified = true "
                "RETURN src.concept_id, dst.concept_id, r.relation_type, "
                "r.slot_key, r.graph_promotion_approved "
                f"LIMIT {safe_limit}"
            )
        else:
            cypher = (
                "MATCH (src:CandidateConcept)-[r:CANDIDATE_SLOT]->(dst:CandidateConcept) "
                "WHERE src.concept_id = $cid AND r.approved = true "
                "RETURN src.concept_id, dst.concept_id, r.relation_type, r.slot_id, r.approved "
                f"LIMIT {safe_limit}"
            )
        neighbors: list[GraphNeighbor] = []
        try:
            result = self._conn.execute(cypher, {"cid": concept_id})
            while result.has_next():
                row = result.get_next()
                rel_type = str(row[2]).upper()
                if not bool(row[4]) or rel_type not in allowed_relations:
                    continue
                neighbors.append(
                    GraphNeighbor(
                        source_concept_id=str(row[0]),
                        target_concept_id=str(row[1]),
                        relation_type=rel_type,
                        slot_id=str(row[3]),
                        approved=True,
                    )
                )
        except Exception as exc:
            LOGGER.exception("Read-only Kuzu neighbor query failed for concept %s", concept_id)
            return GraphExpansionResult(
                graph_enabled=True,
                graph_used=False,
                human_gold_qualified=True,
                expansion_operations=0,
                accepted_semantic_edges=0,
                neighbors=(),
                reason=f"KUZU_QUERY_FAILED:{type(exc).__name__}",
            )

        return GraphExpansionResult(
            graph_enabled=True,
            graph_used=bool(neighbors),
            human_gold_qualified=True,
            expansion_operations=len(neighbors),
            accepted_semantic_edges=len(neighbors),
            neighbors=tuple(neighbors),
            reason="QUALIFIED_GRAPH_EXPANSION" if neighbors else "NO_APPROVED_NEIGHBORS",
        )
