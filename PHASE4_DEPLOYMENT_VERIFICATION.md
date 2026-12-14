# PHASE 4 DEPLOYMENT VERIFICATION REPORT (Part 6.4)

**Target URL:** `https://archipelago-sigir.vercel.app/`  
**Deployment policy enforced:** Read-only inspection only. **NO Vercel deployment, environment change, or production modification occurred during Phase 4.**

## 1. Observed Live Endpoint Receipts (Verified Pre-Batch-3 Live State)

| Endpoint | HTTP Status | Observed Live Response / Parity | Parity & Limitations |
|---|---:|---|---|
| `GET /api/research/version` | `200` | `git_commit_sha=8fe79e14bb291ffd6ecd62eaf47e9c8feedfe5f9`, `corpus_release_id=460654496f423d88`, `hf_library_revision=0bd19a9b…`, `hf_graphier_revision=3aa89d88…` | Matches Phase 0–3 pinned HF & release manifest (`8fe79e14` precedes Phase 4 local security/contract commits `a75f228`+ until owner authorizes deploy). |
| `GET /api/research/health` | `200` | `deployment_parity_verified=true`, `evidence_eligible=false`, `graph_qualified=false` | Correctly flags `0` serving-eligible V5 passages & `0` accepted semantic edges. |
| `GET /api/library/data` | `200` | `open_access_only=true`, `113` catalog rows, `0` Koha keys | Live matches commit `8fe79e14`. |
| `GET /api/catalog/all` | `401` | `Unauthorized` (unauthenticated) | **NOT TESTED authenticated** (no owner-supplied test session cookie/credentials used or stored). |
| `POST /api/chat` | **NOT TESTED** | Unverified live without authorized test preview session | Streaming safety & Part 6.1 contract fields added locally in Batch 3 (`test_d14_streaming_auth.py` covers mocked streaming locally; live Vercel deploy awaits Stop Gate 6 owner authorization). |

**Stop Gate 6 Status:** Deployment promotion remains **BLOCKED** pending owner review of Batch 3 fixes and explicit authorization to deploy & test `/api/catalog/all` + `/api/chat` with an approved preview test account.
