"""Pre-test freeze manifest builder and recovery_02d03d cohort auditor for BIG TEST V2."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from typing import Any

import torch

from archipelago.corpus.passage_rights_gate import PassageRightsGate
from archipelago.inference.dense_retriever import (
    DEFAULT_BM25_B,
    DEFAULT_BM25_K1,
    DEFAULT_RRF_K,
    get_profile_identity,
)
from archipelago.inference.five_arm_retrieval import ALL_FIVE_ARMS
from okf.evidence_bounds.tokenizer_alignment import (
    sanitize_pdf_control_chars,
    validate_char_span,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RELEASE_ID = "460654496f423d88"  # pragma: allowlist secret
PROTOCOL_SEED = 20261205
TOP_K_POOL = 20
TOP_K_EVAL = 10


def sha256_file(path: Path) -> str:
    """Compute streaming SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def git_head_sha() -> str:
    """Return current HEAD commit SHA for the repository worktree."""
    res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout.strip() or "UNKNOWN"


def build_pre_test_freeze_manifest(
    *,
    stage_dir: Path,
    fix01h_source_manifest: Path,
    out_dir: Path,
) -> Path:
    """Create immutable BT-00 pre-test freeze manifest BEFORE opening recovery_02d03d."""
    identity = get_profile_identity("experimental_baseline")
    hub_snap = (
        Path.home()
        / ".cache/huggingface/hub/models--Snowflake--snowflake-arctic-embed-m/snapshots"
        / "fc74610d18462d218e312aa986ec5c8a75a98152"  # pragma: allowlist secret
    )
    safetensors = hub_snap / "model.safetensors"

    code_files = [
        "archipelago/corpus/passage_rights_gate.py",
        "archipelago/inference/suppression_guard.py",
        "archipelago/inference/dense_retriever.py",
        "archipelago/inference/five_arm_retrieval.py",
        "okf/graph/v5_readonly_adapter.py",
        "okf/evidence_bounds/tokenizer_alignment.py",
        "host_inference/engine/v4_citations.py",
        "scripts/d14/_bt_v2_cohort.py",
        "scripts/d14/run_big_test_v2_suite.py",
    ]
    data_files = {
        "cumulative_passages.jsonl": stage_dir / "cumulative_passages.jsonl",
        "fix01h_source_manifest.json": fix01h_source_manifest,
        "fix01h_passage_manifest.json": stage_dir
        / "fix01h_passage_processing_manifest_df71639ef28821e2.json",
        "fix02b_exclusions.json": stage_dir / "unresolved_locator_exclusions_d8afeef93ae1e97e.json",
        "fix07_quarantine_ledger.json": stage_dir
        / "fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json",
        "recovery_06_kuzu.kuzu": stage_dir
        / "private_structural_candidate_graph_05b00dabb29621f2.kuzu",
        "arctic_cached_matrix.npy": stage_dir / "arctic_v5_safe_passages.npy",
    }

    manifest = {
        "stage": "BT-00_PRE_TEST_IMMUTABLE_FREEZE",
        "frozen_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release_id": RELEASE_ID,
        "git_commit_sha": git_head_sha(),
        "protocol_seed": PROTOCOL_SEED,
        "sealed_cohort_opened_before_freeze": False,
        "human_gold_qualified": False,
        "accepted_semantic_edges": 0,
        "production_approved": False,
        "retrieval_hyperparameters": {
            "bm25_k1": DEFAULT_BM25_K1,
            "bm25_b": DEFAULT_BM25_B,
            "rrf_k": DEFAULT_RRF_K,
            "top_k_eval": TOP_K_EVAL,
            "top_k_pool": TOP_K_POOL,
            "arms": list(ALL_FIVE_ARMS),
        },
        "dense_encoder_identity": identity.to_dict(),
        "dense_weights_sha256": sha256_file(safetensors) if safetensors.is_file() else None,
        "code_sha256": {
            rel: sha256_file(REPO_ROOT / rel) for rel in code_files if (REPO_ROOT / rel).is_file()
        },
        "data_sha256": {
            name: (sha256_file(p) if p.is_file() else None) for name, p in data_files.items()
        },
        "hardware": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "torch": torch.__version__,
            "cuda_available": torch.cuda.is_available(),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    freeze_path = out_dir / "BIG_TEST_V2_PRE_TEST_FREEZE_MANIFEST.json"
    freeze_path.write_bytes(json.dumps(manifest, indent=2).encode("utf-8"))
    return freeze_path


def inspect_recovery_02d03d_cohort(
    cohort_dir: Path,
    passages_by_key: dict[str, dict[str, Any]],
    rights_gate: PassageRightsGate,
    fix02b_excluded: frozenset[str],
) -> dict[str, Any]:
    """Audit every passage/record inside the unlocked 96-passage recovery_02d03d cohort."""
    files_manifest: list[dict[str, Any]] = []
    cohort_passages: list[dict[str, Any]] = []

    for fpath in sorted(cohort_dir.rglob("*")):
        if not fpath.is_file():
            continue
        files_manifest.append(
            {"name": fpath.name, "bytes": fpath.stat().st_size, "sha256": sha256_file(fpath)}
        )
        if fpath.suffix == ".jsonl":
            for line in fpath.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict) and (
                        "passage_id" in obj or "pilot_passage_key" in obj or "text" in obj
                    ):
                        cohort_passages.append(obj)
                except ValueError:
                    continue
        elif fpath.suffix == ".json":
            try:
                obj = json.loads(fpath.read_text(encoding="utf-8", errors="replace"))
            except ValueError:
                continue
            if isinstance(obj, dict):
                for list_key in ("passages", "records", "items", "units", "cohort", "samples"):
                    val = obj.get(list_key)
                    if (
                        isinstance(val, list)
                        and val
                        and isinstance(val[0], dict)
                        and any(
                            k in val[0] for k in ("passage_id", "pilot_passage_key", "passage_key")
                        )
                    ):
                        cohort_passages.extend(val)
                        break

    unique: dict[str, dict[str, Any]] = {}
    for rec in cohort_passages:
        pid = str(
            rec.get("passage_id") or rec.get("pilot_passage_key") or rec.get("passage_key") or ""
        ).strip()
        if pid and pid not in unique:
            unique[pid] = rec

    matched_in_v5 = 0
    rights_dev_allowed = 0
    rights_dev_blocked = 0
    fix02b_overlap = 0
    text_sha_verified = 0
    control_char_passages = 0
    span_valid_count = 0
    sample_queries: list[dict[str, str]] = []

    for idx, (pid, rec) in enumerate(unique.items(), start=1):
        v5_rec = passages_by_key.get(pid)
        effective = v5_rec or rec
        if v5_rec is not None:
            matched_in_v5 += 1
        dec = rights_gate.check_passage(effective)
        if dec.allowed:
            rights_dev_allowed += 1
        else:
            rights_dev_blocked += 1
        if pid in fix02b_excluded:
            fix02b_overlap += 1
        text = str(effective.get("text") or "")
        if text:
            san = sanitize_pdf_control_chars(text)
            if san != text:
                control_char_passages += 1
            if validate_char_span(san, 0, len(san)).valid:
                span_valid_count += 1
            expected_sha = str(effective.get("text_sha256") or "")
            if expected_sha and hashlib.sha256(text.encode("utf-8")).hexdigest() == expected_sha:
                text_sha_verified += 1
            if dec.allowed and len(sample_queries) < 24:
                words = [w for w in text.split() if len(w) > 3][:12]
                if len(words) >= 5:
                    sample_queries.append(
                        {
                            "query_id": f"BT-COHORT-{idx:02d}",
                            "target_passage_id": pid,
                            "domain": str(effective.get("domain") or ""),
                            "query": " ".join(words),
                        }
                    )

    return {
        "cohort_files": files_manifest,
        "unique_cohort_passages_found": len(unique),
        "matched_in_frozen_23352_v5_corpus": matched_in_v5,
        "rights_dev_allowed": rights_dev_allowed,
        "rights_dev_blocked_quarantined": rights_dev_blocked,
        "fix02b_excluded_overlap": fix02b_overlap,
        "text_sha256_verified": text_sha_verified,
        "pdf_control_char_passages_sanitized_1to1": control_char_passages,
        "full_span_bounds_valid": span_valid_count,
        "self_retrieval_probes": sample_queries,
    }
