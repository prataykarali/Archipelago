"""Topic eligibility, scholarly text normalization, and discovery option validation."""

from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any

from archipelago.scholarly.discovery.canonicalizer import normalize_title
from archipelago.scholarly.intelligence.relevance_engine import evaluate_relevance

DEFAULT_TOP_K = 30
MAX_TOP_K = 500
MAX_QUERY_CHARS = 200
MIN_TOPIC_CHARS = 3
MIN_PUBLICATION_YEAR = 1800
MAX_SHORT_FILTER_CHARS = 80
MAX_LONG_FILTER_CHARS = 120
MAX_PROVIDER_FILTER_CHARS = 60
HTML_UNESCAPE_PASSES = 3

VERSION_SUFFIX = re.compile(r"/v\d+$", re.IGNORECASE)
VALID_DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
QUERY_MODIFIERS = re.compile(r"\b(latest|recent|newest|papers|studies|research)\b", re.IGNORECASE)
SSM_QUERY_RE = re.compile(r"\b(?:state[- ]space|space state) models?\b", re.IGNORECASE)
SSM_EVIDENCE_RE = re.compile(
    r"\b(?:state[- ]space (?:models?|modelling|modeling|networks?)|"
    r"structured state space|selective state space|mamba|s4)\b",
    re.IGNORECASE,
)
SLM_CONCEPT_RE = re.compile(
    r"\b(small language models?|slms?|compact language models?|lightweight language models?|"
    r"tiny language models?|mini language models?|sub[- ]?billion|lfm2|mobilellm|tinyllama|phi-[23])\b",
    re.I,
)
EDGE_CONCEPT_RE = re.compile(
    r"\b(on[- ]device|edge devices?|edge inference|edge ai|edge intelligence|edge deployment|"
    r"mobile devices?|embedded devices?|microcontrollers?|mcu|npu|iot|smartphones?|local inference)\b",
    re.I,
)
EFF_CONCEPT_RE = re.compile(
    r"\b(efficien(?:t|cy)|quantiz(?:ation|ed|e)|pruning|distillation|compression|"
    r"low[- ]memory|dvfs|latency|energy[- ]efficient|lightweight|inference)\b",
    re.I,
)
QUERY_SLM_RE = re.compile(r"\b(small language models?|slms?)\b", re.I)
QUERY_EDGE_RE = re.compile(r"\b(on[- ]device|edge)\b", re.I)
QUERY_GNN_RE = re.compile(r"\b(graph neural networks?|gnns?)\b", re.I)
GNN_CONCEPT_RE = re.compile(
    r"\b(graph neural networks?|gnns?|graph convolutional|graph attention|message passing neural)\b",
    re.I,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")

SORT_DEFINITIONS: dict[str, dict[str, str]] = {
    "newest": {
        "label": "Newest publication",
        "definition": "Sorted descending by provider-reported publication_date (missing dates last).",
        "source": "Provider bibliographic metadata",
    },
    "relevance": {
        "label": "Query relevance",
        "definition": "Sorted by provider relevance order (tie-broken by publication date).",
        "source": "Upstream provider search ranking",
    },
    "citations": {
        "label": "Most cited",
        "definition": "Sorted by OpenAlex citation count only; papers without an OpenAlex observation sort last.",
        "source": "OpenAlex",
    },
    "foundational": {
        "label": "Foundational / High-impact relevant",
        "definition": "Sorted by OpenAlex citation count, then OpenAlex FWCI; missing values sort last.",
        "source": "OpenAlex",
    },
    "citations_per_year": {
        "label": "Citations per year",
        "definition": "Sorted by OpenAlex citations / max(1, current_year - pub_year + 1); missing values sort last.",
        "source": "OpenAlex",
    },
    "fwci": {
        "label": "Field-Weighted Citation Impact (FWCI)",
        "definition": "Sorted descending by OpenAlex FWCI; missing values sorted last.",
        "source": "OpenAlex",
    },
    "open_access": {
        "label": "Verified open access",
        "definition": "Verified open-access papers first, tie-broken by publication date.",
        "source": "OpenAlex / Semantic Scholar / arXiv / Europe PMC",
    },
    "evidence_completeness": {
        "label": "Verified metadata coverage",
        "definition": "Topic-eligible papers with more populated provider-backed paper, author identity, and venue fields first.",
        "source": "Extracted from provider metadata & abstracts",
    },
    "provider": {
        "label": "Provider order",
        "definition": "Preserves the canonicalized multi-provider return order.",
        "source": "Discovery orchestrator",
    },
}


def clean_scholarly_text(raw: str | None) -> str:
    """Decode single/double-escaped HTML entities, strip markup tags, normalize spaces."""
    text = raw or ""
    for _ in range(HTML_UNESCAPE_PASSES):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    return " ".join(_HTML_TAG_RE.sub(" ", text).split())


def assess_topic_eligibility(
    topic: str, title: str, abstract: str | None, fields: str = ""
) -> tuple[bool, str]:
    """Evaluate central-concept eligibility using semantic proximity and domain compatibility."""
    text_ta = " ".join((title or "", abstract or ""))
    query = re.sub(r"[^\w]+", " ", QUERY_MODIFIERS.sub(" ", topic).casefold()).strip()
    if not query:
        return False, "empty_query"
    if SSM_QUERY_RE.search(query) and not SSM_EVIDENCE_RE.search(title or ""):
        return False, "missing_central_concepts:state_space_model"
    if QUERY_SLM_RE.search(query) and QUERY_EDGE_RE.search(query):
        has_slm = bool(SLM_CONCEPT_RE.search(text_ta))
        has_edge = bool(EDGE_CONCEPT_RE.search(text_ta))
        has_eff = bool(EFF_CONCEPT_RE.search(text_ta))
        if has_slm and has_edge and has_eff:
            return True, "matched_slm_edge_efficiency_concepts"
        missing = [
            name
            for name, ok in (
                ("slm", has_slm),
                ("edge_on_device", has_edge),
                ("efficiency", has_eff),
            )
            if not ok
        ]
        return False, f"missing_central_concepts:{','.join(missing)}"
    if QUERY_GNN_RE.search(query) and not GNN_CONCEPT_RE.search(text_ta):
        return False, "missing_central_concepts:gnn"
    rel = evaluate_relevance(topic, title, abstract, fields)
    return bool(rel["eligible"]), str(rel["reason"])


def topic_matches(topic: str, title: str, abstract: str | None, fields: str = "") -> bool:
    """Require the named research concepts in provider title, abstract or fields."""
    ok, _reason = assess_topic_eligibility(topic, title, abstract, fields)
    return ok


def _version_key(row: dict[str, Any]) -> tuple[str, str, str, int | None] | None:
    """Unify explicit DOI versions only with matching title, author and year."""
    doi = row.get("doi") or ""
    if not VERSION_SUFFIX.search(doi):
        return None
    authors = row.get("authors") or []
    if not authors or not row.get("year"):
        return None
    return (
        VERSION_SUFFIX.sub("", doi.casefold()),
        normalize_title(row["title"]),
        authors[0]["name"].casefold().strip(),
        row["year"],
    )


def validate_options(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate user filters without clamping discovery pool below MAX_TOP_K."""
    topic = str(payload.get("topic") or "").strip()
    top_k = payload.get("top_k", DEFAULT_TOP_K)
    if not MIN_TOPIC_CHARS <= len(topic) <= MAX_QUERY_CHARS:
        raise ValueError("invalid_topic")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        raise ValueError("invalid_top_k")
    start = payload.get("year_from")
    end = payload.get("year_to")
    current = datetime.now(UTC).year
    if any(
        v is not None
        and (
            isinstance(v, bool)
            or not isinstance(v, int)
            or not MIN_PUBLICATION_YEAR <= v <= current + 1
        )
        for v in (start, end)
    ):
        raise ValueError("invalid_year")
    if start and end and start > end:
        raise ValueError("invalid_year_range")
    sort = str(payload.get("sort") or "newest").strip()
    if sort == "most_cited":
        sort = "citations"
    if sort not in SORT_DEFINITIONS:
        raise ValueError("invalid_sort")
    oa = payload.get("open_access")
    if oa is not None and not isinstance(oa, bool):
        raise ValueError("invalid_open_access")
    return {
        "topic": topic,
        "top_k": top_k,
        "year_from": start,
        "year_to": end,
        "sort": sort,
        "open_access": oa,
        "paper_type": str(payload.get("paper_type") or "").strip()[:MAX_SHORT_FILTER_CHARS],
        "field": str(payload.get("field") or "").strip()[:MAX_SHORT_FILTER_CHARS],
        "venue": str(payload.get("venue") or "").strip()[:MAX_LONG_FILTER_CHARS],
        "author": str(payload.get("author") or "").strip()[:MAX_LONG_FILTER_CHARS],
        "institution": str(payload.get("institution") or "").strip()[:MAX_LONG_FILTER_CHARS],
        "publisher": str(payload.get("publisher") or "").strip()[:MAX_LONG_FILTER_CHARS],
        "provider": str(payload.get("provider") or "").strip()[:MAX_PROVIDER_FILTER_CHARS],
    }
