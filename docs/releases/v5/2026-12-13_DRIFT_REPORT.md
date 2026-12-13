# Batch 1 Drift Report

- **Date:** 2026-12-13
- **Repository Root:** `/home/pratay-karali/Desktop/archipelago`
- **Branch `HEAD`:** `sigir/vercel-layout-v1` @ `c5dc90e91172dca36586f797faa3e7e2939e41b0` ([.git/logs/HEAD](file:///home/pratay-karali/Desktop/archipelago/.git/logs/HEAD#L277-L281))
- **Scope:** Concrete divergences between the 5 Batch 1 documents and checked-in Python/JS/JSON/Markdown/Git artifacts. (Live external Vercel/Supabase state was not re-queried.)

---

## 1. [BATCH1_REMEDIATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/BATCH1_REMEDIATION_SPEC.md)

### Header (lines 1–9)
- **Stale Batch 1 commit list (line 5):** Lists only `c04eb4c` and `b996491` ahead of `fe059e0`. [.git/logs/HEAD](file:///home/pratay-karali/Desktop/archipelago/.git/logs/HEAD#L278-L281) shows **4** Batch 1 commits ahead of `fe059e0`: `c04eb4c`, `b996491`, `7e6615f` (`verify candidate HF manifest branch sigir2027-verified-v5-1`), and `c5dc90e` (`Batch 1 diagnostics, domain fallback removal, live Vercel check, SIGIR checklist, and security audit`).

### §1.1 Source Control & Hugging Face Release Invariants (lines 18–31)
- **Stale commit table (line 23):** Lists only `c04eb4c` and `b996491` (`#L277-L279`), omitting `7e6615f` and `c5dc90e` (`#L280-L281`).

### §1.2 CI, Deployment & Database Baseline (lines 33–37)
- **Stale Vercel parity claim (line 36):** Claims `Vercel Deployment Parity (UNKNOWN)` and `Live Deployment URL, Deployment ID, Git commit SHA, build status, and env parity are UNKNOWN. See VERCEL_DEPLOYMENT_VERIFICATION.md#L27-L48`. [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L10-L42) now records the live `sigir1` deployment: `https://archipelago-sigir.vercel.app/`, `id = dpl_GQYKdvMiGFPd76Sr675gLiP42v62`, `readyState = READY`, `meta = null`, and `GET /api/health` returning `release_sha = 10773fbeb9ec67fa855f8ad718fcd006b1288b1f`, `concepts = 631`, `graph_version = 939cc30a68cb`, and `candidate_passages = corpus_v4_3_minimum_retest_candidate` (`364` passages). Only the legacy [.vercel/repo.json](file:///home/pratay-karali/Desktop/archipelago/.vercel/repo.json) project (`prj_yVvxBExHYiLa67oqnABK2vW9FfCS`, `team_MYgmprJMXuVV1rVJEaZxbOPr`) returns `403`. Also, `VERCEL_DEPLOYMENT_VERIFICATION.md#L27-L48` no longer holds `UNKNOWN` deployment identity (it spans the legacy project note, HTTP telemetry table, and Supabase header).

### §2 Batch 1 Completed Fixes: Phase A & Exact-Page Redirects (lines 41–57)
- **Line-range mismatch on `check_sums` (line 48):** Cites `scripts/ops/hf_release_verify.py#L193-L280` for `doc_drift`. In [hf_release_verify.py](file:///home/pratay-karali/Desktop/archipelago/scripts/ops/hf_release_verify.py#L185-L298), `check_sums` runs `L185-L298`, and `self.record(repo, "doc_drift", "UNKNOWN", ...)` is at `L292-L298`.
- **Stale `sigir2027-verified-v5-1` push status (line 49):** Claims `Remote HF push status of sigir2027-verified-v5-1 is UNKNOWN from local files (no candidate verifier receipt is stored under docs/releases/v5/checksums/).` In fact, [RELEASE_VERIFIER_CANDIDATE_V5_1.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_CANDIDATE_V5_1.json#L1-L65) exists under `docs/releases/v5/checksums/` and records `exit_code: 0` with `candidate_revision: PASS` (`1a6fb1f43f9f` on `Prataykarali/Library_books`, `529 files`; `57b2e7931541` on `Prataykarali/graphier`, `543 files`), `pinned_main_intact: PASS`, `sha256sums: PASS` (`116/116 payload all files match (0 skipped)` on both repos), `frozen_corpus: PASS`, and `embeddings: PASS`.
- **Line-range mismatch on `open_pearson` (line 56):** Cites `host_inference/hostapp/routes/reader.py#L295-L418` for `/open/<book_id>?page=N&direct=1`. In [reader.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/reader.py#L565-L600), `open_pearson` is at `L565-L600`.

### §3.1 Corpus Set Reconciliation & Missing `document_id` Identity (lines 63–76)
- No drift detected.

### §3.2 Rights, Licences, Campaign Policy & Attribution Matrix (lines 78–85)
- **Broken file reference (line 80):** Links `SOURCE_RIGHTS_AND_RELEASE_MATRIX.md`, which does not exist. The actual file is [SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md).

### §3.3 Domain Taxonomy Divergence & Silent-Fallback Audit (lines 87–96)
- No drift detected.

### §4.1–§4.3 Graph & OKF Diagnosis (lines 102–130)
- No drift detected.

### §4.4 Evaluation Discrepancy & Day-6 Contamination (lines 132–138)
- **Inaccurate unemitted mode count (line 137):** States `Modes 5, 8, and 10 were never emitted in day6_golden_queries.json.` In [day6_golden_queries.json](file:///home/pratay-karali/Desktop/archipelago/docs/reports/cleansing/day6_golden_queries.json#L27-L36), case `n = 3` (`"What is the asymptotic search cost of a B+ tree?"`) has `observed_mode: 8` (`template: "T7"`, `outcome: "mismatch"`). Thus `10` of `12` modes (`1, 2, 3, 4, 6, 7, 8, 9, 11, 12`) were emitted, and only **2** modes (**`5` and `10`**) were never emitted (modes `5`, `8`, and `10` had `0` matches when expected).

### §5 Unranked Author Decision Gates & Detailed Implementation Plan (lines 141–260)
- **Gate 5 (`resource_registry.py` pin status, line 171):** Groups [resource_registry.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/resolver/resource_registry.py#L35-L91) with files pinned to `0bd19a9b...`; `PROMINENT_EBOOKS` (`L68-L91`) hardcodes `0bd19a9b...`, whereas `ResourceRecord.hf_revision` (`L35`) is still `"main"`.
- **Phase 2 broken link (line 224):** Links non-existent `SOURCE_RIGHTS_AND_RELEASE_MATRIX.md` instead of [SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md).
- **Phase 5 mode count (line 247):** Repeats `modes 5, 8, and 10 (never emitted in the Day-6 run)`; mode `8` was emitted on case `n = 3` ([day6_golden_queries.json](file:///home/pratay-karali/Desktop/archipelago/docs/reports/cleansing/day6_golden_queries.json#L27-L36)).
- **Phase 7 wrong Vercel team (line 258):** Directs running `vercel ls` / `vercel inspect <url> --json` under `team_MYgmprJMXuVV1rVJEaZxbOPr` to obtain live Deployment URL, ID, and `meta.githubCommitSha`. Per [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L10-L30), `team_MYgmprJMXuVV1rVJEaZxbOPr` is the legacy `.vercel/repo.json` org returning `403`, while the live SIGIR project `archipelago-sigir` (`dpl_GQYKdvMiGFPd76Sr675gLiP42v62`) is under team `sigir1` (with `meta: null` from CLI deployment).

---

## 2. [DOMAIN_NORMALIZATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/DOMAIN_NORMALIZATION_SPEC.md)

### §1 Purpose and Scope (lines 16–18)
- No drift detected.

### §2 Coexistence of Domain Taxonomies (lines 22–53)
- No drift detected.

### §3 Full V5 20-to-12 Domain Mapping Table (lines 57–83)
- No drift detected.

### §4 `Distributed Systems` Investigation (lines 87–118)
- No drift detected.

### §5 Absent Canonical Domains in V5 (lines 122–130)
- No drift detected.

### §6 Silent `"AI & Machine Learning"` Fallback Audit (lines 134–174)
- No drift detected. All Batch 1 removals ([pipeline.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/corpus/pipeline.py#L89), [candidate_corpus.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/candidate_corpus.py#L17-L27), [library.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/library.py#L186-L476)) and remaining Batch 2 targets ([library.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/library.py#L524-L554), [04-start-new-chat.js](file:///home/pratay-karali/Desktop/archipelago/host_inference/ui/js/04-start-new-chat.js#L240), [chat-operations.html](file:///home/pratay-karali/Desktop/archipelago/host_inference/ui/fragments/chat-operations.html#L121-L145), [library.html](file:///home/pratay-karali/Desktop/archipelago/host_inference/ui/library.html#L713-L925), [academic_graph.html](file:///home/pratay-karali/Desktop/archipelago/host_inference/ui/academic_graph.html#L242-L264), [evidence_selection.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/engine/evidence_selection.py#L95-L111), [suggestions.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/engine/suggestions.py#L44-L205), [graph.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/graph.py#L36-L59)) match observed source code.

---

## 3. [REMEDIATION_BASELINE.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_BASELINE.md)

### §1 Source Control & Rollback State (lines 12–25)
- **Pre-Batch-1 anchor vs. current `HEAD` (lines 17, 21):** Recorded as `Local HEAD: fe059e0...` with `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md` untracked before Batch 1 edits, while §5.2 (`L101`) was later updated to reference `Batch 1 sigir/vercel-layout-v1`. Current `HEAD` in [.git/logs/HEAD](file:///home/pratay-karali/Desktop/archipelago/.git/logs/HEAD#L278-L281) is `c5dc90e` (4 commits ahead of `fe059e0`).

### §2 Hugging Face Release Revisions (lines 28–37)
- **Stale `RELEASE_VERIFIER_FULL.json` counts (line 36):** Reports `RELEASE_VERIFIER_FULL.json` as `PASS=10 UNKNOWN=0 FAIL=0 exit_code=0` with "unreachable `doc_drift` check". In [RELEASE_VERIFIER_FULL.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json#L1-L77), the file was regenerated after `b996491` fixed `check_sums` in [hf_release_verify.py](file:///home/pratay-karali/Desktop/archipelago/scripts/ops/hf_release_verify.py#L292-L298) and now contains `12` checks: `PASS=10`, **`UNKNOWN=2`** (`doc_drift` on `README.md` for both repos), `FAIL=0`, `exit_code=0`.

### §3 Local Corpus, Graph, and Evaluation Artifact Checksums (lines 40–55)
- No drift detected.

### §4 Verified Corpus, Rights, Graph, Domain & Evaluation Baseline Counts (lines 58–85)
- **Inaccurate Day-6 response-mode observation count (line 82):** States `12 defined, 9 observed, 3 not observed | Modes 5, 8, and 10 were never emitted in day6_golden_queries.json`. In [day6_golden_queries.json](file:///home/pratay-karali/Desktop/archipelago/docs/reports/cleansing/day6_golden_queries.json#L27-L36), case `n = 3` emitted `observed_mode: 8` (`template: "T7"`), so **10** modes were observed and only **2** (**`5` and `10`**) were never emitted.

### §5 CI, Deployment & Database Baseline (lines 88–104)
- No drift detected (`§5.1` is explicitly scoped to `c5e0012` / `GA_GB_GD_RECEIPT.md`; `§5.2` matches `.vercel/repo.json` and `VERCEL_DEPLOYMENT_VERIFICATION.md`).

---

## 4. [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md)

### §1 Live Vercel Deployment Identity (`archipelago-sigir`) (lines 10–31)
- No drift detected against local config ([vercel.json](file:///home/pratay-karali/Desktop/archipelago/vercel.json#L3-L33), [.vercel/repo.json](file:///home/pratay-karali/Desktop/archipelago/.vercel/repo.json#L1-L11), [host_inference/app.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/app.py), [host_research/app.py](file:///home/pratay-karali/Desktop/archipelago/host_research/app.py)).

### §2 Live HTTP Connectivity & Library Endpoint Telemetry (lines 34–42)
- No drift detected against route contracts ([pages.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/pages.py#L115-L178), [library.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/library.py#L212-L342), [middleware.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/middleware.py#L263-L268), [security.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/security.py#L72)).

### §3 Supabase Database Verification (lines 45–53)
- No drift detected (`edokbtmhztkhndmxetpy.supabase.co` matches [host_research/app.py](file:///home/pratay-karali/Desktop/archipelago/host_research/app.py#L28) and [middleware.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/middleware.py#L57)).

### §4 Remaining Actions for Batch 2 / Phase G3 (lines 56–59)
- No drift detected.

---

## 5. [SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md](file:///home/pratay-karali/Desktop/archipelago/docs/sigir/SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md)

### §1 Verified Baseline Snapshot & Discrepancy Ledger (lines 18–43)
- **Self-contradictory `RELEASE_VERIFIER_FULL.json` summary (line 29):** Reports `PASS=10 UNKNOWN=0 FAIL=0 exit_code=0` immediately followed by `(12 recorded checks: 10 PASS, 2 UNKNOWN doc_drift on README.md)`. [RELEASE_VERIFIER_FULL.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json#L1-L77) has `UNKNOWN=2`, not `UNKNOWN=0`.
- **Inaccurate Day-6 unemitted mode count (line 39):** Claims `9/12 modes observed (modes 5, 8, 10 never emitted)`. [day6_golden_queries.json](file:///home/pratay-karali/Desktop/archipelago/docs/reports/cleansing/day6_golden_queries.json#L27-L36) emitted `observed_mode: 8` on case `n = 3` (`10/12` observed; only `5` and `10` never emitted).
- **Stale Vercel SHA & workspace-absent V5 claims (line 42):** Lists `Vercel deployed commit SHA (403 under sigir1)` and `V5 counts not in workspace (18 curriculum+subdomains, 20 raw labels, 1,607 Distributed Systems staged unmapped — user-reported)` as `UNKNOWN`. In fact:
  1. [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L10-L30) resolved the live `sigir1` deployment (`release_sha = 10773fbeb9ec67fa855f8ad718fcd006b1288b1f`, `dpl_GQYKdvMiGFPd76Sr675gLiP42v62`); `403` applies only to the legacy `team_MYgmprJMXuVV1rVJEaZxbOPr` project.
  2. The `20` V5 raw release labels and `1,607` staged `Distributed Systems` passages are present in the workspace in [provenance_v5.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/provenance_v5.json#L133-L469) (`Distributed Systems` at `L352-L360`).

### §2 D14–D18 Roadmap Audit (lines 46–103)
- **Inaccurate Day-6 mode count (§2.1 #2, line 60 & §2.2 `Phase 4`, line 96):** Repeats `9 observed; modes 5, 8, 10 never emitted` / `3 / 12 response modes never observed`; actual is `10` observed and `2` (`5`, `10`) never emitted in [day6_golden_queries.json](file:///home/pratay-karali/Desktop/archipelago/docs/reports/cleansing/day6_golden_queries.json#L27-L36).
- **Domain scheme count inconsistency (§2.1 #5, line 75):** States `Four conflicting domain schemes exist`, whereas [DOMAIN_NORMALIZATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/DOMAIN_NORMALIZATION_SPEC.md#L24-L32) and §3.2 (`L122`) of this document identify **five** (counting the ad-hoc runtime maps in `graph.py`, `evidence_selection.py`, and `candidate_corpus.py`).
- **Minor `CC-BY-4.0` count/passage pairing (§2.1 #5, line 82):** Writes `62 pure CC-BY-4.0 sources (11,830 CC-BY-4.0 passages ...)`. Per [SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md#L15-L193), `11,830` is the total across all `63` passage-labeled `CC-BY-4.0` sources including `WATT-ENG-DBDESIGN-2014` (`184` passages with conflicting `CC-BY-NC-SA-3.0` evidence); the `62` pure `CC-BY-4.0` sources sum to `11,646` passages.
- **Stale Vercel SHA (§2.2 `Phase 11–12`, line 102):** States `Deployed Vercel SHA = UNKNOWN` (`403 under sigir1`), superseded by [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L10-L25).

### §3 Runtime Surface Verification Matrix & Technical Checklists (lines 106–151)
- **Workspace-absent V5 claim (§3 intro & §3.1 row 1, lines 108, 114):** Marks `20 V5 raw labels, 1,607 Distributed Systems staged unmapped` as `user-reported (UNKNOWN in workspace)`, even though [provenance_v5.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/provenance_v5.json#L133-L469) is checked into the workspace with those measured values.
- **Wrong filename for `CATALOG_DOMAINS` (§3.2, line 122):** Cites `part05_payload.py:L39-L47 (7 Pearson strings)`. `part05_payload.py` does not exist; the `7` `CATALOG_DOMAINS` strings are at [library_catalog_api.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/inference/library_catalog_api.py#L39-L47).
- **Incorrect `/api/page-view` auth claim (§3.4, line 142):** States `middleware.py:L205-L207 gates /read, /open/, /papers/, /pdfs/ under auth while /api/page-view remains public.` In [config.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/config.py#L32-L50), `/api/page-view` is absent from `PUBLIC_API` (and `PUBLIC_API_PREFIXES = ()`), so under [middleware.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/middleware.py#L263-L297) (`_is_protected_api`), `/api/page-view` is also auth-gated whenever `ctx.auth.required()` is true.

### §4 SIGIR 2027 6-Axis Readiness Checklist (lines 154–269)
- **Ambiguous `citations.py:L129` reference (§4 Axis 3 `GRAPH-02`, line 201):** The `REQUIRES` orientation comment (`target -> prerequisite`) is at [archipelago/inference/citations.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/inference/citations.py#L129) and [part01_evidence.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/inference/citations/part01_evidence.py#L109), whereas [host_inference/engine/citations.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/engine/citations.py#L129) line 129 is `item["external_url"] = ""`.
- **Stale Vercel concept & SHA parity (§4 Axis 4, lines 211, 230):** Line 211 cites `537 hosted vs 610 local concepts`, and line 230 states `deployed SHA currently UNKNOWN`. [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L23-L38) records the live SIGIR deployment at `concepts: 631` (`graph_version: 939cc30a68cb`) and `release_sha: 10773fbeb9ec67fa855f8ad718fcd006b1288b1f`.
- **Minor stream framing detail (§4 Axis 4 `D17-01`, line 214):** Lists `\n[STREAM_META:...]\n`, whereas [chat.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/chat.py#L808-L844) emits `f"{prefix}[STREAM_META:{json.dumps(tmeta)}]{suffix}"` without forced newlines (unlike `STREAM_MARKER = "\n[STREAM_START]\n"` at `L56` and `"\n[STREAM_DONE]\n"` at `L871,L875`).

### §5 PaperOrchestra (`google-research/paper-orchestra`) D16–D18 Pipeline (lines 272–355)
- **Stale Vercel SHA (§5.1 row 14, line 313 & §5.4 `D16.2`, line 351):** Repeats `Vercel SHA (UNKNOWN)` / `Vercel SHA=UNKNOWN`, superseded by [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L23-L25) (`10773fbeb9ec67fa855f8ad718fcd006b1288b1f`).
