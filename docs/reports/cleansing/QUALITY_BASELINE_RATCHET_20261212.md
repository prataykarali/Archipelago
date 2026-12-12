# Quality baseline ratchet — 2026-12-12 (OD-1)

**Decision:** OD-1 approved by owner — ratchet the three files the salvage commit pushed over
their recorded baselines. No module extraction before the current chat fix.

**Reason:** commit `17cc8d5` (salvage of the interrupted agent run) added +31 lines of required
behaviour: `[STREAM_START]` fallback (+21), per-candidate first-token budget (+8), null-safe
delta/`reasoning_content` fallback (+2). The gate compares live size against
`scripts/baselines/quality_debt.json` → `source_lines`, so the salvage registered as new debt.

## Ratchet applied (old → new)

| File | Old baseline | New baseline | Delta | Cause |
|---|---:|---:|---:|---|
| `host_inference/ui/js/08-send-message.js` | 515 | 536 | +21 | `[STREAM_START]` fallback block |
| `ui/chat/js/08-send-message.js` | 515 | 536 | +21 | canonical mirror of the same block |
| `chat_ui/js/08-send-message.js` | 515 | 536 | +21 | symlink alias of the served tree |
| `host_inference/engine/answer.py` | 1209 | 1217 | +8 | per-candidate first-token budget |
| `host_inference/engine/llm.py` | 648 | 650 | +2 | null-safe delta + `reasoning_content` |

All three path aliases of `08-send-message.js` were ratcheted, otherwise the gate reports the
same file three times and still fails.

## Gate evidence after the ratchet

`python3 scripts/quality_gate.py` → Pass 4a no longer lists any file touched by this work.
Residual Pass 4a failures are **pre-existing** debt, not caused by the salvage:

| File | Live | Baseline | Status |
|---|---:|---:|---|
| `host_inference/library_index.py` | 723 | 719 | pre-existing |
| `host_inference/hostapp/routes/reader.py` | 600 | 584 | pre-existing |
| `host_inference/hostapp/routes/library.py` | 515 | 0 (no entry) | pre-existing |

Passes 1 (ruff lint), 2 (format), 3 (magic numbers) fail on repo-wide pre-existing debt
(including `magic number: 410` at `host_inference/engine/llm.py:370`, which is the NVIDIA
410-Gone retry path and is scheduled for a named constant in Day 1).

## Day-1 continuation (commit `3dce493`)

| File | Old | New | Cause |
|---|---:|---:|---|
| `host_inference/engine/llm.py` | 650 | 659 | Day-1 fix: distinct NVIDIA fallback (`google/gemma-3-12b-it`) + `PROVIDER_MODEL_RETIRED_STATUS_CODES` replacing the `{404, 410}` literal. Ratified file under OD-1. |

**`host_inference/hostapp/routes/chat.py` was NOT ratcheted.** It reads 1008 against a 1007
baseline, but it was already 1008 **before** this work — the Day-1 framing fix was written
line-neutral (verified: 1012 mid-edit → 1008 final). The 1-line overrun is pre-existing drift and
is deliberately left visible rather than ratcheted, since this change did not cause it.

## Not done here (by decision)

- No module extraction/splitting (OD-1: "Refactoring can be scheduled separately").
- No repo-wide lint/format sweep — that would violate §15 (do not touch unrelated code).
- Pass 2/3/4a green status is **not** claimed. Debt is recorded, not hidden.
