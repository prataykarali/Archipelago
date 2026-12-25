"""Resumable OpenAlex work inventories for exact, provider-scoped indices.

The service-only Supabase bibliometric inventory table stores checkpoints. A
checkpoint is marked COMPLETE only after cursor exhaustion and a count check.
Search discovery limits are independent of these publication histories.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
import hashlib
import logging
import os
import re
from typing import Any

import requests

from .budget_guard import reserve_budget
from .enrichment import _get_json_with_retry
from .http_pool import bulk_upsert_cache, pooled_session

LOGGER = logging.getLogger(__name__)

ENTITY_RE = re.compile(r"^[AS]\d+$")
MAX_WORKS_PER_INVENTORY = 10_000
PAGE_SIZE = 100
CACHE_DAYS = 30
CACHE_TABLE = "bibliometric_inventory_cache"
CACHE_MODEL_VERSION = "bibliometric-inventory-v1"
CACHE_READ_LIMIT = 50
CACHE_TIMEOUT_SECONDS = 10
CACHE_WRITE_TIMEOUT_SECONDS = 12
HYDRATE_WORKERS = 7
BATCH_INVENTORY_WORKERS = 4


def _identity(kind: str, entity_id: str) -> str:
    return f"bibliometric-inventory-v1:{kind}:{entity_id}"


def _cache_key(kind: str, entity_id: str) -> str:
    return hashlib.sha256(_identity(kind, entity_id).encode()).hexdigest()


def _credentials() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY", "").strip()
           or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip())
    return (url, key) if url and key and key != "[SENSITIVE]" else None


def _cache_headers(key: str) -> dict[str, str]:
    return {"apikey": key, "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"}


def _targets(run: dict[str, Any]) -> list[tuple[str, str, int | None]]:
    targets: dict[tuple[str, str], int | None] = {}
    for obs in run.get("author_observations") or []:
        aid = str(obs.get("id") or "").rsplit("/", 1)[-1]
        if obs.get("provider") == "openalex" and aid.startswith("A") and ENTITY_RE.fullmatch(aid):
            count = (obs.get("metrics") or {}).get("publication_count")
            targets[("author", aid)] = count if isinstance(count, int) and count >= 0 else None
    for paper in run.get("papers") or []:
        venue = paper.get("venue_details") or {}
        sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
        if (venue.get("provider") == "openalex" and sid.startswith("S")
                and ENTITY_RE.fullmatch(sid)
                and venue.get("venue_category") in {"peer_reviewed_journal", "peer_reviewed_conference"}):
            count = venue.get("works_count")
            targets[("venue", sid)] = count if isinstance(count, int) and count >= 0 else None
    return [(kind, eid, count) for (kind, eid), count in targets.items()]


def load_states(run: dict[str, Any], session: requests.Session | None = None) -> dict[tuple[str, str], dict[str, Any]]:
    """Read only this run's author and venue checkpoints in one service-role query."""
    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    targets = _targets(run)
    if not targets:
        return {}
    url, key = creds
    keys = [_cache_key(kind, eid) for kind, eid, _ in targets]
    sess = session or pooled_session()
    now = datetime.now(UTC)
    by_key: dict[str, dict[str, Any]] = {}
    for start in range(0, len(keys), CACHE_READ_LIMIT):
        chunk = keys[start : start + CACHE_READ_LIMIT]
        response = sess.get(
            f"{url}/rest/v1/{CACHE_TABLE}",
            headers=_cache_headers(key),
            params={"cache_key": f"in.({','.join(chunk)})", "select": "cache_key,response,expires_at", "limit": CACHE_READ_LIMIT},
            timeout=CACHE_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        rows = response.json()
        for row in rows if isinstance(rows, list) else []:
            try:
                expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
            except (ValueError, TypeError):
                continue
            if expiry > now and isinstance(row.get("response"), dict):
                by_key[row["cache_key"]] = row["response"]
    return {(kind, eid): by_key[_cache_key(kind, eid)]
            for kind, eid, _ in targets if _cache_key(kind, eid) in by_key}


def build_cache_row(kind: str, entity_id: str, state: dict[str, Any]) -> dict[str, Any]:
    """Build a cache row payload matching the shared inventory table schema."""
    identity = _identity(kind, entity_id)
    return {
        "cache_key": _cache_key(kind, entity_id),
        "normalized_query": identity,
        "query_hash": hashlib.sha256(identity.encode()).hexdigest(),
        "response": state,
        "model_version": CACHE_MODEL_VERSION,
        "expires_at": (datetime.now(UTC) + timedelta(days=CACHE_DAYS)).isoformat(),
    }


def _save_state(kind: str, entity_id: str, state: dict[str, Any], session: requests.Session) -> None:
    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    url, key = creds
    row = build_cache_row(kind, entity_id, state)
    response = session.post(
        f"{url}/rest/v1/{CACHE_TABLE}",
        headers={**_cache_headers(key), "Prefer": "resolution=merge-duplicates,return=minimal"},
        params={"on_conflict": "cache_key"}, json=row, timeout=CACHE_WRITE_TIMEOUT_SECONDS,
    )
    response.raise_for_status()


def _fetch_page(kind: str, entity_id: str, cursor: str, page: int, session: requests.Session, page_size: int = PAGE_SIZE) -> tuple[dict[str, Any] | None, str | None]:
    allowed, _budget = reserve_budget("openalex", cost=1, session=session)
    if not allowed:
        return None, "BUDGET_EXHAUSTED"
    field = "authorships.author.id" if kind == "author" else "primary_location.source.id"
    select = (
        "id,cited_by_count,publication_year,fwci,authorships"
        if kind == "author"
        else "id,cited_by_count,publication_year,fwci"
    )
    # Always use page= pagination: works reliably with or without api_key (up to 10,000 works)
    # and never stalls on cursor page 2 after an api_key -> mailto fallback.
    paging = {"page": page}
    return _get_json_with_retry(
        session, "https://api.openalex.org/works",
        params={"filter": f"{field}:{entity_id}", "per_page": page_size,
                "sort": "publication_date:desc,id:asc", **paging, "select": select},
        timeout=12,
    )


def _merge_works_page(
    kind: str,
    entity_id: str,
    state: dict[str, Any],
    data: dict[str, Any],
    page: int,
    page_size: int,
) -> bool:
    """Merge one fetched OpenAlex works page into state; return True when exhausted/terminal."""
    meta = data.get("meta") or {}
    count = meta.get("count")
    if isinstance(count, int) and count >= 0:
        state["expected_count"] = count
    works = {str(row["id"]): row for row in state.get("works") or [] if isinstance(row, dict) and row.get("id")}
    for item in data["results"]:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        cites = item.get("cited_by_count")
        year = item.get("publication_year")
        if not isinstance(cites, int) or cites < 0:
            state["invalid_work_count"] = state.get("invalid_work_count", 0) + 1
            continue
        entry: dict[str, Any] = {
            "id": item["id"],
            "cited_by_count": cites,
            "publication_year": year if isinstance(year, int) else None,
        }
        if isinstance(item.get("fwci"), (int, float)) and not isinstance(item.get("fwci"), bool):
            entry["fwci"] = float(item["fwci"])
        if kind == "author" and isinstance(item.get("authorships"), list):
            coauthors: list[str] = []
            is_first = False
            is_corr: bool | None = None
            for pos, auth in enumerate(item["authorships"]):
                if not isinstance(auth, dict):
                    continue
                aid = str((auth.get("author") or {}).get("id") or "").rsplit("/", 1)[-1]
                if aid:
                    if aid == entity_id:
                        if pos == 0 or auth.get("author_position") == "first":
                            is_first = True
                        if isinstance(auth.get("is_corresponding"), bool):
                            is_corr = bool(is_corr or auth["is_corresponding"])
                    else:
                        coauthors.append(aid)
            entry["coauthors"] = coauthors
            entry["is_first"] = is_first
            if is_corr is not None:
                entry["is_corresponding"] = is_corr
        works[str(item["id"])] = entry
    state["works"] = list(works.values())
    state["pages"] = int(state.get("pages") or 0) + 1
    state["cursor"] = meta.get("next_cursor")
    state["next_page"] = page + 1
    if len(works) > MAX_WORKS_PER_INVENTORY:
        state["status"] = "BULK_REQUIRED"
        state["reason"] = "inventory_exceeds_on_demand_limit"
        return True
    more = (
        len(data["results"]) == page_size
        and page * page_size < int(state.get("expected_count") or 0)
    )
    if not more:
        expected_count = state.get("expected_count")
        tolerance = max(3, int(0.05 * expected_count)) if isinstance(expected_count, int) else 0
        count_ok = (
            isinstance(expected_count, int) and abs(expected_count - len(works)) <= tolerance
        )
        state["status"] = (
            "COMPLETE" if count_ok and not state.get("invalid_work_count") else "PARTIAL"
        )
        return True
    return False


def advance_inventory_batch(
    run: dict[str, Any],
    max_entities: int = BATCH_INVENTORY_WORKERS,
    max_pages: int = 2,
    kinds: set[str] | None = None,
    preloaded_states: dict[tuple[str, str], dict[str, Any]] | None = None,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Advance multiple small inventories in parallel and skip BULK_REQUIRED targets without stalling."""
    client = session or pooled_session()
    states = preloaded_states if preloaded_states is not None else load_states(run, client)
    targets = [item for item in _targets(run) if kinds is None or item[0] in kinds]
    pending = [
        (kind, eid, count)
        for kind, eid, count in targets
        if (states.get((kind, eid)) or {}).get("status") not in {"COMPLETE", "BULK_REQUIRED", "PARTIAL"}
    ]
    rows_to_save: list[dict[str, Any]] = []
    if not pending:
        scoped = {(kind, eid): states.get((kind, eid)) for kind, eid, _ in targets}
        return {
            "status": "complete",
            "completed": sum((s or {}).get("status") == "COMPLETE" for s in scoped.values()),
            "bulk_required": sum((s or {}).get("status") == "BULK_REQUIRED" for s in scoped.values()),
            "partial": sum((s or {}).get("status") == "PARTIAL" for s in scoped.values()),
            "total": len(targets),
            "processed": 0,
        }

    # Immediately mark all oversized targets as BULK_REQUIRED so smaller authors never stall.
    runnable: list[tuple[str, str, int | None]] = []
    for kind, eid, expected in sorted(pending, key=lambda item: (item[2] is None, item[2] or 0)):
        if expected is not None and expected > MAX_WORKS_PER_INVENTORY:
            state = states.get((kind, eid)) or {
                "provider": "openalex", "kind": kind, "entity_id": eid,
                "expected_count": expected, "cursor": "*", "next_page": 1, "works": [], "pages": 0,
                "page_size": PAGE_SIZE,
            }
            state["status"] = "BULK_REQUIRED"
            state["reason"] = "inventory_exceeds_on_demand_limit"
            state["retrieved_at"] = datetime.now(UTC).isoformat()
            states[(kind, eid)] = state
            rows_to_save.append(build_cache_row(kind, eid, state))
        else:
            runnable.append((kind, eid, expected))

    selected_batch = runnable[: max(1, min(max_entities, BATCH_INVENTORY_WORKERS))]
    page_limit = max(1, min(max_pages, 4))

    def _work_one(item: tuple[str, str, int | None]) -> tuple[str, str, dict[str, Any], str | None]:
        kind, entity_id, expected = item
        worker_session = session or pooled_session()
        state = deepcopy(
            states.get((kind, entity_id))
            or {
                "provider": "openalex", "kind": kind, "entity_id": entity_id,
                "expected_count": expected, "cursor": "*", "next_page": 1, "works": [], "pages": 0,
                "page_size": PAGE_SIZE, "status": "IN_PROGRESS",
            }
        )
        error_code: str | None = None
        for _ in range(page_limit):
            page = int(state.get("next_page") or (int(state.get("pages") or 0) + 1))
            page_size = int(state.get("page_size") or 200)
            data, error = _fetch_page(kind, entity_id, str(state.get("cursor") or "*"), page, worker_session, page_size)
            if not data or not isinstance(data.get("results"), list):
                error_code = error or "PROVIDER_UNAVAILABLE"
                state["status"] = "BUDGET_EXHAUSTED" if error_code == "BUDGET_EXHAUSTED" else "PROVIDER_UNAVAILABLE"
                state["error"] = error_code
                break
            if _merge_works_page(kind, entity_id, state, data, page, page_size):
                break
        state["retrieved_at"] = datetime.now(UTC).isoformat()
        return kind, entity_id, state, error_code

    errors: list[str] = []
    processed = 0
    if selected_batch:
        if session is not None:
            for item in selected_batch:
                kind, entity_id, state, err = _work_one(item)
                states[(kind, entity_id)] = state
                rows_to_save.append(build_cache_row(kind, entity_id, state))
                processed += 1
                if err:
                    errors.append(err)
        else:
            with ThreadPoolExecutor(max_workers=min(BATCH_INVENTORY_WORKERS, len(selected_batch))) as pool:
                for kind, entity_id, state, err in pool.map(_work_one, selected_batch):
                    states[(kind, entity_id)] = state
                    rows_to_save.append(build_cache_row(kind, entity_id, state))
                    processed += 1
                    if err:
                        errors.append(err)

    if rows_to_save:
        creds = _credentials()
        if not creds:
            raise RuntimeError("metric_cache_not_configured")
        bulk_upsert_cache(creds[0], _cache_headers(creds[1]), CACHE_TABLE, rows_to_save, session=client)

    scoped = {(kind, eid): states.get((kind, eid)) for kind, eid, _ in targets}
    completed = sum((s or {}).get("status") == "COMPLETE" for s in scoped.values())
    bulk_req = sum((s or {}).get("status") == "BULK_REQUIRED" for s in scoped.values())
    partial = sum((s or {}).get("status") == "PARTIAL" for s in scoped.values())
    remaining = sum(
        (s or {}).get("status") not in {"COMPLETE", "BULK_REQUIRED", "PARTIAL"}
        for s in scoped.values()
    )
    if any(e == "BUDGET_EXHAUSTED" for e in errors):
        status = "budget_exhausted"
    elif selected_batch and len(errors) == len(selected_batch):
        status = "PROVIDER_UNAVAILABLE"
    elif remaining == 0:
        status = "complete"
    else:
        status = "pending"
    return {
        "status": status,
        "kind": selected_batch[0][0] if selected_batch else (next(iter(kinds), "author") if kinds else "author"),
        "completed": int(completed),
        "bulk_required": int(bulk_req),
        "partial": int(partial),
        "total": len(targets),
        "processed": processed,
    }


def advance_inventory(
    run: dict[str, Any],
    session: requests.Session | None = None,
    max_pages: int = 2,
    kinds: set[str] | None = None,
    preloaded_states: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Advance one inventory, preserving the cursor and all deduplicated works.

    ``kinds`` lets the durable queue run author and venue inventories as
    separate jobs without either job claiming the other's work.
    """
    client = session or pooled_session()
    states = preloaded_states if preloaded_states is not None else load_states(run, client)
    targets = [item for item in _targets(run) if kinds is None or item[0] in kinds]
    pending = [(kind, eid, count) for kind, eid, count in targets
               if (states.get((kind, eid)) or {}).get("status") not in {"COMPLETE", "BULK_REQUIRED", "PARTIAL"}]
    scoped_states = {(kind, eid): states.get((kind, eid))
                     for kind, eid, _count in targets}
    if not pending:
        return {"status": "complete",
                "completed": sum((s or {}).get("status") == "COMPLETE" for s in scoped_states.values()),
                "bulk_required": sum((s or {}).get("status") == "BULK_REQUIRED" for s in scoped_states.values()),
                "partial": sum((s or {}).get("status") == "PARTIAL" for s in scoped_states.values()),
                "total": len(targets)}
    # Small inventories give useful exact indices first, without altering paper order.
    kind, entity_id, expected = min(pending, key=lambda item: (item[2] is None, item[2] or 0))
    state = states.get((kind, entity_id)) or {
        "provider": "openalex", "kind": kind, "entity_id": entity_id,
        "expected_count": expected, "cursor": "*", "next_page": 1, "works": [], "pages": 0,
        "page_size": PAGE_SIZE,
        "status": "IN_PROGRESS",
    }
    if expected is not None and expected > MAX_WORKS_PER_INVENTORY:
        state["status"] = "BULK_REQUIRED"
        state["reason"] = "inventory_exceeds_on_demand_limit"
        _save_state(kind, entity_id, state, client)
    else:
        for _ in range(max(1, min(max_pages, 4))):
            page = int(state.get("next_page") or (int(state.get("pages") or 0) + 1))
            # Checkpoints made before the supported 100-record page size retain
            # their original offset until complete, preventing skipped works.
            page_size = int(state.get("page_size") or 200)
            data, error = _fetch_page(kind, entity_id, str(state.get("cursor") or "*"), page, client, page_size)
            if not data or not isinstance(data.get("results"), list):
                state["status"] = "PROVIDER_UNAVAILABLE"
                state["error"] = error or "invalid_provider_response"
                break
            meta = data.get("meta") or {}
            count = meta.get("count")
            if isinstance(count, int) and count >= 0:
                state["expected_count"] = count
            works = {str(row["id"]): row for row in state.get("works") or []
                     if isinstance(row, dict) and row.get("id")}
            for item in data["results"]:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                cites = item.get("cited_by_count")
                year = item.get("publication_year")
                if not isinstance(cites, int) or cites < 0:
                    state["invalid_work_count"] = state.get("invalid_work_count", 0) + 1
                    continue
                entry: dict[str, Any] = {
                    "id": item["id"],
                    "cited_by_count": cites,
                    "publication_year": year if isinstance(year, int) else None,
                }
                if isinstance(item.get("fwci"), (int, float)) and not isinstance(item.get("fwci"), bool):
                    entry["fwci"] = float(item["fwci"])
                if kind == "author" and isinstance(item.get("authorships"), list):
                    coauthors: list[str] = []
                    is_first = False
                    is_corr: bool | None = None
                    for pos, auth in enumerate(item["authorships"]):
                        if not isinstance(auth, dict):
                            continue
                        aid = str((auth.get("author") or {}).get("id") or "").rsplit("/", 1)[-1]
                        if aid:
                            if aid == entity_id:
                                if pos == 0 or auth.get("author_position") == "first":
                                    is_first = True
                                if isinstance(auth.get("is_corresponding"), bool):
                                    is_corr = bool(is_corr or auth["is_corresponding"])
                            else:
                                coauthors.append(aid)
                    entry["coauthors"] = coauthors
                    entry["is_first"] = is_first
                    if is_corr is not None:
                        entry["is_corresponding"] = is_corr
                works[str(item["id"])] = entry
            state["works"] = list(works.values())
            state["pages"] = int(state.get("pages") or 0) + 1
            state["cursor"] = meta.get("next_cursor")
            state["next_page"] = page + 1
            if len(works) > MAX_WORKS_PER_INVENTORY:
                state["status"] = "BULK_REQUIRED"
                state["reason"] = "inventory_exceeds_on_demand_limit"
                break
            more = (
                len(data["results"]) == page_size
                and page * page_size < int(state.get("expected_count") or 0)
            )
            if not more:
                expected_count = state.get("expected_count")
                tolerance = max(3, int(0.05 * expected_count)) if isinstance(expected_count, int) else 0
                count_ok = (
                    isinstance(expected_count, int) and abs(expected_count - len(works)) <= tolerance
                )
                state["status"] = (
                    "COMPLETE" if count_ok and not state.get("invalid_work_count") else "PARTIAL"
                )
                break
        state["retrieved_at"] = datetime.now(UTC).isoformat()
        _save_state(kind, entity_id, state, client)
    states[(kind, entity_id)] = state
    scoped_states[(kind, entity_id)] = state
    completed = sum((s or {}).get("status") == "COMPLETE" for s in scoped_states.values())
    return {"status": state["status"], "kind": kind, "entity_id": entity_id,
            "works_fetched": len(state.get("works") or []), "expected_count": state.get("expected_count"),
            "pages": state.get("pages"), "completed": int(completed), "total": len(targets)}


def hydrate_run(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, Any]:
    """Attach only complete cached inventories to a copy of a saved run."""
    from .supplementary_enrichment import _read_cached_kind, _venue_source_ids
    from .venue_metric_registry import (
        load_openalex_venue_metrics,
        load_registry_venue_metrics,
        normalize_issn,
    )

    prepared = deepcopy(run)
    try:
        from .identity_recovery import hydrate_identity_recovery

        hydrate_identity_recovery(prepared, session)
    except (RuntimeError, requests.RequestException, ValueError):
        LOGGER.warning("hydrate_run identity_recovery unavailable", exc_info=True)
    sids = _venue_source_ids(prepared)
    dois = _opencitations_dois(prepared)

    def _worker_client() -> requests.Session:
        return session or pooled_session()

    def _safe_load_states() -> dict[tuple[str, str], dict[str, Any]] | None:
        try:
            return load_states(prepared, _worker_client())
        except (RuntimeError, requests.RequestException, ValueError):
            LOGGER.warning("hydrate_run load_states unavailable", exc_info=True)
            return None

    def _safe_read(label: str, fn: Any) -> Any:
        try:
            return fn(_worker_client())
        except (RuntimeError, requests.RequestException, ValueError):
            LOGGER.warning("hydrate_run %s unavailable", label, exc_info=True)
            return {}

    with ThreadPoolExecutor(max_workers=HYDRATE_WORKERS) as executor:
        f_states = executor.submit(_safe_load_states)
        f_venue = executor.submit(_safe_read, "venue_metrics", lambda c: load_openalex_venue_metrics(prepared, c))
        f_registry = executor.submit(_safe_read, "registry_metrics", lambda c: load_registry_venue_metrics(prepared, c))
        f_oc = executor.submit(_safe_read, "opencitations", lambda c: load_opencitations_states(prepared, c))
        f_s2 = executor.submit(_safe_read, "semantic_scholar", lambda c: load_semantic_scholar_states(prepared, c))
        f_venue_agg = executor.submit(
            _safe_read, "venue_agg", lambda c: _read_cached_kind("venue_agg", sids, c) if sids else {}
        )
        f_extras = executor.submit(
            _safe_read, "paper_extras", lambda c: _read_cached_kind("paper_extras", dois, c) if dois else {}
        )
        states = f_states.result()
        venue_metrics = f_venue.result()
        registry_metrics = f_registry.result()
        oc_states = f_oc.result()
        s2_states = f_s2.result()
        agg_states = f_venue_agg.result()
        extra_states = f_extras.result()

    if states is not None:
        for obs in prepared.get("author_observations") or []:
            aid = str(obs.get("id") or "").rsplit("/", 1)[-1]
            state = states.get(("author", aid))
            if state and state.get("status") == "COMPLETE" and obs.get("provider") == "openalex":
                if not isinstance(obs.get("metrics"), dict):
                    obs["metrics"] = {}
                metrics = obs["metrics"]
                metrics["inventory_status"] = "COMPLETE"
                metrics["works_inventory"] = state["works"]
                metrics["inventory_provider"] = "openalex"
                metrics["inventory_retrieved_at"] = state.get("retrieved_at")
        for paper in prepared.get("papers") or []:
            venue = paper.get("venue_details") or {}
            sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
            state = states.get(("venue", sid))
            if state and state.get("status") == "COMPLETE" and venue.get("provider") == "openalex":
                venue["inventory_status"] = "COMPLETE"
                venue["works_inventory"] = state["works"]
                venue["inventory_provider"] = "openalex"
                venue["inventory_retrieved_at"] = state.get("retrieved_at")

    if registry_metrics:
        for paper in prepared.get("papers") or []:
            venue = paper.get("venue_details") or {}
            for key in ("issn_l", "issn"):
                raw = venue.get(key)
                candidates = raw if isinstance(raw, list) else [raw]
                matched = next(
                    (registry_metrics[issn] for issn in map(normalize_issn, candidates)
                     if issn in registry_metrics),
                    None,
                )
                if matched:
                    venue["registry_metrics"] = matched
                    break
    for paper in prepared.get("papers") or []:
        venue = paper.get("venue_details") or {}
        sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
        metric = venue_metrics.get(sid)
        if metric and venue.get("provider") == "openalex":
            venue["openalex_2yr_mean_citedness"] = metric["metric_value"]
            venue["metric_registry_source"] = "supabase.venue_metric_registry"
            venue["metric_registry_version"] = metric.get("dataset_version")
            venue["metric_registry_hash"] = metric.get("dataset_hash")
        agg = agg_states.get(sid)
        if agg and agg.get("status") == "COMPLETE" and venue.get("provider") == "openalex":
            venue["openalex_aggregates"] = agg

        doi = str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
        oc_state = oc_states.get(doi)
        if oc_state and oc_state.get("status") == "COMPLETE":
            paper["opencitations_metrics"] = oc_state
        s2_state = s2_states.get(doi)
        if s2_state and s2_state.get("status") == "COMPLETE":
            if paper.get("influential_citations") is None:
                paper["influential_citations"] = s2_state.get("influential_citations")
            if paper.get("reference_count") is None:
                paper["reference_count"] = s2_state.get("reference_count")
            ids = paper.setdefault("identifiers", {})
            if s2_state.get("paper_id"):
                ids["semantic_scholar_id"] = ids.get("semantic_scholar_id") or s2_state["paper_id"]
            if s2_state.get("oa_url") and not paper.get("oa_url"):
                paper["oa_url"] = s2_state["oa_url"]
            if isinstance(s2_state.get("author_s2_ids"), list) and s2_state["author_s2_ids"]:
                meta = paper.setdefault("source_metadata", {})
                if not meta.get("author_s2_ids"):
                    meta["author_s2_ids"] = s2_state["author_s2_ids"]
            if s2_state.get("citation_count") is not None:
                observations = paper.setdefault("citation_observations", [])
                if not any(o.get("provider") == "semantic_scholar" for o in observations):
                    observations.append({"provider": "semantic_scholar", "count": s2_state["citation_count"]})
        extra = extra_states.get(doi)
        if extra and extra.get("status") == "COMPLETE":
            if extra.get("pubmed_id"):
                paper.setdefault("identifiers", {}).setdefault("pubmed_id", extra["pubmed_id"])
            if extra.get("icite_metrics") and not paper.get("icite_metrics"):
                paper["icite_metrics"] = extra["icite_metrics"]
            if extra.get("mendeley_metrics") and not paper.get("mendeley_metrics"):
                paper["mendeley_metrics"] = extra["mendeley_metrics"]
            if extra.get("altmetric_metrics") and not paper.get("altmetric_metrics"):
                paper["altmetric_metrics"] = extra["altmetric_metrics"]
    return prepared


from .citation_graph_enrichment import (  # noqa: E402, F401
    MAX_OPENCITATIONS_BYTES,
    _opencitations_dois,
    advance_opencitations,
    advance_semantic_scholar,
    load_opencitations_states,
    load_semantic_scholar_states,
)
