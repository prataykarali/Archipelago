# 13. OWASP LLM Security Hardening Specification (Workstream D)

Addresses audited LLM01-LLM09 findings:
- **System-vs-Data Separation:** Move instruction wrappers out of mutable user JSON payloads into dedicated `system` messages; fence retrieved context (`<retrieved_evidence>`).
- **Indirect Injection Sanitization:** Detect/neutralize instruction-override patterns inside retrieved text before prompt assembly (`llm.py` / `middleware.py`).
- **Allowlist Markdown Sanitization:** Replace fragile regex denylist in `01--hide-welcome-with-transitio.js` with strict tag/attribute allowlist blocking `javascript:`, `data:`, inline `on*` handlers, `<script>`, `<iframe>`, `<object>`, `<embed>`.
- **CSRF & Rate-Limiter Hardening:** Validate `Origin`/`Referer` and custom header checks on state-changing routes (`middleware.py`), and replace `.clear()` eviction at `4096` keys with bounded `OrderedDict` LRU eviction (`security.py`).
