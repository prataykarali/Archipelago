"""Resolve immutable Hugging Face dataset revisions for the research release."""

from __future__ import annotations

import os

DOCS_REPO = "Prataykarali/Archipelago_docs"
LIBRARY_REPO = "Prataykarali/Library_books"
LIBRARY_REVISION = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"


def dataset_revision(repo: str) -> str:
    """Return the reviewed commit and reject alternate hosted repositories."""
    if repo == DOCS_REPO:
        return "main"
    if repo == LIBRARY_REPO:
        return LIBRARY_REVISION
    if os.getenv("VERCEL"):
        raise ValueError("unapproved_hf_dataset_repo")
    return "main"
