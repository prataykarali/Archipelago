# Archipelago — Current State Baseline (Stage 0)

**Recorded:** `2026-12-14T01:24:27Z` (`2026-12-14T06:54:27+05:30`)  
**Repository:** `/home/pratay-karali/Desktop/archipelago` (`https://github.com/prataykarali/Archipelago.git`)  
**Primary Research Branch:** `sigir/vercel-layout-v1`  
**Rollback Tag Created (Stage 0):** `multiday-pre-stage0` -> `b1cc3f3cdcca47b379a4ebd7ac11a7183dced70a` (prior stabilization tag `stabilization-pre-9ee97ab` -> `9ee97ab3897046605a0c27d4b324cd876a9be758`)  

---

## 1. Git & Branch Integrity

| Item | Verified Value | Status |
|---|---|---|
| Current `HEAD` | `b1cc3f3cdcca47b379a4ebd7ac11a7183dced70a` (`chore(release): pin release_manifest.json to 43601c2`) | Verified (progressed from earlier `9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`) |
| Active branch | `sigir/vercel-layout-v1` (`origin/sigir/vercel-layout-v1: ahead 47`) | Clean working tree (`STATUS: CLEAN`) |
| Production branch (`origin/session3-stable`) | `4c8f6e901fd6a70a01ce085d9581795e681e7a95` | Isolated & untouched |
| Blue branch (`codex/blue-research-v2`) | `4b038263ac9490e6078aadade7a844a2cc75e844` (`origin/codex/blue-research-v2`) | Isolated & untouched |
| Recent research commits (`sigir/vercel-layout-v1`) | `b1cc3f3` -> `43601c2` -> `c53d102` -> `cafac00` -> `9e76f16` -> `9ee97ab` -> `2933733` -> `a7e1188` | Verified in `git log -n 8` |

---

## 2. Live Deployment & Endpoints (`https://archipelago-sigir.vercel.app/`)

- **Vercel Project / Team:** `sigir1 / archipelago-sigir` (`dpl_8VVESGWn2j8z4Yupvw8GPtPcNeEv`, `archipelago-sigir-m01xhcki7-sigir1.vercel.app`, `Ready`, `target: production`, aliases: `https://archipelago-sigir.vercel.app`, `https://archipelago-sigir-sigir1.vercel.app`).  
- **Deployment Parity vs `b1cc3f3`:** `/api/research/version` & `/api/research/health` report `release_sha = 43601c277c2ee297eab4ad3f1edd8534b1898649` (matching `host_inference/release_manifest.json`, `deployment_parity_verified: true`).

| Endpoint | HTTP | Verified Live Payload Summary |
|---|---|---|
| `/api/research/version` | `200` | `access_profile="open_access"`, `open_access_only=true`, `git_commit_sha="43601c27..."`, `corpus_release_id="460654496f423d88"`, `hf_library_revision="0bd19a9b..."`, `hf_graphier_revision="3aa89d88..."`, `runtime_concepts=631`, `runtime_graph_version="939cc30a68cb"` |
| `/api/research/health` | `200` | `application_healthy=true`, `evidence_eligible=false`, `graph_available=true`, `graph_qualified=false`, `accepted_semantic_edges=0`, `dev_staged_passages=13504`, `quarantined_passages=9848`, `evidence_qualified_passages=0`, `serving_eligible_passages=0` |
| `/api/health` | `200` | `candidate_passages={"corpus_version": "corpus_v4_3_minimum_retest_candidate", "count": 364, "document_count": 7, "checksum_verified": true, "sha256": "9fef26a62f23e86bb47eb62d9818b5de36b9bd0b6a1d263ac830efebde6c031b", "source": "supabase_storage"}`, `concepts=631`, `pearson_books=0` |
| `/api/chat/suggestions` | `200` | `knowledge_areas` = 5 bounded domains totaling **364** passages (`AI & Machine Learning — 24`, `Database Systems — 294`, `Information Security — 7`, `Operating Systems — 33`, `Software Engineering — 6`) |
| `/api/library/data` | `200` | `open_access_only=true`, `ebook_shelf=113`, `hf_paths=105`, `holdings=0`, `journal_issues=[]`, `subject_counts=[]`, `opac_daily=None` |

---

## 3. Private Hugging Face Revisions (`host_inference/hf_revision.py` vs Live HF Refs)

| Repository | Role | Revision SHA | Match Status |
|---|---|---|---|
| `Prataykarali/Library_books` | Pinned `main` & `sigir2027-layout-v1` | `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` | Matches `hf_revision.py` (`524` files / `186` PDFs: `105` V5 + `81` `archive/`) |
| `Prataykarali/Library_books` | Candidate `sigir2027-verified-v5-1` | `1a6fb1f43f9f6735019521125f3d2cbf9f6e7bc8` | Verified candidate (`529` files, same `186` PDFs) |
| `Prataykarali/graphier` | Pinned `main` & `sigir2027-layout-v1` | `3aa89d8875c9ad673ee86c39b76fb15b57399efe` | Matches `hf_revision.py` (`888` files paginated / `543` non-legacy files listed in `RELEASE_VERIFIER_FULL.json`) |
| `Prataykarali/graphier` | Candidate `sigir2027-verified-v5-1` | `57b2e7931541950b526b5967bf9c2532b0154adf` | Verified candidate |

---

## 4. Frozen Evaluation & Fixture Checksums (Verified Untouched)

| File | Verified SHA-256 | Match |
|---|---|---|
| `tests/evaluation/golden_queries.yaml` (Day-6 36Q) | `50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3` | EXACT |
| `docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` (D10 36Q) | `c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99` | EXACT |
| `tests/evaluation/diagnostic_24q.yaml` (DIAG24) | `c796d8f450c62e0fadccb63e99a8e457abc58434ccaab0f215f722335e51b4ae` | EXACT |
| `research/d5_sigir_evaluation/queries_heldout_50.json` (Protected 50Q) | `9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a` | EXACT |
| `research/d5_sigir_evaluation/passage_qrels.json` | `b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2` | EXACT |
| `research/d5_sigir_evaluation/qrels.tsv` | `ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1` | EXACT |
| `host_inference/fixtures/okf_graph.json` | `9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76` | EXACT |
| `host_inference/fixtures/okf_graph_v2_d14.json` | `4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac` | EXACT |
| `host_inference/fixtures/okf_graph_metadata_v4_3.json` | `939cc30a68cb0d0aed6e0ad0f69e29af0d7943ac263ad2f74c349e15dbaaefed` | EXACT |

*(Note: Protected 50Q passage qrels filenames on disk are `passage_qrels.json` and `qrels.tsv`, matching the frozen SHA-256 digests.)*

---

## 5. Prior Report Register & Baseline Discrepancies

Prior stabilization/remediation reports verified present on disk: `REMEDIATION_BASELINE.md`, `REMEDIATION_CHANGELOG.md`, `CORPUS_RECONCILIATION_REPORT.md`, `SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md`, `DOMAIN_NORMALIZATION_SPEC.md`, `CONCEPT_RECONCILIATION_REPORT.md`, `GRAPH_RELATIONSHIP_QUALITY_REPORT.md`, `OKF_KUZU_COMPATIBILITY_REPORT.md`, `docs/stabilization/EVALUATION_36Q_REPORT.md`, `docs/stabilization/EVALUATION_24Q_REPORT.md`, `docs/stabilization/EVALUATION_50Q_QUALIFICATION_REPORT.md`, `docs/stabilization/DEPLOYMENT_PARITY_REPORT.md`, `docs/stabilization/SIGIR_2027_DEMO_PAPER_ORCHESTRA_PLAN.md`.

**Key Discrepancies Identified at Stage 0:**
1. **Chat Welcome Panel vs V5 Inventory (`364` vs `23,352`):** `/chat` displays `5` domains totaling `364` records (`corpus_v4_3_minimum_retest_candidate`, `7` HTML/web docs with **0** overlap against the `123` rows in `SOURCE_MASTER_REGISTRY.csv`), while V5 has `23,352` passages (`13,504` dev-staged / `9,848` quarantined / `0` serving-eligible) across `80` ingested sources and `105` declared HF PDFs.
2. **Open-Access `/library` Page vs Institutional UEM Shell:** `/api/library/data` serves `113` open-access items (`105` V5 PDFs + `7` bounded docs + `graphier`), yet `/library` renders hardcoded UEM hours (`uemk-opac.l2c2.co.in`), Pearson modals, `"46 titles · 40 Pearson"` stats, Koha `1212/952/2882` sections, UEM fallback print journals, `"UNIVERSITY OF ENGINEERING & MANAGEMENT"` footer, and lacks domain/provenance/reader tables for the `105` V5 PDFs.
3. **V5 Domain Coverage Gap in Library UI:** `44/105` V5 PDFs currently fall through `_catalog_document_domain` to `"unknown"`, leaving `net=0, aut=0, coa=0`.
4. **UEM / IEM Branding & Security Gaps:** `landing.html`, `login.html`, `index.html`, `library.html`, `academic_graph.html`, `static.py` (`/assets/{iem,uem}-logo.png`, unauthenticated `.html` catch-all), and `inventory.py` still leak IEM/UEM branding or OPAC links in `open_access` mode.
