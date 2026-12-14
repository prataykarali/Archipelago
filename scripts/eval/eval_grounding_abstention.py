"""Offline grounding proxy and selective-QA (Risk-Coverage / AURC / ECE) evaluation."""

from __future__ import annotations

from collections.abc import Iterable


def compute_selective_qa_metrics(
    records: Iterable[dict[str, object]],
    *,
    n_bins: int = 5,
) -> dict[str, object]:
    """Compute Risk-Coverage curve, AURC, and ECE over selective-QA predictions.

    Each record requires:
      - ``confidence`` (float in ``[0.0, 1.0]``)
      - ``abstained`` (bool)
      - ``correct`` (bool — whether decision/answer matches expected outcome)
    """
    items = list(records)
    total = len(items)
    if total == 0:
        return {
            "total": 0,
            "coverage": 0.0,
            "selective_risk": 0.0,
            "aurc": 0.0,
            "ece": 0.0,
            "risk_coverage_curve": [],
        }

    answered = [r for r in items if not bool(r.get("abstained"))]
    coverage = len(answered) / total
    answered_errors = sum(1 for r in answered if not bool(r.get("correct")))
    selective_risk = (answered_errors / len(answered)) if answered else 0.0

    # Sort descending by confidence over ALL items to trace Risk-Coverage & AURC
    sorted_items = sorted(items, key=lambda r: float(r.get("confidence") or 0.0), reverse=True)
    curve: list[dict[str, float]] = []
    cum_errors = 0
    for idx, row in enumerate(sorted_items, start=1):
        if not bool(row.get("correct")):
            cum_errors += 1
        cov_i = idx / total
        risk_i = cum_errors / idx
        curve.append({"coverage": round(cov_i, 6), "risk": round(risk_i, 6)})

    # Trapezoidal integral of risk d(coverage) on [0, 1]
    aurc = 0.0
    prev_cov = 0.0
    for pt in curve:
        width = pt["coverage"] - prev_cov
        aurc += width * pt["risk"]
        prev_cov = pt["coverage"]

    # Expected Calibration Error (ECE) over equal-width bins in [0, 1]
    ece = 0.0
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        bin_rows = [
            r
            for r in items
            if (lo <= float(r.get("confidence") or 0.0) < hi)
            or (b == n_bins - 1 and float(r.get("confidence") or 0.0) == 1.0)
        ]
        if not bin_rows:
            continue
        avg_conf = sum(float(r.get("confidence") or 0.0) for r in bin_rows) / len(bin_rows)
        avg_acc = sum(1.0 for r in bin_rows if bool(r.get("correct"))) / len(bin_rows)
        ece += (len(bin_rows) / total) * abs(avg_acc - avg_conf)

    return {
        "total": total,
        "coverage": round(coverage, 6),
        "selective_risk": round(selective_risk, 6),
        "aurc": round(aurc, 6),
        "ece": round(ece, 6),
        "risk_coverage_curve": curve,
    }


def evaluate_grounding_batch(records: Iterable[dict[str, object]]) -> dict[str, object]:
    """Summarize lexical_entailment_proxy_v1 scores + selective-QA AURC/ECE."""
    rows = list(records)
    entail_scores = [float(r.get("lexical_entailment_score") or 0.0) for r in rows]
    selective = compute_selective_qa_metrics(rows)
    return {
        "entailment_method": "lexical_entailment_proxy_v1",
        "human_verified": False,
        "mean_lexical_entailment_proxy": round(sum(entail_scores) / (len(entail_scores) or 1), 6),
        **selective,
    }


__all__ = ["compute_selective_qa_metrics", "evaluate_grounding_batch"]
