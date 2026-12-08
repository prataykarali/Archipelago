"""Structured publication gate for ``Prataykarali/Archipelago-Ingest`` (D14.12-A).

The gate verifies a machine-readable evidence bundle. It deliberately does **not**
search prose for words like "BLOCKED" or "PENDING": prose can be stale, edited, or
silently reinterpreted, and substring matching is not a safeguard. Every check
here reads a typed field and compares it to a required value.

The bundle is a JSON document. :data:`BUNDLE_SCHEMA_DOC` documents its shape and
:func:`verify_publication_bundle` enforces it.

Nothing in this module uploads, creates or deletes anything. It answers one
question: *does the recorded evidence justify publication?*
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any

HEX_SHA256_LENGTH = 64
MINIMUM_EVALUATION_RECORDS = 12
MINIMUM_REVIEWED_RECORDS = 12
MINIMUM_CONFIGURATIONS_COMPARED = 2
UNKNOWN_LINEAGE = "UNKNOWN"

# Licence names are compared after casefolding, so every entry must be lowercase.
# Keeping an uppercase "UNKNOWN" here allowed an unspecified licence to pass.
PLACEHOLDER_LICENSES: frozenset[str] = frozenset(
    {"", UNKNOWN_LINEAGE.casefold(), "unverified", "none", "tbd"}
)

REQUIRED_TOP_LEVEL = (
    "bundle_version",
    "selection",
    "evaluation",
    "semantic_review",
    "rights",
    "artifacts",
)

BUNDLE_SCHEMA_DOC = """
{
  "bundle_version": "1",
  "selection": {
    "selected_config_id": "<CFG-id that appears in evaluation>",
    "decision_utc": "<ISO-8601>",
    "approved_by": "<human identifier>"
  },
  "evaluation": {
    "run_id": "<unique run id>",
    "passages_evaluated": 12,
    "configurations_compared": ["CFG-BASELINE", "CFG-..."],
    "records": [
      {"config_id": "...", "passage_id": "...", "raw_output": "...",
       "raw_json_parse_ok": true, "truncated": false}
    ]
  },
  "semantic_review": {
    "reviewer_id": "<human identifier>",
    "reviewed_at_utc": "<ISO-8601>",
    "outcome": "supported",
    "reviewed_records": [
      {"config_id": "...", "passage_id": "...", "definition_faithful": true,
       "relationships_supported": true, "no_fabricated_provenance": true}
    ]
  },
  "rights": {
    "license": "<SPDX or explicit licence name>",
    "redistribution_permitted": true,
    "training_lineage": "<base model, revision, dataset provenance>",
    "documented": true
  },
  "artifacts": [
    {"name": "adapter_model.safetensors", "sha256": "<64 hex>", "bytes": 17640808,
     "local_path": "optional/path/for/hash-verification"}
  ]
}
"""


@dataclass(frozen=True)
class GateResult:
    """Outcome of the publication gate.

    ``failures`` lists every unmet requirement rather than stopping at the first,
    so the operator sees the whole gap in one pass.
    """

    ok: bool
    failures: tuple[str, ...] = ()
    checked: tuple[str, ...] = field(default_factory=tuple)

    def summary(self) -> str:
        if self.ok:
            return "PASS: publication evidence bundle satisfies all requirements"
        lines = ["FAIL: publication gate is not satisfied"]
        lines.extend(f"  - {failure}" for failure in self.failures)
        return "\n".join(lines)


def _as_mapping(value: Any) -> dict[str, Any]:
    """Return a dict or an empty dict, never raising on malformed input."""
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _is_hex_digest(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != HEX_SHA256_LENGTH:
        return False
    return all(char in "0123456789abcdef" for char in value.lower())


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_publication_bundle(
    bundle: dict[str, Any], *, base_dir: Path | None = None
) -> GateResult:
    """Verify every publication requirement against a structured bundle."""
    failures: list[str] = []
    checked: list[str] = []

    for key in REQUIRED_TOP_LEVEL:
        checked.append(f"top_level:{key}")
        if key not in bundle:
            failures.append(f"missing required section: {key}")
    if failures:
        return GateResult(ok=False, failures=tuple(failures), checked=tuple(checked))

    evaluation = _as_mapping(bundle.get("evaluation"))
    selection = _as_mapping(bundle.get("selection"))
    review = _as_mapping(bundle.get("semantic_review"))
    rights = _as_mapping(bundle.get("rights"))
    artifacts = _as_list(bundle.get("artifacts"))

    # -- evaluation records are actual executions, not summaries -------------
    records = _as_list(evaluation.get("records"))
    checked.append("evaluation:record_count")
    if len(records) < MINIMUM_EVALUATION_RECORDS:
        failures.append(
            f"evaluation holds {len(records)} records; at least "
            f"{MINIMUM_EVALUATION_RECORDS} executed records are required"
        )

    for index, record in enumerate(records):
        item = _as_mapping(record)
        for required in ("config_id", "passage_id", "raw_output"):
            if not str(item.get(required, "")).strip():
                failures.append(f"evaluation record {index} missing {required}")
        if not isinstance(item.get("raw_json_parse_ok"), bool):
            failures.append(f"evaluation record {index} missing boolean raw_json_parse_ok")

    configurations = [str(item) for item in _as_list(evaluation.get("configurations_compared"))]
    checked.append("evaluation:configurations_compared")
    if len(configurations) < MINIMUM_CONFIGURATIONS_COMPARED:
        failures.append(
            f"only {len(configurations)} configurations compared; a comparison needs at least "
            f"{MINIMUM_CONFIGURATIONS_COMPARED}"
        )

    # -- a selection must name a configuration that was actually compared ----
    selected = str(selection.get("selected_config_id", "")).strip()
    checked.append("selection:selected_config_id")
    if not selected:
        failures.append("no selected_config_id recorded")
    elif configurations and selected not in configurations:
        failures.append(
            f"selected_config_id {selected!r} does not appear in configurations_compared"
        )
    if not str(selection.get("approved_by", "")).strip():
        failures.append("selection has no approving human identifier")
    if not str(selection.get("decision_utc", "")).strip():
        failures.append("selection has no decision timestamp")

    # -- semantic review is human, sufficient and affirmative ----------------
    reviewed = _as_list(review.get("reviewed_records"))
    checked.append("semantic_review:reviewed_records")
    if len(reviewed) < MINIMUM_REVIEWED_RECORDS:
        failures.append(
            f"{len(reviewed)} records carry human semantic review; at least "
            f"{MINIMUM_REVIEWED_RECORDS} are required before publication"
        )
    for index, record in enumerate(reviewed):
        item = _as_mapping(record)
        if not str(item.get("config_id", "")).strip():
            failures.append(f"reviewed record {index} missing config_id")
        for flag in ("definition_faithful", "relationships_supported", "no_fabricated_provenance"):
            if not isinstance(item.get(flag), bool):
                failures.append(f"reviewed record {index} missing boolean {flag}")
    if str(review.get("outcome", "")).strip().lower() != "supported":
        failures.append("semantic review outcome is not 'supported'")
    if not str(review.get("reviewer_id", "")).strip():
        failures.append("semantic review has no reviewer identifier")

    # -- rights and lineage -------------------------------------------------
    license_name = str(rights.get("license", "")).strip().lower()
    checked.append("rights:license")
    if license_name in PLACEHOLDER_LICENSES:
        failures.append("rights do not record a concrete licence")
    if rights.get("redistribution_permitted") is not True:
        failures.append("redistribution is not explicitly permitted")
    lineage = str(rights.get("training_lineage", "")).strip()
    checked.append("rights:training_lineage")
    if not lineage or lineage.upper() == UNKNOWN_LINEAGE:
        failures.append("training lineage is unknown; publication requires it")
    if rights.get("documented") is not True:
        failures.append("rights record is not marked as documented")

    # -- artifacts: hash every one, and verify on disk when a path is given --
    checked.append("artifacts:present")
    if not artifacts:
        failures.append("no artifacts listed for publication")
    for index, artifact in enumerate(artifacts):
        item = _as_mapping(artifact)
        name = str(item.get("name", "")).strip()
        digest = item.get("sha256")
        size = item.get("bytes")
        if not name:
            failures.append(f"artifact {index} has no name")
        if not _is_hex_digest(digest):
            failures.append(f"artifact {name or index} has no valid SHA-256")
        if not isinstance(size, int) or size <= 0:
            failures.append(f"artifact {name or index} has no positive byte size")
        local_path = str(item.get("local_path", "")).strip()
        if local_path and base_dir is not None:
            resolved = base_dir / local_path
            if not resolved.exists():
                failures.append(f"artifact {name} local_path does not exist: {resolved}")
            elif _is_hex_digest(digest) and _hash_file(resolved) != str(digest).lower():
                failures.append(f"artifact {name} sha256 does not match the file on disk")

    return GateResult(ok=not failures, failures=tuple(failures), checked=tuple(checked))


def load_and_verify(path: Path, *, base_dir: Path | None = None) -> GateResult:
    """Load a bundle from disk and verify it. Malformed JSON fails the gate."""
    try:
        bundle = json.loads(path.read_text())
    except FileNotFoundError:
        return GateResult(ok=False, failures=(f"bundle not found: {path}",))
    except json.JSONDecodeError as error:
        return GateResult(ok=False, failures=(f"bundle is not valid JSON: {error}",))
    if not isinstance(bundle, dict):
        return GateResult(ok=False, failures=("bundle root must be a JSON object",))
    return verify_publication_bundle(bundle, base_dir=base_dir)
