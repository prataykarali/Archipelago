"""Sync Playwright browser harness with system Chrome/Chromium fallback."""

from __future__ import annotations

from collections.abc import Mapping
from http import HTTPStatus
import logging
import os
from pathlib import Path
from typing import Any, cast

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright
import pytest

LOGGER = logging.getLogger(__name__)
DEFAULT_NAV_TIMEOUT_MS = 20_000
DEFAULT_SEARCH_TIMEOUT_MS = 30_000
DEFAULT_DOWNLOAD_TIMEOUT_MS = 20_000
SYSTEM_BROWSER_PATHS: tuple[str, ...] = (
    "/usr/bin/google-chrome",
    "/snap/bin/chromium",
    "/usr/bin/chromium-browser",
)
MOJIBAKE_TOKENS: tuple[str, ...] = (
    "\ufffd",
    "â€™",
    "â€œ",
    "â€\x9d",
    "â€“",
    "â€”",
    "Ã©",
    "Ã¼",
)
RAW_ARTIFACT_TOKENS: tuple[str, ...] = (
    "&amp;amp;",
    "&amp;",
    "&lt;",
    "&gt;",
    "<jats:p>",
    "</jats:p>",
    "&lt;i&gt;",
    "&lt;/i&gt;",
)
DEFAULT_RESEARCH_PAGES: tuple[str, ...] = (
    "/research",
    "/research/topics",
    "/research/papers",
    "/research/topic",
    "/research/paper",
)


def _launch_chromium(playwright: Playwright) -> Browser:
    """Launch headless Chromium using explicit overrides and system fallbacks."""
    attempts: list[dict[str, Any]] = []
    for env_key in ("E2E_CHROMIUM_PATH", "ARCHIPELAGO_E2E_BROWSER_PATH"):
        explicit = os.environ.get(env_key, "").strip()
        if explicit and Path(explicit).is_file():
            attempts.append({"headless": True, "executable_path": explicit})
    attempts.append({"headless": True})
    attempts.append({"headless": True, "channel": "chrome"})
    for candidate in SYSTEM_BROWSER_PATHS:
        if Path(candidate).is_file():
            attempts.append({"headless": True, "executable_path": candidate})

    last_exc: Exception | None = None
    for kwargs in attempts:
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as exc:
            last_exc = exc
    raise RuntimeError(f"Unable to launch headless Chromium/Chrome: {last_exc}")


class BrowserHarness:
    """Playwright sync wrapper capturing errors, DOM state, and .xlsx downloads."""

    def __init__(self, base_url: str = "") -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.page_errors: list[str] = []
        self.console_errors: list[str] = []
        self._playwright: Playwright = sync_playwright().start()
        browser: Browser | None = None
        context: BrowserContext | None = None
        try:
            try:
                browser = _launch_chromium(self._playwright)
            except RuntimeError as exc:
                pytest.skip(str(exc))
            assert browser is not None
            context = browser.new_context(accept_downloads=True)
            self._browser: Browser = browser
            self._context: BrowserContext = context
        except BaseException:
            if context is not None:
                try:
                    context.close()
                except Exception as exc:
                    LOGGER.debug("Failed closing Playwright context during init: %s", exc)
            if browser is not None:
                try:
                    browser.close()
                except Exception as exc:
                    LOGGER.debug("Failed closing Playwright browser during init: %s", exc)
            try:
                self._playwright.stop()
            except Exception as exc:
                LOGGER.debug("Failed stopping Playwright during init: %s", exc)
            raise

    def _resolve_url(self, url_or_path: str) -> str:
        if url_or_path.startswith(("http://", "https://")):
            return url_or_path
        if not self.base_url:
            raise ValueError(f"Relative path {url_or_path!r} requires BrowserHarness.base_url")
        rel = url_or_path if url_or_path.startswith("/") else f"/{url_or_path}"
        return f"{self.base_url}{rel}"

    def open_page(
        self,
        url_or_path: str,
        *,
        extra_headers: Mapping[str, str] | None = None,
        cookies: list[dict[str, Any]] | None = None,
        timeout_ms: int = DEFAULT_NAV_TIMEOUT_MS,
    ) -> Page:
        """Open a URL/path in a new page with pageerror and console listeners."""
        if extra_headers:
            self._context.set_extra_http_headers(dict(extra_headers))
        if cookies:
            self._context.add_cookies(cast(Any, cookies))
        page = self._context.new_page()
        page.on("pageerror", lambda err: self.page_errors.append(str(err)))
        page.on(
            "console",
            lambda msg: (
                self.console_errors.append(str(msg.text))
                if getattr(msg, "type", "") == "error"
                else None
            ),
        )
        response = page.goto(
            self._resolve_url(url_or_path),
            wait_until="domcontentloaded",
            timeout=timeout_ms,
        )
        if response is not None and response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
            raise AssertionError(f"HTTP {response.status} navigating to {url_or_path}")
        return page

    def assert_clean_text(self, page: Page) -> str:
        """Assert rendered body text has zero mojibake or raw HTML entity artifacts."""
        body_text = str(page.inner_text("body"))
        for token in MOJIBAKE_TOKENS:
            if token in body_text:
                raise AssertionError(f"Detected mojibake token {token!r} in page body")
        for artifact in RAW_ARTIFACT_TOKENS:
            if artifact in body_text:
                raise AssertionError(f"Detected raw HTML artifact {artifact!r} in page body")
        return body_text

    def submit_search(
        self,
        page: Page,
        topic: str,
        *,
        timeout_ms: int = DEFAULT_SEARCH_TIMEOUT_MS,
    ) -> None:
        """Fill #topic-input, submit #intelligence-form, and wait for results."""
        page.fill("#topic-input", topic)
        page.click('#intelligence-form button[type="submit"]')
        page.wait_for_selector("#intelligence-results:not([hidden])", timeout=timeout_ms)

    def download_xlsx(
        self,
        page: Page,
        *,
        selector: str = "#excel-link[download]",
        timeout_ms: int = DEFAULT_DOWNLOAD_TIMEOUT_MS,
    ) -> bytes:
        """Wait for prepared #excel-link[download] and return downloaded .xlsx bytes."""
        page.wait_for_selector(selector, timeout=timeout_ms)
        with page.expect_download(timeout=timeout_ms) as download_info:
            page.click(selector)
        download = download_info.value
        temp_path = download.path()
        if temp_path is None:
            raise AssertionError("Playwright download produced no local file path")
        return Path(temp_path).read_bytes()

    def click_retry_enrichment(
        self,
        page: Page,
        *,
        selector: str = "#retry-enrichment-btn, [data-action='retry-enrichment']",
        timeout_ms: int = DEFAULT_NAV_TIMEOUT_MS,
    ) -> None:
        """Wait for and click the retry-enrichment control."""
        page.wait_for_selector(selector, timeout=timeout_ms)
        page.click(selector)

    def assert_no_errors(self) -> None:
        """Assert zero uncaught pageerror or console.error events occurred."""
        if self.page_errors or self.console_errors:
            raise AssertionError(
                f"Browser errors detected: page_errors={self.page_errors!r}, "
                f"console_errors={self.console_errors!r}"
            )

    def close(self) -> None:
        """Close Playwright context, browser, and controller."""
        context = getattr(self, "_context", None)
        browser = getattr(self, "_browser", None)
        playwright = getattr(self, "_playwright", None)
        try:
            if context is not None:
                try:
                    context.close()
                except Exception as exc:
                    LOGGER.debug("Failed closing Playwright context: %s", exc)
        finally:
            try:
                if browser is not None:
                    try:
                        browser.close()
                    except Exception as exc:
                        LOGGER.debug("Failed closing Playwright browser: %s", exc)
            finally:
                if playwright is not None:
                    try:
                        playwright.stop()
                    except Exception as exc:
                        LOGGER.debug("Failed stopping Playwright: %s", exc)
