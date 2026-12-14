"""Post-test failure investigation & repair regression tests (F-01 through F-07)."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from flask import Flask
import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
HOST_ROOT = ROOT / "host_inference"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

from engine import answer as answer_mod  # noqa: E402
from engine import evidence_selection, llm  # noqa: E402
from hostapp.routes import chat as chat_routes  # noqa: E402


def _unpack_stream(chunks: list[str]) -> tuple[dict, str, dict | None]:
    raw = "".join(chunks)
    meta_str, rest = raw.split(chat_routes.STREAM_MARKER, 1)
    payload = json.loads(meta_str)
    terminal_meta = None
    if "[STREAM_META:" in rest:
        before, tail = rest.split("[STREAM_META:", 1)
        json_str, _after = tail.split("]", 1)
        terminal_meta = json.loads(json_str)
        rest = before
    return payload, rest.strip(), terminal_meta


def test_f01_student_academic_questions_not_intercepted_as_research_runs() -> None:
    """F-01: Ordinary academic questions with 'citations' bypass staff Research Intelligence gate."""
    app = Flask(__name__)
    os_f = (
        "Provide serving-eligible V5 citations from Hailperin's Operating Systems and "
        "Middleware (HAILPERIN-OSM-REV131) or OSTEP to explain virtual memory TLB miss handling."
    )
    with app.test_request_context("/api/chat", method="POST", json={"query": os_f}):
        from flask import request

        request.archipelago_principal = {"id": "student-1", "role": "student"}
        assert chat_routes._research_run_reply({}, os_f, []) is None

    # Explicit student attempt to access staff saved runs / collection MUST still be denied.
    with app.test_request_context(
        "/api/chat", method="POST", json={"query": "Show my saved runs in Research Intelligence"}
    ):
        from flask import request

        request.archipelago_principal = {"id": "student-1", "role": "student"}
        denied = chat_routes._research_run_reply({}, "Show my saved runs in Research Intelligence", [])
        assert denied is not None
        assert "RESEARCH_RESTRICTED" in denied


def test_f01_f02_v5_serving_and_unindexed_queries_abstain_honestly(monkeypatch) -> None:
    """F-01 & F-02: M72-OS-F and M72-DBMS-A abstain without false permission or fabricated citations."""
    monkeypatch.setenv("ARCHIPELAGO_OPEN_ACCESS_ONLY", "1")
    monkeypatch.delenv("XKIRO_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    eng = answer_mod.Engine()
    os_f = (
        "Provide serving-eligible V5 citations from Hailperin's Operating Systems and "
        "Middleware (HAILPERIN-OSM-REV131) or OSTEP to explain virtual memory TLB miss handling."
    )
    res_f = eng.answer(os_f)
    pf = res_f["payload"]
    assert pf["response_status"] == "INSUFFICIENT"
    assert pf["citations"] == []
    assert pf["evidence_backed"] is False
    assert "HAILPERIN-OSM-REV131" in res_f["text"] or "serving-eligible" in res_f["text"].lower()

    dbms_a = (
        "In conjunctive query repair based on user feedback, how are the "
        "containment-of-difference and edit-distance proximity pre-orders formally defined?"
    )
    res_a = eng.answer(dbms_a)
    pa = res_a["payload"]
    assert pa["response_status"] == "INSUFFICIENT"
    assert pa["citations"] == []
    assert pa["evidence_backed"] is False


def test_f03_non_anchor_modifier_guard_blocks_off_topic_btree_and_ungrounded_llm(monkeypatch) -> None:
    """F-03: M72-DBMS-B must not attach SQLite B+tree passages or invoke ungrounded LLM synthesis."""

    class _StubCatalog:
        def __init__(self) -> None:
            self.passages = [
                {
                    "doc_id": "d14_10_reingest/database/sqlite_internals.pdf",
                    "passage_id": "sqlite_btree_1",
                    "page": 4,
                    "domain": "Database Systems",
                    "text": (
                        "SQLite uses a B+ tree table layout where interior pages store separator keys "
                        "and leaf pages store sequential records for O(log N) range scans."
                    ),
                }
            ]
            self.candidate_passages_info = {"corpus_version": "corpus_v4_3_minimum_retest_candidate"}

    dbms_b = (
        "How do one-dimensional learned indexes reframe range/point query lookup as "
        "cumulative-rank approximation, and how do their data-dependent guarantees differ from "
        "B+tree worst-case bounds?"
    )
    # Off-topic query sharing only anchor "B+ Tree" must return zero citations.
    off_topic = evidence_selection.select_catalog_passages(
        _StubCatalog(), dbms_b, concept_label="B+ Tree", anchor_cid="b_plus_tree"
    )
    assert off_topic == []

    # Focused B+ Tree range-scan query must still retrieve the SQLite passage cleanly.
    on_topic = evidence_selection.select_catalog_passages(
        _StubCatalog(),
        "How do SQLite B+ tree interior pages and leaf pages support range scans?",
        concept_label="B+ Tree",
        anchor_cid="b_plus_tree",
    )
    assert len(on_topic) == 1

    # Negative test: stream_chat on INSUFFICIENT + unbacked response must NOT call provider synthesis.
    monkeypatch.setenv("ARCHIPELAGO_OPEN_ACCESS_ONLY", "1")
    monkeypatch.setattr(answer_mod, "provider_config", lambda: {"provider": "xkiro", "model": "cohere/command-a"})
    called = []

    def _forbid_stream(*args, **kwargs):
        called.append(True)
        return iter([])

    monkeypatch.setattr(answer_mod, "stream_completion", _forbid_stream)
    eng = answer_mod.Engine()
    res_b = eng.answer(dbms_b)
    payload_b, body_b, terminal_b = _unpack_stream(list(eng.stream_chat(dbms_b, prepared=res_b)))
    assert called == []
    assert payload_b["evidence_backed"] is False
    assert payload_b["citations"] == []
    assert "abstaining" in body_b.lower() or "no record" in body_b.lower()
    assert terminal_b is not None and terminal_b["stream_status"] == "complete"


def test_f04_finish_reason_handling_and_incomplete_stream_metadata(monkeypatch) -> None:
    """F-04: Extended finish reasons complete cleanly; incomplete_stream reports grounded_passages=0."""
    assert {"stop", "end_turn", "end_of_turn", "complete", "completed", "eos", "stop_sequence"} <= llm._NORMAL_FINISH_REASONS

    # Check SSE stream parser handles stop_reason / completed finish reason without incomplete_eof
    sse_lines = [
        b'data: {"choices":[{"delta":{"content":"Hello"},"finish_reason":null}]}\n',
        b'data: {"choices":[{"delta":{"content":" world"},"stop_reason":"completed"}]}\n',
        b"data: [DONE]\n",
    ]

    class _FakeResp:
        status_code = 200
        raw = None

        def iter_content(self, chunk_size=None):
            yield from sse_lines

        def close(self):
            pass

    monkeypatch.setattr(llm.requests, "post", lambda *a, **kw: _FakeResp())
    cfg = {"provider": "xkiro", "model": "cohere/command-a", "key": "sk-test-key-0000", "base_url": "https://example.invalid"}
    tokens_out = list(llm.stream_completion(cfg, "ctx", "q"))
    assert "".join(tokens_out) == "Hello world"
    outcome = llm.last_stream_outcome()
    assert outcome is not None and outcome["status"] == "complete"
    assert outcome["finish_reason"] == "completed"

    # Simulate partial stream ending with incomplete_eof -> grounded_passages must be 0
    monkeypatch.setenv("ARCHIPELAGO_OPEN_ACCESS_ONLY", "1")
    eng = answer_mod.Engine()
    prepared = {
        "route": "GRAPH_SYNTHESIS",
        "contract": "GRAPH_SYNTHESIS",
        "text": "A TLB caches virtual-to-physical page table translations [S1].",
        "payload": {
            "route": "GRAPH_SYNTHESIS",
            "response_status": "SUPPORTED",
            "evidence_backed": True,
            "citations": [
                {
                    "evidence_id": "S1",
                    "doc_id": "ostep_three_easy_pieces/08_Paging.pdf",
                    "title": "OSTEP Paging",
                    "page": 4,
                    "page_number": 4,
                    "url": "/read?doc=ostep&page=4",
                    "source_kind": "verified_full_text_passage",
                    "text_passage": "The TLB caches address translations.",
                }
            ],
            "trace": {"grounded_passages": 1, "graph_hops": 1},
            "logs": [],
        },
        "anchor": None,
        "extra": {},
        "intent_category": "GRAPH_SYNTHESIS",
        "evidence_retrieval_ms": 1.0,
    }
    monkeypatch.setattr(answer_mod, "provider_config", lambda: cfg)
    monkeypatch.setattr(answer_mod, "_should_invoke_live_synthesis", lambda **kw: True)
    monkeypatch.setattr(answer_mod, "stream_completion", lambda *a, **kw: iter(["Partial answer "]))
    monkeypatch.setattr(answer_mod, "last_stream_outcome", lambda: {"status": "incomplete_eof", "finish_reason": None})
    monkeypatch.setattr(answer_mod, "last_provider_error", lambda: None)

    chunks = list(eng.stream_chat("What is a Translation Lookaside Buffer?", prepared=prepared))
    _p, body, tmeta = _unpack_stream(chunks)
    assert "[STREAM_INCOMPLETE:incomplete_eof]" in body
    assert tmeta is not None
    assert tmeta["stream_status"] == "incomplete_stream"
    assert tmeta["grounded_passages"] == 0
    assert tmeta["evidence_backed"] is False


def test_f05_f06_f07_frontend_guards_and_no_bright_yellow_ui() -> None:
    """F-05, F-06, F-07 + no bright yellow UI across served UI files."""
    send_js = (HOST_ROOT / "ui/js/08-send-message.js").read_text(encoding="utf-8")
    assert "isDiagnosticExportAllowed()" in send_js
    assert "requestStartPerf" in send_js
    assert "!isRestrictedOrInsufficient && !isIncompleteStream" in send_js

    export_js = (HOST_ROOT / "ui/js/23-followups-export.js").read_text(encoding="utf-8")
    assert "function isDiagnosticExportAllowed()" in export_js
    assert "['faculty', 'librarian', 'administrator']" in export_js

    topo_js = (HOST_ROOT / "ui/js/11-populate-topology.js").read_text(encoding="utf-8")
    assert "EXPLICIT_ROADMAP_QUERY_RE" in topo_js
    assert 'fixture-inspector-graph-caveat' in topo_js
    assert "#fbbf24" not in topo_js
    assert "bg-amber-950" not in topo_js

    ops_html = (HOST_ROOT / "ui/fragments/chat-operations.html").read_text(encoding="utf-8")
    assert "bg-amber-950" not in ops_html
    assert "text-amber-200" not in ops_html

    roadmap_js = (HOST_ROOT / "ui/js/21-generate-roadmap.js").read_text(encoding="utf-8")
    assert "bg-amber-950" not in roadmap_js

    inspector_js = (HOST_ROOT / "ui/js/15-inspector.js").read_text(encoding="utf-8")
    assert "Fixture Nav Hops" in inspector_js
    assert "0 validated records (unvalidated partial stream)" in inspector_js
    assert "bg-amber-500" not in inspector_js
    assert "text-amber-300" not in inspector_js
    assert "text-amber-400" not in inspector_js

    markers_js = (HOST_ROOT / "ui/js/stream-markers.js").read_text(encoding="utf-8")
    assert "'grounded_passages'" in markers_js
    assert "'evidence_backed'" in markers_js
