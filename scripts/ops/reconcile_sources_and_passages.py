#!/usr/bin/env python3
"""Reconcile declared, discovered, ingested, rights, attribution, and passage identity (Phase B1-B3).

Read-only against V5 corpus and manifests. Emits:
  - SOURCE_MASTER_REGISTRY.csv (all 16 B1 columns)
  - deterministic JSON summary for SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md & CORPUS_RECONCILIATION_REPORT.md
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
LIBRARY_REPO = "Prataykarali/Library_books"
LIBRARY_REV = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"
GRAPH_REPO = "Prataykarali/Archipelago_docs"
GRAPH_REV = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_hf_file(repo: str, rev: str, rel_path: str) -> Path:
    from huggingface_hub import get_token, hf_hub_download

    tok = get_token()
    return Path(
        hf_hub_download(
            repo,
            rel_path,
            repo_type="dataset",
            revision=rev,
            token=tok,
        )
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v5-dir", type=Path, default=None)
    parser.add_argument("--hf-stage", type=Path, default=None)
    parser.add_argument("--out-csv", type=Path, default=REPO_ROOT / "SOURCE_MASTER_REGISTRY.csv")
    parser.add_argument(
        "--out-json",
        type=Path,
        default=REPO_ROOT / "docs/releases/v5/source_passage_reconciliation.json",
    )
    args = parser.parse_args(argv)

    corpus_manifest_path = _resolve_hf_file(
        LIBRARY_REPO, LIBRARY_REV, "sigir2027_verified_v5/manifests/corpus_manifest.json"
    )
    corpus_manifest = _load_json(corpus_manifest_path)
    declared_docs = corpus_manifest.get("canonical_documents") or []
    declared_by_id: dict[str, dict[str, Any]] = {}
    for doc in declared_docs:
        if isinstance(doc, dict):
            sid = str(doc.get("source_id") or doc.get("doc_id") or "").strip()
            if sid:
                declared_by_id[sid] = doc

    rights_path = (
        args.v5_dir / "fix01h_passage_processing_manifest_df71639ef28821e2.json"
        if args.v5_dir
        else _resolve_hf_file(
            LIBRARY_REPO,
            LIBRARY_REV,
            "sigir2027_verified_v5/manifests/fix01h_passage_processing_manifest.json",
        )
    )
    rights_manifest = _load_json(rights_path)
    rights_rows = rights_manifest.get("passages") or []
    rights_by_key = {
        str(r.get("pilot_passage_key")): r for r in rights_rows if r.get("pilot_passage_key")
    }

    source_review_path = (
        args.hf_stage
        / "graphier_bundle/sigir2027_verified_v5/ledgers/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json"
        if args.hf_stage
        else _resolve_hf_file(
            LIBRARY_REPO,
            LIBRARY_REV,
            "sigir2027_verified_v5/manifests/fix01h_source_processing_review_manifest.json",
        )
    )
    source_review_raw = _load_json(source_review_path) if source_review_path.is_file() else {}
    source_review_by_id: dict[str, dict[str, Any]] = {}
    for entry in source_review_raw.get("sources") or []:
        if isinstance(entry, dict) and entry.get("source_id"):
            source_review_by_id[str(entry["source_id"])] = entry

    audit_path = (
        args.hf_stage
        / "graphier_bundle/sigir2027_verified_v5/audit/SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json"
        if args.hf_stage
        else _resolve_hf_file(
            LIBRARY_REPO,
            LIBRARY_REV,
            "sigir2027_verified_v5/audit/SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json",
        )
    )
    audit_raw = _load_json(audit_path) if audit_path.is_file() else {}
    audit_sources_by_id: dict[str, dict[str, Any]] = {}
    for entry in (audit_raw.get("corpus_audit") or {}).get("sources") or []:
        if isinstance(entry, dict) and entry.get("source_id"):
            audit_sources_by_id[str(entry["source_id"])] = entry

    # Scan all 23,352 passages
    src_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "passages": 0,
            "staged": 0,
            "quarantined": 0,
            "serving_authorized": 0,
            "missing_doc_id": 0,
            "present_doc_id": 0,
            "missing_title": 0,
            "missing_author": 0,
            "missing_source_url": 0,
            "missing_page": 0,
            "missing_section": 0,
            "missing_passage_sha": 0,
            "missing_doc_sha": 0,
            "domains": Counter(),
            "licenses": Counter(),
            "license_urls": Counter(),
            "titles": Counter(),
            "authors": Counter(),
            "editions": Counter(),
            "source_urls": Counter(),
            "doc_ids": Counter(),
            "doc_shas": Counter(),
            "origins": Counter(),
            "hold_reasons": Counter(),
            "rights_statuses": Counter(),
        }
    )

    passage_audit = {
        "total_passages": 0,
        "missing_document_id": 0,
        "present_document_id": 0,
        "missing_doc_id_by_origin": Counter(),
        "present_doc_id_by_origin": Counter(),
        "missing_doc_id_with_document_sha256": 0,
        "missing_doc_id_without_document_sha256": 0,
        "missing_doc_id_with_page": 0,
        "missing_doc_id_with_section": 0,
        "missing_doc_id_with_passage_sha256": 0,
        "missing_doc_id_with_rights_row": 0,
        "missing_doc_id_staged": 0,
        "missing_doc_id_quarantined": 0,
        "missing_doc_id_sources": Counter(),
        "present_doc_id_sources": Counter(),
        "hold_reasons_all": Counter(),
        "licenses_all": Counter(),
    }

    passages_path = (
        args.v5_dir / "cumulative_passages.jsonl"
        if args.v5_dir
        else _resolve_hf_file(
            LIBRARY_REPO, LIBRARY_REV, "sigir2027_verified_v5/passages/cumulative_passages.jsonl"
        )
    )
    with passages_path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            passage_audit["total_passages"] += 1
            sid = str(row.get("source_id") or "")
            st = src_stats[sid]
            st["passages"] += 1
            origin = str(row.get("_v5_origin") or "UNKNOWN")
            st["origins"][origin] += 1
            if row.get("domain"):
                st["domains"][str(row["domain"])] += 1
            if row.get("license"):
                st["licenses"][str(row["license"])] += 1
                passage_audit["licenses_all"][str(row["license"])] += 1
            if row.get("license_url"):
                st["license_urls"][str(row["license_url"])] += 1
            if row.get("title"):
                st["titles"][str(row["title"])] += 1
            else:
                st["missing_title"] += 1
            if row.get("author"):
                st["authors"][str(row["author"])] += 1
            else:
                st["missing_author"] += 1
            if row.get("edition"):
                st["editions"][str(row["edition"])] += 1
            if row.get("source_url"):
                st["source_urls"][str(row["source_url"])] += 1
            else:
                st["missing_source_url"] += 1
            if row.get("document_sha256"):
                st["doc_shas"][str(row["document_sha256"])] += 1
            else:
                st["missing_doc_sha"] += 1
            if not row.get("passage_sha256"):
                st["missing_passage_sha"] += 1
            if row.get("page") is None or row.get("page") == "":
                st["missing_page"] += 1
            if not row.get("section"):
                st["missing_section"] += 1

            has_doc_id = bool(row.get("document_id"))
            if has_doc_id:
                st["present_doc_id"] += 1
                st["doc_ids"][str(row["document_id"])] += 1
                passage_audit["present_document_id"] += 1
                passage_audit["present_doc_id_by_origin"][origin] += 1
                passage_audit["present_doc_id_sources"][sid] += 1
            else:
                st["missing_doc_id"] += 1
                passage_audit["missing_document_id"] += 1
                passage_audit["missing_doc_id_by_origin"][origin] += 1
                passage_audit["missing_doc_id_sources"][sid] += 1
                if row.get("document_sha256"):
                    passage_audit["missing_doc_id_with_document_sha256"] += 1
                else:
                    passage_audit["missing_doc_id_without_document_sha256"] += 1
                if row.get("page") not in (None, ""):
                    passage_audit["missing_doc_id_with_page"] += 1
                if row.get("section"):
                    passage_audit["missing_doc_id_with_section"] += 1
                if row.get("passage_sha256"):
                    passage_audit["missing_doc_id_with_passage_sha256"] += 1
                if row.get("text_sha256"):
                    passage_audit["missing_doc_id_with_text_sha256"] = (
                        passage_audit.get("missing_doc_id_with_text_sha256", 0) + 1
                    )

            rights = rights_by_key.get(str(row.get("pilot_passage_key") or ""))
            if rights:
                disp = str(rights.get("rights_scope_disposition") or "")
                st["rights_statuses"][disp] += 1
                if disp == "CONDITIONAL_TEXT_SCOPE_REVIEW":
                    st["staged"] += 1
                    if not has_doc_id:
                        passage_audit["missing_doc_id_staged"] += 1
                elif disp == "HOLD":
                    st["quarantined"] += 1
                    if not has_doc_id:
                        passage_audit["missing_doc_id_quarantined"] += 1
                if rights.get("production_authorized") is True:
                    st["serving_authorized"] += 1
                for reason in (
                    rights.get("hold_and_review_reasons")
                    or rights.get("hold_reasons")
                    or rights.get("reasons")
                    or []
                ):
                    st["hold_reasons"][str(reason)] += 1
                    passage_audit["hold_reasons_all"][str(reason)] += 1
                if not has_doc_id:
                    passage_audit["missing_doc_id_with_rights_row"] += 1

    # Load OPEN_CORPUS_TITLES if available for declared-only PDF title audit (never invent!)
    open_titles: dict[str, str] = {}
    try:
        import sys

        sys.path.insert(0, str(REPO_ROOT / "host_inference"))
        from engine.corpus_titles import OPEN_CORPUS_TITLES

        open_titles = {k.lower(): v for k, v in OPEN_CORPUS_TITLES.items()}
    except Exception:
        pass

    all_ids = sorted(set(declared_by_id) | set(src_stats))
    registry_rows: list[dict[str, Any]] = []
    priority_details: dict[str, Any] = {}
    quarantined_sources: list[dict[str, Any]] = []

    for sid in all_ids:
        decl = declared_by_id.get(sid)
        st = src_stats.get(sid)
        srev = source_review_by_id.get(sid) or {}
        saud = audit_sources_by_id.get(sid) or {}

        in_manifest = decl is not None
        ingested_n = st["passages"] if st else 0
        if in_manifest and ingested_n > 0:
            ingestion_status = "INGESTED_AND_DECLARED"
        elif in_manifest and ingested_n == 0:
            ingestion_status = "DECLARED_ONLY_ZERO_PASSAGES"
        else:
            ingestion_status = "INGESTED_UNMANIFESTED"

        fpath = str((decl or {}).get("path") or "")
        basename = Path(fpath).name.lower() if fpath else ""
        title_val = (
            (next(iter(st["titles"]), "") if st and st["titles"] else "")
            or str(srev.get("title") or saud.get("title") or "")
            or open_titles.get(basename, "")
            or "MISSING"
        )
        author_val = (
            (next(iter(st["authors"]), "") if st and st["authors"] else "")
            or str(srev.get("author") or saud.get("author") or "")
            or "MISSING"
        )
        edition_val = (
            (next(iter(st["editions"]), "") if st and st["editions"] else "")
            or str(srev.get("edition") or "")
            or "MISSING"
        )
        pub_year = str(
            srev.get("publication_year") or (decl or {}).get("publication_year") or "UNVERIFIED"
        )
        src_url = (
            (next(iter(st["source_urls"]), "") if st and st["source_urls"] else "")
            or str(srev.get("source_url") or saud.get("source_url") or "")
            or "MISSING"
        )
        sha_val = (
            str((decl or {}).get("sha256") or "")
            or (next(iter(st["doc_shas"]), "") if st and st["doc_shas"] else "")
            or "MISSING"
        )
        src_type = str(
            (decl or {}).get("bucket")
            or srev.get("source_category")
            or saud.get("source_category")
            or "UNKNOWN"
        )
        dom_val = (
            ", ".join(sorted(st["domains"]))
            if st and st["domains"]
            else str(saud.get("domain") or "UNASSIGNED")
        )
        lic_val = (
            ", ".join(sorted(st["licenses"]))
            if st and st["licenses"]
            else str(saud.get("license") or srev.get("license") or "UNKNOWN")
        )
        lic_url = (
            ", ".join(sorted(st["license_urls"]))
            if st and st["license_urls"]
            else str(srev.get("license_url") or "MISSING")
        )
        lic_evidence = f"{lic_val} | url={lic_url} | category={srev.get('source_category', saud.get('source_category', 'N/A'))}"

        miss_parts = []
        if title_val == "MISSING":
            miss_parts.append("title")
        if author_val == "MISSING":
            miss_parts.append("author")
        if src_url == "MISSING":
            miss_parts.append("source_url")
        attrib_status = "COMPLETE" if not miss_parts else f"MISSING({','.join(miss_parts)})"

        staged_n = st["staged"] if st else 0
        quar_n = st["quarantined"] if st else 0
        if ingested_n == 0:
            q_status = "NOT_INGESTED"
            q_reason = "0 passages in cumulative_passages.jsonl"
        elif staged_n == 0 and quar_n == ingested_n:
            q_status = "FULLY_QUARANTINED"
            q_reason = (
                "; ".join(f"{k}:{v}" for k, v in st["hold_reasons"].most_common(4))
                if st
                else "HOLD"
            )
            quarantined_sources.append(
                {
                    "source_id": sid,
                    "domain": dom_val,
                    "passages": ingested_n,
                    "licenses": dict(st["licenses"]) if st else {},
                    "source_category": srev.get("source_category") or saud.get("source_category"),
                    "hold_reasons": dict(st["hold_reasons"]) if st else {},
                    "attribution": attrib_status,
                }
            )
        elif quar_n > 0:
            q_status = "PARTIAL_STAGED_AND_QUARANTINED"
            q_reason = f"staged={staged_n}, quarantined={quar_n}; " + (
                "; ".join(f"{k}:{v}" for k, v in st["hold_reasons"].most_common(3)) if st else ""
            )
        else:
            q_status = "DEV_STAGED_ONLY"
            q_reason = "CONDITIONAL_TEXT_SCOPE_REVIEW (campaign production hold active)"

        serving_auth = (
            "AUTHORIZED"
            if (st and st["serving_authorized"] > 0)
            else "DENIED (production_authorized=false; PROHIBITED_BY_CAMPAIGN_POLICY)"
        )

        rec = {
            "source_id": sid,
            "title": title_val,
            "author_or_org": author_val,
            "edition_version": edition_val,
            "publication_year": pub_year,
            "acquisition_provenance": src_url,
            "file_path": fpath or "ABSENT_FROM_CORPUS_MANIFEST",
            "sha256": sha_val,
            "source_type": src_type,
            "domain": dom_val,
            "license_and_evidence": lic_evidence,
            "attribution_metadata": attrib_status,
            "ingestion_status": ingestion_status,
            "passage_count": ingested_n,
            "quarantine_status_and_reason": f"{q_status}: {q_reason}",
            "serving_authorization": serving_auth,
        }
        registry_rows.append(rec)

        if sid in ("WATT-ENG-DBDESIGN-2014", "HILDEBRAND-OPTIMIZATION-BOOK1"):
            priority_details[sid] = {
                "registry": rec,
                "st": {
                    k: (dict(v) if isinstance(v, Counter) else v) for k, v in (st or {}).items()
                },
                "source_review": srev,
                "audit_record": saud,
            }

    args.out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(registry_rows[0].keys()) if registry_rows else []
    with args.out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(registry_rows)

    summary = {
        "counts": {
            "declared_total": len(declared_by_id),
            "ingested_total": len(src_stats),
            "ingested_and_declared": sum(
                1 for r in registry_rows if r["ingestion_status"] == "INGESTED_AND_DECLARED"
            ),
            "ingested_unmanifested": sum(
                1 for r in registry_rows if r["ingestion_status"] == "INGESTED_UNMANIFESTED"
            ),
            "declared_only_zero_passages": sum(
                1 for r in registry_rows if r["ingestion_status"] == "DECLARED_ONLY_ZERO_PASSAGES"
            ),
            "fully_quarantined_sources": len(quarantined_sources),
            "pearson_catalogue_only": len(
                (_load_json(REPO_ROOT / "data/catalogs/pearson_bookshelf.json")).get("books", [])
            ),
        },
        "attribution_ingested_80": {
            "complete_all_3": sum(
                1
                for sid, st in src_stats.items()
                if st["missing_title"] == 0
                and st["missing_author"] == 0
                and st["missing_source_url"] == 0
            ),
            "missing_title_any": sum(1 for st in src_stats.values() if st["missing_title"] > 0),
            "missing_author_any": sum(1 for st in src_stats.values() if st["missing_author"] > 0),
            "missing_url_any": sum(1 for st in src_stats.values() if st["missing_source_url"] > 0),
        },
        "passage_audit": {
            k: (dict(v) if isinstance(v, Counter) else v) for k, v in passage_audit.items()
        },
        "priority_cases": priority_details,
        "quarantined_sources": quarantined_sources,
        "unmanifested_ingested_sources": [
            {
                "source_id": r["source_id"],
                "domain": r["domain"],
                "passages": r["passage_count"],
                "license": r["license_and_evidence"],
                "quarantine": r["quarantine_status_and_reason"],
            }
            for r in registry_rows
            if r["ingestion_status"] == "INGESTED_UNMANIFESTED"
        ],
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
    print("Wrote", args.out_csv, f"({len(registry_rows)} rows)")
    print("Wrote", args.out_json)
    print("Counts:", summary["counts"])
    print("Attribution (80 ingested):", summary["attribution_ingested_80"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
