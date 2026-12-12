"""Corpus coverage audit (§2, §13) — measures the real gap, never assumes it is zero.

Compares what the running application actually serves against what the authoritative
Hugging Face dataset actually contains:

  1. active corpus: version, checksum verification, document count, domains
     (read through the REAL routes, so it is what a user sees)
  2. dataset inventory: PDF paths in Prataykarali/Library_books at the pinned revision
  3. the difference, reported explicitly

Exit codes:
  0  every dataset document is represented in the served catalog
  2  a gap exists (reported in full — this is the expected state while the V5 corpus
     is blocked by the FIX01H rights gate with production_allowlist = 0)
  1  the audit could not run (missing app, missing token, network failure)

Usage:
    ARCHIPELAGO_AUTH_REQUIRED=0 PYTHONPATH=host_inference \
        .venv/bin/python scripts/audit_corpus_coverage.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

LIBRARY_REPO = "Prataykarali/Library_books"
HF_API = "https://huggingface.co/api/datasets"
PDF_SUFFIX = ".pdf"


def _served_catalog() -> dict:
    """What the application actually serves, read through its own routes."""
    from hostapp.factory import create_app

    app = create_app()
    client = app.test_client()
    catalog = client.get("/api/catalog/all")
    readiness = client.get("/api/readiness")
    payload = catalog.get_json(silent=True) or {}
    ready = readiness.get_json(silent=True) or {}
    return {
        "status": catalog.status_code,
        "corpus_version": payload.get("corpus_version"),
        "total": payload.get("total"),
        "documents": payload.get("documents") or [],
        "domains": [d.get("label") for d in (payload.get("domains") or [])],
        "candidate_passages": ready.get("candidate_passages"),
    }


def _dataset_pdfs(token: str, revision: str) -> list[str]:
    """PDF paths in the dataset at a pinned revision (Tree API, recursive)."""
    import requests

    url = f"{HF_API}/{LIBRARY_REPO}/tree/{revision}?recursive=true"
    resp = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=60)
    resp.raise_for_status()
    rows = resp.json()
    return sorted(
        row["path"]
        for row in rows
        if row.get("type") == "file" and str(row.get("path", "")).lower().endswith(PDF_SUFFIX)
    )


def main() -> int:
    # The app loads host_inference/.env (and root .env) itself; do the same before
    # reading HF_TOKEN, otherwise a configured token looks unset to this audit.
    from hostapp.config import load_env

    load_env()
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        print("FAIL: HF_TOKEN is not set (private dataset) — cannot verify the inventory")
        return 1

    from hf_revision import LIBRARY_REVISION

    print("Corpus coverage audit")
    print(f"  dataset      : {LIBRARY_REPO}")
    print(f"  revision     : {LIBRARY_REVISION}")

    served = _served_catalog()
    print(f"  served status: HTTP {served['status']}")
    print(f"  corpus       : {served['corpus_version'] or 'none (legacy path)'}")
    print(f"  served docs  : {served['total']}")
    print(f"  served domains ({len(served['domains'])}): {served['domains']}")
    passages = served.get("candidate_passages") or {}
    if passages:
        print(
            "  candidate    : version="
            f"{passages.get('corpus_version')} verified={passages.get('checksum_verified')} "
            f"records={passages.get('passage_count')}"
        )

    try:
        dataset = _dataset_pdfs(token, LIBRARY_REVISION)
    except Exception as exc:  # noqa: BLE001 - audit must report, not crash
        print(f"FAIL: dataset inventory unavailable: {type(exc).__name__}: {exc}")
        return 1

    print(f"  dataset PDFs : {len(dataset)}")

    # Pearson catalogue records are dataset-backed by ISBN, not by a PDF path, so they are
    # verified against catalogs/pearson_bookshelf.json rather than the PDF inventory (§3/§5).
    from library_registry import is_dataset_pdf, load_dataset_inventory, pearson_eligibility

    inventory = load_dataset_inventory()
    documents = [d for d in (served.get("documents") or []) if isinstance(d, dict)]
    dataset_names = {Path(p).name for p in dataset}
    served_names = {Path(str(d.get("id"))).name for d in documents}

    backed_extra: list[str] = []
    unbacked_extra: list[str] = []
    for doc in documents:
        name = Path(str(doc.get("id"))).name
        if name in dataset_names:
            continue
        if doc.get("is_pearson"):
            eligible, _reason = pearson_eligibility(doc, inventory)
            (backed_extra if eligible else unbacked_extra).append(name)
        elif is_dataset_pdf(doc.get("id"), inventory):
            backed_extra.append(name)
        else:
            unbacked_extra.append(name)

    missing = sorted(dataset_names - served_names)
    extra = sorted(unbacked_extra)

    print("")
    print(f"  represented  : {len(dataset_names & served_names)}/{len(dataset_names)}")
    print(f"  missing      : {len(missing)}")
    print(f"  served-but-not-in-dataset: {len(extra)}")

    report = {
        "dataset_repo": LIBRARY_REPO,
        "dataset_revision": LIBRARY_REVISION,
        "served_total": served.get("total"),
        "served_domains": served.get("domains"),
        "dataset_pdf_count": len(dataset),
        "represented": len(dataset_names & served_names),
        "missing_count": len(missing),
        "missing_sample": missing[:20],
        "catalog_backed_by_isbn": len(backed_extra),
        "closed_world_ok": not extra,
        "served_not_in_dataset": extra,
    }
    out = REPO_ROOT / "docs/reports/cleansing/corpus_coverage_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")

    if extra:
        print("")
        print(f"CLOSED-WORLD VIOLATION — {len(extra)} served document(s) are not backed by the dataset (§3).")
        print(f"  evidence: {out.relative_to(REPO_ROOT)}")
        return 2

    print("")
    print(f"CLOSED WORLD OK — every served document is dataset-backed ({len(backed_extra)} via ISBN catalogue records).")

    if missing:
        print(f"COVERAGE INCOMPLETE (exit 2) — {len(missing)} dataset document(s) are not served.")
        print(
            "  Activating V5 requires the FIX01H rights gate: production_allowlist = 0 blocks"
            " all of them today, so this gap is an owner/rights decision, not a code defect."
        )
        print(f"  evidence: {out.relative_to(REPO_ROOT)}")
        return 2

    print("")
    print("COVERAGE OK — every dataset document is represented.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
