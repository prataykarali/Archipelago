"""Playwright real-user live visual QA runner (Desktop 1440x900 + Mobile 390x844)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

CHROME_EXECUTABLE = "/usr/bin/google-chrome"
DESKTOP_VIEWPORT = {"width": 1440, "height": 900}
MOBILE_VIEWPORT = {"width": 390, "height": 844}
OVERFLOW_TOLERANCE_PX = 2
NAV_TIMEOUT_MS = 30000
ELEMENT_TIMEOUT_MS = 25000
RENDER_SETTLE_MS = 1800
SHORT_SETTLE_MS = 900
HTTP_ERROR_THRESHOLD = 400
BAD_TOKENS: tuple[str, ...] = ("undefined", "NaN")
EXPECTED_LOGGED_OUT_401_PATHS: tuple[str, ...] = (
    "/api/auth/me",
    "/api/auth/keepalive",
    "/api/chat/quota",
    "/api/catalog/all",
    "/data/catalogs/pearson_bookshelf.json",
)


def _new_context(browser: Browser, viewport: dict[str, int]) -> BrowserContext:
    return browser.new_context(viewport=viewport, ignore_https_errors=False)


def _attach_listeners(
    page: Page,
    console_errors: list[str],
    page_errors: list[str],
    failed_requests: list[str],
) -> None:
    def _on_console(msg: Any) -> None:
        if msg.type == "error":
            text = msg.text
            if "favicon.ico" not in text:
                console_errors.append(f"[{page.url.split('?')[0].rsplit('/', 1)[-1] or '/'}] {text[:260]}")

    def _on_response(resp: Any) -> None:
        if resp.status >= HTTP_ERROR_THRESHOLD and "favicon.ico" not in resp.url:
            failed_requests.append(f"{resp.status} {resp.url[:180]} (from {page.url.split('?')[0].rsplit('/', 1)[-1] or '/'})")

    page.on("console", _on_console)
    page.on("pageerror", lambda exc: page_errors.append(str(exc)[:300]))
    page.on("response", _on_response)


def _audit_dom(page: Page, screenshot_path: Path, full_page: bool = False) -> dict[str, Any]:
    """Capture screenshot and extract DOM health metrics for one rendered state."""
    page.screenshot(path=str(screenshot_path), full_page=full_page)
    metrics = page.evaluate(
        """() => {
            const docW = document.documentElement.scrollWidth;
            const winW = window.innerWidth;
            const brokenImgs = Array.from(document.querySelectorAll('img'))
                .filter((img) => img.complete && img.naturalWidth === 0)
                .map((img) => img.src || '<no-src>');
            const f2Shell = document.querySelector('.f2-shell');
            const f2Font = f2Shell ? getComputedStyle(f2Shell).fontFamily : null;
            const f2Card = document.getElementById('f2-live-card');
            const f2Text = f2Card ? (f2Card.innerText || '') : '';
            const canvases = Array.from(document.querySelectorAll('canvas')).map((c) => {
                const r = c.getBoundingClientRect();
                return { width: Math.round(r.width), height: Math.round(r.height) };
            });
            return {
                title: document.title,
                url: location.href,
                scroll_width: docW,
                inner_width: winW,
                overflow_px: Math.max(0, docW - winW),
                broken_images: brokenImgs,
                f2_font: f2Font,
                f2_card_text_sample: f2Text.slice(0, 600),
                canvases,
            };
        }"""
    )
    bad_hits = [tok for tok in BAD_TOKENS if tok in (metrics.get("f2_card_text_sample") or "")]
    return {
        "screenshot": str(screenshot_path),
        "overflow_ok": metrics["overflow_px"] <= OVERFLOW_TOLERANCE_PX,
        "broken_images_ok": len(metrics["broken_images"]) == 0,
        "bad_tokens_in_f2_card": bad_hits,
        **metrics,
    }


def run_visual_qa(base_url: str, out_dir: Path) -> dict[str, Any]:
    """Execute desktop and mobile live user journeys and capture visual QA screenshots."""
    base = base_url.rstrip("/")
    out_dir.mkdir(parents=True, exist_ok=True)
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []
    views: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}

    launch_kwargs: dict[str, Any] = {"headless": True}
    if os.path.exists(CHROME_EXECUTABLE):
        launch_kwargs["executable_path"] = CHROME_EXECUTABLE

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        try:
            # --- Desktop journeys (1440x900) ---
            ctx = _new_context(browser, DESKTOP_VIEWPORT)
            page = ctx.new_page()
            _attach_listeners(page, console_errors, page_errors, failed_requests)

            # 1. Landing page
            page.goto(f"{base}/", wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            page.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "01_landing_desktop", **_audit_dom(page, out_dir / "01_landing_desktop.png")})

            # 2. Chat initial load (zero-login)
            page.goto(f"{base}/chat", wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            page.wait_for_selector("#f2-dock", timeout=ELEMENT_TIMEOUT_MS)
            page.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "02_chat_initial_desktop", **_audit_dom(page, out_dir / "02_chat_initial_desktop.png")})

            # 3. Chat Transformer Arm A query + inline OKF mini-graph + live AI synthesis
            page.fill("#chat-input", "What are the prerequisites for Transformer Architecture?")
            page.click("#send-btn")
            page.wait_for_selector("#f2-llm-synthesis", timeout=ELEMENT_TIMEOUT_MS)
            page.wait_for_timeout(RENDER_SETTLE_MS)
            checks["exact_risk_strip_23"] = page.evaluate(
                "() => (document.getElementById('f2-risk-strip')?.innerText || '').includes('6 GragPoison bursts, 7 clean textbook S7 FPs, 9 cycles, 1 low-entailment')"
            )
            checks["sidebar_235_records"] = page.evaluate(
                "() => (document.body?.innerText || '').includes('235 open canonical records')"
            )
            views.append({"name": "03_chat_transformer_armA", **_audit_dom(page, out_dir / "03_chat_transformer_armA.png")})

            # 3b. Personalized Diagnostic Q&A (3 MCQs) -> Graded Roadmap + Mastery Graph
            quiz_btn = page.locator("#f2-start-quiz-btn")
            if quiz_btn.count() > 0:
                quiz_btn.scroll_into_view_if_needed()
                quiz_btn.click()
                page.wait_for_selector("#f2-submit-quiz-btn", timeout=40000)
                page.evaluate(
                    """() => {
                        document.querySelectorAll('#f2-quiz-body input[type="radio"][value="A"]').forEach((r) => {
                            r.click();
                        });
                    }"""
                )
                page.click("#f2-submit-quiz-btn")
                page.wait_for_selector("#f2-personalized-cy canvas", timeout=ELEMENT_TIMEOUT_MS)
                page.locator("#f2-personalized-roadmap").scroll_into_view_if_needed()
                page.wait_for_timeout(RENDER_SETTLE_MS)
                checks["personalized_quiz_roadmap"] = True
                views.append({"name": "03b_chat_personalized_quiz_roadmap", **_audit_dom(page, out_dir / "03b_chat_personalized_quiz_roadmap.png")})

            # 4. Switch to Arm C + expand Tier-2 audit drawer + scroll card bottom into view
            arm_c = page.locator('[data-f2-arm="STATIC_PROVENANCE_UI"]')
            if arm_c.count() > 0:
                arm_c.first.click()
                page.wait_for_timeout(RENDER_SETTLE_MS)
            drawer = page.locator("#f2-tier2-drawer")
            if drawer.count() > 0:
                is_open = drawer.evaluate("el => el.open")
                if not is_open:
                    drawer.locator("summary").click()
                    page.wait_for_timeout(SHORT_SETTLE_MS)
                drawer.scroll_into_view_if_needed()
                page.wait_for_timeout(SHORT_SETTLE_MS)
            views.append({"name": "04_chat_armC_tier2_drawer", **_audit_dom(page, out_dir / "04_chat_armC_tier2_drawer.png")})

            # 5. Switch back to Arm A and run OOD CRISPR abstention
            arm_a = page.locator('[data-f2-arm="ARCHIPELAGO_F2"]')
            if arm_a.count() > 0:
                arm_a.first.click()
                page.wait_for_timeout(SHORT_SETTLE_MS)
            page.fill("#chat-input", "Explain CRISPR-Cas9 prime editing pegRNA design rules.")
            page.click("#send-btn")
            page.wait_for_function(
                "() => (document.getElementById('f2-live-card')?.innerText || '').includes('CORPUS_GAP_OR_INSUFFICIENT')",
                timeout=ELEMENT_TIMEOUT_MS,
            )
            page.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "05_chat_ood_crispr", **_audit_dom(page, out_dir / "05_chat_ood_crispr.png")})

            # 6. Homonym "index" split
            page.fill("#chat-input", "What is an index?")
            page.click("#send-btn")
            page.wait_for_function(
                "() => Boolean(document.getElementById('f2-llm-synthesis')) && (document.getElementById('f2-live-card')?.innerText || '').toLowerCase().includes('sqlite')",
                timeout=ELEMENT_TIMEOUT_MS,
            )
            page.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "06_chat_homonym_index", **_audit_dom(page, out_dir / "06_chat_homonym_index.png")})

            # 7. Graph Explorer (?mode=f2) — wait explicitly for Cytoscape canvas
            page.goto(f"{base}/graph?mode=f2", wait_until="load", timeout=NAV_TIMEOUT_MS)
            page.wait_for_selector("#graph canvas", timeout=ELEMENT_TIMEOUT_MS)
            page.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "07_graph_f2_desktop", **_audit_dom(page, out_dir / "07_graph_f2_desktop.png")})

            # 8. Library page (private catalog stays auth-gated when logged out)
            page.goto(f"{base}/library", wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            page.wait_for_timeout(RENDER_SETTLE_MS)
            checks["library_logged_out_gated"] = "/login" in page.url
            views.append({"name": "08_library_desktop_gated", **_audit_dom(page, out_dir / "08_library_desktop_gated.png")})

            # 9. Login page (verify sigirguest role option, no prefilled password)
            page.goto(f"{base}/login", wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            page.wait_for_timeout(RENDER_SETTLE_MS)
            login_meta = page.evaluate(
                """() => {
                    const html = document.body ? document.body.innerHTML : '';
                    const pw = document.querySelector('input[type="password"]');
                    return {
                        has_sigirguest_option: html.toLowerCase().includes('sigirguest'),
                        password_prefilled: pw ? pw.value.length > 0 : false,
                    };
                }"""
            )
            checks["login"] = login_meta
            views.append({"name": "09_login_desktop", **_audit_dom(page, out_dir / "09_login_desktop.png")})
            ctx.close()

            # --- Mobile journeys (390x844) ---
            mctx = _new_context(browser, MOBILE_VIEWPORT)
            mpage = mctx.new_page()
            _attach_listeners(mpage, console_errors, page_errors, failed_requests)

            mpage.goto(f"{base}/", wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            mpage.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "10_landing_mobile", **_audit_dom(mpage, out_dir / "10_landing_mobile.png")})

            mpage.goto(f"{base}/chat", wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            mpage.wait_for_selector("#f2-dock", timeout=ELEMENT_TIMEOUT_MS)
            mpage.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "11_chat_mobile", **_audit_dom(mpage, out_dir / "11_chat_mobile.png")})

            mpage.goto(f"{base}/graph?mode=f2", wait_until="load", timeout=NAV_TIMEOUT_MS)
            mpage.wait_for_selector("#graph canvas", timeout=ELEMENT_TIMEOUT_MS)
            mpage.wait_for_timeout(RENDER_SETTLE_MS)
            views.append({"name": "12_graph_f2_mobile", **_audit_dom(mpage, out_dir / "12_graph_f2_mobile.png")})
            mctx.close()
        finally:
            browser.close()

    unexpected_failed = [
        req
        for req in failed_requests
        if not (req.startswith("401 ") and any(p in req for p in EXPECTED_LOGGED_OUT_401_PATHS))
    ]
    demo_console_errors = [
        e for e in console_errors if e.startswith("[chat]") or e.startswith("[graph]")
    ]
    demo_failed_requests = [
        r for r in failed_requests if "(from chat)" in r or "(from graph)" in r
    ]
    overflow_issues = [v["name"] for v in views if not v["overflow_ok"]]
    broken_img_issues = [v["name"] for v in views if not v["broken_images_ok"]]
    bad_token_issues = [v["name"] for v in views if v["bad_tokens_in_f2_card"]]
    checks["demo_routes_console_errors"] = len(demo_console_errors)
    checks["demo_routes_failed_requests"] = len(demo_failed_requests)
    all_ok = (
        len(demo_console_errors) == 0
        and len(page_errors) == 0
        and len(demo_failed_requests) == 0
        and len(overflow_issues) == 0
        and len(broken_img_issues) == 0
        and len(bad_token_issues) == 0
        and checks.get("login", {}).get("has_sigirguest_option", False)
        and not checks.get("login", {}).get("password_prefilled", False)
        and checks.get("library_logged_out_gated", False)
        and checks.get("exact_risk_strip_23", False)
        and checks.get("sidebar_235_records", False)
    )
    return {
        "tool": "live_visual_qa",
        "target_url": base,
        "views_captured": len(views),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
        "unexpected_failed_requests": unexpected_failed,
        "overflow_issues": overflow_issues,
        "broken_image_issues": broken_img_issues,
        "bad_token_issues": bad_token_issues,
        "checks": checks,
        "all_passed": all_ok,
        "views": views,
    }


def main() -> int:
    """CLI entrypoint for live visual QA."""
    parser = argparse.ArgumentParser(description="Live Playwright visual QA runner.")
    parser.add_argument("--url", required=True, help="Base target URL.")
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/live_qa/latest"))
    args = parser.parse_args()
    report = run_visual_qa(args.url, args.out_dir)
    (args.out_dir / "visual_qa.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"Visual QA: {report['views_captured']} screenshots | "
        f"console_err={len(report['console_errors'])} | "
        f"page_err={len(report['page_errors'])} | "
        f"net_err={len(report['failed_requests'])} | "
        f"overflow={report['overflow_issues']} | "
        f"bad_tokens={report['bad_token_issues']}"
    )
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
