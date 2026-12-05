"""Evidence-bound research claim & full-text scientific/reproducibility extraction.

Every extracted item must be anchored in a literal sentence from parsed OA full text
or provider abstract/metadata, validated by semantic_guard, and tagged with FieldStatus.
"""

from __future__ import annotations

from datetime import UTC, datetime
import re
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.extraction.controlled_vocab import (
    DATASETS,
    METHODS,
    METRICS,
    MODELS,
    TASKS,
)
from archipelago.scholarly.extraction.reproducibility_extractor import (
    extract_reproducibility_metadata,
)
from archipelago.scholarly.extraction.research_abstract_fallback import (
    extract_fallback_abstract_fields,
)
from archipelago.scholarly.extraction.scientific_patterns import (
    MAX_EVIDENCE_CHARS,
    extract_scientific_metadata,
    iter_text_spans,
    make_evidence_item,
)
from archipelago.scholarly.extraction.semantic_guard import field_role_supported

NUM_RESULT_RE = re.compile(
    r"\b(?:accuracy|f1(?:-score)?|bleu|rouge|wer|cer|auc|pass@1|success rate|precision|recall)"
    r"(?:\s*(?:of|=|:|reaches|achieves|improves to))?\s*\d+(?:\.\d+)?\s*%?",
    re.IGNORECASE,
)


def _find(
    vocab: tuple[str, ...],
    spans: list[dict[str, Any]],
    claim_type: str,
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for term in vocab:
        pattern = re.compile(rf"(?<![\w-]){re.escape(term)}s?(?![\w-])", re.IGNORECASE)
        for span in spans:
            sentence = str(span.get("text") or "")
            if pattern.search(sentence):
                found.append(
                    {
                        "name": term,
                        "claim_type": claim_type,
                        "evidence": sentence.strip()[:MAX_EVIDENCE_CHARS],
                        "location": span.get("section") or "abstract",
                        "pdf_page": span.get("page"),
                        "pdf_sha256": span.get("pdf_sha256"),
                        "extraction_method": (
                            "pdf_fulltext_evidence_match"
                            if span.get("page")
                            else "controlled_evidence_match"
                        ),
                    }
                )
                break
    return found


def extract_evidence(
    title: str,
    abstract: str | None,
    source_url: str | None = None,
    *,
    parsed_doc: dict[str, Any] | None = None,
    source_metadata: dict[str, Any] | None = None,
    access_status: str | None = None,
) -> dict[str, Any]:
    """Return grounded claims, scientific metadata, reproducibility signals, and FieldStatus."""
    now = datetime.now(UTC).isoformat()
    spans = iter_text_spans(title, abstract, parsed_doc=parsed_doc)
    evidence_spans = [s for s in spans if s.get("section") != "title"]

    methods = _find(METHODS, evidence_spans, "METHOD")
    models = _find(MODELS, spans, "MODEL")
    datasets = _find(DATASETS, evidence_spans, "DATASET")
    tasks = _find(TASKS, spans, "TASK")
    metrics = _find(METRICS, evidence_spans, "EVALUATION_METRIC")

    claims: list[dict[str, Any]] = []
    verified_extractions: list[dict[str, Any]] = []
    for group in (methods, models, datasets, tasks, metrics):
        for item in group:
            claims.append(
                {
                    "claim_type": item["claim_type"],
                    "normalized_value": item["name"],
                    "exact_evidence": item["evidence"],
                    "source_url": source_url,
                    "location": item["location"],
                    "pdf_page": item.get("pdf_page"),
                    "pdf_sha256": item.get("pdf_sha256"),
                    "extraction_method": item["extraction_method"],
                    "epistemic_status": "reported_claim",
                    "status": "AVAILABLE",
                    "field_status": FieldStatus.VERIFIED.value,
                    "reviewed_at": now,
                }
            )

    for span in evidence_spans:
        sentence = str(span.get("text") or "")
        if match := NUM_RESULT_RE.search(sentence):
            val = match.group(0).strip()
            claims.append(
                {
                    "claim_type": "NUMERICAL_RESULT",
                    "normalized_value": val,
                    "exact_evidence": sentence[:MAX_EVIDENCE_CHARS],
                    "source_url": source_url,
                    "location": span.get("section") or "abstract",
                    "pdf_page": span.get("page"),
                    "pdf_sha256": span.get("pdf_sha256"),
                    "extraction_method": "pattern_evidence_match",
                    "epistemic_status": "reported_claim",
                    "status": "AVAILABLE",
                    "field_status": FieldStatus.VERIFIED.value,
                    "reviewed_at": now,
                }
            )
            verified_extractions.append(
                make_evidence_item(
                    group="experiments",
                    field="reported_results",
                    value=val,
                    evidence_text=sentence,
                    extraction_method="pattern_evidence_match",
                    source_url=source_url,
                    pdf_page=span.get("page"),
                    section=str(span.get("section") or "abstract"),
                    pdf_sha256=span.get("pdf_sha256"),
                    epistemic_status="reported_claim",
                    reviewed_at=now,
                )
            )

    if abstract:
        for fb in extract_fallback_abstract_fields(abstract):
            if field_role_supported(fb["group"], fb["field"], fb["value"], fb["evidence_text"]):
                verified_extractions.append(
                    make_evidence_item(
                        group=fb["group"],
                        field=fb["field"],
                        value=fb["value"],
                        evidence_text=fb["evidence_text"],
                        extraction_method=fb.get("source_api") or "abstract_span_extractor",
                        source_url=source_url,
                        epistemic_status="reported_claim",
                        reviewed_at=now,
                    )
                )

    sci_meta, sci_items = extract_scientific_metadata(
        evidence_spans, source_url=source_url, reviewed_at=now
    )
    verified_extractions.extend(sci_items)

    repro_meta, repro_items, repro_statuses = extract_reproducibility_metadata(
        evidence_spans,
        source_metadata=source_metadata,
        source_url=source_url,
        reviewed_at=now,
    )
    verified_extractions.extend(repro_items)

    corroborated = {
        str(entry.get("value") or entry.get("normalized_value") or "").strip().casefold()
        for entry in ((source_metadata or {}).get("independent_verifications") or [])
        if isinstance(entry, dict)
    }
    if corroborated:
        for claim in claims:
            if str(claim.get("normalized_value") or "").strip().casefold() in corroborated:
                claim["epistemic_status"] = "independently_verified"
        for item in verified_extractions:
            if str(item.get("value") or "").strip().casefold() in corroborated:
                item["epistemic_status"] = "independently_verified"

    has_fulltext = bool(parsed_doc and isinstance(parsed_doc.get("sections"), dict))
    has_evidence_text = bool(evidence_spans)
    absent_status = (
        access_status
        if access_status in {FieldStatus.LICENSE_RESTRICTED.value, FieldStatus.FETCH_FAILED.value}
        else (
            FieldStatus.NOT_REPORTED.value
            if (has_fulltext or has_evidence_text)
            else FieldStatus.SOURCE_UNAVAILABLE.value
        )
    )
    field_statuses: dict[str, str] = {
        "methods": FieldStatus.VERIFIED.value if methods else absent_status,
        "models": FieldStatus.VERIFIED.value if models else absent_status,
        "datasets": FieldStatus.VERIFIED.value if datasets else absent_status,
        "evaluation_metrics": FieldStatus.VERIFIED.value if metrics else absent_status,
        "numeric_results": (
            FieldStatus.VERIFIED.value
            if any(c["claim_type"] == "NUMERICAL_RESULT" for c in claims)
            else absent_status
        ),
        **{k: (FieldStatus.VERIFIED.value if v else absent_status) for k, v in sci_meta.items()},
        **repro_statuses,
    }
    claim_status = (
        "AVAILABLE"
        if (claims or verified_extractions)
        else ("NOT_FOUND_IN_AVAILABLE_EVIDENCE" if has_evidence_text else "EVIDENCE_INSUFFICIENT")
    )

    benchmark_performance: list[dict[str, Any]] = []
    for claim in claims:
        if claim["claim_type"] != "NUMERICAL_RESULT":
            continue
        sentence = claim["exact_evidence"]
        for dataset in datasets:
            if dataset["name"].casefold() in sentence.casefold():
                benchmark_performance.append(
                    {
                        "name": f"{dataset['name']}: {claim['normalized_value']}",
                        "evidence": sentence,
                        "source_url": source_url,
                        "pdf_page": claim.get("pdf_page"),
                        "epistemic_status": "reported_claim",
                    }
                )

    return {
        "methods": methods,
        "models": models,
        "datasets": datasets,
        "tasks": tasks,
        "evaluation_metrics": metrics,
        "benchmark_performance": benchmark_performance,
        "claims": claims,
        "claim_status": claim_status,
        "field_statuses": field_statuses,
        "code_repo_urls": repro_meta["code_repo_urls"],
        "dataset_repo_urls": repro_meta["dataset_repo_urls"],
        "scientific_metadata": sci_meta,
        "reproducibility_integrity": repro_meta,
        "verified_extractions": verified_extractions,
    }
