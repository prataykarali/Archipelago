"""Authenticated browser leg — the coverage D2 refuses to waive.

The anonymous gate (`browser_gate.py`) proves the chat surface. It cannot prove anything
that depends on identity: the quota endpoint, role gating, or the role-specific pages. This
gate signs in for real and makes the same assertions a signed-in user would experience.

Auth model (read from `host_inference/ui/login.html`, not assumed):
  1. GET  /api/auth/config                -> {configured, url, publishableKey}
  2. POST <supabase>/auth/v1/token?grant_type=password
         email = f"{username}@{role}.iem.archipelago.invalid"
  3. POST /api/auth/session  (Bearer access_token)  -> HttpOnly session cookies

So the account identifier is a *username plus a role*, never an email. Credentials are read
from the environment and are never printed, written to the report, or captured in a
screenshot: the login form is only photographed after the password field has left the DOM.

Run:
    ARCHIPELAGO_AUTH_REQUIRED=1 .venv/bin/python scripts/cleansing/auth_gate.py

Accounts are discovered from the environment:
    ARCHIPELAGO_SIGIR_USERNAME / ARCHIPELAGO_SIGIR_PASSWORD      -> role student
    ARCHIPELAGO_<ROLE>_USERNAME / ARCHIPELAGO_<ROLE>_PASSWORD    -> that role
A role with a password but no username is reported as BLOCKED with the missing input named,
never as skipped and never as passed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
import urllib.error
import urllib.request

# Reuse the probes that already passed the anonymous gate. Importing is deliberate: a second
# copy of the visibility/video logic would drift and quietly weaken both gates.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from browser_gate import (  # type: ignore[import-not-found]
    JS_ASSISTANT_COUNT,
    JS_COMPOSER_IDLE,
    JS_LAST_TEXT,
    JS_VIDEO,
    JS_VISIBLE_SURFACES,
    judge_playing,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = REPO_ROOT / "docs/reports/cleansing/auth_gate"
REPORT_PATH = REPORT_DIR / "auth_gate_results.json"
PORT = int(os.environ.get("AUTH_GATE_PORT", "5095"))
BASE_URL = f"http://127.0.0.1:{PORT}"
LOGIN_PATH = "/login"
CHAT_PATH = "/chat"
BOOT_TIMEOUT_S = 240.0
LOGIN_TIMEOUT_S = 60.0
TURN_TIMEOUT_S = 90.0
QUESTION = "What are the characteristics of a transformer architecture?"

ROLES = ("student", "faculty", "librarian", "administrator")


@dataclass
class Account:
    """One sign-in attempt. ``username``/``password`` are never serialised."""

    role: str
    username: str = ""
    password: str = ""
    source: str = ""

    @property
    def available(self) -> bool:
        return bool(self.username and self.password)

    @property
    def masked(self) -> str:
        if not self.username:
            return ""
        head = self.username[:2]
        return f"{head}{'*' * max(1, len(self.username) - 2)}"


def discover_accounts() -> list[Account]:
    """Collect credentials from the environment, keeping the sigir guest as the student."""
    found: dict[str, Account] = {}

    sigir_user = os.environ.get("ARCHIPELAGO_SIGIR_USERNAME", "").strip()
    sigir_pass = os.environ.get("ARCHIPELAGO_SIGIR_PASSWORD", "").strip()
    if sigir_user or sigir_pass:
        found["student"] = Account(
            role="student",
            username=sigir_user,
            password=sigir_pass,
            source="ARCHIPELAGO_SIGIR_USERNAME/PASSWORD",
        )

    for role in ROLES:
        key = role.upper()
        username = os.environ.get(f"ARCHIPELAGO_{key}_USERNAME", "").strip()
        password = os.environ.get(f"ARCHIPELAGO_{key}_PASSWORD", "").strip()
        if username or password:
            found[role] = Account(
                role=role,
                username=username,
                password=password,
                source=f"ARCHIPELAGO_{key}_USERNAME/PASSWORD",
            )
    return [found[role] for role in ROLES if role in found]


@dataclass
class Check:
    account: str
    name: str
    passed: bool
    detail: str


@dataclass
class AccountResult:
    role: str
    identity_masked: str = ""
    status: str = "not_attempted"
    detail: str = ""
    checks: list[Check] = field(default_factory=list)
    screenshots: list[str] = field(default_factory=list)
    # Why a turn stalled is almost always a specific request. Recording the URLs turns a
    # bare "0 chars, stuck" into something actionable instead of a second debugging session.
    failed_requests: list[dict[str, Any]] = field(default_factory=list)
    console_errors: list[str] = field(default_factory=list)


def http_status(path: str, cookie_header: str = "") -> int:
    request = urllib.request.Request(f"{BASE_URL}{path}")
    if cookie_header:
        request.add_header("Cookie", cookie_header)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, TimeoutError):
        return 0


def boot_server() -> subprocess.Popen[bytes]:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["ARCHIPELAGO_AUTH_REQUIRED"] = "1"
    env["PORT"] = str(PORT)
    env["PYTHONPATH"] = str(REPO_ROOT / "host_inference")
    env["PYTHONUNBUFFERED"] = "1"
    log = (REPORT_DIR / "server.log").open("wb")
    return subprocess.Popen(
        [sys.executable, str(REPO_ROOT / "host_inference/server.py")],
        cwd=str(REPO_ROOT / "host_inference"),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def wait_ready(proc: subprocess.Popen[bytes]) -> float:
    started = time.monotonic()
    while time.monotonic() - started < BOOT_TIMEOUT_S:
        if proc.poll() is not None:
            tail = (REPORT_DIR / "server.log").read_text(errors="replace")[-2000:]
            raise SystemExit(f"server exited early ({proc.returncode}):\n{tail}")
        if http_status("/api/auth/config") == 200:
            return round(time.monotonic() - started, 1)
        time.sleep(1.0)
    raise SystemExit(f"server not ready within {BOOT_TIMEOUT_S}s")


def sign_in(page: Any, account: Account) -> dict[str, Any]:
    """Drive the real login form. Returns timing and post-login facts."""
    started = time.monotonic()
    page.goto(f"{BASE_URL}{LOGIN_PATH}", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector("#login-form", timeout=30000)
    page.select_option("#role", account.role)
    page.fill("#username", account.username)
    page.fill("#password", account.password)
    page.click("#login-form button[type='submit']")

    landed = False
    deadline = time.monotonic() + LOGIN_TIMEOUT_S
    while time.monotonic() < deadline:
        url = page.url
        if CHAT_PATH in url and LOGIN_PATH not in url:
            landed = True
            break
        # A rejected sign-in stays on the form and writes into #message.
        try:
            message = page.text_content("#message", timeout=500) or ""
        except Exception:
            message = ""
        if message.strip() and "signing in" not in message.lower():
            return {
                "landed": False,
                "seconds": round(time.monotonic() - started, 1),
                "message": message.strip()[:200],
            }
        page.wait_for_timeout(500)

    return {
        "landed": landed,
        "seconds": round(time.monotonic() - started, 1),
        "message": "",
        "url": page.url,
    }


def chat_turn(page: Any) -> dict[str, Any]:
    """One real authenticated turn; the composer must return to idle."""
    page.wait_for_selector("#chat-input", timeout=60000)
    before = page.evaluate(JS_ASSISTANT_COUNT)
    started = time.monotonic()
    page.fill("#chat-input", QUESTION)
    page.click("#send-btn")
    first_text: float | None = None
    idle_at: float | None = None
    text = ""
    while time.monotonic() - started < TURN_TIMEOUT_S:
        if page.evaluate(JS_ASSISTANT_COUNT) > before:
            text = page.evaluate(JS_LAST_TEXT)
            if text.strip() and first_text is None and len(text.strip()) >= 40:
                first_text = round(time.monotonic() - started, 1)
        state = page.evaluate(JS_COMPOSER_IDLE)
        if page.evaluate(JS_ASSISTANT_COUNT) > before and state["idle"] and text.strip():
            idle_at = round(time.monotonic() - started, 1)
            break
        page.wait_for_timeout(500)
    return {
        "first_text_s": first_text,
        "idle_return_s": idle_at,
        "text_len": len(text.strip()),
        "stuck": idle_at is None,
    }


def run_account(pw: Any, account: Account) -> AccountResult:
    result = AccountResult(role=account.role, identity_masked=account.masked)
    if not account.available:
        missing = []
        if not account.username:
            missing.append("username")
        if not account.password:
            missing.append("password")
        result.status = "blocked"
        result.detail = f"missing {', '.join(missing)} for role '{account.role}' ({account.source})"
        return result

    browser = pw.chromium.launch(
        headless=True,
        args=["--autoplay-policy=no-user-gesture-required", "--mute-audio", "--no-sandbox"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    console: list[str] = []
    failed: list[dict[str, Any]] = []
    page.on("console", lambda m: console.append(m.text) if m.type == "error" else None)
    page.on(
        "response",
        lambda r: failed.append({"status": r.status, "url": r.url}) if r.status >= 400 else None,
    )
    try:
        login = sign_in(page, account)
        result.checks.append(
            Check(
                account.role,
                "Sign-in reaches the chat app",
                bool(login["landed"]),
                f"landed={login['landed']} in {login['seconds']}s"
                + (f" message={login['message']!r}" if login.get("message") else ""),
            )
        )
        if not login["landed"]:
            result.status = "failed"
            result.detail = login.get("message") or "did not reach /chat"
            return result

        page.wait_for_timeout(1500)
        cookies = "; ".join(f"{c['name']}={c['value']}" for c in page.context.cookies())
        me = page.evaluate(
            """async () => {
                const r = await fetch('/api/auth/me', {cache: 'no-store', credentials: 'same-origin'});
                return {status: r.status, body: await r.json().catch(() => ({}))};
            }"""
        )
        body = me.get("body") or {}
        result.checks.append(
            Check(
                account.role,
                "/api/auth/me reports an authenticated principal",
                me["status"] == 200 and body.get("authenticated") is True,
                f"status={me['status']} authenticated={body.get('authenticated')} role={body.get('role')}",
            )
        )
        result.checks.append(
            Check(
                account.role,
                "Principal role matches the account type selected",
                str(body.get("role", "")).lower() == account.role,
                f"expected={account.role} observed={body.get('role')}",
            )
        )

        quota = http_status("/api/chat/quota", cookies)
        result.checks.append(
            Check(
                account.role,
                "Quota endpoint authorises a signed-in session (resolves the old exemption)",
                quota == 200,
                f"/api/chat/quota -> {quota}",
            )
        )

        chat = chat_turn(page)
        result.checks.append(
            Check(
                account.role,
                "Authenticated chat answers and the composer releases",
                (not chat["stuck"]) and chat["text_len"] >= 40,
                f"text={chat['text_len']}ch first_text={chat['first_text_s']}s idle={chat['idle_return_s']}s",
            )
        )

        surfaces = page.evaluate(JS_VISIBLE_SURFACES)
        result.checks.append(
            Check(
                account.role,
                "Graph and separate sources panel stay hidden when signed in",
                not surfaces["graph"] and not surfaces["graphControls"] and not surfaces["sources"],
                f"graph={surfaces['graph']} controls={surfaces['graphControls']} sources={surfaces['sources']}",
            )
        )

        clips = page.evaluate(JS_VIDEO)
        ok, why = judge_playing(clips)
        result.checks.append(
            Check(account.role, "Librarian clip still playing when signed in", ok, why)
        )

        shot = REPORT_DIR / f"signed-in-{account.role}.png"
        page.screenshot(path=str(shot))  # taken only after the login form is gone
        result.screenshots.append(shot.name)

        # Credential hygiene: the password must not survive in the DOM or the console.
        page_text = page.evaluate("() => document.body.innerText || ''")
        leaked_dom = account.password in page_text
        leaked_console = any(account.password in line for line in console)
        result.checks.append(
            Check(
                account.role,
                "Password never appears in the page or the console",
                not leaked_dom and not leaked_console,
                f"in_dom={leaked_dom} in_console={leaked_console}",
            )
        )

        # Deduplicate: a polling endpoint that 4xx's every tick floods the log otherwise.
        seen: set[tuple[int, str]] = set()
        for item in failed:
            key = (item["status"], item["url"])
            if key not in seen:
                seen.add(key)
                result.failed_requests.append(item)
        result.console_errors = console[:10]

        result.status = "passed" if all(c.passed for c in result.checks) else "failed"
        failures = [c.name for c in result.checks if not c.passed]
        result.detail = "all checks passed" if not failures else f"failed: {failures}"
    finally:
        try:
            browser.close()
        except Exception:
            pass
    return result


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright missing — pip install playwright && python -m playwright install chromium")
        return 2

    accounts = discover_accounts()
    if not accounts:
        print(
            "no accounts configured. Set ARCHIPELAGO_SIGIR_USERNAME/PASSWORD (role: student)\n"
            "or ARCHIPELAGO_<ROLE>_USERNAME/PASSWORD for faculty/librarian/administrator."
        )
        return 2

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    proc = boot_server()
    results: list[AccountResult] = []
    anon: list[Check] = []
    try:
        boot_s = wait_ready(proc)
        print(f"[boot] host ready in {boot_s}s (auth required) on {BASE_URL}")

        # Baseline: before any sign-in, identity-gated surfaces must refuse.
        quota_anon = http_status("/api/chat/quota")
        anon.append(
            Check(
                "anonymous",
                "Quota refuses an anonymous request (so the signed-in 200 means something)",
                quota_anon == 401,
                f"/api/chat/quota -> {quota_anon}",
            )
        )

        with sync_playwright() as pw:
            for account in accounts:
                print(f"[sign-in] role={account.role} identity={account.masked or '<missing>'}")
                results.append(run_account(pw, account))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        # Keep every run's server log. An intermittent stall that leaves no server-side trace
        # is unfalsifiable, and the next run overwrites the evidence.
        log = REPORT_DIR / "server.log"
        if log.exists():
            stamp = time.strftime("%Y%m%d_%H%M%S")
            (REPORT_DIR / f"server_{stamp}.log").write_bytes(log.read_bytes())

    all_checks = [c for r in results for c in r.checks]
    attempted = [r for r in results if r.status != "blocked"]
    blocked = [r for r in results if r.status == "blocked"]
    passed = [c for c in all_checks if c.passed]
    role_gaps = [role for role in ROLES if role not in {r.role for r in results}]

    payload = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "port": PORT,
        "auth_required": True,
        "accounts_attempted": [r.role for r in attempted],
        "accounts_blocked": [asdict(r) for r in blocked],
        "roles_not_configured": role_gaps,
        "anonymous_checks": [asdict(c) for c in anon],
        "accounts": [asdict(r) for r in results],
        "checks_passed": len(passed) + sum(1 for c in anon if c.passed),
        "checks_total": len(all_checks) + len(anon),
    }
    REPORT_PATH.write_text(json.dumps(payload, indent=2) + "\n")

    print("\n" + "=" * 70)
    for check in anon:
        print(f"  [{'PASS' if check.passed else 'FAIL'}] {check.account:<10} {check.name}")
        print(f"         {check.detail}")
    for result in results:
        print(f"\n  role={result.role} identity={result.identity_masked or '-'} status={result.status.upper()}")
        if result.status == "blocked":
            print(f"    BLOCKED: {result.detail}")
            continue
        for check in result.checks:
            print(f"    [{'PASS' if check.passed else 'FAIL'}] {check.name}")
            print(f"           {check.detail}")
        if result.failed_requests:
            print("    failed requests:")
            for item in result.failed_requests[:6]:
                print(f"      {item['status']}  {item['url'][:120]}")
        if result.console_errors:
            print("    console errors:")
            for line in result.console_errors[:4]:
                print(f"      {line[:160]}")
    print("=" * 70)
    if blocked:
        print("BLOCKED ROLES (named, not skipped):")
        for result in blocked:
            print(f"  - {result.role}: {result.detail}")
    if role_gaps:
        print(f"NOT CONFIGURED AT ALL: {', '.join(role_gaps)}")
    print(f"report: {REPORT_PATH.relative_to(REPO_ROOT)}")
    print(f"shots:  {REPORT_DIR.relative_to(REPO_ROOT)}/")

    failed_any = [c for c in all_checks + anon if not c.passed]
    if failed_any or blocked or role_gaps:
        print(f"\nINCOMPLETE — {len(failed_any)} failing checks, {len(blocked)} blocked, {len(role_gaps)} unconfigured")
        return 1
    print("\nAUTHENTICATED LEG PASSED — all configured roles, all checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
