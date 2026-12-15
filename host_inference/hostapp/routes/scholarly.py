"""Serve the dated scholarly discovery snapshot to hosted library pages."""

from __future__ import annotations

import json
import os
import re
from threading import Lock
import time
from typing import Any

from flask import Flask, jsonify
from flask.typing import ResponseReturnValue
from hf_revision import dataset_revision
import requests

from ..config import HOST_ROOT
from ..context import AppContext
from ..research_access import ResearchCapability, allowed

SNAPSHOT_PATH = HOST_ROOT / "fixtures/live_scholarly_manifest.json"
DEFAULT_REPO = "Prataykarali/Archipelago_docs"
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")
CACHE_SECONDS = 300
HTTP_TIMEOUT_SECONDS = 6
_cache_lock = Lock()
_cache: dict[str, object] = {"expires": 0.0, "payload": None}


def _snapshot() -> tuple[dict[str, Any] | None, str]:
    """Prefer the published manifest; use packaged data as a dated fallback."""
    now = time.monotonic()
    with _cache_lock:
        cached = _cache["payload"]
        expires = _cache["expires"]
        if isinstance(cached, dict) and isinstance(expires, (int, float)) and now < expires:
            return cached, "published_cache"

    repo = os.environ.get("ARCHIPELAGO_SCHOLARLY_HF_REPO", DEFAULT_REPO).strip()
    if not REPO_PATTERN.fullmatch(repo):
        repo = DEFAULT_REPO
    url = f"https://huggingface.co/datasets/{repo}/resolve/{dataset_revision(repo)}/catalogs/live_scholarly_manifest.json"
    headers: dict[str, str] = {}
    token = os.environ.get("HF_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(url, headers=headers, timeout=HTTP_TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict) and isinstance(payload.get("source_status"), dict):
            with _cache_lock:
                _cache["payload"] = payload
                _cache["expires"] = now + CACHE_SECONDS
            return payload, "published_snapshot"
    except (requests.RequestException, ValueError):
        pass

    if SNAPSHOT_PATH.is_file():
        try:
            payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("source_status"), dict):
                return payload, "packaged_snapshot"
        except (OSError, ValueError):
            pass
    return None, "unavailable"


def register(app: Flask, ctx: AppContext) -> None:
    """Register a read-only manifest endpoint with explicit snapshot status."""

    @app.get("/api/scholarly/snapshot")  # type: ignore[untyped-decorator]
    def scholarly_snapshot() -> ResponseReturnValue:
        principal, _error = ctx.auth.principal()
        if principal is None or not principal.get("id"):
            return jsonify({"error": "unauthorized"}), 401
        if not allowed(principal.get("role"), ResearchCapability.SEARCH):
            return jsonify({"error": "forbidden"}), 403
        if os.getenv("ARCHIPELAGO_RESEARCH_ENABLED", "0").lower() not in {"1", "true", "yes"}:
            return jsonify({"error": "research_disabled"}), 503
        payload, delivery = _snapshot()
        if payload is None:
            return jsonify({"status": "unavailable", "items": [], "resources": []}), 503
        resp = jsonify({**payload, "delivery": delivery})
        resp.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate"
        resp.headers["Vary"] = "Authorization, Cookie"
        return resp
