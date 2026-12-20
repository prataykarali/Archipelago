#!/usr/bin/env python3
"""Rebuild the release SHA-256 manifest from the bytes, and explain every change.

The release ships ``sigir2027_verified_v5/manifests/SHA256SUMS.json``. It was
generated before the layout migration, so most of its paths no longer resolve
and it never covered most of the payload. This script:

1. lists every file in the pinned release payload;
2. downloads and hashes each one locally (cached across runs);
3. diffs the result against the shipped manifest, classifying every entry as
   match / content-mismatch / moved / ambiguous / unresolvable / outside;
4. writes a new manifest in the shipped schema, and preserves the shipped
   manifest byte-for-byte next to it.

It does not write to Hugging Face. Publishing a corrected manifest changes the
revision that ``host_inference/hf_revision.py`` pins, so it needs its own
authorization: the artifacts this script emits are the input to that decision.

Exit codes:
  0  every shipped entry accounted for, no content disagreement
  2  content disagreements or ambiguous entries exist (reported, not hidden)
  1  the payload could not be read

Usage:
    HF_TOKEN=hf_... python3 scripts/ops/hf_checksum_manifest.py \\
        --emit-dir .release-artifacts/hf-checksums
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))
# REPO_ROOT must precede host_inference: host_inference/archipelago/ shadows
# the real archipelago package when it sits first on the path.
sys.path.insert(0, str(REPO_ROOT))

from archipelago.release import checksums  # noqa: E402
from archipelago.release.hf_payload import (  # noqa: E402
    RELEASE_PREFIX,
    Payload,
    PayloadError,
    default_cache_dir,
)

try:  # the pins live with the runtime that uses them
    from hf_revision import GRAPH_REPO, GRAPH_REVISION, LIBRARY_REPO, LIBRARY_REVISION
except ImportError:  # pragma: no cover - defensive when run from another cwd
    GRAPH_REPO = "Prataykarali/Archipelago_docs"
    LIBRARY_REPO = "Prataykarali/Library_books"
    GRAPH_REVISION = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"
    LIBRARY_REVISION = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"

RELEASES = ((LIBRARY_REPO, LIBRARY_REVISION), (GRAPH_REPO, GRAPH_REVISION))


def _progress(index: int, total: int, path: str) -> None:
    print(f"  [{index:3d}/{total:3d}] {path}", flush=True)


def reconcile(
    repo: str,
    revision: str,
    cache_dir: Path | None,
    prefix: str = RELEASE_PREFIX,
) -> dict[str, Any]:
    payload = Payload(repo, revision, cache_dir=cache_dir)
    files = payload.listing(prefix)
    if not files:
        raise PayloadError(f"no files under {prefix} in {repo}@{revision[:12]}")
    sums_path = f"{prefix}/manifests/SHA256SUMS.json"
    shipped_bytes = payload.read_bytes(sums_path)
    shipped = json.loads(shipped_bytes)
    print(
        f"{repo} @ {revision[:12]}: {len(files)} payload files, "
        f"{len(shipped)} shipped manifest entries"
    )
    reconstructed = checksums.reconstruct(payload, files, progress=_progress)
    report = checksums.compare(shipped, reconstructed, prefix=prefix)
    report.update(
        {
            "repo": repo,
            "revision": revision,
            "shipped_manifest_path": sums_path,
            "shipped_manifest_sha256": hashlib.sha256(shipped_bytes).hexdigest(),
            "shipped_manifest_bytes": len(shipped_bytes),
            "reconstructed_manifest_sha256": hashlib.sha256(
                json.dumps(
                    checksums.build_manifest(reconstructed), indent=2, sort_keys=True
                ).encode()
            ).hexdigest(),
        }
    )
    return {
        "report": report,
        "new_manifest": checksums.build_manifest(reconstructed),
        "shipped_bytes": shipped_bytes,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=None)
    parser.add_argument("--prefix", default=RELEASE_PREFIX)
    args = parser.parse_args(argv)

    out = args.emit_dir
    out.mkdir(parents=True, exist_ok=True)
    cache = args.cache_dir or default_cache_dir()

    results: list[dict[str, Any]] = []
    for repo, revision in RELEASES:
        try:
            result = reconcile(repo, revision, cache, args.prefix)
        except PayloadError as exc:
            print(f"UNKNOWN {repo}: {exc}")
            return 1
        slug = repo.replace("/", "__")
        target = out / slug
        target.mkdir(parents=True, exist_ok=True)
        # The shipped manifest is preserved exactly, including whitespace, so
        # the pre-repair artifact stays checkable against its recorded digest.
        previous = target / "SHA256SUMS.previous.json"
        previous.write_bytes(result["shipped_bytes"])
        (target / "SHA256SUMS.previous.json.sha256").write_text(
            f"{result['report']['shipped_manifest_sha256']}  SHA256SUMS.previous.json\n",
            encoding="utf-8",
        )
        (target / "SHA256SUMS.json").write_text(
            json.dumps(result["new_manifest"], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        # The classic `HASH  path` form too, so the manifest can be checked with
        # coreutils alone: `sha256sum -c SHA256SUMS.txt`. A verifier that needed
        # this script to agree with it would not be independent.
        (target / "SHA256SUMS.txt").write_text(
            "".join(
                f"{meta['sha256']}  {path}\n" for path, meta in result["new_manifest"].items()
            ),
            encoding="utf-8",
        )
        results.append(result["report"])
        print(f"  -> wrote {target.relative_to(out)}/SHA256SUMS.json and .previous.json")

    combined = {"releases": results, "cache_dir": str(cache)}
    (out / "CHECKSUM_MANIFEST_RECONCILIATION.json").write_text(
        json.dumps(combined, indent=2) + "\n", encoding="utf-8"
    )
    md = [
        "# Release SHA-256 manifest reconciliation",
        "",
        "Reconstructed from the bytes at the pinned revision. The shipped manifest is preserved",
        "unchanged beside each new one; no digest was regenerated to make a check pass.",
        "",
    ]
    for report in results:
        md.append(checksums.render_report(report["repo"], report["revision"], report))
        md.append("")
    (out / "CHECKSUM_MANIFEST_RECONCILIATION.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    failing = [
        r["repo"]
        for r in results
        if r["counts"].get(checksums.CONTENT_MISMATCH)
        or r["counts"].get(checksums.AMBIGUOUS_BASENAME)
        or r["hub_digest_disagreements"]
    ]
    for report in results:
        counts = report["counts"]
        print(
            f"\n{report['repo']} @ {report['revision'][:12]}: "
            f"match={counts[checksums.MATCH]} "
            f"content_mismatch={counts[checksums.CONTENT_MISMATCH]} "
            f"moved={counts[checksums.MOVED_SAME_CONTENT] + counts[checksums.MOVED_AND_CHANGED]} "
            f"ambiguous={counts[checksums.AMBIGUOUS_BASENAME]} "
            f"unresolvable={counts[checksums.UNRESOLVABLE_PATH]} "
            f"outside={counts[checksums.OUTSIDE_PAYLOAD]} "
            f"new={len(report['not_in_previous_manifest'])}"
        )
    return 2 if failing else 0


if __name__ == "__main__":
    raise SystemExit(main())
