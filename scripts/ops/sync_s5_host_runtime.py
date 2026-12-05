"""Copy the lightweight S5 runtime into the Vercel project root."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
DESTINATION = ROOT / "host_inference"
MODULES = (
    "archipelago/__init__.py",
    "archipelago/scholarly/__init__.py",
    "archipelago/scholarly/acquisition/__init__.py",
    "archipelago/scholarly/acquisition/artifact_fetcher.py",
    "archipelago/scholarly/acquisition/indra_parser.py",
    "archipelago/scholarly/acquisition/pdf_parser.py",
    "archipelago/scholarly/acquisition/rights_resolver.py",
    "archipelago/scholarly/contracts/__init__.py",
    "archipelago/scholarly/contracts/field_status.py",
    "archipelago/scholarly/contracts/okf_models.py",
    "archipelago/scholarly/contracts/okf_v2_fields.py",
    "archipelago/scholarly/contracts/research_contract.py",
    "archipelago/scholarly/discovery/__init__.py",
    "archipelago/scholarly/discovery/answerthis_adapter.py",
    "archipelago/scholarly/discovery/anything_api_bridge.py",
    "archipelago/scholarly/discovery/arxiv_adapter.py",
    "archipelago/scholarly/discovery/biomed_sources.py",
    "archipelago/scholarly/discovery/canonical_merge.py",
    "archipelago/scholarly/discovery/canonicalizer.py",
    "archipelago/scholarly/discovery/core_source.py",
    "archipelago/scholarly/discovery/crossref_adapter.py",
    "archipelago/scholarly/discovery/datacite_source.py",
    "archipelago/scholarly/discovery/doaj_source.py",
    "archipelago/scholarly/discovery/extended_sources.py",
    "archipelago/scholarly/discovery/google_research.py",
    "archipelago/scholarly/discovery/iemcrp_adapter.py",
    "archipelago/scholarly/discovery/live_sources.py",
    "archipelago/scholarly/discovery/oai_pmh_adapter.py",
    "archipelago/scholarly/discovery/opac_adapter.py",
    "archipelago/scholarly/discovery/openalex_adapter.py",
    "archipelago/scholarly/discovery/opencitations_source.py",
    "archipelago/scholarly/discovery/orchestrator.py",
    "archipelago/scholarly/discovery/provider_selector.py",
    "archipelago/scholarly/discovery/pubmed_source.py",
    "archipelago/scholarly/discovery/resilient_http.py",
    "archipelago/scholarly/discovery/scholar_adapter.py",
    "archipelago/scholarly/discovery/scholar_deeplink.py",
    "archipelago/scholarly/discovery/scholar_import.py",
    "archipelago/scholarly/discovery/source_parsers.py",
    "archipelago/scholarly/discovery/venue_catalogs.py",
    "archipelago/scholarly/extraction/__init__.py",
    "archipelago/scholarly/extraction/abstract_fields.py",
    "archipelago/scholarly/extraction/author_observations.py",
    "archipelago/scholarly/extraction/builder.py",
    "archipelago/scholarly/extraction/citation_observations.py",
    "archipelago/scholarly/extraction/controlled_vocab.py",
    "archipelago/scholarly/extraction/extractor.py",
    "archipelago/scholarly/extraction/graph_novelty_observations.py",
    "archipelago/scholarly/extraction/local_okf_v2.py",
    "archipelago/scholarly/extraction/relevance_observations.py",
    "archipelago/scholarly/extraction/reproducibility_extractor.py",
    "archipelago/scholarly/extraction/research_abstract_fallback.py",
    "archipelago/scholarly/extraction/research_similarity.py",
    "archipelago/scholarly/extraction/scientific_patterns.py",
    "archipelago/scholarly/extraction/semantic_guard.py",
    "archipelago/scholarly/extraction/slm_paper_fields.py",
    "archipelago/scholarly/extraction/structured_okf.py",
    "archipelago/scholarly/features/__init__.py",
    "archipelago/scholarly/features/feature_engine.py",
    "archipelago/scholarly/pipeline/__init__.py",
    "archipelago/scholarly/pipeline/relevance.py",
    "archipelago/scholarly/intelligence/__init__.py",
    "archipelago/scholarly/intelligence/analytics.py",
    "archipelago/scholarly/intelligence/bibliometrics.py",
    "archipelago/scholarly/intelligence/comparable_rank.py",
    "archipelago/scholarly/intelligence/enrichment.py",
    "archipelago/scholarly/intelligence/enrichment_author_providers.py",
    "archipelago/scholarly/intelligence/enrichment_authors.py",
    "archipelago/scholarly/intelligence/enrichment_http.py",
    "archipelago/scholarly/intelligence/enrichment_metrics.py",
    "archipelago/scholarly/intelligence/enrichment_paper_extras.py",
    "archipelago/scholarly/intelligence/enrichment_papers.py",
    "archipelago/scholarly/intelligence/enrichment_venues.py",
    "archipelago/scholarly/intelligence/extraction.py",
    "archipelago/scholarly/intelligence/graph.py",
    "archipelago/scholarly/intelligence/institution_enrichment.py",
    "archipelago/scholarly/intelligence/monitor.py",
    "archipelago/scholarly/intelligence/postgres_storage.py",
    "archipelago/scholarly/intelligence/ranking_metrics.py",
    "archipelago/scholarly/intelligence/ranking_preview.py",
    "archipelago/scholarly/intelligence/relevance_engine.py",
    "archipelago/scholarly/intelligence/run_dossier.py",
    "archipelago/scholarly/intelligence/search.py",
    "archipelago/scholarly/intelligence/search_dedup.py",
    "archipelago/scholarly/intelligence/search_eligibility.py",
    "archipelago/scholarly/intelligence/search_enrichment.py",
    "archipelago/scholarly/intelligence/search_rankings.py",
    "archipelago/scholarly/intelligence/search_rows.py",
    "archipelago/scholarly/intelligence/search_waterfall.py",
    "archipelago/scholarly/intelligence/semantic_rerank.py",
    "archipelago/scholarly/intelligence/standard_validation.py",
    "archipelago/scholarly/intelligence/storage.py",
    "archipelago/scholarly/intelligence/workbook.py",
    "archipelago/scholarly/intelligence/workbook_cells.py",
    "archipelago/scholarly/intelligence/workbook_dictionary.py",
    "archipelago/scholarly/intelligence/workbook_entities.py",
    "archipelago/scholarly/intelligence/workbook_entity_helpers.py",
    "archipelago/scholarly/intelligence/workbook_extra.py",
    "archipelago/scholarly/intelligence/workbook_formats.py",
    "archipelago/scholarly/intelligence/workbook_metrics.py",
    "archipelago/scholarly/intelligence/workbook_rankable3.py",
    "archipelago/scholarly/intelligence/workbook_schema.py",
    "archipelago/scholarly/intelligence/workbook_schema_extra.py",
    "archipelago/scholarly/intelligence/workbook_sheets_citations.py",
    "archipelago/scholarly/intelligence/workbook_sheets_core.py",
    "archipelago/scholarly/intelligence/workbook_sheets_detail.py",
    "archipelago/scholarly/intelligence/workbook_sheets_evidence.py",
    "archipelago/scholarly/intelligence/workbook_standard.py",
    "archipelago/scholarly/intelligence/workbook_standard_sheets.py",
    "archipelago/scholarly/intelligence/workbook_standard_styles.py",
)


def main() -> int:
    """Synchronize sources, or verify the checked-in deployment copy."""
    check = "--check" in sys.argv[1:]
    stale = []
    for relative in MODULES:
        source = ROOT / relative
        target = DESTINATION / relative
        if check:
            if not target.exists() or source.read_bytes() != target.read_bytes():
                stale.append(relative)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    if stale:
        print("S5 hosted runtime is stale:", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
