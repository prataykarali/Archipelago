"""Runner for the fresh 24-query gap-filling diagnostic suite (tests/evaluation/diagnostic_24q.yaml).

Usage:
    python -m tests.evaluation.run_24q --environment local
    python -m tests.evaluation.run_24q --environment preview --base-url https://<preview>.vercel.app
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from tests.evaluation.run_36q import _make_requester, _parse_chat_stream

REPO_ROOT = Path(__file__).resolve().parents[2]
DIAG24_PATH = REPO_ROOT / "tests" / "evaluation" / "diagnostic_24q.yaml"
RUNS_DIR = REPO_ROOT / "docs" / "stabilization" / "runs"


def run_24q(environment: str, base_url: str | None, timeout: float) -> dict[str, Any]:
    sha256 = hashlib.sha256(DIAG24_PATH.read_bytes()).hexdigest()
    spec = yaml.safe_load(DIAG24_PATH.read_text(encoding="utf-8"))
    queries = spec.get("queries") or []
    get_fn, post_chat = _make_requester(environment, base_url, timeout)
    _v_code, version_payload = get_fn("/api/research/version")
    _h_code, health_payload = get_fn("/api/research/health")

    results: list[dict[str, Any]] = []
    http_ok = 0
    for row in queries:
        status_code, raw_text, latency_ms, err = post_chat(row["query"])
        parsed = _parse_chat_stream(raw_text) if status_code == 200 else {}
        if status_code == 200:
            http_ok += 1
        results.append(
            {
                "case_id": row["id"],
                "category": row["category"],
                "domain": row["domain"],
                "expected_status": row["expected_status"],
                "observed_status": parsed.get("response_status"),
                "observed_mode": parsed.get("response_mode"),
                "http_status": status_code,
                "citations_count": parsed.get("citations_count", 0),
                "latency_ms": latency_ms,
                "error": err or (f"HTTP {status_code}" if status_code != 200 else None),
            }
        )

    return {
        "run_id": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "environment": environment,
        "base_url": base_url or "flask_test_client",
        "sha256": sha256,
        "version_manifest": version_payload,
        "research_health": health_payload,
        "total_cases": len(results),
        "http_200_count": http_ok,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=["local", "preview"], default="local")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    report = run_24q(args.environment, args.base_url, args.timeout)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out = RUNS_DIR / f"run_24q_{args.environment}_{report['run_id']}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"24Q Diagnostic: {report['http_200_count']}/{report['total_cases']} HTTP 200 -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
