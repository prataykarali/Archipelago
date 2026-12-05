"""M2 unit tests for caps removal, >200 author queueing, no citation blending, and fulltext."""

from __future__ import annotations

from typing import Any

import pytest

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.contracts.okf_models import (
    PaperAuthor,
    PaperIdentifiers,
    PaperRecord,
    ProvenancePointer,
)
from archipelago.scholarly.discovery.canonicalizer import Canonicalizer
from archipelago.scholarly.intelligence.enrichment import (
    TTLCache,
    apply_author_collision_statuses,
    detect_author_collisions,
    enrich_authors,
    enrich_papers_multi_provider,
    retry_enrichment_queue,
)
from archipelago.scholarly.intelligence.enrichment_http import _record_citation_obs
from archipelago.scholarly.intelligence.search import discover, validate_options
from archipelago.scholarly.intelligence.search_dedup import deduplicate_rows


class _Resp:
    def __init__(self, status_code: int = 200, json_data: Any = None) -> None:
        self.status_code = status_code
        self._json = json_data or {}
        self.ok = 200 <= status_code < 400

    def json(self) -> Any:
        return self._json

    def raise_for_status(self) -> None:
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.mark.unit
def test_top_k_and_hostapp_caps_lifted(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    sys.path.insert(0, "host_inference")
    from hostapp import research_providers
    from hostapp.routes import research_jobs

    assert validate_options({"topic": "graph neural networks", "top_k": 55})["top_k"] == 55

    class ManyOrchestrator:
        def discover_with_status(
            self, query: str, limit: int
        ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            items = [
                {
                    "paper": PaperRecord(
                        paper_id=f"p-{i}",
                        title=f"Graph Neural Networks Study {i}",
                        abstract="Graph neural networks improve molecular prediction.",
                        identifiers=PaperIdentifiers(doi=f"10.1000/gnn.{i}"),
                        authors=[PaperAuthor(name=f"Author {i}")],
                        venue="ICLR",
                        publication_date="2024-05-01",
                        is_open_access=True,
                    ),
                    "source": "openalex",
                    "provenance": ProvenancePointer(
                        source_type="openalex",
                        artifact_sha256="a" * 64,
                        source_url=f"https://openalex.org/W{i}",
                    ),
                    "citation_count": i,
                    "source_metadata": {
                        "volume": "12",
                        "issue": "4",
                        "pages": "100-110",
                        "preprint_published_link": f"https://doi.org/10.1000/gnn.{i}",
                    },
                }
                for i in range(45)
            ]
            return items, [{"source": "openalex", "status": "live", "record_count": 45}]

    run = discover({"topic": "graph neural networks", "top_k": 45}, ManyOrchestrator())  # type: ignore[arg-type]
    assert len(run["papers"]) == 45
    first = run["papers"][0]
    assert first["volume"] == "12" and first["issue"] == "4" and first["pages"] == "100-110"
    assert first["full_text_availability"] == "ABSTRACT_AND_METADATA_ONLY"
    assert first["google_scholar_status"] == FieldStatus.PROVIDER_UNSUPPORTED.value
    assert first["field_statuses"]["volume"]["status"] == FieldStatus.VERIFIED.value
    assert research_jobs.MAX_PAPERS == 500 and research_jobs.MIN_PAPERS == 1

    captured: dict[str, Any] = {}

    class FakeClient:
        def get(self, session: Any, provider: str, url: str, **kwargs: Any) -> tuple[_Resp, None]:
            captured.update(kwargs.get("params") or {})
            return _Resp(json_data={"resultList": {"result": []}}), None

    monkeypatch.setattr(research_providers, "reliability_client", lambda: FakeClient())
    research_providers.europe_pmc_papers("transformers", "u1", limit=45)
    assert captured["pageSize"] == 45


@pytest.mark.unit
def test_uncapped_paper_enrichment_200_author_queue_retry_and_collisions() -> None:
    papers_15 = [
        {
            "paper_id": f"p{i}",
            "doi": f"10.1000/test.{i}",
            "identifiers": {},
            "authors": [],
            "provenance": [],
            "source_metadata": {},
            "year": 2024,
        }
        for i in range(15)
    ]

    class MultiSess:
        def get(
            self,
            url: str,
            params: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None,
            timeout: int = 8,
        ) -> _Resp:
            if "api.openalex.org/works" in url:
                return _Resp(
                    json_data={
                        "results": [
                            {
                                "id": f"https://openalex.org/W{i}",
                                "doi": f"https://doi.org/10.1000/test.{i}",
                                "cited_by_count": 10 + i,
                                "biblio": {
                                    "volume": "7",
                                    "issue": "2",
                                    "first_page": "1",
                                    "last_page": "9",
                                },
                            }
                            for i in range(15)
                        ]
                    }
                )
            if "api.crossref.org/works/" in url:
                return _Resp(
                    json_data={
                        "message": {
                            "volume": "7",
                            "issue": "2",
                            "page": "1-9",
                            "is-referenced-by-count": 12,
                        }
                    }
                )
            return _Resp(status_code=404)

    audit = enrich_papers_multi_provider(papers_15, session=MultiSess())  # type: ignore[arg-type]
    assert audit["providers"]["openalex"]["successes"] == 15
    assert audit["providers"]["crossref"]["successes"] == 15
    assert papers_15[14]["volume"] == "7" and papers_15[14]["pages"] == "1-9"

    many_authors = [
        {
            "paper_id": "big-paper",
            "authors": [{"name": f"Researcher {i}", "orcid": None} for i in range(205)],
            "source_metadata": {
                "author_openalex_ids": [f"https://openalex.org/A{1000 + i}" for i in range(205)]
            },
        }
    ]

    class AuthorBatchSess:
        def get(self, url: str, params: dict[str, Any] | None = None, timeout: int = 8) -> _Resp:
            if "/authors/A" in url:
                aid = url.rsplit("/", 1)[-1]
                return _Resp(json_data={"id": f"https://openalex.org/{aid}"})
            flt = (params or {}).get("filter", "").replace("openalex_id:", "")
            ids = [x for x in flt.split("|") if x]
            return _Resp(
                json_data={
                    "results": [
                        {
                            "id": f"https://openalex.org/{aid}",
                            "display_name": f"Name {aid}",
                            "works_count": 5,
                            "cited_by_count": 20,
                            "summary_stats": {"h_index": 3, "i10_index": 1},
                        }
                        for aid in ids
                    ]
                }
            )

    queue: list[dict[str, Any]] = []
    obs = enrich_authors(many_authors, session=AuthorBatchSess(), queue_out=queue)  # type: ignore[arg-type]
    assert len(obs) == 205 and len(queue) == 5
    assert (
        sum(1 for o in obs if o["enrichment_status"] == FieldStatus.ENRICHMENT_PENDING.value) == 5
    )

    run_state = {"author_observations": obs, "enrichment_queue": queue}
    retried = retry_enrichment_queue(run_state, session=AuthorBatchSess(), max_items=10)  # type: ignore[arg-type]
    assert (
        retried["processed"] == 5 and retried["resolved"] == 5 and not run_state["enrichment_queue"]
    )
    resolved_pending = [o for o in run_state["author_observations"] if o["id"] == "A1204"]
    assert resolved_pending and resolved_pending[0]["name"] == "Name A1204"
    single_q = {
        "author_observations": [],
        "enrichment_queue": [
            {
                "entity_type": "author",
                "provider": "openalex",
                "author_id": "A9999",
                "name": "Fallback Name",
                "orcid": "0000-0001-0000-0000",
                "status": "ENRICHMENT_PENDING",
            }
        ],
    }
    retry_enrichment_queue(single_q, session=AuthorBatchSess(), max_items=5)  # type: ignore[arg-type]
    assert single_q["author_observations"][0]["name"] == "Fallback Name"

    collisions = detect_author_collisions(
        [
            {
                "paper_id": "p1",
                "authors": [{"name": "Alex Kim"}],
                "source_metadata": {"author_openalex_ids": ["A1"]},
            },
            {
                "paper_id": "p2",
                "authors": [{"name": "Alex Kim"}],
                "source_metadata": {"author_openalex_ids": ["A2"]},
            },
        ]
    )
    assert collisions == ["alex kim"]
    sample_obs = [{"name": "Alex Kim", "field_status": FieldStatus.VERIFIED.value}]
    apply_author_collision_statuses(sample_obs, collisions)
    assert sample_obs[0]["field_status"] == FieldStatus.IDENTITY_AMBIGUOUS.value


@pytest.mark.unit
def test_no_cross_provider_citation_blending_and_ttl_cache() -> None:
    p_oa = PaperRecord(title="Citation Paper", identifiers=PaperIdentifiers(doi="10.1000/cit1"))
    p_cr = PaperRecord(title="Citation Paper", identifiers=PaperIdentifiers(doi="10.1000/cit1"))
    cands = [
        {
            "source": "openalex",
            "paper": p_oa,
            "citation_count": 4,
            "provenance": ProvenancePointer(source_type="openalex", artifact_sha256="a" * 64),
        },
        {
            "source": "crossref",
            "paper": p_cr,
            "citation_count": 30,
            "provenance": ProvenancePointer(source_type="crossref", artifact_sha256="b" * 64),
        },
    ]
    merged = Canonicalizer().canonicalize_candidates(cands)
    assert (
        len(merged) == 1
        and merged[0]["citation_count"] == 4
        and merged[0]["citation_provider"] == "openalex"
    )
    assert len(merged[0]["citation_observations"]) == 2
    assert (
        merged[0]["field_statuses"]["citation_count"]["status"]
        == FieldStatus.CONFLICTING_SOURCES.value
    )

    _record_citation_obs(merged[0], "semantic_scholar", True)  # type: ignore[arg-type]
    assert len(merged[0]["citation_observations"]) == 2

    rows = deduplicate_rows(
        [
            {
                "paper_id": "a",
                "title": "Preprint Study",
                "authors": [{"name": "Ada"}],
                "published_vs_preprint": "preprint",
                "doi": None,
                "provenance": [],
                "citation_observations": [{"provider": "arxiv", "count": 0}],
            },
            {
                "paper_id": "b",
                "title": "Preprint Study",
                "authors": [{"name": "Ada"}],
                "published_vs_preprint": "published",
                "doi": "10.1000/pub1",
                "provenance": [],
                "citation_observations": [{"provider": "crossref", "count": 10}],
            },
        ]
    )
    assert len(rows) == 1 and len(rows[0]["citation_observations"]) == 2
    assert (
        rows[0]["field_statuses"]["citation_count"]["status"]
        == FieldStatus.CONFLICTING_SOURCES.value
    )

    cache = TTLCache(max_entries=2, ttl_seconds=60.0)
    cache.set("k1", {"v": 1})
    cache.set("k2", {"v": 2})
    cache.set("k3", {"v": 3})
    assert "k1" not in cache and "k3" in cache
