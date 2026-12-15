"""Contract 1 data schemas, endpoint constraints, polymorphic evidence_refs, and Kùzu loader."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
import shutil
from typing import Any

import kuzu

VALID_ENTITY_TYPES: frozenset[str] = frozenset(
    {"Paper", "Researcher", "Concept", "Method", "ResearchTask"}
)
VALID_RELATION_TYPES: frozenset[str] = frozenset(
    {"cites", "prerequisite_of", "method_of", "author_of"}
)
VALID_EDGE_STATUSES: frozenset[str] = frozenset({"verified", "refuted", "unverified"})

# Contract 1 endpoint table: relation -> (allowed_source_types, allowed_target_types)
EDGE_ENDPOINT_CONSTRAINTS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "cites": (frozenset({"Paper"}), frozenset({"Paper"})),
    "prerequisite_of": (frozenset({"Concept"}), frozenset({"Concept"})),
    "method_of": (frozenset({"Method"}), frozenset({"Paper", "ResearchTask"})),
    "author_of": (frozenset({"Researcher"}), frozenset({"Paper"})),
}


class SchemaConstraintError(ValueError):
    """Raised when an edge violates Contract 1 endpoint constraints or evidence invariants."""


@dataclass(frozen=True)
class PassageRef:
    """Polymorphic passage evidence pointer with full citation coordinates."""

    passage_id: str
    doc_id: str
    doc_sha256: str
    physical_page: int
    printed_page: str | None
    section_id: str
    char_offset: int
    doc_version: str
    text: str
    kind: str = "passage_ref"

    def is_resolvable(self, passage_index: dict[str, Any] | None = None) -> bool:
        if not self.passage_id or not self.doc_sha256 or self.physical_page < 1:
            return False
        if passage_index is not None:
            return self.passage_id in passage_index
        return bool(self.text.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "passage_id": self.passage_id,
            "doc_id": self.doc_id,
            "doc_sha256": self.doc_sha256,
            "physical_page": self.physical_page,
            "printed_page": self.printed_page,
            "section_id": self.section_id,
            "char_offset": self.char_offset,
            "doc_version": self.doc_version,
        }


@dataclass(frozen=True)
class StructuredRef:
    """Polymorphic bibliographic metadata record for cites / author_of."""

    record_id: str
    doi: str | None
    title: str
    authors: tuple[str, ...]
    year: int | None
    venue: str
    publisher: str
    source_doc_id: str
    matched_entry: str
    kind: str = "structured_ref"

    def is_resolvable(self) -> bool:
        return bool(self.record_id and self.title and (self.authors or self.doi or self.matched_entry))

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "record_id": self.record_id,
            "doi": self.doi,
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "venue": self.venue,
            "publisher": self.publisher,
            "source_doc_id": self.source_doc_id,
            "matched_entry": self.matched_entry,
        }


@dataclass
class SliceEdge:
    """Typed graph edge carrying polymorphic evidence_refs, confidence, and status."""

    edge_id: str
    relation_type: str
    source_id: str
    source_type: str
    target_id: str
    target_type: str
    evidence_refs: list[dict[str, Any]]
    confidence: float
    status: str
    snapshot_id: str
    verifier_model: str
    adjudication_notes: str = ""
    contradictions: list[dict[str, Any]] = field(default_factory=list)


def validate_edge_contract(
    edge: SliceEdge,
    passage_index: dict[str, Any] | None = None,
) -> None:
    """Enforce Contract 1 endpoint types, status enum, confidence range, and evidence refs."""
    if edge.relation_type not in VALID_RELATION_TYPES:
        raise SchemaConstraintError(f"Unsupported relation_type: {edge.relation_type!r}")
    allowed_src, allowed_tgt = EDGE_ENDPOINT_CONSTRAINTS[edge.relation_type]
    if edge.source_type not in allowed_src or edge.target_type not in allowed_tgt:
        raise SchemaConstraintError(
            f"Endpoint type violation for {edge.relation_type}: "
            f"{edge.source_type} -> {edge.target_type} not in "
            f"{sorted(allowed_src)} -> {sorted(allowed_tgt)}"
        )
    if edge.status not in VALID_EDGE_STATUSES:
        raise SchemaConstraintError(f"Invalid edge status: {edge.status!r}")
    if not (0.0 <= edge.confidence <= 1.0):
        raise SchemaConstraintError(f"Edge confidence out of [0, 1]: {edge.confidence}")

    resolvable_count = 0
    for ref in edge.evidence_refs:
        kind = ref.get("kind")
        if kind == "passage_ref":
            pid = str(ref.get("passage_id") or "")
            if pid and (passage_index is None or pid in passage_index):
                resolvable_count += 1
        elif kind == "structured_ref":
            has_fields = bool(
                ref.get("record_id")
                and ref.get("title")
                and (ref.get("authors") or ref.get("doi") or ref.get("matched_entry"))
            )
            if has_fields:
                resolvable_count += 1
    if resolvable_count == 0:
        raise SchemaConstraintError(
            f"Edge {edge.edge_id} ({edge.relation_type}) has zero resolvable evidence_refs."
        )


def make_merge_log_entry(
    *,
    entity_type: str,
    canonical_id: str,
    merged_ids: list[str],
    method: str,
    similarity: float | None = None,
) -> dict[str, Any]:
    """Build a reversible merge_log entry per Contract 1."""
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "entity_type": entity_type,
        "canonical_id": canonical_id,
        "merged_ids": list(merged_ids),
        "method": method,
        "similarity": similarity,
        "reversible": True,
    }


def build_kuzu_graph(
    db_path: Path,
    nodes: dict[str, list[dict[str, Any]]],
    edges: list[SliceEdge],
    passage_index: dict[str, Any],
    snapshot_id: str,
) -> dict[str, int]:
    """Create a fresh Contract 1 KùzuDB database enforcing endpoint types and evidence refs."""
    if db_path.exists():
        if db_path.is_dir():
            shutil.rmtree(db_path)
        else:
            db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    db = kuzu.Database(str(db_path))
    conn = kuzu.Connection(db)

    conn.execute(
        "CREATE NODE TABLE Paper("
        "id STRING PRIMARY KEY, doi STRING, title STRING, year INT64, "
        "sha256 STRING, version STRING, snapshot_id STRING)"
    )
    conn.execute(
        "CREATE NODE TABLE Researcher("
        "id STRING PRIMARY KEY, name STRING, canonical_id STRING, snapshot_id STRING)"
    )
    conn.execute(
        "CREATE NODE TABLE Concept("
        "id STRING PRIMARY KEY, canonical_id STRING, aliases STRING, snapshot_id STRING)"
    )
    conn.execute(
        "CREATE NODE TABLE Method("
        "id STRING PRIMARY KEY, concept_id STRING, parent_concept STRING, "
        "aliases STRING, snapshot_id STRING)"
    )
    conn.execute(
        "CREATE NODE TABLE ResearchTask("
        "id STRING PRIMARY KEY, name STRING, snapshot_id STRING)"
    )

    edge_props = (
        "evidence_refs STRING, confidence DOUBLE, status STRING, "
        "relation_type STRING, snapshot_id STRING"
    )
    conn.execute(f"CREATE REL TABLE cites(FROM Paper TO Paper, {edge_props})")
    conn.execute(f"CREATE REL TABLE prerequisite_of(FROM Concept TO Concept, {edge_props})")
    conn.execute(
        f"CREATE REL TABLE method_of(FROM Method TO Paper, FROM Method TO ResearchTask, {edge_props})"
    )
    conn.execute(f"CREATE REL TABLE author_of(FROM Researcher TO Paper, {edge_props})")

    for p in nodes.get("Paper", []):
        conn.execute(
            "CREATE (:Paper {id: $id, doi: $doi, title: $title, year: $year, "
            "sha256: $sha256, version: $version, snapshot_id: $snapshot_id})",
            {
                "id": str(p["id"]),
                "doi": str(p.get("doi") or "unknown"),
                "title": str(p.get("title") or ""),
                "year": int(p.get("year") or 0),
                "sha256": str(p.get("sha256") or ""),
                "version": str(p.get("version") or "1.0"),
                "snapshot_id": snapshot_id,
            },
        )
    for r in nodes.get("Researcher", []):
        conn.execute(
            "CREATE (:Researcher {id: $id, name: $name, canonical_id: $cid, snapshot_id: $snapshot_id})",
            {
                "id": str(r["id"]),
                "name": str(r.get("name") or ""),
                "cid": str(r.get("canonical_id") or r["id"]),
                "snapshot_id": snapshot_id,
            },
        )
    for c in nodes.get("Concept", []):
        conn.execute(
            "CREATE (:Concept {id: $id, canonical_id: $cid, aliases: $aliases, snapshot_id: $snapshot_id})",
            {
                "id": str(c["id"]),
                "cid": str(c.get("canonical_id") or c["id"]),
                "aliases": json.dumps(c.get("aliases") or [], ensure_ascii=False),
                "snapshot_id": snapshot_id,
            },
        )
    for m in nodes.get("Method", []):
        conn.execute(
            "CREATE (:Method {id: $id, concept_id: $concept_id, parent_concept: $parent_concept, "
            "aliases: $aliases, snapshot_id: $snapshot_id})",
            {
                "id": str(m["id"]),
                "concept_id": str(m.get("concept_id") or m["id"]),
                "parent_concept": str(m.get("parent_concept") or ""),
                "aliases": json.dumps(m.get("aliases") or [], ensure_ascii=False),
                "snapshot_id": snapshot_id,
            },
        )
    for t in nodes.get("ResearchTask", []):
        conn.execute(
            "CREATE (:ResearchTask {id: $id, name: $name, snapshot_id: $snapshot_id})",
            {
                "id": str(t["id"]),
                "name": str(t.get("name") or t["id"]),
                "snapshot_id": snapshot_id,
            },
        )

    committed = 0
    for edge in edges:
        validate_edge_contract(edge, passage_index=passage_index)
        cypher = (
            f"MATCH (s:{edge.source_type} {{id: $src}}), (t:{edge.target_type} {{id: $tgt}}) "
            f"CREATE (s)-[:{edge.relation_type} {{evidence_refs: $ev, confidence: $conf, "
            f"status: $status, relation_type: $rel, snapshot_id: $snap}}]->(t)"
        )
        conn.execute(
            cypher,
            {
                "src": edge.source_id,
                "tgt": edge.target_id,
                "ev": json.dumps(edge.evidence_refs, ensure_ascii=False),
                "conf": float(edge.confidence),
                "status": edge.status,
                "rel": edge.relation_type,
                "snap": snapshot_id,
            },
        )
        committed += 1

    conn.close()
    db.close()
    return {
        "nodes": sum(len(v) for v in nodes.values()),
        "edges_committed": committed,
    }
