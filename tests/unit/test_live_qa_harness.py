"""Offline unit tests for Keploy contract evaluation and Shannon probe checks."""

from __future__ import annotations

import pytest

from scripts.qa.keploy_api_replay import evaluate_contract
from scripts.qa.shannon_live_probe import (
    EVIL_ORIGIN,
    evaluate_auth_status,
    evaluate_cors_headers,
)


@pytest.mark.unit
def test_evaluate_contract_passes_matching_json() -> None:
    """Contract evaluator accepts exact status, content-type, schema, and latency."""
    contract = {
        "id": "epoch_ok",
        "expected_status": 200,
        "content_type_contains": "application/json",
        "json_equals": {"corpus_epoch_id": 3, "source_count": 235},
        "json_len_equals": {"items": 2},
        "json_non_empty": ["meta.label"],
        "max_latency_ms": 5000,
    }
    failures = evaluate_contract(
        contract,
        status_code=200,
        content_type="application/json; charset=utf-8",
        body_text='{"corpus_epoch_id":3}',
        json_payload={
            "corpus_epoch_id": 3,
            "source_count": 235,
            "items": ["a", "b"],
            "meta": {"label": "VERIFIED"},
        },
        latency_ms=120.0,
    )
    assert failures == []


@pytest.mark.unit
def test_evaluate_contract_detects_mismatches() -> None:
    """Contract evaluator flags status, field value, length, and latency violations."""
    contract = {
        "id": "epoch_fail",
        "expected_status": 200,
        "content_type_contains": "application/json",
        "json_equals": {"corpus_epoch_id": 3},
        "json_len_equals": {"items": 23},
        "json_non_empty": ["missing_key"],
        "max_latency_ms": 100,
    }
    failures = evaluate_contract(
        contract,
        status_code=500,
        content_type="text/html",
        body_text="error",
        json_payload={"corpus_epoch_id": 4, "items": ["only-one"]},
        latency_ms=250.0,
    )
    assert len(failures) == 6


@pytest.mark.unit
def test_evaluate_auth_status_enforces_401_or_403() -> None:
    """Private routes pass only when unauthenticated callers receive 401 or 403."""
    assert evaluate_auth_status("/api/ingest", 401)["passed"] is True
    assert evaluate_auth_status("/api/ingest", 403)["passed"] is True
    assert evaluate_auth_status("/api/ingest", 200)["passed"] is False


@pytest.mark.unit
def test_evaluate_cors_blocks_credentialed_evil_origin() -> None:
    """CORS check fails if untrusted origin is reflected with credentials enabled."""
    assert evaluate_cors_headers(EVIL_ORIGIN, "true")["passed"] is False
    assert evaluate_cors_headers(EVIL_ORIGIN, "false")["passed"] is True
    assert evaluate_cors_headers("", "")["passed"] is True
