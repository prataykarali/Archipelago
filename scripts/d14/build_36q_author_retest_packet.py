"""Prepare the original 36 diagnostic queries for blank primary-author retesting."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = Path(
    "/home/pratay-karali/Desktop/archipelago-sigir-demo/outputs/d11-a-author-diagnostic/"
    "D11_A_AUTHOR_DIAGNOSTIC_WORKSHEET.xlsx"
)
REGISTERED_SHA = "30ddfbee8b57c263beede4524fa9738b822a4fdfe762c96dfc66bdac6389df08"
QUERIES = ROOT / "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv"
OUT = ROOT / "docs/reports/d14/D14_10_ORIGINAL_36Q_AUTHOR_RETEST_PACKET_NEW_V1.csv"
FIELDS = [
    "query_id",
    "domain",
    "question_type",
    "query",
    "historical_expected_reference_note_unverified",
    "hosted_corpus_sha256",
    "hosted_graph_sha256",
    "response_complete",
    "citation_passage_ids",
    "source_and_page_checked",
    "reader_navigation_checked",
    "graph_direction_checked",
    "coverage_signal_checked",
    "human_answer_correct",
    "human_evidence_relevant",
    "human_citation_supported",
    "human_graph_valid",
    "human_notes",
]


def main() -> None:
    """Write only the original prompts and empty retest fields."""
    if hashlib.sha256(ORIGINAL.read_bytes()).hexdigest() != REGISTERED_SHA:
        raise ValueError("Protected diagnostic worksheet does not match registered SHA-256")
    with QUERIES.open(newline="") as file:
        source_rows = list(csv.DictReader(file))
    if len(source_rows) != 36 or len({row["query_id"] for row in source_rows}) != 36:
        raise ValueError("Original 36-query reference does not contain 36 distinct IDs")
    with OUT.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        for row in source_rows:
            writer.writerow(
                {
                    "query_id": row["query_id"],
                    "domain": row["domain"],
                    "question_type": row["question_type"],
                    "query": row["query"],
                    "historical_expected_reference_note_unverified": row["expected_reference_note"],
                }
            )
    print(f"Prepared {len(source_rows)} blank author retest rows: {OUT}")


if __name__ == "__main__":
    main()
