"""Build and optionally upload Archipelago Blue's unified HF serving bundle.

Security: Reads HF_TOKEN from the environment only; never logs or stores it.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import gzip
import json
import os
from pathlib import Path
import sys
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from blue_hf_bundle_helpers import (  # noqa: E402
    _SPACE_RE,
    ARCHIVE_ALLOWED_PREFIXES,
    ARCHIVE_EXCLUDED_SUBSTRINGS,
    CUMULATIVE_PASSAGES_PATH,
    DOCS_REPO,
    DOMAIN_LABELS,
    F2_SQLITE_PATH,
    LIBRARY_REPO,
    LIBRARY_REVISION,
    MAX_PASSAGE_CHARS,
    MAX_PASSAGES_PER_PDF_CAP,
    MIN_PAGE_TEXT_CHARS,
    V5_FILES_FILE,
    V5_SUMMARY_FILE,
    _archive_source_type,
    _extract_pdf_passages,
    _load_f2_bundle,
    _merge_graph,
    _norm_domain,
    _pretty_title,
    _sha256_file,
)
from huggingface_hub import HfApi, hf_hub_download  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("/tmp/blue_hf_build/blue_serving"))
    parser.add_argument("--upload", action="store_true", help="Upload blue_serving/ + graph/okf_graph.json to Archipelago_docs")
    parser.add_argument("--max-extract", type=int, default=0, help="Optional cap on missing PDFs to extract (0=all)")
    args = parser.parse_args(argv)

    token = (os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_HUB_TOKEN") or "").strip()
    if not token:
        print("ERROR: HF_TOKEN env var is required.", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    v5_summary = json.loads(V5_SUMMARY_FILE.read_text(encoding="utf-8"))
    v5_files = json.loads(V5_FILES_FILE.read_text(encoding="utf-8"))
    declared_pdfs: list[str] = list(v5_files["library_pdfs"])
    docs_meta: dict[str, dict[str, Any]] = dict(v5_summary.get("documents") or {})

    # Map source_id -> canonical hf_path for reusing cumulative_passages.jsonl.
    source_to_hf: dict[str, str] = {}
    for hf_path, meta in docs_meta.items():
        sid = str(meta.get("source_id") or "").strip()
        if sid:
            source_to_hf[sid] = hf_path

    print("Downloading existing cumulative_passages.jsonl and F2 SQLite...")
    cum_path = Path(
        hf_hub_download(LIBRARY_REPO, CUMULATIVE_PASSAGES_PATH, repo_type="dataset", revision=LIBRARY_REVISION, token=token)
    )
    f2_sqlite = Path(hf_hub_download(DOCS_REPO, F2_SQLITE_PATH, repo_type="dataset", token=token))

    all_passages: list[dict[str, Any]] = []
    passages_by_hf: Counter[str] = Counter()
    with cum_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            raw = json.loads(line)
            sid = str(raw.get("source_id") or "").strip()
            hf_path = source_to_hf.get(sid)
            if not hf_path:
                continue
            meta = docs_meta.get(hf_path) or {}
            dkey = _norm_domain(meta.get("domain_key") or raw.get("domain"), hf_path)
            text = _SPACE_RE.sub(" ", str(raw.get("text") or "")).strip()[:MAX_PASSAGE_CHARS]
            if len(text) < MIN_PAGE_TEXT_CHARS:
                continue
            passages_by_hf[hf_path] += 1
            if passages_by_hf[hf_path] > MAX_PASSAGES_PER_PDF_CAP:
                continue
            all_passages.append(
                {
                    "id": str(raw.get("passage_id") or f"{sid}::p{raw.get('page', 1)}"),
                    "passage_id": str(raw.get("passage_id") or f"{sid}::p{raw.get('page', 1)}"),
                    "doc_id": hf_path,
                    "source_id": sid,
                    "hf_repo": LIBRARY_REPO,
                    "hf_path": hf_path,
                    "hf_revision": LIBRARY_REVISION,
                    "title": _pretty_title(hf_path, str(meta.get("title") or raw.get("title") or "")),
                    "source_title": _pretty_title(hf_path, str(meta.get("title") or raw.get("title") or "")),
                    "author": str(meta.get("author") or raw.get("author") or "Open Access (HF Library_books)"),
                    "authors": str(meta.get("author") or raw.get("author") or "Open Access (HF Library_books)"),
                    "domain": DOMAIN_LABELS[dkey],
                    "domain_key": dkey,
                    "page": int(raw.get("page") or 1),
                    "page_number": int(raw.get("page") or 1),
                    "section": str(raw.get("section") or ""),
                    "section_title": str(raw.get("section") or ""),
                    "license": str(meta.get("license") or raw.get("license") or "OPEN"),
                    "origin": "library_books_existing",
                    "text": text,
                }
            )

    missing_pdfs = [p for p in declared_pdfs if passages_by_hf[p] == 0]
    print(f"Existing matched V5 PDFs: {len(declared_pdfs) - len(missing_pdfs)}/{len(declared_pdfs)} ({len(all_passages)} capped passages)")
    print(f"Missing PDFs to extract via PyMuPDF: {len(missing_pdfs)}")
    if args.max_extract > 0:
        missing_pdfs = missing_pdfs[: args.max_extract]

    extract_status: dict[str, str] = {}
    ocr_needed: list[str] = []
    page_counts: dict[str, int] = {}
    for idx, hf_path in enumerate(missing_pdfs, 1):
        meta = docs_meta.get(hf_path) or {}
        sid = str(meta.get("source_id") or hf_path.rsplit("/", 1)[-1].removesuffix(".pdf"))
        dkey = _norm_domain(meta.get("domain_key"), hf_path)
        title = _pretty_title(hf_path, str(meta.get("title") or ""))
        author = str(meta.get("author") or "Open Access (HF Library_books)")
        lic = str(meta.get("license") or "OPEN")
        print(f"  [{idx}/{len(missing_pdfs)}] {hf_path}")
        try:
            local_pdf = Path(hf_hub_download(LIBRARY_REPO, hf_path, repo_type="dataset", revision=LIBRARY_REVISION, token=token))
            new_psgs, pcount, status, _t, _a, _d = _extract_pdf_passages(local_pdf, hf_path, sid, title, author, dkey, lic)
            page_counts[hf_path] = pcount
            extract_status[hf_path] = status
            if new_psgs:
                all_passages.extend(new_psgs)
                passages_by_hf[hf_path] += len(new_psgs)
            else:
                ocr_needed.append(hf_path)
        except Exception as exc:
            extract_status[hf_path] = f"download_failed:{type(exc).__name__}"
            ocr_needed.append(hf_path)

    # Discover net-new real PDFs in Library_books archive/ (excluding duplicates & test uploads).
    api = HfApi(token=token)
    repo_info = api.repo_info(LIBRARY_REPO, repo_type="dataset", revision=LIBRARY_REVISION, files_metadata=True)
    v5_shas: set[str] = set()
    v5_names: set[str] = set()
    for sib in repo_info.siblings:
        rname = str(sib.rfilename)
        if not rname.lower().endswith(".pdf"):
            continue
        if rname.startswith("sigir2027_verified_v5/"):
            v5_names.add(rname.rsplit("/", 1)[-1].lower())
            lfs = getattr(sib, "lfs", None)
            if lfs and getattr(lfs, "sha256", None):
                v5_shas.add(str(lfs.sha256))

    archive_pdfs: list[str] = []
    seen_archive_shas: set[str] = set()
    for sib in sorted(repo_info.siblings, key=lambda s: str(s.rfilename)):
        rname = str(sib.rfilename)
        if not rname.lower().endswith(".pdf"):
            continue
        if not rname.startswith(ARCHIVE_ALLOWED_PREFIXES):
            continue
        if any(bad in rname.lower() for bad in ARCHIVE_EXCLUDED_SUBSTRINGS):
            continue
        lfs = getattr(sib, "lfs", None)
        sha = str(lfs.sha256) if lfs and getattr(lfs, "sha256", None) else ""
        if sha and (sha in v5_shas or sha in seen_archive_shas):
            continue
        if not sha and rname.rsplit("/", 1)[-1].lower() in v5_names:
            continue
        if sha:
            seen_archive_shas.add(sha)
        archive_pdfs.append(rname)

    print(f"Discovered net-new archive PDFs to extract: {len(archive_pdfs)}")
    archive_meta: dict[str, dict[str, Any]] = {}
    for idx, hf_path in enumerate(archive_pdfs, 1):
        stem = hf_path.rsplit("/", 1)[-1].removesuffix(".pdf")
        sid = f"arch_{stem[:24]}"
        if stem.lower() == "original":
            sid = f"arch_{hf_path.split('/')[-2][:24]}"
        init_domain = _norm_domain("", hf_path)
        print(f"  [archive {idx}/{len(archive_pdfs)}] {hf_path}")
        try:
            local_pdf = Path(hf_hub_download(LIBRARY_REPO, hf_path, repo_type="dataset", revision=LIBRARY_REVISION, token=token))
            new_psgs, pcount, status, inf_title, inf_author, inf_domain = _extract_pdf_passages(
                local_pdf, hf_path, sid, "", "", init_domain, "OPEN", infer_meta=True
            )
            page_counts[hf_path] = pcount
            extract_status[hf_path] = status
            archive_meta[hf_path] = {"sid": sid, "title": inf_title, "author": inf_author, "domain_key": inf_domain}
            if new_psgs:
                all_passages.extend(new_psgs)
                passages_by_hf[hf_path] += len(new_psgs)
            else:
                ocr_needed.append(hf_path)
        except Exception as exc:
            extract_status[hf_path] = f"download_failed:{type(exc).__name__}"
            archive_meta[hf_path] = {"sid": sid, "title": _pretty_title(hf_path), "author": "Open Access (HF Library_books)", "domain_key": init_domain}
            ocr_needed.append(hf_path)

    f2_passages, f2_catalog, f2_graph_info = _load_f2_bundle(f2_sqlite)
    all_passages.extend(f2_passages)
    print(f"Added F2 open passages: {len(f2_passages)} | Total unified passages: {len(all_passages)}")

    passages_out = args.out_dir / "blue_passages_index.jsonl.gz"
    with gzip.open(passages_out, "wt", encoding="utf-8", compresslevel=6) as gz:
        for psg in all_passages:
            gz.write(json.dumps(psg, ensure_ascii=False, separators=(",", ":")) + "\n")

    print("Building unified OKF concept graph...")
    unified_graph = _merge_graph(all_passages, f2_graph_info)
    graph_out = args.out_dir / "okf_graph.json"
    graph_out.write_text(json.dumps(unified_graph, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    catalog_items: list[dict[str, Any]] = []
    for hf_path in declared_pdfs:
        meta = docs_meta.get(hf_path) or {}
        dkey = _norm_domain(meta.get("domain_key"), hf_path)
        is_paper = "/papers/" in hf_path
        catalog_items.append(
            {
                "id": f"hf:{hf_path}",
                "source_id": meta.get("source_id") or hf_path.rsplit("/", 1)[-1].removesuffix(".pdf"),
                "title": _pretty_title(hf_path, str(meta.get("title") or "")),
                "author": str(meta.get("author") or "Open Access (HF Library_books)"),
                "domain_key": dkey,
                "domain": DOMAIN_LABELS[dkey],
                "source_type": "paper" if is_paper else "book",
                "license": str(meta.get("license") or "OPEN"),
                "page_count": page_counts.get(hf_path),
                "passage_count": int(passages_by_hf[hf_path]),
                "extraction_status": extract_status.get(hf_path, "existing_v5" if passages_by_hf[hf_path] else "missing"),
                "hf_repo": LIBRARY_REPO,
                "hf_path": hf_path,
                "hf_revision": LIBRARY_REVISION,
                "open_url": f"/read?doc={hf_path}&page=1",
                "hf_url": f"https://huggingface.co/datasets/{LIBRARY_REPO}/blob/{LIBRARY_REVISION}/{hf_path}",
                "origin": "library_books_v5",
            }
        )
    all_library_pdfs = list(declared_pdfs) + list(archive_pdfs)
    for hf_path in archive_pdfs:
        am = archive_meta.get(hf_path) or {}
        dkey = str(am.get("domain_key") or _norm_domain("", hf_path))
        catalog_items.append(
            {
                "id": f"hf:{hf_path}",
                "source_id": am.get("sid") or hf_path.rsplit("/", 1)[-1].removesuffix(".pdf"),
                "title": str(am.get("title") or _pretty_title(hf_path)),
                "author": str(am.get("author") or "Open Access (HF Library_books)"),
                "domain_key": dkey,
                "domain": DOMAIN_LABELS[dkey],
                "source_type": _archive_source_type(hf_path),
                "license": "OPEN",
                "page_count": page_counts.get(hf_path),
                "passage_count": int(passages_by_hf[hf_path]),
                "extraction_status": extract_status.get(hf_path, "missing"),
                "hf_repo": LIBRARY_REPO,
                "hf_path": hf_path,
                "hf_revision": LIBRARY_REVISION,
                "open_url": f"/read?doc={hf_path}&page=1",
                "hf_url": f"https://huggingface.co/datasets/{LIBRARY_REPO}/blob/{LIBRARY_REVISION}/{hf_path}",
                "origin": "library_books_archive",
            }
        )
    catalog_items.extend(f2_catalog)

    catalog_out = args.out_dir / "catalog_manifest.json"
    catalog_out.write_text(
        json.dumps(
            {
                "schema_version": "blue_catalog_manifest_v2",
                "generated_at_utc": datetime.now(UTC).isoformat(),
                "library_repo": LIBRARY_REPO,
                "library_revision": LIBRARY_REVISION,
                "docs_repo": DOCS_REPO,
                "total_items": len(catalog_items),
                "library_books_total": len(all_library_pdfs),
                "library_books_v5_total": len(declared_pdfs),
                "library_books_archive_total": len(archive_pdfs),
                "library_books_with_passages": sum(1 for p in all_library_pdfs if passages_by_hf[p] > 0),
                "f2_open_resources": len(f2_catalog),
                "ocr_needed_pdfs": ocr_needed,
                "items": catalog_items,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )

    bundle_manifest = {
        "schema_version": "blue_serving_bundle_v2",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "library_repo": LIBRARY_REPO,
        "library_revision": LIBRARY_REVISION,
        "docs_repo": DOCS_REPO,
        "total_passages": len(all_passages),
        "library_books_total": len(all_library_pdfs),
        "library_books_v5_total": len(declared_pdfs),
        "library_books_archive_total": len(archive_pdfs),
        "library_books_with_passages": sum(1 for p in all_library_pdfs if passages_by_hf[p] > 0),
        "ocr_needed_pdfs": ocr_needed,
        "graph_stats": unified_graph["stats"],
        "files": {
            p.name: {"bytes": p.stat().st_size, "sha256": _sha256_file(p)}
            for p in (passages_out, graph_out, catalog_out)
        },
    }
    manifest_out = args.out_dir / "BUNDLE_MANIFEST.json"
    manifest_out.write_text(json.dumps(bundle_manifest, indent=2), encoding="utf-8")
    print(json.dumps(bundle_manifest, indent=2))

    if args.upload:
        print(f"Uploading blue_serving/ to {DOCS_REPO}...")
        api.upload_folder(
            folder_path=str(args.out_dir),
            path_in_repo="blue_serving",
            repo_id=DOCS_REPO,
            repo_type="dataset",
            commit_message=f"feat(blue): publish unified blue_serving bundle ({len(all_library_pdfs)} Library_books + canonical_f2)",
        )
        print(f"Uploading graph/okf_graph.json to {DOCS_REPO}...")
        api.upload_file(
            path_or_fileobj=str(graph_out),
            path_in_repo="graph/okf_graph.json",
            repo_id=DOCS_REPO,
            repo_type="dataset",
            commit_message="feat(blue): publish unified graph/okf_graph.json",
        )
        print("Upload complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
