"""Create a deterministic, unjudged V4 passage-quality review packet."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
)
SAMPLE_PER_SOURCE = 12
MIN_WORDS = 35
BOUNDARY_WORDS = frozenset({"and", "or", "the", "of", "for", "to", "with", "a", "an"})
REVIEW_FIELDS = (
    "human_usable",
    "human_boundary_ok",
    "human_math_ok",
    "human_page_or_section_ok",
    "human_third_party_ok",
    "human_notes",
)


def digest(data: bytes) -> str:
    """Return SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def flags(text: str) -> list[str]:
    """Flag likely extraction defects for human review, without judging validity."""
    result = []
    words = text.split()
    if len(words) < MIN_WORDS:
        result.append("SHORT")
    if "�" in text or "\x00" in text:
        result.append("CORRUPT_CHARACTER")
    if re.search(r"(?:\.\s*){5,}", text):
        result.append("TOC_DOT_LEADER")
    if re.search(r"\b(?:INDEX|CONTENTS|BIBLIOGRAPHY|REFERENCES)\b", text[:100]):
        result.append("NAVIGATION_OR_BACK_MATTER")
    if re.search(r"\b(?:Exercise|Exercises|Answer of exercise)\b", text[:130], re.I):
        result.append("EXERCISE_OR_SOLUTION")
    if words and words[-1].strip(".,:;!?()[]").lower() in BOUNDARY_WORDS:
        result.append("LIKELY_TRUNCATED_END")
    if text.count("$") % 2 or text.count("\\(") != text.count("\\)"):
        result.append("MATH_DELIMITER")
    if re.search(r"\b(?:Copyright ©|All rights reserved|Photo Stock|Image credit)\b", text, re.I):
        result.append("THIRD_PARTY_OR_NOTICE")
    return result


def sample_indices(passages: list[dict]) -> list[int]:
    """Select source boundaries plus stable hash-ranked and flagged records."""
    if not passages:
        return []
    chosen = {0, len(passages) // 2, len(passages) - 1}
    flagged = [i for i, passage in enumerate(passages) if flags(str(passage.get("text") or ""))]
    for i in sorted(flagged, key=lambda j: digest(passages[j]["passage_id"].encode())):
        if len(chosen) >= SAMPLE_PER_SOURCE // 2:
            break
        chosen.add(i)
    for i in sorted(range(len(passages)), key=lambda j: digest(passages[j]["passage_id"].encode())):
        if len(chosen) >= SAMPLE_PER_SOURCE:
            break
        chosen.add(i)
    return sorted(chosen)


def main() -> None:
    """Write packet and automated diagnostics tied to the current corpus bytes."""
    passage_file = ARTIFACTS / "passages.jsonl"
    passages = [json.loads(line) for line in passage_file.open()]
    by_source: dict[str, list[dict]] = defaultdict(list)
    by_domain: dict[str, set[str]] = defaultdict(set)
    text_hashes: Counter[str] = Counter()
    all_flags: Counter[str] = Counter()
    for passage in passages:
        by_source[passage["doc_id"]].append(passage)
        by_domain[passage["domain"]].add(passage["doc_id"])
        text_hashes[passage["text_sha256"]] += 1
        all_flags.update(flags(passage["text"]))
    packet = []
    for doc_id, source_passages in sorted(by_source.items()):
        for index in sample_indices(source_passages):
            passage = source_passages[index]
            packet.append(
                {
                    "doc_id": doc_id,
                    "domain": passage["domain"],
                    "passage_id": passage["passage_id"],
                    "source_title": passage["source_title"],
                    "source_url": passage["source_url"],
                    "page_number": passage.get("page_number", ""),
                    "section_title": passage.get("section_title", ""),
                    "text_sha256": passage["text_sha256"],
                    "automated_flags": "|".join(flags(passage["text"])),
                    "text": passage["text"],
                    **dict.fromkeys(REVIEW_FIELDS, ""),
                }
            )
    packet_path = ARTIFACTS / "passage_quality_review_NEW_V1.csv"
    with packet_path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(packet[0]))
        writer.writeheader()
        writer.writerows(packet)
    diagnostics = {
        "status": "AUTOMATED_TRIAGE_AND_BLANK_HUMAN_PACKET",
        "corpus_sha256": digest(passage_file.read_bytes()),
        "packet_sha256": digest(packet_path.read_bytes()),
        "passages": len(passages),
        "sources": len(by_source),
        "domains": len(by_domain),
        "packet_rows": len(packet),
        "sample_rows_by_source": dict(sorted(Counter(row["doc_id"] for row in packet).items())),
        "automated_flag_counts": dict(sorted(all_flags.items())),
        "duplicate_text_hash_groups": sum(count > 1 for count in text_hashes.values()),
        "domains_with_source_counts": {
            domain: len(sources) for domain, sources in sorted(by_domain.items())
        },
        "limitations": [
            "Flags are heuristics, not human judgments or semantic evidence validation.",
            "Blank review fields must be completed by an authorized human reviewer.",
            "A clean flag set cannot establish extraction, license, or scientific correctness.",
        ],
    }
    (ARTIFACTS / "passage_quality_diagnostics_NEW_V1.json").write_text(
        json.dumps(diagnostics, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
