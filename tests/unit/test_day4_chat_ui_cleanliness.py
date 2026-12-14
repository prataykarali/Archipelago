"""Day 4 invariants: §1 no passage wording, §8 no graph/sources panel, §14 video guard.

These are regression locks, not style checks. They fail if a future change reintroduces
a passage-based user-facing message, a visible graph tab, a separate sources rail, or the
pause call that stops the librarian clip.
"""

from __future__ import annotations

from pathlib import Path
import re

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVED = REPO_ROOT / "host_inference/ui"
MIRROR = REPO_ROOT / "ui/chat"

# Phrases a user could actually read. Internal identifiers (passage_id, class names,
# the `type: 'passage'` discriminator) are deliberately allowed: renaming them would
# break the trace schema and is out of scope.
FORBIDDEN_VISIBLE = (
    "not found in passage",
    "no passage text",
    "failed to load passage",
    "cited passage",
    "verified full-text passage",
    "relevant supporting passage",
    "passage located",
    "resources & sources",
)


def _ui_text(tree: Path) -> str:
    parts: list[str] = []
    for pattern in ("*.html", "js/*.js", "fragments/*.html"):
        for path in tree.glob(pattern):
            parts.append(path.read_text(errors="ignore"))
    return "\n".join(parts)


def test_no_visible_passage_wording() -> None:
    text = _ui_text(SERVED).lower()
    offences = [phrase for phrase in FORBIDDEN_VISIBLE if phrase in text]
    assert not offences, f"user-visible passage wording reintroduced: {offences}"


def test_graph_tab_restored_with_fixture_caveat() -> None:
    html = (SERVED / "fragments/chat-operations.html").read_text()
    assert "inspector-tab-btn-graph" in html, "graph tab button missing from inspector"
    assert "UNVERIFIED FIXTURE — UI NAVIGATION ONLY — 0 V5 ACCEPTED SEMANTIC EDGES" in html
    inspector = (SERVED / "js/15-inspector.js").read_text()
    assert "'graph'" in inspector.split("TAB_IDS =", 1)[1].split(";", 1)[0], (
        "graph is missing from the inspector tab rotation"
    )


def test_no_separate_sources_panel_is_rendered() -> None:
    highlights = (SERVED / "js/02--kw-highlights.js").read_text()
    assert "rail.className = 'evidence-rail" not in highlights, (
        "the separate 'Resources & Sources' rail is being rendered again"
    )
    html = (SERVED / "fragments/chat-operations.html").read_text()
    assert 'id="inspector-evidence-section" class="hidden' in html, (
        "the separate evidence section is visible again"
    )
    # Second panel, caught by the EGM goldfish audit: the per-answer
    # "Sources & Resources (N)" details block built by wrapLibraryInventorySection.
    wrap = (SERVED / "js/03-wrap-library-inventory-secti.js").read_text()
    assert "const SEPARATE_SOURCES_PANEL_ENABLED = false;" in wrap, (
        "the second sources panel is enabled again"
    )
    assert "SEPARATE_SOURCES_PANEL_ENABLED && otherSources.length" in wrap, (
        "the sources details block is rendered unconditionally again"
    )


def test_in_chat_graph_cards_are_off_by_default() -> None:
    topology = (SERVED / "js/11-populate-topology.js").read_text()
    assert "window.showGraphCards = false;" in topology, (
        "in-chat graph cards are being rendered by default again (§8)"
    )
    html = (SERVED / "fragments/chat-operations.html").read_text()
    assert 'id="inspector-pane-graph" class="hidden' in html, (
        "the graph pane is visible on first paint again (§8)"
    )


def test_librarian_clip_is_not_paused_on_hide() -> None:
    origin = (SERVED / "js/00-current-origin.js").read_text()
    hide_block = origin.split("function hideStickyAvatar", 1)[1].split("function ", 1)[0]
    assert "pauseAvatarRoot(sticky)" not in hide_block, "hideStickyAvatar pauses the clip again"
    assert "_guardAvatarPlayback" in origin, "the paused-clip guard was removed"


def test_graph_toggles_are_not_visible() -> None:
    html = (SERVED / "index.html").read_text()
    assert 'id="toggle-graph-card-btn"' in html, "header toggle markup vanished (should be hidden)"
    assert 'id="toggle-graph-card-btn" onclick="toggleGraphCardsSetting()" class="hidden' in html, (
        "the header graph toggle is visible again (§8)"
    )
    assert 'class="hidden flex items-center justify-between p-2 rounded-xl' in html, (
        "the sidebar Concept Graph card is visible again (§8)"
    )


def test_personalized_graph_card_respects_the_flag() -> None:
    card = (SERVED / "js/16-render-personalized-graph-ca.js").read_text()
    assert "if (window.showGraphCards !== true) return;" in card, (
        "the post-quiz personalized graph card renders unconditionally again (§8)"
    )


def test_export_heading_has_no_passage_wording() -> None:
    export = (SERVED / "js/23-followups-export.js").read_text()
    assert "## Passage IDs" not in export, "the evidence export reintroduced a passage heading"
    assert "## Source IDs" in export


@pytest.mark.parametrize(
    "relative",
    [
        "js/02--kw-highlights.js",
        "js/15-inspector.js",
        "js/00-current-origin.js",
        "js/16-render-personalized-graph-ca.js",
        "js/23-followups-export.js",
        "index.html",
        "fragments/chat-operations.html",
    ],
)
def test_mirror_parity(relative: str) -> None:
    served = (SERVED / relative).read_text()
    mirror = (MIRROR / relative).read_text()
    assert served == mirror, f"{relative} differs between the served tree and ui/chat"


# The browser gate caught what these source scans had missed: provenance.py renders its
# evidence labels into #retrieval-mode-indicator and the inspector trace, so a scan that
# only read ui/ was blind to them. These two tests close that gap at the engine layer.
_ENGINE = REPO_ROOT / "host_inference/engine"


def test_engine_label_maps_expose_no_passage_wording() -> None:
    """§1 — the evidence labels the UI prints must not say 'passage'."""
    src = (_ENGINE / "provenance.py").read_text()
    # Drop docstrings (they document the concept and are never rendered), then keep only
    # single-line literals that are not identifier-shaped: `PROVENANCE_NO_PASSAGE` and
    # `RELEVANT_SUPPORTING_PASSAGE` are stable contract keys, not copy.
    code = re.sub(r'""".*?"""', "", src, flags=re.DOTALL)
    human = [
        value
        for value in re.findall(r'"([^"\n]+)"', code)
        if not re.fullmatch(r"[A-Za-z0-9_]+", value)
    ]
    offenders = [value for value in human if "passage" in value.lower()]
    assert not offenders, f"user-visible passage wording reintroduced: {offenders}"


def test_engine_trace_badges_are_passage_free() -> None:
    """The badges/modes built inline in build_grounding_trace are rendered verbatim."""
    src = (_ENGINE / "provenance.py").read_text()
    for phrase in (
        "Relevant supporting passage",
        "Retrieved passage",
        "Available Full-Text Passages",
        "No full-text passage evidence",
        "supporting full-text passage",
        "No graph match or supporting passage",
    ):
        assert phrase not in src, f"trace badge reverted to passage wording: {phrase!r}"
