"""Machine-readable registry of all 83 Archipelago Blue bibliometric metrics.

Every metric records its definition, unit, formula, primary and fallback
sources, applicability, required inventory completeness, licensing
restrictions, cache TTL, validation tests, and acquisition status.
Licensed sources remain unpopulated until authorized credentials or a
redistributable dataset are supplied.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .bibliometric_schema import SHEET_METRICS

TTL_7D = 7 * 86_400
TTL_30D = 30 * 86_400
TTL_90D = 90 * 86_400


@dataclass(frozen=True)
class MetricSpec:
    """Formal specification for one bibliometric export column."""

    sheet: str
    name: str
    definition: str
    unit: str
    formula: str
    primary_source: str
    fallback_sources: tuple[str, ...]
    applicability: str
    required_inventory_completeness: str
    licensing_restrictions: str
    cache_ttl_seconds: int
    validation_tests: tuple[str, ...]
    missing_status: str
    acquisition_status: str = "implemented"
    external_blocker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        data = asdict(self)
        data["fallback_sources"] = list(self.fallback_sources)
        data["validation_tests"] = list(self.validation_tests)
        return data


def _spec(
    sheet: str,
    name: str,
    definition: str,
    unit: str,
    formula: str,
    primary_source: str,
    fallback_sources: tuple[str, ...],
    applicability: str,
    completeness: str,
    licensing: str,
    ttl: int,
    tests: tuple[str, ...],
    missing_status: str,
    acquisition_status: str = "implemented",
    external_blocker: str | None = None,
) -> tuple[str, MetricSpec]:
    return (
        name,
        MetricSpec(
            sheet=sheet,
            name=name,
            definition=definition,
            unit=unit,
            formula=formula,
            primary_source=primary_source,
            fallback_sources=fallback_sources,
            applicability=applicability,
            required_inventory_completeness=completeness,
            licensing_restrictions=licensing,
            cache_ttl_seconds=ttl,
            validation_tests=tests,
            missing_status=missing_status,
            acquisition_status=acquisition_status,
            external_blocker=external_blocker,
        ),
    )


_A = "AUTHORS"
_V = "PUBLICATIONS"
_P = "PAPERS"
_CC0 = "Open data (CC0 / public API)"
_LIC_JCR = "Clarivate JCR institutional license required"
_LIC_SCOPUS = "Elsevier Scopus API / dataset license required"
_LIC_SCIMAGO = "SCImago / Scopus permitted dataset import"
_LIC_CWTS = "CWTS Journal Indicators open dataset import (CC-BY / permitted)"
_LIC_ALT = "Altmetric API key / license required"
_LIC_MENDELEY = "Mendeley OAuth client credentials required"
_LIC_DIM = "Dimensions API / institutional license required"
_LIC_INCITES = "Clarivate InCites institutional license required"

AUTHOR_SPECS: dict[str, MetricSpec] = dict(
    [
        _spec(_A, "h-index", "Largest h such that h publications have at least h citations.", "count", "max{h : c_(h) >= h}", "OpenAlex", ("Semantic Scholar",), "Global provider profile; excludes fragmented/unresolved profiles from default rankings", "author_profile_or_complete_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "i10-index", "Count of publications with at least 10 citations.", "count", "sum(1 for c in citations if c >= 10)", "OpenAlex", (), "Global provider profile; excludes fragmented/unresolved profiles from default rankings", "author_profile_or_complete_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "i20-index", "Count of publications with at least 20 citations.", "count", "sum(1 for c in citations if c >= 20)", "OpenAlex", (), "All identified authors", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "i50-index", "Count of publications with at least 50 citations.", "count", "sum(1 for c in citations if c >= 50)", "OpenAlex", (), "All identified authors", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "i100-index", "Count of publications with at least 100 citations.", "count", "sum(1 for c in citations if c >= 100)", "OpenAlex", (), "All identified authors", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "g-index", "Largest g such that top g cited publications together have >= g^2 citations.", "count", "max{g : sum_{i=1..g} c_(i) >= g^2}", "OpenAlex", (), "Authors with complete work inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "e-index", "Square root of excess citations inside the h-core beyond h^2.", "index", "sqrt(max(0, sum_{i=1..h} c_(i) - h^2))", "OpenAlex", (), "Authors with complete work inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "m-quotient", "Author h-index divided by career duration in years.", "index/year", "h / career_duration_years", "OpenAlex", (), "Authors with dated complete inventory", "complete_dated_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "h5-index", "h-index restricted to publications from the last 5 completed calendar years.", "count", "max{h : c_(h, 5y) >= h}", "OpenAlex", (), "Authors with dated complete inventory", "complete_dated_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Total citations", "Total citation count across the author's indexed works.", "count", "sum(cited_by_count)", "OpenAlex", ("Semantic Scholar",), "All identified authors", "author_profile_or_complete_inventory", _CC0, TTL_30D, ("test_author_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Total publications", "Total number of indexed works authored.", "count", "count(works)", "OpenAlex", ("Semantic Scholar",), "All identified authors", "author_profile_or_complete_inventory", _CC0, TTL_30D, ("test_author_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Citations (1 year)", "Citations received in the most recent completed calendar year.", "count", "counts_by_year[Y-1]", "OpenAlex", (), "Global provider profile (completed calendar year Y-1)", "author_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Citations (3 years)", "Citations received across the last 3 completed calendar years.", "count", "sum(counts_by_year[Y-3..Y-1])", "OpenAlex", (), "Global provider profile (completed calendar years Y-3..Y-1)", "author_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Citations (5 years)", "Citations received across the last 5 completed calendar years.", "count", "sum(counts_by_year[Y-5..Y-1])", "OpenAlex", (), "Global provider profile (completed calendar years Y-5..Y-1)", "author_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Mean citations", "Arithmetic mean citations per publication.", "citations/paper", "total_citations / total_publications", "OpenAlex", (), "Global provider profile with >= 1 publication", "author_profile_or_complete_inventory", _CC0, TTL_30D, ("test_author_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Median citations", "Median citation count across the author's complete publication inventory.", "citations", "median(citations)", "OpenAlex", (), "Authors with >= 1 publication in complete inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Maximum citations", "Highest citation count among the author's publications.", "citations", "max(citations)", "OpenAlex", (), "Authors with >= 1 publication", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Citation velocity", "Mean annual citations over the last 3 completed calendar years.", "citations/year", "citations_3y / 3", "OpenAlex", (), "Global provider profile", "author_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "Citation acceleration", "Year-over-year change in annual citations between Y-1 and Y-2.", "citations/year^2", "counts_by_year[Y-1] - counts_by_year[Y-2]", "OpenAlex", (), "Global provider profile", "author_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_A, "FWCI", "Mean OpenAlex Field-Weighted Citation Impact across works with reported FWCI in complete inventory.", "ratio", "mean(work.fwci for work in complete_inventory if work.fwci is not None)", "OpenAlex", (), "Authors with complete inventory containing work FWCI", "complete_work_inventory", _CC0, TTL_30D, ("test_author_extended_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Self-citation rate", "Percentage of author's incoming citations classified as author self-citations.", "percent", "100 * author_self_citations / author_classified_incoming_citations", "OpenCitations", (), "Authors with complete classified incoming citation graph", "complete_author_citation_graph", _CC0, TTL_30D, ("test_self_citation_separation",), "INSUFFICIENT_SOURCE_DATA", "external_blocker", "Requires complete incoming citation-edge classification across all author works (not approximated by internal work-to-work edges)."),
        _spec(_A, "Non-self citations", "Count of incoming citations to the author's works excluding author self-citations.", "count", "author_classified_incoming_citations - author_self_citations", "OpenCitations", (), "Authors with complete classified incoming citation graph", "complete_author_citation_graph", _CC0, TTL_30D, ("test_self_citation_separation",), "INSUFFICIENT_SOURCE_DATA", "external_blocker", "Requires complete incoming citation-edge classification across all author works."),
        _spec(_A, "Career duration", "Inclusive span in years from first publication year to observation year.", "years", "as_of_year - min(publication_year) + 1", "OpenAlex", (), "Authors with complete dated inventory", "complete_dated_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Publications per year", "Total publications divided by inclusive career duration in years.", "papers/year", "total_publications / career_duration_years", "OpenAlex", (), "Authors with complete dated inventory", "complete_dated_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Co-author count", "Count of distinct stable co-author IDs across the author's complete work inventory.", "count", "len(union(work.coauthor_ids) - {author_id})", "OpenAlex", (), "Authors with complete work inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_author_extended_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "First-author paper count", "Count of works in complete inventory where author holds first position.", "count", "sum(1 for w in complete_inventory if w.is_first_author)", "OpenAlex", (), "Authors with complete work inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_author_extended_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Corresponding-author paper count", "Count of works in complete inventory where author is flagged as corresponding author.", "count", "sum(1 for w in complete_inventory if w.is_corresponding)", "OpenAlex", (), "Authors with complete work inventory with correspondence flags", "complete_work_inventory", _CC0, TTL_30D, ("test_author_extended_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_A, "Uncited paper percentage", "Percentage of works in complete inventory with zero observed citations.", "percent", "100 * count(c == 0) / total_publications", "OpenAlex", (), "Authors with >= 1 publication in complete inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_author_indices_complete_inventory",), "INSUFFICIENT_SOURCE_DATA"),
    ]
)

PUBLICATION_SPECS: dict[str, MetricSpec] = dict(
    [
        _spec(_V, "Journal Impact Factor (JIF)", "Clarivate Journal Citation Reports 2-year Journal Impact Factor.", "ratio", "official_jcr_jif(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import via scripts/import_venue_metrics.py."),
        _spec(_V, "Five-year Impact Factor", "Clarivate Journal Citation Reports 5-year Journal Impact Factor.", "ratio", "official_jcr_5yr_jif(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
        _spec(_V, "CiteScore", "Scopus 4-year citation-to-document ratio for serial titles.", "ratio", "official_scopus_citescore(issn, year)", "Scopus", (), "Scopus-indexed serials", "authorized_dataset_import", _LIC_SCOPUS, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Scopus API key or dataset import."),
        _spec(_V, "CiteScore Percentile", "Scopus CiteScore percentile within subject category.", "percentile", "official_scopus_citescore_percentile(issn, category, year)", "Scopus", (), "Scopus-indexed serials", "authorized_dataset_import", _LIC_SCOPUS, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Scopus API key or dataset import."),
        _spec(_V, "SJR", "SCImago Journal Rank weighted prestige indicator.", "index", "official_sjr(issn, year)", "SCImago", ("Scopus",), "SCImago/Scopus-indexed journals", "authorized_dataset_import", _LIC_SCIMAGO, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "implemented", "Populate via scripts/import_venue_metrics.py from permitted SCImago CSV."),
        _spec(_V, "SNIP", "CWTS Source Normalized Impact per Paper.", "ratio", "official_cwts_snip(issn, year)", "CWTS", ("Scopus",), "CWTS/Scopus-indexed journals", "authorized_dataset_import", _LIC_CWTS, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "implemented", "Populate via scripts/import_venue_metrics.py from CWTS Journal Indicators."),
        _spec(_V, "Eigenfactor Score", "Clarivate JCR network-weighted journal importance score.", "score", "official_jcr_eigenfactor(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
        _spec(_V, "Normalized Eigenfactor Score", "Eigenfactor normalized so the average JCR journal equals 1.0.", "ratio", "official_jcr_norm_eigenfactor(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
        _spec(_V, "Article Influence Score", "Mean influence of each journal article over the first 5 years post-publication.", "score", "official_jcr_ais(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
        _spec(_V, "Immediacy Index", "Average citations received in the same calendar year as publication.", "ratio", "official_jcr_immediacy(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
        _spec(_V, "h-index", "Venue h-index across indexed works.", "count", "source.summary_stats.h_index or complete_inventory_h", "OpenAlex", (), "Whole-source indicator for peer-reviewed journals and conferences (N/A for preprint repositories)", "source_profile_or_complete_inventory", _CC0, TTL_30D, ("test_publication_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "h5-index", "Venue h-index restricted to works published in the last 5 completed years.", "count", "max{h : c_(h, 5y) >= h}", "OpenAlex", (), "Venues with complete 5-year inventory", "complete_dated_inventory", _CC0, TTL_30D, ("test_publication_inventory_metrics",), "SOURCE_NOT_ACCESSIBLE"),
        _spec(_V, "h5-median", "Median citations of publications making up the venue h5-core.", "citations", "median(top_h5_citations_5y)", "OpenAlex", (), "Venues with complete 5-year inventory and h5 > 0", "complete_dated_inventory", _CC0, TTL_30D, ("test_publication_inventory_metrics",), "SOURCE_NOT_ACCESSIBLE"),
        _spec(_V, "i10-index", "Count of venue publications with at least 10 citations.", "count", "source.summary_stats.i10_index or complete_inventory_i10", "OpenAlex", (), "Whole-source indicator for peer-reviewed journals and conferences", "source_profile_or_complete_inventory", _CC0, TTL_30D, ("test_publication_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "i100-index", "Count of venue publications with at least 100 citations.", "count", "openalex_filter_count(source_id, cited_by_count:>99) or complete_inventory_i100", "OpenAlex", (), "Whole-source indicator for peer-reviewed journals and conferences", "source_aggregate_or_complete_inventory", _CC0, TTL_30D, ("test_venue_aggregate_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "g-index", "Largest g such that top g cited venue works together have >= g^2 citations.", "count", "max{g : sum_{i=1..g} c_(i) >= g^2}", "OpenAlex", (), "Venues with complete citation inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_publication_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_V, "Journal Quartile (1–4)", "Numeric quartile rank (1=Q1 .. 4=Q4) in primary subject category.", "quartile", "official_quartile_num(issn, year)", "SCImago", ("Scopus", "Clarivate JCR"), "Ranked journals", "authorized_dataset_import", _LIC_SCIMAGO, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "implemented", "Populate via scripts/import_venue_metrics.py from SCImago/Scopus/JCR."),  # noqa: RUF001
        _spec(_V, "Citation Percentile", "Subject-category citation percentile for the venue.", "percentile", "official_scopus_percentile(issn, year)", "Scopus", ("CWTS",), "Indexed journals", "authorized_dataset_import", _LIC_SCOPUS, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Scopus/CWTS dataset import."),
        _spec(_V, "Total citations", "Total citations received by all indexed works in the venue.", "count", "source.cited_by_count", "OpenAlex", (), "Whole-source indicator for peer-reviewed journals and conferences", "source_profile_or_complete_inventory", _CC0, TTL_30D, ("test_publication_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "Total publications", "Total indexed works published in the venue.", "count", "source.works_count", "OpenAlex", (), "Whole-source indicator for peer-reviewed journals and conferences", "source_profile_or_complete_inventory", _CC0, TTL_30D, ("test_publication_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "Mean citations per paper", "Total venue citations divided by total venue publications.", "citations/paper", "total_citations / total_publications", "OpenAlex", (), "Whole-source indicator for peer-reviewed venues with >= 1 publication", "source_profile_or_complete_inventory", _CC0, TTL_30D, ("test_publication_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "Median citations per paper", "Median citation count across complete venue publication inventory.", "citations", "median(citations)", "OpenAlex", (), "Venues with complete citation inventory", "complete_work_inventory", _CC0, TTL_30D, ("test_publication_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_V, "Two-year mean citedness", "OpenAlex 2-year mean citedness (explicitly distinct from Clarivate JIF).", "ratio", "source.summary_stats.2yr_mean_citedness", "OpenAlex", (), "Whole-source indicator for peer-reviewed journals and conferences (not JIF)", "source_profile", _CC0, TTL_30D, ("test_publication_profile_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "Acceptance rate (%)", "Official published acceptance rate percentage for venue/edition.", "percent", "official_venue_acceptance_rate(venue, year)", "Publisher/Conference", (), "Conferences and journals publishing official acceptance stats", "authorized_dataset_import", "Public official proceedings/publisher report", TTL_90D, ("test_venue_registry_metrics",), "NOT_PUBLICLY_REPORTED", "external_blocker", "No universal open API; requires official venue-edition dataset import."),
        _spec(_V, "Self-citation rate (%)", "Percentage of incoming venue citations originating from the same venue.", "percent", "100 * venue_self_citations / venue_classified_incoming_citations", "OpenCitations", ("CWTS",), "Venues with complete journal_sc edge classification or CWTS import", "complete_venue_citation_graph", _CC0, TTL_90D, ("test_self_citation_separation",), "NOT_PUBLICLY_REPORTED", "external_blocker", "Requires venue-level journal_sc citation graph or authorized CWTS/JCR import."),
        _spec(_V, "FWCI", "Mean Field-Weighted Citation Impact across complete venue work inventory.", "ratio", "mean(work.fwci for work in complete_inventory if work.fwci is not None)", "OpenAlex", (), "Venues with complete inventory containing work FWCI", "complete_work_inventory", _CC0, TTL_30D, ("test_publication_inventory_metrics",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_V, "Cited publication percentage", "Percentage of venue works with at least 1 observed citation.", "percent", "100 * cited_works / total_works", "OpenAlex", (), "Peer-reviewed journals and conferences", "source_aggregate_or_complete_inventory", _CC0, TTL_30D, ("test_venue_aggregate_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "Uncited publication percentage", "Percentage of venue works with zero observed citations.", "percent", "100 * uncited_works / total_works", "OpenAlex", (), "Peer-reviewed journals and conferences", "source_aggregate_or_complete_inventory", _CC0, TTL_30D, ("test_venue_aggregate_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_V, "Cited half-life", "Median age in years of venue articles cited in the JCR year.", "years", "official_jcr_cited_half_life(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
        _spec(_V, "Citing half-life", "Median age in years of references cited by venue articles in the JCR year.", "years", "official_jcr_citing_half_life(issn, year)", "Clarivate JCR", (), "JCR-indexed journals", "authorized_dataset_import", _LIC_JCR, TTL_90D, ("test_venue_registry_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate JCR license/import."),
    ]
)

PAPER_SPECS: dict[str, MetricSpec] = dict(
    [
        _spec(_P, "Total citation count", "Single-provider observed total citation count for the work.", "count", "provider_citation_count", "OpenAlex", ("Semantic Scholar", "Crossref", "Europe PMC"), "All indexed works", "paper_metadata", _CC0, TTL_7D, ("test_paper_core_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Influential citation count", "Semantic Scholar count of highly influential citations.", "count", "s2.influentialCitationCount", "Semantic Scholar", (), "DOI/arXiv/PMID-matched works (Semantic Scholar-specific; never substituted with OpenAlex)", "paper_s2_batch", "Semantic Scholar API terms", TTL_7D, ("test_paper_s2_enrichment",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Non-self citation count", "OpenCitations incoming citation edges with author_sc=no.", "count", "count(edge.author_sc == 'no') when incoming == total", "OpenCitations", (), "DOI-indexed works with verified matching citation universe", "complete_paper_opencitations", _CC0, TTL_30D, ("test_self_citation_separation",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_P, "Self-citation count", "OpenCitations incoming citation edges with author_sc=yes.", "count", "count(edge.author_sc == 'yes') when incoming == total", "OpenCitations", (), "DOI-indexed works with verified matching citation universe", "complete_paper_opencitations", _CC0, TTL_30D, ("test_self_citation_separation",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_P, "Self-citation rate (%)", "Percentage of classified OpenCitations incoming edges flagged author_sc=yes.", "percent", "100 * self_citations / (self_citations + non_self_citations)", "OpenCitations", (), "DOI-indexed works with >= 1 classified edge in matching universe", "complete_paper_opencitations", _CC0, TTL_30D, ("test_self_citation_separation",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_P, "Reference count", "Number of outgoing bibliographic references cited by the paper.", "count", "len(referenced_works) or reference_count", "OpenAlex", ("Crossref", "Semantic Scholar"), "All indexed works", "paper_metadata", _CC0, TTL_30D, ("test_paper_core_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Citations (1 year)", "Citations received by the work in the last completed calendar year.", "count", "counts_by_year[Y-1]", "OpenAlex", (), "OpenAlex-matched works (completed calendar year Y-1)", "paper_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Citations (3 years)", "Citations received by the work across the last 3 completed calendar years.", "count", "sum(counts_by_year[Y-3..Y-1])", "OpenAlex", (), "OpenAlex-matched works (completed calendar years Y-3..Y-1)", "paper_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Citations (5 years)", "Citations received by the work across the last 5 completed calendar years.", "count", "sum(counts_by_year[Y-5..Y-1])", "OpenAlex", (), "OpenAlex-matched works (completed calendar years Y-5..Y-1)", "paper_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Citations per year", "Total citations divided by inclusive years since publication.", "citations/year", "total_citations / ((snapshot_date - first_public_date).days / 365.25) or total_citations / (Y - first_year + 1)", "OpenAlex", ("Semantic Scholar", "Crossref"), "Dated works whose citation history does not precede exposure start without verified version family", "paper_metadata", _CC0, TTL_7D, ("test_paper_core_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Citation velocity", "Mean annual citations over the last 3 completed calendar years.", "citations/year", "citations_3y / 3", "OpenAlex", (), "OpenAlex-matched works", "paper_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Citation acceleration", "Year-over-year change in annual citations between Y-1 and Y-2.", "citations/year^2", "counts_by_year[Y-1] - counts_by_year[Y-2]", "OpenAlex", (), "OpenAlex-matched works", "paper_counts_by_year", _CC0, TTL_7D, ("test_recent_citation_windows",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "FWCI", "OpenAlex Field-Weighted Citation Impact for the work.", "ratio", "work.fwci", "OpenAlex", (), "Published articles/reviews in calibrated years/fields (not applicable to preprints)", "paper_metadata", _CC0, TTL_7D, ("test_paper_core_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "RCR", "NIH iCite Relative Citation Ratio for PubMed-indexed biomedical works.", "ratio", "icite.relative_citation_ratio", "NIH iCite", ("Dimensions",), "PubMed-indexed biomedical papers with verified PMID", "paper_pmid_icite", "NIH Public Domain", TTL_30D, ("test_icite_rcr_and_pmid_resolution",), "NOT_APPLICABLE"),
        _spec(_P, "CNCI", "Clarivate InCites Category Normalized Citation Impact.", "ratio", "incites.cnci(doi)", "Clarivate InCites", (), "WoS-indexed works", "authorized_api_or_import", _LIC_INCITES, TTL_90D, ("test_licensed_paper_metrics",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Clarivate InCites license."),
        _spec(_P, "FCR", "Dimensions Field Citation Ratio (never substituted with NIH Field Citation Rate).", "ratio", "dimensions.field_citation_ratio(doi)", "Dimensions", (), "Dimensions-indexed works", "authorized_api_or_import", _LIC_DIM, TTL_90D, ("test_fcr_never_uses_icite",), "LICENSE_RESTRICTED", "external_blocker", "Requires authorized Dimensions API license."),
        _spec(_P, "Field-normalized citation percentile", "OpenAlex citation_normalized_percentile scaled to 0-100.", "percentile", "100 * work.citation_normalized_percentile.value", "OpenAlex", (), "Published articles/reviews in calibrated years/fields (not applicable to preprints)", "paper_metadata", _CC0, TTL_7D, ("test_paper_percentiles",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Publication-year citation percentile", "OpenAlex cited_by_percentile_year (disabled because coarse integer bands lack precision).", "percentile", "DISABLED (raw integer range [min, max] lacks precision and discrimination)", "OpenAlex", (), "Disabled in default export and ranking", "paper_metadata", _CC0, TTL_7D, ("test_paper_percentiles",), "INSUFFICIENT_SOURCE_DATA"),
        _spec(_P, "Altmetric Attention Score", "Altmetric weighted online attention score.", "score", "altmetric.score(doi)", "Altmetric", (), "DOI-indexed works with authorized Altmetric key", "authorized_api_call", _LIC_ALT, TTL_7D, ("test_altmetric_connector",), "LICENSE_RESTRICTED", "implemented", "Set ALTMETRIC_API_KEY server-side to enable authorized Altmetric lookups."),
        _spec(_P, "Download count", "Official publisher or repository item-level download count.", "count", "datacite.downloadsCount or repository.downloads", "DataCite", ("Publisher/Repository",), "Works with official repository usage statistics", "paper_usage_metadata", _CC0, TTL_7D, ("test_datacite_usage_counts",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "View count", "Official publisher or repository item-level view count.", "count", "datacite.viewsCount or repository.views", "DataCite", ("Publisher/Repository",), "Works with official repository usage statistics", "paper_usage_metadata", _CC0, TTL_7D, ("test_datacite_usage_counts",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Reader count", "Mendeley catalog reader count via authorized OAuth API.", "count", "mendeley.catalog(doi, view=stats).reader_count", "Mendeley", (), "DOI-indexed works with authorized Mendeley OAuth credentials", "authorized_api_call", _LIC_MENDELEY, TTL_7D, ("test_mendeley_connector",), "LICENSE_RESTRICTED", "implemented", "Set MENDELEY_CLIENT_ID and MENDELEY_CLIENT_SECRET server-side to enable."),
        _spec(_P, "Author count", "Number of verified authors listed on the work.", "count", "len(work.authors)", "Work metadata", ("OpenAlex", "Crossref", "Semantic Scholar", "arXiv"), "All indexed works", "paper_metadata", _CC0, TTL_30D, ("test_paper_core_metrics",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Institution count", "Count of distinct stable research institutions affiliated with the work.", "count", "work.institutions_distinct_count or len(distinct_institution_ids)", "OpenAlex", (), "OpenAlex-matched works with institution metadata", "paper_metadata", _CC0, TTL_30D, ("test_paper_institution_country_counts",), "NOT_PUBLICLY_REPORTED"),
        _spec(_P, "Collaborating country count", "Count of distinct country codes among affiliated institutions.", "count", "work.countries_distinct_count or len(distinct_country_codes)", "OpenAlex", (), "OpenAlex-matched works with institution country codes", "paper_metadata", _CC0, TTL_30D, ("test_paper_institution_country_counts",), "NOT_PUBLICLY_REPORTED"),
    ]
)

METRIC_SPECS: dict[str, dict[str, MetricSpec]] = {
    "AUTHORS": AUTHOR_SPECS,
    "PUBLICATIONS": PUBLICATION_SPECS,
    "PAPERS": PAPER_SPECS,
}

# Backwards-compatible compact tuple view: (primary_source, formula, missing_status).
AUTHOR = {k: (s.primary_source, s.formula, s.missing_status) for k, s in AUTHOR_SPECS.items()}
PUBLICATIONS = {k: (s.primary_source, s.formula, s.missing_status) for k, s in PUBLICATION_SPECS.items()}
PAPERS = {k: (s.primary_source, s.formula, s.missing_status) for k, s in PAPER_SPECS.items()}
REGISTRY = {"AUTHORS": AUTHOR, "PUBLICATIONS": PUBLICATIONS, "PAPERS": PAPERS}


def export_registry_payload() -> dict[str, Any]:
    """Return the complete machine-readable 83-metric registry."""
    return {
        "schema_version": "bibliometric83.v2",
        "total_metrics": sum(len(specs) for specs in METRIC_SPECS.values()),
        "sheets": {
            sheet: [METRIC_SPECS[sheet][name].to_dict() for name in names]
            for sheet, names in SHEET_METRICS.items()
        },
    }


for _sheet, _metrics in SHEET_METRICS.items():
    if set(_metrics) != set(METRIC_SPECS[_sheet]):
        raise RuntimeError(f"incomplete_metric_registry:{_sheet}")
