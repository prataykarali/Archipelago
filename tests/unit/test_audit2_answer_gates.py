"""Regression tests for the audit phase-2 response gates on the live path.

Covers:
- F-D4 [claim support gate]: a PARTIAL_OR_UNSUPPORTED claim-support verdict must
  downgrade a would-be SUPPORTED response_status to PARTIAL and append the
  unsupported-claims notice to the shipped (non-stream) text.
- F-ALIGN-WIRE [alignment gate]: math_guard.check_query_alignment runs on the
  shipped text (non-stream and post-scrub stream); an UNALIGNED verdict
  downgrades the status and appends the honest "may not directly answer the
  question asked" notice, without stripping text. The gate is env-disabled.
- F-SCI [sci audit on final text]: the scientific-consistency audit runs on the
  post-scrub final stream text, and a failed verdict downgrades the status and
  ships the qualification note on both paths.
- F-ISO7 [replay tail]: the terminal STREAM_META carries the post-final
  notices/sources as ``replay_tail`` so the route can replay them on cache hits.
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
from engine import math_guard  # noqa: E402


def _force_partial_claim_support(monkeypatch):
    """Force the claim-support gate to report PARTIAL_OR_UNSUPPORTED."""
    monkeypatch.setattr(
        answer_mod,
        "verify_claim_support",
        lambda text, citations, **kwargs: {
            "status": math_guard.CLAIM_STATUS_PARTIAL_OR_UNSUPPORTED,
            "validated": False,
            "supported_markers": [],
            "unsupported_markers": ["[S7]"],
            "reason": "unit_test_forced",
        },
    )


def _pass_claim_support(monkeypatch):
    """Force the claim-support gate to report VERIFIED (isolates other gates)."""
    monkeypatch.setattr(
        answer_mod,
        "verify_claim_support",
        lambda text, citations, **kwargs: {
            "status": math_guard.CLAIM_STATUS_VERIFIED,
            "validated": True,
            "supported_markers": ["[S1]"],
            "unsupported_markers": [],
            "reason": "unit_test_forced",
        },
    )


def _pass_alignment(monkeypatch):
    monkeypatch.setattr(
        answer_mod,
        "check_query_alignment",
        lambda query, answer_text: {"status": "ALIGNED", "missing_tokens": []},
    )


def _fail_alignment(monkeypatch, missing=("gradient descent",)):
    monkeypatch.setattr(
        answer_mod,
        "check_query_alignment",
        lambda query, answer_text: {
            "status": "UNALIGNED",
            "missing_tokens": list(missing),
        },
    )


def _pass_sci_audit(monkeypatch):
    monkeypatch.setattr(
        answer_mod,
        "audit_scientific_response",
        lambda text, **kwargs: {"passed": True, "issues": [], "qualification_note": None},
    )


def _fail_sci_audit(monkeypatch):
    monkeypatch.setattr(
        answer_mod,
        "audit_scientific_response",
        lambda text, **kwargs: {
            "passed": False,
            "issues": [
                {
                    "rule_id": "softmax_arithmetic",
                    "defect_id": "D14-DEF-029",
                    "message": "softmax(2, 2) evaluates to approximately (0.500, 0.500), not (0.900, 0.100).",
                }
            ],
            "qualification_note": (
                "\n\n> **Scientific & numerical consistency check:**\n"
                "- softmax(2, 2) evaluates to approximately (0.500, 0.500), not (0.900, 0.100)."
            ),
        },
    )


def _fresh_engine(monkeypatch) -> answer_mod.Engine:
    monkeypatch.setenv("ARCHIPELAGO_OPEN_ACCESS_ONLY", "1")
    monkeypatch.delenv("XKIRO_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    return answer_mod.Engine()


# ── F-D4: claim support gate on the assembled status ─────────────────────────


def test_fd4_unsupported_claims_downgrade_supported_status_and_append_notice(monkeypatch):
    _force_partial_claim_support(monkeypatch)
    _pass_alignment(monkeypatch)
    _pass_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)

    result = eng.answer("What is Transformer?")
    payload = result["payload"]

    assert payload["response_status"] == "PARTIAL"
    assert payload["trace"]["response_status"] == "PARTIAL"
    # The unsupported-claims notice ships inside the answer text on the
    # non-stream path, matching the stream path.
    assert "[S7]" in result["text"]
    assert "Claim support notice" in result["text"]


def test_fd4_verified_claims_keep_supported_status(monkeypatch):
    _pass_claim_support(monkeypatch)
    _pass_alignment(monkeypatch)
    _pass_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)

    result = eng.answer("What is Transformer?")
    assert result["payload"]["response_status"] == "SUPPORTED"
    assert "Claim support notice" not in result["text"]


# ── F-ALIGN-WIRE: query alignment gate ───────────────────────────────────────


def test_alignment_gate_downgrades_unaligned_answer_and_discloses(monkeypatch):
    _fail_alignment(monkeypatch, missing=("gradient descent",))
    _pass_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)

    result = eng.answer("What is Transformer?")
    payload = result["payload"]

    assert payload["response_status"] == "PARTIAL"
    assert payload["trace"]["response_status"] == "PARTIAL"
    # Honest disclosure appended; the text itself is never stripped.
    assert "may not directly answer the question asked" in result["text"]
    assert "gradient descent" in result["text"]


def test_alignment_gate_can_be_disabled_via_environment(monkeypatch):
    monkeypatch.setenv(answer_mod.QUERY_ALIGNMENT_GATE_ENV, "0")
    _pass_claim_support(monkeypatch)
    _fail_alignment(monkeypatch)
    _pass_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)

    result = eng.answer("What is Transformer?")
    assert result["payload"]["response_status"] == "SUPPORTED"
    assert "Alignment notice" not in result["text"]


def test_aligned_answer_keeps_supported_status(monkeypatch):
    _pass_claim_support(monkeypatch)
    _pass_alignment(monkeypatch)
    _pass_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)

    result = eng.answer("What is Transformer?")
    assert result["payload"]["response_status"] == "SUPPORTED"
    assert "Alignment notice" not in result["text"]


# ── F-SCI: scientific audit downgrades and appends on the non-stream path ────


def test_sci_audit_failure_downgrades_status_and_appends_note(monkeypatch):
    _pass_claim_support(monkeypatch)
    _pass_alignment(monkeypatch)
    _fail_sci_audit(monkeypatch)
    eng = _fresh_engine(monkeypatch)

    result = eng.answer("What is Transformer?")
    payload = result["payload"]

    assert payload["response_status"] == "PARTIAL"
    assert payload["sci_audit"]["passed"] is False
    assert "Scientific & numerical consistency check" in result["text"]
    assert "0.500" in result["text"]


# ── F-ALIGN-WIRE / F-SCI / F-ISO7 on the streamed path ───────────────────────


class _StubBoundedCatalog:
    """Catalog stub that activates the bounded-corpus (corpus_v4_3_) branch."""

    def __init__(self) -> None:
        self.passages: list[dict] = []
        self.candidate_passages_info = {"corpus_version": "corpus_v4_3_minimum_retest_candidate"}


def _prepared(route: str, text: str, citations: list[dict]) -> dict:
    payload = {
        "citations": citations,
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


def _live_stream_engine(monkeypatch) -> tuple[answer_mod.Engine, dict]:
    """Engine whose provider streams one clean chunk; returns (engine, citation)."""
    cite = {
        "evidence_id": "S1",
        "label": "[S1: Alpha Paper, p.1]",
        "doc_id": "papers/alpha.pdf",
        "doc_title": "Alpha Paper",
        "source_kind": "verified_full_text_passage",
        "text_passage": "Alpha paging mechanics.",
        "url": "https://example.org/alpha.pdf",
        "page_number": 1,
    }
    monkeypatch.setattr(answer_mod, "_should_invoke_live_synthesis", lambda **kw: True)
    monkeypatch.setattr(answer_mod, "provider_config", lambda: {"provider": "xkiro", "model": "m"})
    monkeypatch.setattr(answer_mod, "fallback_config", lambda config: None)

    def _fake_stream(candidate, *args, **kwargs):
        yield "Alpha paging works [S1]. "

    monkeypatch.setattr(answer_mod, "stream_completion", _fake_stream)
    monkeypatch.setattr(
        answer_mod,
        "last_stream_outcome",
        lambda: {"status": "complete", "finish_reason": "stop"},
    )
    monkeypatch.setattr(answer_mod, "last_provider_error", lambda: None)
    eng = answer_mod.Engine()
    monkeypatch.setattr(eng, "catalog", _StubBoundedCatalog(), raising=False)
    return eng, cite


def _terminal_meta(raw: str) -> dict:
    _before, tail = raw.split("[STREAM_META:", 1)
    meta_json, _suffix = tail.split("]", 1)
    return json.loads(meta_json)


def test_stream_path_alignment_and_sci_gates_downgrade_and_ship_notices(monkeypatch):
    eng, cite = _live_stream_engine(monkeypatch)
    _fail_alignment(monkeypatch, missing=("gradient descent",))
    _fail_sci_audit(monkeypatch)
    prepared = _prepared("GRAPH_SYNTHESIS", "deterministic draft", citations=[cite])

    raw = "".join(eng.stream_chat("explain alpha", prepared=prepared))

    # Both gates disclose on the streamed path...
    assert "may not directly answer the question asked" in raw
    assert "Scientific & numerical consistency check" in raw
    # ...and the terminal status reflects the downgrades.
    tmeta = _terminal_meta(raw)
    assert tmeta["response_status"] == "PARTIAL"
    assert tmeta["math_validation_passed"] is False


def test_stream_path_terminal_meta_carries_replay_tail(monkeypatch):
    eng, cite = _live_stream_engine(monkeypatch)
    _pass_alignment(monkeypatch)
    _pass_sci_audit(monkeypatch)
    prepared = _prepared("GRAPH_SYNTHESIS", "deterministic draft", citations=[cite])

    raw = "".join(eng.stream_chat("explain alpha", prepared=prepared))
    tmeta = _terminal_meta(raw)

    assert tmeta["final_text"].strip()
    # F-ISO7: a sources tail exists for the cited record and is replayable.
    assert "**Sources:**" in tmeta["replay_tail"]
    assert "example.org/alpha.pdf" in tmeta["replay_tail"]
