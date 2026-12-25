"""Row aggregation, identity metadata, and provenance resolution for the 3-sheet export."""

from __future__ import annotations

import re
from typing import Any

from .graph import author_key
from .metric_registry import METRIC_SPECS

STATUS_IDENTITY_UNRESOLVED = "IDENTITY_UNRESOLVED"
STATUS_INSUFFICIENT_DATA = "INSUFFICIENT_SOURCE_DATA"
STATUS_LICENSE_RESTRICTED = "LICENSE_RESTRICTED"
STATUS_NOT_APPLICABLE = "NOT_APPLICABLE"
STATUS_NOT_PUBLICLY_REPORTED = "NOT_PUBLICLY_REPORTED"
STATUS_SOURCE_NOT_ACCESSIBLE = "SOURCE_NOT_ACCESSIBLE"

STATUS_TOKENS = frozenset(
    {
        STATUS_IDENTITY_UNRESOLVED,
        STATUS_INSUFFICIENT_DATA,
        STATUS_LICENSE_RESTRICTED,
        STATUS_NOT_APPLICABLE,
        STATUS_NOT_PUBLICLY_REPORTED,
        STATUS_SOURCE_NOT_ACCESSIBLE,
    }
)

IDENTITY_COLUMNS: dict[str, tuple[str, ...]] = {
    "AUTHORS": (
        "Author ID", "Author Name", "ORCID", "OpenAlex Author ID", "Semantic Scholar Author ID",
        "Current Affiliation", "Country", "Historical Affiliations", "Profile URL",
        "Research Interests", "Cohort Paper IDs & Positions", "Identity Confidence",
        "Profile Completeness", "Ranking Eligibility",
    ),
    "PUBLICATIONS": (
        "Venue ID", "Venue Name", "Venue Category", "Print / Electronic ISSN", "ISSN-L",
        "Publisher", "Official Website", "Subject Categories", "DOAJ Indexed", "Scopus Indexed",
        "Web of Science Indexed", "Ranking Year / Category", "Metric Scope",
    ),
    "PAPERS": (
        "Paper ID", "Paper Title", "Authors", "Author IDs", "Venue", "Venue Category",
        "Venue ID", "Year", "First Public Date", "Citation Snapshot Date",
        "Affiliation Metadata", "DOI", "Provider URL", "Repository / OA URL", "Date Precision",
    ),
}

PRIMARY_HIGHLIGHT_METRICS: dict[str, frozenset[str]] = {
    "AUTHORS": frozenset({
        "h-index", "i10-index", "i20-index", "i50-index", "i100-index",
        "g-index", "e-index", "m-quotient", "Total citations", "Citation velocity", "FWCI",
    }),
    "PUBLICATIONS": frozenset({
        "Journal Impact Factor (JIF)", "CiteScore", "SJR", "h-index", "i10-index", "i100-index",
        "g-index", "Total citations", "Two-year mean citedness", "FWCI",
        "Cited publication percentage",
    }),
    "PAPERS": frozenset({
        "Total citation count", "Citations per year", "Citation velocity", "FWCI", "RCR",
    }),
}

_INVENTORY_REQUIRED_AUTHOR_METRICS = frozenset(
    {
        "g-index",
        "m-quotient",
        "h5-index",
        "Median citations",
        "Career duration",
    }
)
_VENUE_CATEGORY_LABELS = {
    "peer_reviewed_journal": "Journal",
    "peer_reviewed_conference": "Conference",
    "preprint_repository": "Preprint repository",
    "workshop": "Workshop",
    "institutional_listing": "Institutional listing",
}
_ORCID_RE = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", re.IGNORECASE)
_OPENALEX_AUTHOR_RE = re.compile(r"A\d+$")
_ISO_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_ISO_MONTH_RE = re.compile(r"^\d{4}-\d{2}")
_ISO_YEAR_RE = re.compile(r"^\d{4}")
_MAX_INTERESTS = 5
_MAX_SUBJECTS = 6
_MAX_HISTORICAL_AFFS = 8
_ISO_DATE_LEN = 10


def _bare_orcid(raw: Any) -> str | None:
    match = _ORCID_RE.search(str(raw or ""))
    return match.group(1).upper() if match else None


def _bare_oa_author(raw: Any) -> str | None:
    candidate = str(raw or "").rsplit("/", 1)[-1].strip()
    return candidate if _OPENALEX_AUTHOR_RE.fullmatch(candidate) else None


def _safe_http_url(raw: Any) -> str | None:
    text = str(raw or "").strip()
    return text if text.startswith(("https://", "http://")) else None


def _join_unique(values: list[str], limit: int | None = None) -> str | None:
    unique = list(dict.fromkeys(v.strip() for v in values if v and v.strip()))
    if limit is not None:
        unique = unique[:limit]
    return "; ".join(unique) if unique else None


def format_venue_category(details: dict[str, Any], paper: dict[str, Any] | None = None) -> str:
    """Map internal venue_category enum to gold-standard display label."""
    cat = str(details.get("venue_category") or "").strip().casefold()
    if cat in _VENUE_CATEGORY_LABELS:
        return _VENUE_CATEGORY_LABELS[cat]
    if paper and str(paper.get("published_vs_preprint") or "").casefold() == "preprint":
        return "Preprint repository"
    return "Unverified"


def is_preprint_venue(details: dict[str, Any]) -> bool:
    """Return True if the venue represents a preprint repository."""
    return str(details.get("venue_category") or "").strip().casefold() == "preprint_repository"


def _is_corresponding(paper: dict[str, Any], index: int, author_name: str) -> bool:
    metadata = paper.get("source_metadata") or {}
    corr_indices = metadata.get("corresponding_author_indices") or paper.get("corresponding_author_indices")
    if isinstance(corr_indices, list) and index in corr_indices:
        return True
    corr_names = metadata.get("corresponding_authors") or paper.get("corresponding_authors") or []
    norm_name = " ".join(author_name.casefold().split())
    return any(" ".join(str(name).casefold().split()) == norm_name for name in corr_names if name)


def collect_authors(
    papers: list[dict[str, Any]],
    observations: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Aggregate deduplicated author rows with full identity metadata and cohort positions."""
    from .workbook_standard import _valid_author_name

    authors: dict[str, dict[str, Any]] = {}
    for paper in papers:
        paper_id = str(paper.get("paper_id") or "")
        metadata = paper.get("source_metadata") or {}
        oa_ids = metadata.get("author_openalex_ids") or []
        s2_ids = metadata.get("author_s2_ids") or []
        paper_topics = [str(t) for t in (paper.get("topics") or []) if t]
        for index, author in enumerate(paper.get("authors") or []):
            if not isinstance(author, dict) or not _valid_author_name(author):
                continue
            key = author_key(paper, index)
            name = str(author.get("name") or "").strip()
            oa_id = _bare_oa_author(oa_ids[index]) if index < len(oa_ids) else None
            s2_raw = s2_ids[index] if index < len(s2_ids) else None
            s2_id = str(s2_raw).strip() if s2_raw and str(s2_raw).strip().isdigit() else None
            orcid = _bare_orcid(author.get("orcid"))
            obs = observations.get(oa_id) if oa_id else None
            if obs is None and s2_id:
                obs = observations.get(f"s2:{s2_id}")
            if obs is None and orcid:
                obs = observations.get(f"orcid:{orcid}")
            entry = authors.setdefault(
                key,
                {
                    "key": key,
                    "name": name,
                    "oa_id": oa_id,
                    "s2_id": s2_id,
                    "orcid": orcid,
                    "obs": None,
                    "positions": [],
                    "paper_topics": [],
                    "paper_affs": [],
                },
            )
            if not entry["oa_id"] and oa_id:
                entry["oa_id"] = oa_id
            if not entry["s2_id"] and s2_id:
                entry["s2_id"] = s2_id
            if not entry["orcid"] and orcid:
                entry["orcid"] = orcid
            if (entry["obs"] is None and obs is not None) or (
                entry["obs"] is not None
                and entry["obs"].get("provider") != "openalex"
                and obs is not None
                and obs.get("provider") == "openalex"
            ):
                entry["obs"] = obs
            pos_label = f"{paper_id} (#{index + 1}, corresponding)" if _is_corresponding(paper, index, name) else f"{paper_id} (#{index + 1})"
            if pos_label not in entry["positions"]:
                entry["positions"].append(pos_label)
            for topic in paper_topics[:3]:
                if topic not in entry["paper_topics"]:
                    entry["paper_topics"].append(topic)
            for inst in author.get("institutions") or []:
                if inst and str(inst) not in entry["paper_affs"]:
                    entry["paper_affs"].append(str(inst))
    return authors


def build_author_identity(entry: dict[str, Any]) -> tuple[list[Any], dict[str, Any], str | None]:
    """Build the 14 AUTHORS identity cells, context flags, and optional profile URL."""
    obs: dict[str, Any] | None = entry.get("obs")
    resolved_obs = (
        obs
        if obs
        and obs.get("provider") in {"openalex", "semantic_scholar"}
        and obs.get("enrichment_status") == "AVAILABLE"
        else None
    )
    is_resolved = resolved_obs is not None
    prov = str((resolved_obs or {}).get("provider") or "")
    orcid = _bare_orcid((resolved_obs or obs or {}).get("orcid")) or entry.get("orcid")
    oa_id = (_bare_oa_author((resolved_obs or {}).get("id")) if prov == "openalex" else None) or entry.get("oa_id")
    s2_id = (str((resolved_obs or {}).get("id")).removeprefix("s2:") if prov == "semantic_scholar" else None) or entry.get("s2_id")

    if not is_resolved:
        identity = [
            entry["key"],
            entry["name"],
            orcid or STATUS_IDENTITY_UNRESOLVED,
            oa_id or STATUS_IDENTITY_UNRESOLVED,
            s2_id or STATUS_IDENTITY_UNRESOLVED,
            STATUS_IDENTITY_UNRESOLVED,
            STATUS_IDENTITY_UNRESOLVED,
            STATUS_IDENTITY_UNRESOLVED,
            STATUS_IDENTITY_UNRESOLVED,
            STATUS_IDENTITY_UNRESOLVED,
            "; ".join(entry["positions"]),
            "Unresolved",
            "Unavailable",
            "Excluded — identity unresolved",
        ]
        return identity, {"resolved": False}, None

    current_affs = [
        str(a["institution"])
        for a in (resolved_obs.get("current_affiliations") or [])
        if isinstance(a, dict) and a.get("institution")
    ]
    all_affs = [
        str(a["institution"])
        for a in (resolved_obs.get("affiliations") or [])
        if isinstance(a, dict) and a.get("institution")
    ]
    countries = [
        str(a["country_code"]).upper()
        for a in (resolved_obs.get("current_affiliations") or resolved_obs.get("affiliations") or [])
        if isinstance(a, dict) and a.get("country_code")
    ]
    if not current_affs and entry["paper_affs"]:
        current_affs = entry["paper_affs"][:2]
    if not all_affs and current_affs:
        all_affs = list(current_affs)
    default_url = (
        f"https://openalex.org/{oa_id}"
        if prov == "openalex" and oa_id
        else (f"https://www.semanticscholar.org/author/{s2_id}" if s2_id else None)
    )
    profile_url = _safe_http_url(resolved_obs.get("source_url")) or default_url
    obs_topics = [str(t) for t in (resolved_obs.get("topics") or []) if t]
    interests = _join_unique(obs_topics or entry["paper_topics"], limit=_MAX_INTERESTS)
    confidence = "ORCID-linked (provider)" if orcid else f"Provider ID linked ({'OpenAlex' if prov == 'openalex' else 'Semantic Scholar'})"

    identity = [
        entry["key"],
        str(resolved_obs.get("name") or entry["name"]),
        orcid or STATUS_NOT_PUBLICLY_REPORTED,
        oa_id or STATUS_NOT_PUBLICLY_REPORTED,
        s2_id or STATUS_NOT_PUBLICLY_REPORTED,
        _join_unique(current_affs) or STATUS_NOT_PUBLICLY_REPORTED,
        _join_unique(countries) or STATUS_NOT_PUBLICLY_REPORTED,
        _join_unique(all_affs, limit=_MAX_HISTORICAL_AFFS) or STATUS_NOT_PUBLICLY_REPORTED,
        profile_url or STATUS_NOT_PUBLICLY_REPORTED,
        interests or STATUS_NOT_PUBLICLY_REPORTED,
        "; ".join(entry["positions"]),
        confidence,
        f"{'OpenAlex' if prov == 'openalex' else 'Semantic Scholar'} profile (global; completeness unverified)",
        "Eligible (global profile)",
    ]
    return identity, {"resolved": True}, profile_url


def build_publication_identity(
    venue_id: str,
    name: str,
    details: dict[str, Any],
    venue_papers: list[dict[str, Any]],
) -> tuple[list[Any], dict[str, Any], str | None]:
    """Build the 13 PUBLICATIONS identity cells, context flags, and optional website URL."""
    preprint = is_preprint_venue(details) or (
        bool(venue_papers)
        and str(venue_papers[0].get("published_vs_preprint") or "").casefold() == "preprint"
    )
    cat_label = format_venue_category(details, venue_papers[0] if venue_papers else None)
    raw_issn = details.get("issn") or []
    issn_list = [raw_issn] if isinstance(raw_issn, str) else list(raw_issn)
    issn_display = STATUS_NOT_APPLICABLE if preprint else (_join_unique([str(i) for i in issn_list]) or STATUS_NOT_PUBLICLY_REPORTED)
    issn_l = STATUS_NOT_APPLICABLE if preprint else (str(details.get("issn_l") or "").strip() or STATUS_NOT_PUBLICLY_REPORTED)
    publisher = str(details.get("publisher") or "").strip() or STATUS_NOT_PUBLICLY_REPORTED
    website = _safe_http_url(details.get("url"))
    subjects_raw = [str(t) for t in (details.get("topics") or []) if t]
    if not subjects_raw:
        subjects_raw = [str(t) for p in venue_papers for t in (p.get("topics") or [])[:2] if t]
    subjects = _join_unique(subjects_raw, limit=_MAX_SUBJECTS) or STATUS_NOT_PUBLICLY_REPORTED
    doaj_flag = details.get("is_in_doaj")
    if doaj_flag is True:
        doaj_text = (
            "Yes (DOAJ verified — directory listing, not a ranking)"
            if cat_label == "Journal"
            else "Yes (OpenAlex DOAJ flag)"
        )
    elif doaj_flag is False:
        doaj_text = "No (not listed in DOAJ)" if cat_label == "Journal" else "No (OpenAlex DOAJ flag)"
    else:
        doaj_text = STATUS_NOT_PUBLICLY_REPORTED
    licensed_na = STATUS_NOT_APPLICABLE if preprint else STATUS_LICENSE_RESTRICTED
    metric_scope = (
        "Not applicable (preprint repository)"
        if preprint
        else "Whole-source OpenAlex indicator (not topic-specific)"
    )
    identity = [
        venue_id,
        name,
        cat_label,
        issn_display,
        issn_l,
        publisher,
        website or STATUS_NOT_PUBLICLY_REPORTED,
        subjects,
        doaj_text,
        licensed_na,
        licensed_na,
        licensed_na,
        metric_scope,
    ]
    return identity, {"preprint": preprint}, website


def _date_precision(raw: str | None) -> str:
    text = str(raw or "").strip()
    if _ISO_DAY_RE.match(text):
        return "day"
    if _ISO_MONTH_RE.match(text):
        return "month"
    if _ISO_YEAR_RE.match(text):
        return "year"
    return "unknown"


def build_paper_identity(
    paper: dict[str, Any],
    author_names: str,
    author_ids: str,
    venue_id: str | None,
    run: dict[str, Any],
) -> tuple[list[Any], dict[str, Any], dict[int, str]]:
    """Build the 15 PAPERS identity cells, context flags, and hyperlink targets by 1-based column."""
    venue_details = paper.get("venue_details") or {}
    preprint = is_preprint_venue(venue_details) or str(paper.get("published_vs_preprint") or "").casefold() == "preprint"
    cat_label = format_venue_category(venue_details, paper)
    raw_year = paper.get("year")
    year_val: int | str = int(raw_year) if isinstance(raw_year, int) and not isinstance(raw_year, bool) else (
        int(str(raw_year)[:4]) if str(raw_year or "")[:4].isdigit() else STATUS_NOT_PUBLICLY_REPORTED
    )
    first_pub_raw = str(paper.get("first_online_date") or paper.get("publication_date") or "").strip()
    first_pub = first_pub_raw[:_ISO_DATE_LEN] if first_pub_raw else (str(year_val) if isinstance(year_val, int) else STATUS_NOT_PUBLICLY_REPORTED)
    snap_raw = str(paper.get("retrieved_at") or run.get("retrieved_at") or "").strip()
    snapshot_date = snap_raw[:_ISO_DATE_LEN] if snap_raw else STATUS_NOT_PUBLICLY_REPORTED
    has_affs = any(
        isinstance(a, dict) and (a.get("institutions") or [])
        for a in (paper.get("authors") or [])
    ) or bool(paper.get("institutions_distinct_count"))
    aff_meta = "Indexed" if has_affs else STATUS_NOT_PUBLICLY_REPORTED
    doi = str(paper.get("doi") or "").strip().removeprefix("https://doi.org/")
    ids = paper.get("identifiers") or {}
    provider_url = _safe_http_url(ids.get("openalex_id") or paper.get("url"))
    oa_url = _safe_http_url(paper.get("oa_url") or paper.get("pdf_url"))
    pmid = str(ids.get("pubmed_id") or ids.get("pmid") or "").strip()
    links: dict[int, str] = {}
    if doi:
        links[12] = f"https://doi.org/{doi}"
    if provider_url:
        links[13] = provider_url
    if oa_url:
        links[14] = oa_url
    identity = [
        str(paper.get("paper_id") or ""),
        str(paper.get("title") or ""),
        author_names,
        author_ids,
        str(paper.get("venue") or STATUS_NOT_PUBLICLY_REPORTED),
        cat_label,
        venue_id or STATUS_NOT_PUBLICLY_REPORTED,
        year_val,
        first_pub,
        snapshot_date,
        aff_meta,
        doi or STATUS_NOT_PUBLICLY_REPORTED,
        provider_url or STATUS_NOT_PUBLICLY_REPORTED,
        oa_url or STATUS_NOT_PUBLICLY_REPORTED,
        _date_precision(first_pub_raw or (str(year_val) if isinstance(year_val, int) else "")),
    ]
    return identity, {"preprint": preprint, "has_pmid": bool(pmid)}, links


def resolve_metric_cell(
    sheet_name: str,
    metric_name: str,
    value: Any,
    context: dict[str, Any],
) -> tuple[int | float | str, str | None]:
    """Return (cell_value, optional_provenance_comment) for one metric cell."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value, None
    if isinstance(value, str) and value in STATUS_TOKENS:
        if sheet_name == "PAPERS" and metric_name == "Self-citation rate (%)" and value == STATUS_NOT_APPLICABLE:
            return value, "Not applicable: zero classified incoming citations."
        if sheet_name == "PAPERS" and metric_name in {"Non-self citation count", "Self-citation count", "Self-citation rate (%)"}:
            return value, "Unavailable: classified same-universe citation graph not available."
        return value, "Not reported by connected providers."

    spec = METRIC_SPECS[sheet_name][metric_name]
    if sheet_name == "AUTHORS":
        if not context.get("resolved"):
            return STATUS_IDENTITY_UNRESOLVED, "Author identity unresolved or unlinked to an OpenAlex profile."
        if metric_name in _INVENTORY_REQUIRED_AUTHOR_METRICS:
            return STATUS_INSUFFICIENT_DATA, "Requires complete verified author publication inventory."
        return STATUS_INSUFFICIENT_DATA, "Not reported on the linked provider profile."

    if sheet_name == "PUBLICATIONS":
        if spec.missing_status == STATUS_LICENSE_RESTRICTED:
            return STATUS_LICENSE_RESTRICTED, "Not reported by connected providers for this venue."
        if context.get("preprint"):
            return (
                STATUS_NOT_APPLICABLE,
                "Not applicable: preprint repositories are not evaluated with journal/conference metrics.",
            )
        return spec.missing_status, "Not reported by connected providers for this venue."

    # PAPERS
    if metric_name == "RCR" and not context.get("has_pmid"):
        return STATUS_NOT_APPLICABLE, "Not applicable: work is not PubMed-indexed (no PMID)."
    if metric_name == "Publication-year citation percentile":
        return (
            STATUS_INSUFFICIENT_DATA,
            "Disabled: coarse OpenAlex all-field integer band lacks precision and discrimination.",
        )
    if metric_name == "Influential citation count":
        return (
            STATUS_NOT_PUBLICLY_REPORTED,
            "Semantic Scholar-specific indicator (distinct from OpenAlex Total citation count); "
            "not reported for this identifier (never replaced with 0).",
        )
    if metric_name in {"Non-self citation count", "Self-citation count", "Self-citation rate (%)"}:
        return STATUS_INSUFFICIENT_DATA, "Unavailable: classified same-universe citation graph not available."
    if metric_name in {"FWCI", "Field-normalized citation percentile"}:
        if context.get("preprint"):
            return STATUS_NOT_APPLICABLE, "Not applicable: preprint works are excluded from calibrated field normalization."
        return STATUS_NOT_PUBLICLY_REPORTED, "Not reported by OpenAlex for this work."
    return spec.missing_status, "Not reported by connected providers."
