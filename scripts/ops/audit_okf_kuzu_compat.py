#!/usr/bin/env python3
"""Read-only OKF v1/v2 vs V5 Kuzu & V5 passage corpus compatibility audit (Phase C5)."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
LIBRARY_REPO = "Prataykarali/Library_books"
LIBRARY_REV = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"
GRAPH_REPO = "Prataykarali/graphier"
GRAPH_REV = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"


def _extract_okf_stats(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    nodes = data.get("nodes") or {}
    edges = data.get("edges") or []

    node_list = list(nodes.values()) if isinstance(nodes, dict) else list(nodes)
    node_names_lower: set[str] = set()
    node_domains = Counter()
    node_docs = Counter()

    for n in node_list:
        if not isinstance(n, dict):
            continue
        lbl = (
            str(n.get("label") or n.get("name") or n.get("concept") or n.get("id") or "")
            .strip()
            .lower()
        )
        if lbl:
            node_names_lower.add(lbl)
        dom = str(n.get("domain") or n.get("category") or "UNKNOWN")
        node_domains[dom] += 1
        for k in ("doc_id", "source_doc", "canonical_doc"):
            if n.get(k):
                node_docs[str(n[k])] += 1
        for ev in n.get("sources") or n.get("evidence") or n.get("citations") or []:
            if isinstance(ev, dict) and ev.get("doc_id"):
                node_docs[str(ev["doc_id"])] += 1
            elif isinstance(ev, str) and ev.strip():
                node_docs[ev.split(":chunk_")[0].strip()] += 1

    edge_rel_types = Counter()
    edge_review = Counter()
    edge_docs = Counter()
    edges_with_evidence = 0
    edges_inherited_marker = 0

    for e in edges:
        if not isinstance(e, dict):
            continue
        rel = str(e.get("relation") or e.get("edge_type") or e.get("type") or "UNKNOWN")
        edge_rel_types[rel] += 1
        rev = str(e.get("review_status") or e.get("status") or "UNSPECIFIED")
        edge_review[rev] += 1
        evs = e.get("evidence") or e.get("supporting_passages") or []
        raw_src = str(e.get("source") or "").strip()
        if raw_src == "v1_okf610_inherited":
            edges_inherited_marker += 1
        elif raw_src:
            clean_src = raw_src.split(":chunk_")[0].strip()
            if clean_src:
                edge_docs[clean_src] += 1
        if (
            evs
            or e.get("evidence_passage_id")
            or e.get("doc_id")
            or (raw_src and raw_src != "v1_okf610_inherited")
        ):
            edges_with_evidence += 1
        if e.get("doc_id"):
            edge_docs[str(e["doc_id"])] += 1
        for ev in evs if isinstance(evs, list) else []:
            if isinstance(ev, dict) and ev.get("doc_id"):
                edge_docs[str(ev["doc_id"])] += 1

    return {
        "path": str(path.relative_to(REPO_ROOT)),
        "node_count": len(node_list),
        "edge_count": len(edges),
        "distinct_lower_labels": len(node_names_lower),
        "node_domains": dict(node_domains),
        "edge_relations": dict(edge_rel_types),
        "edge_review_statuses": dict(edge_review),
        "edges_with_evidence_field": edges_with_evidence,
        "edges_with_inherited_marker_only": edges_inherited_marker,
        "distinct_doc_refs": sorted(set(node_docs) | set(edge_docs)),
        "names_lower": sorted(node_names_lower),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v5-dir", type=Path, default=None)
    parser.add_argument(
        "--out-json",
        type=Path,
        default=REPO_ROOT / "docs/releases/v5/okf_kuzu_compatibility.json",
    )
    args = parser.parse_args(argv)

    from huggingface_hub import get_token, hf_hub_download
    import kuzu

    tok = get_token()
    cm_path = Path(
        hf_hub_download(
            "Prataykarali/Library_books",
            "sigir2027_verified_v5/manifests/corpus_manifest.json",
            repo_type="dataset",
            revision="0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7",
            token=tok,
        )
    )
    declared = json.loads(cm_path.read_text(encoding="utf-8")).get("canonical_documents") or []
    declared_basenames = {
        Path(str(d.get("path") or "")).name.lower(): str(d.get("source_id") or "")
        for d in declared
        if isinstance(d, dict) and d.get("path")
    }

    v5_ingested_sources: set[str] = set()
    v5_ingested_doc_ids: set[str] = set()
    v5_ingested_titles: set[str] = set()
    passages_path = (
        args.v5_dir / "cumulative_passages.jsonl"
        if args.v5_dir
        else Path(
            hf_hub_download(
                LIBRARY_REPO,
                "sigir2027_verified_v5/passages/cumulative_passages.jsonl",
                repo_type="dataset",
                revision=LIBRARY_REV,
                token=tok,
            )
        )
    )
    with passages_path.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row.get("source_id"):
                v5_ingested_sources.add(str(row["source_id"]))
            if row.get("document_id"):
                v5_ingested_doc_ids.add(str(row["document_id"]).lower())
            if row.get("title"):
                v5_ingested_titles.add(str(row["title"]).lower())

    kuzu_path = (
        args.v5_dir / "private_structural_candidate_graph_05b00dabb29621f2.kuzu"
        if args.v5_dir
        else Path(
            hf_hub_download(
                GRAPH_REPO,
                "sigir2027_verified_v5/graph/private_structural_candidate_graph_05b00dabb29621f2.kuzu",
                repo_type="dataset",
                revision=GRAPH_REV,
                token=tok,
            )
        )
    )
    db = kuzu.Database(str(kuzu_path), read_only=True)
    conn = kuzu.Connection(db)
    kuzu_names = set()
    r = conn.execute("MATCH (c:CandidateConcept) RETURN c.name;")
    while r.has_next():
        kuzu_names.add(str(r.get_next()[0] or "").strip().lower())

    v1 = _extract_okf_stats(REPO_ROOT / "host_inference/fixtures/okf_graph.json")
    v2 = _extract_okf_stats(REPO_ROOT / "host_inference/fixtures/okf_graph_v2_d14.json")

    for label, stats in (("okf_v1", v1), ("okf_v2_d14", v2)):
        names = set(stats.pop("names_lower"))
        doc_refs = stats["distinct_doc_refs"]
        in_declared = [d for d in doc_refs if Path(d).name.lower() in declared_basenames]
        in_v5_ingested = [
            d
            for d in doc_refs
            if d.lower() in v5_ingested_doc_ids
            or declared_basenames.get(Path(d).name.lower(), "") in v5_ingested_sources
        ]
        stats["concept_overlap_with_kuzu_lower"] = len(names & kuzu_names)
        stats["concept_only_in_okf"] = len(names - kuzu_names)
        stats["doc_refs_count"] = len(doc_refs)
        stats["doc_refs_in_v5_declared_105"] = len(in_declared)
        stats["doc_refs_in_v5_ingested_80"] = len(in_v5_ingested)
        stats["doc_refs_missing_from_v5_ingested"] = sorted(set(doc_refs) - set(in_v5_ingested))
        print(
            f"{label}: nodes={stats['node_count']} edges={stats['edge_count']} "
            f"kuzu_overlap={stats['concept_overlap_with_kuzu_lower']} "
            f"doc_refs={len(doc_refs)} in_declared={len(in_declared)} in_v5_ingested={len(in_v5_ingested)}"
        )

    out = {"okf_v1": v1, "okf_v2_d14": v2, "kuzu_distinct_lower_names": len(kuzu_names)}
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("Wrote", args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
