"""Day 1 live gate: stream termination + provider inference (§6, §7).

Runs OUTSIDE pytest on purpose. `tests/conftest.py` deletes XKIRO_API_KEY / HF_TOKEN
for every test to keep the unit suite hermetic, so a live-provider gate cannot run
inside it. This script talks to the real providers and the real route.

Every case drives the REAL Flask route (POST /api/chat) via app.test_client().
Failures are injected at exactly one seam to prove the stream still terminates with
a classified error instead of hanging.

Credentials come from the git-ignored .env files the app loads itself. Nothing here
prints, stores or reports a key: the report records host names and model ids only.

Usage:
    ARCHIPELAGO_AUTH_REQUIRED=0 PYTHONPATH=host_inference \
        .venv/bin/python scripts/cleansing/day1_gate.py

Exit code 0 = gate passed, 1 = gate failed.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

REPORT_PATH = REPO_ROOT / "docs/reports/cleansing/day1_gate_results.json"
RESULTS: list[dict[str, object]] = []

# The route enforces HOURLY_QUERY_LIMIT = 10 per 3600 s per principal (hostapp/security.py:59).
# A 20-message gate would spend most of its budget on 429s, so the gate points the quota store
# at a scratch file and clears it between chunks. The application limit itself is NOT changed.
QUOTA_DB = Path("/tmp/day1_gate_quota.sqlite")
os.environ["ARCHIPELAGO_QUOTA_DB"] = str(QUOTA_DB)
_POST_COUNT = 0


def _reset_quota() -> None:
    try:
        QUOTA_DB.unlink()
    except FileNotFoundError:
        pass

QUERIES = [
    "What is LoRA?",
    "How does LoRA reduce trainable parameters?",
    "What problem does attention solve in Transformers?",
    "Compare RNNs, LSTMs and Transformers.",
    "What is a B+ Tree?",
    "Explain how a database index speeds up a query.",
    "What is the difference between a process and a thread?",
    "Why is paging used in operating systems?",
    "What is a compiler's intermediate representation used for?",
    "How does a finite automaton recognise a language?",
    "What is gradient descent?",
    "What is the bias-variance trade-off?",
    "How does symmetric encryption differ from public-key encryption?",
    "What is retrieval-augmented generation?",
    "What is a knowledge graph?",
    "Why are embeddings useful for similarity search?",
    "What is normalisation in databases?",
    "What causes a deadlock?",
    "What is the role of a cache in a computer system?",
    "What is a virtual memory page fault?",
]


def _client():
    from hostapp.factory import create_app

    return create_app().test_client()


def _post(client, query: str, session: str = "day1-gate"):
    global _POST_COUNT
    _POST_COUNT += 1
    if _POST_COUNT % 9 == 1:  # stay inside the app's 10/hour window without changing it
        _reset_quota()
    started = time.perf_counter()
    payload = {"query": query, "session_id": session, "request_id": str(uuid.uuid4())}
    # The app has a burst limiter that answers {"error":"rate_limited","retry_after":1}
    # after a couple of rapid requests. A real client backs off, so the gate does too;
    # otherwise it measures the limiter instead of the stream contract.
    for _attempt in range(4):
        resp = client.post("/api/chat", json=payload)
        if resp.status_code != 429:
            break
        retry_after = 1.0
        try:
            retry_after = float(resp.get_json().get("retry_after") or 1.0)
        except Exception:
            pass
        time.sleep(min(max(retry_after, 0.5), 5.0))
    body = resp.get_data(as_text=True)
    return resp, body, round((time.perf_counter() - started) * 1000, 1)


def _classify(resp, body: str) -> str:
    if resp.status_code != 200:
        return f"http_{resp.status_code}"
    if "[STREAM_DONE]" not in body:
        return "UNTERMINATED"
    if "An unexpected error occurred during synthesis" in body:
        return "generator_error_framed"
    if not body.strip():
        return "EMPTY_STREAM"
    return "complete"


def _answer_chars(body: str) -> int:
    if "[STREAM_START]" not in body:
        return 0
    tail = body.split("[STREAM_START]", 1)[1]
    return len(tail.rsplit("[STREAM_DONE]", 1)[0].strip())


def _record(case: str, resp, body: str, elapsed: float, **extra: object) -> str:
    kind = _classify(resp, body)
    RESULTS.append(
        {
            "case": case,
            "status": resp.status_code,
            "classification": kind,
            "bytes": len(body),
            "answer_chars": _answer_chars(body),
            "elapsed_ms": elapsed,
            **extra,
        }
    )
    print(f"  [{kind:24s}] {case:34s} {elapsed:8.1f} ms  {len(body):7d} B")
    return kind


def _write_report(extra: dict[str, object]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps({"results": RESULTS, **extra}, indent=2, sort_keys=True) + "\n"
    )


class _Boom(Exception):
    pass


def _boom(*_a: object, **_k: object) -> None:
    raise _Boom("injected failure (Day 1 gate)")


def main() -> int:
    from engine import llm

    failures: list[str] = []
    started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print("Day 1 gate — live providers + real route")
    print(f"nvidia primary={llm.NVIDIA_DEFAULT_MODEL}")
    print(f"nvidia fallback={llm.NVIDIA_ACTIVE_FALLBACK_MODEL}")
    print(f"distinct={llm.NVIDIA_DEFAULT_MODEL != llm.NVIDIA_ACTIVE_FALLBACK_MODEL}")

    # --- 1. twenty sequential messages, all must terminate -------------------
    print("\n[1] 20 sequential messages")
    client = _client()
    for idx, query in enumerate(QUERIES, start=1):
        resp, body, elapsed = _post(client, query, session=f"day1-gate-{idx}")
        kind = _record(f"msg_{idx:02d}", resp, body, elapsed, query=query)
        if kind in {"UNTERMINATED", "EMPTY_STREAM"}:
            failures.append(f"msg_{idx:02d} -> {kind}")
    clean = [r for r in RESULTS if r["classification"] == "complete"]
    errored = [r for r in RESULTS if r["classification"] == "generator_error_framed"]
    print(f"  complete={len(clean)} framed_errors={len(errored)}")
    if len(clean) != len(QUERIES):
        failures.append(f"{len(QUERIES) - len(clean)} message(s) were not complete")

    # --- 2. citation sanitisation failure must still be framed ---------------
    print("\n[2] fault: citation sanitisation raises (formerly outside try)")
    from hostapp.routes import chat as chat_route

    original_sanitize = chat_route.sanitize_citations
    chat_route.sanitize_citations = _boom
    try:
        resp, body, elapsed = _post(client, "What is the LoRA rank hyperparameter?", session="fault-sanitise")
    finally:
        chat_route.sanitize_citations = original_sanitize
    kind = _record("fault_citation_sanitisation", resp, body, elapsed)
    if kind != "generator_error_framed":
        failures.append(f"fault_citation_sanitisation -> {kind} (expected framed error)")

    # --- 3. generator exception must still be framed -------------------------
    print("\n[3] fault: generator raises mid-stream")
    original_validate = chat_route.validate_response_citations
    chat_route.validate_response_citations = _boom
    try:
        resp, body, elapsed = _post(client, "How does a B+ tree split a full leaf?", session="fault-generator")
    finally:
        chat_route.validate_response_citations = original_validate
    kind = _record("fault_generator_exception", resp, body, elapsed)
    if kind != "generator_error_framed":
        failures.append(f"fault_generator_exception -> {kind} (expected framed error)")

    # --- 4. auth required, no token: fast rejection, never a hang ------------
    print("\n[4] auth required without token")
    os.environ["ARCHIPELAGO_AUTH_REQUIRED"] = "1"
    try:
        auth_client = _client()
        resp, body, elapsed = _post(auth_client, "What is LoRA?", session="auth-gate")
    finally:
        os.environ["ARCHIPELAGO_AUTH_REQUIRED"] = "0"
    kind = _record("auth_required_no_token", resp, body, elapsed)
    if resp.status_code not in {401, 403}:
        failures.append(f"auth_required_no_token -> HTTP {resp.status_code} (expected 401/403)")
    if elapsed > 10_000:
        failures.append(f"auth_required_no_token took {elapsed} ms (client would appear stuck)")

    # --- 5. XKIRO live -------------------------------------------------------
    print("\n[5] provider: xkiro live")
    os.environ["ARCHIPELAGO_LLM_PROVIDER"] = "xkiro"
    resp, body, elapsed = _post(_client(), "What is adapter fusion?", session="provider-xkiro")
    kind = _record("provider_xkiro", resp, body, elapsed, provider="xkiro")
    if kind != "complete" or _answer_chars(body) < 40:
        failures.append(f"provider_xkiro -> {kind}")

    # --- 6. NVIDIA live ------------------------------------------------------
    print("\n[6] provider: nvidia live")
    os.environ["ARCHIPELAGO_LLM_PROVIDER"] = "nvidia"
    resp, body, elapsed = _post(_client(), "What is a covering index?", session="provider-nvidia")
    kind = _record("provider_nvidia", resp, body, elapsed, provider="nvidia")
    if kind != "complete" or _answer_chars(body) < 40:
        failures.append(f"provider_nvidia -> {kind}")

    # --- 7. real failover: retired model -> fallback model -------------------
    print("\n[7] failover: NVIDIA pinned to a retired model id")
    retired = "nvidia/nemotron-3-super-120b-a12b"
    models_requested: list[str] = []
    real_post = llm.requests.post

    def recording_post(url, **kwargs):  # type: ignore[no-untyped-def]
        models_requested.append(str((kwargs.get("json") or {}).get("model") or ""))
        return real_post(url, **kwargs)

    os.environ["NVIDIA_MODEL"] = retired
    try:
        llm.requests.post = recording_post
        try:
            resp, body, elapsed = _post(
                _client(), "What is the chain rule in backpropagation?", session="failover"
            )
        finally:
            llm.requests.post = real_post
    finally:
        os.environ.pop("NVIDIA_MODEL", None)
    kind = _record(
        "failover_retired_model",
        resp,
        body,
        elapsed,
        provider="nvidia",
        models_requested=models_requested,
    )
    if retired not in models_requested:
        failures.append(f"retired model was never attempted: {models_requested}")
    if llm.NVIDIA_ACTIVE_FALLBACK_MODEL not in models_requested:
        failures.append(f"fallback {llm.NVIDIA_ACTIVE_FALLBACK_MODEL} never used")
    if kind != "complete":
        failures.append(f"failover_retired_model -> {kind}")

    # --- 8. repeated requests on one session --------------------------------
    print("\n[8] repeat: 5 consecutive requests, same session")
    client = _client()
    for idx in range(5):
        resp, body, elapsed = _post(client, "What is a page fault?", session="repeat-session")
        kind = _record(f"repeat_{idx + 1}", resp, body, elapsed)
        if kind in {"UNTERMINATED", "EMPTY_STREAM"}:
            failures.append(f"repeat_{idx + 1} -> {kind}")

    _write_report(
        {
            "started_at": started_at,
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "nvidia_primary": llm.NVIDIA_DEFAULT_MODEL,
            "nvidia_fallback": llm.NVIDIA_ACTIVE_FALLBACK_MODEL,
            "failures": failures,
        }
    )

    print("\n" + "=" * 66)
    if failures:
        print(f"GATE FAILED ({len(failures)} issue(s))")
        for item in failures:
            print(f"  - {item}")
        return 1
    print(f"GATE PASSED — {len(RESULTS)} cases, all terminated correctly")
    print(f"report: {REPORT_PATH.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
