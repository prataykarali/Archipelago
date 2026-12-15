"""Configuration loader and three-model invariant enforcement for v1.1.2 slice."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config.yaml"
DEFAULT_THRESHOLD_MIN = 0.0
DEFAULT_THRESHOLD_MAX = 1.0


class ThreeModelContractError(ValueError):
    """Raised when Model A, B, and C violate role separation."""


def load_slice_env() -> None:
    """Load environment keys from worktree or sibling primary repo .env without overwriting."""
    candidates = [
        REPO_ROOT / ".env",
        REPO_ROOT / ".env.local",
        Path("/home/pratay-karali/Desktop/archipelago/.env"),
        Path("/home/pratay-karali/Desktop/archipelago/.env.local"),
    ]
    for env_path in candidates:
        if env_path.is_file():
            load_dotenv(env_path, override=False)


@dataclass(frozen=True)
class SliceConfig:
    """Immutable configuration matching the frozen v1.1.2 vertical slice contract."""

    snapshot_id: str
    edge_confidence_threshold: float
    claim_support_threshold: float
    retrieval_top_k_dense: int
    rerank_keep_top: int
    graph_traversal_max_depth: int
    filter_sigma_threshold: float
    fusion: str
    rrf_k: int
    revision_rounds_max: int
    llm_temperature: float
    model_a: str
    model_a_provider: str
    model_a_gliner: str
    model_a_gliner_revision: str
    model_b: str
    model_b_revision: str
    model_b_config: dict[str, Any]
    model_c: str
    model_c_provider: str
    embedding_model: str
    embedding_revision: str
    reranker_model: str
    reranker_revision: str
    entity_resolution_cosine_threshold: float
    entity_resolution_borderline_threshold: float
    raw_dir: Path
    artifacts_dir: Path
    kuzu_db: Path
    faiss_index: Path
    prompt_cache_dir: Path
    sources_manifest: Path
    queries_file: Path

    def validate(self) -> None:
        """Assert hard invariants from the v1.1.2 Model Contract and Config."""
        if not self.model_b or not self.model_a or not self.model_c:
            raise ThreeModelContractError("model_a, model_b, and model_c must all be non-empty.")
        if self.model_b == self.model_a:
            raise ThreeModelContractError(
                f"Model B ({self.model_b}) must differ from Model A ({self.model_a})."
            )
        if self.model_b == self.model_c:
            raise ThreeModelContractError(
                f"Model B ({self.model_b}) must differ from Model C ({self.model_c})."
            )
        if self.model_a == self.model_c:
            raise ThreeModelContractError(
                f"Model A ({self.model_a}) must differ from Model C ({self.model_c})."
            )
        for name, val in (
            ("edge_confidence_threshold", self.edge_confidence_threshold),
            ("claim_support_threshold", self.claim_support_threshold),
            ("filter_sigma_threshold", self.filter_sigma_threshold),
        ):
            if not (DEFAULT_THRESHOLD_MIN <= val <= DEFAULT_THRESHOLD_MAX):
                raise ValueError(f"{name} must be in [0, 1], got {val}")

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-serializable summary for trace and experiment dumps."""
        return {
            "snapshot_id": self.snapshot_id,
            "edge_confidence_threshold": self.edge_confidence_threshold,
            "claim_support_threshold": self.claim_support_threshold,
            "retrieval_top_k_dense": self.retrieval_top_k_dense,
            "rerank_keep_top": self.rerank_keep_top,
            "graph_traversal_max_depth": self.graph_traversal_max_depth,
            "filter_sigma_threshold": self.filter_sigma_threshold,
            "fusion": self.fusion,
            "rrf_k": self.rrf_k,
            "revision_rounds_max": self.revision_rounds_max,
            "llm_temperature": self.llm_temperature,
            "model_a": self.model_a,
            "model_a_gliner": self.model_a_gliner,
            "model_b": self.model_b,
            "model_b_revision": self.model_b_revision,
            "model_c": self.model_c,
            "embedding_model": self.embedding_model,
            "embedding_revision": self.embedding_revision,
            "reranker_model": self.reranker_model,
            "reranker_revision": self.reranker_revision,
        }


def _resolve(root: Path, rel_or_abs: str) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else (root / p)


def load_slice_config(config_path: Path | None = None, repo_root: Path | None = None) -> SliceConfig:
    """Load, validate, and return the frozen v1.1.2 slice configuration."""
    load_slice_env()
    root = repo_root or REPO_ROOT
    cfg_file = config_path or (root / "config.yaml")
    raw: dict[str, Any] = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}
    paths = raw.get("paths") or {}

    cfg = SliceConfig(
        snapshot_id=str(raw["snapshot_id"]),
        edge_confidence_threshold=float(raw["edge_confidence_threshold"]),
        claim_support_threshold=float(raw["claim_support_threshold"]),
        retrieval_top_k_dense=int(raw["retrieval_top_k_dense"]),
        rerank_keep_top=int(raw["rerank_keep_top"]),
        graph_traversal_max_depth=int(raw["graph_traversal_max_depth"]),
        filter_sigma_threshold=float(raw["filter_sigma_threshold"]),
        fusion=str(raw["fusion"]),
        rrf_k=int(raw["rrf_k"]),
        revision_rounds_max=int(raw["revision_rounds_max"]),
        llm_temperature=float(raw["llm_temperature"]),
        model_a=str(raw["model_a"]),
        model_a_provider=str(raw["model_a_provider"]),
        model_a_gliner=str(raw["model_a_gliner"]),
        model_a_gliner_revision=str(raw["model_a_gliner_revision"]),
        model_b=str(raw["model_b"]),
        model_b_revision=str(raw["model_b_revision"]),
        model_b_config=dict(raw.get("model_b_config") or {}),
        model_c=str(raw["model_c"]),
        model_c_provider=str(raw["model_c_provider"]),
        embedding_model=str(raw["embedding_model"]),
        embedding_revision=str(raw["embedding_revision"]),
        reranker_model=str(raw["reranker_model"]),
        reranker_revision=str(raw["reranker_revision"]),
        entity_resolution_cosine_threshold=float(raw["entity_resolution_cosine_threshold"]),
        entity_resolution_borderline_threshold=float(raw["entity_resolution_borderline_threshold"]),
        raw_dir=_resolve(root, str(paths["raw_dir"])),
        artifacts_dir=_resolve(root, str(paths["artifacts_dir"])),
        kuzu_db=_resolve(root, str(paths["kuzu_db"])),
        faiss_index=_resolve(root, str(paths["faiss_index"])),
        prompt_cache_dir=_resolve(root, str(paths["prompt_cache_dir"])),
        sources_manifest=_resolve(root, str(paths["sources_manifest"])),
        queries_file=_resolve(root, str(paths["queries_file"])),
    )
    cfg.validate()
    return cfg
