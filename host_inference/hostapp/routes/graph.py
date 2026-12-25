"""Bounded interactive graph neighborhood for the graph page and chat.

One concern: returning a small, renderable slice of the concept graph rather
than ever shipping the whole graph to the browser.
"""

from __future__ import annotations

from pathlib import PurePosixPath
import threading
from typing import Any

from flask import Flask, jsonify, request
from flask.typing import ResponseReturnValue

from ..config import ELEVATED_ROLES
from ..context import AppContext

MAX_NODES_DEFAULT = 30
MAX_NODES_CEILING = 100
MAX_NODES_FLOOR = 2
GRAPH_DEPTH = 3
GRAPH_MAX_DEPTH = 5
SUMMARY_CHAR_LIMIT = 600
DEFAULT_KIND = "concept"
MAX_PUBLIC_SUMMARY_CHARS = 600
GRAPH_HUB_LIMIT = 12
GRAPH_HUB_EDGE_LIMIT = 24
MAX_SOURCE_DOCUMENT_NODES = 3
GLOBAL_PAGE_SIZE = 60
GLOBAL_PAGE_CEILING = 100
MAX_QUERY_PARAM_CHARS = 200
_GRAPH_CACHE_LOCK = threading.Lock()
_GRAPH_CACHE: dict[tuple[int, str, int], dict[str, Any]] = {}


_DOMAIN_RULES = (
    ("LLMs & Alignment", ("llm", "dpo", "rlhf", "transformer", "attention", "gpt", "bert", "lora", "peft", "fine-tuning", "token", "prompt", "alignment", "hallucination", "vllm", "pagedattention", "moe", "flashattention", "quantization")),
    ("Retrieval & RAG", ("rag", "retrieval", "graphrag", "embedding", "vector", "rerank", "chunk", "bm25", "dense", "semantic search")),
    ("Operating Systems", ("operating system", "ostep", "silberschatz", "process", "thread", "scheduling", "deadlock", "mutex", "semaphore", "virtual memory", "paging", "tlb", "file system", "kernel", "disk")),
    ("Database Systems", ("database", "dbms", "sql", "acid", "transaction", "b+ tree", "b-tree", "lsm", "normal form", "3nf", "2nf", "indexing", "query", "concurrency", "lock")),
    ("Machine Learning & AI", ("neural", "gradient", "backprop", "convolution", "cnn", "rnn", "gnn", "graph neural", "loss", "regression", "classification", "clustering", "reinforcement", "markov", "bayes")),
    ("Algorithms & Data Structures", ("algorithm", "sort", "search", "graph", "tree", "dynamic programming", "greedy", "dijkstra", "bfs", "dfs", "complexity", "hash", "heap")),
    ("Computer Networks", ("network", "tcp", "udp", "http", "ip", "routing", "dns", "socket", "osi", "congestion", "packet")),
    ("Compilers & Languages", ("compiler", "syntax", "ast", "parser", "lexer", "type", "lambda", "grammar", "bytecode")),
    ("Computer Architecture", ("cache", "cpu", "pipeline", "memory", "register", "alu", "branch", "isa", "simd")),
)


def _infer_domain(node: dict[str, Any], linked_docs: list[str]) -> str:
    explicit = str(node.get("domain") or "").strip()
    if explicit:
        return explicit
    cats = " ".join(str(c) for c in (node.get("source_categories") or []))
    tags = " ".join(str(t) for t in (node.get("tags") or []))
    hay = f"{node.get('label', '')} {node.get('summary', '')} {cats} {tags} {' '.join(linked_docs)}".lower()
    for domain_name, keywords in _DOMAIN_RULES:
        if any(kw in hay for kw in keywords):
            return domain_name
    return "General Computer Science"


def _node_payload(
    graph: Any,
    node_id: str,
    summary_limit: int,
    *,
    documents: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a bounded Cytoscape node payload from verified graph metadata."""
    node = graph.nodes[node_id]
    sources = node.get("sources") or []
    linked_docs: set[str] = set()
    source_documents = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        doc_id = str(source.get("doc_id") or "").strip()
        if not doc_id or doc_id in linked_docs:
            continue
        linked_docs.add(doc_id)
        title = PurePosixPath(doc_id).name.removesuffix(".pdf").replace("_", " ")
        if documents is not None:
            row = documents.setdefault(
                doc_id,
                {
                    "id": doc_id,
                    "title": title,
                    "concepts": 0,
                    "concept_ids": [],
                },
            )
            row["concepts"] = int(row["concepts"]) + 1
            row["concept_ids"].append(node_id)
        if len(source_documents) < MAX_SOURCE_DOCUMENT_NODES:
            source_documents.append(
                {
                    "id": doc_id,
                    "title": title,
                    "page_number": source.get("page_number"),
                }
            )
    degree = len(graph.out.get(node_id, [])) + len(graph.inn.get(node_id, []))
    data: dict[str, Any] = {
        "id": node_id,
        "name": graph.label(node_id),
        "summary": str(node.get("summary") or "")[:summary_limit],
        "kind": str(
            node.get("concept_type")
            or node.get("type")
            or node.get("kind")
            or DEFAULT_KIND
        ),
        "difficulty": str(node.get("difficulty") or ""),
        "degree": degree,
        "source_count": len(linked_docs),
        "source_documents": source_documents,
    }
    domain = _infer_domain(node, linked_docs)
    if domain:
        data["domain"] = domain
    subdomain = str(node.get("subdomain") or "").strip()
    if subdomain:
        data["subdomain"] = subdomain
    if node.get("diagnostic") or node.get("has_diagnostic"):
        data["has_diagnostic"] = True
    return {"data": data}


def _edge_payload(graph: Any, source: str, target: str, relation: str) -> dict[str, Any]:
    """Build a Cytoscape edge payload with any stored edge_records provenance."""
    record = getattr(graph, "edge_records", {}).get((source, target, relation)) or {}
    source_ref = str(record.get("source_ref") or record.get("source") or "").strip()
    evidence = str(record.get("evidence") or "").strip()
    doc_id = str(record.get("doc_id") or "").strip()
    page_number = record.get("page_number")
    review_status = str(record.get("review_status") or "").strip()
    is_verified = review_status == "VERIFIED_ACTIVE"
    data: dict[str, Any] = {
        "id": f"{source}:{relation}:{target}",
        "source": source,
        "target": target,
        "rel_label": relation,
        "source_ref": source_ref,
        "validation_state": "VERIFIED_ACTIVE" if is_verified else "candidate_unreviewed",
        "human_verified": False,
    }
    if is_verified and record.get("entailment_score") is not None:
        data["entailment_score"] = record.get("entailment_score")
    if evidence:
        data["evidence"] = evidence
    if doc_id:
        data["doc_id"] = doc_id
    if page_number is not None and page_number != "":
        data["page_number"] = page_number
    return {"data": data}


def _full_graph_payload(graph: Any) -> dict[str, Any]:
    """Project the complete institutional graph without source passage text."""
    cache_key = (
        id(graph),
        str(getattr(graph, "graph_version", "unknown")),
        len(getattr(graph, "nodes", {})),
    )
    with _GRAPH_CACHE_LOCK:
        cached = _GRAPH_CACHE.get(cache_key)
        if cached is not None:
            return cached
    documents: dict[str, dict[str, Any]] = {}
    nodes = [
        _node_payload(graph, node_id, MAX_PUBLIC_SUMMARY_CHARS, documents=documents)
        for node_id in graph.nodes
    ]
    edges = []
    seen: set[tuple[str, str, str]] = set()
    for source, neighbors in graph.out.items():
        for relation, target in neighbors:
            key = (source, target, relation)
            if target not in graph.nodes or key in seen:
                continue
            seen.add(key)
            edges.append(_edge_payload(graph, source, target, relation))
    accepted_edges = sum(
        1 for edge in edges if edge["data"].get("validation_state") == "VERIFIED_ACTIVE"
    )
    result = {
        "nodes": nodes,
        "edges": edges,
        "documents": sorted(documents.values(), key=lambda row: str(row["title"]).casefold()),
        "counts": {
            "concepts": len(nodes),
            "relationships": len(edges),
            "documents": len(documents),
        },
        "corpus_source": getattr(graph, "corpus_source", "unknown"),
        "graph_version": getattr(graph, "graph_version", "unknown"),
        "graph_qualified": accepted_edges > 0,
        "accepted_semantic_edges": accepted_edges,
        "last_sync": getattr(graph, "last_sync", None),
    }
    with _GRAPH_CACHE_LOCK:
        if len(_GRAPH_CACHE) >= 4:
            _GRAPH_CACHE.clear()
        _GRAPH_CACHE[cache_key] = result
    return result


def register(app: Flask, ctx: AppContext) -> None:
    """Register the graph neighborhood route on ``app``."""

    def _require_graph_auth(*, elevated: bool = False) -> ResponseReturnValue | None:
        if not ctx.auth.required():
            return None
        principal = getattr(request, "archipelago_principal", None)
        if principal is None:
            principal, err = ctx.auth.principal()
        else:
            err = ""
        if principal is None or not principal.get("id"):
            return jsonify({"error": "unauthorized", "detail": err or "Authentication required"}), 401
        if elevated and principal.get("role") not in ELEVATED_ROLES:
            return jsonify({"error": "forbidden", "detail": "Elevated role required"}), 403
        return None

    @app.get("/api/graph/hubs")  # type: ignore[misc]
    def graph_hubs() -> ResponseReturnValue:
        """Return prominent saved concepts for the academic graph entry view."""
        denied = _require_graph_auth()
        if denied is not None:
            return denied
        payload = _full_graph_payload(ctx.engine.graph)
        nodes = sorted(
            (item for item in payload["nodes"] if item["data"]["degree"] > 0),
            key=lambda item: (-item["data"]["degree"], item["data"]["name"]),
        )[:GRAPH_HUB_LIMIT]
        ids = {item["data"]["id"] for item in nodes}
        candidates = [
            item
            for item in payload["edges"]
            if item["data"]["source"] in ids and item["data"]["target"] in ids
        ]
        edges = sorted(candidates, key=lambda row: row["data"]["id"])[:GRAPH_HUB_EDGE_LIMIT]
        return jsonify(
            {
                "nodes": nodes,
                "edges": edges,
                "counts": payload["counts"],
                "graph_qualified": bool(payload.get("graph_qualified")),
                "accepted_semantic_edges": int(payload.get("accepted_semantic_edges") or 0),
            }
        )

    @app.get("/api/research/graph/full")  # type: ignore[misc]
    def graph_full() -> ResponseReturnValue:
        """Return every indexed concept and relationship for the staff canvas."""
        denied = _require_graph_auth(elevated=True)
        if denied is not None:
            return denied
        return jsonify(_full_graph_payload(ctx.engine.graph))

    @app.get("/api/graph/page")  # type: ignore[misc]
    def graph_global_page() -> ResponseReturnValue:
        """Page every exported concept while leaving focused routes unchanged."""
        denied = _require_graph_auth()
        if denied is not None:
            return denied
        payload = _full_graph_payload(ctx.engine.graph)
        try:
            offset = max(0, int(request.args.get("offset", 0)))
            size = max(
                1, min(GLOBAL_PAGE_CEILING, int(request.args.get("limit", GLOBAL_PAGE_SIZE)))
            )
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_pagination"}), 400
        query = (request.args.get("q") or "").casefold().strip()
        domain_q = (request.args.get("domain") or "").strip()
        available_domains = sorted(
            {
                str(row["data"].get("domain") or "").strip()
                for row in payload["nodes"]
                if str(row["data"].get("domain") or "").strip()
            }
        )
        nodes = sorted(
            payload["nodes"],
            key=lambda row: (-int(row["data"].get("degree") or 0), row["data"]["id"]),
        )
        if domain_q:
            nodes = [
                row
                for row in nodes
                if str(row["data"].get("domain") or "").strip().casefold() == domain_q.casefold()
            ]
        if query:
            document_hits = {
                cid
                for document in payload["documents"]
                if query in str(document["title"]).casefold()
                for cid in document["concept_ids"]
            }
            nodes = [
                row
                for row in nodes
                if query
                in " ".join(
                    str(row["data"].get(key) or "") for key in ("id", "name", "summary", "domain")
                ).casefold()
                or row["data"]["id"] in document_hits
            ]
        page_nodes = nodes[offset : offset + size]
        page_ids = {row["data"]["id"] for row in page_nodes}
        relation = (request.args.get("relation") or "").upper()
        edges = [
            row
            for row in payload["edges"]
            if row["data"]["source"] in page_ids
            and row["data"]["target"] in page_ids
            and (not relation or row["data"]["rel_label"] == relation)
        ]
        return jsonify(
            {
                "nodes": page_nodes,
                "edges": edges,
                "counts": payload["counts"],
                "available_domains": available_domains,
                "corpus_source": payload["corpus_source"],
                "offset": offset,
                "graph_version": payload["graph_version"],
                "graph_qualified": False,
                "accepted_semantic_edges": 0,
                "last_sync": payload["last_sync"],
                "next_offset": offset + size if offset + size < len(nodes) else None,
                "matched_total": len(nodes),
            }
        )

    @app.get("/api/research/graph/subgraph")  # type: ignore[misc]
    @app.get("/api/graph/subgraph")  # type: ignore[misc]
    def graph_subgraph() -> ResponseReturnValue:
        """Return a bounded, interactive neighborhood around one concept."""
        denied = _require_graph_auth()
        if denied is not None:
            return denied
        graph = ctx.engine.graph
        target_id = (request.args.get("target_id") or "").strip()
        query = (request.args.get("q") or "").strip()
        if not target_id and query:
            ranked = graph.rank(query, top_k=1)
            target_id = ranked[0][1] if ranked else ""
        if target_id not in graph.nodes:
            return jsonify({"error": "not_found", "detail": "No matching graph concept."}), 404
        try:
            max_nodes = max(
                MAX_NODES_FLOOR,
                min(MAX_NODES_CEILING, int(request.args.get("max_nodes") or MAX_NODES_DEFAULT)),
            )
        except (TypeError, ValueError):
            max_nodes = MAX_NODES_DEFAULT
        try:
            max_depth = max(1, min(GRAPH_MAX_DEPTH, int(request.args.get("depth") or GRAPH_DEPTH)))
        except (TypeError, ValueError):
            max_depth = GRAPH_DEPTH

        selected = [target_id]
        selected_set = {target_id}
        edge_rows = []
        queue = [(target_id, 0)]
        while queue and len(selected) < max_nodes:
            current, depth = queue.pop(0)
            if depth >= max_depth:
                continue
            neighbors = [
                (current, neighbor, relation) for relation, neighbor in graph.out.get(current, [])
            ]
            neighbors.extend(
                (neighbor, current, relation) for relation, neighbor in graph.inn.get(current, [])
            )
            for source, target, relation in neighbors:
                edge_rows.append((source, target, relation))
                neighbor = target if source == current else source
                if neighbor not in selected_set and len(selected) < max_nodes:
                    selected_set.add(neighbor)
                    selected.append(neighbor)
                    queue.append((neighbor, depth + 1))

        nodes = [_node_payload(graph, node_id, SUMMARY_CHAR_LIMIT) for node_id in selected]
        edges = []
        seen_edges = set()
        for source, target, relation in edge_rows:
            key = (source, target, relation)
            if source not in selected_set or target not in selected_set or key in seen_edges:
                continue
            seen_edges.add(key)
            edges.append(_edge_payload(graph, source, target, relation))
        return jsonify({"target_id": target_id, "nodes": nodes, "edges": edges, "graph_qualified": False, "accepted_semantic_edges": 0})
