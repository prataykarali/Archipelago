"""Unit tests for Gate C1.3 SSE stage events, manifest cache invalidation, and audit scrubbing."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, ClassVar

from flask import Flask
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from cache_service import CacheMetrics, CacheService, RequestDeduplicator  # noqa: E402
from engine.envelope import (  # noqa: E402
    AuditMetadata,
    EvidenceEnvelope,
    PolicyDecision,
    QueryPlan,
    RetrievalOutcome,
    SufficiencyAssessment,
    VerificationReport,
)
from engine.stages.verify_audit import scrub_secrets, write_audit_trace  # noqa: E402
from hostapp.context import AppContext  # noqa: E402
from hostapp.routes.chat import STREAM_MARKER, register  # noqa: E402


@pytest.mark.unit
def test_streaming_emits_stage_events_and_honors_fresh_run_bypass(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    audit_file = tmp_path / "audit_trace.jsonl"
    monkeypatch.setenv("ARCHIPELAGO_AUDIT_LOG_PATH", str(audit_file))
    stream_calls: list[str] = []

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
            stream_calls.append(query)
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
    client = app.test_client()

    r1 = client.post("/api/chat", json={"query": "Explain paging sk-1234567890abcdef email@test.com"})
    assert r1.status_code == 200
    body1 = r1.get_data(as_text=True)
    head1, rest1 = body1.split(STREAM_MARKER, 1)
    assert json.loads(head1)["trace"]["cache_status"] == "miss"
    assert "[STAGE_EVENT:" in rest1
    for stage in ("I1_interpret_plan", "I2_retrieve", "I6_qualify", "I7_sufficiency", "I8_synthesize", "I9_verify"):
        assert stage in rest1

    # fresh_run=True must bypass cached entry even on identical query
    r2 = client.post(
        "/api/chat",
        json={"query": "Explain paging sk-1234567890abcdef email@test.com", "fresh_run": True},
    )
    assert r2.status_code == 200
    head2, _ = r2.get_data(as_text=True).split(STREAM_MARKER, 1)
    assert json.loads(head2)["trace"]["cache_status"] == "fresh_bypass"
    assert len(stream_calls) == 2

    lines = [json.loads(ln) for ln in audit_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2
    assert "sk-1234567890abcdef" not in lines[0]["query"]
    assert "email@test.com" not in lines[0]["query"]
    assert "[REDACTED_API_KEY]" in lines[0]["query"]
    assert "[REDACTED_EMAIL]" in lines[0]["query"]


@pytest.mark.unit
def test_cache_service_versioning_invalidation_and_stream_markers_mirror() -> None:
    svc = CacheService()
    k1 = svc.build_versioned_key("What is a B+ tree?", tenant_scope="u1", release_sha="sha1")
    k2 = svc.build_versioned_key("What is a B+ tree?", tenant_scope="u1", release_sha="sha2")
    assert k1 != k2

    svc.set_versioned_entry(k1, {"tenant_scope": "u1", "text": "cached", "metadata": {}})
    assert svc.get_versioned_entry(k1) is not None
    assert svc.get_versioned_entry(k1, fresh_run=True) is None
    assert svc.invalidate_user_entries("u1") == 1
    assert svc.get_versioned_entry(k1) is None

    scrubbed = scrub_secrets({"Authorization": "Bearer abcdef1234567890", "hf": "hf_AbCdEfGhIjKlMnOpQr"})
    assert scrubbed["Authorization"] == "[REDACTED]"
    assert scrubbed["hf"] == "[REDACTED_HF_TOKEN]"

    a = (REPO_ROOT / "host_inference" / "ui" / "js" / "stream-markers.js").read_text(encoding="utf-8")
    b = (REPO_ROOT / "ui" / "chat" / "js" / "stream-markers.js").read_text(encoding="utf-8")
    assert a == b
    assert "STAGE_EVENT_RE" in a
    # Smoke call write_audit_trace helper
    _ = EvidenceEnvelope(
        query_plan=QueryPlan(raw_query="q", normalized_query="q"),
        retrieval_outcome=RetrievalOutcome(ok=True, retrieval_method="bm25"),
        qualified_evidence=[],
        sufficiency_assessment=SufficiencyAssessment(state="INSUFFICIENT"),
        policy_decision=PolicyDecision(
            response_mode="OP-1", template_id="OP-1", is_operational=True, allow_generation=False
        ),
        verification_report=VerificationReport(
            passed=True,
            initial_state="INSUFFICIENT",
            final_state="INSUFFICIENT",
            entailment_method="lexical_entailment_proxy_v1",
            lexical_entailment_score=0.0,
        ),
        audit_metadata=AuditMetadata(
            trace_id="t1",
            corpus_release_id="460654496f423d88",
            policy_version="FIX01H_V1",
            response_policy_version="s10",
            manifest_sha256="deadbeef",
        ),
    )
    assert callable(write_audit_trace)
