"""Library catalogue and holdings routes.

One concern: exposing the library shelf (Pearson e-books + dataset papers),
accepting an authorised librarian holdings import, and listing every catalogued
document for the UI.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from engine.access_profile import (
    active_access_profile,
    d14_canonical_oa_url,
    is_d14_excluded_commercial,
    is_institutional_card,
    is_open_access_profile,
    is_restricted_artifact_path,
    load_d14_source_registry,
)
from engine.provenance import (
    EVIDENCE_STATE_AUTHORIZED_EXTERNAL,
    EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
    EVIDENCE_STATE_LABELS,
    EVIDENCE_STATE_METADATA_ONLY,
    SOURCE_KIND_INSTITUTIONAL,
    SOURCE_KIND_LABELS,
    SOURCE_KIND_METADATA_ONLY,
    SOURCE_KIND_VERIFIED_FULL_TEXT,
    format_canonical_title,
    ostep_chapter_info,
    resolve_page_provenance,
)
from flask import Flask, current_app, jsonify, request
from hf_revision import DOCS_REPO, LIBRARY_REPO, LIBRARY_REVISION
from library_index import hf_blob_url, hf_title, load_hf_paths, paper_url
from library_inventory import inventory_stats, load_inventory
from library_registry import (
    eligible_pearson_entries,
    is_dataset_pdf,
    load_dataset_inventory,
    pearson_eligibility,
)
from remote_cache import load_books, load_library_manifest, public_book
import requests

from ..config import LIBRARIAN_ROLES, MAX_CONTENT_LENGTH_BYTES
from ..context import AppContext
from ..corpus_bootstrap import provision_blue_bundle, runtime_catalog_manifest_path
from ..koha_bridge import load_koha_snapshot, public_holdings
from ..research_intake_store import get_record
from ..research_library_evidence import RECORD_KEY_PATTERN, library_paper_evidence
from .candidate_corpus import active_passages, catalog_payload, corpus_transparency_summary

INVENTORY_FILENAME_SUFFIX = ".csv"
PAPER_MARKER = "/papers/"
PEARSON_DOMAIN = "Pearson eLibrary"

DATASET_BOOK = {
    "author": "Library books dataset",
    "year": "",
    "isbn": "",
    "isPearson": False,
    "page_count": 1,
    "primaryColor": "#7c3aed",
    "accentColor": "#ddd6fe",
    "pdfUrl": "",
    "desc": "Opens the dataset file at the indexed page.",
}

CATALOG_AUTHOR = "Open Access (HF Library_books)"
CATALOG_YEAR = 2024
LIBRARY_PDF_ORIGINS = frozenset({"library_books_v5", "library_books_archive"})
CATALOG_FALLBACK_AUTHORS = "Pearson Education"
CATALOG_FALLBACK_YEAR = 2024

CANONICAL_DOMAINS: tuple[tuple[str, str], ...] = (
    ("os", "Operating Systems"),
    ("dbms", "Database Systems"),
    ("dsa", "Data Structures & Algorithms"),
    ("net", "Computer Networks"),
    ("cmp", "Compilers & Languages"),
    ("aut", "Automata & Computation"),
    ("math", "Mathematics for Computing"),
    ("prob", "Probability & Statistics"),
    ("sec", "Information Security"),
    ("ai", "AI & Machine Learning"),
    ("se", "Software Engineering"),
    ("coa", "Computer Architecture"),
)
UNASSIGNED_DISTRIBUTED_KEY = "distributed_systems"
UNASSIGNED_DISTRIBUTED_LABEL = "Distributed Systems (Unassigned — Pending Decision B)"
_DOMAIN_LABELS: dict[str, str] = dict(CANONICAL_DOMAINS)
_FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"


@lru_cache(maxsize=1)
def _load_v5_summary() -> dict[str, Any]:
    """Load the read-only V5 source provenance summary fixture if packaged."""
    path = _FIXTURES_DIR / "v5_open_catalog_summary.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _v5_doc_meta(path_or_id: str) -> dict[str, Any]:
    """Look up V5 registry provenance metadata by exact path or basename."""
    raw = str(path_or_id or "").strip().lstrip("/")
    docs = _load_v5_summary().get("documents") or {}
    if not raw or not isinstance(docs, dict):
        return {}
    if raw in docs and isinstance(docs[raw], dict):
        return docs[raw]
    base_low = raw.rsplit("/", 1)[-1].lower()
    for path, meta in docs.items():
        if isinstance(meta, dict) and path.rsplit("/", 1)[-1].lower() == base_low:
            return meta
    return {}


def _domain_label_for(dom_key: str) -> str:
    if dom_key == UNASSIGNED_DISTRIBUTED_KEY:
        return UNASSIGNED_DISTRIBUTED_LABEL
    return _DOMAIN_LABELS.get(dom_key, "UNKNOWN")


def _dataset_domain(path: str) -> str:
    lower = path.lower()
    if PAPER_MARKER in f"/{path}" or (
        lower.endswith(".pdf")
        and "ostep" not in lower
        and "deisenroth" not in lower
        and "textbooks/" not in lower
    ):
        return "Paper"
    return "Textbook"


def _catalog_document_domain(title_or_path: str, domain_hint: str = "") -> str:
    """Map any library document onto canonical domains without silent AI fallback."""
    v5_meta = _v5_doc_meta(title_or_path)
    if v5_meta.get("domain_key"):
        return str(v5_meta["domain_key"])
    title_low = (title_or_path or "").lower()
    combined = f"{title_low} {(domain_hint or '').lower()}"
    if any(
        k in combined
        for k in (
            "distributed-systems",
            "distributed systems",
            "da2020",
            "aspnes-distributed",
            "lipics-disc",
        )
    ):
        return UNASSIGNED_DISTRIBUTED_KEY
    if any(k in title_low for k in ("ostep", "operating system", "paging", "virtual memory")):
        return "os"
    if any(
        k in title_low
        for k in (
            "database",
            "dbms",
            "sql",
            "sqlite",
            "web technology",
            "web development",
            "html5",
            "icdt",
            "dbdesign",
            "watt-eng",
        )
    ):
        return "dbms"
    if any(
        k in title_low
        for k in (
            "algorithm",
            "data structure",
            "programming in c",
            "ods-pseudocode",
            "pseudocode",
            "lipics-esa",
            "lipics-isaac",
            "lipics-sea",
            "lipics-cp",
            "lipics-stacs-2023",
        )
    ):
        return "dsa"
    if any(
        k in title_low
        for k in ("cryptography", "network security", "constitutionalai", "security", "owasp")
    ):
        return "sec"
    if any(
        k in title_low
        for k in ("computer networks", "computer communications", "wireless", "iot fundamentals")
    ):
        return "net"
    if any(k in title_low for k in ("compiler", "outlines", "willard2023")):
        return "cmp"
    if any(k in combined for k in ("automata", "formal language", "turing", "computab")):
        return "aut"
    if any(
        k in title_low
        for k in (
            "probability",
            "statistics",
            "openintro-statistics",
            "kingma2013",
            "ho2020",
            "lipics-itp",
            "lipics-stacs-2018",
        )
    ):
        return "prob"
    if any(
        k in title_low
        for k in (
            "deisenroth",
            "math",
            "linalg",
            "comb-2017",
            "combinator",
            "dmoi3",
            "mcs-2018",
            "optimization",
            "signal processing",
            "image processing",
            "quantitative",
            "icalp-2016",
            "icalp-2025",
            "itcs-2017-2",
            "itcs-2021",
            "itcs-2024",
        )
    ):
        return "math"
    if any(
        k in title_low
        for k in (
            "software engineering",
            "se-lifecycle",
            "twelve_factor",
            "computer fundamentals",
            "objective english",
            "general knowledge",
            "esem",
        )
    ):
        return "se"
    if any(
        k in title_low
        for k in (
            "computer system architecture",
            "computer organization",
            "digital logic",
            "digital design",
            "microcontroller",
            "electronic devices",
            "electrical engineering",
            "op-amps",
        )
    ):
        return "coa"
    if any(
        k in combined
        for k in (
            "artificial intelligence",
            "machine learning",
            "deep learning",
            "neural",
            "transformer",
            "attention",
            "bert",
            "gpt",
            "lora",
            "qlora",
            "rag",
            "graphrag",
            "ddpm",
            "vae",
            "gan",
            "lstm",
            "vllm",
            "dpr",
            "retrieval",
            "natural language",
            "nlp",
            "computer vision",
            "reinforcement",
            "automl",
            "metalearning",
            "gat",
            "gcn",
            "react",
            "chainofthought",
            "dpo",
            "alexnet",
            "resnet",
            "detection",
            "segmentation",
            "ntcir",
            "ai_ml",
            "aiml",
            "backpropagation",
            "elmo",
            "rocketqa",
            "visual-grounding",
            "visual-icl",
            "lecun1998",
            "convnets",
            "cnn-cv",
            "drl-survey",
            "inverse-rl",
        )
    ):
        return "ai"
    return "unknown"


def _load_blue_catalog_manifest() -> dict[str, Any] | None:
    """Load unified Archipelago Blue HF catalog manifest from writable cache."""
    try:
        path = runtime_catalog_manifest_path()
        if path is None and current_app.config.get("ENV") != "testing":
            import os

            if os.environ.get("HF_TOKEN", "").strip():
                provision_blue_bundle()
                path = runtime_catalog_manifest_path()
        if path is not None and path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                return data
    except (OSError, ValueError, RuntimeError):
        return None
    return None


def _blue_shelf_items(blue_manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert unified blue catalog_manifest items into /api/library/data shelf cards."""
    shelf: list[dict[str, Any]] = []
    for entry in blue_manifest.get("items") or []:
        if not isinstance(entry, dict):
            continue
        hf_path = str(entry.get("hf_path") or "")
        is_hf_pdf = entry.get("origin") in LIBRARY_PDF_ORIGINS and hf_path.endswith(".pdf")
        open_url = paper_url(hf_path, 1) if is_hf_pdf else str(entry.get("open_url") or "")
        shelf.append(
            {
                "id": hf_path if is_hf_pdf else str(entry.get("id") or ""),
                "title": str(entry.get("title") or hf_path),
                "author": str(entry.get("author") or CATALOG_AUTHOR),
                "year": "",
                "isbn": "",
                "isPearson": False,
                "isPaper": entry.get("source_type") == "paper",
                "page_count": entry.get("page_count") or 1,
                "passage_count": int(entry.get("passage_count") or 0),
                "extraction_status": str(entry.get("extraction_status") or ""),
                "dom": str(entry.get("domain_key") or "ai"),
                "dom_label": str(entry.get("domain") or "AI & Machine Learning"),
                "domain": str(entry.get("domain") or "AI & Machine Learning"),
                "license": str(entry.get("license") or "OPEN"),
                "open_url": open_url,
                "reader_base_url": open_url if is_hf_pdf else "",
                "hf_url": str(entry.get("hf_url") or ""),
                "hf_repo": str(entry.get("hf_repo") or LIBRARY_REPO),
                "primaryColor": "#2563eb" if is_hf_pdf else "#0f766e",
                "accentColor": "#93c5fd" if is_hf_pdf else "#99f6e4",
                "evidence_state": (
                    EVIDENCE_STATE_AVAILABLE_FULL_TEXT
                    if (int(entry.get("passage_count") or 0) > 0 or not is_hf_pdf)
                    else EVIDENCE_STATE_METADATA_ONLY
                ),
                "evidence_state_label": EVIDENCE_STATE_LABELS[
                    EVIDENCE_STATE_AVAILABLE_FULL_TEXT
                    if (int(entry.get("passage_count") or 0) > 0 or not is_hf_pdf)
                    else EVIDENCE_STATE_METADATA_ONLY
                ],
                "desc": (
                    f"{entry.get('passage_count', 0)} indexed passages · {entry.get('license', 'OPEN')}"
                    if is_hf_pdf
                    else f"Archipelago_docs open resource · {entry.get('license', 'OPEN')}"
                ),
            }
        )
    return shelf


def _build_domain_coverage(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarize counts across all 12 canonical domains plus explicit unassigned buckets."""
    counts: dict[str, int] = {key: 0 for key, _ in CANONICAL_DOMAINS}
    counts[UNASSIGNED_DISTRIBUTED_KEY] = 0
    counts["unknown"] = 0
    for item in items:
        dk = str(item.get("dom") or "")
        if not dk:
            dk = _catalog_document_domain(
                str(item.get("id") or item.get("title") or ""),
                str(item.get("domain") or ""),
            )
        if dk in counts:
            counts[dk] += 1
        else:
            counts["unknown"] += 1
    rows: list[dict[str, Any]] = [
        {"key": key, "label": label, "count": counts[key], "canonical": True}
        for key, label in CANONICAL_DOMAINS
    ]
    rows.append(
        {
            "key": UNASSIGNED_DISTRIBUTED_KEY,
            "label": UNASSIGNED_DISTRIBUTED_LABEL,
            "count": counts[UNASSIGNED_DISTRIBUTED_KEY],
            "canonical": False,
        }
    )
    if counts["unknown"] > 0:
        rows.append(
            {
                "key": "unknown",
                "label": "Unknown / Unmapped",
                "count": counts["unknown"],
                "canonical": False,
            }
        )
    return rows


def _attach_v5_metadata(item: dict[str, Any]) -> dict[str, Any]:
    """Attach verified V5 source/rights metadata onto a shelf or catalog item in open-access mode."""
    doc_id = str(item.get("id") or "")
    v5_meta = _v5_doc_meta(doc_id)
    dom_key = str(
        item.get("dom")
        or _catalog_document_domain(
            doc_id or str(item.get("title") or ""),
            str(item.get("domain") or ""),
        )
    )
    item["dom"] = dom_key
    item["dom_label"] = _domain_label_for(dom_key)
    if not item.get("domain") or item.get("domain") in {"Paper", "Textbook"}:
        item["domain"] = item["dom_label"]
    if v5_meta:
        lic = str(v5_meta.get("license") or "UNKNOWN")
        bucket = str(v5_meta.get("quarantine_bucket") or "UNKNOWN")
        p_count = int(v5_meta.get("passage_count") or 0)
        item["source_id"] = v5_meta.get("source_id") or ""
        item["raw_domain"] = v5_meta.get("raw_domain") or ""
        item["license"] = lic
        item["ingestion_status"] = v5_meta.get("ingestion_status") or ""
        item["passage_count"] = p_count
        item["quarantine_bucket"] = bucket
        item["serving_eligible"] = bool(v5_meta.get("serving_eligible"))
        if v5_meta.get("author"):
            item["author"] = v5_meta["author"]
        item["desc"] = (
            f"Licence: {lic} · V5 status: {bucket} "
            f"({p_count} candidate passages; 0 serving-eligible)."
        )
    elif doc_id.startswith(("d14_10_new/", "d14_10_reingest/")):
        item.setdefault("quarantine_bucket", "LEGACY_BOUNDED_CANDIDATE")
        item.setdefault("ingestion_status", "CORPUS_V4_3_BOUNDED")
        item.setdefault("serving_eligible", False)
    elif doc_id.startswith("dataset:"):
        item.setdefault("quarantine_bucket", "ISOLATED_FIXTURE_AND_CANDIDATE_GRAPH")
        item.setdefault("ingestion_status", "HF_DATASET")
        item.setdefault("serving_eligible", False)
    return item


def _unmanifested_dev_rows() -> list[dict[str, Any]]:
    """Verified metadata rows for the 18 ingested-but-unmanifested V5 sources.

    Matches PHASE3_SOURCE_RECONCILIATION.csv & PHASE4_ATTRIBUTION_RECOVERY.csv:
    15 LIPIcs articles with verified Dagstuhl DOI URLs (7 net, 5 coa, 3 os) plus
    3 conditional textbooks without invented URLs (``aut`` remains 0).
    """
    specs = (
        ("PETERSON-DAVIE-NETWORKS-V61", "Computer Networks", "", "net", 1814, "", "textbook"),
        ("ANGELOPOULOU-CORG-2022", "Computer Organization", "", "coa", 309, "", "textbook"),
        ("HAILPERIN-OSM-REV131", "Operating Systems and Middleware", "", "os", 1529, "", "textbook"),
        ("LIPICS-DISC-2025-38", "Compact Routing Schemes in Undirected and Directed Graphs", "Kadria, Avi; Roditty, Liam", "net", 79, "https://doi.org/10.4230/lipics.disc.2025.38", "paper"),
        ("LIPICS-ECRTS-2024-16", "Analysis of TSN Time-Aware Shapers Using Schedule Abstraction Graphs", "Bril, Reinder J.; Meratnia, Nirvana; Nelissen, Geoffrey; Srinivasan, Srinidhi", "net", 97, "https://doi.org/10.4230/lipics.ecrts.2024.16", "paper"),
        ("LIPICS-ECRTS-2025-10", "LoRaHART: Hardware-Aware Real-Time Scheduling for LoRa", "Easwaran, Arvind; Gamage, Amalinda; Kumar, Niraj; Sahoo, Soumya Ranjan", "net", 114, "https://doi.org/10.4230/lipics.ecrts.2025.10", "paper"),
        ("LIPICS-OPODIS-2024-38", "Efficient Algorithms for Demand-Aware Networks and a Connection to Virtual Network Embedding", "Figiel, Aleksander; Korhonen, Janne H.; Olver, Neil; Schmid, Stefan", "net", 90, "https://doi.org/10.4230/lipics.opodis.2024.38", "paper"),
        ("LIPICS-OPODIS-2025-20", "Fast Rerouting Against Dynamic Failures: 2-Resilience via Ear-Decomposition and Planarity", "Dai, Wenkai; Foerster, Klaus-Tycho; Schmid, Stefan", "net", 92, "https://doi.org/10.4230/lipics.opodis.2025.20", "paper"),
        ("LIPICS-OPODIS-2025-28", "Demand-Aware Small-World Networks on Clustered Demands", "Avin, Chen; Elsaesser, Robert; Figiel, Aleksander; Melnyk, Darya; Schmid, Stefan", "net", 72, "https://doi.org/10.4230/lipics.opodis.2025.28", "paper"),
        ("LIPICS-OPODIS-2025-31", "Fast Re-Routing in Networks: On the Complexity of Perfect Resilience", "Bentert, Matthias; Ceylan, Esra; Huebner, Valentin; Schmid, Stefan; Srba, Jiri", "net", 69, "https://doi.org/10.4230/lipics.opodis.2025.31", "paper"),
        ("LIPICS-ECRTS-2025-11", "Bounding the WCET of a GPU Thread Block with a Multi-Phase Representation of Warps Execution", "Carle, Thomas; Jeanmougin, Louison; Rochange, Christine", "coa", 103, "https://doi.org/10.4230/lipics.ecrts.2025.11", "paper"),
        ("LIPICS-ECRTS-2025-12", "Real-Time System Evaluation Techniques: A Systematic Mapping Study", "Altmeyer, Sebastian; Unte, Tilmann L.", "coa", 73, "https://doi.org/10.4230/lipics.ecrts.2025.12", "paper"),
        ("LIPICS-ECRTS-2025-2", "Multi-Objective Memory Bandwidth Regulation and Cache Partitioning for Multicore Real-Time Systems", "Bastoni, Andrea; Caccamo, Marco; Kloda, Tomasz; Pellizzoni, Rodolfo; Roy, Debayan; Sun, Binqi; Theile, Mirco; Wei, Zhihang", "coa", 81, "https://doi.org/10.4230/lipics.ecrts.2025.2", "paper"),
        ("LIPICS-ECRTS-2025-8", "On Real-Time Guarantees in Intel SGX and TDX", "Felber, Pascal; Goettel, Christian; Kozhaya, David; Menetrey, James; Schiavoni, Valerio; Yuhala, Peterson", "coa", 88, "https://doi.org/10.4230/lipics.ecrts.2025.8", "paper"),
        ("LIPICS-ECRTS-2026-14", "WCET Analysis of HLS-Generated Processors Using Abstract Interpretation", "Derrien, Steven; Feuilletin, Thomas; Leothaud, Dylan; Puaut, Isabelle; Rokicki, Simon", "coa", 76, "https://doi.org/10.4230/lipics.ecrts.2026.14", "paper"),
        ("LIPICS-ECRTS-2025-15", "Analysis of EDF for Real-Time Multiprocessor Systems with Resource Sharing", "Agrawal, Kunal; Baruah, Sanjoy; Fineman, Jeremy T.; Marchetti-Spaccamela, Alberto; Zhao, Jinhao", "os", 104, "https://doi.org/10.4230/lipics.ecrts.2025.15", "paper"),
        ("LIPICS-ECRTS-2025-3", "Enabling Containerisation of Distributed Applications with Real-Time Constraints", "Abeni, Luca; Basten, Twan; Biondi, Alessandro; Casini, Daniel; Geilen, Marc; Marinoni, Mauro; Nasri, Mitra; Samimi, Nasim", "os", 105, "https://doi.org/10.4230/lipics.ecrts.2025.3", "paper"),
        ("LIPICS-ECRTS-2026-18", "DAAT-MCS: A Framework to Deploy, Analyse, and Auto-Tune Interference Mitigation Techniques in Mixed-Criticality Systems", "Costa, Diogo; Pinto, Sandro", "os", 97, "https://doi.org/10.4230/lipics.ecrts.2026.18", "paper"),
    )
    return [
        {
            "id": sid,
            "source_id": sid,
            "title": title,
            "author": author or "Attribution pending owner review",
            "dom": dom,
            "dom_label": _domain_label_for(dom),
            "raw_domain": "unmanifested_v5",
            "source_type": stype,
            "license": "CC-BY-4.0" if sid != "HAILPERIN-OSM-REV131" else "CC-BY-SA-3.0",
            "ingestion_status": "INGESTED_UNMANIFESTED",
            "passage_count": pcount,
            "quarantine_bucket": "UNMANIFESTED_DEV_CANDIDATE",
            "serving_eligible": False,
            "open_url": doi_url,
            "hf_url": "",
        }
        for sid, title, author, dom, pcount, doi_url, stype in specs
    ]


def _open_access_catalog_rows(shelf: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_sids: set[str] = set()
    for item in shelf:
        _attach_v5_metadata(item)
        sid = str(item.get("source_id") or "")
        if sid:
            seen_sids.add(sid)
        rows.append(
            {
                "id": item.get("id") or "",
                "source_id": sid,
                "title": item.get("title") or "",
                "author": item.get("author") or item.get("authors") or CATALOG_AUTHOR,
                "dom": item.get("dom") or "unknown",
                "dom_label": item.get("dom_label") or item.get("domain") or "UNKNOWN",
                "raw_domain": item.get("raw_domain") or "",
                "source_type": (
                    "dataset"
                    if item.get("book_type") == "dataset"
                    else ("paper" if item.get("isPaper") else "book")
                ),
                "license": item.get("license") or item.get("license_name") or "UNKNOWN",
                "ingestion_status": item.get("ingestion_status") or "UNKNOWN",
                "passage_count": int(item.get("passage_count") or 0),
                "quarantine_bucket": item.get("quarantine_bucket") or "UNKNOWN",
                "serving_eligible": bool(item.get("serving_eligible")),
                "open_url": item.get("open_url") or "",
                "hf_url": item.get("hf_url") or "",
            }
        )
    for row in _unmanifested_dev_rows():
        if row["source_id"] not in seen_sids:
            rows.append(row)
    return rows


def register(app: Flask, ctx: AppContext) -> None:
    """Register library routes on ``app``."""

    @app.get("/api/library/paper-evidence/<record_key>")
    def library_paper_evidence_api(record_key: str):
        """Give signed-in readers the selected private dataset evidence row."""
        if not RECORD_KEY_PATTERN.fullmatch(record_key):
            return jsonify({"error": "invalid_record_key"}), 400
        try:
            row = get_record(record_key)
        except (requests.RequestException, RuntimeError, ValueError):
            current_app.logger.exception("Research paper lookup failed")
            return jsonify({"error": "storage_unavailable"}), 503
        if not row or row.get("kind") != "paper":
            return jsonify({"error": "not_found"}), 404
        evidence = library_paper_evidence(row)
        if evidence is None:
            return jsonify({"error": "evidence_unavailable"}), 404
        resp = jsonify(evidence)
        resp.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate"
        resp.headers["Vary"] = "Authorization, Cookie"
        return resp

    @app.get("/api/library/data")
    def library_data():
        manifest = load_library_manifest()
        opac = load_koha_snapshot()
        imported = load_inventory()
        exported = public_holdings(opac) if opac else []
        existing = manifest.get("holdings") if isinstance(manifest.get("holdings"), list) else []
        rows = imported if imported is not None else exported or existing
        holdings_status = (
            "imported"
            if imported is not None
            else "koha_export"
            if exported
            else "manifest"
            if existing
            else "unavailable"
        )
        open_only = is_open_access_profile()
        blue_manifest = _load_blue_catalog_manifest()
        if blue_manifest is not None:
            blue_shelf = _blue_shelf_items(blue_manifest)
            hf_pdfs = [
                str(i.get("hf_path") or "")
                for i in (blue_manifest.get("items") or [])
                if isinstance(i, dict) and i.get("origin") in LIBRARY_PDF_ORIGINS
            ]
            cov = _build_domain_coverage(blue_shelf)
            return jsonify(
                {
                    "access_profile": active_access_profile(),
                    "open_access_only": open_only,
                    "ebook_shelf": blue_shelf,
                    "open_access_catalog": blue_shelf,
                    "open_access_domains": cov,
                    "hf_paths": hf_pdfs,
                    "hf_library_repo": LIBRARY_REPO,
                    "hf_library_revision": LIBRARY_REVISION,
                    "hf_docs_repo": DOCS_REPO,
                    "hf_library_url": f"https://huggingface.co/datasets/{LIBRARY_REPO}/tree/{LIBRARY_REVISION}",
                    "ebook_stats": (
                        f"{blue_manifest.get('library_books_with_passages', len(hf_pdfs))}/{len(hf_pdfs)} HF PDFs indexed · "
                        f"{blue_manifest.get('f2_open_resources', 0)} Archipelago_docs open resources"
                    ),
                    "holdings": [] if open_only else rows,
                    "holdings_stats": inventory_stats([] if open_only else rows),
                    "holdings_status": "open_access_excluded" if open_only else holdings_status,
                    "blue_bundle": {
                        "total_items": blue_manifest.get("total_items", len(blue_shelf)),
                        "library_books_total": blue_manifest.get("library_books_total", len(hf_pdfs)),
                        "library_books_with_passages": blue_manifest.get("library_books_with_passages", 0),
                        "f2_open_resources": blue_manifest.get("f2_open_resources", 0),
                        "ocr_needed_pdfs": blue_manifest.get("ocr_needed_pdfs", []),
                    },
                }
            )
        if manifest.get("ebook_shelf"):
            placeholder_titles = {
                "Chapter 1: Foundations & Architecture",
                "Chapter 2: Core Concepts & Practice",
                "Chapter 3: Advanced Topics",
            }
            has_v5_layout = any(
                isinstance(item, dict)
                and not item.get("isPearson")
                and str(item.get("id") or "").startswith("sigir2027_verified_v5/documents/")
                for item in manifest["ebook_shelf"]
            )
            if has_v5_layout:
                manifest["ebook_shelf"] = [
                    item
                    for item in manifest["ebook_shelf"]
                    if not isinstance(item, dict)
                    or item.get("isPearson")
                    or str(item.get("id") or "").startswith("sigir2027_verified_v5/documents/")
                ]
                if isinstance(manifest.get("hf_paths"), list):
                    manifest["hf_paths"] = [
                        p
                        for p in manifest["hf_paths"]
                        if str(p).startswith("sigir2027_verified_v5/documents/")
                    ]
                if open_only:
                    manifest["ebook_shelf"] = [
                        _attach_v5_metadata(item)
                        for item in manifest["ebook_shelf"]
                        if not is_institutional_card(item)
                    ]
                    cat_rows = _open_access_catalog_rows(manifest["ebook_shelf"])
                    cand_rows = (
                        active_passages(getattr(getattr(ctx, "engine", None), "catalog", None))
                        or []
                    )
                    cand_info = (
                        getattr(
                            getattr(getattr(ctx, "engine", None), "catalog", None),
                            "candidate_passages_info",
                            {},
                        )
                        or {}
                    )
                    manifest["open_access_catalog"] = cat_rows
                    manifest["open_access_domains"] = _build_domain_coverage(cat_rows)
                    manifest["corpus_transparency"] = corpus_transparency_summary(
                        graph=getattr(getattr(ctx, "engine", None), "graph", None),
                        legacy_version=str(cand_info.get("corpus_version") or ""),
                        legacy_docs=len(
                            {
                                p.get("doc_id")
                                for p in cand_rows
                                if isinstance(p, dict) and p.get("doc_id")
                            }
                        ),
                        legacy_passages=len(cand_rows),
                    )
                    manifest["v5_stats"] = _load_v5_summary().get("stats") or {}
                    manifest["hf_library_repo"] = LIBRARY_REPO
                    manifest["hf_library_revision"] = LIBRARY_REVISION
                    manifest["hf_library_url"] = (
                        f"https://huggingface.co/datasets/{LIBRARY_REPO}/tree/{LIBRARY_REVISION}"
                    )
                    manifest.pop("journal_issues", None)
                    manifest.pop("subject_counts", None)
                    manifest.pop("opac_daily", None)
                    manifest.pop("koha_source_updated_at", None)
                    manifest.pop("koha_stale", None)
                for item in manifest["ebook_shelf"]:
                    if isinstance(item, dict) and isinstance(item.get("toc"), list):
                        titles = {
                            str(t.get("title") or "") for t in item["toc"] if isinstance(t, dict)
                        }
                        if titles and titles.issubset(placeholder_titles):
                            item["toc"] = [
                                {"title": "TOC not indexed (catalogue-only metadata)", "page": None}
                            ]
                manifest["holdings"] = [] if open_only else rows
                manifest["holdings_stats"] = inventory_stats([] if open_only else rows)
                manifest["holdings_status"] = (
                    "open_access_excluded" if open_only else holdings_status
                )
                manifest["access_profile"] = active_access_profile()
                manifest["open_access_only"] = open_only
                if opac and not open_only:
                    manifest["opac_daily"] = opac.get("opac_daily")
                    manifest["koha_source_updated_at"] = opac.get("source_updated_at")
                    manifest["koha_stale"] = opac.get("stale")
                return jsonify(manifest)

        ebooks = [] if open_only else [public_book(book) for book in load_books()]
        candidate = active_passages(getattr(getattr(ctx, "engine", None), "catalog", None))
        seen_hf_shelf: set[str] = set()
        if candidate is not None:
            info = ctx.engine.catalog.candidate_passages_info
            for cand_doc in catalog_payload(
                candidate, str(info["corpus_version"]), str(info["sha256"])
            ).get("documents", []):
                doc_id = str(cand_doc.get("id") or "")
                if not doc_id:
                    continue
                seen_hf_shelf.add(doc_id.rsplit("/", 1)[-1].lower())
                item = dict(DATASET_BOOK)
                item.update(
                    {
                        "id": doc_id,
                        "title": cand_doc.get("title") or doc_id,
                        "author": cand_doc.get("authors") or CATALOG_AUTHOR,
                        "domain": cand_doc.get("dom_label") or "Open Access",
                        "open_url": cand_doc.get("open_url") or cand_doc.get("source_url") or "",
                        "desc": cand_doc.get("attribution_notice")
                        or "Verified open-access passage source.",
                        "evidence_state": cand_doc.get("evidence_state")
                        or EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
                    }
                )
                ebooks.append(item)

        hf_paths = sorted(
            load_hf_paths(),
            key=lambda p: (0 if "/" in p else 1, p.lower()),
        )
        # §4: the shelf must match the catalog's dedupe, otherwise the same file
        # appears in one surface and not the other (basename collisions).
        for path in hf_paths:
            if "librarian_uploads/" in path.lower():
                continue
            _shelf_base = path.rsplit("/", 1)[-1].lower()
            if _shelf_base in seen_hf_shelf:
                continue
            seen_hf_shelf.add(_shelf_base)
            item = dict(DATASET_BOOK)
            ostep = ostep_chapter_info(path) or {}
            page_prov = resolve_page_provenance(path, 1)
            dom_key = _catalog_document_domain(path)
            item.update(
                {
                    "id": path,
                    "title": format_canonical_title(path, hf_title(path)),
                    "author": CATALOG_AUTHOR,
                    "dom": dom_key,
                    "dom_label": _domain_label_for(dom_key),
                    "domain": _domain_label_for(dom_key),
                    "isPaper": _dataset_domain(path) == "Paper",
                    "open_url": paper_url(path, 1),
                    "hf_url": hf_blob_url(LIBRARY_REPO, path),
                    "reader_base_url": paper_url(path, 1),
                    "evidence_state": EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
                    "evidence_state_label": EVIDENCE_STATE_LABELS[
                        EVIDENCE_STATE_AVAILABLE_FULL_TEXT
                    ],
                    "page_offset": page_prov["page_offset"],
                    **ostep,
                }
            )
            ebooks.append(item)
        # Same closed-world rule as /api/catalog/all (§3, §4): the Library page must show the
        # identical dataset-backed collection, not a second, unfiltered one.
        if not open_only:
            inventory = load_dataset_inventory()
            ebooks = [
                item
                for item in ebooks
                if (
                    str(item.get("id") or "").startswith(("dataset:", "sigir2027_verified_v5/"))
                    or (
                        pearson_eligibility(
                            {"isbn": item.get("isbn"), "id": item.get("id")}, inventory
                        )[0]
                        if item.get("isbn")
                        else is_dataset_pdf(item.get("id"), inventory)
                    )
                )
            ]
        payload: dict[str, Any] = {
            "access_profile": active_access_profile(),
            "open_access_only": open_only,
            "ebook_shelf": [_attach_v5_metadata(b) for b in ebooks] if open_only else ebooks,
            "hf_paths": [p for p in hf_paths if "librarian_uploads/" not in p.lower()],
            "hf_library_repo": LIBRARY_REPO,
            "hf_library_revision": LIBRARY_REVISION,
            "hf_docs_repo": DOCS_REPO,
            "ebook_stats": (
                f"{len(ebooks)} open-access HF books, papers & datasets"
                if open_only
                else f"{len(ebooks)} institutional & open-access resources"
            ),
            "holdings": [] if open_only else rows,
            "holdings_stats": inventory_stats([] if open_only else rows),
            "holdings_status": "open_access_excluded" if open_only else holdings_status,
        }
        if open_only:
            oa_catalog = _open_access_catalog_rows(payload["ebook_shelf"])
            cand_rows = candidate or []
            cand_info = (
                getattr(
                    getattr(getattr(ctx, "engine", None), "catalog", None),
                    "candidate_passages_info",
                    {},
                )
                or {}
            )
            payload["open_access_catalog"] = oa_catalog
            payload["open_access_domains"] = _build_domain_coverage(oa_catalog)
            payload["corpus_transparency"] = corpus_transparency_summary(
                graph=getattr(getattr(ctx, "engine", None), "graph", None),
                legacy_version=str(cand_info.get("corpus_version") or ""),
                legacy_docs=len(
                    {p.get("doc_id") for p in cand_rows if isinstance(p, dict) and p.get("doc_id")}
                ),
                legacy_passages=len(cand_rows),
            )
            payload["v5_stats"] = _load_v5_summary().get("stats") or {}
            payload["hf_library_url"] = (
                f"https://huggingface.co/datasets/{LIBRARY_REPO}/tree/{LIBRARY_REVISION}"
            )
        else:
            payload["opac_daily"] = opac.get("opac_daily") if opac else None
            payload["koha_source_updated_at"] = opac.get("source_updated_at") if opac else None
            payload["koha_stale"] = opac.get("stale") if opac else None
            payload["journal_issues"] = []
            payload["subject_counts"] = []
        return jsonify(payload)

    @app.post("/api/library/import")
    def import_library_inventory():
        """Replace the library holdings snapshot from an authorized librarian CSV."""
        principal, _error = ctx.auth.principal()
        if principal is None or principal.get("role") not in LIBRARIAN_ROLES:
            return jsonify(
                {
                    "error": "forbidden",
                    "detail": "A librarian or administrator session is required.",
                }
            ), 403
        upload = request.files.get("file")
        if (
            upload is None
            or not upload.filename
            or not upload.filename.lower().endswith(INVENTORY_FILENAME_SUFFIX)
        ):
            return jsonify(
                {"error": "invalid_file", "detail": "Choose a CSV inventory export."}
            ), 400
        raw_bytes = upload.read(MAX_CONTENT_LENGTH_BYTES + 1)
        if len(raw_bytes) > MAX_CONTENT_LENGTH_BYTES:
            return jsonify(
                {"error": "file_too_large", "detail": "CSV file exceeds maximum size limit."}
            ), 413
        try:
            rows = ctx.inventory.parse(raw_bytes)
        except ValueError as exc:
            return jsonify({"error": "invalid_csv", "detail": str(exc)}), 400
        try:
            ctx.inventory.save(rows)
        except (requests.RequestException, RuntimeError):
            current_app.logger.exception("Library inventory persistence failed")
            return jsonify(
                {
                    "error": "storage_unavailable",
                    "detail": "The inventory was not saved. Supabase storage is unavailable.",
                }
            ), 503
        return jsonify({"ok": True, "holdings_stats": inventory_stats(rows)}), 200

    @app.get("/data/catalogs/pearson_bookshelf.json")
    def pearson_manifest():
        """Resolver manifest for Pearson navigation, pre-filtered by the closed-world rule."""
        if ctx.auth.required():
            principal, _error = ctx.auth.principal()
            if principal is None:
                return jsonify({"error": "authentication_required"}), 401
        if is_open_access_profile():
            return jsonify({"error": "not_found"}), 404
        entries = [public_book(entry) for entry in eligible_pearson_entries()]
        return jsonify({"books": entries, "total": len(entries)})

    @app.get("/api/catalog/all")
    def catalog_all():
        open_only = is_open_access_profile()
        candidate = active_passages(getattr(getattr(ctx, "engine", None), "catalog", None))
        if candidate is not None:
            info = ctx.engine.catalog.candidate_passages_info
            base_payload = catalog_payload(
                candidate, str(info["corpus_version"]), str(info["sha256"])
            )
            docs = list(base_payload.get("documents") or [])
            seen_ids = {str(d.get("id") or "") for d in docs}
            seen_basenames = {
                str(d.get("id") or "").rsplit("/", 1)[-1].lower() for d in docs if d.get("id")
            }
            for path in sorted(load_hf_paths(), key=lambda p: (0 if "/" in p else 1, p.lower())):
                if "librarian_uploads/" in path.lower():
                    continue
                if open_only and (
                    is_restricted_artifact_path(path) or is_d14_excluded_commercial(path)
                ):
                    continue
                base = path.rsplit("/", 1)[-1].lower()
                if path in seen_ids or base in seen_basenames:
                    continue
                seen_ids.add(path)
                seen_basenames.add(base)
                is_textbook = (
                    "ostep" in path.lower()
                    or "deisenroth" in path.lower()
                    or "books/" in path.lower()
                    or "textbooks/" in path.lower()
                )
                dom_key = _catalog_document_domain(path)
                ostep = ostep_chapter_info(path) or {}
                page_prov = resolve_page_provenance(path, 1)
                docs.append(
                    {
                        "id": path,
                        "title": format_canonical_title(path, hf_title(path)),
                        "authors": CATALOG_AUTHOR,
                        "year": CATALOG_YEAR,
                        "cat": "textbook" if is_textbook else "paper",
                        "dom": dom_key,
                        "dom_label": _domain_label_for(dom_key),
                        "collection": "open_source",
                        "is_pearson": False,
                        "book_type": "pdf",
                        "page_verified": False,
                        "source_category": (
                            "oa_full_text_textbook" if is_textbook else "oa_research_paper"
                        ),
                        "source_kind": SOURCE_KIND_VERIFIED_FULL_TEXT,
                        "source_kind_label": SOURCE_KIND_LABELS[SOURCE_KIND_VERIFIED_FULL_TEXT],
                        "evidence_state": EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
                        "evidence_state_label": EVIDENCE_STATE_LABELS[
                            EVIDENCE_STATE_AVAILABLE_FULL_TEXT
                        ],
                        "clickable": True,
                        "page_offset": page_prov["page_offset"],
                        "open_url": paper_url(path, 1),
                        "hf_url": hf_blob_url(LIBRARY_REPO, path),
                        "pdf": path,
                        "topics": ["Open Textbook" if is_textbook else "Open Research Paper"],
                        **ostep,
                    }
                )
            base_payload["documents"] = docs
            base_payload["total"] = len(docs)
            base_payload["access_profile"] = active_access_profile()
            base_payload["open_access_only"] = open_only
            base_payload["hf_library_repo"] = LIBRARY_REPO
            base_payload["hf_library_revision"] = LIBRARY_REVISION
            base_payload["hf_docs_repo"] = DOCS_REPO
            _cov = _build_domain_coverage(docs)
            base_payload["domains"] = [d for d in _cov if d["canonical"]]
            base_payload["unassigned_domains"] = [d for d in _cov if not d["canonical"]]
            return jsonify(base_payload)
        docs = []
        existing = set()
        for book in [] if open_only else load_books():
            book_id = book.get("id")
            if not book_id or book_id in existing:
                continue
            existing.add(book_id)
            title = book.get("title") or ""
            dom_key = _catalog_document_domain(title, str(book.get("domain") or ""))
            book_type = str(book.get("book_type") or "pdf").strip().lower()
            docs.append(
                {
                    "id": book_id,
                    "book_id": book_id,
                    "isbn": book.get("isbn") or "",
                    "title": title,
                    "authors": book.get("author") or CATALOG_FALLBACK_AUTHORS,
                    "year": book.get("year", CATALOG_FALLBACK_YEAR),
                    "cat": "textbook",
                    "dom": dom_key,
                    "dom_label": _DOMAIN_LABELS.get(dom_key, "UNKNOWN"),
                    "collection": "library_pearson",
                    "is_pearson": True,
                    "book_type": book_type,
                    "page_verified": False,
                    "source_category": "pearson_catalogue_only",
                    "source_kind": SOURCE_KIND_INSTITUTIONAL,
                    "source_kind_label": SOURCE_KIND_LABELS[SOURCE_KIND_INSTITUTIONAL],
                    "evidence_state": EVIDENCE_STATE_AUTHORIZED_EXTERNAL,
                    "evidence_state_label": EVIDENCE_STATE_LABELS[
                        EVIDENCE_STATE_AUTHORIZED_EXTERNAL
                    ],
                    "clickable": True,
                    "open_url": f"/open/{book_id}",
                    "pdf": "",
                    "topics": [book.get("domain")] if book.get("domain") else [PEARSON_DOMAIN],
                }
            )
        seen_hf_basenames: set[str] = set()
        # Prefer canonical structured paths (`books/papers/...`, `books/textbooks/...`, `archipelago-books-cs/...`)
        # over bare root mirror copies so each open-access source appears cleanly once.
        hf_paths_sorted = sorted(
            load_hf_paths(),
            key=lambda p: (0 if "/" in p else 1, p.lower()),
        )
        for path in hf_paths_sorted:
            if "librarian_uploads/" in path.lower():
                continue
            base = path.rsplit("/", 1)[-1].lower()
            if path in existing or base in seen_hf_basenames:
                continue
            existing.add(path)
            seen_hf_basenames.add(base)
            is_textbook = (
                "ostep" in path.lower()
                or "deisenroth" in path.lower()
                or "textbooks/" in path.lower()
            )
            dom_key = _catalog_document_domain(path)
            ostep = ostep_chapter_info(path) or {}
            page_prov = resolve_page_provenance(path, 1)
            docs.append(
                {
                    "id": path,
                    "title": format_canonical_title(path, hf_title(path)),
                    "authors": CATALOG_AUTHOR,
                    "year": CATALOG_YEAR,
                    "cat": "textbook" if is_textbook else "paper",
                    "dom": dom_key,
                    "dom_label": _DOMAIN_LABELS.get(dom_key, "UNKNOWN"),
                    "collection": "open_source",
                    "is_pearson": False,
                    "book_type": "pdf",
                    "page_verified": False,
                    "source_category": (
                        "oa_full_text_textbook" if is_textbook else "oa_research_paper"
                    ),
                    "source_kind": SOURCE_KIND_VERIFIED_FULL_TEXT,
                    "source_kind_label": SOURCE_KIND_LABELS[SOURCE_KIND_VERIFIED_FULL_TEXT],
                    "evidence_state": EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
                    "evidence_state_label": EVIDENCE_STATE_LABELS[
                        EVIDENCE_STATE_AVAILABLE_FULL_TEXT
                    ],
                    "clickable": True,
                    "page_offset": page_prov["page_offset"],
                    "open_url": paper_url(path, None),
                    "pdf": path,
                    "topics": ["Open Textbook" if is_textbook else "Open Research Paper"],
                    **ostep,
                }
            )
        for entry in load_d14_source_registry().values():
            doc_id = str(entry.get("doc_id") or "").strip()
            base = doc_id.rsplit("/", 1)[-1].lower() if doc_id else ""
            if not doc_id or doc_id in existing or base in seen_hf_basenames:
                continue
            existing.add(doc_id)
            if base:
                seen_hf_basenames.add(base)
            dom_key = _catalog_document_domain(entry["title"], entry["domain"])
            if entry["is_approved_oa"]:
                oa_url = (
                    paper_url(doc_id, None)
                    if entry["origin"] == "baseline_v2_hf_cache"
                    else d14_canonical_oa_url(entry["source_id"])
                )
                if not oa_url:
                    continue
                docs.append(
                    {
                        "id": doc_id,
                        "source_id": entry["source_id"],
                        "title": entry["title"],
                        "authors": entry["authors"] or CATALOG_AUTHOR,
                        "year": CATALOG_YEAR,
                        "cat": "textbook" if entry["source_format"] == "pdf" else "reference",
                        "dom": dom_key,
                        "dom_label": _domain_label_for(dom_key),
                        "collection": "corpus_v3_d14_oa",
                        "is_pearson": False,
                        "book_type": entry["source_format"],
                        "page_verified": False,
                        "source_category": "oa_full_text_textbook",
                        "source_kind": SOURCE_KIND_VERIFIED_FULL_TEXT,
                        "source_kind_label": SOURCE_KIND_LABELS[SOURCE_KIND_VERIFIED_FULL_TEXT],
                        "evidence_state": EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
                        "evidence_state_label": EVIDENCE_STATE_LABELS[
                            EVIDENCE_STATE_AVAILABLE_FULL_TEXT
                        ],
                        "license_name": entry["license_name"],
                        "license_url": entry["license_url"],
                        "clickable": True,
                        "open_url": oa_url,
                        "pdf": doc_id if entry["source_format"] == "pdf" else "",
                        "topics": [entry["domain"] or "Open Access"],
                    }
                )
            elif entry["is_excluded_commercial"] and open_only:
                docs.append(
                    {
                        "id": doc_id,
                        "source_id": entry["source_id"],
                        "title": entry["title"],
                        "authors": entry["authors"] or CATALOG_FALLBACK_AUTHORS,
                        "year": CATALOG_FALLBACK_YEAR,
                        "cat": "textbook",
                        "dom": dom_key,
                        "dom_label": _domain_label_for(dom_key),
                        "collection": "excluded_commercial_metadata_only",
                        "is_pearson": False,
                        "book_type": "catalog_card",
                        "page_verified": False,
                        "source_category": "metadata_only_catalog_card",
                        "source_kind": SOURCE_KIND_METADATA_ONLY,
                        "source_kind_label": SOURCE_KIND_LABELS[SOURCE_KIND_METADATA_ONLY],
                        "evidence_state": EVIDENCE_STATE_METADATA_ONLY,
                        "evidence_state_label": EVIDENCE_STATE_LABELS[EVIDENCE_STATE_METADATA_ONLY],
                        "clickable": False,
                        "reader_resolvable": False,
                        "open_url": "",
                        "pdf": "",
                        "topics": [entry["domain"] or "Metadata-Only Reference"],
                    }
                )
        # Closed-world enforcement (§3): keep only documents the dataset actually backs.
        # Pearson entries are admitted only under the OD-2 Option C rule (ISBN-matched
        # dataset record + edition identity). Everything else is dropped with a reason.
        # The open-access profile is left untouched in this increment (see OPEN-3).
        excluded: dict[str, int] = {"not_in_dataset": 0, "pearson_unverified": 0}
        if not open_only:
            inventory = load_dataset_inventory()
            kept = []
            for d in docs:
                if d.get("is_pearson"):
                    eligible, _reason = pearson_eligibility(d, inventory)
                    if not eligible:
                        excluded["pearson_unverified"] += 1
                        continue
                elif not is_dataset_pdf(d.get("id"), inventory):
                    excluded["not_in_dataset"] += 1
                    continue
                kept.append(d)
            docs = kept

        return jsonify(
            {
                "access_profile": active_access_profile(),
                "open_access_only": open_only,
                "documents": docs,
                "total": len(docs),
                "domains": [d for d in _build_domain_coverage(docs) if d["canonical"]],
                "unassigned_domains": [d for d in _build_domain_coverage(docs) if not d["canonical"]],
                "excluded": excluded,
            }
        )
