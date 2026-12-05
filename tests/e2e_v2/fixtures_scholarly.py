"""Deterministic scholarly fixture datasets for opaque-box E2E tests."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

POOL_PAPER_COUNT = 36
TOTAL_DISTINCT_AUTHORS = 220
TEN_AUTHOR_COUNT = 10
AUTHORS_PER_POOL_WORK = 9
BASE_YEAR = 2021
MAX_YEAR_SPAN = 4

TEN_AUTHOR_DOI = "10.1000/tenauth.2024.001"
CONFLICTING_DOI = "10.1000/conflict.2024.002"
ZERO_CITED_DOI = "10.1000/zerocite.2024.003"
MISSING_METRICS_DOI = "10.1000/missing.2024.004"
HTML_UTF8_DOI = "10.1000/htmlutf8.2024.005"
FORMULA_INJ_DOI = "10.1000/formula.2024.006"
DATACITE_DOI = "10.5281/zenodo.9900001"
ARXIV_ID = "2401.00001v1"
SAMPLE_ORCID = "0000-0002-1825-0097"
SAMPLE_S2_AUTHOR_ID = "144000001"
OA_VENUE_ID = "S1001"
OA_VENUE_MEAN_CITEDNESS = 3.42
INSTITUTION_ROR = "https://ror.org/02jx3x895"
INSTITUTION_ID = "I2001"

CONF_CITATIONS_OPENALEX = 120
CONF_CITATIONS_S2 = 135
CONF_CITATIONS_CROSSREF = 118
CONF_CITATIONS_OPENCITATIONS = 127

FORMULA_INJECTION_STRINGS: tuple[str, ...] = (
    "=CMD('calc')",
    "+SUM(A1:A2)",
    '@IMPORT("http://evil.invalid")',
    "-1+1",
)
HTML_ENTITY_TITLE = "Adaptive &amp;amp; <i>Sparse</i> Attention for Élodie Müller"
HTML_ENTITY_ABSTRACT = (
    "<jats:p>We analyze \u03b1-divergence ≈ 0.42 ≥ θ in scholarly graph bounds "
    "with &amp;amp; robust checks.</jats:p>"
)
CLEAN_UTF8_AUTHOR = "Élodie Müller"


@dataclass(frozen=True)
class SyntheticPaper:
    """Canonical representation of one deterministic paper fixture."""

    index: int
    doi: str
    openalex_id: str
    s2_id: str
    arxiv_id: str | None
    title: str
    abstract: str | None
    year: int
    cited_by_openalex: int | None
    cited_by_s2: int | None
    cited_by_crossref: int | None
    cited_by_opencitations: int | None
    author_ids: tuple[str, ...]
    venue_id: str
    venue_name: str
    is_oa: bool
    pdf_url: str | None
    license_url: str | None
    provider_tags: tuple[str, ...]


def make_inverted_index(text: str | None) -> dict[str, list[int]] | None:
    """Build an OpenAlex abstract_inverted_index from plain text."""
    if not text:
        return None
    inverted: dict[str, list[int]] = {}
    for pos, token in enumerate(text.split()):
        inverted.setdefault(token, []).append(pos)
    return inverted


def build_synthetic_papers() -> list[SyntheticPaper]:
    """Generate >=36 deterministic papers covering all R1-R3 edge cases."""
    papers: list[SyntheticPaper] = []
    author_cursor = 1

    for idx in range(1, POOL_PAPER_COUNT + 1):
        if idx == 1:
            auth_ids = tuple(f"A{n}" for n in range(1, TEN_AUTHOR_COUNT + 1))
            author_cursor = TEN_AUTHOR_COUNT + 1
            doi = TEN_AUTHOR_DOI
            title = "Sparse Attention Graph Networks for Scientific Claim Verification"
            abstract = (
                "We evaluate Sparse Attention Graph Networks for scholarly graph analysis "
                "on SciBench-2025 with deterministic evaluation and 10 collaborating researchers."
            )
            c_oa, c_s2, c_cr, c_oc = 42, 42, 42, 42
            arxiv_id: str | None = ARXIV_ID
            pdf_url: str | None = f"https://arxiv.org/pdf/{ARXIV_ID}.pdf"
            lic: str | None = "https://creativecommons.org/licenses/by/4.0/"
        elif idx == 2:
            auth_ids = (f"A{author_cursor}", f"A{author_cursor + 1}")
            author_cursor += 2
            doi = CONFLICTING_DOI
            title = "Cross-Provider Citation Divergence in Bibliometric Graphs"
            abstract = "Empirical scholarly graph comparison across OpenAlex, Semantic Scholar, and Crossref."
            c_oa = CONF_CITATIONS_OPENALEX
            c_s2 = CONF_CITATIONS_S2
            c_cr = CONF_CITATIONS_CROSSREF
            c_oc = CONF_CITATIONS_OPENCITATIONS
            arxiv_id, pdf_url, lic = None, None, "https://creativecommons.org/licenses/by/4.0/"
        elif idx == 3:
            auth_ids = (f"A{author_cursor}",)
            author_cursor += 1
            doi = ZERO_CITED_DOI
            title = "Verified Zero-Citation Baseline Study on Fresh Preprints"
            abstract = (
                "Controlled newly published scholarly graph study with verified zero citations."
            )
            c_oa, c_s2, c_cr, c_oc = 0, 0, 0, 0
            arxiv_id, pdf_url, lic = None, None, "https://creativecommons.org/licenses/by/4.0/"
        elif idx == 4:
            auth_ids = (f"A{author_cursor}",)
            author_cursor += 1
            doi = MISSING_METRICS_DOI
            title = "Unreported Metrics Scholarly Graph Reference Note"
            abstract = None
            c_oa, c_s2, c_cr, c_oc = None, None, None, None
            arxiv_id, pdf_url, lic = None, None, None
        elif idx == 5:
            auth_ids = (f"A{author_cursor}", f"A{author_cursor + 1}")
            author_cursor += 2
            doi = HTML_UTF8_DOI
            title = HTML_ENTITY_TITLE
            abstract = HTML_ENTITY_ABSTRACT
            c_oa, c_s2, c_cr, c_oc = 18, 18, 18, 18
            arxiv_id, pdf_url, lic = None, None, "https://creativecommons.org/licenses/by/4.0/"
        elif idx == 6:
            auth_ids = (f"A{author_cursor}",)
            author_cursor += 1
            doi = FORMULA_INJ_DOI
            title = f"{FORMULA_INJECTION_STRINGS[0]} Adversarial Scholarly Graph Metadata Probe"
            abstract = (
                f"{FORMULA_INJECTION_STRINGS[1]} {FORMULA_INJECTION_STRINGS[2]} scholarly graph"
            )
            c_oa, c_s2, c_cr, c_oc = 7, 7, 7, 7
            arxiv_id, pdf_url, lic = None, None, "https://creativecommons.org/licenses/by/4.0/"
        elif idx == 7:
            auth_ids = (f"A{author_cursor}",)
            author_cursor += 1
            doi = DATACITE_DOI
            title = "SciBench-2025 Open Benchmark Dataset and Checkpoints"
            abstract = "Curated scholarly graph benchmark dataset artifact with DataCite DOI and reproducibility config."
            c_oa, c_s2, c_cr, c_oc = 25, 25, 25, 25
            arxiv_id, pdf_url, lic = None, None, "https://creativecommons.org/licenses/by/4.0/"
        else:
            count = AUTHORS_PER_POOL_WORK if author_cursor <= TOTAL_DISTINCT_AUTHORS else 1
            end_id = min(TOTAL_DISTINCT_AUTHORS, author_cursor + count - 1)
            if author_cursor <= end_id:
                auth_ids = tuple(f"A{n}" for n in range(author_cursor, end_id + 1))
                author_cursor = end_id + 1
            else:
                auth_ids = ("A1",)
            doi = f"10.1000/pool.2024.{idx:03d}"
            title = f"Deterministic Scholarly Graph Analysis Study {idx}"
            abstract = f"Pool study {idx} evaluating reproducible metadata extraction."
            c_oa = idx * 3
            c_s2 = idx * 3
            c_cr = idx * 3
            c_oc = idx * 3
            arxiv_id, pdf_url, lic = None, None, "https://creativecommons.org/licenses/by/4.0/"

        # Ensure all remaining A..A220 authors are attached before the pool ends.
        if idx == POOL_PAPER_COUNT and author_cursor <= TOTAL_DISTINCT_AUTHORS:
            trailing = tuple(f"A{n}" for n in range(author_cursor, TOTAL_DISTINCT_AUTHORS + 1))
            auth_ids = auth_ids + trailing

        papers.append(
            SyntheticPaper(
                index=idx,
                doi=doi,
                openalex_id=f"W{1000 + idx}",
                s2_id=f"s2paper{1000 + idx}",
                arxiv_id=arxiv_id,
                title=title,
                abstract=abstract,
                year=BASE_YEAR + (idx % MAX_YEAR_SPAN),
                cited_by_openalex=c_oa,
                cited_by_s2=c_s2,
                cited_by_crossref=c_cr,
                cited_by_opencitations=c_oc,
                author_ids=auth_ids,
                venue_id=OA_VENUE_ID,
                venue_name="Journal of Deterministic Scientometrics",
                is_oa=idx != 4,
                pdf_url=pdf_url,
                license_url=lic,
                provider_tags=("openalex", "semanticscholar", "crossref"),
            )
        )
    return papers


def build_author_record(author_id: str) -> dict[str, Any]:
    """Build an OpenAlex author JSON object for A1..A220."""
    num = int(author_id[1:]) if author_id.startswith("A") and author_id[1:].isdigit() else 1
    name = CLEAN_UTF8_AUTHOR if num == 1 else f"Researcher {author_id}"
    return {
        "id": f"https://openalex.org/{author_id}",
        "display_name": name,
        "display_name_alternatives": [name, f"{author_id} Alt"],
        "orcid": f"https://orcid.org/{SAMPLE_ORCID}" if num == 1 else None,
        "works_count": 12 + (num % 20),
        "cited_by_count": 180 + (num * 5),
        "summary_stats": {
            "h_index": 5 + (num % 10),
            "i10_index": 3 + (num % 8),
            "2yr_mean_citedness": 2.15,
        },
        "counts_by_year": [
            {"year": 2024, "works_count": 3, "cited_by_count": 45},
            {"year": 2023, "works_count": 4, "cited_by_count": 60},
            {"year": 2022, "works_count": 3, "cited_by_count": 40},
        ],
        "affiliations": [
            {
                "institution": {
                    "id": f"https://openalex.org/{INSTITUTION_ID}",
                    "ror": INSTITUTION_ROR,
                    "display_name": "Archipelago Institute of Open Science",
                    "country_code": "GB",
                    "type": "education",
                },
                "years": [2022, 2023, 2024],
            }
        ],
        "topics": [{"display_name": "Scholarly Communication"}],
    }


def build_openalex_work(paper: SyntheticPaper) -> dict[str, Any]:
    """Convert SyntheticPaper into an exact OpenAlex /works item."""
    authorships = []
    for pos, aid in enumerate(paper.author_ids):
        num = int(aid[1:]) if aid[1:].isdigit() else 1
        authorships.append(
            {
                "author": {
                    "id": f"https://openalex.org/{aid}",
                    "display_name": CLEAN_UTF8_AUTHOR if num == 1 else f"Researcher {aid}",
                    "orcid": f"https://orcid.org/{SAMPLE_ORCID}" if num == 1 else None,
                },
                "is_corresponding": pos == 0,
                "institutions": [
                    {
                        "id": f"https://openalex.org/{INSTITUTION_ID}",
                        "ror": INSTITUTION_ROR,
                        "display_name": "Archipelago Institute of Open Science",
                        "country_code": "GB",
                        "type": "education",
                    }
                ],
            }
        )
    work: dict[str, Any] = {
        "id": f"https://openalex.org/{paper.openalex_id}",
        "doi": f"https://doi.org/{paper.doi}",
        "ids": {"pmid": f"https://pubmed.ncbi.nlm.nih.gov/{39000000 + paper.index}"},
        "title": paper.title,
        "type": "article",
        "publication_date": f"{paper.year}-05-15",
        "language": "en",
        "is_retracted": False,
        "abstract_inverted_index": make_inverted_index(paper.abstract),
        "open_access": {
            "is_oa": paper.is_oa,
            "oa_url": paper.pdf_url or f"https://example.org/oa/{paper.openalex_id}",
            "oa_status": "gold" if paper.is_oa else "closed",
        },
        "primary_location": {
            "pdf_url": paper.pdf_url,
            "landing_page_url": f"https://doi.org/{paper.doi}",
            "license": paper.license_url,
            "version": "publishedVersion",
            "source": {
                "id": f"https://openalex.org/{paper.venue_id}",
                "display_name": paper.venue_name,
                "type": "journal",
                "host_organization_name": "Open Science Press",
                "issn": ["2049-3630"],
                "issn_l": "2049-3630",
                "homepage_url": "https://journal.example.org/",
                "is_oa": True,
            },
        },
        "biblio": {"volume": "14", "issue": "2", "first_page": "101", "last_page": "118"},
        "authorships": authorships,
        "referenced_works": ["https://openalex.org/W999"],
        "keywords": [{"display_name": "Bibliometrics"}],
        "concepts": [{"display_name": "Computer Science"}],
        "topics": [{"display_name": "Research Evaluation"}],
        "primary_topic": {
            "display_name": "Research Evaluation",
            "domain": {"display_name": "Physical Sciences"},
            "field": {"display_name": "Computer Science"},
            "subfield": {"display_name": "Information Systems"},
        },
        "grants": [
            {"funder": "F1", "funder_display_name": "Open Science Fund", "award_id": "OSF-42"}
        ],
        "countries_distinct_count": 2,
        "institutions_distinct_count": 1,
    }
    if paper.cited_by_openalex is not None:
        work["cited_by_count"] = paper.cited_by_openalex
        work["fwci"] = 1.45
        work["citation_normalized_percentile"] = {
            "value": 0.88,
            "is_in_top_1_percent": False,
            "is_in_top_10_percent": False,
        }
        work["counts_by_year"] = [
            {"year": 2024, "cited_by_count": max(0, paper.cited_by_openalex // 2)},
            {
                "year": 2023,
                "cited_by_count": max(0, paper.cited_by_openalex - paper.cited_by_openalex // 2),
            },
        ]
    return work


def build_scholarly_fixture_bundle() -> dict[str, Any]:
    """Return the complete deterministic dataset bundle for stub_payloads."""
    papers = build_synthetic_papers()
    authors = {f"A{n}": build_author_record(f"A{n}") for n in range(1, TOTAL_DISTINCT_AUTHORS + 1)}
    return {
        "papers": papers,
        "authors": authors,
        "venue": {
            "id": f"https://openalex.org/{OA_VENUE_ID}",
            "display_name": "Journal of Deterministic Scientometrics",
            "alternate_titles": ["J. Det. Scientom."],
            "type": "journal",
            "host_organization_name": "Open Science Press",
            "issn": ["2049-3630"],
            "issn_l": "2049-3630",
            "homepage_url": "https://journal.example.org/",
            "is_oa": True,
            "is_in_doaj": True,
            "works_count": 410,
            "cited_by_count": 5120,
            "summary_stats": {
                "h_index": 24,
                "i10_index": 48,
                "2yr_mean_citedness": OA_VENUE_MEAN_CITEDNESS,
            },
            "counts_by_year": [{"year": 2024, "works_count": 90, "cited_by_count": 1100}],
            "topics": [{"display_name": "Bibliometrics"}],
        },
        "institution": {
            "id": f"https://openalex.org/{INSTITUTION_ID}",
            "ror": INSTITUTION_ROR,
            "display_name": "Archipelago Institute of Open Science",
            "country_code": "GB",
            "type": "education",
            "homepage_url": "https://institute.example.org/",
            "works_count": 2400,
            "cited_by_count": 41000,
            "summary_stats": {"h_index": 64, "i10_index": 320, "2yr_mean_citedness": 4.1},
            "counts_by_year": [{"year": 2024, "works_count": 300, "cited_by_count": 5200}],
            "topics": [{"display_name": "Computer Science"}],
        },
    }
