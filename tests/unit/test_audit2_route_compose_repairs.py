"""Regression tests for the audit phase-2 route/compose/render repairs.

Covers F-B1 (prerequisite learning sequence), F-B2 (graph-label protection in
``preserve_special_terms``), F-B3 (near-homonym collapse "B Tree" vs "B+ Tree"),
F-B4 (honest generic matrix fallback), F-B8 (diagnostic rooted at the
prerequisite), and F-ISO4 (frontend marker split leak in stream-markers.js).
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "host_inference") not in sys.path:
    sys.path.append(str(REPO_ROOT / "host_inference"))

from engine.graph import LibraryGraph  # noqa: E402

FIXTURE_GRAPH_PATH = REPO_ROOT / "host_inference" / "fixtures" / "okf_graph_v2_d14.json"
MARKERS_JS = REPO_ROOT / "host_inference" / "ui" / "js" / "stream-markers.js"
MARKERS_JS_MIRROR = REPO_ROOT / "ui" / "chat" / "js" / "stream-markers.js"


class _StubCatalog:
    def reply(self, _query: str):
        return None


class _FixtureEngine:
    """Minimal engine stub around the real fixture graph."""

    def __init__(self, graph: LibraryGraph) -> None:
        self.graph = graph
        self.catalog = _StubCatalog()

    def pearson_line(self, _cid: str) -> str:
        return ""


@pytest.fixture(scope="module")
def fixture_graph() -> LibraryGraph:
    return LibraryGraph(FIXTURE_GRAPH_PATH, allow_env_override=False)


@pytest.fixture()
def engine(fixture_graph) -> _FixtureEngine:
    return _FixtureEngine(fixture_graph)


# ── F-B1: prerequisite questions render a learning sequence ──────────────────


@pytest.mark.unit
@pytest.mark.parametrize(
    "question",
    [
        "What are the prerequisites for studying B+ Tree?",
        "What is the prerequisite for studying B+ Trees?",
    ],
)
def test_prereq_question_renders_learning_sequence(engine, question: str) -> None:
    from engine.route_logic import route

    engine.graph._query = question
    route_name, text, anchor, _extra = route(engine, question)
    assert route_name == "PREREQ_SEQUENCE"
    assert anchor == "b_plus_tree"
    # The fixture graph stores b_plus_tree --REQUIRES--> b_tree, so the
    # sequence must contain more than one node and must not be self-referential.
    assert "**B Tree**" in text
    assert "**B+ Tree**" in text
    assert text.index("**B Tree**") < text.index("**B+ Tree**")  # prereq first
    # Honest pending-review labelling, reused from the compose lineage wording.
    assert "pending review" in text.lower()
    assert "indexed catalog graph structure" in text


def test_prereq_sequence_without_edges_is_honest(engine) -> None:
    from engine.compose import prerequisite_sequence

    engine.graph._query = "What are the prerequisites for studying B Tree?"
    text = prerequisite_sequence(engine, "b_tree")
    # b_tree has no stored prerequisite edges: say so instead of inventing steps.
    assert "No prerequisite edges are stored for B Tree" in text


# ── F-B2: a distinct graph label is never rewritten to "B+ Tree" ─────────────


def test_preserve_special_terms_keeps_distinct_graph_label(engine) -> None:
    from engine.compose import matrix, synthesis
    from engine.render import preserve_special_terms

    engine.graph._query = "Explain B+ tree indexing and B Tree"
    query = engine.graph._query
    labels = frozenset(engine.graph.label(cid) for cid in engine.graph.nodes)
    # Unit level: the label "B Tree" is protected, unknown text still rewrites.
    assert preserve_special_terms("B Tree", query, labels) == "B Tree"
    assert preserve_special_terms("a B Tree stub", query, labels) == "a B Tree stub"
    assert preserve_special_terms("plain B Tree", query) == "plain B+ Tree"

    # Synthesis of the genuinely different node keeps its own label.
    synth = synthesis(engine, "b_tree")
    assert "**B Tree.**" in synth
    assert "B+ Tree.**" not in synth.split("\n")[0]

    # Matrix header keeps both distinct labels.
    text = matrix(engine, "b_tree", "b_plus_tree")
    header = text.splitlines()[0]
    assert "B Tree" in header and "B+ Tree" in header
    assert "B+ Tree × B+ Tree" not in header


# ── F-B3: "Compare B Tree and B+ Tree" resolves two distinct nodes ───────────


def test_resolve_fragment_prefers_exact_label(engine) -> None:
    from engine.compose import resolve_fragment

    assert resolve_fragment(engine, "B Tree") == ("b_tree", True)
    assert resolve_fragment(engine, "B Trees") == ("b_tree", True)
    assert resolve_fragment(engine, "B+ Tree") == ("b_plus_tree", True)


def test_compare_b_tree_b_plus_tree_no_homonym_collapse(engine) -> None:
    from engine.route_logic import route

    question = "Compare B Tree and B+ Tree"
    engine.graph._query = question
    route_name, text, anchor, _extra = route(engine, question)
    assert route_name == "CROSS_DOMAIN"
    assert anchor == "b_tree"
    header = text.splitlines()[0]
    assert "B Tree" in header and "B+ Tree" in header
    # The old false claim must be gone: B Tree IS indexed.
    assert "not fully indexed" not in text
    assert "foundational academic topics" not in text


def test_resolve_fragment_rejects_mismatched_rank_fallback() -> None:
    """Rank fallback is rejected when the graph label differs from the fragment."""

    class _Graph:
        nodes = {"alpha_node": {"label": "Alpha Node"}, "beta_node": {"label": "Beta Node"}}

        def phrase_hits(self, _q):
            return []

        def rank(self, _q, top_k=5):
            return [(0.9, "beta_node")]

        def label(self, cid):
            return self.nodes[cid]["label"]

    from engine.compose import resolve_fragment

    engine = type("_E", (), {"graph": _Graph()})()
    # "Beta Node" fragment: rank hits beta_node, label matches -> accepted.
    assert resolve_fragment(engine, "Beta Node") == ("beta_node", True)
    # "Gamma Node" fragment: rank still proposes beta_node, label differs -> rejected.
    assert resolve_fragment(engine, "Gamma Node") == (None, False)


# ── F-B4: generic matrix fallback placeholders are per-axis and honest ───────


def test_generic_matrix_fallback_placeholders_are_per_axis(fixture_graph) -> None:
    from engine.compose import matrix

    engine = _FixtureEngine(fixture_graph)
    engine.graph._query = "Compare clustered index and range scan"
    text = matrix(engine, "clustered_index", "range_scan")
    assert f"Not evidenced in the indexed corpus for Clustered Index" in text
    assert f"Not evidenced in the indexed corpus for Range Scan" in text
    # The two columns no longer carry identical placeholder text.
    rows = [
        line
        for line in text.splitlines()
        if line.startswith("| ") and not line.startswith("| ---")
    ]
    assert len(rows) == 5
    for row in rows[1:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert cells[1] != cells[2]


def test_generic_matrix_citations_only_for_summary_backed_cells() -> None:
    """Placeholder cells carry no citations; summary-backed cells keep theirs."""

    class _Graph:
        nodes = {
            "with_summary": {"label": "With Summary", "summary": "An indexed summary."},
            "no_summary": {"label": "No Summary", "summary": ""},
        }

        _query = "Compare With Summary and No Summary"

        def label(self, cid):
            return self.nodes[cid]["label"]

        def citation(self, cid, index=1):
            return f"[S{index}: {cid}-doc]" if self.nodes[cid]["summary"] else ""

    from engine.compose import matrix

    engine = type("_E", (), {"graph": _Graph()})()
    text = matrix(engine, "with_summary", "no_summary")
    assert "Not evidenced in the indexed corpus for No Summary" in text
    assert "[S1: with_summary-doc]" in text  # summary-backed cell keeps its cite
    assert "[S2: no_summary-doc]" not in text  # placeholder cell is uncited


# ── F-B8: before/first diagnostic roots at the immediate prerequisite ────────


def test_diagnostic_intro_roots_at_prerequisite(engine) -> None:
    from engine.diagnostics import diagnostic_intro

    engine.graph._query = "I want to learn B+ trees, what should I study first?"
    text = diagnostic_intro(engine, "b_plus_tree")
    assert "Diagnostic checkpoint for B Tree." in text
    assert "Diagnostic checkpoint for B+ Tree." not in text


def test_diagnostic_intro_falls_back_to_anchor_without_prereqs(engine) -> None:
    from engine.diagnostics import diagnostic_intro

    engine.graph._query = "I want to learn B trees, what should I study first?"
    # b_tree has no stored prerequisite edges: the anchor stays the root.
    text = diagnostic_intro(engine, "b_tree")
    assert "Diagnostic checkpoint for B Tree." in text


# ── F-ISO4: splitSafeStreamChunk holds back long partial marker frames ───────


@pytest.mark.unit
def test_split_safe_stream_chunk_holds_partial_marker_frames() -> None:
    assert MARKERS_JS.read_text(encoding="utf-8") == MARKERS_JS_MIRROR.read_text(
        encoding="utf-8"
    ), "stream-markers.js mirror drift"
    node_script = f"""
import {{ splitSafeStreamChunk, extractStreamStatusMarkers }} from 'file://{MARKERS_JS}';
const longMeta = '[STREAM_META:{{"request_id":"abc","trace":{{"note":"' + 'x'.repeat(900) + '"}}}}]';
const pieces = ['Answer text. ' + longMeta.slice(0, 300), longMeta.slice(300)];
let buf = '';
let rawReady = '';
let partialLeak = false;
let heldFromStart = false;
for (const p of pieces) {{
  buf += p;
  const r = splitSafeStreamChunk(buf, {{ finalFlush: false }});
  // A ready slice may only ever contain a marker frame once it is complete;
  // a partial [STREAM_META: frame must stay in the remainder.
  if (r.ready.includes('[STREAM_META') && !r.ready.endsWith('}}]')) partialLeak = true;
  heldFromStart = heldFromStart || (buf.includes('[STREAM_META:') && r.remainder.startsWith('[STREAM_META:'));
  rawReady += r.ready;
  buf = r.remainder;
}}
const fin = splitSafeStreamChunk(buf, {{ finalFlush: true }});
rawReady += fin.ready;
const cleaned = extractStreamStatusMarkers(rawReady).cleaned;
const fullFrameArrived = rawReady.includes(longMeta);

// A long partial [STAGE_EVENT: frame is held back too.
const stage = '[STAGE_EVENT:{{"stage":"' + 'y'.repeat(700) + '"}}]';
const rStage = splitSafeStreamChunk('Body. ' + stage.slice(0, 200));
const stageHeld = !rStage.ready.includes('[STAGE_EVENT') && rStage.remainder.startsWith('[STAGE_EVENT:');

// Short plain bracket behavior (512 guard) is preserved.
const short = splitSafeStreamChunk('hi [STREA');
const shortOk = short.ready === 'hi ' && short.remainder === '[STREA';

// Plain text without brackets flows straight through.
const plain = splitSafeStreamChunk('no brackets here');

// The hold-back is capped: a frame longer than 64KB is released, not buffered forever.
const huge = '[STREAM_META:{{"pad":"' + 'z'.repeat(70000) + '"}}]';
const rHuge = splitSafeStreamChunk('body ' + huge);
const capped = rHuge.ready === 'body ' + huge && rHuge.remainder === '';

console.log(JSON.stringify({{ partialLeak, heldFromStart, fullFrameArrived, stageHeld, shortOk, plainReady: plain.ready, capped, cleaned }}));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    data = json.loads(proc.stdout.strip())
    assert data["partialLeak"] is False, "partial marker JSON leaked into the rendered answer"
    assert data["heldFromStart"] is True, "long partial frame was not held back"
    assert data["fullFrameArrived"] is True, "complete frame was lost"
    assert data["cleaned"] == "Answer text. "
    assert data["stageHeld"] is True
    assert data["shortOk"] is True
    assert data["plainReady"] == "no brackets here"
    assert data["capped"] is True
