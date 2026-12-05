"""Artifact Fetcher.

Downloads permitted PDFs, validates magic bytes, computes SHA-256, and writes immutable artifacts
or returns in-memory bytes for serverless execution.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import os
from pathlib import Path
import socket
from typing import Any
from urllib.parse import urlparse
import urllib.request

logger = logging.getLogger("archipelago.scholarly.fetcher")

BYTES_PER_MB = 1024 * 1024
DEFAULT_MAX_SIZE_MB = 40
DEFAULT_FETCH_TIMEOUT_SECONDS = 25
HTTPS_PORT = 443
MAX_REDIRECTS = 3


def _default_storage_root() -> Path:
    configured = os.getenv("ARCHIPELAGO_RESEARCH_ARTIFACT_ROOT", "").strip()
    if configured:
        return Path(configured)
    if os.getenv("VERCEL"):
        return Path("/tmp/archipelago/artifacts/papers")
    return Path("data/artifacts/papers")


DEFAULT_STORAGE_ROOT = _default_storage_root()


def _public_https_url(url: str) -> bool:
    """Reject local/private network targets before fetching a source-supplied PDF."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False
    try:
        addresses = socket.getaddrinfo(parsed.hostname, HTTPS_PORT, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False
    return bool(addresses) and all(
        ipaddress.ip_address(address[4][0]).is_global for address in addresses
    )


class _SafeRedirects(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        if not _public_https_url(newurl):
            raise ValueError("PDF redirect points to an untrusted network address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ArtifactFetcher:
    """Downloads and verifies scientific document artifacts."""

    def __init__(
        self,
        storage_root: Path | None = None,
        max_size_mb: int = DEFAULT_MAX_SIZE_MB,
    ) -> None:
        self.storage_root = storage_root or _default_storage_root()
        self.max_size_bytes = max_size_mb * BYTES_PER_MB
        self.headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Archipelago-Fetcher/1.0"}

    def fetch_pdf_bytes(
        self, url: str, *, timeout: int = DEFAULT_FETCH_TIMEOUT_SECONDS
    ) -> dict[str, Any] | None:
        """Fetch permitted PDF into memory, verify %PDF- magic bytes, and compute SHA-256."""
        if not _public_https_url(url):
            logger.warning("Rejected untrusted PDF address")
            return None
        req = urllib.request.Request(url, headers=self.headers)
        try:
            opener = urllib.request.build_opener(_SafeRedirects())
            with opener.open(req, timeout=timeout) as resp:
                content = resp.read(self.max_size_bytes + 1)
                if len(content) > self.max_size_bytes:
                    logger.warning(
                        "PDF at %s exceeded maximum allowed size (%d MB)",
                        urlparse(url).hostname,
                        self.max_size_bytes // BYTES_PER_MB,
                    )
                    return None
                if not content.startswith(b"%PDF-"):
                    logger.warning("Artifact from %s is not a PDF", urlparse(url).hostname)
                    return None
                sha256 = hashlib.sha256(content).hexdigest()
                return {
                    "artifact_type": "pdf",
                    "bytes": content,
                    "sha256": sha256,
                    "byte_size": len(content),
                    "source_url": url,
                    "mime_type": "application/pdf",
                }
        except Exception as exc:
            logger.warning("Failed to fetch PDF from %s: %s", urlparse(url).hostname, exc)
            return None

    def fetch_pdf(self, url: str, paper_id: str) -> dict[str, Any] | None:
        """Fetch PDF, verify %PDF- magic bytes, and persist immutable artifact record."""
        fetched = self.fetch_pdf_bytes(url)
        if not fetched:
            return None
        content = fetched["bytes"]
        sha256 = fetched["sha256"]
        dest_dir = self.storage_root / paper_id / "pdf"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / f"{sha256}.pdf"
        with open(dest_path, "wb") as handle:
            handle.write(content)
        return {
            "artifact_type": "pdf",
            "file_path": str(dest_path),
            "sha256": sha256,
            "byte_size": fetched["byte_size"],
            "source_url": url,
            "mime_type": "application/pdf",
        }
