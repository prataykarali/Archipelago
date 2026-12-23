"""Client-carried ephemeral governance state helpers for stateless serverless hosts.

Encodes `{epoch, overrides}` validated against the canonical Epoch #3 relationship
table so `/chat` and `/graph?mode=f2` stay synchronized across unshared Lambda instances
without weakening local API / pytest backwards compatibility.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from typing import Any
import urllib.parse

CANONICAL_EPOCH_SEED = 3
MAX_EPHEMERAL_EPOCH = 1000
MAX_EPHEMERAL_BYTES = 4096
MAX_EPHEMERAL_OVERRIDES = 64
EPHEMERAL_STATE_HEADER = "X-F2-State"
EPHEMERAL_STATE_COOKIE = "f2_ephemeral_state"
ALLOWED_OVERRIDE_STATES = frozenset({"VERIFIED_ACTIVE", "REVERSIBLY_QUARANTINED"})
SAFE_REL_ID_RE = re.compile(r"^rel_[a-f0-9]{8,32}$")
EPOCH_TAG_HEX_BYTES = 3

StateFingerprint = tuple[int, tuple[tuple[str, str], ...]]


def default_ephemeral_state() -> dict[str, Any]:
    """Return the canonical clean Epoch #3 ephemeral state payload."""
    return {"epoch": CANONICAL_EPOCH_SEED, "overrides": {}}


def _parse_single_payload(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    candidate = raw.strip()
    if not candidate or len(candidate.encode("utf-8")) > MAX_EPHEMERAL_BYTES:
        return None
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        try:
            decoded = urllib.parse.unquote(candidate)
            if len(decoded.encode("utf-8")) > MAX_EPHEMERAL_BYTES:
                return None
            parsed = json.loads(decoded)
        except json.JSONDecodeError:
            return None
    if not isinstance(parsed, dict):
        return None
    raw_epoch = parsed.get("epoch", CANONICAL_EPOCH_SEED)
    if isinstance(raw_epoch, bool) or not isinstance(raw_epoch, int):
        return None
    epoch = max(CANONICAL_EPOCH_SEED, min(MAX_EPHEMERAL_EPOCH, raw_epoch))
    raw_overrides = parsed.get("overrides", {})
    if raw_overrides is None:
        raw_overrides = {}
    if not isinstance(raw_overrides, dict):
        return None
    overrides: dict[str, str] = {}
    for key, val in raw_overrides.items():
        if len(overrides) >= MAX_EPHEMERAL_OVERRIDES:
            break
        if isinstance(key, str) and SAFE_REL_ID_RE.fullmatch(key) and val in ALLOWED_OVERRIDE_STATES:
            overrides[key] = str(val)
    return {"epoch": epoch, "overrides": overrides}


def parse_ephemeral_state(raw_header: str | None, raw_cookie: str | None) -> dict[str, Any] | None:
    """Parse ephemeral state from `X-F2-State` header (preferred) or cookie fallback."""
    from_header = _parse_single_payload(raw_header)
    if from_header is not None:
        return from_header
    return _parse_single_payload(raw_cookie)


def serialize_cookie_state(state: dict[str, Any]) -> str:
    """Serialize ephemeral state as a URL-encoded compact JSON cookie value."""
    payload = json.dumps(state, separators=(",", ":"), sort_keys=True)
    return urllib.parse.quote(payload, safe="")


def state_fingerprint(state: dict[str, Any]) -> StateFingerprint:
    """Return a deterministic hashable fingerprint for an ephemeral state dict."""
    overrides = state.get("overrides") or {}
    return (int(state["epoch"]), tuple(sorted((str(k), str(v)) for k, v in overrides.items())))


def load_canonical_rel_states(con: sqlite3.Connection) -> dict[str, str]:
    """Read the baseline relationship_id -> qualification_state mapping."""
    rows = con.execute("SELECT relationship_id, qualification_state FROM relationships").fetchall()
    return {str(row["relationship_id"]): str(row["qualification_state"]) for row in rows}


def compute_overrides(con: sqlite3.Connection, canonical_states: dict[str, str]) -> dict[str, str]:
    """Return relationship qualification states that currently differ from canonical Epoch #3."""
    current = load_canonical_rel_states(con)
    return {
        rid: state
        for rid, state in current.items()
        if rid in canonical_states and state != canonical_states[rid]
    }


def _epoch_exists(cur: sqlite3.Cursor, epoch_id: int) -> bool:
    row = cur.execute(
        "SELECT 1 FROM corpus_epochs WHERE corpus_epoch_id = ? LIMIT 1",
        (epoch_id,),
    ).fetchone()
    return row is not None


def activate_epoch_row(
    cur: sqlite3.Cursor,
    epoch_id: int,
    parent_epoch_id: int | None,
    notes: str,
) -> None:
    """Mark `epoch_id` as the sole ACTIVE corpus_epochs row with FK-safe parent & unique tag."""
    cur.execute("UPDATE corpus_epochs SET status = 'SUPERSEDED' WHERE status = 'ACTIVE'")
    safe_parent: int | None = None
    if parent_epoch_id is not None and parent_epoch_id != epoch_id and _epoch_exists(cur, parent_epoch_id):
        safe_parent = parent_epoch_id
    elif epoch_id != CANONICAL_EPOCH_SEED and _epoch_exists(cur, CANONICAL_EPOCH_SEED):
        safe_parent = CANONICAL_EPOCH_SEED

    if _epoch_exists(cur, epoch_id):
        cur.execute(
            "UPDATE corpus_epochs SET status = 'ACTIVE', published_at = datetime('now'), "
            "parent_epoch_id = ?, notes = ? WHERE corpus_epoch_id = ?",
            (safe_parent, notes, epoch_id),
        )
        return

    tag = f"demo_epoch_{epoch_id}_{secrets.token_hex(EPOCH_TAG_HEX_BYTES)}"
    cur.execute(
        "INSERT INTO corpus_epochs("
        "corpus_epoch_id, epoch_tag, status, schema_version, created_at, published_at, parent_epoch_id, notes"
        ") VALUES (?, ?, 'ACTIVE', '2.0.0-f2', datetime('now'), datetime('now'), ?, ?)",
        (epoch_id, tag, safe_parent, notes),
    )


def apply_ephemeral_state(
    con: sqlite3.Connection,
    canonical_states: dict[str, str],
    state: dict[str, Any],
) -> dict[str, Any]:
    """Materialize canonical Epoch #3 + overrides into `con` without deleting quarantine_records."""
    epoch = max(CANONICAL_EPOCH_SEED, min(MAX_EPHEMERAL_EPOCH, int(state["epoch"])))
    raw_overrides = state.get("overrides") or {}
    filtered_overrides = {
        str(rid): str(val)
        for rid, val in raw_overrides.items()
        if rid in canonical_states and val in ALLOWED_OVERRIDE_STATES
    }
    desired = {
        rid: filtered_overrides.get(rid, base_state)
        for rid, base_state in canonical_states.items()
    }
    current = load_canonical_rel_states(con)
    cur = con.cursor()
    for rid, target_state in desired.items():
        if current.get(rid) != target_state:
            cur.execute(
                "UPDATE relationships SET qualification_state = ?, updated_at = datetime('now') "
                "WHERE relationship_id = ?",
                (target_state, rid),
            )
    activate_epoch_row(cur, epoch, CANONICAL_EPOCH_SEED, "Client-synced ephemeral state")
    con.commit()
    return {"epoch": epoch, "overrides": filtered_overrides}
