"""In-memory M4 relational-v3 workbook builder for harness smoke tests."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import Any

import openpyxl

from archipelago.scholarly.contracts.field_status import FieldStatus
from tests.e2e_v2.fixtures_scholarly import (
    OA_VENUE_MEAN_CITEDNESS,
    SAMPLE_ORCID,
    TEN_AUTHOR_DOI,
)


def build_valid_r3_workbook_bytes() -> bytes:
    """Synthesize a compliant 16-sheet M4 relational-v3 workbook in memory."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    now_iso = datetime.now(UTC).isoformat()
    ver = FieldStatus.VERIFIED.value
    der = FieldStatus.DERIVED.value
    lic_r = FieldStatus.LICENSE_RESTRICTED.value
    specs: tuple[tuple[str, list[str], list[Any]], ...] = (
        (
            "Papers",
            [
                "paper_id",
                "Paper Title",
                "doi",
                "primary_citation_count",
                "citation_status",
                "retrieved_at",
            ],
            ["W1001", "'=CMD('calc')", TEN_AUTHOR_DOI, 0, ver, now_iso],
        ),
        ("Authors", ["author_id", "full_name", "orcid"], ["A1", "Élodie Müller", SAMPLE_ORCID]),
        (
            "Paper-Author Relationships",
            ["paper_id", "author_id", "author_position"],
            ["W1001", "A1", 1],
        ),
        (
            "Venues",
            ["venue_id", "venue_name", "is_in_doaj"],
            ["S1001", "Journal of Deterministic Scientometrics", True],
        ),
        (
            "Institutions",
            ["institution_id", "ror_id", "institution_name", "publication_count", "field_status"],
            ["I2001", "https://ror.org/02jx3x895", "Archipelago Institute", 12, ver],
        ),
        (
            "Citation Metrics",
            ["paper_id", "provider", "total_citations", "field_status"],
            ["W1001", "openalex", 0, ver],
        ),
        ("Citation Relationships", ["citing_paper_id", "cited_work_ref"], ["W1002", "W1001"]),
        (
            "Author Bibliometrics",
            ["author_id", "h_index", "i10_index", "i20_index", "i100_index", "field_status"],
            ["A1", 6, 4, 1, 0, der],
        ),
        (
            "Venue Bibliometrics",
            [
                "venue_id",
                "openalex_2yr_mean_citedness",
                "openalex_2yr_citedness_status",
                "official_jif_status",
            ],
            ["S1001", OA_VENUE_MEAN_CITEDNESS, ver, lic_r],
        ),
        (
            "Methods and Datasets",
            ["paper_id", "item_name", "claim_kind", "evidence_text"],
            ["W1001", "SciBench-2025", "independently_verified", "seed 42"],
        ),
        (
            "Research Artifacts",
            ["paper_id", "artifact_url_or_id", "artifact_license"],
            ["W1001", "https://example.org/repo", "CC-BY-4.0"],
        ),
        (
            "Funding and Grants",
            ["paper_id", "funder_name", "award_id"],
            ["W1001", "Open Science Fund", "OSF-42"],
        ),
        (
            "Provenance and Field Status",
            ["entity_type", "entity_id", "field_name", "value_summary", "field_status", "provider"],
            ["paper", "W1001", "total_citations", "0", ver, "openalex"],
        ),
        (
            "Provider Health & Errors",
            ["provider", "scope_type", "health_status", "attempts", "successes", "pending_count"],
            ["openalex", "provider", "live", 1, 1, 0],
        ),
        (
            "Data Dictionary",
            [
                "section",
                "sheet_name",
                "column_name",
                "data_type",
                "nullable",
                "foreign_key_target",
                "status_rule",
                "description",
            ],
            [
                "Run Snapshot",
                "snapshot_timestamp",
                now_iso,
                "snapshot_metadata",
                "NO",
                None,
                ver,
                "UTC timestamp",
            ],
        ),
        (
            "Metric Definitions",
            ["metric_id", "formula_version", "mathematical_definition"],
            ["h_index", "1.0.0", "Largest h with >=h papers >=h cites"],
        ),
    )
    for title, hdrs, row in specs:
        ws = wb.create_sheet(title=title)
        ws.append(hdrs)
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
