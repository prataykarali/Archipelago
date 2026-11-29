"""Build a conservative, versioned retest corpus from reviewed V4.2 source records."""

from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "data/artifacts/corpus_v4_2_rights_quality_draft"
OUT = ROOT / "data/artifacts/corpus_v4_3_minimum_retest_candidate"
VERSION = "corpus_v4_3_minimum_retest_candidate"
INCLUDED = {
    "d14_10_new/ai_ml/d2l_attention_linear_regression",
    "d14_10_new/information_security/owasp_crypto_storage",
    "d14_10_new/operating_systems/burch_virtual_memory_2012",
    "d14_10_new/operating_systems/oeh_process_memory",
    "d14_10_new/software_engineering/twelve_factor_app",
    "d14_10_reingest/database_systems/postgresql16_html_20261129",
    "d14_10_reingest/database_systems/sqlite_html_20261129",
}
PG = "d14_10_reingest/database_systems/postgresql16_html_20261129"
MIT = "d14_10_new/software_engineering/twelve_factor_app"
PG_LICENSE = ROOT / "scripts/d14/licenses/POSTGRESQL_LICENSE_20261129.txt"
MIT_LICENSE = ROOT / "data/artifacts/corpus_v4_rights_verified_draft/raw/12factor__LICENSE"
MIN_WORDS = 45
MAX_WORDS = 250
BAD_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f�]")
NON_PROSE = re.compile(
    r"(?:^\s*(?:[-*]|\d+[.)])\s|\b(?:Figure|Table|Exercise|Exercises|Solution|Solutions)\s+\d|"
    r":cite[t]?:|!\[|<img|<table|\\begin\{|\\end\{|\$\$|"
    r"\b(?:reprinted|adapted)\s+from\b)",
    re.I,
)
TOC = re.compile(r"(?:\.{4,}\s*\d+|\btable\s+of\s+contents\b)", re.I)


def sha(data: bytes) -> str:
    """Return a SHA-256 digest."""
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    """Write deterministic JSON."""
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def reject_reason(passage: dict) -> str:
    """Conservatively exclude passages with reproducible non-prose indicators."""
    text = passage["text"].strip()
    if passage["doc_id"] not in INCLUDED:
        return "SOURCE_NOT_CLEARED_FOR_MINIMUM_RETEST"
    if passage.get("structural_class") != "BODY":
        return "NOT_BODY_PROSE"
    if BAD_CHARS.search(text):
        return "CONTROL_OR_REPLACEMENT_CHARACTER"
    if NON_PROSE.search(text) or TOC.search(text):
        return "NON_PROSE_OR_THIRD_PARTY_RISK_MARKER"
    if text.count("$") % 2 or text.count("\\(") != text.count("\\)"):
        return "UNBALANCED_MATH_DELIMITER"
    words = len(text.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        return "PASSAGE_LENGTH_OUTSIDE_PROSE_WINDOW"
    if not text.endswith((".", "!", "?", ".”", "!”", "?”")):
        return "INCOMPLETE_SENTENCE_END"
    if not str(passage.get("source_url") or "").startswith("https://"):
        return "MISSING_HTTPS_SOURCE_URL"
    return ""


def notice_for(source: dict, pg_license: str, mit_license: str) -> str:
    """Attach exact copy obligations or source-specific CC adaptation terms."""
    doc_id = source["doc_id"]
    if doc_id == PG:
        return (
            "PostgreSQL 16 documentation excerpt selected and layout-normalized by "
            "Archipelago on 2026-11-29. Full required PostgreSQL License notice follows:\n\n"
            + pg_license
        )
    if doc_id == MIT:
        return (
            "The Twelve-Factor App excerpt selected and layout-normalized by Archipelago. "
            "Full MIT copyright and license notice follows:\n\n" + mit_license
        )
    if "CC BY-SA" in source["license"]:
        return (
            source["notice"]
            + " Selection and layout normalization by Archipelago, 2026-11-29. "
            + "The adapted passage is offered under the same ShareAlike license: "
            + source["license_url"]
        )
    return source["notice"] + " Selection and layout normalization by Archipelago, 2026-11-29."


def main() -> None:
    """Write a final bounded corpus, exact exclusions, notices, and manifest."""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "LICENSES").mkdir(exist_ok=True)
    pg_license = PG_LICENSE.read_text()
    mit_license = MIT_LICENSE.read_text()
    if "paragraph and the following two paragraphs" not in pg_license:
        raise ValueError("Incomplete PostgreSQL license snapshot")
    if "Copyright (c) 2012 Adam Wiggins" not in mit_license:
        raise ValueError("MIT copyright notice mismatch")
    (OUT / "LICENSES/POSTGRESQL_LICENSE.txt").write_text(pg_license)
    (OUT / "LICENSES/TWELVE_FACTOR_MIT_LICENSE.txt").write_text(mit_license)
    inventory = json.loads((PARENT / "source_inventory.json").read_text())
    sources = {row["doc_id"]: row for row in inventory}
    if not sources.keys() >= INCLUDED:
        raise ValueError("Required source record absent")
    included_sources = []
    for doc_id in sorted(INCLUDED):
        source = dict(sources[doc_id])
        source["notice"] = notice_for(source, pg_license, mit_license)
        source["display_excerpts"] = "YES_WITH_ATTACHED_NOTICE"
        source["redistribute_passages"] = "YES_WITH_ATTACHED_NOTICE"
        source["recommendation"] = "INCLUDE_MINIMUM_RETEST"
        included_sources.append(source)
    source_map = {row["doc_id"]: row for row in included_sources}
    retained = []
    quarantine = []
    for line in (PARENT / "passages.jsonl").open():
        passage = json.loads(line)
        reason = reject_reason(passage)
        if reason:
            quarantine.append(
                {
                    "passage_id": passage["passage_id"],
                    "doc_id": passage["doc_id"],
                    "text_sha256": passage["text_sha256"],
                    "reason": reason,
                }
            )
            continue
        passage["corpus_version"] = VERSION
        passage["attribution_notice"] = source_map[passage["doc_id"]]["notice"]
        passage["license"] = source_map[passage["doc_id"]]["license"]
        passage["license_url"] = source_map[passage["doc_id"]]["license_url"]
        passage["rights_evidence_url"] = source_map[passage["doc_id"]]["rights_evidence_url"]
        retained.append(passage)
    count = Counter(row["doc_id"] for row in retained)
    included_sources = [source for source in included_sources if count[source["doc_id"]]]
    excluded_sources = [
        {
            "doc_id": source["doc_id"],
            "reason": (
                "PDF extraction or third-party material not cleared for minimum retest"
                if source["doc_id"].endswith(".pdf")
                or source["doc_id"]
                in {
                    "d14_10_new/networking/bonaventure_2011",
                    "d14_10_new/automata/burke_2018",
                    "d14_10_new/statistics/openintro_os4_2019",
                }
                else "Reference/code material not selected for minimum retest"
            ),
        }
        for source in inventory
        if source["doc_id"] not in count
    ]
    passage_file = OUT / "passages.jsonl"
    passage_file.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in retained)
    )
    write_json(OUT / "source_inventory.json", included_sources)
    write_json(OUT / "excluded_sources.json", excluded_sources)
    write_json(OUT / "quarantine_decisions.json", quarantine)
    write_json(
        OUT / "passage_index.json",
        [
            {
                "passage_id": row["passage_id"],
                "doc_id": row["doc_id"],
                "domain": row["domain"],
                "text_sha256": row["text_sha256"],
            }
            for row in retained
        ],
    )
    write_json(
        OUT / "passage_hashes.json",
        {row["passage_id"]: row["text_sha256"] for row in retained},
    )
    domains: dict[str, set[str]] = defaultdict(set)
    for row in retained:
        domains[row["domain"]].add(row["doc_id"])
    write_json(
        OUT / "domain_coverage.json",
        {
            domain: {
                "documents": sorted(docs),
                "document_count": len(docs),
                "passage_count": sum(count[doc] for doc in docs),
            }
            for domain, docs in sorted(domains.items())
        },
    )
    write_json(
        OUT / "manifest.json",
        {
            "status": "FINAL_MINIMUM_RETEST_CANDIDATE_NOT_ACTIVATED",
            "corpus_version": VERSION,
            "parent_corpus_sha256": sha((PARENT / "passages.jsonl").read_bytes()),
            "passages_sha256": sha(passage_file.read_bytes()),
            "passage_index_sha256": sha((OUT / "passage_index.json").read_bytes()),
            "source_inventory_sha256": sha((OUT / "source_inventory.json").read_bytes()),
            "quarantine_decisions_sha256": sha((OUT / "quarantine_decisions.json").read_bytes()),
            "license_file_sha256": {
                path.name: sha(path.read_bytes()) for path in sorted((OUT / "LICENSES").iterdir())
            },
            "graph_sha256": sha(
                (ROOT / "host_inference/fixtures/okf_graph_v2_d14.json").read_bytes()
            ),
            "documents": len(count),
            "passages": len(retained),
            "domains": len(domains),
            "source_document_counts": dict(sorted(count.items())),
            "excluded_source_count": len(excluded_sources),
            "excluded_passage_count": len(quarantine),
            "extraction_rule": "Strict body prose selection from V4.2; no PDF or code-reference source redistribution; no text rewriting.",
        },
    )
    print(json.dumps(json.loads((OUT / "manifest.json").read_text()), sort_keys=True))


if __name__ == "__main__":
    main()
