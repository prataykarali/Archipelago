"""Phase 4 handover validator and Track A / Track B agreement & evaluation runner.

Supports three deterministic commands:
- validate-handover: schema, blinding, split-disjointness, and zero-leakage checks
- score-track-a: raw agreement, Cohen's kappa, Krippendorff's alpha, Gwet's AC1, pos-F1
- score-track-b: mode macro-F1, per-mode P/R, abstention P/R, Wilson 95% CIs
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import re
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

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

FORBIDDEN_BLIND_COLS = (
    "raw_nli_max_entailment",
    "raw_cpl_requires_probability",
    "queue_lane",
    "research_route",
    "witness_rank",
    "accepted",
)
TRACK_A_BLANK_COLS = (
    "step1_passage_only_entailment",
    "step2_domain_validity",
    "human_label",
    "supporting_span",
    "direction_judgement",
    "justification",
    "confidence",
    "reviewer_id",
    "annotation_timestamp_utc",
)
TRACK_B_BLANK_COLS = (
    "query_intent",
    "expected_response_mode_1_to_12",
    "expected_answer_components",
    "required_evidence",
    "gold_passage_ids",
    "source_and_page_provenance",
    "expected_answerability",
    "expected_abstention_state",
    "expected_relation_direction",
    "ambiguity_or_conflict_conditions",
    "known_limitations",
    "reviewer_id",
    "annotation_timestamp_utc",
)


def file_sha256(path: Path) -> str:
    """Compute SHA-256 digest of path."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for ch in iter(lambda: fh.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Compute Wilson score 95% confidence interval for binomial proportion k/n."""
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) / n) + (z * z) / (4.0 * n * n))
    return (max(0.0, round(center - half, 4)), min(1.0, round(center + half, 4)))


def cohens_kappa(y1: list[str], y2: list[str]) -> float:
    """Compute unweighted Cohen's kappa between two aligned categorical label lists."""
    if not y1 or len(y1) != len(y2):
        return 0.0
    n = len(y1)
    po = sum(1 for a, b in zip(y1, y2, strict=True) if a == b) / n
    c1 = collections.Counter(y1)
    c2 = collections.Counter(y2)
    cats = set(c1) | set(c2)
    pe = sum((c1[c] / n) * (c2[c] / n) for c in cats)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def gwets_ac1(y1: list[str], y2: list[str]) -> float:
    """Compute Gwet's AC1 (prevalence-robust two-rater nominal agreement)."""
    if not y1 or len(y1) != len(y2):
        return 0.0
    n = len(y1)
    cats = sorted(set(y1) | set(y2))
    q = len(cats)
    if q <= 1:
        return 1.0
    po = sum(1 for a, b in zip(y1, y2, strict=True) if a == b) / n
    pi_k = {c: (sum(1 for a in y1 if a == c) + sum(1 for b in y2 if b == c)) / (2.0 * n) for c in cats}
    pe = sum(pi_k[c] * (1.0 - pi_k[c]) for c in cats) / (q - 1)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def krippendorffs_alpha_nominal(y1: list[str], y2: list[str]) -> float:
    """Compute Krippendorff's alpha for two nominal raters across complete item pairs."""
    if not y1 or len(y1) != len(y2):
        return 0.0
    n = len(y1)
    disagreements = sum(1 for a, b in zip(y1, y2, strict=True) if a != b)
    # Two judgments per unit -> D_o = (disagreements / n) * ... wait standard nominal pair formula:
    # Each item has m=2 ratings; total tokens = 2n; sum of pair disagreements / n equals D_o
    d_o = disagreements / n
    freq = collections.Counter(y1) + collections.Counter(y2)
    total = 2 * n
    expected_match = sum(v * (v - 1) for v in freq.values()) / (total * (total - 1)) if total > 1 else 1.0
    d_e = 1.0 - expected_match
    if d_e == 0.0:
        return 1.0 if d_o == 0.0 else 0.0
    return round(1.0 - (d_o / d_e), 4)


def binary_f1_positive(y1: list[str], y2: list[str], pos_label: str = "ENTAILED_STATED_DIRECTION") -> float:
    """Compute symmetric positive-class F1 / Dice agreement between two raters."""
    tp = sum(1 for a, b in zip(y1, y2, strict=True) if a == pos_label and b == pos_label)
    p1 = sum(1 for a in y1 if a == pos_label)
    p2 = sum(1 for b in y2 if b == pos_label)
    return round((2.0 * tp) / (p1 + p2), 4) if (p1 + p2) > 0 else 0.0


def score_track_a_rows(
    rows_a: list[dict[str, str]],
    rows_b: list[dict[str, str]],
    pos_label: str = "ENTAILED_STATED_DIRECTION",
) -> dict[str, Any]:
    """Compute Track A pre-adjudication IAA metrics with pair-clustered bootstrap 95% CIs."""
    map_a = {r["blind_item_id"]: r for r in rows_a}
    map_b = {r["blind_item_id"]: r for r in rows_b}
    shared = sorted(set(map_a) & set(map_b))
    if not shared:
        return {"error": "no_overlapping_items", "n_items": 0}

    y1 = [map_a[k]["human_label"].strip() for k in shared]
    y2 = [map_b[k]["human_label"].strip() for k in shared]
    d1 = [map_a[k].get("direction_judgement", "").strip() for k in shared]
    d2 = [map_b[k].get("direction_judgement", "").strip() for k in shared]
    raw_agree = round(sum(1 for a, b in zip(y1, y2, strict=True) if a == b) / len(shared), 4)
    dir_agree = round(sum(1 for a, b in zip(d1, d2, strict=True) if a == b) / len(shared), 4)

    by_rel: dict[str, list[int]] = collections.defaultdict(list)
    by_cluster: dict[str, list[int]] = collections.defaultdict(list)
    for idx, k in enumerate(shared):
        by_rel[map_a[k].get("candidate_relation", "UNKNOWN")].append(idx)
        by_cluster[map_a[k].get("pair_cluster_id", k)].append(idx)

    per_rel = {}
    for rel, idxs in sorted(by_rel.items()):
        r1 = [y1[i] for i in idxs]
        r2 = [y2[i] for i in idxs]
        per_rel[rel] = {
            "n": len(idxs),
            "raw_agreement": round(sum(1 for a, b in zip(r1, r2, strict=True) if a == b) / len(idxs), 4),
            "cohens_kappa": cohens_kappa(r1, r2),
            "krippendorffs_alpha": krippendorffs_alpha_nominal(r1, r2),
            "gwets_ac1": gwets_ac1(r1, r2),
            "positive_f1": binary_f1_positive(r1, r2, pos_label),
        }

    # Pair-clustered bootstrap 95% CI on Gwet's AC1 & raw agreement
    clusters = sorted(by_cluster)
    rng = random.Random(20270410)
    ac1_boot: list[float] = []
    if len(clusters) > 1:
        for _ in range(300):
            drawn = [rng.choice(clusters) for _ in clusters]
            b1 = [y1[i] for c in drawn for i in by_cluster[c]]
            b2 = [y2[i] for c in drawn for i in by_cluster[c]]
            ac1_boot.append(gwets_ac1(b1, b2))
        ac1_boot.sort()
        ci_ac1 = (ac1_boot[int(0.025 * len(ac1_boot))], ac1_boot[int(0.975 * len(ac1_boot))])
    else:
        ci_ac1 = (gwets_ac1(y1, y2), gwets_ac1(y1, y2))

    return {
        "n_items": len(shared),
        "n_pair_clusters": len(clusters),
        "raw_agreement": raw_agree,
        "directional_agreement": dir_agree,
        "cohens_kappa": cohens_kappa(y1, y2),
        "krippendorffs_alpha": krippendorffs_alpha_nominal(y1, y2),
        "gwets_ac1": gwets_ac1(y1, y2),
        "gwets_ac1_pair_clustered_ci95": ci_ac1,
        "positive_f1": binary_f1_positive(y1, y2, pos_label),
        "disagreement_count": sum(1 for a, b in zip(y1, y2, strict=True) if a != b),
        "per_relation": per_rel,
    }


def score_track_b_runs(
    gold_modes: dict[str, str],
    pred_modes: dict[str, str],
    abstain_label: str = "11",
) -> dict[str, Any]:
    """Compute decoupled mode macro-F1, per-mode P/R, and abstention P/R with Wilson CIs."""
    shared = sorted(set(gold_modes) & set(pred_modes))
    if not shared:
        return {"error": "no_overlapping_queries", "n_queries": 0}
    labels = sorted({gold_modes[k] for k in shared} | {pred_modes[k] for k in shared})
    per_mode = {}
    f1s = []
    exact = sum(1 for k in shared if gold_modes[k] == pred_modes[k])
    for lbl in labels:
        tp = sum(1 for k in shared if gold_modes[k] == lbl and pred_modes[k] == lbl)
        fp = sum(1 for k in shared if gold_modes[k] != lbl and pred_modes[k] == lbl)
        fn = sum(1 for k in shared if gold_modes[k] == lbl and pred_modes[k] != lbl)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
        per_mode[lbl] = {
            "support": tp + fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }
    return {
        "n_queries": len(shared),
        "exact_mode_matches": exact,
        "exact_mode_accuracy": round(exact / len(shared), 4),
        "exact_mode_accuracy_wilson95": wilson_ci(exact, len(shared)),
        "mode_macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
        "abstention_metrics": per_mode.get(abstain_label, {"support": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0}),
        "per_mode": per_mode,
    }


def validate_handover() -> tuple[bool, dict[str, Any]]:
    """Validate hashes, blinding, split disjointness, blank templates, and 50Q non-leakage."""
    errors: list[str] = []

    # 1. Verify all 9 frozen SHA-256 digests
    for rel, expected in FROZEN_SHA256.items():
        p = REPO_ROOT / rel
        if not p.exists() or file_sha256(p) != expected:
            errors.append(f"frozen_hash_mismatch:{rel}")

    # 2. Validate Track A blinded CSV (864 rows, blank annotations, zero score columns)
    graph_path = REPO_ROOT / "HUMAN_TESTING_GRAPH_SET.csv"
    with graph_path.open("r", encoding="utf-8") as fh:
        g_reader = csv.DictReader(fh)
        g_cols = list(g_reader.fieldnames or [])
        g_rows = list(g_reader)
    for bad in FORBIDDEN_BLIND_COLS:
        if bad in g_cols:
            errors.append(f"track_a_blinding_leak_col:{bad}")
    if len(g_rows) != 864:
        errors.append(f"track_a_unexpected_row_count:{len(g_rows)}")
    for c in TRACK_A_BLANK_COLS:
        non_empty = sum(1 for r in g_rows if str(r.get(c, "")).strip())
        if non_empty:
            errors.append(f"track_a_nonblank_human_col:{c}={non_empty}")

    # 3. Validate Track B blinded CSV (92 rows, blank annotations, ZERO Protected 50Q text)
    q50_obj = json.loads((REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json").read_text(encoding="utf-8"))
    q50_list = q50_obj.get("queries", q50_obj) if isinstance(q50_obj, dict) else q50_obj
    q50_norms = {re.sub(r"\s+", " ", str(q.get("query") or q.get("question") or "").strip().lower()) for q in q50_list}

    q_path = REPO_ROOT / "HUMAN_TESTING_QUERY_SET.csv"
    with q_path.open("r", encoding="utf-8") as fh:
        q_rows = list(csv.DictReader(fh))
    if len(q_rows) != 92:
        errors.append(f"track_b_unexpected_row_count:{len(q_rows)}")
    for c in TRACK_B_BLANK_COLS:
        non_empty = sum(1 for r in q_rows if str(r.get(c, "")).strip())
        if non_empty:
            errors.append(f"track_b_nonblank_human_col:{c}={non_empty}")
    for r in q_rows:
        norm = re.sub(r"\s+", " ", str(r.get("query_text", "")).strip().lower())
        if norm in q50_norms:
            errors.append(f"track_b_50q_leak:{r['blind_query_id']}")

    # Check UI suggestions file has zero Protected 50Q verbatim text
    sugg_js = REPO_ROOT / "host_inference/ui/js/22-welcome-suggestions.js"
    sugg_txt = re.sub(r"\s+", " ", sugg_js.read_text(encoding="utf-8").lower())
    for q in q50_norms:
        if q and q in sugg_txt:
            errors.append("ui_22_welcome_suggestions_50q_verbatim_leak")
            break

    # 4. Validate Track A split disjointness inside blinding manifest
    bman = json.loads((REPO_ROOT / "HUMAN_TESTING_BLINDING_MANIFEST.json").read_text(encoding="utf-8"))
    bmap = bman["track_a_blind_map"]
    cal_pairs = {v["pair_id"] for v in bmap.values() if v["split"] == "calibration_split"}
    hold_pairs = {v["pair_id"] for v in bmap.values() if v["split"] == "held_out_validation_split"}
    cal_pids = {v["witness_passage_id"] for v in bmap.values() if v["split"] == "calibration_split"}
    hold_pids = {v["witness_passage_id"] for v in bmap.values() if v["split"] == "held_out_validation_split"}
    if cal_pairs & hold_pairs:
        errors.append("track_a_pair_split_overlap")
    if cal_pids & hold_pids:
        errors.append("track_a_passage_split_overlap")

    report = {
        "valid": len(errors) == 0,
        "errors": errors,
        "frozen_hashes_checked": len(FROZEN_SHA256),
        "track_a_items": len(g_rows),
        "track_a_cal_pairs": len(cal_pairs),
        "track_a_hold_pairs": len(hold_pairs),
        "track_b_items": len(q_rows),
    }
    return len(errors) == 0, report


def main() -> int:
    """Parse CLI commands for handover validation and Track A/B scoring."""
    parser = argparse.ArgumentParser(description="Phase 4 handover validator & metrics CLI.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate-handover", help="Validate handover templates, blinding, and hashes.")
    pa = sub.add_parser("score-track-a", help="Score completed Track A reviewer sheets.")
    pa.add_argument("--rev-a", required=True)
    pa.add_argument("--rev-b", required=True)
    pb = sub.add_parser("score-track-b", help="Score Track B mode predictions against human gold.")
    pb.add_argument("--gold", required=True)
    pb.add_argument("--pred", required=True)
    args = parser.parse_args()

    if args.cmd == "validate-handover":
        ok, rep = validate_handover()
        print(json.dumps(rep, indent=2))
        return 0 if ok else 1
    if args.cmd == "score-track-a":
        with Path(args.rev_a).open("r", encoding="utf-8") as fa, Path(args.rev_b).open("r", encoding="utf-8") as fb:
            ra = list(csv.DictReader(fa))
            rb = list(csv.DictReader(fb))
        print(json.dumps(score_track_a_rows(ra, rb), indent=2))
        return 0
    if args.cmd == "score-track-b":
        with Path(args.gold).open("r", encoding="utf-8") as fg, Path(args.pred).open("r", encoding="utf-8") as fp:
            g = {r["blind_query_id"]: r["expected_response_mode_1_to_12"].strip() for r in csv.DictReader(fg)}
            p = {r["blind_query_id"]: r["predicted_mode"].strip() for r in csv.DictReader(fp)}
        print(json.dumps(score_track_b_runs(g, p), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
