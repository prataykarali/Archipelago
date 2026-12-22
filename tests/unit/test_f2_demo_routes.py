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
