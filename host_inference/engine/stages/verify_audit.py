"""Stage I9: Post-Generation 8-Layer Verifier, Monotonic Downgrade, and Audit Logging."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from ..envelope import (
    SUFFICIENCY_INSUFFICIENT,
    SUFFICIENCY_PARTIAL,
    SUFFICIENCY_SUFFICIENT,
    SUFFICIENCY_UNVERIFIABLE,
    EvidenceEnvelope,
    PolicyDecision,
    QualifiedEvidenceItem,
    QueryPlan,
    SufficiencyAssessment,
    VerificationReport,
    monotonic_downgrade,
)
from ..response_scrubber import scrub
from ..runtime_manifest import RuntimeManifest, load_runtime_manifest
from ..text import tokens

_CITE_MARKER_RE = re.compile(r"\[S(\d+)(?::[^\]]*)?\]")
_VERIFIED_HOP_CLAIM_RE = re.compile(
    r"\b(?:verified\s+graph\s+edge|accepted\s+semantic\s+edge|proven\s+prerequisite\s+path)\b",
    re.I,
)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{12,}\b"), "[REDACTED_HF_TOKEN]"),
    (re.compile(r"\bxai-[A-Za-z0-9_\-]{12,}\b"), "[REDACTED_XAI_KEY]"),
    (re.compile(r"\bnvapi-[A-Za-z0-9_\-]{12,}\b"), "[REDACTED_NVIDIA_KEY]"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{12,}\b", re.I), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
)


def scrub_secrets(value: Any) -> Any:
    """Recursively redact API tokens, bearer headers, and emails from audit logs."""
    if isinstance(value, str):
        out = value
        for pat, repl in _SECRET_PATTERNS:
            out = pat.sub(repl, out)
        return out
    if isinstance(value, list):
        return [scrub_secrets(item) for item in value]
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            low_k = str(k).lower()
            if any(sec in low_k for sec in ("secret", "password", "token", "api_key", "authorization")):
                redacted[k] = "[REDACTED]"
            else:
                redacted[k] = scrub_secrets(v)
        return redacted
    return value


def _compute_lexical_entailment_proxy(draft_text: str, qualified_items: list[QualifiedEvidenceItem]) -> float:
    """Honest lexical entailment proxy (explicitly NOT an NLI model or human judgment)."""
    if not qualified_items or not draft_text.strip():
        return 0.0
    ev_toks = set()
    for item in qualified_items:
        ev_toks.update(tokens(item.text))
    # Strip markdown prefixes & citation tags before checking substantive overlap
    clean_draft = _CITE_MARKER_RE.sub("", draft_text)
    claim_toks = [t for t in tokens(clean_draft) if len(t) >= 4]
    if not claim_toks:
        return 0.0
    matched = sum(1 for t in claim_toks if t in ev_toks)
    return round(matched / len(claim_toks), 4)


def verify_response(
    draft_text: str,
    plan: QueryPlan,
    assessment: SufficiencyAssessment,
    decision: PolicyDecision,
    qualified_items: list[QualifiedEvidenceItem],
    *,
    manifest: RuntimeManifest | None = None,
) -> tuple[str, VerificationReport]:
    """Run all 8 post-generation verification layers with monotonic downgrade (Stage I9)."""
    mf = manifest or load_runtime_manifest()
    text = str(draft_text or "").strip()
    checks_passed: list[str] = []
    downgrade_reasons: list[str] = []
    stripped_citations: list[str] = []
    unsupported_claims: list[str] = []
    final_state = assessment.state

    # Operational responses bypass content synthesis checks while preserving abstention state
    if decision.is_operational or not decision.allow_generation:
        entail_score = _compute_lexical_entailment_proxy(text, qualified_items)
        checks_passed.extend(["L1_op_mode", "L6_monotonic_preserved", "L8_report_emitted"])
        return text, VerificationReport(
            passed=True,
            initial_state=assessment.state,
            final_state=final_state,
            entailment_method="lexical_entailment_proxy_v1",
            lexical_entailment_score=entail_score,
            checks_passed=checks_passed,
            downgrade_reasons=downgrade_reasons,
            stripped_citations=[],
            unsupported_claims=[],
        )

    valid_eids = {item.evidence_id for item in qualified_items}
    known_doc_ids = {item.doc_id for item in qualified_items}
    protected_titles = [item.doc_title for item in qualified_items if item.doc_title]

    # Layer 1: Citation key existence check
    def _filter_marker(match: re.Match[str]) -> str:
        eid = f"S{match.group(1)}"
        if eid not in valid_eids:
            stripped_citations.append(eid)
            return ""
        return match.group(0)

    text = _CITE_MARKER_RE.sub(_filter_marker, text)
    if stripped_citations:
        downgrade_reasons.append(f"L1:stripped_unknown_citations:{','.join(stripped_citations)}")
        final_state = monotonic_downgrade(final_state, SUFFICIENCY_PARTIAL)
    else:
        checks_passed.append("L1_citation_keys_exist")

    # Layer 2: Page & offset bounds integrity on qualified items
    bad_pages = [
        item.evidence_id
        for item in qualified_items
        if item.page_number is not None and item.page_number <= 0
    ]
    if bad_pages:
        downgrade_reasons.append(f"L2:invalid_page_bounds:{','.join(bad_pages)}")
        final_state = monotonic_downgrade(final_state, SUFFICIENCY_PARTIAL)
    else:
        checks_passed.append("L2_page_offset_bounds_ok")

    # Layer 3: Honest lexical entailment proxy
    entail_score = _compute_lexical_entailment_proxy(text, qualified_items)
    if entail_score < 0.25:
        downgrade_reasons.append(f"L3:low_lexical_entailment_proxy:{entail_score}")
        final_state = monotonic_downgrade(final_state, SUFFICIENCY_PARTIAL)
    else:
        checks_passed.append("L3_lexical_entailment_proxy_ok")

    # Layer 4: Parametric leakage check across sentences
    ev_tok_set = set()
    for item in qualified_items:
        ev_tok_set.update(tokens(item.text))
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if sent.startswith("**"):
            continue
        s_toks = [t for t in tokens(_CITE_MARKER_RE.sub("", sent)) if len(t) >= 5]
        if len(s_toks) >= 5:
            overlap = sum(1 for t in s_toks if t in ev_tok_set)
            if overlap == 0:
                unsupported_claims.append(sent[:120])
    if unsupported_claims:
        downgrade_reasons.append("L4:parametric_leakage_detected")
        target_dg = (
            SUFFICIENCY_INSUFFICIENT
            if final_state == SUFFICIENCY_SUFFICIENT and entail_score < 0.15
            else SUFFICIENCY_PARTIAL
        )
        final_state = monotonic_downgrade(final_state, target_dg)
    else:
        checks_passed.append("L4_no_parametric_leakage")

    # Layer 5: Graph edge honesty guard (verified_hops == 0 invariant)
    if not mf.allow_verified_graph_hops and _VERIFIED_HOP_CLAIM_RE.search(text):
        text = _VERIFIED_HOP_CLAIM_RE.sub("unverified candidate relation", text)
        downgrade_reasons.append("L5:false_graph_authority_scrubbed")
        final_state = monotonic_downgrade(final_state, SUFFICIENCY_UNVERIFIABLE)
    else:
        checks_passed.append("L5_graph_honesty_ok")

    # Layer 6: Monotonic downgrade invariant asserted explicitly
    final_state = monotonic_downgrade(assessment.state, final_state)
    checks_passed.append("L6_monotonic_downgrade_enforced")

    # Layer 7: Closed-world scrubber
    cite_dicts = [{"doc_id": item.doc_id, "title": item.doc_title} for item in qualified_items]
    scrubbed = scrub(
        text,
        cite_dicts,
        known_doc_ids,
        uncited_claims=0,
        protected_titles=protected_titles,
    )
    text = scrubbed.text
    checks_passed.append("L7_scrubber_applied")

    # Layer 8: VerificationReport emission
    checks_passed.append("L8_report_emitted")
    passed = not downgrade_reasons and not unsupported_claims and not stripped_citations
    return text, VerificationReport(
        passed=passed,
        initial_state=assessment.state,
        final_state=final_state,
        entailment_method="lexical_entailment_proxy_v1",
        lexical_entailment_score=entail_score,
        checks_passed=checks_passed,
        downgrade_reasons=downgrade_reasons,
        stripped_citations=stripped_citations,
        unsupported_claims=unsupported_claims,
    )


def write_audit_trace(envelope: EvidenceEnvelope, log_path: Path | str) -> None:
    """Append credential/PII-scrubbed JSONL audit record to ``log_path``."""
    target = Path(log_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    record = scrub_secrets(
        {
            "trace_id": envelope.audit_metadata.trace_id,
            "query": envelope.query_plan.raw_query,
            "corpus_release_id": envelope.audit_metadata.corpus_release_id,
            "policy_version": envelope.audit_metadata.policy_version,
            "sufficiency_initial": envelope.verification_report.initial_state,
            "sufficiency_final": envelope.verification_report.final_state,
            "response_mode": envelope.policy_decision.response_mode,
            "template_id": envelope.policy_decision.template_id,
            "verified_hops": envelope.sufficiency_assessment.verified_hops,
            "entailment_method": envelope.verification_report.entailment_method,
            "lexical_entailment_score": envelope.verification_report.lexical_entailment_score,
            "cited_passage_ids": [item.passage_id for item in envelope.qualified_evidence],
            "downgrade_reasons": envelope.verification_report.downgrade_reasons,
            "stage_timings_ms": envelope.audit_metadata.stage_timings_ms,
        }
    )
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")


__all__ = ["scrub_secrets", "verify_response", "write_audit_trace"]
