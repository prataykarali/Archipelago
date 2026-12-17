"""Integration-agent wiring repairs (audit GAP-A and GAP-B) — regression tests.

GAP-A: ``engine.citation_format.has_verified_full_text_citations`` counted a
record as verified full text when ``source_kind == verified_full_text_passage``
alone. Because ``RETRIEVED_UNASSESSED`` records carry that ``source_kind``,
unassessed support passed the gate. The ``source_kind`` path now additionally
requires an *assessed* full-text evidence state and fails closed when
``evidence_state`` is missing.

GAP-B: ``hostapp.routes.chat`` persisted the response cache from
``captured_prose`` (raw concatenated stream deltas). The corrected final text is
available on the terminal ``[STREAM_META:...]`` event as ``final_text``; the
cache entry must prefer it, falling back to ``captured_prose`` only when absent.
"""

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
from engine.citation_format import has_verified_full_text_citations  # noqa: E402
from engine.provenance import (  # noqa: E402
    ASSESSED_FULL_TEXT_EVIDENCE_STATES,
    EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
    EVIDENCE_STATE_METADATA_ONLY,
    EVIDENCE_STATE_RETRIEVED_UNASSESSED,
    EVIDENCE_STATE_RELEVANT_SUPPORTING,
    FULL_TEXT_EVIDENCE_STATES,
    SOURCE_KIND_VERIFIED_FULL_TEXT,
)
from hostapp.context import AppContext  # noqa: E402
from hostapp.routes.chat import STREAM_MARKER, register  # noqa: E402

pytestmark = pytest.mark.unit


# ───────────────────────────── GAP-A ─────────────────────────────


def _citation(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "evidence_state": EVIDENCE_STATE_AVAILABLE_FULL_TEXT,
        "source_kind": SOURCE_KIND_VERIFIED_FULL_TEXT,
        "url": "https://example.org/paper.pdf#page=3",
    }
    record.update(overrides)
    return record


def test_assessed_full_text_record_counts() -> None:
    assert has_verified_full_text_citations([_citation()]) is True


def test_source_kind_alone_with_missing_evidence_state_fails_closed() -> None:
    """A ``verified_full_text_passage`` source_kind must not vouch on its own."""
    record = _citation()
    record.pop("evidence_state")
    assert has_verified_full_text_citations([record]) is False


def test_source_kind_with_unassessed_state_path_is_not_vouched_by_source_kind() -> None:
    """The source_kind path requires an ASSESSED full-text evidence state."""
    assert EVIDENCE_STATE_RETRIEVED_UNASSESSED not in ASSESSED_FULL_TEXT_EVIDENCE_STATES
    record = _citation(evidence_state=EVIDENCE_STATE_METADATA_ONLY)
    assert has_verified_full_text_citations([record]) is False


def test_explicit_full_text_state_path_is_retained() -> None:
    """A record carrying an explicit full-text evidence state keeps counting."""
    record = _citation(source_kind="metadata_only_record")
    assert record["evidence_state"] in FULL_TEXT_EVIDENCE_STATES
    assert has_verified_full_text_citations([record]) is True


def test_withdrawn_and_urlless_records_never_count() -> None:
    assert has_verified_full_text_citations([_citation(withdrawn=True)]) is False
    assert has_verified_full_text_citations([_citation(url="")]) is False
    assert has_verified_full_text_citations([_citation(url=None)]) is False


def test_mixed_list_counts_when_any_record_qualifies() -> None:
    bad = _citation()
    bad.pop("evidence_state")
    assert has_verified_full_text_citations([bad, _citation()]) is True
    assert has_verified_full_text_citations([bad]) is False
    assert has_verified_full_text_citations(None) is False
    assert has_verified_full_text_citations([{"not": "a record"}]) is False


def test_assessed_states_subset_of_full_text_states() -> None:
    assert ASSESSED_FULL_TEXT_EVIDENCE_STATES <= FULL_TEXT_EVIDENCE_STATES
    assert EVIDENCE_STATE_RELEVANT_SUPPORTING in ASSESSED_FULL_TEXT_EVIDENCE_STATES


# ───────────────────────────── GAP-B ─────────────────────────────


class _FakeAuth:
    def required(self) -> bool:
        return False


class _FakeEngine:
    graph_tag = "okf-610"

    class graph:
        graph_version = "v2_d14"
        corpus_source = "fixture"
        nodes: ClassVar[dict[str, Any]] = {}

    class catalog:
        candidate_passages_info: ClassVar[dict[str, Any]] = {"sha256": "deadbeef" * 8}

    def __init__(self, deltas: list[str], terminal_meta: dict[str, Any]) -> None:
        self._deltas = deltas
        self._terminal_meta = terminal_meta

    def answer(self, query: str) -> dict[str, Any]:
        return {
            "route": "CONCEPT",
            "text": "".join(self._deltas),
            "payload": {"citations": [], "trace": {"retrieval_mode": "hybrid"}},
            "evidence_retrieval_ms": 5.0,
        }

    def stream_chat(self, query: str, **kwargs: Any):
        prepared = kwargs.get("prepared") or self.answer(query)
        payload = dict(prepared["payload"])
        payload["provider"] = "deterministic"
        yield json.dumps(payload) + STREAM_MARKER
        for delta in self._deltas:
            yield delta
        # Terminal STREAM_META line, built exactly like engine.answer builds it:
        # the final_text value escapes [ and ] as \\u005b / \\u005d so the route's
        # split-on-first-']' parsing stays valid.
        meta = dict(self._terminal_meta)
        final_text = meta.pop("final_text", None)
        body = json.dumps(meta)
        if final_text is not None:
            escaped = json.dumps(final_text).replace("[", "\\u005b").replace("]", "\\u005d")
            body = body[:-1] + f', "final_text": {escaped}' + "}"
        yield "\n[STREAM_META:" + body + "]\n"


class _SpyCacheService(CacheService):
    def __init__(self) -> None:
        super().__init__()
        self.saved_entries: list[tuple[str, dict[str, Any]]] = []

    def set_versioned_entry(self, cache_key, payload, *args, **kwargs):
        self.saved_entries.append((cache_key, dict(payload)))
        return super().set_versioned_entry(cache_key, payload, *args, **kwargs)


@pytest.fixture
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_SERVICE_KEY",
        "SUPABASE_PUBLISHABLE_KEY",
    ):
        monkeypatch.delenv(var, raising=False)


def _client(
    isolated_env, engine: _FakeEngine
) -> tuple[Any, _SpyCacheService]:
    app = Flask(__name__)
    cache = _SpyCacheService()
    ctx = AppContext(
        engine=engine,
        auth=_FakeAuth(),
        limiter=None,
        inventory=None,
        cache_service=cache,
        cache_metrics=CacheMetrics(),
        request_dedup=RequestDeduplicator(),
    )
    register(app, ctx)
    return app.test_client(), cache


RAW_DELTAS = ["Raw draft sentence one. ", "Raw draft sentence two."]
FINAL_TEXT = "Corrected final text [S1: clean.pdf p3] with brackets."


def _terminal_meta(**extra: Any) -> dict[str, Any]:
    meta = {
        "provider_status": "not_invoked",
        "fallback_reason": None,
        "stream_status": "complete",
    }
    meta.update(extra)
    return meta


def test_cache_persists_stream_meta_final_text_over_raw_prose(isolated_env) -> None:
    client, cache = _client(
        isolated_env, _FakeEngine(RAW_DELTAS, _terminal_meta(final_text=FINAL_TEXT))
    )
    body = client.post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)

    assert len(cache.saved_entries) == 1, body
    _key, entry = cache.saved_entries[0]
    assert entry["text"] == FINAL_TEXT.strip()
    assert "Raw draft" not in entry["text"]


def test_cache_falls_back_to_captured_prose_without_final_text(isolated_env) -> None:
    client, cache = _client(isolated_env, _FakeEngine(RAW_DELTAS, _terminal_meta()))
    client.post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)

    assert len(cache.saved_entries) == 1
    _key, entry = cache.saved_entries[0]
    assert entry["text"] == "".join(RAW_DELTAS).strip()


def test_empty_final_text_falls_back_to_captured_prose(isolated_env) -> None:
    client, cache = _client(
        isolated_env, _FakeEngine(RAW_DELTAS, _terminal_meta(final_text="   "))
    )
    client.post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)

    assert len(cache.saved_entries) == 1
    _key, entry = cache.saved_entries[0]
    assert entry["text"] == "".join(RAW_DELTAS).strip()


def test_subsequent_cache_hit_serves_the_corrected_final_text(isolated_env) -> None:
    client, cache = _client(
        isolated_env, _FakeEngine(RAW_DELTAS, _terminal_meta(final_text=FINAL_TEXT))
    )
    first_body = client.post("/api/chat", json={"query": "Explain paging"}).get_data(as_text=True)
    assert cache.saved_entries

    hit_body = client.post("/api/chat", json={"query": "explain   paging"}).get_data(as_text=True)
    assert FINAL_TEXT in hit_body
    assert "Raw draft" not in hit_body
