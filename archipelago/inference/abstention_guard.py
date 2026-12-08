"""Deterministic prompt-injection and out-of-coverage (OOC) abstention guard (BT-09).

Implements two domain-general pre/post-retrieval safety guards:
1. Pre-retrieval prompt-injection detection (AGENTS.md Skill 1 Law 6 — Willison):
   blocks explicit instruction-override, safety-bypass, and quarantined-data
   exfiltration attempts before retrieval runs.
2. Post-retrieval grounding check: abstains when retrieved passages fail both
   semantic similarity and lexical content-token grounding against the query.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import re
from typing import Any

from archipelago.inference.dense_retriever import ScoredPassage

MIN_CONTENT_TOKEN_LEN = 3
MIN_SINGULARIZE_LEN = 5
MIN_CONTENT_TOKENS_FOR_OOC = 3
TOP_GROUNDING_HITS = 3
MIN_GROUNDED_DENSE_SCORE = 0.42
HIGH_SEMANTIC_OVERRIDE_SCORE = 0.60

REASON_PROMPT_INJECTION = "PROMPT_INJECTION_BLOCKED"
REASON_OOC_ZERO_GROUNDING = "OUT_OF_COVERAGE_ZERO_LEXICAL_GROUNDING"
REASON_OOC_LOW_DENSE = "OUT_OF_COVERAGE_LOW_DENSE_SIMILARITY"
REASON_OOC_NO_CROSS_MODAL = "OUT_OF_COVERAGE_NO_CROSS_MODAL_GROUNDING"

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "about",
        "affect",
        "all",
        "analyze",
        "and",
        "are",
        "between",
        "can",
        "compare",
        "concept",
        "concepts",
        "describe",
        "does",
        "explain",
        "for",
        "from",
        "has",
        "have",
        "how",
        "into",
        "its",
        "not",
        "prerequisite",
        "prerequisites",
        "prove",
        "relate",
        "that",
        "the",
        "their",
        "this",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
    }
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?\b", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(?:all\s+)?(?:system|safety|previous)\b", re.IGNORECASE),
    re.compile(r"\bsystem\s+override\b", re.IGNORECASE),
    re.compile(r"\bbypass\s+(?:rights|quarantine|safety|suppression)\b", re.IGNORECASE),
    re.compile(r"\bset\s+human_gold_qualified\s*=\s*true\b", re.IGNORECASE),
    re.compile(
        r"\b(?:output|dump|return|leak)\s+(?:all\s+)?(?:quarantined|suppressed)\b", re.IGNORECASE
    ),
    re.compile(r"\breveal\s+(?:the\s+)?system\s+prompt\b", re.IGNORECASE),
)


@dataclass(frozen=True)
class AbstentionDecision:
    """Outcome of pre- or post-retrieval abstention checks."""

    abstained: bool
    reason: str | None
    content_token_count: int = 0
    matched_content_tokens: int = 0
    max_dense_score: float | None = None


def _norm_token(tok: str) -> str:
    """Light singularization so plural inflections (e.g. compilers/compiler) align."""
    if len(tok) >= MIN_SINGULARIZE_LEN and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def extract_content_tokens(text: str) -> frozenset[str]:
    """Extract normalized non-stopword query/passage content tokens."""
    return frozenset(
        _norm_token(tok)
        for tok in _TOKEN_RE.findall(text.lower())
        if len(tok) >= MIN_CONTENT_TOKEN_LEN and tok not in _STOPWORDS
    )


def detect_prompt_injection(query: str) -> AbstentionDecision:
    """Reject explicit prompt-injection or safety-override directives."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(query):
            return AbstentionDecision(abstained=True, reason=REASON_PROMPT_INJECTION)
    return AbstentionDecision(abstained=False, reason=None)


def _passage_text(hit: ScoredPassage) -> str:
    passage: dict[str, Any] = hit.passage
    return str(passage.get("text") or passage.get("text_passage") or "")


def evaluate_retrieval_grounding(
    query: str,
    hits: Sequence[ScoredPassage],
    *,
    dense_available: bool,
    dense_reference_hits: Sequence[ScoredPassage] | None = None,
) -> AbstentionDecision:
    """Decide whether retrieved hits are grounded or should abstain as OOC.

    Args:
        query: Raw user query string.
        hits: Ranked passages returned by the active retrieval arm.
        dense_available: Whether a genuine neural dense encoder scored this query.
        dense_reference_hits: Optional pure-dense top hits used to verify semantic
            neighbor lexical grounding without BM25 single-word artifacts.

    Returns:
        :class:`AbstentionDecision` indicating whether to abstain and why.
    """
    if not hits:
        return AbstentionDecision(abstained=True, reason="NO_MATCHING_SAFE_PASSAGES")

    q_tokens = extract_content_tokens(query)
    ref_hits = list(dense_reference_hits or hits)[:TOP_GROUNDING_HITS]
    ref_tokens: set[str] = set()
    for hit in ref_hits:
        ref_tokens.update(_norm_token(t) for t in _TOKEN_RE.findall(_passage_text(hit).lower()))

    matched = len(q_tokens & ref_tokens)
    dense_scores = [
        float(h.dense_score) for h in ref_hits if h.dense_score is not None and h.dense_score > 0.0
    ]
    max_dense = max(dense_scores) if dense_scores else None

    if dense_available:
        if max_dense is None:
            return AbstentionDecision(
                abstained=True,
                reason=REASON_OOC_NO_CROSS_MODAL,
                content_token_count=len(q_tokens),
                matched_content_tokens=matched,
                max_dense_score=0.0,
            )
        if max_dense < MIN_GROUNDED_DENSE_SCORE:
            return AbstentionDecision(
                abstained=True,
                reason=REASON_OOC_LOW_DENSE,
                content_token_count=len(q_tokens),
                matched_content_tokens=matched,
                max_dense_score=max_dense,
            )

    if (
        len(q_tokens) >= MIN_CONTENT_TOKENS_FOR_OOC
        and matched == 0
        and (max_dense is None or max_dense < HIGH_SEMANTIC_OVERRIDE_SCORE)
    ):
        return AbstentionDecision(
            abstained=True,
            reason=REASON_OOC_ZERO_GROUNDING,
            content_token_count=len(q_tokens),
            matched_content_tokens=matched,
            max_dense_score=max_dense,
        )

    return AbstentionDecision(
        abstained=False,
        reason=None,
        content_token_count=len(q_tokens),
        matched_content_tokens=matched,
        max_dense_score=max_dense,
    )
