"""Pinned dense encoder model profiles and runtime ModelIdentity resolution."""

from __future__ import annotations

from typing import Any

from archipelago.inference.dense_encoder import (
    EXPECTED_MODEL_ID,
    EXPECTED_REVISION,
    QUERY_PREFIX,
    ModelIdentity,
)

DEFAULT_DENSE_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_DIMENSIONS = 384
ARCTIC_EMBED_DIMENSIONS = 768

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


def get_profile_identity(
    profile_name: str = "experimental_baseline",
    *,
    device: str | None = None,
) -> ModelIdentity:
    """Return a canonical frozen ModelIdentity for a named dense encoder profile."""
    if profile_name not in DENSE_MODEL_PROFILES:
        raise ValueError(f"Unknown dense encoder profile: {profile_name!r}")
    profile = DENSE_MODEL_PROFILES[profile_name]
    resolved_device = device
    if resolved_device is None:
        try:
            import torch

            resolved_device = "cuda:0" if torch.cuda.is_available() else "cpu"
        except Exception:
            resolved_device = "cpu"
    return ModelIdentity(
        model_id=str(profile["model_id"]),
        revision=str(profile["revision"]),
        embedding_dim=int(profile["dimensions"]),
        pooling=str(profile["pooling"]),
        query_prefix=str(profile["query_prefix"]),
        device=resolved_device,
    )
