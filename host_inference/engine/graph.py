"""The in-memory concept graph: loading, traversal and citation lookup.

One concern: turning the exported ``okf_graph.json`` into a queryable structure
and answering structural questions about it (prerequisites, unlocks, shortest
dependency path, best supporting source, citation record).
"""

from __future__ import annotations

from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re
import threading

import numpy as np

from ._graph_citations import build_graph_cite_record
from ._graph_config import (
    _BROAD_UMBRELLA_CONCEPTS,
    _INTERDISCIPLINARY_EDGE_BRIDGES,
    _NOISE_UNIGRAM_CIDS,
    BROAD_UMBRELLA_PENALTY,
    CHILD_PREREQ_SPECIFICITY_BONUS,
    MIN_CONFIDENT_COSINE,
    MIN_REGISTER_ALIAS_LEN,
    NOISE_UNIGRAM_PENALTY,
    PHRASE_FORCE_SCORE,
    _norm_alias_phrase,
    load_d14_alias_register,
    resolve_runtime_graph_path,
)
from ._graph_matching import compute_phrase_hits
from .academic_sources import ACADEMIC_SOURCES_BY_ID
from .constants import FORMULAS
from .evidence_selection import (
    build_chunk_provenance_index,
    canonical_domain_to_tag,
    domains_compatible,
    infer_doc_domains,
    infer_text_domains,
    score_source_for_concept,
)
from .graph_semantics import (
    ASSOCIATIVE_KINDS,
    GRAPH_V1_ID,
    PREREQ_IN_KINDS,
    PREREQ_OUT_KINDS,
    corrected_summary,
    quarantine_reason,
    resolve_graph_path,
)
from .intent import extract_clean_concept_clause
from .text import embed
from .withdrawal import best_live_source, withdrawn_documents


#: Review statuses that count as claim-level accepted. Anything else — including
#: a missing ``review_status`` field — is recorded as pending review, never as
#: accepted (fail closed).
ACCEPTED_EDGE_REVIEW_STATUSES = frozenset({"ACCEPTED", "VERIFIED_GOLD", "ADJUDICATED_GOLD"})


class LibraryGraph:
    """Queryable view over one exported concept graph."""

    @property
    def _query(self) -> str:
        tls = getattr(self, "_query_tls", None)
        if tls is None:
            tls = threading.local()
            self._query_tls = tls
        return str(getattr(tls, "query", ""))

    @_query.setter
    def _query(self, value: str) -> None:
        tls = getattr(self, "_query_tls", None)
        if tls is None:
            tls = threading.local()
            self._query_tls = tls
        tls.query = str(value or "")

    @classmethod
    def load_default(cls, fallback_path: Path | None = None) -> LibraryGraph:
        """Load the runtime concept graph (defaulting to ``okf_graph_v2_d14.json``)."""
        default_dir = fallback_path.parent if fallback_path is not None else None
        chosen = resolve_runtime_graph_path(default_dir)
        if not chosen.is_file() and fallback_path is not None and fallback_path.is_file():
            chosen = fallback_path
        return cls(chosen, allow_env_override=False)

    def __init__(self, path: Path, *, allow_env_override: bool = True):
        resolved_path = resolve_graph_path(path, allow_env_override=allow_env_override)
        self.graph_path = str(resolved_path)
        source_bytes = resolved_path.read_bytes()
        raw = json.loads(source_bytes)
        self.graph_sha256 = sha256(source_bytes).hexdigest()
        self.graph_version = self.graph_sha256[:12]
        self.graph_artifact_version = str(raw.get("graph_version_id") or GRAPH_V1_ID)
        self.last_sync = resolved_path.stat().st_mtime
        # ``stats.fixture`` is stamped by scripts/build_corpus_fixture.py. Tracked
        # here so /api/readiness can say "this deployment is on the fallback
        # slice" rather than presenting a 59-concept graph as the whole library.
        stats = raw.get("stats") or {}
        self.corpus_source = "fixture" if stats.get("fixture") else "full"
        self._query_tls = threading.local()
        self.nodes: dict[str, dict] = {}
        for node in raw.get("nodes") or []:
            if node.get("id"):
                self.nodes[node["id"]] = node
        for cid, concept in (raw.get("concepts") or {}).items():
            if cid in self.nodes:
                continue
            merged = dict(concept)
            merged.setdefault("id", cid)
            merged.setdefault("label", merged.get("name") or cid)
            merged.setdefault("name", merged.get("label") or cid)
            self.nodes[cid] = merged
        viz_nodes = (raw.get("visualization") or {}).get("nodes") or []
        sources_by_id = {
            node.get("id"): node.get("sources") or [] for node in viz_nodes if node.get("id")
        }
        for cid, node in self.nodes.items():
            node["summary"] = corrected_summary(cid, str(node.get("summary") or ""))
            if not node.get("sources"):
                if sources_by_id.get(cid):
                    node["sources"] = sources_by_id[cid]
                elif cid in ACADEMIC_SOURCES_BY_ID:
                    node["sources"] = [ACADEMIC_SOURCES_BY_ID[cid]]
        self._node_domains: dict[str, set[str]] = {}
        self.out: dict[str, list[tuple[str, str]]] = {}
        self.inn: dict[str, list[tuple[str, str]]] = {}
        self.edge_records: dict[tuple[str, str, str], dict] = {}
        self.quarantined_edges: list[dict] = []
        # Honest review ledger: ``review_status`` is read from the export instead
        # of assuming every traversable edge is accepted. Non-accepted edges stay
        # loadable as structure (traversal of the diagnostic fixture graph is
        # unchanged) but are recorded as pending, never counted as accepted.
        self.edge_review_counts = {"accepted": 0, "pending": 0, "quarantined": 0}
        self.pending_review_edges = 0
        raw_edges = [
            edge
            for edge in (raw.get("edges") or [])
            if edge.get("from_id") in self.nodes and edge.get("to_id") in self.nodes
        ]
        raw_edge_keys: set[tuple[str, str, str]] = {
            (
                str(edge["from_id"]),
                str(edge["to_id"]),
                str(edge.get("edge_type") or edge.get("relation") or "RELATED").upper(),
            )
            for edge in raw_edges
        }
        for edge in raw_edges:
            src, dst = str(edge["from_id"]), str(edge["to_id"])
            kind = str(edge.get("edge_type") or edge.get("relation") or "RELATED")
            reason = quarantine_reason(edge) or self._semantic_edge_quarantine_reason(
                src, dst, kind.upper(), raw_edge_keys
            )
            if reason:
                self.quarantined_edges.append({**edge, "quarantine_reason": reason})
                self.edge_review_counts["quarantined"] += 1
                continue
            self.out.setdefault(src, []).append((kind, dst))
            self.inn.setdefault(dst, []).append((kind, src))
            self.edge_records[(src, dst, kind)] = edge
            review_status = str(edge.get("review_status") or "").upper()
            if review_status in ACCEPTED_EDGE_REVIEW_STATUSES:
                self.edge_review_counts["accepted"] += 1
            else:
                self.edge_review_counts["pending"] += 1
                self.pending_review_edges += 1
        self._emb = {cid: embed(self._blob(node)) for cid, node in self.nodes.items()}
        self._chunk_provenance_index = build_chunk_provenance_index(self.nodes)
        self._label_index = []
        self._node_aliases: dict[str, str] = {}
        if self.graph_artifact_version != GRAPH_V1_ID:
            for alias, cid in load_d14_alias_register().items():
                if cid in self.nodes and cid not in _NOISE_UNIGRAM_CIDS:
                    self._node_aliases.setdefault(alias, cid)
        for cid, node in self.nodes.items():
            label = (node.get("label") or node.get("name") or cid).strip()
            norm_label = _norm_alias_phrase(label)
            if norm_label:
                self._label_index.append((norm_label, cid))
            no_paren = re.sub(r"\([^)]*\)", " ", label.lower())
            norm_no_paren = _norm_alias_phrase(no_paren)
            if norm_no_paren and norm_no_paren != norm_label:
                self._label_index.append((norm_no_paren, cid))
            self._label_index.append((cid.replace("_", " "), cid))
            for alias in node.get("aliases") or []:
                norm_alias = _norm_alias_phrase(str(alias))
                if len(norm_alias) >= MIN_REGISTER_ALIAS_LEN:
                    self._node_aliases[norm_alias] = cid
                    self._label_index.append((norm_alias, cid))

    def _blob(self, node: dict) -> str:
        label = node.get("label") or node.get("name") or node["id"]
        return f"{label}: {node.get('summary') or ''}"

    def label(self, cid: str) -> str:
        """Human-readable label for ``cid`` (falls back to the id)."""
        node = self.nodes.get(cid) or {}
        return node.get("label") or node.get("name") or cid

    def prereqs(self, cid: str, k: int = 2) -> list[str]:
        """Outgoing REQUIRES plus incoming UNLOCKS/ENABLES (never RELATED_TO)."""
        found = self._walk(cid, k, outgoing=True, kinds=set(PREREQ_OUT_KINDS))
        for item in self._walk(cid, k, outgoing=False, kinds=set(PREREQ_IN_KINDS)):
            if item not in found:
                found.append(item)
        return found

    def unlocks(self, cid: str, k: int = 2) -> list[str]:
        """Outgoing UNLOCKS/ENABLES plus reverse REQUIRES (what this node enables)."""
        forward = self._walk(cid, k, outgoing=True, kinds=set(PREREQ_IN_KINDS))
        reverse = self._walk(cid, k, outgoing=False, kinds=set(PREREQ_OUT_KINDS))
        seen = []
        for item in forward + reverse:
            if item not in seen and item != cid:
                seen.append(item)
        return seen

    def related(self, cid: str, limit: int = 6) -> list[str]:
        """Associative neighbours (RELATED/RELATED_TO/USES/PART_OF/CONTRASTS_WITH), capped."""
        found = []
        for kind, other in self.out.get(cid, []):
            if kind in ASSOCIATIVE_KINDS and other not in found:
                found.append(other)
        for kind, other in self.inn.get(cid, []):
            if kind in ASSOCIATIVE_KINDS and other not in found:
                found.append(other)
        return found[:limit]

    def _walk(self, start: str, k: int, outgoing: bool, kinds: set[str]) -> list[str]:
        table = self.out if outgoing else self.inn
        seen: list[str] = []
        queue = deque([(start, 0)])
        visited = {start}
        while queue:
            cur, dist = queue.popleft()
            if dist == k:
                continue
            for kind, nxt in table.get(cur, []):
                if kind not in kinds or nxt in visited:
                    continue
                visited.add(nxt)
                seen.append(nxt)
                queue.append((nxt, dist + 1))
        return seen

    def shortest(self, a: str, b: str, limit: int = 6) -> list[tuple[str, str]] | None:
        """Bidirectional walk over REQUIRES and UNLOCKS. Returns (relation, node) steps."""
        if a == b:
            return []
        queue = deque([(a, [])])
        visited = {a}
        while queue:
            cur, path = queue.popleft()
            if len(path) >= limit:
                continue
            hops = []
            for kind, nxt in self.out.get(cur, []):
                if kind in {"REQUIRES", "UNLOCKS", "ENABLES"}:
                    hops.append((kind, nxt))
            for kind, nxt in self.inn.get(cur, []):
                if kind in {"REQUIRES", "UNLOCKS", "ENABLES"}:
                    hops.append((f"inv-{kind}", nxt))
            for kind, nxt in hops:
                if nxt in visited:
                    continue
                step = [*path, (kind, nxt)]
                if nxt == b:
                    return step
                visited.add(nxt)
                queue.append((nxt, step))
        return None

    def has_contradictory_cycle(self, a: str, b: str) -> bool:
        """Return True when ``a`` and ``b`` mutually require each other."""
        a_reqs = {dst for kind, dst in self.out.get(a, []) if kind == "REQUIRES"}
        b_reqs = {dst for kind, dst in self.out.get(b, []) if kind == "REQUIRES"}
        return b in a_reqs and a in b_reqs

    _GENERIC_BROAD_UNIGRAMS = frozenset(
        {
            "data",
            "tree",
            "syntax",
            "token",
            "layer",
            "model",
            "system",
            "method",
            "graph",
            "network",
            "sequence",
            "feature",
            "function",
            "structure",
            "state",
            "text",
            "time",
            "space",
            "value",
            "input",
            "output",
            "score",
            "error",
            "loss",
            "number",
            "table",
            "node",
            "edge",
            "path",
            "code",
            "query",
            "index",
            "vector",
            "matrix",
        }
    )
    _DIRECT_DEF_RE = re.compile(
        r"^\s*(?:what\s+(?:is|are)\s+(?:a|an|the)?\s*|define\s+(?:a|an|the)?\s*|explain\s+(?:a|an|the)?\s*)([a-z0-9]+)\s*\??\s*$",
        re.I,
    )

    def node_domains(self, cid: str) -> set[str]:
        """Infer coarse academic domain(s) for a graph node from its metadata and sources."""
        if cid in self._node_domains:
            return self._node_domains[cid]
        node = self.nodes.get(cid) or {}
        domains: set[str] = set()
        explicit_tag = canonical_domain_to_tag(str(node.get("domain") or ""))
        if explicit_tag:
            domains.add(explicit_tag)
        label = str(node.get("label") or node.get("name") or cid)
        summary = str(node.get("summary") or "")
        domains |= infer_text_domains(f"{cid.replace('_', ' ')} {label} {summary[:300]}")
        if not domains:
            for src in (node.get("sources") or [])[:3]:
                if isinstance(src, dict):
                    domains |= infer_doc_domains(
                        str(src.get("doc_id") or ""),
                        cid,
                        str(src.get("text_passage") or "")[:300],
                    )
        self._node_domains[cid] = domains
        return domains

    def _semantic_edge_quarantine_reason(
        self,
        src: str,
        dst: str,
        kind: str,
        raw_edge_keys: set[tuple[str, str, str]],
    ) -> str | None:
        """Quarantine contradictory, inverted, noise-node, or cross-domain lexical-noise edges."""
        if src in _NOISE_UNIGRAM_CIDS or dst in _NOISE_UNIGRAM_CIDS:
            return "Noise extraction artifact edge pending review"
        if kind in {"REQUIRES", "UNLOCKS"}:
            if (src, dst, "REQUIRES") in raw_edge_keys and (src, dst, "UNLOCKS") in raw_edge_keys:
                return "Contradictory directional dependency edges pending review"
            if (dst, src, kind) in raw_edge_keys:
                return "Mutual directional dependency cycle pending review"
            if (dst in self._GENERIC_BROAD_UNIGRAMS and kind == "UNLOCKS") or (
                src in self._GENERIC_BROAD_UNIGRAMS and kind == "REQUIRES"
            ):
                return "Inverted prerequisite edge on generic foundational concept pending review"
            if (
                src == "virtual_memory" and dst == "address_translation" and kind == "REQUIRES"
            ) or (src == "address_translation" and dst == "paging" and kind == "REQUIRES"):
                return "Inverted prerequisite direction between Virtual Memory, Paging, and Address Translation pending review"
        if frozenset({src, dst}) not in _INTERDISCIPLINARY_EDGE_BRIDGES:
            src_domains = self.node_domains(src)
            dst_domains = self.node_domains(dst)
            if src_domains and dst_domains and not domains_compatible(src_domains, dst_domains):
                return "Cross-domain lexical-noise edge pending review"
        return None

    def _specificity_bonus(self, cid: str, matched: set[str], q_words: set[str]) -> float:
        """Prefer narrower/multi-word child concepts over broader single-word concepts."""
        bonus = 0.0
        ancestors = set(self.prereqs(cid, 2)) | set(
            self._walk(cid, 2, outgoing=True, kinds={"REQUIRES", "PART_OF"})
        )
        for other in matched:
            if other == cid:
                continue
            # If `cid` requires/is part_of `other` (e.g. paging REQUIRES virtual_memory,
            # lalr PART_OF bottom_up_parsing PART_OF syntax_analysis), `cid` is more specific.
            if other in ancestors and not self.has_contradictory_cycle(cid, other):
                bonus += CHILD_PREREQ_SPECIFICITY_BONUS
        if cid in _BROAD_UMBRELLA_CONCEPTS and any(
            other != cid and other not in _BROAD_UMBRELLA_CONCEPTS for other in matched
        ):
            bonus -= BROAD_UMBRELLA_PENALTY
        norm_lbl = _norm_alias_phrase(self.label(cid))
        lbl_words = [w for w in norm_lbl.split() if len(w) >= 2]
        lbl_set = set(lbl_words)
        if lbl_set:
            if len(lbl_set) >= 2:
                # Multi-word domain concepts are inherently more specific than single words.
                bonus += 0.08 * min(3, len(lbl_set) - 1)
                bonus += 0.06 * (len(lbl_set & q_words) / len(lbl_set))
            elif next(iter(lbl_set)) in self._GENERIC_BROAD_UNIGRAMS:
                bonus -= 0.08
            else:
                bonus += 0.04 * (len(lbl_set & q_words) / len(lbl_set))
        if (self.nodes.get(cid) or {}).get("sources"):
            bonus += 0.03
        return bonus

    def phrase_hits(self, query: str) -> list[str]:
        """Concept ids whose alias or label appears literally in ``query``, specificity-ordered."""
        return compute_phrase_hits(self, query)

    def resolve_multi_concepts(self, query: str, max_anchors: int = 6) -> list[str]:
        """Resolve multiple domain-compatible concepts in ``query``, ordered by specificity."""
        hits = self.phrase_hits(query)
        if not hits:
            return []
        non_umbrella = [cid for cid in hits if cid not in _BROAD_UMBRELLA_CONCEPTS]
        ordered = non_umbrella + [cid for cid in hits if cid in _BROAD_UMBRELLA_CONCEPTS]
        return ordered[:max_anchors]

    def rank(self, query: str, top_k: int = 5) -> list[tuple[float, str]]:
        """Cosine-ranked candidate concepts with specificity tie-breaking, best first."""
        clean_query = extract_clean_concept_clause(query) or query
        qv = embed(clean_query)
        q_words = set(re.sub(r"[^a-z0-9]+", " ", clean_query.lower()).split())
        is_multi_word = len(q_words) >= 2
        forced_list = self.phrase_hits(clean_query)
        forced = set(forced_list)
        scored = []
        for cid, vec in self._emb.items():
            cosine = float(np.dot(qv, vec))
            if cid in _NOISE_UNIGRAM_CIDS or (
                is_multi_word and cid in self._GENERIC_BROAD_UNIGRAMS and cid not in forced
            ):
                cosine -= NOISE_UNIGRAM_PENALTY
            if cid in forced:
                cosine = max(cosine, PHRASE_FORCE_SCORE) + self._specificity_bonus(
                    cid, forced, q_words
                )
            scored.append((cosine, cid))
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[:top_k]

    def is_confident_match(self, score: float, cid: str | None, query: str) -> bool:
        """Uncertainty-based gate rejecting weak, noise-unigram, or cross-domain matches."""
        if not cid or cid not in self.nodes or cid in _NOISE_UNIGRAM_CIDS:
            return False
        if score < MIN_CONFIDENT_COSINE:
            return False
        q_domains = infer_text_domains(query)
        n_domains = self.node_domains(cid)
        return not (q_domains and n_domains and not domains_compatible(q_domains, n_domains))

    def best_source(self, cid: str, query: str = "") -> dict | None:
        """Pick the citable source passage whose text best overlaps the query.

        Documents the lifecycle ledger marks ``withdrawn`` are skipped, so a
        title Pearson or Hugging Face has removed cannot be cited. If every
        passage for this concept came from a withdrawn document, the concept
        simply has no source here (``None``) — the caller then reports the
        title as no longer in records rather than inventing a citation.
        """
        return self.best_live_source(cid, query)[0]

    def best_live_source(self, cid: str, query: str = "") -> tuple[dict | None, bool]:
        """``(best citable source, all_withdrawn)`` for a concept."""
        sources = list((self.nodes.get(cid) or {}).get("sources") or [])
        if not sources:
            return None, False
        label = self.label(cid)
        retired = withdrawn_documents()

        def score(source: dict) -> int:
            total, _overlap = score_source_for_concept(cid, label, source, query)
            return total

        return best_live_source(sources, score, retired)

    def cite_record(
        self, cid: str, query: str = "", index: int = 1, source_override: dict | None = None
    ) -> dict:
        """Build the structured citation record the chat payload carries."""
        return build_graph_cite_record(self, cid, query, index, source_override)

    def citation(self, cid: str, index: int = 1) -> str:
        """Short ``[S#: file, #page=N]`` label for inline prose."""
        return self.cite_record(cid, getattr(self, "_query", ""), index)["label"]

    def formula(self, cid: str) -> str:
        """Rendered formula plus citation, or an empty string when none exists."""
        if cid not in FORMULAS:
            return ""
        formula, _filename, _page = FORMULAS[cid]
        return f"{formula} {self.citation(cid)}"
