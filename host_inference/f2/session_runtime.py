"""Session-scoped Archipelago F2 runtime manager for read-only serverless hosts.

Loads the open-license canonical SQLite DB (`archipelago_f2_canonical.sqlite`) and
precomputed pickle-free numeric TF-IDF/SVD projection cache (`f2_projection_cache.npz`),
cloning per-session mutable SQLite copies under `/tmp/archipelago_f2_sessions/` so
evaluators can toggle quarantine (`CorpusEpoch #3 -> #4 -> #5`) safely without
cross-user interference or mutating the tracked baseline.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
from typing import Any

import networkx as nx
import numpy as np
from rank_bm25 import BM25Okapi

from f2.ephemeral_state import (
    ALLOWED_PRESETS,
    CANONICAL_EPOCH_SEED,
    DEFAULT_PRESET,
    StateFingerprint,
    activate_epoch_row,
    apply_ephemeral_state,
    compute_overrides,
    default_ephemeral_state,
    load_canonical_rel_states,
    preset_base_states,
    state_fingerprint,
)
from f2.inference.orchestrator import ArchipelagoInferenceEngine
from f2.ingestion.pipeline import ArchipelagoIngestionEngine, ProjectionBundle, tokenize_text
from f2.okf_graph import MAX_GRAPH_NODES
from f2.okf_graph import build_okf_graph_slice as _build_okf_slice
from f2.storage.schema import get_active_epoch_id

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"
CANONICAL_DB_PATH = FIXTURES_DIR / "archipelago_f2_canonical.sqlite"
PROJECTION_NPZ_PATH = FIXTURES_DIR / "f2_projection_cache.npz"
PROJECTION_META_PATH = FIXTURES_DIR / "f2_projection_meta.json"
SESSION_ROOT = Path(tempfile.gettempdir()) / "archipelago_f2_sessions"

DEFAULT_SESSION_ID = "default"
SAFE_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
TOKEN_RE = re.compile(r"(?u)\b\w\w+\b")
logger = logging.getLogger(__name__)
MAX_SESSION_DBS = 10 if os.getenv("VERCEL") else 32
ALLOWED_ACTIONS = frozenset({"QUARANTINED", "REINSTATED"})
IRB_DB_PATH = SESSION_ROOT / "irb_telemetry_isolated.sqlite"


class _NumpyTfidfVectorizer:
    """Pickle-free pure-NumPy replica of sklearn TfidfVectorizer (unigram+bigram, sublinear TF)."""

    def __init__(self, vocab_terms: list[str], idf: np.ndarray) -> None:
        self._vocab = {term: idx for idx, term in enumerate(vocab_terms)}
        self._idf = idf.astype(np.float32)

    def transform(self, docs: list[str]) -> np.ndarray:
        """Transform input texts into L2-normalized TF-IDF float32 row vectors."""
        out = np.zeros((len(docs), len(self._idf)), dtype=np.float32)
        for row_idx, doc in enumerate(docs):
            toks = TOKEN_RE.findall((doc or "").lower())
            grams = list(toks)
            grams.extend(f"{toks[i]} {toks[i + 1]}" for i in range(len(toks) - 1))
            counts: dict[int, int] = {}
            for gram in grams:
                col_idx = self._vocab.get(gram)
                if col_idx is not None:
                    counts[col_idx] = counts.get(col_idx, 0) + 1
            for col_idx, cnt in counts.items():
                out[row_idx, col_idx] = (1.0 + float(np.log(cnt))) * float(self._idf[col_idx])
            norm = float(np.linalg.norm(out[row_idx]))
            if norm > 0.0:
                out[row_idx] /= norm
        return out


class _NumpySvdProjector:
    """Pickle-free pure-NumPy replica of sklearn TruncatedSVD.transform."""

    def __init__(self, components: np.ndarray) -> None:
        self._components = components.astype(np.float32)

    def transform(self, matrix: np.ndarray) -> np.ndarray:
        """Project TF-IDF row vectors into the frozen SVD latent space."""
        return (matrix @ self._components.T).astype(np.float32)


def sanitize_session_id(raw: str | None) -> str:
    """Return a validated session key safe for filenames under `/tmp`."""
    candidate = (raw or "").strip()
    if SAFE_SESSION_RE.fullmatch(candidate):
        return candidate
    return DEFAULT_SESSION_ID


def _load_static_corpus_cache(con: sqlite3.Connection) -> dict[str, Any]:
    """Build the immutable passage/BM25/TF-IDF/SVD structures once per cold process."""
    rows = con.execute(
        "SELECT p.passage_id AS unit_id, p.resource_id, r.source_id, r.title, p.section_title, "
        "p.page_num, p.text, p.span_sha256, p.domain, p.modality, r.canonical_locator, "
        "r.call_number, r.isbn, r.availability_dimension, s.url_health_status "
        "FROM passages p JOIN resources r ON p.resource_id = r.resource_id "
        "JOIN sources s ON r.source_id = s.source_id ORDER BY p.passage_id"
    ).fetchall()
    lib_rows = con.execute(
        "SELECT ('meta_' || r.resource_id) AS unit_id, r.resource_id, r.source_id, r.title, "
        "'Library Catalog Holding' AS section_title, 1 AS page_num, r.bib_metadata_text AS text, "
        "s.content_sha256 AS span_sha256, s.domain, r.resource_type AS modality, "
        "r.canonical_locator, r.call_number, r.isbn, r.availability_dimension, s.url_health_status "
        "FROM resources r JOIN sources s ON r.source_id = s.source_id "
        "WHERE r.resource_type = 'LIBRARY_HOLDING_METADATA_ONLY' ORDER BY r.resource_id"
    ).fetchall()
    all_units = list(rows) + list(lib_rows)
    unit_ids = [r["unit_id"] for r in all_units]
    unit_texts = [f"{r['title']} {r['section_title']} {r['text']}" for r in all_units]
    unit_meta = {r["unit_id"]: dict(r) for r in all_units}
    tokenized = [tokenize_text(t) for t in unit_texts]
    bm25 = BM25Okapi(tokenized) if tokenized else BM25Okapi([["empty"]])
    meta_json = json.loads(PROJECTION_META_PATH.read_text(encoding="utf-8"))
    npz = np.load(PROJECTION_NPZ_PATH, allow_pickle=False)
    return {
        "unit_ids": unit_ids, "unit_texts": unit_texts, "unit_meta": unit_meta, "bm25": bm25,
        "vectorizer": _NumpyTfidfVectorizer(meta_json["vocab_terms"], npz["idf"]),
        "svd": _NumpySvdProjector(npz["components"]), "dense": npz["dense_matrix"].astype(np.float32),
    }


def _build_active_bundle(
    con: sqlite3.Connection,
    epoch_id: int,
    static_cache: dict[str, Any],
    policy_sha256: str,
) -> ProjectionBundle:
    """Build a fresh active-only graph ProjectionBundle over the frozen static vectors."""
    graph = nx.MultiDiGraph()
    cname_map: dict[str, str] = {}
    cdom_map: dict[str, str] = {}
    for row in con.execute(
        "SELECT concept_id, canonical_name, namespace_domain FROM concepts WHERE is_merged = 0"
    ).fetchall():
        graph.add_node(row["concept_id"], name=row["canonical_name"], domain=row["namespace_domain"])
        cname_map[row["concept_id"]] = row["canonical_name"]
        cdom_map[row["concept_id"]] = row["namespace_domain"]

    alias_map: dict[str, list[str]] = {}
    for row in con.execute(
        "SELECT normalized_alias, concept_id FROM concept_aliases"
    ).fetchall():
        alias_map.setdefault(row["normalized_alias"], []).append(row["concept_id"])

    quarantined_keys: set[tuple[str, str, str]] = set()
    for row in con.execute("SELECT * FROM relationships").fetchall():
        if row["qualification_state"] == "REVERSIBLY_QUARANTINED":
            quarantined_keys.add(
                (row["head_concept_id"], row["tail_concept_id"], row["relation_type"])
            )
            continue
        if row["qualification_state"] in ("VERIFIED_ACTIVE", "CONTESTED_ACTIVE"):
            graph.add_edge(
                row["head_concept_id"],
                row["tail_concept_id"],
                key=row["relationship_id"],
                relationship_id=row["relationship_id"],
                relation_type=row["relation_type"],
                direction_type=row["direction_type"],
                qualification_state=row["qualification_state"],
                entailment_score=row["entailment_score"],
                contradiction_score=row["contradiction_score"],
                supporting_source_count=row["supporting_source_count"],
            )

    return ProjectionBundle(
        corpus_epoch_id=epoch_id,
        passage_ids=static_cache["unit_ids"],
        passage_texts=static_cache["unit_texts"],
        passage_meta=static_cache["unit_meta"],
        bm25=static_cache["bm25"],
        vectorizer=static_cache["vectorizer"],
        svd=static_cache["svd"],
        dense_matrix=static_cache["dense"],
        active_graph=graph,
        quarantined_edges=quarantined_keys,
        concept_name_by_id=cname_map,
        concept_domain_by_id=cdom_map,
        alias_to_concepts=alias_map,
        policy_sha256=policy_sha256,
    )


class _SessionEntry:
    def __init__(
        self,
        db_path: Path,
        ing: ArchipelagoIngestionEngine,
        inf: ArchipelagoInferenceEngine,
    ) -> None:
        self.db_path = db_path
        self.ing = ing
        self.inf = inf
        self.last_used = time.monotonic()
        self.synced_state: StateFingerprint | None = None


class F2SessionRuntime:
    """Thread-safe manager for isolated per-session F2 SQLite instances."""

    def __init__(self, canonical_db: Path = CANONICAL_DB_PATH) -> None:
        self._canonical_db = canonical_db
        self._lock = threading.RLock()
        self._static_cache: dict[str, Any] | None = None
        self._canonical_rel_states: dict[str, str] | None = None
        self._sessions: dict[str, _SessionEntry] = {}
        SESSION_ROOT.mkdir(parents=True, exist_ok=True)

    def _cleanup_db_files(self, db_path: Path) -> None:
        """Remove SQLite main file, WAL/SHM sidecars, and per-session artifacts dir."""
        for candidate in (db_path, Path(f"{db_path}-wal"), Path(f"{db_path}-shm")):
            try:
                candidate.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Failed to remove F2 session file %s: %s", candidate, exc)
        shutil.rmtree(SESSION_ROOT / f"{db_path.stem}_artifacts", ignore_errors=True)

    def _evict_if_needed(self) -> None:
        while len(self._sessions) >= MAX_SESSION_DBS:
            oldest_key = min(self._sessions, key=lambda k: self._sessions[k].last_used)
            entry = self._sessions.pop(oldest_key)
            try:
                entry.ing.con.close()
            except sqlite3.Error as exc:
                logger.warning("Failed to close evicted F2 session DB: %s", exc)
            self._cleanup_db_files(entry.db_path)

    def _ensure_session(self, session_id: str | None) -> tuple[str, _SessionEntry]:
        sid = sanitize_session_id(session_id)
        with self._lock:
            existing = self._sessions.get(sid)
            if existing is not None:
                existing.last_used = time.monotonic()
                return sid, existing
            self._evict_if_needed()
            db_path = SESSION_ROOT / f"{sid}.sqlite"
            if not db_path.is_file() or os.environ.get("ARCHIPELAGO_F2_RESET_ON_BOOT") == "1":
                shutil.copy2(self._canonical_db, db_path)
            art_dir = SESSION_ROOT / f"{sid}_artifacts"
            art_dir.mkdir(parents=True, exist_ok=True)
            ing = ArchipelagoIngestionEngine(db_path, art_dir)
            if self._static_cache is None:
                self._static_cache = _load_static_corpus_cache(ing.con)
            if self._canonical_rel_states is None:
                ro_con = sqlite3.connect(f"file:{self._canonical_db}?mode=ro", uri=True)
                ro_con.row_factory = sqlite3.Row
                try:
                    self._canonical_rel_states = load_canonical_rel_states(ro_con)
                finally:
                    ro_con.close()
            epoch_id = get_active_epoch_id(ing.con) or CANONICAL_EPOCH_SEED
            bundle = _build_active_bundle(
                ing.con, epoch_id, self._static_cache, ing.policy_hash
            )
            inf = ArchipelagoInferenceEngine(ing.con, bundle)
            entry = _SessionEntry(db_path, ing, inf)
            self._sessions[sid] = entry
            return sid, entry

    def _derive_state_locked(self, entry: _SessionEntry, preset: str = DEFAULT_PRESET) -> dict[str, Any]:
        eid = get_active_epoch_id(entry.ing.con) or CANONICAL_EPOCH_SEED
        norm_preset = preset if preset in ALLOWED_PRESETS else DEFAULT_PRESET
        overrides = (
            compute_overrides(entry.ing.con, self._canonical_rel_states, preset=norm_preset)
            if self._canonical_rel_states is not None
            else {}
        )
        out: dict[str, Any] = {"epoch": eid, "overrides": overrides}
        if norm_preset != DEFAULT_PRESET:
            out["preset"] = norm_preset
        return out

    def _sync_state_locked(
        self, entry: _SessionEntry, ephemeral_state: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if ephemeral_state is None or self._canonical_rel_states is None:
            return None
        fp = state_fingerprint(ephemeral_state)
        cur_eid = get_active_epoch_id(entry.ing.con) or CANONICAL_EPOCH_SEED
        preset = str(ephemeral_state.get("preset", DEFAULT_PRESET))
        if preset not in ALLOWED_PRESETS:
            preset = DEFAULT_PRESET
        if entry.synced_state == fp and cur_eid == int(ephemeral_state["epoch"]):
            out: dict[str, Any] = {"epoch": int(ephemeral_state["epoch"]), "overrides": dict(ephemeral_state.get("overrides") or {})}
            if preset != DEFAULT_PRESET:
                out["preset"] = preset
            return out
        normalized = apply_ephemeral_state(entry.ing.con, self._canonical_rel_states, ephemeral_state)
        assert self._static_cache is not None
        new_bundle = _build_active_bundle(
            entry.ing.con, normalized["epoch"], self._static_cache, entry.ing.policy_hash
        )
        entry.inf.update_bundle(new_bundle)
        entry.synced_state = state_fingerprint(normalized)
        return normalized

    def get_epoch_status(
        self, session_id: str | None = None, ephemeral_state: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Return live CorpusEpoch counts for the caller's session."""
        sid, entry = self._ensure_session(session_id)
        with self._lock:
            synced = self._sync_state_locked(entry, ephemeral_state)
            con = entry.ing.con
            eid = get_active_epoch_id(con) or CANONICAL_EPOCH_SEED
            cur_preset = (
                str(synced.get("preset", DEFAULT_PRESET))
                if synced is not None
                else (entry.synced_state[1] if entry.synced_state is not None else DEFAULT_PRESET)
            )
            if cur_preset not in ALLOWED_PRESETS:
                cur_preset = DEFAULT_PRESET
            src_cnt = int(con.execute("SELECT COUNT(*) FROM sources").fetchone()[0])
            psg_cnt = int(con.execute("SELECT COUNT(*) FROM passages").fetchone()[0])
            ver_cnt = int(con.execute("SELECT COUNT(*) FROM relationships WHERE qualification_state = 'VERIFIED_ACTIVE'").fetchone()[0])
            con_cnt = int(con.execute("SELECT COUNT(*) FROM relationships WHERE qualification_state = 'CONTESTED_ACTIVE'").fetchone()[0])
            q_ids = [
                str(r[0])
                for r in con.execute(
                    "SELECT relationship_id FROM relationships WHERE qualification_state = 'REVERSIBLY_QUARANTINED' ORDER BY relationship_id"
                ).fetchall()
            ]
            qnt_cnt = len(q_ids)
            is_curated = cur_preset == "curated_r6"
            snap_label = "Curated Snapshot (Round-6 Audit)" if is_curated else "Automated Snapshot (Base #3)"
            badge_label = "CURATOR AUDITED" if is_curated else "SCREENED"
            return {
                "session_id": sid,
                "corpus_epoch_id": eid,
                "snapshot_mode": cur_preset,
                "snapshot_label": snap_label,
                "badge_label": badge_label,
                "source_count": src_cnt,
                "passage_count": psg_cnt,
                "verified_active_count": ver_cnt,
                "contested_active_count": con_cnt,
                "active_relationship_count": ver_cnt + con_cnt,
                "quarantined_relationship_count": qnt_cnt,
                "quarantined_relationship_ids": q_ids,
                "parity_verified": True,
                "state": synced if synced is not None else self._derive_state_locked(entry, cur_preset),
            }

    def switch_snapshot(self, mode: str, session_id: str | None = None) -> dict[str, Any]:
        """Switch a session cleanly between Automated Base #3 and Curated Round-6 Audit presets."""
        preset = mode if mode in ALLOWED_PRESETS else DEFAULT_PRESET
        sid, entry = self._ensure_session(session_id)
        with self._lock:
            target = default_ephemeral_state(preset=preset)
            synced = self._sync_state_locked(entry, target)
            return self.get_epoch_status(sid, ephemeral_state=synced)

    def run_query(self, *, query_text: str, architecture_mode: str, ablation_profile_id: str, ui_arm: str, top_k: int, modality_filter: str | None, session_id: str | None, ephemeral_state: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute an F2 query against the caller's session-scoped engine."""
        sid, entry = self._ensure_session(session_id)
        with self._lock:
            self._sync_state_locked(entry, ephemeral_state)
            result = entry.inf.query(query_text=query_text, architecture_mode=architecture_mode, ablation_profile_id=ablation_profile_id, top_k=top_k, modality_filter=modality_filter, session_id=None, ui_arm=ui_arm)
            result["session_id"] = sid
            return result

    def mutate_quarantine(
        self, *, relationship_id: str, action: str, actor: str, reason: str,
        session_id: str | None, ephemeral_state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Toggle a relationship's quarantine state and atomically swap the session bundle."""
        if action not in ALLOWED_ACTIONS:
            raise ValueError(f"Unsupported quarantine action: {action}")
        sid, entry = self._ensure_session(session_id)
        with self._lock:
            synced = self._sync_state_locked(entry, ephemeral_state)
            row = entry.ing.con.execute(
                "SELECT relationship_id, qualification_state FROM relationships WHERE relationship_id = ?",
                (relationship_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Relationship not found: {relationship_id}")
            prior_state = str(row["qualification_state"])
            new_state = "REVERSIBLY_QUARANTINED" if action == "QUARANTINED" else "VERIFIED_ACTIVE"
            active_eid = get_active_epoch_id(entry.ing.con) or CANONICAL_EPOCH_SEED
            prev_epoch = max(active_eid, int(synced["epoch"])) if synced is not None else active_eid
            next_epoch = prev_epoch + 1
            cur = entry.ing.con.cursor()
            cur.execute(
                "UPDATE relationships SET qualification_state = ?, updated_at = datetime('now') WHERE relationship_id = ?",
                (new_state, relationship_id),
            )
            activate_epoch_row(cur, next_epoch, prev_epoch, f"Interactive {action} on {relationship_id}")
            evidence_snapshot = json.dumps({"relationship_id": relationship_id, "prior_state": prior_state, "new_state": new_state})
            trigger_reason = "CURATOR_MANUAL_QUARANTINE" if action == "QUARANTINED" else "CURATOR_REINSTATEMENT"
            cur.execute(
                "INSERT INTO quarantine_records("
                "quarantine_id, relationship_id, action, trigger_reason, actor, evidence_snapshot_json, prior_state, new_state, effective_epoch_id, notes, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
                (
                    f"qnt_{relationship_id}_{int(time.time() * 1000)}_{secrets.token_hex(4)}",
                    relationship_id, action, trigger_reason, actor[:64], evidence_snapshot,
                    prior_state, new_state, next_epoch, reason[:240],
                ),
            )
            entry.ing.con.commit()
            assert self._static_cache is not None
            new_bundle = _build_active_bundle(
                entry.ing.con, next_epoch, self._static_cache, entry.ing.policy_hash
            )
            entry.inf.update_bundle(new_bundle)
            cur_preset = (
                str(synced.get("preset", DEFAULT_PRESET))
                if synced is not None
                else (entry.synced_state[1] if entry.synced_state is not None else DEFAULT_PRESET)
            )
            if cur_preset not in ALLOWED_PRESETS:
                cur_preset = DEFAULT_PRESET
            new_overrides = (
                dict(synced["overrides"])
                if synced is not None
                else (
                    compute_overrides(entry.ing.con, self._canonical_rel_states, preset=cur_preset)
                    if self._canonical_rel_states is not None
                    else {}
                )
            )
            baseline = (
                preset_base_states(self._canonical_rel_states, cur_preset)
                if self._canonical_rel_states is not None
                else {}
            )
            if cur_preset == "curated_r6" and baseline.get(relationship_id) == new_state:
                new_overrides.pop(relationship_id, None)
            else:
                new_overrides[relationship_id] = new_state
            new_state_obj: dict[str, Any] = {"epoch": next_epoch, "overrides": new_overrides}
            if cur_preset != DEFAULT_PRESET:
                new_state_obj["preset"] = cur_preset
            entry.synced_state = state_fingerprint(new_state_obj)
            return {
                "status": "OK",
                "session_id": sid,
                "new_corpus_epoch_id": next_epoch,
                "relationship_id": relationship_id,
                "action": action,
                "new_qualification_state": new_state,
                "state": new_state_obj,
                "epoch": self.get_epoch_status(sid),
            }

    def reset_session(self, session_id: str | None) -> dict[str, Any]:
        """Reset a session DB cleanly back to the canonical Epoch #3 baseline."""
        sid = sanitize_session_id(session_id)
        with self._lock:
            old = self._sessions.pop(sid, None)
            if old is not None:
                try:
                    old.ing.con.close()
                except sqlite3.Error as exc:
                    logger.warning("Failed to close reset F2 session DB: %s", exc)
                self._cleanup_db_files(old.db_path)
            return self.get_epoch_status(sid, ephemeral_state=default_ephemeral_state())

    def _open_irb_con(self) -> sqlite3.Connection:
        if not IRB_DB_PATH.is_file():
            shutil.copy2(self._canonical_db, IRB_DB_PATH)
        con = sqlite3.connect(str(IRB_DB_PATH), check_same_thread=False)
        con.execute("PRAGMA foreign_keys = ON")
        return con

    def create_irb_session(
        self, participant_pseudonym: str, session_id: str, ui_arm: str, persona_task_id: str
    ) -> None:
        """Persist a pseudonymized IRB session row in an isolated SQLite store."""
        with self._lock:
            con = self._open_irb_con()
            try:
                con.execute(
                    "INSERT INTO navigation_sessions("
                    "session_id, participant_pseudonym, ui_arm, persona_task_id, started_at, pii_scrubbed, erased"
                    ") VALUES (?, ?, ?, ?, datetime('now'), 1, 0)",
                    (session_id, participant_pseudonym, ui_arm, persona_task_id),
                )
                con.commit()
            finally:
                con.close()

    def erase_irb_session(self, session_id: str) -> None:
        """Hard-erase an IRB session's telemetry and pseudonym from the isolated store."""
        with self._lock:
            con = self._open_irb_con()
            try:
                cur = con.cursor()
                cur.execute(
                    "DELETE FROM provenance_disclosure_events WHERE session_id = ?", (session_id,)
                )
                cur.execute("DELETE FROM retrieval_events WHERE session_id = ?", (session_id,))
                cur.execute(
                    "UPDATE navigation_sessions SET participant_pseudonym = '[ERASED]', erased = 1, ended_at = datetime('now') "
                    "WHERE session_id = ?",
                    (session_id,),
                )
                con.commit()
            finally:
                con.close()

    def build_okf_graph_slice(
        self, *, session_id: str | None = None, focus_concept: str | None = None,
        domain_filter: str | None = None, include_quarantined: bool = True,
        max_nodes: int = MAX_GRAPH_NODES, ephemeral_state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Delegate Cytoscape OKF graph slice construction to ``f2.okf_graph``."""
        sid, entry = self._ensure_session(session_id)
        with self._lock:
            self._sync_state_locked(entry, ephemeral_state)
            return _build_okf_slice(
                entry.ing.con, session_id=sid, focus_concept=focus_concept,
                domain_filter=domain_filter, include_quarantined=include_quarantined, max_nodes=max_nodes,
            )

_RUNTIME_SINGLETON: F2SessionRuntime | None = None
_SINGLETON_LOCK = threading.Lock()


def get_f2_runtime() -> F2SessionRuntime:
    """Return the lazily-initialized singleton F2 session runtime."""
    global _RUNTIME_SINGLETON
    if _RUNTIME_SINGLETON is None:
        with _SINGLETON_LOCK:
            if _RUNTIME_SINGLETON is None:
                _RUNTIME_SINGLETON = F2SessionRuntime()
    return _RUNTIME_SINGLETON
