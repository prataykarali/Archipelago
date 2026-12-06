"""Import a permitted venue metric dataset into the production registry.

The deployed application never reads a CSV from a developer machine. It reads
`public.venue_metric_registry` through the service role, so the same ISSN lookup
runs locally and on the blue deployment.

Usage (service credentials must be present in the environment):

    SUPABASE_URL=... SUPABASE_SECRET_KEY=... python scripts/import_venue_metrics.py \
        --csv scimagojr_2024.csv --provider scimago --year 2024 \
        --source-url https://www.scimagojr.com/journalrank.php?year=2024 \
        --license "SCImago: non-commercial use with attribution" \
        --issn-col "Issn" --title-col "Title" \
        --metric "SJR=SJR" --metric "SNIP=SNIP" --metric "CiteScore=CiteScore"

Rows are upserted on (provider, source_id, reporting_year, subject_category,
metric_name), so re-running an import is idempotent. Each row stores the dataset
version, a per-row checksum, the retrieval timestamp and the rights statement.
"""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
import re
import sys
from typing import Any

import requests

REGISTRY_PATH = "/rest/v1/venue_metric_registry"
BATCH_SIZE = 200
TIMEOUT_SECONDS = 30
ISSN_RE = re.compile(r"^(\d{4})-?(\d{3}[\dXx])$")
QUARTILE_RE = re.compile(r"Q([1-4])", re.IGNORECASE)


def _normalize_issn(raw: str) -> str | None:
    """Return a canonical hyphenated ISSN, or None when the cell is unusable."""
    match = ISSN_RE.match((raw or "").strip())
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2).upper()}"


def _number(raw: str) -> float | None:
    """Parse a provider metric cell without inventing a zero."""
    text = (raw or "").strip().replace(",", ".")
    if not text or text.casefold() in {"-", "n/a", "na", "null", "none"}:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    value = float(match.group(0))
    return value if value >= 0 else None


def _quartile(raw: str) -> float | None:
    match = QUARTILE_RE.search(raw or "")
    return float(match.group(1)) if match else None


def _metric_names(specs: list[str]) -> list[tuple[str, str]]:
    parsed: list[tuple[str, str]] = []
    for spec in specs:
        name, _, column = spec.partition("=")
        if not name.strip() or not column.strip():
            raise SystemExit(f"invalid --metric '{spec}'; expected 'Metric Name=CSV Column'")
        parsed.append((name.strip(), column.strip()))
    return parsed


def _rows(
    path: str,
    provider: str,
    year: int,
    source_url: str,
    license_text: str,
    issn_col: str,
    title_col: str,
    category_col: str | None,
    metrics: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    dataset_version = f"{provider}-{year}"
    retrieved_at = datetime.now(UTC).isoformat()
    rows: list[dict[str, Any]] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.DictReader(handle, delimiter=delimiter)
        for record in reader:
            issn = _normalize_issn(record.get(issn_col) or "")
            title = (record.get(title_col) or "").strip()
            if not issn or not title:
                continue
            category = (record.get(category_col) or "").strip() if category_col else ""
            for metric_name, column in metrics:
                raw = record.get(column) or ""
                value = _quartile(raw) if "quartile" in metric_name.casefold() else _number(raw)
                if value is None:
                    continue
                identity = {
                    "provider": provider,
                    "source_id": issn,
                    "issn": issn,
                    "issn_l": issn,
                    "venue_name": title,
                    "reporting_year": year,
                    "subject_category": category,
                    "metric_name": metric_name,
                    "metric_value": value,
                    "source_url": source_url,
                    "dataset_version": dataset_version,
                }
                digest = sha256(
                    json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest()
                rows.append(
                    {
                        **identity,
                        "dataset_hash": digest,
                        "retrieved_at": retrieved_at,
                        "rights_metadata": {
                            "license": license_text,
                            "reference": source_url,
                        },
                    }
                )
    return rows


def _endpoint() -> tuple[str, dict[str, str]]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (
        os.getenv("SUPABASE_SECRET_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    if not url or not key or key == "[SENSITIVE]":
        raise SystemExit(
            "SUPABASE_URL and a real SUPABASE_SECRET_KEY are required in this shell."
        )
    return f"{url}{REGISTRY_PATH}", {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--license", required=True)
    parser.add_argument("--issn-col", default="Issn")
    parser.add_argument("--title-col", default="Title")
    parser.add_argument("--category-col", default=None)
    parser.add_argument("--metric", action="append", default=[], required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    metrics = _metric_names(args.metric)
    rows = _rows(
        args.csv,
        args.provider,
        args.year,
        args.source_url,
        args.license,
        args.issn_col,
        args.title_col,
        args.category_col,
        metrics,
    )
    if not rows:
        print("No importable rows: check the ISSN and metric column names.", file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"Would upsert {len(rows)} rows; first row: {rows[0]}")
        return 0
    endpoint, headers = _endpoint()
    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start : start + BATCH_SIZE]
        response = requests.post(
            endpoint,
            params={
                "on_conflict": (
                    "provider,source_id,reporting_year,subject_category,metric_name"
                )
            },
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            json=batch,
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code >= 400:
            print(f"Import failed at row {start}: {response.text[:400]}", file=sys.stderr)
            return 1
        print(f"Upserted {start + len(batch)}/{len(rows)} rows")
    print(f"Imported {len(rows)} venue metric observations from {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
