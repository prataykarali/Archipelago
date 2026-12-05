"""Entity indexing and registry helpers for relational-v3 workbooks."""

from __future__ import annotations

from hashlib import sha256
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

from .workbook_cells import clean_str, resolve_status

HASH_HEX_LEN = 16
MIN_YEAR_DIGITS = 4


def short_hash(prefix: str, value: str) -> str:
    """Create a deterministic short entity key matching graph.py conventions."""
    return f"{prefix}:" + sha256(value.casefold().encode()).hexdigest()[:HASH_HEX_LEN]


def institution_key(
    inst: Any,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Return (institution_id, name, ror_id, openalex_id) for an institution dict or string."""
    if isinstance(inst, str):
        name = clean_str(inst)
        return (short_hash("inst", name) if name else None, name, None, None)
    if not isinstance(inst, dict):
        return (None, None, None, None)
    name = clean_str(inst.get("name") or inst.get("display_name") or inst.get("institution_name"))
    ror = clean_str(inst.get("ror") or inst.get("ror_id"))
    oa_id = clean_str(
        inst.get("openalex_institution_id") or inst.get("id") or inst.get("openalex_id")
    )
    explicit_id = clean_str(inst.get("institution_id"))
    if explicit_id:
        iid = explicit_id
    elif ror:
        iid = f"inst:ror:{ror.rsplit('/', 1)[-1]}"
    elif oa_id:
        iid = f"inst:{oa_id.rsplit('/', 1)[-1]}"
    elif name:
        iid = short_hash("inst", name)
    else:
        iid = None
    return (iid, name, ror, oa_id)


def paper_year(paper: dict[str, Any]) -> int | None:
    """Extract integer publication year without booleans."""
    year = paper.get("year")
    if isinstance(year, int) and not isinstance(year, bool):
        return year
    pub_date = str(paper.get("publication_date") or "").strip()
    if len(pub_date) >= MIN_YEAR_DIGITS and pub_date[:MIN_YEAR_DIGITS].isdigit():
        return int(pub_date[:MIN_YEAR_DIGITS])
    return None


def index_observations(run: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Index author_observations and run['authors'] by all known identity tokens."""
    index: dict[str, list[dict[str, Any]]] = {}
    for source_list in (run.get("author_observations") or [], run.get("authors") or []):
        if not isinstance(source_list, list):
            continue
        for obs in source_list:
            if not isinstance(obs, dict):
                continue
            tokens: list[str] = []
            for raw in (
                obs.get("author_id"),
                obs.get("id"),
                obs.get("openalex_id"),
                obs.get("semantic_scholar_id"),
                obs.get("orcid"),
            ):
                val = clean_str(raw)
                if not val:
                    continue
                tokens.append(val)
                short = val.rsplit("/", 1)[-1]
                tokens.append(short)
                if "orcid.org" in val or "-" in short:
                    tokens.append(f"orcid:{short}")
                    tokens.append(short_hash("author", val))
            if obs.get("semantic_scholar_id"):
                tokens.append(f"s2:{obs['semantic_scholar_id']}")
            for tok in dict.fromkeys(tokens):
                bucket = index.setdefault(tok, [])
                if obs not in bucket:
                    bucket.append(obs)
    return index


def match_observations(
    obs_index: dict[str, list[dict[str, Any]]],
    aid: str,
    oa_id: str | None,
    s2_id: str | None,
    orcid: str | None,
) -> list[dict[str, Any]]:
    """Return deduplicated observation records matching any author identifier."""
    matched: list[dict[str, Any]] = []
    candidates = [aid]
    if oa_id:
        candidates.extend([str(oa_id), str(oa_id).rsplit("/", 1)[-1]])
    if s2_id:
        candidates.extend([str(s2_id), f"s2:{s2_id}"])
    if orcid:
        orcid_short = str(orcid).rsplit("/", 1)[-1]
        candidates.extend(
            [str(orcid), orcid_short, f"orcid:{orcid_short}", short_hash("author", str(orcid))]
        )
    for cand in candidates:
        for obs in obs_index.get(cand, ()):
            if obs not in matched:
                matched.append(obs)
    return matched


def register_institution(
    insts_by_id: dict[str, dict[str, Any]],
    inst_name_to_id: dict[str, str],
    raw_inst: dict[str, Any] | str,
    pid: str | None,
    aid: str | None,
    provider: str | None,
    retrieved_at: str,
) -> tuple[str | None, str | None]:
    """Deduplicate and merge an institution observation into insts_by_id."""
    iid, iname, ror, oa_inst_id = institution_key(raw_inst)
    if not iid or not iname:
        return (None, None)
    if not ror and not oa_inst_id and iname.casefold() in inst_name_to_id:
        iid = inst_name_to_id[iname.casefold()]
    else:
        inst_name_to_id.setdefault(iname.casefold(), iid)
    rec = insts_by_id.setdefault(
        iid,
        {
            "institution_id": iid,
            "institution_name": iname,
            "ror_id": ror,
            "openalex_institution_id": oa_inst_id,
            "website_url": None,
            "institution_type": None,
            "country_code": None,
            "research_domains": [],
            "publication_count": None,
            "citation_count": None,
            "institution_h_index": None,
            "yearly_output": None,
            "collaboration_network": None,
            "linked_paper_ids": set(),
            "linked_author_ids": set(),
            "field_status": FieldStatus.PARTIAL_COVERAGE.value,
            "provider": provider or "paper_metadata",
            "retrieved_at": retrieved_at,
        },
    )
    if isinstance(raw_inst, dict):
        rec["ror_id"] = rec["ror_id"] or ror
        rec["openalex_institution_id"] = rec["openalex_institution_id"] or oa_inst_id
        rec["website_url"] = rec["website_url"] or clean_str(
            raw_inst.get("website_url") or raw_inst.get("homepage_url")
        )
        rec["institution_type"] = rec["institution_type"] or clean_str(
            raw_inst.get("institution_type") or raw_inst.get("type")
        )
        rec["country_code"] = rec["country_code"] or clean_str(raw_inst.get("country_code"))
        for key in ("publication_count", "works_count"):
            if rec["publication_count"] is None and raw_inst.get(key) is not None:
                rec["publication_count"] = raw_inst[key]
        for key in ("citation_count", "cited_by_count"):
            if rec["citation_count"] is None and raw_inst.get(key) is not None:
                rec["citation_count"] = raw_inst[key]
        for key in ("institution_h_index", "h_index"):
            if rec["institution_h_index"] is None and raw_inst.get(key) is not None:
                rec["institution_h_index"] = raw_inst[key]
        if raw_inst.get("field_status"):
            rec["field_status"] = resolve_status(raw_inst.get("field_status")).value
        if raw_inst.get("research_domains") and not rec["research_domains"]:
            rec["research_domains"] = raw_inst["research_domains"]
        if raw_inst.get("yearly_output_summary") is not None and rec["yearly_output"] is None:
            rec["yearly_output"] = raw_inst["yearly_output_summary"]
        if (
            raw_inst.get("collaboration_network_summary") is not None
            and rec["collaboration_network"] is None
        ):
            rec["collaboration_network"] = raw_inst["collaboration_network_summary"]
    if pid:
        rec["linked_paper_ids"].add(pid)
    if aid:
        rec["linked_author_ids"].add(aid)
    return (iid, rec["country_code"])
