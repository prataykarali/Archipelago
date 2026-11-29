"""Verify new D14.10 artifacts without opening the held-out benchmark."""

from __future__ import annotations

from collections import Counter
import csv
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
REPORT = ROOT / "docs/reports/d14/D14_10_DEVELOPMENT_REGRESSION_TRACE_NEW_V1.json"
PACKET = ROOT / "docs/reports/d14/D14_10_GRAPH_REVIEW_PACKET_NEW_V2.csv"
CHALLENGE = ROOT / "docs/reports/d14/D14_10_EIGHT_QUERY_DEV_CHALLENGE_NEW_V1.json"


def digest(path: Path) -> str:
    """Compute a file's SHA-256."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    """Record actual local structural checks and their limits."""
    manifest = json.loads((CORPUS / "manifest.json").read_text())
    inventory = json.loads((CORPUS / "source_inventory.json").read_text())
    passage_index = json.loads((CORPUS / "passage_index.json").read_text())
    excluded = json.loads((CORPUS / "excluded_sources.json").read_text())
    challenge = json.loads(CHALLENGE.read_text())
    packet = list(csv.DictReader(PACKET.open()))
    passages = [json.loads(line) for line in (CORPUS / "passages.jsonl").open()]
    included_ids = {source["doc_id"] for source in inventory}
    excluded_ids = {source["doc_id"] for source in excluded}
    passage_ids = [passage["passage_id"] for passage in passages]
    tests = {
        "manifest_passage_hash": digest(CORPUS / "passages.jsonl") == manifest["passages_sha256"],
        "manifest_index_hash": digest(CORPUS / "passage_index.json")
        == manifest["passage_index_sha256"],
        "manifest_inventory_hash": digest(CORPUS / "source_inventory.json")
        == manifest["source_inventory_sha256"],
        "passage_count": len(passages) == manifest["passages"],
        "document_count": len(included_ids) == manifest["documents"],
        "passage_ids_unique": len(set(passage_ids)) == len(passages),
        "index_exact_order": passage_ids == [row["passage_id"] for row in passage_index],
        "text_hashes": all(
            hashlib.sha256(passage["text"].encode()).hexdigest() == passage["text_sha256"]
            for passage in passages
        ),
        "no_excluded_documents": all(
            passage["doc_id"] in included_ids and passage["doc_id"] not in excluded_ids
            for passage in passages
        ),
        "all_passages_have_rights_links": all(
            passage.get("source_url")
            and passage.get("rights_evidence_url")
            and passage.get("attribution_notice")
            for passage in passages
        ),
        "graph_packet_120_rows": len(packet) == 120,
        "graph_packet_judgments_blank": all(
            not any(
                row[key]
                for key in (
                    "human_validity",
                    "human_direction",
                    "human_notes",
                    "reviewer_id",
                    "reviewed_at",
                )
            )
            for row in packet
        ),
        "challenge_eight_new_exposed": len(challenge["queries"]) == 8
        and challenge["status"] == "NEWLY_GENERATED_EXPOSED_DEVELOPMENT_ONLY",
    }
    REPORT.write_text(
        json.dumps(
            {
                "status": "NEW_LOCAL_STRUCTURAL_TRACE_NOT_HISTORICAL_REGRESSION",
                "recorded_at_utc": datetime.now(UTC).isoformat(),
                "tests": tests,
                "passed": sum(tests.values()),
                "total": len(tests),
                "corpus_status": manifest["status"],
                "corpus_sha256": manifest["passages_sha256"],
                "corpus_domains": manifest["domains"],
                "corpus_uncovered_domains": manifest["uncovered_domains"],
                "sampled_graph_relations": dict(Counter(row["relation"] for row in packet)),
                "limits": [
                    "Exposed eight-query lexical retrieval is recorded separately; no V4 generation, citation, reader-navigation, or authenticated B6 test was run.",
                    "No held-out evaluation or independent leakage verification was performed.",
                    "Hosted readiness remains V2 while suggestions advertise V3; V4 is not activated.",
                ],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    if not all(tests.values()):
        raise SystemExit("D14.10 local structural verification failed")


if __name__ == "__main__":
    main()
