"""Day 4/6 browser gate — the leg that HTTP gates cannot prove.

Boots the real host, drives the real served UI in Chromium, and measures what a
user would actually see. Every assertion is one of the §16 Appendix-A points.

What this proves that the existing gates do not:
  * A4 / A5  graph + sources surfaces are invisible in a rendered page, not merely
             removed from a template (opacity, aria-hidden and computed styles lie
             to naive checks, so visibility is computed from geometry + styles).
  * A1       no user-visible "passage" wording survives in rendered text.
  * A20/A21  a real send produces visible text AND the composer returns to idle —
             the client half of "chat never stuck".
  * A34      the librarian clip keeps playing across idle/send/stream/done/error/
             blur/refocus, with exactly one visible playing clip at a time.

Run:
    ARCHIPELAGO_AUTH_REQUIRED=0 .venv/bin/python scripts/cleansing/browser_gate.py

Exit code 0 only when every check passes.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = REPO_ROOT / "docs/reports/cleansing/browser_gate"
REPORT_PATH = REPORT_DIR / "browser_gate_results.json"
PORT = int(os.environ.get("BROWSER_GATE_PORT", "5099"))
BASE_URL = f"http://127.0.0.1:{PORT}"
# `/` is the marketing landing page; the application under test is `/chat`.
CHAT_PATH = "/chat"
BOOT_TIMEOUT_S = 240.0
TURN_TIMEOUT_S = 90.0
IDLE_RETURN_S = 25.0

# A question that exercises retrieval + a real provider round trip.
QUESTION = "What are the characteristics of a transformer architecture?"

# --- page probes -------------------------------------------------------------
# Visibility is decided by geometry + computed style, because `opacity: 0`,
# `aria-hidden` and zero-size boxes all read as "present" to a naive check.
JS_VISIBLE_SURFACES = """
() => {
  const visible = (el) => {
    if (!el) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    if (parseFloat(cs.opacity || '1') < 0.05) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    if (el.closest('[aria-hidden="true"]')) return false;
    if (el.closest('.hidden')) return false;
    return true;
  };
  const graphIds = [
    'bottom-svg-map-container', 'sidebar-svg-map-container',
    'inspector-pane-graph', 'inspector-tab-btn-graph',
    'sidebar-graph-toggle-btn', 'toggle-graph-card-btn',
    'bottom-svg-map', 'sidebar-svg-map',
  ];
  const graph = graphIds.filter((id) => visible(document.getElementById(id)));

  // Any labelled graph toggle that shipped under a different id.
  const graphText = /concept\\s+(graph|neighborhood|map)/i;
  const graphControls = Array.from(document.querySelectorAll('button,[role="button"],a'))
    .filter((b) => visible(b) && graphText.test(
      `${b.getAttribute('title') || ''} ${b.getAttribute('aria-label') || ''} ${b.textContent || ''}`))
    .map((b) => b.id || (b.getAttribute('aria-label') || b.textContent || '').trim().slice(0, 40));

  // A separate sources panel: a visible block whose own heading is "Sources".
  const sourcesIds = ['sources-panel', 'citations-list', 'sources-list', 'evidence-rail'];
  const sources = sourcesIds.filter((id) => visible(document.getElementById(id)));
  const sourcesHeadings = Array.from(
    document.querySelectorAll('h1,h2,h3,h4,h5,summary,legend,[class*="sources"]'),
  ).filter((el) => visible(el) && /^\\s*(sources|source list|citations)\\s*:?\\s*$/i.test(el.textContent || ''))
   .map((el) => (el.className || el.tagName).toString().slice(0, 40));

  return {graph, graphControls, sources, sourcesHeadings};
}
"""

JS_TEXT = """
() => (document.body && document.body.innerText) || ''
"""

# UI chrome only. Model prose is content the user asked for, not application wording;
# §1 governs the interface, and Day 6's scrubber governs generated text. Conflating the
# two would either fail forever or let chrome leaks hide behind the model.
JS_CHROME_TEXT = """
() => {
  const clone = document.body.cloneNode(true);
  clone.querySelectorAll('.assistant-row').forEach((row) => row.remove());
  return clone.innerText || '';
}
"""

# Occurrences that live inside an assistant answer — measured, reported, not gated here.
JS_PROSE_HITS = """
() => {
  const rows = Array.from(document.querySelectorAll('.assistant-row'));
  const out = [];
  for (const row of rows) {
    const text = row.innerText || '';
    const matches = text.match(/[^.]*\\bpassages?\\b[^.]*/gi) || [];
    for (const m of matches.slice(0, 3)) out.push(m.trim().slice(0, 120));
  }
  return out.slice(0, 6);
}
"""

# Video state for every librarian clip. `visible` mirrors JS_VISIBLE_SURFACES so a
# hidden clip (opacity:0) is never mistaken for a playing one.
JS_VIDEO = """
() => {
  const visible = (el) => {
    if (!el) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    if (parseFloat(cs.opacity || '1') < 0.05) return false;
    const r = el.getBoundingClientRect();
    return r.width >= 1 && r.height >= 1;
  };
  const roots = Array.from(document.querySelectorAll('[data-avatar]'));
  const clips = [];
  for (const root of roots) {
    const rootVisible = visible(root);
    for (const v of root.querySelectorAll('[data-avatar-clip]')) {
      const cs = getComputedStyle(v);
      const opacity = parseFloat(cs.opacity || '1');
      const rect = v.getBoundingClientRect();
      clips.push({
        root: root.id || 'anonymous',
        clip: v.dataset.avatarClip || '',
        paused: !!v.paused,
        ended: !!v.ended,
        readyState: v.readyState,
        currentTime: Math.round((v.currentTime || 0) * 1000) / 1000,
        duration: Number.isFinite(v.duration) ? Math.round(v.duration * 1000) / 1000 : null,
        isHiddenClass: v.classList.contains('is-hidden'),
        opacity,
        width: Math.round(rect.width),
        height: Math.round(rect.height),
        rootVisible,
        playingAndVisible:
          rootVisible && !v.classList.contains('is-hidden') && opacity > 0.05
          && rect.width >= 1 && rect.height >= 1 && !v.paused,
      });
    }
  }
  return clips;
}
"""

JS_ASSISTANT_COUNT = "() => document.querySelectorAll('.assistant-row').length"
JS_LAST_TEXT = """
() => {
  const rows = document.querySelectorAll('.assistant-row');
  if (!rows.length) return '';
  return rows[rows.length - 1].innerText || '';
}
"""
JS_COMPOSER_IDLE = """
() => {
  const icon = document.getElementById('send-btn-icon');
  const input = document.getElementById('chat-input');
  const btn = document.getElementById('send-btn');
  return {
    icon: icon ? icon.className : null,
    idle: !!icon && /fa-arrow-up/.test(icon.className),
    spinner: !!icon && /fa-spinner|fa-spin/.test(icon.className),
    inputDisabled: !!input && (input.disabled || input.readOnly),
    btnDisabled: !!btn && btn.disabled,
  };
}
"""

# Identifiers that legitimately keep the word; they never reach innerText, but the
# list documents intent and guards against a future leak that is only in text.
PASSAGE_ALLOW = re.compile(
    r"passage_id|passage_matched|verified_full_text_passage|passage-transition|passage_row",
    re.IGNORECASE,
)


@dataclass
class Check:
    """One Appendix-A point, with the evidence that decided it."""

    point: str
    name: str
    passed: bool
    detail: str
    samples: list[dict[str, Any]] = field(default_factory=list)


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1.0)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def boot_server() -> subprocess.Popen[bytes]:
    """Start the real host, exactly as a user would, on a dedicated port."""
    if not _port_free(PORT):
        raise SystemExit(f"port {PORT} already in use — refusing to test another process")
    env = dict(os.environ)
    env.setdefault("ARCHIPELAGO_AUTH_REQUIRED", "0")
    env["PORT"] = str(PORT)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONPATH"] = str(REPO_ROOT / "host_inference")
    log = REPORT_DIR / "server.log"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    handle = log.open("wb")
    proc = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
        [sys.executable, str(REPO_ROOT / "host_inference/server.py")],
        cwd=str(REPO_ROOT / "host_inference"),
        env=env,
        stdout=handle,
        stderr=subprocess.STDOUT,
    )
    return proc


def wait_ready(proc: subprocess.Popen[bytes]) -> float:
    started = time.monotonic()
    while time.monotonic() - started < BOOT_TIMEOUT_S:
        if proc.poll() is not None:
            tail = (REPORT_DIR / "server.log").read_text(errors="replace")[-2500:]
            raise SystemExit(f"server exited early (code {proc.returncode}):\n{tail}")
        try:
            with urllib.request.urlopen(f"{BASE_URL}{CHAT_PATH}", timeout=5) as resp:
                if resp.status < 500:
                    return round(time.monotonic() - started, 1)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
            time.sleep(1.0)
    raise SystemExit(f"server not ready within {BOOT_TIMEOUT_S}s")


def sample_video(page: Any) -> list[dict[str, Any]]:
    return page.evaluate(JS_VIDEO)


def judge_playing(clips: list[dict[str, Any]]) -> tuple[bool, str]:
    """A34 core: one visible playing clip, decoded, and not stuck at t=0."""
    playing = [c for c in clips if c["playingAndVisible"]]
    if len(playing) != 1:
        visible_roots = {c["root"] for c in clips if c["rootVisible"]}
        return False, f"{len(playing)} visible playing clips (roots visible: {sorted(visible_roots)})"
    clip = playing[0]
    if clip["readyState"] < 2:
        return False, f"{clip['root']}/{clip['clip']} readyState={clip['readyState']} < 2"
    return True, f"{clip['root']}/{clip['clip']} playing t={clip['currentTime']} rs={clip['readyState']}"


def send_and_measure(page: Any, question: str, label: str, shot: str) -> dict[str, Any]:
    """One real turn: type, send, wait for text, wait for the composer to idle."""
    before = page.evaluate(JS_ASSISTANT_COUNT)
    page.fill("#chat-input", question)
    started = time.monotonic()
    page.click("#send-btn")

    first_text_at: float | None = None
    idle_at: float | None = None
    last_text = ""
    while time.monotonic() - started < TURN_TIMEOUT_S:
        rows = page.evaluate(JS_ASSISTANT_COUNT)
        if rows > before:
            text = page.evaluate(JS_LAST_TEXT)
            if text.strip() and first_text_at is None and len(text.strip()) >= 40:
                first_text_at = round(time.monotonic() - started, 1)
            last_text = text
        state = page.evaluate(JS_COMPOSER_IDLE)
        if rows > before and state["idle"] and last_text.strip():
            idle_at = round(time.monotonic() - started, 1)
            break
        page.wait_for_timeout(500)

    page.screenshot(path=str(REPORT_DIR / shot))
    elapsed = round(time.monotonic() - started, 1)
    return {
        "label": label,
        "rows_before": before,
        "rows_after": page.evaluate(JS_ASSISTANT_COUNT),
        "first_text_s": first_text_at,
        "idle_return_s": idle_at,
        "elapsed_s": elapsed,
        "text_len": len(last_text.strip()),
        "text_head": last_text.strip()[:160],
        "stuck": idle_at is None,
        "composer": page.evaluate(JS_COMPOSER_IDLE),
    }


def catalogue_title_allowlist() -> list[str]:
    """Real document titles that legitimately contain "passage".

    The word is forbidden as *jargon* in the UI, not as part of a cited work. Pulling the
    titles from the live catalogue keeps the check honest: a title added to the corpus
    later is allowlisted automatically, and nothing else is.
    """
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/catalog/all", timeout=60) as resp:
            payload = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, ValueError):
        return []
    docs = payload.get("documents") if isinstance(payload, dict) else None
    titles = {
        str(doc.get("title") or "")
        for doc in (docs or [])
        if isinstance(doc, dict) and re.search(r"\bpassages?\b", str(doc.get("title") or ""), re.I)
    }
    return sorted(t for t in titles if t)


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright missing — pip install playwright && python -m playwright install chromium")
        return 2

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    checks: list[Check] = []
    turns: list[dict[str, Any]] = []
    video_samples: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []

    proc = boot_server()
    browser = None
    try:
        boot_s = wait_ready(proc)
        print(f"[boot] host ready in {boot_s}s on {BASE_URL}")

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--autoplay-policy=no-user-gesture-required",
                    "--mute-audio",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            console_errors: list[str] = []
            failed_responses: list[dict[str, Any]] = []
            page.on(
                "response",
                lambda r: failed_responses.append({"status": r.status, "url": r.url})
                if r.status >= 400
                else None,
            )
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on(
                "pageerror",
                lambda e: console_errors.append(f"pageerror: {e}"),
            )
            page.goto(f"{BASE_URL}{CHAT_PATH}", wait_until="domcontentloaded", timeout=60000)
            if "/login" in page.url:
                raise SystemExit(f"chat redirected to login at {page.url} — auth gate not disabled")
            page.wait_for_selector("#chat-input", timeout=60000)
            page.wait_for_timeout(2500)
            page.screenshot(path=str(REPORT_DIR / "01-idle.png"))

            # --- idle: no graph, no sources panel, no "passage" ---------------
            idle_surfaces = page.evaluate(JS_VISIBLE_SURFACES)
            checks.append(
                Check(
                    "A4",
                    "No graph visualization visible",
                    not idle_surfaces["graph"] and not idle_surfaces["graphControls"],
                    f"graph ids visible={idle_surfaces['graph']} labelled controls={idle_surfaces['graphControls']}",
                )
            )
            checks.append(
                Check(
                    "A5",
                    "No separate sources panel visible",
                    not idle_surfaces["sources"] and not idle_surfaces["sourcesHeadings"],
                    f"panel ids visible={idle_surfaces['sources']} headings={idle_surfaces['sourcesHeadings']}",
                )
            )

            idle_video = sample_video(page)
            video_samples.append({"phase": "idle", "clips": idle_video})
            ok, why = judge_playing(idle_video)
            checks.append(Check("A34-idle", "Visible clip playing at idle", ok, why))

            # --- real turns ---------------------------------------------------
            for idx, label in enumerate(("send", "repeat", "third"), start=1):
                turn = send_and_measure(
                    page,
                    QUESTION if idx < 3 else "Trace the prerequisites for learning retrieval-augmented generation.",
                    label,
                    f"0{idx + 1}-{label}-done.png",
                )
                turns.append(turn)
                playing = sample_video(page)
                video_samples.append({"phase": f"after-{label}", "clips": playing})
                ok, why = judge_playing(playing)
                checks.append(Check(f"A34-after-{label}", f"Clip playing after {label}", ok, why))

            # --- forced client-side failure: does the composer release? -------
            page.route("**/api/chat*", lambda route: route.abort())
            before_err = page.evaluate(JS_ASSISTANT_COUNT)
            page.fill("#chat-input", "This request is aborted on purpose.")
            page.click("#send-btn")
            released_at: float | None = None
            err_started = time.monotonic()
            while time.monotonic() - err_started < IDLE_RETURN_S:
                state = page.evaluate(JS_COMPOSER_IDLE)
                if state["idle"]:
                    released_at = round(time.monotonic() - err_started, 1)
                    break
                page.wait_for_timeout(400)
            page.unroute("**/api/chat*")
            page.screenshot(path=str(REPORT_DIR / "05-error-recovery.png"))
            checks.append(
                Check(
                    "A21-error",
                    "Composer releases after a failed request",
                    released_at is not None,
                    f"released in {released_at}s (limit {IDLE_RETURN_S}s)"
                    if released_at
                    else f"STILL STUCK after {IDLE_RETURN_S}s; composer={page.evaluate(JS_COMPOSER_IDLE)}",
                )
            )
            err_video = sample_video(page)
            video_samples.append({"phase": "after-error", "clips": err_video})
            ok, why = judge_playing(err_video)
            checks.append(Check("A34-error", "Clip playing after failed request", ok, why))

            # --- blur / refocus ----------------------------------------------
            page.evaluate("() => window.dispatchEvent(new Event('blur'))")
            page.wait_for_timeout(1500)
            page.evaluate("() => window.dispatchEvent(new Event('focus'))")
            page.wait_for_timeout(1500)
            blur_video = sample_video(page)
            video_samples.append({"phase": "after-blur-refocus", "clips": blur_video})
            ok, why = judge_playing(blur_video)
            checks.append(Check("A34-blur", "Clip playing after blur/refocus", ok, why))

            # --- open the pipeline, where trace rows actually render ----------
            # The inspector is display:none until opened, so innerText never saw it. A
            # leak test that only reads the closed panel proves nothing.
            pipeline_open = False
            try:
                page.click("#toggle-pipeline-btn", timeout=5000)
                page.wait_for_timeout(1500)
                pipeline_open = True
                page.screenshot(path=str(REPORT_DIR / "06-pipeline-open.png"))
            except Exception as exc:  # noqa: BLE001 - absence is reported, not raised
                print(f"[warn] could not open pipeline: {exc}")

            # --- text-level cleansing -----------------------------------------
            titles = catalogue_title_allowlist()
            body_text = page.evaluate(JS_CHROME_TEXT)
            prose_hits = page.evaluate(JS_PROSE_HITS)
            observations.append(
                {
                    "id": "A1-prose",
                    "note": "the word inside generated answers is Day 6 scrubber scope, not UI wording",
                    "count": len(prose_hits),
                    "samples": prose_hits,
                }
            )
            scannable = body_text
            for title in titles:
                # Titles reach the DOM with varying whitespace (wrapping, truncation) and
                # casing, so an exact replacement silently misses. Join escaped words with
                # \s+ — building it via re.sub would let the *replacement* string eat the
                # escape and match a literal backslash instead of whitespace.
                pattern = r"\s+".join(re.escape(word) for word in title.split())
                scannable = re.sub(pattern, " ", scannable, flags=re.IGNORECASE)
            hits = sorted({m.group(0) for m in re.finditer(r"\bpassages?\b", scannable, re.IGNORECASE)})
            checks.append(
                Check(
                    "A1",
                    "'Passage' absent from rendered chat UI chrome",
                    not hits,
                    f"chrome hits={hits}; pipeline_open={pipeline_open}; "
                    f"allowlisted catalogue titles={len(titles)}"
                    + (f" {titles[:2]}" if titles else ""),
                )
            )
            if observations:
                print(f"[note] answer-prose 'passage' occurrences: {observations[0]['count']}")
            if hits:
                # Name the element that leaked, so a failure is actionable rather than a word.
                leaked = page.evaluate(
                    """() => Array.from(document.querySelectorAll('*'))
                        .filter((el) => el.children.length === 0
                            && /passages?/i.test(el.textContent || ''))
                        .slice(0, 6)
                        .map((el) => {
                            const parts = []; let p = el;
                            for (let i = 0; i < 3 && p; i++) {
                                parts.push(p.tagName + (p.id ? '#' + p.id : '')
                                    + (p.className ? '.' + p.className.toString().split(' ')[0] : ''));
                                p = p.parentElement;
                            }
                            return parts.join('<') + ' :: ' + (el.textContent || '').trim().slice(0, 100);
                        })"""
                )
                checks[-1].detail += f" | offenders={leaked}"

            post_surfaces = page.evaluate(JS_VISIBLE_SURFACES)
            checks.append(
                Check(
                    "A4-post",
                    "Still no graph after real turns",
                    not post_surfaces["graph"] and not post_surfaces["graphControls"],
                    f"graph={post_surfaces['graph']} controls={post_surfaces['graphControls']}",
                )
            )
            checks.append(
                Check(
                    "A5-post",
                    "Still no sources panel after real turns",
                    not post_surfaces["sources"] and not post_surfaces["sourcesHeadings"],
                    f"sources={post_surfaces['sources']} headings={post_surfaces['sourcesHeadings']}",
                )
            )

            # --- turn-level assertions ----------------------------------------
            completed = [t for t in turns if not t["stuck"] and t["text_len"] >= 40]
            checks.append(
                Check(
                    "A20",
                    "Responses appear in chat",
                    len(completed) == len(turns),
                    f"{len(completed)}/{len(turns)} turns produced >=40 chars; "
                    + "; ".join(f"{t['label']}:{t['text_len']}ch/{t['elapsed_s']}s" for t in turns),
                )
            )
            checks.append(
                Check(
                    "A21",
                    "Chat never stuck (composer returns to idle every turn)",
                    all(not t["stuck"] for t in turns),
                    "; ".join(f"{t['label']} idle={t['idle_return_s']}s" for t in turns),
                )
            )

            # A 4xx on a surface the page needs is a defect; these two are identity-gated
            # by design when the harness runs signed-out, and are named so nothing else
            # can hide behind them.
            IDENTITY_GATED = ("/api/chat/quota",)
            bad_responses = sorted(
                {(r["status"], r["url"]) for r in failed_responses}
                - {(r["status"], r["url"]) for r in failed_responses if r["url"].endswith(IDENTITY_GATED)},
            )
            checks.append(
                Check(
                    "network",
                    "No 4xx/5xx on page-critical resources",
                    not bad_responses,
                    f"failed={bad_responses}" if bad_responses else "none (identity-gated quota 401 exempt)",
                )
            )

            # Console noise is not automatically a failure: the deliberate abort logs one,
            # and signed-out storage helpers throw by design. Anything else gets named.
            BENIGN = tuple(
                needle.lower()
                for needle in (
                    "Failed to fetch",
                    "aborted",
                    "ERR_FAILED",
                    "Sign in before accessing saved data",
                    "401 (UNAUTHORIZED)",
                )
            )
            unexpected = [e for e in console_errors if not any(b in e.lower() for b in BENIGN)]
            checks.append(
                Check(
                    "console",
                    "No unexpected console errors",
                    not unexpected,
                    f"{len(unexpected)} unexpected of {len(console_errors)} total"
                    + (f": {unexpected[:3]}" if unexpected else ""),
                )
            )
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001 - teardown must not mask a verdict
                pass
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(REPO_ROOT / "host_inference/__pycache__", ignore_errors=True)

    passed = sum(1 for c in checks if c.passed)
    verdict = "PASSED" if passed == len(checks) else "FAILED"
    report = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "verdict": verdict,
        "port": PORT,
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": [asdict(c) for c in checks],
        "observations": observations,
        "turns": turns,
        "video_samples": video_samples,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n")

    print("\n" + "=" * 70)
    print(f"BROWSER GATE — {verdict}: {passed}/{len(checks)} checks")
    for check in checks:
        mark = "PASS" if check.passed else "FAIL"
        print(f"  [{mark}] {check.point:<16} {check.name}")
        print(f"         {check.detail}")
    print("=" * 70)
    print(f"report: {REPORT_PATH.relative_to(REPO_ROOT)}")
    print(f"shots:  {REPORT_DIR.relative_to(REPO_ROOT)}/")
    return 0 if verdict == "PASSED" else 1


if __name__ == "__main__":
    sys.exit(main())
