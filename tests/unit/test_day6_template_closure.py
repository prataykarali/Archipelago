"""Day 6 §11 — template closure: T1-T10 used exactly where the spec assigns them.

The named risk: an earlier plan revision mapped **T7 onto mode 7 (prerequisite)**. T7 is
evidence-qualified exploration and belongs to **mode 8**. If that regresses, a turn that should
say "the corpus does not evidence this, here is a verified neighbour" instead dictates a
prerequisite chain — a wrong answer delivered confidently.
"""

from __future__ import annotations

from engine.intent_modes import NUMBERED_TEMPLATE_MODES, ResponseMode
from engine.response_templates_v2 import (
    TEMPLATES,
    guidance_for,
    template_for,
    template_id_for,
    templates_by_id,
)
import pytest

EXPECTED_CLOSURE: dict[str, ResponseMode] = {
    "T1": ResponseMode.FACTUAL_SINGLE,
    "T2": ResponseMode.MECHANISM,
    "T3": ResponseMode.MULTI_HOP,
    "T4": ResponseMode.COMPARATIVE,
    "T5": ResponseMode.CROSS_DOCUMENT,
    "T6": ResponseMode.RELATIONSHIP,
    "T7": ResponseMode.QUALIFIED_EXPLORATION,  # NOT prerequisite
    "T8": ResponseMode.PARTIAL_SUPPORT,
    "T9": ResponseMode.CONFLICT,
    "T10": ResponseMode.ABSTENTION,
}


def test_every_mode_has_a_template() -> None:
    assert set(TEMPLATES) == set(ResponseMode)


def test_numbered_templates_are_exactly_t1_to_t10() -> None:
    assert set(templates_by_id()) == set(EXPECTED_CLOSURE)


@pytest.mark.parametrize(("template_id", "mode"), sorted(EXPECTED_CLOSURE.items()))
def test_each_template_renders_its_assigned_mode(template_id: str, mode: ResponseMode) -> None:
    assert template_id_for(mode) == template_id
    assert TEMPLATES[mode].template_id == template_id


def test_t7_is_exploration_and_not_prerequisite() -> None:
    """The specific defect this file exists for."""
    assert templates_by_id()["T7"] is ResponseMode.QUALIFIED_EXPLORATION
    assert TEMPLATES[ResponseMode.PREREQUISITE].template_id == ""
    assert TEMPLATES[ResponseMode.QUALIFIED_EXPLORATION].template_id == "T7"


def test_modes_seven_and_twelve_have_no_numbered_template() -> None:
    for mode in (ResponseMode.PREREQUISITE, ResponseMode.CLARIFICATION):
        assert TEMPLATES[mode].template_id == "", f"{mode} must not claim a T-number"
        assert mode not in NUMBERED_TEMPLATE_MODES


def test_numbered_and_unumbered_modes_partition_the_twelve() -> None:
    numbered = {template.mode for template in TEMPLATES.values() if template.template_id}
    unnumbered = {template.mode for template in TEMPLATES.values() if not template.template_id}
    assert numbered | unnumbered == set(ResponseMode)
    assert numbered & unnumbered == set()
    assert len(unnumbered) == 2


def test_templates_are_structurally_usable() -> None:
    for template in TEMPLATES.values():
        assert template.title.strip()
        assert template.sections, f"{template.mode} has no sections"
        assert len(set(template.sections)) == len(template.sections), "duplicate section"
        assert template.guidance.strip()
        assert all(section.strip() for section in template.sections)


def test_guidance_names_every_section_it_requires() -> None:
    """A section the prompt does not ask for will not be written."""
    for template in TEMPLATES.values():
        guidance = guidance_for(template.mode)
        for section in template.sections:
            assert section in guidance, f"{section!r} missing from {template.mode} guidance"


def test_guidance_never_uses_passage_wording() -> None:
    """§1 applies to the instruction we send, not only to the text we render."""
    for template in TEMPLATES.values():
        assert "passage" not in guidance_for(template.mode).lower()


def test_unknown_mode_falls_back_to_abstention() -> None:
    assert template_for(99).mode is ResponseMode.ABSTENTION  # type: ignore[arg-type]
    assert template_id_for(99) == "T10"  # type: ignore[arg-type]
