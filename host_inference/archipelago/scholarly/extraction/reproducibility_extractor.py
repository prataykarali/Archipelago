"""Reproducibility, artifact, funding, and conflict-of-interest extractor."""

from __future__ import annotations

from datetime import UTC, datetime
import re
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.extraction.scientific_patterns import make_evidence_item

MAX_URL_ITEMS = 5
MAX_TEXT_ITEMS = 4
MAX_VALUE_CHARS = 180

CODE_REPO_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org|"
    r"huggingface\.co/spaces)/[^\s,;)\]>]+",
    re.I,
)
DATASET_REPO_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:huggingface\.co/datasets|zenodo\.org|figshare\.com|"
    r"datadryad\.org|kaggle\.com/datasets|osf\.io|dataverse\.[^\s/]+)/[^\s,;)\]>]+",
    re.I,
)
CHECKPOINT_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:huggingface\.co/(?!datasets/|spaces/)[^\s,;)\]>]+|"
    r"weights\.[^\s,;)\]>]+)",
    re.I,
)
SUPPLEMENT_URL_RE = re.compile(
    r"https?://[^\s,;)\]>]*(?:supplement|appendix|supporting)[^\s,;)\]>]*",
    re.I,
)
DATASET_DOI_RE = re.compile(
    r"\b(10\.(?:5281/zenodo|6084/m9\.figshare|5061/dryad|7910/dvn)\.\d+[^\s,;)\]]*)",
    re.I,
)
HYPERPARAM_RE = re.compile(
    r"\b(?:learning rate|lr\s*=|batch size|epochs?|optimizer|adamw?|sgd|"
    r"random seed|seed\s*=|hyperparameters?|vram|a100|h100|v100|tpu)\b",
    re.I,
)
REPRO_INSTRUCTION_RE = re.compile(
    r"\b(?:docker(?:file)?|conda|requirements\.txt|makefile|reproduc(?:e|ibility)|"
    r"artifact evaluation|available at|released at|open-sourced)\b",
    re.I,
)
ARTIFACT_LICENSE_RE = re.compile(
    r"\b(?:MIT License|Apache[- ]2\.0|GPL[- ]?3(?:\.0)?|BSD[- ][23]-Clause|"
    r"CC[- ]BY(?:[- ][A-Z0-9.]+)?|CC0)\b",
    re.I,
)
GRANT_TEXT_RE = re.compile(
    r"\b(?:grant(?:\s+no\.?|\s+number)?|funded by|supported by|award(?:\s+number)?)\s+"
    r"([A-Z0-9][A-Za-z0-9-]{2,40}[^.;]{0,80})",
    re.I,
)
COI_RE = re.compile(
    r"\b(?:competing interests?|conflicts? of interest|declare(?:s)? no (?:competing|conflict)|"
    r"financial disclosure)\b",
    re.I,
)
SUPPLEMENT_TEXT_RE = re.compile(
    r"\b(?:supplementary (?:material|information|data|files?)|appendix [a-z0-9])\b",
    re.I,
)
CHECKPOINT_TEXT_RE = re.compile(
    r"\b(?:pretrained weights?|model weights?|checkpoints?)\b",
    re.I,
)


def _clean_url(raw: str) -> str:
    return raw.rstrip(".,;:)]}>'\"")


def extract_reproducibility_metadata(
    spans: list[dict[str, Any]],
    *,
    source_metadata: dict[str, Any] | None = None,
    source_url: str | None = None,
    reviewed_at: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str]]:
    """Extract code/data repos, dataset DOIs, checkpoints, hyperparameters, licenses, COI, grants."""
    now = reviewed_at or datetime.now(UTC).isoformat()
    meta = source_metadata or {}
    evidence_items: list[dict[str, Any]] = []

    code_urls: list[str] = []
    for cu in meta.get("comment_code_urls") or []:
        if isinstance(cu, str) and cu not in code_urls:
            code_urls.append(cu)
    dataset_urls: list[str] = []
    dataset_dois: list[str] = []
    if meta.get("dataset_doi"):
        dataset_dois.append(str(meta["dataset_doi"]))
    for rel in meta.get("related_identifiers") or []:
        if isinstance(rel, dict) and rel.get("relatedIdentifier"):
            rel_type = str(rel.get("relationType") or "").lower()
            if "supplement" in rel_type or "source" in rel_type:
                val = str(rel["relatedIdentifier"]).strip()
                if val and val not in dataset_dois:
                    dataset_dois.append(val)

    checkpoints: list[str] = []
    supplementary: list[str] = []
    hyperparams: list[str] = []
    repro_instr: list[str] = []
    artifact_licenses: list[str] = []
    text_grants: list[str] = []
    coi_statements: list[str] = []

    def _add_item(
        target_list: list[str],
        *,
        group: str,
        field: str,
        value: str,
        span: dict[str, Any],
        method: str,
        cap: int,
    ) -> None:
        if len(target_list) >= cap or value in target_list:
            return
        target_list.append(value)
        evidence_items.append(
            make_evidence_item(
                group=group,
                field=field,
                value=value,
                evidence_text=str(span.get("text") or value),
                extraction_method=method,
                source_url=source_url,
                pdf_page=span.get("page"),
                section=str(span.get("section") or "abstract"),
                pdf_sha256=span.get("pdf_sha256"),
                epistemic_status="reported_claim",
                reviewed_at=now,
            )
        )

    for span in spans:
        if span.get("section") == "title":
            continue
        sentence = str(span.get("text") or "")

        for rx, target, field_name in (
            (CODE_REPO_URL_RE, code_urls, "code_repo_urls"),
            (DATASET_REPO_URL_RE, dataset_urls, "dataset_repo_urls"),
            (CHECKPOINT_URL_RE, checkpoints, "checkpoints"),
            (SUPPLEMENT_URL_RE, supplementary, "supplementary_material"),
        ):
            for match in rx.findall(sentence):
                _add_item(
                    target,
                    group="reproducibility",
                    field=field_name,
                    value=_clean_url(match),
                    span=span,
                    method="explicit_url_match",
                    cap=MAX_URL_ITEMS,
                )

        for ddoi in DATASET_DOI_RE.findall(sentence):
            _add_item(
                dataset_dois,
                group="reproducibility",
                field="dataset_doi",
                value=_clean_url(ddoi),
                span=span,
                method="dataset_doi_match",
                cap=MAX_URL_ITEMS,
            )

        if CHECKPOINT_TEXT_RE.search(sentence) and not checkpoints:
            _add_item(
                checkpoints,
                group="reproducibility",
                field="checkpoints",
                value=sentence[:MAX_VALUE_CHARS].strip(),
                span=span,
                method="cue_sentence_match",
                cap=MAX_TEXT_ITEMS,
            )

        if SUPPLEMENT_TEXT_RE.search(sentence) and len(supplementary) < MAX_TEXT_ITEMS:
            _add_item(
                supplementary,
                group="reproducibility",
                field="supplementary_material",
                value=sentence[:MAX_VALUE_CHARS].strip(),
                span=span,
                method="cue_sentence_match",
                cap=MAX_TEXT_ITEMS,
            )

        if HYPERPARAM_RE.search(sentence):
            _add_item(
                hyperparams,
                group="reproducibility",
                field="hyperparameters_seeds_hardware",
                value=sentence[:MAX_VALUE_CHARS].strip(),
                span=span,
                method="cue_sentence_match",
                cap=MAX_TEXT_ITEMS,
            )

        if REPRO_INSTRUCTION_RE.search(sentence):
            _add_item(
                repro_instr,
                group="reproducibility",
                field="reproduction_instructions",
                value=sentence[:MAX_VALUE_CHARS].strip(),
                span=span,
                method="cue_sentence_match",
                cap=MAX_TEXT_ITEMS,
            )

        if lic_match := ARTIFACT_LICENSE_RE.search(sentence):
            _add_item(
                artifact_licenses,
                group="reproducibility",
                field="artifact_licenses",
                value=lic_match.group(0).strip(),
                span=span,
                method="license_pattern_match",
                cap=MAX_TEXT_ITEMS,
            )

        if g_match := GRANT_TEXT_RE.search(sentence):
            _add_item(
                text_grants,
                group="funding",
                field="funding_grants",
                value=g_match.group(0).strip()[:MAX_VALUE_CHARS],
                span=span,
                method="grant_pattern_match",
                cap=MAX_TEXT_ITEMS,
            )

        if COI_RE.search(sentence):
            _add_item(
                coi_statements,
                group="integrity",
                field="coi_declaration",
                value=sentence[:MAX_VALUE_CHARS].strip(),
                span=span,
                method="coi_pattern_match",
                cap=MAX_TEXT_ITEMS,
            )

    has_text = bool(spans)
    absent = FieldStatus.NOT_REPORTED.value if has_text else FieldStatus.SOURCE_UNAVAILABLE.value
    provider_grants = meta.get("grants") or []
    repro = {
        "code_repo_urls": code_urls,
        "code_availability": "available" if code_urls else "not_reported",
        "dataset_repo_urls": dataset_urls,
        "dataset_availability": "available" if (dataset_urls or dataset_dois) else "not_reported",
        "dataset_doi": dataset_dois,
        "checkpoints": checkpoints,
        "supplementary_material": supplementary,
        "hyperparameters_seeds_hardware": hyperparams,
        "reproduction_instructions": repro_instr,
        "artifact_licenses": artifact_licenses,
        "funding_grants_text": text_grants,
        "coi_declaration": coi_statements,
    }
    statuses = {
        "code_repo_url": FieldStatus.VERIFIED.value if code_urls else absent,
        "dataset_repo_url": FieldStatus.VERIFIED.value if dataset_urls else absent,
        "dataset_doi": FieldStatus.VERIFIED.value if dataset_dois else absent,
        "checkpoints": FieldStatus.VERIFIED.value if checkpoints else absent,
        "supplementary_material": FieldStatus.VERIFIED.value if supplementary else absent,
        "hyperparameters_seeds_hardware": FieldStatus.VERIFIED.value if hyperparams else absent,
        "reproduction_instructions": FieldStatus.VERIFIED.value if repro_instr else absent,
        "artifact_licenses": FieldStatus.VERIFIED.value if artifact_licenses else absent,
        "funding_grants": (
            FieldStatus.VERIFIED.value if (provider_grants or text_grants) else absent
        ),
        "coi_declaration": FieldStatus.VERIFIED.value if coi_statements else absent,
    }
    return repro, evidence_items, statuses
