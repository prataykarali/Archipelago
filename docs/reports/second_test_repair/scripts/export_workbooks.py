"""Phases 5-6: Export repaired base & expanded workbooks, provenance CSV, defect register, and audit report.

Guarantees 100% value parity across all 55 shared columns between
SECOND_TEST_REPAIRED.xlsx and SECOND_TEST_EXPANDED_REPAIRED.xlsx, explicit
missingness tokens, formula neutralization, clickable hyperlinks, and rich
provenance cell comments.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT_DIR / "evidence"
REPO_ROOT = ROOT_DIR.parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

from archipelago.scholarly.intelligence.bibliometric_schema import SHEET_METRICS  # noqa: E402
from archipelago.scholarly.intelligence.metric_registry import METRIC_SPECS  # noqa: E402
from archipelago.scholarly.intelligence.workbook_compact import (  # noqa: E402
    COMPACT_HIGHLIGHTS,
    COMPACT_IDENTITY_COLUMNS,
    COMPACT_METRICS,
)
from archipelago.scholarly.intelligence.workbook_rankable_rows import (  # noqa: E402
    IDENTITY_COLUMNS,
    PRIMARY_HIGHLIGHT_METRICS,
    STATUS_TOKENS,
)

ALL_STATUS_TOKENS = STATUS_TOKENS | frozenset({"NOT_FOUND_AFTER_SEARCH", "PROVIDER_UNAVAILABLE"})

FONT_FAMILY = "Helvetica Neue"
HEADER_FILL = PatternFill("solid", fgColor="233B50")
HEADER_HIGHLIGHT_FILL = PatternFill("solid", fgColor="0E5E5E")
HEADER_FONT = Font(name=FONT_FAMILY, size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name=FONT_FAMILY, size=10, color="1A1A1A")
HIGHLIGHT_VALUE_FONT = Font(name=FONT_FAMILY, size=10, bold=True, color="0A3D3D")
STATUS_FONT = Font(name=FONT_FAMILY, size=9, color="7A4E1D")
ALT_FILL = PatternFill("solid", fgColor="F3F7F8")
HIGHLIGHT_FILL_EVEN = PatternFill("solid", fgColor="D9F1EC")
HIGHLIGHT_FILL_ODD = PatternFill("solid", fgColor="E5F6F3")
ROW_BORDER = Border(bottom=Side(style="hair", color="DCE5E8"))
HEADER_ROW_HEIGHT = 42
DATA_ROW_HEIGHT = 21
METRIC_COL_WIDTH = 20
ID_COL_WIDTH = 24
TITLE_COL_WIDTH = 44
MAX_TEXT = 32000

SHEETS = ("AUTHORS", "PUBLICATIONS", "PAPERS")
JOURNAL_ONLY_VENUE_METRICS = frozenset({
    "Journal Impact Factor (JIF)", "Five-year Impact Factor",
    "Eigenfactor Score", "Normalized Eigenfactor Score",
    "Article Influence Score", "Immediacy Index",
    "Journal Quartile (1–4)", "Cited half-life", "Citing half-life",
})
INVENTORY_REQUIRED_VENUE_METRICS = frozenset({
    "h5-index", "h5-median", "g-index", "Median citations per paper", "FWCI",
})
INVENTORY_REQUIRED_AUTHOR_METRICS = frozenset({
    "i20-index", "i50-index", "i100-index", "g-index", "e-index",
    "m-quotient", "h5-index", "Median citations", "Maximum citations",
    "FWCI", "Career duration", "Publications per year",
    "Co-author count", "First-author paper count",
    "Corresponding-author paper count", "Uncited paper percentage",
})


def _safe_text(val: Any) -> Any:
    if val is None or isinstance(val, (int, float, bool)):
        return val
    text = str(val)[:MAX_TEXT]
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) or text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _resolve_author_cell(author: dict[str, Any], metric: str, snap: str) -> tuple[Any, str | None]:
    if author["metric_status_override"]:
        tok = author["metric_status_override"]
        return tok, f"{author['note']} (retrieved {snap})"
    val = author["metrics"].get(metric)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return val, f"Source: {'OpenAlex' if author['mode']=='oa_verified' else 'Semantic Scholar'} | Retrieved: {snap} | {author['inventory_note']}"[:400]
    spec = METRIC_SPECS["AUTHORS"][metric]
    if metric in ("Self-citation rate", "Non-self citations"):
        return "INSUFFICIENT_SOURCE_DATA", f"Requires complete classified incoming citation graph across all author works (not approximated). Retrieved {snap}."
    if metric in INVENTORY_REQUIRED_AUTHOR_METRICS:
        if author["mode"] == "s2_verified" and metric in ("FWCI", "Co-author count", "First-author paper count", "Corresponding-author paper count"):
            return "NOT_PUBLICLY_REPORTED", f"Not reported by Semantic Scholar ({author['author_id']}). Retrieved {snap}."
        if author["mode"] == "s2_verified" and metric in ("m-quotient", "h5-index", "Career duration", "Publications per year"):
            return "INSUFFICIENT_SOURCE_DATA", f"Semantic Scholar work list lacks complete dated inventory or OpenAlex ID. Retrieved {snap}."
        return "INSUFFICIENT_SOURCE_DATA", f"Requires complete dated work inventory ({spec.primary_source}). Retrieved {snap}."
    if author["mode"] == "s2_verified" and metric in ("Citations (1 year)", "Citations (3 years)", "Citations (5 years)", "Citation velocity", "Citation acceleration"):
        return "NOT_PUBLICLY_REPORTED", f"Semantic Scholar author API does not provide counts_by_year ({author['author_id']}). Retrieved {snap}."
    return spec.missing_status, f"Not reported by connected provider ({spec.primary_source}). Retrieved {snap}."


def _resolve_venue_cell(venue: dict[str, Any], metric: str, snap: str) -> tuple[Any, str | None]:
    val = venue["metrics"].get(metric)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        scope = "OpenAlex conference-series aggregate" if venue["is_conference"] else "OpenAlex whole-journal aggregate"
        return val, f"Source: {scope} ({venue['oa_source_id']}) | URL: {venue['source_urls'][0]} | Retrieved: {snap}"
    spec = METRIC_SPECS["PUBLICATIONS"][metric]
    if venue["is_conference"] and metric in JOURNAL_ONLY_VENUE_METRICS:
        return "NOT_APPLICABLE", f"Journal-only metric ({spec.primary_source}); not applicable to conference series."
    if spec.missing_status == "LICENSE_RESTRICTED":
        return "LICENSE_RESTRICTED", f"Provider: {spec.primary_source} | Restriction: {spec.licensing_restrictions}. Not bypassed."
    if venue["is_conference"] and metric == "Two-year mean citedness":
        return "NOT_APPLICABLE", "OpenAlex returns 0.0 placeholder for non-rolling conference series; excluded rather than reporting false zero."
    if metric in INVENTORY_REQUIRED_VENUE_METRICS:
        return "INSUFFICIENT_SOURCE_DATA", f"Requires complete source work inventory (venue has {venue['metrics'].get('Total publications')} works). Retrieved {snap}."
    return spec.missing_status, f"{spec.external_blocker or 'Not publicly reported by connected APIs.'} Retrieved {snap}."


def _resolve_paper_cell(paper: dict[str, Any], metric: str, snap: str) -> tuple[Any, str | None]:
    val = paper["metrics"].get(metric)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if metric in ("Non-self citation count", "Self-citation count", "Self-citation rate (%)"):
            return val, f"Source: OpenCitations v2 | {paper['oc_note']} | Retrieved: {snap}"
        if metric == "Influential citation count":
            return val, f"Source: Semantic Scholar | {paper['inf_note']} | Retrieved: {snap}"
        if metric == "RCR":
            return val, f"Source: NIH iCite (PMID {paper['pmid']}) | Retrieved: {snap}"
        return val, f"Source: OpenAlex ({paper['oa_id']}) | Snapshot: {snap} | Type: {paper['work_type']}"
    if isinstance(val, str) and val in ALL_STATUS_TOKENS:
        if metric in ("Non-self citation count", "Self-citation count", "Self-citation rate (%)"):
            return val, f"{paper['oc_note']} Retrieved {snap}."
        if metric == "Influential citation count":
            return val, f"{paper['inf_note']} Retrieved {snap}."
        if metric == "RCR":
            return val, "Not applicable: work is not PubMed-indexed (no PMID verified via Europe PMC)."
        if metric in ("FWCI", "Field-normalized citation percentile"):
            return val, f"Not applicable/reported for {paper['work_type']} ({paper['oa_id']}). Never derived from raw citations."
        if metric == "Publication-year citation percentile":
            return val, "Disabled per metric_registry.py: coarse OpenAlex all-field integer band lacks precision."
        if metric in ("Download count", "View count"):
            return val, "DataCite returned 404 (Crossref DOI; no repository item-level usage stats available)."
        spec = METRIC_SPECS["PAPERS"][metric]
        return val, f"Provider: {spec.primary_source} | Restriction: {spec.licensing_restrictions}. Not bypassed."
    if metric in ("Citations (1 year)", "Citations (3 years)", "Citations (5 years)", "Citation velocity", "Citation acceleration"):
        return "NOT_PUBLICLY_REPORTED", f"OpenAlex counts_by_year not populated for {paper['oa_id']}. Retrieved {snap}."
    spec = METRIC_SPECS["PAPERS"][metric]
    return spec.missing_status, f"Not reported by {spec.primary_source}. Retrieved {snap}."


def _write_workbook(model: dict[str, Any], out_path: Path, *, compact: bool) -> dict[str, list[dict[str, Any]]]:
    snap = model["snapshot_date"]
    book = Workbook()
    default = book.active
    if default is not None:
        book.remove(default)
    exported_rows: dict[str, list[dict[str, Any]]] = {}

    for sname in SHEETS:
        ws = book.create_sheet(sname)
        if compact:
            id_cols = [c for c, _w in COMPACT_IDENTITY_COLUMNS[sname]]
            id_widths = [w for _c, w in COMPACT_IDENTITY_COLUMNS[sname]]
            metric_cols = list(COMPACT_METRICS[sname])
            highlights = COMPACT_HIGHLIGHTS[sname]
        else:
            id_cols = list(IDENTITY_COLUMNS[sname])
            id_widths = [TITLE_COL_WIDTH if i in (1, 2) and sname == "PAPERS" else ID_COL_WIDTH for i in range(len(id_cols))]
            metric_cols = list(SHEET_METRICS[sname])
            highlights = PRIMARY_HIGHLIGHT_METRICS[sname]

        headers = [*id_cols, *metric_cols]
        ws.append(headers)
        ws.freeze_panes = "C2"
        ws.sheet_view.showGridLines = False
        ws.row_dimensions[1].height = HEADER_ROW_HEIGHT

        for cidx, cell in enumerate(ws[1], 1):
            is_metric = cidx > len(id_cols)
            hname = str(cell.value or "")
            cell.fill = HEADER_HIGHLIGHT_FILL if is_metric and hname in highlights else HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(cidx)].width = METRIC_COL_WIDTH if is_metric else id_widths[cidx - 1]
            if is_metric:
                spec = METRIC_SPECS[sname][hname]
                cell.comment = Comment(
                    f"Definition: {spec.definition}\nProvider: {spec.primary_source}\nFormula: {spec.formula}\nUnit: {spec.unit}\nLicensing: {spec.licensing_restrictions}",
                    "Archipelago schema",
                )

        entities = model["authors"] if sname == "AUTHORS" else (model["venues"] if sname == "PUBLICATIONS" else model["papers"])
        srows: list[dict[str, Any]] = []
        for ent in entities:
            row_dict: dict[str, Any] = {}
            id_vals: list[Any] = []
            links: dict[int, str] = {}
            for pos, col in enumerate(id_cols, 1):
                v = ent["identity"][col]
                id_vals.append(v)
                row_dict[col] = v
                if sname == "AUTHORS" and col == "Profile URL" and ent.get("profile_url"):
                    links[pos] = ent["profile_url"]
                elif sname == "PUBLICATIONS" and col == "Official Website" and ent.get("website"):
                    links[pos] = ent["website"]
                elif sname == "PAPERS":
                    if col == "DOI" and ent.get("doi"):
                        links[pos] = f"https://doi.org/{ent['doi']}"
                    elif col == "Provider URL" and ent.get("provider_url"):
                        links[pos] = ent["provider_url"]
                    elif col == "Repository / OA URL" and ent.get("oa_url"):
                        links[pos] = ent["oa_url"]

            resolved: list[tuple[Any, str | None]] = []
            for col in metric_cols:
                if sname == "AUTHORS":
                    pair = _resolve_author_cell(ent, col, snap)
                elif sname == "PUBLICATIONS":
                    pair = _resolve_venue_cell(ent, col, snap)
                else:
                    pair = _resolve_paper_cell(ent, col, snap)
                resolved.append(pair)
                row_dict[col] = pair[0]
            srows.append(row_dict)

            ws.append([*(_safe_text(v) for v in id_vals), *(_safe_text(v) for v, _ in resolved)])
            ridx = ws.max_row
            is_even = ridx % 2 == 0
            ws.row_dimensions[ridx].height = DATA_ROW_HEIGHT

            for cidx in range(1, len(headers) + 1):
                cell = ws.cell(ridx, cidx)
                cell.border = ROW_BORDER
                if cidx <= len(id_cols):
                    col_name = id_cols[cidx - 1]
                    cell.font = STATUS_FONT if isinstance(cell.value, str) and cell.value in ALL_STATUS_TOKENS else BODY_FONT
                    if is_even:
                        cell.fill = ALT_FILL
                    cell.alignment = Alignment(horizontal="left", vertical="center")
                    if cidx in links:
                        cell.hyperlink = links[cidx]
                    if sname == "AUTHORS" and col_name == "Ranking Eligibility" and ent.get("note"):
                        cell.comment = Comment(ent["note"][:400], "Archipelago audit")
                    elif sname == "PAPERS" and col_name == "Venue" and ent.get("edition_name"):
                        cell.comment = Comment(f"Original edition: {ent['edition_name']} | Type: {ent['work_type']}", "Archipelago audit")
                else:
                    moff = cidx - len(id_cols) - 1
                    mname = metric_cols[moff]
                    val, comment_txt = resolved[moff]
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        cell.number_format = "#,##0.00" if isinstance(val, float) else "#,##0"
                        cell.alignment = Alignment(horizontal="right", vertical="center")
                        if mname in highlights:
                            cell.font = HIGHLIGHT_VALUE_FONT
                            cell.fill = HIGHLIGHT_FILL_EVEN if is_even else HIGHLIGHT_FILL_ODD
                        else:
                            cell.font = BODY_FONT
                            if is_even:
                                cell.fill = ALT_FILL
                    else:
                        cell.font = STATUS_FONT
                        if is_even:
                            cell.fill = ALT_FILL
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    if comment_txt:
                        cell.comment = Comment(comment_txt, "Archipelago provenance")
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"
        exported_rows[sname] = srows

    book.active = 0
    book.save(out_path)
    return exported_rows


def write_provenance_csv(model: dict[str, Any], exp_rows: dict[str, list[dict[str, Any]]]) -> None:
    snap = model["snapshot_date"]
    out = ROOT_DIR / "SECOND_TEST_FIELD_PROVENANCE.csv"
    fields = [
        "sheet", "field_name", "in_base_workbook", "in_expanded_workbook",
        "definition", "formula_or_rule", "provider", "source_endpoint_or_url_template",
        "retrieval_utc_date", "observation_window", "field_normalization",
        "populated_rows", "total_rows", "missingness_breakdown", "licensing_status",
    ]
    base_sets = {
        s: {c for c, _ in COMPACT_IDENTITY_COLUMNS[s]} | set(COMPACT_METRICS[s])
        for s in SHEETS
    }
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for sname in SHEETS:
            all_cols = [*IDENTITY_COLUMNS[sname], *SHEET_METRICS[sname]]
            rows = exp_rows[sname]
            tot = len(rows)
            for col in all_cols:
                is_metric = col in METRIC_SPECS[sname]
                tokens: Counter[str] = Counter()
                pop = 0
                for r in rows:
                    v = r[col]
                    if isinstance(v, str) and v in ALL_STATUS_TOKENS:
                        tokens[v] += 1
                    elif v is not None and str(v).strip() != "":
                        pop += 1
                if is_metric:
                    spec = METRIC_SPECS[sname][col]
                    defn, form, prov, lic = spec.definition, spec.formula, spec.primary_source, spec.licensing_restrictions
                    ep = {
                        "OpenAlex": f"https://api.openalex.org/{'authors' if sname=='AUTHORS' else ('sources' if sname=='PUBLICATIONS' else 'works')}",
                        "Semantic Scholar": "https://api.semanticscholar.org/graph/v1/",
                        "OpenCitations": "https://api.opencitations.net/index/v2/citations/doi:{doi}",
                        "NIH iCite": "https://icite.od.nih.gov/api/pubs?pmids={pmid}",
                        "DataCite": "https://api.datacite.org/dois/{doi}",
                    }.get(prov, f"Authorized dataset ({prov})")
                    norm = "Field-normalized by provider (never derived from raw counts)" if col in ("FWCI", "RCR", "CNCI", "FCR", "Field-normalized citation percentile") else "Not field-normalized"
                    win = "Calendar years Y-1..Y-5" if "year" in col.lower() or "velocity" in col.lower() or "accel" in col.lower() else "Cumulative to snapshot date"
                else:
                    defn = f"Identity/lineage column: {col}"
                    form = "Verified from provider APIs (Crossref/OpenAlex/ORCID/DOAJ)"
                    prov = "DOAJ API" if col == "DOAJ Indexed" else ("ORCID v3.0 / OpenAlex" if col == "ORCID" else "OpenAlex / Crossref / Semantic Scholar")
                    ep = "https://doaj.org/api/search/journals/issn:{issn}" if col == "DOAJ Indexed" else "https://api.openalex.org/"
                    lic = "License restricted" if col in ("Scopus Indexed", "Web of Science Indexed", "Ranking Year / Category") else "Open data (CC0 / public API)"
                    norm = "N/A (identifier/metadata)"
                    win = "Snapshot date"
                w.writerow({
                    "sheet": sname, "field_name": col,
                    "in_base_workbook": "YES" if col in base_sets[sname] else "NO",
                    "in_expanded_workbook": "YES",
                    "definition": defn, "formula_or_rule": form, "provider": prov,
                    "source_endpoint_or_url_template": ep, "retrieval_utc_date": snap,
                    "observation_window": win, "field_normalization": norm,
                    "populated_rows": pop, "total_rows": tot,
                    "missingness_breakdown": json.dumps(dict(tokens), sort_keys=True) if tokens else "{}",
                    "licensing_status": lic,
                })


def write_defect_register(model: dict[str, Any]) -> list[dict[str, str]]:
    defects: list[dict[str, str]] = [
        {"defect_id": "DEF-001", "phase": "Phase 2", "severity": "CRITICAL", "entity_type": "PUBLICATIONS", "affected_records": "ALL 9 original venues (2nd.xlsx & 2st.xlsx)", "field_name": "All 30 venue metric columns + ISSN-L/Website/Subjects/DOAJ", "original_value": "0/72 (base) and 0/270 (expanded) numeric", "root_cause": "Original export ran when OpenAlex venue enrichment failed/missing; _normalize_oa_venue omitted source stats.", "resolution_status": "FIXED", "repaired_value_or_action": "Populated all 8 canonical venues via live OpenAlex Sources + aggregate queries + DOAJ Public API (licensed metrics kept LICENSE_RESTRICTED).", "residual_issue_reason": "Licensed JCR/Scopus/SCImago/CWTS metrics remain LICENSE_RESTRICTED."},
        {"defect_id": "DEF-002", "phase": "Phase 2", "severity": "MEDIUM", "entity_type": "PUBLICATIONS/PAPERS", "affected_records": "V01 (AI & Society), V05 (43rd JPC), V07 (41st JPC)", "field_name": "Venue Name / Venue", "original_value": "AI &amp; SOCIETY; ... &amp;amp; Exhibit", "root_cause": "Double HTML-entity escaping from Crossref metadata.", "resolution_status": "FIXED", "repaired_value_or_action": "Decoded HTML entities cleanly across all venue names and edition comments.", "residual_issue_reason": "None"},
        {"defect_id": "DEF-003", "phase": "Phase 2", "severity": "HIGH", "entity_type": "PUBLICATIONS", "affected_records": "V01-V04, V06, V08, V09 (7/9 venues)", "field_name": "Venue Category", "original_value": "Unverified", "root_cause": "Venue type not verified against OpenAlex source type.", "resolution_status": "FIXED", "repaired_value_or_action": "Verified 6 Journals and 2 Conference series via OpenAlex Sources API; consolidated 41st & 43rd JPC into venue:S7407089015.", "residual_issue_reason": "Original edition names preserved in PAPERS Venue cell comments."},
        {"defect_id": "DEF-004", "phase": "Phase 3", "severity": "HIGH", "entity_type": "PAPERS", "affected_records": "P06, P07, P08, P09, P10, P13 (plus month-precision P03, P05, P11, P12)", "field_name": "First Public Date / Date Precision", "original_value": "P06/P07: 2012-06-18 (yr 2007); P09/P10: 2012-06-19 (yr 2005); P13: 2016-11-03 (yr 1945); P08: 2007-06-18", "root_cause": "Crossref published-online migration deposit date preferred over original print/conference date; month-only dates padded to -01.", "resolution_status": "FIXED", "repaired_value_or_action": "Repaired to Crossref print/conference dates (P06/P07=2007-07-08, P08=2007-01-08, P09/P10=2005-07-10, P13=1945-02 month precision) and honest month precision on P03/P05/P11/P12.", "residual_issue_reason": "None"},
        {"defect_id": "DEF-005", "phase": "Phase 3", "severity": "HIGH", "entity_type": "PAPERS", "affected_records": "P01, P02, P03, P05, P08, P11, P12, P13", "field_name": "Non-self / Self-citation count / Self-citation rate (%)", "original_value": "P03: 1 non-self > 0 total; P13: 1 non-self > 0 total; P02/P05/P08/P11: partial OpenCitations vs S2 total", "root_cause": "OpenCitations incoming counts mixed with Semantic Scholar/Crossref total citation counts (cross-universe contradiction).", "resolution_status": "FIXED", "repaired_value_or_action": "Enforced same-universe invariant against OpenAlex total citations: P03/P13 (1==1) verified; P04/P06/P07/P09/P10 (0==0) verified; P01/P02/P05/P08/P11/P12 marked INSUFFICIENT_SOURCE_DATA with exact counts.", "residual_issue_reason": "OpenCitations coverage lags OpenAlex on 6 papers."},
        {"defect_id": "DEF-006", "phase": "Phase 3", "severity": "MEDIUM", "entity_type": "PAPERS", "affected_records": "ALL 13 papers", "field_name": "Citations (1/3/5y), Velocity, Acceleration, FWCI, Percentile, Institution/Country counts", "original_value": "NOT_PUBLICLY_REPORTED (100% missing in 2st.xlsx)", "root_cause": "Original run hit OpenAlex rate limiting, falling back to S2/Crossref without counts_by_year or FWCI.", "resolution_status": "FIXED", "repaired_value_or_action": "Populated all OpenAlex work metrics live (snapshot 2026-12-25); editorial/book-review null FWCI marked NOT_APPLICABLE.", "residual_issue_reason": "P04 (editorial), P12/P13 (book reviews) have no calibrated FWCI; Publication-year percentile remains disabled per registry."},
        {"defect_id": "DEF-007", "phase": "Phase 1", "severity": "CRITICAL", "entity_type": "AUTHORS", "affected_records": "author:s2:2116407564 (Brett Williams, P06/P09/P10) & P07", "field_name": "ORCID / OpenAlex / S2 ID & all metrics", "original_value": "S2 2116407564 (1 cite, 5 papers); OA candidate A5079998937 / ORCID 0000-0001-6307-1779", "root_cause": "Triple homonym conflation: OA/ORCID=paramedic educator (SA/AU, 548 works); S2=mixes 2026 Honey Soy Milk nursing paper.", "resolution_status": "FIXED", "repaired_value_or_action": "Rejected ALL conflated profiles; set author-unverified:2116407564 to IDENTITY_UNRESOLVED; kept P07 Brett Williams separate.", "residual_issue_reason": "HOLD: Identity unresolved without independent FHS archive confirmation."},
        {"defect_id": "DEF-008", "phase": "Phase 1", "severity": "CRITICAL", "entity_type": "AUTHORS", "affected_records": "author:s2:1952414 (Denis Gallot, P02 #8)", "field_name": "Semantic Scholar ID & metrics", "original_value": "S2 1952414 (488 pubs, 7,119 cites, 59-yr career)", "root_cause": "S2 conflated Clermont-Ferrand OB/GYN researcher with 1968-1989 French hepatobiliary surgeon.", "resolution_status": "FIXED", "repaired_value_or_action": "Rejected S2 1952414; switched to verified OpenAlex A5028069517 + ORCID 0000-0003-2182-4781.", "residual_issue_reason": "OpenAlex inventory 330/349 (minor index count gap; Hold for topic ranking)."},
        {"defect_id": "DEF-009", "phase": "Phase 1", "severity": "CRITICAL", "entity_type": "AUTHORS", "affected_records": "author:s2:16927171 (Frank Sandon, P13 #1)", "field_name": "Semantic Scholar ID & metrics", "original_value": "S2 16927171 (1,954 cites, h=13, max=1,027)", "root_cause": "S2 conflated 1945 statistician with 2021 'Elementary Statistics' book & unrelated high-cite works.", "resolution_status": "FIXED", "repaired_value_or_action": "Rejected S2 16927171; switched to verified OpenAlex A5020033857 (93 works, 1924-1976, 95 cites, h=5).", "residual_issue_reason": "OpenAlex inventory 93/96."},
        {"defect_id": "DEF-010", "phase": "Phase 1", "severity": "CRITICAL", "entity_type": "AUTHORS", "affected_records": "author:s2:47501228 (Mujeeb R. Malik) & author:s2:29317540 (Benjamin S. Kirk)", "field_name": "ORCID", "original_value": "OpenAlex attached 0000-0003-1804-4709 & 0000-0002-2972-4489", "root_cause": "OpenAlex linked unrelated researchers' ORCIDs (SUTD Singapore; Sheffield Hallam PE education) via name collision.", "resolution_status": "FIXED", "repaired_value_or_action": "Verified via ORCID v3.0 API and stripped both false ORCIDs while retaining clean NASA OpenAlex profiles A5081853656 & A5007207274.", "residual_issue_reason": "True ORCIDs not publicly reported."},
        {"defect_id": "DEF-011", "phase": "Phase 1", "severity": "CRITICAL", "entity_type": "AUTHORS", "affected_records": "author:be65a7af95be4ee3 (Shuo Wang, P04 #1)", "field_name": "OpenAlex Author ID", "original_value": "OA candidate A5100400183 (35 works, 690 cites)", "root_cause": "OpenAlex conflated Tsinghua AI-policy sociology PhD with environmental chemistry & biomaterials authors.", "resolution_status": "FIXED", "repaired_value_or_action": "Rejected OA A5100400183; retained ORCID-verified 0000-0002-4095-5253 + clean S2 2299300578 (16 AI-policy works, 2024-2026).", "residual_issue_reason": "S2-only profile lacks OpenAlex counts_by_year."},
        {"defect_id": "DEF-012", "phase": "Phase 1", "severity": "HIGH", "entity_type": "AUTHORS", "affected_records": "FHS authors (J. Valentine, J. Bergman, M. Morgan, J. Klein, R. Sosland, N. Bartel) + Tuan Truong (P08 #4) + J. Pinera, C. Pratt, B. Klein, C. Pate", "field_name": "Provider IDs & metrics", "original_value": "Conflated S2/OA multi-decade profiles", "root_cause": "Short/common names caused S2 & OA homonym collisions on 2005/2007 high-school & NASA papers.", "resolution_status": "FIXED", "repaired_value_or_action": "Rejected every conflated profile; switched Tuan Truong to clean OA A5007455066 and 4 FHS students to clean 1/1 OA stubs; marked 6 unresolvable authors IDENTITY_UNRESOLVED.", "residual_issue_reason": "HOLD: 10 total authors remain unresolved/conflation-rejected."},
        {"defect_id": "DEF-013", "phase": "Phase 5", "severity": "HIGH", "entity_type": "ALL SHEETS", "affected_records": "2nd.xlsx vs 2st.xlsx (330 A + 72 V + 111 P shared-cell diffs)", "field_name": "55 shared columns", "original_value": "Base used None/blank & generic labels; expanded used explicit tokens & provider-specific labels", "root_cause": "Divergent export formatting between compact and full exporters.", "resolution_status": "FIXED", "repaired_value_or_action": "Enforced 100% value equality across all 55 shared columns with explicit missingness tokens in both repaired workbooks.", "residual_issue_reason": "None"},
        {"defect_id": "DEF-014", "phase": "Phase 4", "severity": "LOW", "entity_type": "PAPERS", "affected_records": "P07 vs P10; P11 vs P12", "field_name": "Paper Title", "original_value": "Two duplicate-title pairs", "root_cause": "Distinct publications genuinely share generic/series titles.", "resolution_status": "ADJUDICATED", "repaired_value_or_action": "Verified distinct DOIs, years, authors, venues/volumes, and provider IDs; retained all 13 papers.", "residual_issue_reason": "None"},
        {"defect_id": "DEF-015", "phase": "Phase 5", "severity": "MEDIUM", "entity_type": "PUBLICATIONS/PAPERS", "affected_records": "All 6 journals & 13 papers", "field_name": "JIF/5yr-JIF/CiteScore/SJR/SNIP/Eigenfactor/AIS/Immediacy/Quartile/Half-life/CNCI/FCR/Altmetric/Mendeley", "original_value": "LICENSE_RESTRICTED", "root_cause": "Proprietary commercial datasets require institutional licenses.", "resolution_status": "HOLD_LICENSE_RESTRICTED", "repaired_value_or_action": "Preserved LICENSE_RESTRICTED (NOT_APPLICABLE for journal-only metrics on conferences); never bypassed.", "residual_issue_reason": "Requires authorized institutional dataset import or API credentials."},
    ]
    out = ROOT_DIR / "SECOND_TEST_DEFECT_REGISTER.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(defects[0].keys()))
        w.writeheader()
        w.writerows(defects)
    return defects


def write_audit_report(
    model: dict[str, Any],
    base_rows: dict[str, list[dict[str, Any]]],
    exp_rows: dict[str, list[dict[str, Any]]],
    defects: list[dict[str, str]],
) -> None:
    p0 = json.loads((EVIDENCE_DIR / "phase0_baseline_audit.json").read_text(encoding="utf-8"))
    def cov(rows: list[dict[str, Any]], mcols: tuple[str, ...]) -> tuple[int, int, float]:
        tot = len(rows) * len(mcols)
        num = sum(1 for r in rows for c in mcols if isinstance(r[c], (int, float)) and not isinstance(r[c], bool))
        return num, tot, 100.0 * num / max(1, tot)

    ba, ba_t, ba_p = cov(base_rows["AUTHORS"], COMPACT_METRICS["AUTHORS"])
    bv, bv_t, bv_p = cov(base_rows["PUBLICATIONS"], COMPACT_METRICS["PUBLICATIONS"])
    bp, bp_t, bp_p = cov(base_rows["PAPERS"], COMPACT_METRICS["PAPERS"])
    ea, ea_t, ea_p = cov(exp_rows["AUTHORS"], SHEET_METRICS["AUTHORS"])
    ev, ev_t, ev_p = cov(exp_rows["PUBLICATIONS"], SHEET_METRICS["PUBLICATIONS"])
    ep, ep_t, ep_p = cov(exp_rows["PAPERS"], SHEET_METRICS["PAPERS"])

    lines = [
        "# Archipelago — Second Test Repair and Validation Audit Report",
        "",
        f"- **Generated (UTC):** `{model['generated_at_utc']}`",
        f"- **Citation Snapshot Date:** `{model['snapshot_date']}`",
        "- **Objective:** Verifiable, source-backed, internally consistent academic metadata (zero fabrication, zero unverified merges, zero licensing bypass, zero ranking formulas).",
        "",
        "## Phase 0 — Frozen Inputs & SHA-256 Verification",
        "",
        "| File | Role | Size (bytes) | SHA-256 |",
        "|------|------|-------------:|---------|",
    ]
    roles = {
        "test1.xlsx": "First-test compact reference (`bibliometric30.v1`)",
        "test.xlsx": "First-test expanded reference (`bibliometric83.v2`)",
        "2nd.xlsx": "Second-test base input (frozen)",
        "2st.xlsx": "Second-test expanded input (frozen)",
    }
    for name, meta in p0["frozen_inputs"].items():
        lines.append(f"| `{name}` | {roles[name]} | {meta['size_bytes']} | `{meta['sha256']}` |")

    lines += [
        "",
        "## Coverage Comparison (Before vs After Repair vs Test 1)",
        "",
        "| Sheet | Test 1 Base | 2nd Base (Before) | **Repaired Base** | Test 1 Expanded | 2st Expanded (Before) | **Repaired Expanded** |",
        "|-------|------------:|------------------:|------------------:|----------------:|----------------------:|----------------------:|",
        f"| AUTHORS | {p0['coverage']['test1.xlsx']['AUTHORS']['numeric_pct']}% | {p0['coverage']['2nd.xlsx']['AUTHORS']['numeric_pct']}% | **{ba}/{ba_t} ({ba_p:.1f}%)** | {p0['coverage']['test.xlsx']['AUTHORS']['numeric_pct']}% | {p0['coverage']['2st.xlsx']['AUTHORS']['numeric_pct']}% | **{ea}/{ea_t} ({ea_p:.1f}%)** |",
        f"| PUBLICATIONS | {p0['coverage']['test1.xlsx']['PUBLICATIONS']['numeric_pct']}% | {p0['coverage']['2nd.xlsx']['PUBLICATIONS']['numeric_pct']}% | **{bv}/{bv_t} ({bv_p:.1f}%)** | {p0['coverage']['test.xlsx']['PUBLICATIONS']['numeric_pct']}% | {p0['coverage']['2st.xlsx']['PUBLICATIONS']['numeric_pct']}% | **{ev}/{ev_t} ({ev_p:.1f}%)** |",
        f"| PAPERS | {p0['coverage']['test1.xlsx']['PAPERS']['numeric_pct']}% | {p0['coverage']['2nd.xlsx']['PAPERS']['numeric_pct']}% | **{bp}/{bp_t} ({bp_p:.1f}%)** | {p0['coverage']['test.xlsx']['PAPERS']['numeric_pct']}% | {p0['coverage']['2st.xlsx']['PAPERS']['numeric_pct']}% | **{ep}/{ep_t} ({ep_p:.1f}%)** |",
        "",
        "> Note: Numeric coverage in `AUTHORS` is intentionally **selective** rather than artificially maximized because 10/44 authors are unresolved or had homonym-conflated profiles rejected during Phase 1 verification.",
        "",
        "## Phase 1 — Author Metadata Repair (44 Authors)",
        "",
        "### Mode Breakdown",
        f"- **OpenAlex-verified (`oa_verified`):** {sum(1 for a in model['authors'] if a['mode']=='oa_verified')}",
        f"- **Semantic Scholar-verified (`s2_verified`, clean):** {sum(1 for a in model['authors'] if a['mode']=='s2_verified')}",
        f"- **Unresolved — homonym conflation rejected (`unresolved_conflated`):** {sum(1 for a in model['authors'] if a['mode']=='unresolved_conflated')}",
        f"- **Unresolved — no profile found (`unresolved_missing`):** {sum(1 for a in model['authors'] if a['mode']=='unresolved_missing')}",
        "",
        "### Complete 44-Author Adjudication Ledger",
        "",
        "| Original ID | Repaired ID | Name | ORCID | Mode | h | Cites | Pubs | Rejected IDs | Rationale |",
        "|-------------|-------------|------|-------|------|---:|------:|-----:|--------------|-----------|",
    ]
    for a in model["authors"]:
        rej = ", ".join(f"{k}={v}" for k, v in a["rejected"].items()) or "—"
        h = a["metrics"].get("h-index", "—")
        c = a["metrics"].get("Total citations", "—")
        p = a["metrics"].get("Total publications", "—")
        lines.append(f"| `{a['old_id']}` | `{a['author_id']}` | {a['name']} | {a['identity']['ORCID']} | `{a['mode']}` | {h} | {c} | {p} | {rej} | {a['note']} |")

    lines += [
        "",
        "## Phase 2 — Publication / Venue Repair (9 Original → 8 Canonical Venues)",
        "",
        "Consolidated `41st` and `43rd AIAA/ASME/SAE/ASEE Joint Propulsion Conference & Exhibit` into canonical OpenAlex conference series `venue:S7407089015` (preserving exact edition names in `PAPERS` cell comments). All HTML entities (`&amp;`, `&amp;amp;`) decoded.",
        "",
        "| Venue ID | Name | Category | ISSN-L | DOAJ (API) | h-index | i100 | Total Works | Total Cites | Cited % |",
        "|----------|------|----------|--------|------------|--------:|-----:|------------:|------------:|--------:|",
    ]
    for v in model["venues"]:
        m = v["metrics"]
        cp = f"{m['Cited publication percentage']:.1f}%" if isinstance(m.get("Cited publication percentage"), (int, float)) else "—"
        lines.append(f"| `{v['venue_id']}` | {v['identity']['Venue Name']} | {v['identity']['Venue Category']} | {v['identity']['ISSN-L']} | {v['identity']['DOAJ Indexed']} | {m['h-index']} | {m['i100-index']} | {m['Total publications']} | {m['Total citations']} | {cp} |")

    lines += [
        "",
        "## Phase 3 — Paper Metadata Repair (13 Papers)",
        "",
        "| # | Paper ID | DOI | Type | Yr | Orig Date | Repaired Date (Prec) | OA Cites | CR Cites | S2 Cites (Inf) | OC Non-Self / Self | FWCI | RCR |",
        "|---|----------|-----|------|---:|-----------|----------------------|---------:|---------:|----------------|--------------------|-----:|----:|",
    ]
    for p in model["papers"]:
        x = p["cross_provider_citations"]
        oc_str = f"{p['metrics']['Non-self citation count']} / {p['metrics']['Self-citation count']}"
        fwci = f"{p['metrics']['FWCI']:.2f}" if isinstance(p["metrics"]["FWCI"], (int, float)) else str(p["metrics"]["FWCI"])
        rcr = f"{p['metrics']['RCR']:.2f}" if isinstance(p["metrics"]["RCR"], (int, float)) else str(p["metrics"]["RCR"])
        lines.append(f"| P{p['index']:02d} | `{p['paper_id']}` | `{p['doi']}` | {p['work_type']} | {p['identity']['Year']} | {p['orig_first_public_date']} | {p['identity']['First Public Date']} ({p['identity']['Date Precision']}) | {x['openalex']} | {x['crossref']} | {x['semantic_scholar']} ({p['metrics']['Influential citation count']}) | {oc_str} | {fwci} | {rcr} |")

    lines += ["", "## Phase 4 — Duplicate-Title Investigation & Adjudication", ""]
    for d in model["duplicate_adjudications"]:
        lines += [
            f"### `{d['display_title']}` — Verdict: **{d['verdict']}** ({d['action']})",
            f"- **Rationale:** {d['rationale']}",
            "",
            "| Paper ID | DOI | Year | Date | Authors | Venue / Edition | Vol/Iss/Page | Type | OpenAlex ID | S2 ID |",
            "|----------|-----|-----:|------|---------|-----------------|--------------|------|-------------|-------|",
        ]
        for r in d["records"]:
            lines.append(f"| `{r['paper_id']}` | `{r['doi']}` | {r['year']} | {r['first_public_date']} | {r['authors']} | {r['venue']} | {r['volume_issue_page']} | {r['work_type']} | `{r['openalex_id']}` | `{r['s2_id']}` |")
        lines.append("")

    lines += [
        "## Phase 5 & 6 — Data Model, Missingness & Ranking Eligibility Safety",
        "",
        "- **Missingness Vocabulary:** Explicit tokens used consistently across BOTH workbooks: `NOT_PUBLICLY_REPORTED`, `NOT_FOUND_AFTER_SEARCH`, `LICENSE_RESTRICTED`, `NOT_APPLICABLE`, `IDENTITY_UNRESOLVED`, `PROVIDER_UNAVAILABLE`, plus preserved `metric_registry.py` states `INSUFFICIENT_SOURCE_DATA`.",
        "- **Ranking Eligibility Safety:** Zero ranking algorithms, weights, or composite scores implemented. Unresolved/conflated authors (`10/44`) are `Excluded — identity unresolved`. Incomplete OpenAlex/S2-only profiles are explicitly held (`Hold — global profile completeness unverified; not eligible for topic ranking`). Verified global profiles carry `Eligible (global profile only; not auto-qualified for topic ranking)`.",
        f"- **Defect Register:** {len(defects)} defects catalogued in `SECOND_TEST_DEFECT_REGISTER.csv`.",
    ]
    (ROOT_DIR / "SECOND_TEST_AUDIT_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Export both repaired Excel workbooks, provenance CSV, defect register, and audit report."""
    model = json.loads((EVIDENCE_DIR / "repaired_model.json").read_text(encoding="utf-8"))
    base_rows = _write_workbook(model, ROOT_DIR / "SECOND_TEST_REPAIRED.xlsx", compact=True)
    exp_rows = _write_workbook(model, ROOT_DIR / "SECOND_TEST_EXPANDED_REPAIRED.xlsx", compact=False)
    write_provenance_csv(model, exp_rows)
    defects = write_defect_register(model)
    write_audit_report(model, base_rows, exp_rows, defects)
    print("Export complete: SECOND_TEST_REPAIRED.xlsx, SECOND_TEST_EXPANDED_REPAIRED.xlsx, CSVs, and AUDIT_REPORT.md")


if __name__ == "__main__":
    main()
