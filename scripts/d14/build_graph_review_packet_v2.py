"""Build a newly generated, blank D14.10 graph review packet."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRAPH = ROOT / "host_inference/fixtures/okf_graph_v2_d14.json"
OUT = ROOT / "docs/reports/d14/D14_10_GRAPH_REVIEW_PACKET_NEW_V2.csv"
MANIFEST = ROOT / "docs/reports/d14/D14_10_GRAPH_REVIEW_PACKET_NEW_V2.json"
SAMPLE_SIZE = 120
RELATION_QUOTA = {
    "REQUIRES": 28,
    "ENABLES": 28,
    "PART_OF": 18,
    "USES": 18,
    "CONTRASTS_WITH": 14,
    "RELATED_TO": 14,
}


def digest(path: Path) -> str:
    """Return the SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    """Sample pending edges reproducibly and leave reviewer judgments blank."""
    graph = json.loads(GRAPH.read_text())
    nodes = {node["id"]: node for node in graph["nodes"]}
    buckets: dict[str, list[dict]] = defaultdict(list)
    for edge in graph["edges"]:
        if edge["review_status"] != "PENDING_REVIEW":
            continue
        buckets[edge["relation"]].append(edge)

    selected: list[dict] = []
    for relation, quota in RELATION_QUOTA.items():
        edges = buckets[relation]
        # Round-robin by source domain; stable hash is a deterministic tie break.
        by_domain: dict[str, list[dict]] = defaultdict(list)
        for edge in edges:
            domain = nodes[edge["from_id"]]["domain"]
            by_domain[domain].append(edge)
        for domain_edges in by_domain.values():
            domain_edges.sort(
                key=lambda edge: (
                    -nodes[edge["from_id"]]["degree"] - nodes[edge["to_id"]]["degree"],
                    hashlib.sha256(
                        f"{edge['from_id']}|{edge['relation']}|{edge['to_id']}".encode()
                    ).hexdigest(),
                )
            )
        domains = sorted(by_domain)
        for index in range(quota):
            domain = domains[index % len(domains)]
            if not by_domain[domain]:
                domain = next(value for value in domains if by_domain[value])
            selected.append(by_domain[domain].pop(0))

    assert len(selected) == SAMPLE_SIZE
    fields = [
        "sample_id",
        "from_id",
        "from_name",
        "from_domain",
        "relation",
        "to_id",
        "to_name",
        "to_domain",
        "edge_origin",
        "review_status",
        "human_validity",
        "human_direction",
        "human_notes",
        "reviewer_id",
        "reviewed_at",
    ]
    with OUT.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index, edge in enumerate(selected, 1):
            writer.writerow(
                {
                    "sample_id": f"D14_10_NEW_{index:03d}",
                    "from_id": edge["from_id"],
                    "from_name": edge["from_name"],
                    "from_domain": nodes[edge["from_id"]]["domain"],
                    "relation": edge["relation"],
                    "to_id": edge["to_id"],
                    "to_name": edge["to_name"],
                    "to_domain": nodes[edge["to_id"]]["domain"],
                    "edge_origin": edge["provenance_origin"],
                    "review_status": edge["review_status"],
                    "human_validity": "",
                    "human_direction": "",
                    "human_notes": "",
                    "reviewer_id": "",
                    "reviewed_at": "",
                }
            )
    MANIFEST.write_text(
        json.dumps(
            {
                "status": "NEWLY_GENERATED_NOT_HISTORICAL",
                "graph_sha256": digest(GRAPH),
                "packet_sha256": digest(OUT),
                "rows": SAMPLE_SIZE,
                "relation_counts": dict(Counter(edge["relation"] for edge in selected)),
                "source_domain_counts": dict(
                    Counter(nodes[edge["from_id"]]["domain"] for edge in selected)
                ),
                "method": "Per-relation quotas; source-domain round-robin; descending endpoint degree then SHA-256 edge ID tie break; all source edges PENDING_REVIEW.",
                "human_fields": "blank",
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
