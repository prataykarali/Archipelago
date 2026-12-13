"""The six-tier provenance block must count tiers, not blur them.

These tests fail on the exact mistakes the audit found in the release reports:
quoting passages as if they were served, treating an unjoined rights row as
qualified, and defaulting an unknown domain label to a real one.
"""

from __future__ import annotations

from typing import Any

from archipelago.release.hf_payload import CORPUS_PATH, DECLARED_PATH, RIGHTS_PATH
from archipelago.release.provenance import (
    NO_CANONICAL_DOMAIN,
    PROPOSED_ALIAS,
    STAGED_DISPOSITION,
    UNMEASURED,
    build_provenance,
    domain_identity,
)


class FakePayload:
    """A payload whose bytes are dictionaries, so no network is involved."""

    def __init__(
        self,
        documents: list[dict[str, Any]],
        passages: list[dict[str, Any]],
        rights: list[dict[str, Any]],
    ) -> None:
        self._docs = {"documents": documents}
        self._passages = passages
        self._rights = {
            "passages": rights,
            "release": "deadbeefdeadbeef",
            "policy_version": "FIX01H_V1",
        }

    def read_json(self, path: str) -> Any:
        return {DECLARED_PATH: self._docs, RIGHTS_PATH: self._rights}[path]

    def read_jsonl(self, path: str) -> list[dict[str, Any]]:
        assert path == CORPUS_PATH
        return self._passages


def _passage(source: str, label: str, key: str, **extra: Any) -> dict[str, Any]:
    row = {
        "source_id": source,
        "domain": label,
        "pilot_passage_key": key,
        "document_id": f"{source}-doc",
        "title": "T",
        "author": "A",
        "source_url": "https://example.org/x.pdf",
        "quality_flags": [],
        "quality_review": "PENDING",
    }
    row.update(extra)
    return row


def _rights(key: str, disposition: str, production: bool = False) -> dict[str, Any]:
    return {
        "pilot_passage_key": key,
        "rights_scope_disposition": disposition,
        "production_authorized": production,
    }


def _release() -> dict[str, Any]:
    return {"release_id": "test-release", "library_revision": "rev", "graph_revision": "rev2"}


def test_six_tiers_are_reported_separately() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}, {"doc": 2}, {"doc": 3}],
        passages=[
            _passage("S1", "Operating Systems", "k1"),
            _passage("S1", "Operating Systems", "k2"),
            _passage("S2", "Machine Learning", "k3"),
        ],
        rights=[
            _rights("k1", STAGED_DISPOSITION),
            _rights("k2", "HOLD"),
            _rights("k3", STAGED_DISPOSITION),
        ],
    )
    prov = build_provenance(_release(), payload)
    tiers = prov["tiers"]

    assert prov["funnel"] == [
        "declared_sources",
        "ingested_sources",
        "rights_qualified_sources",
        "development_staged_passages",
        "evidence_qualified_passages",
        "serving_eligible_passages",
    ]
    assert tiers["declared_sources"]["count"] == 3
    assert tiers["ingested_sources"]["count"] == 2
    assert tiers["rights_qualified_sources"]["count"] == 2
    assert tiers["development_staged_passages"]["count"] == 2
    assert tiers["serving_eligible_passages"]["count"] == 0
    # Ingested passages are reported, but never as a qualification tier.
    assert prov["totals"]["ingested_passages"] == 3
    assert prov["totals"]["quarantined_passages"] == 1


def test_unjoined_rights_row_is_never_counted_as_qualified() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}],
        passages=[
            _passage("S1", "Computer Networks", "known"),
            _passage("S2", "Computer Networks", "lost"),
        ],
        rights=[_rights("known", STAGED_DISPOSITION)],
    )
    prov = build_provenance(_release(), payload)
    assert prov["tiers"]["development_staged_passages"]["count"] == 1
    assert prov["totals"]["unjoined_passages"] == 1
    assert prov["integrity"]["passages_without_rights_row"] == 1
    # The unjoined source is not promoted into the qualified set.
    assert prov["tiers"]["rights_qualified_sources"]["count"] == 1


def test_evidence_qualified_tier_is_unmeasured_not_clean() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}],
        passages=[_passage("S1", "Operating Systems", "k1")],
        rights=[_rights("k1", STAGED_DISPOSITION)],
    )
    prov = build_provenance(_release(), payload)
    tier = prov["tiers"]["evidence_qualified_passages"]
    assert tier["count"] == 0
    assert tier["status"] == UNMEASURED
    assert "evidence_qualified_passages" in prov["unresolved"]


def test_evidence_qualified_counts_only_reviewed_passages_with_flags() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}],
        passages=[
            _passage(
                "S1", "Operating Systems", "a", quality_flags=["long"], quality_review="REVIEWED"
            ),
            _passage(
                "S1", "Operating Systems", "b", quality_flags=["long"], quality_review="PENDING"
            ),
            _passage("S1", "Operating Systems", "c", quality_flags=[], quality_review="REVIEWED"),
        ],
        rights=[_rights(key, STAGED_DISPOSITION) for key in ("a", "b", "c")],
    )
    prov = build_provenance(_release(), payload)
    assert prov["tiers"]["evidence_qualified_passages"]["count"] == 1


def test_serving_requires_explicit_production_authorization() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}],
        passages=[
            _passage("S1", "Operating Systems", "a"),
            _passage("S1", "Operating Systems", "b"),
        ],
        rights=[
            _rights("a", STAGED_DISPOSITION, production=True),
            _rights("b", STAGED_DISPOSITION, production=False),
        ],
    )
    prov = build_provenance(_release(), payload)
    assert prov["tiers"]["serving_eligible_passages"]["count"] == 1


def test_unknown_domain_label_is_reported_not_defaulted() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}],
        passages=[_passage("S1", "Quantum Basket Weaving", "k1")],
        rights=[_rights("k1", STAGED_DISPOSITION)],
    )
    prov = build_provenance(_release(), payload)
    row = prov["by_release_label"]["Quantum Basket Weaving"]
    assert row["canonical_domain"] is None
    assert row["mapping_status"] == NO_CANONICAL_DOMAIN
    assert "Quantum Basket Weaving" in prov["domain_identity"]["labels_with_no_canonical_domain"]
    assert prov["domain_identity"]["silent_fallback"].startswith("none")


def test_domain_identity_separates_exact_from_unapproved_aliases() -> None:
    identity = domain_identity(["Operating Systems", "algorithms", "Distributed Systems"])
    assert identity["exact_matches"] == 1
    assert identity["proposed_aliases_unapproved"] == 1
    assert identity["labels_with_no_canonical_domain"] == ["Distributed Systems"]
    rows = {r["release_label"]: r for r in identity["labels"]}
    assert rows["Operating Systems"]["approved"] is True
    assert rows["algorithms"]["mapping_status"] == PROPOSED_ALIAS
    assert rows["algorithms"]["approved"] is False
    # Compiler Design, Automata Theory and Information Security carry no label.
    assert "Compiler Design" in identity["canonical_domains_with_no_release_label"]


def test_release_label_mapping_matches_audit_exact_cases() -> None:
    identity = domain_identity(["Operating Systems", "Database Systems", "Computer Networks"])
    assert identity["exact_matches"] == 3
    assert identity["canonical_domains_with_no_release_label"]


def test_eight_distinct_populations_reported() -> None:
    payload = FakePayload(
        documents=[{"doc": 1}, {"doc": 2}, {"doc": 3}],
        passages=[
            _passage("S1", "Operating Systems", "k1"),
            _passage("S2", "Machine Learning", "k2"),
        ],
        rights=[
            _rights("k1", STAGED_DISPOSITION),
            _rights("k2", "HOLD"),
        ],
    )
    prov = build_provenance(
        _release(),
        payload,
        discovered_extra={"archive_and_legacy_tree_files": 10, "catalogue_only_pearson_titles": 40},
    )
    pops = prov["populations"]
    assert len(pops) == 8
    assert pops["1_declared_documents"]["count"] == 3
    assert pops["2_discovered_documents"]["count"] == 53
    assert pops["3_ingested_documents"]["source_count"] == 2
    assert pops["4_rights_qualified_sources"]["count"] == 1
    assert pops["5_development_staged"]["passage_count"] == 1
    assert pops["6_evidence_qualified_passages"]["count"] == 0
    assert pops["7_serving_eligible_passages"]["count"] == 0
    assert pops["8_quarantined_passages"]["count"] == 1
    assert pops["8_quarantined_passages"]["fully_quarantined_sources"] == 1
