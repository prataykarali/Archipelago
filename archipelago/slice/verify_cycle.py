"""Contract 4 verification & synthesis cycle.

DRAFT (Model C) -> VERIFY (Model B) -> REVISE (Model C) -> RE-VERIFY (Model B)
-> [loop <= R] -> VALIDATE (Python) -> FULL | PARTIAL | ABSTAIN
"""

from __future__ import annotations

import json
import re
from typing import Any

from archipelago.slice.config import SliceConfig
from archipelago.slice.llm_client import CachedLLMClient
from archipelago.slice.verifier import ModelBVerifier, VerifierUnavailableError

MAX_TOKENS_DRAFT = 1024
MAX_TOKENS_REVISE = 1024
MAX_TOKENS_SYNTH = 768
MIN_QUOTE_WORD_MATCH = 3
MIN_DENSE_RELEVANCE_FLOOR = 0.35


def _draft_atomic_claims(
    cfg: SliceConfig,
    query: str,
    context_passages: list[dict[str, Any]],
    structured_refs: list[dict[str, Any]],
    llm: CachedLLMClient,
) -> list[dict[str, Any]]:
    """Step 1 (Model C): Draft atomic claims tagged with supporting passage IDs / structured refs."""
    system_prompt = (
        "You are drafting an evidence-grounded academic answer as ATOMIC CLAIMS (no prose yet).\n"
        "Use ONLY the provided PASSAGES and BIBLIOGRAPHIC_REFS.\n"
        "If the evidence does NOT answer the query (e.g. out-of-domain), return {\"claims\": []}.\n"
        "Each claim must have:\n"
        "- claim_id: string like 'c1', 'c2'\n"
        "- claim_text: one concise factual atomic statement\n"
        "- passage_ids: list of supporting passage_id strings from PASSAGES\n"
        "- structured_ref_ids: list of supporting record_id strings from BIBLIOGRAPHIC_REFS\n"
        "- quote: short exact verbatim substring (5-15 words) copied from one cited passage, or '' if bibliographic\n"
        "Return ONLY JSON: {\"claims\": [...]}"
    )
    user_payload = {
        "query": query,
        "passages": [
            {
                "passage_id": p["passage_id"],
                "doc_id": p["doc_id"],
                "page": p["physical_page"],
                "text": p["text"],
            }
            for p in context_passages
        ],
        "bibliographic_refs": [
            {
                "record_id": r["record_id"],
                "title": r["title"],
                "authors": r["authors"],
                "matched_entry": r["matched_entry"],
            }
            for r in structured_refs
        ],
    }
    data, _ = llm.chat_json(
        provider=cfg.model_c_provider,
        model=cfg.model_c,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
        max_tokens=MAX_TOKENS_DRAFT,
        role_label="model_c_draft_claims",
    )
    raw_claims = data.get("claims") if isinstance(data, dict) else []
    claims: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_claims or [], start=1):
        if not isinstance(item, dict) or not str(item.get("claim_text") or "").strip():
            continue
        claims.append(
            {
                "claim_id": str(item.get("claim_id") or f"c{idx}"),
                "claim_text": str(item["claim_text"]).strip(),
                "passage_ids": [str(x) for x in (item.get("passage_ids") or []) if str(x).strip()],
                "structured_ref_ids": [
                    str(x) for x in (item.get("structured_ref_ids") or []) if str(x).strip()
                ],
                "quote": str(item.get("quote") or "").strip(),
            }
        )
    return claims


def _revise_claims(
    cfg: SliceConfig,
    query: str,
    claims: list[dict[str, Any]],
    verifications: list[dict[str, Any]],
    context_passages: list[dict[str, Any]],
    llm: CachedLLMClient,
    round_num: int,
) -> list[dict[str, Any]]:
    """Step 3 (Model C): Drop/rewrite unsupported claims; keep only verifiable claims."""
    system_prompt = (
        "Revise the atomic claim set based on Model B verification feedback.\n"
        "Remove or conservatively rewrite any claim marked sufficient=false so every remaining claim "
        "is strictly entailed by the cited passages.\n"
        "Do NOT introduce unsupported facts.\n"
        "Return ONLY JSON: {\"claims\": [{\"claim_id\": str, \"claim_text\": str, "
        "\"passage_ids\": [str], \"structured_ref_ids\": [str], \"quote\": str}]}"
    )
    user_payload = {
        "query": query,
        "prior_claims": claims,
        "verification_feedback": verifications,
        "passages": [
            {"passage_id": p["passage_id"], "text": p["text"]} for p in context_passages
        ],
    }
    data, _ = llm.chat_json(
        provider=cfg.model_c_provider,
        model=cfg.model_c,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
        max_tokens=MAX_TOKENS_REVISE,
        role_label=f"model_c_revise_r{round_num}",
    )
    raw_claims = data.get("claims") if isinstance(data, dict) else []
    revised: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_claims or [], start=1):
        if not isinstance(item, dict) or not str(item.get("claim_text") or "").strip():
            continue
        revised.append(
            {
                "claim_id": str(item.get("claim_id") or f"c{idx}"),
                "claim_text": str(item["claim_text"]).strip(),
                "passage_ids": [str(x) for x in (item.get("passage_ids") or []) if str(x).strip()],
                "structured_ref_ids": [
                    str(x) for x in (item.get("structured_ref_ids") or []) if str(x).strip()
                ],
                "quote": str(item.get("quote") or "").strip(),
            }
        )
    return revised


def _synthesize_prose(
    cfg: SliceConfig,
    query: str,
    kept_claims: list[dict[str, Any]],
    llm: CachedLLMClient,
) -> str:
    """Synthesize coherent prose ONLY from verified, kept claims (after Model B verification)."""
    if not kept_claims:
        return (
            "Insufficient evidence in the indexed corpus to answer this query. "
            "Abstaining rather than fabricating unsupported claims."
        )
    system_prompt = (
        "Synthesize a concise, coherent answer using ONLY the verified claims below. "
        "Cite each supporting passage_id or record_id in brackets like [sha8::pN::offM]. "
        "Do NOT add any claim not present in VERIFIED_CLAIMS."
    )
    res = llm.chat(
        provider=cfg.model_c_provider,
        model=cfg.model_c,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps(
                    {"query": query, "verified_claims": kept_claims},
                    ensure_ascii=False,
                ),
            },
        ],
        max_tokens=MAX_TOKENS_SYNTH,
        role_label="model_c_synthesize_prose",
    )
    return res.content.strip()


def _python_validate_claims(
    kept_claims: list[dict[str, Any]],
    verifications_by_id: dict[str, dict[str, Any]],
    passages_by_id: dict[str, dict[str, Any]],
    structured_refs_by_id: dict[str, dict[str, Any]],
    threshold: float,
) -> dict[str, Any]:
    """Python validation: citation IDs, quote-match for passage_refs, metadata for structured_refs."""
    issues: list[str] = []
    validated_claims: list[dict[str, Any]] = []

    for claim in kept_claims:
        cid = claim["claim_id"]
        ver = verifications_by_id.get(cid)
        if not ver or ver["support_score"] < threshold or not ver["sufficient"]:
            issues.append(f"{cid}:failed_threshold_or_missing_verification")
            continue

        # 1) Passage citation ID resolution + quote match
        pids = claim.get("passage_ids") or []
        rids = claim.get("structured_ref_ids") or []
        resolved_pids = [pid for pid in pids if pid in passages_by_id]
        resolved_rids = [rid for rid in rids if rid in structured_refs_by_id]

        if not resolved_pids and not resolved_rids:
            issues.append(f"{cid}:no_resolvable_citations")
            continue

        quote_ok = True
        quote = " ".join(str(claim.get("quote") or "").split()).lower()
        if resolved_pids:
            # Skip quote-match ONLY for structured refs; passage refs must resolve & match quote/lexical overlap
            joined_passages = " ".join(
                " ".join(str(passages_by_id[pid]["text"]).split()).lower() for pid in resolved_pids
            )
            if quote:
                q_norm = re.sub(r"[^a-z0-9\s]", "", quote)
                p_norm = re.sub(r"[^a-z0-9\s]", "", joined_passages)
                quote_ok = q_norm in p_norm or (
                    sum(1 for w in q_norm.split() if len(w) > 3 and w in p_norm) >= MIN_QUOTE_WORD_MATCH
                )
            else:
                # Require non-trivial lexical overlap with cited passage when quote is empty
                c_words = {w for w in re.findall(r"[a-z0-9]+", claim["claim_text"].lower()) if len(w) > 3}
                p_words = set(re.findall(r"[a-z0-9]+", joined_passages))
                quote_ok = len(c_words & p_words) >= MIN_QUOTE_WORD_MATCH

        # Validate structured refs against bibliographic metadata fields
        sref_ok = True
        for rid in resolved_rids:
            sref = structured_refs_by_id[rid]
            if not (sref.get("title") and (sref.get("authors") or sref.get("doi") or sref.get("matched_entry"))):
                sref_ok = False

        if not quote_ok or not sref_ok:
            issues.append(f"{cid}:quote_or_metadata_validation_failed")
            continue

        validated_claims.append(
            {
                **claim,
                "passage_ids": resolved_pids,
                "structured_ref_ids": resolved_rids,
                "support_score": ver["support_score"],
                "contradiction_score": ver["contradiction_score"],
                "verifier_model": ver["verifier_model"],
            }
        )

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "validated_claims": validated_claims,
    }


def run_verification_cycle(
    cfg: SliceConfig,
    query: str,
    retrieval_out: dict[str, Any],
    passages_by_id: dict[str, dict[str, Any]],
    structured_refs_by_id: dict[str, dict[str, Any]],
    llm: CachedLLMClient,
    verifier: ModelBVerifier,
) -> dict[str, Any]:
    """Execute Contract 4 cycle with degraded-mode & empty-retrieval guards."""
    context_ids = list(retrieval_out.get("top_context_ids") or [])
    context_passages = [passages_by_id[pid] for pid in context_ids if pid in passages_by_id]
    srefs = [
        structured_refs_by_id[rid]
        for rid in (retrieval_out.get("structured_ref_ids") or [])
        if rid in structured_refs_by_id
    ]

    # Empty retrieval guard
    if not context_passages:
        return {
            "query": query,
            "status": "ABSTAIN",
            "verification_unavailable": False,
            "abstention_reason": "empty_retrieval",
            "rounds": [],
            "revision_rounds_used": 0,
            "kept_claims": [],
            "dropped_claims": [],
            "validation": {"valid": True, "issues": []},
            "answer": "Insufficient evidence: retrieval returned zero passages.",
        }

    # Check if retrieval indicates out-of-domain (optional dense floor logged alongside NLI)
    claims = _draft_atomic_claims(cfg, query, context_passages, srefs, llm)
    if not claims:
        return {
            "query": query,
            "status": "ABSTAIN",
            "verification_unavailable": False,
            "abstention_reason": "no_claims_supported_by_retrieved_evidence",
            "rounds": [],
            "revision_rounds_used": 0,
            "kept_claims": [],
            "dropped_claims": [],
            "validation": {"valid": True, "issues": []},
            "answer": "Abstaining: the retrieved corpus passages do not contain evidence to answer this query.",
        }

    rounds_log: list[dict[str, Any]] = []
    dropped_claims: list[dict[str, Any]] = []
    revision_rounds_used = 0
    latest_verifications: list[dict[str, Any]] = []

    try:
        # Round 0: Verify initial draft BEFORE prose synthesis
        for rnd in range(cfg.revision_rounds_max + 1):
            ver_results: list[dict[str, Any]] = []
            for claim in claims:
                v = verifier.verify_claim(
                    claim_id=claim["claim_id"],
                    claim_text=claim["claim_text"],
                    passage_ids=claim["passage_ids"],
                    structured_ref_ids=claim["structured_ref_ids"],
                    passages_by_id=passages_by_id,
                    structured_refs_by_id=structured_refs_by_id,
                )
                ver_results.append(
                    {
                        "claim_id": v.claim_id,
                        "claim_text": v.claim_text,
                        "support_score": v.support_score,
                        "contradiction_score": v.contradiction_score,
                        "sufficient": v.sufficient,
                        "reason": v.reason,
                        "verifier_model": v.verifier_model,
                        "verifier_revision": v.verifier_revision,
                        "evidence_ids": list(v.evidence_ids),
                    }
                )
            latest_verifications = ver_results
            rounds_log.append(
                {
                    "round": rnd,
                    "phase": "initial_verify" if rnd == 0 else f"reverify_after_revision_{rnd}",
                    "claims_checked": len(claims),
                    "verifications": ver_results,
                }
            )
            unsupported = [v for v in ver_results if not v["sufficient"]]
            if not unsupported:
                break
            if rnd >= cfg.revision_rounds_max:
                for uv in unsupported:
                    dropped_claims.append(uv)
                break
            revision_rounds_used += 1
            for uv in unsupported:
                dropped_claims.append({**uv, "dropped_at_round": rnd})
            claims = _revise_claims(
                cfg, query, claims, ver_results, context_passages, llm, revision_rounds_used
            )
            if not claims:
                break
    except VerifierUnavailableError as exc:
        # Degraded mode: never silently treat unverified as verified!
        return {
            "query": query,
            "status": "DEGRADED_UNVERIFIED",
            "verification_unavailable": True,
            "degraded_reason": str(exc),
            "rounds": rounds_log,
            "revision_rounds_used": revision_rounds_used,
            "kept_claims": [],
            "dropped_claims": [],
            "unverified_draft_claims": claims,
            "validation": {"valid": False, "issues": ["verifier_unavailable"]},
            "answer": (
                "Verification unavailable (Model B offline). Returning dense-only unverified draft "
                "passages without verified claim status: "
                + "; ".join(c["claim_text"] for c in claims[:3])
            ),
        }

    ver_by_id = {v["claim_id"]: v for v in latest_verifications}
    surviving = [
        c for c in claims if ver_by_id.get(c["claim_id"], {}).get("sufficient", False)
    ]
    validation = _python_validate_claims(
        surviving,
        ver_by_id,
        passages_by_id,
        structured_refs_by_id,
        cfg.claim_support_threshold,
    )
    kept_claims = validation["validated_claims"]

    had_drops = bool(dropped_claims) or len(kept_claims) < len(claims)
    if not kept_claims:
        final_status = "ABSTAIN"
    elif had_drops:
        final_status = "PARTIAL"
    else:
        final_status = "FULL"

    answer_prose = _synthesize_prose(cfg, query, kept_claims, llm)
    return {
        "query": query,
        "status": final_status,
        "verification_unavailable": False,
        "rounds": rounds_log,
        "revision_rounds_used": revision_rounds_used,
        "kept_claims": kept_claims,
        "dropped_claims": dropped_claims,
        "validation": {"valid": validation["valid"], "issues": validation["issues"]},
        "answer": answer_prose,
    }
