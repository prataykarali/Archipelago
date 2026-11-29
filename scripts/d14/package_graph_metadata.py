"""Package the frozen candidate graph without source passage text."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "host_inference/fixtures/okf_graph_v2_d14.json"
MAP = ROOT / "data/artifacts/corpus_v4_rights_verified_draft/concept_candidate_map_NEW_V1.json"
OUT = ROOT / "data/artifacts/d14_10_graph_metadata_candidate_v1"


def digest(path: Path) -> str:
    """Return a file's SHA-256."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name: str, value: object) -> Path:
    """Write stable JSON to the metadata package."""
    path = OUT / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return path


def strip_source_text(node: dict) -> dict:
    """Remove third-party full-text fields while retaining provenance IDs."""
    clean = dict(node)
    clean["sources"] = [
        {key: value for key, value in source.items() if key != "text_passage"}
        for source in node.get("sources", [])
    ]
    return clean


def main() -> None:
    """Package topology, provenance metadata, and a provisional candidate map."""
    OUT.mkdir(parents=True, exist_ok=True)
    graph = json.loads(SOURCE.read_text())
    clean_graph = {
        **graph,
        "nodes": [strip_source_text(node) for node in graph["nodes"]],
        "concepts": {
            concept_id: strip_source_text(node) for concept_id, node in graph["concepts"].items()
        },
    }
    graph_path = write("graph_metadata.json", clean_graph)
    registry_path = write(
        "concept_registry.json",
        [
            {
                "id": node["id"],
                "label": node["label"],
                "aliases": node.get("aliases", []),
                "domain": node.get("domain"),
                "review_status": node.get("review_status"),
            }
            for node in graph["nodes"]
        ],
    )
    schema_path = write(
        "typed_relationship_schema.json",
        {
            "edge_types": sorted({edge["edge_type"] for edge in graph["edges"]}),
            "relations": sorted({edge["relation"] for edge in graph["edges"]}),
            "review_statuses": sorted({edge["review_status"] for edge in graph["edges"]}),
        },
    )
    candidate_map = json.loads(MAP.read_text())
    map_path = write("concept_candidate_map_provisional.json", candidate_map)
    provenance_path = write(
        "construction_provenance.json",
        {
            "source_graph_path": str(SOURCE.relative_to(ROOT)),
            "source_graph_sha256": digest(SOURCE),
            "corpus_mapping_status": "PROVISIONAL_V4_DRAFT_NOT_FINAL_CORPUS",
            "candidate_map_corpus_sha256": candidate_map["corpus_sha256"],
            "source_text_removed": True,
            "topology_frozen": True,
            "edges_human_reviewed": False,
        },
    )
    manifest = {
        "status": "CANDIDATE_METADATA_ONLY_PENDING_HUMAN_REVIEW",
        "source_graph_sha256": digest(SOURCE),
        "metadata_graph_sha256": digest(graph_path),
        "nodes": len(graph["nodes"]),
        "edges": len(graph["edges"]),
        "candidate_map_corpus_sha256": candidate_map["corpus_sha256"],
        "files": {
            path.name: digest(path)
            for path in [graph_path, registry_path, schema_path, map_path, provenance_path]
        },
    }
    write("manifest.json", manifest)
    serialized = graph_path.read_text()
    if "text_passage" in serialized or "subscriptionId" in serialized:
        raise ValueError("Restricted source text or subscriber identifier remains")
    if len(clean_graph["nodes"]) != 631 or len(clean_graph["edges"]) != 1943:
        raise ValueError("Frozen graph topology changed")
    if any(edge["review_status"] != "PENDING_REVIEW" for edge in clean_graph["edges"]):
        raise ValueError("Graph review status changed")
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
