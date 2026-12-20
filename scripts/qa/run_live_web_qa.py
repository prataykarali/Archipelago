"""Unified runner for Visual QA + Keploy API Contract Replay + Shannon Security Probes."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.qa.keploy_api_replay import run_replay  # noqa: E402
from scripts.qa.live_visual_qa import run_visual_qa  # noqa: E402
from scripts.qa.shannon_live_probe import run_probes  # noqa: E402

DEFAULT_CASSETTE = REPO_ROOT / "scripts" / "qa" / "cassettes" / "archipelago_sigir_contracts.json"


def _render_markdown(summary: dict[str, Any]) -> str:
    """Format aggregated QA report as Markdown."""
    lines: list[str] = [
        "# Live Web QA Report",
        "",
        f"- **Target URL:** `{summary['target_url']}`",
        f"- **Timestamp (UTC):** `{summary['timestamp_utc']}`",
        f"- **Overall P0 Verdict:** **{'PASS' if summary['all_p0_passed'] else 'FAIL'}**",
        "",
    ]
    keploy = summary.get("keploy")
    if keploy:
        lines += [
            "## Pillar 2 — Keploy-Style API Contract Replay",
            f"- Result: `{keploy['passed']}/{keploy['total']}` passed (native `keploy` CLI available: `{keploy['keploy_cli_available']}`)",
            "",
            "| Contract | Method | Latency (ms) | Status | Failures |",
            "|---|---|---:|---|---|",
        ]
        for r in keploy["results"]:
            status = "PASS" if r["passed"] else "FAIL"
            fail_str = "; ".join(r.get("failures", [])) or "-"
            lines.append(f"| `{r['id']}` | `{r['method']}` | {r.get('latency_ms', 0)} | {status} | {fail_str} |")
        lines.append("")

    shannon = summary.get("shannon")
    if shannon:
        lines += [
            "## Pillar 3 — Shannon-Style Live Security Probes",
            f"- P0 failures: `{shannon['p0_failed']}` | P1 advisory warnings: `{shannon['p1_warnings']}`",
            "",
            "| Probe | Category | Severity | Result | Detail |",
            "|---|---|---|---|---|",
        ]
        for f in shannon["findings"]:
            verdict = "PASS" if f["passed"] else ("FAIL" if f["severity"] == "P0" else "WARN")
            lines.append(f"| `{f['id']}` | `{f['category']}` | {f['severity']} | {verdict} | {f['detail']} |")
        lines.append("")

    visual = summary.get("visual")
    if visual:
        lines += [
            "## Pillar 1 — Visual QA (Playwright Desktop 1440x900 + Mobile 390x844)",
            f"- Screenshots captured: `{visual['views_captured']}`",
            f"- Console errors: `{len(visual['console_errors'])}`",
            f"- Page errors: `{len(visual['page_errors'])}`",
            f"- Failed HTTP requests (>=400): `{len(visual['failed_requests'])}`",
            f"- Horizontal overflow issues: `{visual['overflow_issues']}`",
            f"- Broken images: `{visual['broken_image_issues']}`",
            f"- Bad tokens (`undefined`/`NaN`) in F2 card: `{visual['bad_token_issues']}`",
            f"- Login check: `{visual.get('checks', {}).get('login', {})}`",
            "",
            "| View | Overflow (px) | F2 Font | Canvases | Screenshot |",
            "|---|---:|---|---|---|",
        ]
        for v in visual["views"]:
            lines.append(
                f"| `{v['name']}` | {v['overflow_px']} | `{v.get('f2_font') or '-'}` | `{v.get('canvases', [])}` | `{Path(v['screenshot']).name}` |"
            )
        if visual["console_errors"]:
            lines += ["", "### Console Errors", *[f"- `{e}`" for e in visual["console_errors"]]]
        if visual["page_errors"]:
            lines += ["", "### Page Errors", *[f"- `{e}`" for e in visual["page_errors"]]]
        if visual["failed_requests"]:
            lines += ["", "### Failed HTTP Requests", *[f"- `{e}`" for e in visual["failed_requests"]]]
        lines.append("")

    lines += [
        "## Next Required Step (Zero Blind Context)",
        "Inspect **every** PNG file listed above with `read_file` before declaring visual sign-off.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """CLI entrypoint running all enabled QA pillars."""
    parser = argparse.ArgumentParser(description="Run 4-pillar live web QA suite.")
    parser.add_argument("--url", default="https://archipelago-sigir.vercel.app")
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/live_qa/latest"))
    parser.add_argument("--cassette", type=Path, default=DEFAULT_CASSETTE)
    parser.add_argument("--skip-visual", action="store_true")
    parser.add_argument("--skip-keploy", action="store_true")
    parser.add_argument("--skip-shannon", action="store_true")
    parser.add_argument("--record-cassette", action="store_true")
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "target_url": args.url.rstrip("/"),
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }

    p0_ok = True
    if not args.skip_keploy:
        mode = "record" if args.record_cassette else "replay"
        keploy = run_replay(args.url, args.cassette, mode=mode)
        (out_dir / "keploy_replay.json").write_text(json.dumps(keploy, indent=2), encoding="utf-8")
        summary["keploy"] = keploy
        p0_ok = p0_ok and bool(keploy["all_passed"])

    if not args.skip_shannon:
        shannon = run_probes(args.url)
        (out_dir / "shannon_probe.json").write_text(json.dumps(shannon, indent=2), encoding="utf-8")
        summary["shannon"] = shannon
        p0_ok = p0_ok and bool(shannon["all_p0_passed"])

    if not args.skip_visual:
        visual = run_visual_qa(args.url, out_dir)
        (out_dir / "visual_qa.json").write_text(json.dumps(visual, indent=2), encoding="utf-8")
        summary["visual"] = visual
        p0_ok = p0_ok and bool(visual["all_passed"])

    summary["all_p0_passed"] = p0_ok
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    report_md = _render_markdown(summary)
    (out_dir / "LIVE_QA_REPORT.md").write_text(report_md, encoding="utf-8")
    print(f"Saved report to {out_dir / 'LIVE_QA_REPORT.md'} (all_p0_passed={p0_ok})")
    return 0 if p0_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
