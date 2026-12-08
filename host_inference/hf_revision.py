"""Resolve immutable Hugging Face dataset revisions for the research release."""

from __future__ import annotations

import os

GRAPH_REPO = "Prataykarali/graphier"
LIBRARY_REPO = "Prataykarali/Library_books"
GRAPH_REVISION = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"
LIBRARY_REVISION = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"


def dataset_revision(repo: str) -> str:
    """Return the reviewed commit and reject alternate hosted repositories."""
    if repo == GRAPH_REPO:
        return GRAPH_REVISION
    if repo == LIBRARY_REPO:
        return LIBRARY_REVISION
    if os.getenv("VERCEL"):
        raise ValueError("unapproved_hf_dataset_repo")
    return "main"
