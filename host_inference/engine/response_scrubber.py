"""Post-generation sanitisation (decision D3: a separate module from the policy).

Three things are enforced on text that has already been generated:

1. **Closed world (§3, §14).** A citation whose document is not in the registry is removed.
   The Library was made a closed world on Day 3; generated text must not re-open it.
2. **No "passage" jargon (§1).** The interface says *source* or *corpus*; the word is
   rewritten mechanically rather than left to the model's discretion.
3. **No uncited claim.** The *detection* is not re-implemented here — ``answer.py`` already
   runs ``strip_unsupported_citations`` and ``verify_claim_support``. This module accepts
   their count and acts on it, so there is one implementation of that judgement, not two.

Repair is limited to **removing** a citation or rewording jargon. The scrubber never adds a
citation, never rewrites a factual claim, and never invents text to fill a gap. When a result
cannot be repaired it reports ``UNREPAIRABLE`` so the caller can downgrade to abstention
(mode 11 / T10) instead of shipping a weakened answer.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
import enum
import re
from typing import Any


class ScrubOutcome(enum.StrEnum):
    """What happened to the text."""

    ACCEPTED = "accepted"
    REPAIRED = "repaired"
    UNREPAIRABLE = "unrepairable"


@dataclass(frozen=True, slots=True)
class ScrubResult:
    """Scrubbed text plus the audit trail of what was removed and why."""

    text: str
    outcome: ScrubOutcome
    removed: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return bool(self.removed) or self.outcome is ScrubOutcome.REPAIRED


#: "passage"/"passages" as jargon. Bibliographic titles are protected by the caller, which
#: passes the catalogue titles that legitimately contain the word.
_PASSAGE = re.compile(r"\bpassages?\b", re.IGNORECASE)


def _rewrite(text: str, protected: Sequence[str]) -> tuple[str, int]:
    """Replace jargon "passage" with corpus wording, leaving real titles untouched."""
    placeholders: dict[str, str] = {}
    staged = text
    for index, title in enumerate(protected):
        pattern = r"\s+".join(re.escape(word) for word in title.split())
        token = f"\x00TITLE{index}\x00"
        staged, hits = re.subn(pattern, token, staged, flags=re.IGNORECASE)
        if hits:
            placeholders[token] = title

    def _replace(match: re.Match[str]) -> str:
        return "source" if match.group(0)[-1].lower() == "e" else "sources"

    staged, count = _PASSAGE.subn(_replace, staged)
    for token, title in placeholders.items():
        staged = staged.replace(token, title)
    return staged, count


def scrub(
    text: str,
    citations: Sequence[dict[str, Any]],
    known_doc_ids: Collection[str],
    *,
    uncited_claims: int = 0,
    protected_titles: Sequence[str] = (),
    min_answer_chars: int = 40,
) -> ScrubResult:
    """Remove out-of-registry citations and jargon; report what could not be repaired.

    ``known_doc_ids`` is the closed-world registry (any collection of document ids).
    ``uncited_claims`` comes from the existing claim-support verifier, not from this module.
    ``protected_titles`` are catalogue titles that legitimately contain the word (for example
    *Dense Passage Retrieval for Open-Domain Question Answering*).
    """
    reasons: list[str] = []
    removed: list[str] = []

    if uncited_claims > 0:
        # Cannot be repaired without inventing a source, so it is not attempted.
        return ScrubResult(
            text=text,
            outcome=ScrubOutcome.UNREPAIRABLE,
            removed=(),
            reasons=(
                f"{uncited_claims} uncited claim(s); repair would require inventing a source",
            ),
        )

    known = {str(doc_id) for doc_id in known_doc_ids}
    kept: list[dict[str, Any]] = []
    removed_eids: set[str] = set()
    for citation in citations:
        doc_id = str(citation.get("doc_id") or citation.get("id") or "")
        if doc_id and doc_id not in known:
            removed.append(doc_id)
            eid = str(citation.get("evidence_id") or "").strip()
            if eid:
                removed_eids.add(eid)
            continue
        kept.append(citation)

    if removed:
        reasons.append(f"removed {len(removed)} citation(s) outside the closed registry")
    for eid in removed_eids:
        text = re.sub(rf"\[{re.escape(eid)}(?::[^\]]*)?\]", "", text)

    scrubbed, jargon_hits = _rewrite(text, protected_titles)
    if jargon_hits:
        reasons.append(f"rewrote {jargon_hits} 'passage' occurrence(s) as source/corpus wording")

    if len(scrubbed.strip()) < min_answer_chars:
        return ScrubResult(
            text=scrubbed,
            outcome=ScrubOutcome.UNREPAIRABLE,
            removed=tuple(removed),
            reasons=(*reasons, f"answer shorter than {min_answer_chars} chars after scrubbing"),
        )

    outcome = ScrubOutcome.REPAIRED if (removed or jargon_hits) else ScrubOutcome.ACCEPTED
    return ScrubResult(
        text=scrubbed, outcome=outcome, removed=tuple(removed), reasons=tuple(reasons)
    )


def retained_citations(
    citations: Sequence[dict[str, Any]], known_doc_ids: Collection[str]
) -> list[dict[str, Any]]:
    """Citations that survive the closed-world rule — the list the caller should ship."""
    known = {str(doc_id) for doc_id in known_doc_ids}
    return [
        citation
        for citation in citations
        if (str(citation.get("doc_id") or citation.get("id") or "")) in known
    ]
