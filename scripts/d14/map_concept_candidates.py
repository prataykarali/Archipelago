"""Find lexical candidate passages for frozen graph concepts without asserting support."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
GRAPH = ROOT / "host_inference/fixtures/okf_graph_v2_d14.json"
MAX_CANDIDATES = 5
MIN_TERM_LENGTH = 4


def pattern(term: str) -> re.Pattern[str] | None:
    """Build a boundary-safe phrase pattern for a canonical name or alias."""
    words = re.findall(r"[\w+#-]+", term.casefold())
    if not words or len("".join(words)) < MIN_TERM_LENGTH:
        return None
    return re.compile(r"(?<!\w)" + r"[\s-]+".join(map(re.escape, words)) + r"(?!\w)", re.I)


def main() -> None:
    """Write a version-bound, text-free candidate map for one corpus draft."""
    corpus_dir = Path(sys.argv[1]).resolve()
    graph = json.loads(GRAPH.read_text())
    passages = [json.loads(line) for line in (corpus_dir / "passages.jsonl").open()]
    token_index: dict[str, set[int]] = defaultdict(set)
    explicit_index: dict[str, set[int]] = defaultdict(set)
    for index, passage in enumerate(passages):
        searchable = passage["text"] + " " + (passage.get("section_title") or "")
        for token in set(re.findall(r"[\w+#-]+", searchable.casefold())):
            token_index[token].add(index)
        for concept_id in passage.get("concept_ids") or []:
            explicit_index[concept_id].add(index)
    rows = []
    totals: dict[str, int] = defaultdict(int)
    for node in graph["nodes"]:
        concept_id = node["id"]
        terms = [node["label"], *(node.get("aliases") or [])]
        patterns = [(term, match) for term in terms if (match := pattern(term))]
        candidates = []
        possible_indexes = set(explicit_index[concept_id])
        for term, _ in patterns:
            tokens = re.findall(r"[\w+#-]+", term.casefold())
            if tokens:
                rarest = min(tokens, key=lambda token: len(token_index[token]))
                possible_indexes.update(token_index[rarest])
        for index in sorted(possible_indexes):
            passage = passages[index]
            explicit = concept_id in (passage.get("concept_ids") or [])
            text = passage["text"]
            section = passage.get("section_title") or ""
            matched_text = next((term for term, match in patterns if match.search(text)), None)
            matched_section = next(
                (term for term, match in patterns if match.search(section)), None
            )
            if not (explicit or matched_text or matched_section):
                continue
            signal = (
                "EXPLICIT_ID_CANDIDATE"
                if explicit
                else "EXACT_NAME_OR_ALIAS_IN_PROSE"
                if matched_text
                else "EXACT_NAME_OR_ALIAS_IN_SECTION"
            )
            candidates.append(
                {
                    "passage_id": passage["passage_id"],
                    "doc_id": passage["doc_id"],
                    "signal": signal,
                    "matched_term": matched_text or matched_section,
                    "section_title": section,
                    "passage_text_sha256": passage["text_sha256"],
                }
            )
        rank = {
            "EXPLICIT_ID_CANDIDATE": 0,
            "EXACT_NAME_OR_ALIAS_IN_PROSE": 1,
            "EXACT_NAME_OR_ALIAS_IN_SECTION": 2,
        }
        candidates.sort(key=lambda row: (rank[row["signal"]], row["doc_id"], row["passage_id"]))
        if any(item["signal"] == "EXPLICIT_ID_CANDIDATE" for item in candidates):
            category = "EXPLICIT_ID_CANDIDATE"
        elif any(item["signal"] == "EXACT_NAME_OR_ALIAS_IN_PROSE" for item in candidates):
            category = "RETRIEVABLE_LEXICAL_CANDIDATE"
        elif candidates:
            category = "WEAK_SECTION_ONLY_CANDIDATE"
        else:
            category = "NO_LEXICAL_CANDIDATE"
        totals[category] += 1
        rows.append(
            {
                "concept_id": concept_id,
                "label": node["label"],
                "graph_domain": node.get("domain"),
                "category": category,
                "candidate_count": len(candidates),
                "top_candidates": candidates[:MAX_CANDIDATES],
                "human_support_judgment": "",
            }
        )
    output = {
        "status": "AUTOMATED_CANDIDATES_NOT_SEMANTIC_SUPPORT",
        "graph_sha256": hashlib.sha256(GRAPH.read_bytes()).hexdigest(),
        "corpus_sha256": hashlib.sha256((corpus_dir / "passages.jsonl").read_bytes()).hexdigest(),
        "counts": dict(sorted(totals.items())),
        "concepts": rows,
        "limitations": [
            "Exact phrase and explicit ID matches are candidates, not evidence judgments.",
            "No embedding or paraphrase search is included in this deterministic map.",
            "Graph domain labels and graph edges remain unverified.",
        ],
    }
    (corpus_dir / "concept_candidate_map_NEW_V1.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({"corpus": corpus_dir.name, "counts": output["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
