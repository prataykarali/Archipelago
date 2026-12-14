"""Stage I1: Deterministic Query Interpretation and Planning."""

from __future__ import annotations

from collections.abc import Iterable
import re

from ..envelope import QueryPlan
from ..evidence_selection import _distinctive_tokens, infer_text_domains
from ..text import tokens

_STOPWORDS = frozenset({
    "what", "why", "how", "when", "where", "who", "which", "whom", "whose",
    "is", "are", "was", "were", "be", "been", "being", "do", "does", "did",
    "can", "could", "should", "would", "will", "shall", "may", "might", "must",
    "the", "a", "an", "of", "in", "on", "to", "for", "with", "by", "from", "at",
    "and", "or", "but", "vs", "versus", "between", "about", "explain", "describe",
    "compare", "define", "give", "tell", "me", "differ", "different", "difference",
})

_CONJUNCTION_SPLIT_RE = re.compile(r"\b(?:and how|and why|and what|versus|vs\.?|compared to)\b|[?;]", re.I)
_COMPARE_RE = re.compile(r"\b(?:compare|comparison|difference|differ|versus|vs\.?|trade-?off)\b", re.I)
_PREREQ_RE = re.compile(r"\b(?:before|prerequisite|depend(?:s|ency)?|learn first|order|roadmap)\b", re.I)
_MULTI_HOP_RE = re.compile(r"\b(?:multi-?hop|why does|chain|step-by-step|through what|via)\b", re.I)


def extract_modifier_head_pairs(query: str) -> list[tuple[str, str]]:
    """Extract adjacent distinctive bigrams (modifier, head) preserving compound technical terms.

    For example, ``"one-dimensional learned indexes"`` yields ``("learned", "indexes")``
    so generic headwords like ``"indexes"`` cannot match unrelated SQLite index text alone.
    """
    raw_words = re.findall(r"[a-z0-9]{2,}", (query or "").lower())
    filtered = [w for w in raw_words if w not in _STOPWORDS]
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for idx in range(len(filtered) - 1):
        pair = (filtered[idx], filtered[idx + 1])
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)
    return pairs


def split_sub_claims(query: str) -> list[str]:
    """Split multi-part questions into testable sub-claims for PARTIAL tracking."""
    parts = [part.strip(" ,.") for part in _CONJUNCTION_SPLIT_RE.split(query or "") if part and part.strip(" ,.")]
    if not parts:
        cleaned = (query or "").strip()
        return [cleaned] if cleaned else []
    return parts[:4]


def interpret_and_plan(
    query: str,
    *,
    concept_id: str = "",
    concept_label: str = "",
    explicit_domains: Iterable[str] | None = None,
) -> QueryPlan:
    """Produce a deterministic ``QueryPlan`` before any retrieval or LLM call."""
    raw = (query or "").strip()
    norm = re.sub(r"\s+", " ", raw.lower()).strip()
    toks = list(dict.fromkeys(tokens(f"{raw} {concept_label}".strip())))
    distinctive = sorted(_distinctive_tokens(f"{raw} {concept_id.replace('_', ' ')} {concept_label}"))
    mh_pairs = extract_modifier_head_pairs(raw)
    sub_claims = split_sub_claims(raw)

    inferred_domains = sorted(infer_text_domains(f"{raw} {concept_id.replace('_', ' ')} {concept_label}"))
    if explicit_domains:
        for dom in explicit_domains:
            d_clean = str(dom or "").strip()
            if d_clean and d_clean not in inferred_domains:
                inferred_domains.append(d_clean)

    requires_multi_hop = bool(_MULTI_HOP_RE.search(raw)) or len(sub_claims) >= 2
    if _PREREQ_RE.search(raw):
        intent_hint = "prerequisite"
    elif _COMPARE_RE.search(raw):
        intent_hint = "comparative"
    elif requires_multi_hop:
        intent_hint = "multi_hop"
    else:
        intent_hint = "explanatory" if norm.startswith(("how ", "why ")) else "factual"

    return QueryPlan(
        raw_query=raw,
        normalized_query=norm,
        tokens=toks,
        distinctive_tokens=distinctive,
        modifier_head_pairs=mh_pairs,
        sub_claims=sub_claims,
        domains=inferred_domains,
        intent_hint=intent_hint,
        requires_multi_hop=requires_multi_hop,
    )


__all__ = ["extract_modifier_head_pairs", "interpret_and_plan", "split_sub_claims"]
