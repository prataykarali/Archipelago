"""Venue, DOAJ, CORE, Scopus, and Clarivate JCR payload builders for stub_payloads."""

from __future__ import annotations

from typing import Any

from tests.e2e_v2.fixtures_scholarly import (
    CLEAN_UTF8_AUTHOR,
    OA_VENUE_MEAN_CITEDNESS,
    SyntheticPaper,
)
from tests.e2e_v2.stub_payloads_extra import json_response

DEFAULT_DOAJ_PAGE_SIZE = 10
DEFAULT_CORE_LIMIT = 25
TARGET_ISSN = "2049-3630"


def handle_doaj(
    papers: list[SyntheticPaper], path: str, params: dict[str, list[str]]
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build DOAJ /api/search/articles/ or /api/search/journals/ responses."""
    if "/api/search/articles/" in path:
        page = max(1, int((params.get("page") or ["1"])[0] or 1))
        page_size = max(1, int((params.get("pageSize") or [str(DEFAULT_DOAJ_PAGE_SIZE)])[0] or 10))
        start = (page - 1) * page_size
        sliced = papers[start : start + page_size]
        results = [
            {
                "id": f"doaj-{p.openalex_id}",
                "bibjson": {
                    "title": p.title,
                    "abstract": p.abstract or "",
                    "year": str(p.year),
                    "month": "05",
                    "start_page": "101",
                    "end_page": "118",
                    "identifier": [
                        {"type": "doi", "id": p.doi},
                        {"type": "eissn", "id": TARGET_ISSN},
                    ],
                    "journal": {
                        "title": p.venue_name,
                        "publisher": "Open Science Press",
                        "issns": [TARGET_ISSN],
                        "volume": "14",
                        "number": "2",
                    },
                    "author": [
                        {
                            "name": CLEAN_UTF8_AUTHOR if aid == "A1" else f"Researcher {aid}",
                            "affiliation": "Archipelago Institute of Open Science",
                        }
                        for aid in p.author_ids
                    ],
                    "link": (
                        [{"type": "fulltext", "url": p.pdf_url}]
                        if p.pdf_url
                        else [{"type": "fulltext", "url": f"https://doi.org/{p.doi}"}]
                    ),
                    "license": [
                        {
                            "type": "CC BY",
                            "url": p.license_url or "https://creativecommons.org/licenses/by/4.0/",
                        }
                    ],
                    "keywords": ["Bibliometrics", "Scholarly Graph"],
                    "subject": [{"term": "Computer Science"}],
                },
            }
            for p in sliced
        ]
        return json_response({"results": results})

    if "issn:" in path and TARGET_ISSN not in path:
        return json_response({"results": []})

    return json_response(
        {
            "results": [
                {
                    "id": "doaj-jds-1",
                    "bibjson": {
                        "title": "Journal of Deterministic Scientometrics",
                        "eissn": TARGET_ISSN,
                        "pissn": "2049-3622",
                        "publisher": {"name": "Open Science Press"},
                        "oa_start": 2018,
                        "apc": {"has_apc": False},
                        "editorial": {"review_process": ["Double blind peer review"]},
                        "license": [{"type": "CC BY"}],
                        "plagiarism": {"detection": True},
                        "metrics": {"2yr_mean_citedness": OA_VENUE_MEAN_CITEDNESS},
                    },
                }
            ]
        }
    )


def handle_core(
    papers: list[SyntheticPaper], params: dict[str, list[str]]
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build CORE API v3 /v3/search/works response."""
    offset = max(0, int((params.get("offset") or ["0"])[0] or 0))
    limit = max(1, int((params.get("limit") or [str(DEFAULT_CORE_LIMIT)])[0] or 25))
    sliced = papers[offset : offset + limit]
    results = [
        {
            "id": f"core-{p.index}",
            "title": p.title,
            "doi": p.doi,
            "abstract": p.abstract or "",
            "authors": [
                {"name": CLEAN_UTF8_AUTHOR if aid == "A1" else f"Researcher {aid}"}
                for aid in p.author_ids
            ],
            "yearPublished": p.year,
            "publishedDate": f"{p.year}-05-15",
            "downloadUrl": p.pdf_url,
            "sourceFulltextUrls": [p.pdf_url] if p.pdf_url else [],
            "journals": [{"title": p.venue_name}],
            "documentType": "journal-article",
            "citationCount": p.cited_by_openalex,
            "publisher": "Open Science Press",
        }
        for p in sliced
    ]
    return json_response({"results": results})


def handle_scopus(path: str) -> tuple[int, str, bytes, dict[str, str]]:
    """Build Elsevier Scopus /content/serial/title/issn/<issn> response."""
    issn_part = path.rsplit("/", 1)[-1].strip()
    if issn_part not in {TARGET_ISSN, TARGET_ISSN.replace("-", "")}:
        return json_response({"serial-metadata-response": {"entry": []}})
    entry: dict[str, Any] = {
        "citeScoreYearInfoList": {
            "citeScoreCurrentMetric": "4.8",
            "citeScoreCurrentMetricYear": "2024",
        },
        "SNIPList": {"SNIP": [{"$": "1.62"}]},
        "SJRList": {"SJR": [{"$": "1.25"}]},
    }
    return json_response({"serial-metadata-response": {"entry": [entry]}})


def handle_clarivate(params: dict[str, list[str]]) -> tuple[int, str, bytes, dict[str, str]]:
    """Build Clarivate WoS Journals /apis/wos-journals/v1/journals response."""
    query = (params.get("q") or [""])[0].strip()
    if TARGET_ISSN not in query and TARGET_ISSN.replace("-", "") not in query:
        return json_response({"hits": []})
    hit = {
        "metrics": {
            "impactMetrics": {
                "jif": 3.9,
                "jif5Years": 4.2,
                "jcrYear": 2024,
            }
        },
        "ranks": {
            "jif": [
                {
                    "quartile": "Q1",
                    "category": "COMPUTER SCIENCE, INFORMATION SYSTEMS",
                }
            ]
        },
    }
    return json_response({"hits": [hit]})
