"""Unit tests for dense encoder identity discipline and index ranking.

These run without loading the model: identity resolution reads only the HF cache,
and ranking is exercised through an injected stub encoder. Nothing here proves
embedding quality — that is what the executed probe reports.
"""

from __future__ import annotations

import pytest

from archipelago.inference.dense_encoder import (
    EXPECTED_MODEL_ID,
    EXPECTED_REVISION,
    ArcticDenseEncoder,
    DenseIndex,
    ModelIdentity,
    ModelIdentityMismatch,
    build_identity_from_cache,
    require_expected_identity,
    resolve_cached_identity,
)

pytestmark = pytest.mark.unit


def _identity(model_id: str = "stub/model", revision: str = "abc123") -> ModelIdentity:
    return ModelIdentity(model_id=model_id, revision=revision, embedding_dim=4, pooling="cls")


class _StubEncoder(ArcticDenseEncoder):
    """Encoder that returns fixed vectors, so ranking logic can be tested offline."""

    def __init__(self) -> None:
        super().__init__(_identity())

    def encode_documents(self, texts):  # type: ignore[override]
        import torch

        return torch.tensor([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]][: len(texts)])

    def encode_queries(self, texts):  # type: ignore[override]
        import torch

        return torch.tensor([[1.0, 0.0, 0.0, 0.0]])


def test_expected_identity_is_rejected_when_model_differs() -> None:
    with pytest.raises(ModelIdentityMismatch, match="different model identity"):
        require_expected_identity(_identity(model_id="Snowflake/snowflake-arctic-embed-m"))


def test_expected_identity_is_accepted_for_the_brief_spec() -> None:
    require_expected_identity(_identity(EXPECTED_MODEL_ID, EXPECTED_REVISION))


def test_cached_identity_report_flags_the_missing_v15_model() -> None:
    """The brief's model is not cached; this must be visible, not assumed."""
    report = resolve_cached_identity(EXPECTED_MODEL_ID)
    assert report.matches_expected_revision is False
    assert "MISMATCH" in report.summary


def test_cached_identity_reports_real_config_dimensions() -> None:
    report = resolve_cached_identity("Snowflake/snowflake-arctic-embed-m")
    if not report.snapshots:
        pytest.skip("cached model not present on this machine")
    assert report.config_dim == 768
    assert report.config_max_positions == 512
    identity = build_identity_from_cache("Snowflake/snowflake-arctic-embed-m", report.snapshots[0])
    assert identity.embedding_dim == 768
    assert identity.pooling == "cls"


def test_dense_index_ranks_by_cosine_similarity() -> None:
    index = DenseIndex(_StubEncoder())
    index.build(["doc_a", "doc_b"], ["text a", "text b"])
    result = index.search("query", top_k=2)
    assert [passage_id for passage_id, _ in result.ranked] == ["doc_a", "doc_b"]
    assert result.ranked[0][1] > result.ranked[1][1]
    assert result.embedding_dim == 4


def test_dense_index_search_before_build_raises() -> None:
    index = DenseIndex(_StubEncoder())
    with pytest.raises(RuntimeError, match="before build"):
        index.search("query", top_k=1)
