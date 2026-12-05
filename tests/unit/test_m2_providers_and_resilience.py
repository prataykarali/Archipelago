"""M2 unit tests for multi-source providers, resilience client, pagination, and fallback."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.biomed_sources import (
    fetch_orcid_record,
    search_europe_pmc,
    search_pubmed,
)
from archipelago.scholarly.discovery.core_source import search_core_works
from archipelago.scholarly.discovery.doaj_source import lookup_doaj_journal, search_doaj_articles
from archipelago.scholarly.discovery.extended_sources import (
    fetch_opencitations_edges,
    fetch_opencitations_for_dois,
    search_dblp,
)
from archipelago.scholarly.discovery.iemcrp_adapter import IEMCRPAdapter
from archipelago.scholarly.discovery.live_sources import LiveResearchSources
from archipelago.scholarly.discovery.oai_pmh_adapter import search_oai_pmh
from archipelago.scholarly.discovery.opac_adapter import OPACAdapter
from archipelago.scholarly.discovery.provider_selector import select_providers
from archipelago.scholarly.discovery.resilient_http import ProviderReliabilityClient
from archipelago.scholarly.discovery.venue_catalogs import (
    fetch_clarivate_journal_metrics,
    fetch_scopus_venue_metrics,
    lookup_core_conference_rank,
    lookup_scimago_catalog,
)


class _Resp:
    def __init__(
        self,
        *,
        status_code: int = 200,
        json_data: Any = None,
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self._json = json_data
        self.headers = headers or {"content-type": "application/json"}
        if content is not None:
            self.content = content
        elif json_data is not None:
            self.content = json.dumps(json_data).encode("utf-8")
        else:
            self.content = b""
        self.text = self.content.decode("utf-8", errors="replace")
        self.ok = 200 <= status_code < 400

    def json(self) -> Any:
        return json.loads(self.text) if self._json is None else self._json

    def raise_for_status(self) -> None:
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.mark.unit
def test_provider_reliability_client_lru_cache_and_circuit_breaker() -> None:
    client = ProviderReliabilityClient(max_cache_entries=2)
    calls: list[str] = []

    class FakeSess:
        def get(self, url: str, params: dict[str, Any] | None = None, timeout: int = 5) -> _Resp:
            calls.append(f"{url}:{params}")
            return _Resp(json_data={"ok": url})

    sess = FakeSess()
    r1, _ = client.get(sess, "openalex", "https://api.example/1", ttl_seconds=60.0)
    r2, _ = client.get(sess, "openalex", "https://api.example/1", ttl_seconds=60.0)
    assert r1 is not None and r2 is not None and len(calls) == 1
    client.get(sess, "openalex", "https://api.example/2", ttl_seconds=60.0)
    client.get(sess, "openalex", "https://api.example/3", ttl_seconds=60.0)
    assert client.cache_size() == 2

    class FailingSess:
        def get(self, url: str, timeout: int = 5) -> _Resp:
            return _Resp(status_code=503, content=b"down")

    fail_sess = FailingSess()
    for _ in range(3):
        client.get(fail_sess, "scopus", "https://api.example/fail", ttl_seconds=0.0, max_retries=0)
    resp, err = client.get(
        fail_sess, "scopus", "https://api.example/fail", ttl_seconds=0.0, max_retries=0
    )
    assert resp is None and err is not None and err.startswith("circuit_open:")


@pytest.mark.unit
def test_dblp_europe_pmc_pubmed_paginate_past_legacy_caps() -> None:
    class PagedSess:
        def get(
            self,
            url: str,
            params: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None,
            timeout: int = 10,
        ) -> _Resp:
            p = params or {}
            if "dblp.org" in url:
                off = int(p.get("f", 0))
                cnt = min(int(p.get("h", 100)), 110 - off)
                hits = [
                    {
                        "info": {
                            "title": f"DBLP {off + i}",
                            "key": f"conf/icml/p{off + i}",
                            "year": "2024",
                            "authors": {"author": [{"text": "Ada Lovelace"}]},
                        }
                    }
                    for i in range(max(0, cnt))
                ]
                return _Resp(json_data={"result": {"hits": {"hit": hits}}})
            if "ebi.ac.uk" in url:
                cur = p.get("cursorMark", "*")
                start, cnt = (0, 100) if cur == "*" else (100, 15)
                items = [
                    {
                        "id": f"P{start + i}",
                        "pmid": f"900{start + i}",
                        "title": f"EPMC {start + i}",
                        "journalTitle": "Bioinformatics",
                        "journalVolume": "40",
                        "issue": "2",
                        "pageInfo": "10-20",
                        "isOpenAccess": "Y",
                    }
                    for i in range(cnt)
                ]
                return _Resp(json_data={"nextCursorMark": "c2", "resultList": {"result": items}})
            if "esearch.fcgi" in url:
                ret = int(p.get("retstart", 0))
                cnt = 100 if ret == 0 else 12
                return _Resp(
                    json_data={
                        "esearchresult": {"idlist": [str(1000 + ret + i) for i in range(cnt)]}
                    }
                )
            ids = str(p.get("id", "")).split(",")
            return _Resp(
                json_data={
                    "result": {
                        pid: {
                            "title": f"PubMed {pid}",
                            "volume": "12",
                            "issue": "3",
                            "pages": "1-9",
                            "authors": [{"name": "Grace Hopper"}],
                        }
                        for pid in ids
                        if pid
                    }
                }
            )

    sess = PagedSess()
    dblp_res = search_dblp(sess, "transformers", limit=110)  # type: ignore[arg-type]
    assert len(dblp_res["records"]) == 110 and dblp_res["pages_fetched"] == 2
    epmc_res = search_europe_pmc(sess, "genomics", limit=115)  # type: ignore[arg-type]
    assert len(epmc_res["records"]) == 115 and epmc_res["pages_fetched"] == 2
    assert epmc_res["records"][0]["source_metadata"]["volume"] == "40"
    pm_res = search_pubmed(sess, "genomics", limit=112)  # type: ignore[arg-type]
    assert len(pm_res["records"]) == 112 and pm_res["pages_fetched"] == 2
    assert pm_res["records"][0]["source_metadata"]["pages"] == "1-9"


@pytest.mark.unit
def test_opencitations_uncapped_not_reported_empty_and_edges() -> None:
    class OcSess:
        def get(self, url: str, timeout: int = 8) -> _Resp:
            if "citation-count" in url:
                return _Resp(json_data=[] if url.endswith("10.1000/empty") else [{"count": "4"}])
            if "/citations/" in url:
                return _Resp(json_data=[{"citing": "10.1000/c1"}])
            return _Resp(json_data=[{"cited": "10.1000/r1"}])

    dois = [f"10.1000/d{i}" for i in range(12)] + ["10.1000/empty"]
    res = fetch_opencitations_for_dois(OcSess(), dois)  # type: ignore[arg-type]
    assert len(res) == 13 and res["10.1000/d0"]["count"] == 4
    assert res["10.1000/empty"]["count"] is None
    assert res["10.1000/empty"]["field_status"] == FieldStatus.NOT_REPORTED.value
    edges = fetch_opencitations_edges(OcSess(), "10.1000/d0")  # type: ignore[arg-type]
    assert edges["incoming"] == ["10.1000/c1"] and edges["outgoing"] == ["10.1000/r1"]


@pytest.mark.unit
def test_doaj_core_scimago_scopus_clarivate_oai_pmh_and_selector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class CatalogSess:
        def get(
            self,
            url: str,
            params: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None,
            timeout: int = 15,
        ) -> _Resp:
            if "doaj.org/api/search/articles" in url:
                return _Resp(
                    json_data={
                        "results": [
                            {
                                "id": "doaj-1",
                                "bibjson": {
                                    "title": "Open Science Methods",
                                    "year": "2024",
                                    "month": "03",
                                    "start_page": "12",
                                    "end_page": "25",
                                    "identifier": [
                                        {"type": "doi", "id": "10.1234/doaj1"},
                                        {"type": "eissn", "id": "1234-567X"},
                                    ],
                                    "journal": {
                                        "title": "Open Journal",
                                        "volume": "5",
                                        "number": "1",
                                    },
                                    "author": [{"name": "Linus Torvalds"}],
                                    "link": [{"type": "fulltext", "url": "https://doaj.org/p.pdf"}],
                                    "license": [{"type": "CC BY"}],
                                },
                            }
                        ]
                    }
                )
            if "doaj.org/api/search/journals" in url:
                return _Resp(
                    json_data={
                        "results": [
                            {
                                "bibjson": {
                                    "title": "Open Journal",
                                    "publisher": {"name": "Open Pub"},
                                    "eissn": "1234-567X",
                                    "apc": {"has_apc": False},
                                    "editorial": {"review_process": ["Double blind"]},
                                }
                            }
                        ]
                    }
                )
            if "api.core.ac.uk" in url:
                return _Resp(
                    json_data={
                        "results": [
                            {
                                "id": "99",
                                "title": "CORE Repository Work",
                                "doi": "10.5555/core99",
                                "yearPublished": 2023,
                                "downloadUrl": "https://core.ac.uk/download/pdf/99.pdf",
                                "authors": [{"name": "Alan Turing"}],
                            }
                        ]
                    }
                )
            if "api.elsevier.com" in url:
                return _Resp(
                    json_data={
                        "serial-metadata-response": {
                            "entry": [
                                {
                                    "citeScoreYearInfoList": {"citeScoreCurrentMetric": "8.4"},
                                    "SNIPList": {"SNIP": [{"$": "1.9"}]},
                                    "SJRList": {"SJR": [{"$": "2.1"}]},
                                }
                            ]
                        }
                    }
                )
            if "api.clarivate.com" in url:
                return _Resp(
                    json_data={
                        "hits": [
                            {
                                "metrics": {"impactMetrics": {"jif": 6.5, "jif5Years": 7.1}},
                                "ranks": {"jif": [{"quartile": "Q1", "category": "CS AI"}]},
                            }
                        ]
                    }
                )
            xml_body = (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/" '
                b'xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" '
                b'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                b"<ListRecords><record><header><identifier>oai:repo:1</identifier></header>"
                b"<metadata><oai_dc:dc><dc:title>Institutional Graph Study</dc:title>"
                b"<dc:creator>Marie Curie</dc:creator><dc:identifier>10.1000/oai1</dc:identifier>"
                b"<dc:date>2024-02-01</dc:date></oai_dc:dc></metadata></record>"
                b"</ListRecords></OAI-PMH>"
            )
            return _Resp(content=xml_body, headers={"content-type": "application/xml"})

    sess = CatalogSess()
    doaj_arts = search_doaj_articles(sess, "open science", 10)  # type: ignore[arg-type]
    assert doaj_arts["records"][0]["source_metadata"]["pages"] == "12-25"
    doaj_j = lookup_doaj_journal(sess, "1234567x")  # type: ignore[arg-type]
    assert doaj_j["in_doaj"] is True and doaj_j["has_apc"] is False
    core_res = search_core_works(sess, "repository", 10)  # type: ignore[arg-type]
    assert core_res["records"][0]["pdf_url"] == "https://core.ac.uk/download/pdf/99.pdf"

    monkeypatch.delenv("ARCHIPELAGO_SCIMAGO_CATALOG_PATH", raising=False)
    monkeypatch.delenv("ELSEVIER_API_KEY", raising=False)
    monkeypatch.delenv("CLARIVATE_API_KEY", raising=False)
    assert (
        lookup_scimago_catalog(["1234-567X"])["field_status"]
        == FieldStatus.LICENSE_RESTRICTED.value
    )
    assert (
        fetch_scopus_venue_metrics(sess, "1234-567X")["field_status"]
        == FieldStatus.LICENSE_RESTRICTED.value
    )  # type: ignore[arg-type]
    assert (
        fetch_clarivate_journal_metrics(sess, "1234-567X")["field_status"]
        == FieldStatus.LICENSE_RESTRICTED.value
    )  # type: ignore[arg-type]

    scimago_csv = tmp_path / "scimago.csv"
    scimago_csv.write_text(
        "Issn;SJR;SJR Best Quartile;Categories;Year\n1234-567X;2,45;Q1;AI;2024\n"
    )
    sjr = lookup_scimago_catalog(["1234567X"], catalog_path=str(scimago_csv))
    assert sjr["sjr"] == 2.45 and sjr["sjr_quartile"] == "Q1"

    core_csv = tmp_path / "core.csv"
    core_csv.write_text("Acronym,Title,Rank,Year\nICML,Intl Conf Machine Learning,A*,2024\n")
    assert (
        lookup_core_conference_rank("ICML 2024", year=2024, catalog_path=str(core_csv))["core_rank"]
        == "A*"
    )

    monkeypatch.setenv("ELSEVIER_API_KEY", "k1")
    monkeypatch.setenv("CLARIVATE_API_KEY", "k2")
    scopus = fetch_scopus_venue_metrics(sess, "1234-567X")  # type: ignore[arg-type]
    clar = fetch_clarivate_journal_metrics(sess, "1234-567X")  # type: ignore[arg-type]
    assert scopus["citescore"] == "8.4" and clar["official_jif"] == 6.5

    oai = search_oai_pmh(sess, "graph", 10, repo_urls=["https://repo.example/oai"])  # type: ignore[arg-type]
    assert len(oai["records"]) == 1 and oai["records"][0]["paper"].identifiers.doi == "10.1000/oai1"
    assert {"doaj", "core"}.issubset(set(select_providers("neural networks")["selected"]))


@pytest.mark.unit
def test_anything_api_fallback_only_on_failure_and_institutional_adapters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BotBlockedSess:
        def get(
            self,
            url: str,
            params: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None,
            timeout: int = 15,
        ) -> _Resp:
            if "iemcrp" in url:
                return _Resp(status_code=503, content=b"down")
            return _Resp(
                status_code=202,
                content=b"<html>not a bot</html>",
                headers={"content-type": "text/html"},
            )

    sources = LiveResearchSources(session=BotBlockedSess())  # type: ignore[arg-type]
    monkeypatch.delenv("ARCHIPELAGO_ENABLE_ANYTHING_API_FALLBACK", raising=False)
    blocked = sources.search("dblp", "transformers", 5)
    assert blocked.status == "blocked_bot_challenge" and blocked.records == []

    monkeypatch.setenv("ARCHIPELAGO_ENABLE_ANYTHING_API_FALLBACK", "1")
    monkeypatch.setattr(
        "archipelago.scholarly.discovery.live_sources.AnythingApiBridge.is_available",
        lambda self: True,
    )
    monkeypatch.setattr(
        "archipelago.scholarly.discovery.live_sources.AnythingApiBridge.search_scholarly_fallback",
        lambda self, src, q, limit: {
            "status": "live",
            "raw_sha256": "abc",
            "records": [{"source": src, "title": "Fallback Paper"}],
        },
    )
    recovered = sources.search("dblp", "transformers", 5)
    assert recovered.status == "live" and recovered.method == "anything_api_fallback"
    assert fetch_orcid_record(BotBlockedSess(), "0000-0001-0000-0000") is None  # type: ignore[arg-type]
    assert (
        IEMCRPAdapter(session=BotBlockedSess()).fetch_library_portal_info()["retrieval_mode"]
        == "link_manifest"
    )  # type: ignore[arg-type]
    assert isinstance(OPACAdapter(session=BotBlockedSess())._search_html("algorithms", 2), list)  # type: ignore[arg-type]
