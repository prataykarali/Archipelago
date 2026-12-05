"""Grounded scientific & experimental pattern extraction with literal evidence spans."""

from __future__ import annotations

from datetime import UTC, datetime
import re
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.extraction.semantic_guard import field_role_supported

MAX_EVIDENCE_CHARS = 300
MAX_VALUE_CHARS = 180
MAX_MATCHES_PER_FIELD = 5
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

SCIENTIFIC_FIELD_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "problem",
        "research_problem",
        re.compile(
            r"\b(?:address(?:es|ing)?|tackle|problem of|challenge of|bottleneck|"
            r"purpose of this (?:paper|study|work) is to)\b",
            re.I,
        ),
    ),
    (
        "problem",
        "objectives",
        re.compile(
            r"\b(?:our objective|we aim to|aims? to|goal of this (?:paper|study|work))\b", re.I
        ),
    ),
    (
        "problem",
        "research_questions",
        re.compile(
            r"\b(?:we investigate|we study|research question|whether|how does|can we)\b", re.I
        ),
    ),
    (
        "problem",
        "hypotheses",
        re.compile(r"\b(?:we hypothesize|our hypothesis|hypothesis that|hypothesized)\b", re.I),
    ),
    (
        "methodology",
        "model_architecture",
        re.compile(
            r"\b(?:architecture|encoder-decoder|transformer|backbone|multi-head attention|"
            r"layer|neural network|state[- ]space)\b",
            re.I,
        ),
    ),
    (
        "methodology",
        "algorithms",
        re.compile(
            r"\b(?:algorithm|optimization|gradient|dynamic programming|beam search|sampler)\b", re.I
        ),
    ),
    (
        "methodology",
        "theoretical_contributions",
        re.compile(
            r"\b(?:theorem|lemma|proposition|proof|bound|convergence guarantee|"
            r"theoretical(?:ly)? (?:show|prove|establish)|sample complexity)\b",
            re.I,
        ),
    ),
    (
        "methodology",
        "claimed_novelty",
        re.compile(
            r"\b(?:we propose|we introduce|we present|our main contribution|"
            r"first to|novel|to the best of our knowledge)\b",
            re.I,
        ),
    ),
    (
        "experiments",
        "benchmarks",
        re.compile(r"\b(?:benchmark|leaderboard|suite|standard evaluation)\b", re.I),
    ),
    (
        "experiments",
        "baselines",
        re.compile(
            r"\b(?:outperforms?|compared (?:to|with)|baseline|state-of-the-art|sota)\b", re.I
        ),
    ),
    (
        "experiments",
        "statistical_significance",
        re.compile(
            r"(?:\bp\s*[<≤=]\s*0\.\d+|confidence interval|95%\s*CI|"
            r"\b(?:t-test|wilcoxon|mann-whitney|anova|statistically significant)\b)",
            re.I,
        ),
    ),
    (
        "experiments",
        "ablations",
        re.compile(r"\b(?:ablation|ablations|ablate|without [a-z]+ component)\b", re.I),
    ),
    (
        "compute",
        "compute_hardware",
        re.compile(
            r"\b(?:\d+\s*x?\s*(?:A100|H100|V100|RTX\s*\d+|TPU\s*v?\d+|GPUs?|CPUs?|NPUs?)|"
            r"NVIDIA\s+[A-Z0-9-]+|Apple\s+M[1-4])\b",
            re.I,
        ),
    ),
    (
        "compute",
        "parameter_count",
        re.compile(r"\b\d+(?:\.\d+)?\s*[BMKT]\s*(?:parameters?|params)\b", re.I),
    ),
    (
        "compute",
        "training_time",
        re.compile(
            r"\b(?:trained for|training took|training time(?:\s+of)?)\s+[^.;,]{2,40}"
            r"(?:hours?|days?|minutes?|epochs?|steps?)\b",
            re.I,
        ),
    ),
    (
        "compute",
        "inference_latency",
        re.compile(
            r"\b(?:\d+(?:\.\d+)?\s*(?:ms|milliseconds?|tokens?/s|tok/s|fps)|"
            r"inference latency(?:\s+of)?\s+\d+[^.;,]{0,25})\b",
            re.I,
        ),
    ),
    (
        "critical",
        "limitations",
        re.compile(r"\b(?:limitation|drawback|challenge|bottleneck|caveat|constrained by)\b", re.I),
    ),
    (
        "critical",
        "failure_cases",
        re.compile(
            r"\b(?:failure case|fails? to|struggles? with|error analysis|hallucinat\w*)\b", re.I
        ),
    ),
    (
        "critical",
        "future_directions",
        re.compile(
            r"\b(?:future work|future direction|promising direction|we plan to|leave .* for future)\b",
            re.I,
        ),
    ),
)

DATASET_SIZE_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?\s*(?:[kKmMbB]|thousand|million|billion)?\s*"
    r"(?:samples?|examples?|instances?|images?|documents?|tokens?|sentences?|patients?|papers?|pairs?))\b",
    re.I,
)


def make_evidence_item(
    *,
    group: str,
    field: str,
    value: str,
    evidence_text: str,
    extraction_method: str,
    source_url: str | None = None,
    pdf_page: int | None = None,
    section: str | None = None,
    pdf_sha256: str | None = None,
    epistemic_status: str = "reported_claim",
    reviewed_at: str | None = None,
) -> dict[str, Any]:
    """Construct a provenance-complete, semantic-guard-compatible evidence item."""
    is_pdf = isinstance(pdf_page, int) and pdf_page > 0 and bool(pdf_sha256)
    return {
        "group": group,
        "field": field,
        "value": value.strip()[:MAX_VALUE_CHARS],
        "evidence_text": evidence_text.strip()[:MAX_EVIDENCE_CHARS],
        "pdf_page": pdf_page,
        "section": section,
        "pdf_sha256": pdf_sha256,
        "source_url": source_url,
        "extraction_method": extraction_method,
        "verification_status": "verified" if is_pdf else "abstract_quote_matched",
        "epistemic_status": epistemic_status,
        "field_status": FieldStatus.VERIFIED.value,
        "reviewed_at": reviewed_at or datetime.now(UTC).isoformat(),
    }


def iter_text_spans(
    title: str,
    abstract: str | None,
    parsed_doc: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Yield sentence spans from parsed PDF sections when available, else title/abstract."""
    spans: list[dict[str, Any]] = []
    if title:
        for sent in SENTENCE_SPLIT_RE.split(title):
            clean = sent.strip()
            if clean:
                spans.append({"section": "title", "page": None, "text": clean, "pdf_sha256": None})
    if abstract:
        for sent in SENTENCE_SPLIT_RE.split(abstract):
            clean = sent.strip()
            if clean:
                spans.append(
                    {"section": "abstract", "page": None, "text": clean, "pdf_sha256": None}
                )
    if parsed_doc and isinstance(parsed_doc.get("sections"), dict):
        sha = str(parsed_doc.get("artifact_sha256") or "") or None
        for sec_name, block_list in parsed_doc["sections"].items():
            if not isinstance(block_list, list):
                continue
            for block in block_list:
                text = str(block.get("text") or "").strip()
                page = block.get("page") if isinstance(block.get("page"), int) else None
                for sent in SENTENCE_SPLIT_RE.split(text):
                    clean = sent.strip()
                    if clean:
                        spans.append(
                            {
                                "section": sec_name,
                                "page": page,
                                "text": clean,
                                "pdf_sha256": sha,
                            }
                        )
    return spans


def extract_scientific_metadata(
    spans: list[dict[str, Any]],
    *,
    source_url: str | None = None,
    reviewed_at: str | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Extract all grounded scientific/experimental parameter groups with evidence spans."""
    now = reviewed_at or datetime.now(UTC).isoformat()
    grouped: dict[str, list[dict[str, Any]]] = {
        field: [] for _grp, field, _rx in SCIENTIFIC_FIELD_PATTERNS
    }
    grouped["dataset_sizes"] = []
    all_items: list[dict[str, Any]] = []
    seen_vals: set[tuple[str, str]] = set()

    for span in spans:
        section = str(span.get("section") or "abstract")
        if section == "title":
            continue
        sentence = str(span.get("text") or "")
        page = span.get("page")
        pdf_sha = span.get("pdf_sha256")

        for group, field, rx in SCIENTIFIC_FIELD_PATTERNS:
            if len(grouped[field]) >= MAX_MATCHES_PER_FIELD:
                continue
            match = rx.search(sentence)
            if not match:
                continue
            val = (
                match.group(0).strip()
                if field
                in {
                    "compute_hardware",
                    "parameter_count",
                    "training_time",
                    "inference_latency",
                    "statistical_significance",
                }
                else sentence[:MAX_VALUE_CHARS].strip()
            )
            if not val or val.casefold() not in sentence.casefold():
                continue
            guard_group = "methodology" if group == "methodology" else group
            guard_field = "contributions" if field == "claimed_novelty" else field
            if not field_role_supported(guard_group, guard_field, val, sentence):
                continue
            dedup_key = (field, val.casefold())
            if dedup_key in seen_vals:
                continue
            seen_vals.add(dedup_key)
            item = make_evidence_item(
                group=group,
                field=field,
                value=val,
                evidence_text=sentence,
                extraction_method="scientific_pattern_match",
                source_url=source_url,
                pdf_page=page,
                section=section,
                pdf_sha256=pdf_sha,
                epistemic_status="reported_claim",
                reviewed_at=now,
            )
            grouped[field].append(item)
            all_items.append(item)

        if len(grouped["dataset_sizes"]) < MAX_MATCHES_PER_FIELD and (
            ds_match := DATASET_SIZE_RE.search(sentence)
        ):
            val = ds_match.group(1).strip()
            if field_role_supported("datasets", "dataset_size", val, sentence):
                dedup_key = ("dataset_sizes", val.casefold())
                if dedup_key not in seen_vals:
                    seen_vals.add(dedup_key)
                    item = make_evidence_item(
                        group="datasets",
                        field="dataset_size",
                        value=val,
                        evidence_text=sentence,
                        extraction_method="dataset_size_pattern_match",
                        source_url=source_url,
                        pdf_page=page,
                        section=section,
                        pdf_sha256=pdf_sha,
                        epistemic_status="reported_claim",
                        reviewed_at=now,
                    )
                    grouped["dataset_sizes"].append(item)
                    all_items.append(item)

    return grouped, all_items
