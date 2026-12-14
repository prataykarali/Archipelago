"""Unit tests for Gate C1.2 sufficiency states, policy gating, 8-layer verifier, and thread safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from engine.envelope import (  # noqa: E402
    SUFFICIENCY_CONFLICTED,
    SUFFICIENCY_INSUFFICIENT,
    SUFFICIENCY_PARTIAL,
    SUFFICIENCY_RETRIEVAL_ERROR,
    SUFFICIENCY_SUFFICIENT,
    SUFFICIENCY_UNVERIFIABLE,
)
from engine.graph import LibraryGraph  # noqa: E402
from engine.pipeline import InferencePipeline  # noqa: E402
from engine.stages.qualify_gate import assess_sufficiency  # noqa: E402
from engine.stages.verify_audit import verify_response  # noqa: E402


class _MockCatalog:
    def __init__(self, passages: list[dict[str, Any]], *, last_load_error: str = "") -> None:
        self.passages = passages
        self.last_load_error = last_load_error

    def get_retriever(self):
        return None


def test_partial_sufficiency_preserved_and_not_upgraded() -> None:
    passages = [
        {
            "doc_id": "ostep/08_paging.pdf",
            "source_id": "ostep_08",
            "source_title": "OSTEP Paging",
            "passage_id": "p_paging_1",
            "page": 4,
            "text": (
                "Paging divides virtual memory into fixed-size pages and uses "
                "a page table to translate virtual addresses into physical frames."
            ),
            "domain": "Operating Systems",
        }
    ]
    cat = _MockCatalog(passages)
    # Multi-part query where second part (quantum annealing) is missing
    query = "How does paging use a page table and how does quantum annealing optimize?"
    text, env = InferencePipeline.run(query, catalog=cat)
    assert env.sufficiency_assessment.state == SUFFICIENCY_PARTIAL
    assert env.policy_decision.template_id == "T8"
    assert env.verification_report.final_state == SUFFICIENCY_PARTIAL
    assert "Not supported by current snapshot" in text


def test_scoped_conflict_detection_ignores_unrelated_corpus_rows() -> None:
    cat_no_conflict = _MockCatalog(
        [
            {
                "doc_id": "ostep/08_paging.pdf",
                "source_id": "ostep_08",
                "source_title": "OSTEP Paging",
                "passage_id": "p_1",
                "page": 4,
                "text": "Paging splits virtual memory into fixed-size pages mapped by page tables.",
                "domain": "Operating Systems",
            },
            {
                "doc_id": "unrelated_cache.pdf",
                "source_id": "unrel",
                "source_title": "Unrelated Crypto",
                "passage_id": "p_unrel",
                "page": 2,
                "text": "Quantum lattice cryptography never runs in O(n) worst case.",
                "domain": "Information Security",
            },
        ]
    )
    _, env_clean = InferencePipeline.run("How does paging work?", catalog=cat_no_conflict)
    assert env_clean.sufficiency_assessment.state != SUFFICIENCY_CONFLICTED

    cat_conflict = _MockCatalog(
        [
            {
                "doc_id": "papers/idx_a.pdf",
                "source_id": "src_a",
                "source_title": "Index Bounds A",
                "passage_id": "p_a",
                "page": 2,
                "text": (
                    "Balanced search indexes guarantee logarithmic lookup complexity and never degrade "
                    "beyond bounded worst case tree depth."
                ),
                "domain": "Database Systems",
            },
            {
                "doc_id": "papers/idx_b.pdf",
                "source_id": "src_b",
                "source_title": "Index Bounds B",
                "passage_id": "p_b",
                "page": 6,
                "text": (
                    "Balanced search indexes guarantee logarithmic lookup complexity and can exceed "
                    "bounded depth under dynamic splits."
                ),
                "domain": "Database Systems",
            },
        ]
    )
    text_c, env_c = InferencePipeline.run("How do balanced search indexes behave?", catalog=cat_conflict)
    assert env_c.sufficiency_assessment.state == SUFFICIENCY_CONFLICTED
    assert env_c.policy_decision.template_id == "OP-3"
    assert "OP-3" in text_c


def test_verified_hops_zero_blocks_prerequisite_claims() -> None:
    cat = _MockCatalog(
        [
            {
                "doc_id": "ostep/08_paging.pdf",
                "source_id": "ostep_08",
                "source_title": "OSTEP Paging",
                "passage_id": "p_1",
                "page": 4,
                "text": "Paging translates virtual memory pages into physical frames via page tables.",
                "domain": "Operating Systems",
            }
        ]
    )
    text, env = InferencePipeline.run(
        "What should I learn before paging as a prerequisite?",
        catalog=cat,
        candidate_graph_hops=2,
    )
    assert env.sufficiency_assessment.verified_hops == 0
    assert env.sufficiency_assessment.candidate_graph_hops == 2
    assert env.sufficiency_assessment.state == SUFFICIENCY_UNVERIFIABLE
    assert env.policy_decision.template_id == "OP-1"
    assert "OP-1" in text


def test_retrieval_error_forces_op4_no_parametric_fallback() -> None:
    called = False

    def _never_called(*_args, **_kwargs):
        nonlocal called
        called = True
        return "Parametric fallback should never execute."

    cat_err = _MockCatalog([], last_load_error="remote_http_503")
    text, env = InferencePipeline.run(
        "What is virtual memory?", catalog=cat_err, generator_fn=_never_called
    )
    assert called is False
    assert env.sufficiency_assessment.state == SUFFICIENCY_RETRIEVAL_ERROR
    assert env.policy_decision.template_id == "OP-4"
    assert env.policy_decision.allow_parametric_fallback is False
    assert "OP-4" in text


def test_8layer_verifier_strips_fabricated_citations_and_monotonic_downgrades() -> None:
    cat = _MockCatalog(
        [
            {
                "doc_id": "ostep/09_tlbs.pdf",
                "source_id": "ostep_09",
                "source_title": "OSTEP TLBs",
                "passage_id": "p_tlb_1",
                "page": 3,
                "text": "The translation lookaside buffer caches recent virtual to physical address mappings.",
                "domain": "Operating Systems",
            }
        ]
    )

    def _leaky_generator(system_msg, evidence, plan, decision):
        assert "<retrieved_evidence>" in system_msg
        return (
            "The translation lookaside buffer caches address mappings [S1]. "
            "Additionally quantum chromodynamics proves holographic entropy bounds [S99]. "
            "This follows a verified graph edge across external textbooks."
        )

    text, env = InferencePipeline.run(
        "What is a translation lookaside buffer?",
        catalog=cat,
        generator_fn=_leaky_generator,
    )
    assert "[S99]" not in text
    assert "verified graph edge" not in text.lower()
    assert env.verification_report.entailment_method == "lexical_entailment_proxy_v1"
    assert "S99" in env.verification_report.stripped_citations
    assert env.verification_report.final_state == SUFFICIENCY_UNVERIFIABLE

    # Verify monotonic_downgrade invariant directly on assess_sufficiency -> verify_response
    suff = assess_sufficiency(env.query_plan, env.retrieval_outcome, [])
    assert suff.state == SUFFICIENCY_INSUFFICIENT
    _, rep = verify_response(
        "Nothing supported", env.query_plan, suff, env.policy_decision, []
    )
    assert rep.final_state == SUFFICIENCY_INSUFFICIENT


def test_thread_local_graph_query_and_concurrent_pipelines() -> None:
    graph = LibraryGraph.__new__(LibraryGraph)
    graph._query_tls = threading.local()
    observed: list[tuple[str, str]] = []

    def _worker(tag: str) -> None:
        graph._query = f"query-{tag}"
        time.sleep(0.02)
        observed.append((tag, graph._query))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(_worker, ["a", "b", "c", "d"]))

    assert all(q == f"query-{tag}" for tag, q in observed)

    cat = _MockCatalog(
        [
            {
                "doc_id": "ostep/08_paging.pdf",
                "source_id": "ostep_08",
                "source_title": "OSTEP Paging",
                "passage_id": "p_p1",
                "page": 4,
                "text": "Paging splits memory into fixed-size pages translated through page tables.",
                "domain": "Operating Systems",
            }
        ]
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(
                lambda q: InferencePipeline.run(q, catalog=cat)[1],
                [
                    "How does paging translate through page tables?",
                    "Unknown unrelated zebra protocol?",
                    "How does paging translate through page tables?",
                    "Unknown unrelated zebra protocol?",
                ],
            )
        )
    assert results[0].verification_report.final_state == SUFFICIENCY_SUFFICIENT
    assert results[1].verification_report.final_state == SUFFICIENCY_INSUFFICIENT
    assert results[2].verification_report.final_state == SUFFICIENCY_SUFFICIENT
    assert results[3].verification_report.final_state == SUFFICIENCY_INSUFFICIENT
