# 14. Privacy and Data Governance Specification (Workstream D)

- **Egress PII Redaction:** Redact emails, phone patterns, bearer tokens, and institutional student IDs from `query` / `previous_answer` prior to external LLM provider dispatch (`llm.py`).
- **Complete History Erasure (`DELETE /api/chat/history`):** Clear database history plus linked cache entries and user session hooks cleanly.
- **Compliance Labeling:** Legal compliance with DPDP / GDPR / institutional privacy policies is explicitly marked **`UNVERIFIED / REQUIRES_FORMAL_REVIEW`**.
