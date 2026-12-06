"""Resolution pathways for every public bibliometric field.

The registry describes acquisition and current access; it does not imply that
an individual value was observed. Licensed sources remain unpopulated until
the institution supplies authorized credentials or a redistributable dataset.
"""

from __future__ import annotations

from .bibliometric_schema import SHEET_METRICS

# Value: (provider, method, missing status).  A missing status is never numeric.
AUTHOR = {
    "h-index": ("OpenAlex", "author profile; complete work inventory when available", "N/A — NOT REPORTED"),
    "i10-index": ("OpenAlex", "author profile; complete work inventory when available", "N/A — NOT REPORTED"),
    "i20-index": ("OpenAlex", "complete citation inventory; count works with >=20 citations", "PENDING — INVENTORY INCOMPLETE"),
    "i50-index": ("OpenAlex", "complete citation inventory; threshold 50", "PENDING — INVENTORY INCOMPLETE"),
    "i100-index": ("OpenAlex", "complete citation inventory; threshold 100", "PENDING — INVENTORY INCOMPLETE"),
    "g-index": ("OpenAlex", "complete citation inventory; cumulative top-g count", "PENDING — INVENTORY INCOMPLETE"),
    "e-index": ("OpenAlex", "complete citation inventory; h-core excess square root", "PENDING — INVENTORY INCOMPLETE"),
    "m-quotient": ("OpenAlex", "complete dated inventory; h / career duration", "PENDING — INVENTORY INCOMPLETE"),
    "h5-index": ("OpenAlex", "complete dated inventory; past five completed publication years", "PENDING — INVENTORY INCOMPLETE"),
    "Total citations": ("OpenAlex", "author profile or complete work inventory", "N/A — NOT REPORTED"),
    "Total publications": ("OpenAlex", "author profile or complete work inventory", "N/A — NOT REPORTED"),
    "Citations (1 year)": ("OpenAlex", "author counts_by_year", "N/A — NOT REPORTED"),
    "Citations (3 years)": ("OpenAlex", "author counts_by_year", "N/A — NOT REPORTED"),
    "Citations (5 years)": ("OpenAlex", "author counts_by_year", "N/A — NOT REPORTED"),
    "Mean citations": ("OpenAlex", "citations / publications", "N/A — NOT REPORTED"),
    "Median citations": ("OpenAlex", "complete citation inventory median", "PENDING — INVENTORY INCOMPLETE"),
    "Maximum citations": ("OpenAlex", "complete citation inventory maximum", "PENDING — INVENTORY INCOMPLETE"),
    "Citation velocity": ("OpenAlex", "three-year citations / 3", "N/A — NOT REPORTED"),
    "Citation acceleration": ("OpenAlex", "last completed year minus preceding year", "N/A — NOT REPORTED"),
    "FWCI": ("OpenAlex", "aggregate work FWCI with documented convention", "PENDING — ENRICHMENT INCOMPLETE"),
    "Self-citation rate": ("OpenCitations", "author-specific citing/cited overlap with provider denominator", "PENDING — CONNECTOR INCOMPLETE"),
    "Non-self citations": ("OpenCitations", "author-specific classified citation edges", "PENDING — CONNECTOR INCOMPLETE"),
    "Career duration": ("OpenAlex", "complete dated work inventory", "PENDING — INVENTORY INCOMPLETE"),
    "Publications per year": ("OpenAlex", "complete works / career duration", "PENDING — INVENTORY INCOMPLETE"),
    "Co-author count": ("OpenAlex", "distinct stable coauthor IDs from complete inventory", "PENDING — ENRICHMENT INCOMPLETE"),
    "First-author paper count": ("OpenAlex", "first authorship position from complete inventory", "PENDING — ENRICHMENT INCOMPLETE"),
    "Corresponding-author paper count": ("OpenAlex", "explicit corresponding flag from complete inventory", "PENDING — ENRICHMENT INCOMPLETE"),
    "Uncited paper percentage": ("OpenAlex", "100 * zero-cited works / complete works", "PENDING — INVENTORY INCOMPLETE"),
}

PUBLICATIONS = {
    "Journal Impact Factor (JIF)": ("Clarivate JCR", "licensed ISSN/year journal lookup", "N/A — LICENSE REQUIRED"),
    "Five-year Impact Factor": ("Clarivate JCR", "licensed ISSN/year journal lookup", "N/A — LICENSE REQUIRED"),
    "CiteScore": ("Scopus", "licensed serial-title ISSN/year lookup", "N/A — LICENSE REQUIRED"),
    "CiteScore Percentile": ("Scopus", "licensed subject-category/year lookup", "N/A — LICENSE REQUIRED"),
    "SJR": ("SCImago or Scopus", "licensed/permitted ISSN/year registry import", "N/A — LICENSE REQUIRED"),
    "SNIP": ("CWTS or Scopus", "permitted ISSN/year registry import", "N/A — LICENSE REQUIRED"),
    "Eigenfactor Score": ("Clarivate JCR", "licensed ISSN/year journal lookup", "N/A — LICENSE REQUIRED"),
    "Normalized Eigenfactor Score": ("Clarivate JCR", "licensed ISSN/year journal lookup", "N/A — LICENSE REQUIRED"),
    "Article Influence Score": ("Clarivate JCR", "licensed ISSN/year journal lookup", "N/A — LICENSE REQUIRED"),
    "Immediacy Index": ("Clarivate JCR", "licensed ISSN/year journal lookup", "N/A — LICENSE REQUIRED"),
    "h-index": ("OpenAlex", "source profile or complete citation inventory", "N/A — NOT REPORTED"),
    "h5-index": ("OpenAlex", "complete dated venue work inventory", "PENDING — INVENTORY INCOMPLETE"),
    "h5-median": ("OpenAlex", "median citations in venue h5 core", "PENDING — INVENTORY INCOMPLETE"),
    "i10-index": ("OpenAlex", "source profile or complete work inventory", "N/A — NOT REPORTED"),
    "i100-index": ("OpenAlex", "complete venue work inventory threshold 100", "PENDING — INVENTORY INCOMPLETE"),
    "g-index": ("OpenAlex", "complete venue citation inventory", "PENDING — INVENTORY INCOMPLETE"),
    "Journal Quartile (1–4)": ("SCImago or Scopus", "licensed/permitted subject-category/year registry lookup", "N/A — LICENSE REQUIRED"),
    "Citation Percentile": ("Scopus", "licensed category/year percentile", "N/A — LICENSE REQUIRED"),
    "Total citations": ("OpenAlex", "source profile or complete work inventory", "N/A — NOT REPORTED"),
    "Total publications": ("OpenAlex", "source profile or complete work inventory", "N/A — NOT REPORTED"),
    "Mean citations per paper": ("OpenAlex", "total citations / total works", "N/A — NOT REPORTED"),
    "Median citations per paper": ("OpenAlex", "complete venue citation inventory median", "PENDING — INVENTORY INCOMPLETE"),
    "Two-year mean citedness": ("OpenAlex", "source summary_stats; never substitute for JIF", "N/A — NOT REPORTED"),
    "Acceptance rate (%)": ("Publisher/conference", "official venue-edition acceptance report", "N/A — NOT REPORTED"),
    "Self-citation rate (%)": ("OpenCitations", "venue-classified citation edges and matching denominator", "PENDING — CONNECTOR INCOMPLETE"),
    "FWCI": ("OpenAlex", "documented aggregation of complete venue work FWCI", "PENDING — ENRICHMENT INCOMPLETE"),
    "Cited publication percentage": ("OpenAlex", "100 * cited works / complete works", "PENDING — INVENTORY INCOMPLETE"),
    "Uncited publication percentage": ("OpenAlex", "100 * uncited works / complete works", "PENDING — INVENTORY INCOMPLETE"),
    "Cited half-life": ("Clarivate JCR", "licensed journal citation-age distribution", "N/A — LICENSE REQUIRED"),
    "Citing half-life": ("Clarivate JCR", "licensed journal reference-age distribution", "N/A — LICENSE REQUIRED"),
}

PAPERS = {
    "Total citation count": ("OpenAlex/Crossref/S2", "single attributed provider count", "N/A — NOT REPORTED"),
    "Influential citation count": ("Semantic Scholar", "identifier-verified batch lookup", "N/A — NOT REPORTED"),
    "Non-self citation count": ("OpenCitations", "classified incoming edges, same-provider denominator", "PENDING — PROVIDER FETCH"),
    "Self-citation count": ("OpenCitations", "incoming author_sc=yes edges", "PENDING — PROVIDER FETCH"),
    "Self-citation rate (%)": ("OpenCitations", "100 * classified self edges / classified incoming edges", "PENDING — PROVIDER FETCH"),
    "Reference count": ("OpenAlex/Crossref/S2", "observed reference count", "N/A — NOT REPORTED"),
    "Citations (1 year)": ("OpenAlex", "work counts_by_year", "N/A — NOT REPORTED"),
    "Citations (3 years)": ("OpenAlex", "work counts_by_year", "N/A — NOT REPORTED"),
    "Citations (5 years)": ("OpenAlex", "work counts_by_year", "N/A — NOT REPORTED"),
    "Citations per year": ("OpenAlex/Crossref/S2", "observed citations / years since publication", "N/A — NOT REPORTED"),
    "Citation velocity": ("OpenAlex", "three-year citations / 3", "N/A — NOT REPORTED"),
    "Citation acceleration": ("OpenAlex", "last completed year minus preceding year", "N/A — NOT REPORTED"),
    "FWCI": ("OpenAlex", "work-level field-weighted citation impact", "N/A — NOT REPORTED"),
    "RCR": ("NIH iCite/Dimensions", "DOI/PMID-verified relative citation ratio", "N/A — NOT REPORTED"),
    "CNCI": ("Clarivate InCites", "licensed DOI-verified metric", "N/A — LICENSE REQUIRED"),
    "FCR": ("Dimensions", "licensed Field Citation Ratio; not NIH Field Citation Rate", "N/A — LICENSE REQUIRED"),
    "Field-normalized citation percentile": ("OpenAlex", "citation_normalized_percentile", "N/A — NOT REPORTED"),
    "Publication-year citation percentile": ("OpenAlex", "cited_by_percentile_year", "N/A — NOT REPORTED"),
    "Altmetric Attention Score": ("Altmetric", "licensed DOI-verified attention score", "N/A — LICENSE REQUIRED"),
    "Download count": ("Publisher/repository", "official item-level usage count", "N/A — NOT REPORTED"),
    "View count": ("Publisher/repository", "official item-level usage count", "N/A — NOT REPORTED"),
    "Reader count": ("Mendeley", "authorized DOI-verified readers", "N/A — LICENSE REQUIRED"),
    "Author count": ("Work metadata", "count verified authorships", "N/A — NOT REPORTED"),
    "Institution count": ("OpenAlex", "count distinct stable institution IDs", "N/A — NOT REPORTED"),
    "Collaborating country count": ("OpenAlex", "count distinct country codes", "N/A — NOT REPORTED"),
}

REGISTRY = {"AUTHORS": AUTHOR, "PUBLICATIONS": PUBLICATIONS, "PAPERS": PAPERS}
for sheet, metrics in SHEET_METRICS.items():
    if set(metrics) != set(REGISTRY[sheet]):
        raise RuntimeError(f"incomplete_metric_registry:{sheet}")
