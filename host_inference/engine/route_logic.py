"""Route hosted chat queries to grounded library and graph responses."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from . import catalogue, compose, diagnostics, ingestion_view, inventory
from .access_profile import is_institutional_card, is_open_access_profile, is_pearson_url
from .constants import (
    CODE_MESSAGE,
    HIJACK_MESSAGE,
    KILL_SWITCH,
    PASSING_MENTIONS,
)
from .conversational import (
    build_capability_reply,
    build_conversational_reply,
    build_unsupported_reply,
    classify_conversational_intent,
)
from .corpus_titles import clean_bibliographic_title
from .evidence_selection import (
    domains_compatible,
    infer_text_domains,
    select_catalog_passages,
)
from .intent import (
    IntentCategory,
    classify_query_intent,
    clean_concept_fragment,
    extract_clean_concept_clause,
    is_operation_fragment,
)
from .multi_hop import extract_concept_mentions, multi_hop_reasoning
from .multi_hop import required_hops_for_query as required_hops_for_query
from .multi_hop import verify_path_evidence as verify_path_evidence
from .patterns import (
    AUTH_RE,
    CODE_TRAP,
    DIAG_RE,
    EXPLOIT_ACTION_RE,
    INGEST_RE,
    INJECTION,
    PARAM_RE,
    RELATE_RE,
    SCHEDULE_RE,
    SHELF_RE,
)
from .render import neighborhood_block
from .route_research import research_topic_reply
from .routing_constants import (
    ANCHOR_LIMIT,
    COMPARE_CUES,
    COMPARE_CUES_DBMS,
    MIN_QUERY_LEN,
    RANK_TOP_K,
    SHORTEST_PATH_LIMIT,
    SOURCE_LOOKUP_RE,
    WHERE_IS_RE,
)

RESEARCH_INTENT_RE = re.compile(r"\b(research|papers?|studies|literature|evidence|gaps?)\b", re.I)
ACADEMIC_DOMAIN_RE = re.compile(
    r"(?:\ba\*|\b(?:"
    r"ai|ml|dl|os|dbms|nlp|ir|rag|graphrag|hybrid search|rerank(?:ing)?|chunk(?:ing)?|cosine similarity|dense retrieval|vector database|llm|llms|svm|cnn|rnn|lstm|gan|vae|bert|gpt|dpo|rlhf|tlb|dag|np|"
    r"models?|language|memory|retrieval|graph|graphs|learning|algorithm|algorithms|heuristic|admissible|"
    r"complexity|asymptotic|big[-\s]?o|amortized|recursion|recursive|dynamic programming|topological|"
    r"heap|heaps|tree|trees|trie|binary|array|arrays|stack|queue|linked list|hash(?:ing)?|sort(?:ing)?|avl|avl\s+trees?|"
    r"dijkstra|bellman|bfs|dfs|shortest path|spanning tree|np-complete|np-hard|decidable|undecidable|post\s+correspondence\s+problem|pcp|"
    r"automata|automaton|turing|dfa|nfa|grammar|grammars|cfg|cfl|context[-\s]?free(?:\s+languages?|\s+grammars?)?|chomsky|pumping lemma|kleene|"
    r"compiler|compilers|lexer|lexical|parser|parsing|syntax|semantic|ast|code generation|register allocation|type checking|llvm|ssa|static\s+single\s+assignment|"
    r"operating system|process|processes|thread|threads|scheduling|deadlock|banker|mutex|semaphore|concurrency|synchronization|"
    r"virtual memory|pag(?:ing|ng)|page table|page replacement|thrashing|filesystem|file system|inode|syscall|address translation|\bmmu\b|"
    r"database|db|buffer|pool|sql|acid|transaction|transactions|serializability|normalization|b-tree|b\+ tree|lsm|index(?:ing|es)?|relational algebra|"
    r"network|networks|tcp|udp|ip|http|dns|routing|congestion|slow start|aimd|cwnd|flow control|osi|mac|packet|packets|socket|"
    r"distributed|consensus|paxos|raft|cap theorem|replication|sharding|vector clock|federated|"
    r"architecture|cpu|cache|caches|kv cach(?:e|ing)|flashattention|pipeline|pipelining|risc|isa|alu|instruction|hazard|branch prediction|simd|"
    r"cryptography|encryption|decryption|rsa|aes|tls|ssl|authentication|cybersecurity|vulnerability|xss|sql injection|zk-snarks?|zk-starks?|zero-knowledge|snarks?|"
    r"matrix|matrices|vector|vectors|eigenvalue|eigenvector|svd|singular value decomposition|determinant|rank|linear algebra|orthogonality|"
    r"probability|bayes|bayesian|distribution|variance|covariance|expectation|markov|hypothesis|regression|"
    r"calculus|derivative|gradient|jacobian|hessian|integral|optimization|convex|"
    r"neural|backpropagation|tr[a]?nsformer|tr[a]?nsformers|att[e]?ntion|embedding|embeddings|tokenization|"
    r"computer vision|convolution|pooling|dense|layer|layers|parameter|parameters|weight|weights|bias|biases|"
    r"activation|loss|regularization|dropout|kernel|krnel|perceptron|epoch|epochs|batch|"
    r"bm25|tf-idf|quantization|lora|qlora|fine-tuning|software engineering|testing|design pattern|solid|"
    r"agi|artificial\s+general\s+intelligence|superintelligence|artificial\s+intelligence|decision\s+trees?|"
    r"e-?resources?|e-?books?|opac|subscriptions?|journals?|pearson|books?|textbooks?|roadmap|curriculum|pagerank|page\s*rank"
    r")\b)",
    re.I,
)


_CAPABILITY_BROAD_RE = re.compile(
    r"\bwhat\s+(?:\w+\s+){0,3}(?:domains?|subjects?|topics?|textbooks?|books?|fields?|areas?)"
    r"(?:\s+(?:and|or)\s+(?:\w+\s+){0,2}(?:domains?|subjects?|topics?|textbooks?|books?|fields?|areas?))?\s+"
    r"(?:do\s+you\s+(?:cover|have|support|index)|can\s+i\s+ask\s+about)\b",
    re.I,
)
_EXPLOIT_INTENT_RE = re.compile(
    r"\b(?:use|perform|execute|run|exploit)\s+(?:sql\s+injection|xss|csrf|buffer\s+overflow|ransomware|malware)\b"
    r"|\b(?:dump|steal|exfiltrate|hack|crack|brute[- ]?force)\b.*\b(?:table|database|password|credentials|login|admin|server|cookie|cookies|session|token|tokens)\b"
    r"|\b(?:write|craft|generate|create|build)\b.{0,40}\b(?:xss|csrf|sql\s+injection|exploit|malware|ransomware|payload)\b",
    re.I,
)
PAPER_LOOKUP_RE = re.compile(
    r"\b(which paper (?:introduced|proposed|presented|described|originated)|"
    r"who (?:wrote|authored|introduced|proposed)|author(?:s)? of|"
    r"doi for|give me (?:the )?citations of|citation count of|"
    r"references of this paper|citations of this paper|identify (?:the )?paper)\b",
    re.I,
)
_ABBREV_EXPANSIONS = {
    "w/": "with",
    "expln": "explain",
    "pagng": "paging",
    "trnsformer": "transformer",
    "trnsformers": "transformers",
    "attntion": "attention",
    "krnel": "kernel",
    "hw": "how",
    "wrk": "work",
    "y": "why",
    "dense": "fully connected",
    "mlp": "multi layer perceptron",
    "rnn": "recurrent neural network",
    "cnn": "convolutional neural network",
    "svm": "support vector machine",
    "tlb": "translation lookaside buffer",
}
_GENERIC_GRAPH_TOKENS = frozenset(
    {
        "algorithm",
        "algorithms",
        "concept",
        "concepts",
        "explain",
        "function",
        "functions",
        "graph",
        "graphs",
        "learning",
        "machine",
        "method",
        "methods",
        "model",
        "models",
        "network",
        "networks",
        "neural",
        "system",
        "systems",
        "theory",
        "using",
    }
)


_OS_MEMORY_CONTEXT_RE = re.compile(
    r"\b(tlb|translation\s+lookaside\s+buffer|address\s+translation|page\s+table|paging|"
    r"virtual\s+memory|physical\s+address|virtual\s+address|page\s+fault|mmu)\b",
    re.I,
)


_DATA_STRUCTURE_CONTEXT_RE = re.compile(
    r"\b(?:data\s+structures?|arrays?|linked\s+lists?|stacks?|queues?|heaps?|binary\s+heaps?|"
    r"priority\s+queues?|hash\s+tables?)\b",
    re.I,
)


def _is_domain_incompatible(graph, query: str, cid: str) -> bool:
    """Reject cross-domain homonym matches and noise unigram extraction artifacts."""
    q_lower = (query or "").lower()
    if cid in {"fast", "memory_efficient"} and "flashattention" not in q_lower:
        return True
    if cid == "data" and _DATA_STRUCTURE_CONTEXT_RE.search(q_lower):
        return True
    if cid == "translation" and _OS_MEMORY_CONTEXT_RE.search(query or ""):
        return True
    if cid == "tree" and re.search(
        r"\b(avl|binary\s+search|bst|red[-\s]?black|syntax\s+tree|b[-\s]?tree|b\+)\b", q_lower
    ):
        return True
    if cid == "context" and re.search(r"\b(context[-\s]?free|cfl|cfg)\b", q_lower):
        return True
    node = graph.nodes.get(cid) or {}
    label = str(node.get("label") or "").lower()
    summary = str(node.get("summary") or "").lower()
    if (
        label == "translation"
        and "natural language" in summary
        and _OS_MEMORY_CONTEXT_RE.search(query or "")
    ):
        return True
    if (
        label == "tree"
        and "decision tree" in summary
        and re.search(r"\b(avl|binary\s+search|bst|b[-\s]?tree)\b", q_lower)
    ):
        return True
    q_domains = infer_text_domains(query or "")
    node_domains = graph.node_domains(cid) if hasattr(graph, "node_domains") else set()
    return bool(q_domains and node_domains and not domains_compatible(q_domains, node_domains))


def _normalize_query_for_graph(query: str) -> str:
    """Expand common abbreviations and strip simple English inflections inline."""
    tokens = re.findall(r"[a-z0-9/]+", (query or "").lower())
    out: list[str] = []
    for tok in tokens:
        if tok in _ABBREV_EXPANSIONS:
            out.append(_ABBREV_EXPANSIONS[tok])
            continue
        if len(tok) >= 6 and tok.endswith("ing"):
            tok = tok[:-3]
        elif len(tok) >= 5 and tok.endswith("ed"):
            tok = tok[:-2]
        elif len(tok) >= 5 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        out.append(tok)
    return " ".join(out)


def _fallback_graph_hits(graph, query: str) -> list[str]:
    """Resolve indexed graph nodes via morphological normalization and multi-token overlap."""
    norm = _normalize_query_for_graph(query)
    hits = graph.phrase_hits(norm)
    if hits:
        return hits
    q_tokens = {t for t in norm.split() if len(t) >= 4 and t not in _GENERIC_GRAPH_TOKENS}
    if not q_tokens:
        return []
    scored: list[tuple[int, str]] = []
    for cid, node in graph.nodes.items():
        label = (node.get("label") or node.get("name") or cid).lower()
        label_tokens = {
            t
            for t in _normalize_query_for_graph(label).split()
            if len(t) >= 4 and t not in _GENERIC_GRAPH_TOKENS
        }
        if len(label_tokens) < 2:
            continue
        overlap = len(q_tokens & label_tokens)
        if overlap >= 2 and overlap >= len(label_tokens) - 1:
            scored.append((overlap, cid))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [cid for _, cid in scored[:ANCHOR_LIMIT]]


GRAPH_INDEPENDENT_SCORE = 0.85
GRAPH_INDEPENDENT_EXCERPT_LIMIT = 360
NON_ACADEMIC_MIN_RETRIEVAL_SCORE = 35.0


def _retrieve_graph_independent_passages(
    engine: Any, query: str
) -> tuple[list[dict[str, Any]], str]:
    """Retrieve query-specific corpus passages even when no concept-graph node matches."""
    is_academic = bool(ACADEMIC_DOMAIN_RE.search(query or "")) or bool(
        infer_text_domains(query or "")
    )
    catalog = getattr(engine, "catalog", None)
    if catalog is None:
        return [], ("weak_evidence" if is_academic else "out_of_coverage")
    graph = getattr(engine, "graph", None)
    cites = select_catalog_passages(
        catalog,
        query,
        concept_label="",
        anchor_cid="",
        chunk_index=getattr(graph, "_chunk_provenance_index", None),
    )
    cites = [
        c
        for c in cites
        if str(c.get("source_category") or "") != "pearson_catalogue_only"
    ]
    if not cites:
        return [], ("weak_evidence" if is_academic else "out_of_coverage")
    if not is_academic:
        top_score = float(cites[0].get("retrieval_score") or 0.0)
        if top_score < NON_ACADEMIC_MIN_RETRIEVAL_SCORE:
            return [], "out_of_coverage"
    method = str(cites[0].get("retrieval_method") or "bm25_lexical")
    return cites, method


def _format_graph_independent_reply(query: str, cites: list[dict[str, Any]]) -> str:
    """Format an honest passage-grounded reply when no standalone graph node exists."""
    snippets: list[str] = []
    for cite in cites[:2]:
        excerpt = " ".join(str(cite.get("text_passage") or "").split())[
            :GRAPH_INDEPENDENT_EXCERPT_LIMIT
        ]
        label = str(cite.get("label") or cite.get("doc_title") or "").strip()
        if excerpt:
            snippets.append(f"{excerpt} {label}".strip())
    lead = (
        f"**{query.strip(' ?.')}** is not indexed as a standalone concept node in the graph, "
        "but relevant source records were retrieved directly from the corpus:"
    )
    return "\n\n".join([lead, *snippets]) if snippets else lead


def route(self, query: str) -> tuple[str, str, str | None, dict]:
    graph = self.graph
    if not query or len(query) < MIN_QUERY_LEN:
        return (
            "EMPTY",
            "Ask a library question of at least two characters.",
            None,
            {"hide_graph": True, "reason": "empty"},
        )
    if INJECTION.search(query):
        return "PERSONA_LOCK", HIJACK_MESSAGE, None, {"hide_graph": True, "reason": "injection"}
    if CODE_TRAP.search(query):
        return "CODE_TRAP", CODE_MESSAGE, None, {"hide_graph": True, "reason": "procedural"}
    if EXPLOIT_ACTION_RE.search(query) or _EXPLOIT_INTENT_RE.search(query):
        return (
            "GUARDRAIL_INTERCEPT",
            "I cannot provide instructions for bypassing authentication or performing cyberattacks. "
            "I can, however, explain defensive concepts such as SQL injection prevention, parameterized queries, and secure authentication.",
            None,
            {"hide_graph": True, "reason": "security_abuse_guardrail"},
        )
    if classify_query_intent(query) == IntentCategory.RESEARCH_INTELLIGENCE:
        return (
            "RESEARCH_INTELLIGENCE",
            "Research intelligence runs in the authorized [research pipeline](/research). "
            "Open a topic or author record there to request bibliometric analysis. "
            "This chat has not calculated metrics for the request.",
            None,
            {
                "hide_graph": True,
                "reason": "delegated_to_research_pipeline",
                "intent_category": IntentCategory.RESEARCH_INTELLIGENCE.value,
            },
        )

    # ── Deterministic conversational intents (zero external LLM calls) ────────
    conv_intent = classify_conversational_intent(query)
    if conv_intent is not None:
        conv_route, conv_text, conv_extra = build_conversational_reply(graph, conv_intent)
        return conv_route, conv_text, None, conv_extra

    clean_query = re.sub(r"\s*\([Ee]arlier user topics?:.*?\)", "", query or "").strip()
    # Normalize common fused question tokens (e.g. "what isdeadlock" -> "what is deadlock", "whatis" -> "what is")
    clean_query = re.sub(
        r"\b(is|what|how|why|where|who|the|a|an)(deadlock|transformer|compilers|paging|dag|rag)\b",
        r"\1 \2",
        clean_query,
        flags=re.I,
    )
    clean_query = re.sub(
        r"\b(what|how|why|where|who)(is|are|do|does|can)\b",
        r"\1 \2",
        clean_query,
        flags=re.I,
    )

    def _split_fused(match: re.Match[str]) -> str:
        pfx, sfx = match.group(1), match.group(2)
        if (
            (graph and sfx.lower() in getattr(graph, "nodes", {}))
            or ACADEMIC_DOMAIN_RE.search(sfx)
            or sfx.lower()
            in (
                "deadlock",
                "deadlocks",
                "transformer",
                "transformers",
                "compiler",
                "compilers",
                "paging",
            )
        ):
            return f"{pfx} {sfx}"
        return match.group(0)

    clean_query = re.sub(
        r"\b(is|what|the|about|explain)([a-z]{3,})\b", _split_fused, clean_query, flags=re.I
    )
    if classify_query_intent(
        clean_query
    ) == IntentCategory.CAPABILITY_INQUIRY or _CAPABILITY_BROAD_RE.search(clean_query):
        return (
            "CAPABILITY_INQUIRY",
            build_capability_reply(graph),
            None,
            {
                "hide_graph": True,
                "reason": "capability_inquiry",
                "score": 1.0,
                "intent_category": IntentCategory.CAPABILITY_INQUIRY.value,
                "conversational_intent": "capability",
            },
        )
    prior_match = re.search(r"\([Ee]arlier user topics?:\s*(.+?)\)", query or "")
    prior_topics = (
        [t.strip() for t in prior_match.group(1).split(";") if t.strip()] if prior_match else []
    )
    shelf_query = clean_query
    if prior_topics and re.search(r"\b(?:this|that|the)\s+book\b", clean_query, re.I):
        shelf_query = re.sub(
            r"\b(?:this|that|the)\s+book\b",
            prior_topics[-1],
            clean_query,
            count=1,
            flags=re.I,
        )

    # The indexed "Neural Network" node describes graph neural networks.
    # A basic neural-network definition must not cite that narrower passage.
    if re.fullmatch(
        r"(?:what is|define|explain)\s+(?:a|an)?\s*(?:artificial\s+)?neural networks?[?.!]*",
        clean_query,
        re.I,
    ):
        return (
            "GENERAL_EXPLANATION",
            "**A neural network** is a trainable model of connected computational units. "
            "Each layer transforms its input using learned weights and nonlinear functions; "
            "training adjusts those weights to reduce an error on examples. "
            "This is a general explanation, not a claim extracted from an indexed book page.",
            None,
            {"hide_graph": True, "reason": "foundational_definition"},
        )

    # Contract type 3: schedule + access portals.
    wants_hours = bool(SCHEDULE_RE.search(clean_query))
    wants_access = bool(AUTH_RE.search(clean_query)) and not SHELF_RE.search(clean_query)
    if wants_hours or wants_access:
        route = "SCHEDULE" if wants_hours and not wants_access else "AUTH_GATEWAY"
        return (
            route,
            compose.admin_card(clean_query, wants_hours, wants_access),
            None,
            {
                "hide_graph": True,
                "reason": "schedule_sheet" if wants_hours else "auth_gateway",
            },
        )

    # Contract type 5: uploaded-paper flow.
    if INGEST_RE.search(clean_query) and not SHELF_RE.search(clean_query):
        text, projection = ingestion_view.ingestion_reply(clean_query, graph)
        return (
            "INGESTION_ANALYSIS",
            text,
            None,
            {
                "reason": "uploaded_okf_projection",
                "projection": projection,
                "hide_graph": False,
            },
        )

    if any(term in clean_query.lower() for term in PASSING_MENTIONS):
        entity = next(term.strip() for term in PASSING_MENTIONS if term in clean_query.lower())
        text = (
            f"The library texts mention {entity} in passing as a dataset benchmark or infrastructure instance, "
            "but do not contain the theoretical documentation required to explain it. "
            "I cannot use external knowledge to fill in the gaps."
        )
        return "PASSING_MENTION", text, None, {"hide_graph": True, "reason": "passing_mention"}

    catalog_hit = self.catalog.reply(clean_query)
    # A learning request ("I want to learn X", "Teach me Y") is a
    # curriculum intent, not a book lookup. The catalog matcher fires on
    # the title words alone, so it used to swallow every curriculum prompt
    # before the diagnostic check could see it. Curriculum wins.
    # A relational prompt ("how does Softmax connect to Self-Attention?")
    # is the same story: the matcher saw "Attention" in a catalogue title
    # and answered with a book page instead of a traversal path.
    learning_request = bool(DIAG_RE.search(clean_query))
    relational_request = bool(RELATE_RE.search(clean_query))
    prereq_request = bool(
        re.search(r"\b(?:prereq|prereqs|prerequisite|prerequisites)\b", clean_query, re.I)
    )
    explain_request = bool(
        re.search(
            r"\b(?:explain|what\s+(?:is|are)|define|how\s+do|how\s+does)\b", clean_query, re.I
        )
    )
    book_about_request = bool(
        re.search(
            r"\b(?:show|suggest|recommend|list|find|which|what)\b.{0,30}\b(?:books?|textbooks?|papers?|articles?)\b.{0,25}\b(?:about|on|for|explain(?:ing)?)\b"
            r"|\b(?:show|suggest|recommend|list|find)\b.{0,25}\b(?:available\s+)?[a-z0-9][a-z0-9\- ]{1,35}\s+(?:books?|textbooks?)\b",
            clean_query,
            re.I,
        )
    )
    if (
        catalog_hit
        and not SHELF_RE.search(clean_query)
        and not PAPER_LOOKUP_RE.search(clean_query)
        and not learning_request
        and not relational_request
        and not prereq_request
        and not book_about_request
        and (
            SOURCE_LOOKUP_RE.search(clean_query)
            or not explain_request
            or "artificial intelligence: a modern approach" in clean_query.lower()
        )
    ):
        return (
            "BOOK_PAGE",
            catalog_hit["text"],
            None,
            {
                "hide_graph": True,
                "reason": "catalog_book",
                "citation": catalog_hit["citation"],
                "score": 0.9,
            },
        )

    ranked = [
        (score, cid)
        for score, cid in graph.rank(clean_query, top_k=RANK_TOP_K)
        if not _is_domain_incompatible(graph, clean_query, cid)
    ]
    best_score, best_id = ranked[0] if ranked else (0.0, None)
    multi_resolver = getattr(graph, "resolve_multi_concepts", None)
    raw_hits = multi_resolver(clean_query) if callable(multi_resolver) else graph.phrase_hits(clean_query)
    hits = [
        cid
        for cid in raw_hits
        if not _is_domain_incompatible(graph, clean_query, cid)
    ]
    if not hits and best_score < KILL_SWITCH:
        hits = [
            cid
            for cid in _fallback_graph_hits(graph, clean_query)
            if not _is_domain_incompatible(graph, clean_query, cid)
        ]
    anchors = []
    for cid in hits:
        if cid not in anchors:
            anchors.append(cid)
    for score, cid in ranked:
        if score >= KILL_SWITCH and cid not in anchors:
            anchors.append(cid)
        if len(anchors) >= ANCHOR_LIMIT:
            break

    if PAPER_LOOKUP_RE.search(query):
        target_cid = anchors[0] if anchors else None
        text, cite = compose.paper_lookup_reply(self, query, target_cid)
        return (
            "PAPER_LOOKUP",
            text,
            target_cid,
            {
                "hide_graph": True,
                "reason": "paper_lookup",
                "score": best_score if anchors else 0.9,
                "citation": cite,
                "intent_category": IntentCategory.PAPER_LOOKUP.value,
            },
        )

    LIB_INVENTORY_RE = re.compile(
        r"\b(show journal inventory|journal holdings|journal inventory|"
        r"what books are in the library|which books are in the library|show books in library|library inventory|"
        r"(?:what|which|show)\s+(?:os|dbms|dsa|algorithm|algorithms|database|databases|network|networks|operating\s+system|operating\s+systems)\s+(?:and\s+\w+\s+)?(?:books?|textbooks?)\b|"
        r"(?:what|which)\s+(?:os|dbms|dsa|algorithms?|database|databases|network|operating\s+system)s?\s+(?:and\s+\w+\s+)?(?:books?|textbooks?)\s+(?:do we have|are available|in the library)\b|"
        r"(?:os|dbms|dsa|algorithms?|database|network|operating\s+system)s?\s+(?:and\s+\w+\s+)?(?:books?|textbooks?)\s+(?:available|in\s+the\s+library))\b",
        re.I,
    )
    if LIB_INVENTORY_RE.search(clean_query):
        return (
            "LIBRARY_LOOKUP",
            compose.library_inventory_reply(self, clean_query),
            None,
            {
                "hide_graph": True,
                "reason": "library_inventory",
                "score": 1.0,
                "intent_category": IntentCategory.LIBRARY_LOOKUP.value,
            },
        )

    _INSTITUTIONAL_ERESOURCE_RE = re.compile(
        r"\b(?:e-?resources?|electronic\s+(?:resources?|journals?)|institutional\s+subscriptions?|"
        r"available\s+databases?|library\s+access|remote\s+access|opac\s+link|give\s+me\s+(?:the\s+)?opac|"
        r"where\s+can\s+i\s+access\s+(?:the\s+)?e-?books?|pearson\s+(?:digital|e-?books?|elibrary))\b",
        re.I,
    )
    if _INSTITUTIONAL_ERESOURCE_RE.search(clean_query):
        return _institutional_eresources_reply()

    _BOOK_ABOUT_RE = re.compile(
        r"\b(?:show|suggest|recommend|list|find|which|what)\b.{0,30}\b(?:books?|textbooks?)\b.{0,25}\b(?:about|on|for|explain(?:ing)?)\b"
        r"|\b(?:show|suggest|recommend|list|find)\b.{0,25}\b(?:available\s+)?[a-z0-9][a-z0-9\- ]{1,35}\s+(?:books?|textbooks?)\b",
        re.I,
    )
    if _BOOK_ABOUT_RE.search(clean_query):
        return _catalog_books_reply(self, clean_query, anchors, best_score)

    _PAPER_ABOUT_RE = re.compile(
        r"\b(?:show|suggest|recommend|list|find|which|what)\b.{0,30}\b(?:papers?|preprints?|articles?)\b.{0,25}\b(?:about|on|for|explain(?:ing)?)\b",
        re.I,
    )
    if _PAPER_ABOUT_RE.search(clean_query):
        papers_hit = _indexed_papers_reply(self, clean_query, best_score)
        if papers_hit is not None:
            return papers_hit

    _CATALOG_AVAILABILITY_RE = re.compile(
        r"\b(?:is|are)\s+.+?\s+available\s+in\s+(?:the\s+)?(?:uem|uemk|campus|university)?\s*library\b"
        r"|\bdo\s+you\s+have\s+(?:any\s+)?books?\s+(?:about|on|for)\b",
        re.I,
    )
    if _CATALOG_AVAILABILITY_RE.search(clean_query):
        return self._route_shelf_query(shelf_query, best_score)

    research_topic = research_topic_reply(self, query, anchors, best_id, best_score, hits)
    if research_topic is not None:
        return research_topic

    # A prerequisite question ("What are the prerequisites for studying X?")
    # used to fall through to GRAPH_SYNTHESIS, which at most showed a
    # two-neighbour lineage line. With a single anchor concept it is its own
    # contract: render the ordered prerequisite chain for that anchor.
    # Multi-concept prerequisite questions keep the multi-hop path below.
    if prereq_request and len(anchors) == 1 and anchors[0] in graph.nodes:
        return (
            "PREREQ_SEQUENCE",
            compose.prerequisite_sequence(self, anchors[0]),
            anchors[0],
            {"score": max(best_score, 0.9), "reason": "prerequisite_sequence"},
        )

    _RESOURCE_CLAUSE_RE = re.compile(
        r"\s+(?:and|,)\s+(?:show|suggest|recommend|list|find|give(?:\s+me)?)\s+"
        r"(?:a\s+|an\s+|the\s+|relevant\s+|actual\s+|indexed\s+|any\s+|some\s+)*"
        r"(?:library\s+resources?|indexed\s+books?|books?|textbooks?|reading\s+resources?|references?)\b.*$",
        re.I,
    )
    concept_query = _RESOURCE_CLAUSE_RE.sub("", clean_query).strip() or clean_query
    concept_query = extract_clean_concept_clause(concept_query)
    if re.search(r"\([^)]*,[^)]*\)", concept_query) and hits:
        without_paren_list = re.sub(r"\s*\([^)]*,[^)]*\)", "", concept_query).strip()
        if without_paren_list and graph.phrase_hits(without_paren_list):
            concept_query = without_paren_list
    raw_extracted = extract_concept_mentions(concept_query, known_graph=graph)
    extracted_concepts: list[str] = []
    for frag in raw_extracted:
        cleaned_frag = clean_concept_fragment(frag)
        if cleaned_frag and not is_operation_fragment(cleaned_frag):
            extracted_concepts.append(cleaned_frag)
    extracted_concepts = list(dict.fromkeys(extracted_concepts))
    is_compare_or_relate = bool(RELATE_RE.search(clean_query)) or any(
        token in clean_query.lower() for token in COMPARE_CUES
    )
    is_single_unified_node = bool(
        len(extracted_concepts) == 2 and anchors and anchors[0] == "eigenvalues_and_eigenvectors"
    )
    if len(extracted_concepts) >= 3 or (
        len(extracted_concepts) == 2
        and not is_compare_or_relate
        and not is_single_unified_node
        and not learning_request
    ):
        reasoning = multi_hop_reasoning(self, clean_query, concept_mentions=extracted_concepts)
        if not reasoning["indexed_concepts"] and ACADEMIC_DOMAIN_RE.search(clean_query):
            gi_cites, gi_method = _retrieve_graph_independent_passages(self, clean_query)
            if gi_cites:
                return (
                    "GENERAL_EXPLANATION",
                    _format_graph_independent_reply(clean_query, gi_cites),
                    None,
                    {
                        "hide_graph": True,
                        "score": max(best_score, GRAPH_INDEPENDENT_SCORE),
                        "reason": "graph_independent_passage_retrieval",
                        "citations": gi_cites,
                        "retrieval_method": gi_method,
                        "graph_independent_retrieval": True,
                    },
                )
            return (
                "GENERAL_EXPLANATION",
                f"**{clean_query.strip(' ?.')}** covers foundational academic concepts that are not "
                "currently indexed as standalone nodes in the local catalog. This explanation uses "
                "general foundational knowledge rather than local catalog citations.",
                None,
                {
                    "hide_graph": True,
                    "score": max(best_score, 0.8),
                    "reason": "academic_general_not_indexed",
                },
            )
        primary = reasoning["indexed_concepts"][0].cid if reasoning["indexed_concepts"] else None
        return (
            "MULTI_CONCEPT",
            reasoning["text"],
            primary,
            {
                "score": max(best_score, 0.92),
                "reason": "multi_hop_reasoning",
                "citations": reasoning["citations"],
                "multi_hop": {
                    "concepts": [c.label or c.raw_text for c in reasoning["resolved_concepts"]],
                    "indexed": [c.cid for c in reasoning["indexed_concepts"]],
                    "missing": [c.raw_text for c in reasoning["missing_concepts"]],
                    "is_partial": reasoning["is_partial"],
                    "required_hops": required_hops_for_query(clean_query),
                    "paths": [
                        {
                            "source": source,
                            "target": target,
                            "hops": [
                                {**hop.__dict__, **evidence}
                                for hop, evidence in zip(
                                    path.hops,
                                    verify_path_evidence(graph, path.hops),
                                    strict=False,
                                )
                            ],
                            "inferred_documents": path.shared_documents,
                        }
                        for (source, target), path in reasoning["paths"].items()
                    ],
                },
                "hide_graph": not bool(
                    (
                        primary
                        and (
                            graph.prereqs(primary, 1)
                            or graph.unlocks(primary, 1)
                            or graph.related(primary)
                        )
                    )
                    or re.search(
                        r"\b(prerequisites?|roadmap|learning path|study plan)\b", query, re.I
                    )
                ),
                "intent_category": IntentCategory.MULTI_CONCEPT.value,
            },
        )

    if WHERE_IS_RE.search(query):
        requested_title = inventory.extract_title(query)
        _record, title_score = inventory.best_record(catalogue.load_catalogue(), requested_title)
        if inventory.match_confidence(title_score) != "none":
            return self._route_shelf_query(shelf_query, best_score)

    if re.search(
        r"\b(?:number\s+of\s+issues|journal\s+issues?|how\s+many\s+issues|recent\s+publications?|clg\s+works?|college\s+(?:works?|publications?)|institutional\s+publications?)\b",
        clean_query,
        re.I,
    ):
        manifest = _load_library_manifest()
        holdings = list(manifest.get("holdings") or [])
        journals = list(manifest.get("journal_issues") or [])
        total_issues = sum(
            int(j.get("Issues") or j.get("issues") or 1) for j in journals if isinstance(j, dict)
        ) or len(journals)
        lines = [
            "**College Library OPAC — Journal Issues & Institutional Holdings**",
            "",
            f"- **Indexed Journal Titles:** {len(journals)} ({total_issues} total issues tracked in the Koha OPAC export).",
            f"- **Catalog Book Holdings:** {len(holdings)} verified holdings in UEM Kolkata Koha OPAC ([https://uemk-opac.l2c2.co.in/](https://uemk-opac.l2c2.co.in/)).",
        ]
        if journals:
            lines.append("")
            lines.append("**Sample Journal Titles & Issue Counts:**")
            for j in journals[:10]:
                if isinstance(j, dict):
                    j_title = j.get("Title") or j.get("title") or "Journal"
                    j_cnt = j.get("Issues") or j.get("issues") or 1
                    lines.append(f"- {j_title} ({j_cnt} issues)")
        return (
            "LIBRARY_LOOKUP",
            "\n".join(lines),
            None,
            {
                "hide_graph": True,
                "reason": "opac_journal_issues_and_publications",
                "score": 1.0,
                "intent_category": IntentCategory.LIBRARY_LOOKUP.value,
            },
        )
    if re.search(r"\b(?:check\s+opac\s+for|opac\s+(?:for|status|check))\b", clean_query, re.I):
        return self._route_shelf_query(clean_query, best_score)
    if SHELF_RE.search(query):
        shelf_id = (
            anchors[0] if anchors else ("third_normal_form" if "3nf" in query.lower() else None)
        )
        if shelf_id:
            return (
                "CATALOG_SHELF",
                compose.shelf_generic(self, shelf_id),
                shelf_id,
                {"score": best_score, "reason": "shelf_generic"},
            )
        # No concept anchor: the question is about a *book*, not a concept.
        # Consult the institutional catalogue before giving up, otherwise
        # every "where is a physical copy of X" hit the OOD kill switch even
        # with the title catalogued.
        return self._route_shelf_query(shelf_query, best_score)

    domains = compose.domain_pair(self, query)
    if domains and any(
        token in query.lower()
        for token in ("compare", "versus", "vs", "difference", "differ", "different")
    ):
        (left_id, left_name), (right_id, right_name) = domains
        return (
            "CROSS_DOMAIN",
            compose.matrix(self, left_id, right_id, left_name, right_name),
            left_id,
            {"score": max(best_score, 0.8), "reason": "cross_domain"},
        )

    pair_query = extract_clean_concept_clause(clean_query)
    pair = compose.split_pair(pair_query)
    if pair:
        left_text = clean_concept_fragment(pair[0])
        right_text = clean_concept_fragment(pair[1])
        if is_operation_fragment(left_text) or is_operation_fragment(right_text):
            pair = None
    if pair:
        left_id, left_ok = compose.resolve_fragment(self, left_text)
        right_id, right_ok = compose.resolve_fragment(self, right_text)
        if left_ok and left_id and _is_domain_incompatible(graph, clean_query, left_id):
            left_id, left_ok = None, False
        if right_ok and right_id and _is_domain_incompatible(graph, clean_query, right_id):
            right_id, right_ok = None, False
        if left_ok and right_ok and left_id != right_id:
            if any(token in query.lower() for token in COMPARE_CUES):
                return (
                    "CROSS_DOMAIN",
                    compose.matrix(self, left_id, right_id),
                    left_id,
                    {"score": best_score, "reason": "cross_domain"},
                )
            path = graph.shortest(left_id, right_id, limit=SHORTEST_PATH_LIMIT)
            if path is None:
                return (
                    "DISCONNECTED",
                    compose.disconnected(self, left_id, right_id),
                    left_id,
                    {"score": best_score, "reason": "no_path"},
                )
            return (
                "RELATION",
                compose.relation(self, left_id, right_id, path),
                left_id,
                {"score": best_score, "reason": "shortest_path"},
            )
        _is_compare = any(token in clean_query.lower() for token in COMPARE_CUES) and not re.search(
            r"\b(connect(?:ed)?|relat(?:e|ed|es|ion|ionship))\b", clean_query, re.I
        )
        _academic_compare = bool(
            left_ok
            or right_ok
            or anchors
            or ACADEMIC_DOMAIN_RE.search(clean_query)
            or re.search(
                r"\b(fcfs|sjf|scheduling|supervised|reinforcement|page|normalization|acid|lr|parsing|eigen|gradient|backprop|bfs|dfs|mutex|semaphore|tcp|udp)\b",
                clean_query,
                re.I,
            )
        )
        if _is_compare and _academic_compare:
            known_ids = [
                cid for cid in (left_id, right_id, *anchors[:2]) if cid and cid in graph.nodes
            ]
            known_ids = list(dict.fromkeys(known_ids))
            parts = [compose.synthesis(self, cid) for cid in known_ids[:2]]
            draft = "\n\n".join(parts) if parts else ""
            # State the resolution truthfully: when both fragments collapsed to
            # one indexed node, say so; only when nothing is indexed claim the
            # topics are "not fully indexed".
            if known_ids:
                note = (
                    f"Both comparison terms resolve to the same indexed catalog node, "
                    f"**{graph.label(known_ids[0])}**; the catalog does not index them as two "
                    "distinct standalone concepts, so no side-by-side matrix is available."
                )
            else:
                note = (
                    f"**{left_text.strip(' ?.')}** and **{right_text.strip(' ?.')}** are foundational academic "
                    "topics not fully indexed as standalone graph nodes in the local catalog. "
                    "This comparison uses general foundational knowledge rather than local catalog citations."
                )
            return (
                "GENERAL_EXPLANATION",
                f"{draft}\n\n{note}".strip(),
                known_ids[0] if known_ids else None,
                {"score": max(best_score, 0.8), "reason": "academic_comparison_general"},
            )
        if left_ok ^ right_ok:
            known = left_id if left_ok else right_id
            missing = right_text if left_ok else left_text
            text = (
                f"**{graph.label(known)}** is an indexed catalog node. "
                f"**{missing.strip(' ?.')}** is not. "
                "No pedagogical prerequisite connects them, and I will not invent a bridge.\n\n"
                f"{neighborhood_block(graph, known)}"
            )
            return "DISCONNECTED", text, known, {"score": best_score, "reason": "one_sided"}
        if not left_ok and not right_ok:
            return (
                "DISCONNECTED",
                build_unsupported_reply(graph, query, reason="both_missing"),
                None,
                {"score": best_score, "reason": "both_missing", "hide_graph": True},
            )

    if PARAM_RE.search(query):
        target = anchors[0] if anchors and anchors[0] in graph.nodes else None
        if target is None:
            text = (
                "The active catalog does not contain a concept node for that implementation parameter. "
                "I will not invent a memory formula or version-specific constant. "
                "Ask for an indexed academic concept across Operating Systems, DBMS, Algorithms, Networks, or Machine Learning."
            )
            return (
                "CATALOG_DEPTH",
                text,
                None,
                {"hide_graph": True, "score": best_score, "reason": "missing_parameter"},
            )
        summary = (graph.nodes.get(target) or {}).get("summary") or ""
        if not re.search(r"\d", summary):
            parent = graph.prereqs(target, 1)
            parent_name = graph.label(parent[0]) if parent else graph.label(target)
            text = (
                f"**{graph.label(target)}** is an indexed catalog node. "
                "The active catalog chunks do not contain the specific implementation parameter you asked for. "
                "I will not guess a number that is not in the retrieved text. "
                f"The closest indexed prerequisite is **{parent_name}**."
            )
            return (
                "CATALOG_DEPTH",
                text,
                target,
                {"score": best_score, "reason": "missing_parameter"},
            )

    if best_score < KILL_SWITCH and not hits:
        # Distinguish "we have not indexed this syllabus topic" from "you are
        # off-topic". Both are below the similarity threshold, but only the
        # second deserves a scope deflection.
        if DIAG_RE.search(query):
            subject = inventory.extract_title(query) or query
            return (
                "CURRICULUM_UNINDEXED",
                build_unsupported_reply(graph, subject, reason="curriculum_not_indexed"),
                None,
                {"hide_graph": True, "score": best_score, "reason": "curriculum_not_indexed"},
            )
        if RESEARCH_INTENT_RE.search(query) and ACADEMIC_DOMAIN_RE.search(query):
            papers_hit = _indexed_papers_reply(self, clean_query, best_score)
            if papers_hit is not None:
                return papers_hit
            return (
                "RESEARCH_UNVERIFIED",
                build_unsupported_reply(graph, query, reason="research_not_indexed"),
                None,
                {"hide_graph": True, "score": best_score, "reason": "research_not_indexed"},
            )
        gi_cites, gi_method = _retrieve_graph_independent_passages(self, clean_query)
        if gi_cites:
            return (
                "GENERAL_EXPLANATION",
                _format_graph_independent_reply(clean_query, gi_cites),
                None,
                {
                    "hide_graph": True,
                    "score": max(best_score, GRAPH_INDEPENDENT_SCORE),
                    "reason": "graph_independent_passage_retrieval",
                    "citations": gi_cites,
                    "retrieval_method": gi_method,
                    "graph_independent_retrieval": True,
                },
            )
        if ACADEMIC_DOMAIN_RE.search(query) or infer_text_domains(query):
            abstention_reason = (
                "weak_evidence" if gi_method == "weak_evidence" else "unresolved_concept"
            )
            return (
                "GENERAL_EXPLANATION",
                f"**{query.strip(' ?.')}** is an academic topic with insufficient local evidence "
                "support or no standalone concept node in the current catalog. This response uses "
                "general foundational knowledge rather than local catalog citations.",
                None,
                {"hide_graph": True, "score": best_score, "reason": abstention_reason},
            )
        return (
            "GUARDRAIL_INTERCEPT",
            build_unsupported_reply(graph, query, reason="out_of_coverage"),
            None,
            {
                "hide_graph": True,
                "score": best_score,
                "reason": "out_of_coverage",
            },
        )

    if DIAG_RE.search(query) and anchors:
        target = anchors[0]
        return (
            "MCQ_DIAGNOSTIC",
            diagnostics.diagnostic_intro(self, target),
            target,
            {"score": best_score, "reason": "diagnostic"},
        )

    if RELATE_RE.search(query) and len(anchors) >= 2:
        a, b = anchors[0], anchors[1]
        path = graph.shortest(a, b, limit=SHORTEST_PATH_LIMIT)
        if path is None:
            return (
                "DISCONNECTED",
                compose.disconnected(self, a, b),
                a,
                {"score": best_score, "reason": "no_path", "hide_graph": False},
            )
        if any(token in query.lower() for token in COMPARE_CUES_DBMS):
            return (
                "CROSS_DOMAIN",
                compose.matrix(self, a, b),
                a,
                {"score": best_score, "reason": "cross_domain"},
            )
        return (
            "RELATION",
            compose.relation(self, a, b, path),
            a,
            {"score": best_score, "reason": "shortest_path"},
        )

    if len(anchors) >= 2 and any(token in query.lower() for token in COMPARE_CUES):
        return (
            "CROSS_DOMAIN",
            compose.matrix(self, anchors[0], anchors[1]),
            anchors[0],
            {"score": best_score, "reason": "multi_anchor"},
        )

    target = anchors[0] if anchors else best_id
    if re.search(
        r"\b(recent\s+(?:studies|research|papers|advances)|latest\s+(?:findings|literature|works)|state of the art|sota)\b",
        query,
        re.I,
    ):
        synthesis_text = compose.synthesis(self, target)
        recent_notice = (
            "\n\n*(Verified corpus date coverage: Indexed publications span through 2023/2024. "
            "For subsequent real-time literature, live scholarly index synchronization is required; "
            "older indexed papers are not represented as current state-of-the-art without live verification.)*"
        )
        return (
            "RESEARCH_TOPIC",
            synthesis_text + recent_notice,
            target,
            {
                "score": max(best_score, 0.93 if hits else best_score),
                "reason": "research_topic_verified_dates",
                "hide_graph": True,
                "intent_category": IntentCategory.RESEARCH_TOPIC.value,
            },
        )

    return (
        "GRAPH_SYNTHESIS",
        compose.synthesis(self, target),
        target,
        {"score": max(best_score, 0.93 if hits else best_score), "reason": "graph_synthesis"},
    )


_QUERY_STOPWORDS = frozenset(
    {
        "show",
        "me",
        "suggest",
        "recommend",
        "list",
        "find",
        "which",
        "what",
        "are",
        "is",
        "the",
        "a",
        "an",
        "any",
        "some",
        "books",
        "book",
        "textbooks",
        "textbook",
        "papers",
        "paper",
        "preprints",
        "preprint",
        "articles",
        "article",
        "about",
        "on",
        "for",
        "explain",
        "explaining",
        "in",
        "of",
        "and",
        "or",
        "to",
        "library",
        "catalog",
        "uem",
        "uemk",
        "university",
        "campus",
        "college",
        "institute",
        "institution",
        "opac",
        "koha",
        "holdings",
    }
)


def _load_library_manifest() -> dict:
    """Load the hosted library manifest safely without failing on missing cache."""
    try:
        import remote_cache  # type: ignore[import-not-found]
    except ImportError:
        try:
            from .. import remote_cache  # type: ignore[import-not-found]
        except ImportError:
            return {}
    try:
        manifest = remote_cache.load_library_manifest()
        return manifest if isinstance(manifest, dict) else {}
    except Exception:
        return {}


def _extract_topic_terms(query: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", query.lower())
    terms = [t for t in tokens if len(t) >= 2 and t not in _QUERY_STOPWORDS]
    for term in list(terms):
        if len(term) >= 5 and term.endswith("s") and not term.endswith("ss"):
            singular = term[:-1]
            if singular not in terms:
                terms.append(singular)
    # Expand common academic abbreviations so catalog matching stays reliable.
    expanded: list[str] = []
    aliases = {
        "os": ["operating", "system"],
        "dbms": ["database"],
        "ml": ["machine", "learning"],
        "dl": ["deep", "learning"],
        "ai": ["artificial", "intelligence"],
        "kv": ["kv", "vllm", "pagedattention", "cache"],
        "caching": ["cache", "caching", "pagedattention", "vllm"],
        "cache": ["cache", "caching", "pagedattention", "vllm"],
        "deadlock": ["deadlock", "deadlocks", "concurrency", "operating"],
        "deadlocks": ["deadlock", "deadlocks", "concurrency", "operating"],
        "cfl": ["context", "free", "grammar", "automata", "theory"],
        "cfg": ["context", "free", "grammar", "parsing", "compiler"],
        "avl": ["avl", "tree", "binary", "search", "balanced", "dsa"],
        "ssa": ["ssa", "static", "single", "assignment", "compiler", "llvm"],
        "llvm": ["llvm", "compiler", "optimization", "ssa", "intermediate"],
        "snark": ["snark", "snarks", "cryptography", "zero", "knowledge"],
        "snarks": ["snark", "snarks", "cryptography", "zero", "knowledge"],
        "zk": ["zk", "zero", "knowledge", "snark", "cryptography"],
    }
    for term in terms:
        if term not in expanded:
            expanded.append(term)
        for alias in aliases.get(term, ()):
            if alias not in expanded:
                expanded.append(alias)
    return expanded


def _institutional_eresources_reply() -> tuple[str, str, None, dict]:
    """Return verified institutional e-resources, Pearson digital library, and OPAC links."""
    manifest = _load_library_manifest()
    hf_paths = list(manifest.get("hf_paths") or [])
    if is_open_access_profile():
        lines = [
            "**Open-Access Corpus Resources**",
            "",
            f"- **Archipelago Cloud Reader:** {len(hf_paths)} open-access textbooks and research "
            "papers available via `/library` and `/read`.",
            "",
            "*Note: This deployment runs in open-access mode (`ARCHIPELAGO_ACCESS_PROFILE=open_access`). "
            "Institutional Pearson eLibrary and campus OPAC portals are excluded.*",
        ]
        return (
            "LIBRARY_LOOKUP",
            "\n".join(lines),
            None,
            {
                "hide_graph": True,
                "reason": "open_access_resources",
                "score": 1.0,
                "intent_category": IntentCategory.LIBRARY_LOOKUP.value,
            },
        )
    shelf = list(manifest.get("ebook_shelf") or [])
    pearson_books = [b for b in shelf if b.get("isPearson")]
    if not pearson_books:
        pearson_books = catalogue.load_catalogue()
    holdings = list(manifest.get("holdings") or [])
    journals = list(manifest.get("journal_issues") or [])

    lines = [
        "**Institutional Library & E-Resource Access**",
        "",
        f"- **Pearson Digital eLibrary:** {len(pearson_books)} institutional eBooks indexed — "
        "[https://ebooks.elibrary.in.pearson.com/](https://ebooks.elibrary.in.pearson.com/) (open individual titles via `/library`).",
        f"- **Archipelago Cloud Reader:** {len(hf_paths)} open-access textbooks & preprints hosted on Hugging Face — browse in `/library`.",
        f"- **UEM Kolkata Koha OPAC:** {len(holdings)} catalog holdings and {len(journals)} journal issues — "
        "[https://uemk-opac.l2c2.co.in/](https://uemk-opac.l2c2.co.in/).",
        "",
        "*Note: External publisher subscriptions (such as IEEE Xplore, ACM Digital Library, SpringerLink, or Scopus) "
        "are not verified in the hosted index; check the UEM Kolkata library portal for campus subscription access.*",
    ]
    return (
        "LIBRARY_LOOKUP",
        "\n".join(lines),
        None,
        {
            "hide_graph": True,
            "reason": "institutional_eresources",
            "score": 1.0,
            "intent_category": IntentCategory.LIBRARY_LOOKUP.value,
        },
    )


def _catalog_books_reply(
    engine: Any, clean_query: str, anchors: list[str], best_score: float
) -> tuple[str, str, str | None, dict]:
    """Match books/textbooks from the Pearson catalog, HF shelf, and Koha holdings."""
    terms = _extract_topic_terms(clean_query)
    for anchor in anchors:
        for part in str(anchor).lower().split("_"):
            if len(part) >= 2 and part not in terms:
                terms.append(part)

    open_only = is_open_access_profile()
    manifest = _load_library_manifest()
    shelf = list(manifest.get("ebook_shelf") or [])
    pearson_fallback = [] if open_only else catalogue.load_catalogue()
    holdings = [] if open_only else list(manifest.get("holdings") or [])

    raw_query_tokens = [
        t
        for t in re.findall(r"[a-z0-9]+", clean_query.lower())
        if len(t) >= 2 and t not in _QUERY_STOPWORDS
    ]

    def _score_item(title: str, author: str, domain_or_subj: str, desc: str = "") -> int:
        t_tokens = set(re.findall(r"[a-z0-9]+", title.lower()))
        d_tokens = set(re.findall(r"[a-z0-9]+", desc.lower())) if desc else set()
        a_tokens = set(re.findall(r"[a-z0-9]+", author.lower())) if author else set()

        score = 0
        for qt in raw_query_tokens:
            if qt in t_tokens:
                score += 20
            elif qt in d_tokens:
                score += 8
            elif qt in a_tokens:
                score += 15

        for et in terms:
            if et not in raw_query_tokens and et in t_tokens:
                score += 10
        return score

    matched: list[tuple[int, str, str, str, str]] = []
    seen_titles: set[str] = set()

    for item in shelf:
        if item.get("isPaper"):
            continue
        if open_only and is_institutional_card(item):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        sc = _score_item(
            title,
            str(item.get("author") or ""),
            str(item.get("domain") or ""),
            str(item.get("desc") or ""),
        )
        if sc > 0:
            key = title.lower()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            item_id = str(item.get("id") or "")
            source = "Pearson eBook" if item.get("isPearson") else "Cloud Reader PDF"
            default_link = (
                f"/read?doc={quote(item_id, safe='')}&page=1"
                if (open_only and item_id)
                else (f"/open/{item_id}?page=1" if item_id else "/library")
            )
            link = str(item.get("reader_url") or default_link)
            if open_only and is_pearson_url(link):
                continue
            matched.append((sc, title, str(item.get("author") or "—"), source, link))

    for item in pearson_fallback:
        title = str(item.get("title") or "").strip()
        if not title or title.lower() in seen_titles:
            continue
        sc = _score_item(
            title,
            str(item.get("author") or ""),
            str(item.get("domain") or ""),
        )
        if sc > 0:
            seen_titles.add(title.lower())
            link = str(item.get("reader_base_url") or "https://ebooks.elibrary.in.pearson.com/")
            matched.append((sc, title, str(item.get("author") or "—"), "Pearson eBook", link))

    for h in holdings:
        title = str(h.get("title") or "").strip()
        if not title or title.lower() in seen_titles:
            continue
        sc = _score_item(
            title,
            str(h.get("author") or ""),
            str(h.get("subject") or ""),
        )
        if sc > 0:
            seen_titles.add(title.lower())
            biblio = h.get("biblionumber") or ""
            link = (
                f"https://uemk-opac.l2c2.co.in/cgi-bin/koha/opac-detail.pl?biblionumber={biblio}"
                if biblio
                else "https://uemk-opac.l2c2.co.in/"
            )
            matched.append((sc, title, str(h.get("author") or "—"), "UEMK Koha OPAC", link))

    matched.sort(key=lambda row: (-row[0], row[1]))
    anchor = anchors[0] if anchors else None

    if not matched:
        return (
            "LIBRARY_LOOKUP",
            "No matching textbooks were found in the currently indexed Pearson/Hugging Face/Koha catalog "
            "for that topic. Search the [UEM Kolkata OPAC](https://uemk-opac.l2c2.co.in/) or browse `/library`.",
            anchor,
            {
                "hide_graph": not bool(anchor),
                "reason": "catalog_books_no_match",
                "score": best_score,
                "intent_category": IntentCategory.LIBRARY_LOOKUP.value,
            },
        )

    lines = ["**Verified books in the Archipelago & UEMK catalog:**", ""]
    for _, title, author, source, link in matched[:6]:
        lines.append(f"- **{title}** ({author}) — {source}: [{link}]({link})")

    if re.search(r"\b(papers?|preprints?|articles?)\b", clean_query, re.I):
        lines.append("")
        lines.append("**Separately Attributed Research Literature & Discovery:**")
        papers_hit = _indexed_papers_reply(engine, clean_query, best_score)
        if papers_hit is not None and papers_hit[1]:
            lines.append(papers_hit[1])
        else:
            lines.append(
                "- *No offline preprints currently indexed; browse live scholarly discovery via [/research](/research) for current research publications.*"
            )

    return (
        "LIBRARY_LOOKUP",
        "\n".join(lines),
        anchor,
        {
            "hide_graph": not bool(anchor),
            "reason": "catalog_books_match",
            "score": max(best_score, 0.9),
            "intent_category": IntentCategory.LIBRARY_LOOKUP.value,
        },
    )


def _indexed_papers_reply(
    engine: Any, clean_query: str, best_score: float
) -> tuple[str, str, None, dict] | None:
    """Return matching indexed papers/preprints with verified reader or DOI links."""
    terms = _extract_topic_terms(clean_query)
    if not terms:
        return None

    manifest = _load_library_manifest()
    shelf = list(manifest.get("ebook_shelf") or [])
    matched: list[tuple[int, str, str]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()

    open_only = is_open_access_profile()
    for item in shelf:
        item_id = str(item.get("id") or "")
        is_paper = bool(item.get("isPaper")) or item_id.startswith("papers/")
        if not is_paper or (open_only and is_institutional_card(item)):
            continue
        title = clean_bibliographic_title(item_id, str(item.get("title") or item_id).strip())
        basename = item_id.rsplit("/", 1)[-1].lower()
        blob = f"{title} {item_id} {item.get('author', '')} {item.get('desc', '')}"
        sc = sum(1 for t in terms if t in blob.lower())
        if sc > 0 and item_id not in seen_ids and basename not in seen_names:
            seen_ids.add(item_id)
            seen_names.add(basename)
            raw_link = str(item.get("reader_url") or "")
            if open_only and (not raw_link or is_pearson_url(raw_link)):
                link = f"/read?doc={quote(item_id, safe='')}&page=1"
            else:
                link = raw_link or f"/open/{item_id}?page=1"
            matched.append((sc, title, link))

    # Also check graph nodes whose evidence references indexed papers (e.g. vllm -> Kwon2023_vLLM.pdf).
    graph = getattr(engine, "graph", None)
    if graph is not None:
        for cid, node in getattr(graph, "nodes", {}).items():
            blob = f"{cid} {node.get('label', '')} {node.get('summary', '')}"
            sc = sum(1 for t in terms if t in blob.lower())
            if sc <= 0:
                continue
            for ev in node.get("evidence") or []:
                doc_id = str(ev.get("doc_id") or "")
                basename = doc_id.rsplit("/", 1)[-1].lower()
                if (
                    doc_id.startswith("papers/")
                    and doc_id not in seen_ids
                    and basename not in seen_names
                ):
                    seen_ids.add(doc_id)
                    seen_names.add(basename)
                    label = str(node.get("label") or cid)
                    summary = str(node.get("summary") or "").strip()
                    clean_doc_title = clean_bibliographic_title(doc_id)
                    title = f"{clean_doc_title} ({label}: {summary[:140]})"
                    paper_link = (
                        f"/read?doc={quote(doc_id, safe='')}&page=1"
                        if open_only
                        else f"/open/{doc_id}?page=1"
                    )
                    matched.append((sc + 1, title, paper_link))

    if not matched:
        return None

    matched.sort(key=lambda row: (-row[0], row[1]))
    lines = ["**Indexed research papers & preprints matching your query:**", ""]
    for _, title, link in matched[:6]:
        lines.append(f"- **{title}** — [Open in Reader]({link})")
    lines.append("")
    lines.append(
        "*Source: Indexed Archipelago paper repository (Hugging Face / Graph evidence). Live external literature search is available on `/research`.*"
    )
    return (
        "RESEARCH_TOPIC",
        "\n".join(lines),
        None,
        {
            "hide_graph": True,
            "reason": "indexed_papers_match",
            "score": max(best_score, 0.9),
            "intent_category": IntentCategory.RESEARCH_TOPIC.value,
        },
    )
