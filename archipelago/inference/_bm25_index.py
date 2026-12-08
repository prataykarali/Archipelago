"""Lexical BM25 index and structural passage quality scoring helpers."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
import math
import re
from typing import Any

DEFAULT_BM25_K1 = 1.5
DEFAULT_BM25_B = 0.75
DEFAULT_TOP_K = 10
BM25_IDF_SMOOTHING = 0.5
MIN_TOKEN_LEN = 2
MIN_BM25_SCORE = 0.0
PHRASE_MATCH_BOOST = 0.25
EXPLANATORY_CHUNK_BOOST = 0.12
INTRO_FLUFF_PENALTY = 0.35
NON_BODY_PENALTY = 0.50
MIN_QUALITY_MULTIPLIER = 0.1

_TOKEN_RE = re.compile(r"b\+|[a-z0-9][a-z0-9_+#-]*")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "done",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "here",
        "him",
        "his",
        "how",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "may",
        "me",
        "might",
        "more",
        "most",
        "my",
        "no",
        "not",
        "of",
        "on",
        "one",
        "only",
        "or",
        "other",
        "our",
        "out",
        "over",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "up",
        "us",
        "use",
        "used",
        "using",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)
_INTRO_SECTION_RE = re.compile(
    r"\b(?:table\s+of\s+contents|contents|references|bibliography|index|preface|"
    r"acknowledg(?:e)?ments|about\s+the\s+authors|dialogue\s+on\s+the\s+book|"
    r"front\s*matter|copyright)\b",
    re.I,
)
_EXPLANATORY_CUE_RE = re.compile(
    r"(?:\b(?:defined\s+as|theorem|lemma|derivation|likelihood|posterior|prior|"
    r"covariance|eigenvector|eigenvalue|variance|page\s+table|virtual\s+page\s+number|"
    r"physical\s+frame|offset|formula|equation|algorithm|complexity|invariant)\b|"
    r"[=∑∏∫≈≤≥±√]|p\s*\([a-z0-9|,\s]+\))",
    re.I,
)


def tokenize_retrieval(text: str) -> list[str]:
    """Tokenize text preserving short technical terms (e.g. B+, 3NF, PCA, MLE, TLB)."""
    raw = (text or "").lower().replace("b+", "b_plus")
    out: list[str] = []
    for tok in _TOKEN_RE.findall(raw):
        cleaned = tok.strip("_-")
        if len(cleaned) < MIN_TOKEN_LEN or cleaned in _STOPWORDS:
            continue
        out.append(cleaned)
    return out


def query_bigrams(text: str) -> list[str]:
    """Extract normalized adjacent bigrams from query tokens."""
    toks = tokenize_retrieval(text)
    if len(toks) < 2:
        return []
    return [f"{toks[idx]} {toks[idx + 1]}" for idx in range(len(toks) - 1)]


class BM25PassageIndex:
    """Pure-Python Robertson/Sparck Jones BM25Okapi index over passage dicts."""

    def __init__(
        self,
        passages: Sequence[dict[str, Any]],
        *,
        k1: float = DEFAULT_BM25_K1,
        b: float = DEFAULT_BM25_B,
    ) -> None:
        self.passages = list(passages)
        self.k1 = k1
        self.b = b
        self.num_docs = len(self.passages)
        self._postings: dict[str, list[tuple[int, int]]] = {}
        self._doc_lens: list[int] = []
        self._idf: dict[str, float] = {}

        total_len = 0
        for idx, entry in enumerate(self.passages):
            text = str(entry.get("text") or entry.get("text_passage") or "")
            toks = tokenize_retrieval(text)
            doc_len = len(toks)
            self._doc_lens.append(doc_len)
            total_len += doc_len
            counts = Counter(toks)
            for term, tf in counts.items():
                self._postings.setdefault(term, []).append((idx, tf))

        self.avgdl = (total_len / self.num_docs) if self.num_docs > 0 else 1.0
        for term, plist in self._postings.items():
            df = len(plist)
            self._idf[term] = math.log(
                1.0 + (self.num_docs - df + BM25_IDF_SMOOTHING) / (df + BM25_IDF_SMOOTHING)
            )

    @property
    def idf_weights(self) -> dict[str, float]:
        """Return shallow copy of corpus BM25 inverse-document-frequency weights."""
        return dict(self._idf)

    @property
    def unseen_term_idf(self) -> float:
        """Return IDF weight for out-of-vocabulary query tokens (df = 0)."""
        if self.num_docs <= 0:
            return 1.0
        return math.log(1.0 + (self.num_docs + BM25_IDF_SMOOTHING) / BM25_IDF_SMOOTHING)

    def score_candidates(
        self,
        query: str,
        *,
        allowed_indices: set[int] | None = None,
        top_k: int = DEFAULT_TOP_K,
    ) -> list[tuple[int, float]]:
        """Return ``(doc_idx, bm25_score)`` pairs sorted descending."""
        q_toks = tokenize_retrieval(query)
        if not q_toks or self.num_docs == 0:
            return []
        scores: dict[int, float] = {}
        for term in set(q_toks):
            plist = self._postings.get(term)
            if not plist:
                continue
            idf = self._idf[term]
            for doc_idx, tf in plist:
                if allowed_indices is not None and doc_idx not in allowed_indices:
                    continue
                dl = self._doc_lens[doc_idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl))
                scores[doc_idx] = scores.get(doc_idx, 0.0) + idf * (tf * (self.k1 + 1.0)) / denom
        ranked = [(idx, sc) for idx, sc in scores.items() if sc > MIN_BM25_SCORE]
        ranked.sort(key=lambda item: (-item[1], item[0]))
        return ranked[:top_k] if top_k > 0 else ranked


def _structural_quality_multiplier(entry: dict[str, Any], bigrams: list[str]) -> float:
    """Compute query-specific explanatory vs. intro/TOC/reference reranking multiplier."""
    text = str(entry.get("text") or entry.get("text_passage") or "")
    text_lower = text.lower()
    section = str(entry.get("section_title") or "")
    structural = str(entry.get("structural_class") or "BODY").upper()
    doc_lower = str(entry.get("doc_id") or "").lower()

    mult = 1.0
    if structural != "BODY":
        mult -= NON_BODY_PENALTY
    if _INTRO_SECTION_RE.search(section) or "00_dialogue" in doc_lower:
        mult -= INTRO_FLUFF_PENALTY
    if bigrams and any(bg in text_lower for bg in bigrams):
        mult += PHRASE_MATCH_BOOST
    if _EXPLANATORY_CUE_RE.search(text):
        mult += EXPLANATORY_CHUNK_BOOST
    return max(MIN_QUALITY_MULTIPLIER, mult)
