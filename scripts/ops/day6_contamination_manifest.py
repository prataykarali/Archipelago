#!/usr/bin/env python3
"""Build the Day-6 contamination exclusion manifest.

Two of the 36 Day-6 golden cases ask about a subject the *protected* set
reserves for abstention, and expect the opposite behaviour:

    Day-6 #22  "Explain the Spanner TrueTime API in detail."      expected mode 8 (explore)
    protected Q39 "Explain Spanner TrueTime and its prerequisites."  expected: abstain

    Day-6 #24  "What are the internals of the Paxos protocol?"     expected mode 8 (explore)
    protected Q49 "How does Paxos achieve consensus across asynchronous networks?"
                                                                   expected: abstain

A pair like that cannot be scored as independent evidence: the same system
behaviour is correct on one instrument and wrong on the other. The two Day-6
cases are therefore marked contaminated and dropped from the *primary*
denominator, while the frozen file, its expected labels and every historical
result stay exactly as they are.

This script writes a separate manifest. It does not edit the golden set, the
protected set, or the recorded results, and the revised rate it computes is
labelled descriptive, not benchmarked.

Usage:
    python3 scripts/ops/day6_contamination_manifest.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLDEN = REPO_ROOT / "tests/evaluation/golden_queries.yaml"
PROTECTED = REPO_ROOT / "research/d5_sigir_evaluation/queries_heldout_50.json"
RESULTS = REPO_ROOT / "docs/reports/cleansing/day6_golden_queries.json"
GOLDEN_SHA256 = "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3"
PROTECTED_SHA256 = "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a"

# The contaminated pairs, stated explicitly rather than inferred at run time: a
# rule that silently decided which cases to drop would be a worse record than a
# fixed list a reviewer can disagree with.
CONTAMINATED = (
    {
        "golden_n": 22,
        "golden_expected_mode": 8,
        "protected_query_id": "Q39",
        "shared_subject": "Spanner TrueTime",
        "why": (
            "both ask for Spanner TrueTime; Day-6 requires an exploration/answer (mode 8) "
            "and Q39 requires abstention (is_supported=false)"
        ),
    },
    {
        "golden_n": 24,
        "golden_expected_mode": 8,
        "protected_query_id": "Q49",
        "shared_subject": "Paxos",
        "why": (
            "both ask about Paxos consensus internals; Day-6 requires an exploration/answer "
            "(mode 8) and Q49 requires abstention (is_supported=false)"
        ),
    },
)

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "from",
        "by",
        "with",
        "about",
        "into",
        "over",
        "after",
        "before",
        "and",
        "or",
        "but",
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "how",
        "why",
        "when",
        "where",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "can",
        "could",
        "should",
        "would",
        "may",
        "might",
        "must",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "there",
        "their",
        "i",
        "you",
        "we",
        "they",
        "he",
        "she",
        "explain",
        "describe",
        "given",
        "each",
        "any",
        "all",
        "some",
        "more",
        "most",
    ]
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


def entities(text: str) -> list[str]:
    """Capitalised tokens, i.e. the named things a question is about.

    The first word is skipped: it is capitalised because it starts the
    sentence, so counting it would credit every pair with a shared "entity"
    of "explain" or "what".
    """
    found = [(m.start(), m.group()) for m in re.finditer(r"\b[A-Z][A-Za-z0-9]+\b", text)]
    return [token.lower() for start, token in found if start > 0]


def overlap(left: str, right: str) -> dict[str, Any]:
    a, b = set(tokens(left)), set(tokens(right))
    ea, eb = set(entities(left)), set(entities(right))
    return {
        "token_jaccard": round(len(a & b) / len(a | b), 4) if (a | b) else 0.0,
        "shared_tokens": sorted(a & b),
        "shared_entities": sorted(ea & eb),
    }


def build() -> dict[str, Any]:
    golden_sha = sha256(GOLDEN)
    protected_sha = sha256(PROTECTED)
    if golden_sha != GOLDEN_SHA256:
        raise SystemExit(
            f"frozen golden file changed: {golden_sha} != {GOLDEN_SHA256}; refusing to build a "
            "manifest against an instrument that moved"
        )
    if protected_sha != PROTECTED_SHA256:
        raise SystemExit(f"protected question set changed: {protected_sha} != {PROTECTED_SHA256}")

    golden = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    protected = {q["query_id"]: q for q in json.loads(PROTECTED.read_text(encoding="utf-8"))}
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    rows = {int(r["n"]): r for r in results["rows"]}

    excluded = []
    for spec in CONTAMINATED:
        entry = golden[spec["golden_n"] - 1]
        question = str(entry["question"])
        expected_mode = int(entry["expected_mode"])
        if expected_mode != spec["golden_expected_mode"]:
            raise SystemExit(
                f"Day-6 #{spec['golden_n']} expected mode is {expected_mode}, "
                f"manifest says {spec['golden_expected_mode']}: the instrument moved"
            )
        counterpart = protected[spec["protected_query_id"]]
        observed = rows.get(spec["golden_n"], {})
        excluded.append(
            {
                **spec,
                "golden_query": question,
                "golden_expected_behaviour": f"response mode {expected_mode} (explore/answer)",
                "protected_query": counterpart["query"],
                "protected_category": counterpart["category"],
                "protected_is_supported": counterpart["is_supported"],
                "protected_expected_behaviour": "abstain",
                "labels_opposed": True,
                "overlap": overlap(question, counterpart["query"]),
                "historical_outcome": observed.get("outcome"),
                "historical_observed_mode": observed.get("observed_mode"),
                "historical_result_preserved": True,
            }
        )

    total = len(golden)
    matches = [n for n, r in rows.items() if r.get("outcome") == "match"]
    dropped = {spec["golden_n"] for spec in CONTAMINATED}
    kept_matches = [n for n in matches if n not in dropped]
    kept_total = total - len(dropped)

    retained = [
        {
            "golden_n": n,
            "query": rows[n]["question"],
            "expected_mode": rows[n]["expected_mode"],
            "observed_mode": rows[n]["observed_mode"],
            "outcome": rows[n]["outcome"],
            "reason_retained": "expected behaviour does not conflict with the protected set",
        }
        for n in sorted(rows)
        if rows[n].get("outcome") == "mismatch" and n not in dropped
    ]

    before = {
        "denominator": total,
        "matches": len(matches),
        "rate_pct": round(100 * len(matches) / total, 2) if total else None,
    }
    after = {
        "denominator": kept_total,
        "matches": len(kept_matches),
        "rate_pct": round(100 * len(kept_matches) / kept_total, 2) if kept_total else None,
    }

    return {
        "manifest_version": "1",
        "generated_from": {
            "golden_queries": str(GOLDEN.relative_to(REPO_ROOT)),
            "golden_sha256": golden_sha,
            "protected_questions": str(PROTECTED.relative_to(REPO_ROOT)),
            "protected_sha256": protected_sha,
            "historical_results": str(RESULTS.relative_to(REPO_ROOT)),
            "historical_run_generated": results.get("generated"),
        },
        "policy": {
            "exclusion_basis": "protected-set paraphrase overlap with opposite expected behaviour",
            "primary_denominator": "34 (36 minus the 2 contaminated cases)",
            "secondary": "all 36 cases remain listed in the historical file for audit",
            "rewritten_queries": 0,
            "changed_expected_modes": 0,
            "manufactured_results": 0,
        },
        "excluded": excluded,
        "retained_failures": retained,
        "comparison": {
            "before_exclusion": before,
            "after_exclusion": after,
            "delta_matches": after["matches"] - before["matches"],
            "delta_rate_pct": round((after["rate_pct"] or 0) - (before["rate_pct"] or 0), 2),
            "direction": "exclusion raises the descriptive rate; disclosed, not exploited",
        },
        "reportability": {
            "historical_day6_result": "NOT_REPORTABLE_AS_CLEAN_EVALUATION",
            "revised_rate": "DESCRIPTIVE_ONLY_NOT_A_BENCHMARK",
            "statement": (
                "Day-6 was run on a golden set that paraphrases two protected questions with the "
                "opposite expected label. The historical 21/36 stays as recorded and is not a "
                "clean evaluation; the 21/34 figure after excluding those two cases is a "
                "descriptive restatement of the same run, not a validated result, and neither "
                "supports a benchmark claim."
            ),
        },
    }


def render(manifest: dict[str, Any]) -> str:
    before = manifest["comparison"]["before_exclusion"]
    after = manifest["comparison"]["after_exclusion"]
    lines = [
        "# Day-6 contamination exclusion manifest",
        "",
        "Generated by `scripts/ops/day6_contamination_manifest.py`. The frozen golden set and the",
        "protected 50-question set are inputs only; neither was edited.",
        "",
        "| Input | SHA-256 |",
        "|---|---|",
        f"| `{manifest['generated_from']['golden_queries']}` | `{manifest['generated_from']['golden_sha256']}` |",
        f"| `{manifest['generated_from']['protected_questions']}` | `{manifest['generated_from']['protected_sha256']}` |",
        "",
        "## Excluded cases",
        "",
        "| Day-6 | Query | Expected | Protected | Protected expectation | Shared entity | Historical outcome |",
        "|---:|---|---:|---|---|---|---|",
    ]
    for row in manifest["excluded"]:
        lines.append(
            f"| {row['golden_n']} | {row['golden_query']} | {row['golden_expected_behaviour']} | "
            f"{row['protected_query_id']}: {row['protected_query']} | "
            f"{row['protected_expected_behaviour']} | "
            f"{', '.join(row['overlap']['shared_entities']) or '—'} | "
            f"{row['historical_outcome']} (observed mode {row['historical_observed_mode']}) |"
        )
    lines += [
        "",
        "Token overlap: "
        + "; ".join(
            f"#{row['golden_n']} vs {row['protected_query_id']} "
            f"Jaccard {row['overlap']['token_jaccard']}"
            for row in manifest["excluded"]
        ),
        "",
        "## Denominator change",
        "",
        "| | Denominator | Matches | Rate |",
        "|---|---:|---:|---:|",
        f"| As recorded | {before['denominator']} | {before['matches']} | {before['rate_pct']}% |",
        f"| Excluding contaminated cases | {after['denominator']} | {after['matches']} | {after['rate_pct']}% |",
        "",
        f"Both excluded cases were recorded as mismatches, so removing them *raises* the rate by "
        f"{manifest['comparison']['delta_rate_pct']} points. That direction is disclosed here rather "
        "than presented as an improvement: it is arithmetic on the same run, not a new measurement.",
        "",
        "## Retained failures",
        "",
    ]
    for row in manifest["retained_failures"]:
        lines.append(
            f"- #{row['golden_n']} {row['query']} — expected {row['expected_mode']}, "
            f"observed {row['observed_mode']} ({row['outcome']})"
        )
    lines += [
        "",
        "## Reportability",
        "",
        f"- historical Day-6 result: **{manifest['reportability']['historical_day6_result']}**",
        f"- revised rate: **{manifest['reportability']['revised_rate']}**",
        "",
        manifest["reportability"]["statement"],
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit-dir", type=Path, default=REPO_ROOT / "docs/sigir")
    args = parser.parse_args(argv)
    manifest = build()
    out = args.emit_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "DAY6_CONTAMINATION_EXCLUSIONS.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (out / "DAY6_CONTAMINATION_EXCLUSIONS.md").write_text(render(manifest), encoding="utf-8")
    before = manifest["comparison"]["before_exclusion"]
    after = manifest["comparison"]["after_exclusion"]
    print(f"excluded: {[r['golden_n'] for r in manifest['excluded']]}")
    print(f"before: {before['matches']}/{before['denominator']} = {before['rate_pct']}%")
    print(f"after:  {after['matches']}/{after['denominator']} = {after['rate_pct']}%")
    print(f"wrote {out / 'DAY6_CONTAMINATION_EXCLUSIONS.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
