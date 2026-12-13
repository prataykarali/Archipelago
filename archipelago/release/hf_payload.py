"""Read the pinned SIGIR 2027 release payload from Hugging Face, strictly read-only.

The release is two private dataset repositories that share one layout under
``sigir2027_verified_v5/``. Everything here downloads; nothing uploads, promotes
or rewrites. The token is read from the environment on demand and is never
persisted, logged or echoed back in an error message.

An on-disk cache exists for one reason: a checksum reconstruction and a
provenance report need the same ~0.85 GB of bytes, and downloading it twice is
waste. A cached file is re-downloaded whenever its size disagrees with the tree
listing, so a cache can never make a check pass that the bytes would fail.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any

import requests

API = "https://huggingface.co/api/datasets"
RESOLVE = "https://huggingface.co/datasets"

RELEASE_PREFIX = "sigir2027_verified_v5"
SUMS_PATH = f"{RELEASE_PREFIX}/manifests/SHA256SUMS.json"
CORPUS_PATH = f"{RELEASE_PREFIX}/passages/cumulative_passages.jsonl"
RIGHTS_PATH = f"{RELEASE_PREFIX}/manifests/fix01h_passage_processing_manifest.json"
DECLARED_PATH = f"{RELEASE_PREFIX}/manifests/corpus_manifest.json"
EMBEDDINGS_PATH = f"{RELEASE_PREFIX}/embeddings/arctic_v5_safe_passages.npy"

TIMEOUT = 300
CHUNK = 1 << 20


class PayloadError(RuntimeError):
    """The payload could not be read.

    Raised rather than swallowed: an unreadable release is an UNKNOWN result,
    and a caller that turns it into a PASS would be reporting a measurement it
    never took.
    """


def default_cache_dir() -> Path:
    """Cache location, overridable so CI can point it at a scratch volume."""
    override = os.environ.get("ARCHIPELAGO_HF_CACHE", "").strip()
    if override:
        return Path(override)
    return Path(tempfile.gettempdir()) / "archipelago_hf_payload"


@dataclass(frozen=True)
class PayloadFile:
    """One file in the release payload.

    ``lfs_sha256`` is the content digest the Hub recorded for a git-LFS object.
    It is kept next to the locally computed digest so the two can disagree out
    loud instead of one silently standing in for the other.
    """

    path: str
    size: int
    lfs_sha256: str | None = None
    git_oid: str | None = None


def _resolve_hf_token(explicit: str | None) -> str | None:
    if explicit and explicit.strip():
        return explicit.strip()
    env_tok = os.environ.get("HF_TOKEN", "").strip()
    if env_tok:
        return env_tok
    try:
        from huggingface_hub import get_token

        cached = get_token()
        return cached.strip() if isinstance(cached, str) and cached.strip() else None
    except Exception:
        return None


class Payload:
    """A cached, read-only view of one repository at one pinned revision."""

    def __init__(
        self,
        repo: str,
        revision: str,
        token: str | None = None,
        cache_dir: Path | None = None,
    ) -> None:
        self.repo = repo
        self.revision = revision
        self._token = _resolve_hf_token(token)
        self.cache_dir = Path(cache_dir) if cache_dir else default_cache_dir()

    # -- plumbing ---------------------------------------------------------
    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    @property
    def slug(self) -> str:
        return f"{self.repo.replace('/', '__')}@{self.revision}"

    def _root(self) -> Path:
        return self.cache_dir / self.slug

    def _get(self, url: str, **kwargs: Any) -> requests.Response:
        try:
            resp = requests.get(url, headers=self.headers, timeout=TIMEOUT, **kwargs)
            resp.raise_for_status()
        except Exception as exc:
            # Only the exception type and status are surfaced; a token that
            # leaked into a URL or header must not reach a log or a report.
            raise PayloadError(f"{type(exc).__name__} reading {url.split('?')[0]}") from None
        return resp

    # -- listing ----------------------------------------------------------
    def listing(self, prefix: str = RELEASE_PREFIX, refresh: bool = False) -> list[PayloadFile]:
        """Files under ``prefix`` at the pinned revision, sorted by path."""
        cache = self._root() / f"tree-{prefix.replace('/', '_')}.json"
        if cache.is_file() and not refresh:
            raw = json.loads(cache.read_text(encoding="utf-8"))
        else:
            resp = self._get(f"{API}/{self.repo}/tree/{self.revision}/{prefix}?recursive=true")
            raw = resp.json()
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(raw), encoding="utf-8")
        files: list[PayloadFile] = []
        for entry in raw:
            if entry.get("type") != "file":
                continue
            lfs = entry.get("lfs") or {}
            files.append(
                PayloadFile(
                    path=str(entry["path"]),
                    size=int(entry.get("size") or 0),
                    lfs_sha256=str(lfs.get("oid") or "") or None,
                    git_oid=str(entry.get("oid") or "") or None,
                )
            )
        return sorted(files, key=lambda f: f.path)

    # -- bytes ------------------------------------------------------------
    def local_path(self, path: str, size: int | None = None) -> Path:
        """Path of the cached bytes, downloading if absent or size-mismatched."""
        target = self._root() / path
        if target.is_file() and (size is None or target.stat().st_size == size):
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        resp = self._get(f"{RESOLVE}/{self.repo}/resolve/{self.revision}/{path}", stream=True)
        tmp = target.with_suffix(target.suffix + ".part")
        digest = hashlib.sha256()
        written = 0
        with tmp.open("wb") as handle:
            for block in resp.iter_content(chunk_size=CHUNK):
                if not block:
                    continue
                handle.write(block)
                digest.update(block)
                written += len(block)
        if size is not None and written != size:
            tmp.unlink(missing_ok=True)
            raise PayloadError(f"size mismatch for {path}: got {written}, listing says {size}")
        tmp.replace(target)
        return target

    def sha256(self, path: str, size: int | None = None) -> str:
        """SHA-256 of the file's bytes, computed locally."""
        digest = hashlib.sha256()
        with self.local_path(path, size).open("rb") as handle:
            for block in iter(lambda: handle.read(CHUNK), b""):
                digest.update(block)
        return digest.hexdigest()

    def read_bytes(self, path: str) -> bytes:
        file = self.local_path(path)
        return file.read_bytes()

    def read_json(self, path: str) -> Any:
        return json.loads(self.read_bytes(path))

    def read_jsonl(self, path: str) -> Iterator[dict[str, Any]]:
        with self.local_path(path).open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    yield json.loads(line)
