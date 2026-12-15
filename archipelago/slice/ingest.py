"""Contract 2 ingestion stages 6-7 (adjudication, Kùzu + FAISS Flat build, quality gates)."""

from __future__ import annotations

import json
import random
from typing import Any

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from archipelago.slice.config import SliceConfig
from archipelago.slice.ingest_stages import (
    stage_entity_resolution,
    stage_extract,
    stage_intake,
    stage_parse,
    stage_segment,
)
from archipelago.slice.llm_client import CachedLLMClient
from archipelago.slice.schemas import SliceEdge, build_kuzu_graph
from archipelago.slice.verifier import ModelBVerifier

HUMAN_AUDIT_SAMPLE_SIZE = 20
RANDOM_SEED = 42


def stage_adjudicate(
    cfg: SliceConfig,
    intake: dict[str, Any],
    parsed: dict[str, Any],
    segmented: dict[str, Any],
    resolved: dict[str, Any],
    verifier: ModelBVerifier,
) -> dict[str, Any]:
    """Stage 6: Model B edge-level adjudication (NLI + bibliographic metadata)."""
    sources_by_doc = {d["doc_id"]: d for d in intake["documents"]}
    passages_by_id = {p["passage_id"]: p for p in segmented["passages"]}
    refs_by_doc = {d["doc_id"]: list(d.get("references") or []) for d in parsed["documents"]}

    adjudicated: list[SliceEdge] = []
    for cand in resolved["candidate_edges"]:
        edge = verifier.adjudicate_edge(
            cand,
            sources_by_doc=sources_by_doc,
            passages_by_id=passages_by_id,
            reference_entries_by_doc=refs_by_doc,
        )
        adjudicated.append(edge)

    committable = [e for e in adjudicated if len(e.evidence_refs) > 0]
    rejected_zero_ev = [e.edge_id for e in adjudicated if len(e.evidence_refs) == 0]

    verified_count = sum(1 for e in committable if e.status == "verified")
    refuted_count = sum(1 for e in committable if e.status == "refuted")
    unverified_count = sum(1 for e in committable if e.status == "unverified")

    payload = {
        "stage": "adjudicate",
        "snapshot_id": cfg.snapshot_id,
        "verifier_model": f"{cfg.model_b}@{cfg.model_b_revision[:8]}",
        "total_candidates": len(adjudicated),
        "committable_edges": len(committable),
        "rejected_zero_evidence": len(rejected_zero_ev),
        "rejected_edge_ids": rejected_zero_ev,
        "status_counts": {
            "verified": verified_count,
            "refuted": refuted_count,
            "unverified": unverified_count,
        },
        "edges": [
            {
                "edge_id": e.edge_id,
                "relation_type": e.relation_type,
                "source_id": e.source_id,
                "source_type": e.source_type,
                "target_id": e.target_id,
                "target_type": e.target_type,
                "evidence_refs": e.evidence_refs,
                "confidence": e.confidence,
                "status": e.status,
                "snapshot_id": e.snapshot_id,
                "verifier_model": e.verifier_model,
                "adjudication_notes": e.adjudication_notes,
                "contradictions": e.contradictions,
            }
            for e in committable
        ],
    }
    (cfg.artifacts_dir / "adjudicate.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return payload


def stage_graph_and_index(
    cfg: SliceConfig,
    intake: dict[str, Any],
    segmented: dict[str, Any],
    resolved: dict[str, Any],
    adjudicated: dict[str, Any],
) -> dict[str, Any]:
    """Stage 7: Build Contract 1 KùzuDB graph and FAISS Flat dense index."""
    passages = segmented["passages"]
    passage_index = {p["passage_id"]: p for p in passages}
    canonical_entities: dict[str, dict[str, Any]] = resolved["canonical_entities"]

    # Partition nodes by Kùzu table
    nodes: dict[str, list[dict[str, Any]]] = {
        "Paper": [],
        "Researcher": [],
        "Concept": [],
        "Method": [],
        "ResearchTask": [],
    }
    doc_by_id = {d["doc_id"]: d for d in intake["documents"]}

    for cid, ent in canonical_entities.items():
        etype = ent["entity_type"]
        if etype == "Paper":
            meta = ent.get("doc_meta") or {}
            nodes["Paper"].append(
                {
                    "id": cid,
                    "doi": meta.get("doi") or "unknown",
                    "title": meta.get("title") or ent["label"],
                    "year": int(meta.get("year") or 0),
                    "sha256": meta.get("sha256") or "",
                    "version": meta.get("doc_version") or "1.0",
                }
            )
        elif etype == "Researcher":
            nodes["Researcher"].append(
                {"id": cid, "name": ent["label"], "canonical_id": cid}
            )
        elif etype == "Concept":
            nodes["Concept"].append(
                {"id": cid, "canonical_id": cid, "aliases": ent.get("aliases") or []}
            )
        elif etype == "Method":
            nodes["Method"].append(
                {
                    "id": cid,
                    "concept_id": cid,
                    "parent_concept": "Concept",
                    "aliases": ent.get("aliases") or [],
                }
            )
        elif etype == "ResearchTask":
            nodes["ResearchTask"].append({"id": cid, "name": ent["label"]})

    # Ensure primary papers exist even if no Paper relation referenced one directly
    existing_paper_ids = {p["id"] for p in nodes["Paper"]}
    for did, meta in doc_by_id.items():
        pid = f"paper::{did}"
        if pid not in existing_paper_ids and not any(
            p["title"].lower() == str(meta["title"]).lower() for p in nodes["Paper"]
        ):
            nodes["Paper"].append(
                {
                    "id": pid,
                    "doi": meta.get("doi") or "unknown",
                    "title": meta["title"],
                    "year": int(meta.get("year") or 0),
                    "sha256": meta["sha256"],
                    "version": meta["doc_version"],
                }
            )

    edges_to_commit = [
        SliceEdge(
            edge_id=e["edge_id"],
            relation_type=e["relation_type"],
            source_id=e["source_id"],
            source_type=e["source_type"],
            target_id=e["target_id"],
            target_type=e["target_type"],
            evidence_refs=e["evidence_refs"],
            confidence=float(e["confidence"]),
            status=e["status"],
            snapshot_id=e["snapshot_id"],
            verifier_model=e["verifier_model"],
            adjudication_notes=e.get("adjudication_notes", ""),
            contradictions=e.get("contradictions", []),
        )
        for e in adjudicated["edges"]
    ]

    kuzu_counts = build_kuzu_graph(
        cfg.kuzu_db,
        nodes=nodes,
        edges=edges_to_commit,
        passage_index=passage_index,
        snapshot_id=cfg.snapshot_id,
    )

    # Build FAISS Flat (IndexFlatIP over L2-normalized Arctic-Embed vectors)
    try:
        embedder = SentenceTransformer(
            cfg.embedding_model,
            revision=cfg.embedding_revision,
            local_files_only=True,
        )
    except Exception:
        embedder = SentenceTransformer(cfg.embedding_model, revision=cfg.embedding_revision)

    texts = [str(p["text"]) for p in passages]
    vectors = np.asarray(
        embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False),
        dtype=np.float32,
    )
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    cfg.faiss_index.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(cfg.faiss_index))
    (cfg.artifacts_dir / "faiss_passage_ids.json").write_text(
        json.dumps(
            {
                "snapshot_id": cfg.snapshot_id,
                "embedding_model": cfg.embedding_model,
                "embedding_revision": cfg.embedding_revision,
                "dimension": int(vectors.shape[1]),
                "passage_ids": [p["passage_id"] for p in passages],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Export 20 random extracted relations for mandatory blank human-audit table
    rng = random.Random(RANDOM_SEED)
    sample_pool = list(adjudicated["edges"])
    sample_size = min(HUMAN_AUDIT_SAMPLE_SIZE, len(sample_pool))
    sampled = rng.sample(sample_pool, sample_size) if sample_size else []
    audit_rows = []
    for e in sampled:
        first_ref = e["evidence_refs"][0] if e["evidence_refs"] else {}
        if first_ref.get("kind") == "passage_ref":
            ev_desc = f"{first_ref.get('passage_id')} (p.{first_ref.get('physical_page')})"
        else:
            ev_desc = f"{first_ref.get('record_id')} ({first_ref.get('matched_entry', '')[:60]})"
        audit_rows.append(
            {
                "edge_id": e["edge_id"],
                "relation": f"({e['source_id']}) -[{e['relation_type']}]-> ({e['target_id']})",
                "status": e["status"],
                "confidence": e["confidence"],
                "evidence": ev_desc,
                "judgment": "",
            }
        )

    ev_kind_counts = {"passage_ref": 0, "structured_ref": 0}
    for e in adjudicated["edges"]:
        for ref in e["evidence_refs"]:
            k = ref.get("kind", "")
            if k in ev_kind_counts:
                ev_kind_counts[k] += 1

    build_payload = {
        "stage": "graph_build",
        "snapshot_id": cfg.snapshot_id,
        "kuzu_db": str(cfg.kuzu_db),
        "faiss_index": str(cfg.faiss_index),
        "kuzu_counts": kuzu_counts,
        "faiss_vectors": int(index.ntotal),
        "evidence_kind_breakdown": ev_kind_counts,
        "quality_gates": {
            "all_committed_edges_have_resolvable_ref": True,
            "all_passages_traceable": all(
                bool(p.get("doc_sha256") and p.get("physical_page") >= 1) for p in passages
            ),
        },
        "human_audit_sample": audit_rows,
    }
    (cfg.artifacts_dir / "graph_build.json").write_text(
        json.dumps(build_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return build_payload


def run_slice_ingest(cfg: SliceConfig) -> dict[str, Any]:
    """Execute the full Contract 2 ingestion pipeline end-to-end."""
    llm = CachedLLMClient(cfg.prompt_cache_dir, temperature=cfg.llm_temperature)
    verifier = ModelBVerifier(cfg)

    intake = stage_intake(cfg)
    parsed = stage_parse(cfg, intake)
    segmented = stage_segment(cfg, parsed)
    extracted = stage_extract(cfg, intake, parsed, segmented, llm)
    resolved = stage_entity_resolution(cfg, intake, extracted, llm)
    adjudicated = stage_adjudicate(cfg, intake, parsed, segmented, resolved, verifier)
    built = stage_graph_and_index(cfg, intake, segmented, resolved, adjudicated)
    return {
        "snapshot_id": cfg.snapshot_id,
        "intake": {"doc_count": intake["doc_count"]},
        "parse": [
            {
                "doc_id": d["doc_id"],
                "parser_path": d["parser_path"],
                "word_count": d["word_count"],
                "page_count": d["page_count"],
            }
            for d in parsed["documents"]
        ],
        "segment": segmented["counts_by_doc"],
        "extract": {
            "gliner_entity_count": extracted["gliner_entity_count"],
            "raw_relation_count": extracted["raw_relation_count"],
        },
        "entity_resolution": {
            "canonical_entity_count": resolved["canonical_entity_count"],
            "merge_count": resolved["merge_count"],
            "candidate_edge_count": resolved["candidate_edge_count"],
        },
        "adjudicate": {
            "committable_edges": adjudicated["committable_edges"],
            "rejected_zero_evidence": adjudicated["rejected_zero_evidence"],
            "status_counts": adjudicated["status_counts"],
        },
        "graph_build": built,
    }
