"""Helpers for building Archipelago Blue's unified HF serving bundle.

Combines:
1. Declared V5 PDFs and net-new archive PDFs in ``Prataykarali/Library_books``
   — reusing ``cumulative_passages.jsonl`` and extracting missing/archive PDFs
   with PyMuPDF (+ Tesseract OCR fallback).
2. Open canonical resources, passages, concepts, and ``VERIFIED_ACTIVE`` edges
   from ``Prataykarali/Archipelago_docs/canonical_f2/`` (read-only).
3. ``host_inference/fixtures/okf_graph_v2_d14.json`` (631 concepts / 1,943 edges).

Security: Reads ``HF_TOKEN`` from the environment only; never logs or stores it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from typing import Any

import fitz

LIBRARY_REPO = "Prataykarali/Library_books"
LIBRARY_REVISION = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"
DOCS_REPO = "Prataykarali/Archipelago_docs"
CUMULATIVE_PASSAGES_PATH = "sigir2027_verified_v5/passages/cumulative_passages.jsonl"
F2_SQLITE_PATH = "canonical_f2/archipelago_f2_canonical.sqlite"
ARCHIVE_ALLOWED_PREFIXES = (
    "archive/ingestion/", "archive/legacy/pre_v5/artifacts_papers/",
    "archive/legacy/pre_v5/artifacts_papers_legacy/", "archive/legacy/pre_v5/releases/",
)
ARCHIVE_EXCLUDED_SUBSTRINGS = ("librarian_uploads/", "_test_")
ARCHIVE_BOOK_MARKERS = ("think_python", "cnp3.pdf", "/books/")
ARCHIVE_PAPER_MARKERS = ("artifacts_papers", "chernoff_hoeffding", "/papers/")

REPO_ROOT = Path(__file__).resolve().parents[2]
V5_SUMMARY_FILE = REPO_ROOT / "host_inference" / "fixtures" / "v5_open_catalog_summary.json"
V5_FILES_FILE = REPO_ROOT / "host_inference" / "fixtures" / "hf_v5_files.json"
D14_GRAPH_FILE = REPO_ROOT / "host_inference" / "fixtures" / "okf_graph_v2_d14.json"

CHUNK_TARGET_WORDS = 220
CHUNK_MIN_WORDS = 25
MIN_PAGE_TEXT_CHARS = 40
MAX_PASSAGE_CHARS = 2400
MAX_SOURCES_PER_CONCEPT = 16
MAX_PASSAGES_PER_PDF_CAP = 350
MAX_OCR_PAGES = 25
OCR_DPI = 200
OCR_TIMEOUT_SECONDS = 30
MIN_TITLE_CHARS = 8
MAX_TITLE_CHARS = 160
MAX_TITLE_LINES = 18

DOMAIN_LABELS: dict[str, str] = {
    "os": "Operating Systems", "dbms": "Database Systems", "dsa": "Data Structures & Algorithms",
    "net": "Computer Networks", "cmp": "Compilers & Languages", "aut": "Automata & Computation",
    "math": "Mathematics for Computing", "prob": "Probability & Statistics", "sec": "Information Security",
    "ai": "AI & Machine Learning", "se": "Software Engineering", "coa": "Computer Architecture",
}
DOMAIN_ALIASES: dict[str, str] = {
    "distributed_systems": "net", "distributed systems": "net", "algorithms": "dsa",
    "ir_ml": "ai", "db": "dbms", "systems": "os", "security": "sec", "ml": "ai",
}
_SPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_HEX_STEM_RE = re.compile(r"^[0-9a-f]{24,}$", re.IGNORECASE)
_F2_STOP = frozenset({"the", "and", "for", "with", "that", "from", "into", "using"})
_BAD_TITLE_PREFIXES = ("arxiv:", "http://", "https://", "doi:", "proceedings of", "published ", "preprint", "copyright")
_LIB_ORIGINS = frozenset({"library_books_existing", "library_books_pymupdf", "library_books_ocr"})


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _norm_domain(raw_key: str | None, fallback_path: str = "") -> str:
    key = str(raw_key or "").strip().lower()
    if key in DOMAIN_LABELS:
        return key
    if key in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[key]
    low = f"{key} {fallback_path}".lower()
    hints = (
        (("ostep", "operating", "paging", "schedul", "kernel", "posix", "virtual"), "os"),
        (("dbms", "sql", "database", "dbdesign", "icdt", "postgres", "btree"), "dbms"),
        (("algorithm", "comb", "keller", "trotter", "erickson", "isaac", "esa", "stacs", "itcs"), "dsa"),
        (("network", "distributed", "aspnes", "hirvonen", "disc", "tls", "rfc", "http", "cnp3", "tcp"), "net"),
        (("compiler", "itp", "parsing", "language", "programming", "python"), "cmp"),
        (("automata", "turing", "complexity", "computation"), "aut"),
        (("linalg", "hefferon", "deisenroth", "math", "optimiz", "dmoi", "mcs", "discrete"), "math"),
        (("stat", "prob", "openintro", "bayesian", "chernoff", "hoeffding"), "prob"),
        (("crypto", "security", "owasp", "attack", "cipher"), "sec"),
        (("software", "amakobe", "esem", "lifecycle", "testing", "design pattern"), "se"),
        (("arch", "cpu", "cache", "risc", "hardware"), "coa"),
    )
    for needles, code in hints:
        if any(n in low for n in needles):
            return code
    return "ai"


def _is_generic_title(value: str) -> bool:
    clean = _SPACE_RE.sub(" ", str(value or "")).strip()
    if not clean:
        return True
    low = clean.lower().removesuffix(".pdf")
    if low in {"unknown", "untitled", "original", "document", "paper", "microsoft word", "arxiv"}:
        return True
    if _HEX_STEM_RE.match(low) or low.startswith(("microsoft word -", "arxiv:")):
        return True
    return len(clean) < 4


def _pretty_title(hf_path: str, meta_title: str = "") -> str:
    clean = _SPACE_RE.sub(" ", str(meta_title or "")).strip()
    if not _is_generic_title(clean):
        return clean
    parts = [p for p in hf_path.split("/") if p]
    stem = parts[-1].removesuffix(".pdf")
    if stem.lower() == "original" and len(parts) >= 2:
        stem = parts[-2]
    return _SPACE_RE.sub(" ", stem.replace("_", " ").replace("-", " ")).strip()


def _infer_pdf_metadata(doc: Any, hf_path: str, fallback_title: str = "", fallback_author: str = "") -> tuple[str, str]:
    """Infer readable title and author from PDF metadata or page-1 headline lines."""
    meta = getattr(doc, "metadata", None) or {}
    raw_title = str(fallback_title or "").strip()
    if _is_generic_title(raw_title):
        raw_title = str(meta.get("title") or "").strip()
    title = "" if _is_generic_title(raw_title) else _SPACE_RE.sub(" ", raw_title)[:MAX_TITLE_CHARS]

    if not title and len(doc) > 0:
        try:
            page_text = doc[0].get_text("text") or ""
        except Exception:
            page_text = ""
        for raw_line in page_text.splitlines()[:MAX_TITLE_LINES]:
            line = _SPACE_RE.sub(" ", raw_line).strip(" \t|-·•")
            if not (MIN_TITLE_CHARS <= len(line) <= MAX_TITLE_CHARS):
                continue
            low = line.lower()
            if any(low.startswith(p) for p in _BAD_TITLE_PREFIXES):
                continue
            if re.fullmatch(r"[\d\s.\-/:]+", line) or low.startswith("page ") or "@" in line:
                continue
            if sum(ch.isalpha() for ch in line) < 6:
                continue
            title = line
            break

    if not title:
        title = _pretty_title(hf_path)

    raw_author = str(fallback_author or "").strip()
    if not raw_author or raw_author.lower() in {"unknown", "open access (hf library_books)"}:
        meta_author = _SPACE_RE.sub(" ", str(meta.get("author") or "")).strip()
        if meta_author and meta_author.lower() not in {"unknown", "admin", "user", "author", "latex"}:
            raw_author = meta_author[:MAX_TITLE_CHARS]
    return title, raw_author or "Open Access (HF Library_books)"


def _archive_source_type(hf_path: str) -> str:
    low = hf_path.lower()
    if any(m in low for m in ARCHIVE_BOOK_MARKERS):
        return "book"
    if any(m in low for m in ARCHIVE_PAPER_MARKERS):
        return "paper"
    return "paper"


def _chunk_page_text(text: str) -> list[tuple[int, str]]:
    """Split a PDF page's text into bounded word chunks preserving offset."""
    normalized = _SPACE_RE.sub(" ", text or "").strip()
    if len(normalized) < MIN_PAGE_TEXT_CHARS:
        return []
    words = normalized.split(" ")
    chunks: list[tuple[int, str]] = []
    idx, char_cursor = 0, 0
    while idx < len(words):
        window = words[idx : idx + CHUNK_TARGET_WORDS]
        if len(window) < CHUNK_MIN_WORDS and chunks:
            break
        snippet = " ".join(window)[:MAX_PASSAGE_CHARS]
        pos = normalized.find(window[0], max(0, char_cursor - 10))
        chunks.append((max(0, pos), snippet))
        char_cursor = (max(0, pos) + len(snippet)) if pos >= 0 else char_cursor + len(snippet)
        idx += CHUNK_TARGET_WORDS
        if idx < len(words) and len(words) - idx < CHUNK_MIN_WORDS:
            break
    return chunks


def _ocr_page_text(page: Any) -> str:
    """Run bounded Tesseract OCR on a scanned PDF page without using a shell."""
    try:
        pix = page.get_pixmap(dpi=OCR_DPI)
        proc = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "6"],
            input=pix.tobytes("png"),
            capture_output=True,
            timeout=OCR_TIMEOUT_SECONDS,
            check=False,
        )
        return proc.stdout.decode("utf-8", errors="replace") if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _extract_pdf_passages(
    pdf_path: Path,
    hf_path: str,
    source_id: str,
    title: str,
    author: str,
    domain_key: str,
    license_label: str,
    *,
    infer_meta: bool = False,
) -> tuple[list[dict[str, Any]], int, str, str, str, str]:
    """Extract page-anchored passages from one PDF via PyMuPDF with OCR fallback."""
    passages: list[dict[str, Any]] = []
    try:
        doc = fitz.open(str(pdf_path))
    except Exception as exc:
        return [], 0, f"open_failed:{type(exc).__name__}", title, author, domain_key
    used_ocr = False
    eff_title, eff_author, eff_domain = title, author, domain_key
    try:
        if infer_meta:
            eff_title, eff_author = _infer_pdf_metadata(doc, hf_path, title, author)
        page_count = len(doc)
        step = max(1, page_count // MAX_PASSAGES_PER_PDF_CAP) if page_count > MAX_PASSAGES_PER_PDF_CAP else 1

        def _append_chunks(page_num: int, raw_text: str, origin: str) -> None:
            for off, snippet in _chunk_page_text(raw_text):
                passages.append({
                    "id": f"{source_id}::p{page_num}::off{off}", "passage_id": f"{source_id}::p{page_num}::off{off}",
                    "doc_id": hf_path, "source_id": source_id, "hf_repo": LIBRARY_REPO, "hf_path": hf_path,
                    "hf_revision": LIBRARY_REVISION, "title": eff_title, "source_title": eff_title,
                    "author": eff_author, "authors": eff_author, "domain": DOMAIN_LABELS[eff_domain],
                    "domain_key": eff_domain, "page": page_num, "page_number": page_num, "section": "",
                    "section_title": "", "license": license_label, "origin": origin, "text": snippet,
                })
                if len(passages) >= MAX_PASSAGES_PER_PDF_CAP:
                    break

        for page_idx in range(0, page_count, step):
            try:
                raw_text = doc[page_idx].get_text("text") or ""
            except Exception:
                continue
            _append_chunks(page_idx + 1, raw_text, "library_books_pymupdf")
            if len(passages) >= MAX_PASSAGES_PER_PDF_CAP:
                break

        if not passages and page_count > 0:
            used_ocr = True
            for page_idx in range(min(page_count, MAX_OCR_PAGES)):
                ocr_text = _ocr_page_text(doc[page_idx])
                if ocr_text:
                    _append_chunks(page_idx + 1, ocr_text, "library_books_ocr")
                if len(passages) >= MAX_PASSAGES_PER_PDF_CAP:
                    break

        if infer_meta:
            sample = f"{eff_title} {passages[0]['text'][:600] if passages else ''}"
            eff_domain = _norm_domain(domain_key if domain_key in DOMAIN_LABELS and domain_key != "ai" else "", f"{hf_path} {sample}")
            label = DOMAIN_LABELS[eff_domain]
            for psg in passages:
                psg["domain_key"] = eff_domain
                psg["domain"] = label
    finally:
        doc.close()
    status = ("ok_ocr" if used_ocr else "ok") if passages else "needs_ocr_no_text"
    return passages, page_count, status, eff_title, eff_author, eff_domain


def _load_f2_bundle(sqlite_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Extract open-license passages, catalog resources, and verified edges from F2 SQLite."""
    con = sqlite3.connect(str(sqlite_path))
    try:
        con.row_factory = sqlite3.Row
        sources = {r["source_id"]: dict(r) for r in con.execute("SELECT * FROM sources")}
        resources = [dict(r) for r in con.execute("SELECT * FROM resources")]
        concepts = {r["concept_id"]: dict(r) for r in con.execute("SELECT * FROM concepts")}
        res_by_id = {r["resource_id"]: r for r in resources}
        passage_rows = list(con.execute("SELECT * FROM passages WHERE prompt_injection_flagged = 0"))
        verified_rows = list(con.execute("SELECT * FROM relationships WHERE qualification_state = 'VERIFIED_ACTIVE'"))
    finally:
        con.close()

    f2_passages: list[dict[str, Any]] = []
    for row in passage_rows:
        res = res_by_id.get(row["resource_id"]) or {}
        src = sources.get(res.get("source_id") or "") or {}
        dkey = _norm_domain(row["domain"], res.get("canonical_locator") or "")
        text = _SPACE_RE.sub(" ", str(row["text"] or "")).strip()[:MAX_PASSAGE_CHARS]
        if len(text) < MIN_PAGE_TEXT_CHARS:
            continue
        title = res.get("title") or "Archipelago Open Resource"
        f2_passages.append({
            "id": f"f2::{row['passage_id']}", "passage_id": f"f2::{row['passage_id']}",
            "doc_id": res.get("canonical_locator") or row["resource_id"], "source_id": row["resource_id"],
            "hf_repo": DOCS_REPO, "hf_path": F2_SQLITE_PATH, "hf_revision": "main",
            "title": title, "source_title": title, "author": "Open Access (Archipelago_docs F2)",
            "authors": "Open Access (Archipelago_docs F2)", "domain": DOMAIN_LABELS[dkey], "domain_key": dkey,
            "page": int(row["page_num"] or 1), "page_number": int(row["page_num"] or 1),
            "section": str(row["section_title"] or ""), "section_title": str(row["section_title"] or ""),
            "license": str(src.get("spdx_license") or "OPEN"), "origin": "archipelago_docs_f2", "text": text,
        })

    verified_edges: list[dict[str, Any]] = []
    for rel in verified_rows:
        head, tail = concepts.get(rel["head_concept_id"]), concepts.get(rel["tail_concept_id"])
        if not head or not tail:
            continue
        hid = re.sub(r"[^a-z0-9]+", "_", head["canonical_name"].lower()).strip("_")
        tid = re.sub(r"[^a-z0-9]+", "_", tail["canonical_name"].lower()).strip("_")
        rtype = str(rel["relation_type"]).upper()
        verified_edges.append({
            "from_id": hid, "from_name": head["canonical_name"], "to_id": tid, "to_name": tail["canonical_name"],
            "relation": rtype, "edge_type": rtype, "source": "archipelago_docs_canonical_f2",
            "provenance_origin": "canonical_f2_verified_active", "review_status": "VERIFIED_ACTIVE",
            "entailment_score": float(rel["entailment_score"] or 0.0),
        })

    f2_catalog = [
        {
            "id": f"f2:{res['resource_id']}",
            "title": res.get("title") or res["resource_id"],
            "author": "Open Access (Archipelago_docs F2)",
            "domain_key": _norm_domain((sources.get(res.get("source_id") or "") or {}).get("domain"), res.get("canonical_locator") or ""),
            "domain": DOMAIN_LABELS[_norm_domain((sources.get(res.get("source_id") or "") or {}).get("domain"), res.get("canonical_locator") or "")],
            "source_type": "open_resource",
            "license": str((sources.get(res.get("source_id") or "") or {}).get("spdx_license") or "OPEN"),
            "open_url": res.get("canonical_locator") or "",
            "hf_repo": DOCS_REPO,
            "hf_path": F2_SQLITE_PATH,
            "hf_url": f"https://huggingface.co/datasets/{DOCS_REPO}/blob/main/{F2_SQLITE_PATH}",
            "origin": "archipelago_docs_f2",
        }
        for res in resources
    ]
    return f2_passages, f2_catalog, {"concepts": list(concepts.values()), "verified_edges": verified_edges}


def _merge_graph(all_passages: list[dict[str, Any]], f2_graph_info: dict[str, Any]) -> dict[str, Any]:
    """Merge D14 631-concept graph + F2 verified edges + real HF PDF source anchors."""
    base = json.loads(D14_GRAPH_FILE.read_text(encoding="utf-8"))
    nodes_by_id: dict[str, dict[str, Any]] = {
        str(n.get("id") or "").strip(): dict(n) for n in (base.get("nodes") or []) if str(n.get("id") or "").strip()
    }
    for cpt in f2_graph_info["concepts"]:
        cid = re.sub(r"[^a-z0-9]+", "_", cpt["canonical_name"].lower()).strip("_")
        if cid and cid not in nodes_by_id:
            dkey = _norm_domain(cpt.get("namespace_domain"))
            nodes_by_id[cid] = {
                "id": cid, "label": cpt["canonical_name"], "concept_type": "concept",
                "difficulty": "intermediate", "summary": cpt.get("definition") or "",
                "tags": [], "sources": [], "source_categories": [], "sections": [],
                "prerequisites": [], "unlocks": [], "related": [], "degree": 0,
                "source_count": 0, "aliases": [], "domain": DOMAIN_LABELS[dkey],
                "review_status": "VERIFIED_ACTIVE",
            }
    if "operating_system" not in nodes_by_id:
        nodes_by_id["operating_system"] = {
            "id": "operating_system", "label": "Operating System", "concept_type": "concept",
            "difficulty": "beginner",
            "summary": "System software that virtualizes CPU, memory, and persistent storage, coordinates concurrency, and provides safe abstractions for running programs.",
            "tags": ["operating systems", "systems"], "sources": [], "source_categories": [],
            "sections": [], "prerequisites": [],
            "unlocks": ["virtual_memory", "paging", "cpu_scheduling", "process_management"],
            "related": [], "degree": 0, "source_count": 0,
            "aliases": ["operating systems", "os"], "domain": DOMAIN_LABELS["os"],
            "review_status": "VERIFIED_ACTIVE",
        }

    def _ensure_doc_anchor(node_id: str, doc_needles: tuple[str, ...]) -> None:
        node = nodes_by_id.get(node_id)
        if not node:
            return
        srcs = node.setdefault("sources", [])
        seen = {str(s.get("doc_id") or "") for s in srcs}
        for needle in doc_needles:
            match = next(
                (p for p in all_passages if p.get("origin") in _LIB_ORIGINS and needle in str(p.get("doc_id") or "").lower() and str(p.get("doc_id") or "") not in seen and int(p.get("page") or 0) >= 2),
                None,
            )
            if match is None:
                continue
            seen.add(str(match["doc_id"]))
            srcs.append({"doc_id": match["doc_id"], "title": match["title"], "page_number": match["page"], "hf_repo": match["hf_repo"], "hf_path": match["hf_path"], "hf_revision": match["hf_revision"], "text_passage": match["text"][:480], "source_category": "library_books_hf"})
        node["source_count"] = len(srcs)

    _ensure_doc_anchor("operating_system", ("01_introduction.pdf", "02_cpu_virtualization.pdf"))
    _ensure_doc_anchor("relational_database", ("watt-eng-dbdesign-2014.pdf",))

    label_terms = {
        nid: [t for t in _TOKEN_RE.findall(str(n.get("label") or "").lower()) if t not in _F2_STOP]
        for nid, n in nodes_by_id.items()
    }
    label_terms = {nid: terms for nid, terms in label_terms.items() if terms}
    seen_doc_per_node: dict[str, set[str]] = {nid: set() for nid in nodes_by_id}
    for psg in all_passages:
        if psg.get("origin") not in _LIB_ORIGINS:
            continue
        haystack = f"{psg.get('title', '')} {psg.get('text', '')}".lower()
        doc_id = str(psg["doc_id"])
        for nid, terms in label_terms.items():
            node = nodes_by_id[nid]
            srcs = node.setdefault("sources", [])
            if len(srcs) >= MAX_SOURCES_PER_CONCEPT or doc_id in seen_doc_per_node[nid] or len(terms) > 4:
                continue
            if not all(term in haystack for term in terms[:3]):
                continue
            phrase = str(node.get("label") or "").lower()
            if len(terms) == 1 and phrase not in haystack:
                continue
            if len(terms) > 1 and phrase not in haystack and not all(t in haystack for t in terms):
                continue
            seen_doc_per_node[nid].add(doc_id)
            srcs.append({"doc_id": doc_id, "title": psg["title"], "page_number": psg["page"], "hf_repo": psg["hf_repo"], "hf_path": psg["hf_path"], "hf_revision": psg["hf_revision"], "text_passage": psg["text"][:480], "source_category": "library_books_hf"})
            node["source_count"] = len(srcs)

    edges = list(base.get("edges") or [])
    existing_edge_keys = {(e.get("from_id"), e.get("to_id"), e.get("relation")) for e in edges}
    for target_id in ("virtual_memory", "paging", "cpu_scheduling", "process_management"):
        ek = ("operating_system", target_id, "ENABLES")
        if target_id in nodes_by_id and ek not in existing_edge_keys:
            edges.append({"from_id": "operating_system", "from_name": "Operating System", "to_id": target_id, "to_name": str(nodes_by_id[target_id].get("label") or target_id), "relation": "ENABLES", "edge_type": "ENABLES", "source": "blue_foundational_os_anchor", "provenance_origin": "ostep_three_easy_pieces", "review_status": "VERIFIED_ACTIVE"})
            existing_edge_keys.add(ek)
    for edge in f2_graph_info["verified_edges"]:
        ek = (edge["from_id"], edge["to_id"], edge["relation"])
        if ek not in existing_edge_keys and edge["from_id"] in nodes_by_id and edge["to_id"] in nodes_by_id:
            edges.append(edge)
            existing_edge_keys.add(ek)

    merged_nodes = list(nodes_by_id.values())
    return {
        "graph_version_id": "blue-unified-v2",
        "schema_version": "2.0.0-blue-unified",
        "stats": {
            "concept_count": len(merged_nodes),
            "edge_count": len(edges),
            "verified_active_edges": len(f2_graph_info["verified_edges"]),
            "anchored_concepts": sum(1 for n in merged_nodes if n.get("sources")),
            "total_passages": len(all_passages),
        },
        "nodes": merged_nodes,
        "concepts": {},
        "edges": edges,
    }
