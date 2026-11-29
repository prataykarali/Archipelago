"""Measure explicit concept-to-passage links in the V4 draft."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
)
CORPUS = ARTIFACTS / "passages.jsonl"
GRAPH = ROOT / "host_inference/fixtures/okf_graph_v2_d14.json"
OUT = ARTIFACTS / "concept_coverage_NEW_V1.json"


def main() -> None:
    """Count identified links without inferring semantic support from words."""
    graph = json.loads(GRAPH.read_text())
    nodes = {node["id"]: node for node in graph["nodes"]}
    domains: dict[str, dict] = defaultdict(
        lambda: {"sources": set(), "passages": 0, "identified_concepts": set()}
    )
    concept_sources: dict[str, set[str]] = defaultdict(set)
    cross_domain: dict[str, set[str]] = defaultdict(set)
    for line in CORPUS.open():
        passage = json.loads(line)
        domain = passage["domain"]
        domains[domain]["sources"].add(passage["doc_id"])
        domains[domain]["passages"] += 1
        for concept_id in passage.get("concept_ids") or []:
            if concept_id not in nodes:
                continue
            domains[domain]["identified_concepts"].add(concept_id)
            concept_sources[concept_id].add(passage["doc_id"])
            cross_domain[concept_id].add(domain)
    identified = set(concept_sources)
    report = {
        "status": "EXPLICIT_ID_LINK_COVERAGE_NOT_SEMANTIC_VALIDATION",
        "corpus_sha256": hashlib.sha256(CORPUS.read_bytes()).hexdigest(),
        "graph_sha256": hashlib.sha256(GRAPH.read_bytes()).hexdigest(),
        "graph_concepts": len(nodes),
        "concepts_with_identifiable_candidate_passage": len(identified),
        "concepts_without_identifiable_candidate_passage": len(nodes) - len(identified),
        "unlinked_concepts": [
            {
                "concept_id": cid,
                "label": nodes[cid].get("label"),
                "graph_domain": nodes[cid].get("domain"),
            }
            for cid in sorted(set(nodes) - identified)
        ],
        "cross_domain_linked_concepts": sorted(
            cid for cid, source_domains in cross_domain.items() if len(source_domains) > 1
        ),
        "source_count_per_domain": {
            domain: len(values["sources"]) for domain, values in sorted(domains.items())
        },
        "passage_count_per_domain": {
            domain: values["passages"] for domain, values in sorted(domains.items())
        },
        "identified_concept_count_per_domain": {
            domain: len(values["identified_concepts"]) for domain, values in sorted(domains.items())
        },
        "concepts_with_multiple_sources": sum(
            len(sources) > 1 for sources in concept_sources.values()
        ),
        "candidate_id_link_count": sum(
            len(values["identified_concepts"]) for values in domains.values()
        ),
        "known_limitations": [
            "New V4 sources have no concept_ids; they can be found lexically but have no explicit graph link.",
            "An ID link is candidate evidence, not proof that a passage supports a claim.",
            "Graph domain labels are not validated by this report.",
        ],
    }
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
