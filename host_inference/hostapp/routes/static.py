"""Static asset routes for the hosted UI.

One concern: serving the UI tree and its asset directory, and refusing to leak
dotfiles, source directories or API paths through the catch-all.
"""

from __future__ import annotations

from pathlib import Path

from engine.access_profile import is_open_access_profile
from flask import Flask, jsonify, make_response, redirect, send_from_directory

from ..config import ASSET, AUTH_GATED_PAGES, UI
from ..context import AppContext
from ..page_fragments import assembled_page
from ..security import is_safe_redirect_target

API_PREFIX = "api/"
STATIC_CACHE_MAX_AGE = 3600
CDN_CACHE_MAX_AGE = 86400
_PUBLIC_STATIC_SUFFIXES = (
    ".js",
    ".css",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".svg",
    ".woff",
    ".woff2",
    ".mp4",
    ".ico",
)


def _apply_public_asset_cache(resp, filename: str = "") -> None:
    resp.headers["Cache-Control"] = f"public, max-age={STATIC_CACHE_MAX_AGE}, stale-while-revalidate=86400"
    resp.headers["CDN-Cache-Control"] = f"public, s-maxage={CDN_CACHE_MAX_AGE}, stale-while-revalidate=604800"
_BLOCKED_EXTENSIONS = (
    ".md",
    ".bak",
    ".old",
    ".orig",
    ".tmp",
    ".swp",
    ".sqlite3",
    ".sqlite",
    ".db",
    ".py",
    ".pyc",
    ".env",
    ".log",
    ".sql",
    ".ini",
    ".cfg",
    ".toml",
    ".yaml",
    ".yml",
)
_BLOCKED_NAMES = frozenset(
    {
        "research.html",
        "audit.md",
        "agents.md",
        "claude.md",
        "vercel.json",
        "requirements.txt",
    }
)
_OPEN_ACCESS_BLOCKED_ASSETS = frozenset({"iem-logo.png", "uem-logo.png"})
_PUBLIC_HTML_ALLOWLIST = frozenset({"landing.html", "login.html", "atlas.html"})


def _is_blocked_static_path(filename: str) -> bool:
    """Return True if ``filename`` targets dotfiles, backups, AUDIT.md, or traversal."""
    if not filename or "\\" in filename or ".." in filename or filename.startswith("/"):
        return True
    if filename.startswith(API_PREFIX):
        return True
    parts = [part for part in filename.split("/") if part]
    if not parts:
        return True
    for part in parts:
        lower_part = part.lower()
        if part.startswith(".") or part.endswith("~"):
            return True
        if "stripped_backup" in lower_part or lower_part in _BLOCKED_NAMES:
            return True
    lowered = filename.lower()
    return lowered in _BLOCKED_NAMES or lowered.endswith(_BLOCKED_EXTENSIONS)


def _safe_file_under(base_dir: Path, filename: str) -> bool:
    try:
        base_resolved = base_dir.resolve()
        candidate = (base_resolved / filename).resolve()
        return candidate.is_relative_to(base_resolved) and candidate.is_file()
    except (OSError, ValueError):
        return False


def register(app: Flask, ctx: AppContext) -> None:
    """Register static routes on ``app``."""

    @app.get("/robots.txt")
    def robots_txt():
        body = (
            "User-agent: *\n"
            "Allow: /\n"
            "Allow: /library\n"
            "Disallow: /login\n"
            "Disallow: /chat\n"
            "Disallow: /research\n"
            "Disallow: /librarian\n"
            "Disallow: /academic\n"
            "Disallow: /analytics\n"
            "Disallow: /api/\n"
            "Disallow: /read\n"
            "Disallow: /papers/\n"
            "Disallow: /open/\n"
        )
        resp = make_response(body, 200)
        resp.headers["Content-Type"] = "text/plain; charset=utf-8"
        resp.headers["Cache-Control"] = f"public, max-age={STATIC_CACHE_MAX_AGE}"
        return resp

    @app.get("/ui/assets/<path:filename>")
    @app.get("/assets/<path:filename>")
    def ui_assets(filename):
        if _is_blocked_static_path(filename):
            return jsonify({"error": "not_found"}), 404
        if is_open_access_profile() and filename.rsplit("/", 1)[-1].lower() in _OPEN_ACCESS_BLOCKED_ASSETS:
            return jsonify({"error": "not_found"}), 404
        if _safe_file_under(ASSET, filename):
            resp = send_from_directory(ASSET, filename)
            _apply_public_asset_cache(resp, filename)
            return resp
        if _safe_file_under(UI / "assets", filename):
            resp = send_from_directory(UI / "assets", filename)
            _apply_public_asset_cache(resp, filename)
            return resp
        return jsonify({"error": "not_found"}), 404

    @app.get("/<path:filename>")
    def static_files(filename):
        from urllib.parse import quote

        if _is_blocked_static_path(filename):
            return jsonify({"error": "not_found"}), 404
        lower_name = filename.lower()
        # Block direct serving of protected .html shells so all role/auth checks on route handlers apply.
        if lower_name.endswith(".html") and lower_name not in _PUBLIC_HTML_ALLOWLIST:
            if lower_name in AUTH_GATED_PAGES or lower_name in {"index.html", "academic_graph.html", "librarian.html"}:
                if ctx.auth.required():
                    principal, _error = ctx.auth.principal()
                    if principal is None:
                        next_path = f"/{filename}"
                        if not is_safe_redirect_target(next_path):
                            next_path = "/chat"
                        return redirect(f"/login?next={quote(next_path, safe='/')}")
                    if lower_name == "academic_graph.html" and str(principal.get("role") or "") not in {"faculty", "librarian", "administrator"}:
                        return jsonify({"error": "forbidden"}), 403
                    if lower_name == "librarian.html" and str(principal.get("role") or "") not in {"librarian", "administrator"}:
                        return jsonify({"error": "forbidden"}), 403
            else:
                return jsonify({"error": "not_found"}), 404
        if filename in {"index.html", "library.html"}:
            resp = make_response(assembled_page(UI, filename))
            resp.headers["Cache-Control"] = "private, no-store"
            return resp
        if _safe_file_under(UI, filename):
            resp = send_from_directory(UI, filename)
            if lower_name.endswith(".html"):
                resp.headers["Cache-Control"] = "private, no-store"
            elif lower_name.endswith(_PUBLIC_STATIC_SUFFIXES):
                _apply_public_asset_cache(resp, filename)
            else:
                resp.headers["Cache-Control"] = f"public, max-age={STATIC_CACHE_MAX_AGE}"
            return resp
        return jsonify({"error": "not_found"}), 404
