"""Phase 0: Freeze original workbooks and produce baseline audit metrics.

Copies the four original Desktop workbooks into immutable read-only storage,
verifies their SHA-256 hashes, computes field-level coverage and lineage
between 2nd.xlsx and 2st.xlsx, and writes baseline JSON summaries.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl

ROOT_DIR = Path(__file__).resolve().parent.parent
FROZEN_DIR = ROOT_DIR / "frozen_inputs"
EVIDENCE_DIR = ROOT_DIR / "evidence"
DESKTOP_DIR = Path("/home/pratay-karali/Desktop")

EXPECTED_SHA256: dict[str, str] = {
    "test1.xlsx": "c364328b7c71bc5e6d92b01e15a950a5c815834cfd42fe788f3d3a5e3d931b03",
    "test.xlsx": "578295379f58e19f3f9c2e0a5ee56691594c17685929c75d1312cf1600a30d53",
    "2nd.xlsx": "00cfd373a5914181bdc77ce37b5e4ed499bf5cd653330118673ae5d837014e57",
    "2st.xlsx": "00644a73c7be442d926bad0895b74c98b4a1634bf63a95f80ea7310a609612a1",
}

SHEETS = ("AUTHORS", "PUBLICATIONS", "PAPERS")
BASE_ID_CUTS: dict[str, int] = {"AUTHORS": 6, "PUBLICATIONS": 4, "PAPERS": 15}
EXPANDED_ID_CUTS: dict[str, int] = {"AUTHORS": 14, "PUBLICATIONS": 13, "PAPERS": 15}
BASE_FILES = frozenset({"test1.xlsx", "2nd.xlsx"})
STATUS_PREFIXES = (
    "NOT_PUBLICLY_REPORTED",
    "NOT_FOUND_AFTER_SEARCH",
    "LICENSE_RESTRICTED",
    "NOT_APPLICABLE",
    "IDENTITY_UNRESOLVED",
    "PROVIDER_UNAVAILABLE",
    "INSUFFICIENT_SOURCE_DATA",
    "SOURCE_NOT_ACCESSIBLE",
)


def sha256_file(path: Path) -> str:
    """Return hex SHA-256 digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze_inputs() -> dict[str, dict[str, Any]]:
    """Copy Desktop originals into frozen_inputs/ with read-only permissions."""
    FROZEN_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    records: dict[str, dict[str, Any]] = {}
    for name, expected in EXPECTED_SHA256.items():
        src = DESKTOP_DIR / name
        dst = FROZEN_DIR / name
        if not src.exists():
            raise FileNotFoundError(f"Original input missing: {src}")
        src_hash = sha256_file(src)
        if src_hash != expected:
            raise ValueError(f"SHA-256 mismatch for {name}: got {src_hash}, expected {expected}")
        if dst.exists():
            os.chmod(dst, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        shutil.copy2(src, dst)
        os.chmod(dst, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        dst_hash = sha256_file(dst)
        if dst_hash != expected:
            raise ValueError(f"Frozen copy SHA-256 mismatch for {name}")
        records[name] = {
            "source_path": str(src),
            "frozen_path": str(dst),
            "size_bytes": dst.stat().st_size,
            "sha256": dst_hash,
            "mode_octal": oct(dst.stat().st_mode & 0o777),
        }
    return records


def load_workbook_dict(path: Path) -> dict[str, dict[str, Any]]:
    """Read all sheets of an Excel workbook into JSON-serializable dicts."""
    wb = openpyxl.load_workbook(path, data_only=False)
    data: dict[str, dict[str, Any]] = {}
    for sname in wb.sheetnames:
        ws = wb[sname]
        headers = [str(ws.cell(1, c).value or "") for c in range(1, ws.max_column + 1)]
        rows: list[dict[str, Any]] = []
        comments_count = 0
        links_count = 0
        for r in range(2, ws.max_row + 1):
            row: dict[str, Any] = {}
            for c, h in enumerate(headers, 1):
                cell = ws.cell(r, c)
                row[h] = cell.value
                if cell.comment is not None:
                    comments_count += 1
                if cell.hyperlink is not None:
                    links_count += 1
            rows.append(row)
        header_comments = sum(
            1 for c in range(1, ws.max_column + 1) if ws.cell(1, c).comment is not None
        )
        data[sname] = {
            "headers": headers,
            "rows": rows,
            "row_count": len(rows),
            "col_count": len(headers),
            "header_comments": header_comments,
            "data_comments": comments_count,
            "hyperlinks": links_count,
        }
    return data


def compute_coverage(name: str, wb_data: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compute per-sheet and per-column coverage statistics."""
    cuts = BASE_ID_CUTS if name in BASE_FILES else EXPANDED_ID_CUTS
    result: dict[str, Any] = {}
    for sname in SHEETS:
        sheet = wb_data[sname]
        headers = sheet["headers"]
        rows = sheet["rows"]
        id_cut = cuts[sname]
        metric_cols = headers[id_cut:]
        total_metric_cells = len(rows) * len(metric_cols)
        numeric_cells = 0
        blank_cells = 0
        token_counts: Counter[str] = Counter()
        col_stats: dict[str, dict[str, Any]] = {}
        for col in headers:
            c_num = 0
            c_str = 0
            c_blank = 0
            c_tokens: Counter[str] = Counter()
            for r in rows:
                val = r[col]
                if val is None or (isinstance(val, str) and not val.strip()):
                    c_blank += 1
                elif isinstance(val, (int, float)) and not isinstance(val, bool):
                    c_num += 1
                elif isinstance(val, str) and val in STATUS_PREFIXES:
                    c_tokens[val] += 1
                else:
                    c_str += 1
            if col in metric_cols:
                numeric_cells += c_num
                blank_cells += c_blank
                token_counts.update(c_tokens)
            col_stats[col] = {
                "is_metric": col in metric_cols,
                "numeric": c_num,
                "non_status_text": c_str,
                "blank": c_blank,
                "status_tokens": dict(c_tokens),
            }
        result[sname] = {
            "row_count": len(rows),
            "col_count": len(headers),
            "id_col_count": id_cut,
            "metric_col_count": len(metric_cols),
            "total_metric_cells": total_metric_cells,
            "numeric_metric_cells": numeric_cells,
            "blank_metric_cells": blank_cells,
            "numeric_pct": round(100.0 * numeric_cells / max(1, total_metric_cells), 2),
            "status_token_counts": dict(token_counts),
            "header_comments": sheet["header_comments"],
            "data_comments": sheet["data_comments"],
            "hyperlinks": sheet["hyperlinks"],
            "columns": col_stats,
        }
    return result


def compute_lineage(base_data: dict[str, dict[str, Any]], exp_data: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compute exact field-level lineage and parity diffs between 2nd.xlsx and 2st.xlsx."""
    lineage: dict[str, Any] = {}
    for sname in SHEETS:
        b_headers = base_data[sname]["headers"]
        e_headers = exp_data[sname]["headers"]
        shared = [h for h in b_headers if h in e_headers]
        base_only = [h for h in b_headers if h not in e_headers]
        exp_only = [h for h in e_headers if h not in b_headers]
        b_rows = base_data[sname]["rows"]
        e_rows = exp_data[sname]["rows"]
        diffs: list[dict[str, Any]] = []
        diff_by_col: Counter[str] = Counter()
        for idx, (br, er) in enumerate(zip(b_rows, e_rows), start=2):
            for col in shared:
                if br[col] != er[col]:
                    diff_by_col[col] += 1
                    diffs.append({"row": idx, "column": col, "base": br[col], "expanded": er[col]})
        lineage[sname] = {
            "shared_cols": shared,
            "base_only_cols": base_only,
            "expanded_only_cols": exp_only,
            "total_shared_diffs": len(diffs),
            "diffs_by_column": dict(diff_by_col),
            "sample_diffs": diffs[:20],
        }
    return lineage


def compute_baseline_defects(exp_data: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Inspect structural, date, venue, author, and citation issues in 2st.xlsx."""
    papers = exp_data["PAPERS"]["rows"]
    venues = exp_data["PUBLICATIONS"]["rows"]
    authors = exp_data["AUTHORS"]["rows"]

    html_escaped_venues = [v["Venue Name"] for v in venues if "&amp;" in str(v["Venue Name"] or "")]
    date_mismatches = [
        {
            "paper_id": p["Paper ID"],
            "title": p["Paper Title"],
            "year": p["Year"],
            "first_public_date": p["First Public Date"],
        }
        for p in papers
        if str(p["First Public Date"] or "")[:4].isdigit()
        and int(str(p["First Public Date"])[:4]) != int(p["Year"])
    ]
    cit_contradictions = []
    for p in papers:
        tot = p["Total citation count"]
        ns = p["Non-self citation count"]
        sc = p["Self-citation count"]
        if isinstance(tot, (int, float)) and isinstance(ns, (int, float)) and isinstance(sc, (int, float)):
            if ns + sc > tot:
                cit_contradictions.append(
                    {"paper_id": p["Paper ID"], "doi": p["DOI"], "total": tot, "nonself": ns, "self": sc}
                )
            elif tot > 0 and ns + sc < tot:
                cit_contradictions.append(
                    {
                        "paper_id": p["Paper ID"],
                        "doi": p["DOI"],
                        "total": tot,
                        "nonself": ns,
                        "self": sc,
                        "note": "partial_universe",
                    }
                )

    title_groups: dict[str, list[dict[str, Any]]] = {}
    for p in papers:
        norm = str(p["Paper Title"] or "").strip().casefold()
        title_groups.setdefault(norm, []).append(
            {"paper_id": p["Paper ID"], "doi": p["DOI"], "year": p["Year"], "authors": p["Authors"]}
        )
    dup_titles = {k: v for k, v in title_groups.items() if len(v) > 1}

    author_ids_set = {a["Author ID"] for a in authors}
    venue_ids_set = {v["Venue ID"] for v in venues}
    fk_errors = []
    for p in papers:
        aids = [x.strip() for x in str(p["Author IDs"] or "").split(";") if x.strip()]
        missing_a = [a for a in aids if a not in author_ids_set]
        vid = p["Venue ID"]
        if missing_a or vid not in venue_ids_set:
            fk_errors.append({"paper_id": p["Paper ID"], "missing_authors": missing_a, "venue_id": vid})

    unverified_authors = [
        a["Author ID"] for a in authors if str(a["Identity Confidence"] or "").startswith("Unresolved")
    ]
    missing_oa_authors = [
        a["Author ID"] for a in authors if a["OpenAlex Author ID"] in (None, "NOT_PUBLICLY_REPORTED", "IDENTITY_UNRESOLVED")
    ]
    return {
        "pk_duplicates": {
            "PAPERS": len(papers) - len({p["Paper ID"] for p in papers}),
            "AUTHORS": len(authors) - len({a["Author ID"] for a in authors}),
            "PUBLICATIONS": len(venues) - len({v["Venue ID"] for v in venues}),
        },
        "fk_errors": fk_errors,
        "html_escaped_venues": html_escaped_venues,
        "date_mismatches": date_mismatches,
        "citation_universe_issues": cit_contradictions,
        "duplicate_title_groups": dup_titles,
        "unverified_author_count": len(unverified_authors),
        "missing_openalex_author_id_count": len(missing_oa_authors),
        "zero_metric_venues_count": len(venues),
    }


def main() -> None:
    """Execute Phase 0 freeze and baseline audit."""
    frozen = freeze_inputs()
    sha_lines = [f"{meta['sha256']}  frozen_inputs/{name}" for name, meta in frozen.items()]
    (ROOT_DIR / "FROZEN_INPUTS_SHA256.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    wb_dicts = {name: load_workbook_dict(FROZEN_DIR / name) for name in EXPECTED_SHA256}
    coverage = {name: compute_coverage(name, wb_dicts[name]) for name in EXPECTED_SHA256}
    lineage = compute_lineage(wb_dicts["2nd.xlsx"], wb_dicts["2st.xlsx"])
    defects = compute_baseline_defects(wb_dicts["2st.xlsx"])

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "frozen_inputs": frozen,
        "coverage": coverage,
        "lineage_2nd_vs_2st": lineage,
        "baseline_defects_2st": defects,
    }
    (EVIDENCE_DIR / "phase0_baseline_audit.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (EVIDENCE_DIR / "frozen_2nd.json").write_text(
        json.dumps(wb_dicts["2nd.xlsx"], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (EVIDENCE_DIR / "frozen_2st.json").write_text(
        json.dumps(wb_dicts["2st.xlsx"], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Phase 0 complete.")
    for name in EXPECTED_SHA256:
        c = coverage[name]
        print(
            f"  {name:10s}: A={c['AUTHORS']['numeric_pct']:5.1f}% "
            f"V={c['PUBLICATIONS']['numeric_pct']:5.1f}% "
            f"P={c['PAPERS']['numeric_pct']:5.1f}%"
        )
    print(f"  2nd vs 2st shared diffs: A={lineage['AUTHORS']['total_shared_diffs']} "
          f"V={lineage['PUBLICATIONS']['total_shared_diffs']} "
          f"P={lineage['PAPERS']['total_shared_diffs']}")
    print(f"  HTML-escaped venues: {len(defects['html_escaped_venues'])}")
    print(f"  Date mismatches: {len(defects['date_mismatches'])}")
    print(f"  Citation universe issues: {len(defects['citation_universe_issues'])}")
    print(f"  Duplicate title groups: {len(defects['duplicate_title_groups'])}")
    print(f"  Missing OpenAlex author IDs: {defects['missing_openalex_author_id_count']}/44")


if __name__ == "__main__":
    main()
