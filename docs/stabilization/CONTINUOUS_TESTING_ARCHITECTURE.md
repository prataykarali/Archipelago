# Continuous Testing Architecture

**CI Workflow:** `.github/workflows/ci.yml` | **Active Branches:** `main`, `develop`, `sigir/vercel-layout-v1`

## 1. Test Layers & Separated Gate Model

| Layer | Purpose | Implementation | Current Verification Status |
| --- | --- | --- | --- |
| **Layer 0: Static Checks** | `ruff check`, `ruff format --check`, secret scan | `.github/workflows/ci.yml` | **PASS** across all Batch B+C Python files (repo-wide `1,137` baseline mypy errors remain tracked separately) |
| **Layer 1: Unit Tests** | Resolvers, citations, scrubbers, streaming auth, library/reader | `tests/unit/*.py` | **PARTIAL** — Targeted 9-file run (`88` items): `81` passed, `2` skipped, `5` pre-existing stale-UI/stream-marker drifts (`test_reader_gateway.py`, `test_host_inference_pages.py`) |
| **Layer 2: Integration Tests** | Pipeline & adapters | `tests/integration/*.py` | **KNOWN BASELINE FAILURES** (`4` pre-existing baseline failures in `STABILIZATION_BASELINE.md`) |
| **Layer 3: Contract Tests** | Research version/health/eval-suite APIs, Pearson auth/open-access, traversal, XSS/scrubbing, frozen SHA-256s | `tests/contract/test_stabilization_contracts.py` (`contract-tests` job) | **PASS (`5/5`)** |
| **Layer 4: Browser & UI Tests** | HTML shell routes, `/graph` redirect, preview Playwright smoke | `tests/browser/test_research_ui.py` | **OFFLINE PASS (`1/1` pass, `1` live Playwright skip locally)** |
| **Layer 5: Diagnostic & Gate Runners** | Continuous `36Q`, `24Q`, and `50Q` qualification gate | `tests/evaluation/{run_36q,run_24q,qualify_50q}.py` (`eval-qualification-gate` job) | **PASS AS DIAGNOSTIC GATES** (`50Q` gate enforces `NOT_QUALIFIED`) |

## 2. Reproducible Commands for Owner Testing
```bash
# 1. Layer 3 + Layer 4 contract & offline UI suites
ARCHIPELAGO_AUTH_REQUIRED=0 python3 -m pytest -q tests/contract/test_stabilization_contracts.py tests/browser/test_research_ui.py

# 2. Protected 50Q qualification gate (returns NOT_QUALIFIED without leaking raw 50Q items)
python3 -m tests.evaluation.qualify_50q

# 3. Day-6 36Q + D10 36Q local regression (writes timestamped JSON + MD under docs/stabilization/runs/)
python3 -m tests.evaluation.run_36q --environment local --suite both

# 4. Fresh 24Q gap-filling suite
python3 -m tests.evaluation.run_24q --environment local

# 5. Live Vercel Preview run (once Preview env vars & auth/bypass token are enabled)
python3 -m tests.evaluation.run_36q --environment preview --base-url https://archipelago-sigir-amqzlrmak-sigir1.vercel.app --suite day6
```

## 3. Dependency Note (`Goldfish Codebase Auditor`)
`tests/evaluation/qualify_50q.py` imports `yaml` (`PyYAML`). CI must ensure `PyYAML` is present explicitly in CI/runtime requirements rather than relying on transitive resolution.
