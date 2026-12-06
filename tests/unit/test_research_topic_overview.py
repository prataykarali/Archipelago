"""Topic dossier includes every active saved paper and reported values."""

from __future__ import annotations

from pathlib import Path
import sys

HOST = Path(__file__).resolve().parents[2] / "host_inference"
if str(HOST) not in sys.path:
    sys.path.insert(0, str(HOST))

from hostapp.research_topic_overview import build_topic_overview  # noqa: E402


def _paper(key: str, *, pipeline: str = "local_indra_v3", active: bool = True) -> dict:
    return {
        "kind": "paper",
        "record_key": key * 64,
        "title": f"Paper {key}",
        "topic": "Pedestrian Detection",
        "source_name": "OpenAlex",
        "source_url": "https://openalex.org/W123",
        "content": "We propose a method for pedestrian detection.",
        "published_at": "2024-01-01",
        "metadata": {
            "ingestion_pipeline": pipeline,
            "active": active,
            "access_state": "METADATA_ONLY",
            "citation_count": 0,
            "authors": [{"name": "A. Researcher"}],
        },
    }


def test_topic_overview_includes_hosted_papers_and_excludes_retired() -> None:
    overview = build_topic_overview(
        "Pedestrian Detection",
        [_paper("a"), _paper("b", pipeline="legacy"), _paper("c", active=False)],
    )
    # The pipeline tag records provenance. Hosted intake papers stay visible;
    # only an explicitly retired record is hidden.
    assert overview["paper_count"] == 2
    assert [paper["key"] for paper in overview["papers"]] == ["a" * 64, "b" * 64]
    assert overview["papers"][0]["citation_count"] == 0
    assert overview["section_coverage"]["identity"] == 2
    assert overview["access_states"] == {"METADATA_ONLY": 2}
    assert overview["publication_years"] == {"2024": 2}
    assert overview["pipelines"] == {"local_indra_v3": 1, "legacy": 1}
    # This fixture's abstract carries no method, dataset or result cue, so the
    # record is reported as metadata only rather than invented as extracted.
    assert overview["extraction_states"] == {"METADATA_ONLY": 2}


def test_topic_quote_count_excludes_unmatched_claims() -> None:
    row = _paper("d")
    row["metadata"]["verified_extractions"] = [
        {
            "group": "experiments",
            "field": "datasets",
            "value": "Imaginary Dataset",
            "evidence_text": "We used Imaginary Dataset.",
            "verification_status": "abstract_quote_matched",
        }
    ]
    overview = build_topic_overview("Pedestrian Detection", [row])
    assert overview["papers"][0]["quoted_facts"] == 0
