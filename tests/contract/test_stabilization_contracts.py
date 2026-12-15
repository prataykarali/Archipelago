"""Layer 3 contract tests for Archipelago SIGIR 2027 engineering stabilization."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from archipelago.inference.citations.part03_render import render_citation_from_payload  # noqa: E402
from archipelago.inference.evidence_contract import retain_observations  # noqa: E402
from archipelago.inference.routes_page_view import _resolve_pdf_url  # noqa: E402
from archipelago.resolver.huggingface import (  # noqa: E402
    resolve_huggingface_url,
    verify_hf_repo_file,
)
from archipelago.resolver.pearson import resolve_pearson_url  # noqa: E402

if str(REPO_ROOT / "host_inference") not in sys.path:
    sys.path.append(str(REPO_ROOT / "host_inference"))

from engine.citations import validate_response_citations  # noqa: E402
from engine.response_scrubber import ScrubOutcome, scrub  # noqa: E402
from hostapp.factory import CONTEXT_KEY  # noqa: E402
from hostapp.factory import create_app as create_hosted_app  # noqa: E402

FROZEN_SHA256 = {
    "docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv": "c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99",
    "tests/evaluation/golden_queries.yaml": "50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3",
    "research/d5_sigir_evaluation/queries_heldout_50.json": "9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a",
    "research/d5_sigir_evaluation/passage_qrels.json": "b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2",
    "research/d5_sigir_evaluation/qrels.tsv": "ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1",
    "host_inference/fixtures/okf_graph.json": "9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76",
    "host_inference/fixtures/okf_graph_v2_d14.json": "4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac",
}


def _fake_principal() -> dict[str, str]:
    return {
        "user_id": "contract-tester",
        "username": "contract-tester",
        "role": "student",
    }


def test_research_version_health_and_eval_suites_contracts(monkeypatch):
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "0")
    hosted_app = create_hosted_app()
    hosted_app.config["TESTING"] = True
    with hosted_app.test_client() as client:
        v_resp = client.get("/api/research/version")
        assert v_resp.status_code == 200
        v_data = v_resp.get_json()
        assert v_data["corpus_release_id"] == "460654496f423d88"
        assert "hf_library_revision" in v_data
        assert "hf_graphier_revision" not in v_data
        assert "secret" not in str(v_data).lower()

        h_resp = client.get("/api/research/health")
        assert h_resp.status_code == 200
        h_data = h_resp.get_json()
        assert h_data["application_healthy"] is True
        # V5 currently has 0 serving-eligible passages and 0 accepted semantic edges
        assert h_data["evidence_eligible"] is False
        assert h_data["graph_qualified"] is False
        assert h_data["v5_status"]["serving_eligible_passages"] == 0
        assert h_data["v5_status"]["accepted_semantic_edges"] == 0

        e_resp = client.get("/api/research/eval-suites")
        assert e_resp.status_code == 200
        e_data = e_resp.get_json()
        by_id = {s["id"]: s for s in e_data["suites"]}
        assert by_id["protected_50q"]["qualification_gate"] == "NOT_QUALIFIED"
        assert by_id["protected_50q"]["questions_exposed"] is False
        assert "Explain Attention Mechanism" not in e_resp.get_data(as_text=True)


def test_pearson_manifest_auth_open_access_and_sanitization(monkeypatch):
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "1")
    hosted_app = create_hosted_app()
    hosted_app.config["TESTING"] = True
    with hosted_app.test_client() as anon:
        assert anon.get("/data/catalogs/pearson_bookshelf.json").status_code == 401

    monkeypatch.setattr(
        hosted_app.extensions[CONTEXT_KEY].auth,
        "principal",
        lambda: (_fake_principal(), None),
    )
    monkeypatch.setenv("ARCHIPELAGO_ACCESS_PROFILE", "open_access")
    with hosted_app.test_client() as authed:
        assert authed.get("/data/catalogs/pearson_bookshelf.json").status_code == 404

    monkeypatch.setenv("ARCHIPELAGO_ACCESS_PROFILE", "institutional")
    with hosted_app.test_client() as authed:
        resp = authed.get("/data/catalogs/pearson_bookshelf.json")
        assert resp.status_code == 200
        payload = resp.get_json()
        for row in payload.get("books", []):
            assert "subscription_id" not in row


def test_resolver_and_path_traversal_contracts(tmp_path, monkeypatch):
    # Spoofed huggingface URL hostname must not resolve as huggingface
    res = resolve_huggingface_url(
        "https://attacker.example/huggingface.co/datasets/foo/bar.pdf",
        verify_existence=False,
    )
    assert not str(res.get("url") or "").startswith("https://attacker.example")

    # hf:// traversal rejected
    bad_hf = resolve_huggingface_url(
        "hf://datasets/org/repo/../../etc/passwd", verify_existence=False
    )
    assert bad_hf["working"] is False
    assert bad_hf["status"] == "invalid"

    assert verify_hf_repo_file(filename="../../etc/passwd") is False

    # Spoofed pearson URL rejected
    bad_pearson = resolve_pearson_url(
        existing_url="https://pearson.com.evil.example/book/123",
        use_playwright=False,
    )
    assert bad_pearson["working"] is False

    # Route PDF path traversal rejected
    from archipelago.inference import state as st

    monkeypatch.setattr(st, "PDF_DIR", tmp_path)
    _url, avail = _resolve_pdf_url("../../etc/passwd")
    assert avail is False


def test_evidence_contract_and_citation_scrubber_contracts():
    kept = retain_observations(
        [
            {
                "doc_id": "papers/Test.pdf",
                "page_number": 2,
                "injected_script": "<script>alert(1)</script>",
            }
        ]
    )
    assert len(kept) == 1
    assert "injected_script" not in kept[0]

    rendered = render_citation_from_payload(
        {"evidence_id": "S1", "title": "Bad [S2] Title", "page_number": 3}
    )
    assert rendered.startswith("[S1: Bad (S2) Title, p.3]") or rendered.startswith(
        "[S1: Bad (S2) Title, PDF p.3]"
    )

    cleaned, removed = validate_response_citations(
        "See claim [S2: Fake Title, p.4] and valid [S1].",
        [{"evidence_id": "S1"}],
    )
    assert removed == ["S2"]
    assert "S2" not in cleaned
    assert "[S1]" in cleaned

    scrub_res = scrub(
        "The attention weight equation in Transformer architectures is well supported here [S1] and [S9: Outside Title, p.2].",
        [
            {"evidence_id": "S1", "doc_id": "ok_doc"},
            {"evidence_id": "S9", "doc_id": "foreign_doc"},
        ],
        known_doc_ids={"ok_doc"},
    )
    assert scrub_res.removed == ("foreign_doc",)
    assert "S9" not in scrub_res.text
    assert scrub_res.outcome == ScrubOutcome.REPAIRED


def test_frozen_evaluation_and_okf_artifacts_unchanged():
    for rel_path, expected_sha in FROZEN_SHA256.items():
        path = REPO_ROOT / rel_path
        assert path.is_file(), f"Missing frozen file: {rel_path}"
        actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual_sha == expected_sha, f"Frozen artifact modified: {rel_path}"


def test_hf_v5_catalog_and_exact_redirect_contracts(monkeypatch):
    import library_index

    monkeypatch.setattr(library_index, "_HF_PATHS_CACHE", (0.0, [], {}))
    repo, resolved = library_index.resolve_hf_source("Vaswani2017_Attention_Is_All_You_Need.pdf")
    assert repo == "Prataykarali/Library_books"
    assert (
        resolved
        == "sigir2027_verified_v5/documents/papers/Vaswani2017_Attention_Is_All_You_Need.pdf"
    )

    repo_b, resolved_b = library_index.resolve_hf_source("Deisenroth_Math_For_ML.pdf")
    assert repo_b == "Prataykarali/Library_books"
    assert resolved_b == "sigir2027_verified_v5/documents/books/Deisenroth_Math_For_ML.pdf"

    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "0")
    monkeypatch.setenv("ARCHIPELAGO_ACCESS_PROFILE", "open_access")
    hosted_app = create_hosted_app()
    hosted_app.config["TESTING"] = True
    with hosted_app.test_client() as client:
        cat_resp = client.get("/api/catalog/all")
        assert cat_resp.status_code == 200
        cat_data = cat_resp.get_json()
        assert cat_data["total"] >= 100
        v5_docs = [
            d
            for d in cat_data["documents"]
            if str(d.get("id") or "").startswith("sigir2027_verified_v5/documents/")
        ]
        assert len(v5_docs) == 105
        assert not any("graphier" in str(d.get("id") or "") for d in cat_data["documents"])
        assert all(not d.get("is_pearson") for d in cat_data["documents"])

        lib_resp = client.get("/api/library/data")
        assert lib_resp.status_code == 200
        lib_data = lib_resp.get_json()
        assert len(lib_data.get("ebook_shelf") or []) >= 105
        assert len(lib_data.get("hf_paths") or []) == 105
        assert "/read?doc=sigir2027_verified_v5" in str(v5_docs[0].get("open_url") or "")
