"""Day 6 §10 — the 36-query golden set: structure and offline replay.

Two jobs:

1. **Coverage.** Exactly three queries per mode, all twelve modes, unique questions. A mode
   with no query is a mode nobody will notice when it breaks.
2. **Replay.** Each entry carries the evidence profile it is expected to produce, so the
   priority table can be exercised end to end *offline* and deterministically. The live run
   (`scripts/cleansing/day6_gate.py`) is corroboration; this is the gate that can fail fast.

Keeping `evidence` in the YAML rather than deriving it in the test is deliberate: the
expectation stays reviewable. If a profile looks wrong for its question, the mode is wrong
even when the policy faithfully returns it.
"""

from __future__ import annotations

from pathlib import Path

from engine.intent_modes import EvidenceProfile, ResponseMode
from engine.response_policy import decide
from engine.response_templates_v2 import template_id_for
import pytest
import yaml

GOLDEN_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "golden_queries.yaml"
ENTRIES: list[dict[str, object]] = yaml.safe_load(GOLDEN_PATH.read_text(encoding="utf-8"))

MODES = list(ResponseMode)


def _profile(entry: dict[str, object]) -> EvidenceProfile:
    evidence = entry.get("evidence") or {}
    assert isinstance(evidence, dict)
    return EvidenceProfile(**evidence)


def test_file_is_not_empty_and_every_entry_is_well_formed() -> None:
    assert len(ENTRIES) == 36, f"expected 36 golden queries, found {len(ENTRIES)}"
    for entry in ENTRIES:
        assert str(entry.get("question") or "").strip(), "every query needs a question"
        assert int(entry["expected_mode"]) in {int(mode) for mode in MODES}  # type: ignore[arg-type]
        assert entry.get("evidence"), f"query needs an evidence profile: {entry.get('question')}"


def test_questions_are_unique() -> None:
    questions = [str(entry["question"]) for entry in ENTRIES]
    assert len(set(questions)) == len(questions), "duplicate golden query"


def test_exactly_three_queries_per_mode() -> None:
    counts: dict[int, int] = {}
    for entry in ENTRIES:
        mode = int(entry["expected_mode"])  # type: ignore[arg-type]
        counts[mode] = counts.get(mode, 0) + 1
    assert sorted(counts) == [int(mode) for mode in MODES], "every mode must be represented"
    for mode, count in counts.items():
        assert count == 3, f"mode {mode} has {count} queries, expected 3"


@pytest.mark.parametrize("entry", ENTRIES, ids=[str(e["question"])[:40] for e in ENTRIES])
def test_offline_replay_selects_the_expected_mode(entry: dict[str, object]) -> None:
    expected = ResponseMode(int(entry["expected_mode"]))  # type: ignore[arg-type]
    decision = decide(_profile(entry))
    assert decision.mode is expected, (
        f"{entry['question']!r} -> mode {int(decision.mode)} ({decision.mode.name}) "
        f"via priority {decision.rule_priority}: {decision.rationale}; expected {expected.name}"
    )


def test_modes_seven_and_twelve_replay_without_a_numbered_template() -> None:
    for entry in ENTRIES:
        mode = ResponseMode(int(entry["expected_mode"]))  # type: ignore[arg-type]
        template = template_id_for(mode)
        if mode in (ResponseMode.PREREQUISITE, ResponseMode.CLARIFICATION):
            assert template == "", f"{mode.name} must not carry a numbered template"
        else:
            assert template.startswith("T"), f"{mode.name} must carry a T-number"
