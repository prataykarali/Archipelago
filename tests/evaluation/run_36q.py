"""Automated 36-case regression runner for Day-6 Golden 36Q and D10 Original 36Q.

Usage:
    python -m tests.evaluation.run_36q --environment local --suite both
    python -m tests.evaluation.run_36q --environment preview --base-url https://<preview>.vercel.app --suite day6
"""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

import requests
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = REPO_ROOT / "docs" / "stabilization" / "runs"

DAY6_PATH = REPO_ROOT / "tests" / "evaluation" / "golden_queries.yaml"
DAY6_EXPECTED_SHA256 = "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3"
DAY6_CONTAMINATED_NUMBERS = {22, 24}

D10_PATH = REPO_ROOT / "docs" / "sigir" / "D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv"
D10_EXPECTED_SHA256 = "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99"

STREAM_MARKER = "\n[STREAM_START]\n"
STREAM_DONE = "[STREAM_DONE]"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_chat_stream(raw: str) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    body = raw
    if STREAM_MARKER in raw:
        head, body = raw.split(STREAM_MARKER, 1)
        try:
            parsed = json.loads(head)
            if isinstance(parsed, dict):
                meta = parsed
        except ValueError:
            pass
    if "[STREAM_META:" in body:
        before, rest = body.split("[STREAM_META:", 1)
        if "]" in rest:
            tmeta_raw, after = rest.split("]", 1)
            try:
                tmeta = json.loads(tmeta_raw)
                if isinstance(tmeta, dict):
                    meta.setdefault("stream_meta", tmeta)
            except ValueError:
                pass
            body = before + after
    body = body.replace(STREAM_DONE, "").strip()
    citations = meta.get("citations") or []
    trace = meta.get("trace") or {}
    return {
        "response_mode": meta.get("response_mode"),
        "response_status": meta.get("response_status") or trace.get("response_status"),
        "route": meta.get("route") or trace.get("intent"),
        "citations_count": len(citations) if isinstance(citations, list) else 0,
        "citation_ids": [
            c.get("evidence_id") for c in citations if isinstance(c, dict) and c.get("evidence_id")
        ],
        "evidence_ids": [
            c.get("canonical_passage_id") or c.get("passage_id") or c.get("doc_id")
            for c in citations
            if isinstance(c, dict)
        ],
        "graph_contribution": bool(
            trace.get("graph_used") or trace.get("render_graph") or meta.get("graph_used")
        ),
        "answer_preview": body[:240],
        "answer_chars": len(body),
        "stream_incomplete": "[STREAM_INCOMPLETE:" in raw,
    }


def _make_requester(environment: str, base_url: str | None, timeout: float):
    if environment == "preview":
        if not base_url:
            raise ValueError("--base-url is required for --environment preview")
        session = requests.Session()
        base = base_url.rstrip("/")

        def _get(path: str) -> tuple[int, dict[str, Any]]:
            r = session.get(f"{base}{path}", timeout=timeout)
            try:
                return r.status_code, r.json()
            except ValueError:
                return r.status_code, {"raw": r.text[:200]}

        def _post_chat(query: str) -> tuple[int, str, float, str | None]:
            t0 = time.perf_counter()
            try:
                r = session.post(f"{base}/api/chat", json={"query": query}, timeout=timeout)
                return r.status_code, r.text, round((time.perf_counter() - t0) * 1000, 1), None
            except Exception as exc:
                return 0, "", round((time.perf_counter() - t0) * 1000, 1), str(exc)

        return _get, _post_chat

    if str(REPO_ROOT / "host_inference") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "host_inference"))
    os.environ.setdefault("ARCHIPELAGO_AUTH_REQUIRED", "0")
    from hostapp.factory import CONTEXT_KEY, create_app

    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    def _get_local(path: str) -> tuple[int, dict[str, Any]]:
        r = client.get(path)
        return r.status_code, r.get_json(silent=True) or {}

    def _post_chat_local(query: str) -> tuple[int, str, float, str | None]:
        # Clear in-memory test-harness rate bucket so 36Q/24Q suites complete without 127.0.0.1 burst 429s
        limiter = app.extensions[CONTEXT_KEY].limiter
        limiter._chat.clear()
        limiter._chat_last_mutation.clear()
        limiter._api.clear()
        limiter._api_last_mutation.clear()
        t0 = time.perf_counter()
        try:
            r = client.post("/api/chat", json={"query": query})
            return (
                r.status_code,
                r.get_data(as_text=True),
                round((time.perf_counter() - t0) * 1000, 1),
                None,
            )
        except Exception as exc:
            return 0, "", round((time.perf_counter() - t0) * 1000, 1), str(exc)

    return _get_local, _post_chat_local


def run_day6(post_chat) -> dict[str, Any]:
    actual_sha = _sha256(DAY6_PATH)
    if actual_sha != DAY6_EXPECTED_SHA256:
        raise RuntimeError(
            f"Frozen Day-6 hash mismatch: expected {DAY6_EXPECTED_SHA256}, got {actual_sha}"
        )
    rows = yaml.safe_load(DAY6_PATH.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    observed_modes: set[int] = set()
    clean_matches = 0
    clean_total = 0
    raw_matches = 0

    for idx, row in enumerate(rows, start=1):
        case_id = f"DAY6-{idx:02d}"
        contaminated = idx in DAY6_CONTAMINATED_NUMBERS
        status_code, raw_text, latency_ms, err = post_chat(row["question"])
        parsed = _parse_chat_stream(raw_text) if status_code == 200 else {}
        obs_mode = parsed.get("response_mode")
        if isinstance(obs_mode, int):
            observed_modes.add(obs_mode)
        exp_mode = int(row["expected_mode"])
        mode_match = obs_mode == exp_mode
        if mode_match:
            raw_matches += 1
        if not contaminated:
            clean_total += 1
            if mode_match:
                clean_matches += 1
        results.append(
            {
                "case_id": case_id,
                "case_number": idx,
                "contaminated": contaminated,
                "query": row["question"],
                "expected_mode": exp_mode,
                "observed_mode": obs_mode,
                "mode_match": mode_match,
                "response_status": parsed.get("response_status"),
                "route": parsed.get("route"),
                "http_status": status_code,
                "citations_count": parsed.get("citations_count", 0),
                "evidence_ids": parsed.get("evidence_ids", []),
                "graph_contribution": parsed.get("graph_contribution", False),
                "latency_ms": latency_ms,
                "error": err or (f"HTTP {status_code}" if status_code != 200 else None),
            }
        )

    return {
        "suite": "day6_golden_36q",
        "instrument_path": "tests/evaluation/golden_queries.yaml",
        "sha256": actual_sha,
        "total_cases": len(results),
        "contaminated_cases": sorted(DAY6_CONTAMINATED_NUMBERS),
        "raw_mode_matches": raw_matches,
        "clean_denominator": clean_total,
        "clean_mode_matches": clean_matches,
        "clean_mode_rate_pct": round((clean_matches / clean_total) * 100, 2)
        if clean_total
        else 0.0,
        "observed_distinct_modes": sorted(observed_modes),
        "historical_clean_baseline": "21/34 (61.76%, descriptive only)",
        "results": results,
    }


def run_d10(post_chat) -> dict[str, Any]:
    actual_sha = _sha256(D10_PATH)
    if actual_sha != D10_EXPECTED_SHA256:
        raise RuntimeError(
            f"Frozen D10 hash mismatch: expected {D10_EXPECTED_SHA256}, got {actual_sha}"
        )
    with D10_PATH.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    results: list[dict[str, Any]] = []
    http_ok = 0
    for row in rows:
        status_code, raw_text, latency_ms, err = post_chat(row["query"])
        parsed = _parse_chat_stream(raw_text) if status_code == 200 else {}
        if status_code == 200:
            http_ok += 1
        results.append(
            {
                "case_id": row["query_id"],
                "domain": row["domain"],
                "question_type": row["question_type"],
                "query": row["query"],
                "historical_after_route": row.get("after_route"),
                "observed_mode": parsed.get("response_mode"),
                "response_status": parsed.get("response_status"),
                "observed_route": parsed.get("route"),
                "http_status": status_code,
                "citations_count": parsed.get("citations_count", 0),
                "evidence_ids": parsed.get("evidence_ids", []),
                "latency_ms": latency_ms,
                "error": err or (f"HTTP {status_code}" if status_code != 200 else None),
            }
        )

    return {
        "suite": "d10_36q",
        "instrument_path": "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv",
        "sha256": actual_sha,
        "total_cases": len(results),
        "http_200_count": http_ok,
        "v5_answerable_count": 0,
        "scientific_notice": (
            "D10 36Q has 0/36 V5-answerable questions and 0 human gold answers; HTTP 200 counts "
            "reflect endpoint diagnostics against the legacy fixture, NOT V5 research performance."
        ),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=["local", "preview"], default="local")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--suite", choices=["day6", "d10", "both"], default="both")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    get_fn, post_chat = _make_requester(args.environment, args.base_url, args.timeout)
    _v_code, version_payload = get_fn("/api/research/version")
    _h_code, health_payload = get_fn("/api/research/health")

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report: dict[str, Any] = {
        "run_id": run_id,
        "environment": args.environment,
        "base_url": args.base_url or "flask_test_client",
        "version_manifest": version_payload,
        "research_health": health_payload,
        "suites": {},
    }

    if args.suite in ("day6", "both"):
        report["suites"]["day6"] = run_day6(post_chat)
    if args.suite in ("d10", "both"):
        report["suites"]["d10"] = run_d10(post_chat)

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    json_out = RUNS_DIR / f"run_36q_{args.environment}_{run_id}.json"
    json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        f"# 36Q Diagnostic Run `{run_id}` (`{args.environment}`)",
        "",
        f"- **Release SHA**: `{version_payload.get('git_commit_sha', 'unknown')}`",
        f"- **V5 Evidence Eligible**: `{health_payload.get('evidence_eligible')}` | **Graph Qualified**: `{health_payload.get('graph_qualified')}`",
        "",
    ]
    for s_key, s_val in report["suites"].items():
        md_lines.append(f"## Suite `{s_key}` (`{s_val['instrument_path']}`)")
        md_lines.append(f"- SHA-256: `{s_val['sha256']}`")
        if s_key == "day6":
            md_lines.append(
                f"- Clean mode match: `{s_val['clean_mode_matches']}/{s_val['clean_denominator']}` ({s_val['clean_mode_rate_pct']}%) — Historical clean baseline: `{s_val['historical_clean_baseline']}`"
            )
            md_lines.append(f"- Observed distinct modes: `{s_val['observed_distinct_modes']}`")
        else:
            md_lines.append(
                f"- HTTP 200 responses: `{s_val['http_200_count']}/{s_val['total_cases']}` | V5-answerable: `0/36`"
            )
        md_lines.append("")
    md_out = RUNS_DIR / f"run_36q_{args.environment}_{run_id}.md"
    md_out.write_text("\n".join(md_lines), encoding="utf-8")

    print(f"Wrote {json_out} and {md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
