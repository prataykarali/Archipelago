"""Runtime passage-level source rights and quarantine gate (FIX01 / C2).

Enforces ``fix01h_source_processing_review_manifest.json`` at serving time.
Unlike ingestion-time ``license_gate.py`` (which only checks license strings),
this module fails closed on missing manifests, unknown sources, unapproved
production exposure, quarantined sources, excluded physical pages, and partial
source quarantines (e.g. ``LEVIN-DMOI3-2021``: 3 quarantined / 769 conditional),
requiring the complete per-source quarantined passage set before allowing any
conditional passage from a partial-quarantine source.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
from typing import Any

ENV_FIX01H_MANIFEST = "ARCHIPELAGO_FIX01H_MANIFEST"
EXPECTED_PRODUCTION_DECISION = "ALLOWED"
REASON_MANIFEST_MISSING = "RIGHTS_MANIFEST_UNAVAILABLE"
REASON_SOURCE_MISSING = "MISSING_SOURCE_ID"
REASON_UNKNOWN_SOURCE = "UNKNOWN_SOURCE_IN_RIGHTS_MANIFEST"
REASON_PRODUCTION_HOLD = "PRODUCTION_EXPOSURE_NOT_AUTHORIZED"
REASON_SOURCE_QUARANTINED = "SOURCE_QUARANTINED_IN_FIX01H"
REASON_PARTIAL_QUARANTINE_UNRESOLVED = "PARTIAL_QUARANTINE_PASSAGE_LIST_REQUIRED"
REASON_PASSAGE_QUARANTINED = "PASSAGE_QUARANTINED_IN_FIX01H"
REASON_PAGE_EXCLUDED = "PHYSICAL_PAGE_EXCLUDED_IN_FIX01H"
REASON_ALLOWED_CONDITIONAL_DEV = "CONDITIONAL_DEV_ONLY_ALLOWED"
REASON_ALLOWED_PRODUCTION = "PRODUCTION_AUTHORIZED"


def _parse_page_number(raw: Any) -> int | None:
    """Parse a positive physical page number, rejecting booleans."""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.isdigit():
            val = int(stripped)
            return val if val > 0 else None
    return None


@dataclass(frozen=True)
class RightsDecision:
    """Result of evaluating one passage against the FIX01H rights gate."""

    allowed: bool
    reason: str
    source_id: str
    passage_id: str
    production_mode: bool


@dataclass(frozen=True)
class RightsFilterSummary:
    """Filtered passages plus audit telemetry for rights enforcement."""

    allowed_passages: tuple[dict[str, Any], ...]
    blocked_count: int
    blocked_reasons: dict[str, int]
    manifest_sha256: str | None
    production_mode: bool


@dataclass
class PassageRightsGate:
    """Fail-closed runtime rights gate backed by a FIX01H review manifest."""

    sources: Mapping[str, Mapping[str, Any]]
    release_id: str
    manifest_sha256: str | None = None
    production_mode: bool = True
    quarantined_passage_ids: frozenset[str] = field(default_factory=frozenset)
    quarantined_passages_by_source: dict[str, frozenset[str]] = field(default_factory=dict)
    manifest_loaded: bool = True

    @classmethod
    def fail_closed(cls, *, production_mode: bool = True) -> PassageRightsGate:
        """Return a gate that denies every passage because no manifest loaded."""
        return cls(
            sources={},
            release_id="",
            manifest_sha256=None,
            production_mode=production_mode,
            manifest_loaded=False,
        )

    @classmethod
    def from_manifest_file(
        cls,
        manifest_path: str | Path | None = None,
        *,
        production_mode: bool = True,
        quarantined_passage_ids: Sequence[str] | frozenset[str] = (),
        quarantined_passages_by_source: Mapping[str, Sequence[str] | frozenset[str]] | None = None,
        expected_release: str | None = None,
    ) -> PassageRightsGate:
        """Load a FIX01H JSON manifest; fail closed if absent or invalid."""
        raw_path = manifest_path or os.environ.get(ENV_FIX01H_MANIFEST, "")
        if not raw_path:
            return cls.fail_closed(production_mode=production_mode)
        path = Path(raw_path)
        if not path.is_file():
            return cls.fail_closed(production_mode=production_mode)
        try:
            raw_bytes = path.read_bytes()
            payload = json.loads(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return cls.fail_closed(production_mode=production_mode)
        if not isinstance(payload, dict) or not isinstance(payload.get("sources"), dict):
            return cls.fail_closed(production_mode=production_mode)
        release = str(payload.get("release") or "")
        if expected_release and release != expected_release:
            return cls.fail_closed(production_mode=production_mode)

        by_source: dict[str, frozenset[str]] = {}
        if quarantined_passages_by_source:
            for sid, pids in quarantined_passages_by_source.items():
                by_source[str(sid)] = frozenset(str(pid) for pid in pids)
        flat_ids = frozenset(str(pid) for pid in quarantined_passage_ids)
        for pids in by_source.values():
            flat_ids = flat_ids | pids

        return cls(
            sources=payload["sources"],
            release_id=release,
            manifest_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            production_mode=production_mode,
            quarantined_passage_ids=flat_ids,
            quarantined_passages_by_source=by_source,
            manifest_loaded=True,
        )

    def check_passage(self, passage: Mapping[str, Any]) -> RightsDecision:
        """Evaluate a single passage record against FIX01H source/page/passage rules."""
        source_id = str(passage.get("source_id") or passage.get("doc_id") or "").strip()
        passage_id = str(passage.get("passage_id") or passage.get("chunk_id") or "").strip()

        if not self.manifest_loaded:
            return RightsDecision(
                allowed=False,
                reason=REASON_MANIFEST_MISSING,
                source_id=source_id,
                passage_id=passage_id,
                production_mode=self.production_mode,
            )
        if not source_id:
            return RightsDecision(
                allowed=False,
                reason=REASON_SOURCE_MISSING,
                source_id=source_id,
                passage_id=passage_id,
                production_mode=self.production_mode,
            )
        record = self.sources.get(source_id)
        if not isinstance(record, Mapping):
            return RightsDecision(
                allowed=False,
                reason=REASON_UNKNOWN_SOURCE,
                source_id=source_id,
                passage_id=passage_id,
                production_mode=self.production_mode,
            )

        source_quarantined_ids = self.quarantined_passages_by_source.get(source_id, frozenset())
        if passage_id and (
            passage_id in self.quarantined_passage_ids or passage_id in source_quarantined_ids
        ):
            return RightsDecision(
                allowed=False,
                reason=REASON_PASSAGE_QUARANTINED,
                source_id=source_id,
                passage_id=passage_id,
                production_mode=self.production_mode,
            )

        excluded_pages = {
            p
            for p in (
                _parse_page_number(raw_p) for raw_p in (record.get("excluded_physical_pages") or [])
            )
            if p is not None
        }
        page_num = _parse_page_number(passage.get("page"))
        if page_num is None:
            page_num = _parse_page_number(passage.get("page_number"))
        if page_num is not None and page_num in excluded_pages:
            return RightsDecision(
                allowed=False,
                reason=REASON_PAGE_EXCLUDED,
                source_id=source_id,
                passage_id=passage_id,
                production_mode=self.production_mode,
            )

        if self.production_mode:
            decisions = record.get("artifact_decisions") or {}
            exposure = (
                str(decisions.get("production_answer_exposure") or "")
                if isinstance(decisions, Mapping)
                else ""
            )
            if not bool(record.get("production_authorized")) or (
                exposure != EXPECTED_PRODUCTION_DECISION
            ):
                return RightsDecision(
                    allowed=False,
                    reason=REASON_PRODUCTION_HOLD,
                    source_id=source_id,
                    passage_id=passage_id,
                    production_mode=True,
                )

        quarantined_count = int(record.get("quarantined_passages") or 0)
        conditional_count = int(record.get("conditional_candidates") or 0)
        if quarantined_count > 0:
            if conditional_count <= 0:
                return RightsDecision(
                    allowed=False,
                    reason=REASON_SOURCE_QUARANTINED,
                    source_id=source_id,
                    passage_id=passage_id,
                    production_mode=self.production_mode,
                )
            # Partial-quarantine source (e.g. LEVIN-DMOI3-2021: 3 quarantined / 769 conditional):
            # fail closed unless the complete per-source quarantine set (>= quarantined_count)
            # is loaded and passage_id is present so no quarantined passage can bypass.
            if not passage_id or len(source_quarantined_ids) < quarantined_count:
                return RightsDecision(
                    allowed=False,
                    reason=REASON_PARTIAL_QUARANTINE_UNRESOLVED,
                    source_id=source_id,
                    passage_id=passage_id,
                    production_mode=self.production_mode,
                )

        reason = (
            REASON_ALLOWED_PRODUCTION if self.production_mode else REASON_ALLOWED_CONDITIONAL_DEV
        )
        return RightsDecision(
            allowed=True,
            reason=reason,
            source_id=source_id,
            passage_id=passage_id,
            production_mode=self.production_mode,
        )

    def filter_passages(self, passages: Sequence[dict[str, Any]]) -> RightsFilterSummary:
        """Filter a sequence of passages, preserving order and recording block counts."""
        kept: list[dict[str, Any]] = []
        blocked_reasons: dict[str, int] = {}
        blocked_count = 0
        for passage in passages:
            decision = self.check_passage(passage)
            if decision.allowed:
                kept.append(passage)
            else:
                blocked_count += 1
                blocked_reasons[decision.reason] = blocked_reasons.get(decision.reason, 0) + 1
        return RightsFilterSummary(
            allowed_passages=tuple(kept),
            blocked_count=blocked_count,
            blocked_reasons=blocked_reasons,
            manifest_sha256=self.manifest_sha256,
            production_mode=self.production_mode,
        )
