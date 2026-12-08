"""Vendored FIX07 suppression guard and unified runtime safety filter chain (C4 / M1).

Vendors the Drive ``fix07_01_corpus_retrieval_guard`` projection contract into
the codebase and defines the deterministic runtime safety precedence chain:

    PassageRightsGate (FIX01H) -> SuppressionGuard (FIX07/R05) -> CitationExclusion (FIX02B)

Enforces the ``accepted_semantic_edges == 0`` invariant whenever independent
human gold has not been qualified, and defines an explicit response contract
distinguishing ``CORPUS_ONLY_FALLBACK`` from ``ABSTAINED``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
from typing import Any

from archipelago.corpus.passage_rights_gate import PassageRightsGate

MODE_CORPUS_ONLY = "CORPUS_ONLY_GRAPH_SUPPRESSED"
MAX_EVIDENCE_BUDGET = 20
ALLOWED_PROJECTION_KEYS: frozenset[str] = frozenset({"mode", "evidence_ids"})

CITATION_FIELDS: tuple[str, ...] = (
    "evidence_id",
    "source_id",
    "document_sha256",
    "passage_key",
    "passage_id",
    "page",
    "page_text_sha256",
    "start_char",
    "end_char",
    "text_sha256",
    "text",
)

STATUS_DENIED = "DENIED"
STATUS_CORPUS_READY = "CORPUS_EVIDENCE_READY_FOR_VALIDATION"
STATUS_CORPUS_ONLY_FALLBACK = "CORPUS_ONLY_FALLBACK"
STATUS_ABSTAINED = "ABSTAINED"


def deny_projection(reason: str) -> dict[str, Any]:
    """Fail-closed FIX07 corpus-projection denial payload."""
    return {
        "status": STATUS_DENIED,
        "reason": reason,
        "mode": MODE_CORPUS_ONLY,
        "passages": [],
        "semantic_edges": [],
        "graph_used": False,
        "answer_generated": False,
        "production_approved": False,
    }


def project_corpus(
    request: Any,
    trusted_catalogue: Mapping[str, Any],
) -> dict[str, Any]:
    """Vendored FIX07_01 allowlist projection with SHA-256 text verification."""
    if not isinstance(request, dict):
        return deny_projection("INVALID_REQUEST")
    if set(request) != ALLOWED_PROJECTION_KEYS:
        return deny_projection("UNAUTHORIZED_OR_MISSING_FIELDS")
    if request["mode"] != MODE_CORPUS_ONLY:
        return deny_projection("UNAUTHORIZED_RETRIEVAL_MODE")

    ids = request["evidence_ids"]
    if not isinstance(ids, list):
        return deny_projection("INVALID_EVIDENCE_LIST")
    if not ids:
        return deny_projection("NO_CORPUS_EVIDENCE")
    if len(ids) > MAX_EVIDENCE_BUDGET:
        return deny_projection("EVIDENCE_BUDGET_EXCEEDED")
    if not all(isinstance(x, str) for x in ids):
        return deny_projection("INVALID_EVIDENCE_ID")
    if len(set(ids)) != len(ids):
        return deny_projection("DUPLICATE_EVIDENCE_ID")

    output: list[dict[str, Any]] = []
    for eid in ids:
        if eid not in trusted_catalogue:
            return deny_projection("UNKNOWN_EVIDENCE_ID")
        ev = trusted_catalogue[eid]
        if not isinstance(ev, Mapping):
            return deny_projection("INVALID_EVIDENCE_RECORD")
        if not all(k in ev for k in CITATION_FIELDS):
            return deny_projection("MISSING_CITATION_FIELDS")
        if ev["evidence_id"] != eid:
            return deny_projection("EVIDENCE_ID_MISMATCH")
        text_val = ev["text"]
        if not isinstance(text_val, str):
            return deny_projection("INVALID_EVIDENCE_TEXT")
        digest = hashlib.sha256(text_val.encode("utf-8")).hexdigest()
        if digest != ev["text_sha256"]:
            return deny_projection("EVIDENCE_TEXT_DIGEST_MISMATCH")
        if not ev["source_id"] or not ev["passage_key"]:
            return deny_projection("MISSING_SOURCE_PROVENANCE")
        output.append({k: ev[k] for k in CITATION_FIELDS})

    return {
        "status": STATUS_CORPUS_READY,
        "mode": MODE_CORPUS_ONLY,
        "passages": output,
        "semantic_edges": [],
        "graph_used": False,
        "answer_generated": False,
        "production_approved": False,
    }


@dataclass(frozen=True)
class SuppressionOverlay:
    """Runtime suppression overlay for R05 passages, FIX07 slots, and held pairs."""

    suppressed_passage_ids: frozenset[str] = field(default_factory=frozenset)
    quarantined_slot_ids: frozenset[str] = field(default_factory=frozenset)
    held_lexical_pair_keys: frozenset[str] = field(default_factory=frozenset)
    human_gold_qualified: bool = False

    def is_passage_suppressed(self, passage: Mapping[str, Any]) -> bool:
        """Return True if a passage is suppressed by R05 or marked quarantined."""
        pid = str(passage.get("passage_id") or passage.get("chunk_id") or "").strip()
        pkey = str(passage.get("passage_key") or "").strip()
        if pid and pid in self.suppressed_passage_ids:
            return True
        if pkey and pkey in self.suppressed_passage_ids:
            return True
        return bool(passage.get("suppressed") or passage.get("quarantined"))

    def filter_semantic_edges(
        self,
        edges: Sequence[Mapping[str, Any]],
    ) -> tuple[list[dict[str, Any]], int]:
        """Enforce accepted_semantic_edges == 0 whenever human gold is unqualified."""
        if not self.human_gold_qualified:
            return [], len(edges)
        kept: list[dict[str, Any]] = []
        blocked = 0
        for edge in edges:
            slot_id = str(edge.get("slot_id") or edge.get("edge_id") or "").strip()
            pair_key = str(edge.get("pair_key") or "").strip()
            approved = bool(edge.get("human_approved")) and not bool(edge.get("quarantined"))
            if (
                not approved
                or (slot_id and slot_id in self.quarantined_slot_ids)
                or (pair_key and pair_key in self.held_lexical_pair_keys)
            ):
                blocked += 1
                continue
            kept.append(dict(edge))
        return kept, blocked


@dataclass(frozen=True)
class FilterChainResult:
    """Explicit serving contract after Rights -> Suppression -> CitationExclusion."""

    status: str
    mode: str
    passages: tuple[dict[str, Any], ...]
    semantic_edges: tuple[dict[str, Any], ...]
    graph_used: bool
    abstained: bool
    abstention_reason: str | None
    blocked_by_rights: int
    blocked_by_suppression: int
    blocked_by_citation_exclusion: int
    blocked_semantic_edges: int
    human_gold_qualified: bool

    def to_payload(self) -> dict[str, Any]:
        """Serialize to the canonical HTTP/JSON safety contract."""
        return {
            "status": self.status,
            "mode": self.mode,
            "passages": list(self.passages),
            "semantic_edges": list(self.semantic_edges),
            "graph_used": self.graph_used,
            "abstained": self.abstained,
            "abstention_reason": self.abstention_reason,
            "human_gold_qualified": self.human_gold_qualified,
            "audit": {
                "blocked_by_rights": self.blocked_by_rights,
                "blocked_by_suppression": self.blocked_by_suppression,
                "blocked_by_citation_exclusion": self.blocked_by_citation_exclusion,
                "blocked_semantic_edges": self.blocked_semantic_edges,
            },
        }


class UnifiedSafetyFilterChain:
    """Enforces RightsGate -> SuppressionGuard -> CitationExclusion in strict order."""

    def __init__(
        self,
        *,
        rights_gate: PassageRightsGate | None = None,
        suppression: SuppressionOverlay | None = None,
        excluded_citation_passage_ids: Sequence[str] | frozenset[str] = (),
    ) -> None:
        self.rights_gate = rights_gate
        self.suppression = suppression or SuppressionOverlay()
        self.excluded_citation_passage_ids = frozenset(
            str(pid) for pid in excluded_citation_passage_ids
        )

    def apply(
        self,
        passages: Sequence[dict[str, Any]],
        *,
        semantic_edges: Sequence[Mapping[str, Any]] = (),
        graph_requested: bool = False,
    ) -> FilterChainResult:
        """Apply all three safety stages in strict precedence order."""
        if self.rights_gate is not None:
            rights_summary = self.rights_gate.filter_passages(passages)
            after_rights = list(rights_summary.allowed_passages)
            blocked_rights = rights_summary.blocked_count
        else:
            after_rights = list(passages)
            blocked_rights = 0

        after_suppression: list[dict[str, Any]] = []
        blocked_suppression = 0
        for passage in after_rights:
            if self.suppression.is_passage_suppressed(passage):
                blocked_suppression += 1
            else:
                after_suppression.append(passage)

        final_passages: list[dict[str, Any]] = []
        blocked_citation = 0
        for passage in after_suppression:
            pid = str(passage.get("passage_id") or passage.get("chunk_id") or "").strip()
            if pid and pid in self.excluded_citation_passage_ids:
                blocked_citation += 1
            else:
                final_passages.append(passage)

        allowed_edges, blocked_edges = self.suppression.filter_semantic_edges(semantic_edges)
        graph_used = bool(graph_requested and allowed_edges)

        if not final_passages:
            reason = "NO_SAFE_VERIFIED_PASSAGES"
            if blocked_rights > 0 and blocked_suppression == 0 and blocked_citation == 0:
                reason = "ALL_CANDIDATES_BLOCKED_BY_RIGHTS_GATE"
            elif blocked_suppression > 0 and blocked_rights == 0 and blocked_citation == 0:
                reason = "ALL_CANDIDATES_SUPPRESSED"
            elif blocked_citation > 0 and blocked_rights == 0 and blocked_suppression == 0:
                reason = "ALL_CANDIDATES_EXCLUDED_BY_LOCATOR_GATE"
            elif blocked_rights + blocked_suppression + blocked_citation > 0:
                reason = "ALL_CANDIDATES_BLOCKED_BY_MULTIPLE_SAFETY_GATES"
            return FilterChainResult(
                status=STATUS_ABSTAINED,
                mode=MODE_CORPUS_ONLY,
                passages=(),
                semantic_edges=(),
                graph_used=False,
                abstained=True,
                abstention_reason=reason,
                blocked_by_rights=blocked_rights,
                blocked_by_suppression=blocked_suppression,
                blocked_by_citation_exclusion=blocked_citation,
                blocked_semantic_edges=blocked_edges,
                human_gold_qualified=self.suppression.human_gold_qualified,
            )

        return FilterChainResult(
            status=STATUS_CORPUS_ONLY_FALLBACK if not graph_used else "GRAPH_ASSISTED_VERIFIED",
            mode=MODE_CORPUS_ONLY if not graph_used else "GRAPH_ASSISTED_QUALIFIED",
            passages=tuple(final_passages),
            semantic_edges=tuple(allowed_edges),
            graph_used=graph_used,
            abstained=False,
            abstention_reason=None,
            blocked_by_rights=blocked_rights,
            blocked_by_suppression=blocked_suppression,
            blocked_by_citation_exclusion=blocked_citation,
            blocked_semantic_edges=blocked_edges,
            human_gold_qualified=self.suppression.human_gold_qualified,
        )
