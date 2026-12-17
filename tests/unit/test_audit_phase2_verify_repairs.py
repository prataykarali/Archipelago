"""Regression tests for the phase-2 audit repairs F-D1, F-D2, F-D3, F-D5, F-D6, F-D8.

Covers:
- F-D1 [query-alignment gate]: ``math_guard.check_query_alignment`` verdicts on
  aligned / partial / unaligned drafts, fail-closed with >= 2 distinctive tokens.
- F-D2 [proposition-level qualification]: G3 requires modifier+head co-occurrence
  within the passage text (not doc_title/section blob) and the query's most
  distinctive token in the passage.
- F-D3 [per-passage sufficiency]: sub-claim coverage must come from a SINGLE
  qualified passage; scattered coverage no longer yields SUFFICIENT.
- F-D5 [bold-prefix leakage bypass]: only pure structural headers are skipped in
  the L4 audit; fabricated claims in bold-led sentences are caught again.
- F-D6 [per-sentence entailment]: sentences citing [S#] are scored against the
  cited passage only, not the union of all evidence.
- F-D8 [query-conditioned distinctiveness]: catalog candidates must match a rare
  non-generic query token; fail-open when no rarity signal exists.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from engine import evidence_selection  # noqa: E402
from engine.envelope import (  # noqa: E402
    PolicyDecision,
    QueryPlan,
    RetrievalOutcome,
    SufficiencyAssessment,
    SUFFICIENCY_PARTIAL,
    SUFFICIENCY_SUFFICIENT,
    QualifiedEvidenceItem,
)
from engine.math_guard import (  # noqa: E402
    ALIGNMENT_MIN_DISTINCTIVE_COVER,
    check_query_alignment,
)
from engine.stages.interpret_plan import extract_modifier_head_pairs  # noqa: E402
from engine.stages.qualify_gate import (  # noqa: E402
    _has_modifier_head_alignment,
    _pool_token_frequencies,
    assess_sufficiency,
    qualify_candidates,
)
from engine.stages.verify_audit import (  # noqa: E402
    _compute_lexical_entailment_proxy,
    verify_response,
)

pytestmark = pytest.mark.unit


def _qitem(eid: str, text: str, doc_id: str = "docs/example.pdf") -> QualifiedEvidenceItem:
    return QualifiedEvidenceItem(
        evidence_id=eid,
        source_id=f"src_{eid}",
        doc_id=doc_id,
        doc_title="Example Source",
        passage_id=f"{eid}_passage",
        page_number=1,
        start_char=0,
        end_char=len(text),
        url="",
        external_url="",
        corpus_tier="LEGACY_ACTIVE_V4",
        domain="Operating Systems",
        retrieval_score=9.0,
        text=text,
    )


def _cand(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "doc_id": "docs/example.pdf",
        "source_id": "src_example",
        "doc_title": "Example Source",
        "chunk_id": "p_1",
        "page_number": 1,
        "text_passage": "",
        "retrieval_score": 9.0,
        "domain": "Operating Systems",
    }
    base.update(overrides)
    return base


# ── F-D1: query-alignment gate ───────────────────────────────────────────────


def test_d1_aligned_draft_covers_all_distinctive_tokens() -> None:
    query = "How does address translation use the TLB?"
    verdict = check_query_alignment(
        query, "The TLB caches translations so address translation stays fast [S1]."
    )
    assert ALIGNMENT_MIN_DISTINCTIVE_COVER == 1.0
    assert verdict["status"] == "ALIGNED"
    assert verdict["missing_tokens"] == []


def test_d1_partial_draft_covers_only_some_distinctive_tokens() -> None:
    verdict = check_query_alignment(
        "How do learned indexes replace B-tree structures?",
        "Learned indexes replace conventional B-trees.",
    )
    assert verdict["status"] == "PARTIAL"
    assert "tree" in verdict["missing_tokens"]


def test_d1_unaligned_draft_fails_closed() -> None:
    verdict = check_query_alignment(
        "How does address translation use the TLB?",
        "Paging divides memory into fixed-size frames.",
    )
    assert verdict["status"] == "UNALIGNED"
    assert set(verdict["missing_tokens"]) == {"address", "translation", "tlb"}


def test_d1_query_without_distinctive_tokens_is_aligned() -> None:
    assert check_query_alignment("explain", "Anything at all.")["status"] == "ALIGNED"


# ── F-D2: proposition-level qualification (G3) ───────────────────────────────

_TLB_PASSAGE = (
    "The translation lookaside buffer (TLB) caches recent virtual-to-physical "
    "address translations so the MMU can translate virtual addresses without "
    "walking the page table on every access."
)
_VADDR_SPACE_PASSAGE = (
    "The virtual address space of each process is divided into fixed-size pages "
    "managed by the kernel."
)
_ALLOCATOR_PASSAGE = (
    "The free-list allocator carves large blocks into smaller chunks and "
    "coalesces neighbouring free chunks when memory is released."
)


def _tlb_plan() -> QueryPlan:
    query = "How does the TLB handle a virtual address during translation?"
    return QueryPlan(
        raw_query=query,
        normalized_query=query.lower(),
        modifier_head_pairs=extract_modifier_head_pairs(query),
    )


def test_d2_pair_cooccurring_only_in_title_blob_fails_g3() -> None:
    """Old code accepted doc_title+section blobs; the pair must live in the passage."""
    plan = _tlb_plan()
    cand = _cand(
        doc_id="docs/allocator.pdf",
        doc_title="Virtual Address Translation and the TLB",
        chunk_id="p_alloc",
        text_passage=_ALLOCATOR_PASSAGE,
    )
    pool_freq = _pool_token_frequencies([cand])
    assert _has_modifier_head_alignment(plan, cand, pool_freq) is False


def test_d2_passage_pair_but_missing_anchor_token_fails_g3() -> None:
    """A passage sharing the modifier+head pair but not the query's rarest token fails."""
    plan = _tlb_plan()
    tlb_cand = _cand(doc_id="docs/tlb.pdf", chunk_id="p_tlb", text_passage=_TLB_PASSAGE)
    vaddr_cand = _cand(
        doc_id="docs/vaddr.pdf", chunk_id="p_vaddr", text_passage=_VADDR_SPACE_PASSAGE
    )
    pool_freq = _pool_token_frequencies([tlb_cand, vaddr_cand])
    # Anchor = rarest pool-attested distinctive query token ("tlb").
    assert _has_modifier_head_alignment(plan, tlb_cand, pool_freq) is True
    assert _has_modifier_head_alignment(plan, vaddr_cand, pool_freq) is False


def test_d2_tlb_question_rejects_page_allocation_passage() -> None:
    """TLB-style case: an address-translation question must not qualify a
    page-allocation passage."""
    plan = _tlb_plan()
    outcome = RetrievalOutcome(
        ok=True,
        retrieval_method="bm25_lexical",
        candidates=[
            _cand(doc_id="docs/tlb.pdf", chunk_id="p_tlb", text_passage=_TLB_PASSAGE),
            _cand(
                doc_id="docs/allocator.pdf",
                chunk_id="p_alloc",
                text_passage=_ALLOCATOR_PASSAGE,
            ),
        ],
    )
    qualified = qualify_candidates(plan, outcome)
    assert [item.doc_id for item in qualified] == ["docs/tlb.pdf"]
    assert "G3:modifier_head_ok" in qualified[0].gate_notes


# ── F-D3: per-passage sub-claim coverage ─────────────────────────────────────


def test_d3_scattered_coverage_no_longer_sufficient_for_sub_claim() -> None:
    plan = QueryPlan(
        raw_query="turbo codes and trellis sequences",
        normalized_query="turbo codes and trellis sequences",
        sub_claims=[
            "turbo codes rely on iterative decoders",
            "turbo decoders process trellis sequences",
        ],
    )
    items = [
        _qitem("S1", "Turbo codes rely on iterative decoders exchanging soft likelihoods."),
        _qitem("S2", "Trellis diagrams describe convolutional encoding of bit sequences."),
    ]
    outcome = RetrievalOutcome(ok=True, retrieval_method="bm25_lexical", candidates=[])
    assessment = assess_sufficiency(plan, outcome, items)
    covered_claim, scattered_claim = plan.sub_claims
    # The scattered sub-claim's tokens are only covered by the UNION of S1+S2;
    # no single passage covers half of its content tokens.
    assert assessment.state == SUFFICIENCY_PARTIAL
    assert covered_claim in assessment.covered_sub_claims
    assert scattered_claim in assessment.missing_sub_claims
    assert scattered_claim not in assessment.covered_sub_claims


def test_d3_single_passage_coverage_still_sufficient() -> None:
    plan = QueryPlan(
        raw_query="turbo codes",
        normalized_query="turbo codes",
        sub_claims=["turbo codes rely on iterative decoders"],
    )
    items = [
        _qitem("S1", "Turbo codes rely on iterative decoders exchanging soft likelihoods."),
        _qitem("S2", "Unrelated filler sentence about storage engines and durability."),
    ]
    outcome = RetrievalOutcome(ok=True, retrieval_method="bm25_lexical", candidates=[])
    assessment = assess_sufficiency(plan, outcome, items)
    assert assessment.state == SUFFICIENCY_SUFFICIENT
    assert plan.sub_claims[0] in assessment.covered_sub_claims


# ── F-D5 / F-D6: verify_audit L4 / L3 ────────────────────────────────────────

_S1_PASSAGE = (
    "The translation lookaside buffer caches recent virtual to physical "
    "address translations."
)
_S3_PASSAGE = (
    "Dijkstra's algorithm computes shortest paths when all edge weights are "
    "non-negative."
)


def _verify_fixture(items: list[QualifiedEvidenceItem]):
    plan = QueryPlan(raw_query="grounded answer", normalized_query="grounded answer")
    assessment = SufficiencyAssessment(state=SUFFICIENCY_SUFFICIENT)
    decision = PolicyDecision(
        response_mode="grounded",
        template_id="T1",
        is_operational=False,
        allow_generation=True,
    )
    return plan, assessment, decision, items


def test_d5_fabricated_claim_in_bold_sentence_is_audited() -> None:
    items = [_qitem("S1", _S1_PASSAGE)]
    plan, assessment, decision, items = _verify_fixture(items)
    draft = (
        "The TLB caches recent virtual to physical address translations [S1]. "
        "**Quantum chromodynamics proves holographic entropy bounds**"
    )
    _text, report = verify_response(draft, plan, assessment, decision, items)
    assert any("chromodynamics" in claim for claim in report.unsupported_claims)
    assert "L4:parametric_leakage_detected" in report.downgrade_reasons
    assert report.final_state == SUFFICIENCY_PARTIAL


def test_d5_bold_sentence_with_punctuation_is_audited() -> None:
    items = [_qitem("S1", _S1_PASSAGE)]
    plan, assessment, decision, items = _verify_fixture(items)
    draft = (
        "The TLB caches recent virtual to physical address translations [S1]. "
        "**Quantum chromodynamics proves holographic entropy bounds.**"
    )
    _text, report = verify_response(draft, plan, assessment, decision, items)
    assert any("chromodynamics" in claim for claim in report.unsupported_claims)
    assert report.final_state == SUFFICIENCY_PARTIAL


def test_d5_pure_structural_header_is_still_skipped() -> None:
    items = [_qitem("S1", _S1_PASSAGE)]
    plan, assessment, decision, items = _verify_fixture(items)
    draft = (
        "The TLB caches recent virtual to physical address translations [S1]. "
        "## Auxiliary Hypervelocity Compensation Framework"
    )
    _text, report = verify_response(draft, plan, assessment, decision, items)
    assert report.unsupported_claims == []
    assert report.passed is True
    assert report.final_state == SUFFICIENCY_SUFFICIENT


def test_d6_cited_sentence_scored_against_cited_passage_only() -> None:
    items = [_qitem("S1", _S1_PASSAGE), _qitem("S3", _S3_PASSAGE)]
    # The [S3] sentence borrows TLB vocabulary that only exists in S1's
    # passage; per-sentence scoring must NOT credit it via the union.
    draft = (
        "TLB caches translations [S1]. "
        "Dijkstra caches virtual address mappings inside hardware lookaside registers [S3]. "
        "Decoherence corrupts superconducting qubit registers."
    )
    score = _compute_lexical_entailment_proxy(draft, items)
    # Cited sentences: 2/2 against S1 and 1/9 against S3; the uncited sentence
    # falls back to the union (0/5).
    assert score == pytest.approx(3 / 16)
    # The old union-based proxy credited the [S3] sentence with S1's tokens.
    plan, assessment, decision, items = _verify_fixture(items)
    _text, report = verify_response(draft, plan, assessment, decision, items)
    assert report.lexical_entailment_score < 0.25
    assert any(r.startswith("L3:low_lexical_entailment_proxy") for r in report.downgrade_reasons)


# ── F-D8: query-conditioned distinctiveness in catalog selection ┐


def _d8_catalog() -> list[dict[str, Any]]:
    texts = [
        ("db/btree.pdf", "B-tree indexes keep sorted keys for fast database range scans."),
        ("db/hash.pdf", "Hash indexes map keys to buckets using a hash function."),
        ("db/lsm.pdf", "LSM trees batch writes into sorted runs for storage engines."),
        ("db/join.pdf", "Join algorithms choose nested loop or hash join plans."),
        ("db/txn.pdf", "Transactions commit through write ahead logging for durability."),
        ("db/lock.pdf", "Lock managers grant shared and exclusive locks on rows."),
        ("db/stats.pdf", "Query optimizers estimate selectivity from table statistics."),
        ("db/anneal.pdf", "Quantum annealing minimizes an objective by tunneling barriers."),
    ]

    class _Catalog:
        passages = [
            {
                "doc_id": doc,
                "text": text,
                "section_title": "Body",
                "structural_class": "BODY",
            }
            for doc, text in texts
        ]

    return _Catalog()


def test_d8_candidate_without_rare_query_token_fails() -> None:
    evidence_selection._CATALOG_FREQ_CACHE.clear()
    catalog = _d8_catalog()
    query = "How does quantum annealing minimize an objective function?"
    recs = evidence_selection.select_catalog_passages(catalog, query)
    assert [rec["doc_id"] for rec in recs] == ["db/anneal.pdf"]


def test_d8_fail_open_when_no_query_token_is_rare() -> None:
    passages = [{"doc_id": f"d{i}", "text": "memory hierarchies cache data"} for i in range(4)]
    # "memory" appears in every passage (not rare), "zebra" in none (no signal):
    # the rarity heuristic offers nothing and must fall back to the old rule.
    assert (
        evidence_selection._query_conditioned_distinctive_tokens(
            {"memory", "zebra"}, passages
        )
        == set()
    )


def test_d8_catalog_frequency_cache_reuses_counts() -> None:
    evidence_selection._CATALOG_FREQ_CACHE.clear()
    passages = [{"doc_id": "d1", "text": "alpha beta alpha"}, {"doc_id": "d2", "text": "beta gamma"}]
    freq = evidence_selection._catalog_token_frequencies(passages)
    assert freq["alpha"] == 1 and freq["beta"] == 2 and freq["gamma"] == 1
    assert evidence_selection._catalog_token_frequencies(passages) is freq
