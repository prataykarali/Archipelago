"""Step 2: Collect live source-backed evidence for all 13 papers, 9 venues, and 44 authors.

Queries polite unauthenticated public academic APIs (OpenAlex, Crossref,
Semantic Scholar, ORCID Public API v3.0, DOAJ, Europe PMC, NIH iCite,
OpenCitations, DataCite) and writes reproducible snapshots with exact URLs,
HTTP status codes, and UTC retrieval timestamps to evidence/evidence_cache.json.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT_DIR / "evidence"
USER_AGENT = "ArchipelagoSecondTestAudit/1.0 (mailto:audit@archipelago.local)"
MAILTO = "audit@archipelago.local"
DEFAULT_TIMEOUT = 25
MAX_RETRIES = 3
OA_INVENTORY_LIMIT = 600
OA_PER_PAGE = 200
S2_AUTHOR_CHUNK = 12
SLEEP_SHORT = 0.25
SLEEP_S2 = 1.1


def utc_now() -> str:
    """Return current UTC ISO timestamp."""
    return datetime.now(timezone.utc).isoformat()


def http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    accept: str = "application/json",
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Execute a polite HTTP JSON request with retry/backoff."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if data is not None:
        headers["Content-Type"] = "application/json"
    last_error = ""
    for attempt in range(1, MAX_RETRIES + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        ts = utc_now()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return {
                    "ok": True,
                    "status": resp.status,
                    "url": url,
                    "retrieved_at": ts,
                    "http_date": resp.headers.get("Date"),
                    "data": json.loads(raw) if raw.strip() else None,
                }
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code}: {exc.reason}"
            if exc.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                wait = 2.0 * attempt if exc.code != 429 else 4.0 * attempt
                time.sleep(wait)
                continue
            return {
                "ok": False,
                "status": exc.code,
                "url": url,
                "retrieved_at": ts,
                "error": last_error,
                "data": None,
            }
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < MAX_RETRIES:
                time.sleep(1.5 * attempt)
                continue
            return {
                "ok": False,
                "status": 0,
                "url": url,
                "retrieved_at": ts,
                "error": last_error,
                "data": None,
            }
    return {"ok": False, "status": 0, "url": url, "retrieved_at": utc_now(), "error": last_error, "data": None}


def fetch_oa_works(dois: list[str]) -> dict[str, Any]:
    oa_filter = "|".join(f"https://doi.org/{d}" for d in dois)
    url = (
        f"https://api.openalex.org/works?filter=doi:{urllib.parse.quote(oa_filter, safe='|:/')}"
        f"&per-page=50&mailto={MAILTO}"
    )
    resp = http_json(url)
    by_doi: dict[str, Any] = {}
    if resp["ok"] and isinstance(resp["data"], dict):
        for w in resp["data"].get("results") or []:
            doi = str(w.get("doi") or "").replace("https://doi.org/", "").strip().lower()
            if doi:
                by_doi[doi] = w
    return {"meta": {k: v for k, v in resp.items() if k != "data"}, "by_doi": by_doi}


def fetch_crossref_works(dois: list[str]) -> dict[str, Any]:
    by_doi: dict[str, Any] = {}
    for doi in dois:
        url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}?mailto={MAILTO}"
        resp = http_json(url)
        msg = resp["data"].get("message") if resp["ok"] and isinstance(resp["data"], dict) else None
        by_doi[doi.lower()] = {"meta": {k: v for k, v in resp.items() if k != "data"}, "record": msg}
        time.sleep(SLEEP_SHORT)
    return by_doi


def fetch_s2_papers(dois: list[str]) -> dict[str, Any]:
    fields = (
        "paperId,externalIds,title,year,publicationDate,venue,publicationVenue,"
        "citationCount,influentialCitationCount,referenceCount,openAccessPdf,"
        "authors.authorId,authors.name"
    )
    url = f"https://api.semanticscholar.org/graph/v1/paper/batch?fields={fields}"
    resp = http_json(url, method="POST", payload={"ids": [f"DOI:{d}" for d in dois]})
    by_doi: dict[str, Any] = {}
    if resp["ok"] and isinstance(resp["data"], list):
        for doi, rec in zip(dois, resp["data"]):
            by_doi[doi.lower()] = rec
    return {"meta": {k: v for k, v in resp.items() if k != "data"}, "by_doi": by_doi}


def fetch_oa_authors_and_inventories(oa_ids: list[str]) -> dict[str, Any]:
    if not oa_ids:
        return {"profiles": {}, "inventories": {}}
    oa_filter = "|".join(oa_ids)
    url = (
        f"https://api.openalex.org/authors?filter=ids.openalex:{urllib.parse.quote(oa_filter, safe='|')}"
        f"&per-page=50&mailto={MAILTO}"
    )
    resp = http_json(url)
    profiles: dict[str, Any] = {}
    if resp["ok"] and isinstance(resp["data"], dict):
        for a in resp["data"].get("results") or []:
            aid = str(a.get("id") or "").rsplit("/", 1)[-1]
            if aid:
                profiles[aid] = a

    inventories: dict[str, Any] = {}
    for aid in sorted(profiles):
        prof = profiles[aid]
        wcount = int(prof.get("works_count") or 0)
        if wcount > OA_INVENTORY_LIMIT:
            inventories[aid] = {
                "status": "SKIPPED_OVER_LIMIT",
                "works_count_reported": wcount,
                "works": [],
                "retrieved_at": utc_now(),
            }
            continue
        cursor = "*"
        works: list[dict[str, Any]] = []
        ok = True
        err = ""
        ts = utc_now()
        while cursor:
            wurl = (
                f"https://api.openalex.org/works?filter=author.id:{aid}"
                f"&select=id,doi,title,publication_year,cited_by_count,fwci,primary_location,authorships"
                f"&per-page={OA_PER_PAGE}&cursor={urllib.parse.quote(cursor, safe='*')}&mailto={MAILTO}"
            )
            wresp = http_json(wurl)
            if not wresp["ok"] or not isinstance(wresp["data"], dict):
                ok = False
                err = wresp.get("error") or f"HTTP {wresp.get('status')}"
                break
            batch = wresp["data"].get("results") or []
            for w in batch:
                loc = w.get("primary_location") or {}
                src = loc.get("source") or {}
                compact_auths = []
                for au in w.get("authorships") or []:
                    aa = au.get("author") or {}
                    compact_auths.append(
                        {
                            "id": str(aa.get("id") or "").rsplit("/", 1)[-1],
                            "is_corresponding": bool(au.get("is_corresponding")),
                        }
                    )
                works.append(
                    {
                        "id": str(w.get("id") or "").rsplit("/", 1)[-1],
                        "doi": str(w.get("doi") or "").replace("https://doi.org/", "").lower() or None,
                        "title": w.get("title"),
                        "publication_year": w.get("publication_year"),
                        "cited_by_count": w.get("cited_by_count"),
                        "fwci": w.get("fwci"),
                        "venue": src.get("display_name"),
                        "authorships": compact_auths,
                    }
                )
            cursor = (wresp["data"].get("meta") or {}).get("next_cursor")
            if not batch:
                break
            time.sleep(SLEEP_SHORT)
        inventories[aid] = {
            "status": "COMPLETE" if ok and len(works) == wcount else ("COMPLETE_DIFF_COUNT" if ok else "ERROR"),
            "works_count_reported": wcount,
            "works_fetched": len(works),
            "error": err or None,
            "retrieved_at": ts,
            "works": works,
        }
    return {"meta": {k: v for k, v in resp.items() if k != "data"}, "profiles": profiles, "inventories": inventories}


def fetch_s2_authors(s2_ids: list[str]) -> dict[str, Any]:
    fields = (
        "authorId,name,affiliations,paperCount,citationCount,hIndex,url,"
        "papers.paperId,papers.title,papers.year,papers.venue,papers.citationCount,papers.externalIds"
    )
    url = f"https://api.semanticscholar.org/graph/v1/author/batch?fields={fields}"
    profiles: dict[str, Any] = {}
    metas: list[dict[str, Any]] = []
    sorted_ids = sorted(set(s2_ids))
    for i in range(0, len(sorted_ids), S2_AUTHOR_CHUNK):
        chunk = sorted_ids[i : i + S2_AUTHOR_CHUNK]
        resp = http_json(url, method="POST", payload={"ids": chunk}, timeout=35)
        metas.append({k: v for k, v in resp.items() if k != "data"})
        if resp["ok"] and isinstance(resp["data"], list):
            for rec in resp["data"]:
                if isinstance(rec, dict) and rec.get("authorId"):
                    profiles[str(rec["authorId"])] = rec
        time.sleep(SLEEP_S2)
    return {"metas": metas, "profiles": profiles}


def fetch_orcid_records(orcids: list[str]) -> dict[str, Any]:
    records: dict[str, Any] = {}
    for orcid in sorted(set(orcids)):
        url = f"https://pub.orcid.org/v3.0/{orcid}/record"
        resp = http_json(url, accept="application/json")
        summary: dict[str, Any] = {"meta": {k: v for k, v in resp.items() if k != "data"}}
        if resp["ok"] and isinstance(resp["data"], dict):
            person = resp["data"].get("person") or {}
            name_obj = person.get("name") or {}
            given = ((name_obj.get("given-names") or {}).get("value") or "").strip()
            family = ((name_obj.get("family-name") or {}).get("value") or "").strip()
            credit = ((name_obj.get("credit-name") or {}).get("value") or "").strip()
            acts = resp["data"].get("activities-summary") or {}
            emps = []
            for grp in (acts.get("employments") or {}).get("affiliation-group") or []:
                for s in grp.get("summaries") or []:
                    es = s.get("employment-summary") or {}
                    org = es.get("organization") or {}
                    addr = org.get("address") or {}
                    emps.append(
                        {
                            "org": org.get("name"),
                            "country": addr.get("country"),
                            "role": es.get("role-title"),
                        }
                    )
            works = []
            for grp in (acts.get("works") or {}).get("group") or []:
                ext_dois = []
                for e in (grp.get("external-ids") or {}).get("external-id") or []:
                    if str(e.get("external-id-type") or "").lower() == "doi":
                        ext_dois.append(str(e.get("external-id-value") or "").lower())
                ws = (grp.get("work-summary") or [{}])[0]
                title = (((ws.get("title") or {}).get("title") or {}).get("value") or "")
                pub_yr = ((ws.get("publication-date") or {}).get("year") or {}).get("value")
                works.append({"title": title, "year": pub_yr, "dois": ext_dois})
            summary["name"] = {"given": given, "family": family, "credit": credit}
            summary["employments"] = emps
            summary["works_count"] = len(works)
            summary["works"] = works[:100]
            summary["all_dois"] = sorted({d for w in works for d in w["dois"] if d})
        records[orcid] = summary
        time.sleep(SLEEP_SHORT)
    return records


def fetch_oa_sources_and_aggregates(source_ids: list[str]) -> dict[str, Any]:
    sids = sorted(set(source_ids))
    oa_filter = "|".join(sids)
    url = (
        f"https://api.openalex.org/sources?filter=ids.openalex:{urllib.parse.quote(oa_filter, safe='|')}"
        f"&per-page=50&mailto={MAILTO}"
    )
    resp = http_json(url)
    sources: dict[str, Any] = {}
    if resp["ok"] and isinstance(resp["data"], dict):
        for s in resp["data"].get("results") or []:
            sid = str(s.get("id") or "").rsplit("/", 1)[-1]
            if sid:
                sources[sid] = s

    aggregates: dict[str, Any] = {}
    for sid in sids:
        q_tot = http_json(f"https://api.openalex.org/works?filter=primary_location.source.id:{sid}&per-page=1&mailto={MAILTO}")
        q_cit = http_json(f"https://api.openalex.org/works?filter=primary_location.source.id:{sid},cited_by_count:>0&per-page=1&mailto={MAILTO}")
        q_unc = http_json(f"https://api.openalex.org/works?filter=primary_location.source.id:{sid},cited_by_count:0&per-page=1&mailto={MAILTO}")
        q_100 = http_json(f"https://api.openalex.org/works?filter=primary_location.source.id:{sid},cited_by_count:>99&per-page=1&mailto={MAILTO}")
        def mcount(r: dict[str, Any]) -> int | None:
            return int((r.get("data") or {}).get("meta", {}).get("count")) if r["ok"] else None
        aggregates[sid] = {
            "total_works": mcount(q_tot),
            "cited_works": mcount(q_cit),
            "uncited_works": mcount(q_unc),
            "i100_count": mcount(q_100),
            "retrieved_at": q_tot["retrieved_at"],
            "urls": {
                "total": q_tot["url"],
                "cited": q_cit["url"],
                "uncited": q_unc["url"],
                "i100": q_100["url"],
            },
        }
        time.sleep(SLEEP_SHORT)
    return {"meta": {k: v for k, v in resp.items() if k != "data"}, "sources": sources, "aggregates": aggregates}


def fetch_doaj_and_crossref_journals(issns: list[str]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for issn in sorted(set(issns)):
        cr = http_json(f"https://api.crossref.org/journals/{urllib.parse.quote(issn, safe='')}?mailto={MAILTO}")
        dj = http_json(f"https://doaj.org/api/search/journals/issn:{urllib.parse.quote(issn, safe='')}")
        dj_hits = (dj.get("data") or {}).get("results") or [] if dj["ok"] and isinstance(dj.get("data"), dict) else []
        results[issn] = {
            "crossref": {"meta": {k: v for k, v in cr.items() if k != "data"}, "record": (cr.get("data") or {}).get("message") if cr["ok"] else None},
            "doaj": {
                "meta": {k: v for k, v in dj.items() if k != "data"},
                "total": (dj.get("data") or {}).get("total") if dj["ok"] and isinstance(dj.get("data"), dict) else None,
                "hit_titles": [((h.get("bibjson") or {}).get("title")) for h in dj_hits[:3]],
            },
        }
        time.sleep(SLEEP_SHORT)
    return results


def fetch_epmc_icite_oc_datacite(dois: list[str]) -> dict[str, Any]:
    epmc: dict[str, Any] = {}
    pmids: list[str] = []
    for doi in dois:
        q = urllib.parse.quote(f'DOI:"{doi}"', safe="")
        r = http_json(f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={q}&format=json")
        hit = (((r.get("data") or {}).get("resultList") or {}).get("result") or [None])[0] if r["ok"] else None
        pmid = str(hit.get("pmid") or "").strip() if isinstance(hit, dict) else ""
        if pmid:
            pmids.append(pmid)
        epmc[doi.lower()] = {
            "meta": {k: v for k, v in r.items() if k != "data"},
            "pmid": pmid or None,
            "pmcid": hit.get("pmcid") if isinstance(hit, dict) else None,
            "cited_by_count": hit.get("citedByCount") if isinstance(hit, dict) else None,
        }
        time.sleep(SLEEP_SHORT)

    icite: dict[str, Any] = {}
    if pmids:
        r = http_json(f"https://icite.od.nih.gov/api/pubs?pmids={','.join(sorted(set(pmids)))}")
        if r["ok"] and isinstance(r.get("data"), dict):
            for row in r["data"].get("data") or []:
                icite[str(row.get("pmid"))] = row
        icite_meta = {k: v for k, v in r.items() if k != "data"}
    else:
        icite_meta = {"ok": False, "status": 0, "error": "no_pmids"}

    opencitations: dict[str, Any] = {}
    for doi in dois:
        url = f"https://api.opencitations.net/index/v2/citations/doi:{urllib.parse.quote(doi, safe='')}"
        r = http_json(url, timeout=30)
        if r["ok"] and isinstance(r.get("data"), list):
            edges = r["data"]
            sc_yes = sum(1 for e in edges if str(e.get("author_sc") or "").lower() == "yes")
            sc_no = sum(1 for e in edges if str(e.get("author_sc") or "").lower() == "no")
            opencitations[doi.lower()] = {
                "meta": {k: v for k, v in r.items() if k != "data"},
                "incoming_count": len(edges),
                "author_sc_yes": sc_yes,
                "author_sc_no": sc_no,
                "unclassified": len(edges) - sc_yes - sc_no,
            }
        else:
            opencitations[doi.lower()] = {"meta": {k: v for k, v in r.items() if k != "data"}, "incoming_count": None}
        time.sleep(SLEEP_SHORT)

    datacite: dict[str, Any] = {}
    for doi in dois:
        r = http_json(f"https://api.datacite.org/dois/{urllib.parse.quote(doi, safe='')}")
        datacite[doi.lower()] = {
            "meta": {k: v for k, v in r.items() if k != "data"},
            "found": bool(r["ok"]),
        }
        time.sleep(0.15)
    return {"europe_pmc": epmc, "nih_icite": {"meta": icite_meta, "by_pmid": icite}, "opencitations": opencitations, "datacite": datacite}


def main() -> None:
    """Run all public API evidence collections and write evidence_cache.json."""
    frozen_2st = json.loads((EVIDENCE_DIR / "frozen_2st.json").read_text(encoding="utf-8"))
    dois = [str(r["DOI"]).strip() for r in frozen_2st["PAPERS"]["rows"]]
    s2_ids_from_2st = [
        str(r["Semantic Scholar Author ID"]).strip()
        for r in frozen_2st["AUTHORS"]["rows"]
        if str(r["Semantic Scholar Author ID"] or "").strip().isdigit()
    ]
    orcids_from_2st = [
        str(r["ORCID"]).strip()
        for r in frozen_2st["AUTHORS"]["rows"]
        if len(str(r["ORCID"] or "").strip()) == 19 and str(r["ORCID"]).strip()[4] == "-"
    ]

    print(f"[1/7] Fetching OpenAlex works ({len(dois)} DOIs)...")
    oa_works = fetch_oa_works(dois)
    print(f"      -> {len(oa_works['by_doi'])}/{len(dois)} returned")

    oa_author_ids: set[str] = set()
    oa_source_ids: set[str] = set()
    orcids: set[str] = set(orcids_from_2st)
    for w in oa_works["by_doi"].values():
        src = (w.get("primary_location") or {}).get("source") or {}
        if src.get("id"):
            oa_source_ids.add(str(src["id"]).rsplit("/", 1)[-1])
        for au in w.get("authorships") or []:
            a = au.get("author") or {}
            if a.get("id"):
                oa_author_ids.add(str(a["id"]).rsplit("/", 1)[-1])
            if a.get("orcid"):
                orcids.add(str(a["orcid"]).rsplit("/", 1)[-1].upper())

    print(f"[2/7] Fetching Crossref works ({len(dois)} DOIs)...")
    cr_works = fetch_crossref_works(dois)
    issns: set[str] = set()
    for rec_wrap in cr_works.values():
        rec = rec_wrap.get("record") or {}
        for issn in rec.get("ISSN") or []:
            issns.add(str(issn).strip())
        for au in rec.get("author") or []:
            if au.get("ORCID"):
                orcids.add(str(au["ORCID"]).rsplit("/", 1)[-1].upper())

    print(f"[3/7] Fetching Semantic Scholar papers ({len(dois)} DOIs)...")
    s2_papers = fetch_s2_papers(dois)
    s2_ids: set[str] = set(s2_ids_from_2st)
    for rec in s2_papers["by_doi"].values():
        if isinstance(rec, dict):
            for au in rec.get("authors") or []:
                if au.get("authorId"):
                    s2_ids.add(str(au["authorId"]))

    print(f"[4/7] Fetching OpenAlex authors + complete inventories ({len(oa_author_ids)} IDs)...")
    oa_authors = fetch_oa_authors_and_inventories(sorted(oa_author_ids))
    print(f"      -> {len(oa_authors['profiles'])} profiles fetched")
    for aid, inv in oa_authors["inventories"].items():
        print(f"         {aid}: {inv['status']} ({inv.get('works_fetched', 0)}/{inv['works_count_reported']})")

    print(f"[5/7] Fetching Semantic Scholar author batch ({len(s2_ids)} IDs)...")
    s2_authors = fetch_s2_authors(sorted(s2_ids))
    print(f"      -> {len(s2_authors['profiles'])} profiles fetched")

    print(f"[6/7] Fetching ORCID v3.0 records ({len(orcids)} ORCIDs)...")
    orcid_recs = fetch_orcid_records(sorted(orcids))
    print(f"      -> {sum(1 for r in orcid_recs.values() if r['meta']['ok'])}/{len(orcids)} HTTP 200")

    print(f"[7/7] Fetching OpenAlex sources ({len(oa_source_ids)}), DOAJ/Crossref journals ({len(issns)}), Europe PMC/iCite/OpenCitations/DataCite...")
    oa_sources = fetch_oa_sources_and_aggregates(sorted(oa_source_ids))
    for s in oa_sources["sources"].values():
        for issn in s.get("issn") or []:
            issns.add(str(issn).strip())
        if s.get("issn_l"):
            issns.add(str(s["issn_l"]).strip())
    journals = fetch_doaj_and_crossref_journals(sorted(issns))
    supp = fetch_epmc_icite_oc_datacite(dois)

    cache = {
        "collected_at_utc": utc_now(),
        "snapshot_date": utc_now()[:10],
        "openalex_works": oa_works,
        "crossref_works": cr_works,
        "semantic_scholar_papers": s2_papers,
        "openalex_authors": oa_authors,
        "semantic_scholar_authors": s2_authors,
        "orcid_records": orcid_recs,
        "openalex_sources": oa_sources,
        "journals_crossref_doaj": journals,
        "supplementary": supp,
    }
    out_path = EVIDENCE_DIR / "evidence_cache.json"
    out_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved evidence cache: {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
