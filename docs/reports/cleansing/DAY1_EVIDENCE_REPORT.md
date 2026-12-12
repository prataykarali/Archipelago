# Day 1 Evidence Report — chat unstuck + provider inference

**Commit:** `19e1129` · **Branch:** `sigir/vercel-layout-v1` · **Gate:** `scripts/cleansing/day1_gate.py`
**Raw results:** `docs/reports/cleansing/day1_gate_results.json` · **Verdict: PASS (31 cases, 0 failures)**

## Root cause of the reported bug

`host_inference/engine/answer.py` computed `provider_ttft_ms` from `wait_started` (line 939), but the
salvage commit `17cc8d5` had deleted the `wait_started = time.perf_counter()` assignment while
rewriting the first-token budget block. **Every request raised `NameError: name 'wait_started' is not
defined` before yielding a single byte**, so the client never received `[STREAM_START]` and waited
forever. This — not the provider APIs — is what made the chat appear stuck and the AI unresponsive.

Two independent defects were also fixed: (1) citation prep ran *outside* the generator's `try`, so any
failure there produced a silently empty stream; (2) `NVIDIA_ACTIVE_FALLBACK_MODEL` was identical to
`NVIDIA_DEFAULT_MODEL`, so the retired-model retry could never fire.

## Providers and models

| | Value |
|---|---|
| NVIDIA primary | `nvidia/nemotron-3.5-lightning-30b-a3b` |
| NVIDIA fallback | `mistralai/mistral-large-4-1t-a52b` (different vendor family) |
| Primary != fallback | **True** |
| XKIRO model | `cohere/command-a` (present in live `/v1/models`, 147 models) |

Retired-model failover, proven by actual request sequence:
`models_requested = [
"nvidia/nemotron-3-super-120b-a12b",
"mistralai/mistral-large-4-1t-a52b"
]`

`google/gemma-3-12b-it` was rejected as the fallback: `GET /v1/models` lists it, but
`POST /v1/chat/completions` answers **404**. Model listing is not proof of chat capability.

## Message latency (20 live messages, real providers)

min 7 ms · median 13735 ms · max 19398 ms

## Classifications

- **complete**: 28
- **generator_error_framed**: 2
- **http_401**: 1

`generator_error_framed` (2) and `http_401` (1) are the deliberately injected cases; no unintended error
classification occurred.

## All cases

| Case | Classification | ms | bytes | answer chars |
|---|---|---:|---:|---:|
| msg_01 | complete | 11076 | 22454 | 3206 |
| msg_02 | complete | 9378 | 23069 | 3777 |
| msg_03 | complete | 7 | 6647 | 1279 |
| msg_04 | complete | 13641 | 20219 | 3328 |
| msg_05 | complete | 5098 | 9456 | 1389 |
| msg_06 | complete | 15768 | 9447 | 2797 |
| msg_07 | complete | 327 | 4972 | 777 |
| msg_08 | complete | 18427 | 8559 | 3291 |
| msg_09 | complete | 597 | 4968 | 826 |
| msg_10 | complete | 17104 | 16318 | 3367 |
| msg_11 | complete | 15252 | 23348 | 3894 |
| msg_12 | complete | 803 | 4974 | 804 |
| msg_13 | complete | 18719 | 14545 | 3903 |
| msg_14 | complete | 14018 | 21990 | 3765 |
| msg_15 | complete | 13829 | 23651 | 4905 |
| msg_16 | complete | 14695 | 14559 | 4650 |
| msg_17 | complete | 569 | 4965 | 803 |
| msg_18 | complete | 13921 | 10788 | 2240 |
| msg_19 | complete | 847 | 5012 | 817 |
| msg_20 | complete | 19398 | 20805 | 5359 |
| fault_citation_sanitisation | generator_error_framed | 97 | 91 | 0 |
| fault_generator_exception | generator_error_framed | 14522 | 9818 | 1585 |
| auth_required_no_token | http_401 | 2 | 95 | 0 |
| provider_xkiro | complete | 8775 | 12355 | 1088 |
| provider_nvidia | complete | 7073 | 4966 | 796 |
| failover_retired_model | complete | 8798 | 16774 | 1286 |
| repeat_1 | complete | 10109 | 8824 | 3708 |
| repeat_2 | complete | 2 | 8427 | 3477 |
| repeat_3 | complete | 1003 | 8427 | 3477 |
| repeat_4 | complete | 1003 | 8427 | 3477 |
| repeat_5 | complete | 1004 | 8427 | 3477 |

## Required test matrix

| Requirement | Result |
|---|---|
| Normal response completion | PASS — 20/20 `complete` |
| Streaming token delivery | PASS — `[STREAM_START]` present on every live case |
| Citation sanitisation failure | PASS — framed, `[STREAM_DONE]`, 91 B, 97 ms |
| Generator exception | PASS — framed, `[STREAM_DONE]` |
| `[STREAM_DONE]` delivery | PASS — 100 % of 200-status responses |
| NVIDIA failure → fallback | PASS — retired model attempted, fallback answered |
| XKIRO provider operation | PASS — `complete`, 12 355 B |
| Auth + pre-send cleanup | PASS — 401 in 1.5 ms, no stream, no hang |
| Repeated requests / stream termination | PASS — 5/5 terminated; 2 served from cache |
| Client-side error handling | **NOT EXECUTED** — see blockers |

## Credential safety

- Keys live only in `.env` + `host_inference/.env` (`chmod 600`, git-ignored via `.gitignore:134` and `host_inference/.gitignore:2`).
- `.venv/` is git-ignored (`.gitignore:2`).
- Scanned every new artifact (`day1_gate_results.json`, `day1_gate.py`): **no credential strings**.
- The gate prints provider host + model ids only; no headers, no tokens, no screenshots.
- No secret appears in any of the commits on this branch.

## Changed files (this gate)

| File | Change |
|---|---|
| `host_inference/engine/answer.py` | restore `wait_started` (line-neutral) |
| `host_inference/engine/llm.py` | fallback → `mistralai/mistral-large-4-1t-a52b`; `PROVIDER_MODEL_RETIRED_STATUS_CODES` |
| `scripts/cleansing/day1_gate.py` | new reproducible gate |
| `docs/reports/cleansing/day1_gate_results.json` | raw evidence |

## Remaining blockers

1. **Client-side / browser leg not executed.** Playwright is not installed and no browser E2E ran, so
   "client-side handling of errors" and the §14 video-continuity check remain unverified.
2. **Day 1c not done:** the pre-send auth flag in `08-send-message.js` / `08-stream-cleanup.js` is not
   yet time-bounded. The server now always terminates, so a hang requires a client-side failure too.
3. **`keploy` not used.** Not installed; needs a privileged eBPF/Go capture harness and a running server.
   No claim is made about it. The route-level gate above covers the same message→response contract.
4. **Quality gate still red on pre-existing debt** (ruff lint/format, 3 size overruns unrelated to this work).
   No additional debt was ratcheted; `answer.py` stayed within baseline.
