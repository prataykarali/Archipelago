# CORPUS RECOVERY BASELINE (Phase 0, read-only)

Captured 2026-12-14 ~07:30 IST.

## Git
- Branch `sigir/vercel-layout-v1`, HEAD `a17b683` (manifest pin). Code commit `8fe79e1`. Working tree clean at capture time except the new reports.
- `git rev-list --left-right --count origin/sigir/vercel-layout-v1...HEAD` → `0 50`: the local branch is 50 commits ahead of origin and unpushed. Rollback tags: `multiday-pre-stage0` (b1cc3f3), `stabilization-pre-9ee97ab`, `sigir-day*`.
- `origin/session3-stable` and `codex/blue-research-v2` not touched.

## Live deployment (`https://archipelago-sigir.vercel.app`)
| Receipt | Value |
|---|---|
| `/api/research/version` `git_commit_sha` | `8fe79e14…` (matches code commit) |
| corpus_release_id | `460654496f423d88` |
| HF Library_books / graphier (pinned) | `0bd19a9b…` / `3aa89d88…` |
| HF candidate branch `sigir2027-verified-v5-1` | `1a6fb1f4…` / `57b2e793…` (not served) |
| `/api/research/health` | app healthy, `deployment_parity_verified=true`, `evidence_eligible=false`, `graph_qualified=false` |
| V5 status in health | 13,504 dev-staged; 9,848 quarantined; 0 evidence-qualified; 0 serving-eligible; 0 accepted edges |
| `/api/health` | active chat corpus `corpus_v4_3_minimum_retest_candidate`, 364 passages / 7 docs, sha `9fef26a6…` |
| runtime graph | fixture, 631 concepts (`939cc30a…`) |
| `/api/catalog/all` | 401 without a session (auth enforced; not tested authenticated here) |

## Active data actually loaded by the live app
- Chat retrieval + homepage knowledge areas: legacy `corpus_v4_3` (364 passages).
- Library page / `/api/library/data`: `SOURCE_MASTER_REGISTRY`-derived fixture (`host_inference/fixtures/v5_open_catalog_summary.json`), 105 declared PDFs + 8 other catalogue rows = 113.
- Graph: isolated 631-concept fixture, not the V5 Kùzu graph.

## Frozen instrument hashes (verified unchanged)
Day-6 36Q `50166f16…`, D10 36Q `c10a7da5…`, protected 50Q `9e394309…` (see `CURRENT_STATE_BASELINE.md` for the rest).

## Not verified here
Drive/Colab contents (UNKNOWN), authenticated `/api/chat`, and the production deployment identity (deliberately not touched).
