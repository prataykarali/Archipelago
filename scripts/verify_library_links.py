"""Verify every displayed library resource resolves to a real destination (§4, §10).

Takes the live `/api/catalog/all` payload and resolves each document's `open_url`
through the application itself:

  /read?doc=...  -> expect 200 or 3xx
  /open/<id>     -> expect 3xx (Pearson redirect) or 200
  http(s)://...  -> expect 200/3xx

Writes docs/reports/cleansing/library_link_verification.json and exits 1 if any
document fails, so "every listed resource is clickable" is a measured claim.

Usage:
    ARCHIPELAGO_AUTH_REQUIRED=0 PYTHONPATH=host_inference \
        .venv/bin/python scripts/verify_library_links.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

REPORT_PATH = REPO_ROOT / "docs/reports/cleansing/library_link_verification.json"
OK_STATUSES = frozenset({200, 301, 302, 303, 307, 308})
REQUEST_TIMEOUT_SECONDS = 30


def _resolve(client, url: str) -> tuple[bool, str]:
    if not url:
        return False, "no_url"
    if url.startswith("/"):
        resp = client.get(url, follow_redirects=False)
        return resp.status_code in OK_STATUSES, f"http_{resp.status_code}"
    if url.startswith(("http://", "https://")):
        import requests

        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS, allow_redirects=False)
        except Exception as exc:  # noqa: BLE001 - report, never crash
            return False, f"error_{type(exc).__name__}"
        return resp.status_code in OK_STATUSES, f"http_{resp.status_code}"
    return False, "unhandled_scheme"


def main() -> int:
    from hostapp.factory import create_app

    app = create_app()
    client = app.test_client()
    payload = client.get("/api/catalog/all").get_json(silent=True) or {}
    documents = payload.get("documents") or []
    print(f"catalog: {len(documents)} documents (total field: {payload.get('total')})")

    rows: list[dict[str, object]] = []
    for doc in documents:
        ok, status = _resolve(client, str(doc.get("open_url") or ""))
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "is_pearson": bool(doc.get("is_pearson")),
                "open_url": doc.get("open_url"),
                "ok": ok,
                "status": status,
            }
        )

    failed = [r for r in rows if not r["ok"]]
    by_reason: dict[str, int] = {}
    for row in failed:
        by_reason[str(row["status"])] = by_reason.get(str(row["status"]), 0) + 1

    report = {
        "documents": len(rows),
        "resolved_ok": len(rows) - len(failed),
        "failed": len(failed),
        "failure_reasons": by_reason,
        "results": rows,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n")

    print(f"resolved: {report['resolved_ok']}/{report['documents']}")
    if failed:
        print(f"FAILED: {len(failed)}")
        for reason, count in sorted(by_reason.items()):
            print(f"  {reason}: {count}")
        print(f"  evidence: {REPORT_PATH.relative_to(REPO_ROOT)}")
        return 1
    print("ALL LINKS RESOLVE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
