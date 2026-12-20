#!/usr/bin/env python3
"""Write the release provenance block: the six qualification tiers, counted.

Reports that quote a corpus size tend to mean six different things by it. This
prints the six, each with the rule that produced it, so a release report can
state "23,352 ingested / 13,504 staged / 0 serving-eligible" instead of
"23,352 passages" and let the reader assume the rest.

Read-only against the pinned HF release. No corpus, rights flag or threshold is
touched.

Usage:
    HF_TOKEN=hf_... python3 scripts/ops/release_provenance.py \\
        --out-dir .release-artifacts/provenance
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))
# REPO_ROOT must precede host_inference: host_inference/archipelago/ shadows
# the real archipelago package when it sits first on the path.
sys.path.insert(0, str(REPO_ROOT))

from archipelago.release.hf_payload import (  # noqa: E402
    RIGHTS_PATH,
    Payload,
    PayloadError,
    default_cache_dir,
)
from archipelago.release.provenance import build_provenance, render_report  # noqa: E402

try:
    from hf_revision import GRAPH_REPO, GRAPH_REVISION, LIBRARY_REPO, LIBRARY_REVISION
except ImportError:  # pragma: no cover
    GRAPH_REPO = "Prataykarali/Archipelago_docs"
    LIBRARY_REPO = "Prataykarali/Library_books"
    GRAPH_REVISION = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"
    LIBRARY_REVISION = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"


def release_identity(payload: Payload) -> dict[str, Any]:
    """The release's own stamp, so the report cannot invent one."""
    try:
        rights = payload.read_json(RIGHTS_PATH)
    except PayloadError:
        return {"release_id": "UNKNOWN"}
    frozen = rights.get("frozen_corpus") or {}
    return {
        "release_id": rights.get("release") or "UNKNOWN",
        "policy_version": rights.get("policy_version") or "UNKNOWN",
        "frozen_corpus_sha256": frozen.get("sha256") or "UNKNOWN",
        "frozen_corpus_passages": frozen.get("passages"),
    }


def _discovered_extra(payload: Payload) -> dict[str, Any]:
    """Count non-payload HF archive files and catalogue-only Pearson titles."""
    archive_count: int | None = None
    try:
        root_files = payload.listing(prefix="archive")
        archive_count = len(root_files)
    except PayloadError:
        archive_count = None

    pearson_count: int | None = None
    pearson_path = REPO_ROOT / "data" / "catalogs" / "pearson_bookshelf.json"
    if pearson_path.is_file():
        data = json.loads(pearson_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            pearson_count = len(data)
        elif isinstance(data, dict):
            books = data.get("books") or data.get("titles") or data.get("items")
            pearson_count = len(books) if isinstance(books, list) else len(data)
    return {
        "archive_and_legacy_tree_files": archive_count,
        "catalogue_only_pearson_titles": pearson_count,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    cache = args.cache_dir or default_cache_dir()
    payload = Payload(LIBRARY_REPO, LIBRARY_REVISION, cache_dir=cache)
    identity = release_identity(payload)
    release = {
        **identity,
        "library_repo": LIBRARY_REPO,
        "library_revision": LIBRARY_REVISION,
        "graph_repo": GRAPH_REPO,
        "graph_revision": GRAPH_REVISION,
    }
    try:
        discovered = _discovered_extra(payload)
        provenance = build_provenance(release, payload, discovered_extra=discovered)
    except PayloadError as exc:
        print(f"UNKNOWN: {exc}")
        return 1

    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "provenance_v5.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )
    (out / "provenance_v5.md").write_text(render_report(provenance) + "\n", encoding="utf-8")

    print(render_report(provenance))
    print(f"\nwrote {out / 'provenance_v5.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
