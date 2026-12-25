"""Conservative, provider-attributed values for the 83 export parameters."""

from __future__ import annotations

from datetime import date
import math
from statistics import median
from typing import Any

from .bibliometric_schema import AUTHOR_METRICS, PAPER_METRICS, PUBLICATION_METRICS

FULL_YEAR_OFFSET = 1
THREE_YEARS = 3
FIVE_YEARS = 5
PERCENT = 100
DAYS_PER_YEAR = 365.25
MIN_EXPOSURE_DAYS = 1
ISO_DATE_LEN = 10
ISO_MONTH_LEN = 7
UNCALIBRATED_WORK_TYPES = frozenset({"editorial", "book-review"})


def observed(value: Any) -> int | float | None:
    """Keep an actual finite nonnegative observation, including zero."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return value


def _year_counts(rows: Any, year: int, width: int) -> list[int] | None:
    """Require an explicit provider count in every full calendar year."""
    if not isinstance(rows, list):
        return None
    by_year = {
        row.get("year"): observed(row.get("cited_by_count"))
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("year"), int)
    }
    # OpenAlex omits zero-citation calendar years from counts_by_year. The
    # existence of the provider array is the observation; a missing row in
    # that array is an observed zero, while a missing array stays unavailable.
    values = [by_year.get(year - FULL_YEAR_OFFSET - offset, 0) for offset in range(width)]
    if any(value is None or int(value) != value for value in values):
        return None
    return [int(value) for value in values if value is not None]


def _recent_metrics(rows: Any, year: int) -> dict[str, int | float | None]:
    one = _year_counts(rows, year, 1)
    three = _year_counts(rows, year, THREE_YEARS)
    five = _year_counts(rows, year, FIVE_YEARS)
    two = _year_counts(rows, year, 2)
    return {
        "Citations (1 year)": sum(one) if one is not None else None,
        "Citations (3 years)": sum(three) if three is not None else None,
        "Citations (5 years)": sum(five) if five is not None else None,
        "Citation velocity": sum(three) / THREE_YEARS if three is not None else None,
        "Citation acceleration": two[0] - two[1] if two is not None else None,
    }


def _year(run: dict[str, Any]) -> int:
    raw = str(run.get("retrieved_at") or "")
    return int(raw[:4]) if raw[:4].isdigit() else date.today().year


def _index_metrics(
    works: Any,
    as_of_year: int,
    *,
    author_id: str | None = None,
) -> dict[str, Any]:
    """Calculate exact work-distribution indices only from a complete inventory."""
    if not isinstance(works, list):
        return {}
    records: dict[str, dict[str, Any]] = {}
    for work in works:
        if not isinstance(work, dict) or not work.get("id"):
            return {}
        count = observed(work.get("cited_by_count"))
        if count is None or int(count) != count:
            return {}
        records[str(work["id"]).rsplit("/", 1)[-1]] = work
    citations = sorted((int(work["cited_by_count"]) for work in records.values()), reverse=True)
    years = [work.get("publication_year") for work in records.values()]
    years = [year for year in years if isinstance(year, int) and year <= as_of_year]
    dates_complete = len(years) == len(records)
    h = sum(count >= rank for rank, count in enumerate(citations, 1))
    g = 0
    running = 0
    for rank, count in enumerate(citations, 1):
        running += count
        if running >= rank * rank:
            g = rank
    h_core = citations[:h]
    h5_counts = sorted(
        (int(work["cited_by_count"]) for work in records.values()
         if isinstance(work.get("publication_year"), int)
         and as_of_year - 5 <= work["publication_year"] < as_of_year),
        reverse=True,
    )
    h5 = sum(count >= rank for rank, count in enumerate(h5_counts, 1))
    duration = as_of_year - min(years) + 1 if years else None
    result: dict[str, Any] = {
        "h-index": h,
        "i10-index": sum(c >= 10 for c in citations),
        "i20-index": sum(c >= 20 for c in citations),
        "i50-index": sum(c >= 50 for c in citations),
        "i100-index": sum(c >= 100 for c in citations),
        "g-index": g,
        "e-index": math.sqrt(max(0, sum(h_core) - h * h)),
        "h5-index": h5 if dates_complete else None,
        "Total citations": sum(citations),
        "Total publications": len(citations),
        "Mean citations": sum(citations) / len(citations) if citations else None,
        "Median citations": median(citations) if citations else None,
        "Maximum citations": max(citations) if citations else None,
        "Uncited paper percentage": 100 * sum(c == 0 for c in citations) / len(citations) if citations else None,
        "Career duration": duration if dates_complete else None,
        "Publications per year": len(citations) / duration if dates_complete and duration else None,
        "m-quotient": h / duration if dates_complete and duration else None,
    }
    fwci_vals = [
        val for w in records.values() if (val := observed(w.get("fwci"))) is not None
    ]
    if fwci_vals:
        result["FWCI"] = sum(fwci_vals) / len(fwci_vals)
    if author_id:
        norm_aid = str(author_id).rsplit("/", 1)[-1]
        if records and all(isinstance(w.get("coauthors"), list) for w in records.values()):
            coauthors = {
                str(cid).rsplit("/", 1)[-1]
                for w in records.values()
                for cid in w["coauthors"]
                if cid
            } - {norm_aid}
            result["Co-author count"] = len(coauthors)
        if records and all(isinstance(w.get("is_first"), bool) for w in records.values()):
            result["First-author paper count"] = sum(
                1 for w in records.values() if w["is_first"]
            )
        if records and all(isinstance(w.get("is_corresponding"), bool) for w in records.values()):
            result["Corresponding-author paper count"] = sum(
                1 for w in records.values() if w["is_corresponding"]
            )
    return result


def author_metrics(observation: dict[str, Any] | None, run: dict[str, Any]) -> dict[str, Any]:
    """Use one OpenAlex or Semantic Scholar author profile; never treat a search cohort as a career."""
    values = dict.fromkeys(AUTHOR_METRICS)
    if not observation or observation.get("provider") not in {"openalex", "semantic_scholar"}:
        return values
    if observation.get("enrichment_status") != "AVAILABLE":
        return values
    metrics = observation.get("metrics") or {}
    values.update(
        {
            "h-index": observed(metrics.get("h_index")),
            "i10-index": observed(metrics.get("i10_index")),
            "Total citations": observed(metrics.get("citation_count")),
            "Total publications": observed(metrics.get("publication_count")),
        }
    )
    citations = values["Total citations"]
    publications = values["Total publications"]
    if citations is not None and publications is not None and publications > 0:
        values["Mean citations"] = citations / publications
    values.update(_recent_metrics(metrics.get("counts_by_year"), _year(run)))
    # OpenAlex author counts_by_year covers a recent reporting window. Its
    # oldest year cannot establish a lifetime career start.
    if metrics.get("inventory_status") == "COMPLETE":
        values.update(
            _index_metrics(
                metrics.get("works_inventory"),
                _year(run),
                author_id=str(observation.get("id") or ""),
            )
        )
    return values


def publication_metrics(details: dict[str, Any]) -> dict[str, Any]:
    """Use OpenAlex source metrics only for identified journals or conferences."""
    values = dict.fromkeys(PUBLICATION_METRICS)
    if details.get("provider") != "openalex" or not details.get("id"):
        return values
    if details.get("venue_category") not in {"peer_reviewed_journal", "peer_reviewed_conference"}:
        return values
    is_conference = details.get("venue_category") == "peer_reviewed_conference"
    two_yr = observed(details.get("openalex_2yr_mean_citedness"))
    if is_conference and two_yr == 0:
        two_yr = None
    values.update(
        {
            "h-index": observed(details.get("h_index")),
            "i10-index": observed(details.get("i10_index")),
            "Total citations": observed(details.get("cited_by_count")),
            "Total publications": observed(details.get("works_count")),
            "Two-year mean citedness": two_yr,
        }
    )
    citations = values["Total citations"]
    publications = values["Total publications"]
    if citations is not None and publications is not None and publications > 0:
        values["Mean citations per paper"] = citations / publications
    if details.get("inventory_status") == "COMPLETE":
        works = details.get("works_inventory")
        indexed = _index_metrics(works, date.today().year)
        for metric in (
            "h-index",
            "h5-index",
            "i10-index",
            "i100-index",
            "g-index",
            "Total citations",
            "Total publications",
            "FWCI",
        ):
            if metric in indexed:
                values[metric] = indexed[metric]
        if indexed:
            values["Mean citations per paper"] = indexed.get("Mean citations")
            values["Median citations per paper"] = indexed.get("Median citations")
            values["Cited publication percentage"] = 100 - indexed["Uncited paper percentage"] if indexed.get("Uncited paper percentage") is not None else None
            values["Uncited publication percentage"] = indexed.get("Uncited paper percentage")
            recent_counts = sorted(
                (int(work["cited_by_count"]) for work in works
                 if isinstance(work.get("publication_year"), int)
                 and date.today().year - 5 <= work["publication_year"] < date.today().year),
                reverse=True,
            )
            h5 = indexed.get("h5-index")
            values["h5-median"] = median(recent_counts[:h5]) if h5 else None
    agg = details.get("openalex_aggregates")
    if isinstance(agg, dict) and agg.get("status") == "COMPLETE":
        total_w = observed(agg.get("total_works"))
        cited_w = observed(agg.get("cited_works"))
        uncited_w = observed(agg.get("uncited_works"))
        i100_w = observed(agg.get("i100_count"))
        if values.get("i100-index") is None and i100_w is not None:
            values["i100-index"] = int(i100_w)
        if total_w and total_w > 0:
            if values.get("Cited publication percentage") is None and cited_w is not None:
                values["Cited publication percentage"] = PERCENT * cited_w / total_w
            if values.get("Uncited publication percentage") is None and uncited_w is not None:
                values["Uncited publication percentage"] = PERCENT * uncited_w / total_w
    # Authorized dataset imports (SCImago, CWTS, JCR, Scopus) land in the
    # Supabase venue registry. Only a numeric, rights-tagged observation is
    # copied into the sheet; absent imports keep their labelled status.
    for metric_name, observation in (details.get("registry_metrics") or {}).items():
        if metric_name not in PUBLICATION_METRICS or not isinstance(observation, dict):
            continue
        number = observed(observation.get("metric_value"))
        if number is not None and values.get(metric_name) is None:
            values[metric_name] = number
    return values


def _parse_iso_date(raw: Any) -> date | None:
    text = str(raw or "").strip()
    if len(text) == ISO_MONTH_LEN and text[4] == "-":
        try:
            return date.fromisoformat(f"{text}-01")
        except ValueError:
            return None
    text = text[:ISO_DATE_LEN]
    if len(text) != ISO_DATE_LEN:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def paper_metrics(paper: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    """Use observed work metrics and only calculations with verified inputs."""
    values = dict.fromkeys(PAPER_METRICS)
    metadata = paper.get("source_metadata") or {}
    venue_details = paper.get("venue_details") or {}
    icite = paper.get("icite_metrics") or {}
    dimensions = paper.get("dimensions_metrics") or {}
    incites = paper.get("incites_metrics") or {}
    altmetric = paper.get("altmetric_metrics") or {}
    mendeley = paper.get("mendeley_metrics") or {}
    usage = paper.get("usage_metrics") or {}
    opencitations = paper.get("opencitations_metrics") or {}
    is_preprint = (
        str(paper.get("published_vs_preprint") or "").casefold() == "preprint"
        or str(venue_details.get("venue_category") or "").casefold() == "preprint_repository"
    )
    is_uncalibrated = str(paper.get("publication_type") or "").casefold() in UNCALIBRATED_WORK_TYPES
    values.update(
        {
            "Total citation count": observed(paper.get("citation_count")),
            "Influential citation count": observed(paper.get("influential_citations")),
            "Reference count": observed(paper.get("reference_count")),
            "FWCI": None if (is_preprint or is_uncalibrated) else observed(paper.get("fwci")),
            "RCR": observed(icite.get("rcr")),
            "CNCI": observed(incites.get("cnci"))
            if incites.get("provider") == "clarivate_incites" else None,
            # Export FCR means Dimensions Field Citation Ratio. NIH iCite's
            # similarly abbreviated Field Citation Rate is not equivalent.
            "FCR": observed(dimensions.get("field_citation_ratio"))
            if dimensions.get("provider") == "dimensions" else None,
            "Altmetric Attention Score": observed(altmetric.get("score"))
            if altmetric.get("provider") == "altmetric" else None,
            "Download count": observed(usage.get("downloads")),
            "View count": observed(usage.get("views")),
            "Reader count": observed(mendeley.get("reader_count"))
            if mendeley.get("provider") == "mendeley" else None,
            "Institution count": observed(paper.get("institutions_distinct_count")),
            "Collaborating country count": observed(paper.get("countries_distinct_count")),
        }
    )
    if isinstance(paper.get("authors"), list) and paper["authors"]:
        values["Author count"] = len(paper["authors"])
    total_citations_obs = values["Total citation count"]
    if (opencitations.get("provider") == "opencitations"
            and opencitations.get("status") == "COMPLETE"
            and opencitations.get("classification_complete")):
        self_count = observed(opencitations.get("author_self_count"))
        nonself_count = observed(opencitations.get("author_nonself_count"))
        incoming = observed(opencitations.get("incoming_citation_count"))
        same_universe = total_citations_obs is None or incoming == total_citations_obs
        if (
            self_count is not None
            and nonself_count is not None
            and incoming == self_count + nonself_count
            and same_universe
        ):
            values["Self-citation count"] = self_count
            values["Non-self citation count"] = nonself_count
            if incoming:
                values["Self-citation rate (%)"] = PERCENT * self_count / incoming
            else:
                values["Self-citation rate (%)"] = "NOT_APPLICABLE"
        else:
            for field in ("Self-citation count", "Non-self citation count", "Self-citation rate (%)"):
                values[field] = "INSUFFICIENT_SOURCE_DATA"
    elif opencitations.get("status") == "COMPLETE":
        for field in ("Self-citation count", "Non-self citation count", "Self-citation rate (%)"):
            values[field] = "INSUFFICIENT_SOURCE_DATA"
    if (
        values["Reference count"] is None
        and isinstance(paper.get("references"), list)
        and paper["references"]
    ):
        values["Reference count"] = len(paper["references"])
    published_year = paper.get("year")
    citations = values["Total citation count"]
    if citations is not None:
        pub_date = _parse_iso_date(paper.get("first_online_date") or paper.get("publication_date"))
        snap_date = _parse_iso_date(paper.get("retrieved_at") or run.get("retrieved_at"))
        if pub_date is not None and snap_date is not None and (snap_date - pub_date).days >= MIN_EXPOSURE_DAYS:
            values["Citations per year"] = citations / ((snap_date - pub_date).days / DAYS_PER_YEAR)
        elif isinstance(published_year, int) and _year(run) >= published_year:
            values["Citations per year"] = citations / (_year(run) - published_year + 1)
    values.update(_recent_metrics(metadata.get("counts_by_year"), _year(run)))
    if not is_preprint and not is_uncalibrated:
        percentile = paper.get("citation_normalized_percentile")
        if isinstance(percentile, dict):
            number = observed(percentile.get("value"))
            if number is not None and number <= 1:
                values["Field-normalized citation percentile"] = number * PERCENT
    # Publication-year citation percentile is intentionally disabled in the
    # standard export because OpenAlex's coarse all-field integer band lacks
    # precision and discrimination.
    values["Publication-year citation percentile"] = None
    return values
