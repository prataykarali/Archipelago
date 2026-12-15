#!/usr/bin/env python3
"""Archipelago CLI — ingestion, graph management, and model operations.

Commands:
    archipelago ingest   --source <file>
    archipelago graph    validate | stats | diff
    archipelago model    download --repo <org/model>
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys

from archipelago.cli_library import (
    DEFAULT_BOOKSHELF as DEFAULT_BOOKSHELF,
)
from archipelago.cli_library import (
    DEFAULT_GRAPH_DB as DEFAULT_GRAPH_DB,
)
from archipelago.cli_library import (
    DEFAULT_KOHA_DIR as DEFAULT_KOHA_DIR,
)
from archipelago.cli_library import (
    _graph_db_path as _graph_db_path,
)
from archipelago.cli_library import (
    cmd_library_populate,
    cmd_library_propose,
    cmd_library_sources,
)

ROOT = Path(__file__).resolve().parents[1]
GRAPH_FILE = ROOT / "okf_graph.json"
SUPPORTED_EXTENSIONS = {".csv", ".ods", ".pdf", ".md", ".txt"}


# ─── Graph helpers ────────────────────────────────────────────


def _load_graph(path: Path | None = None) -> dict:
    """Load and return the graph JSON."""
    p = path or GRAPH_FILE
    if not p.exists():
        print(f"ERROR: Graph file not found: {p}", file=sys.stderr)
        sys.exit(1)
    with open(p) as f:
        return json.load(f)


def _edge_key(edge: dict) -> tuple[str, str, str]:
    """Canonical (source, target, relation) key for an edge."""
    src = edge.get("from_id") or edge.get("source") or ""
    tgt = edge.get("to_id") or edge.get("target") or ""
    rel = (edge.get("edge_type") or edge.get("relation") or "UNKNOWN").upper()
    return (src, tgt, rel)


# ─── Subcommands ──────────────────────────────────────────────


def cmd_ingest(args: argparse.Namespace) -> int:
    """Trigger ingestion of a local file, or run the v1.1.2 slice when --source is omitted."""
    if not getattr(args, "source", None):
        from archipelago.slice.config import load_slice_config
        from archipelago.slice.ingest import run_slice_ingest

        summary = run_slice_ingest(load_slice_config(Path(args.config) if args.config else None))
        print(json.dumps(summary, indent=2))
        return 0
    source = Path(args.source)
    if not source.exists():
        print(f"ERROR: File not found: {source}", file=sys.stderr)
        return 1
    if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
        print(
            f"ERROR: Unsupported file type '{source.suffix}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
            file=sys.stderr,
        )
        return 1

    # Compute file hash for deduplication
    sha = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
    print(f"Source:     {source}")
    print(f"Type:       {source.suffix}")
    print(f"Size:       {source.stat().st_size:,} bytes")
    print(f"Hash:       {sha}")

    # Attempt to enqueue via JobStore
    try:
        sys.path.insert(0, str(ROOT))
        from ingestion_jobs import JobStore

        store = JobStore(str(ROOT / "jobs"))
        job = store.create_job(source.name)
        # Copy file to quarantine
        import shutil

        dest = store.job_dir(job.job_id)
        shutil.copy2(source, dest / f"upload{source.suffix}")

        print(f"Job ID:     {job.job_id}")
        print(f"Status:     {job.status.value}")
        print("\nJob enqueued. Start the ingestion worker to process.")
    except ImportError:
        print("\nWARNING: JobStore not available. File validated but not enqueued.")
        print("Run the full ingestion worker to process this file.")

    return 0


def cmd_graph_validate(args: argparse.Namespace) -> int:
    """Run graph integrity validation."""
    graph_path = args.graph_file or GRAPH_FILE
    # Delegate to the standalone validation script
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from validate_graph import build_report, load_graph

        data = load_graph(str(graph_path))
        report = build_report(data)

        for key, val in report.items():
            if key == "status":
                continue
            print(f"  {key}: {val}")

        print(f"\n  Status: {report['status']}")
        return 0 if report["status"] == "PASS" else 1
    except ImportError:
        # Fallback: run as subprocess
        import subprocess

        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_graph.py")],
            cwd=str(ROOT),
        )
        return result.returncode


def cmd_graph_stats(args: argparse.Namespace) -> int:
    """Print graph statistics."""
    data = _load_graph()
    nodes = data.get("nodes", [])
    edges = data.get("edges", [])

    # Node type distribution
    type_counts: Counter[str] = Counter()
    difficulty_counts: Counter[str] = Counter()
    for node in nodes:
        ntype = node.get("concept_type", node.get("type", "unknown"))
        type_counts[ntype] += 1
        diff = node.get("difficulty", "unknown")
        difficulty_counts[diff] += 1

    # Edge relation distribution
    rel_counts: Counter[str] = Counter()
    for edge in edges:
        _, _, rel = _edge_key(edge)
        rel_counts[rel] += 1

    # Connection stats
    node_ids = {n.get("id") for n in nodes if n.get("id")}
    connections: Counter[str] = Counter()
    for edge in edges:
        src = edge.get("from_id") or edge.get("source") or ""
        tgt = edge.get("to_id") or edge.get("target") or ""
        connections[src] += 1
        connections[tgt] += 1

    avg_conn = sum(connections.values()) / max(len(node_ids), 1)
    top_10 = connections.most_common(10)

    print("=" * 50)
    print("  ARCHIPELAGO GRAPH STATISTICS")
    print("=" * 50)
    print(f"\n  Total nodes: {len(nodes)}")
    print(f"  Total edges: {len(edges)}")
    print(f"  Avg connections/node: {avg_conn:.1f}")

    print("\n  Node types:")
    for ntype, count in type_counts.most_common():
        print(f"    {ntype:20s} {count:>5}")

    print("\n  Difficulty distribution:")
    for diff, count in difficulty_counts.most_common():
        print(f"    {diff:20s} {count:>5}")

    print("\n  Edge types:")
    for rel, count in rel_counts.most_common():
        print(f"    {rel:20s} {count:>5}")

    print("\n  Top 10 most connected:")
    for nid, count in top_10:
        # Find node name
        name = nid
        for n in nodes:
            if n.get("id") == nid:
                name = n.get("concept_name", nid)
                break
        print(f"    {name:30s} {count:>5} connections")

    print("=" * 50)
    return 0


def cmd_graph_diff(args: argparse.Namespace) -> int:
    """Compare current graph against a baseline."""
    baseline_path = Path(args.baseline)
    if not baseline_path.exists():
        print(f"ERROR: Baseline file not found: {baseline_path}", file=sys.stderr)
        return 1

    current = _load_graph()
    with open(baseline_path) as f:
        baseline = json.load(f)

    cur_ids = {n.get("id") for n in current.get("nodes", []) if n.get("id")}
    base_ids = {n.get("id") for n in baseline.get("nodes", []) if n.get("id")}

    added_nodes = cur_ids - base_ids
    removed_nodes = base_ids - cur_ids

    cur_edges = {_edge_key(e) for e in current.get("edges", [])}
    base_edges = {_edge_key(e) for e in baseline.get("edges", [])}

    added_edges = cur_edges - base_edges
    removed_edges = base_edges - cur_edges

    print("=" * 50)
    print("  GRAPH DIFF REPORT")
    print("=" * 50)
    print(f"  Baseline nodes:  {len(base_ids)}")
    print(f"  Current nodes:   {len(cur_ids)}")
    print(f"  Added nodes:     {len(added_nodes)}")
    print(f"  Removed nodes:   {len(removed_nodes)}")
    print(f"  Baseline edges:  {len(base_edges)}")
    print(f"  Current edges:   {len(cur_edges)}")
    print(f"  Added edges:     {len(added_edges)}")
    print(f"  Removed edges:   {len(removed_edges)}")

    if added_nodes and len(added_nodes) <= 20:
        print("\n  Added nodes:")
        for nid in sorted(added_nodes):
            print(f"    + {nid}")
    if removed_nodes and len(removed_nodes) <= 20:
        print("\n  Removed nodes:")
        for nid in sorted(removed_nodes):
            print(f"    - {nid}")

    print("=" * 50)
    return 0


def cmd_infer(args: argparse.Namespace) -> int:
    """Run v1.1.2 slice retrieval + verification on one query."""
    from archipelago.slice.config import load_slice_config
    from archipelago.slice.experiments import run_single_infer

    cfg = load_slice_config(Path(args.config) if args.config else None)
    result = run_single_infer(
        cfg,
        args.query,
        arm_name=args.arm,
        simulate_verifier_outage=bool(args.simulate_outage),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def cmd_experiments(args: argparse.Namespace) -> int:
    """Run v1.1.2 slice experiment arms (BM25, E1/E2/E4, F1-F4) across tests/queries.yaml."""
    from archipelago.slice.config import load_slice_config
    from archipelago.slice.experiments import run_slice_experiments

    cfg = load_slice_config(Path(args.config) if args.config else None)
    summary = run_slice_experiments(cfg)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def cmd_model_download(args: argparse.Namespace) -> int:
    """Download a versioned model from Hugging Face."""
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("ERROR: huggingface_hub not installed. Run: pip install huggingface-hub")
        return 1

    repo = args.repo
    revision = args.revision or "main"
    dest = Path(args.dest or str(ROOT / "models"))
    dest.mkdir(parents=True, exist_ok=True)

    print(f"Downloading model: {repo} (revision: {revision})")
    print(f"Destination: {dest}")

    try:
        path = snapshot_download(
            repo_id=repo,
            revision=revision,
            local_dir=str(dest / repo.split("/")[-1]),
            token=os.environ.get("HF_TOKEN"),
        )
        print(f"\n✓ Model downloaded to: {path}")
        return 0
    except Exception as e:
        print(f"\nERROR: Download failed: {e}", file=sys.stderr)
        return 1


def main() -> None:
    """Archipelago CLI main entry point."""
    parser = argparse.ArgumentParser(
        prog="archipelago",
        description="Archipelago Knowledge Platform CLI",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # ingest
    ingest_p = subparsers.add_parser("ingest", help="Ingest a document or run v1.1.2 slice")
    ingest_p.add_argument("--source", required=False, help="Path to single source file (legacy)")
    ingest_p.add_argument("--config", required=False, help="Optional slice config.yaml path")

    # infer
    infer_p = subparsers.add_parser("infer", help="Run v1.1.2 slice inference on a query")
    infer_p.add_argument("--query", required=True, help="Query string")
    infer_p.add_argument("--arm", default="E4-mini", help="Slice arm name (default: E4-mini)")
    infer_p.add_argument("--config", required=False, help="Optional slice config.yaml path")
    infer_p.add_argument(
        "--simulate-outage",
        action="store_true",
        help="Simulate Model B outage for degraded-mode verification",
    )

    # experiments
    exp_p = subparsers.add_parser("experiments", help="Run v1.1.2 mini experiment harness")
    exp_p.add_argument("--config", required=False, help="Optional slice config.yaml path")

    # graph
    graph_p = subparsers.add_parser("graph", help="Graph operations")
    graph_sub = graph_p.add_subparsers(dest="graph_command", help="Graph subcommands")

    validate_p = graph_sub.add_parser("validate", help="Validate graph integrity")
    validate_p.add_argument("--graph-file", help="Path to graph JSON")

    graph_sub.add_parser("stats", help="Print graph statistics")

    diff_p = graph_sub.add_parser("diff", help="Compare graphs")
    diff_p.add_argument("--baseline", required=True, help="Baseline graph JSON")

    # model
    model_p = subparsers.add_parser("model", help="Model operations")
    model_sub = model_p.add_subparsers(dest="model_command", help="Model subcommands")

    dl_p = model_sub.add_parser("download", help="Download model from HF")
    dl_p.add_argument("--repo", required=True, help="HF repo ID (org/model)")
    dl_p.add_argument("--revision", help="Model revision/tag (default: main)")
    dl_p.add_argument("--dest", help="Download destination directory")

    # library — catalog population and source-lifecycle commands
    library_p = subparsers.add_parser("library", help="Library catalog and source lifecycle")
    library_sub = library_p.add_subparsers(dest="library_command", help="Library subcommands")

    populate_p = library_sub.add_parser(
        "populate", help="Merge the institutional catalog into the graph"
    )
    populate_p.add_argument("--db", help="Graph database path")
    populate_p.add_argument("--koha-dir", help="Directory holding the Koha ODS exports")
    populate_p.add_argument("--bookshelf", help="Pearson eLibrary bookshelf JSON")

    proposals_p = library_sub.add_parser(
        "propose", help="Propose newly-entitled books for librarian review"
    )
    proposals_p.add_argument("--bookshelf", help="Pearson eLibrary bookshelf JSON")

    status_p = library_sub.add_parser(
        "sources", help="Show source availability (verified / withdrawn)"
    )
    status_p.add_argument("--withdrawn-only", action="store_true", help="Only withdrawn sources")

    args = parser.parse_args()

    if args.command == "ingest":
        sys.exit(cmd_ingest(args))
    elif args.command == "infer":
        sys.exit(cmd_infer(args))
    elif args.command == "experiments":
        sys.exit(cmd_experiments(args))
    elif args.command == "graph":
        if args.graph_command == "validate":
            sys.exit(cmd_graph_validate(args))
        elif args.graph_command == "stats":
            sys.exit(cmd_graph_stats(args))
        elif args.graph_command == "diff":
            sys.exit(cmd_graph_diff(args))
        else:
            graph_p.print_help()
    elif args.command == "model":
        if args.model_command == "download":
            sys.exit(cmd_model_download(args))
        else:
            model_p.print_help()
    elif args.command == "library":
        if args.library_command == "populate":
            sys.exit(cmd_library_populate(args))
        elif args.library_command == "propose":
            sys.exit(cmd_library_propose(args))
        elif args.library_command == "sources":
            sys.exit(cmd_library_sources(args))
        else:
            library_p.print_help()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
