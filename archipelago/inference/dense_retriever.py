"""Honest BM25 lexical, genuine neural dense, and hybrid RRF passage retrieval.

Provides query-specific passage retrieval independent of concept-graph nodes.
Dense retrieval uses a real SentenceTransformer encoder (or caller-injected
neural encoder) pinned to explicit :class:`ModelIdentity` profiles from
``dense_encoder.py`` and reports ``dense_available=False`` rather than faking
dense vectors with lexical hashes when neural weights are unavailable.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
from typing import Any

import numpy as np

from archipelago.inference._bm25_index import (
    DEFAULT_BM25_B,
    DEFAULT_BM25_K1,
    DEFAULT_TOP_K,
    EXPLANATORY_CHUNK_BOOST,
    INTRO_FLUFF_PENALTY,
    MIN_BM25_SCORE,
    MIN_TOKEN_LEN,
    NON_BODY_PENALTY,
    PHRASE_MATCH_BOOST,
    BM25PassageIndex,
    _structural_quality_multiplier,
    query_bigrams,
    tokenize_retrieval,
)
from archipelago.inference.dense_encoder import (
    EXPECTED_MODEL_ID,
    EXPECTED_REVISION,
    QUERY_PREFIX,
    ModelIdentity,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_DENSE_MODEL = "BAAI/bge-small-en-v1.5"
ENV_DENSE_ENABLED = "ARCHIPELAGO_DENSE_RETRIEVAL"
ENV_DENSE_MODEL = "ARCHIPELAGO_DENSE_MODEL"
ENV_DENSE_REVISION = "ARCHIPELAGO_DENSE_REVISION"

BGE_SMALL_DIMENSIONS = 384
ARCTIC_EMBED_DIMENSIONS = 768

# Explicit separation between runtime default and experimental evaluation baselines (C3).
DENSE_MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "runtime_default": {
        "model_id": "BAAI/bge-small-en-v1.5",
        "revision": "main",
        "dimensions": BGE_SMALL_DIMENSIONS,
        "pooling": "cls",
        "normalize_l2": True,
        "query_prefix": "Represent this sentence for searching relevant passages: ",
        "role": "Fast CPU runtime dense encoder when local weights are cached",
    },
    "experimental_baseline": {
        "model_id": "Snowflake/snowflake-arctic-embed-m",
        "revision": "fc74610d",
        "full_revision": "fc74610d18462d218e312aa986ec5c8a75a98152",  # pragma: allowlist secret
        "dimensions": ARCTIC_EMBED_DIMENSIONS,
        "pooling": "cls",
        "normalize_l2": True,
        "query_prefix": QUERY_PREFIX,
        "role": "Pinned D15 controlled benchmark dense baseline (eval_protocol_v2_1)",
    },
    "manifest_recommended": {
        "model_id": EXPECTED_MODEL_ID,
        "revision": EXPECTED_REVISION,
        "dimensions": ARCTIC_EMBED_DIMENSIONS,
        "pooling": "cls",
        "normalize_l2": True,
        "query_prefix": QUERY_PREFIX,
        "role": "Corpus manifest recommendation (Matryoshka-capable successor to v1)",
    },
}

DEFAULT_RRF_K = 60
DEFAULT_CANDIDATE_MULTIPLIER = 4
MIN_DENSE_COSINE = 0.05
NORM_EPSILON = 1e-12
SCORE_ROUND_DECIMALS = 6

METHOD_HYBRID_BM25_DENSE = "hybrid_bm25_dense_rrf"
METHOD_DENSE_NEURAL = "dense_neural"
METHOD_DENSE_UNAVAILABLE = "dense_unavailable"
METHOD_BM25_LEXICAL = "bm25_lexical"


def get_profile_identity(profile_name: str = "experimental_baseline") -> ModelIdentity:
    """Return a canonical frozen ModelIdentity for a named dense encoder profile."""
    if profile_name not in DENSE_MODEL_PROFILES:
        raise ValueError(f"Unknown dense encoder profile: {profile_name!r}")
    profile = DENSE_MODEL_PROFILES[profile_name]
    return ModelIdentity(
        model_id=str(profile["model_id"]),
        revision=str(profile["revision"]),
        embedding_dim=int(profile["dimensions"]),
        pooling=str(profile["pooling"]),
        query_prefix=str(profile["query_prefix"]),
    )


@dataclass(frozen=True)
class ScoredPassage:
    """One retrieved passage with transparent component scores and method label."""

    passage: dict[str, Any]
    score: float
    bm25_score: float
    dense_score: float | None
    method: str


@dataclass(frozen=True)
class RetrievalResult:
    """Result bundle from lexical, dense, or hybrid passage retrieval."""

    hits: list[ScoredPassage]
    method: str
    dense_available: bool
    dense_model: str | None
    corpus_version: str
    dense_revision: str | None = None


class DensePassageEncoder:
    """Genuine neural dense encoder wrapper (never fakes dense embeddings)."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        revision: str | None = None,
        query_prefix: str | None = None,
        encode_fn: Callable[[list[str]], np.ndarray] | None = None,
        local_files_only: bool = True,
        cache_path: Path | None = None,
    ) -> None:
        self.model_name = (
            model_name or os.environ.get(ENV_DENSE_MODEL, "")
        ).strip() or DEFAULT_DENSE_MODEL
        self.revision = (revision or os.environ.get(ENV_DENSE_REVISION, "")).strip() or None
        self.query_prefix = query_prefix or ""
        self._encode_fn = encode_fn
        self._local_files_only = local_files_only
        self._cache_path = cache_path
        self._model: Any = None
        self._init_attempted = encode_fn is not None
        self._available = encode_fn is not None
        self._matrix: np.ndarray | None = None

    @classmethod
    def from_identity(
        cls,
        identity: ModelIdentity,
        *,
        encode_fn: Callable[[list[str]], np.ndarray] | None = None,
        local_files_only: bool = True,
        cache_path: Path | None = None,
    ) -> DensePassageEncoder:
        """Construct an encoder pinned strictly to a ModelIdentity."""
        return cls(
            model_name=identity.model_id,
            revision=identity.revision,
            query_prefix=identity.query_prefix,
            encode_fn=encode_fn,
            local_files_only=local_files_only,
            cache_path=cache_path,
        )

    @property
    def is_available(self) -> bool:
        """True only when a genuine neural encoder is loaded or injected."""
        if not self._init_attempted:
            self._try_load_model()
        return self._available

    def _resolve_local_snapshot_path(self) -> Path | None:
        """Resolve an already-cached local HF snapshot matching model_name + revision prefix."""
        hub_root = Path.home() / ".cache" / "huggingface" / "hub"
        snaps_dir = hub_root / f"models--{self.model_name.replace('/', '--')}" / "snapshots"
        if not snaps_dir.is_dir():
            return None
        candidates = sorted(p for p in snaps_dir.iterdir() if p.is_dir())
        if not candidates:
            return None
        if self.revision:
            for cand in candidates:
                if cand.name == self.revision or cand.name.startswith(self.revision):
                    return cand
        return candidates[0] if not self.revision else None

    def _try_load_model(self) -> None:
        self._init_attempted = True
        env_flag = os.environ.get(ENV_DENSE_ENABLED, "auto").strip().lower()
        if env_flag in {"0", "false", "off", "disabled"}:
            self._available = False
            return
        try:
            from sentence_transformers import SentenceTransformer

            allow_download = env_flag in {"1", "true", "force"}
            local_snap = self._resolve_local_snapshot_path()
            if local_snap is not None and not allow_download:
                self._model = SentenceTransformer(str(local_snap), local_files_only=True)
                self._available = True
                return
            kwargs: dict[str, Any] = {
                "local_files_only": self._local_files_only and not allow_download,
            }
            if self.revision:
                kwargs["revision"] = self.revision
            self._model = SentenceTransformer(self.model_name, **kwargs)
            self._available = True
        except Exception as exc:
            LOGGER.info(
                "Dense neural encoder %s unavailable (%s); lexical-only mode.",
                self.model_name,
                exc,
            )
            self._available = False

    def encode(self, texts: Sequence[str], *, is_query: bool = False) -> np.ndarray | None:
        """Encode ``texts`` into L2-normalized float32 embeddings, or None if unavailable."""
        if not texts or not self.is_available:
            return None
        prefix = self.query_prefix if is_query else ""
        text_list = [f"{prefix}{t or ''}" for t in texts]
        if self._encode_fn is not None:
            vecs = np.asarray(self._encode_fn(text_list), dtype=np.float32)
        elif self._model is not None:
            vecs = np.asarray(
                self._model.encode(text_list, normalize_embeddings=True, show_progress_bar=False),
                dtype=np.float32,
            )
        else:
            return None
        if vecs.ndim == 1:
            vecs = vecs.reshape(1, -1)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.maximum(norms, NORM_EPSILON)
        return (vecs / norms).astype(np.float32, copy=False)

    def build_matrix(self, passages: Sequence[dict[str, Any]]) -> np.ndarray | None:
        """Build or load cached normalized dense passage matrix."""
        if not passages or not self.is_available:
            return None
        if self._matrix is not None and self._matrix.shape[0] == len(passages):
            return self._matrix
        if self._cache_path and self._cache_path.is_file():
            meta_path = self._cache_path.with_suffix(".meta.json")
            try:
                meta = (
                    json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
                )
                loaded = np.load(self._cache_path)
                meta_ok = (
                    meta.get("model_name") == self.model_name
                    and meta.get("revision") == self.revision
                    and meta.get("num_passages") == len(passages)
                )
                if meta_ok and loaded.ndim == 2 and loaded.shape[0] == len(passages):
                    self._matrix = loaded.astype(np.float32, copy=False)
                    return self._matrix
            except (OSError, ValueError):
                LOGGER.warning("Ignoring corrupt or mismatched dense cache at %s", self._cache_path)
        texts = [str(p.get("text") or p.get("text_passage") or "") for p in passages]
        mat = self.encode(texts, is_query=False)
        if mat is not None:
            self._matrix = mat
            if self._cache_path:
                try:
                    self._cache_path.parent.mkdir(parents=True, exist_ok=True)
                    np.save(self._cache_path, mat)
                    meta_path = self._cache_path.with_suffix(".meta.json")
                    meta_path.write_text(
                        json.dumps(
                            {
                                "model_name": self.model_name,
                                "revision": self.revision,
                                "num_passages": len(passages),
                                "embedding_dim": int(mat.shape[1]),
                            }
                        ),
                        encoding="utf-8",
                    )
                except OSError:
                    LOGGER.warning("Could not persist dense cache to %s", self._cache_path)
        return mat


class HybridPassageRetriever:
    """Graph-independent BM25 + genuine neural dense RRF passage retriever."""

    def __init__(
        self,
        passages: Sequence[dict[str, Any]],
        *,
        corpus_version: str = "unknown",
        dense_encoder: DensePassageEncoder | None = None,
        enable_dense: bool | None = None,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> None:
        self.passages = list(passages)
        self.corpus_version = corpus_version
        self.rrf_k = rrf_k
        self.bm25 = BM25PassageIndex(self.passages)
        if enable_dense is False:
            self.dense_encoder: DensePassageEncoder | None = None
        elif dense_encoder is not None:
            self.dense_encoder = dense_encoder
        else:
            env_flag = os.environ.get(ENV_DENSE_ENABLED, "auto").strip().lower()
            if env_flag in {"0", "false", "off", "disabled"}:
                self.dense_encoder = None
            else:
                self.dense_encoder = DensePassageEncoder()
        self._dense_matrix: np.ndarray | None = None

    @property
    def dense_available(self) -> bool:
        """True only when a genuine neural dense encoder is active."""
        return bool(self.dense_encoder and self.dense_encoder.is_available)

    def _ensure_dense_matrix(self) -> np.ndarray | None:
        if not self.dense_available or self.dense_encoder is None:
            return None
        if self._dense_matrix is None:
            self._dense_matrix = self.dense_encoder.build_matrix(self.passages)
        return self._dense_matrix

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = DEFAULT_TOP_K,
        allowed_indices: set[int] | None = None,
        mode: str = "hybrid",
    ) -> RetrievalResult:
        """Retrieve and rerank passages using honest lexical, dense, or hybrid RRF."""
        active_model = (
            self.dense_encoder.model_name if self.dense_available and self.dense_encoder else None
        )
        active_rev = (
            self.dense_encoder.revision if self.dense_available and self.dense_encoder else None
        )
        if not query or not query.strip() or not self.passages or top_k <= 0:
            return RetrievalResult(
                hits=[],
                method=METHOD_BM25_LEXICAL,
                dense_available=self.dense_available,
                dense_model=active_model,
                corpus_version=self.corpus_version,
                dense_revision=active_rev,
            )

        cand_limit = max(top_k * DEFAULT_CANDIDATE_MULTIPLIER, top_k)
        bigrams = query_bigrams(query)
        use_dense = mode in {"hybrid", "dense"} and self.dense_available
        if mode == "dense" and not use_dense:
            return RetrievalResult(
                hits=[],
                method=METHOD_DENSE_UNAVAILABLE,
                dense_available=False,
                dense_model=None,
                corpus_version=self.corpus_version,
                dense_revision=None,
            )
        bm25_ranked = (
            self.bm25.score_candidates(query, allowed_indices=allowed_indices, top_k=cand_limit)
            if mode in {"hybrid", "bm25"}
            else []
        )
        bm25_map = dict(bm25_ranked)

        dense_ranked: list[tuple[int, float]] = []
        dense_map: dict[int, float] = {}
        if use_dense and self.dense_encoder is not None:
            mat = self._ensure_dense_matrix()
            q_vec = self.dense_encoder.encode([query], is_query=True)
            if mat is not None and q_vec is not None:
                sims = (mat @ q_vec[0]).astype(np.float32)
                if allowed_indices is not None:
                    cand_idxs = sorted(allowed_indices)
                    pairs = [
                        (idx, float(sims[idx]))
                        for idx in cand_idxs
                        if float(sims[idx]) >= MIN_DENSE_COSINE
                    ]
                else:
                    pairs = [
                        (int(idx), float(sims[idx]))
                        for idx in np.argsort(-sims)[:cand_limit]
                        if float(sims[idx]) >= MIN_DENSE_COSINE
                    ]
                pairs.sort(key=lambda item: (-item[1], item[0]))
                dense_ranked = pairs[:cand_limit]
                dense_map = dict(dense_ranked)

        if mode == "dense" and not dense_ranked:
            return RetrievalResult(
                hits=[],
                method=METHOD_DENSE_NEURAL if use_dense else METHOD_BM25_LEXICAL,
                dense_available=use_dense,
                dense_model=active_model if use_dense else None,
                corpus_version=self.corpus_version,
                dense_revision=active_rev if use_dense else None,
            )

        if dense_ranked and bm25_ranked:
            method = METHOD_HYBRID_BM25_DENSE
            fused: dict[int, float] = {}
            for rank, (idx, _sc) in enumerate(bm25_ranked, start=1):
                fused[idx] = fused.get(idx, 0.0) + 1.0 / (self.rrf_k + rank)
            for rank, (idx, _sc) in enumerate(dense_ranked, start=1):
                fused[idx] = fused.get(idx, 0.0) + 1.0 / (self.rrf_k + rank)
            scored_indices = [
                (idx, sc * _structural_quality_multiplier(self.passages[idx], bigrams))
                for idx, sc in fused.items()
            ]
        elif dense_ranked:
            method = METHOD_DENSE_NEURAL
            scored_indices = [
                (idx, sc * _structural_quality_multiplier(self.passages[idx], bigrams))
                for idx, sc in dense_ranked
            ]
        else:
            method = METHOD_BM25_LEXICAL
            scored_indices = [
                (idx, sc * _structural_quality_multiplier(self.passages[idx], bigrams))
                for idx, sc in bm25_ranked
            ]

        scored_indices.sort(key=lambda item: (-item[1], item[0]))
        hits = [
            ScoredPassage(
                passage=self.passages[idx],
                score=round(final_score, SCORE_ROUND_DECIMALS),
                bm25_score=round(bm25_map.get(idx, 0.0), SCORE_ROUND_DECIMALS),
                dense_score=(
                    round(dense_map[idx], SCORE_ROUND_DECIMALS) if idx in dense_map else None
                ),
                method=method,
            )
            for idx, final_score in scored_indices[:top_k]
        ]
        return RetrievalResult(
            hits=hits,
            method=method,
            dense_available=bool(dense_ranked),
            dense_model=active_model if dense_ranked else None,
            corpus_version=self.corpus_version,
            dense_revision=active_rev if dense_ranked else None,
        )


__all__ = [
    "DEFAULT_BM25_B",
    "DEFAULT_BM25_K1",
    "DEFAULT_CANDIDATE_MULTIPLIER",
    "DEFAULT_DENSE_MODEL",
    "DEFAULT_RRF_K",
    "DEFAULT_TOP_K",
    "DENSE_MODEL_PROFILES",
    "ENV_DENSE_ENABLED",
    "ENV_DENSE_MODEL",
    "ENV_DENSE_REVISION",
    "EXPLANATORY_CHUNK_BOOST",
    "INTRO_FLUFF_PENALTY",
    "METHOD_BM25_LEXICAL",
    "METHOD_DENSE_NEURAL",
    "METHOD_HYBRID_BM25_DENSE",
    "MIN_BM25_SCORE",
    "MIN_DENSE_COSINE",
    "MIN_TOKEN_LEN",
    "NON_BODY_PENALTY",
    "NORM_EPSILON",
    "PHRASE_MATCH_BOOST",
    "BM25PassageIndex",
    "DensePassageEncoder",
    "HybridPassageRetriever",
    "RetrievalResult",
    "ScoredPassage",
    "_structural_quality_multiplier",
    "get_profile_identity",
    "query_bigrams",
    "tokenize_retrieval",
]
