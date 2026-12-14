"""Dynamic loader for ``host_inference/release_manifest.json`` (Inference v2 I4).

Replaces hardcoded revision/release constants across retrieval, caching,
UI provenance, and audit tracing without auto-promoting V5 passages or graph edges.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import quote

DEFAULT_MANIFEST_PATH = Path(__file__).resolve().parent.parent / "release_manifest.json"
_LOCK = RLock()
_CACHED_MTIME: float | None = None
_CACHED_MANIFEST: RuntimeManifest | None = None


@dataclass(frozen=True)
class RuntimeManifest:
    """Immutable snapshot of ``release_manifest.json``."""

    schema_version: str
    corpus_release_id: str
    policy_version: str
    response_policy_version: str
    hf_library_repo: str
    hf_library_revision: str
    hf_graphier_repo: str
    hf_graphier_revision: str
    default_cache_model_version: str
    v5_accepted_semantic_edges: int
    v5_serving_eligible_passages: int
    v5_evidence_qualified_passages: int
    v5_dev_staged_passages: int
    v5_quarantined_passages: int
    manifest_sha256: str
    raw: dict[str, Any]

    @property
    def allow_v5_serving(self) -> bool:
        """Fail closed unless manifest explicitly records >0 serving-eligible V5 passages."""
        return self.v5_serving_eligible_passages > 0

    @property
    def allow_verified_graph_hops(self) -> bool:
        """Fail closed unless manifest explicitly records >0 accepted V5 semantic edges."""
        return self.v5_accepted_semantic_edges > 0

    def cache_version_tuple(self) -> tuple[str, str, str, str, str]:
        """Tuple mixed into response cache keys for deterministic invalidation."""
        return (
            self.corpus_release_id,
            self.policy_version,
            self.response_policy_version,
            self.default_cache_model_version,
            self.manifest_sha256[:16],
        )

    def pinned_hf_resolve_url(
        self,
        hf_repo: str,
        hf_path: str,
        page_number: int | None = None,
    ) -> str:
        """Build an immutable pinned-revision HF resolve URL (never ``/blob/main/``)."""
        repo = (hf_repo or self.hf_library_repo).strip()
        path = (hf_path or "").strip().lstrip("/")
        if not repo or not path:
            return ""
        rev = self.hf_graphier_revision if "graphier" in repo.lower() else self.hf_library_revision
        encoded_path = "/".join(quote(seg, safe="") for seg in path.split("/"))
        base = f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{encoded_path}"
        if isinstance(page_number, int) and not isinstance(page_number, bool) and page_number > 0:
            return f"{base}#page={page_number}"
        return base


def _fallback_manifest() -> RuntimeManifest:
    raw = {
        "schema_version": "fallback-v1",
        "corpus_release_id": "460654496f423d88",
        "policy_version": "FIX01H_V1",
        "response_policy_version": "s10_12modes_v2_status",
        "hf_library_repo": "Prataykarali/Library_books",
        "hf_library_revision": "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7",
        "hf_graphier_repo": "Prataykarali/graphier",
        "hf_graphier_revision": "3aa89d8875c9ad673ee86c39b76fb15b57399efe",
    }
    return RuntimeManifest(
        schema_version=raw["schema_version"],
        corpus_release_id=raw["corpus_release_id"],
        policy_version=raw["policy_version"],
        response_policy_version=raw["response_policy_version"],
        hf_library_repo=raw["hf_library_repo"],
        hf_library_revision=raw["hf_library_revision"],
        hf_graphier_repo=raw["hf_graphier_repo"],
        hf_graphier_revision=raw["hf_graphier_revision"],
        default_cache_model_version="qwen3.8-max",
        v5_accepted_semantic_edges=0,
        v5_serving_eligible_passages=0,
        v5_evidence_qualified_passages=0,
        v5_dev_staged_passages=13504,
        v5_quarantined_passages=9848,
        manifest_sha256="fallback",
        raw=raw,
    )


def load_runtime_manifest(path: Path | None = None, *, force: bool = False) -> RuntimeManifest:
    """Load and cache ``release_manifest.json`` safely across threads."""
    global _CACHED_MTIME, _CACHED_MANIFEST
    target = Path(path) if path else DEFAULT_MANIFEST_PATH
    with _LOCK:
        if not target.exists():
            return _fallback_manifest()
        stat = target.stat()
        if not force and path is None and _CACHED_MANIFEST is not None and stat.st_mtime == _CACHED_MTIME:
            return _CACHED_MANIFEST
        raw_bytes = target.read_bytes()
        raw = json.loads(raw_bytes.decode("utf-8"))
        graph_ver = raw.get("graph_database_version") or {}
        retrieval_cfg = raw.get("retrieval_config") or {}
        models = raw.get("model_identities") or {}
        manifest = RuntimeManifest(
            schema_version=str(raw.get("schema_version") or ""),
            corpus_release_id=str(raw.get("corpus_release_id") or "460654496f423d88"),
            policy_version=str(raw.get("policy_version") or "FIX01H_V1"),
            response_policy_version=str(raw.get("response_policy_version") or "s10_12modes_v2_status"),
            hf_library_repo=str(raw.get("hf_library_repo") or "Prataykarali/Library_books"),
            hf_library_revision=str(
                raw.get("hf_library_revision") or "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"
            ),
            hf_graphier_repo=str(raw.get("hf_graphier_repo") or "Prataykarali/graphier"),
            hf_graphier_revision=str(
                raw.get("hf_graphier_revision") or "3aa89d8875c9ad673ee86c39b76fb15b57399efe"
            ),
            default_cache_model_version=str(models.get("default_cache_model_version") or "qwen3.8-max"),
            v5_accepted_semantic_edges=int(graph_ver.get("v5_accepted_semantic_edges") or 0),
            v5_serving_eligible_passages=int(retrieval_cfg.get("v5_serving_eligible_passages") or 0),
            v5_evidence_qualified_passages=int(retrieval_cfg.get("v5_evidence_qualified_passages") or 0),
            v5_dev_staged_passages=int(retrieval_cfg.get("v5_dev_staged_passages") or 0),
            v5_quarantined_passages=int(retrieval_cfg.get("v5_quarantined_passages") or 0),
            manifest_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            raw=raw,
        )
        if path is None:
            _CACHED_MTIME = stat.st_mtime
            _CACHED_MANIFEST = manifest
        return manifest


__all__ = ["DEFAULT_MANIFEST_PATH", "RuntimeManifest", "load_runtime_manifest"]
