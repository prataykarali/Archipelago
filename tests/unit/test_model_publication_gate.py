"""Unit tests for the structured publication gate.

The point of these tests is that the gate is *structural*. A bundle that merely
contains the word "APPROVED" in prose must still fail if the underlying evidence
is missing — that is the whole reason the gate does not do substring matching.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from archipelago.inference.model_publication_gate import (
    MINIMUM_EVALUATION_RECORDS,
    MINIMUM_REVIEWED_RECORDS,
    load_and_verify,
    verify_publication_bundle,
)

pytestmark = pytest.mark.unit

GOOD_HASH = "a" * 64


def _records(count: int) -> list[dict[str, Any]]:
    return [
        {
            "config_id": "CFG-BASELINE",
            "passage_id": f"pass_{index:02d}",
            "raw_output": "{}",
            "raw_json_parse_ok": True,
            "truncated": False,
        }
        for index in range(count)
    ]


def _reviewed(count: int) -> list[dict[str, Any]]:
    return [
        {
            "config_id": "CFG-BASELINE",
            "passage_id": f"pass_{index:02d}",
            "definition_faithful": True,
            "relationships_supported": True,
            "no_fabricated_provenance": True,
        }
        for index in range(count)
    ]


def _valid_bundle() -> dict[str, Any]:
    return {
        "bundle_version": "1",
        "selection": {
            "selected_config_id": "CFG-ADAPTER-001",
            "decision_utc": "2026-12-01T00:00:00+00:00",
            "approved_by": "author",
        },
        "evaluation": {
            "run_id": "run_001",
            "passages_evaluated": 12,
            "configurations_compared": ["CFG-BASELINE", "CFG-ADAPTER-001"],
            "records": _records(MINIMUM_EVALUATION_RECORDS),
        },
        "semantic_review": {
            "reviewer_id": "author",
            "reviewed_at_utc": "2026-12-02T00:00:00+00:00",
            "outcome": "supported",
            "reviewed_records": _reviewed(MINIMUM_REVIEWED_RECORDS),
        },
        "rights": {
            "license": "Apache-2.0",
            "redistribution_permitted": True,
            "training_lineage": "Qwen2.5-0.5B-Instruct @ 7ae5576, synthetic dev corpus",
            "documented": True,
        },
        "artifacts": [{"name": "adapter_model.safetensors", "sha256": GOOD_HASH, "bytes": 2187800}],
    }


def test_complete_bundle_passes() -> None:
    result = verify_publication_bundle(_valid_bundle())
    assert result.ok is True, result.summary()
    assert result.failures == ()


def test_missing_sections_fail_immediately() -> None:
    result = verify_publication_bundle({"bundle_version": "1"})
    assert result.ok is False
    assert any("missing required section" in failure for failure in result.failures)


def test_prose_approval_does_not_substitute_for_evidence() -> None:
    """The anti-requirement: words in a document are not a safeguard."""
    bundle = _valid_bundle()
    bundle["selection"]["note"] = "APPROVED for publication - all gates satisfied"
    bundle["semantic_review"]["reviewed_records"] = []
    result = verify_publication_bundle(bundle)
    assert result.ok is False
    assert any("human semantic review" in failure for failure in result.failures)


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda b: b["selection"].update(selected_config_id="CFG-GHOST"), "does not appear"),
        (lambda b: b["rights"].update(license="UNKNOWN"), "concrete licence"),
        (lambda b: b["rights"].update(redistribution_permitted=False), "redistribution"),
        (lambda b: b["rights"].update(training_lineage="UNKNOWN"), "lineage is unknown"),
        (lambda b: b["semantic_review"].update(outcome="pending"), "not 'supported'"),
        (lambda b: b["artifacts"][0].update(sha256="deadbeef"), "valid SHA-256"),
        (lambda b: b["artifacts"][0].update(bytes=0), "positive byte size"),
        (lambda b: b["evaluation"]["records"][0].pop("raw_json_parse_ok"), "raw_json_parse_ok"),
        (
            lambda b: b["evaluation"].update(configurations_compared=["CFG-BASELINE"]),
            "configurations",
        ),
    ],
)
def test_each_requirement_is_enforced(mutate, expected: str) -> None:
    bundle = _valid_bundle()
    mutate(bundle)
    result = verify_publication_bundle(bundle)
    assert result.ok is False
    assert any(expected in failure for failure in result.failures), result.summary()


def test_artifact_hash_is_verified_against_disk(tmp_path: Path) -> None:
    payload = b"adapter weights"
    artifact = tmp_path / "adapter_model.safetensors"
    artifact.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()

    bundle = _valid_bundle()
    bundle["artifacts"] = [
        {
            "name": "adapter_model.safetensors",
            "sha256": digest,
            "bytes": len(payload),
            "local_path": "adapter_model.safetensors",
        }
    ]
    good = verify_publication_bundle(bundle, base_dir=tmp_path)
    assert good.ok is True, good.summary()

    bundle["artifacts"][0]["sha256"] = "b" * 64
    bad = verify_publication_bundle(bundle, base_dir=tmp_path)
    assert bad.ok is False
    assert any("does not match the file on disk" in failure for failure in bad.failures)


def test_missing_local_path_fails_when_base_dir_given(tmp_path: Path) -> None:
    bundle = _valid_bundle()
    bundle["artifacts"][0]["local_path"] = "absent.bin"
    result = verify_publication_bundle(bundle, base_dir=tmp_path)
    assert result.ok is False
    assert any("does not exist" in failure for failure in result.failures)


def test_load_and_verify_handles_missing_and_malformed_files(tmp_path: Path) -> None:
    missing = load_and_verify(tmp_path / "nope.json")
    assert missing.ok is False

    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert load_and_verify(broken).ok is False

    good = tmp_path / "good.json"
    good.write_text(json.dumps(_valid_bundle()))
    assert load_and_verify(good).ok is True
