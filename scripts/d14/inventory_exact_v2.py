"""Inventory exact hosted V2 bytes against the existing source-specific rights audit."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(
    "/home/pratay-karali/Downloads/"
    "93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52.jsonl"
)
EXPECTED_SHA = "93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52"
AUDIT = ROOT / "docs/reports/d14/D14_9_SOURCE_RIGHTS_AUDIT.csv"
OUT = ROOT / "docs/reports/d14/D14_10_EXACT_HOSTED_V2_RIGHTS_INVENTORY_NEW_V1.csv"
FIELDS = [
    "doc_id",
    "passages",
    "pdf_sha256_in_exact_v2",
    "title",
    "source_url",
    "source_version",
    "license_or_terms",
    "rights_evidence_url",
    "ingest_and_store",
    "display_excerpts",
    "redistribute_passages",
    "restrictions_or_unresolved",
    "final_recommendation",
    "audit_match",
]


def main() -> None:
    """Write one rights disposition per exact V2 document without guessing missing terms."""
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != EXPECTED_SHA:
        raise ValueError("Exact V2 object SHA-256 mismatch")
    with AUDIT.open(newline="") as file:
        audit = {row["doc_id"]: row for row in csv.DictReader(file)}
    rows = [json.loads(line) for line in SOURCE.open()]
    counts = Counter(row["doc_id"] for row in rows)
    hashes: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        hashes[row["doc_id"]].add(row["pdf_sha256"])
    if (
        len(rows) != 3025
        or len(counts) != 43
        or any(len(values) != 1 for values in hashes.values())
    ):
        raise ValueError("V2 record, document, or per-document hash invariant failed")
    with OUT.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        for doc_id in sorted(counts):
            source = audit.get(doc_id)
            writer.writerow(
                {
                    "doc_id": doc_id,
                    "passages": counts[doc_id],
                    "pdf_sha256_in_exact_v2": next(iter(hashes[doc_id])),
                    "title": source["title"] if source else "UNVERIFIED",
                    "source_url": source["source_url"] if source else "",
                    "source_version": source["source_version"] if source else "",
                    "license_or_terms": (
                        source["source_specific_license_or_terms"] if source else "UNRESOLVED"
                    ),
                    "rights_evidence_url": source["rights_evidence_url"] if source else "",
                    "ingest_and_store": source["ingest_and_store"] if source else "UNRESOLVED",
                    "display_excerpts": source["display_excerpts"] if source else "UNRESOLVED",
                    "redistribute_passages": (
                        source["redistribute_passages"] if source else "UNRESOLVED"
                    ),
                    "restrictions_or_unresolved": (
                        source["restrictions_or_unresolved"]
                        if source
                        else "Absent from D14.9 68-source audit; exact reuse rights unverified."
                    ),
                    "final_recommendation": "QUARANTINE_ACTIVE_V2_PASSAGES",
                    "audit_match": "MATCHED_D14_9_AUDIT" if source else "NEW_UNVERIFIED_V2_SOURCE",
                }
            )
    print(
        json.dumps(
            {
                "exact_v2_sha256": EXPECTED_SHA,
                "passages": len(rows),
                "documents": len(counts),
                "matched_prior_quarantine": sum(doc_id in audit for doc_id in counts),
                "new_unverified": sorted(set(counts) - set(audit)),
                "inventory_sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
