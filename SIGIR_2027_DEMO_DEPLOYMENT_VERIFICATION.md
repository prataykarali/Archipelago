# SIGIR 2027 DEMO DEPLOYMENT VERIFICATION (`https://archipelago-sigir.vercel.app/`)

**Deployment Date (UTC):** 2026-12-14  
**Project / Team:** `sigir1 / archipelago-sigir` (`prj_BjRCpNfUItbG8BO26CIQbPhP1oi9`)  
**Canonical Research URL:** `https://archipelago-sigir.vercel.app/`  
**Immutable Alias Snapshot:** `https://archipelago-sigir-21jhk63ot-sigir1.vercel.app`  
**Deployed Commit SHA (manifest pin):** `5740223` (`release_manifest.json` pinned to code commit `771ab7151167a160587a955b8fe4f0f67125ec12`)  
**Branch Isolation:** Deployed from a clean `git archive HEAD` export on `sigir/vercel-layout-v1`. `origin/session3-stable` (`4c8f6e901fd6a70a01ce085d9581795e681e7a95`), `codex/blue-research-v2`, `blue.vercel.app`, pinned HF `main`/`sigir2027-layout-v1`, and frozen evaluation instruments were **not** touched.

## 1. Live HTTP Endpoint Verification Receipts

| Endpoint | HTTP | Verified Details |
|---|---:|---|
| `GET /` | `200` | `17,272` B, `0` UEM/IEM/Pearson leaks, `<link rel="canonical">`, `og:title`/`og:description` |
| `GET /robots.txt` | `200` | `222` B (`Allow: /`, `/library`; `Disallow: /login`, `/chat`, `/research`, `/api/`, etc.) |
| `GET /assets/iem-logo.png`, `/assets/uem-logo.png` | `404` | Legacy institutional logos blocked in `open_access` profile |
| `GET /api/research/version` | `200` | `git_commit_sha=771ab715…`, `manifest_commit_sha=771ab715…`, `corpus_release_id=460654496f423d88`, `open_access_only=true`, `Library_books@0bd19a9b…`, `graphier@3aa89d88…`; `X-Robots-Tag: noindex, nofollow`, `CDN-Cache-Control: no-store` |
| `GET /api/research/health` | `200` | `deployment_parity_verified=true`, `evidence_eligible=false`, `graph_qualified=false`, `dev_staged_passages=13504`, `quarantined_passages=9848`, `accepted_semantic_edges=0` |
| `GET /api/chat/suggestions` | `200` | `corpus_transparency` block present (`364` legacy vs `23,352` V5 candidate); Protected 50Q `Q45` absent (`q45_absent=true`) |
| `GET /api/library/data` | `200` | `open_access_only=true`, `113` open-access catalog entries, `distributed_systems=3` isolated, `unknown=3`, `0` Koha keys |
| `GET /login` / `/chat` / `/library` (unauth) | `200` | Auth gate redirects `/library` & `/chat` to `/login` (`11,993` B, `0` UEM/IEM/Pearson leaks, `noindex`, `X-Robots-Tag: noindex, nofollow`) |
| `GET /api/graph/hubs`, `/papers/...` (unauth) | `401` | Fail-closed auth enforced; authenticated end-to-end `/library`, `/chat`, `/api/graph/hubs`, `/papers/<id>` UI & streaming checks await owner login in browser pane |

## 2. Live Browser Subagent Verification (`BROWSER_HOST_FACTS`)

- Verified `https://archipelago-sigir.vercel.app/` (`visited_origins: https://archipelago-sigir.vercel.app`, screenshot `/home/pratay-karali/.gemini/antigravity/brain/7d8b48c4-2805-4dd7-8a1e-6309dea36642/browser_evidence/11b4ecc3-df6d-4611-bed7-8153275c6a72/final_step_10.png`): `13` requests / `0` failures, `0` matches for `uem`/`iem`/`pearson`, all `6` open-access bar links visible (`HF Library_books`, `HF graphier`, `arXiv`, `ACL Anthology`, `OpenAlex`, `Research Health`).
- Verified auth-redirect behavior on `/library` -> `/login?next=/library` (`0` institutional leaks on `/login`). Note: `/robots.txt` allows `/library` even though unauthenticated `/library` currently redirects to `/login`.

## 3. Honest Research Completion Gate (SIGIR 2027 Is NOT Done Until Completed)

All software, deployment parity, security hardening, and blinded handover infrastructure is live/committed locally, **but** scientific readiness for SIGIR 2027 remains **NOT COMPLETE / CONDITIONALLY READY FOR HUMAN TESTING** until:
1. Human reviewers (`REV-A-2026`, `REV-B-2026`, `ADJ-2026`) execute Track A (`864` slots) & Track B (`92` queries) + construct a $\ge 160$-query V5-grounded cohort (`>0` accepted edges & human-gold metrics).
2. Owner Decisions A–D ratify `Distributed Systems`, `Information Retrieval`, `Statistics`, `DSA_Discrete_Mathematics`, `10,044` identity backfills, `4` edition-drifted books + `18` unmanifested sources, and the `19` rights holds + `43` declared-only PDFs.
3. Authenticated live UI smoke test on `/library`, `/chat`, `/academic/graph`, and `/papers/<id>` passes with an owner-signed-in session.
