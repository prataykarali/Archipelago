"""Keploy-style HTTP API contract record/replay verifier for live web deployments."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import shutil
import time
from typing import Any

import requests

DEFAULT_TIMEOUT_S = 20.0
DEFAULT_MAX_LATENCY_MS = 15000.0
HTTP_OK = 200
EPOCH_BASELINE = 3
EPOCH_AFTER_REINSTATE = 4
EPOCH_AFTER_REQUARANTINE = 5
EXPECTED_DEMO_POISON_EDGE = "rel_e1f426a3f6f034b2"
SESSION_HEX_BYTES = 6


def _get_nested(payload: dict[str, Any], dotted_path: str) -> Any:
    """Resolve a dotted key path inside a JSON dictionary."""
    cur: Any = payload
    for part in dotted_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _format_value(value: Any, session_id: str) -> Any:
    """Substitute ``{session_id}`` placeholder recursively in request templates."""
    if isinstance(value, str):
        return value.replace("{session_id}", session_id)
    if isinstance(value, dict):
        return {k: _format_value(v, session_id) for k, v in value.items()}
    if isinstance(value, list):
        return [_format_value(item, session_id) for item in value]
    return value


def evaluate_contract(
    contract: dict[str, Any],
    *,
    status_code: int,
    content_type: str,
    body_text: str,
    json_payload: dict[str, Any] | None,
    latency_ms: float,
) -> list[str]:
    """Evaluate one HTTP response against a Keploy-style contract specification."""
    failures: list[str] = []
    expected_status = int(contract["expected_status"])
    if status_code != expected_status:
        failures.append(f"status {status_code} != expected {expected_status}")
    expected_ct = contract.get("content_type_contains")
    if expected_ct and expected_ct not in content_type:
        failures.append(f"content-type {content_type!r} missing {expected_ct!r}")
    min_bytes = int(contract.get("min_body_bytes", 0))
    if min_bytes and len(body_text.encode("utf-8")) < min_bytes:
        failures.append(f"body bytes {len(body_text.encode('utf-8'))} < min {min_bytes}")
    for needle in contract.get("body_contains", []):
        if needle not in body_text:
            failures.append(f"body missing substring {needle!r}")
    max_latency = float(contract.get("max_latency_ms", DEFAULT_MAX_LATENCY_MS))
    if latency_ms > max_latency:
        failures.append(f"latency {latency_ms:.1f}ms > budget {max_latency:.1f}ms")
    if json_payload is None:
        if any(k in contract for k in ("json_equals", "json_len_equals", "json_non_empty")):
            failures.append("response was not valid JSON object")
        return failures
    for path, expected_val in contract.get("json_equals", {}).items():
        actual = _get_nested(json_payload, path)
        if actual != expected_val:
            failures.append(f"{path}={actual!r} != expected {expected_val!r}")
    for path, expected_len in contract.get("json_len_equals", {}).items():
        actual = _get_nested(json_payload, path)
        if not isinstance(actual, (list, dict, str)) or len(actual) != int(expected_len):
            actual_len = len(actual) if isinstance(actual, (list, dict, str)) else None
            failures.append(f"len({path})={actual_len!r} != expected {expected_len}")
    for path in contract.get("json_non_empty", []):
        actual = _get_nested(json_payload, path)
        if not actual:
            failures.append(f"{path} is missing or empty")
    return failures


def _run_quarantine_roundtrip(
    base_url: str,
    http: requests.Session,
    session_id: str,
    edge_id: str,
) -> dict[str, Any]:
    """Exercise stateful quarantine toggle #3 -> #4 -> #5 -> reset #3."""
    steps: list[dict[str, Any]] = []
    failures: list[str] = []
    t_start = time.perf_counter()

    def _post(path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        resp = http.post(f"{base_url}{path}", json=body, timeout=DEFAULT_TIMEOUT_S)
        try:
            data = resp.json()
        except ValueError:
            data = {}
        return resp.status_code, data if isinstance(data, dict) else {}

    s1, d1 = _post(
        "/api/v1/quarantine",
        {"relationship_id": edge_id, "action": "REINSTATED", "session_id": session_id},
    )
    steps.append({"step": "reinstate_3_to_4", "status": s1, "epoch": d1.get("new_corpus_epoch_id")})
    if s1 != HTTP_OK or d1.get("new_corpus_epoch_id") != EPOCH_AFTER_REINSTATE:
        failures.append(f"reinstate got status={s1} epoch={d1.get('new_corpus_epoch_id')}")

    s2, d2 = _post(
        "/api/v1/quarantine",
        {"relationship_id": edge_id, "action": "QUARANTINED", "session_id": session_id},
    )
    steps.append({"step": "requarantine_4_to_5", "status": s2, "epoch": d2.get("new_corpus_epoch_id")})
    if s2 != HTTP_OK or d2.get("new_corpus_epoch_id") != EPOCH_AFTER_REQUARANTINE:
        failures.append(f"requarantine got status={s2} epoch={d2.get('new_corpus_epoch_id')}")

    s3, d3 = _post("/api/v1/reset", {"session_id": session_id})
    steps.append({"step": "reset_to_3", "status": s3, "epoch": d3.get("corpus_epoch_id")})
    if s3 != HTTP_OK or d3.get("corpus_epoch_id") != EPOCH_BASELINE:
        failures.append(f"reset got status={s3} epoch={d3.get('corpus_epoch_id')}")

    latency_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
    return {
        "id": "stateful_quarantine_roundtrip_3_4_5_3",
        "method": "POST",
        "path": "/api/v1/quarantine + /api/v1/reset",
        "passed": len(failures) == 0,
        "latency_ms": latency_ms,
        "steps": steps,
        "failures": failures,
    }


def run_replay(base_url: str, cassette_path: Path, mode: str = "replay") -> dict[str, Any]:
    """Execute contract replay (or refresh recorded response snapshots) against ``base_url``."""
    base = base_url.rstrip("/")
    cassette = json.loads(cassette_path.read_text(encoding="utf-8"))
    session_id = f"qa_keploy_{secrets.token_hex(SESSION_HEX_BYTES)}"
    http = requests.Session()
    results: list[dict[str, Any]] = []
    recorded_snapshots: dict[str, Any] = {}

    for contract in cassette.get("contracts", []):
        method = str(contract["method"]).upper()
        path = _format_value(contract["path"], session_id)
        json_body = (
            _format_value(contract["json_body"], session_id)
            if "json_body" in contract
            else None
        )
        t0 = time.perf_counter()
        try:
            resp = http.request(
                method=method,
                url=f"{base}{path}",
                json=json_body,
                timeout=DEFAULT_TIMEOUT_S,
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            ct = resp.headers.get("Content-Type", "")
            payload: dict[str, Any] | None = None
            if "application/json" in ct:
                try:
                    raw = resp.json()
                    if isinstance(raw, dict):
                        payload = raw
                except ValueError:
                    payload = None
            failures = evaluate_contract(
                contract,
                status_code=resp.status_code,
                content_type=ct,
                body_text=resp.text,
                json_payload=payload,
                latency_ms=latency_ms,
            )
            if mode == "record" and payload is not None:
                recorded_snapshots[contract["id"]] = {
                    "status": resp.status_code,
                    "keys": sorted(payload.keys()),
                }
            results.append(
                {
                    "id": contract["id"],
                    "method": method,
                    "path": path,
                    "status_code": resp.status_code,
                    "latency_ms": latency_ms,
                    "passed": len(failures) == 0,
                    "failures": failures,
                }
            )
        except requests.RequestException as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            results.append(
                {
                    "id": contract["id"],
                    "method": method,
                    "path": path,
                    "status_code": 0,
                    "latency_ms": latency_ms,
                    "passed": False,
                    "failures": [f"request_error: {exc}"],
                }
            )

    edge_id = str(cassette.get("stateful_quarantine_edge_id") or EXPECTED_DEMO_POISON_EDGE)
    try:
        results.append(_run_quarantine_roundtrip(base, http, session_id, edge_id))
    except requests.RequestException as exc:
        results.append(
            {
                "id": "stateful_quarantine_roundtrip_3_4_5_3",
                "method": "POST",
                "path": "/api/v1/quarantine + /api/v1/reset",
                "passed": False,
                "latency_ms": 0.0,
                "failures": [f"request_error: {exc}"],
            }
        )

    passed_count = sum(1 for r in results if r["passed"])
    report: dict[str, Any] = {
        "tool": "keploy_api_replay",
        "keploy_cli_available": shutil.which("keploy") is not None,
        "target_url": base,
        "mode": mode,
        "cassette": str(cassette_path),
        "total": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "all_passed": passed_count == len(results),
        "results": results,
    }
    if mode == "record":
        report["recorded_snapshots"] = recorded_snapshots
    return report


def main() -> int:
    """CLI entrypoint for Keploy-style API contract replay."""
    parser = argparse.ArgumentParser(description="Keploy-style API contract replay runner.")
    parser.add_argument("--url", required=True, help="Base target URL.")
    parser.add_argument(
        "--cassette",
        type=Path,
        default=Path("scripts/qa/cassettes/archipelago_sigir_contracts.json"),
    )
    parser.add_argument("--mode", choices=("replay", "record"), default="replay")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    report = run_replay(args.url, args.cassette, mode=args.mode)
    rendered = json.dumps(report, indent=2)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    print(f"Keploy replay: {report['passed']}/{report['total']} passed (cli={report['keploy_cli_available']})")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
