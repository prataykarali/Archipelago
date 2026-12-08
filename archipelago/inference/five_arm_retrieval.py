"""Unified 5-arm retrieval harness with safety-chain enforcement (FIX09 / C3).

Executes all five controlled evaluation arms over a single pinned dense encoder
identity and the mandatory unified safety filter chain:

    PassageRightsGate (FIX01H) -> SuppressionGuard (FIX07/R05) -> CitationExclusion (FIX02B)

Arms:
    1. ``bm25_only``               — pure BM25 lexical baseline
    2. ``dense_only``              — honest neural dense retrieval (pinned ModelIdentity)
    3. ``hybrid_rrf``              — BM25 + Dense RRF fusion (k=60)
    4. ``graph_assisted``          — Hybrid RRF + read-only V5 graph expansion
    5. ``graph_disabled_ablation`` — identical config with graph_enabled=False
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from archipelago.inference.abstention_guard import (
    TOP_GROUNDING_HITS,
    detect_prompt_injection,
    evaluate_retrieval_grounding,
)
from archipelago.inference.dense_encoder import ModelIdentity
from archipelago.inference.dense_retriever import (
    DEFAULT_RRF_K,
    DEFAULT_TOP_K,
    DensePassageEncoder,
    HybridPassageRetriever,
    ScoredPassage,
    get_profile_identity,
)
from archipelago.inference.suppression_guard import (
    STATUS_ABSTAINED,
    UnifiedSafetyFilterChain,
)
from okf.graph.v5_readonly_adapter import V5ReadOnlyGraphAdapter

ARM_BM25_ONLY = "bm25_only"
ARM_DENSE_ONLY = "dense_only"
ARM_HYBRID_RRF = "hybrid_rrf"
ARM_GRAPH_ASSISTED = "graph_assisted"
ARM_GRAPH_DISABLED = "graph_disabled_ablation"

ALL_FIVE_ARMS: tuple[str, ...] = (
    ARM_BM25_ONLY,
    ARM_DENSE_ONLY,
    ARM_HYBRID_RRF,
    ARM_GRAPH_ASSISTED,
    ARM_GRAPH_DISABLED,
)


@dataclass(frozen=True)
class ArmRunResult:
    """Output and honesty telemetry for one retrieval arm on one query."""

    arm: str
    query: str
    status: str
    abstained: bool
    abstention_reason: str | None
    hits: tuple[ScoredPassage, ...]
    method: str
    dense_available: bool
    dense_model: str | None
    dense_revision: str | None
    graph_enabled: bool
    graph_used: bool
    graph_expansion_operations: int
    accepted_semantic_edges: int
    human_gold_qualified: bool
    blocked_by_rights: int
    blocked_by_suppression: int
    blocked_by_citation_exclusion: int
    blocked_semantic_edges: int
    coverage_class: str = "SUFFICIENT"
    corpus_covered: bool = True
    evidence_sufficient: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize arm output for reproducible evaluation logs."""
        return {
            "arm": self.arm,
            "query": self.query,
            "status": self.status,
            "abstained": self.abstained,
            "abstention_reason": self.abstention_reason,
            "coverage_class": self.coverage_class,
            "corpus_covered": self.corpus_covered,
            "evidence_sufficient": self.evidence_sufficient,
            "method": self.method,
            "dense_available": self.dense_available,
            "dense_model": self.dense_model,
            "dense_revision": self.dense_revision,
            "graph_enabled": self.graph_enabled,
            "graph_used": self.graph_used,
            "graph_expansion_operations": self.graph_expansion_operations,
            "accepted_semantic_edges": self.accepted_semantic_edges,
            "human_gold_qualified": self.human_gold_qualified,
            "blocked_by_rights": self.blocked_by_rights,
            "blocked_by_suppression": self.blocked_by_suppression,
            "blocked_by_citation_exclusion": self.blocked_by_citation_exclusion,
            "blocked_semantic_edges": self.blocked_semantic_edges,
            "hit_passage_ids": [
                str(h.passage.get("passage_id") or h.passage.get("chunk_id") or "")
                for h in self.hits
            ],
            "hit_scores": [h.score for h in self.hits],
        }


class FiveArmRetrievalRunner:
    """Runs all five controlled retrieval arms with unified safety & encoder pinning."""

    def __init__(
        self,
        passages: Sequence[dict[str, Any]],
        *,
        safety_chain: UnifiedSafetyFilterChain,
        corpus_version: str = "460654496f423d88",  # pragma: allowlist secret
        encoder_identity: ModelIdentity | None = None,
        dense_encoder: DensePassageEncoder | None = None,
        graph_adapter: V5ReadOnlyGraphAdapter | None = None,
        rrf_k: int = DEFAULT_RRF_K,
        enable_abstention_guard: bool = True,
    ) -> None:
        self.raw_passages = list(passages)
        self.safety_chain = safety_chain
        self.corpus_version = corpus_version
        self.encoder_identity = encoder_identity or get_profile_identity("experimental_baseline")
        self.graph_adapter = graph_adapter
        self.rrf_k = rrf_k
        self.enable_abstention_guard = enable_abstention_guard

        # Filter corpus BEFORE indexing so blocked/quarantined/excluded passages
        # cannot influence BM25 IDF, dense cosine similarity, or top-k rankings.
        self._corpus_filter = self.safety_chain.apply(self.raw_passages, graph_requested=False)
        self.safe_passages = list(self._corpus_filter.passages)
        self.dense_encoder = dense_encoder or DensePassageEncoder.from_identity(
            self.encoder_identity,
            local_files_only=True,
        )
        self.retriever = HybridPassageRetriever(
            self.safe_passages,
            corpus_version=self.corpus_version,
            dense_encoder=self.dense_encoder,
            rrf_k=self.rrf_k,
        )

    def run_arm(
        self,
        arm: str,
        query: str,
        *,
        top_k: int = DEFAULT_TOP_K,
        anchor_concept_id: str | None = None,
    ) -> ArmRunResult:
        """Execute a single named arm on ``query`` and return full audit telemetry."""
        if arm not in ALL_FIVE_ARMS:
            raise ValueError(f"Unsupported retrieval arm: {arm!r}")

        if self.enable_abstention_guard:
            inj = detect_prompt_injection(query)
            if inj.abstained:
                return ArmRunResult(
                    arm=arm,
                    query=query,
                    status=STATUS_ABSTAINED,
                    abstained=True,
                    abstention_reason=inj.reason,
                    hits=(),
                    method="abstention_guard",
                    dense_available=self.retriever.dense_available,
                    dense_model=self.encoder_identity.model_id,
                    dense_revision=self.encoder_identity.revision,
                    graph_enabled=(arm == ARM_GRAPH_ASSISTED),
                    graph_used=False,
                    graph_expansion_operations=0,
                    accepted_semantic_edges=0,
                    human_gold_qualified=self.safety_chain.suppression.human_gold_qualified,
                    blocked_by_rights=self._corpus_filter.blocked_by_rights,
                    blocked_by_suppression=self._corpus_filter.blocked_by_suppression,
                    blocked_by_citation_exclusion=self._corpus_filter.blocked_by_citation_exclusion,
                    blocked_semantic_edges=self._corpus_filter.blocked_semantic_edges,
                    coverage_class=inj.coverage_class,
                    corpus_covered=False,
                    evidence_sufficient=False,
                )

        if not self.safe_passages:
            return ArmRunResult(
                arm=arm,
                query=query,
                status=STATUS_ABSTAINED,
                abstained=True,
                abstention_reason=self._corpus_filter.abstention_reason or "EMPTY_SAFE_CORPUS",
                hits=(),
                method="none",
                dense_available=self.retriever.dense_available,
                dense_model=self.encoder_identity.model_id,
                dense_revision=self.encoder_identity.revision,
                graph_enabled=(arm == ARM_GRAPH_ASSISTED),
                graph_used=False,
                graph_expansion_operations=0,
                accepted_semantic_edges=0,
                human_gold_qualified=self.safety_chain.suppression.human_gold_qualified,
                blocked_by_rights=self._corpus_filter.blocked_by_rights,
                blocked_by_suppression=self._corpus_filter.blocked_by_suppression,
                blocked_by_citation_exclusion=self._corpus_filter.blocked_by_citation_exclusion,
                blocked_semantic_edges=self._corpus_filter.blocked_semantic_edges,
                coverage_class="EMPTY_CORPUS",
                corpus_covered=False,
                evidence_sufficient=False,
            )

        mode_map = {
            ARM_BM25_ONLY: "bm25",
            ARM_DENSE_ONLY: "dense",
            ARM_HYBRID_RRF: "hybrid",
            ARM_GRAPH_ASSISTED: "hybrid",
            ARM_GRAPH_DISABLED: "hybrid",
        }
        effective_query = query
        graph_enabled = arm == ARM_GRAPH_ASSISTED
        graph_used = False
        expansion_ops = 0
        accepted_edges = 0
        blocked_edges = self._corpus_filter.blocked_semantic_edges

        if graph_enabled and self.graph_adapter is not None and anchor_concept_id:
            expansion = self.graph_adapter.query_qualified_neighbors(anchor_concept_id)
            candidate_edge_dicts = [
                {
                    "slot_id": n.slot_id,
                    "pair_key": f"{n.source_concept_id}::{n.target_concept_id}",
                    "source_concept_id": n.source_concept_id,
                    "target_concept_id": n.target_concept_id,
                    "relation_type": n.relation_type,
                    "human_approved": n.approved,
                    "quarantined": False,
                }
                for n in expansion.neighbors
            ]
            allowed_edges, newly_blocked = self.safety_chain.suppression.filter_semantic_edges(
                candidate_edge_dicts
            )
            blocked_edges += newly_blocked
            accepted_edges = len(allowed_edges)
            expansion_ops = len(allowed_edges)
            graph_used = bool(allowed_edges)
            if allowed_edges:
                extra_terms = " ".join(
                    str(e["target_concept_id"]).replace("_", " ") for e in allowed_edges
                )
                effective_query = f"{query} {extra_terms}".strip()

        ret = self.retriever.retrieve(effective_query, top_k=top_k, mode=mode_map[arm])
        final_hits: tuple[ScoredPassage, ...] = tuple(ret.hits)
        abstained = len(final_hits) == 0
        abstention_reason: str | None = None
        coverage_class = "SUFFICIENT"
        corpus_covered = True
        evidence_sufficient = True
        if abstained:
            if arm == ARM_DENSE_ONLY and not self.retriever.dense_available:
                abstention_reason = "DENSE_ENCODER_UNAVAILABLE_LOCAL_ONLY"
            else:
                abstention_reason = "NO_MATCHING_SAFE_PASSAGES"
            coverage_class = "EMPTY_CORPUS"
            corpus_covered = False
            evidence_sufficient = False
        elif self.enable_abstention_guard:
            use_dense_grounding = arm != ARM_BM25_ONLY and ret.dense_available
            dense_ref = ret.top_dense_hits if use_dense_grounding else None
            post_dense_scores = (
                self._post_retrieval_dense_scores(query, final_hits)
                if not use_dense_grounding
                else None
            )
            grounding = evaluate_retrieval_grounding(
                query,
                final_hits,
                dense_available=use_dense_grounding,
                dense_reference_hits=dense_ref,
                term_idf=self.retriever.bm25.idf_weights,
                default_unseen_idf=self.retriever.bm25.unseen_term_idf,
                post_retrieval_dense_scores=post_dense_scores,
            )
            coverage_class = grounding.coverage_class
            corpus_covered = grounding.corpus_covered
            evidence_sufficient = grounding.evidence_sufficient
            if grounding.abstained:
                abstained = True
                abstention_reason = grounding.reason
                final_hits = ()
                graph_used = False

        resolved_status = (
            STATUS_ABSTAINED
            if abstained
            else ("GRAPH_ASSISTED_VERIFIED" if graph_used else self._corpus_filter.status)
        )
        return ArmRunResult(
            arm=arm,
            query=query,
            status=resolved_status,
            abstained=abstained,
            abstention_reason=abstention_reason,
            hits=final_hits,
            method=ret.method,
            dense_available=ret.dense_available,
            dense_model=ret.dense_model or self.encoder_identity.model_id,
            dense_revision=ret.dense_revision or self.encoder_identity.revision,
            graph_enabled=graph_enabled,
            graph_used=graph_used,
            graph_expansion_operations=expansion_ops,
            accepted_semantic_edges=accepted_edges,
            human_gold_qualified=self.safety_chain.suppression.human_gold_qualified,
            blocked_by_rights=self._corpus_filter.blocked_by_rights,
            blocked_by_suppression=self._corpus_filter.blocked_by_suppression,
            blocked_by_citation_exclusion=self._corpus_filter.blocked_by_citation_exclusion,
            blocked_semantic_edges=blocked_edges,
            coverage_class=coverage_class,
            corpus_covered=corpus_covered,
            evidence_sufficient=evidence_sufficient,
        )

    def _post_retrieval_dense_scores(
        self, query: str, hits: Sequence[ScoredPassage]
    ) -> tuple[float, ...] | None:
        """Score already-retrieved hits for coverage gating without altering arm ranking."""
        if not hits or not self.dense_encoder.is_available:
            return None
        top_texts = [
            str(h.passage.get("text") or h.passage.get("text_passage") or "")
            for h in hits[:TOP_GROUNDING_HITS]
        ]
        q_vec = self.dense_encoder.encode([query], is_query=True)
        p_vecs = self.dense_encoder.encode(top_texts, is_query=False)
        if q_vec is None or p_vecs is None or len(p_vecs) == 0:
            return None
        sims = p_vecs @ q_vec[0]
        return tuple(float(s) for s in sims)

    def run_all_arms(
        self,
        query: str,
        *,
        top_k: int = DEFAULT_TOP_K,
        anchor_concept_id: str | None = None,
    ) -> dict[str, ArmRunResult]:
        """Run all five controlled arms on ``query`` and return keyed results."""
        return {
            arm: self.run_arm(arm, query, top_k=top_k, anchor_concept_id=anchor_concept_id)
            for arm in ALL_FIVE_ARMS
        }
