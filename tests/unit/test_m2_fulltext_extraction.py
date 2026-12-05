"""M2 unit tests for grounded OA full-text extraction, reproducibility, rights, and guard."""

from __future__ import annotations

import pytest

from archipelago.scholarly.acquisition.artifact_fetcher import (
    ArtifactFetcher,
    _default_storage_root,
)
from archipelago.scholarly.acquisition.pdf_parser import PDFParser, parser_available
from archipelago.scholarly.acquisition.rights_resolver import RightsResolver
from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.extraction.semantic_guard import field_role_supported
from archipelago.scholarly.intelligence.extraction import extract_evidence
from archipelago.scholarly.intelligence.search_enrichment import maybe_enrich_fulltext


@pytest.mark.unit
def test_fulltext_extraction_reproducibility_rights_and_semantic_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rights = RightsResolver()
    assert (
        rights.resolve_access(True, "cc-by-4.0", "https://example.org/a.pdf")["can_fetch_fulltext"]
        is True
    )
    assert (
        rights.resolve_access(False, "cc-by-4.0", "https://example.org/a.pdf")["can_fetch_fulltext"]
        is False
    )

    monkeypatch.setenv("VERCEL", "1")
    assert str(_default_storage_root()).startswith("/tmp/")
    assert ArtifactFetcher(max_size_mb=5).fetch_pdf_bytes("http://127.0.0.1/a.pdf") is None

    if not parser_available():
        doc, err = PDFParser().safe_parse_pdf_bytes(b"%PDF-1.4", "abc")
        assert doc is None and err == FieldStatus.SOURCE_UNAVAILABLE.value

    parsed_doc = {
        "artifact_sha256": "deadbeef" * 8,
        "sections": {
            "introduction": [
                {
                    "page": 1,
                    "text": (
                        "Our objective is to reduce latency on edge devices. "
                        "We hypothesize that structured pruning improves throughput."
                    ),
                }
            ],
            "methods": [
                {
                    "page": 2,
                    "text": (
                        "We propose a Transformer encoder-decoder architecture using "
                        "gradient optimization and theorem proof bounds."
                    ),
                }
            ],
            "experiments": [
                {
                    "page": 3,
                    "text": (
                        "Evaluated on 50000 samples from Cora benchmark against BERT baseline; "
                        "ablation study achieves accuracy of 92.5% with p < 0.01 on 8 A100 GPUs "
                        "for 7B parameters trained for 12 hours at 4.2 ms latency."
                    ),
                }
            ],
            "reproducibility": [
                {
                    "page": 4,
                    "text": (
                        "Code at https://github.com/org/repo and dataset at "
                        "https://zenodo.org/records/123 (DOI 10.5281/zenodo.123456), weights at "
                        "https://huggingface.co/org/model, Dockerfile with learning rate 1e-4 "
                        "and seed = 42 under MIT License."
                    ),
                }
            ],
            "funding": [
                {
                    "page": 5,
                    "text": "Funded by NSF Grant ABC-12345. Authors declare no competing interests.",
                }
            ],
            "limitations": [
                {
                    "page": 6,
                    "text": (
                        "A key limitation is failure cases on noisy inputs; "
                        "future work will explore continual adaptation."
                    ),
                }
            ],
        },
    }
    res = extract_evidence(
        "Edge Pruning",
        "Structured pruning for edge devices.",
        source_url="https://example.org/paper",
        parsed_doc=parsed_doc,
        source_metadata={"independent_verifications": [{"value": "accuracy of 92.5%"}]},
    )
    sci = res["scientific_metadata"]
    assert sci["objectives"] and sci["hypotheses"] and sci["model_architecture"]
    assert sci["statistical_significance"] and sci["compute_hardware"] and sci["parameter_count"]
    assert sci["limitations"] and sci["future_directions"]
    repro = res["reproducibility_integrity"]
    assert repro["code_repo_urls"] == ["https://github.com/org/repo"]
    assert repro["dataset_doi"] == ["10.5281/zenodo.123456"]
    assert repro["coi_declaration"] and repro["artifact_licenses"] == ["MIT License"]
    num_claims = [c for c in res["claims"] if c["claim_type"] == "NUMERICAL_RESULT"]
    assert num_claims and num_claims[0]["epistemic_status"] == "independently_verified"
    assert all(
        c["epistemic_status"] == "reported_claim"
        for c in res["claims"]
        if c["claim_type"] != "NUMERICAL_RESULT"
    )

    row = {
        "title": "Test",
        "abstract": "We train ResNet on ImageNet.",
        "is_open_access": True,
        "license": "cc-by-4.0",
        "pdf_url": "https://arxiv.org/pdf/2401.00001.pdf",
        "source": "arxiv",
    }
    monkeypatch.setattr(
        "archipelago.scholarly.intelligence.search_enrichment.parser_available", lambda: False
    )
    stats = maybe_enrich_fulltext([row], enable_fulltext=True, retrieved_at="2026-01-01T00:00:00Z")
    assert stats["unavailable"] == 1
    assert (
        row["field_statuses"]["full_text_availability"]["status"]
        == FieldStatus.SOURCE_UNAVAILABLE.value
    )

    assert (
        field_role_supported(
            "methodology",
            "contributions",
            " is a novel method",
            "We propose x which is a novel method.",
        )
        is False
    )
    assert (
        field_role_supported(
            "experiments", "datasets", "we\tbenchmark", "In experiments we\tbenchmark on datasets."
        )
        is False
    )
    assert (
        field_role_supported(
            "experiments", "datasets", "BERT ", "We evaluate BERT models on dataset benchmarks."
        )
        is False
    )
