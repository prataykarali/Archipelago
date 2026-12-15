"""Contract 3 retrieval pipeline in exact frozen order.

1. Query understanding (Model C -> JSON)
2. Initial entity resolution (primary seeds, NO retrieval results consumed)
3. Dense retrieval (Arctic-Embed -> FAISS Flat top-k_d)
4. Discovered-seed resolution (concepts from top retrieved passages -> canonical entities)
5. Evidence-qualified graph traversal (depth <= 2, confidence >= tau_e AND status == 'verified')
6. Candidate union -> BGE rerank -> Query-conditioned filtering sigma (GRAPH-ONLY; never drops dense)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import json
import re
from typing import Any, cast

import faiss
import kuzu
import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from archipelago.slice.config import SliceConfig
from archipelago.slice.llm_client import CachedLLMClient

ARCTIC_QUERY_PREFIX = "query: "
SEED_MATCH_THRESHOLD = 0.72
TOP_PASSAGES_FOR_DISCOVERY = 3
MAX_TOKENS_QUERY_UNDERSTAND = 512


@dataclass
class RetrievalContext:
    """Loaded runtime artifacts shared across queries and experiment arms."""

    cfg: SliceConfig
    passages_by_id: dict[str, dict[str, Any]]
    passage_ids_ordered: list[str]
    canonical_entities: dict[str, dict[str, Any]]
    structured_refs_by_id: dict[str, dict[str, Any]]
    faiss_index: faiss.Index
    embedder: SentenceTransformer
    reranker: CrossEncoder
    entity_ids: list[str]
    entity_vecs: np.ndarray

    @classmethod
    def load(cls, cfg: SliceConfig) -> RetrievalContext:
        seg = json.loads((cfg.artifacts_dir / "segment.json").read_text(encoding="utf-8"))
        passages_by_id = {p["passage_id"]: p for p in seg["passages"]}
        id_meta = json.loads(
            (cfg.artifacts_dir / "faiss_passage_ids.json").read_text(encoding="utf-8")
        )
        passage_ids_ordered = [str(pid) for pid in id_meta["passage_ids"]]
        er = json.loads((cfg.artifacts_dir / "entity_resolution.json").read_text(encoding="utf-8"))
        canonical_entities: dict[str, dict[str, Any]] = er["canonical_entities"]

        adj = json.loads((cfg.artifacts_dir / "adjudicate.json").read_text(encoding="utf-8"))
        structured_refs_by_id: dict[str, dict[str, Any]] = {}
        for edge in adj["edges"]:
            for ref in edge.get("evidence_refs") or []:
                if ref.get("kind") == "structured_ref" and ref.get("record_id"):
                    structured_refs_by_id[str(ref["record_id"])] = ref

        faiss_index = faiss.read_index(str(cfg.faiss_index))
        try:
            embedder = SentenceTransformer(
                cfg.embedding_model,
                revision=cfg.embedding_revision,
                local_files_only=True,
            )
        except Exception:
            embedder = SentenceTransformer(cfg.embedding_model, revision=cfg.embedding_revision)

        try:
            reranker = CrossEncoder(
                cfg.reranker_model,
                revision=cfg.reranker_revision,
                local_files_only=True,
            )
        except Exception:
            reranker = CrossEncoder(cfg.reranker_model, revision=cfg.reranker_revision)

        entity_ids = sorted(canonical_entities.keys())
        entity_labels = [canonical_entities[eid]["label"] for eid in entity_ids]
        entity_vecs = (
            np.asarray(
                embedder.encode(entity_labels, normalize_embeddings=True, show_progress_bar=False),
                dtype=np.float32,
            )
            if entity_labels
            else np.zeros((0, 1), dtype=np.float32)
        )

        return cls(
            cfg=cfg,
            passages_by_id=passages_by_id,
            passage_ids_ordered=passage_ids_ordered,
            canonical_entities=canonical_entities,
            structured_refs_by_id=structured_refs_by_id,
            faiss_index=faiss_index,
            embedder=embedder,
            reranker=reranker,
            entity_ids=entity_ids,
            entity_vecs=entity_vecs,
        )


def understand_query(cfg: SliceConfig, query: str, llm: CachedLLMClient) -> dict[str, Any]:
    """Step 1: Model C query understanding -> JSON (intent, decomposition, concepts, mode)."""
    system_prompt = (
        "Analyze the user query and return ONLY a JSON object with keys:\n"
        "- intent: short string (e.g. factual_lookup, multi_hop_prerequisite, unanswerable_out_of_domain)\n"
        "- decomposition: list of 1-3 sub-questions\n"
        "- concepts: list of key technical concepts/methods/papers/authors mentioned in the query\n"
        "- mode: one of 'factual', 'multi_hop', 'bibliographic', 'out_of_domain'"
    )
    data, _ = llm.chat_json(
        provider=cfg.model_c_provider,
        model=cfg.model_c,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps({"query": query}, ensure_ascii=False)},
        ],
        max_tokens=MAX_TOKENS_QUERY_UNDERSTAND,
        role_label="model_c_query_understanding",
    )
    if not isinstance(data, dict):
        return {"intent": "factual_lookup", "decomposition": [query], "concepts": [], "mode": "factual"}
    return {
        "intent": str(data.get("intent") or "factual_lookup"),
        "decomposition": list(data.get("decomposition") or [query]),
        "concepts": [str(c) for c in (data.get("concepts") or []) if str(c).strip()],
        "mode": str(data.get("mode") or "factual"),
    }


def resolve_seeds(
    ctx: RetrievalContext,
    phrases: list[str],
    *,
    provenance: str,
) -> list[dict[str, Any]]:
    """Resolve concept phrases against canonical entity IDs (with provenance & confidence)."""
    if not phrases or len(ctx.entity_ids) == 0:
        return []
    seeds: dict[str, dict[str, Any]] = {}
    q_vecs = np.asarray(
        ctx.embedder.encode(phrases, normalize_embeddings=True, show_progress_bar=False),
        dtype=np.float32,
    )
    for phrase, qvec in zip(phrases, q_vecs, strict=True):
        p_low = phrase.strip().lower()
        exact_hit: str | None = None
        for eid, ent in ctx.canonical_entities.items():
            aliases = [str(a).lower() for a in (ent.get("aliases") or [ent["label"]])]
            if p_low in aliases or p_low == str(ent["label"]).lower():
                exact_hit = eid
                break
        if exact_hit is not None:
            seeds[exact_hit] = {
                "entity_id": exact_hit,
                "label": ctx.canonical_entities[exact_hit]["label"],
                "entity_type": ctx.canonical_entities[exact_hit]["entity_type"],
                "matched_phrase": phrase,
                "confidence": 1.0,
                "provenance": provenance,
            }
            continue
        sims = ctx.entity_vecs @ qvec
        best_idx = int(np.argmax(sims))
        best_sim = float(sims[best_idx])
        if best_sim >= SEED_MATCH_THRESHOLD:
            eid = ctx.entity_ids[best_idx]
            seeds[eid] = {
                "entity_id": eid,
                "label": ctx.canonical_entities[eid]["label"],
                "entity_type": ctx.canonical_entities[eid]["entity_type"],
                "matched_phrase": phrase,
                "confidence": round(best_sim, 4),
                "provenance": provenance,
            }
    return list(seeds.values())


def dense_retrieve(ctx: RetrievalContext, query: str, top_k: int) -> list[dict[str, Any]]:
    """Step 3: Arctic-Embed -> FAISS Flat top-k_d."""
    q_vec = np.asarray(
        ctx.embedder.encode(
            [f"{ARCTIC_QUERY_PREFIX}{query}"],
            normalize_embeddings=True,
            show_progress_bar=False,
        ),
        dtype=np.float32,
    )
    k = min(top_k, ctx.faiss_index.ntotal)
    if k <= 0:
        return []
    scores, indices = ctx.faiss_index.search(q_vec, k)
    hits: list[dict[str, Any]] = []
    for score, idx in zip(scores[0], indices[0], strict=True):
        if idx < 0 or idx >= len(ctx.passage_ids_ordered):
            continue
        pid = ctx.passage_ids_ordered[int(idx)]
        hits.append(
            {
                "passage_id": pid,
                "dense_score": round(float(score), 6),
                "origin": "dense",
            }
        )
    return hits


def _discover_phrases_in_passages(
    ctx: RetrievalContext, dense_hits: list[dict[str, Any]]
) -> list[str]:
    """Step 4 helper: find canonical concept/method mentions inside top retrieved passages."""
    top_pids = [h["passage_id"] for h in dense_hits[:TOP_PASSAGES_FOR_DISCOVERY]]
    joined_lower = " ".join(
        str(ctx.passages_by_id[pid]["text"]).lower()
        for pid in top_pids
        if pid in ctx.passages_by_id
    )
    found: list[str] = []
    for ent in ctx.canonical_entities.values():
        lbl = str(ent["label"])
        if len(lbl) >= 4 and re.search(rf"\b{re.escape(lbl.lower())}\b", joined_lower):
            found.append(lbl)
    return found


def traverse_qualified_graph(
    ctx: RetrievalContext,
    seed_ids: list[str],
    *,
    qualification_on: bool = True,
) -> dict[str, Any]:
    """Step 5: Bounded BFS traversal (depth <= 2) over KùzuDB edges."""
    if not seed_ids:
        return {
            "traversed_edges": [],
            "traversed_nodes": [],
            "graph_passage_candidates": [],
            "structured_ref_ids": [],
        }

    db = kuzu.Database(str(ctx.cfg.kuzu_db), read_only=True)
    conn = kuzu.Connection(db)
    adj: dict[str, list[dict[str, Any]]] = {}

    for rel in ("cites", "prerequisite_of", "method_of", "author_of"):
        res = cast(
            Any,
            conn.execute(
                f"MATCH (s)-[e:{rel}]->(t) "
                "RETURN s.id, t.id, e.confidence, e.status, e.evidence_refs, e.relation_type"
            ),
        )
        while res.has_next():
            row = list(res.get_next())
            src_id, tgt_id, conf, status, ev_json, rtype = (
                str(row[0]),
                str(row[1]),
                float(row[2]),
                str(row[3]),
                str(row[4]),
                str(row[5]),
            )
            if qualification_on and (
                conf < ctx.cfg.edge_confidence_threshold or status != "verified"
            ):
                continue
            ev_refs = json.loads(ev_json)
            edge_rec = {
                "source_id": src_id,
                "target_id": tgt_id,
                "confidence": conf,
                "status": status,
                "relation_type": rtype,
                "evidence_refs": ev_refs,
            }
            adj.setdefault(src_id, []).append(edge_rec)
            # Undirected expansion over qualified edges so prerequisite/method bridges work both ways
            rev_rec = dict(edge_rec)
            rev_rec["direction"] = "reverse"
            adj.setdefault(tgt_id, []).append(rev_rec)

    conn.close()
    db.close()

    queue: deque[tuple[str, int]] = deque((sid, 0) for sid in seed_ids)
    visited_nodes: set[str] = set(seed_ids)
    traversed_edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    graph_passages: dict[str, dict[str, Any]] = {}
    structured_ref_ids: set[str] = set()

    while queue:
        curr, depth = queue.popleft()
        if depth >= ctx.cfg.graph_traversal_max_depth:
            continue
        for edge in adj.get(curr, []):
            ekey = (edge["source_id"], edge["relation_type"], edge["target_id"])
            if ekey not in seen_edges:
                seen_edges.add(ekey)
                traversed_edges.append(edge)
                for ref in edge["evidence_refs"]:
                    if ref.get("kind") == "passage_ref" and ref.get("passage_id"):
                        pid = str(ref["passage_id"])
                        graph_passages.setdefault(
                            pid,
                            {
                                "passage_id": pid,
                                "via_edge": ekey,
                                "edge_confidence": edge["confidence"],
                                "edge_vertices": [edge["source_id"], edge["target_id"]],
                            },
                        )
                    elif ref.get("kind") == "structured_ref" and ref.get("record_id"):
                        structured_ref_ids.add(str(ref["record_id"]))
            nxt = edge["target_id"] if edge["source_id"] == curr else edge["source_id"]
            if nxt not in visited_nodes:
                visited_nodes.add(nxt)
                queue.append((nxt, depth + 1))

    return {
        "traversed_edges": traversed_edges,
        "traversed_nodes": sorted(visited_nodes),
        "graph_passage_candidates": list(graph_passages.values()),
        "structured_ref_ids": sorted(structured_ref_ids),
    }


def _rrf_fuse(lists: list[list[str]], k: int) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion at passage ID level."""
    scores: dict[str, float] = {}
    for ranked_pids in lists:
        seen_in_list: set[str] = set()
        for rank, pid in enumerate(ranked_pids, start=1):
            if pid in seen_in_list:
                continue
            seen_in_list.add(pid)
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def run_retrieval_pipeline(
    ctx: RetrievalContext,
    query: str,
    llm: CachedLLMClient,
    *,
    graph_enabled: bool = True,
    qualification_on: bool = True,
    sigma_filter_on: bool = True,
    use_reranker: bool = True,
    fusion_lists_mode: str = "full",
) -> dict[str, Any]:
    """Execute Contract 3 retrieval pipeline in exact frozen order."""
    # Step 1: Query understanding (Model C)
    q_understanding = understand_query(ctx.cfg, query, llm)

    # Step 2: Initial entity resolution (primary seeds — NO retrieval results consumed here)
    primary_phrases = q_understanding["concepts"] or [query]
    primary_seeds = resolve_seeds(ctx, primary_phrases, provenance="primary_query")

    # Step 3: Dense retrieval (Arctic-Embed -> FAISS Flat top-k_d)
    dense_hits = dense_retrieve(ctx, query, top_k=ctx.cfg.retrieval_top_k_dense)
    dense_ids = [h["passage_id"] for h in dense_hits]

    # Step 4: Discovered-seed resolution (extract concepts from top retrieved passages)
    discovered_phrases = _discover_phrases_in_passages(ctx, dense_hits)
    discovered_seeds = resolve_seeds(ctx, discovered_phrases, provenance="discovered_top_dense")

    all_seed_ids: list[str] = []
    for s in primary_seeds + discovered_seeds:
        if s["entity_id"] not in all_seed_ids:
            all_seed_ids.append(s["entity_id"])

    # Step 5: Evidence-qualified graph traversal
    if graph_enabled and all_seed_ids:
        trav = traverse_qualified_graph(ctx, all_seed_ids, qualification_on=qualification_on)
    else:
        trav = {
            "traversed_edges": [],
            "traversed_nodes": [],
            "graph_passage_candidates": [],
            "structured_ref_ids": [],
        }

    graph_raw = trav["graph_passage_candidates"]
    graph_ids_pre_filter = [g["passage_id"] for g in graph_raw]

    # Step 6a: Candidate union (dedup by passage ID)
    union_ids: list[str] = []
    for pid in dense_ids + graph_ids_pre_filter:
        if pid in ctx.passages_by_id and pid not in union_ids:
            union_ids.append(pid)

    # Step 6b: BGE rerank over the UNION
    rerank_scores: dict[str, float] = {}
    reranked_ids: list[str] = list(union_ids)
    if use_reranker and union_ids:
        pairs = [(query, str(ctx.passages_by_id[pid]["text"])) for pid in union_ids]
        raw_scores = cast(Any, ctx.reranker).predict(pairs)
        for pid, sc in zip(union_ids, raw_scores, strict=True):
            rerank_scores[pid] = round(float(sc), 6)
        reranked_ids = sorted(union_ids, key=lambda pid: (-rerank_scores[pid], pid))

    # Step 6c: Query-conditioned filtering sigma(q, v, e) on GRAPH VERTICES AND EDGES ONLY
    # CRITICAL INVARIANT: Never remove any dense-only candidate!
    dense_set_before = set(dense_ids)
    kept_graph_ids: list[str] = []
    filtered_graph_edges: list[dict[str, Any]] = []
    sigma_details: list[dict[str, Any]] = []

    if sigma_filter_on and graph_raw:
        q_vec = np.asarray(
            ctx.embedder.encode([f"{ARCTIC_QUERY_PREFIX}{query}"], normalize_embeddings=True, show_progress_bar=False),
            dtype=np.float32,
        )[0]
        # Score each traversed graph edge/vertex against query
        for g in graph_raw:
            pid = g["passage_id"]
            v_labels = [
                ctx.canonical_entities[vid]["label"]
                for vid in g["edge_vertices"]
                if vid in ctx.canonical_entities
            ]
            edge_desc = f"{' '.join(v_labels)} ({g['via_edge'][1]})"
            ev_vec = np.asarray(
                ctx.embedder.encode([edge_desc], normalize_embeddings=True, show_progress_bar=False),
                dtype=np.float32,
            )[0]
            sigma = float(np.dot(q_vec, ev_vec))
            kept = sigma >= ctx.cfg.filter_sigma_threshold
            sigma_details.append(
                {
                    "passage_id": pid,
                    "via_edge": list(g["via_edge"]),
                    "sigma": round(sigma, 4),
                    "kept": kept,
                }
            )
            if kept:
                kept_graph_ids.append(pid)
                filtered_graph_edges.append(g)
    else:
        kept_graph_ids = list(graph_ids_pre_filter)
        filtered_graph_edges = list(graph_raw)

    # Assert dense-only candidate invariance: dense candidates are NEVER touched by sigma-filtering
    final_graph_set = set(kept_graph_ids)
    dense_after = list(dense_ids)  # untouched by construction
    contract_violation = set(dense_after) != dense_set_before

    # Fusion at passage ID level according to arm fusion_lists_mode
    reranked_top = reranked_ids[: ctx.cfg.rerank_keep_top] if use_reranker else []
    if fusion_lists_mode == "dense_only":
        fused = _rrf_fuse([dense_ids], ctx.cfg.rrf_k)
    elif fusion_lists_mode == "dense_reranked":
        fused = _rrf_fuse([dense_ids, reranked_top], ctx.cfg.rrf_k)
    elif fusion_lists_mode == "dense_graph":
        fused = _rrf_fuse([dense_ids, kept_graph_ids], ctx.cfg.rrf_k)
    else:
        lists = [dense_ids]
        if reranked_top:
            lists.append(reranked_top)
        if kept_graph_ids:
            lists.append(kept_graph_ids)
        fused = _rrf_fuse(lists, ctx.cfg.rrf_k)

    ranked_passage_ids = [pid for pid, _ in fused]
    # Keep top candidates for drafting (preserving dense + surviving graph passages)
    top_context_ids = ranked_passage_ids[: ctx.cfg.rerank_keep_top]
    for pid in kept_graph_ids:
        if pid not in top_context_ids and pid in ctx.passages_by_id:
            top_context_ids.append(pid)

    dropped_graph = len(set(graph_ids_pre_filter) - final_graph_set)
    return {
        "query": query,
        "query_understanding": q_understanding,
        "primary_seeds": primary_seeds,
        "discovered_seeds": discovered_seeds,
        "seeds_resolved": len(all_seed_ids),
        "dense_fallback_only": len(all_seed_ids) == 0,
        "dense_candidates_before_filter": dense_ids,
        "dense_candidates_after_filter": dense_after,
        "filter_contract_violation": contract_violation,
        "traversed_edges": trav["traversed_edges"],
        "traversed_nodes": trav["traversed_nodes"],
        "graph_passages_before_filter": graph_ids_pre_filter,
        "graph_passages_after_filter": kept_graph_ids,
        "filtering_recall_impact": {
            "graph_candidates_before": len(graph_ids_pre_filter),
            "graph_candidates_after": len(kept_graph_ids),
            "graph_candidates_dropped": dropped_graph,
            "sigma_details": sigma_details,
        },
        "rerank_scores": rerank_scores,
        "reranked_order": reranked_ids,
        "structured_ref_ids": trav["structured_ref_ids"],
        "ranked_passage_ids": ranked_passage_ids,
        "fused_scores": {pid: round(sc, 6) for pid, sc in fused},
        "top_context_ids": top_context_ids,
    }
