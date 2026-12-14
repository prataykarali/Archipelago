# 15. Reliability and Resilience Specification (Workstream D)

- **Per-Provider Circuit Breaker:** Track consecutive upstream failures/timeouts in `llm.py`; trip to `OPEN` for cooldown window, then `HALF_OPEN` probe.
- **Bounded Transient Retries:** Retry idempotent 429/502/503/timeout responses with jittered backoff before tripping breaker.
- **Honest Readiness vs Liveness:** `/api/health` reports process liveness; `/api/readiness` (`analytics.py` / health routes) inspects circuit state, corpus index load, and required manifest integrity, returning degraded (`503`) when primary dependencies fail.
