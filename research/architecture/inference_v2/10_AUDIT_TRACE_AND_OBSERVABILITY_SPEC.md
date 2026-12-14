# 10. Audit Trace and Observability Specification

- Durable JSONL trace writer per request emitting structured timing, `corpus_release_id`, selected mode, `sufficiency_state`, `verified_hops`, cited passage IDs, downgrade events, and `lexical_entailment_proxy_v1` statistics.
- **Credential & Secret Scrubbing:** Strips bearer tokens, API keys (`sk-*`, `hf_*`, `xai-*`, `nvapi-*`), cookies, and user emails before persisting audit records.
- Traces remain bounded and exclude private verbatim passage bodies where corpus policy restricts storage.
