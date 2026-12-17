"""F3/F4 regression: honest chat-stream stage events and manifest-derived graph contribution.

The live chat path is the legacy Engine (``Engine.answer``/``stream_chat``): the
I1-I9 InferencePipeline never runs, so its ``[STAGE_EVENT]`` markers must report
``skipped`` on the ``legacy_engine`` path instead of a fabricated ``done``, and
``graph_contribution`` must follow the runtime manifest in both directions.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, ClassVar
import sys

from flask import Flask
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from cache_service import CacheMetrics, CacheService, RequestDeduplicator  # noqa: E402
import hostapp.routes.chat as chat_module  # noqa: E402
from hostapp.context import AppContext  # noqa: E402
from hostapp.routes.chat import STREAM_MARKER, register  # noqa: E402

STAGE_EVENT_RE = re.compile(r"\[STAGE_EVENT:(\{[^\n]*\})\]")


class _FakeManifest:
    def __init__(self, accepted: int) -> None:
        self.v5_accepted_semantic_edges = accepted
        self.v5_serving_eligible_passages = accepted * 10

    @property
    def allow_verified_graph_hops(self) -> bool:
        return self.v5_accepted_semantic_edges > 0


class _FakeEngine:
    graph_tag = "okf-610"

    class graph:
        graph_version = "v2_d14"
        corpus_source = "fixture"
        nodes: ClassVar[dict[str, Any]] = {}

    class catalog:
        candidate_passages_info: ClassVar[dict[str, Any]] = {"sha256": "deadbeef" * 8}

    def answer(self, query: str) -> dict[str, Any]:
        return {
            "route": "CONCEPT",
            "text": "Paging maps virtual pages to frames.",
            "payload": {"citations": [], "trace": {"retrieval_mode": "hybrid"}},
            "evidence_retrieval_ms": 5.0,
        }

    def stream_chat(self, query: str, **kwargs: Any):
        prepared = kwargs.get("prepared") or self.answer(query)
        payload = dict(prepared["payload"])
        payload["provider"] = "deterministic"
        yield json.dumps(payload) + STREAM_MARKER
        yield "Paging maps virtual pages to frames."
        yield "\n[STREAM_META:" + json.dumps(
            {
                "provider_status": "not_invoked",
                "fallback_reason": None,
                "stream_status": "complete",
            }
        ) + "]\n"


class _FakeAuth:
    def required(self) -> bool:
        return False


def _client() -> Any:
    app = Flask(__name__)
    ctx = AppContext(
        engine=_FakeEngine(),
        auth=_FakeAuth(),
        limiter=None,
        inventory=None,
        cache_service=CacheService(),
        cache_metrics=CacheMetrics(),
        request_dedup=RequestDeduplicator(),
    )
    register(app, ctx)
    return app.test_client()


def _stream_events(body: str) -> list[dict[str, Any]]:
    _head, rest = body.split(STREAM_MARKER, 1)
    return [json.loads(match) for match in STAGE_EVENT_RE.findall(rest)]


@pytest.mark.unit
def test_stage_events_report_skipped_on_legacy_pipeline_path() -> None:
    body = _client().post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)
    events = _stream_events(body)

    stages = [event["stage"] for event in events]
    assert stages == [
        "I1_interpret_plan",
        "I2_retrieve",
        "I6_qualify",
        "I7_sufficiency",
        "I8_synthesize",
        "I9_verify",
    ]
    assert all(event["status"] == "skipped" for event in events), (
        "no pipeline stage runs on the legacy Engine path, so none may claim done"
    )
    assert all(event["pipeline"] == "legacy_engine" for event in events)
    assert not any(event["status"] == "done" for event in events)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("accepted_edges", "expected_used"),
    [(0, False), (12, True)],
)
def test_graph_contribution_follows_runtime_manifest(
    monkeypatch: pytest.MonkeyPatch, accepted_edges: int, expected_used: bool
) -> None:
    monkeypatch.setattr(chat_module, "load_runtime_manifest", lambda: _FakeManifest(accepted_edges))
    body = _client().post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)
    head, _rest = body.split(STREAM_MARKER, 1)
    meta = json.loads(head)

    contribution = meta["graph_contribution"]
    assert contribution["accepted_semantic_edges"] == accepted_edges
    assert contribution["graph_used"] is expected_used
    validation = meta["graph_validation_state"]
    assert validation["v5_accepted_semantic_edges"] == accepted_edges
    assert validation["graph_qualified"] is expected_used
    limitations = "\n".join(meta.get("limitations") or [])
    assert f"{accepted_edges} accepted semantic edges" in limitations


@pytest.mark.unit
def test_graph_contribution_defaults_to_real_manifest_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without patching, the shipped manifest's own counts are reported (0 → False)."""
    monkeypatch.undo()
    body = _client().post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)
    head, _rest = body.split(STREAM_MARKER, 1)
    meta = json.loads(head)
    contribution = meta["graph_contribution"]
    assert contribution["accepted_semantic_edges"] == int(
        chat_module.load_runtime_manifest().v5_accepted_semantic_edges
    )
    assert contribution["graph_used"] is bool(
        chat_module.load_runtime_manifest().allow_verified_graph_hops
    )
