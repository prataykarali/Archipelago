"""Three-sheet bibliometric export, with an internal legacy audit mode.

Metadata only: no ranking, scoring or composite metrics. Unknown values stay
empty (or "N/A" for provider metrics) and are never replaced by zero.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
import json
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .graph import author_key, build_graph, venue_key
from .workbook_extra import EXTRA_HEADERS, populate_extra_sheets

NA = "PROVIDER_FIELD_ABSENT"
LICENSE_RESTRICTED = "LICENSE_RESTRICTED"
HEADERS = {
    "Papers": [
        "Paper ID",
        "Title",
        "Year",
        "Publication date",
        "DOI",
        "URL",
        "arXiv ID",
        "OpenAlex ID",
        "Semantic Scholar ID",
        "Publication type",
        "Authors",
        "Author IDs",
        "Keywords and topics",
        "Research field",
        "Methods",
        "Datasets",
        "Evaluation metrics",
        "Abstract",
        "Venue ID",
        "Venue",
        "Publisher",
        "Citations",
        "Citation provider",
        "Open access",
        "License",
        "Retrieved at",
        "Evidence status",
        "Citations per year",
        "FWCI",
        "Published vs Preprint",
        "First online date",
        "Google Research status",
        "Google Scholar URL",
    ],
    "Authors": [
        "Author ID",
        "Name",
        "ORCID",
        "OpenAlex ID",
        "Semantic Scholar ID",
        "Affiliations (paper metadata)",
        "Provider affiliations",
        "Identity status",
        "Publication count",
        "Citation count",
        "h-index",
        "i10-index",
        "Primary research fields",
        "Representative papers",
        "Coauthor IDs",
        "Profile URL",
        "Source",
        "Metric definition",
        "Coverage",
        "Observed at",
        "Current/last-known affiliation",
        "Google Scholar search",
        "Google Scholar profile",
        "Identity confidence",
    ],
    "Venues": [
        "Venue ID",
        "Name",
        "Type",
        "Publisher",
        "ISSN",
        "Subject areas",
        "Open access",
        "Venue URL",
        "Journal Impact Factor",
        "CiteScore",
        "SJR",
        "CORE classification",
        "Other metrics",
        "Metric source",
        "Provider",
        "Retrieved at",
        "Paper IDs",
        "Venue category",
    ],
    "References": [
        "Source paper ID",
        "Referenced work ID",
        "Referenced paper ID (in collection)",
        "Title",
        "DOI",
        "Source",
    ],
    "Citation_Edges": ["Citing paper ID", "Cited paper ID", "Provider", "Relationship"],
    "Topic_Results": [
        "Topic",
        "Paper ID",
        "Collection order",
        "Ordering",
        "Membership basis",
        "Providers",
        "Retrieval status",
        "Retrieved at",
    ],
    "Sources_Provenance": [
        "Paper ID",
        "Provider",
        "Source URL",
        "Retrieved at",
        "License/access",
        "Evidence classification",
    ],
    "Errors_Review": ["Paper ID", "Issue", "Details"],
    "Run_Manifest": ["Field", "Value"],
    **EXTRA_HEADERS,
}
MAX_CELL_CHARS = 32000
LINK_COLUMNS = {"Papers": (5, 6), "Venues": (8,), "Authors": (16,), "Sources_Provenance": (3,)}


def safe_cell(value: Any) -> Any:
    """Prevent spreadsheet formula execution from untrusted metadata."""
    if value is None or isinstance(value, (int, float, bool, date)):
        return value
    text = str(value)[:MAX_CELL_CHARS]
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) or text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _names(items: list[Any]) -> str:
    return "; ".join(i["name"] if isinstance(i, dict) else str(i) for i in items)


def _date(value: str | None) -> date | str | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return value


def _metric(value: Any, missing_reason: str = NA) -> Any:
    return missing_reason if value is None else value


def build_workbook(run: dict[str, Any], mode: str = "standard") -> BytesIO:
    """Build the 83-metric export, compact 30-metric export, or internal audit workbook."""
    normalized_mode = (mode or "standard").strip().casefold()
    if normalized_mode == "standard":
        from .workbook_rankable import build_rankable_workbook

        return build_rankable_workbook(run)
    if normalized_mode == "compact":
        from .workbook_compact import build_compact_workbook

        return build_compact_workbook(run)
    if normalized_mode != "advanced":
        raise ValueError("invalid_export_mode")
    return _build_advanced_workbook(run)


def _build_advanced_workbook(run: dict[str, Any]) -> BytesIO:
    """Build typed, source-linked 14-sheet technical sheets without filling unknown metrics."""
    book = Workbook()
    default_sheet = book.active
    if default_sheet is not None:
        book.remove(default_sheet)
    sheets = {name: book.create_sheet(name) for name in HEADERS}
    for name, headers in HEADERS.items():
        sheet = sheets[name]
        sheet.append(headers)
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="17365D")
        sheet.auto_filter.ref = f"A1:{sheet.cell(1, len(headers)).coordinate}"
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = min(
                48, max(15, len(str(column[0].value)) + 3)
            )

    def add(name: str, values: list[Any]) -> None:
        sheets[name].append([safe_cell(value) for value in values])

    topic = run["options"]["topic"]
    graph = build_graph(run)
    coauthors: dict[str, set[str]] = {}
    for edge in graph["edges"]:
        if edge["type"] == "COAUTHORED_WITH":
            coauthors.setdefault(edge["source"], set()).add(edge["target"])
            coauthors.setdefault(edge["target"], set()).add(edge["source"])
    by_known: dict[str, dict[str, Any]] = {}
    for p in run["papers"]:
        pids = p.get("identifiers") or {}
        for k in (
            pids.get("openalex_id"),
            str(pids.get("openalex_id") or "").rsplit("/", 1)[-1],
            pids.get("semantic_scholar_id"),
        ):
            if k:
                by_known[str(k)] = p
        d = pids.get("doi") or p.get("doi")
        if d:
            dn = str(d).strip().casefold().removeprefix("https://doi.org/")
            by_known[dn] = p
            by_known[f"https://doi.org/{dn}"] = p
    observations = {row["id"]: row for row in run.get("author_observations", [])}
    statuses = {s.get("source"): s.get("status") for s in run.get("sources", [])}
    authors: dict[str, dict[str, Any]] = {}
    venues: dict[str, dict[str, Any]] = {}
    for paper in run["papers"]:
        pid = paper["paper_id"]
        ids = paper["identifiers"]
        author_ids = [author_key(paper, i) for i in range(len(paper["authors"]))]
        vid = venue_key(paper)
        evidence = paper.get("source_metadata", {})
        add(
            "Papers",
            [
                pid,
                paper["title"],
                paper["year"],
                _date(paper["publication_date"]),
                paper["doi"],
                paper["url"],
                ids.get("arxiv_id"),
                ids.get("openalex_id"),
                ids.get("semantic_scholar_id"),
                paper.get("publication_type"),
                "; ".join(a["name"] for a in paper["authors"]),
                "; ".join(author_ids),
                _names(paper.get("topics") or []),
                _names(paper["research_field"])
                if isinstance(paper.get("research_field"), list)
                else paper.get("research_field"),
                _names(paper.get("methods") or []),
                _names(paper.get("datasets") or []),
                _names(paper.get("evaluation_metrics") or []),
                paper.get("abstract"),
                vid,
                paper["venue"],
                paper.get("publisher") or evidence.get("publisher"),
                paper["citation_count"],
                paper["citation_provider"],
                paper.get("is_open_access"),
                paper.get("license"),
                paper.get("retrieved_at") or run["retrieved_at"],
                paper["evidence_status"],
                paper.get("citations_per_year"),
                paper.get("fwci"),
                paper.get("published_vs_preprint"),
                _date(paper.get("first_online_date")),
                ", ".join((paper.get("google_research") or {}).get("classifications") or ["NONE"]),
                paper.get("google_scholar_url"),
            ],
        )
        sheets["Papers"].cell(sheets["Papers"].max_row, 4).number_format = "yyyy-mm-dd"
        for index, author in enumerate(paper["authors"]):
            entry = authors.setdefault(
                author_ids[index], {"author": author, "papers": [], "ids": ids}
            )
            entry["papers"].append(paper)
            entry["index"] = index
            entry["source_paper"] = paper
        if vid:
            venues.setdefault(vid, {"paper": paper, "papers": []})["papers"].append(paper)
        for reference in paper["references"]:
            cited = (
                (
                    by_known.get(reference)
                    or by_known.get(reference.rsplit("/", 1)[-1])
                    or by_known.get(reference.strip().casefold().removeprefix("https://doi.org/"))
                )
                if isinstance(reference, str)
                else None
            )
            add(
                "References",
                [
                    pid,
                    reference,
                    cited["paper_id"] if cited and cited["paper_id"] != pid else None,
                    cited["title"] if cited else None,
                    cited["doi"] if cited else None,
                    paper["citation_provider"],
                ],
            )
        providers = sorted(
            {s.get("source_type") for s in paper["provenance"] if s.get("source_type")}
        )
        rel = paper.get("relevance_classification") or {}
        membership_basis = (
            f"{rel.get('rule_version', 'archipelago.relevance.v2')}: "
            f"{rel.get('label', 'RELEVANT')} ({paper.get('eligibility_reason') or rel.get('reason') or 'semantic_match'})"
        )
        add(
            "Topic_Results",
            [
                topic,
                pid,
                paper.get("collection_order") or paper.get("rank"),
                run.get("ordering"),
                membership_basis,
                "; ".join(providers),
                "; ".join(f"{p}={statuses.get(p, 'unknown')}" for p in providers),
                paper.get("retrieved_at") or run["retrieved_at"],
            ],
        )
        for source in paper["provenance"]:
            add(
                "Sources_Provenance",
                [
                    pid,
                    source.get("source_type"),
                    source.get("source_url"),
                    source.get("fetched_at"),
                    paper.get("license")
                    or ("open access" if paper.get("is_open_access") else None),
                    f"{paper['evidence_status']} | id={source.get('source_record_id') or 'n/a'} | {source.get('contribution_type') or 'discovery'}",
                ],
            )
        if not paper.get("abstract"):
            add("Errors_Review", [pid, "abstract_unavailable", "No abstract in provider response"])
        if paper.get("retraction_status") is True:
            add("Errors_Review", [pid, "retracted", "Provider marked work retracted"])
        for match in paper["identity_review"]:
            add("Errors_Review", [pid, "ambiguous_identity", match])
        if not ids.get("doi"):
            add("Errors_Review", [pid, "doi_unavailable", "Other provider identifier retained"])
    author_rows_meta: list[dict[str, Any]] = []
    venue_rows_meta: list[dict[str, Any]] = []
    for key, entry in authors.items():
        author = entry["author"]
        source_paper = entry["source_paper"]
        smeta = source_paper.get("source_metadata") or {}
        provider_ids = smeta.get("author_openalex_ids") or []
        provider_id = provider_ids[entry["index"]] if entry["index"] < len(provider_ids) else None
        s2_ids = smeta.get("author_s2_ids") or []
        s2_id = s2_ids[entry["index"]] if entry["index"] < len(s2_ids) else None
        short = (
            provider_id.rsplit("/", 1)[-1] if provider_id else (f"s2:{s2_id}" if s2_id else None)
        )
        orcid_raw = str(author.get("orcid") or "").rsplit("/", 1)[-1]
        matched_obs: list[dict[str, Any]] = []
        for candidate_key in (
            provider_id.rsplit("/", 1)[-1] if provider_id else None,
            f"s2:{s2_id}" if s2_id else None,
            f"orcid:{orcid_raw}" if orcid_raw else None,
        ):
            if candidate_key and candidate_key in observations:
                matched_obs.append(observations[candidate_key])
        fields = sorted({str(t) for p in entry["papers"] for t in (p.get("topics") or [])[:3]})
        rows_to_emit = matched_obs or [{}]
        for observation in rows_to_emit:
            metrics = observation.get("metrics") or {}
            missing_status = (
                observation.get("enrichment_status")
                if observation
                else ("ENRICHMENT_PENDING" if short else "IDENTITY_UNRESOLVED")
            )
            if missing_status == "AVAILABLE":
                missing_status = "PROVIDER_FIELD_ABSENT"
            obs_short = observation.get("id") or short
            author_rows_meta.append({"key": key, "short": obs_short, "obs": observation})
            profile_url = (
                observation.get("source_url")
                or (
                    f"https://openalex.org/{short}"
                    if short and not str(short).startswith(("s2:", "orcid:"))
                    else None
                )
                or (f"https://www.semanticscholar.org/author/{s2_id}" if s2_id else None)
                or (f"https://orcid.org/{orcid_raw}" if orcid_raw else None)
            )
            add(
                "Authors",
                [
                    key,
                    observation.get("name") or author["name"],
                    observation.get("orcid") or author.get("orcid"),
                    provider_id,
                    s2_id,
                    "; ".join(author.get("institutions") or []),
                    "; ".join(
                        str(a["institution"])
                        for a in observation.get("affiliations") or []
                        if a.get("institution")
                    ),
                    observation.get("identity_review_status")
                    or observation.get("identity_status")
                    or (
                        "provider_linked"
                        if (provider_id or s2_id or orcid_raw)
                        else "unverified_name_only"
                    ),
                    _metric(metrics.get("publication_count"), missing_status),
                    _metric(metrics.get("citation_count"), missing_status),
                    _metric(metrics.get("h_index"), missing_status),
                    _metric(metrics.get("i10_index"), missing_status),
                    "; ".join(observation.get("topics") or fields),
                    "; ".join(p["paper_id"] for p in entry["papers"][:3]),
                    "; ".join(sorted(coauthors.get(key, ()))),
                    profile_url,
                    observation.get("provider") or "paper metadata",
                    metrics.get("definition"),
                    metrics.get("coverage"),
                    observation.get("retrieved_at"),
                    "; ".join(
                        str(a["institution"])
                        for a in observation.get("current_affiliations") or []
                        if a.get("institution")
                    )
                    or None,
                    observation.get("google_scholar_search_url"),
                    observation.get("google_scholar_profile_url") or "NOT_AVAILABLE",
                    observation.get("identity_confidence")
                    or (
                        "high_provider_id"
                        if (provider_id or s2_id or orcid_raw)
                        else "low_name_only"
                    ),
                ],
            )
    for vid, entry in venues.items():
        paper = entry["paper"]
        details = paper.get("venue_details") or {}
        issn = details.get("issn") or []
        if isinstance(issn, str):
            issn = [issn]
        subjects = sorted({str(t) for p in entry["papers"] for t in (p.get("topics") or [])[:2]})
        other_parts = [
            f"{k}={details[k]}"
            for k in (
                "openalex_2yr_mean_citedness",
                "h_index",
                "i10_index",
                "works_count",
                "is_in_doaj",
            )
            if details.get(k) is not None
        ]
        venue_rows_meta.append({"vid": vid, "details": details})
        add(
            "Venues",
            [
                vid,
                paper["venue"],
                details.get("type"),
                details.get("publisher"),
                "; ".join(issn),
                "; ".join(subjects),
                details.get("open_access"),
                details.get("url"),
                _metric(details.get("impact_factor"), LICENSE_RESTRICTED),
                _metric(details.get("citescore"), LICENSE_RESTRICTED),
                _metric(details.get("sjr"), LICENSE_RESTRICTED),
                _metric(details.get("core_rank"), LICENSE_RESTRICTED),
                "; ".join(other_parts) if other_parts else NA,
                "OpenAlex source profile (Clarivate JIF/CiteScore/SJR are LICENSE_RESTRICTED)"
                if other_parts
                else "None retrieved (licensed or restricted metrics are not scraped)",
                details.get("provider"),
                details.get("retrieved_at") or run["retrieved_at"],
                "; ".join(p["paper_id"] for p in entry["papers"]),
                details.get("venue_category"),
            ],
        )
    populate_extra_sheets(add, run, author_rows_meta, venue_rows_meta)
    for edge in graph["edges"]:
        if edge["type"] == "CITES":
            add(
                "Citation_Edges",
                [
                    edge["source"].removeprefix("paper:"),
                    edge["target"].removeprefix("paper:"),
                    edge["provider"],
                    "CITES",
                ],
            )
    kinds: dict[str, int] = {}
    for node in graph["nodes"]:
        kinds[node["kind"]] = kinds.get(node["kind"], 0) + 1
    sort_meta = run.get("sort_metadata") or {}
    prov_sel = run.get("provider_selection") or {}
    enr_audit = run.get("enrichment_audit") or {}
    failed_enr = {
        p: v.get("failures", [])
        for p, v in (enr_audit.get("providers") or {}).items()
        if v.get("failures")
    }
    manifest = {
        "topic": topic,
        "requested_count": run["options"].get("top_k"),
        "query_parameters": json.dumps(run["options"], sort_keys=True),
        "executed_at": run["retrieved_at"],
        "software_version": run.get("schema"),
        "candidate_count": run.get("candidate_count"),
        "filtered_count": run.get("filtered_count"),
        "selected_count": len(run["papers"]),
        "ordering": run.get("ordering"),
        "sort_algorithm": sort_meta.get("selected") or run.get("ordering"),
        "sort_version": sort_meta.get("version") or "archipelago.sort.v2",
        "sort_definition": sort_meta.get("definition") or "Sorted by selected ordering",
        "relevance_rule_version": "archipelago.relevance.v2",
        "candidate_waterfall": json.dumps(prov_sel.get("waterfall", {}), sort_keys=True),
        "source_contributions": json.dumps(
            prov_sel.get("source_contributions", {}), sort_keys=True
        ),
        "failed_enrichment_requests": json.dumps(failed_enr, sort_keys=True),
        "query_disambiguation": json.dumps(run.get("query_disambiguation") or {}, sort_keys=True),
        "provider_status": json.dumps(run.get("sources", []), sort_keys=True),
        "provider_selection": json.dumps(prov_sel, sort_keys=True),
        "google_scholar_link": run.get("google_scholar_url") or NA,
        "provider_versions": "unavailable from responses",
        "graph_nodes": json.dumps(kinds, sort_keys=True),
        "graph_edges": len(graph["edges"]),
        "compatibility": "14-sheet research intelligence workbook",
    }
    for key, value in manifest.items():
        add("Run_Manifest", [key, value])
    for name, columns in LINK_COLUMNS.items():
        for row in sheets[name].iter_rows(min_row=2):
            for index in columns:
                cell = row[index - 1]
                if isinstance(cell.value, str) and cell.value.startswith(("https://", "http://")):
                    cell.hyperlink = cell.value
                    cell.style = "Hyperlink"
                elif name == "Papers" and index == 5 and cell.value:
                    cell.hyperlink = f"https://doi.org/{cell.value}"
                    cell.style = "Hyperlink"
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
