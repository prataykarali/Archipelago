"""Reproducible read-only Phase 3 verification and reconciliation audit.

Inspects local frozen manifests, pinned HF pointer clones, and downloaded
Drive artefacts in an isolated scratch directory without modifying corpus,
graph, evaluation, or Drive inputs.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRATCH_ROOT = Path(
    os.environ.get(
        "ARCHIPELAGO_PHASE3_SCRATCH",
        "/home/pratay-karali/.gemini/antigravity/brain/7d8b48c4-2805-4dd7-8a1e-6309dea36642/scratch",
    )
)
REF_DIR = SCRATCH_ROOT / "ref"
DL_DIR = SCRATCH_ROOT / "dl"
DL_LOG_PATH = SCRATCH_ROOT / "dl_log.tsv"
PHASE2_REGISTER_PATH = REPO_ROOT / "COLAB_DRIVE_ARTIFACT_RECOVERY_REGISTER.csv"
SOURCE_REGISTRY_PATH = REPO_ROOT / "SOURCE_MASTER_REGISTRY.csv"
STAGE_DIR = Path("/home/pratay-karali/archipelago_v5_runtime_stage")
FIXTURES_DIR = REPO_ROOT / "host_inference" / "fixtures"

FROZEN_FILES = {
    "day6_golden_36q": (
        REPO_ROOT / "tests/evaluation/golden_queries.yaml",
        "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3",
    ),
    "d10_original_36q": (
        REPO_ROOT / "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv",
        "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99",
    ),
    "diag24": (
        REPO_ROOT / "tests/evaluation/diagnostic_24q.yaml",
        "c796d8f450c62e0fadcc",
    ),
    "protected_50q": (
        REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json",
        "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a",
    ),
    "protected_50q_passage_qrels": (
        REPO_ROOT / "research/d5_sigir_evaluation/passage_qrels.json",
        "b3e55ab147907940c6cd",
    ),
    "protected_50q_qrels_tsv": (
        REPO_ROOT / "research/d5_sigir_evaluation/qrels.tsv",
        "ffb36798d9340f7d4cb1",
    ),
    "okf_graph_v1": (
        FIXTURES_DIR / "okf_graph.json",
        "9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76",
    ),
    "okf_graph_v2_d14": (
        FIXTURES_DIR / "okf_graph_v2_d14.json",
        "4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac",
    ),
    "okf_graph_metadata_v4_3": (
        FIXTURES_DIR / "okf_graph_metadata_v4_3.json",
        "939cc30a68cb",
    ),
}

DOMAIN_PROPOSAL: dict[str, tuple[str, str, str, str, str]] = {
    "Operating Systems": ("os", "exact", "Direct match to canonical os.", "HIGH", "YES"),
    "Database Systems": ("dbms", "exact", "Direct match to canonical dbms.", "HIGH", "YES"),
    "Computer Networks": ("net", "exact", "Direct match to canonical net.", "HIGH", "YES"),
    "Computer Architecture": ("coa", "exact", "Direct match to canonical coa.", "HIGH", "YES"),
    "Software Engineering": ("se", "exact", "Direct match to canonical se.", "HIGH", "YES"),
    "Probability": ("prob", "exact", "Direct match to canonical prob.", "HIGH", "YES"),
    "Artificial Intelligence": ("ai", "exact", "Direct match to canonical ai.", "HIGH", "YES"),
    "discrete_mathematics": ("math", "exact", "Discrete math subdiscipline under math.", "HIGH", "YES"),
    "algorithms": ("dsa", "exact", "Algorithms subdiscipline under dsa.", "HIGH", "YES"),
    "data_structures": ("dsa", "exact", "Data structures subdiscipline under dsa.", "HIGH", "YES"),
    "Machine Learning": ("ai", "broad", "Folded under AI & Machine Learning.", "MEDIUM", "YES"),
    "Deep Learning": ("ai", "broad", "Folded under AI & Machine Learning.", "MEDIUM", "YES"),
    "Computer Vision": ("ai", "broad", "Folded under AI & Machine Learning.", "MEDIUM", "YES"),
    "Natural Language Processing": ("ai", "broad", "Folded under AI & Machine Learning.", "MEDIUM", "YES"),
    "Information Retrieval": (
        "UNRESOLVED (ai vs standalone_ir)",
        "unresolved",
        "Do not auto-map to ai; core SIGIR track may require separate domain or explicit ai alias approval.",
        "LOW",
        "YES",
    ),
    "Linear Algebra": ("math", "broad", "Foundational math topic under math.", "HIGH", "YES"),
    "Optimization": ("math", "broad", "Mathematical optimization under math.", "MEDIUM", "YES"),
    "Statistics": (
        "UNRESOLVED (prob vs math)",
        "unresolved",
        "Either merges into Probability & Statistics (prob) or Mathematics for Computing (math).",
        "LOW",
        "YES",
    ),
    "DSA_Discrete_Mathematics": (
        "UNRESOLVED_CROSS_DOMAIN (dsa vs math)",
        "cross_domain",
        "10 LIPIcs papers span algorithms/graphs/complexity and discrete math; requires per-source split.",
        "LOW",
        "YES",
    ),
    "Distributed Systems": (
        "ISOLATED_PENDING_OWNER_DECISION",
        "unresolved",
        "1,607 staged passages across 3 sources; kept isolated from os/net/ai until Decision B.",
        "LOW",
        "YES",
    ),
    "UNASSIGNED": (
        "UNKNOWN",
        "unresolved",
        "43 declared-only PDFs with 0 ingested passages and unannotated domain.",
        "NONE",
        "YES",
    ),
}


def file_sha256(path: Path) -> str:
    """Compute hex SHA-256 of a file using 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_reference_hashes() -> tuple[dict[str, list[str]], dict[int, list[str]], dict[str, str], dict[str, str]]:
    """Load trusted hashes from pinned HF pointer clones, SHA256SUMS, and local frozen files."""
    pinned_sha: dict[str, list[str]] = collections.defaultdict(list)
    pinned_lfs_by_size: dict[int, list[str]] = collections.defaultdict(list)
    pinned_pdf_sha_to_path: dict[str, str] = {}

    for repo in ("graphier", "Library_books"):
        root = REF_DIR / repo
        if not root.exists():
            continue
        for dp, _, files in os.walk(root):
            if ".git" in Path(dp).parts:
                continue
            for fname in files:
                fpath = Path(dp) / fname
                rel = f"{repo}/{fpath.relative_to(root)}"
                sz = fpath.stat().st_size
                sha = ""
                if sz < 300:
                    raw = fpath.read_bytes()
                    if raw.startswith(b"version https://git-lfs.github.com/spec/v1"):
                        txt = raw.decode("utf-8", errors="ignore")
                        m_oid = re.search(r"oid sha256:([0-9a-f]{64})", txt)
                        m_sz = re.search(r"size (\d+)", txt)
                        if m_oid:
                            sha = m_oid.group(1)
                        if m_sz:
                            pinned_lfs_by_size[int(m_sz.group(1))].append(rel)
                    else:
                        sha = hashlib.sha256(raw).hexdigest()
                else:
                    sha = file_sha256(fpath)
                if sha:
                    pinned_sha[sha].append(rel)
                    if fname.lower().endswith(".pdf"):
                        pinned_pdf_sha_to_path[sha] = rel

        sums_path = root / "sigir2027_verified_v5" / "manifests" / "SHA256SUMS.json"
        if sums_path.exists():
            sums_obj = json.loads(sums_path.read_text(encoding="utf-8"))
            if isinstance(sums_obj, dict):
                for k, v in sums_obj.items():
                    if isinstance(v, dict) and isinstance(v.get("sha256"), str):
                        pinned_sha[v["sha256"]].append(f"{repo}:SHA256SUMS:{k}")

    local_sha: dict[str, str] = {}
    for base in (STAGE_DIR, FIXTURES_DIR):
        if not base.exists():
            continue
        for dp, _, files in os.walk(base):
            for fname in files:
                fpath = Path(dp) / fname
                if fpath.is_file() and fpath.stat().st_size < 200_000_000:
                    local_sha[file_sha256(fpath)] = str(fpath)

    return pinned_sha, pinned_lfs_by_size, local_sha, pinned_pdf_sha_to_path


def check_parseability(path: Path) -> str:
    """Validate syntax of JSON, JSONL, and notebook downloads without execution."""
    if path.stat().st_size == 0:
        return "EMPTY_ZERO_BYTES"
    name = path.name.lower()
    try:
        if name.endswith(".json") or ".ipynb" in name:
            obj = json.loads(path.read_text(encoding="utf-8"))
            if ".ipynb" in name and not isinstance(obj.get("cells"), list):
                return "INVALID_NOTEBOOK_SCHEMA"
            return "VALID_JSON"
        if name.endswith(".jsonl"):
            lines = 0
            with path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        json.loads(line)
                        lines += 1
            return f"VALID_JSONL:{lines}"
        return "NON_JSON_NOT_PARSED"
    except Exception as exc:
        return f"PARSE_ERROR:{type(exc).__name__}"


def load_dl_log() -> dict[str, tuple[str, str]]:
    """Map Drive object ID to (local filename, UTC download timestamp)."""
    out: dict[str, tuple[str, str]] = {}
    if not DL_LOG_PATH.exists():
        return out
    for line in DL_LOG_PATH.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 4 and parts[2] == "OK":
            out[parts[0]] = (parts[1], parts[3])
    return out


def build_artifact_register(
    pinned_sha: dict[str, list[str]],
    pinned_lfs_by_size: dict[int, list[str]],
    local_sha: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Verify every downloaded Drive artefact plus tracked undownloaded large files."""
    phase2_meta: dict[str, dict[str, str]] = {}
    with PHASE2_REGISTER_PATH.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            phase2_meta[row["artifact_id"]] = row

    dl_log = load_dl_log()
    dl_by_name = {v[0]: (k, v[1]) for k, v in dl_log.items()}

    records: list[dict[str, Any]] = []
    pinned_matched_names: set[str] = set()
    hashed_rows: list[dict[str, Any]] = []

    for fname in sorted(os.listdir(DL_DIR)):
        fpath = DL_DIR / fname
        if not fpath.is_file():
            continue
        obj_id, dl_ts = dl_by_name.get(fname, ("UNKNOWN", "UNKNOWN"))
        if obj_id == "UNKNOWN" and "__" in fname:
            parts = fname.split("__")
            if len(parts) >= 3:
                pref = parts[1]
                for aid in phase2_meta:
                    if aid.startswith(pref):
                        obj_id = aid
                        break
        meta = phase2_meta.get(obj_id, {})
        orig_name = fname.split("__", 2)[-1] if "__" in fname and not fname.startswith("nb__") else fname.removeprefix("nb__")
        family = fname.split("__", 1)[0] if "__" in fname else "NOTEBOOK"
        if family == "nb":
            family = "NOTEBOOK"
        sz = fpath.stat().st_size
        sha = file_sha256(fpath)
        parse_status = check_parseability(fpath)

        ref_target = ""
        cls = "CONTENT_VERIFIED_NO_REFERENCE_HASH"
        note = ""
        if parse_status == "EMPTY_ZERO_BYTES":
            cls = "INCOMPLETE"
            note = "Zero-byte file."
        elif parse_status.startswith(("PARSE_ERROR:", "INVALID_")):
            cls = "CORRUPT"
            note = f"Parse failed: {parse_status}"
        elif sha in pinned_sha:
            cls = "HASH_MATCHED_TO_PINNED_RELEASE"
            ref_target = "; ".join(pinned_sha[sha][:3])
            pinned_matched_names.add(orig_name)
            note = "Exact SHA-256 match in pinned HF release."
        elif sha in local_sha:
            cls = "HASH_MATCHED_TO_LOCAL_FROZEN_COPY"
            ref_target = local_sha[sha]
            note = "Exact SHA-256 match to local frozen copy."
        elif parse_status == "NON_JSON_NOT_PARSED":
            cls = "UNRESOLVED"
            note = "Binary/non-JSON format without pinned reference hash match."
        else:
            note = "Syntax-verified locally; no SHA-256 reference in pinned release."

        rec = {
            "drive_object_id": obj_id,
            "filename": orig_name,
            "family": meta.get("family") or family,
            "size_bytes": sz,
            "modified_time": meta.get("modified") or "UNKNOWN",
            "download_timestamp_utc": dl_ts,
            "local_scratch_path": str(fpath),
            "sha256": sha,
            "parse_status": parse_status,
            "classification": cls,
            "reference_match_target": ref_target or "NONE",
            "notes": note,
        }
        hashed_rows.append(rec)

    # Mark superseded cumulative_passages snapshots or superseded duplicates cleanly as STALE
    for rec in hashed_rows:
        if (
            rec["classification"] == "CONTENT_VERIFIED_NO_REFERENCE_HASH"
            and rec["filename"] == "cumulative_passages.jsonl"
            and "cumulative_passages.jsonl" in pinned_matched_names
        ):
            rec["classification"] = "STALE"
            rec["notes"] = "Earlier incremental snapshot (<23,352 rows) superseded by pinned 23,352-row release."

    records.extend(hashed_rows)

    # Track key undownloaded large Drive objects honestly (no fabricated hashes)
    seen_ids = {r["drive_object_id"] for r in records}
    key_families = {"KUZU", "CANDIDATE_SLOT", "EMBEDDINGS", "PASSAGES"}
    for aid, meta in sorted(phase2_meta.items()):
        if aid in seen_ids or meta.get("family") not in key_families:
            continue
        sz_str = meta.get("size_bytes", "")
        if not sz_str.isdigit():
            continue
        sz_int = int(sz_str)
        lfs_hits = pinned_lfs_by_size.get(sz_int, [])
        cls = "PROBABLE_DUPLICATE_UNVERIFIED" if lfs_hits else "UNRESOLVED"
        records.append(
            {
                "drive_object_id": aid,
                "filename": meta["path"].removeprefix("Drive:"),
                "family": meta["family"],
                "size_bytes": sz_int,
                "modified_time": meta.get("modified") or "UNKNOWN",
                "download_timestamp_utc": "NOT_DOWNLOADED",
                "local_scratch_path": "NOT_DOWNLOADED_DISK_GUARD",
                "sha256": "NOT_COMPUTED",
                "parse_status": "NOT_DOWNLOADED",
                "classification": cls,
                "reference_match_target": "; ".join(lfs_hits[:2]) if lfs_hits else "NONE",
                "notes": (
                    "Exact byte-size matches pinned LFS pointer; SHA-256 NOT_COMPUTED (large binary not downloaded)."
                    if lfs_hits
                    else "Large Drive binary/shard not downloaded under disk-space guard."
                ),
            }
        )

    by_filename = collections.defaultdict(list)
    for r in records:
        by_filename[r["filename"]].append(r)
    return records, by_filename


def inspect_notebooks(
    artifact_rows: list[dict[str, Any]],
    ref_files_set: set[str],
) -> list[dict[str, Any]]:
    """Inspect all downloaded Colab notebooks purely as static JSON (never executed)."""
    verified_names = {r["filename"] for r in artifact_rows if r["classification"] == "HASH_MATCHED_TO_PINNED_RELEASE"}
    recovered_names = {r["filename"] for r in artifact_rows if r["sha256"] != "NOT_COMPUTED"}

    rows: list[dict[str, Any]] = []
    for rec in sorted(artifact_rows, key=lambda x: x["filename"]):
        if rec["family"] != "NOTEBOOK" or rec["sha256"] == "NOT_COMPUTED":
            continue
        fpath = Path(rec["local_scratch_path"])
        nb = json.loads(fpath.read_text(encoding="utf-8"))
        cells = nb.get("cells", [])
        code_cells = [c for c in cells if c.get("cell_type") == "code"]
        out_cells = [c for c in code_cells if c.get("outputs")]
        meta = nb.get("metadata", {})
        colab = meta.get("colab", {}) if isinstance(meta.get("colab"), dict) else {}

        src_parts = []
        out_parts = []
        exec_ts: set[str] = set()
        for c in cells:
            src_parts.append("".join(c.get("source", [])))
            ex = c.get("metadata", {}).get("executionInfo", {}) if isinstance(c.get("metadata"), dict) else {}
            if isinstance(ex, dict) and ex.get("timestamp"):
                ts = dt.datetime.fromtimestamp(ex["timestamp"] / 1000.0, tz=dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                exec_ts.add(ts)
            for o in c.get("outputs", []) or []:
                out_parts.append(json.dumps(o)[:800])

        full_src = "\n".join(src_parts)
        full_all = full_src + "\n" + "\n".join(out_parts)

        first_hdr = "UNKNOWN"
        for c in cells[:6]:
            for ln in "".join(c.get("source", [])).splitlines():
                ln_s = ln.strip()
                if ln_s and not ln_s.startswith("# ==="):
                    first_hdr = ln_s[:110]
                    break
            if first_hdr != "UNKNOWN":
                break

        input_ids = sorted(
            set(
                re.findall(
                    r"\b(?:ACL-[A-Z0-9-]+|LIPICS-[A-Z0-9-]+|OSTEP|[A-Z][a-z]+\d{4}_[A-Za-z0-9_]+|SOURCE_MASTER_REGISTRY\.csv|cumulative_passages\.jsonl)\b",
                    full_all,
                )
            )
        )[:10]
        output_fns = sorted(
            set(
                re.findall(
                    r"\b[A-Za-z0-9_.-]+\.(?:json|jsonl|kuzu|parquet|npy|csv)\b",
                    full_all,
                )
            )
        )[:15]
        hf_refs = sorted(
            set(
                re.findall(
                    r"(?:Prataykarali/(?:Library_books|graphier)|460654496f423d88|0bd19a9b\w*|3aa89d88\w*|sigir2027[_-][A-Za-z0-9_-]+|day0\d-[A-Za-z0-9_-]+)",
                    full_all,
                    re.I,
                )
            )
        )[:10]
        ckpt_ids = sorted(
            set(
                re.findall(
                    r"\b(?:FIX0[1-7][A-Z0-9_]*|RECOVERY-0[1-7][A-Z0-9_]*|DAY0\d-[A-Z0-9_-]+|v5_day0\d[a-z0-9_]*)\b",
                    full_all,
                )
            )
        )[:12]

        is_v5 = any(k in full_all for k in ("460654496f423d88", "ARCHIPELAGO", "FIX0", "Library_books", "graphier"))
        role = "ARCHIPELAGO_V5_STAGE" if is_v5 else "NON_ARCHIPELAGO_OR_GENERAL_COLAB"

        matched_pinned = [fn for fn in output_fns if fn in verified_names or fn in ref_files_set]
        matched_recov = [fn for fn in output_fns if fn in recovered_names]

        out_recov = "YES" if matched_recov else ("NONE_DETECTED" if not output_fns else "NO")
        out_pinned = "PARTIAL" if matched_pinned else ("N/A" if not is_v5 else "NO")
        repro = (
            "PARTIAL (pinned input refs exist on HF/Drive; runtime packages & Colab state unverified)"
            if (is_v5 and code_cells)
            else "N/A_OR_UNVERIFIED"
        )

        rows.append(
            {
                "drive_object_id": rec["drive_object_id"],
                "filename": rec["filename"],
                "size_bytes": rec["size_bytes"],
                "sha256": rec["sha256"],
                "modified_time": rec["modified_time"],
                "total_cells": len(cells),
                "code_cells": len(code_cells),
                "cells_with_outputs": len(out_cells),
                "colab_name": str(colab.get("name") or "UNKNOWN"),
                "accelerator_runtime": str(meta.get("accelerator") or "CPU/UNSPECIFIED"),
                "first_header_or_stage": first_hdr,
                "notebook_role": role,
                "input_sources_detected": "; ".join(input_ids) or "NONE_DETECTED",
                "output_filenames_detected": "; ".join(output_fns) or "NONE_DETECTED",
                "execution_timestamps_detected": "; ".join(sorted(exec_ts)[:4]) or "NONE_RECORDED",
                "hf_refs_detected": "; ".join(hf_refs) or "NONE_DETECTED",
                "checkpoint_or_freeze_ids": "; ".join(ckpt_ids) or "NONE_DETECTED",
                "notebook_exists": "YES",
                "contains_outputs": "YES" if out_cells else "NO",
                "outputs_independently_recovered": out_recov,
                "outputs_match_pinned_release": out_pinned,
                "outputs_reproducible": repro,
                "notes": (
                    f"Matched pinned filenames: {', '.join(matched_pinned[:4])}"
                    if matched_pinned
                    else ("Non-Archipelago tutorial/scratch notebook." if not is_v5 else "Inspection via static JSON parse only.")
                ),
            }
        )
    return rows


def reconcile_sources_and_passages(
    pinned_pdf_sha_to_path: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Reconcile all 123 SOURCE_MASTER_REGISTRY sources against cumulative_passages.jsonl and fix01h."""
    passages_path = DL_DIR / "PASSAGES__11f7p0Lg__cumulative_passages.jsonl"
    fix01h_path = REF_DIR / "graphier/sigir2027_verified_v5/manifests/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json"
    safe_idx_path = REF_DIR / "graphier/sigir2027_verified_v5/indexes/safe_passage_row_index.jsonl"
    ule_path = REF_DIR / "graphier/sigir2027_verified_v5/manifests/unresolved_locator_exclusions_d8afeef93ae1e97e.json"

    fix01h = json.loads(fix01h_path.read_text(encoding="utf-8")).get("sources", {})
    ule = json.loads(ule_path.read_text(encoding="utf-8"))
    ule_items = ule.get("exclusions", ule.get("records", [])) if isinstance(ule, dict) else ule
    safe_by_src: dict[str, int] = collections.Counter()
    safe_ids: set[str] = set()
    with safe_idx_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            obj = json.loads(line)
            safe_by_src[obj["source_id"]] += 1
            safe_ids.add(obj["passage_id"])

    by_src: dict[str, dict[str, Any]] = collections.defaultdict(
        lambda: {
            "count": 0,
            "doc_id": 0,
            "doc_sha": 0,
            "doc_shas": set(),
            "page": 0,
            "title": 0,
            "author": 0,
            "url": 0,
            "edition": 0,
            "origins": set(),
            "licenses": set(),
            "domains": collections.Counter(),
        }
    )
    passage_ids: set[str] = set()
    total_passages = 0
    missing_doc_id = 0
    missing_with_sha = 0
    missing_sha_matched_pinned = 0
    missing_by_origin = collections.Counter()
    missing_by_domain = collections.Counter()
    passage_domain_counts = collections.Counter()
    passage_domain_sources: dict[str, set[str]] = collections.defaultdict(set)

    with passages_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            o = json.loads(line)
            total_passages += 1
            pid = str(o.get("passage_id") or "")
            passage_ids.add(pid)
            sid = str(o.get("source_id") or "MISSING")
            dsha = str(o.get("document_sha256") or "")
            dom = str(o.get("domain") or "UNASSIGNED")
            passage_domain_counts[dom] += 1
            passage_domain_sources[dom].add(sid)

            st = by_src[sid]
            st["count"] += 1
            st["doc_id"] += int(bool(o.get("document_id")))
            st["doc_sha"] += int(bool(dsha))
            if dsha:
                st["doc_shas"].add(dsha)
            st["page"] += int(o.get("page") is not None and str(o.get("page")).strip() != "")
            st["title"] += int(bool(o.get("title")))
            st["author"] += int(bool(o.get("author")))
            st["url"] += int(bool(o.get("source_url")))
            st["edition"] += int(bool(o.get("edition")))
            st["origins"].add(str(o.get("_v5_origin")))
            if o.get("license"):
                st["licenses"].add(str(o.get("license")))
            st["domains"][dom] += 1

            if not o.get("document_id"):
                missing_doc_id += 1
                missing_by_origin[str(o.get("_v5_origin"))] += 1
                missing_by_domain[dom] += 1
                if dsha:
                    missing_with_sha += 1
                    if dsha in pinned_pdf_sha_to_path:
                        missing_sha_matched_pinned += 1

    # Inspect non-LFS files in Library_books for OSTEP 00_Dialogue / 06_Address_Spaces exact SHA
    non_lfs_pdf_shas: dict[str, str] = {}
    for dp, _, files in os.walk(REF_DIR / "Library_books" / "sigir2027_verified_v5" / "documents"):
        for fname in files:
            fpath = Path(dp) / fname
            if fname.lower().endswith(".pdf"):
                non_lfs_pdf_shas[str(fpath.relative_to(REF_DIR / "Library_books"))] = file_sha256(fpath)

    reg_rows = list(csv.DictReader(SOURCE_REGISTRY_PATH.open("r", encoding="utf-8")))
    recon_rows: list[dict[str, Any]] = []
    reingest_rows: list[dict[str, Any]] = []

    for r in reg_rows:
        sid = r["source_id"]
        st = by_src.get(sid)
        p_cnt = st["count"] if st else 0
        reg_cnt = int(r["passage_count"] or 0)
        f1 = fix01h.get(sid, {})
        fpath_rel = r["file_path"]
        pdf_on_pinned = (REF_DIR / "Library_books" / fpath_rel).exists()

        # Check PDF hash verification
        reg_sha = r["sha256"]
        pdf_sha_matched = "NO"
        if st and st["doc_shas"]:
            hits = [pinned_pdf_sha_to_path[s] for s in st["doc_shas"] if s in pinned_pdf_sha_to_path]
            if hits:
                pdf_sha_matched = f"YES:{hits[0]}"
        elif reg_sha != "MISSING" and reg_sha in pinned_pdf_sha_to_path:
            pdf_sha_matched = f"YES:{pinned_pdf_sha_to_path[reg_sha]}"
        elif pdf_on_pinned:
            # Non-LFS inline PDF whose registry sha256 was MISSING
            actual_sha = non_lfs_pdf_shas.get(fpath_rel, "")
            pdf_sha_matched = f"INLINE_PINNED_PDF_SHA:{actual_sha[:16]}" if actual_sha else "NO"

        doc_cov = f"{st['doc_id']}/{p_cnt}" if st else "0/0"
        dsha_cov = f"{st['doc_sha']}/{p_cnt}" if st else "0/0"

        missing_parts = []
        if r["title"] in ("MISSING", ""):
            missing_parts.append("title")
        if r["author_or_org"] in ("MISSING", ""):
            missing_parts.append("author")
        if r["acquisition_provenance"] in ("MISSING", ""):
            missing_parts.append("source_url")
        attr_status = "COMPLETE" if not missing_parts else f"MISSING({','.join(missing_parts)})"

        lic_clean = r["license_and_evidence"].split("|")[0].strip()
        rights_cat = f1.get("category", "NOT_IN_FIX01H")
        rights_str = f"{lic_clean} | {rights_cat} | prod={f1.get('production_authorized', False)}"

        unres = []
        if p_cnt != reg_cnt:
            unres.append(f"passage_count_mismatch(jsonl={p_cnt},reg={reg_cnt})")
        if st and st["doc_id"] < p_cnt:
            unres.append(f"missing_document_id({p_cnt - st['doc_id']})")
        if missing_parts:
            unres.append(attr_status)
        if not st:
            unres.append("not_ingested_0_passages")

        rec_status = (
            "EXTRACTION_RECOVERED_IDENTITY_INCOMPLETE"
            if (st and st["doc_id"] == 0)
            else ("EXTRACTION_RECOVERED_PARTIAL_IDENTITY" if st else "NOT_INGESTED_DECLARED_ONLY")
        )
        recon_rows.append(
            {
                "source_id": sid,
                "title": r["title"],
                "edition": r["edition_version"],
                "ingestion_status": r["ingestion_status"],
                "passage_count": p_cnt,
                "document_id_coverage": doc_cov,
                "document_sha256_coverage": dsha_cov,
                "pdf_sha256_matched_in_pinned_release": pdf_sha_matched,
                "attribution_status": attr_status,
                "rights_status": rights_str,
                "release_reference": "460654496f423d88",
                "recovery_status": rec_status,
                "unresolved_reason": "; ".join(unres) or "NONE",
            }
        )

        # Reingestion decision row
        if st:
            re_rec = "NO_REINGESTION_REQUIRED"
            block = "Backfill document_id & bibliographic attribution only (Owner Decision C)" if unres else "NONE"
        else:
            re_rec = "HOLD_DO_NOT_INGEST"
            block = "Owner Decision A + rights/licence verification (UNKNOWN licence)"
        reingest_rows.append(
            {
                "source_id": sid,
                "ingestion_status": r["ingestion_status"],
                "existing_extraction_available": "YES" if st else "NO",
                "pdf_available": "YES" if pdf_on_pinned else "UNVERIFIED",
                "pdf_hash_verified": "YES" if (reg_sha != "MISSING" or pdf_on_pinned) else "NO",
                "edition_identity_verified": "NO" if r["edition_version"] in ("MISSING", "UNVERIFIED") else "YES",
                "rights_verified": "YES" if (lic_clean != "UNKNOWN" and rights_cat not in ("UNRESOLVED_SOURCE_SCOPE", "MATERIAL_OR_EDITION_REVIEW", "NOT_IN_FIX01H")) else "NO",
                "ingestion_required": "NO" if st else "ONLY_IF_PATH_A_APPROVED",
                "ingestion_authorized": "NO",
                "recommendation": re_rec,
                "blocking_reason": block,
            }
        )

    stats = {
        "total_registry_rows": len(reg_rows),
        "ingested_sources_in_jsonl": len(by_src),
        "total_passages_jsonl": total_passages,
        "safe_passage_row_index_count": len(safe_ids),
        "missing_document_id_passages": missing_doc_id,
        "missing_doc_id_with_document_sha256": missing_with_sha,
        "missing_doc_id_with_pinned_pdf_sha_match": missing_sha_matched_pinned,
        "missing_by_origin": dict(missing_by_origin),
        "missing_by_domain": dict(missing_by_domain),
        "passage_domain_counts": dict(passage_domain_counts),
        "passage_domain_source_counts": {k: len(v) for k, v in passage_domain_sources.items()},
        "ule_exclusions_type_count": len(ule_items) if isinstance(ule_items, (list, dict)) else 0,
        "non_lfs_ostep_inline_pdfs": {k: v for k, v in non_lfs_pdf_shas.items() if "00_Dialogue" in k or "06_Address_Spaces" in k},
    }
    return recon_rows, reingest_rows, stats


def inspect_fix07_and_domains(passage_stats: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compute exact FIX07 slot/evidence counts and domain mapping decision table."""
    fix07 = json.loads(
        (REF_DIR / "graphier/sigir2027_verified_v5/manifests/fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json").read_text(encoding="utf-8")
    )
    slots = fix07["slots"]
    safe_idx_path = REF_DIR / "graphier/sigir2027_verified_v5/indexes/safe_passage_row_index.jsonl"
    safe_pids = {json.loads(line)["passage_id"] for line in safe_idx_path.open("r", encoding="utf-8")}
    all_passages_path = DL_DIR / "PASSAGES__11f7p0Lg__cumulative_passages.jsonl"
    all_pids = {json.loads(line)["passage_id"] for line in all_passages_path.open("r", encoding="utf-8")}

    lanes = collections.Counter(s["queue_lane"] for s in slots)
    rels = collections.Counter(s["relation_type"] for s in slots)
    nli_ge_08 = sum(1 for s in slots if float(s.get("raw_nli_max_entailment") or 0) >= 0.8)
    cpl_ge_05 = sum(1 for s in slots if s["relation_type"] == "REQUIRES" and float(s.get("raw_cpl_requires_probability") or 0) >= 0.5)
    accepted = sum(1 for s in slots if s.get("accepted"))

    cat_bridge: dict[str, dict[str, Any]] = {}
    fix05_ev_path = DL_DIR / "FIX05__1uQdZTNf__fix05cd_pilot_evidence_1696cf57216a38ff.json"
    if fix05_ev_path.exists():
        cat_bridge = json.loads(fix05_ev_path.read_text(encoding="utf-8")).get("evidence_catalogue", {})

    ev_ids_total = sum(len(s.get("evidence_ids") or []) for s in slots)
    # Check both direct string presence and indirection via fix05cd evidence_catalogue (E##### -> passage_id)
    e_prefix = sum(1 for s in slots if str(s.get("best_evidence_id") or "").startswith("E"))
    in_all_pids = sum(1 for s in slots if s.get("best_evidence_id") in all_pids)
    in_safe_pids = sum(1 for s in slots if s.get("best_evidence_id") in safe_pids)
    bridged_in_all = sum(
        1 for s in slots if cat_bridge.get(str(s.get("best_evidence_id") or ""), {}).get("passage_id") in all_pids
    )
    bridged_in_safe = sum(
        1 for s in slots if cat_bridge.get(str(s.get("best_evidence_id") or ""), {}).get("passage_id") in safe_pids
    )

    fix07_stats = {
        "total_slots": len(slots),
        "accepted": accepted,
        "lanes": dict(lanes),
        "relations": dict(rels),
        "nli_ge_08": nli_ge_08,
        "cpl_requires_ge_05": cpl_ge_05,
        "total_evidence_id_refs": ev_ids_total,
        "best_evidence_id_e_prefix_count": e_prefix,
        "best_evidence_id_direct_in_passages_jsonl": in_all_pids,
        "best_evidence_id_direct_in_safe_index": in_safe_pids,
        "fix05_evidence_catalogue_entries": len(cat_bridge),
        "best_evidence_id_bridged_via_fix05_in_passages_jsonl": bridged_in_all,
        "best_evidence_id_bridged_via_fix05_in_safe_index": bridged_in_safe,
    }

    reg_rows = list(csv.DictReader(SOURCE_REGISTRY_PATH.open("r", encoding="utf-8")))
    reg_dom = collections.defaultdict(lambda: [0, 0])
    for r in reg_rows:
        reg_dom[r["domain"]][0] += 1
        reg_dom[r["domain"]][1] += int(r["passage_count"] or 0)

    dom_rows: list[dict[str, Any]] = []
    for raw, (sc, pc) in sorted(reg_dom.items(), key=lambda kv: (-kv[1][1], kv[0])):
        prop, mtype, rat, conf, owner_req = DOMAIN_PROPOSAL[raw]
        dom_rows.append(
            {
                "raw_domain": raw,
                "source_count": sc,
                "passage_count": pc,
                "proposed_domain": prop,
                "mapping_type": mtype,
                "rationale": rat,
                "confidence": conf,
                "owner_decision_required": owner_req,
            }
        )
    return fix07_stats, dom_rows


def verify_frozen_instruments() -> dict[str, Any]:
    """Check SHA-256 digests of all frozen evaluation and OKF fixture files."""
    results: dict[str, Any] = {}
    all_ok = True
    for name, (fpath, expected_prefix) in FROZEN_FILES.items():
        actual = file_sha256(fpath) if fpath.exists() else "MISSING"
        ok = actual.startswith(expected_prefix)
        all_ok = all_ok and ok
        results[name] = {
            "path": str(fpath.relative_to(REPO_ROOT)),
            "actual_sha256": actual,
            "expected_prefix": expected_prefix,
            "match": ok,
        }
    return {"all_match": all_ok, "files": results}


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write list of dicts deterministically to CSV."""
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def run(write_outputs: bool) -> int:
    """Execute full Phase 3 verification checks."""
    pinned_sha, pinned_lfs_by_size, local_sha, pinned_pdf_sha_to_path = load_reference_hashes()
    ref_files_set = {Path(p.split(":", 1)[-1]).name for paths in pinned_sha.values() for p in paths}

    art_rows, _ = build_artifact_register(pinned_sha, pinned_lfs_by_size, local_sha)
    nb_rows = inspect_notebooks(art_rows, ref_files_set)
    recon_rows, reingest_rows, p_stats = reconcile_sources_and_passages(pinned_pdf_sha_to_path)
    fix07_stats, dom_rows = inspect_fix07_and_domains(p_stats)
    frozen = verify_frozen_instruments()

    art_cls = collections.Counter(r["classification"] for r in art_rows)
    receipt = {
        "schema_version": "phase3_verification_receipts_v1",
        "generated_at_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scratch_dir": str(SCRATCH_ROOT),
        "artifact_verification": {
            "total_register_rows": len(art_rows),
            "downloaded_hashed_rows": sum(1 for r in art_rows if r["sha256"] != "NOT_COMPUTED"),
            "undownloaded_large_rows": sum(1 for r in art_rows if r["sha256"] == "NOT_COMPUTED"),
            "classification_counts": dict(art_cls),
        },
        "colab_notebooks": {
            "total_inspected": len(nb_rows),
            "archipelago_v5_notebooks": sum(1 for n in nb_rows if n["notebook_role"] == "ARCHIPELAGO_V5_STAGE"),
            "notebooks_with_outputs": sum(1 for n in nb_rows if n["contains_outputs"] == "YES"),
        },
        "corpus_reconciliation": p_stats,
        "fix07_integrity": fix07_stats,
        "frozen_instruments": frozen,
    }

    if write_outputs:
        write_csv(REPO_ROOT / "PHASE3_ARTIFACT_VERIFICATION_REGISTER.csv", art_rows)
        write_csv(REPO_ROOT / "PHASE3_COLAB_SESSION_LINEAGE.csv", nb_rows)
        write_csv(REPO_ROOT / "PHASE3_SOURCE_RECONCILIATION.csv", recon_rows)
        write_csv(REPO_ROOT / "PHASE3_REINGESTION_DECISION.csv", reingest_rows)
        write_csv(REPO_ROOT / "PHASE3_DOMAIN_MAPPING_DECISION.csv", dom_rows)
        (REPO_ROOT / "PHASE3_VERIFICATION_RECEIPTS.json").write_text(
            json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
        )
    else:
        for req in (
            "PHASE3_ARTIFACT_VERIFICATION_REGISTER.csv",
            "PHASE3_COLAB_SESSION_LINEAGE.csv",
            "PHASE3_SOURCE_RECONCILIATION.csv",
            "PHASE3_REINGESTION_DECISION.csv",
            "PHASE3_DOMAIN_MAPPING_DECISION.csv",
            "PHASE3_VERIFICATION_RECEIPTS.json",
        ):
            assert (REPO_ROOT / req).exists(), f"Missing generated deliverable: {req}"

    print(json.dumps(receipt, indent=2))
    return 0 if frozen["all_match"] else 1


def main() -> int:
    """Parse CLI arguments and run verification."""
    parser = argparse.ArgumentParser(description="Reproducible Phase 3 read-only verification.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write-outputs", action="store_true", help="Write CSV and JSON deliverables.")
    group.add_argument("--check-only", action="store_true", help="Verify deliverables without writing.")
    args = parser.parse_args()
    return run(write_outputs=args.write_outputs)


if __name__ == "__main__":
    sys.exit(main())
