"""Every difference between the shipped manifest and the bytes must be named.

The release's manifest was generated before a layout migration. The point of
these tests is that each way an entry can disagree gets its own classification,
so nothing is silently tolerated and nothing is silently rebased.
"""

from __future__ import annotations

from typing import Any

from archipelago.release import checksums
from archipelago.release.hf_payload import RELEASE_PREFIX, PayloadFile

P = RELEASE_PREFIX


class FakePayload:
    def __init__(self, digests: dict[str, str], lfs: dict[str, str] | None = None) -> None:
        self._digests = digests
        self._lfs = lfs or {}

    def listing(self, prefix: str = P, refresh: bool = False) -> list[PayloadFile]:
        return [PayloadFile(path=p, size=10, lfs_sha256=self._lfs.get(p)) for p in self._digests]

    def sha256(self, path: str, size: int | None = None) -> str:
        return self._digests[path]


def _meta(digest: str) -> dict[str, Any]:
    return {"sha256": digest, "size_bytes": 10}


def _scenario() -> tuple[dict[str, Any], dict[str, str]]:
    previous = {
        "README.md": _meta("h-readme"),
        f"{P}/a.txt": _meta("h-a"),
        f"{P}/old/moved.txt": _meta("h-moved"),
        f"{P}/changed.txt": _meta("h-old-changed"),
        f"{P}/dup.txt": _meta("h-dup"),
        f"{P}/absent.txt": _meta("h-absent"),
    }
    digests = {
        f"{P}/a.txt": "h-a",
        f"{P}/newhome/moved.txt": "h-moved",
        f"{P}/changed.txt": "h-new-changed",
        f"{P}/x/dup.txt": "h-dup-x",
        f"{P}/y/dup.txt": "h-dup-y",
        f"{P}/fresh.txt": "h-fresh",
    }
    return previous, digests


def test_every_disagreement_gets_its_own_status() -> None:
    previous, digests = _scenario()
    report = checksums.compare(previous, checksums.reconstruct(FakePayload(digests)), prefix=P)
    by_path = {e["path"]: e for e in report["entries"]}

    assert by_path[f"{P}/a.txt"]["status"] == checksums.MATCH
    assert by_path["README.md"]["status"] == checksums.OUTSIDE_PAYLOAD
    assert by_path[f"{P}/old/moved.txt"]["status"] == checksums.MOVED_SAME_CONTENT
    assert by_path[f"{P}/old/moved.txt"]["actual_path"] == f"{P}/newhome/moved.txt"
    assert by_path[f"{P}/changed.txt"]["status"] == checksums.CONTENT_MISMATCH
    assert by_path[f"{P}/dup.txt"]["status"] == checksums.AMBIGUOUS_BASENAME
    assert by_path[f"{P}/absent.txt"]["status"] == checksums.UNRESOLVABLE_PATH
    assert "explanation" in by_path[f"{P}/absent.txt"]

    counts = report["counts"]
    assert counts[checksums.MATCH] == 1
    assert counts[checksums.MOVED_SAME_CONTENT] == 1
    assert counts[checksums.CONTENT_MISMATCH] == 1
    assert counts[checksums.AMBIGUOUS_BASENAME] == 1
    assert counts[checksums.UNRESOLVABLE_PATH] == 1
    assert counts[checksums.OUTSIDE_PAYLOAD] == 1


def test_moved_target_is_not_also_reported_as_new() -> None:
    previous, digests = _scenario()
    report = checksums.compare(previous, checksums.reconstruct(FakePayload(digests)), prefix=P)
    assert f"{P}/newhome/moved.txt" not in report["not_in_previous_manifest"]
    assert f"{P}/fresh.txt" in report["not_in_previous_manifest"]
    assert f"{P}/x/dup.txt" in report["not_in_previous_manifest"]


def test_duplicate_basenames_are_surfaced() -> None:
    previous, digests = _scenario()
    report = checksums.compare(previous, checksums.reconstruct(FakePayload(digests)), prefix=P)
    assert set(report["duplicate_basenames"]) == {"dup.txt"}


def test_moved_and_changed_is_distinct_from_moved() -> None:
    previous = {f"{P}/old/thing.txt": _meta("h-original")}
    digests = {f"{P}/new/thing.txt": "h-different"}
    report = checksums.compare(previous, checksums.reconstruct(FakePayload(digests)), prefix=P)
    entry = report["entries"][0]
    assert entry["status"] == checksums.MOVED_AND_CHANGED
    assert entry["previous_sha256"] == "h-original"
    assert entry["actual_sha256"] == "h-different"


def test_hub_digest_disagreement_is_reported_not_reconciled() -> None:
    path = f"{P}/thing.npy"
    payload = FakePayload({path: "h-local"}, lfs={path: "h-hub"})
    reconstructed = checksums.reconstruct(payload)
    assert reconstructed[path]["hub_lfs_agrees"] is False
    report = checksums.compare({}, reconstructed, prefix=P)
    assert report["hub_digest_disagreements"] == [path]


def test_missing_hub_digest_is_unknown_not_a_match() -> None:
    path = f"{P}/small.json"
    reconstructed = checksums.reconstruct(FakePayload({path: "h-local"}))
    assert reconstructed[path]["hub_lfs_agrees"] is None
    report = checksums.compare({}, reconstructed, prefix=P)
    assert report["hub_digest_unavailable"] == 1
    assert report["hub_digest_disagreements"] == []


def test_new_manifest_keeps_the_shipped_schema() -> None:
    previous, digests = _scenario()
    manifest = checksums.build_manifest(checksums.reconstruct(FakePayload(digests)))
    assert set(manifest) == set(digests)
    for entry in manifest.values():
        assert set(entry) == {"sha256", "size_bytes"}
    assert list(manifest) == sorted(manifest)
    assert previous  # the shipped manifest is an input, never overwritten in place


def test_report_renders_every_status() -> None:
    previous, digests = _scenario()
    report = checksums.compare(previous, checksums.reconstruct(FakePayload(digests)), prefix=P)
    text = checksums.render_report("Prataykarali/x", "abc123", report)
    for status in checksums.STATUS_ORDER:
        assert status in text
