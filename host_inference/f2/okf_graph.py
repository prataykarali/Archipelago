"""Cytoscape-ready OKF Concept <-> Open Resource graph slice builder for Archipelago F2."""

from __future__ import annotations

import sqlite3
from typing import Any

from f2.inference.live_llm import normalize_open_url
from f2.inference.orchestrator import classify_quarantine_reason
from f2.storage.schema import get_active_epoch_id

CANONICAL_EPOCH_SEED = 3
MAX_GRAPH_NODES = 120
MAX_RESOURCES_PER_CONCEPT = 3
NLI_ROUND_DIGITS = 4
SUMMARY_CHAR_LIMIT = 320


def build_okf_graph_slice(
    con: sqlite3.Connection,
    *,
    session_id: str,
    focus_concept: str | None = None,
    domain_filter: str | None = None,
    include_quarantined: bool = True,
    max_nodes: int = MAX_GRAPH_NODES,
) -> dict[str, Any]:
    """Return a Cytoscape-ready Concept <-> Open Resource OKF graph with full provenance."""
    epoch_id = get_active_epoch_id(con) or CANONICAL_EPOCH_SEED
    concepts = {
        r["concept_id"]: dict(r)
        for r in con.execute(
            "SELECT concept_id, canonical_name, namespace_domain, definition FROM concepts WHERE is_merged = 0"
        ).fetchall()
    }
    if domain_filter:
        df_low = domain_filter.strip().lower()
        keep_cids = {
            cid for cid, c in concepts.items() if df_low in str(c["namespace_domain"]).lower()
        }
    else:
        keep_cids = set(concepts.keys())

    focus_cid: str | None = None
    if focus_concept:
        fc_low = focus_concept.strip().lower()
        for cid, c in concepts.items():
            if cid == focus_concept or fc_low in str(c["canonical_name"]).lower():
                focus_cid = cid
                break

    rels = [dict(r) for r in con.execute("SELECT * FROM relationships").fetchall()]
    if focus_cid:
        nbrs = {focus_cid}
        for r in rels:
            if r["head_concept_id"] == focus_cid or r["tail_concept_id"] == focus_cid:
                nbrs.add(r["head_concept_id"])
                nbrs.add(r["tail_concept_id"])
        keep_cids &= nbrs

    ev_by_rel: dict[str, dict[str, Any]] = {}
    for ev in con.execute(
        """SELECT er.relationship_id, er.resource_id, COALESCE(er.quote_span, p.text) AS quote,
                  COALESCE(er.page_num, p.page_num) AS page_num,
                  COALESCE(er.section_title, p.section_title) AS section_title,
                  r.source_id, r.title AS source_title, r.canonical_locator, r.resource_type,
                  s.spdx_license AS license_spdx
           FROM evidence_references er
           LEFT JOIN passages p ON er.passage_id = p.passage_id
           LEFT JOIN resources r ON er.resource_id = r.resource_id
           LEFT JOIN sources s ON r.source_id = s.source_id"""
    ).fetchall():
        ev_by_rel.setdefault(ev["relationship_id"], dict(ev))

    q_reasons: dict[str, str] = {}
    q_triggers: dict[str, str] = {}
    for qr in con.execute(
        "SELECT relationship_id, trigger_reason, notes FROM quarantine_records "
        "WHERE action = 'QUARANTINED' ORDER BY created_at ASC"
    ).fetchall():
        rid = qr["relationship_id"]
        trig = str(qr["trigger_reason"] or "")
        if rid not in q_triggers or (q_triggers[rid] == "CURATOR_MANUAL_QUARANTINE" and trig != "CURATOR_MANUAL_QUARANTINE"):
            q_triggers[rid] = trig
            q_reasons[rid] = f"{trig}: {qr['notes'] or ''}".strip(": ")

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    added_nodes: set[str] = set()
    for cid in sorted(keep_cids):
        c = concepts[cid]
        nodes.append(
            {
                "data": {
                    "id": cid,
                    "label": c["canonical_name"],
                    "node_type": "concept",
                    "domain": c["namespace_domain"],
                    "definition": (c.get("definition") or "")[:SUMMARY_CHAR_LIMIT],
                    "is_focus": cid == focus_cid,
                }
            }
        )
        added_nodes.add(cid)

    quarantined_visible = 0
    active_visible = 0
    for r in rels:
        u, v = r["head_concept_id"], r["tail_concept_id"]
        if u not in keep_cids or v not in keep_cids:
            continue
        state = r["qualification_state"]
        if state == "REVERSIBLY_QUARANTINED":
            if not include_quarantined:
                continue
            quarantined_visible += 1
        else:
            active_visible += 1
        ev = ev_by_rel.get(r["relationship_id"], {})
        src_id = ev.get("source_id") or ""
        orig_trig = q_triggers.get(r["relationship_id"], "")
        q_cat, q_lbl = (
            classify_quarantine_reason(orig_trig, src_id)
            if state == "REVERSIBLY_QUARANTINED"
            else ("ACTIVE", "Active screened link")
        )
        edges.append(
            {
                "data": {
                    "id": r["relationship_id"],
                    "source": u,
                    "target": v,
                    "relation_type": r["relation_type"],
                    "qualification_state": state,
                    "entailment_score": round(
                        float(r.get("entailment_score") or 0.0), NLI_ROUND_DIGITS
                    ),
                    "contradiction_score": round(
                        float(r.get("contradiction_score") or 0.0), NLI_ROUND_DIGITS
                    ),
                    "supporting_source_count": int(r.get("supporting_source_count") or 0),
                    "evidence_quote": (ev.get("quote") or "")[:SUMMARY_CHAR_LIMIT],
                    "resource_id": ev.get("resource_id") or "",
                    "source_id": src_id,
                    "source_title": ev.get("source_title") or "",
                    "canonical_locator": normalize_open_url(ev.get("canonical_locator") or ""),
                    "license_spdx": ev.get("license_spdx") or "",
                    "page_num": ev.get("page_num"),
                    "trigger_reason": orig_trig,
                    "quarantine_category": q_cat,
                    "quarantine_label": q_lbl,
                    "quarantine_reason": q_reasons.get(r["relationship_id"], ""),
                }
            }
        )

    if max_nodes > len(nodes) and keep_cids:
        placeholders = ",".join("?" for _ in keep_cids)
        rm_rows = con.execute(
            f"""SELECT rm.concept_id, r.resource_id, r.title, r.resource_type,
                       r.canonical_locator, s.spdx_license AS license_spdx, s.domain
                FROM resource_mappings rm
                JOIN resources r ON rm.resource_id = r.resource_id
                JOIN sources s ON r.source_id = s.source_id
                WHERE rm.concept_id IN ({placeholders})
                ORDER BY r.resource_type ASC, r.title ASC""",
            tuple(keep_cids),
        ).fetchall()
        per_concept: dict[str, int] = {}
        for row in rm_rows:
            cid, rid = row["concept_id"], row["resource_id"]
            if per_concept.get(cid, 0) >= MAX_RESOURCES_PER_CONCEPT:
                continue
            if rid not in added_nodes:
                if len(nodes) >= max_nodes:
                    continue
                nodes.append(
                    {
                        "data": {
                            "id": rid,
                            "label": str(row["title"])[:64],
                            "full_title": str(row["title"]),
                            "node_type": "resource",
                            "modality": row["resource_type"],
                            "domain": row["domain"],
                            "canonical_locator": normalize_open_url(row["canonical_locator"] or ""),
                            "license_spdx": row["license_spdx"] or "OPEN",
                        }
                    }
                )
                added_nodes.add(rid)
            edges.append(
                {
                    "data": {
                        "id": f"link_{cid}_{rid}",
                        "source": cid,
                        "target": rid,
                        "relation_type": "SUPPORTED_BY",
                        "qualification_state": "RESOURCE_LINK",
                        "canonical_locator": normalize_open_url(row["canonical_locator"] or ""),
                        "license_spdx": row["license_spdx"] or "OPEN",
                    }
                }
            )
            per_concept[cid] = per_concept.get(cid, 0) + 1

    return {
        "session_id": session_id,
        "corpus_epoch_id": epoch_id,
        "focus_concept": concepts[focus_cid]["canonical_name"] if focus_cid else None,
        "counts": {
            "nodes": len(nodes),
            "edges": len(edges),
            "active_relationships": active_visible,
            "quarantined_relationships": quarantined_visible,
            "domains": sorted({str(c["namespace_domain"]) for c in concepts.values()}),
        },
        "elements": {"nodes": nodes, "edges": edges},
    }
