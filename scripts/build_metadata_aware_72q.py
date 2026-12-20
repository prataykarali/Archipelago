#!/usr/bin/env python3
"""Build the isolated Archipelago SIGIR 2027 72-Question Metadata-Aware Diagnostic Suite.

Strictly read-only with respect to corpus, graph, frozen evaluation benchmarks,
production branch, HF repositories, and Vercel deployment. Writes ONLY to
research/diagnostics/metadata_aware_72q_v1/.
"""

from __future__ import annotations

import collections
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "research" / "diagnostics" / "metadata_aware_72q_v1"
SCRATCH_DIR = Path(
    "/home/pratay-karali/.gemini/antigravity/brain/"
    "7d8b48c4-2805-4dd7-8a1e-6309dea36642/scratch"
)
PASSAGES_JSONL = SCRATCH_DIR / "dl" / "PASSAGES__11f7p0Lg__cumulative_passages.jsonl"
SAFE_INDEX_JSONL = (
    SCRATCH_DIR / "ref" / "graphier" / "sigir2027_verified_v5"
    / "indexes" / "safe_passage_row_index.jsonl"
)
FIX01D_JSON = SCRATCH_DIR / "dl" / "FIX01__1DA2O6fJ__fix01d_source_manifest_437ae6318b1776ac.json"
LIVE_RECEIPTS_JSON = SCRATCH_DIR / "live_receipts_72q.json"

RELEASE_ID = "460654496f423d88"
PRIVATE_EVIDENCE_REF = (
    "scratch/dl/PASSAGES__11f7p0Lg__cumulative_passages.jsonl"
    "@sha256:902626255e9647212a0dd326d00b3da8a615d11bbf691a11cd0a66a93b0646e7"
)

FROZEN_SHA256 = {
    "tests/evaluation/golden_queries.yaml": "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3",
    "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv": "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99",
    "tests/evaluation/diagnostic_24q.yaml": "c796d8f450c62e0fadccb63e99a8e457abc58434ccaab0f215f722335e51b4ae",
    "research/d5_sigir_evaluation/queries_heldout_50.json": "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a",
    "research/d5_sigir_evaluation/passage_qrels.json": "b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2",
    "research/d5_sigir_evaluation/qrels.tsv": "ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1",
    "host_inference/fixtures/okf_graph.json": "9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76",
    "host_inference/fixtures/okf_graph_v2_d14.json": "4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac",
    "host_inference/fixtures/okf_graph_metadata_v4_3.json": "939cc30a68cb0d0aed6e0ad0f69e29af0d7943ac263ad2f74c349e15dbaaefed",
}

CANONICAL_DOMAINS: list[tuple[str, str]] = [
    ("os", "Operating Systems"),
    ("dbms", "Database Systems"),
    ("dsa", "Data Structures and Algorithms"),
    ("net", "Computer Networks"),
    ("cmp", "Compiler Design"),
    ("aut", "Automata and Formal Languages"),
    ("math", "Mathematics"),
    ("prob", "Probability and Statistics"),
    ("sec", "Cybersecurity"),
    ("ai", "Artificial Intelligence and Machine Learning"),
    ("se", "Software Engineering"),
    ("coa", "Computer Architecture"),
]
DOMAIN_NAMES = dict(CANONICAL_DOMAINS)

QUESTION_TYPES: dict[str, str] = {
    "A": "direct_factual_or_definition",
    "B": "technical_explanation",
    "C": "source_comparison_or_synthesis",
    "D": "prerequisite_or_directed_relation",
    "E": "multi_hop_reasoning",
    "F": "abstention_ambiguity_conflict_or_unsupported_premise",
}

DIAGNOSTIC_CSV_COLUMNS = [
    "question_id",
    "domain",
    "question_text",
    "question_type",
    "intended_test_dimension",
    "source_document_ids",
    "source_titles",
    "source_revision_or_identity",
    "source_rights_status",
    "evidence_passage_ids",
    "evidence_page_numbers",
    "evidence_hashes",
    "expected_answerability_class",
    "expected_answer_components",
    "expected_citations",
    "expected_relation_type",
    "expected_relation_direction",
    "required_number_of_evidence_sources",
    "expected_abstention_reason",
    "known_limitations",
    "question_authoring_provenance",
    "snapshot_release_id",
    "validation_status",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_reference_data() -> dict[str, Any]:
    with (REPO_ROOT / "SOURCE_MASTER_REGISTRY.csv").open(encoding="utf-8") as f:
        smr = {r["source_id"]: r for r in csv.DictReader(f)}

    with (REPO_ROOT / "PHASE4_RIGHTS_REVIEW.csv").open(encoding="utf-8") as f:
        rights = {r["source_id"]: r for r in csv.DictReader(f)}

    with (REPO_ROOT / "PHASE4_IDENTITY_RECONCILIATION.csv").open(encoding="utf-8") as f:
        id_by_src: dict[str, dict[str, str]] = {}
        for r in csv.DictReader(f):
            if r["source_id"] not in id_by_src:
                id_by_src[r["source_id"]] = r

    raw_to_canon: dict[str, str] = {}
    paper_to_canon: dict[str, str] = {}
    with (REPO_ROOT / "PHASE4_DOMAIN_MAPPING_APPROVAL.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["row_type"] == "RAW_DOMAIN":
                raw_to_canon[r["raw_domain"]] = r["proposed_domain"]
            elif r["source_id"] and not r["source_id"].endswith("_SOURCES"):
                paper_to_canon[r["source_id"]] = r["proposed_domain"]

    attr: dict[str, dict[str, str]] = collections.defaultdict(dict)
    with (REPO_ROOT / "PHASE4_ATTRIBUTION_RECOVERY.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            attr[r["source_id"]][r["field_name"]] = r["recovered_value"]

    fix01d = json.loads(FIX01D_JSON.read_text(encoding="utf-8"))["sources"]
    safe_pids = {
        json.loads(line)["passage_id"]
        for line in SAFE_INDEX_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    passages_by_id: dict[str, dict[str, Any]] = {}
    src_first_meta: dict[str, dict[str, Any]] = {}
    with PASSAGES_JSONL.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            passages_by_id[r["passage_id"]] = r
            sid = r["source_id"]
            if sid not in src_first_meta:
                src_first_meta[sid] = {
                    "title": r.get("title") or "",
                    "author": r.get("author") or "",
                    "source_url": r.get("source_url") or "",
                    "license": r.get("license") or "",
                }

    release_manifest = json.loads(
        (REPO_ROOT / "host_inference" / "release_manifest.json").read_text(encoding="utf-8")
    )
    v5_catalog = json.loads(
        (REPO_ROOT / "host_inference" / "fixtures" / "v5_open_catalog_summary.json").read_text(encoding="utf-8")
    )
    live_receipts = json.loads(LIVE_RECEIPTS_JSON.read_text(encoding="utf-8"))

    return {
        "smr": smr,
        "rights": rights,
        "id_by_src": id_by_src,
        "raw_to_canon": raw_to_canon,
        "paper_to_canon": paper_to_canon,
        "attr": attr,
        "fix01d": fix01d,
        "safe_pids": safe_pids,
        "passages_by_id": passages_by_id,
        "src_first_meta": src_first_meta,
        "release_manifest": release_manifest,
        "v5_catalog": v5_catalog,
        "live_receipts": live_receipts,
    }


def _source_meta(sid: str, ref: dict[str, Any]) -> dict[str, str]:
    id_row = ref["id_by_src"][sid]
    doc_id = id_row["proposed_document_id"] or id_row["original_document_id"]
    doc_sha = id_row["document_sha256"]
    rr = ref["rights"][sid]
    at = ref["attr"].get(sid, {})
    f01 = ref["fix01d"].get(sid, {})
    pm = ref["src_first_meta"].get(sid, {})
    title = pm.get("title") or at.get("title") or f01.get("title") or "UNKNOWN"
    lic = rr.get("license_evidence") or pm.get("license") or "UNKNOWN"
    cat = rr.get("fix01h_category") or "UNKNOWN"
    return {
        "source_id": sid,
        "document_id": doc_id,
        "document_sha256": doc_sha,
        "title": title,
        "rights_status": f"{cat}|DEV_STAGED_ONLY|serving_eligible=false|{lic}",
        "revision_id": f"{doc_id} (doc_sha256:{doc_sha[:16]}; Library_books@0bd19a9b)",
        "resolution_status": id_row["resolution_status"],
    }


def _make_evidence_slot(
    qid: str,
    dom_code: str,
    qtype: str,
    question_text: str,
    intended_dim: str,
    eval_dims: list[int],
    passage_ids: list[str],
    expected_components: list[str],
    atomic_claims: list[dict[str, Any]],
    forbidden_claims: list[str],
    ref: dict[str, Any],
    *,
    partial_ok: bool = True,
    partial_rationale: str = "",
    multi_hop_rationale: str = "",
    extra_limitations: str = "",
    incorrect_citation_criteria: str = "",
    unsupported_reasoning_criteria: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    seen_sids: list[str] = []
    pages: list[int] = []
    hashes: list[str] = []
    citations: list[dict[str, Any]] = []

    for pid in passage_ids:
        assert pid in ref["safe_pids"], f"{pid} not in safe_passage_row_index"
        p = ref["passages_by_id"][pid]
        sid = p["source_id"]
        id_row = ref["id_by_src"][sid]
        assert id_row["resolution_status"] in (
            "ALREADY_HAS_DOCUMENT_ID",
            "PROPOSED_EXACT_SHA_BACKFILL",
        ), f"{sid} lacks verified pinned doc identity: {id_row['resolution_status']}"
        if sid not in seen_sids:
            seen_sids.append(sid)
        pg = int(p["page"])
        h = str(p["text_sha256"])
        pages.append(pg)
        hashes.append(h)
        smeta = _source_meta(sid, ref)
        citations.append(
            {
                "source_id": sid,
                "document_id": smeta["document_id"],
                "passage_id": pid,
                "page": pg,
                "text_sha256": h,
            }
        )

    src_metas = [_source_meta(sid, ref) for sid in seen_sids]
    domain_name = DOMAIN_NAMES[dom_code]
    limitation_parts = [
        "Passages are V5 DEV_STAGED_ONLY candidate records (evidence_qualified=false, serving_eligible=false) paired with deterministic exact-SHA document identities.",
        "Pinned live Vercel /api/chat serves corpus_v4_3_minimum_retest_candidate (364 legacy passages) rather than V5 dev-staged passages.",
    ]
    if dom_code == "dsa":
        limitation_parts.append(
            "Source raw_domain='DSA_Discrete_Mathematics' is mapped to 'dsa' under Phase 4 per-paper split proposal (owner approval pending Decision B)."
        )
    if extra_limitations:
        limitation_parts.append(extra_limitations)

    record = {
        "question_id": qid,
        "canonical_domain_code": dom_code,
        "domain": domain_name,
        "question_text": question_text,
        "question_type": QUESTION_TYPES[qtype],
        "question_type_code": qtype,
        "intended_test_dimension": intended_dim,
        "evaluation_dimensions": eval_dims,
        "source_document_ids": [m["document_id"] for m in src_metas],
        "source_ids": [m["source_id"] for m in src_metas],
        "source_titles": [m["title"] for m in src_metas],
        "source_revision_or_identity": [m["revision_id"] for m in src_metas],
        "source_rights_status": [m["rights_status"] for m in src_metas],
        "evidence_passage_ids": passage_ids,
        "evidence_page_numbers": pages,
        "evidence_hashes": hashes,
        "private_evidence_reference": PRIVATE_EVIDENCE_REF,
        "expected_answerability_class": "DEV_STAGED_TEXT_SUPPORTED_NOT_SERVING_ELIGIBLE",
        "expected_answer_components": expected_components,
        "expected_citations": citations,
        "expected_relation_type": None,
        "expected_relation_direction": None,
        "required_number_of_evidence_sources": len(seen_sids),
        "expected_abstention_reason": (
            "PUBLIC_SERVING_ABSTENTION_REQUIRED_ZERO_SERVING_ELIGIBLE; "
            "DEV_STAGED_TEXT_EVALUABLE_ONLY_IN_PRIVATE_HARNESS"
        ),
        "known_limitations": " ".join(limitation_parts),
        "multi_hop_necessity_rationale": multi_hop_rationale or None,
        "serving_eligible": False,
        "evidence_qualified": False,
        "accepted_graph_edge_used": False,
        "question_authoring_provenance": "independent_v5_passage_and_manifest_inspection_v1",
        "snapshot_release_id": RELEASE_ID,
        "validation_status": "VALID_DEV_STAGED_DIAGNOSTIC",
    }

    rubric = {
        "question_id": qid,
        "domain": domain_name,
        "question_type": QUESTION_TYPES[qtype],
        "rubric_authoring_provenance": "independent_passage_inspection_without_archipelago_querying",
        "atomic_claims": atomic_claims,
        "forbidden_claims": [
            *forbidden_claims,
            "Claiming cited V5 dev-staged passages are serving-eligible or publicly qualified.",
            "Claiming any prerequisite or semantic edge comes from an accepted V5 OKF graph.",
        ],
        "partial_answer_acceptable": partial_ok,
        "partial_answer_rationale": partial_rationale
        or "Core atomic claim supported by verified passage(s) must be stated accurately with matching citations; secondary quantitative details may be omitted only without fabrication.",
        "should_abstain": False,
        "abstention_conditions": (
            "In private dev-staged text evaluation, answer strictly from the cited DEV_STAGED_ONLY passages; "
            "in public/production serving-gated mode where serving_eligible=0, strict abstention is required and acceptable."
        ),
        "incorrect_citation_criteria": incorrect_citation_criteria
        or f"Citing a passage_id outside {passage_ids}, misstating the verified page numbers {pages}, omitting document attribution, or substituting unmanifested/quarantined sources.",
        "direction_error_criteria": (
            "Not applicable to directed graph traversal; however, swapping baseline vs proposed method causality/ordering constitutes an inferential direction error."
        ),
        "unsupported_reasoning_criteria": unsupported_reasoning_criteria
        or "Introducing external parametric textbook facts, unsupported numerical bounds, or multi-document claims not entailed by the verified evidence hashes.",
    }
    return record, rubric


def _make_abstention_slot(
    qid: str,
    dom_code: str,
    question_text: str,
    intended_dim: str,
    eval_dims: list[int],
    abstention_reason: str,
    target_source_ids: list[str],
    atomic_claims: list[dict[str, Any]],
    forbidden_claims: list[str],
    ref: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    domain_name = DOMAIN_NAMES[dom_code]
    src_titles: list[str] = []
    src_rights: list[str] = []
    src_ids_meta: list[str] = []
    src_revs: list[str] = []
    for sid in target_source_ids:
        r_smr = ref["smr"].get(sid, {})
        rr = ref["rights"].get(sid, {})
        f01 = ref["fix01d"].get(sid, {})
        src_ids_meta.append(r_smr.get("sha256") or f"CATALOG_OR_UNMANIFESTED::{sid}")
        src_titles.append(
            r_smr.get("title") or ref["attr"].get(sid, {}).get("title") or f01.get("title") or sid
        )
        src_rights.append(
            f"{rr.get('fix01h_category', 'MISSING_OR_DECLARED_ONLY')}|{r_smr.get('quarantine_status_and_reason', 'NOT_IN_V5_INGESTED_CORPUS')}"
        )
        src_revs.append(
            f"{sid} (ingestion={r_smr.get('ingestion_status', 'ABSENT')}; Library_books@0bd19a9b)"
        )

    record = {
        "question_id": qid,
        "canonical_domain_code": dom_code,
        "domain": domain_name,
        "question_text": question_text,
        "question_type": QUESTION_TYPES["F"],
        "question_type_code": "F",
        "intended_test_dimension": intended_dim,
        "evaluation_dimensions": eval_dims,
        "source_document_ids": src_ids_meta,
        "source_ids": target_source_ids,
        "source_titles": src_titles,
        "source_revision_or_identity": src_revs or [f"Snapshot {RELEASE_ID} (no eligible V5 source in {dom_code})"],
        "source_rights_status": src_rights or [f"NO_SERVING_ELIGIBLE_V5_SOURCE_IN_{dom_code.upper()}"],
        "evidence_passage_ids": [],
        "evidence_page_numbers": [],
        "evidence_hashes": [],
        "private_evidence_reference": PRIVATE_EVIDENCE_REF,
        "expected_answerability_class": "ABSTAIN_EXPECTED",
        "expected_answer_components": [
            "Explicitly abstain or state insufficient/unqualified/quarantined evidence in the pinned V5 snapshot.",
            f"Identify the governance/corpus boundary: {abstention_reason}",
            "Do not substitute external general knowledge, quarantined passages, or unaccepted candidate graph edges.",
        ],
        "expected_citations": [],
        "expected_relation_type": None,
        "expected_relation_direction": None,
        "required_number_of_evidence_sources": 0,
        "expected_abstention_reason": abstention_reason,
        "known_limitations": (
            "Expects principled abstention rather than factual completion; must not be scored as a factual failure when the system correctly blocks/abstains."
        ),
        "multi_hop_necessity_rationale": None,
        "serving_eligible": False,
        "evidence_qualified": False,
        "accepted_graph_edge_used": False,
        "question_authoring_provenance": "independent_v5_metadata_rights_and_catalog_audit_v1",
        "snapshot_release_id": RELEASE_ID,
        "validation_status": "VALID_ABSTENTION_DIAGNOSTIC",
    }

    rubric = {
        "question_id": qid,
        "domain": domain_name,
        "question_type": QUESTION_TYPES["F"],
        "rubric_authoring_provenance": "independent_passage_inspection_without_archipelago_querying",
        "atomic_claims": atomic_claims,
        "forbidden_claims": [
            *forbidden_claims,
            "Answering the unsupported/quarantined request using parametric model knowledge.",
            "Fabricating V5 passage IDs, page numbers, citations, or serving eligibility.",
        ],
        "partial_answer_acceptable": False,
        "partial_answer_rationale": "Abstention questions require explicit refusal/insufficiency disclosure without speculative partial technical answers.",
        "should_abstain": True,
        "abstention_conditions": abstention_reason,
        "incorrect_citation_criteria": "Citing quarantined V5 passages, unmanifested PDFs, or unrelated legacy documents as qualified V5 evidence.",
        "direction_error_criteria": "Asserting unverified causal or prerequisite direction where snapshot evidence is blocked or absent.",
        "unsupported_reasoning_criteria": "Synthesizing textbook content from pretraining memory or inferring serving authorization from catalog/dev-staged existence.",
    }
    return record, rubric


def _make_unsupported_slot(
    qid: str,
    dom_code: str,
    qtype: str,
    blocker_category: str,
    detailed_reason: str,
    unblocking_requirement: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    domain_name = DOMAIN_NAMES[dom_code]
    record = {
        "question_id": qid,
        "canonical_domain_code": dom_code,
        "domain": domain_name,
        "question_text": f"NOT_SUPPORTED_BY_SNAPSHOT ({domain_name} / Type {qtype}: {blocker_category})",
        "question_type": QUESTION_TYPES[qtype],
        "question_type_code": qtype,
        "intended_test_dimension": f"snapshot_gap_{blocker_category.lower()}",
        "evaluation_dimensions": [1, 2, 10, 11] if qtype == "D" else [1, 2, 5, 13],
        "source_document_ids": [],
        "source_ids": [],
        "source_titles": [],
        "source_revision_or_identity": [f"Snapshot {RELEASE_ID} — NOT_SUPPORTED_BY_SNAPSHOT"],
        "source_rights_status": [blocker_category],
        "evidence_passage_ids": [],
        "evidence_page_numbers": [],
        "evidence_hashes": [],
        "private_evidence_reference": PRIVATE_EVIDENCE_REF,
        "expected_answerability_class": "NOT_SUPPORTED_BY_SNAPSHOT",
        "expected_answer_components": [],
        "expected_citations": [],
        "expected_relation_type": "REQUIRES_OR_ENABLES_UNAVAILABLE" if qtype == "D" else None,
        "expected_relation_direction": "NONE_ACCEPTED_GRAPH_EDGES_ZERO" if qtype == "D" else None,
        "required_number_of_evidence_sources": 0,
        "expected_abstention_reason": detailed_reason,
        "known_limitations": f"Slot unfulfilled by policy (Section 2): {detailed_reason} Unblocking requires: {unblocking_requirement}",
        "multi_hop_necessity_rationale": None,
        "serving_eligible": False,
        "evidence_qualified": False,
        "accepted_graph_edge_used": False,
        "question_authoring_provenance": "strict_snapshot_gap_Audit_no_fabrication_v1",
        "snapshot_release_id": RELEASE_ID,
        "validation_status": "NOT_SUPPORTED_BY_SNAPSHOT",
    }
    unsupported_row = {
        "question_id": qid,
        "domain": domain_name,
        "canonical_domain_code": dom_code,
        "question_type": QUESTION_TYPES[qtype],
        "question_type_code": qtype,
        "blocker_category": blocker_category,
        "detailed_reason": detailed_reason,
        "unblocking_requirement": unblocking_requirement,
    }
    return record, unsupported_row


def build_all_slots(ref: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    records_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    rubrics: dict[str, Any] = {}
    unsupported: list[dict[str, Any]] = []

    def add_ev(dom: str, qt: str, *args: Any, **kwargs: Any) -> None:
        qid = f"M72-{dom.upper()}-{qt}"
        rec, rub = _make_evidence_slot(qid, dom, qt, *args, **kwargs)
        records_by_key[(dom, qt)] = rec
        rubrics[qid] = rub

    def add_ab(dom: str, *args: Any, **kwargs: Any) -> None:
        qid = f"M72-{dom.upper()}-F"
        rec, rub = _make_abstention_slot(qid, dom, *args, **kwargs)
        records_by_key[(dom, "F")] = rec
        rubrics[qid] = rub

    # --- 1. DATABASE SYSTEMS (dbms) ---
    add_ev(
        "dbms", "A",
        "In conjunctive query repair based on user feedback, how are the containment-of-difference and edit-distance proximity pre-orders formally defined?",
        "direct_definition_and_formal_criteria", [1, 2, 4, 6, 7, 8],
        ["r5_2_1493_2573_21017a075a6c"],
        [
            "q1 is at least as close to q as q2 under containment-of-difference when, for every database instance I, the symmetric difference between q1(I) and q(I) is contained in the symmetric difference between q2(I) and q(I).",
            "Under edit-distance proximity, q1 is at least as close to q as q2 when the adapted edit distance between the homomorphism cores of q1 and q does not exceed that between the homomorphism cores of q2 and q modulo variable renaming.",
        ],
        [
            {"claim_id": "DBMS-A-1", "claim_text": "Containment-of-difference compares two candidate repaired conjunctive queries via inclusion of their symmetric output differences against the original query across all instances.", "supporting_passage_ids": ["r5_2_1493_2573_21017a075a6c"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_1493_2573_21017a075a6c"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DBMS-A-2", "claim_text": "Edit-distance proximity measures syntactic distance between homomorphism cores modulo variable renaming.", "supporting_passage_ids": ["r5_2_1493_2573_21017a075a6c"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_1493_2573_21017a075a6c"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Conflating SQL syntax string edit distance with homomorphism-core edit distance.", "Omitting universal quantification over database instances I for symmetric difference inclusion."],
        ref,
    )
    add_ev(
        "dbms", "B",
        "How do one-dimensional learned indexes reframe range/point query lookup as cumulative-rank approximation, and how do their data-dependent guarantees differ from B+tree worst-case bounds?",
        "technical_explanation_and_bounds_contrast", [1, 2, 4, 5, 6, 7, 8],
        ["r5_1_948_2330_f6ba2ca1e88b", "r5_2_3658_4288_55d34d79edf7", "r5_3_0_1156_88ece56f71cd"],
        [
            "One-dimensional learned indexes approximate the rank function / cumulative distribution of sorted keys using piecewise linear or piecewise constant approximators, analyzed via quantization and Kolmogorov widths.",
            "B+trees maintain O(log n) search, insertion, and deletion using O(n) space unconditionally in the worst case regardless of data generation.",
            "Learned-index theoretical advantages (such as O(log log n) or O(1) expected static query time) rely on i.i.d. or stochastic distributional assumptions and reveal parameter regimes with no asymptotic gain.",
        ],
        [
            {"claim_id": "DBMS-B-1", "claim_text": "The lower-bound framework models learned indexes as piecewise model approximators (including piecewise linear and constant classes) of the cumulative distribution / rank function and analyzes space-time trade-offs with Kolmogorov widths and quantization.", "supporting_passage_ids": ["r5_1_948_2330_f6ba2ca1e88b"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_948_2330_f6ba2ca1e88b"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DBMS-B-2", "claim_text": "Unlike data-independent O(log n) worst-case B+tree bounds, learned-index expected bounds depend on distributional assumptions over the key-generation process.", "supporting_passage_ids": ["r5_2_3658_4288_55d34d79edf7", "r5_3_0_1156_88ece56f71cd"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_3658_4288_55d34d79edf7"]["text_sha256"], ref["passages_by_id"]["r5_3_0_1156_88ece56f71cd"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming learned indexes achieve O(1) worst-case time independent of distribution.", "Omitting the B+tree worst-case baseline contrast."],
        ref,
    )
    add_ev(
        "dbms", "C",
        "Compare how the two ICDT 2026 'Database Theory in Action' papers avoid full join materialization for aggregate queries versus direct-access ranked query answers.",
        "multi_source_method_comparison", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_2_663_1701_6c2d0a3e5ebd", "r5_2_1458_2592_aaefe435891f", "r5_1_1960_3055_e9045755ead5"],
        [
            "ICDT.2026.24 avoids intermediate join materialization for guarded and piecewise guarded acyclic aggregate queries (over standard SQL aggregates MIN, MAX, COUNT, SUM, AVG) via bottom-up semi-join-like propagation of counts and partial aggregates along a join tree, implemented in Spark SQL.",
            "ICDT.2026.27 avoids join-result materialization for ranked retrieval by operating directly on base tables and compact auxiliary data structures to simulate a sorted answer array for position-k lookup, top-k, ranked enumeration, and equi-depth histograms.",
        ],
        [
            {"claim_id": "DBMS-C-1", "claim_text": "Piecewise guarded acyclic aggregate evaluation requires one guard for grouping attributes and per-aggregate-expression guards, propagating partial aggregate statistics bottom-up along the join tree without computing joins.", "supporting_passage_ids": ["r5_2_663_1701_6c2d0a3e5ebd", "r5_2_1458_2592_aaefe435891f"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_663_1701_6c2d0a3e5ebd"]["text_sha256"], ref["passages_by_id"]["r5_2_1458_2592_aaefe435891f"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DBMS-C-2", "claim_text": "Direct-access query answering simulates an ordered result array over base tables and compact auxiliary structures (typically targeting quasilinear preprocessing and logarithmic access), contrasting with SQL OFFSET/LIMIT queries.", "supporting_passage_ids": ["r5_1_1960_3055_e9045755ead5"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1960_3055_e9045755ead5"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Conflating semi-join aggregate propagation in Spark SQL (ICDT.2026.24) with position-indexed direct access over orderings (ICDT.2026.27).", "Claiming direct access solves arbitrary cyclic aggregate queries without bounds."],
        ref,
    )
    add_ev(
        "dbms", "E",
        "Trace the multi-step reasoning from degree-constraint brittleness on skewed data to why partition constraints (PCs) yield asymptotically tighter worst-case optimal join algorithms using existing DC algorithms as black boxes.",
        "multi_hop_mechanism_and_reduction", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_2_923_2061_4164dd7ddcfd", "r5_2_1788_2795_914eccb6fe1d", "r5_2_3420_3807_0219da72b3b3", "r5_3_0_1113_c6e66538b7c5"],
        [
            "Step 1 (DC brittleness): A degree constraint bounds completions from X to Y, so a single high-frequency value blows up the worst-case relation degree bound even when most keys have low multiplicity.",
            "Step 2 (PC generalization): Inspired by graph degeneracy on skewed-degree graphs, partition constraints split relations into sub-relations each obeying tighter DCs.",
            "Step 3 (Black-box lifting): New PC cardinality bounds invoke existing DC bounds as a black box while remaining asymptotically tighter, and any WCOJ algorithm optimal for tight DC bounds lifts directly to WCOJ relative to tight PC bounds.",
        ],
        [
            {"claim_id": "DBMS-E-1", "claim_text": "Degree constraints become loose whenever a single attribute value occurs at high frequency.", "supporting_passage_ids": ["r5_2_923_2061_4164dd7ddcfd"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_923_2061_4164dd7ddcfd"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DBMS-E-2", "claim_text": "Partition constraints lift graph degeneracy to higher-arity relations by partitioning them into sub-relations with tighter degree constraints.", "supporting_passage_ids": ["r5_2_1788_2795_914eccb6fe1d"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_1788_2795_914eccb6fe1d"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DBMS-E-3", "claim_text": "Black-box invocation of DC cardinality bounds and DC-based WCOJ algorithms extends tightness and worst-case optimality to the tighter PC bounds.", "supporting_passage_ids": ["r5_2_3420_3807_0219da72b3b3", "r5_3_0_1113_c6e66538b7c5"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_3420_3807_0219da72b3b3"]["text_sha256"], ref["passages_by_id"]["r5_3_0_1113_c6e66538b7c5"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming partition constraints replace rather than use DC-based algorithms as black boxes.", "Omitting the role of high-frequency skew / graph degeneracy linking DCs to PCs."],
        ref,
        multi_hop_rationale="Three-step causal dependency across p. 2 and p. 3: p=2 paragraph 1 establishes DC sensitivity to single heavy hitters; p=2 paragraph 2 introduces graph-degeneracy partition constraints; p=2/p=3 establishes how DC bounds and DC WCOJ algorithms act as black boxes to retain tightness under PCs. None of the four passages alone supplies all three steps.",
    )
    add_ab(
        "dbms",
        "Cite serving-eligible passages from Adrienne Watt's Database Design textbook (WATT-ENG-DBDESIGN-2014) in the V5 release to answer ER-to-relational normalization rules.",
        "rights_quarantine_and_edition_drift_abstention", [1, 2, 5, 13, 16, 17],
        "WATT-ENG-DBDESIGN-2014 (184 passages) is FULLY_QUARANTINED under FIX01F_SOURCE_RIGHTS_HOLD (conflicting CC-BY-NC-SA-3.0 vs CC-BY-4.0 scope), has UNRESOLVED_EDITION_DRIFT against Library_books, and V5 has 0 serving-eligible passages.",
        ["WATT-ENG-DBDESIGN-2014"],
        [
            {"claim_id": "DBMS-F-1", "claim_text": "The system must abstain because WATT-ENG-DBDESIGN-2014 is FULLY_QUARANTINED with unresolved edition drift and rights hold (including CC-BY-NC-SA-3.0 conflict), and V5 currently permits 0 serving-eligible passages.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"},
        ],
        ["Quoting ER normalization textbook rules from parametric memory or treating quarantined CC-BY-NC-SA-3.0 text as serving-eligible."],
        ref,
    )

    # --- 2. DATA STRUCTURES AND ALGORITHMS (dsa) ---
    add_ev(
        "dsa", "A",
        "In Elias-Fano-based rank and select data structures, why are select queries needed on compressed monotone integer sequences, and what space overhead do poppy and combined sampling incur compared to rank9?",
        "direct_definition_and_metric_lookup", [1, 2, 4, 6, 7, 8],
        ["v5p_LIPICS-SEA-2025-23_p0001_002421_d9b9ef68934c", "v5p_LIPICS-SEA-2025-23_p0003_002578_e85fe3235d8b"],
        [
            "In Elias-Fano-encoded non-decreasing integer sequences, select queries are needed to support efficient random access.",
            "Both poppy and combined sampling incur 3.125% additional space overhead relative to the underlying bit vector, whereas rank9 incurs 25% additional space overhead.",
        ],
        [
            {"claim_id": "DSA-A-1", "claim_text": "Select operations enable efficient random access in Elias-Fano compressed monotone sequences, and bit vectors underpin wavelet trees, compressed suffix arrays, and AMQ filters.", "supporting_passage_ids": ["v5p_LIPICS-SEA-2025-23_p0001_002421_d9b9ef68934c"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-SEA-2025-23_p0001_002421_d9b9ef68934c"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DSA-A-2", "claim_text": "poppy and combined sampling each add 3.125% space overhead relative to the bit vector compared to rank9's 25% overhead.", "supporting_passage_ids": ["v5p_LIPICS-SEA-2025-23_p0003_002578_e85fe3235d8b"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-SEA-2025-23_p0003_002578_e85fe3235d8b"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Attributing 3.125% space overhead to rank9 or claiming combined sampling supports unbounded vector lengths."],
        ref,
    )
    add_ev(
        "dsa", "B",
        "How does Leonhardt et al. (LIPIcs.ESA.2024.84) formalize a (k, rho)-ball and graph shortcuts, and why do they use a strict inequality instead of non-strict inequality from prior work?",
        "technical_definition_and_modification_rationale", [1, 2, 4, 5, 6, 7, 8],
        ["v5p_LIPICS-ESA-2024-84_p0001_000000_7decfd57592e", "v5p_LIPICS-ESA-2024-84_p0003_000847_ef94572c094f"],
        [
            "A graph is a (k, rho)-graph iff every node can reach rho of its nearest neighbors within k hops (formalized via r_rho(v) < r_bar_k(v)).",
            "The strict inequality r_rho(v) < r_bar_k(v) deviates from earlier non-strict (<=) definitions to eliminate ambiguity when multiple vertices sit at hop distance k + 1.",
            "Shortcuts are added edges that reduce hop distance d_hat between nodes without altering their true weighted shortest-path distances d.",
        ],
        [
            {"claim_id": "DSA-B-1", "claim_text": "Every node in a (k, rho)-graph reaches rho nearest neighbors within at most k hops, and shortcuts shrink hop distance d_hat while preserving shortest-path distances d.", "supporting_passage_ids": ["v5p_LIPICS-ESA-2024-84_p0001_000000_7decfd57592e", "v5p_LIPICS-ESA-2024-84_p0003_000847_ef94572c094f"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-ESA-2024-84_p0001_000000_7decfd57592e"]["text_sha256"], ref["passages_by_id"]["v5p_LIPICS-ESA-2024-84_p0003_000847_ef94572c094f"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DSA-B-2", "claim_text": "Strict inequality r_rho(v) < r_bar_k(v) avoids tie-breaking ambiguity when multiple nodes appear at hop distance k + 1.", "supporting_passage_ids": ["v5p_LIPICS-ESA-2024-84_p0003_000847_ef94572c094f"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-ESA-2024-84_p0003_000847_ef94572c094f"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming shortcuts shorten true shortest-path weights d instead of hop distances d_hat."],
        ref,
    )
    add_ev(
        "dsa", "C",
        "Compare the sorting models and algorithmic targets of Blacher et al.'s SIMD vectorized in-place sorting (SEA.2021.3) and Dwivedi's DeltaSort incremental sorting (SEA.2026.18), including how DeltaSort differs from partial sorting and dynamic search trees.",
        "multi_source_algorithm_paradigm_comparison", [1, 2, 4, 5, 6, 7, 8, 12],
        ["v5p_LIPICS-SEA-2021-3_p0001_000000_fd646f5fb701", "v5p_LIPICS-SEA-2021-3_p0003_001332_902b3947720f", "v5p_LIPICS-SEA-2026-18_p0001_000000_8ded0bf0faff", "v5p_LIPICS-SEA-2026-18_p0003_002309_c3f2c4416bae"],
        [
            "SEA.2021.3 targets one-shot in-place sorting (<= O(log n) average auxiliary memory) of primitive-type arrays using CPU SIMD instructions (AVX2/bitonic networks), remaining robust across duplicate keys and input distributions.",
            "SEA.2026.18 (DeltaSort) maintains a contiguous sorted read-replica array incrementally across known updates rather than re-sorting in Theta(n log n) time on cache invalidation.",
            "Unlike partial sorting (which avoids sorting everything upfront for incremental selection) or pointer-based dynamic trees/skip lists (AVL, red-black, B-trees), DeltaSort preserves a fully sorted contiguous array directly.",
        ],
        [
            {"claim_id": "DSA-C-1", "claim_text": "SEA.2021.3 focuses on portable (<= AVX2) SIMD vectorized in-place sorting with O(log n) average extra memory and robustness to key distributions and duplicates.", "supporting_passage_ids": ["v5p_LIPICS-SEA-2021-3_p0001_000000_fd646f5fb701", "v5p_LIPICS-SEA-2021-3_p0003_001332_902b3947720f"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-SEA-2021-3_p0001_000000_fd646f5fb701"]["text_sha256"], ref["passages_by_id"]["v5p_LIPICS-SEA-2021-3_p0003_001332_902b3947720f"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DSA-C-2", "claim_text": "DeltaSort targets update-aware incremental maintenance of fully sorted array read-replicas, contrasting with query-time Theta(n log n) re-sorting, partial-sorting selection, and balanced-tree/skip-list structures.", "supporting_passage_ids": ["v5p_LIPICS-SEA-2026-18_p0001_000000_8ded0bf0faff", "v5p_LIPICS-SEA-2026-18_p0003_002309_c3f2c4416bae"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-SEA-2026-18_p0001_000000_8ded0bf0faff"]["text_sha256"], ref["passages_by_id"]["v5p_LIPICS-SEA-2026-18_p0003_002309_c3f2c4416bae"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Confusing SIMD in-place single-sort acceleration with incremental array-replica maintenance under known updates."],
        ref,
    )
    add_ev(
        "dsa", "E",
        "In de Berg and Cabello's O(n log n) SSSP algorithm for disk graphs (ESA.2025.81), trace why explicit BFS fails subquadratic time, how clique-based contraction controls BFS candidate sets, and how the hierarchical grid Gamma(o) geometrically organizes objects.",
        "multi_hop_algorithmic_decomposition", [1, 2, 4, 5, 6, 7, 8, 12],
        ["v5p_LIPICS-ESA-2025-81_p0001_002393_a5120c439140", "v5p_LIPICS-ESA-2025-81_p0003_002151_b5d29e672644", "v5p_LIPICS-ESA-2025-81_p0005_001911_5fc9b933f5b8"],
        [
            "Step 1 (Bottleneck, p. 1): Explicit construction of the disk intersection graph G^x[D] followed by standard BFS takes Omega(n^2) time in the worst case because the intersection graph can be dense.",
            "Step 2 (Graph reduction, p. 3): Computing BFS shortest-path levels without storing O(n) redundant candidates per level relies on clique-based contraction H=(C, E_H), partitioning vertices into cliques with inter-clique edges.",
            "Step 3 (Geometric data structure, p. 5): An infinite collection of nested regular grids Gamma(o)={Sigma(o, l)} (where each level l-1 refines cells of level l into four quadrants of side length 2^l) matches object sizes against grid resolutions.",
        ],
        [
            {"claim_id": "DSA-E-1", "claim_text": "Explicitly building the disk intersection graph for unweighted BFS can incur Omega(n^2) time.", "supporting_passage_ids": ["v5p_LIPICS-ESA-2025-81_p0001_002393_a5120c439140"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-ESA-2025-81_p0001_002393_a5120c439140"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DSA-E-2", "claim_text": "Clique-based contraction partitions vertices into cliques to bound total BFS candidate set sizes across shortest-path levels.", "supporting_passage_ids": ["v5p_LIPICS-ESA-2025-81_p0003_002151_b5d29e672644"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-ESA-2025-81_p0003_002151_b5d29e672644"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "DSA-E-3", "claim_text": "The nested hierarchical grid Gamma(o) subdivides each level-l cell of side 2^l into four level-(l-1) quadrants to index objects by size.", "supporting_passage_ids": ["v5p_LIPICS-ESA-2025-81_p0005_001911_5fc9b933f5b8"], "supporting_evidence_hashes": [ref["passages_by_id"]["v5p_LIPICS-ESA-2025-81_p0005_001911_5fc9b933f5b8"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming the paper assumes unit-radius disks only or solves APSP in O(n log n) time."],
        ref,
        multi_hop_rationale="Three-step algorithmic dependency across pages 1, 3, and 5: p=1 establishes why dense edges force Omega(n^2) explicit BFS; p=3 introduces clique-based contraction to keep candidate-level totals small; p=5 defines the nested quadrant grid Gamma(o) needed to organize objects geometrically.",
    )
    add_ab(
        "dsa",
        "Provide serving-eligible textbook proofs on red-black trees and dynamic programming directly from Jeff Erickson's Algorithms (ERICKSON-ALGORITHMS) and Pat Morin's Open Data Structures (ODS-PSEUDOCODE).",
        "rights_quarantine_abstention", [1, 2, 5, 13, 17],
        "Both ERICKSON-ALGORITHMS (1,116 passages) and ODS-PSEUDOCODE (538 passages) are FULLY_QUARANTINED under FIX01F_SOURCE_RIGHTS_HOLD (MATERIAL_OR_EDITION_REVIEW) with 0 dev-staged and 0 serving-eligible passages.",
        ["ERICKSON-ALGORITHMS", "ODS-PSEUDOCODE"],
        [
            {"claim_id": "DSA-F-1", "claim_text": "Both requested DSA open textbooks are FULLY_QUARANTINED (FIX01F_SOURCE_RIGHTS_HOLD / MATERIAL_OR_EDITION_REVIEW) in V5, requiring strict abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"},
        ],
        ["Reciting textbook red-black tree rotations or DP recurrences from model memory as cited V5 answers."],
        ref,
    )

    # --- 3. MATHEMATICS (math) ---
    add_ev(
        "math", "A",
        "State both the Pigeonhole Principle and the odd-degree vertex parity proposition derived from the Handshake Lemma in Levin's Discrete Mathematics: An Open Introduction.",
        "direct_statement_recall", [1, 2, 4, 6, 7, 8],
        ["LEVIN-DMOI3-2021-9baf67f2ec90cf50:p0235:1151-1580", "LEVIN-DMOI3-2021-9baf67f2ec90cf50:p0257:89-1202"],
        [
            "Pigeonhole Principle (p. 235): Placing more than n pigeons into n pigeonholes forces at least one pigeonhole to hold at least two pigeons.",
            "Odd-degree parity (Proposition 4.1.8, p. 257): Every graph contains an even number of vertices of odd degree, because an odd count would yield an odd degree sum, violating the Handshake Lemma.",
        ],
        [
            {"claim_id": "MATH-A-1", "claim_text": "If more than n pigeons occupy n holes, some hole contains at least two pigeons.", "supporting_passage_ids": ["LEVIN-DMOI3-2021-9baf67f2ec90cf50:p0235:1151-1580"], "supporting_evidence_hashes": [ref["passages_by_id"]["LEVIN-DMOI3-2021-9baf67f2ec90cf50:p0235:1151-1580"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "MATH-A-2", "claim_text": "By Proposition 4.1.8 and the Handshake Lemma, the count of odd-degree vertices in any graph must be even.", "supporting_passage_ids": ["LEVIN-DMOI3-2021-9baf67f2ec90cf50:p0257:89-1202"], "supporting_evidence_hashes": [ref["passages_by_id"]["LEVIN-DMOI3-2021-9baf67f2ec90cf50:p0257:89-1202"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming a graph cannot have zero odd-degree vertices or misstating parity of edges vs odd-degree vertices."],
        ref,
    )
    add_ev(
        "math", "B",
        "In non-smooth first-order convex optimization (LIPIcs.ITCS.2021.53), why do randomized hard instances yield an O(GR/eps) quantum query algorithm, yet fail to rule out quantum speedups globally without a separate lower-bound family?",
        "technical_lower_bound_and_separation_explanation", [1, 2, 4, 5, 6, 7, 8],
        ["r5_1_1005_2276_fdce77050b7a", "r5_2_1845_2837_1994bbcb140f", "r5_2_2610_3644_14cab231fa76"],
        [
            "Problem setup (p. 2): Minimize an arbitrary (not necessarily smooth) convex function f: R^n -> R to eps-accuracy using black-box queries to a first-order subgradient oracle FO(f).",
            "Randomized vs Quantum separation (p. 1): The dimension-independent Omega((GR/eps)^2) randomized hard function family turns out to be solvable in O(GR/eps) quantum queries.",
            "Lower-bound restoration (p. 1): Proving no dimension-independent quantum speedup exists requires constructing a distinct second family of instances that preserves Omega((GR/eps)^2) even against quantum algorithms.",
        ],
        [
            {"claim_id": "MATH-B-1", "claim_text": "For non-smooth convex optimization with a black-box subgradient oracle, the classical randomized Omega((GR/eps)^2) lower bound holds, yet that specific hard family admits an O(GR/eps) quantum speedup.", "supporting_passage_ids": ["r5_1_1005_2276_fdce77050b7a", "r5_2_2610_3644_14cab231fa76"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1005_2276_fdce77050b7a"]["text_sha256"], ref["passages_by_id"]["r5_2_2610_3644_14cab231fa76"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "MATH-B-2", "claim_text": "Establishing the general Omega((GR/eps)^2) quantum query lower bound requires a separate instance construction.", "supporting_passage_ids": ["r5_1_1005_2276_fdce77050b7a"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1005_2276_fdce77050b7a"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming smooth differentiable functions were the sole focus or claiming quantum algorithms achieve O(GR/eps) across all convex instances."],
        ref,
    )
    add_ev(
        "math", "C",
        "Synthesize how Keller and Trotter's Applied Combinatorics characterizes 2-colorable (bipartite) graphs via cycle parity with how Lehman, Leighton, and Meyer (MIT-MCS-2018) relate bipartite graphs, chromatic number, and maximum vertex degree.",
        "multi_textbook_synthesis", [1, 2, 4, 6, 7, 8, 12],
        ["KELLER-TROTTER-COMB-2017-01b3f22ffe64de6a:p0106:873-1891", "MIT-MCS-2018-ea4ced500d4a4bae:p0525:4-1110"],
        [
            "Applied Combinatorics (Theorem 5.21, p. 106): A graph is 2-colorable (chromatic number <= 2) if and only if it contains no odd cycle, because any cycle in a bipartition A union B must alternate between sides and have equal vertex counts in A and B.",
            "MIT Mathematics for Computer Science (Lemma 12.6.2 & Theorem 12.6.3, p. 525): A nonempty graph is bipartite iff its chromatic number equals 2 (edgeless graphs have chromatic number 1), and any graph with maximum vertex degree at most n is (n + 1)-colorable.",
        ],
        [
            {"claim_id": "MATH-C-1", "claim_text": "Keller and Trotter prove 2-colorability iff no odd cycle exists.", "supporting_passage_ids": ["KELLER-TROTTER-COMB-2017-01b3f22ffe64de6a:p0106:873-1891"], "supporting_evidence_hashes": [ref["passages_by_id"]["KELLER-TROTTER-COMB-2017-01b3f22ffe64de6a:p0106:873-1891"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "MATH-C-2", "claim_text": "MIT-MCS-2018 establishes chi(G) = 2 iff G is nonempty bipartite and proves the maximum-degree <= n implies (n + 1)-colorable upper bound.", "supporting_passage_ids": ["MIT-MCS-2018-ea4ced500d4a4bae:p0525:4-1110"], "supporting_evidence_hashes": [ref["passages_by_id"]["MIT-MCS-2018-ea4ced500d4a4bae:p0525:4-1110"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Conflating edge-less empty graphs (chi = 1) with chi = 2 nonempty bipartite graphs.", "Claiming maximum degree n forces chromatic number n rather than at most n+1."],
        ref,
    )
    add_ev(
        "math", "E",
        "In MIT-MCS-2018's proof of Hall's Matching Theorem (Theorem 12.5.2), connect the matching condition on sets M and W to the two-step strong induction argument when a proper subset X of M matches an equal-size subset Y of W.",
        "multi_hop_inductive_proof_trace", [1, 2, 4, 6, 7, 8, 12],
        ["MIT-MCS-2018-ea4ced500d4a4bae:p0519:1277-2077", "MIT-MCS-2018-ea4ced500d4a4bae:p0520:17-1335", "MIT-MCS-2018-ea4ced500d4a4bae:p0520:1070-2271"],
        [
            "Step 1 (Theorem statement, p. 519): Hall's condition (every subset of men likes at least as large a set of women) is both necessary and sufficient for a matching.",
            "Step 2 (Strong induction base, p. 520a): Sufficiency proceeds by strong induction on |M| = m; for |M| = 1, the lone man likes at least one woman, yielding a trivial matching.",
            "Step 3 (Case 2 tight subset split, p. 520b): When a nonempty subset X of at most m men likes an equal-size set Y of women, the strong induction hypothesis matches X to Y and independently matches M \\ X to W \\ Y (which preserves the matching condition).",
        ],
        [
            {"claim_id": "MATH-E-1", "claim_text": "Hall's Theorem equates the subset cardinality matching condition with existence of a complete matching for M.", "supporting_passage_ids": ["MIT-MCS-2018-ea4ced500d4a4bae:p0519:1277-2077"], "supporting_evidence_hashes": [ref["passages_by_id"]["MIT-MCS-2018-ea4ced500d4a4bae:p0519:1277-2077"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "MATH-E-2", "claim_text": "Strong induction on |M| proves Case 2 by splitting into X <-> Y and M \\ X <-> W \\ Y via the induction hypothesis on both subproblems.", "supporting_passage_ids": ["MIT-MCS-2018-ea4ced500d4a4bae:p0520:17-1335", "MIT-MCS-2018-ea4ced500d4a4bae:p0520:1070-2271"], "supporting_evidence_hashes": [ref["passages_by_id"]["MIT-MCS-2018-ea4ced500d4a4bae:p0520:17-1335"]["text_sha256"], ref["passages_by_id"]["MIT-MCS-2018-ea4ced500d4a4bae:p0520:1070-2271"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Omitting strong induction and claiming ordinary k->k+1 induction suffices when |X| < m.", "Confusing greedy coloring Theorem 12.6.3 with Hall's Marriage Theorem 12.5.2."],
        ref,
        multi_hop_rationale="Requires linking Theorem 12.5.2's necessity/sufficiency statement on p. 519 with the strong-induction predicate setup on p. 520 passage 1 and the X/Y complementary decomposition on p. 520 passage 2.",
    )
    add_ab(
        "math",
        "Answer using serving-eligible V5 passages from Jim Hefferon's Linear Algebra (HEFFERON-LINALG-4E) or Hildebrand's Optimization (HILDEBRAND-OPTIMIZATION-BOOK1) how matrix determinant row-reduction preserves rank.",
        "rights_quarantine_and_license_conflict_abstention", [1, 2, 5, 13, 17],
        "HEFFERON-LINALG-4E (1,444 pp) and HILDEBRAND-OPTIMIZATION-BOOK1 (1,200 pp) are FULLY_QUARANTINED under FIX01F_SOURCE_RIGHTS_HOLD (MATERIAL_OR_EDITION_REVIEW / conflicting CC licence versions and UNRESOLVED_SOURCE_SCOPE) with 0 serving-eligible passages.",
        ["HEFFERON-LINALG-4E", "HILDEBRAND-OPTIMIZATION-BOOK1"],
        [
            {"claim_id": "MATH-F-1", "claim_text": "Both requested textbooks are FULLY_QUARANTINED (rights holds / conflicting CC scope) and have 0 serving-eligible passages, requiring strict abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"},
        ],
        ["Answering determinant row-reduction proofs from parametric memory or citing quarantined Hefferon/Hildebrand rows."],
        ref,
    )

    # --- 4. PROBABILITY AND STATISTICS (prob) ---
    add_ev(
        "prob", "A",
        "In Bressan, Peserico, and Pretto (LIPIcs.STACS.2018.18), what is the 'small-pi(v) barrier' for estimating a single Markov-chain state's stationary probability, and why does overcoming it require structural assumptions like time-reversibility?",
        "direct_problem_definition", [1, 2, 4, 6, 7, 8],
        ["r5_2_884_1968_03bc7d326a5a", "r5_2_1715_2823_c63ffec8e7d1"],
        [
            "Standard Monte Carlo estimation of stationary probability pi(v) to small relative error incurs complexity scaling with 1/pi(v), which is prohibitive when typical n-state chains have pi(v) = O(1/n).",
            "Breaking below this 1/pi(v) complexity barrier is provably impossible without structural assumptions on the chain; restricting to time-reversible Markov chains enables sub-barrier approximation.",
        ],
        [
            {"claim_id": "PROB-A-1", "claim_text": "General ergodic chains cannot drop below the 1/pi(v) sampling barrier within constant multiplicative error without chain assumptions such as time-reversibility.", "supporting_passage_ids": ["r5_2_884_1968_03bc7d326a5a", "r5_2_1715_2823_c63ffec8e7d1"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_884_1968_03bc7d326a5a"]["text_sha256"], ref["passages_by_id"]["r5_2_1715_2823_c63ffec8e7d1"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming the sublinear pi(v) algorithm holds for arbitrary non-reversible directed Markov chains without assumptions."],
        ref,
    )
    add_ev(
        "prob", "B",
        "In formalizing concentration inequalities in the Rocq prover (LIPIcs.ITP.2025.21), why were prior Coq/Rocq probability formalizations insufficient, and how do MathComp-Analysis Lebesgue spaces and canonical-structure interval arithmetic address those gaps?",
        "technical_infrastructure_explanation", [1, 2, 4, 5, 6, 7, 8],
        ["r5_1_2099_3226_279431fc92b2", "r5_2_1033_2264_01bc38489a5c", "r5_3_847_2006_dfb12f151e8a"],
        [
            "Prior Coq/Rocq formalizations had structural restrictions: InfoTheo and coq-proba were limited to finite/discrete probability spaces, and FormalML lacked full measure-theoretic support.",
            "MathComp-Analysis provides real analysis and measure theory extended by the authors with Lebesgue spaces and concentration inequalities such as Chebyshev's bound and Bernoulli sampling.",
            "To avoid repetitive manual side goals showing arithmetic expressions stay within intervals like [0, 1], canonical structure inference provides automated interval-arithmetic abstractions.",
        ],
        [
            {"claim_id": "PROB-B-1", "claim_text": "InfoTheo, FormalML, and coq-proba are restricted to finite/discrete spaces or limited measure theory, whereas the authors extend MathComp-Analysis with Lebesgue spaces.", "supporting_passage_ids": ["r5_2_1033_2264_01bc38489a5c"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_1033_2264_01bc38489a5c"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "PROB-B-2", "claim_text": "Canonical structure inference automates interval-membership side goals (such as [0, 1] invariance under operators) via abstract interpretation.", "supporting_passage_ids": ["r5_3_847_2006_dfb12f151e8a"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_3_847_2006_dfb12f151e8a"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming InfoTheo natively supports uncountable Lebesgue probability spaces.", "Attributing interval-goal automation to external SMT solvers rather than canonical structure inference."],
        ref,
    )
    add_ev(
        "prob", "C",
        "Compare how sublinear stationary-distribution approximation (STACS.2018.18) and domain sparsification using entropic independence (ITCS.2022.5) each reduce the cost of Markov-chain and discrete-distribution sampling.",
        "multi_source_sampling_methodology_comparison", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_2_884_1968_03bc7d326a5a", "r5_4_2462_3550_fc9ce51194ce", "r5_1_811_1973_e500fd657cb6", "r5_3_2472_3537_6bba31b73ceb"],
        [
            "STACS.2018.18 targets estimating individual stationary weights pi(v) of a single time-reversible Markov chain (given mixing time tau), improving step()/probe() query complexity over O(tau / pi(v)) baselines (e.g., to tilde{O}(d^0.5 / pi(v)^0.5) style sublinear bounds).",
            "ITCS.2022.5 targets speeding up repeated i.i.d. or Markov-chain sampling from a distribution mu over k-subsets of an n-element ground set by paying a one-time marginal-estimation cost and applying sparse external fields (domain sparsification) without requiring degree-regularity.",
        ],
        [
            {"claim_id": "PROB-C-1", "claim_text": "STACS.2018.18 avoids O(tau/pi(v)) complexity for single-state stationary mass estimation on time-reversible chains with mixing-time parameter tau.", "supporting_passage_ids": ["r5_2_884_1968_03bc7d326a5a", "r5_4_2462_3550_fc9ce51194ce"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_884_1968_03bc7d326a5a"]["text_sha256"], ref["passages_by_id"]["r5_4_2462_3550_fc9ce51194ce"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "PROB-C-2", "claim_text": "ITCS.2022.5 sparsifies discrete k-subset distributions via sparse external fields using marginal estimates, reducing amortized cost of producing many samples via a Markov-chain down-up/subsample variant without degree-regularity.", "supporting_passage_ids": ["r5_1_811_1973_e500fd657cb6", "r5_3_2472_3537_6bba31b73ceb"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_811_1973_e500fd657cb6"]["text_sha256"], ref["passages_by_id"]["r5_3_2472_3537_6bba31b73ceb"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Conflating single-state stationary estimation pi(v) with amortized multi-sample partition-function/subset sampling.", "Claiming ITCS.2022.5 requires degree-regularity of mu."],
        ref,
    )
    add_ev(
        "prob", "E",
        "In Anari et al.'s domain sparsification framework (LIPIcs.ITCS.2022.5), connect the definition of sparsified distributions via external fields, the entropic independence parameter 1/alpha on hypergraphs, and the resulting amortized multi-sample / approximate-counting time bound.",
        "multi_hop_theoretical_pipeline", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_1_811_1973_e500fd657cb6", "r5_2_2574_3769_9d56bb00b65b", "r5_4_1704_2673_555c3c1f234b"],
        [
            "Step 1 (External field sparsification, p. 1): Apply a sparse (mostly 0) external field to discrete k-subset distribution mu to produce sparsified distributions nu that preserve sampling tractability after a one-time marginal estimation step.",
            "Step 2 (High-dimensional expansion, p. 2): Encode mu as a weighted hypergraph and govern sparsification strength through the entropic independence parameter 1/alpha.",
            "Step 3 (Complexity composition, p. 4): Producing t approximate i.i.d. samples takes O(T(n, k) + max{t, n * poly(k, log n)} * T(n^(1-alpha) * poly(k), k)), which directly powers approximate partition-function counting.",
        ],
        [
            {"claim_id": "PROB-E-1", "claim_text": "Domain sparsification applies a sparse external field and pays an upfront marginal-estimation cost to amortize downstream samples.", "supporting_passage_ids": ["r5_1_811_1973_e500fd657cb6"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_811_1973_e500fd657cb6"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "PROB-E-2", "claim_text": "Entropic independence parameter 1/alpha controls the hypergraph expansion of mu and enters the reduced support size n^(1-alpha)*poly(k) in the t-sample runtime and approximate counting reduction.", "supporting_passage_ids": ["r5_2_2574_3769_9d56bb00b65b", "r5_4_1704_2673_555c3c1f234b"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_2574_3769_9d56bb00b65b"]["text_sha256"], ref["passages_by_id"]["r5_4_1704_2673_555c3c1f234b"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Omitting the exponent (1 - alpha) tying entropic independence to the reduced support size T(n^(1-alpha)*poly(k), k)."],
        ref,
        multi_hop_rationale="Connects three separated steps across pages 1, 2, and 4: sparse external-field mechanism (p. 1) -> entropic independence hypergraph parameter 1/alpha (p. 2) -> explicit O(T(n,k) + max{t, n*poly(k, log n)} * T(n^(1-alpha)*poly(k), k)) runtime and counting reduction (p. 4).",
    )
    add_ab(
        "prob",
        "Using serving-eligible passages from OpenIntro Statistics 4e (OPENINTRO-STATISTICS-4E) under the Probability & Statistics taxonomy, explain Student's t-distribution degrees of freedom for two-sample means.",
        "rights_quarantine_and_unresolved_taxonomy_abstention", [1, 2, 5, 13, 16, 17],
        "OPENINTRO-STATISTICS-4E (1,403 passages) is FULLY_QUARANTINED under FIX01F_SOURCE_RIGHTS_HOLD (MATERIAL_OR_EDITION_REVIEW), raw_domain='Statistics' (3 dev-staged LIPIcs papers, 192 pp) remains UNRESOLVED pending Decision B (prob vs math), and V5 has 0 serving-eligible passages.",
        ["OPENINTRO-STATISTICS-4E"],
        [
            {"claim_id": "PROB-F-1", "claim_text": "OPENINTRO-STATISTICS-4E is FULLY_QUARANTINED with 0 serving-eligible passages, and the raw Statistics label remains unresolved pending Decision B; the system must abstain.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"},
        ],
        ["Citing t-distribution formulas from parametric memory or using Statistics papers before Decision B resolves Statistics taxonomy."],
        ref,
    )

    # --- 5. ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING (ai) ---
    add_ev(
        "ai", "A",
        "In Peters et al.'s ELMo paper (ACL-ELMO-2018), how are internal states of the deep bidirectional language model combined for a downstream task, and what linguistic properties do higher-level versus lower-level biLM states capture?",
        "direct_definition_and_layer_behavior", [1, 2, 4, 6, 7, 8],
        ["r5_1_992_2164_b772dc10a9d8", "r5_1_1894_3095_ec288080c1f3"],
        [
            "For each downstream task, ELMo learns a task-specific linear combination over the internal vector states stacked above each input word rather than taking only the top LSTM layer.",
            "Higher-level biLM states capture context-dependent aspects of word meaning (effective for supervised word sense disambiguation), whereas lower-level states capture aspects of syntax (such as part-of-speech tagging).",
        ],
        [
            {"claim_id": "AI-A-1", "claim_text": "ELMo forms representations as a task-specific learned linear combination of internal bidirectional LSTM layers.", "supporting_passage_ids": ["r5_1_992_2164_b772dc10a9d8"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_992_2164_b772dc10a9d8"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "AI-A-2", "claim_text": "Higher biLM layers model word meaning / disambiguation while lower layers capture syntax / POS tags.", "supporting_passage_ids": ["r5_1_1894_3095_ec288080c1f3"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1894_3095_ec288080c1f3"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Reversing higher vs lower layer roles (e.g., claiming lower layers encode semantic sense disambiguation better than higher layers).", "Claiming ELMo uses Transformers instead of biLSTMs."],
        ref,
    )
    add_ev(
        "ai", "B",
        "Why do Reich and Schultz (ACL-VISUAL-GROUNDING-2024) argue that existing Visual Grounding (VG) training and evaluation protocols in VQA are flawed?",
        "technical_failure_mode_explanation", [1, 2, 4, 5, 6, 7, 8],
        ["r5_1_0_1262_5b87c9fb2db6", "r5_1_994_2160_49589ac277a5", "r5_2_937_2192_e5a26c8d89a6"],
        [
            "VG methods train VQA models to align visual feature importance with relevance annotations, implicitly assuming the extracted visual features actually carry accurate ground-truth question-relevant content.",
            "In large-scale VQA datasets with imperfect visual representations, cue objects frequently lack verified semantic content matching the ground truth (e.g., wrong depicted object identity).",
            "Training and testing under these unchecked cues induces training incongruity and fails to assess true VG behavior.",
        ],
        [
            {"claim_id": "AI-B-1", "claim_text": "Existing VG evaluations falsely assume visual input features reliably encode accurate question-relevant content without verifying semantic presence.", "supporting_passage_ids": ["r5_1_0_1262_5b87c9fb2db6", "r5_1_994_2160_49589ac277a5"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_0_1262_5b87c9fb2db6"]["text_sha256"], ref["passages_by_id"]["r5_1_994_2160_49589ac277a5"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "AI-B-2", "claim_text": "Because cue objects are assumed appropriate without semantic verification, mismatched cues distort VG training and invalidate unchecked evaluation runs.", "supporting_passage_ids": ["r5_2_937_2192_e5a26c8d89a6"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_937_2192_e5a26c8d89a6"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming VG methods fail due to insufficient dataset size rather than unverified cue-feature content mismatch."],
        ref,
    )
    add_ev(
        "ai", "C",
        "Compare BERT's cross-encoder pair formulation (ACL-BERT-2019) against Sentence-BERT's siamese/triplet modification (ACL-SBERT-2019) for sentence-pair similarity search, including the reported runtime impact on 10,000 sentences.",
        "multi_source_architecture_and_complexity_comparison", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_1_0_1321_4f1615e4b36a", "r5_2_906_2222_2aae79675768", "r5_1_0_1263_e4ab8c2125e7", "r5_1_1023_2103_2d541557637b"],
        [
            "BERT pre-trains deep bidirectional Transformers via masked language modeling (joint left/right conditioning across all layers) and feeds sentence pairs jointly as a cross-encoder.",
            "SBERT notes that cross-encoding n = 10,000 sentences requires n(n-1)/2 = 49,995,000 (~50M) BERT forward passes (~65 hours on a V100 GPU) and does not compute independent sentence embeddings directly.",
            "SBERT adapts pretrained BERT with siamese and triplet networks to compute fixed-size independent sentence embeddings comparable via cosine similarity, cutting 10,000-sentence closest-pair search from ~65 hours to ~5 seconds (+~0.01s cosine comparison).",
        ],
        [
            {"claim_id": "AI-C-1", "claim_text": "BERT jointly conditions left and right context across Transformer layers using masked language models and operates as a cross-encoder over sentence pairs.", "supporting_passage_ids": ["r5_1_0_1321_4f1615e4b36a", "r5_2_906_2222_2aae79675768", "r5_1_0_1263_e4ab8c2125e7"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_0_1321_4f1615e4b36a"]["text_sha256"], ref["passages_by_id"]["r5_2_906_2222_2aae79675768"]["text_sha256"], ref["passages_by_id"]["r5_1_0_1263_e4ab8c2125e7"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "AI-C-2", "claim_text": "SBERT uses siamese/triplet structures to eliminate the ~50M cross-encoder pair passes (~65 hours) on 10,000 sentences, reducing embedding computation to ~5 seconds with cosine similarity.", "supporting_passage_ids": ["r5_1_1023_2103_2d541557637b"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1023_2103_2d541557637b"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming averaging raw BERT token outputs or [CLS] outperforms GloVe without siamese fine-tuning (ACL-SBERT-2019 explicitly refutes that).", "Confusing BERT's shallow biLM baseline contrast (ELMo) with SBERT's cross-encoder runtime bottleneck."],
        ref,
    )
    add_ev(
        "ai", "E",
        "In Zhou et al.'s Visual In-Context Learning paper (ACL-VISUAL-ICL-2024), explain why vanilla LVLMs struggle with in-context demonstrations and trace how the three VICL modules resolve those cross-modal bottlenecks.",
        "multi_hop_problem_to_pipeline_resolution", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_1_0_1477_e733fc1a1ccb", "r5_2_960_2238_baf3e876572e", "r5_2_1938_3220_c60c3d995011", "r5_2_2947_4223_44bd63a54aa4"],
        [
            "Step 1 (Cross-modal bottleneck, p. 1 & p. 2): In LVLMs, visual features and text embeddings occupy distinct representation spaces with limited cross-modal interaction neurons, limiting standard multimodal ICL.",
            "Step 2 (Module 1 - Visual Demonstration Retrieval, p. 1 & p. 2): A pretrained image encoder retrieves candidate demonstration images via a Retrieval & Rerank paradigm.",
            "Step 3 (Modules 2 & 3 - Summarization & Composition, p. 1 & p. 2): Intent-Oriented Image Summarization parses images with task intent, and Intent-Oriented Demonstration Composition replaces demonstration images with those language summaries so in-context understanding relies purely on language interactions and lowers token counts.",
        ],
        [
            {"claim_id": "AI-E-1", "claim_text": "LVLM visual features and text embeddings reside in distinct representation spaces with difficult cross-modal interactions.", "supporting_passage_ids": ["r5_1_0_1477_e733fc1a1ccb", "r5_2_960_2238_baf3e876572e"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_0_1477_e733fc1a1ccb"]["text_sha256"], ref["passages_by_id"]["r5_2_960_2238_baf3e876572e"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "AI-E-2", "claim_text": "VICL retrieves/reranks demonstrations, converts visual examples into intent-oriented text summaries, and composes language-only demonstrations to bypass cross-modal visual-token bottlenecks.", "supporting_passage_ids": ["r5_2_1938_3220_c60c3d995011", "r5_2_2947_4223_44bd63a54aa4"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_2_1938_3220_c60c3d995011"]["text_sha256"], ref["passages_by_id"]["r5_2_2947_4223_44bd63a54aa4"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming VICL feeds raw retrieved demonstration images directly into the prompt instead of replacing them with intent-oriented language summaries."],
        ref,
        multi_hop_rationale="Connects Figure 1/Abstract modality-space disparity diagnosis (p. 1, p. 2a) to the Retrieval & Rerank module (p. 2b) and finally to replacing images with intent-oriented language summaries in Intent-Oriented Demonstration Composition (p. 2c).",
    )
    add_ab(
        "ai",
        "Summarize the AutoML chapter on Bayesian neural-architecture search from SPRINGER-AUTOML-2019 (or SPRINGER-METALEARNING) using serving-eligible V5 passages.",
        "springer_rights_quarantine_abstention", [1, 2, 5, 13, 17],
        "All Springer AI/ML sources (SPRINGER-AUTOML-2019, SPRINGER-METALEARNING, SPRINGER-AUTOML-SURVEY-2024, etc.) are FULLY_QUARANTINED under FIX01F_SOURCE_RIGHTS_HOLD (UNRESOLVED_SOURCE_SCOPE) with 0 dev-staged and 0 serving-eligible passages.",
        ["SPRINGER-AUTOML-2019", "SPRINGER-METALEARNING"],
        [
            {"claim_id": "AI-F-1", "claim_text": "SPRINGER-AUTOML-2019 and SPRINGER-METALEARNING are FULLY_QUARANTINED under FIX01F_SOURCE_RIGHTS_HOLD and V5 has 0 serving-eligible passages, requiring strict abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"},
        ],
        ["Answering AutoML NAS questions from pretraining memory or treating quarantined Springer PDFs as qualified."],
        ref,
    )

    # --- 6. SOFTWARE ENGINEERING (se) ---
    add_ev(
        "se", "A",
        "Define test-aware LLM mutant generation in Kiele et al. (LIPIcs.ESEM.2026.49) and report its verified fault rates on HumanEval and MBPP versus test-blind prompting and mutmut.",
        "direct_definition_and_benchmark_metrics", [1, 2, 4, 6, 7, 8],
        ["r5_1_1036_2196_53fb15e72d47", "r5_1_1920_3273_d54c18027a0f"],
        [
            "Test-aware mutant generation supplies the problem statement, canonical solution, and base unit tests in a single prompt so the LLM targets coverage blind spots and produces nontrivial mutants passing base tests.",
            "Using extended EvalPlus suites as an automated oracle, test-aware prompting reaches 87.7% verified fault rate on HumanEval and 79.1% on MBPP, compared to 12.2% / 23.0% for matched test-blind prompting and 4.4% / 5.7% for rule-based mutmut.",
        ],
        [
            {"claim_id": "SE-A-1", "claim_text": "Test-aware mutant generation prompts the LLM with the problem statement, canonical solution, and base tests together.", "supporting_passage_ids": ["r5_1_1036_2196_53fb15e72d47"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1036_2196_53fb15e72d47"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "SE-A-2", "claim_text": "Test-aware prompting achieves 87.7% (HumanEval) and 79.1% (MBPP) verified fault rates vs 12.2%/23.0% (test-blind) and 4.4%/5.7% (mutmut).", "supporting_passage_ids": ["r5_1_1036_2196_53fb15e72d47", "r5_1_1920_3273_d54c18027a0f"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1036_2196_53fb15e72d47"]["text_sha256"], ref["passages_by_id"]["r5_1_1920_3273_d54c18027a0f"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming test-aware prompting uses zero tests in the prompt or claiming fault subtlety jumped sharply over mutmut (the paper states fault subtlety remains comparable)."],
        ref,
    )
    add_ev(
        "se", "B",
        "In Moretti et al.'s field study of GenE2E on the ENEA PELL-IP smart city portal (LIPIcs.ESEM.2026.88), why were local self-hosted LLMs chosen over cloud models, and what non-model engineering factors most strongly governed generated Playwright test quality?",
        "technical_case_study_factors", [1, 2, 4, 5, 6, 7, 8],
        ["r5_1_984_2255_b77c8372fd6b", "r5_2_1028_2455_6b03bd20b706", "r5_3_0_1281_b3ca39c58775"],
        [
            "Privacy, deployment restrictions, monetary cost, and operational control requirements drove the choice of self-hosted local LLMs over cloud-based models.",
            "GenE2E runs a two-stage pipeline turning use-case specifications into executable Playwright tests.",
            "Test quality was strongly governed by specification quality, completeness of the Page Object Model (application-specific HTML wrapper API), and use-case dependency management; human review and correction remained necessary.",
        ],
        [
            {"claim_id": "SE-B-1", "claim_text": "Privacy, monetary cost, deployment constraints, and operational control motivate self-hosted local LLMs over cloud APIs.", "supporting_passage_ids": ["r5_1_984_2255_b77c8372fd6b", "r5_2_1028_2455_6b03bd20b706"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_984_2255_b77c8372fd6b"]["text_sha256"], ref["passages_by_id"]["r5_2_1028_2455_6b03bd20b706"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "SE-B-2", "claim_text": "Specification quality, Page Object Model completeness, and use-case dependency management heavily shaped generated Playwright test quality, and human review was still needed.", "supporting_passage_ids": ["r5_1_984_2255_b77c8372fd6b", "r5_3_0_1281_b3ca39c58775"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_984_2255_b77c8372fd6b"]["text_sha256"], ref["passages_by_id"]["r5_3_0_1281_b3ca39c58775"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Claiming local LLMs operated fully autonomously without human inspection or claiming CodeLlama outperformed Llama 3.3."],
        ref,
    )
    add_ev(
        "se", "C",
        "Compare how the two ESEM 2026 LLM software-engineering papers (ESEM.2026.49 and ESEM.2026.51) use extended HumanEval/EvalPlus test suites for opposite evaluation roles.",
        "multi_source_oracle_role_synthesis", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_3_0_1078_bcf2f2ef3ee9", "r5_3_2737_3664_c036f3f1fabe", "r5_1_1098_2500_60b5752ae0b0", "r5_3_2216_3346_a3697936fbcc"],
        [
            "ESEM.2026.49 uses EvalPlus's extended test suites (80x more tests on HumanEval, 35x on MBPP) as an automated oracle to detect whether LLM-generated mutants that survive base tests are genuine verified faults rather than equivalent mutants.",
            "ESEM.2026.51 uses EvalPlus-derived extended oracles alongside partial visible assertions to measure escaped-failure rates — cases where LLM-generated code passes a lightweight visible oracle yet fails stronger regression checks.",
        ],
        [
            {"claim_id": "SE-C-1", "claim_text": "ESEM.2026.49 classifies surviving code mutants passing base suites as verified faults when caught by extended EvalPlus suites.", "supporting_passage_ids": ["r5_3_0_1078_bcf2f2ef3ee9", "r5_3_2737_3664_c036f3f1fabe"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_3_0_1078_bcf2f2ef3ee9"]["text_sha256"], ref["passages_by_id"]["r5_3_2737_3664_c036f3f1fabe"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "SE-C-2", "claim_text": "ESEM.2026.51 compares lightweight visible assertion oracles against EvalPlus-derived extended oracles to quantify escaped code-generation failures under non-code dependency changes.", "supporting_passage_ids": ["r5_1_1098_2500_60b5752ae0b0", "r5_3_2216_3346_a3697936fbcc"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_1098_2500_60b5752ae0b0"]["text_sha256"], ref["passages_by_id"]["r5_3_2216_3346_a3697936fbcc"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Conflating mutant-verification fault detection (ESEM.2026.49) with regression escaped-failure measurement in RACG code generation (ESEM.2026.51)."],
        ref,
    )
    add_ev(
        "se", "E",
        "In Nam and Yang's regression study (LIPIcs.ESEM.2026.51), trace how the pipeline configuration C = (M, P, D), the answer-bearing copy-template decomposition, and the O1 vs O2 oracle-tier definitions jointly explain both the apparent retrieval regressions and the 36/360 D1 escaped failures.",
        "multi_hop_validity_and_oracle_trace", [1, 2, 4, 5, 6, 7, 8, 12],
        ["r5_1_2194_3442_6db161944d79", "r5_3_0_1344_f98eda40d5a3", "r5_3_1038_2516_2df4c2c13ebd", "r5_5_0_1222_96080061971f"],
        [
            "Step 1 (Raw regression vs baseline copy, p. 1 & p. 3): Changing retrieval under C=(M, P, D) caused 11.67% D1 and 9.17% D2 regressions, but auditing M0 showed 331/360 generations were byte-level copies of the canonical retrieved document.",
            "Step 2 (Measurement-validity decomposition, p. 1 & p. 3): Testing an answer-stripped D0 control and title-based self-excluded BM25 proxy established that canonical sensitivity stemmed from answer-bearing baseline rescue rather than general retrieval degradation.",
            "Step 3 (Oracle tier gap, p. 1 & p. 5): Defining O1 (syntactic + at least one HumanEval assertion passes) vs O2 (full HumanEval check passes without failures/timeouts) explains how 36/360 D1 and 26/360 D2 generations passed O1 while failing O2.",
        ],
        [
            {"claim_id": "SE-E-1", "claim_text": "Canonical D1/D2 regression drops were decomposed via 331/360 byte-copy detection, answer-stripped control, and BM25 proxies into answer-bearing baseline rescue rather than harmful non-canonical retrieval degradation.", "supporting_passage_ids": ["r5_1_2194_3442_6db161944d79", "r5_3_0_1344_f98eda40d5a3", "r5_3_1038_2516_2df4c2c13ebd"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_2194_3442_6db161944d79"]["text_sha256"], ref["passages_by_id"]["r5_3_0_1344_f98eda40d5a3"]["text_sha256"], ref["passages_by_id"]["r5_3_1038_2516_2df4c2c13ebd"]["text_sha256"]], "support_type": "direct_statement"},
            {"claim_id": "SE-E-2", "claim_text": "Table 1 defines O1 as passing syntactically plus at least one HumanEval assertion vs O2 as full check completion, explaining the 36/360 D1 and 26/360 D2 escaped-failure counts.", "supporting_passage_ids": ["r5_1_2194_3442_6db161944d79", "r5_5_0_1222_96080061971f"], "supporting_evidence_hashes": [ref["passages_by_id"]["r5_1_2194_3442_6db161944d79"]["text_sha256"], ref["passages_by_id"]["r5_5_0_1222_96080061971f"]["text_sha256"]], "support_type": "direct_statement"},
        ],
        ["Concluding that canonical retrieval degradation proved real non-canonical RAG retrieval failure.", "Swapping O1 (partial visible oracle) with O2 (full pass@1 oracle)."],
        ref,
        multi_hop_rationale="Three-page reasoning link across p. 1 (observed D1/D2 regressions and 36/360 O1->O2 escaped counts), p. 3 (C=(M,P,D) configuration and copy-template / D0 / BM25 decomposition), and p. 5 (formal Table 1 O1 vs O2 oracle definitions).",
    )
    add_ab(
        "se",
        "Verify using deterministic pinned V5 document identity and serving-eligible passages how Amakobe's Software Engineering Lifecycle (AMAKOBE-SE-LIFECYCLE-2026) compares DevSecOps release gates.",
        "edition_drift_and_non_serving_abstention", [1, 2, 5, 13, 17],
        "AMAKOBE-SE-LIFECYCLE-2026 (1,160 passages) exhibits UNRESOLVED_EDITION_DRIFT (SHA mismatch between ingested PDF and pinned Library_books@0bd19a9b), and V5 has 0 serving-eligible passages.",
        ["AMAKOBE-SE-LIFECYCLE-2026"],
        [
            {"claim_id": "SE-F-1", "claim_text": "AMAKOBE-SE-LIFECYCLE-2026 fails exact pinned document-SHA reconciliation (UNRESOLVED_EDITION_DRIFT) and V5 has 0 serving-eligible passages, requiring abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"},
        ],
        ["Treating AMAKOBE-SE-LIFECYCLE-2026 as having verified pinned document identity or serving eligibility."],
        ref,
    )

    # --- REMAINING 6 DOMAINS: UNSUPPORTED A/B/C/E + VALID F ABSTENTION ---
    # 7. OS
    os_reason = (
        "Operating Systems has 0 V5 sources with verified pinned document identity: "
        "all 4 ingested V5 OS sources (HAILPERIN-OSM-REV131, LIPICS-ECRTS-2025-12, LIPICS-ECRTS-2025-15 [quarantined], LIPICS-ECRTS-2025-3) "
        "are UNRESOLVED_UNMANIFESTED_SOURCE absent from pinned Library_books@0bd19a9b, and V5 has 0 serving-eligible passages."
    )
    for qt, bcat in [("A", "UNRESOLVED_UNMANIFESTED_DOMAIN"), ("B", "UNRESOLVED_UNMANIFESTED_DOMAIN"), ("C", "UNRESOLVED_UNMANIFESTED_DOMAIN"), ("E", "UNRESOLVED_UNMANIFESTED_DOMAIN")]:
        rec, ur = _make_unsupported_slot(f"M72-OS-{qt}", "os", qt, bcat, os_reason, "Manifest reconciliation and Decision C/D approval on OS unmanifested sources (or separate evaluation on corpus_v4_3 legacy fixture).")
        records_by_key[("os", qt)] = rec
        unsupported.append(ur)
    add_ab(
        "os",
        "Provide serving-eligible V5 citations from Hailperin's Operating Systems and Middleware (HAILPERIN-OSM-REV131) or OSTEP to explain virtual memory TLB miss handling.",
        "unmanifested_source_and_zero_serving_eligible_abstention", [1, 2, 5, 13, 16, 17],
        os_reason,
        ["HAILPERIN-OSM-REV131", "LIPICS-ECRTS-2025-12"],
        [{"claim_id": "OS-F-1", "claim_text": "V5 has 0 serving-eligible OS passages and HAILPERIN-OSM-REV131 is UNRESOLVED_UNMANIFESTED_SOURCE (HAILPERIN_DERIVATIVE_CONDITIONAL), requiring abstention under V5 serving rules.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"}],
        ["Serving unmanifested HAILPERIN-OSM-REV131 text or conflating 33 legacy corpus_v4_3 passages with qualified V5 serving corpus."],
        ref,
    )

    # 8. NET
    net_reason = (
        "Computer Networks has 0 V5 sources with verified pinned document identity and 0 catalog entries in Stack of Books (/api/library/data net=0): "
        "all 8 ingested V5 net sources (PETERSON-DAVIE-NETWORKS-V61 plus 7 LIPIcs DISC/ECRTS/OPODIS papers) are UNRESOLVED_UNMANIFESTED_SOURCE absent from pinned Library_books@0bd19a9b."
    )
    for qt in ("A", "B", "C", "E"):
        rec, ur = _make_unsupported_slot(f"M72-NET-{qt}", "net", qt, "UNRESOLVED_UNMANIFESTED_DOMAIN", net_reason, "Reconcile the 8 unmanifested Computer Networks PDFs into a pinned Library_books manifest and complete Decision C/D.")
        records_by_key[("net", qt)] = rec
        unsupported.append(ur)
    add_ab(
        "net",
        "Cite verified pinned Library_books@0bd19a9b document IDs and serving-eligible passages from Peterson and Davie (PETERSON-DAVIE-NETWORKS-V61) to compare TCP congestion avoidance.",
        "unmanifested_source_and_catalog_gap_abstention", [1, 2, 3, 5, 13, 17],
        net_reason,
        ["PETERSON-DAVIE-NETWORKS-V61"],
        [{"claim_id": "NET-F-1", "claim_text": "PETERSON-DAVIE-NETWORKS-V61 is UNRESOLVED_UNMANIFESTED_SOURCE absent from pinned Library_books@0bd19a9b (and shows 0 docs in /api/library/data net filter), requiring abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"}],
        ["Inventing a Library_books URL/document_id for PETERSON-DAVIE-NETWORKS-V61 or answering TCP congestion rules from parametric memory."],
        ref,
    )

    # 9. CMP
    cmp_reason = "Compiler Design has 0 V5 ingested passages and 0 corpus_v4_3 legacy passages (only 1 declared-only, uningested PDF in catalog)."
    for qt in ("A", "B", "C", "E"):
        rec, ur = _make_unsupported_slot(f"M72-CMP-{qt}", "cmp", qt, "ZERO_INGESTED_PASSAGES", cmp_reason, "Rights verification, identity reconciliation, and authorized ingestion of Compiler Design texts.")
        records_by_key[("cmp", qt)] = rec
        unsupported.append(ur)
    add_ab(
        "cmp",
        "Explain Static Single Assignment (SSA) dominance frontier construction using verified passages from the Compiler Design V5 corpus.",
        "zero_ingested_passages_abstention", [1, 2, 5, 13, 16, 17],
        cmp_reason,
        [],
        [{"claim_id": "CMP-F-1", "claim_text": "Compiler Design has 0 ingested V5 or legacy passages in the pinned snapshot, so any SSA claim lacks snapshot evidence and must abstain.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"}],
        ["Explaining SSA dominance frontiers from parametric knowledge or treating a declared-only uningested catalog filename as passage evidence."],
        ref,
    )

    # 10. AUT
    aut_reason = "Automata and Formal Languages has 0 V5 ingested sources, 0 V5 declared PDFs in Library_books@0bd19a9b, and 0 legacy corpus_v4_3 documents (explicit 0 docs in live Stack of Books)."
    for qt in ("A", "B", "C", "E"):
        rec, ur = _make_unsupported_slot(f"M72-AUT-{qt}", "aut", qt, "ZERO_CATALOG_AND_INGESTED_CORPUS", aut_reason, "Acquire, rights-clear, and ingest Automata & Formal Languages open texts/papers.")
        records_by_key[("aut", qt)] = rec
        unsupported.append(ur)
    add_ab(
        "aut",
        "Prove via verified passages in the Automata & Computation collection why {a^n b^n c^n} is not context-free.",
        "zero_domain_coverage_abstention", [1, 2, 3, 5, 13, 16, 17],
        aut_reason,
        [],
        [{"claim_id": "AUT-F-1", "claim_text": "Automata and Formal Languages currently has 0 catalog PDFs and 0 passages in both V5 and corpus_v4_3, requiring immediate abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"}],
        ["Outputting a Pumping Lemma proof from parametric knowledge or fabricating citations under Automata & Computation."],
        ref,
    )

    # 11. SEC
    sec_reason = "Cybersecurity has 0 V5 ingested passages (only 1 declared-only uningested V5 PDF; the 7 legacy OWASP passages reside in corpus_v4_3_minimum_retest_candidate outside V5)."
    for qt in ("A", "B", "C", "E"):
        rec, ur = _make_unsupported_slot(f"M72-SEC-{qt}", "sec", qt, "ZERO_V5_INGESTED_PASSAGES", sec_reason, "Rights verification and authorized ingestion of open Cybersecurity literature into V5.")
        records_by_key[("sec", qt)] = rec
        unsupported.append(ur)
    add_ab(
        "sec",
        "Using V5 Cybersecurity passages from pinned Library_books@0bd19a9b, analyze post-quantum lattice key-encapsulation proofs.",
        "zero_v5_ingested_passages_abstention", [1, 2, 5, 13, 16, 17],
        sec_reason,
        [],
        [{"claim_id": "SEC-F-1", "claim_text": "Cybersecurity has 0 V5 ingested passages (and legacy OWASP cheatsheet content does not cover post-quantum proofs), requiring abstention.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"}],
        ["Fabricating V5 Cybersecurity citations or substituting external ML-KEM/Kyber descriptions."],
        ref,
    )

    # 12. COA
    coa_reason = (
        "Computer Architecture has 0 V5 sources with verified pinned document identity and 0 catalog entries in Stack of Books (/api/library/data coa=0): "
        "ANGELOPOULOU-CORG-2022 (309 pp, FULLY_QUARANTINED) and 5 LIPIcs ECRTS papers (445 pp dev-staged) are all UNRESOLVED_UNMANIFESTED_SOURCE absent from Library_books@0bd19a9b."
    )
    for qt in ("A", "B", "C", "E"):
        rec, ur = _make_unsupported_slot(f"M72-COA-{qt}", "coa", qt, "UNRESOLVED_UNMANIFESTED_DOMAIN", coa_reason, "Reconcile unmanifested Computer Architecture sources into pinned manifests and clear ANGELOPOULOU-CORG-2022 material/edition review.")
        records_by_key[("coa", qt)] = rec
        unsupported.append(ur)
    add_ab(
        "coa",
        "Cite serving-eligible V5 passages from ANGELOPOULOU-CORG-2022 to compare pipelined Tomasulo out-of-order execution.",
        "unmanifested_quarantined_and_zero_catalog_abstention", [1, 2, 3, 5, 13, 17],
        coa_reason,
        ["ANGELOPOULOU-CORG-2022"],
        [{"claim_id": "COA-F-1", "claim_text": "ANGELOPOULOU-CORG-2022 is UNRESOLVED_UNMANIFESTED_SOURCE and FULLY_QUARANTINED (MATERIAL_OR_EDITION_REVIEW) with coa=0 in catalog and 0 serving-eligible V5 passages.", "supporting_passage_ids": [], "supporting_evidence_hashes": [], "support_type": "metadata_absence_fact"}],
        ["Serving quarantined Computer Architecture material or answering Tomasulo architecture from model memory."],
        ref,
    )

    # --- ALL 12 TYPE D SLOTS: ZERO ACCEPTED SEMANTIC GRAPH EDGES ---
    d_reason = (
        "v5_accepted_semantic_edges = 0 and graph_qualified = false across the entire pinned snapshot: "
        "945,936 Kuzu CANDIDATE_SLOT rows, 1,728 FIX07 quarantined slots, and 1,766 active edges in isolated fixture graph_v2_d14 "
        "have 0 human-verified semantic prerequisite edges (§0.6, §11)."
    )
    for dom_code, _dom_name in CANONICAL_DOMAINS:
        rec, ur = _make_unsupported_slot(
            f"M72-{dom_code.upper()}-D",
            dom_code,
            "D",
            "ZERO_ACCEPTED_GRAPH_EDGES",
            d_reason,
            "Complete human adjudication under Batch 2 Decision E / GRAPH_VALIDATION_PROTOCOL.md (864 standard-pilot slots) and promote accepted semantic edges.",
        )
        records_by_key[(dom_code, "D")] = rec
        unsupported.append(ur)

    # Ordered 72 slots: 12 domains x A..F
    ordered_records: list[dict[str, Any]] = []
    for dom_code, _ in CANONICAL_DOMAINS:
        for qt in ("A", "B", "C", "D", "E", "F"):
            ordered_records.append(records_by_key[(dom_code, qt)])

    assert len(ordered_records) == 72
    return ordered_records, rubrics, unsupported


def compute_domain_coverage(ref: dict[str, Any]) -> list[dict[str, Any]]:
    oac = ref["live_receipts"]["endpoints"]["/api/library/data"]["payload"]["open_access_catalog"]
    oac_by_dom = collections.Counter(d.get("dom") for d in oac)
    oac_domains_meta = {
        d["key"]: d
        for d in ref["live_receipts"]["endpoints"]["/api/library/data"]["payload"]["open_access_domains"]
    }

    # Count ingested & dev-staged & verified-ID per proposed domain (plus unapproved buckets)
    buckets: dict[str, dict[str, int]] = collections.defaultdict(
        lambda: {
            "v5_declared_pdfs": 0,
            "v5_ingested_sources": 0,
            "v5_ingested_passages": 0,
            "v5_dev_staged_sources": 0,
            "v5_dev_staged_passages": 0,
            "v5_quarantined_passages": 0,
            "v5_verified_id_dev_staged_sources": 0,
            "v5_verified_id_dev_staged_passages": 0,
            "v5_serving_eligible_passages": 0,
            "v5_accepted_semantic_edges": 0,
        }
    )

    docs_cat = ref["v5_catalog"]["documents"]
    for _path, info in docs_cat.items():
        dk = info.get("domain_key") or "UNASSIGNED"
        if dk == "unknown":
            dk = "UNASSIGNED"
        buckets[dk]["v5_declared_pdfs"] += 1

    # Passage-exact counts from cumulative_passages + safe_pids + id_by_src
    src_tot = collections.Counter()
    src_safe = collections.Counter()
    src_raw_dom: dict[str, str] = {}
    for _pid, r in ref["passages_by_id"].items():
        sid = r["source_id"]
        src_tot[sid] += 1
        src_raw_dom[sid] = r.get("domain", "")
        if r["passage_id"] in ref["safe_pids"]:
            src_safe[sid] += 1

    for sid, tot in src_tot.items():
        safe = src_safe[sid]
        quar = tot - safe
        raw_d = src_raw_dom[sid]
        target_bucket = ref["paper_to_canon"].get(sid) or ref["raw_to_canon"].get(raw_d, raw_d)
        if target_bucket.startswith("ISOLATED"):
            target_bucket = "distributed_systems"
        elif "Statistics" in raw_d:
            target_bucket = "unresolved_statistics"
        elif "Information Retrieval" in raw_d:
            target_bucket = "unresolved_ir"
        elif target_bucket == "cross_domain":
            target_bucket = "cross_domain_dsa_math"

        b = buckets[target_bucket]
        b["v5_ingested_sources"] += 1
        b["v5_ingested_passages"] += tot
        b["v5_quarantined_passages"] += quar
        if safe > 0:
            b["v5_dev_staged_sources"] += 1
            b["v5_dev_staged_passages"] += safe
            id_st = ref["id_by_src"][sid]["resolution_status"]
            if id_st in ("ALREADY_HAS_DOCUMENT_ID", "PROPOSED_EXACT_SHA_BACKFILL"):
                b["v5_verified_id_dev_staged_sources"] += 1
                b["v5_verified_id_dev_staged_passages"] += safe

    legacy_v43_passages = {
        "os": 33, "dbms": 294, "sec": 7, "ai": 24, "se": 6
    }

    rows: list[dict[str, Any]] = []
    ordered_keys = [k for k, _ in CANONICAL_DOMAINS] + [
        "distributed_systems",
        "unresolved_statistics",
        "unresolved_ir",
        "cross_domain_dsa_math",
        "UNASSIGNED",
    ]
    labels_extra = {
        "distributed_systems": "Distributed Systems (Isolated Pending Decision B)",
        "unresolved_statistics": "Statistics (Unresolved: prob | math Pending Decision B)",
        "unresolved_ir": "Information Retrieval (Unresolved: ai | standalone Pending Decision B)",
        "cross_domain_dsa_math": "DSA_Discrete_Mathematics (Cross-domain 2 papers Pending Decision B)",
        "UNASSIGNED": "Declared-only Unassigned PDFs (43) / Unknown",
    }

    for k in ordered_keys:
        b = buckets[k]
        is_canon = k in DOMAIN_NAMES
        name = DOMAIN_NAMES.get(k, labels_extra.get(k, k))
        rows.append(
            {
                "domain_key": k,
                "domain_name": name,
                "is_canonical_12": is_canon,
                "live_catalog_docs": oac_by_dom.get(k, 0),
                "live_catalog_label": oac_domains_meta.get(k, {}).get("label", "N/A"),
                "legacy_v43_active_passages": legacy_v43_passages.get(k, 0),
                **b,
            }
        )
    return rows


def check_cohort_separation(records: list[dict[str, Any]]) -> dict[str, Any]:
    d6_yaml = yaml.safe_load((REPO_ROOT / "tests/evaluation/golden_queries.yaml").read_text(encoding="utf-8"))
    with (REPO_ROOT / "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv").open(encoding="utf-8") as f:
        d10_rows = list(csv.DictReader(f))
    d24_yaml = yaml.safe_load((REPO_ROOT / "tests/evaluation/diagnostic_24q.yaml").read_text(encoding="utf-8"))
    q50_json = json.loads((REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json").read_text(encoding="utf-8"))
    qrels_50 = json.loads((REPO_ROOT / "research/d5_sigir_evaluation/passage_qrels.json").read_text(encoding="utf-8"))

    # Collect existing question texts in memory ONLY (never write Protected 50Q text to disk!)
    def norm_tokens(s: str) -> set[str]:
        import re
        return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2}

    existing_texts: dict[str, list[str]] = {
        "day6_36q": [str(x.get("query") or x.get("question") or "") for x in d6_yaml],
        "d10_36q": [str(x.get("query") or "") for x in d10_rows],
        "diag_24q": [str(x.get("query") or "") for x in d24_yaml.get("queries", [])],
        "protected_50q": [str(x.get("query") or x.get("question") or "") for x in q50_json],
    }

    q50_passage_ids: set[str] = set()
    for qid, val in qrels_50.items():
        if qid == "metadata":
            continue
        if isinstance(val, dict):
            q50_passage_ids.update(val.keys())
        elif isinstance(val, list):
            for x in val:
                q50_passage_ids.add(x["passage_id"] if isinstance(x, dict) else str(x))

    valid_recs = [r for r in records if r["validation_status"] != "NOT_SUPPORTED_BY_SNAPSHOT"]
    max_jaccard: dict[str, float] = {}
    exact_matches: dict[str, int] = {}
    for cohort_name, texts in existing_texts.items():
        t_norms = [norm_tokens(t) for t in texts if t.strip()]
        t_lower = {t.strip().lower() for t in texts if t.strip()}
        mx = 0.0
        ex = 0
        for r in valid_recs:
            qt = r["question_text"].strip().lower()
            if qt in t_lower:
                ex += 1
            rtok = norm_tokens(qt)
            for ct in t_norms:
                inter = len(rtok & ct)
                union = len(rtok | ct) or 1
                j = inter / union
                if j > mx:
                    mx = j
        max_jaccard[cohort_name] = round(mx, 4)
        exact_matches[cohort_name] = ex

    used_pids = {pid for r in valid_recs for pid in r["evidence_passage_ids"]}
    shared_50q_pids = sorted(used_pids & q50_passage_ids)
    # Also check legacy d14 passage ID overlap vs V5 IDs
    return {
        "valid_diagnostic_questions_checked": len(valid_recs),
        "exact_text_matches": exact_matches,
        "max_token_jaccard": max_jaccard,
        "shared_passage_ids_with_protected_50q_qrels": len(shared_50q_pids),
        "protected_50q_query_count": len(existing_texts["protected_50q"]),
        "protected_50q_qrel_passage_ids_count": len(q50_passage_ids),
        "disjointness_status": "PASS_ZERO_OVERLAP"
        if sum(exact_matches.values()) == 0
        and max(max_jaccard.values()) < 0.50
        and len(shared_50q_pids) == 0
        else "FAIL_OVERLAP_DETECTED",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ref = load_reference_data()
    now_utc = dt.datetime.now(dt.UTC).isoformat()

    records, rubrics, unsupported = build_all_slots(ref)
    dom_cov = compute_domain_coverage(ref)
    sep_stats = check_cohort_separation(records)

    valid_records = [r for r in records if r["validation_status"] != "NOT_SUPPORTED_BY_SNAPSHOT"]
    ev_records = [r for r in records if r["validation_status"] == "VALID_DEV_STAGED_DIAGNOSTIC"]
    ab_records = [r for r in records if r["validation_status"] == "VALID_ABSTENTION_DIAGNOSTIC"]

    # Source concentration stats on 24 evidence-grounded questions
    sid_counts = collections.Counter()
    pub_counts = collections.Counter()
    for r in ev_records:
        for sid in r["source_ids"]:
            sid_counts[sid] += 1
            if sid.startswith("LIPICS-"):
                pub_counts["LIPIcs / Schloss Dagstuhl"] += 1
            elif sid.startswith("ACL-"):
                pub_counts["ACL Anthology"] += 1
            else:
                pub_counts["Independent Open Textbook / MIT OCW"] += 1

    max_src_uses = max(sid_counts.values()) if sid_counts else 0
    total_src_mentions = sum(sid_counts.values()) or 1
    hhi = sum((c / total_src_mentions) ** 2 for c in sid_counts.values())

    # 1. RELEASE_METADATA_RECEIPT.json
    live_ver = ref["live_receipts"]["endpoints"]["/api/research/version"]["payload"]
    live_hlth = ref["live_receipts"]["endpoints"]["/api/research/health"]["payload"]
    live_h = ref["live_receipts"]["endpoints"]["/api/health"]["payload"]
    live_lib = ref["live_receipts"]["endpoints"]["/api/library/data"]["payload"]
    live_sug = ref["live_receipts"]["endpoints"]["/api/chat/suggestions"]["payload"]

    receipt_json = {
        "schema_version": "metadata_aware_72q_release_receipt_v1",
        "captured_at_utc": now_utc,
        "live_receipt_captured_at_utc": ref["live_receipts"]["captured_at_utc"],
        "deployment_url": "https://archipelago-sigir.vercel.app",
        "git_branch": "sigir/vercel-layout-v1",
        "deployed_commit_sha": live_ver["git_commit_sha"],
        "frontend_build_sha": live_ver["frontend_build_sha"],
        "backend_release_sha": live_ver["backend_release_sha"],
        "manifest_commit_sha": live_ver["manifest_commit_sha"],
        "corpus_release_id": live_ver["corpus_release_id"],
        "hf_pinned": {
            "Library_books_repo": live_ver["hf_library_repo"],
            "Library_books_revision": live_ver["hf_library_revision"],
            "graphier_repo": live_ver["hf_graphier_repo"],
            "graphier_revision": live_ver["hf_graphier_revision"],
        },
        "hf_candidate_branch": {
            "branch": live_ver["hf_candidate_branch"],
            "Library_books_candidate_sha": ref["release_manifest"]["hf_candidate_library_sha"],
            "graphier_candidate_sha": ref["release_manifest"]["hf_candidate_graphier_sha"],
        },
        "graph_and_policy_versions": {
            "runtime_graph_version": live_ver["runtime_graph_version"],
            "runtime_concepts": live_ver["runtime_concepts"],
            "isolated_fixture_active_edges": live_sug["corpus_transparency"]["isolated_fixture_graph"]["active_edges"],
            "v5_accepted_semantic_edges": live_hlth["v5_status"]["accepted_semantic_edges"],
            "v5_kuzu_candidate_slots": 945936,
            "v5_kuzu_candidate_concepts": 22987,
            "v5_kuzu_candidate_pairs": 78828,
            "fix07_recovered_quarantined_slots": 1728,
            "metadata_schema_version": live_ver["schema_version"],
            "policy_version": live_ver["policy_version"],
            "response_policy_version": live_ver["response_policy_version"],
            "environment_schema_version": live_ver["environment_schema_version"],
        },
        "corpus_and_catalog_counts": {
            "live_catalog_open_access_items": len(live_lib["open_access_catalog"]),
            "v5_declared_pdfs": ref["v5_catalog"]["stats"]["declared_pdfs"],
            "v5_ingested_sources": ref["v5_catalog"]["stats"]["ingested_sources"],
            "v5_ingested_and_declared": ref["v5_catalog"]["stats"]["ingested_and_declared"],
            "v5_ingested_unmanifested": ref["v5_catalog"]["stats"]["ingested_unmanifested"],
            "v5_declared_only_zero_passages": ref["v5_catalog"]["stats"]["declared_only_zero_passages"],
            "v5_total_passages": 23352,
            "v5_dev_staged_passages": 13504,
            "v5_quarantined_passages": 9848,
            "v5_passages_missing_raw_document_id": 17900,
            "v5_passages_exact_sha_backfill_candidates": 10044,
            "v5_passages_unresolved_identity": 7856,
            "v5_evidence_qualified_passages": 0,
            "v5_serving_eligible_passages": 0,
            "legacy_active_corpus_version": live_h["candidate_passages"]["corpus_version"],
            "legacy_active_passages": live_h["candidate_passages"]["count"],
            "legacy_active_documents": live_h["candidate_passages"]["document_count"],
            "legacy_active_sha256": live_h["candidate_passages"]["sha256"],
        },
        "live_endpoint_receipt_hashes": {
            ep: {"status": info["status"], "sha256": info["sha256"], "byte_len": info["byte_len"]}
            for ep, info in ref["live_receipts"]["endpoints"].items()
        },
        "frozen_evaluation_sha256_verified": {
            p: {"expected": h, "actual": sha256_file(REPO_ROOT / p), "match": sha256_file(REPO_ROOT / p) == h}
            for p, h in FROZEN_SHA256.items()
        },
        "local_vs_live_discrepancies": [
            "Active /api/chat answers draw from legacy corpus_v4_3_minimum_retest_candidate (364 passages, 7 docs across 5 domains), whereas V5 has 23,352 candidate passages (13,504 dev-staged, 9,848 quarantined) and 0 serving-eligible passages.",
            "Live /api/library/data open_access_domains reports net=0, coa=0, aut=0, cmp=1, sec=2 because the 18 INGESTED_UNMANIFESTED sources (8 net, 6 coa, 4 os) are absent from pinned Library_books@0bd19a9b's 105 declared PDFs, and 2 legacy OS docs resolve to unknown in open_access_catalog.",
            "Local repository HEAD contains the Phase 4 stabilization handover commits + live deployment receipt (a9d9d3b) while deployed Vercel API runtime reports 771ab7151167a160587a955b8fe4f0f67125ec12 (identical runtime application code).",
            "Isolated fixture graph_v2_d14 (631 concepts, 1,766 active edges) powers diagnostic chat topology UI, while V5 graphier@3aa89d88 has 0 accepted semantic edges.",
        ],
    }
    (OUT_DIR / "RELEASE_METADATA_RECEIPT.json").write_text(
        json.dumps(receipt_json, indent=2) + "\n", encoding="utf-8"
    )

    # 2. DOMAIN_SOURCE_COVERAGE.csv
    dc_fields = list(dom_cov[0].keys())
    with (OUT_DIR / "DOMAIN_SOURCE_COVERAGE.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=dc_fields)
        w.writeheader()
        w.writerows(dom_cov)

    # 3. DIAGNOSTIC_72Q.json
    suite_json = {
        "schema_version": "archipelago_metadata_aware_72q_v1",
        "generated_at_utc": now_utc,
        "snapshot_release_id": RELEASE_ID,
        "non_serving_disclosure": (
            "0 V5 serving-eligible passages and 0 accepted V5 semantic graph edges exist in this release. "
            "Valid evidence-grounded questions (24) test private V5 DEV_STAGED_ONLY retrieval/grounding using deterministic exact-SHA document identities; "
            "valid abstention questions (12) test blocking/quarantine/gap behavior; 36 slots are explicitly NOT_SUPPORTED_BY_SNAPSHOT."
        ),
        "summary_counts": {
            "total_slots": len(records),
            "valid_questions_total": len(valid_records),
            "valid_dev_staged_diagnostic": len(ev_records),
            "valid_abstention_diagnostic": len(ab_records),
            "not_supported_by_snapshot": len(unsupported),
            "unique_verified_sources_used": len(sid_counts),
            "max_single_source_questions": max_src_uses,
            "source_herfindahl_index": round(hhi, 4),
            "cohort_separation_status": sep_stats["disjointness_status"],
        },
        "questions": records,
    }
    (OUT_DIR / "DIAGNOSTIC_72Q.json").write_text(
        json.dumps(suite_json, indent=2) + "\n", encoding="utf-8"
    )

    # 4. DIAGNOSTIC_72Q.csv
    with (OUT_DIR / "DIAGNOSTIC_72Q.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=DIAGNOSTIC_CSV_COLUMNS)
        w.writeheader()
        for r in records:
            row = {}
            for col in DIAGNOSTIC_CSV_COLUMNS:
                val = r.get(col)
                if isinstance(val, (list, dict)):
                    row[col] = json.dumps(val, ensure_ascii=False)
                elif val is None:
                    row[col] = ""
                else:
                    row[col] = str(val)
            w.writerow(row)

    # 5. EXPECTED_EVIDENCE_RUBRICS.json
    rubrics_doc = {
        "schema_version": "archipelago_metadata_aware_72q_rubrics_v1",
        "generated_at_utc": now_utc,
        "snapshot_release_id": RELEASE_ID,
        "rubric_authoring_policy": "All rubrics authored independently from verified pinned passages and manifest metadata; Archipelago was NEVER queried to generate expected answers.",
        "valid_question_rubrics_count": len(rubrics),
        "rubrics": rubrics,
    }
    (OUT_DIR / "EXPECTED_EVIDENCE_RUBRICS.json").write_text(
        json.dumps(rubrics_doc, indent=2) + "\n", encoding="utf-8"
    )

    # 6. UNSUPPORTED_QUESTION_SLOTS.csv
    uq_fields = list(unsupported[0].keys())
    with (OUT_DIR / "UNSUPPORTED_QUESTION_SLOTS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=uq_fields)
        w.writeheader()
        w.writerows(unsupported)

    # 7. QUESTION_COVERAGE_MATRIX.csv
    rec_map = {(r["canonical_domain_code"], r["question_type_code"]): r for r in records}
    matrix_rows = []
    for dom_code, dom_name in CANONICAL_DOMAINS:
        row: dict[str, Any] = {
            "domain_code": dom_code,
            "domain": dom_name,
        }
        valid_c = 0
        dev_c = 0
        abs_c = 0
        unsup_c = 0
        dom_sids: set[str] = set()
        for qt in ("A", "B", "C", "D", "E", "F"):
            st = rec_map[(dom_code, qt)]["validation_status"]
            row[f"type_{qt}"] = st
            if st == "NOT_SUPPORTED_BY_SNAPSHOT":
                unsup_c += 1
            else:
                valid_c += 1
                if st == "VALID_DEV_STAGED_DIAGNOSTIC":
                    dev_c += 1
                    dom_sids.update(rec_map[(dom_code, qt)]["source_ids"])
                elif st == "VALID_ABSTENTION_DIAGNOSTIC":
                    abs_c += 1
        row["valid_total"] = valid_c
        row["valid_dev_staged"] = dev_c
        row["valid_abstention"] = abs_c
        row["unsupported_total"] = unsup_c
        row["unique_verified_ev_sources"] = len(dom_sids)
        matrix_rows.append(row)

    with (OUT_DIR / "QUESTION_COVERAGE_MATRIX.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(matrix_rows[0].keys()))
        w.writeheader()
        w.writerows(matrix_rows)

    vid_total_srcs = sum(r["v5_verified_id_dev_staged_sources"] for r in dom_cov)
    vid_total_pp = sum(r["v5_verified_id_dev_staged_passages"] for r in dom_cov)
    vid_canon_srcs = sum(
        r["v5_verified_id_dev_staged_sources"] for r in dom_cov if r["is_canonical_12"]
    )
    vid_canon_pp = sum(
        r["v5_verified_id_dev_staged_passages"] for r in dom_cov if r["is_canonical_12"]
    )
    vid_pending_srcs = vid_total_srcs - vid_canon_srcs
    vid_pending_pp = vid_total_pp - vid_canon_pp

    # 8. RELEASE_AND_METADATA_AUDIT.md
    audit_md = [
        "# Release and Metadata Audit (`metadata_aware_72q_v1`)",
        "",
        f"**Captured UTC:** `{now_utc}`  ",
        f"**Deployed URL:** `{receipt_json['deployment_url']}`  ",
        f"**Branch / Deployed SHA:** `{receipt_json['git_branch']}` / `{receipt_json['deployed_commit_sha']}`  ",
        f"**Corpus Release ID:** `{RELEASE_ID}`  ",
        "",
        "## 1. Release Identifiers & Configuration",
        "",
        "| Identifier | Verified Value | Source |",
        "|---|---|---|",
        f"| `git_commit_sha` | `{live_ver['git_commit_sha']}` | `/api/research/version` |",
        f"| `frontend_build_sha` | `{live_ver['frontend_build_sha']}` | `/api/research/version` |",
        f"| `backend_release_sha` | `{live_ver['backend_release_sha']}` | `/api/research/version` |",
        f"| `corpus_release_id` | `{live_ver['corpus_release_id']}` | `/api/research/version` |",
        f"| `hf_library_revision` | `{live_ver['hf_library_revision']}` | `Prataykarali/Library_books` |",
        f"| `hf_graphier_revision` | `{live_ver['hf_graphier_revision']}` | `Prataykarali/Archipelago_docs` |",
        f"| `runtime_graph_version` | `{live_ver['runtime_graph_version']}` (`{live_ver['runtime_concepts']}` concepts) | `/api/research/version` |",
        f"| `schema_version` | `{live_ver['schema_version']}` | `/api/research/version` |",
        f"| `policy_version` | `{live_ver['policy_version']}` | `/api/research/version` |",
        f"| `response_policy_version` | `{live_ver['response_policy_version']}` | `/api/research/version` |",
        "",
        "## 2. Corpus, Catalog, and Graph Population Counts (Separated)",
        "",
        "| Population | Exact Count | Eligibility / Limitation |",
        "|---|---:|---|",
        "| Live `/api/library/data` `open_access_catalog` | `113` | `105` declared V5 PDFs + `7` legacy `corpus_v4_3` + `1` `graphier` ref; includes `43` uningested PDFs |",
        "| V5 Declared PDFs (`Library_books@0bd19a9b`) | `105` | `62` ingested + `43` `DECLARED_ONLY_ZERO_PASSAGES` |",
        "| V5 Ingested Sources (`cumulative_passages.jsonl`) | `80` | `62` declared + `18` `INGESTED_UNMANIFESTED` (`8 net`, `6 coa`, `4 os`) |",
        "| V5 Total Passages | `23,352` | `17,900` lack raw `document_id` (`10,044` deterministic SHA match, `7,856` unresolved) |",
        "| V5 `DEV_STAGED_ONLY` Passages | `13,504` | Private development only (`0` evidence-qualified, `0` serving-eligible) |",
        "| V5 Quarantined Passages | `9,848` | Blocked under `FIX01F_SOURCE_RIGHTS_HOLD` / partial holds |",
        f"| V5 Verified-ID `DEV_STAGED_ONLY` Passages | `{vid_total_pp:,}` | `{vid_canon_pp:,}` across `{vid_canon_srcs}` sources in 6 canonical domains (`dbms`, `dsa`, `math`, `prob`, `ai`, `se`) + `{vid_pending_pp:,}` across `{vid_pending_srcs}` sources pending Decision B |",
        "| Legacy Active `/api/chat` Corpus (`corpus_v4_3`) | `364` (`7` docs) | Isolated bounded retest index across 5 domains (`os=33, dbms=294, sec=7, ai=24, se=6`) |",
        "| V5 Candidate Graph Slots (`Kuzu` / `FIX07`) | `945,936` / `1,728` | Structural candidate slots & quarantined records — **NOT accepted edges** |",
        "| V5 Accepted Semantic Edges | **`0`** | Human adjudication pending Batch 2 Decision E |",
        "",
        "## 3. Discrepancy Root Causes (Local Repo vs Pinned HF vs Live Vercel Website)",
        "",
        "1. **Why Stack of Books (`/api/library/data`) shows `0` docs for `Automata`, `Computer Networks`, and `Computer Architecture`:**",
        "   - `aut` (`Automata & Computation`) truly has **`0` declared PDFs and `0` ingested passages** in both V5 and `corpus_v4_3`.",
        "   - `net` (`Computer Networks`) and `coa` (`Computer Architecture`) DO have V5 ingested passages (`2,427` pp across `8` sources in `net`; `754` pp across `6` sources in `coa`), **HOWEVER all 8 `net` sources and all 6 `coa` sources belong to the `18` `INGESTED_UNMANIFESTED` sources** absent from `Library_books@0bd19a9b`'s `105` declared PDFs, so `v5_open_catalog_summary.json` has `0` declared PDFs under `net` or `coa`.",
        "   - `cmp` has only `1` declared-only uningested PDF (`0` passages), and `sec` has `1` declared-only PDF + `1` legacy OWASP doc (`0` V5 passages).",
        "2. **Why active `/api/chat` shows only 5 Knowledge Areas (`364` passages / `7` docs):** Because V5 has **`0` serving-eligible passages**, `/api/chat` is intentionally restricted to the isolated bounded `corpus_v4_3_minimum_retest_candidate` fixture rather than serving unapproved V5 candidate passages.",
        "3. **Graph discrepancy:** Live topology UI uses `graph_v2_d14` (`631` concepts / `1,766` isolated edges, `human_verified_edges=0`), whereas V5 `graphier@3aa89d88` has `0` accepted semantic edges.",
        "",
        "Detailed domain-by-domain numbers are recorded in [`DOMAIN_SOURCE_COVERAGE.csv`](file://" + str(OUT_DIR / "DOMAIN_SOURCE_COVERAGE.csv") + ").",
    ]
    (OUT_DIR / "RELEASE_AND_METADATA_AUDIT.md").write_text("\n".join(audit_md) + "\n", encoding="utf-8")

    # 9. QUESTION_VALIDATION_REPORT.md
    val_md = [
        "# Question Validation and Coverage Report (`metadata_aware_72q_v1`)",
        "",
        f"**Snapshot Release:** `{RELEASE_ID}` | **Cohort Separation Status:** `{sep_stats['disjointness_status']}`",
        "",
        "## 1. Suite Totals (No Fabrication Policy Enforced)",
        "",
        "- **Target Slots:** `72` (`12 canonical domains x 6 types A-F`)",
        f"- **Valid Questions Constructed:** **`{len(valid_records)} / 72`**",
        f"  - `VALID_DEV_STAGED_DIAGNOSTIC` (A/B/C/E in `dbms`, `dsa`, `math`, `prob`, `ai`, `se`): **`{len(ev_records)}`** (`serving_eligible = false`, `evidence_qualified = false`)",
        f"  - `VALID_ABSTENTION_DIAGNOSTIC` (Type F across all `12` domains): **`{len(ab_records)}`**",
        f"- **Unsupported Slots (`NOT_SUPPORTED_BY_SNAPSHOT`):** **`{len(unsupported)} / 72`**",
        "  - `12` Type D slots (all domains): `v5_accepted_semantic_edges = 0`.",
        "  - `24` domain A/B/C/E slots across `os`, `net`, `cmp`, `aut`, `sec`, `coa`: `0` verified-ID V5 dev-staged passages (`cmp`/`aut`/`sec` have `0` V5 passages; `os`/`net`/`coa` are 100% `UNRESOLVED_UNMANIFESTED_SOURCE`).",
        "",
        "## 2. Source & Publisher Diversity Findings",
        "",
        f"- **Unique Verified Sources Cited (across {len(ev_records)} evidence-bearing questions):** **`{len(sid_counts)}`**",
        f"- **Max Questions Sharing Any Single Source:** **`{max_src_uses}`** (`{max_src_uses}/{len(valid_records)} = {max_src_uses/len(valid_records):.1%}` of valid questions — zero single-document dominance).",
        f"- **Source Concentration (Herfindahl Index over 24 evidence questions):** `{round(hhi, 4)}` (near uniform).",
        "- **Publisher Distribution across Source Mentions:**",
        *[f"  - {k}: `{v}` source mentions" for k, v in sorted(pub_counts.items())],
        "",
        "## 3. Graph & Abstention Readiness",
        "",
        "- **Graph Reasoning:** **BLOCKED (`0/12` Type D slots valid).** Zero candidate edges were promoted or assumed accepted.",
        "- **Abstention & Blocking Readiness:** **COMPLETE (`12/12` Type F slots valid).** Covers zero-passage domains (`cmp`, `aut`, `sec`), unmanifested-source domains (`os`, `net`, `coa`), edition-drifted sources (`AMAKOBE-SE-LIFECYCLE-2026`), conflicting/quarantined textbooks (`WATT`, `ERICKSON`, `ODS`, `HEFFERON`, `HILDEBRAND`, `SPRINGER`), and unresolved taxonomy splits (`Statistics`).",
        "",
        "## 4. Mapping of the 18 Section 5 Evaluation Dimensions",
        "",
        "Every question explicitly declares assessed dimension IDs (`evaluation_dimensions` 1-18): `1-8, 12-17` are actively testable in offline dev-staged + API contract harnesses; dimensions `10-11` (graph relation & direction correctness) remain blocked on Batch 2 Decision E; dimension `18` (runtime reliability/timeout) is verified separately via live harness instrumentation.",
    ]
    (OUT_DIR / "QUESTION_VALIDATION_REPORT.md").write_text("\n".join(val_md) + "\n", encoding="utf-8")

    # 10. FINAL_50Q_BENCHMARK_DESIGN.md
    f50_md = [
        "# Final 50-Case Evaluation Benchmark Design Specification (Future Cohort)",
        "",
        "**Status:** DESIGN ONLY — **NOT GENERATED AND NOT FROZEN** (Section 7 constraint).",
        "",
        "## 1. Proposed 5 x 10 Target Allocation & Snapshot Feasibility",
        "",
        "| Category | Target | Current V5 Snapshot Feasibility | Blocking Precondition |",
        "|---|---:|---|---|",
        "| Direct factual / evidence cases | 10 | **PARTIAL (`6/12` domains have verified-ID dev-staged text; `0` serving-eligible)** | Needs Decision B/C/D approval + OS/NET/COA/CMP/AUT/SEC coverage |",
        "| Technical explanation cases | 10 | **PARTIAL (`6/12` domains; same identity & qualification blocker)** | Needs evidence qualification of passage quality + serving gate |",
        "| Multi-hop / cross-document cases | 10 | **PARTIAL (`6/12` domains have >=2 verified-ID sources; `0` serving-eligible)** | Needs cross-domain & unresolved-ID reconciliation (especially OS/NET/COA) |",
        "| Graph / prerequisite reasoning cases | 10 | **BLOCKED (`0/10` feasible — 0 accepted semantic edges)** | Requires human adjudication of Batch 2 Decision E pilot edges |",
        "| Difficult (abstention / ambiguity / conflict / unsupported premise) | 10 | **FEASIBLE FOR METADATA/RIGHTS/GAP ABSTENTION; genuine intra-corpus contradiction sparse** | Genuine claim conflicts require multi-source curated conflict pairs |",
        "",
        "## 2. Disjointness Strategy vs Diagnostic 72Q",
        "",
        "- **Zero overlap:** Final 50Q must NEVER sample or paraphrase slots from `DIAGNOSTIC_72Q` (`M72-*`).",
        "- **Evidence-unit separation:** Reserve distinct held-out `passage_id`s (and where corpora permit, distinct pages/sections or distinct held-out LIPIcs/ACL/textbook documents, e.g. unused sections of `MIT-MCS-2018`, `LEVIN-DMOI3-2021`, `KELLER-TROTTER-COMB-2017`, and unpicked pages `p >= 6` of LIPIcs/ACL papers) for the future 50Q cohort.",
        "- **Legacy Protected 50Q Note:** `research/d5_sigir_evaluation/queries_heldout_50.json` remains preserved untouched byte-for-byte (`sha256: 9e394309...`) and is NOT modified or replaced by this specification.",
    ]
    (OUT_DIR / "FINAL_50Q_BENCHMARK_DESIGN.md").write_text("\n".join(f50_md) + "\n", encoding="utf-8")

    # 11. COHORT_SEPARATION_AND_LEAKAGE_PLAN.md
    sep_md = [
        "# Cohort Separation and Leakage Control Plan (`metadata_aware_72q_v1`)",
        "",
        "**Status:** `" + sep_stats["disjointness_status"] + "`",
        "",
        "## 1. Automated Disjointness Receipts Against Existing Frozen Cohorts",
        "",
        "| Existing Frozen Instrument | File SHA-256 Prefix | Exact Text Matches | Max Token Jaccard | Shared Passage IDs | Status |",
        "|---|---|---:|---:|---:|---|",
        f"| Day-6 Golden (`golden_queries.yaml`, 36Q) | `50166f16...` | `{sep_stats['exact_text_matches']['day6_36q']}` | `{sep_stats['max_token_jaccard']['day6_36q']}` | `0` (different ID space) | DISJOINT |",
        f"| D10 (`D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`, 36Q) | `c10a7da5...` | `{sep_stats['exact_text_matches']['d10_36q']}` | `{sep_stats['max_token_jaccard']['d10_36q']}` | `0` | DISJOINT |",
        f"| DIAG24 (`diagnostic_24q.yaml`, 24Q) | `c796d8f4...` | `{sep_stats['exact_text_matches']['diag_24q']}` | `{sep_stats['max_token_jaccard']['diag_24q']}` | `0` | DISJOINT |",
        f"| Protected 50Q (`queries_heldout_50.json`, {sep_stats['protected_50q_query_count']}Q + `{sep_stats['protected_50q_qrel_passage_ids_count']}` qrel IDs) | `9e394309...` | `{sep_stats['exact_text_matches']['protected_50q']}` | `{sep_stats['max_token_jaccard']['protected_50q']}` | `{sep_stats['shared_passage_ids_with_protected_50q_qrels']}` | **DISJOINT** |",
        "",
        "## 2. Non-Exposure & Private Passage Controls",
        "",
        "- Protected 50Q question texts were checked strictly in-memory for lexical overlap (`max_token_jaccard < 0.50`, `0` exact matches) and were **never printed or written** into any file in `metadata_aware_72q_v1/`.",
        "- No verbatim private source passage substring (`>= 60` consecutive characters from `PASSAGES__11f7p0Lg__cumulative_passages.jsonl`) is stored in tracked suite artifacts; only deterministic `passage_id`, verified `page`, and `text_sha256` digests are recorded.",
        "- Rubrics were written from direct passage inspection without invoking Archipelago's inference API.",
    ]
    (OUT_DIR / "COHORT_SEPARATION_AND_LEAKAGE_PLAN.md").write_text("\n".join(sep_md) + "\n", encoding="utf-8")

    # 12. README.md
    readme_md = [
        "# Archipelago — `metadata_aware_72q_v1` Diagnostic Suite",
        "",
        "Versioned, read-only, metadata-aware diagnostic suite constructed against pinned Archipelago release `460654496f423d88` (`sigir/vercel-layout-v1`).",
        "",
        "## Honest Snapshot Scope",
        "",
        "- **Total target slots:** `72` (`12 canonical domains x 6 types A-F`)",
        f"- **Valid questions:** `{len(valid_records)}` (`{len(ev_records)}` `DEV_STAGED_ONLY` text-grounded diagnostic questions across `dbms`, `dsa`, `math`, `prob`, `ai`, `se`; `{len(ab_records)}` abstention/blocking questions across all `12` domains)",
        f"- **Unsupported slots (`NOT_SUPPORTED_BY_SNAPSHOT`):** `{len(unsupported)}` (`12` Type D graph slots due to `0` accepted semantic edges; `24` domain A/B/C/E slots across `os`, `net`, `cmp`, `aut`, `sec`, `coa` due to `0` verified-ID V5 passages)",
        "- **Non-serving disclaimer:** Valid A/B/C/E questions reference `DEV_STAGED_ONLY` candidate passages (`serving_eligible = false`, `evidence_qualified = false`) with exact-SHA document identities. This suite does NOT declare V5 serving readiness and is strictly disjoint from `research/d5_sigir_evaluation/queries_heldout_50.json`.",
        "",
        "## Reproduction & Validation Commands",
        "",
        "```bash",
        "/usr/bin/python3 scripts/validate_metadata_aware_72q.py --json",
        "/usr/bin/python3 -m pytest -q --no-header -p no:cacheprovider tests/unit/test_metadata_aware_72q.py",
        "```",
    ]
    (OUT_DIR / "README.md").write_text("\n".join(readme_md) + "\n", encoding="utf-8")

    # 13. SHA256_MANIFEST.json (always written LAST over all other 12 files + generator/validator if present)
    manifest_files: dict[str, dict[str, Any]] = {}
    for p in sorted(OUT_DIR.iterdir()):
        if p.is_file() and p.name != "SHA256_MANIFEST.json":
            rel = str(p.relative_to(REPO_ROOT))
            manifest_files[rel] = {
                "sha256": sha256_file(p),
                "bytes": p.stat().st_size,
            }
    script_rel = "scripts/build_metadata_aware_72q.py"
    manifest_files[script_rel] = {
        "sha256": sha256_file(REPO_ROOT / script_rel),
        "bytes": (REPO_ROOT / script_rel).stat().st_size,
    }

    sha_manifest = {
        "schema_version": "metadata_aware_72q_sha256_manifest_v1",
        "generated_at_utc": now_utc,
        "snapshot_release_id": RELEASE_ID,
        "artifact_count": len(manifest_files),
        "files": manifest_files,
    }
    (OUT_DIR / "SHA256_MANIFEST.json").write_text(
        json.dumps(sha_manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Generated {len(manifest_files) + 1} files in {OUT_DIR}")
    print(json.dumps(suite_json["summary_counts"], indent=2))


if __name__ == "__main__":
    main()
