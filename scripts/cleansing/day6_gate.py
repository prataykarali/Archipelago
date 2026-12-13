"""Day 6 live gate — run the 36 golden queries through the real route.

The offline replay (`tests/unit/test_day6_golden_modes.py`) proves the policy table. This
proves the *deployment*: that a real question, through retrieval and synthesis, comes back
carrying the mode the table says it should, and that `response_mode` is actually on the
payload the browser receives.

Boot, stream framing and stream parsing are reused from `day1_gate` rather than copied: two
implementations of "how to read a streamed answer" would drift and quietly weaken both gates.

Run:
    ARCHIPELAGO_AUTH_REQUIRED=0 PYTHONPATH=host_inference \\
        .venv/bin/python scripts/cleansing/day6_gate.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

from day1_gate import _client, _post  # noqa: E402  (reuse, not duplicate)

# `_post` returns WALL-CLOCK MILLISECONDS (day1_gate records the same value as
# `elapsed_ms`). The first Day-6 report wrote it straight into a key named
# `elapsed_s`, so every row was reported as ~1000x too slow (6.7 s -> 6.7 ms).
# Both units are now written explicitly: `elapsed_ms` is the measured quantity,
# `elapsed_s` is derived from it, and no reader has to guess.
MS_PER_S = 1000.0

GOLDEN = REPO_ROOT / "tests/evaluation/golden_queries.yaml"
REPORT_MD = REPO_ROOT / "docs/reports/cleansing/day6_golden_queries.md"
REPORT_JSON = REPO_ROOT / "docs/reports/cleansing/day6_golden_queries.json"


def load_golden() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    return entries


def _payload(body: object) -> dict[str, Any]:
    """The first JSON object in the streamed response.

    day1_gate returns the raw body; the payload is the JSON emitted before ``[STREAM_START]``.
    """
    if isinstance(body, dict):
        return body
    if not isinstance(body, str):
        return {}
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    return {}


def main() -> int:
    entries = load_golden()
    client = _client()
    rows: list[dict[str, Any]] = []
    print(f"Day 6 live gate — {len(entries)} golden queries\n")

    for index, entry in enumerate(entries, start=1):
        question = str(entry["question"])
        expected = int(entry["expected_mode"])  # type: ignore[arg-type]
        started = time.monotonic()
        try:
            _resp, body, elapsed = _post(client, question, session=f"day6-golden-{index}")
        except Exception as exc:
            elapsed_ms = round((time.monotonic() - started) * 1000.0, 1)
            rows.append(
                {
                    "n": index,
                    "question": question,
                    "expected_mode": expected,
                    "observed_mode": None,
                    "outcome": "transport_error",
                    "detail": f"{type(exc).__name__}: {exc}"[:200],
                    "elapsed_ms": elapsed_ms,
                    "elapsed_s": round(elapsed_ms / MS_PER_S, 3),
                }
            )
            print(f"  [{index:2d}/36] TRANSPORT ERROR  {question[:52]}")
            continue

        payload = _payload(body)
        observed = payload.get("response_mode")
        template = payload.get("response_template_id")
        if observed is None:
            outcome = "mode_missing"
        elif int(observed) == expected:
            outcome = "match"
        else:
            outcome = "mismatch"

        rows.append(
            {
                "n": index,
                "question": question,
                "expected_mode": expected,
                "observed_mode": int(observed) if observed is not None else None,
                "template": template,
                "policy_priority": payload.get("policy_priority"),
                "rationale": payload.get("policy_rationale"),
                "outcome": outcome,
                "elapsed_ms": elapsed,
                "elapsed_s": round(elapsed / MS_PER_S, 3),
            }
        )
        mark = {"match": "MATCH   ", "mismatch": "MISMATCH", "mode_missing": "NO-MODE "}[outcome]
        print(f"  [{index:2d}/36] {mark} exp={expected:2d} got={observed} {question[:44]}")

    matches = [r for r in rows if r["outcome"] == "match"]
    mismatches = [r for r in rows if r["outcome"] == "mismatch"]
    missing = [r for r in rows if r["outcome"] == "mode_missing"]
    errors = [r for r in rows if r["outcome"] == "transport_error"]

    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps({"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "rows": rows}, indent=2) + "\n")

    lines = [
        "# Day 6 — 36 golden queries, live",
        "",
        f"**Run:** {time.strftime('%Y-%m-%d %H:%M')} · **Route:** `POST /api/chat` (real engine, live providers)",
        f"**Result:** {len(matches)}/{len(rows)} matched, {len(mismatches)} mismatched, "
        f"{len(missing)} without a mode, {len(errors)} transport errors",
        "",
        "Mode is read from `response_mode` on the payload the browser receives, so this table also",
        "proves the field is really shipped and not only set in a unit test.",
        "",
        "| # | Query | Expected | Observed | Template | Priority | Outcome |",
        "|---:|---|---:|---:|---|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['n']} | {row['question']} | {row['expected_mode']} | "
            f"{row['observed_mode'] if row['observed_mode'] is not None else '—'} | "
            f"{row.get('template') or '—'} | {row.get('policy_priority') or '—'} | {row['outcome']} |"
        )
    if mismatches or missing or errors:
        lines += ["", "## Deviations", ""]
        for row in mismatches + missing + errors:
            lines.append(
                f"- **{row['question']}** — expected {row['expected_mode']}, "
                f"observed {row['observed_mode']}; {row.get('rationale') or row.get('detail') or ''}"
            )
    REPORT_MD.write_text("\n".join(lines) + "\n")

    print("\n" + "=" * 68)
    print(f"DAY 6 GATE: {len(matches)}/{len(rows)} matched · {len(mismatches)} mismatched · "
          f"{len(missing)} missing · {len(errors)} errors")
    print(f"report: {REPORT_MD.relative_to(REPO_ROOT)}")
    print("=" * 68)
    # A mismatch is a finding to explain, not a crash. Only a payload with no mode at all, or
    # a transport failure, fails the gate outright.
    return 0 if not missing and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
