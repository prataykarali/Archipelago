"""Literal phrase matching helper extracted from host_inference/engine/graph.py."""

from __future__ import annotations

from typing import Any

from ._graph_config import (
    _NOISE_UNIGRAM_CIDS,
    EXTRA_ALIASES,
    MIN_PHRASE_LABEL_LEN,
    _norm_alias_phrase,
)
from .constants import ALIASES
from .evidence_selection import domains_compatible, infer_text_domains
from .intent import extract_clean_concept_clause


def compute_phrase_hits(graph: Any, query: str) -> list[str]:
    """Concept ids whose alias or label appears literally in ``query``, specificity-ordered."""
    clean_query = extract_clean_concept_clause(query) or query
    norm_query = _norm_alias_phrase(clean_query)
    q = f" {norm_query} "
    words = set(q.split())
    singular = {
        word[:-1]
        for word in words
        if len(word) >= 5 and word.endswith("s") and not word.endswith("ss")
    }
    q_with_singular = f" {q.strip()} {' '.join(sorted(singular))} "
    direct_def_match = graph._DIRECT_DEF_RE.match(clean_query)
    direct_def_term = direct_def_match.group(1).lower() if direct_def_match else ""
    is_multi_word_query = len(words) >= 2
    query_domains = infer_text_domains(clean_query)

    merged_aliases = dict(graph._node_aliases)
    merged_aliases.update(ALIASES)
    merged_aliases.update(EXTRA_ALIASES)
    if "page_table" not in graph.nodes and "paging" in graph.nodes:
        merged_aliases.setdefault("page table", "paging")
        merged_aliases.setdefault("page tables", "paging")

    hits: list[str] = []
    matched_phrases: dict[str, str] = {}
    for phrase, cid in sorted(merged_aliases.items(), key=lambda item: -len(item[0])):
        if cid not in graph.nodes or cid in _NOISE_UNIGRAM_CIDS:
            continue
        if f" {phrase} " in q_with_singular and cid not in hits:
            hits.append(cid)
            matched_phrases[cid] = phrase
    for label, cid in sorted(graph._label_index, key=lambda item: -len(item[0])):
        if len(label) < MIN_PHRASE_LABEL_LEN or cid in _NOISE_UNIGRAM_CIDS:
            continue
        if f" {label} " in q_with_singular and cid not in hits:
            hits.append(cid)
            matched_phrases[cid] = label

    multi_phrases = [p for p in matched_phrases.values() if " " in p.strip()]
    filtered_hits: list[str] = []
    for cid in hits:
        phrase = matched_phrases.get(cid, "").strip()
        lbl_words = [w for w in _norm_alias_phrase(graph.label(cid)).split() if len(w) >= 2]
        if " " not in phrase and any(f" {phrase} " in f" {mp} " for mp in multi_phrases):
            continue
        if (
            is_multi_word_query
            and len(lbl_words) == 1
            and lbl_words[0] in graph._GENERIC_BROAD_UNIGRAMS
            and lbl_words[0] != direct_def_term
        ):
            continue
        node_doms = graph.node_domains(cid)
        if query_domains and node_doms and not domains_compatible(query_domains, node_doms):
            continue
        filtered_hits.append(cid)

    hits = filtered_hits
    matched_set = set(hits)
    q_words = words | singular
    orig_order = {cid: idx for idx, cid in enumerate(hits)}
    hits.sort(
        key=lambda cid: (
            graph._specificity_bonus(cid, matched_set, q_words),
            -orig_order[cid],
        ),
        reverse=True,
    )
    return hits
