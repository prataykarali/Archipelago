"""Offline self-tests verifying the E2E harness, stubs, fixtures, and validators."""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from io import BytesIO
import os
from pathlib import Path
from typing import Any

import openpyxl
import pytest
import requests

from archipelago.scholarly.acquisition.pdf_parser import PDFParser
from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.intelligence.enrichment_http import (
    _AUTHOR_CACHE,
    _S2_AUTHOR_CACHE,
    _VENUE_CACHE,
)
from archipelago.scholarly.intelligence.search import discover
from archipelago.scholarly.intelligence.workbook import build_workbook
from tests.e2e_v2 import browser_harness
from tests.e2e_v2.client import ResearchE2EClient
from tests.e2e_v2.fixtures_scholarly import (
    CONFLICTING_DOI,
    DATACITE_DOI,
    FORMULA_INJ_DOI,
    FORMULA_INJECTION_STRINGS,
    HTML_ENTITY_ABSTRACT,
    HTML_ENTITY_TITLE,
    HTML_UTF8_DOI,
    MISSING_METRICS_DOI,
    POOL_PAPER_COUNT,
    SAMPLE_ORCID,
    SAMPLE_S2_AUTHOR_ID,
    TEN_AUTHOR_DOI,
    TOTAL_DISTINCT_AUTHORS,
    ZERO_CITED_DOI,
    build_scholarly_fixture_bundle,
)
from tests.e2e_v2.pdf_fixtures import (
    VERIFIABLE_EVIDENCE_QUOTES,
    build_deterministic_pdf_bytes,
    deterministic_pdf_sha256,
)
from tests.e2e_v2.smoke_workbook_helper import (
    build_valid_r3_workbook_bytes as _build_valid_r3_workbook_bytes,
)
from tests.e2e_v2.stub_providers import StubProviderServer, reset_scholarly_caches
from tests.e2e_v2.xlsx_validator import REFERENCE_SHEETS, RELATIONAL_SHEETS, assert_valid_xlsx_bytes

STATUS_OK = int(HTTPStatus.OK)
STATUS_TOO_MANY = int(HTTPStatus.TOO_MANY_REQUESTS)
STATUS_ACCEPTED = int(HTTPStatus.ACCEPTED)
STATUS_FORBIDDEN = int(HTTPStatus.FORBIDDEN)
STATUS_NOT_FOUND = int(HTTPStatus.NOT_FOUND)
MIN_PAPER_POOL = 35
MIN_DISTINCT_AUTHORS = 215
TEN_AUTHORS = 10
LOCAL_HTTP_TIMEOUT_SEC = 5.0


def _mutate_xlsx(raw: bytes, mutate: Callable[[openpyxl.Workbook], None]) -> bytes:
    wb = openpyxl.load_workbook(BytesIO(raw))
    mutate(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.tier1
def test_stub_provider_endpoints_and_faults(stub_provider_server: StubProviderServer) -> None:
    """All stubbed scholarly endpoints serve real HTTP payloads, clear TTLCache, and respect faults."""
    oa = "https://api.openalex.org"
    s2 = "https://api.semanticscholar.org/graph/v1"
    oc = "https://api.opencitations.net/index/v2"
    ncbi = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    endpoints = (
        (f"{oa}/works?search=graph&per-page=5&page=1", STATUS_OK, "results"),
        (f"{oa}/works?filter=doi:{CONFLICTING_DOI}", STATUS_OK, "results"),
        (f"{oa}/authors?filter=openalex_id:A1|A2", STATUS_OK, "results"),
        (f"{oa}/authors/A13", STATUS_OK, "Researcher A13"),
        (f"{oa}/sources/S1001", STATUS_OK, "Journal of Deterministic"),
        (f"{oa}/institutions/I2001", STATUS_OK, "Archipelago Institute"),
        (f"{s2}/paper/search?query=graph&limit=5", STATUS_OK, "data"),
        (f"{s2}/paper/DOI:{CONFLICTING_DOI}", STATUS_OK, "citationCount"),
        (f"{s2}/paper/ARXIV:2401.00001v1", STATUS_OK, TEN_AUTHOR_DOI),
        (f"{s2}/paper/DOI:10.1000/nonexistent", STATUS_NOT_FOUND, "not found"),
        (f"{s2}/author/{SAMPLE_S2_AUTHOR_ID}", STATUS_OK, "Élodie Müller"),
        (f"{s2}/author/200013", STATUS_OK, "Researcher A13"),
        ("https://api.crossref.org/works?query=graph&rows=5", STATUS_OK, "message"),
        (f"https://api.crossref.org/works/{TEN_AUTHOR_DOI}", STATUS_OK, "message"),
        (f"https://pub.orcid.org/v3.0/{SAMPLE_ORCID}/record", STATUS_OK, "activities-summary"),
        (f"https://pub.orcid.org/v3.0/{SAMPLE_ORCID}/person", STATUS_OK, "name"),
        ("https://api.datacite.org/dois?query=scibench", STATUS_OK, "data"),
        (f"https://api.datacite.org/dois/{DATACITE_DOI}", STATUS_OK, "data"),
        (
            f"https://api.openaire.eu/graph/v1/researchProducts?pid={TEN_AUTHOR_DOI}",
            STATUS_OK,
            "results",
        ),
        ("https://dblp.org/search/publ/api?q=graph&format=json&h=5&f=5", STATUS_OK, "result"),
        (
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=graph&format=json",
            STATUS_OK,
            "nextCursorMark",
        ),
        (f"{ncbi}/esearch.fcgi?db=pubmed&term=graph&retmode=json", STATUS_OK, "esearchresult"),
        (f"{ncbi}/esummary.fcgi?db=pubmed&id=39000001&retmode=json", STATUS_OK, "result"),
        (f"{oc}/citation-count/doi:{CONFLICTING_DOI}", STATUS_OK, "count"),
        (f"{oc}/citations/doi:{CONFLICTING_DOI}", STATUS_OK, "citing"),
        (f"{oc}/references/doi:{CONFLICTING_DOI}", STATUS_OK, "cited"),
        (
            "https://doaj.org/api/search/articles/scholarly%20graph?page=1&pageSize=2",
            STATUS_OK,
            "bibjson",
        ),
        (
            "https://doaj.org/api/search/journals/issn:2049-3630",
            STATUS_OK,
            "Double blind peer review",
        ),
        (
            "https://api.core.ac.uk/v3/search/works?q=scholarly+graph&limit=5&offset=0",
            STATUS_OK,
            "results",
        ),
    )
    session = requests.Session()
    try:
        for url, expected_status, marker in endpoints:
            resp = session.get(url, timeout=LOCAL_HTTP_TIMEOUT_SEC)
            assert resp.status_code == expected_status, url
            assert marker in resp.text, f"Missing {marker!r} in {url}"

        arxiv_resp = session.get(
            "https://export.arxiv.org/api/query?search_query=all:graph",
            timeout=LOCAL_HTTP_TIMEOUT_SEC,
        )
        assert arxiv_resp.status_code == STATUS_OK and "<entry>" in arxiv_resp.text
        pdf_resp = session.get(
            "https://arxiv.org/pdf/2401.00001v1.pdf", timeout=LOCAL_HTTP_TIMEOUT_SEC
        )
        assert pdf_resp.status_code == STATUS_OK and pdf_resp.content.startswith(b"%PDF-1.4")
        assert (
            session.get("https://research.google/pubs/", timeout=LOCAL_HTTP_TIMEOUT_SEC).status_code
            == STATUS_FORBIDDEN
        )

        stub_provider_server.set_fault(
            "api.opencitations.net", STATUS_TOO_MANY, headers={"Retry-After": "1"}, remaining=1
        )
        rl_resp = session.get(
            f"{oc}/citation-count/doi:{CONFLICTING_DOI}", timeout=LOCAL_HTTP_TIMEOUT_SEC
        )
        assert rl_resp.status_code == STATUS_TOO_MANY and rl_resp.headers.get("Retry-After") == "1"

        stub_provider_server.set_fault(
            "dblp.org",
            STATUS_ACCEPTED,
            body=b"<html>not a bot</html>",
            content_type="text/html",
            remaining=1,
        )
        bot_resp = session.get(
            "https://dblp.org/search/publ/api?q=graph&format=json", timeout=LOCAL_HTTP_TIMEOUT_SEC
        )
        assert bot_resp.status_code == STATUS_ACCEPTED and "not a bot" in bot_resp.text

        with pytest.raises(requests.ConnectionError, match="Blocked unstubbed external host"):
            session.get("https://example.org/must-fail-closed", timeout=LOCAL_HTTP_TIMEOUT_SEC)

        _AUTHOR_CACHE.set("A1", {"id": "A1"})
        _S2_AUTHOR_CACHE.set("144000001", {"name": "test"})
        _VENUE_CACHE.set("S1001", {"id": "S1001"})
        reset_scholarly_caches()
        assert len(_AUTHOR_CACHE) == 0 and len(_S2_AUTHOR_CACHE) == 0 and len(_VENUE_CACHE) == 0
    finally:
        session.close()


@pytest.mark.tier1
def test_fixtures_scholarly_discover_and_pdf_parser(
    tmp_path: Path, stub_provider_server: StubProviderServer
) -> None:
    """Verify paper pool, >215 authors, real discover()+build_workbook() compatibility, and PDFParser."""
    del stub_provider_server
    bundle = build_scholarly_fixture_bundle()
    papers = bundle["papers"]
    assert len(papers) == POOL_PAPER_COUNT >= MIN_PAPER_POOL
    assert (
        len({aid for p in papers for aid in p.author_ids})
        == TOTAL_DISTINCT_AUTHORS
        > MIN_DISTINCT_AUTHORS
    )

    by_doi = {p.doi: p for p in papers}
    assert len(by_doi[TEN_AUTHOR_DOI].author_ids) == TEN_AUTHORS
    conflict = by_doi[CONFLICTING_DOI]
    assert (
        len(
            {
                conflict.cited_by_openalex,
                conflict.cited_by_s2,
                conflict.cited_by_crossref,
                conflict.cited_by_opencitations,
            }
        )
        == 4
    )
    assert by_doi[ZERO_CITED_DOI].cited_by_openalex == 0
    assert (
        by_doi[MISSING_METRICS_DOI].cited_by_openalex is None
        and by_doi[MISSING_METRICS_DOI].abstract is None
    )
    assert "&amp;amp;" in HTML_ENTITY_TITLE and "<jats:p>" in HTML_ENTITY_ABSTRACT
    assert "Élodie Müller" in HTML_ENTITY_TITLE and "\u03b1-divergence" in HTML_ENTITY_ABSTRACT
    assert any(s.startswith(("=", "+", "@", "-")) for s in FORMULA_INJECTION_STRINGS)

    res = discover({"topic": "scholarly graph", "top_k": POOL_PAPER_COUNT})
    assert len(res["papers"]) >= MIN_PAPER_POOL
    expected_dois = {
        TEN_AUTHOR_DOI,
        CONFLICTING_DOI,
        ZERO_CITED_DOI,
        MISSING_METRICS_DOI,
        HTML_UTF8_DOI,
        FORMULA_INJ_DOI,
        DATACITE_DOI,
    }
    assert expected_dois.issubset({p["doi"] for p in res["papers"]})
    assert_valid_xlsx_bytes(build_workbook(res).getvalue())

    pdf_path = tmp_path / "fixture.pdf"
    pdf_path.write_bytes(build_deterministic_pdf_bytes())
    sections: dict[str, list[dict[str, Any]]] = PDFParser().parse_pdf(
        pdf_path, deterministic_pdf_sha256()
    )["sections"]
    for section_key, quote in VERIFIABLE_EVIDENCE_QUOTES.items():
        assert quote in " ".join(span["text"] for span in sections[section_key])


@pytest.mark.tier1
def test_xlsx_validator_accepts_valid_and_rejects_invalid() -> None:
    """Validate M4 16-sheet workbook, 31-char truncation, placeholders, timestamps, and 0-vs-status."""
    valid_bytes = _build_valid_r3_workbook_bytes()
    headers = {
        "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "Cache-Control": "private, no-store",
        "X-Archipelago-Export-Schema": "relational-v3",
    }
    wb = assert_valid_xlsx_bytes(valid_bytes, expected_schema="relational-v3", headers=headers)
    assert len(wb.sheetnames) == len(RELATIONAL_SHEETS) + len(REFERENCE_SHEETS)

    assert_valid_xlsx_bytes(
        _mutate_xlsx(
            valid_bytes,
            lambda w: setattr(
                w["Provider Health & Errors"], "title", "Provider Health and Extraction "
            ),
        )
    )
    for bad_payload in (b"col1,col2\n1,2\n", b"<html><body>err</body></html>", b'{"ok":false}'):
        with pytest.raises(AssertionError):
            assert_valid_xlsx_bytes(bad_payload)

    with pytest.raises(AssertionError, match="Data Dictionary"):
        assert_valid_xlsx_bytes(_mutate_xlsx(valid_bytes, lambda w: w.remove(w["Data Dictionary"])))
    with pytest.raises(AssertionError, match="formula"):
        assert_valid_xlsx_bytes(
            _mutate_xlsx(
                valid_bytes, lambda w: w["Papers"].cell(row=2, column=2, value="=CMD('evil')")
            )
        )
    with pytest.raises(AssertionError, match="ranking"):
        assert_valid_xlsx_bytes(
            _mutate_xlsx(
                valid_bytes,
                lambda w: w["Papers"].cell(row=1, column=7, value="Discovery Fit Score"),
            )
        )

    def _placeholder_mutator(val: str) -> Callable[[openpyxl.Workbook], None]:
        def _apply(w: openpyxl.Workbook) -> None:
            w["Authors"].cell(row=2, column=3, value=val)

        return _apply

    for placeholder in ("\u2014", "N/A", "n/a", "NULL", "None", "unknown"):
        with pytest.raises(AssertionError, match="placeholder"):
            assert_valid_xlsx_bytes(_mutate_xlsx(valid_bytes, _placeholder_mutator(placeholder)))

    def _drop_ts(w: openpyxl.Workbook) -> None:
        w["Data Dictionary"].delete_rows(2, 1)
        w["Papers"].cell(row=2, column=6, value="2024-05-15")

    with pytest.raises(AssertionError, match="snapshot timestamp"):
        assert_valid_xlsx_bytes(_mutate_xlsx(valid_bytes, _drop_ts))
    with pytest.raises(AssertionError, match="Unverified zero"):
        assert_valid_xlsx_bytes(
            _mutate_xlsx(
                valid_bytes,
                lambda w: w["Provenance and Field Status"].cell(
                    row=2, column=5, value=FieldStatus.NOT_REPORTED.value
                ),
            )
        )
    with pytest.raises(AssertionError, match="Unverified zero"):
        assert_valid_xlsx_bytes(
            _mutate_xlsx(
                valid_bytes,
                lambda w: w["Citation Metrics"].cell(
                    row=2, column=4, value=FieldStatus.NOT_REPORTED.value
                ),
            )
        )


@pytest.mark.tier1
def test_local_e2e_client_boots_hostapp_and_serves_routes(e2e_client: ResearchE2EClient) -> None:
    """Verify ResearchE2EClient boots local hostapp cleanly and resolves lazy base_url."""
    assert e2e_client.check_readiness()["ok"] is True
    assert e2e_client.base_url.startswith("http://127.0.0.1:")
    for page_path in ("/research", "/research/topics"):
        resp = e2e_client.get(page_path)
        assert resp.status_code == STATUS_OK and "<html" in resp.text.casefold()
    runs_resp = e2e_client.get("/api/research/intelligence/runs")
    assert runs_resp.status_code == STATUS_OK and isinstance(runs_resp.json().get("runs"), list)


@pytest.mark.tier1
def test_live_base_url_http_and_browser_harness_smoke(
    live_base_url: str, request: pytest.FixtureRequest
) -> None:
    """Verify ephemeral HTTP server responds to requests.get and Playwright smoke works."""
    resp = requests.get(f"{live_base_url}/api/readiness", timeout=LOCAL_HTTP_TIMEOUT_SEC)
    assert resp.status_code == STATUS_OK and resp.json().get("ok") is True
    assert callable(browser_harness.BrowserHarness) and hasattr(
        browser_harness, "DEFAULT_RESEARCH_PAGES"
    )
    if os.environ.get("RUN_PLAYWRIGHT", "").strip().lower() in {"1", "true", "yes"}:
        harness: browser_harness.BrowserHarness = request.getfixturevalue("browser_harness")
        page = harness.open_page("/research")
        harness.assert_clean_text(page)
        harness.assert_no_errors()
