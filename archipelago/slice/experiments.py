"""Contract 5 mini experiment harness & inference runner (E1/E2/E4, F1-F4, BM25)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time
from typing import Any

from rank_bm25 import BM25Okapi
import yaml

from archipelago.slice.config import SliceConfig
from archipelago.slice.llm_client import CachedLLMClient
from archipelago.slice.retrieve import RetrievalContext, run_retrieval_pipeline
from archipelago.slice.verifier import ModelBVerifier
from archipelago.slice.verify_cycle import run_verification_cycle

NS_PER_MS = 1_000_000.0
TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class ArmSpec:
    """Controlled arm parameters sharing identical corpus, queries, and budgets."""

    name: str
    graph_enabled: bool
    qualification_on: bool
    sigma_filter_on: bool
    use_reranker: bool
    fusion_lists_mode: str


SLICE_ARMS: tuple[ArmSpec, ...] = (
    # E1-mini: graph disabled, reranker active per config (explicitly distinct from F1)
    ArmSpec("E1-mini", False, False, False, True, "dense_reranked"),
    # E2-mini: qualified traversal on, filtering off
    ArmSpec("E2-mini", True, True, False, True, "full"),
    # E4-mini: qualified traversal + sigma filtering (graph-side only)
    ArmSpec("E4-mini", True, True, True, True, "full"),
    # F-arms run at the E4 configuration (qualification on, filtering on)
    ArmSpec("F1-mini", False, True, True, False, "dense_only"),
    ArmSpec("F2-mini", False, True, True, True, "dense_reranked"),
    ArmSpec("F3-mini", True, True, True, False, "dense_graph"),
    ArmSpec("F4-mini", True, True, True, True, "full"),
)


def _bm25_rank(ctx: RetrievalContext, query: str) -> list[str]:
    """BM25 baseline ranking using rank_bm25 (baseline only, never wired into system)."""
    tokenized_corpus = [
        TOKEN_RE.findall(str(ctx.passages_by_id[pid]["text"]).lower())
        for pid in ctx.passage_ids_ordered
    ]
    bm25 = BM25Okapi(tokenized_corpus)
    q_tokens = TOKEN_RE.findall(query.lower())
    scores = bm25.get_scores(q_tokens)
    scored_pairs = sorted(
        zip(ctx.passage_ids_ordered, scores, strict=True),
        key=lambda kv: (-float(kv[1]), kv[0]),
    )
    return [pid for pid, _ in scored_pairs]


def _gold_rank(ranked_ids: list[str], gold_ids: list[str]) -> int | None:
    """1-based rank of the first gold passage in ranked_ids, or None if not present."""
    if not gold_ids:
        return None
    gold_set = set(gold_ids)
    for idx, pid in enumerate(ranked_ids, start=1):
        if pid in gold_set:
            return idx
    return None


def _discover_gold_passages(
    ctx: RetrievalContext, query_spec: dict[str, Any]
) -> list[str]:
    """Resolve gold passage IDs from explicit IDs or verified gold_substrings."""
    explicit = [str(x) for x in (query_spec.get("gold_passage_ids") or []) if str(x) in ctx.passages_by_id]
    if explicit:
        return explicit
    patterns = [str(p).lower() for p in (query_spec.get("gold_substrings") or []) if str(p).strip()]
    doc_filter = str(query_spec.get("gold_doc_id") or "").strip()
    if not patterns:
        return []
    matched: list[str] = []
    for pid in ctx.passage_ids_ordered:
        p = ctx.passages_by_id[pid]
        if doc_filter and p["doc_id"] != doc_filter:
            continue
        txt_low = str(p["text"]).lower()
        if all(pat in txt_low for pat in patterns):
            matched.append(pid)
    return matched


def run_single_infer(
    cfg: SliceConfig,
    query: str,
    *,
    arm_name: str = "E4-mini",
    simulate_verifier_outage: bool = False,
) -> dict[str, Any]:
    """Run Contract 3 + Contract 4 on a single query using the specified arm."""
    arm = next((a for a in SLICE_ARMS if a.name == arm_name), None)
    if arm is None:
        raise ValueError(f"Unknown arm {arm_name!r}")

    ctx = RetrievalContext.load(cfg)
    llm = CachedLLMClient(cfg.prompt_cache_dir, temperature=cfg.llm_temperature)
    verifier = ModelBVerifier(cfg, simulate_outage=simulate_verifier_outage)

    t0 = time.monotonic_ns()
    ret = run_retrieval_pipeline(
        ctx,
        query,
        llm,
        graph_enabled=arm.graph_enabled,
        qualification_on=arm.qualification_on,
        sigma_filter_on=arm.sigma_filter_on,
        use_reranker=arm.use_reranker,
        fusion_lists_mode=arm.fusion_lists_mode,
    )
    ver = run_verification_cycle(
        cfg,
        query,
        ret,
        ctx.passages_by_id,
        ctx.structured_refs_by_id,
        llm,
        verifier,
    )
    latency_ms = round((time.monotonic_ns() - t0) / NS_PER_MS, 2)
    token_cost = sum(c["total_tokens"] for c in llm.call_stats)
    return {
        "arm": arm.name,
        "snapshot_id": cfg.snapshot_id,
        "retrieval": ret,
        "verification": ver,
        "latency_ms": latency_ms,
        "total_tokens": token_cost,
        "llm_calls": llm.call_stats,
    }


def run_slice_experiments(cfg: SliceConfig) -> dict[str, Any]:
    """Execute Q1-Q3 across all mini-arms + BM25 baseline, writing replayable traces."""
    q_doc = yaml.safe_load(cfg.queries_file.read_text(encoding="utf-8")) or {}
    queries: list[dict[str, Any]] = list(q_doc.get("queries") or [])

    ctx = RetrievalContext.load(cfg)
    verifier = ModelBVerifier(cfg)
    harness_config = {
        **cfg.to_dict(),
        "corpus_passage_count": len(ctx.passage_ids_ordered),
        "queries": [q["id"] for q in queries],
        "arms": [a.name for a in SLICE_ARMS],
        "e1_reranker_active": True,
    }

    arm_matrix: dict[str, dict[str, Any]] = {}
    query_outcomes: dict[str, Any] = {}

    for q_spec in queries:
        qid = str(q_spec["id"])
        qtext = str(q_spec["query"])
        gold_ids = _discover_gold_passages(ctx, q_spec)
        bm25_ranked = _bm25_rank(ctx, qtext)

        per_arm_results: dict[str, Any] = {
            "BM25": {
                "gold_rank": _gold_rank(bm25_ranked, gold_ids),
                "top_passages": bm25_ranked[: cfg.retrieval_top_k_dense],
            }
        }
        e4_full_trace: dict[str, Any] | None = None

        for arm in SLICE_ARMS:
            llm = CachedLLMClient(cfg.prompt_cache_dir, temperature=cfg.llm_temperature)
            t0 = time.monotonic_ns()
            ret = run_retrieval_pipeline(
                ctx,
                qtext,
                llm,
                graph_enabled=arm.graph_enabled,
                qualification_on=arm.qualification_on,
                sigma_filter_on=arm.sigma_filter_on,
                use_reranker=arm.use_reranker,
                fusion_lists_mode=arm.fusion_lists_mode,
            )
            # Run full Contract 4 verification cycle on E4-mini (canonical full system)
            # and E1-mini (graph-disabled faithfulness comparison)
            ver: dict[str, Any] | None = None
            if arm.name in {"E4-mini", "E1-mini"}:
                ver = run_verification_cycle(
                    cfg,
                    qtext,
                    ret,
                    ctx.passages_by_id,
                    ctx.structured_refs_by_id,
                    llm,
                    verifier,
                )
            latency_ms = round((time.monotonic_ns() - t0) / NS_PER_MS, 2)
            token_cost = sum(c["total_tokens"] for c in llm.call_stats)
            arm_entry = {
                "arm": arm.name,
                "config_dump": harness_config,
                "gold_rank": _gold_rank(ret["ranked_passage_ids"], gold_ids),
                "ranked_passage_ids": ret["ranked_passage_ids"][: cfg.retrieval_top_k_dense],
                "retrieval": ret,
                "verification": ver,
                "latency_ms": latency_ms,
                "total_tokens": token_cost,
                "llm_calls": llm.call_stats,
            }
            per_arm_results[arm.name] = arm_entry
            if arm.name == "E4-mini":
                e4_full_trace = arm_entry

        arm_matrix[qid] = {
            name: {
                "gold_rank": val["gold_rank"],
                "status": (val.get("verification") or {}).get("status"),
                "kept_claims": len((val.get("verification") or {}).get("kept_claims") or []),
                "latency_ms": val.get("latency_ms"),
                "total_tokens": val.get("total_tokens"),
            }
            for name, val in per_arm_results.items()
        }
        query_outcomes[qid] = {
            "id": qid,
            "query": qtext,
            "type": q_spec.get("type"),
            "gold_passage_ids": gold_ids,
            "e4_trace": e4_full_trace,
            "all_arms": per_arm_results,
        }

        trace_path = cfg.artifacts_dir / f"inference_trace_{qid}.json"
        trace_path.write_text(
            json.dumps(query_outcomes[qid], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    summary = {
        "snapshot_id": cfg.snapshot_id,
        "harness_config": harness_config,
        "arm_matrix": arm_matrix,
    }
    (cfg.artifacts_dir / "experiment_results.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary
