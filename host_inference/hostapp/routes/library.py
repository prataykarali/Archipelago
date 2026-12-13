"""Library catalogue and holdings routes.

One concern: exposing the library shelf (Pearson e-books + dataset papers),
accepting an authorised librarian holdings import, and listing every catalogued
document for the UI.
"""

from __future__ import annotations

from engine.access_profile import (
    active_access_profile,
    d14_canonical_oa_url,
    is_institutional_card,
    is_open_access_profile,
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
from library_index import hf_title, load_hf_paths, paper_url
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
from ..koha_bridge import load_koha_snapshot, public_holdings
from ..research_intake_store import get_record
from ..research_library_evidence import RECORD_KEY_PATTERN, library_paper_evidence
from .candidate_corpus import active_passages, catalog_payload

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
_DOMAIN_LABELS: dict[str, str] = dict(CANONICAL_DOMAINS)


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
    """Map any library document onto one of the 12 canonical CS/AI domains."""
    title_low = (title_or_path or "").lower()
    combined = f"{title_low} {(domain_hint or '').lower()}"
    if any(k in title_low for k in ("ostep", "operating system", "paging", "virtual memory")):
        return "os"
    if any(
        k in title_low
        for k in ("database", "dbms", "sql", "web technology", "web development", "html5")
    ):
        return "dbms"
    if any(k in title_low for k in ("algorithm", "data structure", "programming in c")):
        return "dsa"
    if any(k in title_low for k in ("cryptography", "network security", "constitutionalai")):
        return "sec"
    if any(
        k in title_low
        for k in ("computer networks", "computer communications", "wireless", "iot fundamentals")
    ):
        return "net"
    if any(k in title_low for k in ("compiler", "outlines", "willard2023")):
        return "cmp"
    if any(k in combined for k in ("automata", "formal language", "turing")):
        return "aut"
    if any(k in title_low for k in ("probability", "statistics", "kingma2013", "ho2020")):
        return "prob"
    if any(
        k in title_low
        for k in ("deisenroth", "math", "signal processing", "image processing", "quantitative")
    ):
        return "math"
    if any(
        k in title_low
        for k in (
            "software engineering",
            "computer fundamentals",
            "objective english",
            "general knowledge",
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
            "ai_ml",
            "aiml",
            "backpropagation",
        )
    ):
        return "ai"
    return "unknown"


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
                    item for item in manifest["ebook_shelf"] if not is_institutional_card(item)
                ]
            for item in manifest["ebook_shelf"]:
                if isinstance(item, dict) and isinstance(item.get("toc"), list):
                    titles = {str(t.get("title") or "") for t in item["toc"] if isinstance(t, dict)}
                    if titles and titles.issubset(placeholder_titles):
                        item["toc"] = [
                            {"title": "TOC not indexed (catalogue-only metadata)", "page": None}
                        ]
            manifest["holdings"] = [] if open_only else rows
            manifest["holdings_stats"] = inventory_stats([] if open_only else rows)
            manifest["holdings_status"] = "open_access_excluded" if open_only else holdings_status
            manifest["access_profile"] = active_access_profile()
            manifest["open_access_only"] = open_only
            if opac and not open_only:
                manifest["opac_daily"] = opac.get("opac_daily")
                manifest["koha_source_updated_at"] = opac.get("source_updated_at")
                manifest["koha_stale"] = opac.get("stale")
            return jsonify(manifest)

        ebooks = [] if open_only else [public_book(book) for book in load_books()]
        # §4: the shelf must match the catalog's dedupe, otherwise the same file
        # appears in one surface and not the other (basename collisions).
        seen_hf_shelf: set[str] = set()
        for path in load_hf_paths():
            _shelf_base = path.rsplit("/", 1)[-1].lower()
            if _shelf_base in seen_hf_shelf:
                continue
            seen_hf_shelf.add(_shelf_base)
            item = dict(DATASET_BOOK)
            ostep = ostep_chapter_info(path) or {}
            page_prov = resolve_page_provenance(path, 1)
            item.update(
                {
                    "id": path,
                    "title": format_canonical_title(path, hf_title(path)),
                    "domain": _dataset_domain(path),
                    "open_url": paper_url(path, 1),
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
                    pearson_eligibility(
                        {"isbn": item.get("isbn"), "id": item.get("id")}, inventory
                    )[0]
                    if item.get("isbn")
                    else is_dataset_pdf(item.get("id"), inventory)
                )
            ]
        return jsonify(
            {
                "access_profile": active_access_profile(),
                "open_access_only": open_only,
                "ebook_shelf": ebooks,
                "ebook_stats": (
                    f"{len(ebooks)} open-access documents"
                    if open_only
                    else f"{len(ebooks)} institutional e-books · passwords are not shown"
                ),
                "holdings": [] if open_only else rows,
                "holdings_stats": inventory_stats([] if open_only else rows),
                "holdings_status": "open_access_excluded" if open_only else holdings_status,
                "opac_daily": (opac.get("opac_daily") if opac and not open_only else None),
                "koha_source_updated_at": (
                    opac.get("source_updated_at") if opac and not open_only else None
                ),
                "koha_stale": (opac.get("stale") if opac and not open_only else None),
                "journal_issues": [],
                "subject_counts": [],
            }
        )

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
        """Resolver manifest for Pearson navigation, pre-filtered by the closed-world rule.

        ``ui/js/02--kw-highlights.js`` builds ``state.PEARSON_BOOK_CATALOG`` from this path
        to map a catalogue id / ISBN / slug onto a reader URL. The path was never routed,
        so every page load 404'd and the map stayed empty. Serving the raw shelf would
        reintroduce entries the catalogue endpoints exclude (§3), so this returns exactly
        the rows that pass OD-2 Option C.
        """
        entries = eligible_pearson_entries()
        return jsonify({"books": entries, "total": len(entries)})

    @app.get("/api/catalog/all")
    def catalog_all():
        candidate = active_passages(getattr(ctx.engine, "catalog", None))
        if candidate is not None:
            info = ctx.engine.catalog.candidate_passages_info
            return jsonify(
                catalog_payload(candidate, str(info["corpus_version"]), str(info["sha256"]))
            )
        open_only = is_open_access_profile()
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
                        "dom_label": _DOMAIN_LABELS.get(dom_key, "UNKNOWN"),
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
                        "dom_label": _DOMAIN_LABELS.get(dom_key, "UNKNOWN"),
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

        domain_counts = {key: 0 for key, _ in CANONICAL_DOMAINS}
        for d in docs:
            dk = d.get("dom") or "unknown"
            if dk in domain_counts:
                domain_counts[dk] += 1
        domains_summary = [
            {"key": key, "label": label, "count": domain_counts[key]}
            for key, label in CANONICAL_DOMAINS
        ]
        return jsonify(
            {
                "access_profile": active_access_profile(),
                "open_access_only": open_only,
                "documents": docs,
                "total": len(docs),
                "domains": domains_summary,
                "excluded": excluded,
            }
        )
