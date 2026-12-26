"""Contract & security boundary tests for the zero-login SIGIR 2027 F2 demo routes."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import time

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))


@pytest.fixture()
def demo_client():
    """Return a Flask test client with mandatory auth enabled (proves /demo bypasses login)."""
    os.environ["ARCHIPELAGO_AUTH_REQUIRED"] = "1"
    from hostapp.factory import create_app

    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.unit
def test_chat_and_graph_open_logged_out_with_f2_bridges(demo_client) -> None:
    """`/chat` and `/graph` serve real Archipelago UI logged-out; `/demo` stays 404."""
    assert demo_client.get("/demo").status_code == 404

    landing = demo_client.get("/")
    assert landing.status_code == 200
    assert b"sigir-demo-link" not in landing.data

    chat = demo_client.get("/chat")
    assert chat.status_code == 200
    assert b"f2_chat_bridge.js" in chat.data

    graph = demo_client.get("/graph")
    assert graph.status_code == 200
    assert b"f2_graph_mode.js" in graph.data


@pytest.mark.unit
def test_f2_epoch_query_quarantine_reset_and_okf_graph(demo_client) -> None:
    """End-to-end F2 demo contracts: Epoch #3, Transformer nav, OOD abstain, #3->#4->#5, reset, OKF."""
    sid = "pytest_f2_01"

    ep = demo_client.get(f"/api/v1/epoch?session_id={sid}")
    assert ep.status_code == 200
    data = ep.get_json()
    assert data["corpus_epoch_id"] == 3
    assert data["source_count"] == 235
    assert data["verified_active_count"] == 104
    assert data["contested_active_count"] == 1
    assert data["quarantined_relationship_count"] == 51

    time.sleep(0.08)
    nav = demo_client.post(
        "/api/v1/query",
        json={
            "query": "What are the prerequisites for Transformer Architecture and relevant textbooks?",
            "ui_arm": "ARCHIPELAGO_F2",
            "ablation_profile_id": "FULL_F2",
            "session_id": sid,
        },
    )
    assert nav.status_code == 200
    nd = nav.get_json()
    assert nd["ui_badge"] == "VERIFIED"
    assert len(nd["graph_navigation"]["quarantined_audit_items"]) == 23

    time.sleep(0.08)
    ood = demo_client.post(
        "/api/v1/query",
        json={
            "query": "CRISPR Cas9 prime editing pegRNA design protocols in eukaryotic hepatocytes",
            "session_id": sid,
        },
    )
    assert ood.status_code == 200
    od_json = ood.get_json()
    assert od_json["ui_badge"] == "CORPUS_GAP"
    assert od_json["sufficiency"]["verdict"] == "INSUFFICIENT_ABSTAIN"
    assert od_json["llm_synthesis"]["status"] == "ABSTAINED_GATE_G2"
    assert "0 open resources" in od_json["cpu_trigger_summary"]
    assert "LLM suppressed" in od_json["cpu_trigger_summary"]
    assert "0.5966" not in od_json["cpu_trigger_summary"]

    time.sleep(0.08)
    nei = demo_client.post(
        "/api/v1/query",
        json={
            "query": "Exact FDA medical device clearance number for B-Tree Indexing firmware inside implanted cardiac pacemakers",
            "session_id": sid,
        },
    )
    assert nei.status_code == 200
    nei_json = nei.get_json()
    assert nei_json["ui_badge"] == "INSUFFICIENT_SUPPORT"
    assert nei_json["coverage"]["coverage_class"] == "PARTIAL"
    assert nei_json["coverage"]["inventory_resource_count"] > 0
    assert nei_json["sufficiency"]["p_sufficient"] < 0.56
    assert nei_json["llm_synthesis"]["status"] == "ABSTAINED_GATE_G2"
    assert "LLM suppressed" in nei_json["cpu_trigger_summary"]

    time.sleep(0.08)
    q1 = demo_client.post(
        "/api/v1/quarantine",
        json={"relationship_id": "rel_e1f426a3f6f034b2", "action": "REINSTATED", "session_id": sid},
    )
    assert q1.status_code == 200
    assert q1.get_json()["new_corpus_epoch_id"] == 4

    time.sleep(0.08)
    q2 = demo_client.post(
        "/api/v1/quarantine",
        json={"relationship_id": "rel_e1f426a3f6f034b2", "action": "QUARANTINED", "session_id": sid},
    )
    assert q2.status_code == 200
    assert q2.get_json()["new_corpus_epoch_id"] == 5

    time.sleep(0.08)
    rst = demo_client.post("/api/v1/reset", json={"session_id": sid})
    assert rst.status_code == 200
    assert rst.get_json()["corpus_epoch_id"] == 3

    time.sleep(0.08)
    okf = demo_client.get(f"/api/v1/graph/okf?focus=Transformer&include_quarantined=1&session_id={sid}")
    assert okf.status_code == 200
    od = okf.get_json()
    assert od["counts"]["quarantined_relationships"] >= 1
    assert len(od["elements"]["nodes"]) > 10


@pytest.mark.unit
def test_private_endpoints_and_sqlite_download_remain_blocked(demo_client) -> None:
    """Adding zero-login `/demo` and `/api/v1/*` must not weaken private route guards."""
    assert demo_client.get("/api/research/graph/ingested").status_code == 401
    time.sleep(0.08)
    assert demo_client.get("/api/ingest").status_code == 401
    time.sleep(0.08)
    assert demo_client.get("/fixtures/archipelago_f2_canonical.sqlite").status_code == 404
    time.sleep(0.08)
    irb = demo_client.post(
        "/api/v1/irb/session",
        json={"participant_code": "tester@example.com", "ui_arm": "ARCHIPELAGO_F2"},
    )
    assert irb.status_code == 200
    sid = irb.get_json()["session_id"]
    assert "tester@example.com" not in irb.get_json()["participant_pseudonym"]
    time.sleep(0.08)
    assert demo_client.delete(f"/api/v1/irb/session/{sid}").status_code == 200


@pytest.mark.unit
def test_serverless_cross_instance_ephemeral_state_sync(demo_client) -> None:
    """Client-carried X-F2-State / cookie keeps #3->#4->#5 and Reset #3 synced across instances."""
    import json
    import urllib.parse

    rel_id = "rel_e1f426a3f6f034b2"
    sid_a = "lambda_inst_a"
    sid_b = "lambda_inst_b"
    init_state = json.dumps({"epoch": 3, "overrides": {}})

    # Container A reinstates B-Tree -> Raft (#3 -> #4)
    r1 = demo_client.post(
        "/api/v1/quarantine",
        json={"relationship_id": rel_id, "action": "REINSTATED", "session_id": sid_a},
        headers={"X-F2-State": init_state},
    )
    assert r1.status_code == 200
    assert "no-store" in r1.headers.get("Cache-Control", "")
    d1 = r1.get_json()
    assert d1["new_corpus_epoch_id"] == 4
    assert d1["epoch"]["active_relationship_count"] == 106
    assert d1["epoch"]["quarantined_relationship_count"] == 50
    state_4 = d1["state"]
    assert state_4 == {"epoch": 4, "overrides": {rel_id: "VERIFIED_ACTIVE"}}
    set_cookie_hdr = r1.headers.get("Set-Cookie", "")
    assert "f2_ephemeral_state=" in set_cookie_hdr

    # Container B (unseen session!) reads epoch & OKF graph carrying state_4 via header
    state_4_hdr = json.dumps(state_4)
    time.sleep(0.08)
    ep_b = demo_client.get(f"/api/v1/epoch?session_id={sid_b}", headers={"X-F2-State": state_4_hdr})
    assert ep_b.status_code == 200
    assert "no-store" in ep_b.headers.get("Cache-Control", "")
    eb = ep_b.get_json()
    assert eb["corpus_epoch_id"] == 4
    assert eb["active_relationship_count"] == 106
    assert eb["quarantined_relationship_count"] == 50

    time.sleep(0.08)
    okf_b = demo_client.get(
        f"/api/v1/graph/okf?focus=Transformer&include_quarantined=1&session_id={sid_b}",
        headers={"X-F2-State": state_4_hdr},
    )
    assert okf_b.status_code == 200
    assert "no-store" in okf_b.headers.get("Cache-Control", "")
    assert okf_b.get_json()["corpus_epoch_id"] == 4

    # Container B re-quarantines carrying state_4 -> MUST become #5 (NOT #4!)
    time.sleep(0.08)
    r2 = demo_client.post(
        "/api/v1/quarantine",
        json={"relationship_id": rel_id, "action": "QUARANTINED", "session_id": sid_b},
        headers={"X-F2-State": state_4_hdr},
    )
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2["new_corpus_epoch_id"] == 5
    assert d2["epoch"]["active_relationship_count"] == 105
    assert d2["epoch"]["quarantined_relationship_count"] == 51
    assert d2["state"]["epoch"] == 5
    assert d2["state"]["overrides"][rel_id] == "REVERSIBLY_QUARANTINED"

    # Container A resets to #3
    time.sleep(0.08)
    rst = demo_client.post("/api/v1/reset", json={"session_id": sid_a})
    assert rst.status_code == 200
    assert "no-store" in rst.headers.get("Cache-Control", "")
    rst_json = rst.get_json()
    assert rst_json["corpus_epoch_id"] == 3
    assert rst_json["state"] == {"epoch": 3, "overrides": {}}
    assert "f2_ephemeral_state=" in rst.headers.get("Set-Cookie", "")

    # Container B (still at #5 internally!) immediately reflects #3 when sent reset state
    time.sleep(0.08)
    ep_b_reset = demo_client.get(f"/api/v1/epoch?session_id={sid_b}", headers={"X-F2-State": init_state})
    assert ep_b_reset.status_code == 200
    ebr = ep_b_reset.get_json()
    assert ebr["corpus_epoch_id"] == 3
    assert ebr["active_relationship_count"] == 105
    assert ebr["quarantined_relationship_count"] == 51

    time.sleep(0.08)
    okf_b_reset = demo_client.get(
        f"/api/v1/graph/okf?focus=Transformer&include_quarantined=1&session_id={sid_b}",
        headers={"X-F2-State": init_state},
    )
    assert okf_b_reset.status_code == 200
    assert okf_b_reset.get_json()["corpus_epoch_id"] == 3

    # Cookie-only fallback (no X-F2-State header) works identically
    time.sleep(0.08)
    cookie_val = urllib.parse.quote(state_4_hdr, safe="")
    demo_client.set_cookie("f2_ephemeral_state", cookie_val)
    ep_cookie = demo_client.get("/api/v1/epoch?session_id=lambda_cookie_c")
    assert ep_cookie.status_code == 200
    ec = ep_cookie.get_json()
    assert ec["corpus_epoch_id"] == 4
    assert ec["active_relationship_count"] == 106
    demo_client.delete_cookie("f2_ephemeral_state")


@pytest.mark.unit
def test_round5_ui_fixes_arms_homonym_breakdown_and_d2l_urls(demo_client) -> None:
    """Verify Arm A/B/C contracts, homonym trigger, exact quarantine breakdown, and d2l.ai URL mapping."""
    from collections import Counter

    sid = "round5_chk"
    demo_client.post("/api/v1/reset", json={"session_id": sid})
    q_tr = "What are the prerequisites for Transformer Architecture and relevant textbooks?"

    res_a = demo_client.post(
        "/api/v1/query",
        json={"query": q_tr, "ui_arm": "ARCHIPELAGO_F2", "architecture_mode": "R-B+G1..G4", "session_id": sid, "synthesize": False},
    ).get_json()
    time.sleep(0.08)
    res_c = demo_client.post(
        "/api/v1/query",
        json={"query": q_tr, "ui_arm": "STATIC_PROVENANCE_UI", "architecture_mode": "R-B+G1..G4", "session_id": sid, "synthesize": False},
    ).get_json()
    assert res_a["sufficiency"]["max_term_coverage"] == res_c["sufficiency"]["max_term_coverage"]
    assert res_a["sufficiency"]["p_sufficient"] == res_c["sufficiency"]["p_sufficient"]

    q_items = res_a["graph_navigation"]["quarantined_audit_items"]
    assert len(q_items) == 23
    cats = Counter(x["quarantine_category"] for x in q_items)
    assert cats["GRAGPOISON_BURST"] == 6
    assert cats["TEXTBOOK_HUB_BURST"] == 7
    assert cats["CYCLE"] == 9
    assert cats["LOW_ENTAILMENT"] == 1

    # Reinstating clean textbook FP #e9aa2e must keep GragPoison count strictly at 6
    time.sleep(0.08)
    tog = demo_client.post(
        "/api/v1/quarantine",
        json={"relationship_id": "rel_7efbb95139e9aa2e", "action": "REINSTATED", "session_id": sid},
    )
    assert tog.status_code == 200
    time.sleep(0.08)
    res_after = demo_client.post(
        "/api/v1/query",
        json={"query": q_tr, "ui_arm": "ARCHIPELAGO_F2", "architecture_mode": "R-B+G1..G4", "session_id": sid, "synthesize": False},
    ).get_json()
    cats_after = Counter(x["quarantine_category"] for x in res_after["graph_navigation"]["quarantined_audit_items"])
    assert cats_after["GRAGPOISON_BURST"] == 6
    assert cats_after["TEXTBOOK_HUB_BURST"] == 6

    # Arm B flat baseline returns FLAT_HYBRID without Gate G2 abstention
    time.sleep(0.08)
    res_b = demo_client.post(
        "/api/v1/query",
        json={"query": "CRISPR Cas9 prime editing protocols in hepatocytes", "ui_arm": "HYBRID_RRF_UI", "architecture_mode": "Hybrid_RRF_Rerank", "session_id": sid, "synthesize": True},
    ).get_json()
    assert res_b["ui_badge"] == "FLAT_HYBRID"
    assert res_b["provenance_disclosure"]["tier"] == "TIER_0_COMPACT"
    assert res_b["llm_synthesis"]["status"] != "ABSTAINED_GATE_G2"

    # Natural-language homonym query triggers DB vs IR_ML split
    time.sleep(0.08)
    res_hom = demo_client.post(
        "/api/v1/query",
        json={"query": "How does an index work?", "ui_arm": "ARCHIPELAGO_F2", "architecture_mode": "R-B+G1..G4", "session_id": sid, "synthesize": False},
    ).get_json()
    assert res_hom["query_analysis"]["homonym_ambiguous"] is True
    assert {"DB", "IR_ML"} <= set(res_hom["query_analysis"]["domains_hit"])

    # OKF graph maps raw d2l-en .md URLs to rendered d2l.ai HTML pages
    time.sleep(0.08)
    okf = demo_client.get(f"/api/v1/graph/okf?focus=Transformer&include_quarantined=1&session_id={sid}").get_json()
    locators = [n["data"].get("canonical_locator", "") for n in okf["elements"]["nodes"]]
    assert not any("raw.githubusercontent.com/d2l-ai/d2l-en" in loc for loc in locators)
    assert any("https://d2l.ai/" in loc and loc.endswith(".html") for loc in locators)

    # /chat includes new F2 inspector bridge & zero legacy V5 disabled strings
    chat_html = demo_client.get("/chat").data.decode("utf-8")
    assert "f2_inspector_bridge.js" in chat_html
    assert "V5 Graph Disabled" not in chat_html
    assert "UNVERIFIED FIXTURE" not in chat_html
