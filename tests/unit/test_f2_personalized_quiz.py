"""Offline unit tests for personalized diagnostic MCQ quiz, roadmap & mastery graph."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any
from unittest.mock import MagicMock

import pytest

HOST_INF_DIR = Path(__file__).resolve().parents[2] / "host_inference"
if str(HOST_INF_DIR) not in sys.path:
    sys.path.insert(0, str(HOST_INF_DIR))

from engine import llm as provider_llm  # noqa: E402
from f2.inference import personalized_quiz  # noqa: E402


def _sample_query_result() -> dict[str, Any]:
    return {
        "query_text": "Transformer Architecture",
        "ui_badge": "VERIFIED",
        "coverage": {"coverage_class": "PARTIAL"},
        "sufficiency": {"verdict": "SUPPORTED", "p_sufficient": 0.85},
        "graph_navigation": {
            "prerequisites": [{"head": "Attention Mechanism"}, {"head": "Linear Algebra"}],
            "quarantined_audit_items": [],
        },
        "results": [
            {
                "unit_id": "u1",
                "title": "Dive into Deep Learning",
                "page_num": 2,
                "canonical_locator": "https://d2l.ai/chapter_attention/transformer.html",
                "text": "The Transformer uses scaled dot-product attention.",
            }
        ],
    }


@pytest.mark.unit
def test_quiz_abstained_when_gate_g2_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abstained queries suppress quiz LLM generation completely."""
    mock_post = MagicMock()
    monkeypatch.setattr(personalized_quiz.requests, "post", mock_post)
    monkeypatch.setenv("XKIRO_API_KEY", "test-key")
    res = personalized_quiz.generate_personalized_quiz(
        "CRISPR prime editing",
        query_result={"ui_badge": "CORPUS_GAP_OR_INSUFFICIENT"},
    )
    assert res["status"] == "ABSTAINED_GATE_G2"
    assert res["questions"] == []
    mock_post.assert_not_called()


@pytest.mark.unit
def test_quiz_live_generation_and_sanitization(monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid fenced JSON from XKIRO parses cleanly and strips HTML tags."""
    provider_llm.reset_circuit_breakers()
    monkeypatch.delenv("ARCHIPELAGO_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("XKIRO_API_KEY", "test-xkiro")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    raw = [
        {
            "concept": "Attention Mechanism",
            "difficulty": "foundational",
            "question": "<b>What</b> powers Transformer token weighting?",
            "options": {"A": "Self-attention", "B": "Hash join", "C": "B-Tree split", "D": "Paging"},
            "correct_option": "A",
            "explanation": "Self-attention weights token pairs.",
            "source_index": 1,
        }
    ]
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"choices": [{"message": {"content": f"```json\n{json.dumps(raw)}\n```"}}]}
    monkeypatch.setattr(personalized_quiz.requests, "post", MagicMock(return_value=resp))

    out = personalized_quiz.generate_personalized_quiz(
        "Transformer Architecture", query_result=_sample_query_result(), num_questions=1
    )
    assert out["status"] == "LIVE_GENERATED"
    assert out["provider"] == "xkiro"
    assert "<b>" not in out["questions"][0]["question"]
    assert out["questions"][0]["source_url"] == "https://d2l.ai/chapter_attention/transformer.html"


@pytest.mark.unit
def test_quiz_malformed_json_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-JSON provider output safely falls back to grounded deterministic MCQs."""
    provider_llm.reset_circuit_breakers()
    monkeypatch.setenv("XKIRO_API_KEY", "test-xkiro")
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"choices": [{"message": {"content": "sorry not json"}}]}
    monkeypatch.setattr(personalized_quiz.requests, "post", MagicMock(return_value=resp))

    out = personalized_quiz.generate_personalized_quiz(
        "Transformer Architecture", query_result=_sample_query_result(), num_questions=3
    )
    assert out["status"] == "DETERMINISTIC_FALLBACK"
    assert len(out["questions"]) == 3


@pytest.mark.unit
def test_evaluate_quiz_builds_gap_first_roadmap_and_graph() -> None:
    """Evaluation orders gaps before mastered prerequisites and marks graph statuses."""
    questions = [
        {"id": "q1", "concept": "Attention Mechanism", "correct_option": "A", "source_title": "D2L", "source_page": 2},
        {"id": "q2", "concept": "Linear Algebra", "correct_option": "C", "source_title": "MIT 18.06", "source_page": 1},
    ]
    res = personalized_quiz.evaluate_personalized_quiz(
        "Transformer Architecture",
        questions=questions,
        answers={"q1": "A", "q2": "B"},
    )
    assert res["score"] == "1/2"
    assert res["mastery_tier"] == "TARGETED_REMEDIATION"
    assert [s["status"] for s in res["roadmap"]] == ["REMEDIATE", "MASTERED", "TARGET_GOAL"]
    assert res["roadmap"][0]["concept"] == "Linear Algebra"
    statuses = {n["data"]["id"]: n["data"]["mastery_status"] for n in res["personalized_graph"]["nodes"]}
    assert statuses["target_goal"] == "TARGET"
    assert statuses["prereq_1"] == "MASTERED"
    assert statuses["prereq_2"] == "GAP"
