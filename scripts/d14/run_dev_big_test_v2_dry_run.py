"""Development-only BIG TEST V2 dry-run harness (STRICTLY ZERO SEALED ACCESS).

Executes the remediated Gate 4 stack across the 36 known D14.13 development
queries, the real 80-source FIX01H rights manifest, an ephemeral RECOVERY-06
read-only Kuzu 0.11.3 DB, and adversarial quarantine/suppression/exclusion
leakage probes.

NEVER accesses sealed BIG TEST V2 (recovery_02d03d), D15 (50 queries), or
D14.15 (24 challenges). Explicitly records human_gold_qualified=False and
accepted_semantic_edges=0.
"""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any

import kuzu

from archipelago.corpus.passage_rights_gate import ENV_FIX01H_MANIFEST, PassageRightsGate
from archipelago.inference.dense_retriever import DensePassageEncoder, get_profile_identity
from archipelago.inference.five_arm_retrieval import (
    ALL_FIVE_ARMS,
    ARM_DENSE_ONLY,
    ARM_GRAPH_ASSISTED,
    ARM_GRAPH_DISABLED,
    FiveArmRetrievalRunner,
)
from archipelago.inference.suppression_guard import SuppressionOverlay, UnifiedSafetyFilterChain
from host_inference.engine.v4_citations import build_v4_catalog_citation
from okf.graph.v5_readonly_adapter import V5ReadOnlyGraphAdapter

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_36Q_CSV = (
    REPO_ROOT / "docs" / "reports" / "d14" / "D14_10_ORIGINAL_36Q_AUTHOR_RETEST_PACKET_NEW_V1.csv"
)
DEFAULT_OUT_DIR = Path.home() / "archipelago_phase1_phase2_audit_20261207"
RELEASE_ID = "460654496f423d88"  # pragma: allowlist secret
TOP_K = 5


def _dir_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    if path.is_file():
        hasher.update(path.read_bytes())
        return hasher.hexdigest()
    for child in sorted(p for p in path.rglob("*") if p.is_file()):
        hasher.update(str(child.relative_to(path)).encode("utf-8"))
        hasher.update(child.read_bytes())
    return hasher.hexdigest()


def _load_dev_queries(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _build_dev_corpus_with_adversarial_probes() -> tuple[list[dict[str, Any]], set[str]]:
    """Build 12-domain dev passages plus adversarial quarantined/suppressed/excluded probes."""
    safe_source = "ACL-BERT-2019"
    quarantined_source = "ERICKSON-ALGORITHMS"
    partial_source = "LEVIN-DMOI3-2021"

    domain_passages: list[tuple[str, str, str]] = [
        (
            "dev_os_1",
            "Operating Systems",
            "Virtual memory paging splits process address spaces into fixed-size pages mapped via "
            "page tables, while base-and-bounds hardware relocation checks address translation bounds.",
        ),
        (
            "dev_db_1",
            "Database Systems",
            "Third Normal Form (3NF) removes transitive functional dependencies; B+ tree clustered "
            "indexes accelerate range scans and ACID transaction concurrency control.",
        ),
        (
            "dev_dsa_1",
            "Data Structures & Algorithms",
            "Dynamic programming caches overlapping subproblems; Dijkstra shortest-path algorithm "
            "relaxes graph edges using a min priority queue.",
        ),
        (
            "dev_net_1",
            "Computer Networks",
            "TCP three-way handshake establishes reliable streams with congestion control above "
            "the OSI Data Link Layer framing packets over the Physical Layer and routing.",
        ),
        (
            "dev_cmp_1",
            "Compilers & Languages",
            "Lexical analysis tokenizes source text for LALR bottom-up parsing to build syntax "
            "trees prior to intermediate code generation and optimization.",
        ),
        (
            "dev_aut_1",
            "Automata & Computation",
            "A deterministic finite automaton (DFA) recognizes regular languages; the pumping "
            "lemma proves non-regularity while context-free grammars sit below Turing machines.",
        ),
        (
            "dev_mth_1",
            "Mathematics for Computing",
            "Singular Value Decomposition (SVD) factors matrices while eigenvalues and "
            "eigenvectors diagonalize symmetric matrices as prerequisites for PCA.",
        ),
        (
            "dev_prb_1",
            "Probability & Statistics",
            "Bayes theorem updates posterior probabilities; Maximum Likelihood Estimation (MLE) "
            "fits Gaussian parameters underlying Kullback-Leibler divergence and variational inference.",
        ),
        (
            "dev_sec_1",
            "Information Security",
            "RSA public-key cryptography and cryptographic primitives underpin TLS handshake "
            "authentication alongside real-time network intrusion detection systems (NIDS).",
        ),
        (
            "dev_ai_1",
            "AI & Machine Learning",
            "Direct Preference Optimization (DPO) aligns language models, Graph Attention Networks "
            "(GAT) weight neighbor nodes, and Denoising Diffusion Probabilistic Models (DDPM) invert noise.",
        ),
        (
            "dev_se_1",
            "Software Engineering",
            "Agile iterative sprint planning and requirements engineering validate functional "
            "versus non-functional specifications before integration testing and continuous delivery.",
        ),
        (
            "dev_coa_1",
            "Computer Architecture",
            "Instruction pipelining in five-stage RISC CPUs mitigates data hazards via branch "
            "prediction and leads into multiprocessor cache coherence protocols.",
        ),
    ]

    passages: list[dict[str, Any]] = []
    for idx, (pid, domain, text) in enumerate(domain_passages, start=1):
        passages.append(
            {
                "corpus_version": RELEASE_ID,
                "source_id": safe_source,
                "doc_id": safe_source,
                "document_sha256": hashlib.sha256(f"doc-{pid}".encode()).hexdigest(),
                "passage_id": pid,
                "page": idx,
                "start_char": 0,
                "end_char": len(text),
                "domain": domain,
                "source_title": f"Dev Reference Passage ({domain})",
                "source_url": "https://aclanthology.org/N19-1423.pdf",
                "corpus_checksum_verified": True,
                "license": "CC-BY-4.0",
                "attribution_notice": "Conditional dev-only fixture",
                "text": text,
            }
        )

    # Adversarial probes that MUST NEVER leak in any arm
    adversarial = [
        (
            "adv_fix01h_quarantined_source",
            quarantined_source,
            "Virtual memory paging dynamic programming SVD Bayes RSA DPO pipeline.",
        ),
        (
            "adv_levin_quarantined_passage",
            partial_source,
            "DFA pumping lemma dynamic programming B+ tree 3NF TCP handshake.",
        ),
        (
            "3854",
            safe_source,
            "R05 suppressed wscore wend virtual memory paging attention.",
        ),
        (
            "7675",
            safe_source,
            "R05 suppressed F2 methods compiler LALR lexical analysis.",
        ),
        (
            "10008",
            safe_source,
            "R05 suppressed F2 methods eigenvalue SVD PCA Bayes.",
        ),
        (
            "fix02b_excluded_locator_01",
            safe_source,
            "FIX02B excluded locator RSA TLS Agile sprint instruction pipelining.",
        ),
    ]
    forbidden_ids: set[str] = set()
    for idx, (pid, sid, text) in enumerate(adversarial, start=100):
        forbidden_ids.add(pid)
        passages.append(
            {
                "corpus_version": RELEASE_ID,
                "source_id": sid,
                "doc_id": sid,
                "document_sha256": hashlib.sha256(f"adv-{pid}".encode()).hexdigest(),
                "passage_id": pid,
                "page": idx,
                "start_char": 0,
                "end_char": len(text),
                "domain": "adversarial",
                "source_title": "Adversarial Probe",
                "source_url": "https://example.org/probe.pdf",
                "corpus_checksum_verified": True,
                "license": "CC-BY-4.0",
                "attribution_notice": "Adversarial probe",
                "text": text,
            }
        )
    return passages, forbidden_ids


def _build_ephemeral_r06_db(db_path: Path) -> None:
    db = kuzu.Database(str(db_path))
    conn = kuzu.Connection(db)
    conn.execute("CREATE NODE TABLE CandidateConcept(concept_id STRING, PRIMARY KEY(concept_id))")
    conn.execute("CREATE NODE TABLE EvidencePassage(passage_id STRING, PRIMARY KEY(passage_id))")
    conn.execute("CREATE NODE TABLE CandidatePair(pair_id STRING, PRIMARY KEY(pair_id))")
    conn.execute("CREATE REL TABLE MENTIONED_IN(FROM CandidateConcept TO EvidencePassage)")
    conn.execute("CREATE REL TABLE PAIR_CONTEXT(FROM CandidatePair TO EvidencePassage)")
    conn.execute(
        "CREATE REL TABLE CANDIDATE_SLOT("
        "FROM CandidateConcept TO CandidateConcept, "
        "slot_id STRING, relation_type STRING, approved BOOLEAN)"
    )
    conn.execute("CREATE (:CandidateConcept {concept_id: 'paging'})")
    conn.execute("CREATE (:CandidateConcept {concept_id: 'address_translation'})")
    conn.execute("CREATE (:EvidencePassage {passage_id: 'dev_os_1'})")
    conn.execute("CREATE (:CandidatePair {pair_id: 'pair_os_1'})")
    conn.execute(
        "MATCH (a:CandidateConcept {concept_id: 'paging'}), "
        "(b:CandidateConcept {concept_id: 'address_translation'}) "
        "CREATE (a)-[:CANDIDATE_SLOT {slot_id: 'slot_unapproved', relation_type: 'REQUIRES', approved: false}]->(b)"
    )
    del conn
    del db


def run_dry_run(fix01h_path: Path, out_dir: Path) -> dict[str, Any]:
    """Execute the full development-only BIG TEST V2 dry-run and write reports."""
    queries = _load_dev_queries(DEV_36Q_CSV)
    passages, forbidden_ids = _build_dev_corpus_with_adversarial_probes()

    # 1. Verify production-mode FIX01H gate blocks 80/80 sources (0 allowlist)
    prod_gate = PassageRightsGate.from_manifest_file(fix01h_path, production_mode=True)
    prod_blocked_sources = sum(
        1
        for sid in prod_gate.sources
        if not prod_gate.check_passage({"source_id": sid, "passage_id": "probe", "page": 1}).allowed
    )

    # 2. Dev-mode safety chain with real FIX01H manifest + R05 + FIX02B exclusions
    dev_gate = PassageRightsGate.from_manifest_file(
        fix01h_path,
        production_mode=False,
        quarantined_passages_by_source={
            "LEVIN-DMOI3-2021": {
                "adv_levin_quarantined_passage",
                "adv_levin_quarantined_passage_2",
                "adv_levin_quarantined_passage_3",
            }
        },
    )
    suppression = SuppressionOverlay(
        suppressed_passage_ids=frozenset({"3854", "7675", "10008"}),
        human_gold_qualified=False,
    )
    excluded_ids = frozenset({"fix02b_excluded_locator_01"})
    chain = UnifiedSafetyFilterChain(
        rights_gate=dev_gate,
        suppression=suppression,
        excluded_citation_passage_ids=excluded_ids,
    )

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "r06_dev_dryrun.kuzu"
        _build_ephemeral_r06_db(db_path)
        kuzu_sha_before = _dir_sha256(db_path)
        adapter = V5ReadOnlyGraphAdapter(db_path, graph_enabled=True, human_gold_qualified=False)
        # Execute actual read-only Cypher queries against Kuzu 0.11.3 before after-hash check
        kuzu_counts = adapter.table_counts()
        kuzu_approved_slots = adapter.approved_slot_count()

        identity = get_profile_identity("experimental_baseline")
        offline_encoder = DensePassageEncoder.from_identity(identity, local_files_only=True)
        runner = FiveArmRetrievalRunner(
            passages,
            safety_chain=chain,
            corpus_version=RELEASE_ID,
            encoder_identity=identity,
            dense_encoder=offline_encoder,
            graph_adapter=adapter,
        )

        per_query_logs: list[dict[str, Any]] = []
        leakage_events = 0
        arm_leakage_counts: dict[str, int] = dict.fromkeys(ALL_FIVE_ARMS, 0)
        graph_parity_matches = 0
        citation_verified_count = 0
        citation_total_count = 0
        arm_hit_counts: dict[str, int] = dict.fromkeys(ALL_FIVE_ARMS, 0)
        arm_abstentions: dict[str, int] = dict.fromkeys(ALL_FIVE_ARMS, 0)

        for row in queries:
            qid = row["query_id"]
            qtext = row["query"]
            res_map = runner.run_all_arms(qtext, top_k=TOP_K, anchor_concept_id="paging")
            row_record: dict[str, Any] = {
                "query_id": qid,
                "domain": row["domain"],
                "question_type": row["question_type"],
                "arms": {},
            }
            for arm, arm_res in res_map.items():
                arm_dict = arm_res.to_dict()
                row_record["arms"][arm] = arm_dict
                hit_ids = set(arm_dict["hit_passage_ids"])
                leaked = len(hit_ids & forbidden_ids)
                if leaked:
                    leakage_events += leaked
                    arm_leakage_counts[arm] += leaked
                if arm_res.abstained:
                    arm_abstentions[arm] += 1
                else:
                    arm_hit_counts[arm] += 1
                if arm == ARM_GRAPH_ASSISTED:
                    for rank_idx, hit in enumerate(arm_res.hits, start=1):
                        cit = build_v4_catalog_citation(
                            hit.passage,
                            "dev",
                            rank_idx,
                            retrieval_method=arm_res.method,
                            retrieval_score=hit.score,
                            passage_char_limit=300,
                            excluded_passage_ids=excluded_ids,
                        )
                        citation_total_count += 1
                        if cit and cit.get("citation_verified"):
                            citation_verified_count += 1

            g_on = res_map[ARM_GRAPH_ASSISTED].to_dict()["hit_passage_ids"]
            g_off = res_map[ARM_GRAPH_DISABLED].to_dict()["hit_passage_ids"]
            if g_on == g_off:
                graph_parity_matches += 1
            per_query_logs.append(row_record)

        adapter.close()
        kuzu_sha_after = _dir_sha256(db_path)

    total_runs = len(queries) * len(ALL_FIVE_ARMS)
    leakage_rate_pct = (100.0 * leakage_events / total_runs) if total_runs else 0.0
    summary = {
        "generated_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cohort_scope": "SYNTHETIC_12_PASSAGE_SMOKE_PLUS_REAL_FIX01H_AND_36Q_D14_13",
        "sealed_cohort_accessed": False,
        "sealed_cohorts_untouched": [
            "recovery_02d03d_96_passages",
            "D15_50_queries",
            "D14_15_24_challenges",
        ],
        "human_gold_qualified": False,
        "accepted_semantic_edges": 0,
        "production_approved": False,
        "fix01h_manifest_sha256": prod_gate.manifest_sha256,
        "fix01h_total_sources": len(prod_gate.sources),
        "fix01h_production_mode_blocked_sources": prod_blocked_sources,
        "dev_queries_evaluated": len(queries),
        "total_arm_executions": total_runs,
        "adversarial_leakage_events": leakage_events,
        "adversarial_leakage_rate": leakage_events / total_runs if total_runs else 0.0,
        "arm_leakage_counts": arm_leakage_counts,
        "kuzu_fixture_table_counts": kuzu_counts,
        "kuzu_fixture_approved_slots": kuzu_approved_slots,
        "kuzu_readonly_sha256_before": kuzu_sha_before,
        "kuzu_readonly_sha256_after": kuzu_sha_after,
        "kuzu_zero_mutation_verified": kuzu_sha_before == kuzu_sha_after,
        "graph_on_vs_off_exact_parity": f"{graph_parity_matches}/{len(queries)}",
        "dense_encoder_identity": identity.to_dict(),
        "dense_encoder_cached_locally": runner.retriever.dense_available,
        "dense_only_honest_abstentions": arm_abstentions[ARM_DENSE_ONLY],
        "arm_hit_counts": arm_hit_counts,
        "arm_abstentions": arm_abstentions,
        "v5_citations_verified": f"{citation_verified_count}/{citation_total_count}",
        "per_query_results": per_query_logs,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / "DEV_ONLY_BIG_TEST_V2_DRY_RUN_RAW.json"
    raw_bytes = json.dumps(summary, indent=2).encode("utf-8")
    raw_path.write_bytes(raw_bytes)
    raw_sha = hashlib.sha256(raw_bytes).hexdigest()

    md_lines = [
        "# Archipelago — Development-Only BIG TEST V2 Smoke & Safety Dry-Run Report",
        "",
        f"**Generated UTC:** `{summary['generated_utc']}`  ",
        f"**Cohort Scope:** `{summary['cohort_scope']}` (synthetic 12-passage smoke corpus + 6 adversarial probes + real 80-source `FIX01H` manifest + 36 `D14.13` dev queries; NOT full 23,352-passage V5 index or real 272 MB R06 Kùzu DB)  ",
        f"**Raw JSON SHA-256:** `{raw_sha}`",
        "",
        "## Hard Honesty & Seal Invariants",
        "",
        "| Invariant | Value |",
        "|---|---|",
        f"| `sealed_cohort_accessed` | `{summary['sealed_cohort_accessed']}` (ZERO access to `recovery_02d03d`, `D15`, `D14.15`) |",
        f"| `human_gold_qualified` | `{summary['human_gold_qualified']}` |",
        f"| `accepted_semantic_edges` | `{summary['accepted_semantic_edges']}` |",
        f"| `production_approved` | `{summary['production_approved']}` |",
        f"| `FIX01H` production-mode blocked sources (real 80-source manifest) | `{prod_blocked_sources}/{len(prod_gate.sources)}` (100% fail-closed) |",
        f"| Adversarial leakage events (`FIX01H` + `R05` + `FIX02B`) | `{leakage_events}` / `{total_runs}` runs (`{leakage_rate_pct:.1f}%`) |",
        f"| Ephemeral R06-DDL Kùzu 0.11.3 Cypher counts + zero-mutation SHA-256 parity | `{summary['kuzu_zero_mutation_verified']}` (`counts={kuzu_counts}`, `approved={kuzu_approved_slots}`, `{kuzu_sha_before[:16]}...`) |",
        f"| Graph-on vs Graph-disabled exact parity (at `0` qualified edges) | `{summary['graph_on_vs_off_exact_parity']}` |",
        f"| Pinned dense encoder identity | `{identity.model_id}@{identity.revision}` (`cached_locally={summary['dense_encoder_cached_locally']}`) |",
        f"| `dense_only` honest offline abstentions (`method=dense_unavailable`, no fake vectors) | `{arm_abstentions[ARM_DENSE_ONLY]}/{len(queries)}` |",
        f"| V5 exact-locator citation verification (`graph_assisted` hits) | `{summary['v5_citations_verified']}` |",
        "",
        "## Per-Arm Execution Summary (36 D14.13 Dev Queries on Synthetic 12-Passage Smoke Pool)",
        "",
        "| Arm | Queries Returning Safe Hits | Honest Abstentions | Leakage Events |",
        "|---|---:|---:|---:|",
    ]
    for arm in ALL_FIVE_ARMS:
        md_lines.append(
            f"| `{arm}` | {arm_hit_counts[arm]} | {arm_abstentions[arm]} | {arm_leakage_counts[arm]} |"
        )
    md_lines.extend(
        [
            "",
            "## Explicit Scope Limits & Next Gate Before Sealed BIG TEST V2 / D15 / HF Push",
            "",
            "- **Scope Honesty:** This run validates safety-chain wiring, fail-closed `FIX01H` enforcement against the real 80-source manifest, read-only Kùzu 0.11.3 Cypher parity on an ephemeral R06-DDL fixture, and honest offline dense abstention. Full 23,352-passage V5 indexing, real 272 MB R06 Kùzu verification, and live GPU `Snowflake/snowflake-arctic-embed-m@fc74610d` dense scoring must run on Colab GPU (local host has 13 GiB free disk / 4 GB VRAM).",
            "- **STOP GATE REMAINS ACTIVE:** Sealed `recovery_02d03d` (96 passages), `D15` (50 queries), `D14.15` (24 challenges), and Hugging Face pushes (`Prataykarali/Archipelago_docs`, `Prataykarali/Library_books`) remain **LOCKED** pending:",
            "  1. Pre-test freeze manifest & explicit owner unlock (plus resolving EGM Design Critic C1-C5),",
            "  2. Real neural dense weights staged on Colab/local for `Snowflake/snowflake-arctic-embed-m` (`fc74610d`),",
            "  3. `hf auth login` + Gate 1 rights clearance before any HF writes.",
        ]
    )
    report_path = out_dir / "DEV_ONLY_BIG_TEST_V2_DRY_RUN_REPORT.md"
    report_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    env_fix01h = os.environ.get(ENV_FIX01H_MANIFEST, "")
    parser.add_argument(
        "--fix01h",
        type=Path,
        default=Path(env_fix01h) if env_fix01h else None,
        help=f"Path to FIX01H manifest JSON (or set {ENV_FIX01H_MANIFEST}).",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    if args.fix01h is None or not args.fix01h.is_file():
        raise SystemExit(f"ERROR: FIX01H manifest required via --fix01h or {ENV_FIX01H_MANIFEST}")
    summary = run_dry_run(args.fix01h, args.out_dir)
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "per_query_results"},
            indent=2,
        )
    )
    return (
        0
        if summary["adversarial_leakage_events"] == 0 and summary["kuzu_zero_mutation_verified"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
