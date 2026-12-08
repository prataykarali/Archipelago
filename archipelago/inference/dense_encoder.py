"""Genuine neural dense retrieval over the locally cached Arctic Embed model.

D14-N.2 Task 1.

Identity discipline
-------------------
The brief expects ``Snowflake/snowflake-arctic-embed-m-v1.5`` at revision
``e58a8f756156a1293d763f17e3aae643474e9b8a``. The model actually present in the
local cache is ``Snowflake/snowflake-arctic-embed-m`` at revision
``fc74610d18462d218e312aa986ec5c8a75a98152``. Those are different models.

This module therefore does **not** have a default model. :class:`ModelIdentity`
must be supplied explicitly, and :func:`resolve_cached_identity` reports what is
really on disk together with whether it matches the expected identity. Nothing
here silently substitutes one model or revision for another.

No downloads are performed: ``local_files_only=True`` everywhere. No feature
hashing is used anywhere: if the model cannot be loaded, this raises rather than
degrading to a lexical surrogate.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any

# The identity the brief expects. Recorded, not assumed to be present.
EXPECTED_MODEL_ID = "Snowflake/snowflake-arctic-embed-m-v1.5"
EXPECTED_REVISION = "e58a8f756156a1293d763f17e3aae643474e9b8a"

# Arctic Embed convention: queries carry the "query: " instruction prefix,
# documents carry none. Deviation would change similarity scores.
QUERY_PREFIX = "query: "
DOCUMENT_PREFIX = ""
MAX_SEQUENCE_LENGTH = 512
NORMALISE_EPSILON = 1e-12

HUB_CACHE = Path.home() / ".cache/huggingface/hub"


class ModelIdentityMismatch(RuntimeError):
    """Raised when the requested identity is not the identity on disk."""


@dataclass(frozen=True)
class ModelIdentity:
    """Everything needed to reproduce an embedding run."""

    model_id: str
    revision: str
    embedding_dim: int
    pooling: str
    query_prefix: str = QUERY_PREFIX
    document_prefix: str = DOCUMENT_PREFIX
    torch_dtype: str = "float32"
    device: str = "cpu"

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "revision": self.revision,
            "embedding_dim": self.embedding_dim,
            "pooling": self.pooling,
            "query_prefix": self.query_prefix,
            "document_prefix": self.document_prefix,
            "torch_dtype": self.torch_dtype,
            "device": self.device,
        }


@dataclass(frozen=True)
class CachedModelReport:
    """What is actually cached, and whether it is what the brief expected."""

    cache_dir: str
    snapshots: tuple[str, ...]
    config_dim: int | None
    config_max_positions: int | None
    config_model_type: str | None
    matches_expected_id: bool
    matches_expected_revision: bool

    @property
    def summary(self) -> str:
        if self.matches_expected_revision:
            return "cached model matches the expected id and revision"
        reasons = []
        if not self.matches_expected_id:
            reasons.append(f"model id is not {EXPECTED_MODEL_ID}")
        if not self.matches_expected_revision:
            reasons.append(f"revision is not {EXPECTED_REVISION}")
        return "MISMATCH: " + "; ".join(reasons)


def _read_json(path: Path) -> dict[str, Any]:
    """Read a JSON file, returning an empty mapping when absent or malformed."""
    import json

    try:
        value = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def resolve_cached_identity(model_id: str = EXPECTED_MODEL_ID) -> CachedModelReport:
    """Inspect the local HF cache for a model. Purely read-only."""
    cache_dir = HUB_CACHE / f"models--{model_id.replace('/', '--')}"
    snapshots_dir = cache_dir / "snapshots"
    snapshots = (
        tuple(sorted(entry.name for entry in snapshots_dir.iterdir() if entry.is_dir()))
        if snapshots_dir.is_dir()
        else ()
    )
    config: dict[str, Any] = {}
    if snapshots:
        config = _read_json(snapshots_dir / snapshots[0] / "config.json")
    dim = config.get("hidden_size")
    return CachedModelReport(
        cache_dir=str(cache_dir),
        snapshots=snapshots,
        config_dim=dim if isinstance(dim, int) else None,
        config_max_positions=(
            config.get("max_position_embeddings")
            if isinstance(config.get("max_position_embeddings"), int)
            else None
        ),
        config_model_type=(
            config.get("model_type") if isinstance(config.get("model_type"), str) else None
        ),
        matches_expected_id=cache_dir.is_dir(),
        matches_expected_revision=bool(
            EXPECTED_REVISION in snapshots or EXPECTED_REVISION in snapshots_dir.name
        ),
    )


def _normalise_rows(matrix: Any) -> Any:
    """L2-normalise each row so cosine similarity is a dot product."""

    norms = matrix.norm(dim=1, keepdim=True).clamp_min(NORMALISE_EPSILON)
    return matrix / norms


class ArcticDenseEncoder:
    """CLS-pooled Arctic Embed encoder, CPU, offline.

    ``pooling="cls"`` matches the model family's sentence-transformers config.
    Mean pooling would produce different vectors and is therefore recorded, not
    assumed.
    """

    def __init__(self, identity: ModelIdentity, *, local_files_only: bool = True) -> None:
        self.identity = identity
        self._local_files_only = local_files_only
        self._tokenizer: Any = None
        self._model: Any = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModel, AutoTokenizer

        revision = self.identity.revision or None
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.identity.model_id,
            revision=revision,
            local_files_only=self._local_files_only,
        )
        self._model = AutoModel.from_pretrained(
            self.identity.model_id,
            revision=revision,
            local_files_only=self._local_files_only,
        )
        self._model.eval()
        self._model.to(torch.device(self.identity.device))

    def _encode(self, texts: Sequence[str], prefix: str) -> Any:
        import torch

        self._ensure_loaded()
        prepared = [prefix + text for text in texts]
        batch = self._tokenizer(
            prepared,
            padding=True,
            truncation=True,
            max_length=MAX_SEQUENCE_LENGTH,
            return_tensors="pt",
        )
        batch = {key: value.to(self.identity.device) for key, value in batch.items()}
        with torch.no_grad():
            output = self._model(**batch)
        hidden = output.last_hidden_state
        pooled = hidden[:, 0]  # CLS pooling
        return _normalise_rows(pooled.float())

    def encode_queries(self, texts: Sequence[str]) -> Any:
        """Embed queries with the model's query instruction prefix."""
        return self._encode(texts, self.identity.query_prefix)

    def encode_documents(self, texts: Sequence[str]) -> Any:
        """Embed documents with no instruction prefix."""
        return self._encode(texts, self.identity.document_prefix)

    def release(self) -> None:
        """Drop references so memory is reclaimed between runs."""
        self._model = None
        self._tokenizer = None


@dataclass(frozen=True)
class DenseSearchResult:
    """One dense ranking, with the evidence needed to audit it."""

    ranked: tuple[tuple[str, float], ...]
    document_norms: tuple[float, ...]
    query_norm: float
    embedding_dim: int
    latency_ms: float
    identity: ModelIdentity

    def to_dict(self) -> dict[str, Any]:
        return {
            "identity": self.identity.to_dict(),
            "embedding_dim": self.embedding_dim,
            "query_norm": self.query_norm,
            "document_norms": list(self.document_norms),
            "ranked": [[passage_id, score] for passage_id, score in self.ranked],
            "latency_ms": self.latency_ms,
        }


class DenseIndex:
    """Cosine index over documents embedded once, then queried repeatedly."""

    def __init__(self, encoder: ArcticDenseEncoder) -> None:
        self._encoder = encoder
        self._passage_ids: tuple[str, ...] = ()
        self._matrix: Any = None
        self._norms: tuple[float, ...] = ()

    def build(self, passage_ids: Sequence[str], texts: Sequence[str]) -> None:
        """Embed every document and cache the normalised matrix."""
        matrix = self._encoder.encode_documents(texts)
        self._passage_ids = tuple(passage_ids)
        self._matrix = matrix
        self._norms = tuple(float(value) for value in matrix.norm(dim=1).tolist())

    def search(self, query: str, *, top_k: int) -> DenseSearchResult:
        """Rank documents by cosine similarity to the query."""
        import torch

        if self._matrix is None:
            raise RuntimeError("DenseIndex.search called before build()")
        started = time.perf_counter()
        query_vector = self._encoder.encode_queries([query])
        scores = torch.matmul(self._matrix, query_vector[0])
        ranked = sorted(
            zip(self._passage_ids, (float(value) for value in scores.tolist()), strict=False),
            key=lambda item: (-item[1], item[0]),
        )
        latency_ms = (time.perf_counter() - started) * 1000
        return DenseSearchResult(
            ranked=tuple(ranked[:top_k]),
            document_norms=self._norms,
            query_norm=float(query_vector[0].norm().item()),
            embedding_dim=int(query_vector.shape[1]),
            latency_ms=round(latency_ms, 3),
            identity=self._encoder.identity,
        )


def build_identity_from_cache(model_id: str, revision: str) -> ModelIdentity:
    """Construct an identity by reading the cached config, not by guessing."""
    report = resolve_cached_identity(model_id)
    if report.config_dim is None:
        raise ModelIdentityMismatch(
            f"no cached config found for {model_id!r}; refusing to guess embedding dim"
        )
    return ModelIdentity(
        model_id=model_id,
        revision=revision,
        embedding_dim=report.config_dim,
        pooling="cls",
    )


def require_expected_identity(identity: ModelIdentity) -> None:
    """Fail loudly when the identity is not the one the brief requires."""
    problems = []
    if identity.model_id != EXPECTED_MODEL_ID:
        problems.append(f"model_id {identity.model_id!r} != {EXPECTED_MODEL_ID!r}")
    if identity.revision != EXPECTED_REVISION:
        problems.append(f"revision {identity.revision!r} != {EXPECTED_REVISION!r}")
    if problems:
        raise ModelIdentityMismatch(
            "refusing to proceed under a different model identity: " + "; ".join(problems)
        )
