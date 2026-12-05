"""API-Anything Integration Bridge.

Dispatches fallback calls using the api-anything engine ONLY when primary official
machine-readable providers fail, block, or rate-limit.
"""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)

logger = logging.getLogger("archipelago.scholarly.anything_api")

LIST_TIMEOUT_SECONDS = 10
CALL_TIMEOUT_SECONDS = 20


def fallback_enabled() -> bool:
    """Return True only when explicit opt-in env flag is enabled."""
    return os.getenv("ARCHIPELAGO_ENABLE_ANYTHING_API_FALLBACK", "").strip() == "1"


class AnythingApiBridge:
    """Bridge allowing the discovery pipeline to invoke api-anything fallback operations."""

    def __init__(self, cli_path: str | None = None) -> None:
        self.cli_path: Path | None
        configured_path = cli_path or os.environ.get("ARCHIPELAGO_API_ANYTHING_CLI")
        if configured_path:
            self.cli_path = Path(configured_path)
        else:
            global_bin = shutil.which("api-anything")
            self.cli_path = Path(global_bin) if global_bin else None

    def is_available(self) -> bool:
        """Check if api-anything is installed and accessible."""
        return self.cli_path is not None and (
            self.cli_path.is_file() or shutil.which(str(self.cli_path)) is not None
        )

    def list_sites(self) -> list[dict[str, Any]]:
        """List active sites configured in api-anything."""
        if not self.is_available() or self.cli_path is None:
            return []
        try:
            cmd = (
                ["node", str(self.cli_path), "sites"]
                if self.cli_path.suffix == ".js"
                else [str(self.cli_path), "sites"]
            )
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=LIST_TIMEOUT_SECONDS)
            if res.returncode == 0 and res.stdout.strip():
                payload = json.loads(res.stdout)
                if isinstance(payload, list):
                    return [item for item in payload if isinstance(item, dict)]
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            logger.warning("api-anything list_sites failed: %s", exc)
        return []

    def call(self, site: str, operation: str, **kwargs: Any) -> dict[str, Any] | None:
        """Execute an operation via api-anything and return structured JSON."""
        if not self.is_available() or self.cli_path is None:
            logger.warning("api-anything CLI is not available.")
            return None

        cmd = (
            ["node", str(self.cli_path), "call", site, operation]
            if self.cli_path.suffix == ".js"
            else [str(self.cli_path), "call", site, operation]
        )
        for k, v in kwargs.items():
            cmd.append(f"{k}={v}")

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=CALL_TIMEOUT_SECONDS)
            if res.returncode == 0:
                payload = json.loads(res.stdout)
                return payload if isinstance(payload, dict) else None
            logger.error("api-anything call failed: %s", res.stderr)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            logger.error("Error executing api-anything call: %s", exc)
        return None

    def search_scholarly_fallback(self, source: str, query: str, limit: int) -> dict[str, Any]:
        """Fallback search for a failed/blocked provider via api-anything."""
        if not fallback_enabled() or not self.is_available():
            return {"status": "unavailable", "records": []}
        payload = self.call(source, "search", query=query, limit=limit)
        if not payload:
            return {"status": "request_failed", "records": []}
        raw_items = payload.get("results") or payload.get("records") or payload.get("items") or []
        if not isinstance(raw_items, list):
            return {"status": "parse_failed", "records": []}
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        records: list[dict[str, Any]] = []
        for item in raw_items[:limit]:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            title = str(item["title"]).strip()
            doi = str(item.get("doi") or "").strip() or None
            url = str(item.get("url") or (f"https://doi.org/{doi}" if doi else "")).strip() or None
            authors = [
                PaperAuthor(name=str(a.get("name") if isinstance(a, dict) else a).strip())
                for a in (item.get("authors") or [])
                if (a.get("name") if isinstance(a, dict) else a)
            ]
            paper = PaperRecord(
                title=title,
                identifiers=PaperIdentifiers(doi=doi),
                abstract=str(item.get("abstract") or "").strip() or None,
                authors=authors,
                venue=str(item.get("venue") or "").strip() or None,
                publication_date=str(item.get("publication_date") or item.get("year") or "").strip()
                or None,
                oa_url=url,
            )
            records.append(
                {
                    "source": source,
                    "paper": paper,
                    "provenance": ProvenancePointer(
                        source_type=f"{source}_anything_fallback",
                        artifact_sha256=digest,
                        source_record_id=doi or title[:64],
                        source_url=url,
                        fetched_at=now,
                    ),
                    "citation_count": (
                        item.get("citation_count")
                        if isinstance(item.get("citation_count"), int)
                        else None
                    ),
                    "source_metadata": {
                        "retrieval_method": "anything_api_fallback",
                        "landing_page_url": url,
                    },
                }
            )
        return {
            "status": "live" if records else "live_empty",
            "raw_sha256": digest,
            "method": "anything_api_fallback",
            "records": records,
        }
