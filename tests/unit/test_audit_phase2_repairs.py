"""Regression tests for the phase-2 audit repairs (F1-F7).

Covers:
- F1 [S-ID drift]: canonical S-ID dedup must remap existing [S#] tags instead of
  silently renumbering them after the draft was written.
- F2 [one-token support]: verify_claim_support must require a >=3 token overlap AND
  coverage of the claim's predicate/content tokens before VERIFIED.
- F3 [unassessed counted as evidence]: evidence_backed must require assessed states.
- F4 [status contradicts abstention]: the forced-abstention override in stream_chat
  must recompute mode/status/claim_support, and DISCONNECTED answers survive.
- F5 [streamed text bypasses scrubbing]: the full streamed text must be run through
  strip_unsupported_citations + scrub before it is treated as final.
- F6 [UNREPAIRABLE ignored]: answer() must fall back to the deterministic text when
  the scrubber reports UNREPAIRABLE.
- F7 [inflated verified_hops]: trace graph hops come from verified path evidence,
  never from fixture-graph adjacency alone.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import pytest

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_DIR = REPO_ROOT / "host_inference"
for _path in (str(REPO_ROOT), str(HOST_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

os.environ.setdefault("ARCHIPELAGO_LLM_PROVIDER", "deterministic")

from engine import answer as answer_mod  # noqa: E402
from engine import citations as citations_mod  # noqa: E402
from engine import math_guard  # noqa: E402
from engine import provenance as provenance_mod  # noqa: E402
from engine.response_scrubber import ScrubOutcome, ScrubResult  # noqa: E402


# ── F1: S-ID drift on canonical dedup ────────────────────────────────────────


def _f1_citations() -> list[dict]:
    return [
        {
            "evidence_id": "S1",
            "doc_id": "papers/alpha.pdf",
            "doc_title": "Alpha Paper",
            "page_number": 3,
            "text_passage": "Alpha passage text.",
        },
        {
            "evidence_id": "S2",
            "doc_id": "papers/alpha.pdf",
            "doc_title": "Alpha Paper",
            "page_number": 3,
            "text_passage": "Alpha passage text.",
        },
        {
            "evidence_id": "S3",
            "doc_id": "papers/beta.pdf",
            "doc_title": "Beta Paper",
            "page_number": 7,
            "text_passage": "Beta passage text.",
        },
    ]


def test_f1_dedup_remap_rewrites_tags_to_surviving_ids() -> None:
    """Duplicate S2 collapses into S1; tags written against S2/S3 must follow."""
    canonical, remap = citations_mod.assign_canonical_citations_with_remap(_f1_citations())
    assert [c["evidence_id"] for c in canonical] == ["S1", "S2"]

    draft = "Alpha claims hold [S1]; duplicate tag [S2]; beta claims hold [S3]."
    rewritten = citations_mod.rewrite_citation_tags(draft, remap)
    assert rewritten == "Alpha claims hold [S1]; duplicate tag [S1]; beta claims hold [S2]."

    # The rewritten draft must survive validation against the canonical citations.
    cleaned, removed = citations_mod.validate_response_citations(rewritten, canonical)
    assert removed == []
    assert "[S1]" in cleaned and "[S2]" in cleaned


def test_f1_backward_compatible_list_return_and_idempotence() -> None:
    canonical = citations_mod.assign_canonical_citations(_f1_citations())
    assert isinstance(canonical, list)
    # Re-canonicalizing an already canonical list must not renumber anything.
    again, remap = citations_mod.assign_canonical_citations_with_remap(canonical)
    assert [c["evidence_id"] for c in again] == [c["evidence_id"] for c in canonical]
    assert remap == {}


def test_f1_ambiguous_old_id_is_not_rewritten() -> None:
    """Two entries sharing one old ID cannot be disambiguated; leave tags untouched."""
    cites = [
        {"evidence_id": "S1", "doc_id": "papers/alpha.pdf", "doc_title": "Alpha", "page_number": 1},
        {"evidence_id": "S1", "doc_id": "papers/beta.pdf", "doc_title": "Beta", "page_number": 2},
    ]
    _canonical, remap = citations_mod.assign_canonical_citations_with_remap(cites)
    assert "S1" not in remap
    text = "Claim [S1] stays as written."
    assert citations_mod.rewrite_citation_tags(text, remap) == text


# ── F2: one-token support in verify_claim_support ────────────────────────────


_F2_CITE = {
    "evidence_id": "S1",
    "source_kind": "verified_full_text_passage",
    "text_passage": (
        "Dijkstra's algorithm requires non-negative edge weights because the greedy "
        "invariant breaks when a shorter path through a negative edge appears."
    ),
}


def test_f2_single_shared_token_is_not_verified() -> None:
    text = "Dijkstra [S1]"
    report = math_guard.verify_claim_support(text, [_F2_CITE], stream_status="complete")
    assert report["status"] == math_guard.CLAIM_STATUS_PARTIAL_OR_UNSUPPORTED
    assert report["validated"] is False
    assert "[S1]" in report["unsupported_markers"]


def test_f2_two_shared_tokens_still_not_verified() -> None:
    text = "Dijkstra requires [S1]"
    report = math_guard.verify_claim_support(text, [_F2_CITE], stream_status="complete")
    assert report["status"] == math_guard.CLAIM_STATUS_PARTIAL_OR_UNSUPPORTED


def test_f2_full_content_coverage_verifies() -> None:
    text = (
        "Dijkstra's greedy algorithm requires non-negative edge weights, and the "
        "invariant breaks on a shorter negative path [S1]."
    )
    report = math_guard.verify_claim_support(text, [_F2_CITE], stream_status="complete")
    assert report["status"] == math_guard.CLAIM_STATUS_VERIFIED
    assert report["validated"] is True


def test_f2_shared_tokens_without_content_coverage_not_verified() -> None:
    """Three shared tokens, but the claim's own content word is absent from the passage."""
    text = "Dijkstra algorithm requires teleporting beacons [S1]."
    report = math_guard.verify_claim_support(text, [_F2_CITE], stream_status="complete")
    assert report["status"] == math_guard.CLAIM_STATUS_PARTIAL_OR_UNSUPPORTED


# ── F3: unassessed retrieval is not evidence ─────────────────────────────────


def test_f3_unassessed_state_does_not_make_turn_evidence_backed() -> None:
    unassessed = [
        {
            "doc_id": "papers/alpha.pdf",
            "evidence_state": provenance_mod.EVIDENCE_STATE_RETRIEVED_UNASSESSED,
            "source_kind": provenance_mod.SOURCE_KIND_VERIFIED_FULL_TEXT,
        }
    ]
    summary = provenance_mod.summarize_evidence_states(unassessed)
    assert summary["evidence_backed"] is False
    # The unassessed state is still counted and still wins the turn badge.
    assert summary["state_counts"][provenance_mod.EVIDENCE_STATE_RETRIEVED_UNASSESSED] == 1
    assert summary["turn_evidence_state"] == provenance_mod.EVIDENCE_STATE_RETRIEVED_UNASSESSED

    trace = provenance_mod.build_grounding_trace(
        route="GRAPH_SYNTHESIS",
        anchor_id="alpha",
        anchor_label="Alpha",
        hops=1,
        citations=unassessed,
        provider="deterministic",
        latency_s=0.1,
        latency_ms=100,
    )
    assert trace["evidence_state"] == provenance_mod.EVIDENCE_STATE_RETRIEVED_UNASSESSED
    assert "Support unassessed" in trace["grounding_badge"]


def test_f3_assessed_state_keeps_turn_evidence_backed() -> None:
    assessed = [
        {
            "doc_id": "papers/alpha.pdf",
            "evidence_state": provenance_mod.EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
            "source_kind": provenance_mod.SOURCE_KIND_VERIFIED_FULL_TEXT,
        }
    ]
    summary = provenance_mod.summarize_evidence_states(assessed)
    assert summary["evidence_backed"] is True


# ── F4/F5/F7: streamed-turn behaviour ────────────────────────────────────────


class _StubBoundedCatalog:
    """Catalog stub that activates the bounded-corpus (corpus_v4_3_) branch."""

    def __init__(self) -> None:
        self.passages: list[dict] = []
        self.candidate_passages_info = {"corpus_version": "corpus_v4_3_minimum_retest_candidate"}


def _prepared(
    *,
    route: str,
    text: str,
    response_status: str = "SUPPORTED",
    citations: list[dict] | None = None,
) -> dict:
    payload = {
        "citations": citations or [],
        "anchor_concept": None,
        "prerequisites": [],
        "unlocks": [],
        "related_concepts": [],
        "render_graph": False,
        "evidence_backed": False,
        "response_mode": 1,
        "response_status": response_status,
        "claim_support": {
            "status": "VERIFIED",
            "validated": True,
            "supported_markers": ["[S1]"],
            "unsupported_markers": [],
            "reason": "stale",
        },
        "logs": [],
        "trace": {"grounding_status": "verified", "grounded_passages": 1},
    }
    return {
        "route": route,
        "text": text,
        "payload": payload,
        "anchor": None,
        "extra": {},
        "intent_category": route,
        "evidence_retrieval_ms": None,
    }


def _unpack_deterministic_stream(chunks: list[str]) -> tuple[dict, str, dict]:
    """Split the deterministic-path stream into (payload, prose, terminal_meta)."""
    raw = "".join(chunks)
    head, rest = raw.split("\n[STREAM_START]\n", 1)
    payload = json.loads(head)
    terminal_meta: dict = {}
    if "[STREAM_META:" in rest:
        before, tail = rest.split("[STREAM_META:", 1)
        meta_json, _suffix = tail.split("]", 1)
        terminal_meta = json.loads(meta_json)
        rest = before
    return payload, rest.strip(), terminal_meta


@pytest.fixture()
def stub_engine(monkeypatch):
    """Engine with a bounded stub catalog and live synthesis disabled."""
    monkeypatch.setattr(answer_mod, "_should_invoke_live_synthesis", lambda **kw: False)
    eng = answer_mod.Engine()
    monkeypatch.setattr(eng, "catalog", _StubBoundedCatalog(), raising=False)
    return eng


def test_f4_forced_abstention_recomputes_status_and_claim_support(stub_engine) -> None:
    prepared = _prepared(
        route="GRAPH_SYNTHESIS",
        text="A grounded-looking answer that will be overridden.",
        response_status="SUPPORTED",
        citations=[
            {
                "evidence_id": "S1",
                "doc_id": "papers/metadata_only.pdf",
                "doc_title": "Metadata Only",
                "source_kind": "metadata_only_record",
            }
        ],
    )
    chunks = list(stub_engine.stream_chat("explain alpha", prepared=prepared))
    payload, prose, _meta = _unpack_deterministic_stream(chunks)
    # The abstention body replaced the grounded text and the stale SUPPORTED status
    # must not survive it.
    assert "No record in the active bounded corpus" in prose
    assert payload["response_status"] == "INSUFFICIENT"
    assert payload["response_mode"] == 11
    assert payload["trace"]["response_status"] == "INSUFFICIENT"
    assert payload["claim_support"]["status"] != "VERIFIED"
    assert payload["claim_support"]["supported_markers"] == []
    assert payload["trace"]["claim_support_status"] == payload["claim_support"]["status"]


def test_f4_disconnected_deterministic_answer_survives(stub_engine) -> None:
    prepared = _prepared(
        route="DISCONNECTED",
        text="These are separate concepts: alpha is about A, beta is about B.",
        response_status="SUPPORTED",
    )
    chunks = list(stub_engine.stream_chat("compare alpha and beta", prepared=prepared))
    payload, prose, _meta = _unpack_deterministic_stream(chunks)
    assert prose == prepared["text"]
    assert payload["response_status"] == "SUPPORTED"
    assert payload.get("render_rule") != "insufficient_evidence_abstained"


def test_f5_streamed_final_text_is_stripped_and_scrubbed(monkeypatch) -> None:
    cite = {
        "evidence_id": "S1",
        "doc_id": "papers/alpha.pdf",
        "doc_title": "Alpha Paper",
        "source_kind": "verified_full_text_passage",
        "text_passage": "Alpha paging mechanics.",
        "url": "https://example.org/alpha.pdf",
        "page_number": 1,
    }
    prepared = _prepared(
        route="GRAPH_SYNTHESIS",
        text="deterministic draft",
        response_status="SUPPORTED",
        citations=[cite],
    )
    monkeypatch.setattr(answer_mod, "_should_invoke_live_synthesis", lambda **kw: True)
    monkeypatch.setattr(answer_mod, "provider_config", lambda: {"provider": "xkiro", "model": "m"})
    monkeypatch.setattr(answer_mod, "fallback_config", lambda config: None)

    def _fake_stream(candidate, *args, **kwargs):
        yield "Alpha paging works [S1]. "
        yield "Fabricated claim [S9] about passages."

    monkeypatch.setattr(answer_mod, "stream_completion", _fake_stream)
    monkeypatch.setattr(answer_mod, "last_stream_outcome", lambda: {"status": "complete", "finish_reason": "stop"})
    monkeypatch.setattr(answer_mod, "last_provider_error", lambda: None)

    eng = answer_mod.Engine()
    chunks = list(eng.stream_chat("explain alpha", prepared=prepared))
    raw = "".join(chunks)
    assert "[STREAM_META:" in raw
    _before, tail = raw.split("[STREAM_META:", 1)
    meta_json, _suffix = tail.split("]", 1)
    meta = json.loads(meta_json)
    final_text = meta["final_text"]
    assert "[S1]" in final_text
    assert "[S9]" not in final_text
    # Jargon rewrite from the scrubber applied to the full streamed text.
    assert "passages" not in final_text


def test_f6_unrepairable_scrub_falls_back_to_deterministic_text(monkeypatch) -> None:
    captured: dict = {}

    def _fake_scrub(text, citations, known_ids, *, protected_titles=(), **kwargs):
        captured["text"] = text
        return ScrubResult(
            text="!!short!!",
            outcome=ScrubOutcome.UNREPAIRABLE,
            removed=("papers/outside.pdf",),
            reasons=("answer shorter than 40 chars after scrubbing",),
        )

    monkeypatch.setattr("engine.response_scrubber.scrub", _fake_scrub)
    eng = answer_mod.Engine()
    result = eng.answer("What is Transformer?")
    assert captured["text"], "scrubber was not invoked by answer()"
    # The unrepairable scrub output must not ship; the deterministic text does.
    # F-D4: the shipped-text gates append the honest claim-support notice after
    # the fallback text, so the shipped answer is the deterministic text plus
    # any gate notice rather than a byte-identical copy.
    assert result["text"] != "!!short!!"
    assert result["text"].startswith(captured["text"])
    assert result["payload"]["scrub"]["outcome"] == "unrepairable"


def test_f7_hops_derived_from_verified_path_evidence() -> None:
    """Hop counts come from verified path edges, never from fixture adjacency."""
    derive = answer_mod._verified_hops_from_payload

    # No anchor -> zero hops.
    assert derive({"prerequisites": [{"id": "x"}]}, None) == 0
    # Anchor with fixture prerequisites but no path evidence -> a single grounded hop,
    # never the fixture-adjacency inflation to 2.
    assert derive({"prerequisites": [{"id": "x"}], "unlocks": [{"id": "y"}]}, "alpha") == 1
    # Verified edges from verify_path_evidence records drive the count.
    payload = {
        "multi_hop": {
            "paths": [
                {
                    "source": "alpha",
                    "target": "beta",
                    "hops": [
                        {"from_id": "alpha", "to_id": "mid", "edge_verified": True},
                        {"from_id": "mid", "to_id": "beta", "edge_verified": False},
                    ],
                }
            ]
        }
    }
    assert derive(payload, "alpha") == 1
    payload["multi_hop"]["paths"][0]["hops"][1]["edge_verified"] = True
    assert derive(payload, "alpha") == 2
    # Zero verified edges -> zero verified hops from the evidence (anchor floor only).
    payload["multi_hop"]["paths"][0]["hops"][1]["edge_verified"] = False
    payload["multi_hop"]["paths"][0]["hops"][0]["edge_verified"] = False
    assert derive(payload, "alpha") == 1


def test_f7_matched_anchor_without_path_evidence_has_no_two_hop_inflation() -> None:
    graph_cache = HOST_DIR / "cache" / "okf_graph.json"
    if not graph_cache.is_file():
        pytest.skip("hosted concept graph cache is not present")
    eng = answer_mod.Engine()
    result = eng.answer("What is Transformer?")
    payload = result["payload"]
    if payload.get("multi_hop"):
        expected = sum(
            1
            for path in payload["multi_hop"].get("paths", [])
            for hop in (path.get("hops") or [])
            if isinstance(hop, dict) and hop.get("edge_verified")
        )
        assert payload["trace"]["graph_hops"] == expected
    else:
        # No verified path evidence: the fixture adjacency must not inflate to 2 hops.
        assert payload["trace"]["graph_hops"] in (0, 1)
