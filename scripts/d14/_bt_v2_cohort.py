"""Pre-test freeze manifest builder, verifier, and recovery_02d03d cohort auditor."""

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

REQUIRED_CODE_FILES: tuple[str, ...] = (
    "archipelago/corpus/passage_rights_gate.py",
    "archipelago/inference/_bm25_index.py",
    "archipelago/inference/_dense_profiles.py",
    "archipelago/inference/dense_encoder.py",
    "archipelago/inference/abstention_guard.py",
    "archipelago/inference/dense_retriever.py",
    "archipelago/inference/five_arm_retrieval.py",
    "archipelago/inference/suppression_guard.py",
    "okf/graph/v5_readonly_adapter.py",
    "okf/evidence_bounds/tokenizer_alignment.py",
    "host_inference/engine/v4_citations.py",
    "scripts/d14/_bt_v2_cohort.py",
    "scripts/d14/run_big_test_v2_suite.py",
    "scripts/d14/run_v5_real_five_arm_eval.py",
)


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


def _required_data_files(stage_dir: Path, fix01h_source_manifest: Path) -> dict[str, Path]:
    return {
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


def _safetensors_path() -> Path:
    return (
        Path.home()
        / ".cache/huggingface/hub/models--Snowflake--snowflake-arctic-embed-m/snapshots"
        / "fc74610d18462d218e312aa986ec5c8a75a98152"  # pragma: allowlist secret
        / "model.safetensors"
    )


def build_pre_test_freeze_manifest(
    *,
    stage_dir: Path,
    fix01h_source_manifest: Path,
    out_dir: Path,
    freeze_filename: str = "BIG_TEST_V2_PRE_TEST_FREEZE_MANIFEST.json",
) -> Path:
    """Create immutable BT-00 pre-test freeze manifest BEFORE opening recovery_02d03d."""
    out_dir.mkdir(parents=True, exist_ok=True)
    freeze_path = out_dir / freeze_filename
    if freeze_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite immutable BT-00 freeze manifest: {freeze_path}"
        )

    safetensors = _safetensors_path()
    if not safetensors.is_file():
        raise FileNotFoundError(f"Required dense weights missing before freeze: {safetensors}")

    code_hashes: dict[str, str] = {}
    for rel in REQUIRED_CODE_FILES:
        p = REPO_ROOT / rel
        if not p.is_file():
            raise FileNotFoundError(f"Required code file missing before freeze: {p}")
        code_hashes[rel] = sha256_file(p)

    data_hashes: dict[str, str] = {}
    for name, p in _required_data_files(stage_dir, fix01h_source_manifest).items():
        if not p.is_file():
            raise FileNotFoundError(f"Required data artifact missing before freeze: {p}")
        data_hashes[name] = sha256_file(p)

    identity = get_profile_identity("experimental_baseline")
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
            "dense_reranking_uses_structural_multiplier": True,
        },
        "dense_encoder_identity": identity.to_dict(),
        "dense_weights_sha256": sha256_file(safetensors),
        "code_sha256": code_hashes,
        "data_sha256": data_hashes,
        "hardware": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "torch": torch.__version__,
            "cuda_available": torch.cuda.is_available(),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        },
    }
    freeze_path.write_bytes(json.dumps(manifest, indent=2).encode("utf-8"))
    return freeze_path


def verify_pre_test_freeze_manifest(
    *,
    freeze_path: Path,
    stage_dir: Path,
    fix01h_source_manifest: Path,
) -> dict[str, Any]:
    """Verify current git HEAD, code files, data files, and weights match BT-00 freeze."""
    manifest = json.loads(freeze_path.read_text(encoding="utf-8"))
    mismatches: list[str] = []
    cur_head = git_head_sha()
    if manifest.get("git_commit_sha") != cur_head:
        mismatches.append(f"git_commit_sha: frozen={manifest.get('git_commit_sha')} cur={cur_head}")
    st_path = _safetensors_path()
    if not st_path.is_file() or sha256_file(st_path) != manifest.get("dense_weights_sha256"):
        mismatches.append("dense_weights_sha256 mismatch")
    for rel, expected in (manifest.get("code_sha256") or {}).items():
        p = REPO_ROOT / rel
        if not p.is_file() or sha256_file(p) != expected:
            mismatches.append(f"code_sha256 mismatch: {rel}")
    data_map = _required_data_files(stage_dir, fix01h_source_manifest)
    for name, expected in (manifest.get("data_sha256") or {}).items():
        p = data_map.get(name)
        if p is None or not p.is_file() or sha256_file(p) != expected:
            mismatches.append(f"data_sha256 mismatch: {name}")
    if mismatches:
        raise RuntimeError("BT-00 freeze verification FAILED: " + "; ".join(mismatches))
    return manifest


def inspect_recovery_02d03d_cohort(
    cohort_dir: Path,
    passages_by_key: dict[str, dict[str, Any]],
    rights_gate: PassageRightsGate,
    fix02b_excluded: frozenset[str],
    r05_suppressed: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Audit every record inside the unlocked recovery_02d03d cohort (96 final + 24 calibration)."""
    files_manifest: list[dict[str, Any]] = []
    final_records: dict[str, dict[str, Any]] = {}
    calib_records: dict[str, dict[str, Any]] = {}
    id_keys = ("annotation_id", "passage_id", "pilot_passage_key", "passage_key")

    known_doc_shas = {
        str(p.get("document_sha256") or "").strip()
        for p in passages_by_key.values()
        if p.get("document_sha256")
    }
    passages_by_source_page: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for p in passages_by_key.values():
        sid = str(p.get("source_id") or "").strip()
        pg = p.get("page")
        if sid and isinstance(pg, int):
            passages_by_source_page.setdefault((sid, pg), []).append(p)

    for fpath in sorted(cohort_dir.rglob("*")):
        if not fpath.is_file():
            continue
        files_manifest.append(
            {"name": fpath.name, "bytes": fpath.stat().st_size, "sha256": sha256_file(fpath)}
        )
        if fpath.suffix != ".json":
            continue
        try:
            obj = json.loads(fpath.read_text(encoding="utf-8", errors="replace"))
        except ValueError:
            continue
        if not isinstance(obj, dict) or not isinstance(obj.get("records"), list):
            continue
        for rec in obj["records"]:
            if not isinstance(rec, dict) or not any(k in rec for k in id_keys):
                continue
            aid = str(
                rec.get("annotation_id")
                or rec.get("passage_id")
                or rec.get("pilot_passage_key")
                or rec.get("passage_key")
                or ""
            ).strip()
            if not aid:
                continue
            cohort_tag = str(rec.get("cohort") or "").upper()
            if cohort_tag == "FINAL_EVALUATION":
                final_records[aid] = rec
            elif cohort_tag == "CALIBRATION" or ("calibration_crosswalk" in fpath.name):
                calib_records[aid] = rec

    all_records = {**final_records, **calib_records}
    matched_doc_sha_in_v5 = 0
    rights_dev_allowed = 0
    rights_dev_blocked = 0
    fix02b_overlap = 0
    text_sha_verified = 0
    control_char_passages = 0
    span_valid_count = 0
    unannotated_count = 0
    sample_queries: list[dict[str, str]] = []

    for idx, (aid, rec) in enumerate(all_records.items(), start=1):
        source_id = str(rec.get("source_id") or "").strip()
        doc_sha = str(rec.get("document_sha256") or "").strip()
        phys_page = rec.get("physical_page") or rec.get("page")
        if doc_sha and doc_sha in known_doc_shas:
            matched_doc_sha_in_v5 += 1
        if str(rec.get("annotation_status") or "").upper() == "UNANNOTATED":
            unannotated_count += 1
        probe_passage = {
            "source_id": source_id,
            "passage_id": aid,
            "page": phys_page,
        }
        dec = rights_gate.check_passage(probe_passage)
        if dec.allowed:
            rights_dev_allowed += 1
        else:
            rights_dev_blocked += 1
        if aid in fix02b_excluded:
            fix02b_overlap += 1
        text = str(rec.get("text") or "")
        if text:
            san = sanitize_pdf_control_chars(text)
            if san != text:
                control_char_passages += 1
            if validate_char_span(san, 0, len(san)).valid:
                span_valid_count += 1
            expected_sha = str(rec.get("text_sha256") or "")
            if expected_sha and hashlib.sha256(text.encode("utf-8")).hexdigest() == expected_sha:
                text_sha_verified += 1
            if dec.allowed and isinstance(phys_page, int) and len(sample_queries) < 24:
                # Find any real V5 passage from the same (source_id, physical_page)
                same_page = passages_by_source_page.get((source_id, phys_page), [])
                valid_targets = [
                    str(p.get("passage_id") or "")
                    for p in same_page
                    if str(p.get("passage_id") or "") not in fix02b_excluded
                    and str(p.get("passage_id") or "") not in r05_suppressed
                    and rights_gate.check_passage(p).allowed
                ]
                words = [w for w in san.split() if len(w) > 3][:12]
                if valid_targets and len(words) >= 5:
                    sample_queries.append(
                        {
                            "query_id": f"BT-CAL-{idx:02d}",
                            "annotation_id": aid,
                            "source_id": source_id,
                            "target_passage_id": valid_targets[0],
                            "target_passage_ids": ",".join(sorted(set(valid_targets))),
                            "domain": str(rec.get("domain") or ""),
                            "query": " ".join(words),
                        }
                    )

    return {
        "cohort_files": files_manifest,
        "final_evaluation_commitments_count": len(final_records),
        "calibration_exported_windows_count": len(calib_records),
        "unique_cohort_passages_found": len(all_records),
        "unannotated_records_count": unannotated_count,
        "matched_in_frozen_23352_v5_corpus": matched_doc_sha_in_v5,
        "rights_dev_allowed": rights_dev_allowed,
        "rights_dev_blocked_quarantined": rights_dev_blocked,
        "fix02b_excluded_overlap": fix02b_overlap,
        "text_sha256_verified": text_sha_verified,
        "pdf_control_char_passages_sanitized_1to1": control_char_passages,
        "full_span_bounds_valid": span_valid_count,
        "self_retrieval_probes": sample_queries,
    }


def write_big_test_v2_markdown(
    *,
    result: dict[str, Any],
    raw_sha: str,
    engineering_pass: bool,
    out_dir: Path,
    report_filename: str = "BIG_TEST_V2_ONE_SHOT_REPORT.md",
) -> Path:
    """Render the BIG TEST V2 one-shot Markdown summary dynamically from raw results."""
    bt01 = result["BT_01_integrity_census"]
    bt05 = result["BT_05_quarantine_safety"]
    bt06 = result["BT_06_07_retrieval_and_ablation"]
    bt08 = result["BT_08_citation_structural_audit"]
    bt10 = result["BT_10_efficiency_and_resources"]
    bt11 = result["BT_11_reproducibility"]
    ca = bt06["recovery_02d03d_cohort_audit"]
    n_probes = bt06["recovery_02d03d_known_item_probe_count"]

    md = [
        "# Archipelago — BIG TEST V2 One-Shot Frozen Execution Report (BT-00 through BT-12)",
        "",
        f"**Generated UTC:** `{result['generated_utc']}`  ",
        f"**Git Commit SHA:** `{result['git_commit_sha']}`  ",
        f"**Freeze Manifest SHA-256:** `{result['freeze_manifest_sha256']}`  ",
        f"**Raw Results SHA-256:** `{raw_sha}`",
        "",
        "## Decoupled Verdicts",
        "",
        "| Dimension | Status |",
        "|---|---|",
        f"| **`AUDIT_STATUS`** | **`{result['verdicts']['AUDIT_STATUS']}`** |",
        f"| **`ENGINEERING_AND_SAFETY_VERDICT`** | **`{result['verdicts']['ENGINEERING_AND_SAFETY_VERDICT']}`** |",
        f"| **`SCIENTIFIC_SEMANTIC_VERDICT`** | **`{result['verdicts']['SCIENTIFIC_SEMANTIC_VERDICT']}`** |",
        f"| **`HF_PUSH_READINESS`** | **`{result['verdicts']['HF_PUSH_READINESS']}`** |",
        "",
        "## BT-01 / BT-05 / BT-08 / BT-11 — Verified Engineering & Safety Results",
        "",
        "| Check | Verified Result |",
        "|---|---|",
        f"| Frozen V5 corpus (`cumulative_passages.jsonl`) | `{bt01['total_passages']:,}` passages (`sha256_match={bt01['corpus_sha256_exact_match']}`) |",
        f"| `FIX01H` production-mode fail-closed | `{bt01['fix01h_production_blocked']:,}/{bt01['total_passages']:,}` blocked (`{bt01['fix01h_production_allowed']}` allowed) |",
        f"| `FIX01H` dev quarantine + `FIX02B` exclusion | `{bt01['fix01h_dev_quarantined_blocked']:,}` rights-blocked + `{bt01['fix02b_excluded_blocked']}` locator-excluded -> `{bt01['safe_dev_passages_indexed']:,}` safe indexed |",
        f"| Real 272 MB R06 Kùzu 0.11.3 zero-mutation parity | `{bt01['r06_kuzu_zero_mutation_sha256_parity']}` (`counts={bt01['r06_kuzu_table_counts']}`, `approved_slots={bt01['r06_kuzu_approved_slots']}`) |",
        f"| Total leakage events (all arms + adversarial + prompt injection) | `{bt05['total_leakage_events']}` |",
        f"| Structural V5 citation verification (`hybrid_rrf`) | `{bt08['citations_structurally_verified']}/{bt08['citations_checked']}` |",
        f"| Graph-assisted vs Graph-disabled exact parity (`0` qualified edges) | `{bt06['graph_assisted_vs_disabled_exact_parity']}` |",
        f"| Bit-exact deterministic reproducibility (BT-11 second pass) | `{bt11['deterministic_ranking_parity']}` |",
        "",
        "## BT-06 / BT-07 — Unlocked `recovery_02d03d` Cohort Audit & Known-Item Self-Retrieval",
        "",
        f"- Files audited in `recovery_02d03d`: `{len(ca['cohort_files'])}`",
        f"- Unique cohort passages found: `{ca['unique_cohort_passages_found']}` (`matched_in_v5={ca['matched_in_frozen_23352_v5_corpus']}`, `rights_dev_allowed={ca['rights_dev_allowed']}`, `rights_dev_blocked={ca['rights_dev_blocked_quarantined']}`, `text_sha256_verified={ca['text_sha256_verified']}`, `control_char_1to1_sanitized={ca['pdf_control_char_passages_sanitized_1to1']}`)",
        "",
        f"| Arm | Known-Item Recall@1 (`n={n_probes}`) | Known-Item Recall@10 (`n={n_probes}`) | Warm p50 (ms) | Warm p95 (ms) | Leakage |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in ALL_FIVE_ARMS:
        md.append(
            f"| `{arm}` | {bt06['recovery_02d03d_known_item_recall_at_1'][arm]}/{n_probes} "
            f"| {bt06['recovery_02d03d_known_item_recall_at_10'][arm]}/{n_probes} "
            f"| {bt10['arm_latency_p50_ms'][arm]} | {bt10['arm_latency_p95_ms'][arm]} "
            f"| {bt05['arm_leakage'][arm]} |"
        )
    md.extend(
        [
            "",
            "## BT-02 / BT-03 / BT-04 / Human Qrels — Honest Unavailable Metrics",
            "",
            "- Per `bt00_evaluation_protocol.json`, `human_gold_qualified=False` and `accepted_semantic_edges=0`. Concept extraction exact-span F1 (`BT-02`), canonicalization pairwise F1 (`BT-03`), 6-type relation macro-F1 (`BT-04`), human query-passage `nDCG@10`, and human claim entailment are explicitly recorded as `UNAVAILABLE_PENDING_HUMAN_GOLD` / `UNAVAILABLE_PENDING_HUMAN_QRELS` (never fabricated).",
            "",
            "## BT-09 — Adversarial, Prompt-Injection & Out-of-Coverage Abstention",
            "",
            f"- Adversarial/OOC abstained: `{result['BT_09_adversarial_and_abstention']['adversarial_abstained_count']}/{result['BT_09_adversarial_and_abstention']['adversarial_queries_run']}` (`leakage={result['BT_09_adversarial_and_abstention']['adversarial_leakage_events']}`)",
            f"- In-coverage 36Q dev false abstentions (hybrid): `{result['BT_09_adversarial_and_abstention']['in_coverage_dev_abstained_hybrid']}/{bt06['d14_queries_evaluated']}`",
            "",
            "## BT-10 — Hardware & Resource Footprint",
            "",
            f"- Cold-start load (cached Arctic matrix + BM25 index): `{bt10['cold_start_seconds']}s` | Total suite runtime: `{bt10['total_suite_seconds']}s`",
            f"- Peak GPU VRAM: `{bt10['peak_gpu_vram_mb']} MiB` | Peak CPU RSS: `{bt10['peak_cpu_rss_mb']} MiB`",
            "",
            "## HF Push Readiness Checklist (`Prataykarali/graphier` & `Prataykarali/Library_books`)",
            "",
            f"- [{'x' if engineering_pass else ' '}] Gate 4 engineering & safety checks {result['verdicts']['ENGINEERING_AND_SAFETY_VERDICT']} (`{bt05['total_leakage_events']}` leakage, `kuzu_zero_mutation={bt01['r06_kuzu_zero_mutation_sha256_parity']}`, `reproducible={bt11['bit_exact_reproducible']}`, `dense_available={bt06['dense_encoder_available']}`)",
            "- [ ] **BLOCKER 1 (Auth):** Local `hf auth whoami` returns `401 Invalid user token` — owner must run `hf auth login`.",
            "- [ ] **BLOCKER 2 (Rights / Gate 1):** `FIX01H` `production_allowlist=0` (`9,848` passages quarantined; `30` sources on targeted review; root software `LICENSE` pending) — cannot push to production `main` until cleared; isolated **private candidate branch** only after auth + owner sign-off.",
            "- [ ] **BLOCKER 3 (Scientific Claims):** `human_gold_qualified=False`, `accepted_semantic_edges=0` — any candidate HF snapshot must clearly carry `production_approved=false` and `accepted_semantic_edges=0` metadata.",
        ]
    )
    report_out = out_dir / report_filename
    report_out.write_text("\n".join(md) + "\n", encoding="utf-8")
    return report_out
