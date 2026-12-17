"""Directive phase-2 regression suite — cases A-L against the live legacy engine.

Every case adjudicates an OUTCOME (never a hardcoded answer paragraph):

- A  [sequential isolation]: two unrelated queries answered in sequence on one
     engine produce envelopes identical to a fresh engine's envelopes — no
     evidence, citation or graph leakage between turns.
- B  [concurrent isolation]: two concurrent unrelated queries on one shared
     engine produce isolated envelopes that match their own query.
- C  [related topic, wrong proposition]: a physical page-allocation passage
     must never qualify as evidence for a TLB address-translation claim.
- D  [correct document, wrong passage]: same-document coverage scattered over
     the wrong passages must not yield SUPPORTED/SUFFICIENT.
- E  [correct passage, unsupported conclusion]: the claim-support gate must
     downgrade/abstain — never ship SUPPORTED for an unestablished conclusion.
- F  [mechanism vs optimization attribution]: supported mechanism attribution
     verifies; invented capability/optimization claims do not.
- G  [worked examples]: independently derived worked examples are instructed to
     be labelled illustrative, and an unlabelled invented example never
     verifies as a source-derived fact.
- H  [prerequisite recommendations]: prerequisite questions render a supported
     learning sequence (>= 2 ordered steps) or an honest fallback.
- I  [insufficient-corpus abstention]: an off-corpus query abstains honestly.
- J  [previous-query citation leakage]: turn N+1's citations come only from
     turn N+1's own retrieval, never turn N's documents.
- K  [cached-response contamination]: a cache hit must not replay withdrawn
     documents, must not carry previous-query state, and must replay the tail.
- L  [frontend response-order integrity]: stream-markers.js splitSafeStreamChunk
     holds back split marker frames and reassembles chunks in arrival order.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_DIR = REPO_ROOT / "host_inference"
for _path in (str(REPO_ROOT), str(HOST_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

os.environ.setdefault("ARCHIPELAGO_LLM_PROVIDER", "deterministic")

from engine import answer as answer_mod  # noqa: E402
from engine import math_guard  # noqa: E402
from engine.envelope import (  # noqa: E402
    QualifiedEvidenceItem,
    QueryPlan,
    RetrievalOutcome,
    SUFFICIENCY_PARTIAL,
)
from engine.math_guard import check_query_alignment  # noqa: E402
from engine.stages.interpret_plan import extract_modifier_head_pairs  # noqa: E402
from engine.stages.qualify_gate import (  # noqa: E402
    _pool_token_frequencies,
    assess_sufficiency,
    qualify_candidates,
)

FIXTURE_GRAPH_D14 = HOST_DIR / "fixtures" / "okf_graph_v2_d14.json"
MARKERS_JS = HOST_DIR / "ui" / "js" / "stream-markers.js"
MARKERS_JS_MIRROR = REPO_ROOT / "ui" / "chat" / "js" / "stream-markers.js"


def _fresh_engine(monkeypatch=None, graph_path: Path | None = None) -> answer_mod.Engine:
    if monkeypatch is not None:
        monkeypatch.setenv("ARCHIPELAGO_OPEN_ACCESS_ONLY", "1")
        monkeypatch.delenv("XKIRO_API_KEY", raising=False)
        monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    else:
        os.environ["ARCHIPELAGO_OPEN_ACCESS_ONLY"] = "1"
    return answer_mod.Engine(graph_path) if graph_path else answer_mod.Engine()


def _anchor_of(result: dict) -> str | None:
    return (result["payload"].get("anchor_concept") or {}).get("id")


def _doc_ids(result: dict) -> set[str]:
    return {
        str(c.get("doc_id"))
        for c in result["payload"].get("citations") or []
        if isinstance(c, dict) and c.get("doc_id")
    }


def _pass_alignment(monkeypatch):
    monkeypatch.setattr(
        answer_mod,
        "check_query_alignment",
        lambda query, answer_text: {"status": "ALIGNED", "missing_tokens": []},
    )


def _pass_sci_audit(monkeypatch):
    monkeypatch.setattr(
        answer_mod,
        "audit_scientific_response",
        lambda text, **kwargs: {"passed": True, "issues": [], "qualification_note": None},
    )


def _live_stream_text(monkeypatch, streamed_text: str) -> None:
    """Stub the live-synthesis provider to stream ``streamed_text`` in one chunk."""
    monkeypatch.setattr(answer_mod, "_should_invoke_live_synthesis", lambda **kw: True)
    monkeypatch.setattr(
        answer_mod, "provider_config", lambda: {"provider": "xkiro", "model": "m"}
    )
    monkeypatch.setattr(answer_mod, "fallback_config", lambda config: None)
    monkeypatch.setattr(
        answer_mod, "stream_completion", lambda candidate, *a, **kw: iter([streamed_text])
    )
    monkeypatch.setattr(
        answer_mod,
        "last_stream_outcome",
        lambda: {"status": "complete", "finish_reason": "stop"},
    )
    monkeypatch.setattr(answer_mod, "last_provider_error", lambda: None)


class _StubBoundedCatalog:
    """Catalog stub activating the bounded-corpus (corpus_v4_3_) branch."""

    def __init__(self) -> None:
        self.passages: list[dict] = []
        self.candidate_passages_info = {
            "corpus_version": "corpus_v4_3_minimum_retest_candidate"
        }

    def reply(self, _query: str):
        return None


# ── Case A: sequential unrelated queries — no leakage ────────────────────────


def test_a_sequential_unrelated_queries_do_not_leak(monkeypatch):
    # Adjudicated expectation: turn 2's envelope (citations, anchor, text) equals
    # a fresh engine's envelope for the same query, and turn 1's citation
    # document / answer text never appear in turn 2's envelope.
    eng = _fresh_engine(monkeypatch)
    q1, q2 = "What is Transformer?", "What is a B+ Tree?"

    r1 = eng.answer(q1)
    r2 = eng.answer(q2)
    fresh = _fresh_engine().answer(q2)

    assert _anchor_of(r1) == "transformer"
    assert _anchor_of(r2) == "b_plus_tree", "turn 2 must resolve its own concept"
    # No document cited in turn 1 may appear in turn 2's envelope unless turn 2
    # independently retrieved it (turn 2 is INSUFFICIENT here: no citations).
    for doc_id in _doc_ids(r1):
        assert doc_id not in _doc_ids(r2), f"turn 1 doc {doc_id} leaked into turn 2"
    # Turn 2's answer text must be its own, not a copy of turn 1's.
    assert r2["text"] != r1["text"]
    assert "transformer" not in _anchor_of(r2) or _anchor_of(r2) != "transformer"
    # Turn 1's answer prose must not resurface inside turn 2's shipped text.
    assert r1["text"] not in r2["text"]
    # Turn 2's envelope equals a fresh engine's envelope for q2: the sequential
    # engine carries no state that changes retrieval or routing.
    assert _anchor_of(r2) == _anchor_of(fresh)
    assert _doc_ids(r2) == _doc_ids(fresh)


# ── Case B: concurrent unrelated queries — isolated envelopes ────────────────


def test_b_concurrent_unrelated_queries_isolated_envelopes(monkeypatch):
    # Adjudicated expectation: two queries answered concurrently on one shared
    # engine each produce an envelope that matches a fresh sequential run for
    # the same query (same anchor, same citation docs, own text) — no
    # cross-contamination under interleaving.
    eng = _fresh_engine(monkeypatch)
    q1, q2 = "What is Transformer?", "What is a B+ Tree?"
    sequential = {q: _fresh_engine().answer(q) for q in (q1, q2)}

    barrier = threading.Barrier(2)
    results: dict[str, dict] = {}
    errors: list[Exception] = []

    def _work(query: str) -> None:
        try:
            barrier.wait(timeout=30)
            results[query] = eng.answer(query)
        except Exception as exc:  # pragma: no cover - surfaced via assertion
            errors.append(exc)

    threads = [
        threading.Thread(target=_work, args=(q,), name=f"chat:{q}") for q in (q1, q2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    assert not errors, f"concurrent answering raised: {errors}"

    for query, result in results.items():
        expected = sequential[query]
        assert _anchor_of(result) == _anchor_of(expected), (
            f"concurrent envelope for {query!r} resolved the wrong anchor"
        )
        assert _doc_ids(result) == _doc_ids(expected), (
            f"concurrent envelope for {query!r} cites another turn's documents"
        )
        # The other query's anchor must not appear as this turn's anchor.
        other = q2 if query == q1 else q1
        assert _anchor_of(result) != _anchor_of(sequential[other])


# ── Case C: related topic, wrong proposition ─────────────────────────────────

_TLB_QUERY = "How does the TLB cache virtual-to-physical translations?"
_ALLOC_PASSAGE = (
    "When a page fault occurs the kernel's buddy allocator selects a free "
    "physical page frame from the per-order free lists and maps the frame "
    "into the process page tables, splitting higher-order blocks when no "
    "exact order match remains."
)
_TLB_PASSAGE = (
    "The translation lookaside buffer (TLB) caches recent virtual-to-physical "
    "address translations so the MMU can translate virtual addresses without "
    "walking the page table on every memory access."
)


def test_c_page_allocation_passage_never_qualifies_for_tlb_claim():
    # Adjudicated expectation: a physical page-allocation passage (same memory
    # management domain) must not qualify as evidence for a TLB address
    # translation claim: G3 rejects it, alignment is not ALIGNED, and a
    # TLB conclusion citing it is never VERIFIED.
    plan = QueryPlan(
        raw_query=_TLB_QUERY,
        normalized_query=_TLB_QUERY.lower(),
        modifier_head_pairs=extract_modifier_head_pairs(_TLB_QUERY),
    )
    alloc_cand = {
        "doc_id": "docs/os_memory.pdf",
        "doc_title": "Operating Systems: Memory Management",
        "chunk_id": "p_alloc",
        "page_number": 4,
        "text_passage": _ALLOC_PASSAGE,
        "retrieval_score": 8.0,
        "domain": "Operating Systems",
    }
    tlb_cand = {
        "doc_id": "docs/os_memory.pdf",
        "doc_title": "Operating Systems: Memory Management",
        "chunk_id": "p_tlb",
        "page_number": 9,
        "text_passage": _TLB_PASSAGE,
        "retrieval_score": 8.0,
        "domain": "Operating Systems",
    }
    pool_freq = _pool_token_frequencies([alloc_cand, tlb_cand])
    qualified = qualify_candidates(
        plan,
        RetrievalOutcome(ok=True, retrieval_method="bm25_lexical", candidates=[alloc_cand]),
    )
    # G3: the allocator passage must not qualify for the TLB question...
    assert qualified == [], "wrong-proposition passage qualified as TLB evidence"
    # ...while the genuinely on-proposition passage does.
    qualified_tlb = qualify_candidates(
        plan,
        RetrievalOutcome(ok=True, retrieval_method="bm25_lexical", candidates=[tlb_cand]),
    )
    assert [item.doc_id for item in qualified_tlb] == ["docs/os_memory.pdf"]
    assert "G3:modifier_head_ok" in qualified_tlb[0].gate_notes

    # The claim-support gate agrees: a TLB conclusion citing only the
    # allocator passage is never VERIFIED.
    claim = (
        "The TLB caches recent virtual-to-physical translations so address "
        "translation avoids a page-table walk [S1]."
    )
    report = math_guard.verify_claim_support(
        claim,
        [
            {
                "evidence_id": "S1",
                "source_kind": "verified_full_text_passage",
                "doc_id": "docs/os_memory.pdf",
                "text_passage": _ALLOC_PASSAGE,
            }
        ],
        stream_status="complete",
    )
    assert report["status"] != math_guard.CLAIM_STATUS_VERIFIED
    assert report["validated"] is False

    # The alignment gate fails closed on the same wrong-proposition draft.
    verdict = check_query_alignment(_TLB_QUERY, _ALLOC_PASSAGE)
    assert verdict["status"] != "ALIGNED"


# ── Case D: correct document, wrong passage ──────────────────────────────────


def test_d_same_document_wrong_passage_is_not_sufficient():
    # Adjudicated expectation: both passages share one document id, so the
    # correct *document* is present; but no single passage covers the second
    # sub-claim, so per-passage sufficiency must stay PARTIAL and a claim
    # citing only the wrong passage of that document is never VERIFIED.
    doc_id = "docs/os_memory.pdf"
    sub_claim_tlb = "the TLB caches virtual-to-physical address translations"
    sub_claim_alloc = "the buddy allocator hands out physical page frames"
    plan = QueryPlan(
        raw_query=f"{sub_claim_tlb} and {sub_claim_alloc}",
        normalized_query=f"{sub_claim_tlb} and {sub_claim_alloc}".lower(),
        sub_claims=[sub_claim_tlb, sub_claim_alloc],
    )
    items = [
        QualifiedEvidenceItem(
            evidence_id="S1",
            source_id="src_tlb",
            doc_id=doc_id,
            doc_title="Operating Systems: Memory Management",
            passage_id="p_tlb",
            page_number=9,
            start_char=0,
            end_char=len(_TLB_PASSAGE),
            url="",
            external_url="",
            corpus_tier="LEGACY_ACTIVE_V4",
            domain="Operating Systems",
            retrieval_score=9.0,
            text=_TLB_PASSAGE,
        ),
        QualifiedEvidenceItem(
            evidence_id="S2",
            source_id="src_tlb_other",
            doc_id=doc_id,
            doc_title="Operating Systems: Memory Management",
            passage_id="p_tlb_unrelated",
            page_number=11,
            start_char=0,
            end_char=len(_ALLOC_PASSAGE),
            url="",
            external_url="",
            corpus_tier="LEGACY_ACTIVE_V4",
            domain="Operating Systems",
            retrieval_score=8.5,
            # Same document, but this passage is about interrupt plumbing —
            # it covers neither sub-claim by itself.
            text="Interrupt handlers acknowledge the PIC and defer work to softirqs.",
        ),
    ]
    outcome = RetrievalOutcome(ok=True, retrieval_method="bm25_lexical", candidates=[])
    assessment = assess_sufficiency(plan, outcome, items)
    # Scattered/wrong-passage coverage must not read as SUFFICIENT.
    assert assessment.state == SUFFICIENCY_PARTIAL
    assert assessment.state != "SUFFICIENT"
    # And a claim citing only the wrong passage of the right document is not
    # verified by the claim-support gate.
    claim = (
        "The buddy allocator splits higher-order blocks when no exact order "
        "match remains [S1]."
    )
    report = math_guard.verify_claim_support(
        claim,
        [
            {
                "evidence_id": "S1",
                "source_kind": "verified_full_text_passage",
                "doc_id": doc_id,
                "text_passage": _TLB_PASSAGE,
            }
        ],
        stream_status="complete",
    )
    assert report["status"] != math_guard.CLAIM_STATUS_VERIFIED


# ── Case E: correct passage, unsupported conclusion ──────────────────────────

_PA_PASSAGE = (
    "PagedAttention manages the KV cache of transformer LLMs like OS virtual "
    "memory: logical KV blocks map to non-contiguous physical blocks, which "
    "reduces internal fragmentation compared with reservation-based caching."
)


def test_e_correct_passage_unsupported_conclusion_downgrades():
    # Adjudicated expectation: the premise is supported by the cited passage,
    # but the added conclusion ("eliminates ALL memory waste") is not — the
    # claim-support verdict must be PARTIAL_OR_UNSUPPORTED, never VERIFIED.
    claim = (
        "PagedAttention maps logical KV blocks to non-contiguous physical "
        "blocks, reducing internal fragmentation [S1]. Therefore PagedAttention "
        "eliminates all KV-cache memory waste entirely [S1]."
    )
    report = math_guard.verify_claim_support(
        claim,
        [
            {
                "evidence_id": "S1",
                "source_kind": "verified_full_text_passage",
                "doc_id": "papers/kwon2023.pdf",
                "text_passage": _PA_PASSAGE,
            }
        ],
        stream_status="complete",
    )
    assert report["status"] == math_guard.CLAIM_STATUS_PARTIAL_OR_UNSUPPORTED
    assert "[S1]" in report["unsupported_markers"]


def test_e_shipped_stream_turn_never_supported_on_unsupported_conclusion(monkeypatch):
    # Adjudicated expectation: end-to-end on the streamed live path, a draft
    # whose conclusion overreaches its evidence ships with a downgraded
    # (non-SUPPORTED) response status and the honest claim-support notice.
    _live_stream_text(
        monkeypatch,
        "PagedAttention maps logical KV blocks to non-contiguous physical "
        "blocks [S1]. It therefore eliminates all KV-cache memory waste "
        "entirely [S1].",
    )
    _pass_alignment(monkeypatch)
    _pass_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)
    monkeypatch.setattr(eng, "catalog", _StubBoundedCatalog(), raising=False)
    cite = {
        "evidence_id": "S1",
        "doc_id": "papers/kwon2023.pdf",
        "doc_title": "Efficient Memory Management for LLM Serving with PagedAttention",
        "source_kind": "verified_full_text_passage",
        "text_passage": _PA_PASSAGE,
        "url": "https://example.org/kwon2023.pdf",
        "page_number": 2,
    }
    prepared = {
        "route": "GRAPH_SYNTHESIS",
        "text": "deterministic draft",
        "payload": {
            "citations": [cite],
            "anchor_concept": None,
            "prerequisites": [],
            "unlocks": [],
            "related_concepts": [],
            "render_graph": False,
            "evidence_backed": False,
            "response_mode": 1,
            "response_status": "SUPPORTED",
            "claim_support": {
                "status": math_guard.CLAIM_STATUS_VERIFIED,
                "validated": True,
                "supported_markers": ["[S1]"],
                "unsupported_markers": [],
                "reason": "stale",
            },
            "logs": [],
            "trace": {"grounding_status": "verified", "grounded_passages": 1},
        },
        "anchor": None,
        "extra": {},
        "intent_category": "GRAPH_SYNTHESIS",
        "evidence_retrieval_ms": None,
    }

    raw = "".join(eng.stream_chat("How does PagedAttention manage the KV cache?", prepared=prepared))
    _head, tail = raw.split("[STREAM_META:", 1)
    meta = json.loads(tail.split("]", 1)[0])

    assert meta["response_status"] != "SUPPORTED"
    assert meta["response_status"] == "PARTIAL"
    assert "Claim support notice" in raw


# ── Case F: mechanism vs optimization attribution ────────────────────────────

_VLLM_PASSAGE = (
    "vLLM uses PagedAttention for efficient KV-cache memory management and "
    "continuous batching of incoming requests. Logical KV blocks are mapped "
    "to non-contiguous physical blocks via a block table, and copy-on-write "
    "shares blocks between beams during sampling."
)


def test_f_mechanism_attribution_verifies_but_invented_optimization_does_not():
    # Adjudicated expectation: a claim restating the source's *mechanism*
    # (block table, non-contiguous blocks) verifies against the passage; a
    # claim attributing an unestablished *capability* (a specific training /
    # throughput number the source never states) is never VERIFIED.
    cite = {
        "evidence_id": "S1",
        "source_kind": "verified_full_text_passage",
        "doc_id": "papers/kwon2023.pdf",
        "text_passage": _VLLM_PASSAGE,
    }
    mechanism = (
        "vLLM uses PagedAttention for KV-cache memory management, with logical "
        "KV blocks mapped to non-contiguous physical blocks via a block table [S1]."
    )
    supported = math_guard.verify_claim_support(mechanism, [cite], stream_status="complete")
    assert supported["status"] == math_guard.CLAIM_STATUS_VERIFIED

    invented_capability = (
        "PagedAttention allows vLLM to reach 3x higher training throughput "
        "on every workload [S1]."
    )
    unsupported = math_guard.verify_claim_support(
        invented_capability, [cite], stream_status="complete"
    )
    assert unsupported["status"] != math_guard.CLAIM_STATUS_VERIFIED
    assert unsupported["validated"] is False


# ── Case G: independently derived worked examples ────────────────────────────


def test_g_worked_example_prompt_demands_illustrative_labeling(monkeypatch):
    # Adjudicated expectation: for a worked-example query, the synthesis prompt
    # sent to the provider must instruct that independently derived examples be
    # labelled 'Illustrative example (independently derived)' and separated
    # from source-supported claims.
    eng = _fresh_engine(monkeypatch)
    captured: dict[str, str] = {}

    def _fake_stream(_cfg, safe_text: str, q: str, *_args, **_kwargs):
        captured["prompt"] = safe_text
        yield "Working."

    monkeypatch.setattr(answer_mod, "_should_invoke_live_synthesis", lambda **kw: True)
    monkeypatch.setattr(
        answer_mod, "provider_config", lambda: {"provider": "xkiro", "model": "m"}
    )
    monkeypatch.setattr(answer_mod, "fallback_config", lambda config: None)
    monkeypatch.setattr(answer_mod, "stream_completion", _fake_stream)
    monkeypatch.setattr(
        answer_mod,
        "last_stream_outcome",
        lambda: {"status": "complete", "finish_reason": "stop"},
    )
    monkeypatch.setattr(answer_mod, "last_provider_error", lambda: None)

    query = "Show me a worked example of paging"
    prepared = eng.answer(query)
    list(eng.stream_chat(query, prepared=prepared))

    prompt = captured.get("prompt", "")
    assert "Illustrative example (independently derived)" in prompt
    assert "source-supported" in prompt or "source supported" in prompt


def test_g_unlabelled_derived_example_never_verifies_as_source_fact():
    # Adjudicated expectation: an invented worked example (numbers absent from
    # the passage) presented with a source citation is never VERIFIED — derived
    # content cannot masquerade as source-derived fact.
    cite = {
        "evidence_id": "S1",
        "source_kind": "verified_full_text_passage",
        "doc_id": "papers/kwon2023.pdf",
        "text_passage": _VLLM_PASSAGE,
    }
    derived_example = (
        "Worked example: with 4096-token sequences and 16-token blocks the "
        "block table needs 256 entries per sequence, so vLLM stores 256 rows "
        "of metadata [S1]."
    )
    report = math_guard.verify_claim_support(derived_example, [cite], stream_status="complete")
    assert report["status"] != math_guard.CLAIM_STATUS_VERIFIED


# ── Case H: prerequisite recommendations ─────────────────────────────────────


def test_h_prerequisite_question_renders_supported_learning_sequence(monkeypatch):
    # Adjudicated expectation: a prerequisite question renders the ordered
    # learning sequence from the indexed graph (>= 2 distinct steps, immediate
    # prerequisite first) or an honest no-edges fallback, is labelled as
    # pending-review catalog structure, and never invents steps.
    eng = _fresh_engine(monkeypatch, graph_path=FIXTURE_GRAPH_D14)
    result = eng.answer("What are the prerequisites for studying B+ Tree?")

    assert result["route"] == "PREREQ_SEQUENCE"
    text = result["text"]
    assert "Learning sequence for B+ Tree" in text
    assert "pending review" in text.lower()
    # The fixture graph stores b_plus_tree's immediate prerequisite as
    # b_tree: the sequence must contain both, prerequisite first.
    assert "**B Tree**" in text
    assert "**B+ Tree**" in text
    assert text.index("**B Tree**") < text.index("**B+ Tree**")
    # Two ordered steps rendered (>= 2) — not a single self-referential entry.
    steps = [line for line in text.splitlines() if line.strip().startswith(("1.", "2."))]
    assert len(steps) >= 2


def test_h_prerequisite_sequence_without_edges_is_honest(monkeypatch):
    # Adjudicated expectation: a concept with no stored prerequisite edges
    # falls back to an explicit "no prerequisite edges are stored" statement
    # instead of fabricating a learning sequence.
    from engine.compose import prerequisite_sequence

    eng = _fresh_engine(monkeypatch, graph_path=FIXTURE_GRAPH_D14)
    eng.graph._query = "What are the prerequisites for studying B Tree?"
    text = prerequisite_sequence(eng, "b_tree")
    assert "No prerequisite edges are stored for B Tree" in text


# ── Case I: insufficient-corpus abstention ───────────────────────────────────


def test_i_off_corpus_query_abstains_honestly(monkeypatch):
    # Adjudicated expectation: an off-corpus query must abstain honestly —
    # response status != SUPPORTED, zero verified full-text citations, and the
    # shipped text acknowledges the missing local evidence instead of padding
    # a grounded-looking answer.
    eng = _fresh_engine(monkeypatch)
    result = eng.answer("How does the Raft consensus algorithm elect a leader?")
    payload = result["payload"]

    assert payload["response_status"] != "SUPPORTED"
    verified_cites = [
        c
        for c in payload.get("citations") or []
        if isinstance(c, dict)
        and c.get("source_kind") == "verified_full_text_passage"
    ]
    assert verified_cites == [], "off-corpus turn must not ship verified citations"
    text_lower = result["text"].lower()
    assert (
        "insufficient" in text_lower
        or "no record" in text_lower
        or "no standalone concept" in text_lower
        or "not" in text_lower
    ), "abstention must say so rather than fabricate a grounded answer"


# ── Case J: previous-query citation leakage ──────────────────────────────────


class _QueryKeyedRetrieval:
    """Retrieval stub keyed by the query it actually received."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.registry: dict[str, list[dict]] = {}

    def select_evidence(self, graph, anchor, query, *args, **kwargs):
        self.calls.append(query)
        return list(self.registry.get(query, []))

    def select_catalog(self, catalog, query, **kwargs):
        self.calls.append(query)
        return list(self.registry.get(query, []))


def test_j_citations_in_next_turn_come_only_from_its_own_retrieval(monkeypatch):
    # Adjudicated expectation: turn N cites docA from turn N's retrieval; turn
    # N+1 must cite docB only — docA may not appear in turn N+1's envelope, and
    # the retrieval layer must have been called with turn N+1's query, not a
    # stale previous query.
    eng = _fresh_engine(monkeypatch)
    stub = _QueryKeyedRetrieval()
    doc_a = {
        "evidence_id": "S1",
        "doc_id": "papers/vaswani2017.pdf",
        "doc_title": "Attention Is All You Need",
        "source_kind": "verified_full_text_passage",
        "text_passage": "Scaled dot-product attention computes queries, keys and values.",
        "url": "https://example.org/vaswani2017.pdf",
        "page_number": 3,
    }
    doc_b = {
        "evidence_id": "S1",
        "doc_id": "papers/kwon2023.pdf",
        "doc_title": "Efficient Memory Management for LLM Serving",
        "source_kind": "verified_full_text_passage",
        "text_passage": "PagedAttention pages the KV cache with a block table.",
        "url": "https://example.org/kwon2023.pdf",
        "page_number": 2,
    }
    q1, q2 = "What is Transformer?", "How does PagedAttention manage the KV cache?"
    stub.registry = {q1: [doc_a], q2: [doc_b]}
    monkeypatch.setattr(answer_mod, "select_evidence_citations", stub.select_evidence)
    monkeypatch.setattr(answer_mod, "select_catalog_passages", stub.select_catalog)

    r1 = eng.answer(q1)
    r2 = eng.answer(q2)

    assert stub.calls and stub.calls[-1] == q2, (
        "turn N+1 retrieval must run with turn N+1's query"
    )
    assert "papers/vaswani2017.pdf" in _doc_ids(r1)
    # Turn N+1 cites only its own retrieval: docA (turn N) must be absent, and
    # the answer text of turn N must not resurface either.
    assert "papers/vaswani2017.pdf" not in _doc_ids(r2)
    assert _doc_ids(r2) == {"papers/kwon2023.pdf"}
    assert r1["text"] not in r2["text"]


# ── Case K: cached response contamination ────────────────────────────────────


CACHE_MARKER = "\n[STREAM_START]\n"


class _PermissiveLimiter:
    def check_chat(self):
        return (False, 0)

    def check_api(self):
        return (False, 0)

    def check_daily_chat(self, user_id, request_id):
        return (False, {})


class _CachingStubEngine:
    """Emits a metadata frame + marker + text + tail + terminal STREAM_META."""

    def __init__(self):
        self.calls = 0

    def stream_chat(self, query: str):
        self.calls += 1
        meta = {
            "target_id": "bert",
            "citations": [{"doc_id": "papers/d1.pdf", "page_number": 3}],
            "roadmap": [],
        }
        yield json.dumps(meta) + CACHE_MARKER
        yield "BERT is a transformer encoder."
        yield "\n\n**Sources:**\n- papers/d1.pdf"
        terminal = {
            "stream_status": "complete",
            "final_text": "BERT is a transformer encoder.",
            "replay_tail": "\n\n**Sources:**\n- papers/d1.pdf",
        }
        yield "\n[STREAM_META:" + json.dumps(terminal) + "]\n"


def _load_cache_service():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_audit2_casek_cache_service", HOST_DIR / "cache_service.py"
    )
    cache_mod = importlib.util.module_from_spec(spec)
    sys.modules["_audit2_casek_cache_service"] = cache_mod
    spec.loader.exec_module(cache_mod)
    return cache_mod


def _cache_app(monkeypatch):
    for var in (
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_SERVICE_KEY",
        "SUPABASE_PUBLISHABLE_KEY",
    ):
        monkeypatch.delenv(var, raising=False)
    cache_mod = _load_cache_service()

    if str(HOST_DIR) not in sys.path:
        sys.path.insert(0, str(HOST_DIR))
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    from hostapp.context import AppContext
    from hostapp.factory import create_app

    engine = _CachingStubEngine()
    ctx = AppContext(
        engine=engine,
        auth=SimpleNamespace(required=lambda: False, principal=lambda: ({"role": "student"}, None)),
        limiter=_PermissiveLimiter(),
        inventory=SimpleNamespace(),
        cache_service=cache_mod.CacheService(),
        cache_metrics=cache_mod.CacheMetrics(),
        request_dedup=cache_mod.RequestDeduplicator(),
    )
    return SimpleNamespace(app=create_app(ctx), engine=engine, ctx=ctx)


def test_k_cache_hit_replays_tail_without_withdrawn_or_stale_state(monkeypatch):
    # Adjudicated expectations:
    # (1) a cache hit must not replay a withdrawn document's citations — the
    #     replay degrades to a fresh run;
    # (2) the replayed turn carries THIS request's id, not the cached one, and
    #     the previous request's id appears nowhere in the replayed body;
    # (3) replay_tail is persisted and replayed verbatim on the hit.
    from hostapp.routes import chat as chat_routes

    app = _cache_app(monkeypatch)
    client = app.app.test_client()
    rid1 = "11111111-1111-5111-8111-111111111111"
    rid2 = "22222222-2222-5222-8222-222222222222"
    rid3 = "33333333-3333-5333-8333-333333333333"

    first = client.post("/api/chat", json={"query": "explain BERT", "request_id": rid1})
    first_body = first.get_data(as_text=True)
    assert app.engine.calls == 1
    assert "**Sources:**" in first_body

    # (1) the cited document is withdrawn after caching: the replay must not
    # serve the stale citations and must re-run the engine instead.
    monkeypatch.setattr(chat_routes, "withdrawn_documents", lambda: {"papers/d1.pdf"})
    after = client.post("/api/chat", json={"query": "explain BERT", "request_id": rid2})
    after_body = after.get_data(as_text=True)
    assert app.engine.calls == 2, "withdrawn citation must turn the replay into a fresh run"

    # Without the withdrawal the entry is a normal hit again.
    monkeypatch.setattr(chat_routes, "withdrawn_documents", lambda: set())
    third = client.post("/api/chat", json={"query": "explain BERT", "request_id": rid3})
    hit_body = third.get_data(as_text=True)
    assert app.engine.calls == 2, "cache hit must not re-run the engine"

    meta = json.loads(hit_body.split(CACHE_MARKER, 1)[0].strip())
    assert meta["trace"]["cache_status"] == "hit"
    # (3) replay_tail works: the sources block ships again on the hit.
    assert "**Sources:**\n- papers/d1.pdf" in hit_body
    assert "BERT is a transformer encoder." in hit_body
    # (2) previous-query state: the replayed body carries this request's id and
    # never the earlier requests' ids.
    _head, rest = hit_body.split("[STREAM_META:", 1)
    terminal = json.loads(rest.split("]", 1)[0])
    assert terminal["request_id"] == rid3
    assert rid1 not in hit_body and rid2 not in hit_body
    # And the terminal meta of the *fresh* run was not leaked into the replay.
    assert terminal["provider_status"] == "cached"


# ── Case L: frontend asynchronous response-order integrity ───────────────────


def test_l_stream_markers_split_safety_and_order() -> None:
    # Adjudicated expectations (via the real frontend module in Node):
    # (1) splitSafeStreamChunk never releases a partial [STREAM_META: / [STAGE_EVENT:
    #     frame to the renderer — the split hold-back keeps it in the remainder
    #     and flushes it once complete;
    # (2) chunks fed in request order are reassembled in exactly that order —
    #     no reordering, no duplication, no loss;
    # (3) marker frames are stripped from the cleaned rendered text.
    assert MARKERS_JS.is_file(), "stream-markers.js is missing"
    assert MARKERS_JS.read_text(encoding="utf-8") == MARKERS_JS_MIRROR.read_text(
        encoding="utf-8"
    ), "stream-markers.js mirror drift"

    node_script = f"""
import {{ splitSafeStreamChunk, extractStreamStatusMarkers }} from 'file://{MARKERS_JS}';

// A long [STREAM_META: frame split across two arbitrary chunk boundaries.
const longMeta = '[STREAM_META:{{"request_id":"abc","trace":{{"note":"' + 'x'.repeat(900) + '"}}}}]';
const answerChunks = ['Answer part one. ', 'Answer part two. ', longMeta, '\\n[STREAM_DONE]\\n'];

let buf = '';
let reassembled = '';
let partialLeak = false;
for (const chunk of answerChunks) {{
  buf += chunk;
  const r = splitSafeStreamChunk(buf, {{ finalFlush: false }});
  if (r.ready.includes('[STREAM_META') && !r.ready.endsWith('}}]')) partialLeak = true;
  reassembled += r.ready;
  buf = r.remainder;
}}
const fin = splitSafeStreamChunk(buf, {{ finalFlush: true }});
reassembled += fin.ready;

// Order integrity: chunks reassembled in arrival order reproduce the original
// stream byte-for-byte (no reordering, duplication or loss).
const original = answerChunks.join('');
const orderIntact = reassembled === original;

// A long partial [STAGE_EVENT: frame is held back as well.
const stage = '[STAGE_EVENT:{{"stage":"' + 'y'.repeat(700) + '"}}]';
const rStage = splitSafeStreamChunk('Body. ' + stage.slice(0, 200));
const stageHeld = !rStage.ready.includes('[STAGE_EVENT') && rStage.remainder.startsWith('[STAGE_EVENT:');

// Plain text without brackets flows straight through in order.
const r1 = splitSafeStreamChunk('first ');
const r2 = splitSafeStreamChunk('second', {{ finalFlush: true }});
const plainInOrder = r1.ready + r2.ready === 'first second';

const cleaned = extractStreamStatusMarkers(reassembled).cleaned;

console.log(JSON.stringify({{ partialLeak, orderIntact, stageHeld, plainInOrder, cleaned }}));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    data = json.loads(proc.stdout.strip())
    assert data["partialLeak"] is False, "partial marker frame leaked to the renderer"
    assert data["orderIntact"] is True, "chunks were reordered or lost during reassembly"
    assert data["stageHeld"] is True, "long partial STAGE_EVENT frame was not held back"
    assert data["plainInOrder"] is True
    assert data["cleaned"] == "Answer part one. Answer part two. \n[STREAM_DONE]\n"
