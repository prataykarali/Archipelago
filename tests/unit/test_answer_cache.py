"""Feature regression — answer cache, request dedup and cache metrics.

Covers doc 03 (AI call minimisation): query normalisation, versioned cache keys,
hit/miss accounting, TTL expiry, retrieval/graph caches, in-flight request
coalescing, the metrics surface, and a full ``/api/chat`` cache round-trip that
proves a cache hit makes **zero** model calls.

Deterministic: no network. Supabase env vars are cleared so every test exercises
the in-memory path.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST = REPO_ROOT / "host_inference"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def cache_mod():
    """Load ``host_inference/cache_service.py`` without polluting sys.path."""
    return _load("_test_cache_service", HOST / "cache_service.py")


@pytest.fixture
def isolated_env(monkeypatch):
    """Force the in-memory cache path (no Supabase REST calls)."""
    for var in (
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_SERVICE_KEY",
        "SUPABASE_PUBLISHABLE_KEY",
    ):
        monkeypatch.delenv(var, raising=False)


# ─── Query normalisation ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("What is BERT?", "bert"),
        ("explain gradient descent", "gradient descent"),
        ("  Can you please explain to me backpropagation?  ", "backpropagation"),
        ("Tell me about LoRA.", "lora"),
        ("How does attention work?", "how does attention work"),
        ("", ""),
    ],
)
def test_normalize_query_semantic_equivalence(cache_mod, raw, expected):
    assert cache_mod.CacheService.normalize_query(raw) == expected


def test_normalize_query_collapses_punctuation_and_whitespace(cache_mod):
    a = cache_mod.CacheService.normalize_query("What is   BERT?!")
    b = cache_mod.CacheService.normalize_query("what is bert")
    assert a == b == "bert"


# ─── Versioned cache keys ────────────────────────────────────────────────────


def test_cache_key_is_stable_for_same_versions(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    assert svc.generate_cache_key("bert") == svc.generate_cache_key("bert")


@pytest.mark.parametrize(
    "field",
    ["model_version", "graph_version", "prompt_version", "library_version"],
)
def test_cache_key_changes_when_any_version_changes(cache_mod, isolated_env, field):
    base = cache_mod.CacheService()
    bumped = cache_mod.CacheService(**{field: "different-version"})
    assert base.generate_cache_key("bert") != bumped.generate_cache_key("bert")


def test_cache_key_uses_query_content(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    assert svc.generate_cache_key("bert") != svc.generate_cache_key("gpt")


# ─── Response cache hit / miss / TTL ─────────────────────────────────────────


def test_miss_then_hit_round_trip(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    assert svc.get_cached_response("what is bert") is None

    svc.cache_response("what is bert", "BERT is a transformer.", sources=[{"doc_id": "d1"}])
    hit = svc.get_cached_response("explain bert")  # different phrasing, same normal form
    assert hit is not None
    assert hit["response"] == "BERT is a transformer."
    assert hit["sources"] == [{"doc_id": "d1"}]


def test_repeated_hits_increment_hit_count(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    svc.cache_response("lora", "LoRA is low-rank adaptation.")
    # The stored entry is mutated in place, so read the count immediately.
    first = svc.get_cached_response("lora")["hit_count"]
    second = svc.get_cached_response("lora")["hit_count"]
    assert first == 1
    assert second == 2


def test_expired_entry_is_a_miss(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    svc.cache_response("bert", "text", ttl_seconds=-1)
    assert svc.get_cached_response("bert") is None


def test_empty_query_and_empty_response_are_not_cached(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    svc.cache_response("", "text")
    svc.cache_response("bert", "")
    assert svc.get_cached_response("") is None
    assert svc.get_cached_response("bert") is None


def test_cached_payload_records_versions(cache_mod, isolated_env):
    svc = cache_mod.CacheService(model_version="m1", graph_version="g1")
    svc.cache_response("bert", "text")
    entry = svc.get_cached_response("bert")
    assert entry["model_version"] == "m1"
    assert entry["graph_version"] == "g1"
    assert entry["normalized_query"] == "bert"


# ─── Retrieval + graph caches ────────────────────────────────────────────────


def test_retrieval_cache_round_trip_and_ttl(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    assert svc.get_cached_retrieval("bert") is None
    svc.cache_retrieval("bert", {"chunks": 3})
    assert svc.get_cached_retrieval("bert")["chunks"] == 3

    svc.cache_retrieval("gpt", {"chunks": 1}, ttl_seconds=-1)
    assert svc.get_cached_retrieval("gpt") is None


def test_graph_cache_round_trip_and_ttl(cache_mod, isolated_env):
    svc = cache_mod.CacheService()
    assert svc.get_cached_graph("bert") is None
    svc.cache_graph("bert", {"edges": 2})
    entry = svc.get_cached_graph("bert")
    assert entry["edges"] == 2
    assert entry["concept_id"] == "bert"

    svc.cache_graph("gpt", {"edges": 0}, ttl_seconds=-1)
    assert svc.get_cached_graph("gpt") is None


def test_graph_cache_key_includes_graph_version(cache_mod, isolated_env):
    old = cache_mod.CacheService(graph_version="g-old")
    new = cache_mod.CacheService(graph_version="g-new")
    old.cache_graph("bert", {"edges": 5})
    # A new graph version must not read the previous version's cache.
    assert new.get_cached_graph("bert") is None


# ─── Cache metrics ───────────────────────────────────────────────────────────


def test_metrics_accounting_and_ratio(cache_mod):
    m = cache_mod.CacheMetrics()
    for _ in range(10):
        m.record_request()
    for _ in range(4):
        m.record_hit(tokens_saved=100)
    for _ in range(2):
        m.record_dedup(tokens_saved=100)

    stats = m.stats()
    assert stats["ai_requests_total"] == 10
    assert stats["ai_cache_hits"] == 4
    assert stats["ai_dedup_hits"] == 2
    assert stats["ai_requests_saved"] == 6
    assert stats["tokens_saved"] == 600
    assert stats["cache_hit_ratio"] == 0.6
    assert stats["cache_hit_percentage"] == "60.0%"


def test_metrics_ratio_is_zero_with_no_requests(cache_mod):
    stats = cache_mod.CacheMetrics().stats()
    assert stats["ai_requests_total"] == 0
    assert stats["cache_hit_ratio"] == 0.0


def test_metrics_concurrent_updates_are_lossless(cache_mod):
    m = cache_mod.CacheMetrics()
    threads = 8
    per_thread = 250

    def worker():
        for _ in range(per_thread):
            m.record_request()
            m.record_hit()

    workers = [threading.Thread(target=worker) for _ in range(threads)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()

    stats = m.stats()
    assert stats["ai_requests_total"] == threads * per_thread
    assert stats["ai_cache_hits"] == threads * per_thread
    assert stats["cache_hit_ratio"] == 1.0


# ─── Request deduplication ───────────────────────────────────────────────────


def test_dedup_leader_and_follower_share_one_result(cache_mod):
    dedup = cache_mod.RequestDeduplicator()
    assert dedup.start_flight("bert") is True
    assert dedup.start_flight("bert") is False
    assert dedup.is_in_flight("bert") is True

    shared = ["meta-frame", "answer text"]
    dedup.complete("bert", shared)
    assert dedup.wait("bert") == shared

    dedup.cleanup("bert")
    assert dedup.is_in_flight("bert") is False


def test_dedup_wait_returns_none_when_never_completed(cache_mod):
    dedup = cache_mod.RequestDeduplicator(wait_timeout=0.05)
    dedup.start_flight("slow")
    assert dedup.wait("slow") is None


def test_dedup_follower_thread_receives_leader_result(cache_mod):
    dedup = cache_mod.RequestDeduplicator()
    dedup.start_flight("bert")
    received = {}

    def follower():
        received["value"] = dedup.wait("bert")

    t = threading.Thread(target=follower)
    t.start()
    time.sleep(0.02)
    dedup.complete("bert", "shared-answer")
    t.join(timeout=1.0)

    assert received.get("value") == "shared-answer"


# ─── End-to-end: /api/chat cache round trip ──────────────────────────────────

CACHE_MARKER = "\n[STREAM_START]\n"


class _PermissiveLimiter:
    """Never limits — isolates cache behaviour from rate limiting."""

    def check_chat(self):
        return (False, 0)

    def check_api(self):
        return (False, 0)


class _StubEngine:
    """Emits a metadata frame + marker + text and counts model calls."""

    def __init__(self):
        self.calls = 0

    def stream_chat(self, query: str):
        self.calls += 1
        meta = {
            "target_id": "bert",
            "citations": [{"doc_id": "papers/d1.pdf", "page_number": 3}],
            "roadmap": [],
        }
        yield json.dumps(meta) + CACHE_MARKER
        yield "BERT is a transformer encoder."


@pytest.fixture
def cache_app(cache_mod, isolated_env):
    """Build the host app with an isolated cache + stub engine."""
    if str(HOST) not in sys.path:
        sys.path.insert(0, str(HOST))
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    from hostapp.context import AppContext
    from hostapp.factory import create_app

    engine = _StubEngine()
    ctx = AppContext(
        engine=engine,
        auth=SimpleNamespace(required=lambda: False, principal=lambda: ({"role": "student"}, None)),
        limiter=_PermissiveLimiter(),
        inventory=SimpleNamespace(),
        cache_service=cache_mod.CacheService(),
        cache_metrics=cache_mod.CacheMetrics(),
        request_dedup=cache_mod.RequestDeduplicator(),
    )
    return SimpleNamespace(app=create_app(ctx), engine=engine, ctx=ctx)


class _SwitchableAuth:
    """Auth stub whose principal can be switched between requests."""

    def __init__(self):
        self.principal_value = {"id": "user-a", "role": "student"}

    def required(self):
        return True

    def principal(self):
        return (dict(self.principal_value), None)


class _StudentLimiter:
    """Permissive limiter with the per-student daily chat quota surface."""

    def check_chat(self):
        return (False, 0)

    def check_api(self):
        return (False, 0)

    def check_daily_chat(self, user_id, request_id):
        return (False, {})


@pytest.fixture
def tenant_cache_app(cache_mod, isolated_env):
    """Host app with authenticated, switchable principals for tenant-scoping tests."""
    if str(HOST) not in sys.path:
        sys.path.insert(0, str(HOST))
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    from hostapp.context import AppContext
    from hostapp.factory import create_app

    engine = _StubEngine()
    ctx = AppContext(
        engine=engine,
        auth=_SwitchableAuth(),
        limiter=_StudentLimiter(),
        inventory=SimpleNamespace(),
        cache_service=cache_mod.CacheService(),
        cache_metrics=cache_mod.CacheMetrics(),
        request_dedup=cache_mod.RequestDeduplicator(),
    )
    return SimpleNamespace(app=create_app(ctx), engine=engine, ctx=ctx)


def test_cache_hit_replays_stored_final_text_with_zero_engine_calls(cache_app):
    """A versioned cache hit replays the stored final answer verbatim (new contract)."""
    client = cache_app.app.test_client()

    first = client.post(
        "/api/chat",
        json={
            "query": "explain BERT",
            "request_id": "11111111-1111-5111-8111-111111111111",
        },
    )
    assert first.status_code == 200
    # The stream is lazy: reading the body is what runs the generator and
    # therefore what persists the cache entry.
    first_body = first.get_data(as_text=True)
    assert "BERT is a transformer encoder." in first_body
    assert cache_app.engine.calls == 1

    second = client.post(
        "/api/chat",
        json={
            "query": "what is bert",
            "request_id": "22222222-2222-5222-8222-222222222222",
        },
    )
    assert second.status_code == 200
    body = second.get_data(as_text=True)
    meta = json.loads(body.split(CACHE_MARKER, 1)[0].strip())

    # Zero engine calls: the hit answers from the stored entry alone.
    assert cache_app.engine.calls == 1
    assert meta["target_id"] == "bert"
    assert meta["citations"][0]["doc_id"] == "papers/d1.pdf"
    assert meta["trace"]["cache_status"] == "hit"
    assert "BERT is a transformer encoder." in body

    # The replayed turn carries THIS request's id, not the cached one.
    _head, rest = body.split("[STREAM_META:", 1)
    terminal = json.loads(rest.split("]", 1)[0])
    assert terminal["request_id"] == "22222222-2222-5222-8222-222222222222"
    assert terminal["cache_status"] == "hit"
    assert terminal["provider_status"] == "cached"


def test_two_users_never_replay_each_others_answers(tenant_cache_app):
    """Tenant scoping: a cached answer is only a hit for the user who caused it."""
    client = tenant_cache_app.app.test_client()
    auth = tenant_cache_app.ctx.auth

    auth.principal_value = {"id": "user-a", "role": "student"}
    first = client.post(
        "/api/chat",
        json={"query": "explain BERT", "request_id": "11111111-1111-5111-8111-111111111111"},
    )
    assert first.status_code == 200
    first.get_data(as_text=True)
    assert tenant_cache_app.engine.calls == 1

    auth.principal_value = {"id": "user-b", "role": "student"}
    second = client.post(
        "/api/chat",
        json={"query": "explain BERT", "request_id": "22222222-2222-5222-8222-222222222222"},
    )
    assert second.status_code == 200
    second.get_data(as_text=True)
    # User B must never replay user A's cached answer.
    assert tenant_cache_app.engine.calls == 2

    auth.principal_value = {"id": "user-a", "role": "student"}
    third = client.post(
        "/api/chat",
        json={"query": "explain BERT", "request_id": "33333333-3333-5333-8333-333333333333"},
    )
    assert third.status_code == 200
    third_body = third.get_data(as_text=True)
    # User A still hits their own entry; no new inference ran.
    assert tenant_cache_app.engine.calls == 2
    meta = json.loads(third_body.split(CACHE_MARKER, 1)[0].strip())
    assert meta["trace"]["cache_status"] == "hit"
    _head, rest = third_body.split("[STREAM_META:", 1)
    terminal = json.loads(rest.split("]", 1)[0])
    assert terminal["request_id"] == "33333333-3333-5333-8333-333333333333"


def test_legacy_cache_entry_does_not_override_fresh_answer(cache_app):
    """Stored answers must never displace current retrieval and inference."""
    cache_app.ctx.cache_service.cache_response(
        "explain BERT", "Legacy cached answer.", sources=[{"doc_id": "papers/old.pdf"}]
    )
    body = (
        cache_app.app.test_client()
        .post("/api/chat", json={"query": "explain BERT"})
        .get_data(as_text=True)
    )
    meta = json.loads(body.split(CACHE_MARKER, 1)[0].strip())

    assert cache_app.engine.calls == 1
    assert meta["citations"][0]["doc_id"] == "papers/d1.pdf"
    assert "Legacy cached answer." not in body


def test_withdrawn_citation_document_turns_cache_hit_into_miss(cache_app, monkeypatch):
    """F-ISO2: a document withdrawn after caching must not be replayed."""
    from hostapp.routes import chat as chat_routes

    client = cache_app.app.test_client()
    client.post("/api/chat", json={"query": "explain BERT"}).get_data(as_text=True)
    assert cache_app.engine.calls == 1

    # The cited document leaves the library record between set and hit.
    monkeypatch.setattr(
        chat_routes, "withdrawn_documents", lambda: {"papers/d1.pdf"}
    )
    after_withdrawal = client.post("/api/chat", json={"query": "explain BERT"})
    after_withdrawal_body = after_withdrawal.get_data(as_text=True)
    assert cache_app.engine.calls == 2, "a withdrawn citation must turn the replay into a fresh run"
    assert "[STREAM_START]" in after_withdrawal_body

    # Without the withdrawal the same entry is a normal hit again (fresh ledger).
    monkeypatch.setattr(chat_routes, "withdrawn_documents", lambda: set())
    third = client.post("/api/chat", json={"query": "explain BERT"})
    third_body = third.get_data(as_text=True)
    assert cache_app.engine.calls == 2
    meta = json.loads(third_body.split(CACHE_MARKER, 1)[0].strip())
    assert meta["trace"]["cache_status"] == "hit"


def test_cache_hit_replays_persisted_tail(cache_mod, isolated_env):
    """F-ISO7: the post-final notices/sources block is persisted and replayed."""
    if str(HOST) not in sys.path:
        sys.path.insert(0, str(HOST))
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    from hostapp.context import AppContext
    from hostapp.factory import create_app

    class _TailStubEngine:
        def __init__(self):
            self.calls = 0

        def stream_chat(self, query: str):
            self.calls += 1
            meta = {
                "target_id": "bert",
                "citations": [{"doc_id": "papers/d1.pdf", "page_number": 3}],
            }
            yield json.dumps(meta) + CACHE_MARKER
            yield "BERT is a transformer encoder."
            yield "\n\n**Sources:**\n- papers/d1.pdf"
            terminal = {
                "stream_status": "complete",
                "final_text": "BERT is a transformer encoder.",
                "replay_tail": "\n\n**Sources:**\n- papers/d1.pdf",
            }
            yield "\n[STREAM_META:" + json.dumps(terminal) + "]\n"

    engine = _TailStubEngine()
    ctx = AppContext(
        engine=engine,
        auth=SimpleNamespace(required=lambda: False, principal=lambda: ({"role": "student"}, None)),
        limiter=_PermissiveLimiter(),
        inventory=SimpleNamespace(),
        cache_service=cache_mod.CacheService(),
        cache_metrics=cache_mod.CacheMetrics(),
        request_dedup=cache_mod.RequestDeduplicator(),
    )
    client = create_app(ctx).test_client()

    first = client.post("/api/chat", json={"query": "explain BERT"})
    first_body = first.get_data(as_text=True)
    assert "BERT is a transformer encoder." in first_body
    assert "**Sources:**" in first_body
    assert engine.calls == 1

    hit_body = client.post("/api/chat", json={"query": "what is bert"}).get_data(as_text=True)
    assert engine.calls == 1, "replay must not re-run the engine"
    # The replayed answer ships the same tail (sources block) the fresh run did.
    assert "BERT is a transformer encoder." in hit_body
    assert "**Sources:**\n- papers/d1.pdf" in hit_body


def test_diagnostic_and_adaptive_handlers_reset_stale_graph_query(cache_mod, isolated_env):
    """F-ISO3: a previous chat turn's graph query must not leak into diagnostics."""
    if str(HOST) not in sys.path:
        sys.path.insert(0, str(HOST))
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    from hostapp.context import AppContext
    from hostapp.factory import create_app

    class _Graph:
        def __init__(self):
            self._query = "stale query from a previous chat turn"

    class _DiagEngine(_StubEngine):
        def __init__(self):
            super().__init__()
            self.graph = _Graph()

        def diagnostic_payload(self, concept: str):
            return {"mcqs": [], "concept": concept}

        def adaptive_step(self, body: dict):
            return {"ok": True}

    engine = _DiagEngine()
    ctx = AppContext(
        engine=engine,
        auth=SimpleNamespace(required=lambda: False, principal=lambda: ({"role": "student"}, None)),
        limiter=_PermissiveLimiter(),
        inventory=SimpleNamespace(),
        cache_service=cache_mod.CacheService(),
        cache_metrics=cache_mod.CacheMetrics(),
        request_dedup=cache_mod.RequestDeduplicator(),
    )
    client = create_app(ctx).test_client()

    assert engine.graph._query == "stale query from a previous chat turn"
    mcq_resp = client.get("/api/chat/diagnostic-mcqs?concept=bert")
    assert mcq_resp.status_code == 200
    assert engine.graph._query == ""

    engine.graph._query = "stale again"
    step_resp = client.post("/api/chat/adaptive-step", json={"target_concept": "bert"})
    assert step_resp.status_code == 200
    assert engine.graph._query == ""


def test_cache_metrics_endpoint_reports_replay_hits(cache_app):
    """The metrics surface counts cache replays as hits (new replay contract)."""
    client = cache_app.app.test_client()
    client.post("/api/chat", json={"query": "explain BERT"}).get_data(as_text=True)  # miss
    client.post("/api/chat", json={"query": "explain BERT"}).get_data(as_text=True)  # hit

    stats = client.get("/api/metrics/cache").get_json()
    assert stats["ai_requests_total"] == 2
    assert stats["ai_cache_hits"] == 1
    assert stats["ai_cache_misses"] == 1
    assert stats["cache_hit_ratio"] == 0.5


def test_fresh_reply_preserves_stream_metadata_frame(cache_app):
    client = cache_app.app.test_client()
    client.post("/api/chat", json={"query": "explain BERT"}).get_data(as_text=True)
    hit = client.post("/api/chat", json={"query": "explain BERT"})
    text = hit.get_data(as_text=True)
    assert CACHE_MARKER in text, "fresh reply must keep the metadata frame"
    assert hit.mimetype == "text/plain"
