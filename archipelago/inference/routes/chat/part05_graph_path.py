"""Chat route handler: graph RAG path (embedder ranking + traversal + synthesis)."""

from __future__ import annotations

import json
import re

from flask import Response

from archipelago.core.intent import IntentCategory, classify_query_intent
from archipelago.core.multi_hop import extract_concept_mentions
from archipelago.inference import state as st
from archipelago.inference.aliases import _node_name
from archipelago.inference.citations import (
    _resolve_printed_page,
    build_citation_payloads,
    build_concept_citation_map,
    render_citation_from_payload,
)
from archipelago.inference.curriculum import (
    find_curriculum_chains,
    format_curriculum_paths_section,
)
from archipelago.inference.demo_query_books import merge_demo_citations
from archipelago.inference.graph_lock import graph_lock
from archipelago.inference.neighborhood import get_graph_neighborhood
from archipelago.inference.reply_inventory import inventory_suffix
from archipelago.inference.routes.chat.part00_shared import with_holdings
from archipelago.inference.routes.chat.part08_paper_lookup import handle_paper_lookup
from archipelago.inference.synthesis import (
    build_graph_notes,
    enforce_sterile_prose,
    format_natural_fallback,
    general_chat_reply,
    stream_synthesis_with_ollama,
)

MAX_SOURCE_LINKS = 6


def handle_graph_path(query, history, routing, wants_synthesis):
    """Graph path (strong or soft domain): traverse, cite, synthesize."""
    with graph_lock.read_lock():
        mentions = extract_concept_mentions(query)
        intent_category = classify_query_intent(query, extracted_concepts=mentions)
        if intent_category == IntentCategory.PAPER_LOOKUP:
            return handle_paper_lookup(query, routing)
        if intent_category == IntentCategory.MULTI_CONCEPT and len(mentions) >= 2:
            from archipelago.inference.multi_anchor import build_multi_anchor_answer

            answer = build_multi_anchor_answer(query)
            if answer is not None:

                def generate_multi_anchor():
                    yield (
                        json.dumps(
                            {
                                "anchor_concept": None,
                                "prerequisites": [],
                                "unlocks": [],
                                "related_concepts": [],
                                "subgraph": None,
                                "diagnostic_mcqs": [],
                                "citations": answer["citations"],
                                "multi_hop": {
                                    "concepts": answer["concepts"],
                                    "paths": answer["paths"],
                                    "is_partial": answer["partial"],
                                },
                                "routing": {
                                    "route": "multi_concept",
                                    "reason": "bounded_multi_anchor",
                                },
                                "logs": [
                                    {
                                        "step": "Multi-anchor retrieval",
                                        "status": "Partial" if answer["partial"] else "Success",
                                        "details": f"Resolved {len(answer['concepts'])} requested concepts.",
                                    }
                                ],
                            }
                        )
                        + "\n[STREAM_START]\n"
                    )
                    yield answer["text"]

                return Response(generate_multi_anchor(), mimetype="text/plain")
        anchor_id = routing.get("anchor_id")
        related = routing.get("related") or []
        if not anchor_id or anchor_id not in st.CONCEPTS_DATA:
            # Soft path without a usable id → still try top related list
            if related and related[0]["id"] in st.CONCEPTS_DATA:
                anchor_id = related[0]["id"]
            else:

                def generate_orphan():
                    payload = {
                        "logs": [
                            {
                                "step": "Pass 1: Retrieval",
                                "status": "Empty graph",
                                "details": "No concepts loaded in st.CONCEPTS_DATA.",
                            }
                        ],
                        "citations": [],
                    }
                    yield json.dumps(payload) + "\n[STREAM_START]\n"
                    yield general_chat_reply(query, history)

                return Response(generate_orphan(), mimetype="text/plain")

        target_concept = st.CONCEPTS_DATA[anchor_id]
        wants_learning_graph = intent_category == IntentCategory.CONCEPT_LEARNING or bool(
            re.search(
                r"\b(quiz|diagnostic|roadmap|learning path|prerequisite|teach me|i want to learn)\b",
                query,
                re.I,
            )
        )
        v5_adapter = st.get_v5_graph_adapter()
        if v5_adapter is not None:
            v5_exp = v5_adapter.query_qualified_neighbors(anchor_id)
            prereqs = [
                {"id": n.target_concept_id, "name": n.target_concept_id}
                for n in v5_exp.neighbors
                if n.relation_type == "REQUIRES"
            ]
            unlocks = [
                {"id": n.target_concept_id, "name": n.target_concept_id}
                for n in v5_exp.neighbors
                if n.relation_type == "ENABLES"
            ]
        else:
            prereqs, unlocks, _legacy_cites = get_graph_neighborhood(anchor_id, k=2)
        # Soft multi-anchor: pull light neighborhoods for top related peers
        related_nodes = []
        for r in related[: st.TOP_K_RELATED]:
            rid = r.get("id")
            if not rid or rid == anchor_id or rid not in st.CONCEPTS_DATA:
                continue
            node = st.CONCEPTS_DATA[rid]
            related_nodes.append(
                {
                    "id": rid,
                    "name": node.get("label") or node.get("name") or rid,
                    "summary": node.get("summary") or r.get("summary") or "",
                    "cos": r.get("cos"),
                }
            )

        visible_prereqs = prereqs if wants_learning_graph else []
        visible_unlocks = unlocks if wants_learning_graph else []
        citation_map = build_concept_citation_map(target_concept, visible_prereqs, visible_unlocks)
        citation_payloads = build_citation_payloads(
            target_concept, visible_prereqs, visible_unlocks, citation_map
        )
        citation_payloads = merge_demo_citations(query, citation_payloads)[:MAX_SOURCE_LINKS]
        safety_chain = st.get_safety_chain()
        if safety_chain is not None:
            chain_res = safety_chain.apply(
                citation_payloads,
                graph_requested=bool(visible_prereqs or visible_unlocks),
            )
            citation_payloads = list(chain_res.passages)
            allowed_eids = {str(p.get("evidence_id") or "") for p in citation_payloads}
            citation_map = {
                cid: ev
                for cid, ev in citation_map.items()
                if str(ev.get("evidence_id") or "") in allowed_eids
            }
            if not chain_res.graph_used:
                visible_prereqs = []
                visible_unlocks = []
                prereqs = []
                unlocks = []
        evidence_ids = {
            payload["evidence_id"] for payload in citation_payloads if payload["evidence_id"]
        }
        # Session 2: multi-hop curriculum chains (≤3 hops) with book/page links
        curriculum_paths = (
            find_curriculum_chains(anchor_id, max_hops=3, citation_map=citation_map, max_paths=4)
            if wants_learning_graph
            else []
        )
        notes = build_graph_notes(
            query,
            target_concept,
            visible_prereqs,
            visible_unlocks,
            related,
            citation_map,
            bare_markers=True,
        )
        if curriculum_paths:
            notes = notes + "\n" + format_curriculum_paths_section(curriculum_paths)
        is_partial = bool((routing.get("slots") or {}).get("partial")) or (
            routing.get("reason") == "partial_coverage_low_cos"
        )
        natural_fallback = format_natural_fallback(
            query,
            target_concept,
            visible_prereqs,
            visible_unlocks,
            related,
            citation_map,
            curriculum_paths=curriculum_paths,
            partial=is_partial,
        )
        if intent_category == IntentCategory.RESEARCH_TOPIC:
            if citation_payloads:
                source_lines = [
                    f"- {render_citation_from_payload(item)}"
                    for item in citation_payloads[:MAX_SOURCE_LINKS]
                ]
                natural_fallback += "\n\n**Indexed evidence:**\n" + "\n".join(source_lines)
            natural_fallback += (
                "\n\nPublication-date coverage is unverified in this local concept index. "
                "These sources cannot establish which studies are latest; use the research pipeline for dated scholarly retrieval."
            )
        match_score = routing.get("score")
        step_logs = [
            {
                "step": "Pass 1: Embedder Ranking",
                "status": (
                    "Partial coverage"
                    if is_partial
                    else ("Success" if routing["route"] == "graph_strong" else "Soft domain match")
                ),
                "details": (
                    f"Route={routing['route']}; anchor=**{_node_name(target_concept)}** "
                    f"(score={match_score}); "
                    f"reason={routing.get('reason')}; top related="
                    f"{', '.join(r.get('label', '') for r in related[:3])}"
                ),
            },
            {
                "step": "Pass 2: Graph Traversal & Citations",
                "status": "Success",
                "details": (
                    f"Traversed {len(prereqs)} prerequisites and {len(unlocks)} unlocks; "
                    f"{len(citation_payloads)} evidence records; "
                    f"{len(related_nodes)} embedder neighbors; "
                    f"{len(curriculum_paths)} multi-hop curriculum path(s)."
                ),
            },
            {
                "step": "Pass 3: Natural Synthesis",
                "status": "Requested" if wants_synthesis else "Template",
                "details": (
                    f"{st.GEMINI_MODEL} natural wording over graph notes "
                    "(falls back to structured natural summary if offline)"
                    if wants_synthesis
                    else "Structured natural summary without generator."
                ),
            },
        ]

        # Mode A / B / C bounded subgraph and diagnostic MCQ layer
        query_mode = routing.get("query_mode") or "mode_a"
        secondary_concept = None
        if query_mode == "mode_b" and len(related_nodes) > 0:
            secondary_concept = related_nodes[0].get("id")

        from archipelago.inference.subgraph import generate_bounded_subgraph

        bounded_subgraph = (
            generate_bounded_subgraph(
                anchor_id,
                secondary_target_id=secondary_concept,
                mode=query_mode,
            )
            if wants_learning_graph
            else None
        )

        # Diagnostic MCQs and personalized graphs should ONLY be generated for:
        # - Concept-learning or tutoring questions where personalization is appropriate.
        # - Explicit roadmap or prerequisite requests.
        # - Explicit learning assessment or quiz requests.
        # Do NOT automatically produce MCQs or personalized graphs for paper/library/admin lookups.
        wants_mcq = (
            bool(
                re.search(
                    r"\b(quiz|test my|diagnostic|roadmap|assessment|evaluat|study plan|how to learn|teach me|i want to learn)\b",
                    query,
                    re.I,
                )
            )
            or routing.get("intent") == "MCQ_DIAGNOSTIC"
        )

        intent = routing.get("intent")
        is_lookup = bool(
            re.search(
                r"\b(who (?:wrote|authored)|which paper|citations? of this paper|call number|where (?:is|can i find)|books? in the library|journal holdings|show journal inventory|doi for|references of this paper|identify (?:the )?paper)\b",
                query,
                re.I,
            )
        ) or intent in ("PAPER_LOOKUP", "LIBRARY_LOOKUP", "ADMIN_SCHEDULE", "AUTH_PORTAL")

        diagnostic_mcqs = []
        if wants_mcq and not is_lookup:
            try:
                from archipelago.inference.diagnostic_mcq import generate_diagnostic_mcqs

                prereq_ids = [p["id"] for p in prereqs if isinstance(p, dict) and p.get("id")]
                diagnostic_mcqs = generate_diagnostic_mcqs(
                    anchor_id,
                    prereq_ids=prereq_ids,
                    num_questions=3,
                )
            except Exception as exc:
                print(f"Pre-cached MCQ generation fallback triggered: {exc}")
                diagnostic_mcqs = []

        def generate_graph():
            init_payload = {
                "anchor_concept": None if is_lookup or not wants_learning_graph else target_concept,
                "query_mode": query_mode,
                "subgraph": None
                if is_lookup or bounded_subgraph is None
                else bounded_subgraph.to_dict(),
                "diagnostic_mcqs": diagnostic_mcqs,
                "prerequisites": [] if is_lookup or not wants_learning_graph else prereqs,
                "unlocks": [] if is_lookup or not wants_learning_graph else unlocks,
                "related_concepts": related_nodes,
                "curriculum_paths": curriculum_paths,
                "citations": citation_payloads,
                "routing": {
                    "route": routing["route"],
                    "score": routing.get("score"),
                    "reason": routing.get("reason"),
                    "query_mode": query_mode,
                },
                "citation_by_concept": {
                    concept_id: [
                        {
                            "evidence_id": evidence.get("evidence_id"),
                            "doc_id": evidence.get("doc_id"),
                            "page_number": evidence.get("page_number"),
                            "printed_page": _resolve_printed_page(evidence),
                            "section_title": evidence.get("section_title"),
                        }
                        for evidence in concept_evidence
                    ]
                    for concept_id, concept_evidence in citation_map.items()
                },
                "logs": step_logs,
            }
            sterile = bool((routing.get("slots") or {}).get("sterile"))
            yield json.dumps(init_payload) + "\n[STREAM_START]\n"
            if wants_synthesis:
                try:
                    had_tokens = False
                    accumulated = []
                    for token in stream_synthesis_with_ollama(
                        notes,
                        evidence_ids=evidence_ids,
                        user_query=query,
                        citation_payloads=citation_payloads,
                        sterile=sterile,
                        fallback_text=natural_fallback,
                        history=history,
                    ):
                        had_tokens = True
                        accumulated.append(token)
                        yield token

                    generated_text = "".join(accumulated)
                    has_grounded_marker = any(
                        f"[{evidence_id}]" in generated_text or f"[{evidence_id}:" in generated_text
                        for evidence_id in evidence_ids
                    )
                    if had_tokens and citation_payloads and not has_grounded_marker:
                        source_lines = [
                            f"- {render_citation_from_payload(payload)}"
                            for payload in citation_payloads[:4]
                        ]
                        if source_lines:
                            yield "\n\n**Sources:**\n" + "\n".join(source_lines)

                    if not had_tokens:
                        fallback_prose = (
                            enforce_sterile_prose(natural_fallback) if sterile else natural_fallback
                        )
                        yield with_holdings(query, fallback_prose, citations=citation_payloads)
                    else:
                        yield inventory_suffix(query, citations=citation_payloads)
                    return
                except (RuntimeError, Exception):
                    fallback_prose = (
                        enforce_sterile_prose(natural_fallback) if sterile else natural_fallback
                    )
                    yield with_holdings(query, fallback_prose, citations=citation_payloads)
                    return
            fallback_prose = (
                enforce_sterile_prose(natural_fallback) if sterile else natural_fallback
            )
            yield with_holdings(query, fallback_prose, citations=citation_payloads)

        return Response(generate_graph(), mimetype="text/plain")
