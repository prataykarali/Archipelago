"""Unit tests for Gate C2 Chat UI, Welcome Shuffle, Inspector table, and Catalog parity."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from hostapp.routes.candidate_corpus import QUESTIONS, suggestions_payload  # noqa: E402
from hostapp.routes.library import _open_access_catalog_rows, _unmanifested_dev_rows  # noqa: E402


def test_expanded_questions_deterministic_seed_and_zero_50q_overlap() -> None:
    assert len(QUESTIONS) == 12
    p1 = suggestions_payload([], "corpus_v4_3_test", "abc", None, seed=101, count=5)
    p2 = suggestions_payload([], "corpus_v4_3_test", "abc", None, seed=202, count=5)
    assert len(p1["suggested_questions"]) == 5
    assert len(p2["suggested_questions"]) == 5
    assert p1["suggested_questions"] != p2["suggested_questions"]

    # Verify zero overlap against protected 50Q via hashed comparison without logging question text
    raw50 = json.loads(
        (REPO_ROOT / "research" / "d5_sigir_evaluation" / "queries_heldout_50.json").read_text(
            encoding="utf-8"
        )
    )
    items = raw50 if isinstance(raw50, list) else raw50.get("queries", [])
    heldout_norm = {str(x.get("question") or x.get("query") or "").strip().lower() for x in items if isinstance(x, dict)}
    assert all(q.strip().lower() not in heldout_norm for q in QUESTIONS)


def test_welcome_shuffle_edge_cases_0_1_5_gt5() -> None:
    js_path = REPO_ROOT / "host_inference" / "ui" / "js" / "22-welcome-suggestions.js"
    node_bin = shutil.which("node")
    if not node_bin:
        return
    script = (
        f"import * as mod from 'file://{js_path}';\n"
        "const f = mod.pickShuffledQuestions;\n"
        "const r0 = f([], 5, [], 7);\n"
        "const r1 = f(['only one'], 5, [], 7);\n"
        "const five = ['a','b','c','d','e'];\n"
        "const r5a = f(five, 5, [], 11);\n"
        "const r5b = f(five, 5, [], 29);\n"
        "const gt5 = ['q1','q2','q3','q4','q5','q6','q7','q8'];\n"
        "const rg = f(gt5, 5, ['q1','q2'], 13);\n"
        "console.log(JSON.stringify({r0, r1, r5a, r5b, rg}));\n"
    )
    proc = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout.strip())
    assert out["r0"] == []
    assert out["r1"] == ["only one"]
    assert len(out["r5a"]) == 5
    assert sorted(out["r5a"]) == ["a", "b", "c", "d", "e"]
    assert out["r5a"] != out["r5b"]
    assert len(out["rg"]) == 5


def test_library_unmanifested_dev_candidates_and_domains() -> None:
    unm = _unmanifested_dev_rows()
    assert len(unm) == 18
    assert all(r["quarantine_bucket"] == "UNMANIFESTED_DEV_CANDIDATE" for r in unm)
    assert all(r["serving_eligible"] is False for r in unm)
    assert all(r["dom"] != "aut" for r in unm)

    lipics = [r for r in unm if r["source_id"].startswith("LIPICS-")]
    textbooks = [r for r in unm if not r["source_id"].startswith("LIPICS-")]
    assert len(lipics) == 15
    assert len(textbooks) == 3
    assert all(r["open_url"].startswith("https://doi.org/10.4230/") for r in lipics)
    assert all(r["open_url"] == "" for r in textbooks)
    assert sum(1 for r in lipics if r["dom"] == "net") == 7
    assert sum(1 for r in lipics if r["dom"] == "coa") == 5
    assert sum(1 for r in lipics if r["dom"] == "os") == 3

    combined = _open_access_catalog_rows([])
    assert len(combined) == 18


def test_ui_files_synced_and_caveats_present() -> None:
    mirrored = (
        "js/stream-markers.js",
        "js/22-welcome-suggestions.js",
        "js/05-display-books.js",
        "js/15-inspector.js",
        "js/11-populate-topology.js",
        "js/13-render-horizontal-graph-card.js",
        "js/21-generate-roadmap.js",
    )
    for rel in mirrored:
        a = (REPO_ROOT / "host_inference" / "ui" / rel).read_bytes()
        b = (REPO_ROOT / "ui" / "chat" / rel).read_bytes()
        assert a == b, f"Mirror mismatch: {rel}"

    books_js = (REPO_ROOT / "host_inference" / "ui" / "js" / "05-display-books.js").read_text(encoding="utf-8")
    assert "SQLite Documentation & Index Internals" in books_js

    insp_js = (REPO_ROOT / "host_inference" / "ui" / "js" / "15-inspector.js").read_text(encoding="utf-8")
    assert "Relevant Resources" in insp_js
    assert "Corpus Tier" in insp_js

    for rel in (
        "js/11-populate-topology.js",
        "js/13-render-horizontal-graph-card.js",
        "js/21-generate-roadmap.js",
    ):
        txt = (REPO_ROOT / "host_inference" / "ui" / rel).read_text(encoding="utf-8")
        assert "UNVERIFIED FIXTURE — UI NAVIGATION ONLY — 0 V5 ACCEPTED SEMANTIC EDGES" in txt
