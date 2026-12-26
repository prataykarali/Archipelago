"""Client-carried ephemeral governance state helpers for stateless serverless hosts.

Encodes `{epoch, preset, overrides}` validated against the canonical Base #3 relationship
table and the finalized Round-6 dual-annotator curated manifest so `/chat` and
`/graph?mode=f2` stay synchronized across unshared Lambda instances.
"""

from __future__ import annotations

import json
from pathlib import Path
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
ALLOWED_PRESETS = frozenset({"base_3", "curated_r6"})
DEFAULT_PRESET = "base_3"
SAFE_REL_ID_RE = re.compile(r"^rel_[a-f0-9]{8,32}$")
EPOCH_TAG_HEX_BYTES = 3
CURATED_MANIFEST_PATH = (
    Path(__file__).resolve().parents[1] / "fixtures" / "curated_snapshot_manifest_round6.json"
)
_CACHED_CURATED_QUARANTINE_IDS: frozenset[str] | None = None

StateFingerprint = tuple[int, str, tuple[tuple[str, str], ...]]


def load_curated_r6_quarantine_ids() -> frozenset[str]:
    """Return the 97 relationship IDs quarantined by the finalized Round-6 curated manifest."""
    global _CACHED_CURATED_QUARANTINE_IDS
    if _CACHED_CURATED_QUARANTINE_IDS is None:
        if CURATED_MANIFEST_PATH.is_file():
            data = json.loads(CURATED_MANIFEST_PATH.read_text(encoding="utf-8"))
            _CACHED_CURATED_QUARANTINE_IDS = frozenset(
                str(x) for x in data.get("quarantine_nonvalid_active_ids", []) if SAFE_REL_ID_RE.fullmatch(str(x))
            )
        else:
            _CACHED_CURATED_QUARANTINE_IDS = frozenset()
    return _CACHED_CURATED_QUARANTINE_IDS


def preset_base_states(canonical_states: dict[str, str], preset: str) -> dict[str, str]:
    """Overlay the selected snapshot preset onto canonical Base #3 relationship states."""
    if preset != "curated_r6":
        return dict(canonical_states)
    quar_ids = load_curated_r6_quarantine_ids()
    return {
        rid: ("REVERSIBLY_QUARANTINED" if rid in quar_ids else base_state)
        for rid, base_state in canonical_states.items()
    }


def default_ephemeral_state(preset: str = DEFAULT_PRESET) -> dict[str, Any]:
    """Return the clean ephemeral state payload for the given snapshot preset."""
    norm_preset = preset if preset in ALLOWED_PRESETS else DEFAULT_PRESET
    out: dict[str, Any] = {"epoch": CANONICAL_EPOCH_SEED, "overrides": {}}
    if norm_preset != DEFAULT_PRESET:
        out["preset"] = norm_preset
    return out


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
    raw_preset = parsed.get("preset", DEFAULT_PRESET)
    preset = str(raw_preset) if isinstance(raw_preset, str) and raw_preset in ALLOWED_PRESETS else DEFAULT_PRESET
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
    result: dict[str, Any] = {"epoch": epoch, "overrides": overrides}
    if preset != DEFAULT_PRESET:
        result["preset"] = preset
    return result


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
    raw_preset = state.get("preset", DEFAULT_PRESET)
    preset = str(raw_preset) if raw_preset in ALLOWED_PRESETS else DEFAULT_PRESET
    return (int(state["epoch"]), preset, tuple(sorted((str(k), str(v)) for k, v in overrides.items())))


def load_canonical_rel_states(con: sqlite3.Connection) -> dict[str, str]:
    """Read the baseline relationship_id -> qualification_state mapping."""
    rows = con.execute("SELECT relationship_id, qualification_state FROM relationships").fetchall()
    return {str(row["relationship_id"]): str(row["qualification_state"]) for row in rows}


def compute_overrides(
    con: sqlite3.Connection,
    canonical_states: dict[str, str],
    preset: str = DEFAULT_PRESET,
) -> dict[str, str]:
    """Return relationship qualification states that currently differ from the active preset baseline."""
    baseline = preset_base_states(canonical_states, preset)
    current = load_canonical_rel_states(con)
    return {
        rid: state
        for rid, state in current.items()
        if rid in baseline and state != baseline[rid]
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

    tag = f"demo_rev_{epoch_id}_{secrets.token_hex(EPOCH_TAG_HEX_BYTES)}"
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
    """Materialize preset baseline + overrides into `con` without deleting quarantine_records."""
    epoch = max(CANONICAL_EPOCH_SEED, min(MAX_EPHEMERAL_EPOCH, int(state["epoch"])))
    raw_preset = state.get("preset", DEFAULT_PRESET)
    preset = str(raw_preset) if raw_preset in ALLOWED_PRESETS else DEFAULT_PRESET
    baseline = preset_base_states(canonical_states, preset)
    raw_overrides = state.get("overrides") or {}
    filtered_overrides = {
        str(rid): str(val)
        for rid, val in raw_overrides.items()
        if rid in baseline and val in ALLOWED_OVERRIDE_STATES
    }
    desired = {
        rid: filtered_overrides.get(rid, base_state)
        for rid, base_state in baseline.items()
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
    activate_epoch_row(
        cur,
        epoch,
        CANONICAL_EPOCH_SEED,
        "Curated Snapshot (Round-6 Audit)" if preset == "curated_r6" else "Automated Snapshot (Base #3)",
    )
    con.commit()
    result: dict[str, Any] = {"epoch": epoch, "overrides": filtered_overrides}
    if preset != DEFAULT_PRESET:
        result["preset"] = preset
    return result
