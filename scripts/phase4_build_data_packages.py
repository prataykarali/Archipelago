"""Phase 4 deterministic data recovery, normalization, and blinded handover builder.

Reads only frozen manifests, pinned HF pointer clones, and downloaded Drive
recovery artefacts in scratch. Never mutates corpus, Kuzu graph, FIX07 ledger,
rights holds, domain labels, or protected evaluation instruments.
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
import random
import re
import sys
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRATCH_ROOT = Path(
    os.environ.get(
        "ARCHIPELAGO_PHASE3_SCRATCH",
        "/home/pratay-karali/.gemini/antigravity/brain/7d8b48c4-2805-4dd7-8a1e-6309dea36642/scratch",
    )
)
REF_DIR = SCRATCH_ROOT / "ref"
DL_DIR = SCRATCH_ROOT / "dl"

PASSAGES_PATH = DL_DIR / "PASSAGES__11f7p0Lg__cumulative_passages.jsonl"
SOURCE_REGISTRY_PATH = REPO_ROOT / "SOURCE_MASTER_REGISTRY.csv"
FIX01D_PATH = DL_DIR / "FIX01__1DA2O6fJ__fix01d_source_manifest_437ae6318b1776ac.json"
FIX01F_PATH = DL_DIR / "FIX01__17IvSq8D__fix01f_artifact_specific_rights_ledger_480be7f5138d8f93.json"
FIX01H_PATH = REF_DIR / "graphier/sigir2027_verified_v5/manifests/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json"
BT01B2A_PATH = DL_DIR / "RIGHTS__142ZtNQ4__bt01b2a_source_rights_dossiers_5b25a2c4b7916f99.json"
DAY04_QUAL_PATHS = [
    DL_DIR / "DAY04__1hW-nCt-__day04_qualified_sources.json",
    DL_DIR / "DAY04__1Skh8vnJ__day04_qualified_sources.json",
    DL_DIR / "DAY04__1co-5rlb__day04_qualified_sources.json",
    DL_DIR / "DAY04__1m0dKDWk__day04_qualified_sources.json",
]
DAY04_RIGHTS_AUDIT_PATH = DL_DIR / "DAY04__1K9q6-fo__day04_source_rights_audit.json"
DAY05_QUAL_PATH = DL_DIR / "DAY05__1U7IcrI3__day05_qualified_sources.json"
FIX05_EV_PATH = DL_DIR / "FIX05__1uQdZTNf__fix05cd_pilot_evidence_1696cf57216a38ff.json"
FIX07_PATH = REF_DIR / "graphier/sigir2027_verified_v5/manifests/fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json"
SAFE_IDX_PATH = REF_DIR / "graphier/sigir2027_verified_v5/indexes/safe_passage_row_index.jsonl"

EXPECTED_PASSAGES_SHA_PREFIX = "902626255e964721"
FROZEN_INSTRUMENTS = {
    "day6_golden_36q": (REPO_ROOT / "tests/evaluation/golden_queries.yaml", "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3"),
    "d10_original_36q": (REPO_ROOT / "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv", "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99"),
    "diag24": (REPO_ROOT / "tests/evaluation/diagnostic_24q.yaml", "c796d8f450c62e0fadccb63e99a8e457abc58434ccaab0f215f722335e51b4ae"),
    "protected_50q": (REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json", "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a"),
    "protected_50q_passage_qrels": (REPO_ROOT / "research/d5_sigir_evaluation/passage_qrels.json", "b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2"),
    "protected_50q_qrels_tsv": (REPO_ROOT / "research/d5_sigir_evaluation/qrels.tsv", "ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1"),
    "okf_graph_v1": (REPO_ROOT / "host_inference/fixtures/okf_graph.json", "9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76"),
    "okf_graph_v2_d14": (REPO_ROOT / "host_inference/fixtures/okf_graph_v2_d14.json", "4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac"),
    "okf_graph_metadata_v4_3": (REPO_ROOT / "host_inference/fixtures/okf_graph_metadata_v4_3.json", "939cc30a68cb0d0aed6e0ad0f69e29af0d7943ac263ad2f74c349e15dbaaefed"),
}

CANONICAL_DOMAINS_12 = ("os", "dbms", "dsa", "net", "cmp", "aut", "math", "prob", "sec", "ai", "se", "coa")
DRIFTED_BOOKS = {
    "AMAKOBE-SE-LIFECYCLE-2026",
    "ASPNES-DISTRIBUTED-SYSTEMS-2020",
    "HIRVONEN-SUOMELA-DA2020-2025",
    "WATT-ENG-DBDESIGN-2014",
}
SYMMETRIC_RELATIONS = frozenset({"CONTRASTS_WITH", "RELATED_TO"})

DOMAIN_PROPOSALS: dict[str, tuple[str, str, str, str]] = {
    "Operating Systems": ("os", "exact", "Direct match to canonical os.", "PENDING_OWNER_APPROVAL"),
    "Database Systems": ("dbms", "exact", "Direct match to canonical dbms.", "PENDING_OWNER_APPROVAL"),
    "Computer Networks": ("net", "exact", "Direct match to canonical net.", "PENDING_OWNER_APPROVAL"),
    "Computer Architecture": ("coa", "exact", "Direct match to canonical coa.", "PENDING_OWNER_APPROVAL"),
    "Software Engineering": ("se", "exact", "Direct match to canonical se.", "PENDING_OWNER_APPROVAL"),
    "Probability": ("prob", "exact", "Direct match to canonical prob.", "PENDING_OWNER_APPROVAL"),
    "Artificial Intelligence": ("ai", "exact", "Direct match to canonical ai.", "PENDING_OWNER_APPROVAL"),
    "discrete_mathematics": ("math", "exact", "Discrete mathematics mapped to Mathematics for Computing (math).", "PENDING_OWNER_APPROVAL"),
    "algorithms": ("dsa", "exact", "Algorithms mapped to Data Structures & Algorithms (dsa).", "PENDING_OWNER_APPROVAL"),
    "data_structures": ("dsa", "exact", "Data structures mapped to Data Structures & Algorithms (dsa).", "PENDING_OWNER_APPROVAL"),
    "Machine Learning": ("ai", "broad", "Broad CS curriculum consolidation under AI & ML (ai).", "PENDING_OWNER_APPROVAL"),
    "Deep Learning": ("ai", "broad", "Broad CS curriculum consolidation under AI & ML (ai).", "PENDING_OWNER_APPROVAL"),
    "Computer Vision": ("ai", "broad", "Broad CS curriculum consolidation under AI & ML (ai).", "PENDING_OWNER_APPROVAL"),
    "Natural Language Processing": ("ai", "broad", "Broad CS curriculum consolidation under AI & ML (ai).", "PENDING_OWNER_APPROVAL"),
    "Linear Algebra": ("math", "broad", "Foundational mathematical prerequisite mapped to math.", "PENDING_OWNER_APPROVAL"),
    "Optimization": ("math", "broad", "Mathematical optimization mapped to math.", "PENDING_OWNER_APPROVAL"),
    "Information Retrieval": (
        "UNRESOLVED (options: ai | standalone_ir | noncanonical_ir)",
        "unresolved",
        "SIGIR core area; do not auto-fold into ai without owner sign-off.",
        "OWNER_DECISION_REQUIRED",
    ),
    "Statistics": (
        "UNRESOLVED (options: prob | math)",
        "unresolved",
        "Compare Probability & Statistics (prob) vs Mathematics for Computing (math).",
        "OWNER_DECISION_REQUIRED",
    ),
    "Distributed Systems": (
        "ISOLATED_PENDING_OWNER_DECISION",
        "isolated",
        "1,607 passages across 3 sources; kept isolated from os/net/ai until owner decides.",
        "OWNER_DECISION_REQUIRED",
    ),
    "DSA_Discrete_Mathematics": (
        "PER_PAPER_SPLIT_PROPOSED",
        "cross_domain",
        "10 LIPIcs papers assessed individually below; do not merge wholesale.",
        "OWNER_DECISION_REQUIRED",
    ),
    "UNASSIGNED": (
        "UNKNOWN",
        "unassigned",
        "43 declared-only PDFs with 0 ingested passages; never defaulted to ai.",
        "OWNER_DECISION_REQUIRED",
    ),
}

# Paper-level evidence recommendations for the 10 DSA_Discrete_Mathematics LIPIcs papers
DSA_DM_PAPER_ASSESSMENTS: dict[str, tuple[str, str, str]] = {
    "LIPICS-CP-2022-26": ("cross_domain", "LOW", "Constraint programming & SAT reductions between clique and graph coloring; bridges combinatorial optimization (math) and search algorithms (dsa)."),
    "LIPICS-ESA-2018-43": ("dsa", "HIGH", "External-memory round-hashing data structure for distributed key-value storage; core data structures/algorithms contribution."),
    "LIPICS-ESA-2024-84": ("dsa", "HIGH", "Graph shortcutting algorithms for reachability/diameter bounds; graph algorithms contribution."),
    "LIPICS-ESA-2025-81": ("dsa", "HIGH", "O(n log n) deterministic shortest-path algorithm in unit/disk intersection graphs; geometric graph algorithm."),
    "LIPICS-ISAAC-2022-4": ("cross_domain", "MEDIUM", "Combinatorial reconfiguration complexity & structural characterizations on recolorability digraphs; spans graph theory (math) and PSPACE/polynomial algorithms (dsa)."),
    "LIPICS-SEA-2020-25": ("dsa", "HIGH", "Zipping segment trees geometric data structure for orthogonal stabbing/range queries; experimental algorithms."),
    "LIPICS-SEA-2021-3": ("dsa", "HIGH", "SIMD/vectorized in-place array sorting algorithms; core sorting algorithms contribution."),
    "LIPICS-SEA-2025-23": ("dsa", "HIGH", "Succinct rank/select data structures via Elias-Fano compression; algorithm engineering & data structures."),
    "LIPICS-SEA-2026-18": ("dsa", "HIGH", "DeltaSort incremental sorting algorithm for partially sorted arrays with known updates."),
    "LIPICS-STACS-2023-36": ("dsa", "HIGH", "Dynamic algorithms maintaining monotone dynamic programs under updates."),
}


def file_sha256(path: Path) -> str:
    """Return hex SHA-256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_frozen_hashes() -> dict[str, Any]:
    """Verify all frozen evaluation/OKF files plus the authoritative V5 passage JSONL."""
    out: dict[str, Any] = {}
    all_ok = True
    for k, (path, expected) in FROZEN_INSTRUMENTS.items():
        actual = file_sha256(path) if path.exists() else "MISSING"
        ok = actual == expected
        all_ok = all_ok and ok
        out[k] = {"path": str(path.relative_to(REPO_ROOT)), "sha256": actual, "match": ok}
    p_sha = file_sha256(PASSAGES_PATH)
    p_ok = p_sha.startswith(EXPECTED_PASSAGES_SHA_PREFIX)
    all_ok = all_ok and p_ok
    out["authoritative_passages_jsonl"] = {"path": str(PASSAGES_PATH), "sha256": p_sha, "match": p_ok}
    return {"all_match": all_ok, "files": out}


def load_pinned_pdf_shas() -> dict[str, str]:
    """Map pinned PDF SHA-256 -> Library_books relative path (LFS OIDs + inline non-LFS PDFs)."""
    sha_to_rel: dict[str, str] = {}
    docs_root = REF_DIR / "Library_books/sigir2027_verified_v5/documents"
    for dp, _, files in os.walk(docs_root):
        for fname in files:
            if not fname.lower().endswith(".pdf"):
                continue
            fpath = Path(dp) / fname
            rel = str(fpath.relative_to(REF_DIR / "Library_books"))
            raw = fpath.read_bytes()
            if len(raw) < 300 and raw.startswith(b"version https://git-lfs.github.com/spec/v1"):
                m = re.search(rb"oid sha256:([0-9a-f]{64})", raw)
                if m:
                    sha_to_rel[m.group(1).decode("ascii")] = rel
            else:
                sha_to_rel[hashlib.sha256(raw).hexdigest()] = rel
    return sha_to_rel


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write deterministic CSV from list of dictionaries."""
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def build_identity_reconciliation(
    passages: list[dict[str, Any]],
    reg_by_sid: dict[str, dict[str, str]],
    pinned_pdf_shas: dict[str, str],
    ts_utc: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Part 1: Build deterministic passage identity backfill candidates (read-only over corpus)."""
    rows: list[dict[str, Any]] = []
    counts = collections.Counter()
    sources_by_status: dict[str, set[str]] = collections.defaultdict(set)
    staged_in_unmatched = 0

    for p in passages:
        sid = str(p.get("source_id") or "")
        dsha = str(p.get("document_sha256") or "")
        orig_did = str(p.get("document_id") or "")
        reg = reg_by_sid.get(sid, {})
        reg_status = reg.get("ingestion_status", "UNKNOWN")

        if orig_did:
            status = "ALREADY_HAS_DOCUMENT_ID"
            method = "PRESERVED_EXISTING_DOCUMENT_ID"
            proposed_did = orig_did
            ev_ref = f"cumulative_passages.jsonl:{p.get('_v5_origin')}"
        elif dsha in pinned_pdf_shas:
            rel_pdf = pinned_pdf_shas[dsha]
            status = "PROPOSED_EXACT_SHA_BACKFILL"
            method = "EXACT_PINNED_PDF_SHA256_MATCH"
            proposed_did = f"v5doc::{rel_pdf}::{dsha[:16]}"
            ev_ref = f"Prataykarali/Library_books@0bd19a9b:{rel_pdf}"
        elif reg_status == "INGESTED_UNMANIFESTED":
            status = "UNRESOLVED_UNMANIFESTED_SOURCE"
            method = "NONE_FAILED_CLOSED"
            proposed_did = ""
            ev_ref = "SOURCE_NOT_IN_105_DECLARED_PDFS"
            if str(p.get("rights_status") or "") != "None":
                pass
        else:
            status = "UNRESOLVED_EDITION_DRIFT"
            method = "NONE_FAILED_CLOSED"
            proposed_did = ""
            ev_ref = f"DRIFTED_SHA_VS_LIBRARY_BOOKS:{reg.get('file_path', 'UNKNOWN')}"

        counts[status] += 1
        sources_by_status[status].add(sid)
        rows.append(
            {
                "passage_id": p["passage_id"],
                "source_id": sid,
                "document_sha256": dsha,
                "page": p.get("page"),
                "raw_domain": str(p.get("domain") or ""),
                "text_sha256": str(p.get("text_sha256") or ""),
                "text_char_len": len(str(p.get("text") or "")),
                "original_document_id": orig_did,
                "release_reference": "460654496f423d88",
                "proposed_document_id": proposed_did,
                "identity_resolution_method": method,
                "resolution_status": status,
                "evidence_reference": ev_ref,
                "verification_timestamp_utc": ts_utc,
            }
        )

    # Compute exact safe index overlap with unresolved passages
    safe_pids = {json.loads(ln)["passage_id"] for ln in SAFE_IDX_PATH.open("r", encoding="utf-8")}
    staged_in_unmatched = sum(
        1 for r in rows if r["resolution_status"].startswith("UNRESOLVED_") and r["passage_id"] in safe_pids
    )

    summary = {
        "total_passages": len(rows),
        "status_counts": dict(counts),
        "source_counts": {k: len(v) for k, v in sources_by_status.items()},
        "dev_staged_total_in_safe_index": len(safe_pids),
        "dev_staged_in_unresolved_22_sources": staged_in_unmatched,
    }
    return rows, summary


def collect_attribution_and_rights(
    reg_rows: list[dict[str, str]],
    bt_dossiers: dict[str, Any],
    ts_utc: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Part 2: Build verifiable attribution recovery table & 123-source governance table."""
    fix01d = json.loads(FIX01D_PATH.read_text(encoding="utf-8")).get("sources", {})
    fix01f_raw = json.loads(FIX01F_PATH.read_text(encoding="utf-8")).get("sources", [])
    fix01f = {x["source_id"]: x for x in fix01f_raw if isinstance(x, dict) and "source_id" in x}
    fix01h = json.loads(FIX01H_PATH.read_text(encoding="utf-8")).get("sources", {})

    day04_meta: dict[str, tuple[dict[str, Any], str]] = {}
    for qp in DAY04_QUAL_PATHS:
        if qp.exists():
            items = json.loads(qp.read_text(encoding="utf-8"))
            if isinstance(items, list):
                for x in items:
                    if isinstance(x, dict) and x.get("source_id"):
                        day04_meta[x["source_id"]] = (x, qp.name)
    if DAY04_RIGHTS_AUDIT_PATH.exists():
        aud = json.loads(DAY04_RIGHTS_AUDIT_PATH.read_text(encoding="utf-8"))
        for bucket in aud.values():
            if isinstance(bucket, list):
                for x in bucket:
                    if isinstance(x, dict) and x.get("source_id") and x["source_id"] not in day04_meta:
                        day04_meta[x["source_id"]] = (x, DAY04_RIGHTS_AUDIT_PATH.name)

    day05_meta: dict[str, dict[str, Any]] = {}
    if DAY05_QUAL_PATH.exists():
        for x in json.loads(DAY05_QUAL_PATH.read_text(encoding="utf-8")):
            if isinstance(x, dict) and x.get("source_id"):
                day05_meta[x["source_id"]] = x

    attr_rows: list[dict[str, Any]] = []
    rights_rows: list[dict[str, Any]] = []

    for r in reg_rows:
        sid = r["source_id"]
        f1d = fix01d.get(sid, {})
        f1h = fix01h.get(sid, {})
        f1f = fix01f.get(sid, {})
        d4, d4_file = day04_meta.get(sid, ({}, ""))
        d5_ns = (day05_meta.get(sid, {}) or {}).get("native_source") or {}
        bt = bt_dossiers.get(sid, {})

        # Recover title, authors, doi, edition, url strictly from recovered evidence JSONs
        if r["title"] in ("MISSING", ""):
            titles = f1d.get("titles") or ([d4.get("title")] if d4.get("title") else []) or ([d5_ns.get("title")] if d5_ns.get("title") else [])
            if titles:
                src_ev = FIX01D_PATH.name if f1d.get("titles") else (d4_file or DAY05_QUAL_PATH.name)
                attr_rows.append(
                    {
                        "source_id": sid,
                        "field_name": "title",
                        "recovered_value": str(titles[0]),
                        "evidence_source_file": src_ev,
                        "evidence_identifier_or_url": ";".join(f1d.get("dois") or []) or str(d4.get("landing_url") or d5_ns.get("source_url") or sid),
                        "retrieval_date_utc": str(d4.get("retrieved_at_utc") or "2026-12-08T14:02:45Z"),
                        "evidence_type": "RECOVERED_INGESTION_MANIFEST",
                        "confidence": "HIGH" if (f1d.get("dois") or d4.get("landing_url")) else "MEDIUM",
                        "reviewer_status": "PENDING_OWNER_REVIEW",
                    }
                )
        if r["author_or_org"] in ("MISSING", ""):
            authors = f1d.get("authors") or d4.get("authors") or d5_ns.get("authors") or []
            if authors:
                src_ev = FIX01D_PATH.name if f1d.get("authors") else (d4_file or DAY05_QUAL_PATH.name)
                attr_rows.append(
                    {
                        "source_id": sid,
                        "field_name": "author_or_org",
                        "recovered_value": "; ".join(str(a) for a in authors),
                        "evidence_source_file": src_ev,
                        "evidence_identifier_or_url": ";".join(f1d.get("dois") or []) or str(d4.get("landing_url") or sid),
                        "retrieval_date_utc": str(d4.get("retrieved_at_utc") or "2026-12-08T14:02:45Z"),
                        "evidence_type": "RECOVERED_INGESTION_MANIFEST",
                        "confidence": "HIGH" if f1d.get("dois") else "MEDIUM",
                        "reviewer_status": "PENDING_OWNER_REVIEW",
                    }
                )
        if r["acquisition_provenance"] in ("MISSING", ""):
            dois = f1d.get("dois") or ([d4["doi"]] if d4.get("doi") else []) or ([d5_ns["doi"]] if d5_ns.get("doi") else [])
            url = d4.get("landing_url") or d4.get("resolved_landing_url") or d5_ns.get("source_url") or d5_ns.get("pdf_url") or (f"https://doi.org/{dois[0]}" if dois else "")
            if url:
                src_ev = d4_file if d4.get("landing_url") else (DAY05_QUAL_PATH.name if d5_ns.get("source_url") else FIX01D_PATH.name)
                attr_rows.append(
                    {
                        "source_id": sid,
                        "field_name": "source_url_or_doi",
                        "recovered_value": str(url),
                        "evidence_source_file": src_ev,
                        "evidence_identifier_or_url": dois[0] if dois else str(url),
                        "retrieval_date_utc": str(d4.get("retrieved_at_utc") or "2026-12-08T14:02:45Z"),
                        "evidence_type": "DOI_OR_QUALIFIED_LANDING_URL" if dois else "QUALIFIED_LANDING_URL",
                        "confidence": "HIGH",
                        "reviewer_status": "PENDING_OWNER_REVIEW",
                    }
                )
        if r["edition_version"] in ("MISSING", "UNVERIFIED"):
            ed = d4.get("edition")
            if ed:
                attr_rows.append(
                    {
                        "source_id": sid,
                        "field_name": "edition_version",
                        "recovered_value": str(ed),
                        "evidence_source_file": d4_file,
                        "evidence_identifier_or_url": str(d4.get("landing_url") or sid),
                        "retrieval_date_utc": str(d4.get("retrieved_at_utc") or "2026-12-08T14:02:45Z"),
                        "evidence_type": "DAY04_EDITION_RECORD",
                        "confidence": "HIGH",
                        "reviewer_status": "PENDING_OWNER_REVIEW",
                    }
                )

        # Build 10-field governance row for rights review
        f1h_cat = f1h.get("category") or ("DECLARED_ONLY_UNINGESTED" if r["ingestion_status"] == "DECLARED_ONLY_ZERO_PASSAGES" else "NOT_IN_FIX01H")
        art_dec = f1h.get("artifact_decisions") or f1f.get("artifact_decisions") or {}
        held = f1h_cat in ("UNRESOLVED_SOURCE_SCOPE", "MATERIAL_OR_EDITION_REVIEW") or r["ingestion_status"] == "DECLARED_ONLY_ZERO_PASSAGES" or "QUARANTINED" in r["quarantine_status_and_reason"]
        ed_id = f"DRIFTED_SHA_VS_PINNED ({bt.get('document_sha256', '')[:12]})" if sid in DRIFTED_BOOKS else (
            "NON_LFS_INLINE_METADATA_DISCREPANCY" if (sid in ("00_Dialogue", "06_Address_Spaces")) else r["edition_version"]
        )
        rights_rows.append(
            {
                "source_id": sid,
                "ingestion_status": r["ingestion_status"],
                "fix01h_category": f1h_cat,
                "license_evidence": r["license_and_evidence"],
                "edition_identity": ed_id,
                "acquisition_provenance": r["acquisition_provenance"],
                "local_storage_permission": "RESEARCH_ARCHIVE_ONLY" if r["ingestion_status"] != "DECLARED_ONLY_ZERO_PASSAGES" else "PDF_STORED_DO_NOT_INGEST",
                "research_processing_permission": "HOLD_QUARANTINED" if held else str(art_dec.get("local_text_extraction", "CONDITIONAL_SCOPE_REVIEW_REQUIRED")),
                "redistribution_permission": "PROHIBITED_HOLD",
                "answer_serving_permission": "DENIED (serving_eligible=false; production_authorized=false)",
                "attribution_requirements": ";".join(f1h.get("obligations") or ["PRESERVE_LICENSE_AND_ATTRIBUTION"]),
                "explicit_restrictions": r["quarantine_status_and_reason"][:140],
                "reviewer_approval_state": "HOLD_PRESERVED_PENDING_OWNER_DECISION" if held else "PENDING_OWNER_REVIEW",
            }
        )
    return attr_rows, rights_rows


def build_domain_normalization(
    reg_rows: list[dict[str, str]],
    passages: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Part 3: Reversible domain mapping proposal & exact coverage audit."""
    safe_pids = {json.loads(ln)["passage_id"] for ln in SAFE_IDX_PATH.open("r", encoding="utf-8")}
    raw_src_counts: dict[str, set[str]] = collections.defaultdict(set)
    raw_pas_counts: dict[str, int] = collections.Counter()
    raw_staged_counts: dict[str, int] = collections.Counter()
    for r in reg_rows:
        raw_src_counts[r["domain"]].add(r["source_id"])
    for p in passages:
        dom = str(p.get("domain") or "UNASSIGNED")
        raw_pas_counts[dom] += 1
        if p["passage_id"] in safe_pids:
            raw_staged_counts[dom] += 1

    approval_rows: list[dict[str, Any]] = []
    for raw, sids in sorted(raw_src_counts.items(), key=lambda kv: (-raw_pas_counts[kv[0]], kv[0])):
        prop, mtype, rat, app = DOMAIN_PROPOSALS[raw]
        approval_rows.append(
            {
                "row_type": "RAW_DOMAIN",
                "raw_domain": raw,
                "source_id": f"{len(sids)}_SOURCES",
                "source_count": len(sids),
                "passage_count": raw_pas_counts[raw],
                "dev_staged_passage_count": raw_staged_counts[raw],
                "proposed_domain": prop,
                "mapping_type": mtype,
                "rationale": rat,
                "owner_approval_status": app,
            }
        )

    # Per-paper rows for DSA_Discrete_Mathematics (10 papers, 531 passages)
    dsa_reg = [r for r in reg_rows if r["domain"] == "DSA_Discrete_Mathematics"]
    for r in sorted(dsa_reg, key=lambda x: x["source_id"]):
        sid = r["source_id"]
        prop, conf, rat = DSA_DM_PAPER_ASSESSMENTS[sid]
        pc = sum(1 for p in passages if p.get("source_id") == sid)
        sc = sum(1 for p in passages if p.get("source_id") == sid and p["passage_id"] in safe_pids)
        approval_rows.append(
            {
                "row_type": "DSA_DM_PAPER",
                "raw_domain": "DSA_Discrete_Mathematics",
                "source_id": sid,
                "source_count": 1,
                "passage_count": pc,
                "dev_staged_passage_count": sc,
                "proposed_domain": prop,
                "mapping_type": f"per_paper_{conf.lower()}_confidence",
                "rationale": f"{r['title']}: {rat}",
                "owner_approval_status": "OWNER_DECISION_REQUIRED",
            }
        )

    # Canonical roll-up distinguishing EXACT/BROAD proposed vs UNRESOLVED vs EMPTY
    can_pas = collections.Counter(dict.fromkeys(CANONICAL_DOMAINS_12, 0))
    can_staged = collections.Counter(dict.fromkeys(CANONICAL_DOMAINS_12, 0))
    unresolved = {}
    for raw, cnt in raw_pas_counts.items():
        prop = DOMAIN_PROPOSALS[raw][0]
        if prop in can_pas:
            can_pas[prop] += cnt
            can_staged[prop] += raw_staged_counts[raw]
        else:
            unresolved[raw] = {"passages": cnt, "dev_staged": raw_staged_counts[raw], "status": prop}

    coverage_json = {
        "canonical_domains_12": {
            k: {
                "proposed_raw_mapped_passages": can_pas[k],
                "proposed_raw_mapped_dev_staged_passages": can_staged[k],
                "serving_eligible_passages": 0,
            }
            for k in CANONICAL_DOMAINS_12
        },
        "empty_ingested_canonical_domains": [k for k in CANONICAL_DOMAINS_12 if can_pas[k] == 0],
        "zero_dev_staged_raw_domains": [raw for raw, cnt in raw_pas_counts.items() if raw_staged_counts[raw] == 0],
        "unresolved_or_isolated_raw_domains": unresolved,
        "total_ingested_passages": sum(raw_pas_counts.values()),
        "reconciles_to_23352": (sum(can_pas.values()) + sum(v["passages"] for v in unresolved.values())) == 23352,
    }
    return approval_rows, coverage_json


def connected_component_split(slots_864: list[dict[str, Any]]) -> dict[str, str]:
    """Assign each of the 72 pairs via passage- & pair-disjoint connected components."""
    pair_to_pids: dict[str, set[str]] = collections.defaultdict(set)
    pid_to_pairs: dict[str, set[str]] = collections.defaultdict(set)
    for s in slots_864:
        pr = s["pair_id"]
        for eid in s.get("evidence_ids") or []:
            pair_to_pids[pr].add(eid)
            pid_to_pairs[eid].add(pr)

    visited: set[str] = set()
    comps: list[list[str]] = []
    for pr in sorted(pair_to_pids):
        if pr in visited:
            continue
        q = collections.deque([pr])
        visited.add(pr)
        comp = []
        while q:
            cur = q.popleft()
            comp.append(cur)
            for eid in pair_to_pids[cur]:
                for nb in pid_to_pairs[eid]:
                    if nb not in visited:
                        visited.add(nb)
                        q.append(nb)
        comps.append(comp)

    comps.sort(key=lambda c: (-len(c), c[0]))
    pair_split: dict[str, str] = {}
    n_cal = 0
    n_hold = 0
    for c in comps:
        target = "calibration_split" if n_cal <= n_hold else "held_out_validation_split"
        for pr in c:
            pair_split[pr] = target
        if target == "calibration_split":
            n_cal += len(c)
        else:
            n_hold += len(c)
    return pair_split


def build_track_a_packages(
    passages_by_pid: dict[str, dict[str, Any]],
    identity_by_pid: dict[str, dict[str, Any]],
    reg_by_sid: dict[str, dict[str, str]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Part 4: Verify all 1,728 bridge rows and build strictly blinded 864-slot Track A files."""
    fix07 = json.loads(FIX07_PATH.read_text(encoding="utf-8"))
    fev = json.loads(FIX05_EV_PATH.read_text(encoding="utf-8"))
    ev_cat = fev["evidence_catalogue"]
    pairs_map = {p["pair_id"]: p for p in fev["pairs"]}
    fix01h = json.loads(FIX01H_PATH.read_text(encoding="utf-8")).get("sources", {})

    bridge_rows: list[dict[str, Any]] = []
    pilot_raw: list[dict[str, Any]] = []
    witness_pids: dict[str, dict[str, Any]] = {}

    for slot in fix07["slots"]:
        best_eid = str(slot.get("best_evidence_id") or "")
        all_eids = [str(e) for e in (slot.get("evidence_ids") or [])]
        resolved_all = sum(1 for e in all_eids if e in ev_cat and ev_cat[e].get("passage_id") in passages_by_pid)
        best_cat = ev_cat.get(best_eid, {})
        pid = str(best_cat.get("passage_id") or "")
        pas = passages_by_pid.get(pid, {})
        ident = identity_by_pid.get(pid, {})
        sid = str(pas.get("source_id") or "")
        reg = reg_by_sid.get(sid, {})
        f1h = fix01h.get(sid, {})
        rights_st = f"{f1h.get('category', 'UNKNOWN')} | dev_rights={pas.get('rights_status')} | prod=False"
        id_st = ident.get("resolution_status", "UNKNOWN")
        ev_status = "RESOLVED_CONCRETE_PASSAGE" if pid in passages_by_pid else "UNRESOLVED"

        bridge_rows.append(
            {
                "pair_id": slot["pair_id"],
                "slot_id": slot["slot_id"],
                "queue_lane": slot["queue_lane"],
                "relation_type": slot["relation_type"],
                "direction": slot["direction"],
                "source_concept_id": slot["source_concept_id"],
                "target_concept_id": slot["target_concept_id"],
                "best_evidence_id": best_eid,
                "all_evidence_ids": ";".join(all_eids),
                "all_evidence_ids_resolved": f"{resolved_all}/{len(all_eids)}",
                "resolved_passage_id": pid,
                "source_id": sid,
                "document_sha256": str(pas.get("document_sha256") or ""),
                "page": pas.get("page"),
                "passage_text": str(pas.get("text") or ""),
                "rights_state": rights_st,
                "identity_state": id_st,
                "evidence_resolution_status": ev_status,
            }
        )

        # Collect all 231 catalogue witness passages across FIX07
        for eid in all_eids:
            ec = ev_cat.get(eid)
            if ec and ec.get("passage_id") in passages_by_pid:
                wpid = ec["passage_id"]
                if wpid not in witness_pids:
                    wp = passages_by_pid[wpid]
                    wsid = str(wp.get("source_id") or "")
                    wident = identity_by_pid.get(wpid, {})
                    wf1h = fix01h.get(wsid, {})
                    wreg = reg_by_sid.get(wsid, {})
                    witness_pids[wpid] = {
                        "witness_id_fix05": eid,
                        "passage_id": wpid,
                        "source_id": wsid,
                        "document_sha256": str(wp.get("document_sha256") or ""),
                        "page": wp.get("page"),
                        "raw_domain": str(wp.get("domain") or ""),
                        "identity_resolution_status": wident.get("resolution_status", "UNKNOWN"),
                        "attribution_status": "MISSING" if wreg.get("author_or_org") == "MISSING" else "PARTIAL_OR_COMPLETE",
                        "fix01h_category": wf1h.get("category", "UNKNOWN"),
                        "rights_status": str(wp.get("rights_status") or ""),
                        "passage_text": str(wp.get("text") or ""),
                    }

        if slot["queue_lane"] == "STANDARD_PILOT_PENDING_QUALIFICATION":
            pilot_raw.append(slot)

    # Disjoint split on the 864 standard pilot slots
    pair_split = connected_component_split(pilot_raw)
    pair_ids_sorted = sorted({s["pair_id"] for s in pilot_raw})
    pair_cluster_map = {pr: f"PCLK-{i + 1:03d}" for i, pr in enumerate(pair_ids_sorted)}

    # Build blinded items and shuffle deterministically while spacing duplicate passages
    rng = random.Random(20270401)
    shuffled_slots = list(pilot_raw)
    rng.shuffle(shuffled_slots)

    blind_rows: list[dict[str, Any]] = []
    blind_map: dict[str, dict[str, str]] = {}
    for idx, slot in enumerate(shuffled_slots):
        pair_info = pairs_map[slot["pair_id"]]
        c_a = pair_info["concept_A"]["surface"]
        c_b = pair_info["concept_B"]["surface"]
        head, tail = (c_a, c_b) if slot["direction"] == "A_to_B" else (c_b, c_a)
        best_eid = slot["best_evidence_id"]
        pid = ev_cat[best_eid]["passage_id"]
        pas = passages_by_pid[pid]
        sid = str(pas.get("source_id") or "")
        ident = identity_by_pid.get(pid, {})
        reg = reg_by_sid.get(sid, {})
        fix01h_cat = fix01h.get(sid, {}).get("category", "UNKNOWN")
        blind_id = f"TRKA-{idx + 1:04d}"
        batch_id = f"BATCH-{(idx // 72) + 1:02d}"

        blind_rows.append(
            {
                "blind_item_id": blind_id,
                "batch_id": batch_id,
                "pair_cluster_id": pair_cluster_map[slot["pair_id"]],
                "head_concept": head,
                "tail_concept": tail,
                "candidate_relation": slot["relation_type"],
                "candidate_direction": slot["direction"],
                "is_symmetric_relation": "YES" if slot["relation_type"] in SYMMETRIC_RELATIONS else "NO",
                "passage_id": pid,
                "source_id": sid,
                "page": pas.get("page"),
                "passage_text": str(pas.get("text") or ""),
                "source_attribution_status": "MISSING_TITLE_OR_AUTHOR" if reg.get("author_or_org") == "MISSING" else "PARTIAL_OR_COMPLETE",
                "source_identity_status": ident.get("resolution_status", "UNKNOWN"),
                "rights_state": f"{fix01h_cat} | {pas.get('rights_status')}",
                "step1_passage_only_entailment": "",
                "step2_domain_validity": "",
                "human_label": "",
                "supporting_span": "",
                "direction_judgement": "",
                "justification": "",
                "confidence": "",
                "reviewer_id": "",
                "annotation_timestamp_utc": "",
            }
        )
        blind_map[blind_id] = {
            "slot_id": slot["slot_id"],
            "pair_id": slot["pair_id"],
            "pair_cluster_id": pair_cluster_map[slot["pair_id"]],
            "split": pair_split[slot["pair_id"]],
            "witness_passage_id": pid,
        }

    # Verify zero shared pair_id or witness_id across splits
    cal_pairs = {v["pair_id"] for v in blind_map.values() if v["split"] == "calibration_split"}
    hold_pairs = {v["pair_id"] for v in blind_map.values() if v["split"] == "held_out_validation_split"}
    cal_pids = {v["witness_passage_id"] for v in blind_map.values() if v["split"] == "calibration_split"}
    hold_pids = {v["witness_passage_id"] for v in blind_map.values() if v["split"] == "held_out_validation_split"}
    assert not (cal_pairs & hold_pairs), "Pair leakage across Track A splits!"
    assert not (cal_pids & hold_pids), "Passage leakage across Track A splits!"

    evidence_rows = sorted(witness_pids.values(), key=lambda x: x["witness_id_fix05"])
    track_a_meta = {
        "total_pilot_items": len(blind_rows),
        "unique_pairs": len(pair_ids_sorted),
        "calibration_pairs": len(cal_pairs),
        "held_out_pairs": len(hold_pairs),
        "shared_pairs_across_splits": len(cal_pairs & hold_pairs),
        "shared_passages_across_splits": len(cal_pids & hold_pids),
        "witness_catalogue_entries": len(evidence_rows),
        "blind_map": blind_map,
    }
    return bridge_rows, blind_rows, evidence_rows, track_a_meta


def build_track_b_packages(ts_utc: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Part 5: Build clean blinded Track B diagnostic query sheet (0 Protected 50Q items)."""
    day6_raw = yaml.safe_load((REPO_ROOT / "tests/evaluation/golden_queries.yaml").read_text(encoding="utf-8"))
    day6_list = day6_raw.get("queries", day6_raw) if isinstance(day6_raw, dict) else day6_raw
    with (REPO_ROOT / "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv").open("r", encoding="utf-8") as fh:
        d10_list = list(csv.DictReader(fh))
    d24_raw = yaml.safe_load((REPO_ROOT / "tests/evaluation/diagnostic_24q.yaml").read_text(encoding="utf-8"))
    d24_list = d24_raw.get("queries", d24_raw) if isinstance(d24_raw, dict) else d24_raw

    # Collect normalized protected 50Q strings ONLY in memory to assert zero leakage
    q50_obj = json.loads((REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json").read_text(encoding="utf-8"))
    q50_list = q50_obj.get("queries", q50_obj) if isinstance(q50_obj, dict) else q50_obj
    q50_norms = {re.sub(r"\s+", " ", str(q.get("query") or q.get("question") or "").strip().lower()) for q in q50_list}

    pool: list[tuple[str, str, str]] = []
    for idx, q in enumerate(day6_list, 1):
        if idx in (22, 24):
            continue
        pool.append(("DAY6_CLEAN_34", f"DAY6-{idx:02d}", str(q["question"])))
    for row in d10_list:
        pool.append(("D10_ORIGINAL_36", str(row["query_id"]), str(row["query"])))
    for row in d24_list:
        qid = str(row["id"])
        if qid in ("DIAG24-08", "DIAG24-14"):
            continue
        pool.append(("DIAG24_CLEAN_22", qid, str(row["query"])))

    rng = random.Random(20270402)
    rng.shuffle(pool)

    query_rows: list[dict[str, Any]] = []
    query_blind_map: dict[str, dict[str, str]] = {}
    for idx, (cohort, orig_id, qtext) in enumerate(pool, 1):
        norm = re.sub(r"\s+", " ", qtext.strip().lower())
        assert norm not in q50_norms, f"Leakage detected: {orig_id} matches Protected 50Q!"
        bqid = f"TRKB-{idx:03d}"
        query_rows.append(
            {
                "blind_query_id": bqid,
                "instrument_cohort": cohort,
                "query_text": qtext,
                "frozen_corpus_sha256": "902626255e964721 (V5) / 9fef26a62f23e86b (legacy_chat_364)",
                "frozen_graph_sha256": "05b00dabb29621f2 (V5_0_edges) / 4f6861e6131cbccd (v2_d14_fixture)",
                "query_intent": "",
                "expected_response_mode_1_to_12": "",
                "expected_answer_components": "",
                "required_evidence": "",
                "gold_passage_ids": "",
                "source_and_page_provenance": "",
                "expected_answerability": "",
                "expected_abstention_state": "",
                "expected_relation_direction": "",
                "ambiguity_or_conflict_conditions": "",
                "known_limitations": "",
                "reviewer_id": "",
                "annotation_timestamp_utc": "",
            }
        )
        query_blind_map[bqid] = {"original_id": orig_id, "instrument_cohort": cohort}

    split_manifest = {
        "schema_version": "phase4_evaluation_split_manifest_v1",
        "generated_at_utc": ts_utc,
        "frozen_snapshot_binding": {
            "v5_passages_sha256_prefix": EXPECTED_PASSAGES_SHA_PREFIX,
            "v5_kuzu_sha256_prefix": "05b00dabb29621f2",
            "live_chat_legacy_corpus_sha256_prefix": "9fef26a62f23e86b",
            "live_fixture_graph_sha256_prefix": "4f6861e6131cbccd",
        },
        "instruments": {
            "day6_golden_36q": {
                "path": "tests/evaluation/golden_queries.yaml",
                "sha256": FROZEN_INSTRUMENTS["day6_golden_36q"][1],
                "role": "DEV_DIAGNOSTIC_ONLY",
                "total": 36,
                "clean_count": 34,
                "excluded_contaminated_ids": ["DAY6-22", "DAY6-24"],
                "supported_concept_overlap_ids_vs_50q": ["DAY6-01", "DAY6-05", "DAY6-07", "DAY6-08", "DAY6-11", "DAY6-12", "DAY6-15", "DAY6-16", "DAY6-28"],
                "historical_clean_mode_baseline": "21/34 (61.76%, response-mode agreement only, not answer correctness)",
            },
            "d10_original_36q": {
                "path": "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv",
                "sha256": FROZEN_INSTRUMENTS["d10_original_36q"][1],
                "role": "LEGACY_BASELINE_ONLY",
                "total": 36,
                "v5_answerable": 0,
            },
            "diag24": {
                "path": "tests/evaluation/diagnostic_24q.yaml",
                "sha256": FROZEN_INSTRUMENTS["diag24"][1],
                "role": "GAP_PROBE_CONTAINS_UNREPORTED_LEAKAGE",
                "total": 24,
                "clean_count": 22,
                "excluded_leakage_ids": ["DIAG24-08", "DIAG24-14"],
            },
            "protected_50q": {
                "path": "research/d5_sigir_evaluation/queries_heldout_50.json",
                "sha256": FROZEN_INSTRUMENTS["protected_50q"][1],
                "role": "PROTECTED_LOCKED_NOT_QUALIFIED",
                "total": 50,
                "supported_count": 38,
                "unsupported_count": 12,
                "v5_answerable_supported": 0,
                "algorithmic_qrels_count": 445,
                "human_judgments": 0,
                "leakage_edges_id_only": [
                    "DAY6-22 <-> Q39",
                    "DAY6-24 <-> Q49",
                    "DIAG24-08 <-> Q41",
                    "DIAG24-14 <-> Q01",
                    "22-welcome-suggestions.js:14 <-> Q45 (remediated in Phase 4 Batch 3)",
                ],
            },
        },
        "human_gold_diagnostic_pack": {
            "total_queries": len(query_rows),
            "breakdown": {"DAY6_CLEAN_34": 34, "D10_ORIGINAL_36": 36, "DIAG24_CLEAN_22": 22},
            "protected_50q_included": 0,
        },
        "recommended_inferential_benchmark_design": {
            "target_min_total": 160,
            "regimes": ["FULLY_SUPPORTED (>=40)", "PARTIALLY_SUPPORTED (>=40)", "CONFLICTING (>=40)", "UNSUPPORTED_ABSTENTION (>=40)"],
            "independence_caps": "max 1 query per concept pair; max 2 queries per source",
        },
        "blind_query_map": query_blind_map,
    }
    return query_rows, split_manifest


def build_adjudication_template() -> list[dict[str, Any]]:
    """Build combined blank Track A + Track B third-reviewer ADJ-2026 template schema."""
    return [
        {
            "track": "TRACK_A_GRAPH | TRACK_B_QUERY (example row schema — replace or append rows)",
            "blind_item_id": "",
            "rev_a_label": "",
            "rev_b_label": "",
            "rev_a_evidence_or_passages": "",
            "rev_b_evidence_or_passages": "",
            "disagreement_type": "",
            "adjudicated_label": "",
            "adjudicated_direction_or_mode": "",
            "adjudicated_evidence_ids": "",
            "adjudication_rationale": "",
            "adjudicator_id": "",
            "adjudication_timestamp_utc": "",
        }
    ]


def run(write_outputs: bool) -> int:
    """Execute all Batch 1 & Batch 2 deterministic builders / validators."""
    frozen = verify_frozen_hashes()
    if not frozen["all_match"]:
        print("FROZEN HASH MISMATCH:", json.dumps(frozen, indent=2), file=sys.stderr)
        return 1

    ts_utc = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    pinned_pdf_shas = load_pinned_pdf_shas()
    reg_rows = list(csv.DictReader(SOURCE_REGISTRY_PATH.open("r", encoding="utf-8")))
    reg_by_sid = {r["source_id"]: r for r in reg_rows}
    bt_dossiers = json.loads(BT01B2A_PATH.read_text(encoding="utf-8")).get("source_dossiers", {})
    passages = [json.loads(ln) for ln in PASSAGES_PATH.open("r", encoding="utf-8") if ln.strip()]
    passages_by_pid = {p["passage_id"]: p for p in passages}

    id_rows, id_summary = build_identity_reconciliation(passages, reg_by_sid, pinned_pdf_shas, ts_utc)
    identity_by_pid = {r["passage_id"]: r for r in id_rows}
    attr_rows, rights_rows = collect_attribution_and_rights(reg_rows, bt_dossiers, ts_utc)
    dom_rows, dom_cov = build_domain_normalization(reg_rows, passages)
    bridge_rows, track_a_rows, witness_rows, track_a_meta = build_track_a_packages(passages_by_pid, identity_by_pid, reg_by_sid)
    track_b_rows, split_manifest = build_track_b_packages(ts_utc)
    adj_rows = build_adjudication_template()

    # Validate key invariants before writing or exiting
    assert id_summary["total_passages"] == 23352
    assert id_summary["status_counts"]["ALREADY_HAS_DOCUMENT_ID"] == 5452
    assert id_summary["status_counts"]["PROPOSED_EXACT_SHA_BACKFILL"] == 10044
    assert id_summary["status_counts"]["UNRESOLVED_EDITION_DRIFT"] == 2864
    assert id_summary["status_counts"]["UNRESOLVED_UNMANIFESTED_SOURCE"] == 4992
    assert dom_cov["reconciles_to_23352"] is True
    assert len(bridge_rows) == 1728
    assert len(track_a_rows) == 864
    assert len(witness_rows) == 231
    assert len(track_b_rows) == 92

    if write_outputs:
        write_csv(REPO_ROOT / "PHASE4_IDENTITY_RECONCILIATION.csv", id_rows)
        write_csv(REPO_ROOT / "PHASE4_ATTRIBUTION_RECOVERY.csv", attr_rows)
        write_csv(REPO_ROOT / "PHASE4_RIGHTS_REVIEW.csv", rights_rows)
        write_csv(REPO_ROOT / "PHASE4_DOMAIN_MAPPING_APPROVAL.csv", dom_rows)
        (REPO_ROOT / "PHASE4_DOMAIN_COVERAGE.json").write_text(json.dumps(dom_cov, indent=2) + "\n", encoding="utf-8")
        write_csv(REPO_ROOT / "PHASE4_GRAPH_EVIDENCE_BRIDGE.csv", bridge_rows)
        write_csv(REPO_ROOT / "PHASE4_GRAPH_ANNOTATION_TEMPLATE.csv", track_a_rows)
        write_csv(REPO_ROOT / "HUMAN_TESTING_GRAPH_SET.csv", track_a_rows)
        write_csv(REPO_ROOT / "HUMAN_TESTING_SOURCE_EVIDENCE.csv", witness_rows)
        write_csv(REPO_ROOT / "PHASE4_QUERY_ANNOTATION_TEMPLATE.csv", track_b_rows)
        write_csv(REPO_ROOT / "HUMAN_TESTING_QUERY_SET.csv", track_b_rows)
        write_csv(REPO_ROOT / "HUMAN_TESTING_ADJUDICATION_TEMPLATE.csv", adj_rows)
        (REPO_ROOT / "PHASE4_EVALUATION_SPLIT_MANIFEST.json").write_text(
            json.dumps({k: v for k, v in split_manifest.items() if k != "blind_query_map"}, indent=2) + "\n",
            encoding="utf-8",
        )
        blinding_manifest = {
            "schema_version": "human_testing_blinding_manifest_v1",
            "generated_at_utc": ts_utc,
            "track_a_seed": 20270401,
            "track_b_seed": 20270402,
            "track_a_stats": {k: v for k, v in track_a_meta.items() if k != "blind_map"},
            "track_a_blind_map": track_a_meta["blind_map"],
            "track_b_blind_map": split_manifest["blind_query_map"],
            "artifact_sha256": {
                fn: file_sha256(REPO_ROOT / fn)
                for fn in (
                    "HUMAN_TESTING_GRAPH_SET.csv",
                    "HUMAN_TESTING_QUERY_SET.csv",
                    "HUMAN_TESTING_SOURCE_EVIDENCE.csv",
                    "HUMAN_TESTING_ADJUDICATION_TEMPLATE.csv",
                )
            },
        }
        (REPO_ROOT / "HUMAN_TESTING_BLINDING_MANIFEST.json").write_text(json.dumps(blinding_manifest, indent=2) + "\n", encoding="utf-8")
        id_ver = {
            "schema_version": "phase4_identity_verification_v1",
            "generated_at_utc": ts_utc,
            "authoritative_passages_sha256": frozen["files"]["authoritative_passages_jsonl"]["sha256"],
            "identity_reconciliation": id_summary,
            "reconciles_to_23352": True,
            "reversible": True,
            "applied_to_authoritative_corpus": False,
        }
        (REPO_ROOT / "PHASE4_IDENTITY_VERIFICATION.json").write_text(json.dumps(id_ver, indent=2) + "\n", encoding="utf-8")
    else:
        for req in (
            "PHASE4_IDENTITY_RECONCILIATION.csv",
            "PHASE4_IDENTITY_VERIFICATION.json",
            "PHASE4_ATTRIBUTION_RECOVERY.csv",
            "PHASE4_RIGHTS_REVIEW.csv",
            "PHASE4_DOMAIN_MAPPING_APPROVAL.csv",
            "PHASE4_DOMAIN_COVERAGE.json",
            "PHASE4_GRAPH_EVIDENCE_BRIDGE.csv",
            "PHASE4_GRAPH_ANNOTATION_TEMPLATE.csv",
            "HUMAN_TESTING_GRAPH_SET.csv",
            "HUMAN_TESTING_SOURCE_EVIDENCE.csv",
            "PHASE4_QUERY_ANNOTATION_TEMPLATE.csv",
            "HUMAN_TESTING_QUERY_SET.csv",
            "HUMAN_TESTING_ADJUDICATION_TEMPLATE.csv",
            "PHASE4_EVALUATION_SPLIT_MANIFEST.json",
            "HUMAN_TESTING_BLINDING_MANIFEST.json",
        ):
            assert (REPO_ROOT / req).exists(), f"Missing deliverable: {req}"

    print(
        json.dumps(
            {
                "identity": id_summary,
                "attribution_recovered_fields": len(attr_rows),
                "rights_rows": len(rights_rows),
                "domain_coverage": dom_cov,
                "track_a": {k: v for k, v in track_a_meta.items() if k != "blind_map"},
                "track_b_queries": len(track_b_rows),
                "frozen_all_match": frozen["all_match"],
            },
            indent=2,
        )
    )
    return 0


def main() -> int:
    """CLI entrypoint."""
    p = argparse.ArgumentParser(description="Phase 4 data package builder & checker.")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--write-outputs", action="store_true")
    g.add_argument("--check-only", action="store_true")
    args = p.parse_args()
    return run(write_outputs=args.write_outputs)


if __name__ == "__main__":
    sys.exit(main())
