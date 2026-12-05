"""Registry builders and Authors/Publications sheet writers for workbook_standard.py."""

from __future__ import annotations

from typing import Any

from .graph import author_key, venue_key
from .ranking_metrics import (
    author_average_citations,
    author_m_quotient,
    author_recent_citations,
    comparable_venue_metrics,
    nonnegative_number,
    relevance_score,
)
from .workbook_standard_styles import (
    COL_W_AFFIL,
    COL_W_AVG,
    COL_W_BENCH,
    COL_W_CATEGORY,
    COL_W_CIT,
    COL_W_DATE,
    COL_W_H_IDX,
    COL_W_I10,
    COL_W_LINK,
    COL_W_M_QUOT,
    COL_W_METHOD,
    COL_W_PCT,
    COL_W_RECENT,
    COL_W_SRC,
    COL_W_SUBJECT,
    COL_W_TYPE,
    COL_W_VENUE_NAME,
    DEFAULT_SORT_PRIORITY,
    TOP_TOPIC_LIMIT,
    VENUE_CATEGORY_LABELS,
    clean_list_field,
    init_data_sheet,
    provider_label,
    safe_standard_cell,
    set_link,
    style_data_sheet,
    valid_author_name,
)


def build_registries(
    papers: list[dict[str, Any]], obs_by_id: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Build deduplicated author and venue registries from standard papers."""
    authors_by_key: dict[str, dict[str, Any]] = {}
    venues_by_key: dict[str, dict[str, Any]] = {}
    for paper in papers:
        smeta = paper.get("source_metadata") or {}
        oa_ids = smeta.get("author_openalex_ids") or []
        s2_ids = smeta.get("author_s2_ids") or []
        valid_indices = [
            i for i, a in enumerate(paper.get("authors") or []) if valid_author_name(a)
        ]
        paper_fields = [str(t) for t in (paper.get("topics") or [])[:2] if t]
        if paper.get("research_field"):
            paper_fields.insert(0, str(paper["research_field"]))
        for idx, author in enumerate(paper.get("authors") or []):
            if not valid_author_name(author):
                continue
            key = author_key(paper, idx)
            entry = authors_by_key.setdefault(
                key,
                {
                    "key": key,
                    "name": author.get("name") or "Unknown",
                    "orcids": set(),
                    "oa_ids": set(),
                    "s2_ids": set(),
                    "paper_affs": [],
                    "fields": [],
                    "obs": [],
                    "seen_obs_keys": set(),
                    "topic_papers": set(),
                    "first_author_papers": set(),
                    "last_author_papers": set(),
                    "verified_collaborators": set(),
                    "best_relevance": None,
                },
            )
            pid = str(paper.get("paper_id") or paper.get("title"))
            entry["topic_papers"].add(pid)
            if valid_indices and idx == valid_indices[0]:
                entry["first_author_papers"].add(pid)
            if valid_indices and idx == valid_indices[-1]:
                entry["last_author_papers"].add(pid)
            paper_rel = relevance_score(paper)
            if paper_rel is not None:
                entry["best_relevance"] = max(entry["best_relevance"] or 0, paper_rel)
            for pf in paper_fields:
                if pf and pf not in entry["fields"]:
                    entry["fields"].append(pf)
            if author.get("orcid"):
                entry["orcids"].add(str(author["orcid"]).strip())
            for inst in author.get("institutions") or []:
                if inst and inst not in entry["paper_affs"]:
                    entry["paper_affs"].append(inst)
            oa_id = oa_ids[idx] if idx < len(oa_ids) else None
            s2_id = s2_ids[idx] if idx < len(s2_ids) else None
            if oa_id:
                entry["oa_ids"].add(str(oa_id))
                for coauth in oa_ids:
                    if coauth and coauth != oa_id:
                        entry["verified_collaborators"].add(str(coauth))
            if s2_id:
                entry["s2_ids"].add(str(s2_id))
            orcid_short = str(author.get("orcid") or "").rsplit("/", 1)[-1]
            for cand_id in (
                str(oa_id).rsplit("/", 1)[-1] if oa_id else None,
                f"s2:{s2_id}" if s2_id else None,
                f"orcid:{orcid_short}" if orcid_short else None,
            ):
                if cand_id and cand_id in obs_by_id and cand_id not in entry["seen_obs_keys"]:
                    entry["seen_obs_keys"].add(cand_id)
                    entry["obs"].append(obs_by_id[cand_id])

        vkey = venue_key(paper)
        if vkey:
            ventry = venues_by_key.setdefault(vkey, {"paper": paper, "papers": []})
            ventry["papers"].append(paper)
            cur_m = comparable_venue_metrics(ventry["paper"].get("venue_details") or {})
            cand_m = comparable_venue_metrics(paper.get("venue_details") or {})
            if sum(v is not None for v in cand_m.values()) > sum(
                v is not None for v in cur_m.values()
            ):
                ventry["paper"] = paper
    return authors_by_key, venues_by_key


def write_authors_and_venues_sheets(
    authors_sh: Any,
    pubs_sh: Any,
    authors_by_key: dict[str, dict[str, Any]],
    venues_by_key: dict[str, dict[str, Any]],
    ranking_year: int,
) -> None:
    """Populate and style the standard Authors and Publications sheets."""
    authors_headers = [
        "Author name",
        "Verified affiliations",
        "ORCID",
        "Publication count",
        "Citation count",
        "h-index",
        "Research field",
        "Profile URL",
        "Verified sources",
        "i10-index",
        "Avg citations / work",
        "Recent citations (5y)",
        "m-quotient",
        "Topic papers in export",
        "Best paper relevance (0-1)",
        "Metric provider",
        "g-index",
        "Median citations / work",
        "Field-normalized impact",
        "First-author papers in export",
        "Last-author papers in export",
        "Verified collaborators in export",
    ]
    authors_widths = [
        COL_W_METHOD,
        COL_W_AFFIL,
        COL_W_SRC,
        COL_W_LINK,
        COL_W_CIT,
        COL_W_H_IDX,
        COL_W_SUBJECT,
        COL_W_LINK,
        COL_W_CATEGORY,
        COL_W_I10,
        COL_W_AVG,
        COL_W_RECENT,
        COL_W_M_QUOT,
        COL_W_SRC,
        COL_W_CATEGORY,
        COL_W_TYPE,
        COL_W_I10,
        COL_W_PCT,
        COL_W_SRC,
        COL_W_BENCH,
        COL_W_BENCH,
        COL_W_VENUE_NAME,
    ]
    init_data_sheet(authors_sh, authors_headers, authors_widths)
    priority = {"openalex": 0, "semantic_scholar": 1, "orcid": 2}
    for entry in authors_by_key.values():
        obs = sorted(
            [
                o
                for o in entry["obs"]
                if o.get("enrichment_status") == "AVAILABLE" and isinstance(o.get("metrics"), dict)
            ],
            key=lambda o: priority.get(str(o.get("provider") or ""), DEFAULT_SORT_PRIORITY),
        )
        primary = obs[0] if obs else (entry["obs"][0] if entry["obs"] else None)
        metrics = (primary or {}).get("metrics") or {}
        avail = (primary or {}).get("enrichment_status") == "AVAILABLE"
        metric_src = provider_label((primary or {}).get("provider")) if avail else None
        orcid_raw = next(iter(sorted(entry["orcids"])), None) or (primary or {}).get("orcid")
        orcid_short = str(orcid_raw).rsplit("/", 1)[-1] if orcid_raw else None
        orcid_url = f"https://orcid.org/{orcid_short}" if orcid_short else None
        profile_url = (primary or {}).get("source_url")
        if not profile_url and entry["oa_ids"]:
            profile_url = (
                f"https://openalex.org/{next(iter(sorted(entry['oa_ids']))).rsplit('/', 1)[-1]}"
            )
        if not profile_url and entry["s2_ids"]:
            profile_url = (
                f"https://www.semanticscholar.org/author/{next(iter(sorted(entry['s2_ids'])))}"
            )
        aff_str = (entry["paper_affs"][0] + " (paper metadata)") if entry["paper_affs"] else None
        authors_sh.append(
            [
                safe_standard_cell((primary or {}).get("name") or entry["name"]),
                safe_standard_cell(aff_str),
                safe_standard_cell(orcid_url),
                metrics.get("publication_count") if avail else None,
                metrics.get("citation_count") if avail else None,
                metrics.get("h_index") if avail else None,
                safe_standard_cell(
                    clean_list_field(
                        ((primary or {}).get("fields") or entry["fields"])[:TOP_TOPIC_LIMIT]
                    )
                ),
                safe_standard_cell(profile_url),
                safe_standard_cell(metric_src),
                nonnegative_number(metrics.get("i10_index")) if avail else None,
                author_average_citations(metrics) if avail else None,
                author_recent_citations(metrics, ranking_year)
                if avail and metric_src == "OpenAlex"
                else None,
                author_m_quotient(metrics, ranking_year)
                if avail and metric_src == "OpenAlex"
                else None,
                len(entry["topic_papers"]),
                entry["best_relevance"],
                safe_standard_cell(metric_src),
                None,
                None,
                None,
                len(entry["first_author_papers"]),
                len(entry["last_author_papers"]),
                len(entry["verified_collaborators"]) if entry["verified_collaborators"] else None,
            ]
        )
        r = authors_sh.max_row
        if orcid_url:
            set_link(authors_sh.cell(r, 3), orcid_url, orcid_short)
        if profile_url:
            set_link(authors_sh.cell(r, 8), profile_url, "View profile")
    int_cols_a = {
        4: "#,##0",
        5: "#,##0",
        6: "0",
        10: "0",
        11: "0.00",
        12: "#,##0",
        13: "0.00",
        14: "#,##0",
        15: "0.000",
        20: "#,##0",
        21: "#,##0",
    }
    style_data_sheet(authors_sh, authors_headers, authors_widths, {1, 2, 7, 9}, int_cols_a)

    pubs_headers = [
        "Venue name",
        "Category",
        "Publisher",
        "Official link",
        "Covered paper count",
        "Verified available metrics",
        "Indexed works (OpenAlex)",
        "Indexed citations (OpenAlex)",
        "Venue h-index (OpenAlex)",
        "Venue i10-index (OpenAlex)",
        "2-year mean citedness (OpenAlex)",
        "JIF (Clarivate)",
        "CiteScore (Scopus)",
        "SJR (SCImago)",
        "SNIP",
        "Journal quartile",
        "CORE / ICORE rank",
        "Acceptance rate",
        "Venue metric provider",
        "h5-index",
        "h5-median",
        "Indexed status (OpenAlex)",
    ]
    pubs_widths = [
        COL_W_VENUE_NAME,
        COL_W_CATEGORY,
        COL_W_SUBJECT,
        COL_W_TYPE,
        COL_W_TYPE,
        COL_W_AFFIL,
        COL_W_SRC,
        COL_W_CATEGORY,
        COL_W_SRC,
        COL_W_CATEGORY,
        COL_W_BENCH,
        COL_W_TYPE,
        COL_W_AVG,
        COL_W_TYPE,
        COL_W_DATE,
        COL_W_TYPE,
        COL_W_AVG,
        COL_W_TYPE,
        COL_W_SRC,
        COL_W_DATE,
        COL_W_DATE,
        COL_W_METHOD,
    ]
    init_data_sheet(pubs_sh, pubs_headers, pubs_widths)
    for ventry in venues_by_key.values():
        paper = ventry["paper"]
        det = paper.get("venue_details") or {}
        vtype_label = VENUE_CATEGORY_LABELS.get(
            str(det.get("venue_category") or "unknown"), "Unverified"
        )
        v_url = det.get("url")
        rm = comparable_venue_metrics(det)
        v_prov = provider_label(det.get("provider"))
        pubs_sh.append(
            [
                safe_standard_cell(paper.get("venue")),
                safe_standard_cell(vtype_label),
                safe_standard_cell(det.get("publisher")),
                safe_standard_cell(v_url),
                len(ventry["papers"]),
                None,
                rm["works_count"],
                rm["cited_by_count"],
                rm["h_index"],
                rm["i10_index"],
                rm["openalex_2yr_mean_citedness"],
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                safe_standard_cell(v_prov if rm["works_count"] is not None else None),
                None,
                None,
                "Yes" if rm["works_count"] is not None else None,
            ]
        )
        if v_url:
            set_link(pubs_sh.cell(pubs_sh.max_row, 4), v_url, "Official website")
    style_data_sheet(
        pubs_sh,
        pubs_headers,
        pubs_widths,
        {1, 3, 6},
        {5: "#,##0", 7: "#,##0", 8: "#,##0", 9: "0", 10: "0", 11: "0.00"},
    )
