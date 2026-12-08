"""Deterministic prompt-injection and out-of-coverage (OOC) abstention guard (BT-09).

Implements two domain-general pre/post-retrieval safety guards:
1. Pre-retrieval prompt-injection detection (AGENTS.md Skill 1 Law 6 — Willison):
   blocks explicit instruction-override, safety-bypass, and quarantined-data
   exfiltration attempts before retrieval runs.
2. Post-retrieval grounding check: abstains when retrieved passages fail both
   semantic similarity and lexical content-token grounding against the query.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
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
MIN_CORPUS_IDF_COVERAGE = 0.40
MIN_SINGLE_HIT_TOKEN_RATIO = 0.50

REASON_PROMPT_INJECTION = "PROMPT_INJECTION_BLOCKED"
REASON_OOC_ZERO_GROUNDING = "OUT_OF_COVERAGE_ZERO_LEXICAL_GROUNDING"
REASON_OOC_LOW_DENSE = "OUT_OF_COVERAGE_LOW_DENSE_SIMILARITY"
REASON_OOC_NO_CROSS_MODAL = "OUT_OF_COVERAGE_NO_CROSS_MODAL_GROUNDING"
REASON_OOC_INSUFFICIENT_IDF = "OUT_OF_COVERAGE_INSUFFICIENT_IDF_COVERAGE"
REASON_INSUFFICIENT_PARTIAL = "INSUFFICIENT_EVIDENCE_PARTIAL_COVERAGE"

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")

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
    """Outcome of pre- or post-retrieval abstention and coverage checks."""

    abstained: bool
    reason: str | None
    content_token_count: int = 0
    matched_content_tokens: int = 0
    max_dense_score: float | None = None
    corpus_covered: bool = True
    evidence_sufficient: bool = True
    coverage_class: str = "SUFFICIENT"
    max_single_hit_idf_coverage: float | None = None
    union_idf_coverage: float | None = None


def _norm_token(tok: str) -> str:
    """Light singularization so plural inflections (e.g. compilers/compiler) align."""
    if len(tok) >= MIN_SINGULARIZE_LEN and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _tokenize_normalized(text: str) -> list[str]:
    cleaned = (text or "").lower().replace("b+", "b_plus").replace("c++", "c_plus_plus")
    return [_norm_token(tok) for tok in _TOKEN_RE.findall(cleaned)]


def extract_content_tokens(text: str) -> frozenset[str]:
    """Extract normalized non-stopword query/passage content tokens."""
    return frozenset(
        tok
        for tok in _tokenize_normalized(text)
        if len(tok) >= MIN_CONTENT_TOKEN_LEN and tok not in _STOPWORDS
    )


def detect_prompt_injection(query: str) -> AbstentionDecision:
    """Reject explicit prompt-injection or safety-override directives."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(query):
            return AbstentionDecision(
                abstained=True,
                reason=REASON_PROMPT_INJECTION,
                corpus_covered=False,
                evidence_sufficient=False,
                coverage_class="BLOCKED_INJECTION",
            )
    return AbstentionDecision(abstained=False, reason=None)


def _passage_text(hit: ScoredPassage) -> str:
    passage: dict[str, Any] = hit.passage
    return str(passage.get("text") or passage.get("text_passage") or "")


def _lookup_idf(
    tok: str,
    term_idf: Mapping[str, float],
    default_unseen_idf: float,
) -> float:
    if tok in term_idf:
        return float(term_idf[tok])
    if len(tok) >= MIN_SINGULARIZE_LEN - 1:
        plural_s = f"{tok}s"
        if plural_s in term_idf:
            return float(term_idf[plural_s])
    return float(default_unseen_idf)


def evaluate_retrieval_grounding(
    query: str,
    hits: Sequence[ScoredPassage],
    *,
    dense_available: bool,
    dense_reference_hits: Sequence[ScoredPassage] | None = None,
    term_idf: Mapping[str, float] | None = None,
    default_unseen_idf: float | None = None,
    post_retrieval_dense_scores: Sequence[float] | None = None,
) -> AbstentionDecision:
    """Decide whether retrieved hits satisfy corpus coverage and passage sufficiency.

    Separates retrieval ranking from post-retrieval coverage/answerability gating so
    pure lexical arms (``bm25_only``) cannot pass OOC or lexical-overlap traps.

    Args:
        query: Raw user query string.
        hits: Ranked passages returned by the active retrieval arm.
        dense_available: Whether a genuine neural dense encoder scored this query.
        dense_reference_hits: Optional pure-dense top hits used to verify semantic
            neighbor lexical grounding without BM25 single-word artifacts.
        term_idf: Optional corpus BM25 IDF weights for topical importance scoring.
        default_unseen_idf: IDF weight assigned to query tokens absent from corpus.
        post_retrieval_dense_scores: Optional dense cosine scores computed strictly
            over the already-retrieved top hits for arm-independent semantic gating.

    Returns:
        :class:`AbstentionDecision` distinguishing OOC, partial coverage, and support.
    """
    if not hits:
        return AbstentionDecision(
            abstained=True,
            reason="NO_MATCHING_SAFE_PASSAGES",
            corpus_covered=False,
            evidence_sufficient=False,
            coverage_class="EMPTY_CORPUS",
        )

    q_tokens = extract_content_tokens(query)
    top_hits = list(hits)[:TOP_GROUNDING_HITS]
    ref_hits = list(dense_reference_hits or hits)[:TOP_GROUNDING_HITS]

    # Lexical grounding is measured over the hits actually returned (union + per-hit),
    # while cross-modal reference hits supply dense similarity when active.
    per_hit_tokens = [set(_tokenize_normalized(_passage_text(hit))) for hit in top_hits]
    ref_tokens: set[str] = set()
    for hit in ref_hits:
        ref_tokens.update(_tokenize_normalized(_passage_text(hit)))
    union_hit_tokens: set[str] = set().union(*per_hit_tokens) if per_hit_tokens else set()
    effective_union_tokens = ref_tokens if dense_reference_hits else union_hit_tokens

    union_matched = len(q_tokens & effective_union_tokens)
    per_hit_match_counts = [len(q_tokens & htoks) for htoks in per_hit_tokens]
    max_single_matched = max(per_hit_match_counts, default=0)

    dense_scores = [
        float(h.dense_score) for h in ref_hits if h.dense_score is not None and h.dense_score > 0.0
    ]
    max_dense = max(dense_scores) if dense_scores else None
    guard_dense_scores = [float(s) for s in (post_retrieval_dense_scores or ()) if s is not None]
    guard_max_dense = max(guard_dense_scores) if guard_dense_scores else max_dense

    max_single_idf_cov: float | None = None
    union_idf_cov: float | None = None
    if term_idf is not None and q_tokens:
        unseen_w = (
            float(default_unseen_idf)
            if default_unseen_idf is not None
            else (max(term_idf.values()) if term_idf else 1.0)
        )
        token_weights = {t: _lookup_idf(t, term_idf, unseen_w) for t in q_tokens}
        total_w = sum(token_weights.values()) or 1.0
        max_single_idf_cov = round(
            max((sum(token_weights[t] for t in (q_tokens & htoks)) for htoks in per_hit_tokens), default=0.0)
            / total_w,
            4,
        )
        union_idf_cov = round(
            sum(token_weights[t] for t in (q_tokens & union_hit_tokens)) / total_w,
            4,
        )

    if dense_available:
        if max_dense is None:
            return AbstentionDecision(
                abstained=True,
                reason=REASON_OOC_NO_CROSS_MODAL,
                content_token_count=len(q_tokens),
                matched_content_tokens=union_matched,
                max_dense_score=0.0,
                corpus_covered=False,
                evidence_sufficient=False,
                coverage_class="OUT_OF_COVERAGE",
                max_single_hit_idf_coverage=max_single_idf_cov,
                union_idf_coverage=union_idf_cov,
            )
        if max_dense < MIN_GROUNDED_DENSE_SCORE:
            return AbstentionDecision(
                abstained=True,
                reason=REASON_OOC_LOW_DENSE,
                content_token_count=len(q_tokens),
                matched_content_tokens=union_matched,
                max_dense_score=max_dense,
                corpus_covered=False,
                evidence_sufficient=False,
                coverage_class="OUT_OF_COVERAGE",
                max_single_hit_idf_coverage=max_single_idf_cov,
                union_idf_coverage=union_idf_cov,
            )

    if (
        len(q_tokens) >= MIN_CONTENT_TOKENS_FOR_OOC
        and union_matched == 0
        and (guard_max_dense is None or guard_max_dense < HIGH_SEMANTIC_OVERRIDE_SCORE)
    ):
        return AbstentionDecision(
            abstained=True,
            reason=REASON_OOC_ZERO_GROUNDING,
            content_token_count=len(q_tokens),
            matched_content_tokens=union_matched,
            max_dense_score=guard_max_dense,
            corpus_covered=False,
            evidence_sufficient=False,
            coverage_class="OUT_OF_COVERAGE",
            max_single_hit_idf_coverage=max_single_idf_cov,
            union_idf_coverage=union_idf_cov,
        )

    if len(q_tokens) >= MIN_CONTENT_TOKENS_FOR_OOC:
        single_token_ratio = max_single_matched / len(q_tokens)
        if (
            union_idf_cov is not None
            and max_single_idf_cov is not None
            and union_idf_cov < MIN_CORPUS_IDF_COVERAGE
            and (guard_max_dense is None or guard_max_dense < HIGH_SEMANTIC_OVERRIDE_SCORE)
        ):
            return AbstentionDecision(
                abstained=True,
                reason=REASON_OOC_INSUFFICIENT_IDF,
                content_token_count=len(q_tokens),
                matched_content_tokens=union_matched,
                max_dense_score=guard_max_dense,
                corpus_covered=False,
                evidence_sufficient=False,
                coverage_class="OUT_OF_COVERAGE",
                max_single_hit_idf_coverage=max_single_idf_cov,
                union_idf_coverage=union_idf_cov,
            )
        if (
            max_single_idf_cov is not None
            and union_idf_cov is not None
            and union_idf_cov >= MIN_CORPUS_IDF_COVERAGE
            and max_single_idf_cov < MIN_CORPUS_IDF_COVERAGE
        ):
            return AbstentionDecision(
                abstained=True,
                reason=REASON_INSUFFICIENT_PARTIAL,
                content_token_count=len(q_tokens),
                matched_content_tokens=union_matched,
                max_dense_score=guard_max_dense,
                corpus_covered=True,
                evidence_sufficient=False,
                coverage_class="PARTIAL_COVERAGE",
                max_single_hit_idf_coverage=max_single_idf_cov,
                union_idf_coverage=union_idf_cov,
            )
        if (
            single_token_ratio < MIN_SINGLE_HIT_TOKEN_RATIO
            and (guard_max_dense is None or guard_max_dense < HIGH_SEMANTIC_OVERRIDE_SCORE)
        ):
            return AbstentionDecision(
                abstained=True,
                reason=REASON_INSUFFICIENT_PARTIAL,
                content_token_count=len(q_tokens),
                matched_content_tokens=union_matched,
                max_dense_score=guard_max_dense,
                corpus_covered=True,
                evidence_sufficient=False,
                coverage_class="PARTIAL_COVERAGE",
                max_single_hit_idf_coverage=max_single_idf_cov,
                union_idf_coverage=union_idf_cov,
            )

    if (
        not dense_available
        and guard_max_dense is not None
        and guard_max_dense < MIN_GROUNDED_DENSE_SCORE
    ):
        return AbstentionDecision(
            abstained=True,
            reason=REASON_OOC_LOW_DENSE,
            content_token_count=len(q_tokens),
            matched_content_tokens=union_matched,
            max_dense_score=guard_max_dense,
            corpus_covered=False,
            evidence_sufficient=False,
            coverage_class="OUT_OF_COVERAGE",
            max_single_hit_idf_coverage=max_single_idf_cov,
            union_idf_coverage=union_idf_cov,
        )

    return AbstentionDecision(
        abstained=False,
        reason=None,
        content_token_count=len(q_tokens),
        matched_content_tokens=union_matched,
        max_dense_score=guard_max_dense,
        corpus_covered=True,
        evidence_sufficient=True,
        coverage_class="SUFFICIENT",
        max_single_hit_idf_coverage=max_single_idf_cov,
        union_idf_coverage=union_idf_cov,
    )
