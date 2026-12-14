# 09. Concurrency, Cache & Streaming Specification

1. **Per-Request Graph & Context Isolation:** Eliminate shared mutable `self.graph._query` state in `pipeline.py` and `answer.py`; pass request-scoped `PipelineContext` across I1-I9.
2. **Real-Time Stage Events:** Emit `[STAGE_EVENT:{"stage": ..., "status": ...}]` inline from Flask's `Response(stream_with_context(generate()))` loop so UI progress reflects real execution stages.
3. **Release-Bound Cache Key:** Update `cache_service.py` key derivation to include `(corpus_release_id, policy_version, response_policy_version, manifest_sha, role_scope, normalized_query)` plus explicit `fresh_run=True` cache bypass flag (solving stale first-turn suggestion cache replay).
