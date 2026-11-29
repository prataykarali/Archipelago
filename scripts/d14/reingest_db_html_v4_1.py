"""Re-ingest authoritative PostgreSQL and SQLite HTML into a versioned V4.1 draft."""

from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
OUT = ROOT / "data/artifacts/corpus_v4_1_rights_quality_draft"
RAW = ROOT / "data/artifacts/corpus_v3_d14/raw"
MIN_WORDS = 45
SOURCES = (
    {
        "doc_id": "d14_10_reingest/database_systems/postgresql16_html_20261129",
        "source_id": "postgresql16_official_html_20261129",
        "title": "PostgreSQL 16 Documentation: MVCC, Isolation, Indexes and WAL",
        "authors": "PostgreSQL Global Development Group",
        "domain": "Database Systems",
        "license": "PostgreSQL License",
        "license_url": "https://www.postgresql.org/about/licence/",
        "rights_evidence_url": "https://www.postgresql.org/about/licence/",
        "notice": "Portions Copyright © 1996-2026, The PostgreSQL Global Development Group; Portions Copyright © 1994, The Regents of the University of California. PostgreSQL documentation excerpted and adapted. Full license notice: https://www.postgresql.org/about/licence/",
        "raw_dir": "postgresql16_internals",
        "root_selector": "#docContent",
        "urls": (
            "https://www.postgresql.org/docs/16/mvcc-intro.html",
            "https://www.postgresql.org/docs/16/transaction-iso.html",
            "https://www.postgresql.org/docs/16/indexes-types.html",
            "https://www.postgresql.org/docs/16/wal-intro.html",
        ),
    },
    {
        "doc_id": "d14_10_reingest/database_systems/sqlite_html_20261129",
        "source_id": "sqlite_official_html_20261129",
        "title": "SQLite Documentation: File Format, Query Planner, WAL and Atomic Commit",
        "authors": "SQLite Project",
        "domain": "Database Systems",
        "license": "Public domain",
        "license_url": "https://www.sqlite.org/copyright.html",
        "rights_evidence_url": "https://www.sqlite.org/copyright.html",
        "notice": "SQLite Project documentation; the project states its authored documentation is dedicated to the public domain. Excerpted and section-linked from the named official pages.",
        "raw_dir": "sqlite_architecture",
        "root_selector": ".fancy",
        "urls": (
            "https://www.sqlite.org/fileformat2.html",
            "https://www.sqlite.org/queryplanner.html",
            "https://www.sqlite.org/wal.html",
            "https://www.sqlite.org/atomiccommit.html",
        ),
    },
)
SUPERSEDED_IDS = {
    "d14_oa/database_systems/postgresql16_core_internals.html",
    "d14_oa/database_systems/sqlite_architecture_docs.html",
}


def sha(data: bytes) -> str:
    """Return a SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, data: object) -> None:
    """Write a deterministic JSON artifact."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def source_files(source: dict) -> list[Path]:
    """Find the four exact retained authoritative HTML components."""
    files = sorted((RAW / source["raw_dir"]).glob("*.html"))
    if len(files) != len(source["urls"]):
        raise ValueError(f"Missing source components for {source['doc_id']}")
    return files


def extract(source: dict, file: Path, url: str, file_index: int) -> list[dict]:
    """Extract prose paragraphs with source-page and section locators."""
    soup = BeautifulSoup(file.read_bytes(), "html.parser")
    root = soup.select_one(source["root_selector"])
    if root is None:
        raise ValueError(f"Content root missing: {file}")
    if source["raw_dir"] == "postgresql16_internals":
        meta = soup.find("meta", property="og:url")
        if meta is None or meta.get("content") != url:
            raise ValueError(f"PostgreSQL version URL mismatch: {file}")
    rows = []
    section = soup.title.get_text(" ", strip=True) if soup.title else "Official documentation"
    anchor = ""
    for tag in root.find_all(["h1", "h2", "h3", "h4", "h5", "p"]):
        if tag.name != "p":
            section = " ".join(tag.get_text(" ", strip=True).split())
            nested_anchor = tag.find("a", attrs={"name": True})
            anchor = tag.get("id") or (nested_anchor.get("name") if nested_anchor else "")
            continue
        text = " ".join(tag.get_text(" ", strip=True).split())
        if len(text.split()) < MIN_WORDS or text.startswith("This page was last updated"):
            continue
        if any(marker in text for marker in ("\x00", "�")):
            continue
        paragraph_index = len(rows) + 1
        passage_id = (
            "v4_1:" + sha(f"{source['doc_id']}|{file_index}|{paragraph_index}".encode())[:24]
        )
        source_url = f"{url}#{anchor}" if anchor else url
        rows.append(
            {
                "corpus_version": "corpus_v4_1_rights_quality_draft",
                "passage_id": passage_id,
                "doc_id": source["doc_id"],
                "source_id": source["source_id"],
                "source_title": source["title"],
                "authors": source["authors"],
                "domain": source["domain"],
                "secondary_domains": [],
                "license": source["license"],
                "license_url": source["license_url"],
                "rights_evidence_url": source["rights_evidence_url"],
                "attribution_notice": source["notice"],
                "source_url": source_url,
                "source_version": "2026-11-29 verified official HTML snapshot",
                "source_file_sha256": sha(file.read_bytes()),
                "section_title": section,
                "structural_class": "BODY",
                "word_count": len(text.split()),
                "concept_ids": [],
                "text": text,
                "text_sha256": sha(text.encode()),
            }
        )
    return rows


def main() -> None:
    """Preserve V4 bytes while writing new source records and passage files."""
    OUT.mkdir(parents=True, exist_ok=True)
    parent_manifest = json.loads((PARENT / "manifest.json").read_text())
    parent_inventory = json.loads((PARENT / "source_inventory.json").read_text())
    inventory = [x for x in parent_inventory if x["doc_id"] not in SUPERSEDED_IDS]
    passages = []
    for line in (PARENT / "passages.jsonl").open():
        passage = json.loads(line)
        if passage["doc_id"] not in SUPERSEDED_IDS:
            passage["corpus_version"] = "corpus_v4_1_rights_quality_draft"
            passages.append(passage)
    for source in SOURCES:
        files = source_files(source)
        component_hashes = {
            url: sha(file.read_bytes()) for file, url in zip(files, source["urls"], strict=True)
        }
        inventory.append(
            {
                "doc_id": source["doc_id"],
                "title": source["title"],
                "source_url": source["urls"][0],
                "source_version": "2026-11-29 verified official HTML snapshot",
                "source_artifact_sha256": sha(
                    json.dumps(component_hashes, sort_keys=True).encode()
                ),
                "component_hashes": component_hashes,
                "license": source["license"],
                "license_url": source["license_url"],
                "rights_evidence_url": source["rights_evidence_url"],
                "ingest_and_store": "YES",
                "display_excerpts": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "redistribute_passages": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "notice": source["notice"],
                "recommendation": "DRAFT_INCLUDE",
            }
        )
        for index, (file, url) in enumerate(zip(files, source["urls"], strict=True)):
            passages.extend(extract(source, file, url, index))
    passage_file = OUT / "passages.jsonl"
    passage_file.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in passages)
    )
    index = [
        {
            "passage_id": row["passage_id"],
            "doc_id": row["doc_id"],
            "domain": row["domain"],
            "text_sha256": row["text_sha256"],
        }
        for row in passages
    ]
    counts = Counter(row["doc_id"] for row in passages)
    domain_docs: dict[str, set[str]] = defaultdict(set)
    for row in passages:
        domain_docs[row["domain"]].add(row["doc_id"])
    write_json(OUT / "source_inventory.json", inventory)
    write_json(OUT / "passage_index.json", index)
    write_json(
        OUT / "passage_hashes.json",
        {row["passage_id"]: row["text_sha256"] for row in passages},
    )
    write_json(
        OUT / "domain_coverage.json",
        {
            domain: {
                "documents": sorted(docs),
                "document_count": len(docs),
                "passage_count": sum(counts[doc] for doc in docs),
            }
            for domain, docs in sorted(domain_docs.items())
        },
    )
    exclusions = json.loads((PARENT / "excluded_sources.json").read_text())
    exclusions.extend(
        {
            "doc_id": doc_id,
            "recommendation": "SUPERSEDED_BY_VERIFIED_COMPONENT_REINGEST",
            "reason": "Historical aggregate source hash not reproducible from retained component files.",
        }
        for doc_id in sorted(SUPERSEDED_IDS)
    )
    write_json(OUT / "excluded_sources.json", exclusions)
    write_json(
        OUT / "manifest.json",
        {
            "status": "DRAFT_INCOMPLETE_NOT_FOR_STAGING",
            "corpus_version": "corpus_v4_1_rights_quality_draft",
            "parent_corpus_sha256": parent_manifest["passages_sha256"],
            "passages_sha256": sha(passage_file.read_bytes()),
            "passage_index_sha256": sha((OUT / "passage_index.json").read_bytes()),
            "source_inventory_sha256": sha((OUT / "source_inventory.json").read_bytes()),
            "documents": len(counts),
            "passages": len(passages),
            "domains": len(domain_docs),
            "source_document_counts": dict(sorted(counts.items())),
            "reingested_source_ids": [source["doc_id"] for source in SOURCES],
            "source_file_rule": "Exact official HTML bytes matched retained components on 2026-11-29; no historical aggregate hash match claimed.",
        },
    )


if __name__ == "__main__":
    main()
