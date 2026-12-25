"""Configuration constants, alias register loader, and path resolver for LibraryGraph."""

from __future__ import annotations

import csv
import logging
import os
from pathlib import Path
import re

from .graph_semantics import (
    ENV_GRAPH_PATH,
    ENV_GRAPH_VERSION,
    GRAPH_V1_FILENAME,
    GRAPH_V1_ID,
    GRAPH_V2_FILENAME,
)

logger = logging.getLogger(__name__)

PASSAGE_CHAR_LIMIT = 700
PHRASE_FORCE_SCORE = 0.93
MIN_PHRASE_LABEL_LEN = 4
SOURCE_OVERLAP_WEIGHT = 10
SOURCE_LATER_PAGE_BONUS = 2
CHILD_PREREQ_SPECIFICITY_BONUS = 0.22
NOISE_UNIGRAM_PENALTY = 0.35
MIN_CONFIDENT_COSINE = 0.75
BROAD_UMBRELLA_PENALTY = 0.28
MIN_REGISTER_ALIAS_LEN = 2

EXTRA_ALIASES: dict[str, str] = {
    "priority queue": "priority_queue_mechanics",
    "priority queues": "priority_queue_mechanics",
    "paging": "paging",
    "virtual page": "paging",
    "virtual page number": "paging",
    "page frame": "paging",
    "page frames": "paging",
    "physical frame": "paging",
    "optimal substructure": "dynamic_programming",
    "overlapping subproblems": "dynamic_programming",
    "database": "relational_database",
    "databases": "relational_database",
    "dbms": "relational_database",
    "database system": "relational_database",
    "database systems": "relational_database",
    "database management system": "relational_database",
    "operating system": "operating_system",
    "operating systems": "operating_system",
    "os": "operating_system",
}

_INTERDISCIPLINARY_EDGE_BRIDGES: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"paging", "paged_attention"}),
        frozenset({"virtual_memory", "paged_attention"}),
        frozenset({"priority_queue_mechanics", "heuristic_search"}),
    }
)

_NOISE_UNIGRAM_CIDS: frozenset[str] = frozenset({"fast", "memory_efficient"})

_BROAD_UMBRELLA_CONCEPTS: frozenset[str] = frozenset(
    {
        "linear_algebra",
        "probability",
        "probability_distribution",
        "attention_mechanism",
        "syntax_analysis",
        "diffusion_model",
        "diffusion_process",
        "neural_network",
        "machine_learning",
        "deep_learning",
        "software_engineering",
        "cpu_architecture",
        "virtual_memory",
        "finite_automata",
        "formal_languages",
    }
)

_V1_ROLLBACK_VERSIONS: frozenset[str] = frozenset({GRAPH_V1_ID, "v1", "okf610", "v1_okf610"})
_ALIAS_REGISTER_REL = Path("docs") / "reports" / "d14" / "D14_CONCEPT_ALIAS_REGISTER.csv"
_D14_ALIAS_CACHE: dict[str, str] | None = None


def _norm_alias_phrase(text: str) -> str:
    lowered = (text or "").lower().replace("b+", "b plus")
    return re.sub(r"[^a-z0-9]+", " ", lowered).strip()


def load_d14_alias_register() -> dict[str, str]:
    """Load canonical D14 concept aliases from ``D14_CONCEPT_ALIAS_REGISTER.csv``."""
    global _D14_ALIAS_CACHE
    if _D14_ALIAS_CACHE is not None:
        return dict(_D14_ALIAS_CACHE)
    repo_root = Path(__file__).resolve().parents[2]
    csv_path = repo_root / _ALIAS_REGISTER_REL
    if not csv_path.is_file():
        csv_path = (
            Path(__file__).resolve().parents[1]
            / "fixtures"
            / "d14"
            / "D14_CONCEPT_ALIAS_REGISTER.csv"
        )
    mapping: dict[str, str] = {}
    if csv_path.is_file():
        try:
            with csv_path.open("r", encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    cid = str(row.get("canonical_id") or "").strip()
                    alias = _norm_alias_phrase(str(row.get("alias") or ""))
                    if cid and len(alias) >= MIN_REGISTER_ALIAS_LEN and alias not in mapping:
                        mapping[alias] = cid
        except (OSError, csv.Error):
            mapping = {}
    _D14_ALIAS_CACHE = mapping
    return dict(mapping)


def resolve_runtime_graph_path(default_dir: Path | None = None) -> Path:
    """Resolve the default runtime graph path (v2_d14 when available, v1 on rollback)."""
    env_path = os.environ.get(ENV_GRAPH_PATH, "").strip()
    if env_path:
        return Path(env_path)
    fixtures_dir = default_dir or (Path(__file__).resolve().parents[1] / "fixtures")
    v1_path = fixtures_dir / GRAPH_V1_FILENAME
    v2_path = fixtures_dir / GRAPH_V2_FILENAME
    if os.environ.get("ARCHIPELAGO_CORPUS_VERSION", "").startswith("corpus_v4_3_"):
        return fixtures_dir / "okf_graph_metadata_v4_3.json"
    env_version = os.environ.get(ENV_GRAPH_VERSION, "").strip().lower()
    if env_version in _V1_ROLLBACK_VERSIONS:
        return v1_path
    try:
        from hostapp.corpus_bootstrap import provision_blue_bundle, runtime_graph_path

        cached = runtime_graph_path()
        if cached is None and os.environ.get("HF_TOKEN", "").strip():
            provision_blue_bundle()
            cached = runtime_graph_path()
        if cached is not None:
            return cached
    except (ImportError, OSError, ValueError) as exc:
        logger.debug("Skipping blue_serving graph lookup: %s", exc)
    if v2_path.is_file():
        return v2_path
    return v1_path
