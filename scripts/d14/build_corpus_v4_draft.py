"""Build the rights-verified D14.10 corpus draft from audited source IDs."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "docs/reports/d14/D14_9_SOURCE_RIGHTS_AUDIT.csv"
INPUT = ROOT / "data/artifacts/corpus_v3_d14/d14_candidate_passages_v3.jsonl"
OUT = ROOT / "data/artifacts/corpus_v4_rights_verified_draft"
RIGHTS = {
    "d14_oa/database_systems/postgresql16_core_internals.html": (
        "PostgreSQL License",
        "https://www.postgresql.org/about/licence/",
        "Retain PostgreSQL copyright/license notice and identify excerpted documentation.",
    ),
    "d14_oa/database_systems/sqlite_architecture_docs.html": (
        "Public domain",
        "https://www.sqlite.org/copyright.html",
        "Credit SQLite documentation and link to the original pages.",
    ),
    "d14_oa/dsa/erickson_algorithms.pdf": (
        "CC BY 4.0",
        "https://jeffe.cs.illinois.edu/teaching/algorithms/",
        "Credit Jeff Erickson; link the original and CC BY 4.0; disclose passage extraction.",
    ),
    "d14_oa/dsa/morin_open_data_structures_python.pdf": (
        "CC BY 2.5 CA",
        "https://www.opendatastructures.org/",
        "Credit Pat Morin and opendatastructures.org; link CC BY 2.5 CA; pinned PDF is pseudocode edition 0.1Gβ, not Python.",
    ),
    "d14_oa/compiler_design/llvm_langref.html": (
        "Apache-2.0 WITH LLVM-exception",
        "https://llvm.org/LICENSE.txt",
        "Retain LLVM copyright and Apache-2.0 WITH LLVM-exception notices.",
    ),
    "d14_oa/computer_architecture/riscv_unprivileged_isa_20240411.pdf": (
        "CC BY 4.0",
        "https://docs.riscv.org/reference/isa/v20240411/_attachments/riscv-unprivileged.pdf",
        "Credit RISC-V International and authors; preserve document attribution and CC BY 4.0 link.",
    ),
    "d14_oa/math_for_ml/levin_discrete_math_open_intro.pdf": (
        "CC BY-SA 4.0",
        "https://discrete.openmathbooks.org/dmoi3.html",
        "Credit Oscar Levin; identify extracted passages as adaptations; license each adaptation CC BY-SA 4.0.",
    ),
}
LICENSE_URLS = {
    "PostgreSQL License": "https://www.postgresql.org/about/licence/",
    "Public domain": "https://www.sqlite.org/copyright.html",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY 2.5 CA": "https://creativecommons.org/licenses/by/2.5/ca/",
    "Apache-2.0 WITH LLVM-exception": "https://llvm.org/LICENSE.txt",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 3.0 US": "https://creativecommons.org/licenses/by-sa/3.0/us/",
    "CC BY-SA 4.0 (text only)": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY-SA 4.0 (educational text)": "https://creativecommons.org/licenses/by-sa/4.0/",
    "MIT": "https://github.com/heroku/12factor/blob/5d2c4da9b8886d5284000c273fac40cacc4f31a1/LICENSE",
}
NEW_PDFS = [
    {
        "doc_id": "d14_10_new/networking/bonaventure_2011",
        "source_id": "bonaventure_networking_2011",
        "title": "Computer Networking: Principles, Protocols and Practice",
        "authors": "Olivier Bonaventure",
        "domain": "Computer Networks",
        "source_url": "https://www.textbookequity.org/Textbooks/Computer-Networking-Principles-Bonaventure_d.pdf",
        "source_version": "Textbook Equity edition, October 2011",
        "license": "CC BY 3.0",
        "rights_evidence_url": "https://www.textbookequity.org/Textbooks/Computer-Networking-Principles-Bonaventure_d.pdf",
        "notice": "Credit Olivier Bonaventure and the Textbook Equity edition; extracted passages are adaptations under CC BY 3.0.",
        "raw_file": "bonaventure_networking_2011.pdf",
        "start_page": 7,
        "end_page": 262,
    },
    {
        "doc_id": "d14_10_new/automata/burke_2018",
        "source_id": "burke_theory_of_computation_2018",
        "title": "Theory of Computation Lecture Notes (Student Version)",
        "authors": "Kyle Burke",
        "domain": "Automata Theory",
        "source_url": "https://summit.plymouth.edu/server/api/core/bitstreams/b38fa352-5e5d-4bb0-a855-30abbae90f53/content",
        "source_version": "August 16, 2018 student version",
        "license": "CC BY 4.0",
        "rights_evidence_url": "https://summit.plymouth.edu/server/api/core/bitstreams/b38fa352-5e5d-4bb0-a855-30abbae90f53/content",
        "notice": "Credit Kyle Burke and Plymouth State University; extracted passages are adaptations under CC BY 4.0.",
        "raw_file": "burke_theory_of_computation_2018.pdf",
        "start_page": 5,
        "end_page": 84,
    },
    {
        "doc_id": "d14_10_new/statistics/openintro_os4_2019",
        "source_id": "openintro_statistics_os4_2019",
        "title": "OpenIntro Statistics, Fourth Edition",
        "authors": "David Diez, Mine Çetinkaya-Rundel, and Christopher Barr",
        "domain": "Probability & Statistics",
        "source_url": "https://github.com/OpenIntroStat/openintro-statistics/blob/b27ac1ac7a01e8690094806392015cec958c9e84/main.pdf",
        "source_version": "Fourth edition, os4.0 tag, commit b27ac1ac7a01e8690094806392015cec958c9e84",
        "license": "CC BY-SA 3.0",
        "rights_evidence_url": "https://github.com/OpenIntroStat/openintro-statistics/blob/b27ac1ac7a01e8690094806392015cec958c9e84/LICENSE.md",
        "notice": "Credit Diez, Çetinkaya-Rundel, and Barr; extracted prose passages are adaptations licensed CC BY-SA 3.0; no OpenIntro endorsement implied.",
        "raw_file": "openintro_statistics_os4.pdf",
        "start_page": 8,
        "end_page": 383,
    },
]
NEW_MARKDOWN = [
    {
        "doc_id": "d14_10_new/ai_ml/d2l_attention_linear_regression",
        "source_id": "d2l_attention_linear_regression",
        "title": "Dive into Deep Learning: Attention and Linear Regression Selections",
        "authors": "Aston Zhang, Zachary C. Lipton, Mu Li, and Alexander J. Smola",
        "domain": "AI & Machine Learning",
        "repo": "d2l-ai/d2l-en",
        "commit": "23d7a5aecceee57d1292c56e90cce307f183bb0a",
        "license": "CC BY-SA 4.0 (text only)",
        "rights_evidence_url": "https://github.com/d2l-ai/d2l-en/blob/23d7a5aecceee57d1292c56e90cce307f183bb0a/LICENSE",
        "notice": "Credit Zhang, Lipton, Li, and Smola; extracted prose passages are adaptations licensed CC BY-SA 4.0; code samples excluded.",
        "files": [
            "chapter_attention-mechanisms-and-transformers/queries-keys-values.md",
            "chapter_attention-mechanisms-and-transformers/attention-pooling.md",
            "chapter_attention-mechanisms-and-transformers/attention-scoring-functions.md",
            "chapter_attention-mechanisms-and-transformers/multihead-attention.md",
            "chapter_attention-mechanisms-and-transformers/transformer.md",
            "chapter_linear-regression/linear-regression.md",
        ],
    },
    {
        "doc_id": "d14_10_new/operating_systems/oeh_process_memory",
        "source_id": "oeh_operating_systems_process_memory",
        "title": "Open Education Hub Operating Systems: Process and Memory Selections",
        "authors": "Open Education Hub OS Team",
        "domain": "Operating Systems",
        "repo": "open-education-hub/operating-systems",
        "commit": "25cac6dfb7bca4335337ea81866899e2f61213d6",
        "license": "CC BY-SA 4.0 (educational text)",
        "rights_evidence_url": "https://open-education-hub.github.io/operating-systems/",
        "notice": "Credit Open Education Hub OS Team; extracted prose passages are adaptations licensed CC BY-SA 4.0; code samples excluded.",
        "files": [
            "content/compute/lab/content/processes.md",
            "content/compute/lab/content/threads.md",
            "content/compute/lab/content/scheduling.md",
            "content/compute/lab/content/synchronization.md",
            "content/data/lab/content/process-memory.md",
            "content/data/lab/content/working-memory.md",
        ],
    },
    {
        "doc_id": "d14_10_new/information_security/owasp_crypto_storage",
        "source_id": "owasp_crypto_storage_cheatsheets",
        "title": "OWASP Cryptographic Storage and Key Management Cheat Sheets",
        "authors": "OWASP Cheat Sheet Series contributors",
        "domain": "Information Security",
        "repo": "OWASP/CheatSheetSeries",
        "commit": "f9bd7a92563e79f8e2e5c5da727ca0929fe4cd89",
        "license": "CC BY-SA 4.0 (text only)",
        "rights_evidence_url": "https://github.com/OWASP/CheatSheetSeries/blob/f9bd7a92563e79f8e2e5c5da727ca0929fe4cd89/LICENSE.md",
        "notice": "Credit OWASP Cheat Sheet Series contributors; extracted prose passages are adaptations licensed CC BY-SA 4.0; fenced code and images excluded.",
        "files": [
            "cheatsheets/Cryptographic_Storage_Cheat_Sheet.md",
            "cheatsheets/Key_Management_Cheat_Sheet.md",
        ],
    },
    {
        "doc_id": "d14_10_new/software_engineering/twelve_factor_app",
        "source_id": "twelve_factor_app_2012",
        "title": "The Twelve-Factor App: Selected Software Delivery Practices",
        "authors": "Adam Wiggins and contributors",
        "domain": "Software Engineering",
        "repo": "heroku/12factor",
        "commit": "5d2c4da9b8886d5284000c273fac40cacc4f31a1",
        "license": "MIT",
        "rights_evidence_url": "https://github.com/heroku/12factor/blob/5d2c4da9b8886d5284000c273fac40cacc4f31a1/LICENSE",
        "notice": "Copyright (c) 2012 Adam Wiggins; retain the MIT license and copyright notice with substantial excerpts.",
        "files": [
            "content/en/codebase.md",
            "content/en/dependencies.md",
            "content/en/config.md",
            "content/en/build-release-run.md",
        ],
    },
]
NEW_HTML = [
    {
        "doc_id": "d14_10_new/operating_systems/burch_virtual_memory_2012",
        "source_id": "burch_virtual_memory_2012",
        "title": "Principles of Virtual Memory",
        "authors": "Carl Burch",
        "domain": "Operating Systems",
        "source_url": "https://www.cburch.com/books/vm/index.html",
        "source_version": "November 2012 page, pinned local HTML SHA-256 ba5d174ac16a96a1e1c1de918665843db2a7089d2363879d9f4ec4d0e9344bd6",
        "license": "CC BY-SA 3.0 US",
        "rights_evidence_url": "https://www.cburch.com/books/vm/index.html",
        "notice": "Credit Carl Burch; extracted prose passages are adaptations licensed CC BY-SA 3.0 US; figures and quoted third-party material excluded.",
        "raw_file": "carl_burch_virtual_memory_2012.html",
        "sections": ("3.1. The translation lookaside buffer",),
    },
]


def sha(data: bytes) -> str:
    """Hash bytes with SHA-256."""
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    """Write deterministic JSON."""
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def markdown_prose(content: str) -> list[str]:
    """Extract prose paragraphs while excluding fenced code and media."""
    content = re.sub(r"```.*?```", "\n", content, flags=re.DOTALL)
    content = re.sub(r"\$\$.*?\$\$", "\n", content, flags=re.DOTALL)
    content = re.sub(r"!\[[^]]*\]\([^)]*\)", "", content)
    content = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", content)
    paragraphs = []
    for block in re.split(r"\n\s*\n", content):
        text = re.sub(r"\s+", " ", block).strip()
        if len(text.split()) >= 70 and not text.startswith(("#", "<", ":")):
            paragraphs.append(text)
    return paragraphs


def main() -> None:
    """Write source records, passages, hashes, and honest coverage status."""
    OUT.mkdir(parents=True, exist_ok=True)
    audit = {row["doc_id"]: row for row in csv.DictReader(AUDIT.open())}
    inventory = []
    all_domains: set[str] = set()
    for doc_id, (license_name, evidence_url, notice) in RIGHTS.items():
        row = audit[doc_id]
        inventory.append(
            {
                "doc_id": doc_id,
                "title": "Open Data Structures (in pseudocode)"
                if "morin" in doc_id
                else row["title"],
                "source_url": row["source_url"],
                "source_version": "Pinned PDF edition 0.1Gβ"
                if "morin" in doc_id
                else row["source_version"],
                "source_artifact_sha256": row["artifact_sha256"],
                "license": license_name,
                "license_url": LICENSE_URLS.get(license_name, ""),
                "rights_evidence_url": evidence_url,
                "ingest_and_store": "YES",
                "display_excerpts": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "redistribute_passages": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "notice": notice,
                "recommendation": "DRAFT_INCLUDE",
            }
        )
    for source in NEW_PDFS:
        raw = OUT / "raw" / source["raw_file"]
        if not raw.is_file():
            raise FileNotFoundError(raw)
        inventory.append(
            {
                "doc_id": source["doc_id"],
                "title": source["title"],
                "source_url": source["source_url"],
                "source_version": source["source_version"],
                "source_artifact_sha256": sha(raw.read_bytes()),
                "license": source["license"],
                "license_url": LICENSE_URLS[source["license"]],
                "rights_evidence_url": source["rights_evidence_url"],
                "ingest_and_store": "YES",
                "display_excerpts": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "redistribute_passages": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "notice": source["notice"],
                "recommendation": "DRAFT_INCLUDE",
            }
        )
    for source in NEW_MARKDOWN:
        file_hashes = {}
        for path in source["files"]:
            raw = OUT / "raw" / f"{source['repo'].split('/')[1]}__{path.replace('/', '__')}"
            if not raw.is_file():
                raise FileNotFoundError(raw)
            file_hashes[path] = sha(raw.read_bytes())
        inventory.append(
            {
                "doc_id": source["doc_id"],
                "title": source["title"],
                "source_url": f"https://github.com/{source['repo']}/tree/{source['commit']}",
                "source_version": f"Git commit {source['commit']}",
                "source_artifact_sha256": sha(json.dumps(file_hashes, sort_keys=True).encode()),
                "component_hashes": file_hashes,
                "license": source["license"],
                "license_url": LICENSE_URLS[source["license"]],
                "rights_evidence_url": source["rights_evidence_url"],
                "ingest_and_store": "YES",
                "display_excerpts": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "redistribute_passages": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "notice": source["notice"],
                "recommendation": "DRAFT_INCLUDE",
            }
        )
    for source in NEW_HTML:
        raw = OUT / "raw" / source["raw_file"]
        if not raw.is_file():
            raise FileNotFoundError(raw)
        inventory.append(
            {
                "doc_id": source["doc_id"],
                "title": source["title"],
                "source_url": source["source_url"],
                "source_version": source["source_version"],
                "source_artifact_sha256": sha(raw.read_bytes()),
                "license": source["license"],
                "license_url": LICENSE_URLS[source["license"]],
                "rights_evidence_url": source["rights_evidence_url"],
                "ingest_and_store": "YES",
                "display_excerpts": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "redistribute_passages": "CONDITIONAL_PENDING_RUNTIME_NOTICE_DISPLAY",
                "notice": source["notice"],
                "recommendation": "DRAFT_INCLUDE",
            }
        )
    write_json(OUT / "source_inventory.json", inventory)
    write_json(
        OUT / "excluded_sources.json",
        [
            {
                "doc_id": row["doc_id"],
                "recommendation": row["recommendation"],
                "reason": row["restrictions_or_unresolved"],
                "replacement_status": "PENDING",
            }
            for row in audit.values()
            if row["doc_id"] not in RIGHTS
        ],
    )
    rights_by_id = {row["doc_id"]: row for row in inventory}
    counts: Counter[str] = Counter()
    hashes: dict[str, str] = {}
    index = []
    passage_path = OUT / "passages.jsonl"
    with INPUT.open() as source, passage_path.open("w") as output:
        for line in source:
            passage = json.loads(line)
            all_domains.add(passage["domain"])
            doc_id = passage["doc_id"]
            if doc_id not in rights_by_id:
                continue
            rights = rights_by_id[doc_id]
            passage["corpus_version"] = "corpus_v4_rights_verified_draft"
            passage["passage_id"] = (
                "v4:" + sha((doc_id + "|" + passage["passage_id"]).encode())[:24]
            )
            passage["source_title"] = rights["title"]
            passage["license"] = rights["license"]
            passage["license_url"] = rights["license_url"]
            passage["source_url"] = rights["source_url"]
            passage["source_version"] = rights["source_version"]
            passage["rights_evidence_url"] = rights["rights_evidence_url"]
            passage["attribution_notice"] = rights["notice"]
            text_sha = sha(passage["text"].encode())
            passage["text_sha256"] = text_sha
            output.write(json.dumps(passage, ensure_ascii=False, sort_keys=True) + "\n")
            counts[doc_id] += 1
            hashes[passage["passage_id"]] = text_sha
            index.append(
                {
                    "passage_id": passage["passage_id"],
                    "doc_id": doc_id,
                    "domain": passage["domain"],
                    "text_sha256": text_sha,
                }
            )
        for source_meta in NEW_PDFS:
            raw = OUT / "raw" / source_meta["raw_file"]
            extracted = subprocess.run(
                ["pdftotext", "-layout", str(raw), "-"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            for page_number, page in enumerate(extracted.split("\f"), 1):
                if not source_meta["start_page"] <= page_number <= source_meta["end_page"]:
                    continue
                words = re.findall(r"\S+", page)
                for start in range(0, len(words), 180):
                    chunk = words[start : start + 180]
                    if len(chunk) < 70:
                        continue
                    doc_id = source_meta["doc_id"]
                    rights = rights_by_id[doc_id]
                    text = " ".join(chunk)
                    passage_id = "v4:" + sha(f"{doc_id}|p{page_number}|w{start}".encode())[:24]
                    text_sha = sha(text.encode())
                    passage = {
                        "corpus_version": "corpus_v4_rights_verified_draft",
                        "passage_id": passage_id,
                        "doc_id": doc_id,
                        "source_id": source_meta["source_id"],
                        "source_title": rights["title"],
                        "authors": source_meta["authors"],
                        "license": rights["license"],
                        "license_url": rights["license_url"],
                        "domain": source_meta["domain"],
                        "secondary_domains": [],
                        "pdf_sha256": rights["source_artifact_sha256"],
                        "page_number": page_number,
                        "pdf_page_index": page_number - 1,
                        "section_title": "PDF page text",
                        "structural_class": "BODY",
                        "word_count": len(chunk),
                        "concept_ids": [],
                        "text": text,
                        "text_sha256": text_sha,
                        "source_url": rights["source_url"],
                        "source_version": rights["source_version"],
                        "rights_evidence_url": rights["rights_evidence_url"],
                        "attribution_notice": rights["notice"],
                    }
                    output.write(json.dumps(passage, ensure_ascii=False, sort_keys=True) + "\n")
                    counts[doc_id] += 1
                    hashes[passage_id] = text_sha
                    index.append(
                        {
                            "passage_id": passage_id,
                            "doc_id": doc_id,
                            "domain": passage["domain"],
                            "text_sha256": text_sha,
                        }
                    )
        for source_meta in NEW_MARKDOWN:
            doc_id = source_meta["doc_id"]
            rights = rights_by_id[doc_id]
            for path in source_meta["files"]:
                raw = (
                    OUT / "raw" / f"{source_meta['repo'].split('/')[1]}__{path.replace('/', '__')}"
                )
                source_url = (
                    f"https://github.com/{source_meta['repo']}/blob/{source_meta['commit']}/{path}"
                )
                for paragraph_number, text in enumerate(markdown_prose(raw.read_text()), 1):
                    passage_id = "v4:" + sha(f"{doc_id}|{path}|{paragraph_number}".encode())[:24]
                    text_sha = sha(text.encode())
                    passage = {
                        "corpus_version": "corpus_v4_rights_verified_draft",
                        "passage_id": passage_id,
                        "doc_id": doc_id,
                        "source_id": source_meta["source_id"],
                        "source_title": rights["title"],
                        "authors": source_meta["authors"],
                        "license": rights["license"],
                        "license_url": rights["license_url"],
                        "domain": source_meta["domain"],
                        "secondary_domains": [],
                        "source_file_sha256": rights["component_hashes"][path],
                        "section_title": path,
                        "structural_class": "BODY",
                        "word_count": len(text.split()),
                        "concept_ids": [],
                        "text": text,
                        "text_sha256": text_sha,
                        "source_url": source_url,
                        "source_version": rights["source_version"],
                        "rights_evidence_url": rights["rights_evidence_url"],
                        "attribution_notice": rights["notice"],
                    }
                    output.write(json.dumps(passage, ensure_ascii=False, sort_keys=True) + "\n")
                    counts[doc_id] += 1
                    hashes[passage_id] = text_sha
                    index.append(
                        {
                            "passage_id": passage_id,
                            "doc_id": doc_id,
                            "domain": passage["domain"],
                            "text_sha256": text_sha,
                        }
                    )
        for source_meta in NEW_HTML:
            doc_id = source_meta["doc_id"]
            rights = rights_by_id[doc_id]
            raw = OUT / "raw" / source_meta["raw_file"]
            soup = BeautifulSoup(raw.read_bytes(), "html.parser")
            for heading in soup.find_all("h3"):
                section = heading.get_text(" ", strip=True)
                if section not in source_meta["sections"]:
                    continue
                anchor = heading.find("a", attrs={"name": True})
                section_url = f"{source_meta['source_url']}#{anchor['name']}"
                for paragraph_number, sibling in enumerate(heading.next_siblings, 1):
                    if getattr(sibling, "name", None) in {"h2", "h3"}:
                        break
                    if getattr(sibling, "name", None) != "p":
                        continue
                    text = " ".join(sibling.get_text(" ", strip=True).split())
                    if len(text.split()) < 40 or '"' in text:
                        continue
                    passage_id = "v4:" + sha(f"{doc_id}|{section}|{paragraph_number}".encode())[:24]
                    text_sha = sha(text.encode())
                    passage = {
                        "corpus_version": "corpus_v4_rights_verified_draft",
                        "passage_id": passage_id,
                        "doc_id": doc_id,
                        "source_id": source_meta["source_id"],
                        "source_title": rights["title"],
                        "authors": source_meta["authors"],
                        "license": rights["license"],
                        "license_url": rights["license_url"],
                        "domain": source_meta["domain"],
                        "secondary_domains": [],
                        "source_file_sha256": rights["source_artifact_sha256"],
                        "section_title": section,
                        "structural_class": "BODY",
                        "word_count": len(text.split()),
                        "concept_ids": [],
                        "text": text,
                        "text_sha256": text_sha,
                        "source_url": section_url,
                        "source_version": rights["source_version"],
                        "rights_evidence_url": rights["rights_evidence_url"],
                        "attribution_notice": rights["notice"],
                    }
                    output.write(json.dumps(passage, ensure_ascii=False, sort_keys=True) + "\n")
                    counts[doc_id] += 1
                    hashes[passage_id] = text_sha
                    index.append(
                        {
                            "passage_id": passage_id,
                            "doc_id": doc_id,
                            "domain": passage["domain"],
                            "text_sha256": text_sha,
                        }
                    )
    write_json(OUT / "passage_index.json", index)
    write_json(OUT / "passage_hashes.json", hashes)
    domain_docs: dict[str, list[str]] = defaultdict(list)
    for doc_id in counts:
        domain_docs[next(row["domain"] for row in index if row["doc_id"] == doc_id)].append(doc_id)
    write_json(
        OUT / "domain_coverage.json",
        {
            domain: {
                "documents": docs,
                "document_count": len(docs),
                "passage_count": sum(counts[doc_id] for doc_id in docs),
            }
            for domain, docs in sorted(domain_docs.items())
        },
    )
    write_json(
        OUT / "manifest.json",
        {
            "status": "DRAFT_INCOMPLETE_NOT_FOR_STAGING",
            "corpus_version": "corpus_v4_rights_verified_draft",
            "parent_corpus_sha256": sha(INPUT.read_bytes()),
            "rights_audit_sha256": sha(AUDIT.read_bytes()),
            "passages_sha256": sha(passage_path.read_bytes()),
            "passage_index_sha256": sha((OUT / "passage_index.json").read_bytes()),
            "source_inventory_sha256": sha((OUT / "source_inventory.json").read_bytes()),
            "documents": len(counts),
            "passages": sum(counts.values()),
            "domains": len(domain_docs),
            "uncovered_domains": sorted(all_domains - set(domain_docs)),
            "source_document_counts": dict(sorted(counts.items())),
            "rights_rule": "Only enumerated sources with version-specific rights evidence; no hosted activation.",
        },
    )


if __name__ == "__main__":
    main()
