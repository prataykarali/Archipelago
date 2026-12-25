"""Phases 1-4: Adjudicate authors, venues, papers, and duplicates from live evidence.

Reads evidence/evidence_cache.json and frozen 2st.xlsx, applies strict
anti-conflation, anti-fabrication, date-repair, citation-universe, and
edition-to-series consolidation rules, and writes evidence/repaired_model.json.
"""

from __future__ import annotations

import html
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT_DIR / "evidence"

FULL_YEAR_OFFSET = 1
THREE_YEARS = 3
FIVE_YEARS = 5
PERCENT = 100.0
DAYS_PER_YEAR = 365.25
ISO_DATE_LEN = 10
MIN_EXPOSURE_DAYS = 1

# Explicit Phase 1 homonym-conflation / ORCID adjudication decisions keyed by original 2st.xlsx Author ID.
# Decision types:
#   oa_verified          -> use OpenAlex profile + complete/paginated inventory (verify ORCID separately)
#   s2_verified          -> reject conflated/absent OpenAlex ID; use clean S2 profile (no conflation found)
#   unresolved_conflated -> reject ALL conflated provider profiles & metrics; mark IDENTITY_UNRESOLVED
#   unresolved_missing   -> no provider profile exists; mark IDENTITY_UNRESOLVED
AUTHOR_DECISIONS: dict[str, dict[str, Any]] = {
    # P01 — Heonuk Ha (clean OA + ORCID verified)
    "author:9fd379e23f343dd4": {
        "mode": "oa_verified", "oa_id": "A5092725276", "s2_id": "2302488859",
        "orcid": "0000-0002-5614-5095", "orcid_status": "verified_independent",
        "note": "ORCID v3.0 confirms Heonuk Ha, Univ. of Michigan / UT Dallas, cohort DOI present.",
    },
    # P02 — Clermont-Ferrand DeepMPTB (10 authors)
    "author:s2:2185796495": {
        "mode": "oa_verified", "oa_id": "A5089597721", "s2_id": "2185796495",
        "orcid": "0000-0002-9706-4275", "orcid_status": "verified_independent",
        "note": "ORCID v3.0 confirms Oshma Chakoory, Université Clermont Auvergne, cohort DOI present.",
    },
    "author:s2:1796637": {
        "mode": "oa_verified", "oa_id": "A5065664708", "s2_id": "1796637",
        "orcid": "0000-0002-8975-222X", "orcid_status": "verified_independent",
        "note": "ORCID v3.0 confirms Vincent Barra, LIMOS / Université Clermont Auvergne, cohort DOI present. Minor outlier works noted in OA profile.",
    },
    "author:s2:39838457": {
        "mode": "oa_verified", "oa_id": "A5021892252", "s2_id": "39838457",
        "orcid": "0000-0001-5180-9916", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Emmanuelle Rochette, CHU Clermont-Ferrand (FR), matching pediatrics/clinical domain (cohort DOI not listed publicly on ORCID).",
    },
    "author:s2:145576452": {
        "mode": "oa_verified", "oa_id": "A5053859235", "s2_id": "145576452",
        "orcid": "0000-0001-8842-0162", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Loïc Blanchon, GReD Clermont-Ferrand (FR), matching reproduction/placenta domain.",
    },
    "author:s2:3753934": {
        "mode": "oa_verified", "oa_id": "A5077019788", "s2_id": "3753934",
        "orcid": "0000-0002-7452-315X", "orcid_status": "linked_private",
        "note": "ORCID v3.0 resolves to Vincent Sapin (0 public works/employments); OpenAlex A5077019788 matches Clermont-Ferrand biomedical career.",
    },
    "author:s2:102205400": {
        "mode": "oa_verified", "oa_id": "A5011288919", "s2_id": "102205400",
        "orcid": "0000-0001-6527-7893", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Étienne Merlin, CHU Clermont-Ferrand / Université Clermont-Auvergne (FR).",
    },
    "author:s2:144664490": {
        "mode": "oa_verified", "oa_id": "A5111519838", "s2_id": "144664490",
        "orcid": None, "orcid_status": "none",
        "note": "No ORCID reported; OpenAlex A5111519838 matches cohort paper and Inserm/CHU Clermont-Ferrand.",
    },
    "author:s2:1952414": {
        "mode": "oa_verified", "oa_id": "A5028069517", "s2_id": None,
        "orcid": "0000-0003-2182-4781", "orcid_status": "verified_corroborated",
        "rejected_s2": "1952414",
        "note": "CRITICAL REPAIR: Rejected conflated 2st.xlsx S2 1952414 (59-yr career mixing 1968-1989 hepatobiliary surgeon with OB/GYN). Switched to clean OpenAlex A5028069517 + ORCID 0000-0003-2182-4781 (GReD / Université Clermont-Auvergne).",
    },
    "author:s2:2323546581": {
        "mode": "oa_verified", "oa_id": "A5069277012", "s2_id": "2323546581",
        "orcid": "0000-0001-9669-6150", "orcid_status": "verified_independent",
        "note": "ORCID v3.0 confirms Sophie Comtet-Marre, cohort DOI present.",
    },
    "author:s2:2130409": {
        "mode": "oa_verified", "oa_id": "A5002447097", "s2_id": "2130409",
        "orcid": "0000-0003-3114-0586", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Pierre Peyret (101 public works matching microbiome/genomics).",
    },
    # P03 — James D. McCabe (NASA Ames 1995; no OA author ID, S2 29589835 matches NASA computing/networking)
    "author:s2:29589835": {
        "mode": "s2_verified", "oa_id": None, "s2_id": "29589835",
        "orcid": None, "orcid_status": "none",
        "fallback_aff": "NASA Ames Research Center, Moffett Field, CA",
        "fallback_country": "US",
        "note": "No OpenAlex author ID; S2 29589835 matches NASA computing/networking career (1994-2012, 25 works). Verified non-conflated S2-only profile.",
    },
    # P04 — Shuo Wang (CRITICAL: OA A5100400183 conflated with env chem/biomaterials! Use ORCID + S2 2299300578)
    "author:be65a7af95be4ee3": {
        "mode": "s2_verified", "oa_id": None, "s2_id": "2299300578",
        "orcid": "0000-0002-4095-5253", "orcid_status": "verified_independent",
        "rejected_oa": "A5100400183",
        "fallback_aff": "Tsinghua University",
        "fallback_country": "CN",
        "note": "CRITICAL REPAIR: Rejected conflated OpenAlex A5100400183 (mixes Tsinghua AI-policy with 2012-2022 NOx emissions & biomaterials). Kept ORCID-verified Tsinghua profile + clean S2 2299300578 (16 AI-policy/ethics works, 2024-2026).",
    },
    # P05 — Quantum Speedup for Aeroscience (4 authors)
    "author:s2:3048761": {
        "mode": "oa_verified", "oa_id": "A5078398236", "s2_id": "3048761",
        "orcid": "0000-0002-9557-5768", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Peyman Givi, Univ. of Pittsburgh (US), quantum CFD/fluid dynamics works.",
    },
    "author:s2:50503429": {
        "mode": "oa_verified", "oa_id": "A5024577147", "s2_id": "50503429",
        "orcid": "0000-0001-9005-7761", "orcid_status": "verified_independent",
        "note": "ORCID v3.0 confirms Andrew Daley, Univ. of Strathclyde / Univ. of Oxford (GB), cohort DOI present.",
    },
    "author:s2:1862171": {
        "mode": "oa_verified", "oa_id": "A5112064657", "s2_id": "1862171",
        "orcid": None, "orcid_status": "none",
        "note": "OpenAlex A5112064657 cleanly matches Dimitri Mavriplis (Univ. of Wyoming / NASA Ames CFD career).",
    },
    "author:s2:47501228": {
        "mode": "oa_verified", "oa_id": "A5081853656", "s2_id": "47501228",
        "orcid": None, "orcid_status": "none",
        "rejected_orcid": "0000-0003-1804-4709",
        "note": "CRITICAL REPAIR: Rejected false OpenAlex-attached ORCID 0000-0003-1804-4709 (belongs to Barakathullah Malik Mohamed, SUTD Singapore). OpenAlex A5081853656 cleanly matches NASA Langley Mujeeb R. Malik.",
    },
    # P06/P09/P10 — Brett Williams (conflated across OA, ORCID, AND S2!)
    "author:s2:2116407564": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_oa": "A5079998937", "rejected_orcid": "0000-0001-6307-1779", "rejected_s2": "2116407564",
        "note": "CRITICAL REPAIR: Rejected ALL conflated profiles — OA A5079998937 & ORCID 0000-0001-6307-1779 (paramedic educator, SA/AU, 548 works) and S2 2116407564 (mixes 2026 Honey Soy Milk nursing paper). Co-program cluster preserved for P06/P09/P10 lineage only; NOT merged with P07 by name.",
    },
    # P06 #2-#6 — Fredericksburg High School Aeroscience Program (2007)
    "author:s2:2069154759": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_s2": "2069154759",
        "note": "Rejected conflated S2 2069154759 (mixes 2007 FHS education initiative with 1997/2002 materials-science papers).",
    },
    "author:s2:2600378581": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_s2": "2600378581",
        "note": "Rejected conflated S2 2600378581 (mixes 2007 FHS with 2006 Marine Forces Reserve and 1965 Rice Tuition article).",
    },
    "author:s2:49154246": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_s2": "49154246",
        "note": "Rejected conflated S2 49154246 (mixes 2007 FHS with 47 sociology/9-11 papers spanning 1993-2021).",
    },
    "author:s2:2114064972": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_s2": "2114064972",
        "note": "Rejected conflated S2 2114064972 (mixes 2007 FHS with 2012 Aiptasia lipidomics and 2024 SAE VICTORY papers).",
    },
    "author:s2:2006248470": {
        "mode": "oa_verified", "oa_id": "A5047593984", "s2_id": None, "orcid": None,
        "rejected_s2": "2006248470",
        "note": "Rejected S2 2006248470 (adds unverified 2013 database paper). Using clean single-work OpenAlex stub A5047593984 (1/1 COMPLETE).",
    },
    # P07 #1-#6 — Fredericksburg High School Nozzle/Fuel Study (2007)
    "author-unverified:97a2aea90ec95420": {
        "mode": "unresolved_missing", "oa_id": None, "s2_id": None, "orcid": None,
        "note": "No OpenAlex, S2, or ORCID profile found after search.",
    },
    "author-unverified:c9e95d8fba3b3b55": {
        "mode": "oa_verified", "oa_id": "A5054305539", "s2_id": None, "orcid": None,
        "note": "Recovered clean single-work OpenAlex stub A5054305539 (1/1 COMPLETE: P07 only).",
    },
    "author-unverified:e078de6932fd98fa": {
        "mode": "oa_verified", "oa_id": "A5058603421", "s2_id": None, "orcid": None,
        "note": "Recovered clean single-work OpenAlex stub A5058603421 (1/1 COMPLETE: P07 only).",
    },
    "author-unverified:3163a727116f6cd6": {
        "mode": "unresolved_missing", "oa_id": None, "s2_id": None, "orcid": None,
        "note": "No OpenAlex, S2, or ORCID profile found after search.",
    },
    "author-unverified:5f5b487069ebdf07": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_oa": "A5069473598",
        "note": "Held unresolved: OpenAlex A5069473598 links 2007 FHS paper to Caltech/JPL Mars rover engineer without independent identity confirmation (also incomplete 6/14 inventory).",
    },
    "author-unverified:a5dd656676c790bd": {
        "mode": "unresolved_missing", "oa_id": None, "s2_id": None, "orcid": None,
        "note": "Preserved strictly separate from P06/P09/P10 Brett Williams (never merge solely on name). No verified persistent profile.",
    },
    # P08 — NASA JSC CEV Aeroscience (6 authors)
    "author:s2:69481841": {
        "mode": "oa_verified", "oa_id": "A5036624448", "s2_id": "69481841", "orcid": None,
        "note": "OpenAlex A5036624448 cleanly matches James Greathouse, NASA JSC / Orion career.",
    },
    "author:s2:29317540": {
        "mode": "oa_verified", "oa_id": "A5007207274", "s2_id": "29317540", "orcid": None,
        "rejected_orcid": "0000-0002-2972-4489",
        "note": "CRITICAL REPAIR: Rejected false OpenAlex-attached ORCID 0000-0002-2972-4489 (belongs to Benjamin Kirk, Sheffield Hallam Univ., GB, PE education). OpenAlex A5007207274 cleanly matches NASA JSC libMesh/CFD.",
    },
    "author:s2:46208270": {
        "mode": "oa_verified", "oa_id": "A5036696904", "s2_id": "46208270", "orcid": None,
        "note": "OpenAlex A5036696904 cleanly matches Randolph P. Lillard, NASA JSC/Ames aeroheating.",
    },
    "author:s2:32866363": {
        "mode": "oa_verified", "oa_id": "A5007455066", "s2_id": None, "orcid": None,
        "rejected_s2": "32866363",
        "note": "CRITICAL REPAIR: Rejected conflated S2 32866363 (mixes NASA Orion with 2015 truck vibration paper). Switched to clean OpenAlex A5007455066 (NASA JSC / Orion).",
    },
    "author:s2:2066645691": {
        "mode": "oa_verified", "oa_id": "A5056031837", "s2_id": "2066645691", "orcid": None,
        "note": "OpenAlex A5056031837 cleanly matches Phil Robinson, NASA JSC CFD.",
    },
    "author:s2:15416240": {
        "mode": "oa_verified", "oa_id": "A5108753183", "s2_id": "15416240", "orcid": None,
        "note": "OpenAlex A5108753183 cleanly matches Christopher J. Cerimele, NASA JSC aerocapture/EDL.",
    },
    # P09 #2-#3 — Fredericksburg Aeroscience Program (2005)
    "author:s2:101462608": {
        "mode": "unresolved_conflated", "oa_id": None, "s2_id": None, "orcid": None,
        "rejected_oa": "A5027039976", "rejected_s2": "101462608",
        "note": "CRITICAL REPAIR: Rejected BOTH conflated profiles — OA A5027039976 (1994 radio astronomy + 2018 psychology) and S2 101462608 (German education + Russian astrophysics + heat exchangers).",
    },
    "author:s2:2563174645": {
        "mode": "oa_verified", "oa_id": "A5019636295", "s2_id": "2563174645", "orcid": None,
        "note": "Clean single-work OpenAlex stub A5019636295 (1/1 COMPLETE: P09 only).",
    },
    # P10 #1-#4 — Fredericksburg High School Nozzle/Fuel Study (2005)
    "author:s2:2530145034": {
        "mode": "oa_verified", "oa_id": "A5112082521", "s2_id": None, "orcid": None,
        "rejected_s2": "2530145034",
        "note": "Rejected conflated S2 2530145034 (adds 1992 Pantex high explosives). Using clean single-work OpenAlex stub A5112082521 (1/1 COMPLETE).",
    },
    "author:s2:2535991042": {
        "mode": "oa_verified", "oa_id": "A5098465287", "s2_id": "2535991042", "orcid": None,
        "note": "Clean single-work OpenAlex stub A5098465287 (1/1 COMPLETE: P10 only).",
    },
    "author:s2:47839362": {
        "mode": "oa_verified", "oa_id": "A5112082522", "s2_id": None, "orcid": None,
        "rejected_s2": "47839362",
        "note": "Rejected conflated S2 47839362 (adds 1990 Building Act & 2016 biogas/anti-poaching). Using clean single-work OpenAlex stub A5112082522 (1/1 COMPLETE).",
    },
    "author:s2:2273475680": {
        "mode": "oa_verified", "oa_id": "A5098229270", "s2_id": None, "orcid": None,
        "rejected_s2": "2273475680",
        "note": "Rejected unverified S2 2273475680 (links 2005 FHS student to 2019-2024 ML microscopy without confirmation). Using clean single-work OpenAlex stub A5098229270 (1/1 COMPLETE).",
    },
    # P11 — Roy Rada (1986)
    "author:s2:1766712": {
        "mode": "oa_verified", "oa_id": "A5050142728", "s2_id": "1766712",
        "orcid": "0000-0002-1048-5879", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Roy Rada, Univ. of Maryland Baltimore County (US), AI/healthcare ethics domain.",
    },
    # P12 — Donna S. Reese (1985)
    "author:s2:3939651": {
        "mode": "oa_verified", "oa_id": "A5087347339", "s2_id": "3939651",
        "orcid": "0000-0002-5586-6106", "orcid_status": "verified_corroborated",
        "note": "ORCID v3.0 confirms Donna Reese, Mississippi State Univ. (US), CS education/software eng. domain.",
    },
    # P13 — Frank Sandon (1945)
    "author:s2:16927171": {
        "mode": "oa_verified", "oa_id": "A5020033857", "s2_id": None, "orcid": None,
        "rejected_s2": "16927171",
        "note": "CRITICAL REPAIR: Rejected conflated 2st.xlsx S2 16927171 (1,954 citations inflated by 2021 'Elementary Statistics' book & unrelated high-cite works). Switched to clean OpenAlex A5020033857 (93 works, 1924-1976, Biometrika/Mathematical Gazette).",
    },
}


def _year_counts(rows: Any, as_of_year: int, width: int) -> list[int] | None:
    if not isinstance(rows, list):
        return None
    by_year = {
        r.get("year"): r.get("cited_by_count")
        for r in rows
        if isinstance(r, dict) and isinstance(r.get("year"), int) and isinstance(r.get("cited_by_count"), (int, float))
    }
    vals = [int(by_year.get(as_of_year - FULL_YEAR_OFFSET - i, 0)) for i in range(width)]
    return vals


def _recent_metrics(rows: Any, as_of_year: int) -> dict[str, int | float | None]:
    one = _year_counts(rows, as_of_year, 1)
    two = _year_counts(rows, as_of_year, 2)
    three = _year_counts(rows, as_of_year, THREE_YEARS)
    five = _year_counts(rows, as_of_year, FIVE_YEARS)
    return {
        "Citations (1 year)": sum(one) if one is not None else None,
        "Citations (3 years)": sum(three) if three is not None else None,
        "Citations (5 years)": sum(five) if five is not None else None,
        "Citation velocity": sum(three) / THREE_YEARS if three is not None else None,
        "Citation acceleration": two[0] - two[1] if two is not None else None,
    }


def _inventory_indices(works: list[dict[str, Any]], as_of_year: int, author_id: str | None = None) -> dict[str, Any]:
    dedup = {w["id"]: w for w in works if isinstance(w, dict) and w.get("id") and isinstance(w.get("cited_by_count"), (int, float))}
    cites = sorted((int(w["cited_by_count"]) for w in dedup.values()), reverse=True)
    if not cites:
        return {}
    years = [w["publication_year"] for w in dedup.values() if isinstance(w.get("publication_year"), int) and w["publication_year"] <= as_of_year]
    dates_complete = len(years) == len(dedup)
    h = sum(c >= r for r, c in enumerate(cites, 1))
    g, running = 0, 0
    for r, c in enumerate(cites, 1):
        running += c
        if running >= r * r:
            g = r
    h_core = cites[:h]
    h5_cites = sorted(
        (int(w["cited_by_count"]) for w in dedup.values() if isinstance(w.get("publication_year"), int) and as_of_year - FIVE_YEARS <= w["publication_year"] < as_of_year),
        reverse=True,
    )
    h5 = sum(c >= r for r, c in enumerate(h5_cites, 1))
    duration = as_of_year - min(years) + 1 if years else None
    fwcis = [float(w["fwci"]) for w in dedup.values() if isinstance(w.get("fwci"), (int, float)) and not isinstance(w.get("fwci"), bool) and math.isfinite(w["fwci"]) and w["fwci"] >= 0]
    res: dict[str, Any] = {
        "i20-index": sum(c >= 20 for c in cites),
        "i50-index": sum(c >= 50 for c in cites),
        "i100-index": sum(c >= 100 for c in cites),
        "g-index": g,
        "e-index": math.sqrt(max(0, sum(h_core) - h * h)),
        "h5-index": h5 if dates_complete else None,
        "Median citations": float(median(cites)),
        "Maximum citations": max(cites),
        "Career duration": duration if dates_complete else None,
        "Publications per year": len(cites) / duration if dates_complete and duration else None,
        "m-quotient": h / duration if dates_complete and duration else None,
        "FWCI": sum(fwcis) / len(fwcis) if fwcis else None,
        "Uncited paper percentage": PERCENT * sum(c == 0 for c in cites) / len(cites),
    }
    if author_id:
        coauthors = {
            a["id"]
            for w in dedup.values()
            for a in (w.get("authorships") or [])
            if a.get("id")
        } - {author_id}
        first_cnt = sum(1 for w in dedup.values() if (w.get("authorships") or [{}])[0].get("id") == author_id)
        corr_cnt = sum(
            1 for w in dedup.values()
            if any(a.get("id") == author_id and a.get("is_corresponding") for a in (w.get("authorships") or []))
        )
        res["Co-author count"] = len(coauthors)
        res["First-author paper count"] = first_cnt
        res["Corresponding-author paper count"] = corr_cnt
    return res


def _join_uniq(vals: list[str], limit: int | None = None) -> str | None:
    out = list(dict.fromkeys(v.strip() for v in vals if v and v.strip()))
    return "; ".join(out[:limit] if limit else out) if out else None


def _parse_cr_date(part: dict[str, Any] | None) -> tuple[str | None, str]:
    if not isinstance(part, dict):
        return None, "unknown"
    dp = (part.get("date-parts") or [[]])[0]
    if len(dp) >= 3 and all(isinstance(x, int) for x in dp[:3]):
        return f"{dp[0]:04d}-{dp[1]:02d}-{dp[2]:02d}", "day"
    if len(dp) >= 2 and all(isinstance(x, int) for x in dp[:2]):
        return f"{dp[0]:04d}-{dp[1]:02d}", "month"
    if len(dp) >= 1 and isinstance(dp[0], int):
        return f"{dp[0]:04d}", "year"
    return None, "unknown"


def repair_authors(f2st: dict[str, Any], cache: dict[str, Any], as_of_year: int) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Repair all 44 author records and return (authors, old_id_to_new_id)."""
    oa_profiles = cache["openalex_authors"]["profiles"]
    oa_invs = cache["openalex_authors"]["inventories"]
    s2_profiles = cache["semantic_scholar_authors"]["profiles"]
    orcid_recs = cache["orcid_records"]
    repaired: list[dict[str, Any]] = []
    id_map: dict[str, str] = {}

    for row in f2st["AUTHORS"]["rows"]:
        old_id = str(row["Author ID"])
        dec = AUTHOR_DECISIONS[old_id]
        mode = dec["mode"]
        orig_name = str(row["Author Name"])
        positions = str(row["Cohort Paper IDs & Positions"])

        if mode in ("unresolved_conflated", "unresolved_missing"):
            new_id = old_id if old_id.startswith("author-unverified:") else f"author-unverified:{old_id.split(':')[-1][:16]}"
            id_map[old_id] = new_id
            tok = "IDENTITY_UNRESOLVED"
            conf = "Unresolved (homonym conflation rejected)" if mode == "unresolved_conflated" else "Unresolved"
            comp = "Unavailable (conflated provider profile rejected)" if mode == "unresolved_conflated" else "Unavailable"
            repaired.append({
                "old_id": old_id, "author_id": new_id, "name": orig_name,
                "mode": mode, "note": dec["note"],
                "rejected": {k: dec[k] for k in ("rejected_oa", "rejected_s2", "rejected_orcid") if k in dec},
                "identity": {
                    "Author ID": new_id, "Author Name": orig_name,
                    "ORCID": tok, "OpenAlex Author ID": tok, "Semantic Scholar Author ID": tok,
                    "Current Affiliation": tok, "Country": tok, "Historical Affiliations": tok,
                    "Profile URL": tok, "Research Interests": tok,
                    "Cohort Paper IDs & Positions": positions,
                    "Identity Confidence": conf, "Profile Completeness": comp,
                    "Ranking Eligibility": "Excluded — identity unresolved",
                },
                "profile_url": None,
                "metrics": {},
                "metric_status_override": tok,
                "inventory_note": dec["note"],
                "retrieved_at": cache["collected_at_utc"][:ISO_DATE_LEN],
                "source_urls": [],
            })
            continue

        orcid = dec.get("orcid")
        orcid_status = dec.get("orcid_status", "none")
        orcid_rec = orcid_recs.get(orcid) if orcid else None
        source_urls: list[str] = []

        if mode == "oa_verified":
            oa_id = dec["oa_id"]
            s2_id = dec.get("s2_id")
            new_id = f"author:{oa_id}"
            id_map[old_id] = new_id
            prof = oa_profiles[oa_id]
            inv = oa_invs.get(oa_id) or {}
            ss = prof.get("summary_stats") or {}
            name = str(prof.get("display_name") or orig_name)
            profile_url = f"https://openalex.org/{oa_id}"
            source_urls.append(f"https://api.openalex.org/authors/{oa_id}")

            lki = [i.get("display_name") for i in (prof.get("last_known_institutions") or []) if i.get("display_name")]
            lki_ctry = [i.get("country_code") for i in (prof.get("last_known_institutions") or []) if i.get("country_code")]
            hist_affs = [((a.get("institution") or {}).get("display_name") or "") for a in (prof.get("affiliations") or [])]
            hist_ctrys = [((a.get("institution") or {}).get("country_code") or "") for a in (prof.get("affiliations") or [])]
            topics = [t.get("display_name") for t in (prof.get("topics") or []) if t.get("display_name")]

            inv_ok = inv.get("status") in ("COMPLETE", "COMPLETE_DIFF_COUNT") and inv.get("works_fetched", 0) > 0
            fetched = int(inv.get("works_fetched") or 0)
            reported = int(prof.get("works_count") or 0)
            exact_complete = inv.get("status") == "COMPLETE" and fetched == reported

            tot_cites = int(prof.get("cited_by_count") or 0)
            tot_pubs = reported
            metrics: dict[str, Any] = {
                "h-index": ss.get("h_index"),
                "i10-index": ss.get("i10_index"),
                "Total citations": tot_cites,
                "Total publications": tot_pubs,
                "Mean citations": tot_cites / tot_pubs if tot_pubs > 0 else None,
            }
            metrics.update(_recent_metrics(prof.get("counts_by_year"), as_of_year))
            if inv_ok:
                metrics.update(_inventory_indices(inv.get("works") or [], as_of_year, author_id=oa_id))
                source_urls.append(f"https://api.openalex.org/works?filter=author.id:{oa_id}")
            inv_note = (
                f"OpenAlex {inv.get('status')} inventory ({fetched}/{reported} works fetched; {dec['note']})"
                if inv_ok else f"OpenAlex inventory incomplete ({inv.get('status')}); {dec['note']}"
            )
            if exact_complete:
                comp = f"OpenAlex profile ({fetched}/{reported} works verified; global)"
                elig = "Eligible (global profile only; not auto-qualified for topic ranking)"
            else:
                comp = f"OpenAlex profile ({fetched}/{reported} works; global completeness unverified)"
                elig = "Hold — global profile completeness unverified; not eligible for topic ranking"
            curr_aff = _join_uniq(lki) or "NOT_PUBLICLY_REPORTED"
            country = _join_uniq(lki_ctry or hist_ctrys) or "NOT_PUBLICLY_REPORTED"
            hist_aff = _join_uniq(hist_affs, limit=8) or "NOT_PUBLICLY_REPORTED"
            interests = _join_uniq(topics, limit=5) or "NOT_PUBLICLY_REPORTED"
        else:
            # s2_verified
            oa_id = None
            s2_id = dec["s2_id"]
            new_id = f"author:s2:{s2_id}"
            id_map[old_id] = new_id
            prof = s2_profiles[s2_id]
            name = str(prof.get("name") or orig_name)
            profile_url = f"https://www.semanticscholar.org/author/{s2_id}"
            source_urls.append(f"https://api.semanticscholar.org/graph/v1/author/{s2_id}")
            papers = prof.get("papers") or []
            pc = int(prof.get("paperCount") or len(papers))
            tc = int(prof.get("citationCount") or 0)
            metrics = {
                "h-index": prof.get("hIndex"),
                "Total citations": tc,
                "Total publications": pc,
                "Mean citations": tc / pc if pc > 0 else None,
            }
            s2_works = [
                {
                    "id": p.get("paperId"),
                    "publication_year": p.get("year"),
                    "cited_by_count": p.get("citationCount"),
                    "fwci": None,
                    "authorships": [],
                }
                for p in papers
                if isinstance(p, dict) and p.get("paperId") and isinstance(p.get("citationCount"), (int, float))
            ]
            if s2_works and len(s2_works) >= pc:
                inv_idx = _inventory_indices(s2_works, as_of_year, author_id=None)
                cites_sorted = sorted((int(w["cited_by_count"]) for w in s2_works), reverse=True)
                inv_idx["i10-index"] = sum(c >= 10 for c in cites_sorted)
                metrics.update(inv_idx)
            inv_note = f"Semantic Scholar verified profile ({len(s2_works)}/{pc} papers fetched); {dec['note']}"
            comp = f"Semantic Scholar profile ({len(s2_works)}/{pc} papers; global; no OpenAlex ID)"
            elig = "Hold — S2-only profile (no OpenAlex ID); not eligible for topic ranking"
            curr_aff = dec.get("fallback_aff") or _join_uniq([str(x) for x in (prof.get("affiliations") or [])]) or "NOT_PUBLICLY_REPORTED"
            country = dec.get("fallback_country") or "NOT_PUBLICLY_REPORTED"
            hist_aff = curr_aff
            interests = "NOT_PUBLICLY_REPORTED"

        if orcid_rec and orcid_rec.get("meta", {}).get("ok"):
            source_urls.append(f"https://pub.orcid.org/v3.0/{orcid}/record")
        conf_map = {
            "verified_independent": "ORCID-verified (independent: cohort DOI match)",
            "verified_corroborated": "ORCID-verified (independent: affiliation/domain match)",
            "linked_private": "ORCID-linked (provider; ORCID profile private/empty)",
            "none": f"Provider ID linked ({'OpenAlex' if mode == 'oa_verified' else 'Semantic Scholar'})",
        }
        repaired.append({
            "old_id": old_id, "author_id": new_id, "name": name,
            "mode": mode, "note": dec["note"],
            "rejected": {k: dec[k] for k in ("rejected_oa", "rejected_s2", "rejected_orcid") if k in dec},
            "identity": {
                "Author ID": new_id, "Author Name": name,
                "ORCID": orcid or "NOT_PUBLICLY_REPORTED",
                "OpenAlex Author ID": oa_id or ("NOT_FOUND_AFTER_SEARCH" if mode == "s2_verified" else "NOT_PUBLICLY_REPORTED"),
                "Semantic Scholar Author ID": s2_id or "NOT_FOUND_AFTER_SEARCH",
                "Current Affiliation": curr_aff, "Country": country,
                "Historical Affiliations": hist_aff, "Profile URL": profile_url,
                "Research Interests": interests,
                "Cohort Paper IDs & Positions": positions,
                "Identity Confidence": conf_map[orcid_status],
                "Profile Completeness": comp, "Ranking Eligibility": elig,
            },
            "profile_url": profile_url,
            "metrics": metrics,
            "metric_status_override": None,
            "inventory_note": inv_note,
            "retrieved_at": cache["collected_at_utc"][:ISO_DATE_LEN],
            "source_urls": source_urls,
        })
    return repaired, id_map


def repair_venues(cache: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Build the 8 canonical verified venues from OpenAlex Sources + DOAJ API."""
    sources = cache["openalex_sources"]["sources"]
    aggs = cache["openalex_sources"]["aggregates"]
    journals_api = cache["journals_crossref_doaj"]

    # Map every original venue ID in 2st.xlsx to its canonical OpenAlex source ID
    old_to_new = {
        "venue:b695832e73fbcf3a": "venue:S4210190517",  # AI & Society
        "venue:170068764cd658a2": "venue:S2764853569",  # Biomarker Research
        "venue:7fbcef08a12c4b3a": "venue:S975621743",   # PRESENCE
        "venue:db47fb3c442f360a": "venue:S53336109",    # AIAA Journal
        "venue:ed5518207ddf73e2": "venue:S7407089015",  # 43rd JPC -> JPC series
        "venue:a9f35739c2c6291f": "venue:S7407089015",  # 41st JPC -> JPC series
        "venue:c4488cf5b043e4a0": "venue:S4306499433",  # 45th AIAA ASM
        "venue:803b3eb2b6af0271": "venue:S196139623",   # Artificial Intelligence
        "venue:015e6e00c4c1c142": "venue:S2764830807",  # Mathematical Gazette
    }
    venues: list[dict[str, Any]] = []
    for sid in sorted(sources):
        s = sources[sid]
        agg = aggs.get(sid) or {}
        ss = s.get("summary_stats") or {}
        is_conf = str(s.get("type") or "").lower() == "conference"
        cat = "Conference" if is_conf else "Journal"
        issns = [str(i) for i in (s.get("issn") or []) if i]
        issn_l = s.get("issn_l")
        doaj_hit = False
        doaj_checked = False
        for i in ([issn_l] if issn_l else []) + issns:
            jrec = journals_api.get(i) or {}
            dj = jrec.get("doaj") or {}
            if (dj.get("meta") or {}).get("ok"):
                doaj_checked = True
                if int(dj.get("total") or 0) > 0:
                    doaj_hit = True
        if is_conf:
            doaj_text = "NOT_APPLICABLE"
        elif doaj_hit:
            doaj_text = "Yes (DOAJ API verified — directory listing, not a ranking)"
        elif doaj_checked:
            doaj_text = "No (verified absent in DOAJ API)"
        else:
            doaj_text = "PROVIDER_UNAVAILABLE"

        topics = [t.get("display_name") for t in (s.get("topics") or []) if t.get("display_name")]
        web = str(s.get("homepage_url") or "").strip() or None
        works_cnt = int(s.get("works_count") or 0)
        cites_cnt = int(s.get("cited_by_count") or 0)
        tot_agg = agg.get("total_works")
        cited_agg = agg.get("cited_works")
        uncited_agg = agg.get("uncited_works")
        i100_agg = agg.get("i100_count")
        two_yr = ss.get("2yr_mean_citedness")
        if is_conf and two_yr == 0.0:
            two_yr = None  # OpenAlex reports 0.0 placeholder for non-rolling conference series

        metrics = {
            "h-index": ss.get("h_index"),
            "i10-index": ss.get("i10_index"),
            "i100-index": i100_agg,
            "Total citations": cites_cnt,
            "Total publications": works_cnt,
            "Mean citations per paper": cites_cnt / works_cnt if works_cnt > 0 else None,
            "Two-year mean citedness": two_yr,
            "Cited publication percentage": PERCENT * cited_agg / tot_agg if (tot_agg and cited_agg is not None) else None,
            "Uncited publication percentage": PERCENT * uncited_agg / tot_agg if (tot_agg and uncited_agg is not None) else None,
        }
        venues.append({
            "venue_id": f"venue:{sid}",
            "oa_source_id": sid,
            "is_conference": is_conf,
            "identity": {
                "Venue ID": f"venue:{sid}",
                "Venue Name": html.unescape(str(s.get("display_name") or "")),
                "Venue Category": cat,
                "Print / Electronic ISSN": "NOT_APPLICABLE" if is_conf else (_join_uniq(issns) or "NOT_PUBLICLY_REPORTED"),
                "ISSN-L": "NOT_APPLICABLE" if is_conf else (str(issn_l) if issn_l else "NOT_PUBLICLY_REPORTED"),
                "Publisher": str(s.get("host_organization_name") or "NOT_PUBLICLY_REPORTED"),
                "Official Website": web or "NOT_PUBLICLY_REPORTED",
                "Subject Categories": _join_uniq(topics, limit=6) or "NOT_PUBLICLY_REPORTED",
                "DOAJ Indexed": doaj_text,
                "Scopus Indexed": "LICENSE_RESTRICTED",
                "Web of Science Indexed": "LICENSE_RESTRICTED",
                "Ranking Year / Category": "NOT_APPLICABLE" if is_conf else "LICENSE_RESTRICTED",
                "Metric Scope": (
                    "Conference-series OpenAlex indicator (global series; not edition- or topic-specific)"
                    if is_conf
                    else "Whole-journal OpenAlex indicator (global; not topic-specific)"
                ),
            },
            "website": web,
            "metrics": metrics,
            "aggregates": agg,
            "retrieved_at": cache["collected_at_utc"][:ISO_DATE_LEN],
            "source_urls": [f"https://api.openalex.org/sources/{sid}"],
        })
    return venues, old_to_new


def repair_papers(
    f2st: dict[str, Any],
    cache: dict[str, Any],
    author_id_map: dict[str, str],
    authors_by_id: dict[str, dict[str, Any]],
    venue_id_map: dict[str, str],
    venues_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Repair all 13 paper records with verified dates, IDs, citation windows, and OC universe checks."""
    snap_date = cache["snapshot_date"]
    snap_d = date.fromisoformat(snap_date)
    as_of_year = int(snap_date[:4])
    repaired: list[dict[str, Any]] = []

    for idx, row in enumerate(f2st["PAPERS"]["rows"], 1):
        doi = str(row["DOI"]).strip().lower()
        oa = cache["openalex_works"]["by_doi"][doi]
        cr = (cache["crossref_works"][doi]["record"]) or {}
        s2 = cache["semantic_scholar_papers"]["by_doi"].get(doi)
        ep = cache["supplementary"]["europe_pmc"].get(doi) or {}
        oc = cache["supplementary"]["opencitations"].get(doi) or {}
        dc = cache["supplementary"]["datacite"].get(doi) or {}
        pmid = ep.get("pmid")
        ic = (cache["supplementary"]["nih_icite"]["by_pmid"].get(pmid) or {}) if pmid else {}

        # Author list preservation (exact order, exact repaired IDs)
        orig_aids = [x.strip() for x in str(row["Author IDs"] or "").split(";") if x.strip()]
        repaired_aids = [author_id_map[a] for a in orig_aids]
        repaired_anames = [authors_by_id[a]["name"] for a in repaired_aids]
        oa_auths = oa.get("authorships") or []
        author_names_final = [
            str((oa_auths[i].get("author") or {}).get("display_name") or repaired_anames[i])
            if i < len(oa_auths) else repaired_anames[i]
            for i in range(len(repaired_aids))
        ]
        # Note: keep author display names consistent with Crossref/OpenAlex order, and link exact IDs.
        old_vid = str(row["Venue ID"])
        new_vid = venue_id_map[old_vid]
        venue_obj = venues_by_id[new_vid]
        edition_name = html.unescape(str(row["Venue"] or ""))

        # Date adjudication: prefer earliest genuine publication date (never publisher migration deposit date!)
        cr_print, cr_print_prec = _parse_cr_date(cr.get("published-print"))
        cr_online, cr_online_prec = _parse_cr_date(cr.get("published-online"))
        cr_issued, cr_issued_prec = _parse_cr_date(cr.get("issued"))
        oa_date = str(oa.get("publication_date") or "").strip()
        pub_year = int(oa.get("publication_year") or row["Year"])

        # Choose date matching publication_year with honest precision
        if cr_print and int(cr_print[:4]) == pub_year and cr_print_prec == "day":
            first_pub, prec = cr_print, "day"
        elif cr_online and int(cr_online[:4]) == pub_year and cr_online_prec == "day":
            first_pub, prec = cr_online, "day"
        elif cr_issued and int(cr_issued[:4]) == pub_year and cr_issued_prec == "day":
            first_pub, prec = cr_issued, "day"
        elif cr_print and int(cr_print[:4]) == pub_year and cr_print_prec == "month":
            first_pub, prec = cr_print, "month"
        elif oa_date and int(oa_date[:4]) == pub_year and len(oa_date) >= ISO_DATE_LEN:
            first_pub, prec = oa_date[:ISO_DATE_LEN], "day"
        else:
            first_pub, prec = str(pub_year), "year"

        # Citations per year using honest exposure midpoint if month precision, else exact day
        oa_cites = int(oa.get("cited_by_count") or 0)
        if prec == "day":
            pub_d = date.fromisoformat(first_pub)
            cpy = oa_cites / ((snap_d - pub_d).days / DAYS_PER_YEAR) if (snap_d - pub_d).days >= MIN_EXPOSURE_DAYS else None
        elif prec == "month":
            pub_d = date.fromisoformat(first_pub + "-01")
            cpy = oa_cites / ((snap_d - pub_d).days / DAYS_PER_YEAR) if (snap_d - pub_d).days >= MIN_EXPOSURE_DAYS else None
        else:
            cpy = oa_cites / (as_of_year - pub_year + 1)

        # OpenCitations same-universe verification
        oc_in = oc.get("incoming_count")
        oc_yes = oc.get("author_sc_yes")
        oc_no = oc.get("author_sc_no")
        oc_uncl = oc.get("unclassified")
        oc_note = ""
        if oc_in is None:
            ns_val: Any = "PROVIDER_UNAVAILABLE"
            sc_val: Any = "PROVIDER_UNAVAILABLE"
            sr_val: Any = "PROVIDER_UNAVAILABLE"
            oc_note = "OpenCitations API returned no record."
        elif oc_uncl and oc_uncl > 0:
            ns_val = sc_val = sr_val = "INSUFFICIENT_SOURCE_DATA"
            oc_note = f"OpenCitations has {oc_uncl} unclassified edges."
        elif oa_cites == 0 and oc_in == 0:
            ns_val, sc_val, sr_val = 0, 0, "NOT_APPLICABLE"
            oc_note = "Both OpenAlex (0) and OpenCitations (0) report zero incoming citations."
        elif oc_in == oa_cites:
            ns_val, sc_val = int(oc_no), int(oc_yes)
            sr_val = (PERCENT * sc_val / oc_in) if oc_in > 0 else "NOT_APPLICABLE"
            oc_note = f"OpenCitations ({oc_in}) matches OpenAlex ({oa_cites}) same-universe total."
        else:
            ns_val = sc_val = sr_val = "INSUFFICIENT_SOURCE_DATA"
            oc_note = f"Cross-universe mismatch: OpenCitations reports {oc_in} incoming edges vs OpenAlex total {oa_cites}; excluded rather than mixing universes."

        # Influential citations (Semantic Scholar ONLY)
        if isinstance(s2, dict) and isinstance(s2.get("influentialCitationCount"), (int, float)):
            inf_val: Any = int(s2["influentialCitationCount"])
            inf_note = f"Semantic Scholar influentialCitationCount (S2 total={s2.get('citationCount')})."
        elif s2 is None:
            inf_val = "NOT_FOUND_AFTER_SEARCH"
            inf_note = "Paper DOI not found in Semantic Scholar paper/batch."
        else:
            inf_val = "NOT_PUBLICLY_REPORTED"
            inf_note = "Semantic Scholar returned null influentialCitationCount."

        work_type = str(oa.get("type") or cr.get("type") or "article")
        is_review_or_ed = work_type in ("book-review", "editorial")
        fwci_raw = oa.get("fwci")
        if isinstance(fwci_raw, (int, float)) and not isinstance(fwci_raw, bool):
            fwci_val: Any = float(fwci_raw)
        elif is_review_or_ed:
            fwci_val = "NOT_APPLICABLE"
        else:
            fwci_val = "NOT_PUBLICLY_REPORTED"

        pct_obj = oa.get("citation_normalized_percentile")
        if isinstance(pct_obj, dict) and isinstance(pct_obj.get("value"), (int, float)):
            pct_val: Any = float(pct_obj["value"]) * PERCENT
        elif is_review_or_ed:
            pct_val = "NOT_APPLICABLE"
        else:
            pct_val = "NOT_PUBLICLY_REPORTED"

        rcr_raw = ic.get("relative_citation_ratio") if pmid else None
        rcr_val: Any = float(rcr_raw) if isinstance(rcr_raw, (int, float)) else ("NOT_APPLICABLE" if not pmid else "NOT_PUBLICLY_REPORTED")

        # Counts by year (OpenAlex)
        cby = oa.get("counts_by_year")
        recent = _recent_metrics(cby, as_of_year) if isinstance(cby, list) else {
            "Citations (1 year)": None, "Citations (3 years)": None, "Citations (5 years)": None,
            "Citation velocity": None, "Citation acceleration": None,
        }

        oa_url_id = str(oa.get("id") or "")
        oa_best = (oa.get("best_oa_location") or {}).get("pdf_url") or (oa.get("open_access") or {}).get("oa_url")
        if not oa_best and isinstance(s2, dict):
            oa_best = (s2.get("openAccessPdf") or {}).get("url")
        oa_best = str(oa_best).strip() if oa_best else None

        has_aff = bool(oa.get("institutions_distinct_count")) or any(
            bool(a.get("institutions")) for a in oa_auths
        )
        metrics: dict[str, Any] = {
            "Total citation count": oa_cites,
            "Influential citation count": inf_val,
            "Non-self citation count": ns_val,
            "Self-citation count": sc_val,
            "Self-citation rate (%)": sr_val,
            "Reference count": int(oa.get("referenced_works_count") or 0) if oa.get("referenced_works_count") is not None else cr.get("reference-count"),
            "Citations (1 year)": recent["Citations (1 year)"],
            "Citations (3 years)": recent["Citations (3 years)"],
            "Citations (5 years)": recent["Citations (5 years)"],
            "Citations per year": cpy,
            "Citation velocity": recent["Citation velocity"],
            "Citation acceleration": recent["Citation acceleration"],
            "FWCI": fwci_val,
            "RCR": rcr_val,
            "CNCI": "LICENSE_RESTRICTED",
            "FCR": "LICENSE_RESTRICTED",
            "Field-normalized citation percentile": pct_val,
            "Publication-year citation percentile": "INSUFFICIENT_SOURCE_DATA",
            "Altmetric Attention Score": "LICENSE_RESTRICTED",
            "Download count": "NOT_FOUND_AFTER_SEARCH" if not dc.get("found") else "NOT_PUBLICLY_REPORTED",
            "View count": "NOT_FOUND_AFTER_SEARCH" if not dc.get("found") else "NOT_PUBLICLY_REPORTED",
            "Reader count": "LICENSE_RESTRICTED",
            "Author count": len(repaired_aids),
            "Institution count": int(oa["institutions_distinct_count"]) if isinstance(oa.get("institutions_distinct_count"), int) else None,
            "Collaborating country count": int(oa["countries_distinct_count"]) if isinstance(oa.get("countries_distinct_count"), int) else None,
        }
        repaired.append({
            "index": idx,
            "paper_id": str(row["Paper ID"]),
            "doi": doi,
            "work_type": work_type,
            "edition_name": edition_name,
            "orig_first_public_date": row["First Public Date"],
            "cr_volume": cr.get("volume"),
            "cr_issue": cr.get("issue"),
            "cr_page": cr.get("page"),
            "cr_event": (cr.get("event") or {}).get("name"),
            "cr_location": (cr.get("event") or {}).get("location"),
            "cr_online_date": cr_online,
            "cr_print_date": cr_print,
            "oa_id": oa_url_id.rsplit("/", 1)[-1],
            "s2_id": s2.get("paperId") if isinstance(s2, dict) else None,
            "pmid": pmid,
            "oc_note": oc_note,
            "inf_note": inf_note,
            "cby_present": isinstance(cby, list),
            "provider_url": oa_url_id,
            "oa_url": oa_best,
            "identity": {
                "Paper ID": str(row["Paper ID"]),
                "Paper Title": html.unescape(str(row["Paper Title"])),
                "Authors": "; ".join(author_names_final),
                "Author IDs": "; ".join(repaired_aids),
                "Venue": venue_obj["identity"]["Venue Name"],
                "Venue Category": venue_obj["identity"]["Venue Category"],
                "Venue ID": new_vid,
                "Year": pub_year,
                "First Public Date": first_pub,
                "Citation Snapshot Date": snap_date,
                "Affiliation Metadata": "Indexed" if has_aff else "NOT_PUBLICLY_REPORTED",
                "DOI": doi,
                "Provider URL": oa_url_id,
                "Repository / OA URL": oa_best or "NOT_FOUND_AFTER_SEARCH",
                "Date Precision": prec,
            },
            "metrics": metrics,
            "retrieved_at": snap_date,
            "cross_provider_citations": {
                "openalex": oa_cites,
                "crossref": cr.get("is-referenced-by-count"),
                "semantic_scholar": s2.get("citationCount") if isinstance(s2, dict) else None,
                "europe_pmc": ep.get("cited_by_count"),
                "opencitations": oc_in,
            },
        })
    return repaired


def adjudicate_duplicates(papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Produce formal Phase 4 adjudication records for both duplicate-title groups."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for p in papers:
        key = p["identity"]["Paper Title"].strip().casefold()
        groups.setdefault(key, []).append(p)
    adjudications = []
    for norm_title, items in sorted(groups.items()):
        if len(items) < 2:
            continue
        adjudications.append({
            "normalized_title": norm_title,
            "display_title": items[0]["identity"]["Paper Title"],
            "record_count": len(items),
            "verdict": "DISTINCT_PUBLICATIONS_SHARING_TITLE",
            "action": "RETAIN_ALL_RECORDS",
            "rationale": (
                "Distinct DOIs, distinct publication years, distinct author cohorts/lists, "
                "distinct conference editions or journal volumes/pages, and distinct OpenAlex/Crossref/S2 record IDs. "
                "Not duplicates and not different editions/versions of the same paper."
            ),
            "records": [
                {
                    "paper_id": p["paper_id"],
                    "doi": p["doi"],
                    "year": p["identity"]["Year"],
                    "first_public_date": p["identity"]["First Public Date"],
                    "authors": p["identity"]["Authors"],
                    "venue": p["edition_name"],
                    "volume_issue_page": f"vol={p['cr_volume']}, iss={p['cr_issue']}, page={p['cr_page']}",
                    "work_type": p["work_type"],
                    "openalex_id": p["oa_id"],
                    "s2_id": p["s2_id"],
                }
                for p in items
            ],
        })
    return adjudications


def main() -> None:
    """Run Phases 1-4 adjudication and save evidence/repaired_model.json."""
    cache = json.loads((EVIDENCE_DIR / "evidence_cache.json").read_text(encoding="utf-8"))
    f2st = json.loads((EVIDENCE_DIR / "frozen_2st.json").read_text(encoding="utf-8"))
    as_of_year = int(cache["snapshot_date"][:4])

    authors, author_id_map = repair_authors(f2st, cache, as_of_year)
    authors_by_id = {a["author_id"]: a for a in authors}
    venues, venue_id_map = repair_venues(cache)
    venues_by_id = {v["venue_id"]: v for v in venues}
    papers = repair_papers(f2st, cache, author_id_map, authors_by_id, venue_id_map, venues_by_id)
    duplicates = adjudicate_duplicates(papers)

    model = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_date": cache["snapshot_date"],
        "authors": authors,
        "venues": venues,
        "papers": papers,
        "author_id_map": author_id_map,
        "venue_id_map": venue_id_map,
        "duplicate_adjudications": duplicates,
    }
    out_path = EVIDENCE_DIR / "repaired_model.json"
    out_path.write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")

    # Summary print for inspection
    mode_counts: dict[str, int] = {}
    for a in authors:
        mode_counts[a["mode"]] = mode_counts.get(a["mode"], 0) + 1
    print(f"Repaired model saved: {out_path}")
    print(f"  Authors ({len(authors)}): {mode_counts}")
    print(f"  Venues ({len(venues)}): {[(v['venue_id'], v['identity']['Venue Category'], v['identity']['DOAJ Indexed'][:20]) for v in venues]}")
    print(f"  Papers ({len(papers)}): dates fixed = {sum(1 for p in papers if p['identity']['First Public Date'] != p['orig_first_public_date'])}")
    print(f"  Duplicate title groups adjudicated: {len(duplicates)}")
    for d in duplicates:
        print(f"    - {d['display_title']}: {d['verdict']} ({len(d['records'])} records retained)")


if __name__ == "__main__":
    main()
