"""Unified Model B verifier (facebook/bart-large-mnli + bibliographic rules).

Used at BOTH edge-level (Contract 2 ingestion) and claim-level (Contract 4 inference).
Model B never shares weights or self-assessments with Model A or Model C.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re
from typing import Any

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from archipelago.slice.config import SliceConfig
from archipelago.slice.schemas import SliceEdge, StructuredRef

LOGGER = logging.getLogger(__name__)

DEFAULT_NLI_MAX_LENGTH = 512
DEFAULT_CONTRA_THRESHOLD = 0.5
NORM_EPSILON = 1e-12
BIB_MATCH_CONFIDENCE = 0.95


class VerifierUnavailableError(RuntimeError):
    """Raised when Model B cannot run, triggering explicit degraded mode."""


@dataclass(frozen=True)
class NLIResult:
    """Raw NLI entailment/neutral/contradiction probabilities from Model B."""

    entailment_prob: float
    neutral_prob: float
    contradiction_prob: float
    label: str
    model_id: str
    revision: str


@dataclass(frozen=True)
class ClaimVerification:
    """Claim-level verification output from Model B before prose synthesis."""

    claim_id: str
    claim_text: str
    support_score: float
    contradiction_score: float
    sufficient: bool
    reason: str
    verifier_model: str
    verifier_revision: str
    evidence_ids: tuple[str, ...]


class ModelBVerifier:
    """Single shared Model B verifier codebase for edge adjudication & claim verification."""

    def __init__(self, cfg: SliceConfig, *, simulate_outage: bool = False) -> None:
        self.cfg = cfg
        self.model_id = cfg.model_b
        self.revision = cfg.model_b_revision
        self.max_length = int(cfg.model_b_config.get("max_length", DEFAULT_NLI_MAX_LENGTH))
        self.simulate_outage = simulate_outage
        self._tokenizer: Any = None
        self._model: Any = None
        self._label_idx: dict[str, int] = {}

    def _ensure_loaded(self) -> None:
        if self.simulate_outage:
            raise VerifierUnavailableError("Model B verifier outage simulated.")
        if self._model is not None and self._tokenizer is not None:
            return
        try:
            self._tokenizer = AutoTokenizer.from_pretrained(
                self.model_id,
                revision=self.revision,
                local_files_only=True,
            )
            self._model = AutoModelForSequenceClassification.from_pretrained(
                self.model_id,
                revision=self.revision,
                local_files_only=True,
            )
        except Exception as local_exc:
            LOGGER.info("Local Model B cache miss (%s); trying Hub fetch.", local_exc)
            try:
                self._tokenizer = AutoTokenizer.from_pretrained(
                    self.model_id, revision=self.revision
                )
                self._model = AutoModelForSequenceClassification.from_pretrained(
                    self.model_id, revision=self.revision
                )
            except Exception as exc:
                raise VerifierUnavailableError(f"Failed to load Model B: {exc}") from exc

        self._model.eval()
        id2label = getattr(self._model.config, "id2label", {}) or {}
        self._label_idx = {str(lbl).lower(): int(idx) for idx, lbl in id2label.items()}

    def score_nli(self, premise: str, hypothesis: str) -> NLIResult:
        """Compute NLI entailment, neutral, and contradiction probabilities."""
        self._ensure_loaded()
        inputs = self._tokenizer(
            premise,
            hypothesis,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        with torch.no_grad():
            logits = self._model(**inputs).logits[0]
            probs = torch.softmax(logits, dim=-1).tolist()

        ent_idx = self._label_idx.get("entailment", 2)
        neu_idx = self._label_idx.get("neutral", 1)
        con_idx = self._label_idx.get("contradiction", 0)
        ent = float(probs[ent_idx])
        neu = float(probs[neu_idx])
        con = float(probs[con_idx])
        top_label = max(
            (("entailment", ent), ("neutral", neu), ("contradiction", con)),
            key=lambda kv: kv[1],
        )[0]
        return NLIResult(
            entailment_prob=round(ent, 6),
            neutral_prob=round(neu, 6),
            contradiction_prob=round(con, 6),
            label=top_label,
            model_id=self.model_id,
            revision=self.revision,
        )

    @staticmethod
    def _edge_hypothesis(candidate: dict[str, Any]) -> str:
        src = str(candidate["source_label"])
        tgt = str(candidate["target_label"])
        rel = str(candidate["relation_type"])
        if rel == "prerequisite_of":
            return f"Understanding {src} is a prerequisite or foundation for {tgt}."
        if rel == "method_of":
            return f"{src} is a method or technique used or proposed for {tgt}."
        return f"{src} {rel} {tgt}."

    def adjudicate_edge(
        self,
        candidate: dict[str, Any],
        *,
        sources_by_doc: dict[str, dict[str, Any]],
        passages_by_id: dict[str, dict[str, Any]],
        reference_entries_by_doc: dict[str, list[str]],
    ) -> SliceEdge:
        """Adjudicate one candidate edge using relation-specific Model B rules."""
        rel = str(candidate["relation_type"])
        threshold = self.cfg.edge_confidence_threshold

        if rel in {"cites", "author_of"}:
            return self._adjudicate_bibliographic_edge(
                candidate,
                sources_by_doc=sources_by_doc,
                reference_entries_by_doc=reference_entries_by_doc,
                threshold=threshold,
            )

        # prerequisite_of / method_of -> semantic entailment over passage_ref(s)
        ev_refs: list[dict[str, Any]] = []
        contradictions: list[dict[str, Any]] = []
        best_ent = 0.0
        max_con = 0.0
        notes: list[str] = []
        hypothesis = self._edge_hypothesis(candidate)

        for pid in candidate.get("passage_ids") or []:
            p = passages_by_id.get(pid)
            if not p:
                continue
            nli = self.score_nli(str(p["text"]), hypothesis)
            ref_dict = {
                "kind": "passage_ref",
                "passage_id": p["passage_id"],
                "doc_id": p["doc_id"],
                "doc_sha256": p["doc_sha256"],
                "physical_page": p["physical_page"],
                "printed_page": p.get("printed_page"),
                "section_id": p.get("section_id", "unknown"),
                "char_offset": p["char_offset"],
                "doc_version": p.get("doc_version", "1.0"),
                "nli_entailment": nli.entailment_prob,
                "nli_contradiction": nli.contradiction_prob,
            }
            ev_refs.append(ref_dict)
            best_ent = max(best_ent, nli.entailment_prob)
            max_con = max(max_con, nli.contradiction_prob)
            if nli.contradiction_prob >= DEFAULT_CONTRA_THRESHOLD:
                contradictions.append(ref_dict)
            notes.append(f"{pid}:ent={nli.entailment_prob:.3f},con={nli.contradiction_prob:.3f}")

        if max_con >= DEFAULT_CONTRA_THRESHOLD and max_con > best_ent:
            status = "refuted"
        elif best_ent >= threshold:
            status = "verified"
        else:
            status = "unverified"

        # SLICE-SHORTCUT: confidence uses raw BART-MNLI entailment_prob; calibration deferred.
        return SliceEdge(
            edge_id=str(candidate["edge_id"]),
            relation_type=rel,
            source_id=str(candidate["source_id"]),
            source_type=str(candidate["source_type"]),
            target_id=str(candidate["target_id"]),
            target_type=str(candidate["target_type"]),
            evidence_refs=ev_refs,
            confidence=round(best_ent, 6),
            status=status,
            snapshot_id=self.cfg.snapshot_id,
            verifier_model=f"{self.model_id}@{self.revision[:8]}",
            adjudication_notes="; ".join(notes),
            contradictions=contradictions,
        )

    def _adjudicate_bibliographic_edge(
        self,
        candidate: dict[str, Any],
        *,
        sources_by_doc: dict[str, dict[str, Any]],
        reference_entries_by_doc: dict[str, list[str]],
        threshold: float,
    ) -> SliceEdge:
        """Verify cites / author_of via bibliographic metadata & reference lists (NOT NLI)."""
        rel = str(candidate["relation_type"])
        src_doc = str(candidate.get("doc_id") or "")
        meta = sources_by_doc.get(src_doc, {})
        ev_refs: list[dict[str, Any]] = []
        confidence = 0.0

        if rel == "author_of":
            authors = [str(a) for a in (meta.get("authors") or [])]
            target_name = str(candidate.get("source_label") or "").strip().lower()
            matched = next((a for a in authors if a.lower() == target_name), None)
            if matched:
                confidence = BIB_MATCH_CONFIDENCE
                ev_refs.append(
                    StructuredRef(
                        record_id=f"bib::{src_doc}::author::{matched.lower().replace(' ', '_')}",
                        doi=str(meta.get("doi") or "") or None,
                        title=str(meta.get("title") or src_doc),
                        authors=tuple(authors),
                        year=int(meta["year"]) if meta.get("year") else None,
                        venue=str(meta.get("venue") or "unknown"),
                        publisher=str(meta.get("publisher") or "unknown"),
                        source_doc_id=src_doc,
                        matched_entry=f"Author roster match: {matched}",
                    ).to_dict()
                )
        elif rel == "cites":
            ref_list = reference_entries_by_doc.get(src_doc, [])
            target_title = str(candidate.get("target_label") or "").strip()
            target_tokens = {
                tok for tok in re.findall(r"[a-z0-9]+", target_title.lower()) if len(tok) > 3
            }
            matched_ref = ""
            for entry in ref_list:
                entry_low = entry.lower()
                if target_tokens and sum(1 for t in target_tokens if t in entry_low) >= min(
                    2, len(target_tokens)
                ):
                    matched_ref = entry
                    break
            if matched_ref:
                confidence = BIB_MATCH_CONFIDENCE
                ev_refs.append(
                    StructuredRef(
                        record_id=f"bib::{src_doc}::cite::{candidate['target_id']}",
                        doi=str(meta.get("doi") or "") or None,
                        title=target_title,
                        authors=tuple(str(a) for a in (meta.get("authors") or [])),
                        year=int(meta["year"]) if meta.get("year") else None,
                        venue=str(meta.get("venue") or "unknown"),
                        publisher=str(meta.get("publisher") or "unknown"),
                        source_doc_id=src_doc,
                        matched_entry=matched_ref[:300],
                    ).to_dict()
                )

        status = "verified" if confidence >= threshold and ev_refs else "unverified"
        return SliceEdge(
            edge_id=str(candidate["edge_id"]),
            relation_type=rel,
            source_id=str(candidate["source_id"]),
            source_type=str(candidate["source_type"]),
            target_id=str(candidate["target_id"]),
            target_type=str(candidate["target_type"]),
            evidence_refs=ev_refs,
            confidence=confidence,
            status=status,
            snapshot_id=self.cfg.snapshot_id,
            verifier_model="bibliographic_metadata_rules_v1",
            adjudication_notes=f"bib_match={bool(ev_refs)}",
        )

    def verify_claim(
        self,
        *,
        claim_id: str,
        claim_text: str,
        passage_ids: list[str],
        structured_ref_ids: list[str],
        passages_by_id: dict[str, dict[str, Any]],
        structured_refs_by_id: dict[str, dict[str, Any]],
    ) -> ClaimVerification:
        """Verify one atomic claim BEFORE prose synthesis using Model B."""
        self._ensure_loaded()
        threshold = self.cfg.claim_support_threshold

        best_ent = 0.0
        max_con = 0.0
        ev_ids: list[str] = []

        for pid in passage_ids:
            p = passages_by_id.get(pid)
            if not p:
                continue
            nli = self.score_nli(str(p["text"]), claim_text)
            best_ent = max(best_ent, nli.entailment_prob)
            max_con = max(max_con, nli.contradiction_prob)
            ev_ids.append(pid)

        # Bibliographic structured_ref validation for cites / author_of claims
        bib_support = 0.0
        for rid in structured_ref_ids:
            sref = structured_refs_by_id.get(rid)
            if not sref:
                continue
            ev_ids.append(rid)
            claim_low = claim_text.lower()
            title_toks = {
                t for t in re.findall(r"[a-z0-9]+", str(sref.get("title", "")).lower()) if len(t) > 3
            }
            author_hit = any(
                str(a).split()[-1].lower() in claim_low
                for a in (sref.get("authors") or [])
                if str(a).strip()
            )
            title_hit = bool(title_toks and any(t in claim_low for t in title_toks))
            if author_hit or title_hit:
                bib_support = max(bib_support, BIB_MATCH_CONFIDENCE)

        support_score = round(max(best_ent, bib_support), 6)
        contradiction_score = round(max_con, 6)
        contradicted = contradiction_score >= DEFAULT_CONTRA_THRESHOLD and contradiction_score > support_score
        sufficient = bool(ev_ids) and not contradicted and support_score >= threshold
        if not ev_ids:
            reason = "no_resolvable_evidence_id"
        elif contradicted:
            reason = f"contradicted_by_evidence(con={contradiction_score:.3f})"
        elif not sufficient:
            reason = f"below_support_threshold(ent={support_score:.3f}<{threshold})"
        else:
            reason = f"supported(score={support_score:.3f})"

        return ClaimVerification(
            claim_id=claim_id,
            claim_text=claim_text,
            support_score=support_score,
            contradiction_score=contradiction_score,
            sufficient=sufficient,
            reason=reason,
            verifier_model=f"{self.model_id}@{self.revision[:8]}",
            verifier_revision=self.revision,
            evidence_ids=tuple(ev_ids),
        )
