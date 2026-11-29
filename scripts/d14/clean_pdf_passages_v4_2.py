"""Make a versioned PDF extraction cleanup draft without altering historical corpora."""

from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "data/artifacts/corpus_v4_1_rights_quality_draft"
OUT = ROOT / "data/artifacts/corpus_v4_2_rights_quality_draft"
RAW = ROOT / "data/artifacts/corpus_v4_rights_verified_draft/raw"
PDFS = (
    ("d14_10_new/networking/bonaventure_2011", "bonaventure_networking_2011.pdf", 7, 262),
    ("d14_10_new/automata/burke_2018", "burke_theory_of_computation_2018.pdf", 5, 84),
    ("d14_10_new/statistics/openintro_os4_2019", "openintro_statistics_os4.pdf", 8, 383),
)
PDF_IDS = {entry[0] for entry in PDFS}
MIN_WORDS = 55
MAX_WORDS = 190
BAD_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f�]")
EXERCISE = re.compile(r"\b(?:exercise|exercises|solution|solutions)\b", re.I)
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[“])")


def sha(data: bytes) -> str:
    """Return a SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, data: object) -> None:
    """Write deterministic JSON."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def quarantine_reason(text: str) -> str:
    """Name only machine-detectable defects selected for conservative exclusion."""
    if BAD_CONTROL.search(text):
        return "CONTROL_OR_REPLACEMENT_CHARACTER"
    if text.count("$") % 2 or text.count("\\(") != text.count("\\)"):
        return "UNBALANCED_MATH_DELIMITER"
    if EXERCISE.search(text[:140]):
        return "EXERCISE_OR_SOLUTION_CONTENT"
    words = text.split()
    if words and words[-1].strip(".,:;!?()[]").lower() in {
        "and",
        "or",
        "the",
        "of",
        "for",
        "to",
        "with",
        "a",
        "an",
    }:
        return "INCOMPLETE_END_BOUNDARY"
    return ""


def page_chunks(page: str) -> list[str]:
    """Group complete prose sentences without fixed word-cut boundaries."""
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", page)
    text = " ".join(text.split())
    sentences = SENTENCE_BOUNDARY.split(text)
    chunks: list[str] = []
    current: list[str] = []
    count = 0
    for sentence in sentences:
        words = len(sentence.split())
        if words > MAX_WORDS:
            continue
        if current and count + words > MAX_WORDS:
            chunk = " ".join(current)
            if len(chunk.split()) >= MIN_WORDS:
                chunks.append(chunk)
            current = []
            count = 0
        current.append(sentence)
        count += words
    if current:
        chunk = " ".join(current)
        if len(chunk.split()) >= MIN_WORDS:
            chunks.append(chunk)
    return chunks


def main() -> None:
    """Write an explicit exclusion register and sentence-bound PDF passages."""
    OUT.mkdir(parents=True, exist_ok=True)
    parent_manifest = json.loads((PARENT / "manifest.json").read_text())
    inventory = json.loads((PARENT / "source_inventory.json").read_text())
    rights = {row["doc_id"]: row for row in inventory}
    retained = []
    quarantine = []
    for line in (PARENT / "passages.jsonl").open():
        passage = json.loads(line)
        if passage["doc_id"] in PDF_IDS:
            quarantine.append(
                {
                    "passage_id": passage["passage_id"],
                    "doc_id": passage["doc_id"],
                    "text_sha256": passage["text_sha256"],
                    "reason": "SUPERSEDED_FIXED_WORD_PDF_EXTRACTION",
                }
            )
            continue
        reason = quarantine_reason(passage["text"])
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
        passage["corpus_version"] = "corpus_v4_2_rights_quality_draft"
        retained.append(passage)
    for doc_id, filename, first_page, last_page in PDFS:
        source = rights[doc_id]
        raw = RAW / filename
        if sha(raw.read_bytes()) != source["source_artifact_sha256"]:
            raise ValueError(f"Pinned PDF changed: {doc_id}")
        extracted = subprocess.run(
            ["pdftotext", "-layout", str(raw), "-"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        for page_number, page in enumerate(extracted.split("\f"), 1):
            if not first_page <= page_number <= last_page:
                continue
            for chunk_index, text in enumerate(page_chunks(page), 1):
                reason = quarantine_reason(text)
                if reason:
                    quarantine.append(
                        {
                            "doc_id": doc_id,
                            "pdf_page_index": page_number - 1,
                            "text_sha256": sha(text.encode()),
                            "reason": reason,
                        }
                    )
                    continue
                if not text.rstrip().endswith((".", "!", "?", ".”", "!”", "?”")):
                    quarantine.append(
                        {
                            "doc_id": doc_id,
                            "pdf_page_index": page_number - 1,
                            "text_sha256": sha(text.encode()),
                            "reason": "NO_COMPLETE_SENTENCE_END",
                        }
                    )
                    continue
                passage_id = "v4_2:" + sha(f"{doc_id}|p{page_number}|c{chunk_index}".encode())[:24]
                retained.append(
                    {
                        "corpus_version": "corpus_v4_2_rights_quality_draft",
                        "passage_id": passage_id,
                        "doc_id": doc_id,
                        "source_id": doc_id.split("/")[-1],
                        "source_title": source["title"],
                        "authors": {
                            PDFS[0][0]: "Olivier Bonaventure",
                            PDFS[1][0]: "Kyle Burke",
                            PDFS[2][0]: "David Diez, Mine Çetinkaya-Rundel, and Christopher Barr",
                        }[doc_id],
                        "license": source["license"],
                        "license_url": source["license_url"],
                        "rights_evidence_url": source["rights_evidence_url"],
                        "attribution_notice": source["notice"],
                        "domain": {
                            PDFS[0][0]: "Computer Networks",
                            PDFS[1][0]: "Automata Theory",
                            PDFS[2][0]: "Probability & Statistics",
                        }[doc_id],
                        "secondary_domains": [],
                        "pdf_sha256": source["source_artifact_sha256"],
                        "page_number": page_number,
                        "pdf_page_index": page_number - 1,
                        "page_label_kind": "PDF_PHYSICAL_PAGE",
                        "section_title": "PDF page prose",
                        "structural_class": "BODY",
                        "word_count": len(text.split()),
                        "concept_ids": [],
                        "text": text,
                        "text_sha256": sha(text.encode()),
                        "source_url": source["source_url"],
                        "source_version": source["source_version"],
                    }
                )
    passage_file = OUT / "passages.jsonl"
    passage_file.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in retained)
    )
    index = [
        {
            "passage_id": row["passage_id"],
            "doc_id": row["doc_id"],
            "domain": row["domain"],
            "text_sha256": row["text_sha256"],
        }
        for row in retained
    ]
    write_json(OUT / "source_inventory.json", inventory)
    write_json(OUT / "passage_index.json", index)
    write_json(
        OUT / "passage_hashes.json", {row["passage_id"]: row["text_sha256"] for row in retained}
    )
    write_json(OUT / "quarantine_decisions.json", quarantine)
    write_json(
        OUT / "excluded_sources.json", json.loads((PARENT / "excluded_sources.json").read_text())
    )
    counts = Counter(row["doc_id"] for row in retained)
    domain_docs: dict[str, set[str]] = defaultdict(set)
    for row in retained:
        domain_docs[row["domain"]].add(row["doc_id"])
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
    write_json(
        OUT / "manifest.json",
        {
            "status": "DRAFT_INCOMPLETE_NOT_FOR_STAGING",
            "corpus_version": "corpus_v4_2_rights_quality_draft",
            "parent_corpus_sha256": parent_manifest["passages_sha256"],
            "passages_sha256": sha(passage_file.read_bytes()),
            "passage_index_sha256": sha((OUT / "passage_index.json").read_bytes()),
            "source_inventory_sha256": sha((OUT / "source_inventory.json").read_bytes()),
            "quarantine_decisions_sha256": sha((OUT / "quarantine_decisions.json").read_bytes()),
            "documents": len(counts),
            "passages": len(retained),
            "domains": len(domain_docs),
            "source_document_counts": dict(sorted(counts.items())),
            "quarantined_or_superseded_passage_records": len(quarantine),
            "extraction_rule": "Sentence-bound prose chunks, physical PDF pages, and deterministic defect quarantine; automated only.",
        },
    )


if __name__ == "__main__":
    main()
