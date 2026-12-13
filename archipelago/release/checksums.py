"""Rebuild the release SHA-256 manifest from the bytes actually in the release.

The release ships ``sigir2027_verified_v5/manifests/SHA256SUMS.json``. It was
written before the layout migration, so most of its paths no longer exist, and
it never covered most of the payload. This module re-derives the manifest from
the files themselves and explains every difference against the shipped one.

The rule that matters: a mismatch is a *finding*, not something to erase. Fresh
digests are only ever written as a new manifest; the shipped one is preserved
byte-for-byte so the drift stays visible.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any, Protocol

from .hf_payload import RELEASE_PREFIX, PayloadFile

MATCH = "MATCH"
CONTENT_MISMATCH = "CONTENT_MISMATCH"
MOVED_SAME_CONTENT = "MOVED_SAME_CONTENT"
MOVED_AND_CHANGED = "MOVED_AND_CHANGED"
RENAMED_SAME_CONTENT = "RENAMED_SAME_CONTENT"
AMBIGUOUS_BASENAME = "AMBIGUOUS_BASENAME"
UNRESOLVABLE_PATH = "UNRESOLVABLE_PATH"
OUTSIDE_PAYLOAD = "OUTSIDE_PAYLOAD"

STATUS_ORDER = (
    MATCH,
    CONTENT_MISMATCH,
    MOVED_SAME_CONTENT,
    MOVED_AND_CHANGED,
    RENAMED_SAME_CONTENT,
    AMBIGUOUS_BASENAME,
    UNRESOLVABLE_PATH,
    OUTSIDE_PAYLOAD,
)

# How each status is argued when a reader asks "why did this entry change?".
STATUS_EXPLANATION: dict[str, str] = {
    MATCH: "path exists and the bytes still hash to the recorded value",
    CONTENT_MISMATCH: "path exists but the bytes hash differently: content changed after the manifest",
    MOVED_SAME_CONTENT: "path was moved during the layout migration; bytes unchanged",
    MOVED_AND_CHANGED: "path was moved and the bytes also changed: two changes, both reported",
    RENAMED_SAME_CONTENT: (
        "path and filename changed (e.g. digest-suffix dropped), matched uniquely by SHA-256"
    ),
    AMBIGUOUS_BASENAME: "path is gone and more than one file now shares its basename; not resolved",
    UNRESOLVABLE_PATH: "path is gone and no file with its basename or SHA-256 exists",
    OUTSIDE_PAYLOAD: "entry never pointed inside the release payload",
}


class Reader(Protocol):
    """The slice of :class:`~archipelago.release.hf_payload.Payload` used here."""

    def listing(self, prefix: str = ..., refresh: bool = ...) -> list[PayloadFile]: ...

    def sha256(self, path: str, size: int | None = ...) -> str: ...


def reconstruct(
    payload: Reader,
    files: Iterable[PayloadFile] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict[str, dict[str, Any]]:
    """Hash every payload file. Keyed by repo-relative path."""
    targets = list(files) if files is not None else payload.listing()
    out: dict[str, dict[str, Any]] = {}
    total = len(targets)
    for index, entry in enumerate(targets, start=1):
        digest = payload.sha256(entry.path, entry.size)
        out[entry.path] = {
            "sha256": digest,
            "size_bytes": entry.size,
            "hub_lfs_sha256": entry.lfs_sha256,
            # None means the Hub recorded no LFS digest, which is a fact about
            # the file, not a failed comparison.
            "hub_lfs_agrees": None if entry.lfs_sha256 is None else entry.lfs_sha256 == digest,
        }
        if progress is not None:
            progress(index, total, entry.path)
    return out


def compare(
    previous: dict[str, dict[str, Any]],
    reconstructed: dict[str, dict[str, Any]],
    prefix: str = RELEASE_PREFIX,
) -> dict[str, Any]:
    """Explain every difference between the shipped manifest and the bytes."""
    by_basename: dict[str, list[str]] = defaultdict(list)
    by_sha256: dict[str, list[str]] = defaultdict(list)
    for path, meta in reconstructed.items():
        by_basename[path.rsplit("/", 1)[-1]].append(path)
        sha = str(meta.get("sha256") or "")
        if sha:
            by_sha256[sha].append(path)

    entries: list[dict[str, Any]] = []
    referenced: set[str] = set()
    counts: dict[str, int] = dict.fromkeys(STATUS_ORDER, 0)

    for path in sorted(previous):
        meta = previous[path] or {}
        recorded = str(meta.get("sha256") or "")
        record: dict[str, Any] = {
            "path": path,
            "previous_sha256": recorded,
            "previous_size_bytes": meta.get("size_bytes"),
        }
        if not path.startswith(prefix):
            status, actual = OUTSIDE_PAYLOAD, None
        elif path in reconstructed:
            actual = path
            status = MATCH if reconstructed[path]["sha256"] == recorded else CONTENT_MISMATCH
        else:
            candidates = by_basename.get(path.rsplit("/", 1)[-1], [])
            if len(candidates) == 1:
                actual = candidates[0]
                status = (
                    MOVED_SAME_CONTENT
                    if reconstructed[actual]["sha256"] == recorded
                    else MOVED_AND_CHANGED
                )
            elif candidates:
                actual = None
                status = AMBIGUOUS_BASENAME
            else:
                sha_matches = by_sha256.get(recorded, []) if recorded else []
                if len(sha_matches) == 1:
                    actual = sha_matches[0]
                    status = RENAMED_SAME_CONTENT
                else:
                    actual = None
                    status = UNRESOLVABLE_PATH
        record["status"] = status
        record["explanation"] = STATUS_EXPLANATION[status]
        if actual is not None:
            record["actual_path"] = actual
            record["actual_sha256"] = reconstructed[actual]["sha256"]
            referenced.add(actual)
        counts[status] += 1
        entries.append(record)

    new_paths = sorted(set(reconstructed) - set(previous) - referenced)
    duplicates = {name: paths for name, paths in by_basename.items() if len(paths) > 1}

    return {
        "prefix": prefix,
        "previous_manifest_entries": len(previous),
        "reconstructed_files": len(reconstructed),
        "counts": counts,
        "entries": entries,
        "not_in_previous_manifest": new_paths,
        "moved_entries": sorted(
            e["path"]
            for e in entries
            if e["status"] in (MOVED_SAME_CONTENT, MOVED_AND_CHANGED, RENAMED_SAME_CONTENT)
        ),
        "renamed_entries": sorted(
            e["path"] for e in entries if e["status"] == RENAMED_SAME_CONTENT
        ),
        "duplicate_basenames": duplicates,
        "hub_digest_disagreements": sorted(
            path for path, meta in reconstructed.items() if meta["hub_lfs_agrees"] is False
        ),
        "hub_digest_unavailable": sum(
            1 for meta in reconstructed.values() if meta["hub_lfs_agrees"] is None
        ),
    }


def build_manifest(reconstructed: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The new manifest, in the shipped schema (``{path: {sha256, size_bytes}}``)."""
    return {
        path: {"sha256": meta["sha256"], "size_bytes": meta["size_bytes"]}
        for path, meta in sorted(reconstructed.items())
    }


def render_report(repo: str, revision: str, report: dict[str, Any]) -> str:
    """A markdown comparison a reviewer can check line by line."""
    counts = report["counts"]
    lines = [
        f"### `{repo}` @ `{revision}`",
        "",
        f"- shipped manifest entries: {report['previous_manifest_entries']}",
        f"- files present in payload: {report['reconstructed_files']}",
        f"- entries covered by both: {report['reconstructed_files'] - len(report['not_in_previous_manifest'])}",
        "",
        "| Status | Entries | Meaning |",
        "|---|---:|---|",
    ]
    for status in STATUS_ORDER:
        lines.append(f"| `{status}` | {counts.get(status, 0)} | {STATUS_EXPLANATION[status]} |")
    if report["moved_entries"]:
        lines += ["", "<details><summary>Moved or renamed entries</summary>", ""]
        for entry in report["entries"]:
            if entry["status"] in (MOVED_SAME_CONTENT, MOVED_AND_CHANGED, RENAMED_SAME_CONTENT):
                lines.append(f"- `{entry['path']}` -> `{entry['actual_path']}` ({entry['status']})")
        lines += ["", "</details>"]
    if report["not_in_previous_manifest"]:
        lines += [
            "",
            f"<details><summary>Not in the shipped manifest "
            f"({len(report['not_in_previous_manifest'])})</summary>",
            "",
        ]
        for path in report["not_in_previous_manifest"]:
            lines.append(f"- `{path}`")
        lines += ["", "</details>"]
    if report["duplicate_basenames"]:
        lines += ["", "<details><summary>Duplicate basenames</summary>", ""]
        for name, paths in sorted(report["duplicate_basenames"].items()):
            lines.append(f"- `{name}`: {', '.join(f'`{p}`' for p in paths)}")
        lines += ["", "</details>"]
    return "\n".join(lines)
