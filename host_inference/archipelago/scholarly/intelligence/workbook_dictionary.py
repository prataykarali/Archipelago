"""Data Dictionary Block A (Run Snapshot), Block B (Sheet Aliases), Block C (Columns)."""

from __future__ import annotations

from typing import Any

from .workbook_schema import (
    CONTRACT_VERSION,
    EXPORT_SCHEMA_VERSION,
    FLOAT_COLUMN_FORMATS,
    INT_COLUMN_FORMATS,
    ORDERING_POLICY,
    RELATIONAL_HEADERS,
    SHEET_ALIASES,
)

FOREIGN_KEY_TARGETS: dict[str, str] = {
    "paper_id": "Papers.paper_id",
    "citing_paper_id": "Papers.paper_id",
    "cited_paper_id_in_run": "Papers.paper_id",
    "author_id": "Authors.author_id",
    "venue_id": "Venues.venue_id",
    "institution_id": "Institutions.institution_id",
}

NON_NULLABLE_COLUMNS: frozenset[str] = frozenset(
    {
        "run_id",
        "paper_id",
        "collection_order",
        "Paper Title",
        "author_id",
        "full_name",
        "author_position",
        "venue_id",
        "venue_name",
        "institution_id",
        "institution_name",
        "provider",
        "field_status",
        "entity_type",
        "entity_id",
        "field_name",
        "section",
        "metric_id",
    }
)

COLUMN_DESCRIPTIONS: dict[str, str] = {
    "run_id": "Stable snapshot identifier for this discovery run.",
    "paper_id": "Canonical paper identifier preserved across all relational tabs.",
    "collection_order": "1-based retrieval position preserved without ranking or score sorting.",
    "Paper Title": "Paper title in retrieval order (sanitized against spreadsheet formulas).",
    "primary_citation_count": "Single-provider citation count (never blended across providers).",
    "primary_citation_provider": "Attribution provider for primary_citation_count.",
    "citation_status": "Explicit 13-status FieldStatus code for primary_citation_count.",
    "author_id": "Stable canonical author identifier (OpenAlex, ORCID hash, S2, or unverified).",
    "venue_id": "Stable canonical venue identifier (OpenAlex source ID or normalized name hash).",
    "institution_id": "Stable institution identifier (ROR, OpenAlex ID, or normalized name hash).",
    "openalex_2yr_mean_citedness": "OpenAlex 2-year mean citedness (never conflated with Clarivate JIF).",
    "official_jif": "Clarivate Journal Impact Factor (LICENSE_RESTRICTED unless authorized).",
    "CiteScore": "Scopus CiteScore (LICENSE_RESTRICTED unless authorized).",
    "sjr_quartile": "SCImago SJR quartile (kept strictly separate from JCR quartile).",
    "jcr_quartile": "Clarivate JCR quartile (kept strictly separate from SJR quartile).",
    "claim_kind": "Distinguishes reported_claim vs independently_verified extraction items.",
    "field_status": "One of the 13 canonical FieldStatus enum values.",
}

BOOLEAN_COLUMNS: frozenset[str] = frozenset(
    {
        "independently_verified",
        "conflict_flag",
        "retry_eligible",
        "scopus_indexed",
        "wos_indexed",
    }
)


def _column_type(column: str) -> str:
    if column in INT_COLUMN_FORMATS:
        return "integer"
    if column in FLOAT_COLUMN_FORMATS:
        return "float"
    if column.startswith("is_") or column in BOOLEAN_COLUMNS:
        return "boolean"
    if column.endswith("_date"):
        return "date"
    if column.endswith(("_at", "_timestamp")):
        return "timestamp"
    if column.endswith("_json"):
        return "json"
    if column.endswith(("_url", "_link")) or column == "artifact_url_or_id":
        return "url"
    return "string"


def _status_rule(column: str) -> str:
    if column in INT_COLUMN_FORMATS or column in FLOAT_COLUMN_FORMATS:
        return "0/0.0 emitted only when status in {VERIFIED, DERIVED}; else blank"
    if column == "field_status" or column.endswith("_status"):
        return "Must be one of 13 canonical FieldStatus enum values"
    return "Sanitized against formula prefixes (=,+,-,@,\\t,\\r); no silent placeholder"


def build_data_dictionary_rows(
    run_id: str,
    topic: str,
    retrieved_at: str,
    counts: dict[str, int],
) -> list[list[Any]]:
    """Build Block A (Run Snapshot), Block B (Sheet Aliases), and Block C (Column Dictionary)."""
    rows: list[list[Any]] = []
    snapshot_items = (
        ("run_id", run_id, "Unique identifier for the exported research run snapshot."),
        ("topic", topic, "Original query topic for this non-ranked research collection."),
        ("snapshot_timestamp", retrieved_at, "UTC ISO-8601 timestamp when the run was captured."),
        ("export_schema", EXPORT_SCHEMA_VERSION, "Relational workbook schema identifier."),
        ("contract_version", CONTRACT_VERSION, "Archipelago scholarly contract version."),
        ("ordering_policy", ORDERING_POLICY, "Papers preserve retrieval order without scores."),
        ("paper_count", str(counts.get("papers", 0)), "Total papers in the Papers sheet."),
        ("author_count", str(counts.get("authors", 0)), "Total deduplicated canonical authors."),
        ("venue_count", str(counts.get("venues", 0)), "Total deduplicated venues."),
        (
            "institution_count",
            str(counts.get("institutions", 0)),
            "Total deduplicated institutions.",
        ),
        (
            "enrichment_pending_count",
            str(counts.get("enrichment_pending", 0)),
            "Entities queued or awaiting additional provider enrichment.",
        ),
    )
    for key, val, desc in snapshot_items:
        rows.append(["Run Snapshot", key, val, "snapshot_metadata", "NO", None, "VERIFIED", desc])

    for canonical_name, tab_name, reason in SHEET_ALIASES:
        rows.append(
            [
                "Sheet Aliases",
                canonical_name,
                tab_name,
                "sheet_alias",
                "NO",
                tab_name,
                "excel_31_char_compliant",
                reason,
            ]
        )

    for sheet_name, columns in RELATIONAL_HEADERS.items():
        for column in columns:
            nullable = "NO" if column in NON_NULLABLE_COLUMNS else "YES"
            fk = FOREIGN_KEY_TARGETS.get(column)
            desc = COLUMN_DESCRIPTIONS.get(
                column, f"{sheet_name} column '{column}' ({_column_type(column)})."
            )
            rows.append(
                [
                    "Column Dictionary",
                    sheet_name,
                    column,
                    _column_type(column),
                    nullable,
                    fk,
                    _status_rule(column),
                    desc,
                ]
            )
    return rows
