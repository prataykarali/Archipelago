"""Additional scholarly provider payload builders for stub_payloads."""

from __future__ import annotations

from http import HTTPStatus
import json
from typing import Any
from urllib.parse import unquote
from xml.sax.saxutils import escape

from tests.e2e_v2.fixtures_scholarly import (
    CLEAN_UTF8_AUTHOR,
    DATACITE_DOI,
    SAMPLE_ORCID,
    TEN_AUTHOR_DOI,
    SyntheticPaper,
)

JSON_CT = "application/json; charset=utf-8"
ATOM_CT = "application/atom+xml; charset=utf-8"
PDF_CT = "application/pdf"
HTML_CT = "text/html; charset=utf-8"
DEFAULT_PAGE_LIMIT = 25


def json_response(
    payload: Any, status: int = int(HTTPStatus.OK)
) -> tuple[int, str, bytes, dict[str, str]]:
    """Serialize a Python object into an HTTP JSON response tuple."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return status, JSON_CT, body, {}


def paper_to_crossref(paper: SyntheticPaper) -> dict[str, Any]:
    """Convert a SyntheticPaper into a Crossref Work object."""
    work: dict[str, Any] = {
        "DOI": paper.doi,
        "title": [paper.title],
        "subtitle": [],
        "abstract": paper.abstract or "",
        "type": "journal-article",
        "author": [
            {
                "given": "Élodie" if aid == "A1" else "Researcher",
                "family": "Müller" if aid == "A1" else aid,
                "name": CLEAN_UTF8_AUTHOR if aid == "A1" else f"Researcher {aid}",
                **({"ORCID": f"https://orcid.org/{SAMPLE_ORCID}"} if aid == "A1" else {}),
                "affiliation": [{"name": "Archipelago Institute of Open Science"}],
            }
            for aid in paper.author_ids
        ],
        "container-title": [paper.venue_name],
        "publisher": "Open Science Press",
        "ISSN": ["2049-3630"],
        "volume": "14",
        "issue": "2",
        "page": "101-118",
        "issued": {"date-parts": [[paper.year, 5, 15]]},
        "published-online": {"date-parts": [[paper.year, 5, 10]]},
        "URL": f"https://doi.org/{paper.doi}",
        "reference-count": 12,
        "reference": [{"DOI": "10.1000/ref.001"}],
        "subject": ["Computer Science"],
        "funder": [
            {"DOI": "10.13039/501100000001", "name": "Open Science Fund", "award": ["OSF-42"]}
        ],
        "license": [{"URL": paper.license_url}] if paper.license_url else [],
        "link": (
            [{"content-type": "application/pdf", "URL": paper.pdf_url}] if paper.pdf_url else []
        ),
    }
    if paper.cited_by_crossref is not None:
        work["is-referenced-by-count"] = paper.cited_by_crossref
    return work


def arxiv_atom_xml(papers: list[SyntheticPaper]) -> bytes:
    """Build an Atom 2005 + arXiv XML feed from synthetic papers."""
    selected = [p for p in papers if p.arxiv_id] or papers[:3]
    entries: list[str] = []
    for paper in selected:
        aid = paper.arxiv_id or f"2401.{paper.index:05d}v1"
        pdf_href = paper.pdf_url or f"https://arxiv.org/pdf/{aid}.pdf"
        entries.append(
            "<entry>"
            f"<id>https://arxiv.org/abs/{escape(aid)}</id>"
            f"<title>{escape(paper.title)}</title>"
            f"<summary>{escape(paper.abstract or 'No abstract')}</summary>"
            f"<published>{paper.year}-05-15T00:00:00Z</published>"
            f"<updated>{paper.year}-06-01T00:00:00Z</updated>"
            '<category term="cs.LG"/>'
            f"<author><name>{escape(CLEAN_UTF8_AUTHOR)}</name></author>"
            f'<link title="pdf" type="application/pdf" href="{escape(pdf_href)}"/>'
            f"<arxiv:doi>{escape(paper.doi)}</arxiv:doi>"
            "</entry>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom" '
        'xmlns:arxiv="http://arxiv.org/schemas/atom">' + "".join(entries) + "</feed>"
    )
    return xml.encode("utf-8")


def handle_datacite(path: str) -> tuple[int, str, bytes, dict[str, str]]:
    """Build DataCite /dois and /dois/<doi> responses."""
    item = {
        "id": DATACITE_DOI,
        "attributes": {
            "doi": DATACITE_DOI,
            "titles": [{"title": "SciBench-2025 Open Benchmark Dataset and Checkpoints"}],
            "descriptions": [
                {
                    "description": (
                        "Curated scholarly graph benchmark dataset artifact "
                        "with DataCite DOI and reproducibility config."
                    )
                }
            ],
            "types": {"resourceTypeGeneral": "Dataset"},
            "creators": [{"name": CLEAN_UTF8_AUTHOR}],
            "publisher": "Zenodo",
            "publicationYear": 2024,
            "container": {"title": "Zenodo"},
            "url": f"https://doi.org/{DATACITE_DOI}",
            "citationCount": 25,
            "fundingReferences": [
                {"funderName": "Open Science Fund", "awardNumber": "OSF-42", "awardTitle": "OSF"}
            ],
            "relatedIdentifiers": [
                {"relatedIdentifier": TEN_AUTHOR_DOI, "relationType": "IsSupplementTo"}
            ],
        },
    }
    if path == "/dois":
        return json_response({"data": [item]})
    doi_key = unquote(path.removeprefix("/dois/")).lower()
    if doi_key == DATACITE_DOI:
        return json_response({"data": item})
    return json_response({"errors": [{"status": "404"}]}, int(HTTPStatus.NOT_FOUND))


def handle_openaire(
    papers: list[SyntheticPaper], by_doi: dict[str, SyntheticPaper], params: dict[str, list[str]]
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build OpenAIRE /graph/v1/researchProducts payload with page/pageSize pagination."""
    pid = (params.get("pid") or [""])[0].strip().lower()
    if pid:
        selected = [by_doi[pid]] if pid in by_doi else []
    else:
        page = max(1, int((params.get("page") or ["1"])[0] or 1))
        page_size = max(1, int((params.get("pageSize") or ["10"])[0] or 10))
        start = (page - 1) * page_size
        selected = papers[start : start + page_size]

    results = [
        {
            "id": f"openaire::{paper.openalex_id}",
            "mainTitle": paper.title,
            "pids": [{"scheme": "doi", "value": paper.doi}],
            "authors": [{"fullName": CLEAN_UTF8_AUTHOR}],
            "descriptions": [paper.abstract or "OpenAIRE record"],
            "projects": [
                {
                    "code": "OSF-42",
                    "title": "Open Science Infrastructure",
                    "funding": [{"shortName": "OSF"}],
                }
            ],
            "bestAccessRight": {"label": "OPEN"},
            "container": {"name": paper.venue_name},
            "publicationDate": f"{paper.year}-05-15",
            "type": "article",
        }
        for paper in selected
    ]
    return json_response({"results": results})


def handle_dblp(
    papers: list[SyntheticPaper], params: dict[str, list[str]]
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build DBLP /search/publ/api JSON response supporting f offset pagination."""
    limit = max(1, int((params.get("h") or ["10"])[0] or 10))
    offset = max(0, int((params.get("f") or ["0"])[0] or 0))
    sliced = papers[offset : offset + limit]
    hits = [
        {
            "info": {
                "title": p.title,
                "authors": {"author": [{"text": CLEAN_UTF8_AUTHOR, "@pid": "00/0001"}]},
                "venue": p.venue_name,
                "year": str(p.year),
                "type": "Journal Articles",
                "key": f"journals/jds/{p.openalex_id}",
                "doi": p.doi,
                "ee": f"https://doi.org/{p.doi}",
                "url": f"https://dblp.org/rec/journals/jds/{p.openalex_id}",
            }
        }
        for p in sliced
    ]
    return json_response({"result": {"hits": {"hit": hits}}})


def handle_europepmc(
    papers: list[SyntheticPaper], params: dict[str, list[str]]
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build Europe PMC /europepmc/webservices/rest/search response with cursorMark."""
    size = max(1, int((params.get("pageSize") or ["10"])[0] or 10))
    cursor = (params.get("cursorMark") or ["*"])[0].strip()
    offset = 0 if cursor in {"", "*"} or not cursor.isdigit() else max(0, int(cursor))
    sliced = papers[offset : offset + size]
    results = [
        {
            "pmid": str(39000000 + p.index),
            "pmcid": f"PMC11000{p.index:02d}",
            "doi": p.doi,
            "title": p.title,
            "abstractText": p.abstract or "",
            "journalTitle": p.venue_name,
            "firstPublicationDate": f"{p.year}-05-15",
            "pubYear": str(p.year),
            "pubType": "journal article",
            "isOpenAccess": "Y" if p.is_oa else "N",
            "citedByCount": p.cited_by_openalex or 0,
            "authorString": CLEAN_UTF8_AUTHOR,
            "authorList": {
                "author": [{"fullName": CLEAN_UTF8_AUTHOR, "affiliation": "Archipelago Institute"}]
            },
            "fullTextUrlList": {
                "fullTextUrl": (
                    [{"url": p.pdf_url, "documentStyle": "pdf", "availability": "Open access"}]
                    if p.pdf_url
                    else []
                )
            },
        }
        for p in sliced
    ]
    payload: dict[str, Any] = {"resultList": {"result": results}}
    next_offset = offset + len(sliced)
    if next_offset < len(papers):
        payload["nextCursorMark"] = str(next_offset)
    return json_response(payload)


def handle_pubmed(
    papers: list[SyntheticPaper], path: str, params: dict[str, list[str]]
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build NCBI E-utilities esearch.fcgi and esummary.fcgi responses."""
    if path.endswith("esearch.fcgi"):
        retmax = max(1, int((params.get("retmax") or ["5"])[0] or 5))
        retstart = max(0, int((params.get("retstart") or ["0"])[0] or 0))
        ids = [str(39000000 + p.index) for p in papers[retstart : retstart + retmax]]
        return json_response({"esearchresult": {"idlist": ids}})
    raw_ids = [i.strip() for i in (params.get("id") or ["39000001"])[0].split(",") if i.strip()]
    summary: dict[str, Any] = {}
    for pmid in raw_ids:
        idx = max(1, int(pmid) - 39000000) if pmid.isdigit() else 1
        paper = papers[min(idx - 1, len(papers) - 1)]
        summary[pmid] = {
            "title": paper.title,
            "articleids": [{"idtype": "doi", "value": paper.doi}],
            "authors": [{"name": CLEAN_UTF8_AUTHOR}],
            "fulljournalname": paper.venue_name,
            "source": "J Det Scientom",
            "pubdate": f"{paper.year} May 15",
        }
    return json_response({"result": summary})


def handle_opencitations(
    by_doi: dict[str, SyntheticPaper], path: str
) -> tuple[int, str, bytes, dict[str, str]]:
    """Build OpenCitations citation-count, incoming citations, and outgoing references."""
    if "/citation-count/doi:" in path:
        doi = unquote(path.split("/citation-count/doi:", 1)[1]).lower()
        paper = by_doi.get(doi)
        count = (
            paper.cited_by_opencitations
            if paper and paper.cited_by_opencitations is not None
            else 0
        )
        return json_response([{"count": str(count)}])
    if "/citations/doi:" in path:
        doi = unquote(path.split("/citations/doi:", 1)[1]).lower()
        paper = by_doi.get(doi)
        if paper is not None and paper.cited_by_opencitations == 0:
            return json_response([])
        return json_response(
            [{"citing": "10.1000/citing.2024.001", "cited": doi, "creation": "2024-06-01"}]
        )
    if "/references/doi:" in path:
        doi = unquote(path.split("/references/doi:", 1)[1]).lower()
        return json_response(
            [{"citing": doi, "cited": "10.1000/ref.001", "creation": "2023-01-15"}]
        )
    return json_response([], int(HTTPStatus.OK))
