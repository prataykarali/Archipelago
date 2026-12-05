"""Deterministic author and paper bibliometrics wiring for Stage-2 enrichment."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import os
import re
from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus, build_field_observation
from archipelago.scholarly.intelligence.bibliometrics import (
    FORMULA_VERSION,
    HIGHLY_CITED_THRESHOLD,
    compute_author_bibliometrics,
    compute_temporal_citations,
)
from archipelago.scholarly.intelligence.enrichment_http import _get_json_with_retry

OPENALEX_AUTHOR_ID_RE = re.compile(r"^(?:https://openalex\.org/)?(A\d+)$")
DEFAULT_INVENTORY_AUTHOR_LIMIT = 50
INVENTORY_FETCH_WORKERS = 5
OPENALEX_WORKS_PAGE_SIZE = 200


def _author_matches_openalex_work(work: dict[str, Any], author_id: str) -> bool:
    authorships = work.get("authorships") or []
    if not isinstance(authorships, list) or not authorships:
        return True
    target_suffix = f"/{author_id}"
    for authorship in authorships:
        aid = str(((authorship or {}).get("author") or {}).get("id") or "")
        if aid == author_id or aid.endswith(target_suffix):
            return True
    return False


def _fetch_openalex_author_works(
    client: requests.Session,
    author_id: str,
) -> tuple[list[int] | None, int | None, int | None]:
    """Fetch up to 200 work citation counts and earliest year for one OpenAlex author."""
    data, _err = _get_json_with_retry(
        client,
        "https://api.openalex.org/works",
        params={
            "filter": f"author.id:{author_id}",
            "per-page": OPENALEX_WORKS_PAGE_SIZE,
            "select": "id,publication_year,cited_by_count,authorships",
        },
        provider="openalex",
    )
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        return None, None, None

    matched = [
        work
        for work in data["results"]
        if isinstance(work, dict) and _author_matches_openalex_work(work, author_id)
    ]
    if not matched:
        return None, None, None

    citations: list[int] = []
    years: list[int] = []
    for work in matched:
        c = work.get("cited_by_count")
        if isinstance(c, int) and not isinstance(c, bool) and c >= 0:
            citations.append(c)
        yr = work.get("publication_year")
        if isinstance(yr, int) and not isinstance(yr, bool):
            years.append(yr)
    total_count = (data.get("meta") or {}).get("count")
    expected = total_count if isinstance(total_count, int) else None
    return citations or None, (min(years) if years else None), expected


def _collect_author_paper_stats(papers: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Collect author position roles, collaborators, countries, and in-run citation vectors."""
    stats: dict[str, dict[str, Any]] = {}
    for paper in papers:
        authors = paper.get("authors") or []
        total = len(authors)
        meta = paper.get("source_metadata") or {}
        oa_ids = meta.get("author_openalex_ids") or []
        s2_ids = meta.get("author_s2_ids") or []
        corr_names = {
            str(c).strip().casefold() for c in (paper.get("corresponding_authors") or []) if c
        }
        paper_countries: set[str] = set()
        for inst_list in paper.get("author_institutions") or []:
            for inst in inst_list if isinstance(inst_list, list) else []:
                if isinstance(inst, dict) and inst.get("country_code"):
                    paper_countries.add(str(inst["country_code"]).upper())

        keys_in_paper: list[str] = []
        for idx, author in enumerate(authors):
            if not isinstance(author, dict):
                continue
            oa_raw = oa_ids[idx] if idx < len(oa_ids) else author.get("openalex_id")
            s2_raw = s2_ids[idx] if idx < len(s2_ids) else author.get("semantic_scholar_id")
            keys: list[str] = []
            if isinstance(oa_raw, str):
                m = OPENALEX_AUTHOR_ID_RE.fullmatch(oa_raw.strip())
                if m:
                    keys.append(m.group(1))
            if s2_raw:
                keys.append(f"s2:{s2_raw}")
            if author.get("orcid"):
                orc = str(author["orcid"]).rsplit("/", 1)[-1]
                keys.append(f"orcid:{orc}")
            keys_in_paper.extend(keys)

            for key in keys:
                entry = stats.setdefault(
                    key,
                    {
                        "first_author_count": 0,
                        "last_author_count": 0,
                        "corresponding_author_count": 0,
                        "collaborators": set(),
                        "international_papers": 0,
                        "in_run_citations": [],
                    },
                )
                cit_val = paper.get("citation_count")
                if isinstance(cit_val, int) and not isinstance(cit_val, bool) and cit_val >= 0:
                    entry["in_run_citations"].append(cit_val)
                if idx == 0:
                    entry["first_author_count"] += 1
                if total > 0 and idx == total - 1:
                    entry["last_author_count"] += 1
                is_corr = author.get("is_corresponding")
                name_cf = str(author.get("name") or "").strip().casefold()
                if is_corr is True or (is_corr is None and name_cf and name_cf in corr_names):
                    entry["corresponding_author_count"] += 1
                if len(paper_countries) > 1:
                    entry["international_papers"] += 1

        for key in keys_in_paper:
            if key in stats:
                stats[key]["collaborators"].update(other for other in keys_in_paper if other != key)
    return stats


def enrich_author_observations_with_bibliometrics(
    papers: list[dict[str, Any]],
    author_obs: list[dict[str, Any]],
    *,
    session: requests.Session | None = None,
    reporting_year: int | None = None,
    retrieved_at: str | None = None,
    fetch_work_inventories: bool = False,
    max_inventory_authors: int = DEFAULT_INVENTORY_AUTHOR_LIMIT,
) -> list[dict[str, Any]]:
    """Compute deterministic derived bibliometrics onto every enriched author observation."""
    year = reporting_year or datetime.now(UTC).year
    timestamp = retrieved_at or datetime.now(UTC).isoformat()
    paper_stats = _collect_author_paper_stats(papers)
    env_flag = os.getenv("ARCHIPELAGO_FETCH_AUTHOR_INVENTORIES", "").strip()
    should_fetch = fetch_work_inventories or (env_flag != "0")

    inventory_by_oid: dict[str, tuple[list[int] | None, int | None, int | None]] = {}
    if should_fetch and session is not None:
        eligible_oids: list[str] = []
        seen_oids: set[str] = set()
        for obs in author_obs:
            if not isinstance(obs, dict) or obs.get("metrics") is None:
                continue
            provider = str(obs.get("provider") or "openalex")
            oid = str(obs.get("id") or "")
            if (
                provider == "openalex"
                and OPENALEX_AUTHOR_ID_RE.fullmatch(oid)
                and oid not in seen_oids
            ):
                seen_oids.add(oid)
                eligible_oids.append(oid)
                if len(eligible_oids) >= max_inventory_authors:
                    break
        if eligible_oids:
            with ThreadPoolExecutor(max_workers=INVENTORY_FETCH_WORKERS) as pool:
                futures = {
                    oid: pool.submit(_fetch_openalex_author_works, session, oid)
                    for oid in eligible_oids
                }
                for oid, fut in futures.items():
                    try:
                        inventory_by_oid[oid] = fut.result()
                    except Exception:
                        inventory_by_oid[oid] = (None, None, None)

    for obs in author_obs:
        if not isinstance(obs, dict) or obs.get("metrics") is None:
            continue
        metrics = dict(obs.get("metrics") or {})
        provider = str(obs.get("provider") or "openalex")
        oid = str(obs.get("id") or "")
        st_row = paper_stats.get(oid, {})

        work_citations: list[int] | None = None
        first_year = metrics.get("first_publication_year") or metrics.get("earliest_year")
        expected_works = metrics.get("publication_count")

        if oid in inventory_by_oid:
            wc, wy, wexp = inventory_by_oid[oid]
            if wc:
                work_citations = wc
                if wy is not None and (first_year is None or wy < first_year):
                    first_year = wy
                if wexp is not None and expected_works is None:
                    expected_works = wexp

        if work_citations is None and st_row.get("in_run_citations"):
            work_citations = list(st_row["in_run_citations"])
            if expected_works is None:
                expected_works = len(work_citations)

        if work_citations is not None:
            computed = compute_author_bibliometrics(
                work_citations,
                provider=provider,
                reporting_year=year,
                expected_works_count=expected_works,
                summary_metrics=metrics,
                counts_by_year=metrics.get("counts_by_year"),
                first_publication_year=first_year,
                role_counts={
                    "first_author_count": st_row.get("first_author_count"),
                    "last_author_count": st_row.get("last_author_count"),
                    "corresponding_author_count": st_row.get("corresponding_author_count"),
                },
                collaborator_stats={
                    "distinct_collaborators": len(st_row.get("collaborators") or ()),
                    "international_collaborations": st_row.get("international_papers"),
                },
                highly_cited_threshold=HIGHLY_CITED_THRESHOLD,
                computed_at=timestamp,
            )
            # Keep provider's own exact reported h/i10/mean when our work slice is partial.
            if computed["completeness_status"] == "incomplete_lower_bound":
                if isinstance(metrics.get("h_index"), int):
                    computed["h_index"] = metrics["h_index"]
                if isinstance(metrics.get("i10_index"), int):
                    computed["i10_index"] = metrics["i10_index"]
                pub_cnt = metrics.get("publication_count")
                cit_cnt = metrics.get("citation_count")
                if (
                    isinstance(pub_cnt, int)
                    and pub_cnt > 0
                    and isinstance(cit_cnt, int)
                    and cit_cnt >= 0
                ):
                    computed["mean_citations"] = round(cit_cnt / pub_cnt, 2)
        else:
            computed = compute_author_bibliometrics(
                None,
                provider=provider,
                reporting_year=year,
                expected_works_count=expected_works,
                summary_metrics=metrics,
                counts_by_year=metrics.get("counts_by_year"),
                first_publication_year=first_year,
                role_counts={
                    "first_author_count": st_row.get("first_author_count"),
                    "last_author_count": st_row.get("last_author_count"),
                    "corresponding_author_count": st_row.get("corresponding_author_count"),
                },
                collaborator_stats={
                    "distinct_collaborators": len(st_row.get("collaborators") or ()),
                    "international_collaborations": st_row.get("international_papers"),
                },
                highly_cited_threshold=HIGHLY_CITED_THRESHOLD,
                computed_at=timestamp,
            )
        obs["metrics"] = {**metrics, **computed}
    return author_obs


def enrich_papers_with_citation_metrics(
    papers: list[dict[str, Any]],
    *,
    reporting_year: int | None = None,
    retrieved_at: str | None = None,
) -> None:
    """Populate deterministic single-provider paper citation_metrics and field_statuses."""
    year = reporting_year or datetime.now(UTC).year
    timestamp = retrieved_at or datetime.now(UTC).isoformat()

    for paper in papers:
        prov = str(paper.get("citation_provider") or paper.get("source") or "provider")
        obs_list = [o for o in (paper.get("citation_observations") or []) if isinstance(o, dict)]
        primary_obs = next((o for o in obs_list if o.get("provider") == prov), None)
        if primary_obs is None and obs_list:
            primary_obs = obs_list[0]
        total_cit = (
            primary_obs.get("count") if primary_obs is not None else paper.get("citation_count")
        )
        counts_by_year = (
            paper.get("counts_by_year")
            or (paper.get("source_metadata") or {}).get("counts_by_year")
            or (primary_obs.get("counts_by_year") if primary_obs else None)
        )
        temporal = compute_temporal_citations(
            counts_by_year,
            reporting_year=year,
            publication_year=paper.get("year"),
            total_citations=total_cit if isinstance(total_cit, int) else None,
        )
        cm = dict(paper.get("citation_metrics") or {})
        cm.update(
            {
                "provider": prov,
                "formula_version": FORMULA_VERSION,
                "retrieval_timestamp": timestamp,
                "total_citations": total_cit
                if cm.get("total_citations") is None
                else cm["total_citations"],
                "reference_count": paper.get("reference_count"),
                "counts_by_year": counts_by_year or cm.get("counts_by_year"),
                "last_1y": temporal["last_1y"] if cm.get("last_1y") is None else cm["last_1y"],
                "last_3y": temporal["last_3y"] if cm.get("last_3y") is None else cm["last_3y"],
                "last_5y": temporal["last_5y"] if cm.get("last_5y") is None else cm["last_5y"],
                "citations_per_year": (
                    temporal["citations_per_year"]
                    if cm.get("citations_per_year") is None
                    else cm["citations_per_year"]
                ),
                "citation_velocity": (
                    temporal["citation_velocity"]
                    if cm.get("citation_velocity") is None
                    else cm["citation_velocity"]
                ),
                "citation_acceleration": (
                    temporal["citation_acceleration"]
                    if cm.get("citation_acceleration") is None
                    else cm["citation_acceleration"]
                ),
                "fwci": paper.get("fwci"),
                "field_normalized_percentile": (
                    (paper.get("citation_normalized_percentile") or {}).get("value")
                    if isinstance(paper.get("citation_normalized_percentile"), dict)
                    else paper.get("citation_normalized_percentile")
                ),
                "influential_citations": paper.get("influential_citations"),
            }
        )
        paper["citation_metrics"] = cm
        if cm.get("citations_per_year") is not None:
            paper["citations_per_year"] = cm["citations_per_year"]

        statuses = paper.setdefault("field_statuses", {})
        for key, method in (
            ("citations_last_1y", "temporal_window_1y"),
            ("citations_last_3y", "temporal_window_3y"),
            ("citations_last_5y", "temporal_window_5y"),
            ("citations_per_year", "deterministic_rate"),
            ("citation_velocity", "deterministic_velocity"),
            ("citation_acceleration", "deterministic_acceleration"),
        ):
            cm_key = key.replace("citations_", "") if key.startswith("citations_last") else key
            val = cm.get(cm_key)
            statuses[key] = build_field_observation(
                val,
                FieldStatus.DERIVED if val is not None else FieldStatus.NOT_REPORTED,
                provider=prov,
                source_url=paper.get("url"),
                retrieval_timestamp=timestamp,
                reporting_year=year,
                method=method,
                formula_name=cm_key,
                formula_version=FORMULA_VERSION,
            ).to_dict()

        for sc_key in ("self_citations", "non_self_citations"):
            if sc_key not in statuses:
                val = cm.get(sc_key)
                statuses[sc_key] = build_field_observation(
                    val,
                    FieldStatus.VERIFIED if val is not None else FieldStatus.PROVIDER_UNSUPPORTED,
                    provider=prov,
                    source_url=paper.get("url"),
                    retrieval_timestamp=timestamp,
                    method="self_citation_filter",
                ).to_dict()
