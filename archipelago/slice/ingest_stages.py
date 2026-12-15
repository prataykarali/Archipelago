"""Contract 2 ingestion stages 1-5: intake, parse, segment, extract, entity resolution."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import re
from typing import Any

import fitz
import numpy as np
from sentence_transformers import SentenceTransformer
import yaml

from archipelago.slice.config import SliceConfig
from archipelago.slice.llm_client import CachedLLMClient
from archipelago.slice.schemas import (
    EDGE_ENDPOINT_CONSTRAINTS,
    VALID_ENTITY_TYPES,
    VALID_RELATION_TYPES,
    make_merge_log_entry,
)

LOGGER = logging.getLogger(__name__)

EXPECTED_DOC_COUNT = 2
MIN_WORDS_PER_DOC = 500
MIN_PASSAGES_PER_DOC = 10
MIN_RAW_RELATIONS = 5
SENTENCES_PER_PASSAGE = 4
MIN_PASSAGE_CHARS = 60
GLINER_THRESHOLD = 0.45
GLINER_TEXT_LIMIT = 900
EXTRACT_BATCH_SIZE = 5
MAX_PASSAGES_FOR_LLM_PER_DOC = 40
LLM_MAX_TOKENS_EXTRACT = 2048
SHORT_SHA_LEN = 8
MAX_SECTION_TITLE_LEN = 90
MAX_REF_LINES = 80

GLINER_LABELS: list[str] = ["concept", "method", "research task", "paper", "researcher"]
GLINER_LABEL_TO_TYPE: dict[str, str] = {
    "concept": "Concept",
    "method": "Method",
    "research task": "ResearchTask",
    "paper": "Paper",
    "researcher": "Researcher",
}


class StageGateError(RuntimeError):
    """Raised when a Contract 2 stage fails its mandatory assertion gate."""


def _write_artifact(artifacts_dir: Path, name: str, payload: dict[str, Any]) -> Path:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    out = artifacts_dir / f"{name}.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def stage_intake(cfg: SliceConfig) -> dict[str, Any]:
    """Stage 1: Verify exactly 2 docs in data/raw/, compute SHA-256, attach license notes."""
    manifest: dict[str, Any] = yaml.safe_load(cfg.sources_manifest.read_text(encoding="utf-8")) or {}
    sources = list(manifest.get("sources") or [])
    raw_files = sorted(
        p for p in cfg.raw_dir.iterdir() if p.is_file() and not p.name.startswith(".")
    )
    if len(raw_files) != EXPECTED_DOC_COUNT or len(sources) != EXPECTED_DOC_COUNT:
        raise StageGateError(
            f"Scope guard requires exactly {EXPECTED_DOC_COUNT} docs in {cfg.raw_dir} and "
            f"sources.yaml; found files={len(raw_files)}, manifest={len(sources)}."
        )

    records: list[dict[str, Any]] = []
    for entry in sources:
        fpath = cfg.raw_dir / str(entry["filename"])
        if not fpath.is_file():
            raise StageGateError(f"Missing input document: {fpath}")
        sha256 = hashlib.sha256(fpath.read_bytes()).hexdigest()
        records.append(
            {
                **entry,
                "path": str(fpath),
                "sha256": sha256,
                "sha8": sha256[:SHORT_SHA_LEN],
                "size_bytes": fpath.stat().st_size,
                "doc_version": "1.0",
                "snapshot_id": cfg.snapshot_id,
            }
        )

    payload = {
        "stage": "intake",
        "snapshot_id": cfg.snapshot_id,
        "doc_count": len(records),
        "documents": records,
    }
    _write_artifact(cfg.artifacts_dir, "intake", payload)
    return payload


def _parse_with_docling_fallback(pdf_path: Path) -> list[dict[str, Any]]:
    """Conditional Docling fallback if PyMuPDF primary parsing yields < 500 words."""
    try:
        from docling.document_converter import DocumentConverter  # type: ignore[import-not-found]
    except ImportError as exc:
        raise StageGateError(
            f"Primary parse < {MIN_WORDS_PER_DOC} words and Docling fallback unavailable: {exc}"
        ) from exc

    converter = DocumentConverter()
    res = converter.convert(str(pdf_path))
    full_text = res.document.export_to_markdown()
    return [{"physical_page": 1, "printed_page": "1", "text": full_text}]


def _extract_reference_entries(pages: list[dict[str, Any]]) -> list[str]:
    """Extract reference-list entries from trailing References section when present."""
    combined = "\n".join(str(p["text"]) for p in pages)
    ref_match = re.search(r"\nReferences\s*\n([\s\S]+)$", combined, flags=re.IGNORECASE)
    if not ref_match:
        return []
    tail = ref_match.group(1)
    entries = re.split(r"\n(?=\[\d+\])", tail)
    cleaned = [" ".join(e.split()) for e in entries if len(e.strip()) > 20]
    return cleaned[:MAX_REF_LINES]


def stage_parse(cfg: SliceConfig, intake: dict[str, Any]) -> dict[str, Any]:
    """Stage 2: Parse reading order & page numbers; PyMuPDF primary, Docling fallback."""
    parsed_docs: list[dict[str, Any]] = []
    for doc_meta in intake["documents"]:
        pdf_path = Path(doc_meta["path"])
        pages: list[dict[str, Any]] = []
        parser_path = "pymupdf_primary"
        with fitz.open(pdf_path) as pdf:
            page_labels = [pdf[i].get_label() for i in range(len(pdf))]
            for idx in range(len(pdf)):
                raw_txt = pdf[idx].get_text("text", sort=True)
                # De-hyphenate line breaks while preserving paragraph breaks and offsets
                norm_txt = re.sub(r"-\n([a-z])", r"\1", raw_txt)
                pages.append(
                    {
                        "physical_page": idx + 1,
                        "printed_page": page_labels[idx] or None,
                        "text": norm_txt,
                    }
                )

        word_count = sum(len(p["text"].split()) for p in pages)
        if word_count < MIN_WORDS_PER_DOC:
            LOGGER.warning("PyMuPDF yielded %d words for %s; trying Docling.", word_count, pdf_path)
            pages = _parse_with_docling_fallback(pdf_path)
            parser_path = "docling_fallback"
            word_count = sum(len(p["text"].split()) for p in pages)

        if word_count < MIN_WORDS_PER_DOC:
            raise StageGateError(
                f"Parse gate failed for {pdf_path.name}: {word_count} < {MIN_WORDS_PER_DOC} words."
            )

        parsed_docs.append(
            {
                "doc_id": doc_meta["doc_id"],
                "sha256": doc_meta["sha256"],
                "sha8": doc_meta["sha8"],
                "doc_version": doc_meta["doc_version"],
                "parser_path": parser_path,
                "ocr_used": False,
                "page_count": len(pages),
                "word_count": word_count,
                "references": _extract_reference_entries(pages),
                "pages": pages,
            }
        )

    payload = {
        "stage": "parse",
        "snapshot_id": cfg.snapshot_id,
        "documents": parsed_docs,
    }
    _write_artifact(cfg.artifacts_dir, "parse", payload)
    return payload


def _detect_section(page_text: str, current_section: str) -> str:
    for line in page_text.splitlines()[:12]:
        stripped = line.strip()
        if (
            re.match(r"^(?:\d+(?:\.\d+)*\s+[A-Z]|Abstract$|References$|Introduction$)", stripped)
            and len(stripped) <= MAX_SECTION_TITLE_LEN
        ):
            return stripped
    return current_section


def stage_segment(cfg: SliceConfig, parsed: dict[str, Any]) -> dict[str, Any]:
    """Stage 3: Segment into 1-5 sentence passages with stable IDs and citation coordinates."""
    passages: list[dict[str, Any]] = []
    counts_by_doc: dict[str, int] = {}
    sent_pattern = re.compile(r"[^.!?\n]+(?:[.!?]+|\n|$)")

    for doc in parsed["documents"]:
        doc_id = str(doc["doc_id"])
        sha8 = str(doc["sha8"])
        current_section = "frontmatter"
        doc_passages = 0

        for page in doc["pages"]:
            page_num = int(page["physical_page"])
            printed = page.get("printed_page")
            text = str(page["text"])
            current_section = _detect_section(text, current_section)

            spans: list[tuple[int, int, str]] = []
            for match in sent_pattern.finditer(text):
                sent = " ".join(match.group(0).split())
                if len(sent) > 2:
                    spans.append((match.start(), match.end(), sent))

            idx = 0
            while idx < len(spans):
                group = spans[idx : idx + SENTENCES_PER_PASSAGE]
                idx += SENTENCES_PER_PASSAGE
                joined = " ".join(item[2] for item in group).strip()
                if len(joined) < MIN_PASSAGE_CHARS and idx < len(spans):
                    continue
                if len(joined) < MIN_PASSAGE_CHARS:
                    continue
                char_offset = group[0][0]
                pid = f"{sha8}::p{page_num}::off{char_offset}"
                passages.append(
                    {
                        "passage_id": pid,
                        "doc_id": doc_id,
                        "doc_sha256": doc["sha256"],
                        "doc_version": doc["doc_version"],
                        "physical_page": page_num,
                        "printed_page": printed,
                        "section_id": current_section,
                        "char_offset": char_offset,
                        "sentence_count": len(group),
                        "text": joined,
                        "snapshot_id": cfg.snapshot_id,
                    }
                )
                doc_passages += 1

        counts_by_doc[doc_id] = doc_passages
        if doc_passages < MIN_PASSAGES_PER_DOC:
            raise StageGateError(
                f"Segmentation gate failed for {doc_id}: {doc_passages} < {MIN_PASSAGES_PER_DOC}."
            )

    payload = {
        "stage": "segment",
        "snapshot_id": cfg.snapshot_id,
        "total_passages": len(passages),
        "counts_by_doc": counts_by_doc,
        "passages": passages,
    }
    _write_artifact(cfg.artifacts_dir, "segment", payload)
    return payload


def _load_gliner(cfg: SliceConfig) -> Any:
    from gliner import GLiNER

    try:
        return GLiNER.from_pretrained(
            cfg.model_a_gliner,
            revision=cfg.model_a_gliner_revision,
            local_files_only=True,
        )
    except Exception:
        return GLiNER.from_pretrained(cfg.model_a_gliner, revision=cfg.model_a_gliner_revision)


def _normalize_relation_record(
    rec: dict[str, Any], valid_pids: set[str]
) -> dict[str, Any] | None:
    rel = str(rec.get("relation_type") or "").strip().lower()
    if rel not in VALID_RELATION_TYPES:
        return None
    src_type = str(rec.get("source_type") or "").strip()
    tgt_type = str(rec.get("target_type") or "").strip()
    src_lbl = str(rec.get("source_label") or "").strip()
    tgt_lbl = str(rec.get("target_label") or "").strip()
    pid = str(rec.get("passage_id") or "").strip()
    if not src_lbl or not tgt_lbl or pid not in valid_pids:
        return None
    if src_lbl.lower() == tgt_lbl.lower():
        return None
    allowed_src, allowed_tgt = EDGE_ENDPOINT_CONSTRAINTS[rel]
    if src_type not in allowed_src or tgt_type not in allowed_tgt:
        return None
    # Model A self-confidence is NEVER stored on the relation record.
    return {
        "source_label": src_lbl,
        "source_type": src_type,
        "relation_type": rel,
        "target_label": tgt_lbl,
        "target_type": tgt_type,
        "passage_id": pid,
    }


def stage_extract(
    cfg: SliceConfig,
    intake: dict[str, Any],
    parsed: dict[str, Any],
    segmented: dict[str, Any],
    llm: CachedLLMClient,
) -> dict[str, Any]:
    """Stage 4: GLiNER NER spans -> Model A typed relations (4 types only, JSON retry=1)."""
    passages = segmented["passages"]
    # Select passages per doc first (skip trailing pure reference-list lines)
    llm_passages: list[dict[str, Any]] = []
    per_doc_seen: dict[str, int] = {}
    for p in passages:
        did = str(p["doc_id"])
        sec = str(p.get("section_id") or "").lower()
        if "reference" in sec and str(p["text"]).lstrip().startswith("["):
            continue
        if per_doc_seen.get(did, 0) >= MAX_PASSAGES_FOR_LLM_PER_DOC:
            continue
        per_doc_seen[did] = per_doc_seen.get(did, 0) + 1
        llm_passages.append(p)

    gliner_model = _load_gliner(cfg)
    gliner_spans_by_pid: dict[str, list[dict[str, str]]] = {}

    for p in llm_passages:
        ents = gliner_model.predict_entities(
            str(p["text"])[:GLINER_TEXT_LIMIT],
            GLINER_LABELS,
            threshold=GLINER_THRESHOLD,
        )
        seen_span: set[tuple[str, str]] = set()
        span_list: list[dict[str, str]] = []
        for ent in ents:
            etext = " ".join(str(ent.get("text") or "").split())
            etype = GLINER_LABEL_TO_TYPE.get(str(ent.get("label") or "").lower(), "Concept")
            if etext and (etext.lower(), etype) not in seen_span:
                seen_span.add((etext.lower(), etype))
                span_list.append({"text": etext, "entity_type": etype})
        gliner_spans_by_pid[str(p["passage_id"])] = span_list

    doc_title_by_id = {d["doc_id"]: d["title"] for d in intake["documents"]}
    raw_relations: list[dict[str, Any]] = []
    system_prompt = (
        "You are an information extraction engine. Extract ONLY typed academic relations "
        "explicitly supported by the provided passages.\n"
        "Allowed relation_type values and endpoint types (STRICT):\n"
        "1) prerequisite_of: Concept -> Concept\n"
        "2) method_of: Method -> Paper OR Method -> ResearchTask\n"
        "3) cites: Paper -> Paper\n"
        "4) author_of: Researcher -> Paper\n"
        "Return ONLY JSON: {\"relations\": [{\"source_label\": str, \"source_type\": str, "
        "\"relation_type\": str, \"target_label\": str, \"target_type\": str, \"passage_id\": str}]}. "
        "Do NOT include confidence scores."
    )

    for i in range(0, len(llm_passages), EXTRACT_BATCH_SIZE):
        batch = llm_passages[i : i + EXTRACT_BATCH_SIZE]
        valid_pids = {str(p["passage_id"]) for p in batch}
        batch_payload = [
            {
                "passage_id": p["passage_id"],
                "doc_id": p["doc_id"],
                "doc_title": doc_title_by_id.get(p["doc_id"], p["doc_id"]),
                "gliner_entities": gliner_spans_by_pid.get(str(p["passage_id"]), []),
                "text": p["text"],
            }
            for p in batch
        ]
        user_msg = (
            "PASSAGES_JSON:\n"
            + json.dumps(batch_payload, ensure_ascii=False)
            + "\nExtract 1 to 6 high-precision relations across this batch using ONLY the four allowed types."
        )
        parsed_json, _ = llm.chat_json(
            provider=cfg.model_a_provider,
            model=cfg.model_a,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            max_tokens=LLM_MAX_TOKENS_EXTRACT,
            role_label=f"model_a_extract_b{i // EXTRACT_BATCH_SIZE}",
        )
        items = (
            parsed_json.get("relations")
            if isinstance(parsed_json, dict)
            else (parsed_json if isinstance(parsed_json, list) else [])
        )
        for rec in items or []:
            if not isinstance(rec, dict):
                continue
            cleaned = _normalize_relation_record(rec, valid_pids)
            if cleaned is not None:
                cleaned["doc_id"] = next(
                    (str(p["doc_id"]) for p in batch if p["passage_id"] == cleaned["passage_id"]),
                    "",
                )
                raw_relations.append(cleaned)

    # Bibliographic relation candidates from intake metadata & reference list
    # (Adjudicated later by Model B bibliographic rules, never assumed true a priori.)
    bib_candidates: list[dict[str, Any]] = []
    for doc_meta in intake["documents"]:
        did = str(doc_meta["doc_id"])
        title = str(doc_meta["title"])
        for author in (doc_meta.get("authors") or [])[:4]:
            bib_candidates.append(
                {
                    "source_label": str(author),
                    "source_type": "Researcher",
                    "relation_type": "author_of",
                    "target_label": title,
                    "target_type": "Paper",
                    "passage_id": "",
                    "doc_id": did,
                }
            )
    for pdoc in parsed["documents"]:
        did = str(pdoc["doc_id"])
        src_title = doc_title_by_id.get(did, did)
        for ref in (pdoc.get("references") or [])[:5]:
            # Extract quoted or sentence-like paper title snippet from reference entry
            m = re.search(r"\b(?:19|20)\d{2}\.\s+([^.]{12,120})\.", ref)
            if m:
                bib_candidates.append(
                    {
                        "source_label": src_title,
                        "source_type": "Paper",
                        "relation_type": "cites",
                        "target_label": m.group(1).strip(),
                        "target_type": "Paper",
                        "passage_id": "",
                        "doc_id": did,
                    }
                )

    all_raw = raw_relations + bib_candidates
    if len(all_raw) < MIN_RAW_RELATIONS:
        raise StageGateError(
            f"Extraction gate failed: {len(all_raw)} < {MIN_RAW_RELATIONS} raw relations."
        )

    payload = {
        "stage": "extract",
        "snapshot_id": cfg.snapshot_id,
        "model_a": cfg.model_a,
        "model_a_gliner": cfg.model_a_gliner,
        "gliner_entity_count": sum(len(v) for v in gliner_spans_by_pid.values()),
        "raw_relation_count": len(all_raw),
        "gliner_spans_by_passage": gliner_spans_by_pid,
        "raw_relations": all_raw,
    }
    _write_artifact(cfg.artifacts_dir, "extract", payload)
    return payload


def _slugify(entity_type: str, label: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return f"{entity_type.lower()}::{norm}"


def stage_entity_resolution(
    cfg: SliceConfig,
    intake: dict[str, Any],
    extracted: dict[str, Any],
    llm: CachedLLMClient,
) -> dict[str, Any]:
    """Stage 5: Type-constrained ER -> alias/metadata -> cosine>=0.92 -> LLM borderline -> merge_log."""
    raw_rels: list[dict[str, Any]] = list(extracted["raw_relations"])
    merge_log: list[dict[str, Any]] = []

    # Build type-partitioned entity pool: (entity_type, raw_label)
    entities_by_type: dict[str, list[str]] = {t: [] for t in VALID_ENTITY_TYPES}
    seen_raw: dict[str, set[str]] = {t: set() for t in VALID_ENTITY_TYPES}

    doc_by_title: dict[str, dict[str, Any]] = {}
    for d in intake["documents"]:
        doc_by_title[str(d["title"]).lower()] = d
        doc_by_title[str(d["doc_id"]).lower()] = d

    for r in raw_rels:
        for lbl_key, type_key in (("source_label", "source_type"), ("target_label", "target_type")):
            etype = str(r[type_key])
            lbl = " ".join(str(r[lbl_key]).split())
            if etype in entities_by_type and lbl.lower() not in seen_raw[etype]:
                seen_raw[etype].add(lbl.lower())
                entities_by_type[etype].append(lbl)

    # Load Arctic-Embed for within-type cosine resolution
    try:
        embedder = SentenceTransformer(
            cfg.embedding_model,
            revision=cfg.embedding_revision,
            local_files_only=True,
        )
    except Exception:
        embedder = SentenceTransformer(cfg.embedding_model, revision=cfg.embedding_revision)

    # Map (entity_type, raw_label_lower) -> canonical_id
    canonical_map: dict[tuple[str, str], str] = {}
    canonical_entities: dict[str, dict[str, Any]] = {}

    for etype, labels in sorted(entities_by_type.items()):
        if not labels:
            continue
        vecs = np.asarray(
            embedder.encode(labels, normalize_embeddings=True, show_progress_bar=False),
            dtype=np.float32,
        )
        kept_indices: list[int] = []
        kept_cids: list[str] = []

        for idx, lbl in enumerate(labels):
            norm_key = re.sub(r"[^a-z0-9]+", " ", lbl.lower()).strip()
            matched_cid: str | None = None
            match_method = ""
            match_sim: float | None = None

            # 1) Exact / normalized alias match within SAME type only
            for k_idx, k_cid in zip(kept_indices, kept_cids, strict=True):
                k_lbl = labels[k_idx]
                k_norm = re.sub(r"[^a-z0-9]+", " ", k_lbl.lower()).strip()
                if norm_key == k_norm or norm_key == f"{k_norm}s" or k_norm == f"{norm_key}s":
                    matched_cid = k_cid
                    match_method = "exact_alias_same_type"
                    match_sim = 1.0
                    break

            # 2) Cosine similarity within SAME entity type (Researcher != Paper != Concept != Method)
            if matched_cid is None and kept_indices:
                sims = vecs[kept_indices] @ vecs[idx]
                best_pos = int(np.argmax(sims))
                best_sim = float(sims[best_pos])
                cand_cid = kept_cids[best_pos]
                cand_lbl = labels[kept_indices[best_pos]]
                if best_sim >= cfg.entity_resolution_cosine_threshold:
                    matched_cid = cand_cid
                    match_method = "cosine_gte_0.92_slice_heuristic"
                    match_sim = round(best_sim, 4)
                elif best_sim >= cfg.entity_resolution_borderline_threshold:
                    # Borderline -> Model A LLM adjudication
                    try:
                        verdict, _ = llm.chat_json(
                            provider=cfg.model_a_provider,
                            model=cfg.model_a,
                            messages=[
                                {
                                    "role": "system",
                                    "content": "Decide if two entities of the SAME type refer to the exact same concept/entity. Return ONLY JSON: {\"same_entity\": true|false}.",
                                },
                                {
                                    "role": "user",
                                    "content": json.dumps(
                                        {
                                            "entity_type": etype,
                                            "entity_a": cand_lbl,
                                            "entity_b": lbl,
                                        }
                                    ),
                                },
                            ],
                            max_tokens=1024,
                            role_label="model_a_er_borderline",
                        )
                    except (ValueError, RuntimeError) as er_exc:
                        LOGGER.warning("Borderline ER adjudication fallback (%s -> false): %s", lbl, er_exc)
                        verdict = {"same_entity": False}
                    if isinstance(verdict, dict) and verdict.get("same_entity") is True:
                        matched_cid = cand_cid
                        match_method = "llm_borderline_adjudication"
                        match_sim = round(best_sim, 4)

            if matched_cid is not None:
                canonical_map[(etype, lbl.lower())] = matched_cid
                canonical_entities[matched_cid]["aliases"].append(lbl)
                merge_log.append(
                    make_merge_log_entry(
                        entity_type=etype,
                        canonical_id=matched_cid,
                        merged_ids=[_slugify(etype, lbl)],
                        method=match_method,
                        similarity=match_sim,
                    )
                )
            else:
                cid = _slugify(etype, lbl)
                kept_indices.append(idx)
                kept_cids.append(cid)
                canonical_map[(etype, lbl.lower())] = cid
                doc_match = doc_by_title.get(lbl.lower()) if etype == "Paper" else None
                canonical_entities[cid] = {
                    "id": cid,
                    "entity_type": etype,
                    "label": lbl,
                    "aliases": [lbl],
                    "doc_meta": doc_match,
                }

    # Resolve relations onto canonical IDs and deduplicate passage_ids per (src, rel, tgt)
    edge_groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    for idx, r in enumerate(raw_rels):
        src_cid = canonical_map[(r["source_type"], " ".join(r["source_label"].split()).lower())]
        tgt_cid = canonical_map[(r["target_type"], " ".join(r["target_label"].split()).lower())]
        if src_cid == tgt_cid:
            continue
        key = (src_cid, r["relation_type"], tgt_cid)
        if key not in edge_groups:
            edge_groups[key] = {
                "edge_id": f"edge::{idx:04d}::{r['relation_type']}",
                "source_id": src_cid,
                "source_type": r["source_type"],
                "source_label": canonical_entities[src_cid]["label"],
                "relation_type": r["relation_type"],
                "target_id": tgt_cid,
                "target_type": r["target_type"],
                "target_label": canonical_entities[tgt_cid]["label"],
                "doc_id": r.get("doc_id", ""),
                "passage_ids": [],
            }
        pid = str(r.get("passage_id") or "")
        if pid and pid not in edge_groups[key]["passage_ids"]:
            edge_groups[key]["passage_ids"].append(pid)

    (cfg.artifacts_dir / "merge_log.json").write_text(
        json.dumps(merge_log, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    payload = {
        "stage": "entity_resolution",
        "snapshot_id": cfg.snapshot_id,
        "canonical_entity_count": len(canonical_entities),
        "merge_count": len(merge_log),
        "candidate_edge_count": len(edge_groups),
        "canonical_entities": canonical_entities,
        "merge_log": merge_log,
        "candidate_edges": list(edge_groups.values()),
    }
    _write_artifact(cfg.artifacts_dir, "entity_resolution", payload)
    return payload
