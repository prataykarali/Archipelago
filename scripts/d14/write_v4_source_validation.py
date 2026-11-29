"""Refresh source validation status from the current draft inventory."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
PRIOR = ROOT / "docs/reports/d14/D14_10_V4_SOURCE_VALIDATION_STATUS_NEW_V1.json"
OUT = ROOT / "docs/reports/d14/D14_10_V4_SOURCE_VALIDATION_STATUS_NEW_V2.json"


def sha(data: bytes) -> str:
    """Return a SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def artifact_status(record: dict[str, object], prior: dict[str, str]) -> str:
    """Check pinned source bytes where retained locally."""
    doc_id = str(record["doc_id"])
    if doc_id in prior and doc_id.startswith("d14_oa/"):
        return prior[doc_id]
    raw = CORPUS / "raw"
    if "component_hashes" in record:
        hashes = record["component_hashes"]
        assert isinstance(hashes, dict)
        repo = {
            "d2l_attention_linear_regression": "d2l-en",
            "oeh_process_memory": "operating-systems",
            "owasp_crypto_storage": "CheatSheetSeries",
            "twelve_factor_app": "12factor",
        }[doc_id.split("/")[-1]]
        for path, expected in hashes.items():
            component = raw / f"{repo}__{str(path).replace('/', '__')}"
            if not component.is_file() or sha(component.read_bytes()) != expected:
                return "PINNED_COMPONENT_MISSING_OR_MISMATCHED"
        combined = sha(json.dumps(hashes, sort_keys=True).encode())
        return (
            "MATCHED_ALL_PINNED_COMPONENT_FILES"
            if combined == record["source_artifact_sha256"]
            else "COMPONENT_AGGREGATE_MISMATCH"
        )
    files = {
        "bonaventure_2011": "bonaventure_networking_2011.pdf",
        "burke_2018": "burke_theory_of_computation_2018.pdf",
        "openintro_os4_2019": "openintro_statistics_os4.pdf",
        "burch_virtual_memory_2012": "carl_burch_virtual_memory_2012.html",
    }
    candidate = raw / files[doc_id.split("/")[-1]]
    return (
        "MATCHED_EXACT_LOCAL_ARTIFACT"
        if candidate.is_file() and sha(candidate.read_bytes()) == record["source_artifact_sha256"]
        else "PINNED_ARTIFACT_MISSING_OR_MISMATCHED"
    )


def main() -> None:
    """Write an evidence-bound status record for every current source."""
    inventory = json.loads((CORPUS / "source_inventory.json").read_text())
    manifest = json.loads((CORPUS / "manifest.json").read_text())
    old = json.loads(PRIOR.read_text())
    old_status = {row["doc_id"]: row["artifact_status"] for row in old["records"]}
    rows = []
    for source in inventory:
        rows.append(
            {
                "doc_id": source["doc_id"],
                "title": source["title"],
                "source_url": source["source_url"],
                "source_version": source["source_version"],
                "source_artifact_sha256": source["source_artifact_sha256"],
                "artifact_status": artifact_status(source, old_status),
                "license": source["license"],
                "license_url": source["license_url"],
                "rights_evidence_url": source["rights_evidence_url"],
                "attribution_notice": source["notice"],
                "ingest_store": source["ingest_and_store"],
                "display_excerpts": source["display_excerpts"],
                "redistribute_passages": source["redistribute_passages"],
                "third_party_review": "PENDING_PASSAGE_LEVEL",
                "extraction_review": "AUTOMATED_TRIAGE_ONLY_HUMAN_REVIEW_PENDING",
                "final_recommendation": "DRAFT_ONLY_NOT_FOR_STAGING",
            }
        )
    report = {
        "status": "SOURCE_HASHES_CHECKED_RIGHTS_AND_EXTRACTION_REVIEW_INCOMPLETE",
        "corpus_sha256": manifest["passages_sha256"],
        "source_count": len(rows),
        "records": rows,
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
