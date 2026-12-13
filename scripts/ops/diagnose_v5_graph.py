#!/usr/bin/env python3
"""Read-only diagnostics of V5 Kuzu graph, cumulative_concepts.jsonl, and FIX07 quarantine (Phase C1/C3/C4).

Does NOT modify Kuzu or promote any edges.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
GRAPH_REPO = "Prataykarali/graphier"
GRAPH_REV = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v5-dir", type=Path, default=None)
    parser.add_argument(
        "--out-json",
        type=Path,
        default=REPO_ROOT / "docs/releases/v5/v5_graph_diagnostics.json",
    )
    args = parser.parse_args(argv)

    from huggingface_hub import get_token, hf_hub_download
    import kuzu

    tok = get_token()
    cc_path = Path(
        hf_hub_download(
            "Prataykarali/graphier",
            "sigir2027_verified_v5/graph/cumulative_concepts.jsonl",
            repo_type="dataset",
            revision="3aa89d8875c9ad673ee86c39b76fb15b57399efe",
            token=tok,
        )
    )

    # 1. Inspect JSONL concept rows
    jsonl_rows = 0
    jsonl_by_status = Counter()
    jsonl_by_domain = Counter()
    jsonl_mention_nonzero = 0
    jsonl_passage_nonzero = 0
    jsonl_verified_true = 0
    jsonl_id_prefixes = Counter()
    jsonl_names_raw: set[str] = set()
    jsonl_names_lower: set[str] = set()
    jsonl_name_domains: dict[str, set[str]] = {}

    with cc_path.open(encoding="utf-8") as f:
        for line in f:
            jsonl_rows += 1
            obj = json.loads(line)
            cid = str(obj.get("concept_id") or "")
            jsonl_id_prefixes[cid.split("-", 1)[0] if "-" in cid else cid[:4]] += 1
            jsonl_by_status[str(obj.get("status") or "NULL")] += 1
            dom = str(obj.get("domain") or "NULL")
            jsonl_by_domain[dom] += 1
            if int(obj.get("mention_count") or 0) > 0:
                jsonl_mention_nonzero += 1
            if int(obj.get("passage_count") or 0) > 0:
                jsonl_passage_nonzero += 1
            if obj.get("canonicalization_verified") is True:
                jsonl_verified_true += 1
            name = str(obj.get("name") or "")
            jsonl_names_raw.add(name)
            low = name.strip().lower()
            jsonl_names_lower.add(low)
            jsonl_name_domains.setdefault(low, set()).add(dom)

    multi_domain_names = sum(1 for doms in jsonl_name_domains.values() if len(doms) > 1)

    # 2. Query Kuzu (strictly read-only, fetched from pinned HF when --v5-dir is omitted)
    kuzu_path = (
        args.v5_dir / "private_structural_candidate_graph_05b00dabb29621f2.kuzu"
        if args.v5_dir
        else Path(
            hf_hub_download(
                GRAPH_REPO,
                "sigir2027_verified_v5/graph/private_structural_candidate_graph_05b00dabb29621f2.kuzu",
                repo_type="dataset",
                revision=GRAPH_REV,
                token=tok,
            )
        )
    )
    db = kuzu.Database(str(kuzu_path), read_only=True)
    conn = kuzu.Connection(db)

    kuzu_concepts = 0
    kuzu_status = Counter()
    kuzu_prod = Counter()
    kuzu_domains = Counter()
    kuzu_names_raw: set[str] = set()
    kuzu_names_lower: set[str] = set()
    res = conn.execute(
        "MATCH (c:CandidateConcept) RETURN c.name, c.domain, c.status, c.production_authorized;"
    )
    while res.has_next():
        name, dom, status, prod = res.get_next()
        kuzu_concepts += 1
        kuzu_status[str(status)] += 1
        kuzu_prod[str(prod)] += 1
        kuzu_domains[str(dom)] += 1
        s = str(name or "")
        kuzu_names_raw.add(s)
        kuzu_names_lower.add(s.strip().lower())

    mentioned_concepts = conn.execute(
        "MATCH (c:CandidateConcept)-[m:MENTIONED_IN]->() RETURN count(DISTINCT c.concept_id);"
    ).get_next()[0]
    evidence_passages_cnt = conn.execute(
        "MATCH (e:EvidencePassage) RETURN count(e), count(DISTINCT e.source_id);"
    ).get_next()

    pair_status = Counter()
    pair_expand = Counter()
    pair_cnt = 0
    rp = conn.execute("MATCH (p:CandidatePair) RETURN p.status, p.graph_expansion_allowed;")
    while rp.has_next():
        st, exp = rp.get_next()
        pair_cnt += 1
        pair_status[str(st)] += 1
        pair_expand[str(exp)] += 1

    slot_rel_types = Counter()
    slot_status = Counter()
    slot_sem_ver = Counter()
    slot_prom_app = Counter()
    slot_cnt = 0
    rs = conn.execute(
        "MATCH ()-[s:CANDIDATE_SLOT]->() RETURN s.relation_type, s.status, s.semantic_verified, s.graph_promotion_approved;"
    )
    while rs.has_next():
        rt, st, sv, pa = rs.get_next()
        slot_cnt += 1
        slot_rel_types[str(rt)] += 1
        slot_status[str(st)] += 1
        slot_sem_ver[str(sv)] += 1
        slot_prom_app[str(pa)] += 1

    pc_cnt = 0
    pc_sem = Counter()
    pc_prod = Counter()
    rpc = conn.execute(
        "MATCH ()-[r:PAIR_CONTEXT]->() RETURN r.semantic_support_verified, r.production_authorized;"
    )
    while rpc.has_next():
        sv, pa = rpc.get_next()
        pc_cnt += 1
        pc_sem[str(sv)] += 1
        pc_prod[str(pa)] += 1

    # 3. Inspect FIX07 semantic quarantine ledger & recovery_05
    fix07_path = (
        args.v5_dir / "fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json"
        if args.v5_dir
        else Path(
            hf_hub_download(
                GRAPH_REPO,
                "sigir2027_verified_v5/manifests/fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json",
                repo_type="dataset",
                revision=GRAPH_REV,
                token=tok,
            )
        )
    )
    fix07 = json.loads(fix07_path.read_text(encoding="utf-8"))
    slots = fix07.get("slots") or []
    f7_lanes = Counter(str(s.get("queue_lane")) for s in slots)
    f7_rel = Counter(str(s.get("relation_type")) for s in slots)
    f7_status = Counter(str(s.get("semantic_status")) for s in slots)
    f7_accepted = Counter(str(s.get("accepted")) for s in slots)
    f7_prod = Counter(str(s.get("production_eligible")) for s in slots)
    f7_nli = [
        float(s["raw_nli_max_entailment"])
        for s in slots
        if s.get("raw_nli_max_entailment") is not None
    ]
    f7_cpl = [
        float(s["raw_cpl_requires_probability"])
        for s in slots
        if s.get("raw_cpl_requires_probability") is not None
    ]

    rec05_path = (
        args.v5_dir / "recovery_05_historical_semantic_score_quarantine_77c17356a9f8f8bc.json"
        if args.v5_dir
        else Path(
            "/home/pratay-karali/archipelago_v5_runtime_stage/recovery_05_historical_semantic_score_quarantine_77c17356a9f8f8bc.json"
        )
    )
    if not rec05_path.is_file():
        try:
            rec05_path = Path(
                hf_hub_download(
                    GRAPH_REPO,
                    "sigir2027_verified_v5/manifests/recovery_05_historical_semantic_score_quarantine_77c17356a9f8f8bc.json",
                    repo_type="dataset",
                    revision=GRAPH_REV,
                    token=tok,
                )
            )
        except Exception:
            rec05_path = Path("/nonexistent")
    rec05_meta: dict[str, Any] = {}
    if rec05_path.is_file():
        rec05 = json.loads(rec05_path.read_text(encoding="utf-8"))
        if isinstance(rec05, dict):
            rec05_meta = {
                k: (len(v) if isinstance(v, list) else v)
                for k, v in rec05.items()
                if not isinstance(v, dict)
            }

    out = {
        "concept_reconciliation": {
            "kuzu_total_nodes": kuzu_concepts,
            "kuzu_distinct_raw_names": len(kuzu_names_raw),
            "kuzu_distinct_lower_names": len(kuzu_names_lower),
            "kuzu_concepts_with_mentioned_in_edge": mentioned_concepts,
            "kuzu_status_counts": dict(kuzu_status),
            "kuzu_production_authorized": dict(kuzu_prod),
            "kuzu_domains": dict(kuzu_domains),
            "jsonl_total_rows": jsonl_rows,
            "jsonl_distinct_raw_names": len(jsonl_names_raw),
            "jsonl_distinct_lower_names": len(jsonl_names_lower),
            "jsonl_id_prefixes": dict(jsonl_id_prefixes),
            "jsonl_status_counts": dict(jsonl_by_status),
            "jsonl_mention_nonzero": jsonl_mention_nonzero,
            "jsonl_zero_mention": jsonl_rows - jsonl_mention_nonzero,
            "jsonl_passage_nonzero": jsonl_passage_nonzero,
            "jsonl_canonicalization_verified_true": jsonl_verified_true,
            "jsonl_multi_domain_lower_names": multi_domain_names,
            "jsonl_domains": dict(jsonl_by_domain),
            "lower_name_overlap": {
                "shared": len(kuzu_names_lower & jsonl_names_lower),
                "kuzu_only": len(kuzu_names_lower - jsonl_names_lower),
                "jsonl_only": len(jsonl_names_lower - kuzu_names_lower),
            },
        },
        "relationship_diagnostics": {
            "evidence_passage_nodes": evidence_passages_cnt[0],
            "evidence_passage_distinct_sources": evidence_passages_cnt[1],
            "kuzu_candidate_pairs": pair_cnt,
            "kuzu_pair_status": dict(pair_status),
            "kuzu_pair_expansion_allowed": dict(pair_expand),
            "kuzu_candidate_slot_rels": slot_cnt,
            "kuzu_slot_relation_types": dict(slot_rel_types),
            "kuzu_slot_status": dict(slot_status),
            "kuzu_slot_semantic_verified": dict(slot_sem_ver),
            "kuzu_slot_graph_promotion_approved": dict(slot_prom_app),
            "kuzu_pair_context_rels": pc_cnt,
            "kuzu_pair_context_semantic_verified": dict(pc_sem),
            "kuzu_pair_context_production_authorized": dict(pc_prod),
            "fix07_policy": fix07.get("policy"),
            "fix07_slot_count": len(slots),
            "fix07_lanes": dict(f7_lanes),
            "fix07_relation_types": dict(f7_rel),
            "fix07_semantic_status": dict(f7_status),
            "fix07_accepted": dict(f7_accepted),
            "fix07_production_eligible": dict(f7_prod),
            "fix07_nli_stats": {
                "count": len(f7_nli),
                "min": min(f7_nli) if f7_nli else None,
                "max": max(f7_nli) if f7_nli else None,
                "ge_0_8": sum(1 for x in f7_nli if x >= 0.8),
            },
            "fix07_cpl_stats": {
                "count": len(f7_cpl),
                "min": min(f7_cpl) if f7_cpl else None,
                "max": max(f7_cpl) if f7_cpl else None,
                "ge_0_5": sum(1 for x in f7_cpl if x >= 0.5),
            },
            "recovery_05_summary": rec05_meta,
        },
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("Wrote", args.out_json)
    print("Overlap:", out["concept_reconciliation"]["lower_name_overlap"])
    print(
        "FIX07:",
        out["relationship_diagnostics"]["fix07_accepted"],
        out["relationship_diagnostics"]["fix07_lanes"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
