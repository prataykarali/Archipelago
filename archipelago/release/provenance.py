"""Count the release along the qualification funnel, tier by tier.

The failure this module exists to prevent: a report saying "23,352 passages"
next to a claim that the system can answer from them. Only 13,504 of those
passages are staged for development, none carry a verification verdict, and
none are cleared to answer a user. Those are four different numbers describing
four different things, and they are counted separately here.

Each tier carries the rule that produced it, the artifact it was read from, and
a status. A tier whose evidence is missing is reported as ``UNKNOWN`` or
``UNMEASURED`` — never as zero-equals-fine, and never as a pass.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any, Protocol

from archipelago.corpus.catalog_types import CANONICAL_DOMAINS

from .hf_payload import CORPUS_PATH, DECLARED_PATH, RIGHTS_PATH

MEASURED = "MEASURED"
UNMEASURED = "UNMEASURED"
UNKNOWN = "UNKNOWN"

STAGED_DISPOSITION = "CONDITIONAL_TEXT_SCOPE_REVIEW"
HOLD_DISPOSITION = "HOLD"

# How each release domain label relates to the 12 canonical curriculum domains.
# ``approved`` is False for every proposed alias: the mapping is a research
# decision that this audit is not entitled to make on its own, so the report
# shows it in the open instead of applying it silently.
EXACT_MATCH = "EXACT_MATCH"
PROPOSED_ALIAS = "PROPOSED_ALIAS"
NO_CANONICAL_DOMAIN = "NO_CANONICAL_DOMAIN"

DOMAIN_MAP: dict[str, tuple[str | None, str, bool, str]] = {
    "Operating Systems": (
        "Operating Systems",
        EXACT_MATCH,
        True,
        "label equals the canonical name",
    ),
    "Database Systems": ("Database Systems", EXACT_MATCH, True, "label equals the canonical name"),
    "Computer Networks": (
        "Computer Networks",
        EXACT_MATCH,
        True,
        "label equals the canonical name",
    ),
    "Software Engineering": (
        "Software Engineering",
        EXACT_MATCH,
        True,
        "label equals the canonical name",
    ),
    "Computer Architecture": (
        "Computer Architecture",
        EXACT_MATCH,
        True,
        "label equals the canonical name",
    ),
    "algorithms": (
        "Data Structures & Algorithms",
        PROPOSED_ALIAS,
        False,
        "algorithms is the day-01 base label for the DSA curriculum domain",
    ),
    "data_structures": (
        "Data Structures & Algorithms",
        PROPOSED_ALIAS,
        False,
        "data_structures is the day-01 base label for the DSA curriculum domain",
    ),
    "DSA_Discrete_Mathematics": (
        "Data Structures & Algorithms",
        PROPOSED_ALIAS,
        False,
        "label names two curricula at once; mapped to DSA because that is where its sources sit",
    ),
    "discrete_mathematics": (
        "Mathematics for ML",
        PROPOSED_ALIAS,
        False,
        "discrete maths is taught inside Mathematics for ML in the canonical scheme",
    ),
    "Linear Algebra": (
        "Mathematics for ML",
        PROPOSED_ALIAS,
        False,
        "linear algebra is a Mathematics for ML topic",
    ),
    "Optimization": (
        "Mathematics for ML",
        PROPOSED_ALIAS,
        False,
        "optimization is a Mathematics for ML topic",
    ),
    "Probability": (
        "Probability & Statistics",
        PROPOSED_ALIAS,
        False,
        "probability is half of the canonical domain",
    ),
    "Statistics": (
        "Probability & Statistics",
        PROPOSED_ALIAS,
        False,
        "statistics is half of the canonical domain",
    ),
    "Machine Learning": (
        "AI & Machine Learning",
        PROPOSED_ALIAS,
        False,
        "ML is a canonical AI & ML subdomain",
    ),
    "Deep Learning": (
        "AI & Machine Learning",
        PROPOSED_ALIAS,
        False,
        "DL is a canonical AI & ML subdomain",
    ),
    "Artificial Intelligence": (
        "AI & Machine Learning",
        PROPOSED_ALIAS,
        False,
        "AI is the head of the canonical domain",
    ),
    "Natural Language Processing": (
        "AI & Machine Learning",
        PROPOSED_ALIAS,
        False,
        "NLP is a canonical AI & ML subdomain",
    ),
    "Information Retrieval": (
        "AI & Machine Learning",
        PROPOSED_ALIAS,
        False,
        "IR is a canonical AI & ML subdomain",
    ),
    "Computer Vision": (
        "AI & Machine Learning",
        PROPOSED_ALIAS,
        False,
        "CV is a canonical AI & ML subdomain",
    ),
    "Distributed Systems": (
        None,
        NO_CANONICAL_DOMAIN,
        False,
        "no canonical curriculum domain covers distributed systems; the mapping cannot be inferred",
    ),
}


class Reader(Protocol):
    """The slice of :class:`~archipelago.release.hf_payload.Payload` used here."""

    def read_json(self, path: str) -> Any: ...

    def read_jsonl(self, path: str) -> Iterable[dict[str, Any]]: ...


class _Tally:
    """Mutable per-label counters; released as plain dicts."""

    __slots__ = ("passages", "quarantined", "sources", "staged")

    def __init__(self) -> None:
        self.sources: set[str] = set()
        self.passages = 0
        self.staged = 0
        self.quarantined = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "ingested_sources": len(self.sources),
            "ingested_passages": self.passages,
            "development_staged_passages": self.staged,
            "quarantined_passages": self.quarantined,
        }


def _declared_count(declared: Any) -> tuple[int, str]:
    """Documents stated in the corpus manifest, whatever shape it takes."""
    if isinstance(declared, list):
        return len(declared), "list of documents"
    if isinstance(declared, dict):
        for key in ("documents", "canonical_documents", "books", "files"):
            value = declared.get(key)
            if isinstance(value, list):
                return len(value), f"'{key}' list"
        # A manifest keyed by document id is still a declared set.
        return len(declared), "mapping keys"
    return 0, "unrecognised schema"


def domain_identity(labels: Iterable[str]) -> dict[str, Any]:
    """Show every release label against the canonical scheme, deciding nothing."""
    seen = sorted(set(labels))
    rows = []
    for label in seen:
        canonical, status, approved, rationale = DOMAIN_MAP.get(
            label,
            (
                None,
                NO_CANONICAL_DOMAIN,
                False,
                "label is not in the mapping table; treated as unmapped",
            ),
        )
        rows.append(
            {
                "release_label": label,
                "canonical_domain": canonical,
                "mapping_status": status,
                "approved": approved,
                "rationale": rationale,
            }
        )
    canonical_used = {r["canonical_domain"] for r in rows if r["canonical_domain"]}
    return {
        "canonical_scheme": "archipelago.corpus.catalog_types.CANONICAL_DOMAINS",
        "canonical_domain_count": len(CANONICAL_DOMAINS),
        "release_label_count": len(rows),
        "exact_matches": sum(1 for r in rows if r["mapping_status"] == EXACT_MATCH),
        "proposed_aliases_unapproved": sum(
            1 for r in rows if r["mapping_status"] == PROPOSED_ALIAS
        ),
        "labels_with_no_canonical_domain": sorted(
            r["release_label"] for r in rows if r["mapping_status"] == NO_CANONICAL_DOMAIN
        ),
        "canonical_domains_with_no_release_label": sorted(set(CANONICAL_DOMAINS) - canonical_used),
        "labels": rows,
        "silent_fallback": "none: an unmapped label is reported, not defaulted",
    }


def build_provenance(
    release: dict[str, Any],
    payload: Reader,
    *,
    discovered_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Measure the qualification tiers and eight distinct corpus populations.

    ``release`` carries the identity being reported (repos, revisions, release
    id); ``payload`` supplies the bytes. Nothing is inferred from filenames.
    """
    declared = payload.read_json(DECLARED_PATH)
    declared_n, declared_shape = _declared_count(declared)

    rights_doc = payload.read_json(RIGHTS_PATH)
    rights_rows = rights_doc.get("passages") or []
    rights_by_key = {
        str(row.get("pilot_passage_key")): row
        for row in rights_rows
        if row.get("pilot_passage_key")
    }

    per_label: dict[str, _Tally] = defaultdict(_Tally)
    ingested_sources: set[str] = set()
    qualified_sources: set[str] = set()
    quarantined_sources: set[str] = set()
    passages = 0
    staged = 0
    quarantined = 0
    unjoined = 0
    evidence_verified = 0
    serving = 0
    missing_document_id = 0
    labels: set[str] = set()
    attribution_missing: set[str] = set()

    for row in payload.read_jsonl(CORPUS_PATH):
        passages += 1
        source = str(row.get("source_id") or "")
        label = str(row.get("domain") or "")
        if source:
            ingested_sources.add(source)
        if label:
            labels.add(label)
        tally = per_label[label]
        tally.passages += 1
        if source:
            tally.sources.add(source)
        if not row.get("document_id"):
            missing_document_id += 1
        if source and not (row.get("title") and row.get("author") and row.get("source_url")):
            attribution_missing.add(source)

        rights = rights_by_key.get(str(row.get("pilot_passage_key") or ""))
        if rights is None:
            # Without a rights row the passage's standing is UNKNOWN, so it is
            # counted nowhere qualified. It is not assumed staged.
            unjoined += 1
            continue
        disposition = str(rights.get("rights_scope_disposition") or "")
        if disposition == STAGED_DISPOSITION:
            staged += 1
            tally.staged += 1
            if source:
                qualified_sources.add(source)
        elif disposition == HOLD_DISPOSITION:
            quarantined += 1
            tally.quarantined += 1
            if source:
                quarantined_sources.add(source)
        # A passage that is neither staged nor held has no defined tier; it
        # falls out of every count above rather than being bucketed by default.

        flags = row.get("quality_flags") or []
        review = str(row.get("quality_review") or "")
        if flags and review and review.upper() != "PENDING":
            evidence_verified += 1
        if rights.get("production_authorized") is True:
            serving += 1

    fully_quarantined_sources = len(ingested_sources - qualified_sources)
    extra = dict(discovered_extra or {})
    archive_files = extra.get("archive_and_legacy_tree_files")
    pearson_titles = extra.get("catalogue_only_pearson_titles")
    discovered_total: int | None = None
    if isinstance(archive_files, int) and isinstance(pearson_titles, int):
        discovered_total = declared_n + archive_files + pearson_titles

    populations = {
        "1_declared_documents": {
            "count": declared_n,
            "unit": "documents",
            "status": MEASURED,
            "rule": f"canonical_documents in {DECLARED_PATH} ({declared_shape})",
        },
        "2_discovered_documents": {
            "count": discovered_total if discovered_total is not None else declared_n,
            "unit": "records (itemized; never summed with ingested)",
            "status": MEASURED if discovered_total is not None else UNKNOWN,
            "breakdown": {
                "canonical_manifest_documents": declared_n,
                "archive_and_legacy_tree_files": archive_files,
                "catalogue_only_pearson_titles": pearson_titles,
            },
            "rule": "canonical declared PDFs + non-payload HF archive files + catalogue-only Pearson titles",
        },
        "3_ingested_documents": {
            "source_count": len(ingested_sources),
            "passage_count": passages,
            "unit": "sources / passages",
            "status": MEASURED,
            "rule": "distinct source_id and total passage rows in cumulative_passages.jsonl",
        },
        "4_rights_qualified_sources": {
            "count": len(qualified_sources),
            "unit": "sources",
            "status": MEASURED,
            "rule": f"distinct sources with >=1 passage having {STAGED_DISPOSITION}",
        },
        "5_development_staged": {
            "source_count": len(qualified_sources),
            "passage_count": staged,
            "unit": "sources / passages (staged, NOT qualified)",
            "status": MEASURED,
            "rule": f"rights_scope_disposition == {STAGED_DISPOSITION}",
        },
        "6_evidence_qualified_passages": {
            "count": evidence_verified,
            "unit": "passages",
            "status": UNMEASURED,
            "rule": "non-empty quality_flags AND quality_review not in {PENDING, NULL}",
        },
        "7_serving_eligible_passages": {
            "count": serving,
            "unit": "passages",
            "status": MEASURED,
            "rule": "production_authorized is true in the rights manifest",
        },
        "8_quarantined_passages": {
            "count": quarantined,
            "sources_with_any_hold": len(quarantined_sources),
            "fully_quarantined_sources": fully_quarantined_sources,
            "unit": "passages",
            "status": MEASURED,
            "rule": f"rights_scope_disposition == {HOLD_DISPOSITION}",
        },
    }

    tiers = {
        "declared_sources": {
            "count": declared_n,
            "unit": "documents",
            "rule": f"documents stated in {DECLARED_PATH} ({declared_shape})",
            "source": DECLARED_PATH,
            "status": MEASURED,
        },
        "ingested_sources": {
            "count": len(ingested_sources),
            "unit": "sources",
            "rule": "distinct source_id present in the passage corpus",
            "source": CORPUS_PATH,
            "status": MEASURED,
        },
        "rights_qualified_sources": {
            "count": len(qualified_sources),
            "unit": "sources",
            "rule": f"at least one passage with rights_scope_disposition == {STAGED_DISPOSITION}",
            "source": RIGHTS_PATH,
            "status": MEASURED,
        },
        "development_staged_passages": {
            "count": staged,
            "unit": "passages",
            "rule": f"rights_scope_disposition == {STAGED_DISPOSITION}; staged, not qualified",
            "source": RIGHTS_PATH,
            "status": MEASURED,
        },
        "evidence_qualified_passages": {
            "count": evidence_verified,
            "unit": "passages",
            "rule": "non-empty quality_flags AND a quality_review other than PENDING/NULL",
            "source": CORPUS_PATH,
            "status": UNMEASURED,
            "note": (
                "the release records no claim-support or entailment verdict and no populated "
                "quality_flags, so this tier is empty because the verification never happened, "
                "not because someone measured it as clean"
            ),
        },
        "serving_eligible_passages": {
            "count": serving,
            "unit": "passages",
            "rule": "production_authorized is true in the rights manifest",
            "source": RIGHTS_PATH,
            "status": MEASURED,
        },
    }

    by_label: dict[str, dict[str, Any]] = {
        label: dict(per_label[label].as_dict()) for label in sorted(per_label)
    }
    for label, summary in by_label.items():
        identity = DOMAIN_MAP.get(label)
        summary["canonical_domain"] = identity[0] if identity else None
        summary["mapping_status"] = identity[1] if identity else NO_CANONICAL_DOMAIN
        summary["approved"] = identity[2] if identity else False

    return {
        "release": dict(release),
        "funnel": [
            "declared_sources",
            "ingested_sources",
            "rights_qualified_sources",
            "development_staged_passages",
            "evidence_qualified_passages",
            "serving_eligible_passages",
        ],
        "tiers": tiers,
        "populations": populations,
        "totals": {
            "ingested_passages": passages,
            "quarantined_passages": quarantined,
            "fully_quarantined_sources": fully_quarantined_sources,
            "unjoined_passages": unjoined,
        },
        "domain_identity": domain_identity(labels),
        "by_release_label": by_label,
        "integrity": {
            "passages_missing_document_id": missing_document_id,
            "sources_missing_attribution": len(attribution_missing),
            "rights_manifest_rows": len(rights_rows),
            "passages_without_rights_row": unjoined,
            "notes": [
                "passage ids are not consistent between the corpus and the rights manifest; "
                "pilot_passage_key is the join key",
                "identity is reported per source_id and document_sha256, never per document_id",
            ],
        },
        "unresolved": [
            name
            for name, tier in tiers.items()
            if tier["status"] in (UNKNOWN, UNMEASURED) and tier["count"] == 0
        ],
    }


def render_report(provenance: dict[str, Any]) -> str:
    """Markdown block suitable for pasting into a release report."""
    release = provenance["release"]
    tiers = provenance["tiers"]
    lines = [
        "## Provenance",
        "",
        f"release `{release.get('release_id', 'UNKNOWN')}` · "
        f"library `{release.get('library_revision', 'UNKNOWN')}` · "
        f"graph `{release.get('graph_revision', 'UNKNOWN')}`",
        "",
        "| Tier | Count | Unit | Status | Rule |",
        "|---|---:|---|---|---|",
    ]
    for name in provenance["funnel"]:
        tier = tiers[name]
        lines.append(
            f"| `{name}` | {tier['count']} | {tier['unit']} | {tier['status']} | {tier['rule']} |"
        )
    populations = provenance.get("populations") or {}
    if populations:
        lines += [
            "",
            "### Eight-Population Breakdown (Phase A3)",
            "",
            "| # | Population | Count | Status | Rule |",
            "|---|---|---:|---|---|",
        ]
        for key, pop in populations.items():
            if "count" in pop:
                cnt_str = str(pop["count"])
            else:
                cnt_str = f"{pop['source_count']} sources / {pop['passage_count']} passages"
            lines.append(
                f"| `{key}` | {pop['unit']} | {cnt_str} | {pop['status']} | {pop['rule']} |"
            )
    identity = provenance["domain_identity"]
    lines += [
        "",
        f"Domains: {identity['release_label_count']} release labels against "
        f"{identity['canonical_domain_count']} canonical domains — "
        f"{identity['exact_matches']} exact, {identity['proposed_aliases_unapproved']} proposed aliases "
        f"(unapproved), {len(identity['labels_with_no_canonical_domain'])} with no canonical domain.",
        "",
        "Canonical domains with no release label: "
        + (", ".join(identity["canonical_domains_with_no_release_label"]) or "none"),
        "",
        "| Release label | Canonical domain | Mapping | Sources | Passages | Staged | Quarantined |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for label, row in provenance["by_release_label"].items():
        lines.append(
            f"| `{label}` | {row['canonical_domain'] or '—'} | {row['mapping_status']} | "
            f"{row['ingested_sources']} | {row['ingested_passages']} | "
            f"{row['development_staged_passages']} | {row['quarantined_passages']} |"
        )
    return "\n".join(lines)
