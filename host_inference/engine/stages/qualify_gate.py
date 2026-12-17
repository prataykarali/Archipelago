"""Stage I6 & I7: Deterministic 8-Gate Evidence Qualification & Scoped Sufficiency."""

from __future__ import annotations

import re
from typing import Any

from ..envelope import (
    SUFFICIENCY_AMBIGUOUS,
    SUFFICIENCY_CONFLICTED,
    SUFFICIENCY_INSUFFICIENT,
    SUFFICIENCY_PARTIAL,
    SUFFICIENCY_RETRIEVAL_ERROR,
    SUFFICIENCY_SUFFICIENT,
    SUFFICIENCY_UNVERIFIABLE,
    QualifiedEvidenceItem,
    QueryPlan,
    RetrievalOutcome,
    SufficiencyAssessment,
)
from ..evidence_selection import (
    _dedup_key as evidence_dedup_key,
    _distinctive_tokens,
    domains_compatible,
    infer_doc_domains,
)
from ..math_guard import _CLAIM_SCAFFOLD_TOKENS
from ..runtime_manifest import RuntimeManifest, load_runtime_manifest
from ..text import tokens

# Versioned threshold registry: the single explicit source for the Gate-4 score
# floor and the Gate-8 per-source cap. Values are unchanged from the pre-audit
# release; bump ``THRESHOLD_VERSION`` whenever a value changes.
THRESHOLD_VERSION = "qualify-gate-thresholds-v1"

THRESHOLDS: dict[str, float] = {
    "default_score_floor": 6.0,
    "max_citations_per_source": 2,
}

DEFAULT_SCORE_FLOOR = THRESHOLDS["default_score_floor"]
MAX_CITATIONS_PER_SOURCE = THRESHOLDS["max_citations_per_source"]
_NEGATION_CONFLICT_RE = re.compile(r"\b(?:never|not|cannot|impossible|contradicts?|does not)\b", re.I)
_COMPLEXITY_RE = re.compile(r"O\(([^)]+)\)")


def _pool_token_frequencies(candidates: list[dict[str, Any]]) -> dict[str, int]:
    """Document frequency per token across the retrieval candidate pool (F-D2)."""
    freq: dict[str, int] = {}
    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        text = str(cand.get("text_passage") or cand.get("passage") or cand.get("text") or "")
        for tok in set(tokens(text)):
            freq[tok] = freq.get(tok, 0) + 1
    return freq


def _query_anchor_token(plan: QueryPlan, pool_freq: dict[str, int]) -> str:
    """Rarest pool-attested distinctive token of the query (F-D2).

    Rarity is measured against the candidate pool: only tokens contained in at
    least one candidate are eligible (a token absent from the whole pool
    carries no discriminating signal — fail-open there); ties break to the
    shortest token, then alphabetically. Returns ``""`` when no distinctive
    query token is attested, which disables the anchor check.
    """
    source = plan.distinctive_tokens or sorted(_distinctive_tokens(plan.raw_query))
    eligible = [t for t in dict.fromkeys(source) if pool_freq.get(t, 0) > 0]
    if not eligible:
        return ""
    return min(eligible, key=lambda t: (pool_freq[t], len(t), t))


def _has_modifier_head_alignment(
    plan: QueryPlan,
    cand: dict[str, Any],
    pool_freq: dict[str, int] | None = None,
) -> bool:
    """Enforce modifier+head co-presence within the candidate passage text (F-D2).

    The pair must co-occur in the PASSAGE itself — a shared doc title or
    section label no longer satisfies the gate. Additionally the query's most
    distinctive token (see :func:`_query_anchor_token`) must appear in the
    passage text, so a passage sharing only generic vocabulary with the query
    cannot qualify.
    """
    if not plan.modifier_head_pairs:
        return True
    passage = str(cand.get("text_passage") or cand.get("passage") or cand.get("text") or "").lower()
    tok_set = set(tokens(passage))
    pair_aligned = False
    for mod, head in plan.modifier_head_pairs:
        if f"{mod} {head}" in passage:
            pair_aligned = True
            break
        if mod in tok_set and head in tok_set:
            pair_aligned = True
            break
        # Handle singular/plural stems (e.g. indexes vs index)
        if mod in tok_set and any(t.startswith(head[:5]) for t in tok_set if len(head) >= 5):
            pair_aligned = True
            break
    if not pair_aligned:
        return False
    anchor = _query_anchor_token(plan, pool_freq or {})
    if anchor and anchor not in tok_set and not (
        len(anchor) >= 5 and any(t.startswith(anchor[:5]) for t in tok_set)
    ):
        return False
    return True


def qualify_candidates(
    plan: QueryPlan,
    retrieval_outcome: RetrievalOutcome,
    *,
    manifest: RuntimeManifest | None = None,
    allow_dev_staged: bool = True,
    score_floor: float = DEFAULT_SCORE_FLOOR,
    max_items: int = 5,
) -> list[QualifiedEvidenceItem]:
    """Run all 8 deterministic evidence qualification gates (Stage I6)."""
    if not retrieval_outcome.ok or not retrieval_outcome.candidates:
        return []
    mf = manifest or load_runtime_manifest()
    qualified: list[QualifiedEvidenceItem] = []
    seen_keys: set[tuple[str, str]] = set()
    per_source_counts: dict[str, int] = {}
    q_domains = set(plan.domains)
    # F-D2: rarity reference for the G3 anchor check, computed once over the
    # whole candidate pool before any gate drops entries.
    pool_freq = _pool_token_frequencies(retrieval_outcome.candidates)

    for idx, cand in enumerate(retrieval_outcome.candidates, start=1):
        notes: list[str] = []
        # Gate 1: Provenance identity
        doc_id = str(cand.get("doc_id") or "").strip()
        source_id = str(cand.get("source_id") or doc_id).strip()
        passage_id = str(cand.get("chunk_id") or cand.get("passage_id") or "").strip()
        doc_title = str(cand.get("doc_title") or cand.get("source_title") or "").strip()
        text = str(cand.get("text_passage") or cand.get("passage") or cand.get("text") or "").strip()
        if not doc_id or not source_id or not doc_title or not text:
            continue
        notes.append("G1:identity_ok")

        # Gate 2: Rights & tier gate
        if cand.get("quarantined") or cand.get("suppressed") or cand.get("withdrawn"):
            continue
        if cand.get("is_pearson") or str(cand.get("source_category") or "") == "pearson_catalogue_only":
            continue
        tier = str(cand.get("corpus_tier") or "LEGACY_ACTIVE_V4")
        if tier.startswith("V5") and not (mf.allow_v5_serving or (allow_dev_staged and "DEV_STAGED" in tier)):
            continue
        notes.append(f"G2:tier_{tier}")

        # Gate 3: Modifier-head lexical alignment (within the passage text)
        if not _has_modifier_head_alignment(plan, cand, pool_freq):
            notes.append("G3:passage_pair_or_anchor_mismatch")
            continue
        notes.append("G3:modifier_head_ok")

        # Gate 4: Score floor (fail-closed — an unscorable or zero-score
        # candidate never qualifies; the gate note records why it was dropped).
        raw_score = cand.get("retrieval_score")
        if raw_score is None or not isinstance(raw_score, (int, float)):
            notes.append("G4:missing_score_fail_closed")
            continue
        score = float(raw_score)
        if score <= 0.0 or score < score_floor:
            notes.append("G4:score_below_floor")
            continue
        notes.append("G4:score_ok")

        # Gate 5: Offset / span integrity
        start_c = cand.get("start_char")
        end_c = cand.get("end_char")
        if (start_c is not None or end_c is not None) and not (
            isinstance(start_c, int)
            and isinstance(end_c, int)
            and not isinstance(start_c, bool)
            and not isinstance(end_c, bool)
            and 0 <= start_c < end_c
        ):
            continue
        page_num = cand.get("page_number")
        page_int = int(page_num) if isinstance(page_num, int) and not isinstance(page_num, bool) and page_num > 0 else None
        notes.append("G5:span_ok")

        # Gate 6: External URL pinned-revision safety (reject /blob/main/)
        ext_url = str(cand.get("external_url") or cand.get("hf_dataset_url") or "").strip()
        url = str(cand.get("url") or cand.get("reader_url") or "").strip()
        if "/blob/main/" in ext_url or "/blob/main/" in url:
            continue
        notes.append("G6:link_ok")

        # Gate 7: Domain compatibility
        dom_str = str(cand.get("domain") or "").strip()
        cand_domains = infer_doc_domains(doc_id, str(cand.get("concept_id") or ""), text, explicit_domain=dom_str)
        if q_domains and cand_domains and not domains_compatible(q_domains, cand_domains):
            continue
        notes.append("G7:domain_ok")

        # Gate 8: Deduplication & per-source cap
        # Reuse the evidence_selection canonical key — (doc_id, chunk_id) with a
        # full-text-hash fallback — so both stages agree and distinct chunks on
        # the same page are never conflated by a text-prefix key.
        dedup_key = evidence_dedup_key({
            "doc_id": doc_id,
            "chunk_id": passage_id,
            "text_passage": text,
            "page_number": page_int,
        })
        if dedup_key in seen_keys:
            continue
        if per_source_counts.get(source_id, 0) >= MAX_CITATIONS_PER_SOURCE:
            continue
        seen_keys.add(dedup_key)
        per_source_counts[source_id] = per_source_counts.get(source_id, 0) + 1
        notes.append("G8:dedup_ok")

        qualified.append(
            QualifiedEvidenceItem(
                evidence_id=f"S{len(qualified) + 1}" if idx >= 1 else "S1",
                source_id=source_id,
                doc_id=doc_id,
                doc_title=doc_title,
                passage_id=passage_id or f"{doc_id}::p{page_int or 1}",
                page_number=page_int,
                start_char=start_c,
                end_char=end_c,
                url=url,
                external_url=ext_url,
                corpus_tier=tier,
                domain=dom_str or next(iter(sorted(cand_domains)), ""),
                retrieval_score=round(score, 4),
                text=text,
                gate_notes=notes,
            )
        )
        if len(qualified) >= max_items:
            break
    return qualified


def detect_scoped_conflicts(items: list[QualifiedEvidenceItem]) -> list[dict[str, Any]]:
    """Detect conflicts strictly across retrieved qualified items (never global corpus)."""
    if len(items) < 2:
        return []
    conflicts: list[dict[str, Any]] = []
    # Check distinct asymptotic complexity claims over shared key term or direct negation polarity.
    complexities: dict[str, set[str]] = {}
    for item in items:
        for match in _COMPLEXITY_RE.findall(item.text):
            complexities.setdefault(match.strip().lower(), set()).add(item.evidence_id)
    if len(complexities) >= 2 and any("worst" in item.text.lower() for item in items):
        distinct = sorted(complexities.keys())[:2]
        if any("always" in it.text.lower() or "never" in it.text.lower() for it in items):
            conflicts.append({"type": "complexity_tension", "bounds": distinct})

    shared_tokens = {plan_tok for plan_tok in tokens(items[0].text) if len(plan_tok) >= 5}
    for other in items[1:]:
        overlap = shared_tokens & set(tokens(other.text))
        if len(overlap) >= 3:
            has_neg_0 = bool(_NEGATION_CONFLICT_RE.search(items[0].text))
            has_neg_1 = bool(_NEGATION_CONFLICT_RE.search(other.text))
            if has_neg_0 != has_neg_1:
                conflicts.append({
                    "type": "polarity_tension",
                    "evidence_ids": [items[0].evidence_id, other.evidence_id],
                    "shared_terms": sorted(overlap)[:5],
                })
    return conflicts


def assess_sufficiency(
    plan: QueryPlan,
    retrieval_outcome: RetrievalOutcome,
    qualified_items: list[QualifiedEvidenceItem],
    *,
    manifest: RuntimeManifest | None = None,
    candidate_graph_hops: int = 0,
    ambiguous_query: bool = False,
) -> SufficiencyAssessment:
    """Assess evidence sufficiency without upgrading or hiding partial/unverified states (Stage I7)."""
    mf = manifest or load_runtime_manifest()
    verified_hops = candidate_graph_hops if mf.allow_verified_graph_hops else 0

    if not retrieval_outcome.ok:
        return SufficiencyAssessment(
            state=SUFFICIENCY_RETRIEVAL_ERROR,
            verified_hops=verified_hops,
            candidate_graph_hops=candidate_graph_hops,
            reason=retrieval_outcome.error_detail or "Retrieval backend failed.",
        )

    if ambiguous_query:
        return SufficiencyAssessment(
            state=SUFFICIENCY_AMBIGUOUS,
            verified_hops=verified_hops,
            candidate_graph_hops=candidate_graph_hops,
            reason="Query is underspecified or ambiguous across multiple scholarly topics.",
        )

    if plan.intent_hint == "prerequisite" and verified_hops == 0 and not qualified_items:
        return SufficiencyAssessment(
            state=SUFFICIENCY_UNVERIFIABLE,
            verified_hops=0,
            candidate_graph_hops=candidate_graph_hops,
            reason="Prerequisite graph topology unavailable (v5_accepted_semantic_edges=0).",
        )

    if not qualified_items:
        return SufficiencyAssessment(
            state=SUFFICIENCY_INSUFFICIENT,
            missing_sub_claims=list(plan.sub_claims),
            verified_hops=verified_hops,
            candidate_graph_hops=candidate_graph_hops,
            reason="Zero candidate passages passed all 8 qualification gates.",
        )

    conflicts = detect_scoped_conflicts(qualified_items)
    if conflicts:
        return SufficiencyAssessment(
            state=SUFFICIENCY_CONFLICTED,
            covered_sub_claims=list(plan.sub_claims),
            conflicts_detected=conflicts,
            verified_hops=verified_hops,
            candidate_graph_hops=candidate_graph_hops,
            reason="Retrieved qualified passages contain conflicting assertions.",
        )

    if plan.intent_hint == "prerequisite" and verified_hops == 0:
        return SufficiencyAssessment(
            state=SUFFICIENCY_UNVERIFIABLE,
            covered_sub_claims=[],
            missing_sub_claims=list(plan.sub_claims),
            verified_hops=0,
            candidate_graph_hops=candidate_graph_hops,
            reason="Directed prerequisite ordering is unverified (0 accepted V5 graph edges).",
        )

    # F-D3: per-passage coverage — a sub-claim counts as covered only when a
    # SINGLE qualified passage covers its content tokens; coverage scattered
    # across passages never upgrades a sub-claim to covered (it can still
    # surface as PARTIAL through the ladder below).
    passage_tok_sets = [set(tokens(item.text)) for item in qualified_items]

    covered: list[str] = []
    missing: list[str] = []
    for sub in (plan.sub_claims or [plan.raw_query]):
        sub_toks = [
            t
            for t in tokens(sub)
            if len(t) >= 4 and t not in _CLAIM_SCAFFOLD_TOKENS
        ]
        if not sub_toks:
            covered.append(sub)
            continue
        threshold = max(1, (len(sub_toks) + 1) // 2)
        best_single_passage_hits = max(
            (sum(1 for t in sub_toks if t in ptoks) for ptoks in passage_tok_sets),
            default=0,
        )
        if best_single_passage_hits >= threshold:
            covered.append(sub)
        else:
            missing.append(sub)

    if missing and covered:
        return SufficiencyAssessment(
            state=SUFFICIENCY_PARTIAL,
            covered_sub_claims=covered,
            missing_sub_claims=missing,
            verified_hops=verified_hops,
            candidate_graph_hops=candidate_graph_hops,
            reason="Qualified evidence supports some sub-claims but lacks evidence for others.",
        )

    if missing and not covered:
        return SufficiencyAssessment(
            state=SUFFICIENCY_INSUFFICIENT,
            covered_sub_claims=[],
            missing_sub_claims=missing,
            verified_hops=verified_hops,
            candidate_graph_hops=candidate_graph_hops,
            reason="Retrieved evidence does not adequately cover the query sub-claims.",
        )

    return SufficiencyAssessment(
        state=SUFFICIENCY_SUFFICIENT,
        covered_sub_claims=covered,
        missing_sub_claims=[],
        verified_hops=verified_hops,
        candidate_graph_hops=candidate_graph_hops,
        reason="Qualified passages sufficiently ground all decomposed sub-claims.",
    )


__all__ = ["assess_sufficiency", "detect_scoped_conflicts", "qualify_candidates"]
