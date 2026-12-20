"""Export the 100% open-license Archipelago F2 canonical bundle for Hugging Face.

Reads ONLY `host_inference/fixtures/archipelago_f2_canonical.sqlite` (zero private
`Library_books` PDFs or copyrighted full text) and writes:
  - archipelago_f2_canonical.sqlite
  - okf_graph.json (35 concepts, 235 open resources, 156 relationships, 423 evidence refs)
  - corpus_manifest.json
  - SHA256SUMS.txt
  - README.md (dataset card)
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
from typing import Any

DEFAULT_DB = Path("host_inference/fixtures/archipelago_f2_canonical.sqlite")
DEFAULT_OUT = Path("/tmp/archipelago_docs_release/canonical_f2")
CHUNK_SIZE_BYTES = 1024 * 1024
NLI_ROUND_DIGITS = 4


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _export_okf_graph(con: sqlite3.Connection) -> dict[str, Any]:
    epoch_row = con.execute(
        "SELECT corpus_epoch_id, epoch_tag, schema_version, created_at "
        "FROM corpus_epochs WHERE status = 'ACTIVE' ORDER BY corpus_epoch_id DESC LIMIT 1"
    ).fetchone()
    epoch_id = int(epoch_row["corpus_epoch_id"]) if epoch_row else 3

    concepts = [
        dict(row)
        for row in con.execute(
            "SELECT concept_id, canonical_name, namespace_domain, definition, is_merged "
            "FROM concepts WHERE is_merged = 0 ORDER BY concept_id"
        ).fetchall()
    ]
    resources = [
        dict(row)
        for row in con.execute(
            """SELECT r.resource_id, r.source_id, r.title, r.resource_type,
                      r.canonical_locator, r.availability_dimension,
                      s.domain, s.spdx_license, s.rights_status, s.modality
               FROM resources r
               JOIN sources s ON r.source_id = s.source_id
               ORDER BY r.resource_id"""
        ).fetchall()
    ]
    q_reasons: dict[str, dict[str, Any]] = {}
    for qr in con.execute(
        "SELECT relationship_id, trigger_reason, action, effective_epoch_id, notes "
        "FROM quarantine_records ORDER BY created_at DESC"
    ).fetchall():
        q_reasons.setdefault(qr["relationship_id"], dict(qr))

    ev_by_rel: dict[str, list[dict[str, Any]]] = {}
    for ev in con.execute(
        """SELECT er.evidence_id, er.relationship_id, er.resource_id, er.source_id,
                  er.stance, er.entailment_prob, er.quote_span, er.page_num, er.section_title,
                  r.title AS source_title, r.canonical_locator, s.spdx_license
           FROM evidence_references er
           LEFT JOIN resources r ON er.resource_id = r.resource_id
           LEFT JOIN sources s ON er.source_id = s.source_id
           ORDER BY er.evidence_id"""
    ).fetchall():
        ev_by_rel.setdefault(ev["relationship_id"], []).append(
            {
                "evidence_id": ev["evidence_id"],
                "resource_id": ev["resource_id"],
                "source_title": ev["source_title"],
                "canonical_locator": ev["canonical_locator"],
                "spdx_license": ev["spdx_license"],
                "stance": ev["stance"],
                "entailment_prob": round(float(ev["entailment_prob"] or 0.0), NLI_ROUND_DIGITS),
                "page_num": ev["page_num"],
                "section_title": ev["section_title"],
                "quote_span": ev["quote_span"],
            }
        )

    relationships: list[dict[str, Any]] = []
    state_counts: dict[str, int] = {}
    for r in con.execute("SELECT * FROM relationships ORDER BY relationship_id").fetchall():
        state = str(r["qualification_state"])
        state_counts[state] = state_counts.get(state, 0) + 1
        qr = q_reasons.get(r["relationship_id"])
        relationships.append(
            {
                "relationship_id": r["relationship_id"],
                "head_concept_id": r["head_concept_id"],
                "tail_concept_id": r["tail_concept_id"],
                "relation_type": r["relation_type"],
                "direction_type": r["direction_type"],
                "qualification_state": state,
                "entailment_score": round(float(r["entailment_score"] or 0.0), NLI_ROUND_DIGITS),
                "contradiction_score": round(float(r["contradiction_score"] or 0.0), NLI_ROUND_DIGITS),
                "poison_risk_score": round(float(r["poison_risk_score"] or 0.0), NLI_ROUND_DIGITS),
                "supporting_source_count": int(r["supporting_source_count"] or 0),
                "quarantine_trigger": qr["trigger_reason"] if qr else None,
                "evidence_references": ev_by_rel.get(r["relationship_id"], []),
            }
        )

    mappings = [
        dict(row)
        for row in con.execute(
            "SELECT concept_id, resource_id, role, mapping_reliability, relevance_score "
            "FROM resource_mappings ORDER BY concept_id, resource_id"
        ).fetchall()
    ]
    passage_count = int(con.execute("SELECT COUNT(*) FROM passages").fetchone()[0])
    evidence_count = int(con.execute("SELECT COUNT(*) FROM evidence_references").fetchone()[0])
    source_count = int(con.execute("SELECT COUNT(*) FROM sources").fetchone()[0])

    return {
        "schema_version": "2.0.0-f2-open-okf",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "corpus_profile": "OPEN_CANONICAL_235_ONLY",
        "private_library_books_included": False,
        "corpus_epoch_id": epoch_id,
        "stats": {
            "sources": source_count,
            "resources": len(resources),
            "passages": passage_count,
            "concepts": len(concepts),
            "relationships_total": len(relationships),
            "verified_active": state_counts.get("VERIFIED_ACTIVE", 0),
            "contested_active": state_counts.get("CONTESTED_ACTIVE", 0),
            "reversibly_quarantined": state_counts.get("REVERSIBLY_QUARANTINED", 0),
            "evidence_references": evidence_count,
            "resource_mappings": len(mappings),
        },
        "nodes": {
            "concepts": concepts,
            "resources": resources,
        },
        "edges": {
            "relationships": relationships,
            "resource_mappings": mappings,
        },
    }


def _write_readme(stats: dict[str, int], epoch_id: int, out_dir: Path) -> None:
    text = f"""---
license: cc-by-4.0
pretty_name: Archipelago F2 Canonical Open OKF Bundle (SIGIR 2027)
tags:
  - knowledge-graph
  - rag
  - provenance
  - sigir-2027
  - open-knowledge-format
---

# Archipelago F2 — Open Canonical OKF Bundle (`canonical_f2/`)

100% open-license canonical bundle powering the **Archipelago F2** SIGIR 2027 demonstration
(`https://archipelago-sigir.vercel.app/demo`).

**S1 Copyright Compliance:** Zero private or copyrighted `Library_books` PDFs or full text are included.
All records derive strictly from open-license sources and metadata-only catalog fixtures.

## Verified Canonical Counts (Active `CorpusEpoch #{epoch_id}`)

| Metric | Count |
|---|---:|
| Open Sources / Resources | `{stats['sources']}` |
| Passages | `{stats['passages']}` |
| Active Concepts | `{stats['concepts']}` |
| Relationships Total | `{stats['relationships_total']}` |
| — `VERIFIED_ACTIVE` | `{stats['verified_active']}` |
| — `CONTESTED_ACTIVE` | `{stats['contested_active']}` |
| — `REVERSIBLY_QUARANTINED` | `{stats['reversibly_quarantined']}` |
| Evidence References | `{stats['evidence_references']}` |
| Concept ↔ Resource Mappings | `{stats['resource_mappings']}` |

## Files

- `archipelago_f2_canonical.sqlite` — ACID single-source-of-truth SQLite database (`CorpusEpoch #{epoch_id}`)
- `okf_graph.json` — Portable JSON OKF graph (concepts, open resources, typed edges, evidence quotes, quarantine triggers, SPDX licenses)
- `corpus_manifest.json` — Release metadata & counts
- `SHA256SUMS.txt` — Integrity checksums
"""
    (out_dir / "README.md").write_text(text, encoding="utf-8")


def export_bundle(db_path: Path, out_dir: Path) -> dict[str, Any]:
    """Export canonical SQLite + OKF JSON + manifest + SHA256SUMS + README."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dst_db = out_dir / "archipelago_f2_canonical.sqlite"
    shutil.copy2(db_path, dst_db)

    con = sqlite3.connect(str(dst_db))
    con.row_factory = sqlite3.Row
    try:
        graph = _export_okf_graph(con)
    finally:
        con.close()

    okf_path = out_dir / "okf_graph.json"
    okf_path.write_text(json.dumps(graph, indent=2), encoding="utf-8")
    _write_readme(graph["stats"], int(graph["corpus_epoch_id"]), out_dir)

    manifest = {
        "schema_version": "2.0.0-f2-open-okf",
        "repo_id": "Prataykarali/Archipelago_docs",
        "path_in_repo": "canonical_f2",
        "generated_at_utc": graph["generated_at_utc"],
        "corpus_epoch_id": graph["corpus_epoch_id"],
        "private_library_books_included": False,
        "stats": graph["stats"],
    }
    manifest_path = out_dir / "corpus_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    files = sorted(p for p in out_dir.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt")
    sums = [f"{_sha256_file(p)}  {p.name}" for p in files]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Export open canonical F2 OKF bundle.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    manifest = export_bundle(args.db, args.out)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
