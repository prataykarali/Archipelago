#!/usr/bin/env python3
"""Generate non-secret release manifest (``host_inference/release_manifest.json``) for deploy parity."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

from hf_revision import GRAPH_REPO, GRAPH_REVISION, LIBRARY_REPO, LIBRARY_REVISION  # noqa: E402

MANIFEST_PATH = REPO_ROOT / "host_inference" / "release_manifest.json"


def _git(args: list[str]) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    return (proc.stdout or "").strip() if proc.returncode == 0 else "unknown"


def _tree_sha(rel_dir: str) -> str:
    res = _git(["rev-parse", f"HEAD:{rel_dir}"])
    if res != "unknown":
        return res
    digest = hashlib.sha256()
    root = REPO_ROOT / rel_dir
    if not root.is_dir():
        return "unknown"
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            digest.update(p.relative_to(root).as_posix().encode("utf-8"))
            digest.update(hashlib.sha256(p.read_bytes()).digest())
    return digest.hexdigest()


def build_manifest(commit_sha: str | None = None) -> dict[str, object]:
    """Build non-secret deployment & evaluation identity manifest."""
    sha = (commit_sha or "").strip() or _git(["rev-parse", "HEAD"])
    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"])
    okf_v2_path = REPO_ROOT / "host_inference" / "fixtures" / "okf_graph_v2_d14.json"
    okf_v1_path = REPO_ROOT / "host_inference" / "fixtures" / "okf_graph.json"
    v2_sha = (
        hashlib.sha256(okf_v2_path.read_bytes()).hexdigest() if okf_v2_path.is_file() else "unknown"
    )
    v1_sha = (
        hashlib.sha256(okf_v1_path.read_bytes()).hexdigest() if okf_v1_path.is_file() else "unknown"
    )

    return {
        "schema_version": "2026.12-stabilization-v1",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "git_branch": branch,
        "git_commit_sha": sha,
        "frontend_build_sha": _tree_sha("host_inference/ui"),
        "backend_release_sha": _tree_sha("host_inference/hostapp"),
        "corpus_release_id": "460654496f423d88",
        "policy_version": "FIX01H_V1",
        "hf_library_repo": LIBRARY_REPO,
        "hf_library_revision": LIBRARY_REVISION,
        "hf_graphier_repo": GRAPH_REPO,
        "hf_graphier_revision": GRAPH_REVISION,
        "hf_candidate_branch": "sigir2027-verified-v5-1",
        "hf_candidate_library_sha": "1a6fb1f43f9f6735019521125f3d2cbf9f6e7bc8",
        "hf_candidate_graphier_sha": "57b2e7931541950b526b5967bf9c2532b0154adf",
        "graph_database_version": {
            "live_fixture_v2_d14_sha256": v2_sha,
            "live_fixture_v1_sha256": v1_sha,
            "v5_kuzu_sha256": "05b00dabb29621f2db5a3035a88f05e2b6d53b573412eaefbaa5eb1869d0bd0c",
            "v5_accepted_semantic_edges": 0,
            "v5_graph_enabled_default": False,
        },
        "model_identities": {
            "primary_provider_env": "XKIRO_API_KEY",
            "secondary_provider_env": "NVIDIA_API_KEY",
            "default_cache_model_version": "qwen3.8-max",
            "v5_dense_embedding_matrix": "arctic_v5_safe_passages.npy (13504x768 <f4)",
        },
        "retrieval_config": {
            "modes_supported": ["bm25", "dense", "hybrid_rrf", "graph_assisted_disabled"],
            "v5_serving_eligible_passages": 0,
            "v5_evidence_qualified_passages": 0,
            "v5_dev_staged_passages": 13504,
            "v5_quarantined_passages": 9848,
        },
        "response_policy_version": "s10_12modes_v2_status",
        "evaluation_config": {
            "d10_36q_sha256": "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99",
            "day6_golden_36q_sha256": "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3",
            "protected_50q_sha256": "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a",
            "protected_50q_qualification_gate": "NOT_QUALIFIED",
        },
        "environment_schema_version": "vercel_flask_2service_v1",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit-sha", default=None)
    parser.add_argument("--out", type=Path, default=MANIFEST_PATH)
    args = parser.parse_args(argv)
    payload = build_manifest(commit_sha=args.commit_sha)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} (git_commit_sha={payload['git_commit_sha']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
