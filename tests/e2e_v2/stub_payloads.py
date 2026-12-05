"""Deterministic HTTP payload dispatcher for scholarly provider stubs."""

from __future__ import annotations

from http import HTTPStatus
import re
from typing import Any
from urllib.parse import parse_qs, unquote

from tests.e2e_v2.fixtures_scholarly import (
    CLEAN_UTF8_AUTHOR,
    INSTITUTION_ID,
    OA_VENUE_ID,
    SAMPLE_S2_AUTHOR_ID,
    TOTAL_DISTINCT_AUTHORS,
    SyntheticPaper,
    build_openalex_work,
    build_scholarly_fixture_bundle,
)
from tests.e2e_v2.pdf_fixtures import build_deterministic_pdf_bytes
from tests.e2e_v2.stub_payloads_extra import (
    ATOM_CT,
    DEFAULT_PAGE_LIMIT,
    HTML_CT,
    JSON_CT,
    PDF_CT,
    arxiv_atom_xml,
    handle_datacite,
    handle_dblp,
    handle_europepmc,
    handle_openaire,
    handle_opencitations,
    handle_pubmed,
    json_response,
    paper_to_crossref,
)
from tests.e2e_v2.stub_payloads_venues import (
    handle_clarivate,
    handle_core,
    handle_doaj,
    handle_scopus,
)

S2_AUTHOR_WORKS = 14
S2_AUTHOR_CITATIONS = 240
S2_AUTHOR_H_INDEX = 7
S2_AUTHOR_ID_BASE = 200000
ARXIV_VERSION_RE = re.compile(r"v\d+$")

__all__ = ["JSON_CT", "StubPayloadRouter"]


def _s2_author_id(aid: str) -> str:
    if aid == "A1":
        return SAMPLE_S2_AUTHOR_ID
    if aid.startswith("A") and aid[1:].isdigit():
        return str(S2_AUTHOR_ID_BASE + int(aid[1:]))
    return str(S2_AUTHOR_ID_BASE + 1)


def _paper_to_s2(paper: SyntheticPaper) -> dict[str, Any]:
    return {
        "paperId": paper.s2_id,
        "title": paper.title,
        "abstract": paper.abstract,
        "year": paper.year,
        "venue": paper.venue_name,
        "url": f"https://www.semanticscholar.org/paper/{paper.s2_id}",
        "citationCount": paper.cited_by_s2,
        "referenceCount": 12,
        "influentialCitationCount": 4 if paper.cited_by_s2 else 0,
        "publicationDate": f"{paper.year}-05-15",
        "publicationTypes": ["JournalArticle"],
        "fieldsOfStudy": ["Computer Science"],
        "isOpenAccess": paper.is_oa,
        "openAccessPdf": {"url": paper.pdf_url} if paper.pdf_url else None,
        "externalIds": {
            "DOI": paper.doi,
            **({"ArXiv": paper.arxiv_id} if paper.arxiv_id else {}),
            "PubMed": str(39000000 + paper.index),
        },
        "authors": [
            {
                "authorId": _s2_author_id(aid),
                "name": CLEAN_UTF8_AUTHOR if aid == "A1" else f"Researcher {aid}",
            }
            for aid in paper.author_ids
        ],
    }


class StubPayloadRouter:
    """Resolve /_stub/<host>/<path>?<query> into provider-accurate responses."""

    def __init__(self) -> None:
        self._bundle = build_scholarly_fixture_bundle()
        self._papers: list[SyntheticPaper] = self._bundle["papers"]
        self._by_doi: dict[str, SyntheticPaper] = {p.doi.lower(): p for p in self._papers}
        self._by_oa_id: dict[str, SyntheticPaper] = {p.openalex_id: p for p in self._papers}
        self._by_s2_id: dict[str, SyntheticPaper] = {p.s2_id: p for p in self._papers}
        self._by_arxiv: dict[str, SyntheticPaper] = {}
        for paper in self._papers:
            if paper.arxiv_id:
                low = paper.arxiv_id.lower()
                self._by_arxiv[low] = paper
                self._by_arxiv[ARXIV_VERSION_RE.sub("", low)] = paper
        self._authors: dict[str, dict[str, Any]] = self._bundle["authors"]
        self._pdf_bytes = build_deterministic_pdf_bytes()

    def dispatch(
        self, host: str, path: str, query_string: str
    ) -> tuple[int, str, bytes, dict[str, str]]:
        """Dispatch a stub request to the corresponding scholarly provider handler."""
        params = parse_qs(query_string, keep_blank_values=True)
        norm_host = host.lower().strip()
        if norm_host == "api.openalex.org":
            return self._handle_openalex(path, params)
        if norm_host == "api.semanticscholar.org":
            return self._handle_s2(path, params)
        if norm_host == "api.crossref.org":
            return self._handle_crossref(path, params)
        if norm_host == "pub.orcid.org":
            return self._handle_orcid(path)
        if norm_host in {"export.arxiv.org", "arxiv.org"}:
            return self._handle_arxiv(path)
        if norm_host == "api.datacite.org":
            return handle_datacite(path)
        if norm_host == "api.openaire.eu":
            return handle_openaire(self._papers, self._by_doi, params)
        if norm_host == "dblp.org":
            return handle_dblp(self._papers, params)
        if norm_host == "www.ebi.ac.uk":
            return handle_europepmc(self._papers, params)
        if norm_host == "eutils.ncbi.nlm.nih.gov":
            return handle_pubmed(self._papers, path, params)
        if norm_host == "api.opencitations.net":
            return handle_opencitations(self._by_doi, path)
        if norm_host == "doaj.org":
            return handle_doaj(self._papers, path, params)
        if norm_host == "api.core.ac.uk":
            return handle_core(self._papers, params)
        if norm_host == "api.elsevier.com":
            return handle_scopus(path)
        if norm_host == "api.clarivate.com":
            return handle_clarivate(params)
        if norm_host == "research.google":
            return int(HTTPStatus.FORBIDDEN), HTML_CT, b"<html>Forbidden</html>", {}
        return int(HTTPStatus.NOT_FOUND), JSON_CT, b'{"error":"unknown_stub_host"}', {}

    def _slice(self, items: list[Any], page: int, size: int) -> list[Any]:
        start = max(0, (page - 1) * size)
        return items[start : start + size]

    def _handle_openalex(
        self, path: str, params: dict[str, list[str]]
    ) -> tuple[int, str, bytes, dict[str, str]]:
        if path.startswith("/works/"):
            wid = unquote(path.removeprefix("/works/")).strip().split("/")[-1]
            paper = self._by_oa_id.get(wid) or self._by_doi.get(wid.removeprefix("doi:").lower())
            if paper is None:
                return json_response({"error": "not_found"}, int(HTTPStatus.NOT_FOUND))
            return json_response(build_openalex_work(paper))
        if path.startswith("/works"):
            flt = (params.get("filter") or [""])[0]
            if flt.startswith("doi:"):
                raw_dois = [
                    d.replace("https://doi.org/", "").strip().lower()
                    for d in flt[4:].split("|")
                    if d.strip()
                ]
                matched = [
                    build_openalex_work(self._by_doi[d]) for d in raw_dois if d in self._by_doi
                ]
                return json_response({"results": matched})
            page = int((params.get("page") or ["1"])[0] or 1)
            per_page = int((params.get("per-page") or [str(DEFAULT_PAGE_LIMIT)])[0])
            works = [build_openalex_work(p) for p in self._slice(self._papers, page, per_page)]
            return json_response({"results": works})
        if path.startswith("/authors/"):
            aid = unquote(path.removeprefix("/authors/")).strip().split("/")[-1]
            if aid in self._authors:
                return json_response(self._authors[aid])
            return json_response({"error": "not_found"}, int(HTTPStatus.NOT_FOUND))
        if path.startswith("/authors"):
            flt = (params.get("filter") or [""])[0]
            ids = [
                part.split("/")[-1].strip()
                for part in flt.replace("openalex_id:", "").split("|")
                if part.strip()
            ]
            results = [self._authors[aid] for aid in ids if aid in self._authors]
            return json_response({"results": results})
        if path.startswith("/sources/"):
            sid = unquote(path.removeprefix("/sources/")).strip().split("/")[-1]
            if sid == OA_VENUE_ID:
                return json_response(self._bundle["venue"])
            return json_response({"error": "not_found"}, int(HTTPStatus.NOT_FOUND))
        if path.startswith("/sources"):
            return json_response({"results": [self._bundle["venue"]]})
        if path.startswith("/institutions/"):
            iid = unquote(path.removeprefix("/institutions/")).strip().split("/")[-1]
            if iid == INSTITUTION_ID:
                return json_response(self._bundle["institution"])
            return json_response({"error": "not_found"}, int(HTTPStatus.NOT_FOUND))
        if path.startswith("/institutions"):
            return json_response({"results": [self._bundle["institution"]]})
        return json_response({"error": "not_found"}, int(HTTPStatus.NOT_FOUND))

    def _handle_s2(
        self, path: str, params: dict[str, list[str]]
    ) -> tuple[int, str, bytes, dict[str, str]]:
        if path.startswith("/graph/v1/paper/search"):
            offset = int((params.get("offset") or ["0"])[0] or 0)
            limit = int((params.get("limit") or [str(DEFAULT_PAGE_LIMIT)])[0])
            items = [_paper_to_s2(p) for p in self._papers[offset : offset + limit]]
            return json_response({"data": items})
        if path.startswith("/graph/v1/paper/"):
            lookup = unquote(path.removeprefix("/graph/v1/paper/")).strip()
            upper = lookup.upper()
            paper: SyntheticPaper | None = None
            if upper.startswith("DOI:"):
                paper = self._by_doi.get(lookup[4:].strip().lower())
            elif upper.startswith("ARXIV:"):
                akey = lookup[6:].strip().lower()
                paper = self._by_arxiv.get(akey) or self._by_arxiv.get(
                    ARXIV_VERSION_RE.sub("", akey)
                )
            else:
                paper = self._by_s2_id.get(lookup) or self._by_doi.get(lookup.lower())
            if paper is None:
                return json_response({"error": "Paper not found"}, int(HTTPStatus.NOT_FOUND))
            return json_response(_paper_to_s2(paper))
        if path.startswith("/graph/v1/author/"):
            sid = unquote(path.removeprefix("/graph/v1/author/")).strip()
            if sid == SAMPLE_S2_AUTHOR_ID:
                name = CLEAN_UTF8_AUTHOR
                aliases = ["E. Muller"]
                homepage = "https://example.org/elodie"
            elif sid.isdigit() and (S2_AUTHOR_ID_BASE + 1) <= int(sid) <= (
                S2_AUTHOR_ID_BASE + TOTAL_DISTINCT_AUTHORS
            ):
                num = int(sid) - S2_AUTHOR_ID_BASE
                name = f"Researcher A{num}"
                aliases = [f"A{num} Alt"]
                homepage = f"https://example.org/a{num}"
            else:
                return json_response({"error": "Author not found"}, int(HTTPStatus.NOT_FOUND))
            return json_response(
                {
                    "authorId": sid,
                    "name": name,
                    "aliases": aliases,
                    "affiliations": ["Archipelago Institute of Open Science"],
                    "homepage": homepage,
                    "paperCount": S2_AUTHOR_WORKS,
                    "citationCount": S2_AUTHOR_CITATIONS,
                    "hIndex": S2_AUTHOR_H_INDEX,
                    "url": f"https://www.semanticscholar.org/author/{sid}",
                }
            )
        return json_response({"error": "not_found"}, int(HTTPStatus.NOT_FOUND))

    def _handle_crossref(
        self, path: str, params: dict[str, list[str]]
    ) -> tuple[int, str, bytes, dict[str, str]]:
        if path == "/works":
            rows = int((params.get("rows") or [str(DEFAULT_PAGE_LIMIT)])[0])
            offset = int((params.get("offset") or ["0"])[0] or 0)
            items = [paper_to_crossref(p) for p in self._papers[offset : offset + rows]]
            return json_response({"message": {"items": items}})
        doi_key = unquote(path.removeprefix("/works/")).lower()
        paper = self._by_doi.get(doi_key)
        if paper is None:
            return json_response({"status": "failed"}, int(HTTPStatus.NOT_FOUND))
        return json_response({"message": paper_to_crossref(paper)})

    def _handle_orcid(self, path: str) -> tuple[int, str, bytes, dict[str, str]]:
        if path.endswith("/person"):
            return json_response(
                {"name": {"given-names": {"value": "Élodie"}, "family-name": {"value": "Müller"}}}
            )
        return json_response(
            {
                "person": {
                    "name": {
                        "given-names": {"value": "Élodie"},
                        "family-name": {"value": "Müller"},
                        "credit-name": {"value": CLEAN_UTF8_AUTHOR},
                    }
                },
                "activities-summary": {
                    "works": {"group": [{"work-summary": [{"title": {"title": {"value": "W1"}}}]}]},
                    "employments": {
                        "affiliation-group": [
                            {
                                "summaries": [
                                    {
                                        "employment-summary": {
                                            "organization": {
                                                "name": "Archipelago Institute of Open Science"
                                            }
                                        }
                                    }
                                ]
                            }
                        ]
                    },
                },
            }
        )

    def _handle_arxiv(self, path: str) -> tuple[int, str, bytes, dict[str, str]]:
        if path.startswith("/pdf/"):
            return int(HTTPStatus.OK), PDF_CT, self._pdf_bytes, {}
        return int(HTTPStatus.OK), ATOM_CT, arxiv_atom_xml(self._papers), {}
