"""Unit tests for the unified 13-status provenance contract and OKF alignment."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

_HOST_DIR = Path(__file__).resolve().parents[2] / "host_inference"
if str(_HOST_DIR) not in sys.path:
    sys.path.append(str(_HOST_DIR))

from hostapp.research_contract import (  # type: ignore[import-not-found]  # noqa: E402
    expand_contract as host_expand_contract,
)
from hostapp.research_okf import (  # type: ignore[import-not-found]  # noqa: E402
    build_paper_okf as host_build_paper_okf,
)

from archipelago.scholarly.contracts import (  # noqa: E402
    PROVENANCE_KEYS,
    ZERO_ALLOWED_STATUSES,
    FeatureObservation,
    FieldObservationRecord,
    FieldProvenance,
    FieldStatus,
    StatusEnum,
    build_field_observation,
    is_missing_placeholder,
    normalize_legacy_status,
    sanitize_field_value,
)
from archipelago.scholarly.contracts.okf_v2_fields import (  # noqa: E402
    OKF_SEMANTIC_RELATIONS,
    PROVENANCE_POINTER_FIELDS,
)
from archipelago.scholarly.contracts.research_contract import expand_contract  # noqa: E402
from archipelago.scholarly.extraction.structured_okf import build_paper_okf  # noqa: E402
from okf.config import VALID_RELATIONS  # noqa: E402

pytestmark = pytest.mark.unit

EXPECTED_STATUS_VALUES = frozenset(
    {
        "VERIFIED",
        "DERIVED",
        "PARTIAL_COVERAGE",
        "ENRICHMENT_PENDING",
        "NOT_REPORTED",
        "NOT_APPLICABLE",
        "SOURCE_UNAVAILABLE",
        "PROVIDER_UNSUPPORTED",
        "LICENSE_RESTRICTED",
        "RATE_LIMITED",
        "FETCH_FAILED",
        "IDENTITY_AMBIGUOUS",
        "CONFLICTING_SOURCES",
    }
)
EXPECTED_PROVENANCE_KEYS = (
    "provider",
    "source_id",
    "source_url",
    "retrieval_timestamp",
    "reporting_year",
    "method",
    "formula_name",
    "formula_version",
    "formula_inputs",
    "inventory_size",
    "expected_size",
    "coverage",
    "completeness_status",
    "time_window",
)
EXPECTED_OKF_RELATIONS = frozenset(
    {"contrasts_with", "uses", "extends", "evaluated_by", "variant_of", "part_of"}
)
EXPECTED_STATUS_COUNT = 13
EXPECTED_PROVENANCE_COUNT = 14
EXPECTED_INVENTORY_SIZE = 10
EXPECTED_SIZE_TOTAL = 20
EXPECTED_YEAR = 2025
EXPECTED_COVERAGE = 0.5
EXPECTED_INSTITUTION_COUNT = 2
EXPECTED_DERIVED_VALUE = 5.2
RECORD_KEY_LEN = 64


def test_field_status_has_exact_13_canonical_values() -> None:
    values = {member.value for member in FieldStatus}
    assert len(FieldStatus) == EXPECTED_STATUS_COUNT
    assert values == EXPECTED_STATUS_VALUES


@pytest.mark.parametrize("status", list(FieldStatus))
def test_zero_preserved_only_for_verified_and_derived(status: FieldStatus) -> None:
    int_result = sanitize_field_value(0, status)
    float_result = sanitize_field_value(0.0, status)
    if status in ZERO_ALLOWED_STATUSES:
        assert int_result == 0
        assert float_result == 0.0
    else:
        assert int_result is None
        assert float_result is None


@pytest.mark.parametrize(
    "placeholder",
    [
        None,
        "",
        "  ",
        "-",
        "—",
        "--",
        "N/A",
        "na",
        "unknown",
        "Not Reported",
        "PROVIDER_FIELD_ABSENT",
        [],
        {},
    ],
)
def test_missing_placeholders_rejected_across_all_statuses(placeholder: object) -> None:
    assert is_missing_placeholder(placeholder) is True
    for status in FieldStatus:
        assert sanitize_field_value(placeholder, status) is None


def test_field_provenance_and_observation_record_include_14_keys() -> None:
    assert len(PROVENANCE_KEYS) == EXPECTED_PROVENANCE_COUNT
    assert PROVENANCE_KEYS == EXPECTED_PROVENANCE_KEYS
    assert PROVENANCE_POINTER_FIELDS == EXPECTED_PROVENANCE_KEYS

    obs = build_field_observation(
        0,
        FieldStatus.DERIVED,
        provider="openalex",
        source_id="https://openalex.org/A1",
        source_url="https://openalex.org/A1",
        retrieval_timestamp="2026-12-05T00:00:00Z",
        reporting_year=EXPECTED_YEAR,
        method="deterministic",
        formula_name="h_index",
        formula_version="1.0.0",
        formula_inputs={"works": 10},
        inventory_size=EXPECTED_INVENTORY_SIZE,
        expected_size=EXPECTED_SIZE_TOTAL,
        completeness_status="PARTIAL",
        time_window="all_time",
    )
    assert isinstance(obs, FieldObservationRecord)
    assert isinstance(obs.provenance, FieldProvenance)
    payload = obs.to_dict()
    assert payload["value"] == 0
    assert payload["status"] == "DERIVED"
    assert payload["coverage"] == EXPECTED_COVERAGE
    for key in EXPECTED_PROVENANCE_KEYS:
        assert key in payload


def test_normalize_legacy_status_and_status_enum_bridge() -> None:
    assert StatusEnum.OBSERVED.to_field_status() == FieldStatus.VERIFIED
    assert StatusEnum.DERIVED.to_field_status() == FieldStatus.DERIVED
    assert StatusEnum.INFERRED.to_field_status() == FieldStatus.PARTIAL_COVERAGE
    assert StatusEnum.UNKNOWN.to_field_status() == FieldStatus.NOT_REPORTED
    assert StatusEnum.NOT_REPORTED.to_field_status() == FieldStatus.NOT_REPORTED
    assert StatusEnum.NOT_APPLICABLE.to_field_status() == FieldStatus.NOT_APPLICABLE

    assert (
        normalize_legacy_status("inferred", value="Adam", has_verified_evidence=True)
        == FieldStatus.VERIFIED
    )
    assert normalize_legacy_status("observed", value="—") == FieldStatus.NOT_REPORTED
    assert normalize_legacy_status("LICENSE_RESTRICTED") == FieldStatus.LICENSE_RESTRICTED

    feature = FeatureObservation(
        feature_name="h_index",
        value=0,
        status=StatusEnum.DERIVED,
        field_status=FieldStatus.DERIVED,
        field_provenance=FieldProvenance(provider="openalex").to_dict(),
    )
    assert feature.field_status == FieldStatus.DERIVED
    assert feature.field_provenance is not None
    assert feature.field_provenance["provider"] == "openalex"


def test_expand_contract_emits_field_status_and_14_provenance_keys() -> None:
    record = {
        "kind": "paper",
        "record_key": "a" * 64,
        "title": "Zero citations test",
        "source_name": "openalex",
        "source_url": "https://openalex.org/W99",
        "published_at": "2025-01-15",
        "metadata": {
            "citation_count": 0,
            "publisher": "—",
            "source_timestamp": "2026-12-05T00:00:00Z",
        },
    }
    okf = build_paper_okf(record)
    expanded = expand_contract(okf, record)

    citation = expanded["citation_metrics"]["citation_count"]
    assert citation["value"] == 0
    assert citation["field_status"] == "VERIFIED"
    for key in EXPECTED_PROVENANCE_KEYS:
        assert key in citation
    assert citation["provider"] == "openalex"
    assert citation["source_url"] == "https://openalex.org/W99"
    assert citation["reporting_year"] == EXPECTED_YEAR

    publisher = expanded["identity"]["publisher"]
    assert publisher["value"] is None
    assert publisher["field_status"] == "NOT_REPORTED"
    for key in EXPECTED_PROVENANCE_KEYS:
        assert key in publisher


def test_okf_six_semantic_relations_preserved() -> None:
    assert OKF_SEMANTIC_RELATIONS == EXPECTED_OKF_RELATIONS
    assert frozenset(VALID_RELATIONS) == EXPECTED_OKF_RELATIONS


@pytest.mark.parametrize("status", [FieldStatus.VERIFIED, FieldStatus.DERIVED])
@pytest.mark.parametrize(
    "missing_value",
    [None, "", "  ", "N/A", "—", [], {}, float("nan"), float("inf"), float("-inf")],
)
def test_build_field_observation_enum_and_str_downgrade_missing_verified_derived(
    status: FieldStatus,
    missing_value: object,
) -> None:
    obs_enum = build_field_observation(missing_value, status)
    obs_str = build_field_observation(missing_value, status.value)

    assert obs_enum.status == FieldStatus.NOT_REPORTED
    assert obs_enum.value is None
    assert obs_str.status == FieldStatus.NOT_REPORTED
    assert obs_str.value is None
    assert obs_enum.to_dict() == obs_str.to_dict()
    json.dumps(obs_enum.to_dict(), allow_nan=False)


@pytest.mark.parametrize(
    "status",
    [status for status in FieldStatus if status not in ZERO_ALLOWED_STATUSES],
)
def test_build_field_observation_preserves_non_value_and_partial_statuses(
    status: FieldStatus,
) -> None:
    obs_enum = build_field_observation(None, status)
    obs_str = build_field_observation(None, status.value)
    zero_obs = build_field_observation(0, status)

    assert obs_enum.status == status
    assert obs_enum.value is None
    assert obs_str.status == status
    assert obs_str.value is None
    assert zero_obs.status == status
    assert zero_obs.value is None


@pytest.mark.parametrize("bad_float", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_floats_rejected_and_json_safe(bad_float: float) -> None:
    assert is_missing_placeholder(bad_float) is True
    for status in FieldStatus:
        assert sanitize_field_value(bad_float, status) is None
    assert (
        normalize_legacy_status(FieldStatus.VERIFIED, value=bad_float) == FieldStatus.NOT_REPORTED
    )
    assert normalize_legacy_status("DERIVED", value=bad_float) == FieldStatus.NOT_REPORTED

    obs = build_field_observation(
        bad_float,
        FieldStatus.VERIFIED,
        coverage=bad_float,
        inventory_size=EXPECTED_INVENTORY_SIZE,
        expected_size=EXPECTED_SIZE_TOTAL,
    )
    assert obs.status == FieldStatus.NOT_REPORTED
    assert obs.value is None
    assert obs.provenance.coverage == EXPECTED_COVERAGE
    json.dumps(obs.to_dict(), allow_nan=False)


def test_normalize_legacy_status_unset_vs_explicit_none() -> None:
    assert normalize_legacy_status(FieldStatus.VERIFIED) == FieldStatus.VERIFIED
    assert normalize_legacy_status("VERIFIED") == FieldStatus.VERIFIED
    assert normalize_legacy_status(FieldStatus.DERIVED) == FieldStatus.DERIVED
    assert normalize_legacy_status("DERIVED") == FieldStatus.DERIVED
    assert normalize_legacy_status(FieldStatus.VERIFIED, value=None) == FieldStatus.NOT_REPORTED
    assert normalize_legacy_status("VERIFIED", value=None) == FieldStatus.NOT_REPORTED
    assert normalize_legacy_status(FieldStatus.DERIVED, value=None) == FieldStatus.NOT_REPORTED
    assert normalize_legacy_status("DERIVED", value=None) == FieldStatus.NOT_REPORTED
    assert (
        normalize_legacy_status("inferred", value=None, has_verified_evidence=True)
        == FieldStatus.PARTIAL_COVERAGE
    )
    assert (
        normalize_legacy_status(
            FieldStatus.PARTIAL_COVERAGE,
            value="Reddit",
            has_verified_evidence=True,
        )
        == FieldStatus.PARTIAL_COVERAGE
    )


def _sample_contract_inputs(
    raw_value: object, status_value: str
) -> tuple[dict[str, object], dict[str, object]]:
    key = "a" * RECORD_KEY_LEN
    rec: dict[str, object] = {
        "kind": "paper",
        "record_key": key,
        "title": "Contract Status Test",
        "source_name": "openalex",
        "source_url": "https://openalex.org/W1",
        "metadata": {},
    }
    okf: dict[str, object] = {
        "okf_version": "2.1.0",
        "paper_key": key,
        "generated_at": "2026-12-05T00:00:00Z",
        "parameters": {
            "venue_metrics": {
                "impact_factor": {
                    "value": raw_value,
                    "status": status_value,
                    "provenance": [{"source_api": "jcr", "json_pointer": "/jif"}],
                }
            }
        },
    }
    return okf, rec


@pytest.mark.parametrize("expander", [expand_contract, host_expand_contract])
@pytest.mark.parametrize("raw_value", [None, "—"])
@pytest.mark.parametrize("status_value", [member.value for member in FieldStatus])
def test_expand_contract_preserves_all_13_field_statuses(
    expander: object,
    raw_value: object,
    status_value: str,
) -> None:
    assert callable(expander)
    okf, rec = _sample_contract_inputs(raw_value, status_value)
    obs = expander(okf, rec)["venue_metrics"]["impact_factor"]
    expected = "NOT_REPORTED" if status_value in {"VERIFIED", "DERIVED"} else status_value
    assert obs["field_status"] == expected
    assert obs["value"] is None
    assert obs["status"] == ("not_applicable" if status_value == "NOT_APPLICABLE" else "unknown")


@pytest.mark.parametrize("builder", [build_paper_okf, host_build_paper_okf])
def test_build_okf_preserves_open_access_false_and_dict_institutions(builder: object) -> None:
    assert callable(builder)
    rec = {
        "kind": "paper",
        "record_key": "b" * RECORD_KEY_LEN,
        "title": "OA & Institutions",
        "source_name": "openalex",
        "source_url": "https://openalex.org/W2",
        "metadata": {
            "is_open_access": False,
            "institutions": [
                {"id": "I1", "display_name": "MIT"},
                {"id": "I1", "display_name": "MIT"},
                {"display_name": "Stanford"},
            ],
        },
    }
    out = builder(rec)
    assert out["identity"]["open_access_status"]["value"] is False
    assert out["identity"]["open_access_status"]["field_status"] == "VERIFIED"
    assert out["authors"]["institution_count"]["value"] == EXPECTED_INSTITUTION_COUNT
    assert out["authors"]["institution_count"]["field_status"] == "DERIVED"
    json.dumps(out, allow_nan=False)


@pytest.mark.parametrize("expander", [expand_contract, host_expand_contract])
def test_expand_contract_uppercase_derived_sets_formula_metadata(expander: object) -> None:
    assert callable(expander)
    okf, rec = _sample_contract_inputs(EXPECTED_DERIVED_VALUE, "DERIVED")
    obs = expander(okf, rec)["venue_metrics"]["impact_factor"]
    assert obs["value"] == EXPECTED_DERIVED_VALUE
    assert obs["field_status"] == "DERIVED"
    assert obs["status"] == "derived"
    assert obs["formula_version"] == "1.0.0"
    assert obs["extraction_method"] == "deterministic"
    assert obs["verification_status"] == "computed"
    assert obs["formula_inputs"] == {"source_pointer": "/jif"}
