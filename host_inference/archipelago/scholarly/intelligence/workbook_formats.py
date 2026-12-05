"""Formatting, hyperlink, date, and numeric column maps for relational-v3."""

from __future__ import annotations

EXPORT_SCHEMA_VERSION = "relational-v3"
CONTRACT_VERSION = "3.0.0"
ORDERING_POLICY = "retrieval_order_non_ranked"
FORMULA_VERSION = "1.0.0"

EXCEL_MAX_SHEET_TITLE_LEN = 31
MAX_CELL_CHARS = 32000
HEADER_ROW_HEIGHT = 26
MIN_ROW_HEIGHT = 20
LINE_HEIGHT_PT = 14.5
ROW_PADDING_PT = 6
MAX_WRAP_LINES = 12
MIN_COL_WIDTH = 14
DEFAULT_COL_WIDTH = 20
WIDE_COL_WIDTH = 34
EXTRA_WIDE_COL_WIDTH = 44
MAX_COL_WIDTH = 48
WRAP_WIDTH_PADDING = 2
MIN_WRAP_COL_WIDTH = 12
URL_PREFIXES = ("https://", "http://")
DATE_FORMAT = "yyyy-mm-dd"
INT_FORMAT = "#,##0"
YEAR_FORMAT = "0"
FLOAT_FORMAT = "0.00"
PRECISE_FLOAT_FORMAT = "0.000"
PCT_FORMAT = "0.0%"

LINK_COLUMN_NAMES: dict[str, tuple[str, ...]] = {
    "Papers": (
        "preprint_published_link",
        "doi",
        "official_url",
        "oa_pdf_url",
        "google_scholar_url",
    ),
    "Authors": ("orcid", "openalex_id", "homepage_url", "google_scholar_url"),
    "Venues": ("homepage_url",),
    "Institutions": ("website_url",),
    "Methods and Datasets": ("source_url",),
    "Research Artifacts": ("artifact_url_or_id",),
    "Provenance and Field Status": ("source_url",),
}

DATE_COLUMN_NAMES: dict[str, tuple[str, ...]] = {
    "Papers": ("publication_date", "first_online_date"),
}

WRAP_COLUMN_NAMES: frozenset[str] = frozenset(
    {
        "Paper Title",
        "abstract",
        "keywords",
        "research_domains",
        "okf_relations_summary",
        "aliases",
        "current_affiliations",
        "historical_affiliations",
        "subject_domains",
        "yearly_output_summary",
        "collaboration_network_summary",
        "citations_by_year_json",
        "publications_by_year_json",
        "citation_contexts_summary",
        "citation_intents_summary",
        "cited_title",
        "citation_context",
        "evidence_text",
        "hyperparameters_seeds_hardware",
        "reproducibility_notes",
        "value_summary",
        "formula_inputs_json",
        "issue_summary",
        "description",
        "mathematical_definition",
        "separation_and_conflation_rule",
        "missing_data_policy",
    }
)

WIDE_COLUMN_NAMES: frozenset[str] = WRAP_COLUMN_NAMES - frozenset(
    {"keywords", "aliases", "citation_intents_summary"}
)

INT_COLUMN_FORMATS: dict[str, str] = {
    "collection_order": YEAR_FORMAT,
    "year": YEAR_FORMAT,
    "reference_count": INT_FORMAT,
    "primary_citation_count": INT_FORMAT,
    "author_position": YEAR_FORMAT,
    "paper_count_in_run": INT_FORMAT,
    "publication_count": INT_FORMAT,
    "citation_count": INT_FORMAT,
    "institution_h_index": YEAR_FORMAT,
    "total_citations": INT_FORMAT,
    "citations_last_1y": INT_FORMAT,
    "citations_last_3y": INT_FORMAT,
    "citations_last_5y": INT_FORMAT,
    "influential_citations": INT_FORMAT,
    "self_citations": INT_FORMAT,
    "non_self_citations": INT_FORMAT,
    "h_index": YEAR_FORMAT,
    "i10_index": YEAR_FORMAT,
    "i20_index": YEAR_FORMAT,
    "i100_index": YEAR_FORMAT,
    "g_index": YEAR_FORMAT,
    "total_publications": INT_FORMAT,
    "max_citations": INT_FORMAT,
    "pubs_last_1y": INT_FORMAT,
    "pubs_last_3y": INT_FORMAT,
    "pubs_last_5y": INT_FORMAT,
    "cits_last_1y": INT_FORMAT,
    "cits_last_3y": INT_FORMAT,
    "cits_last_5y": INT_FORMAT,
    "first_publication_year": YEAR_FORMAT,
    "career_duration_years": YEAR_FORMAT,
    "highly_cited_count": INT_FORMAT,
    "highly_cited_threshold": YEAR_FORMAT,
    "first_author_count": INT_FORMAT,
    "last_author_count": INT_FORMAT,
    "corresponding_author_count": INT_FORMAT,
    "distinct_collaborators": INT_FORMAT,
    "international_collaborations": INT_FORMAT,
    "inventory_size": INT_FORMAT,
    "expected_size": INT_FORMAT,
    "venue_h_index": YEAR_FORMAT,
    "venue_i10_index": YEAR_FORMAT,
    "sjr_year": YEAR_FORMAT,
    "jcr_year": YEAR_FORMAT,
    "gs_h5_index": YEAR_FORMAT,
    "gs_h5_median": YEAR_FORMAT,
    "acceptance_edition_year": YEAR_FORMAT,
    "reporting_year": YEAR_FORMAT,
    "attempts": INT_FORMAT,
    "successes": INT_FORMAT,
    "pending_count": INT_FORMAT,
}

FLOAT_COLUMN_FORMATS: dict[str, str] = {
    "citations_per_year": FLOAT_FORMAT,
    "citation_velocity": FLOAT_FORMAT,
    "citation_acceleration": FLOAT_FORMAT,
    "fwci": FLOAT_FORMAT,
    "field_normalized_percentile": FLOAT_FORMAT,
    "m_quotient": PRECISE_FLOAT_FORMAT,
    "e_index": FLOAT_FORMAT,
    "mean_citations": FLOAT_FORMAT,
    "median_citations": FLOAT_FORMAT,
    "field_normalized_impact": FLOAT_FORMAT,
    "coverage": PCT_FORMAT,
    "openalex_2yr_mean_citedness": PRECISE_FLOAT_FORMAT,
    "official_jif": PRECISE_FLOAT_FORMAT,
    "five_year_jif": PRECISE_FLOAT_FORMAT,
    "CiteScore": FLOAT_FORMAT,
    "sjr": PRECISE_FLOAT_FORMAT,
    "snip": PRECISE_FLOAT_FORMAT,
    "acceptance_rate": PCT_FORMAT,
    "extraction_confidence": PRECISE_FLOAT_FORMAT,
}
