"""Read-only inspection of the pinned SIGIR 2027 release payload.

Three concerns, kept apart on purpose:

``hf_payload``
    talk to Hugging Face, list the payload, hand back bytes (cached).
``checksums``
    rebuild the release SHA-256 manifest from those bytes and diff it against
    the manifest the release actually ships.
``provenance``
    count the release along the qualification funnel
    (declared -> ingested -> rights-qualified -> development-staged ->
    evidence-qualified -> serving-eligible) so no report can quote one tier
    while implying another.

Nothing in this package writes to the Hub, promotes a passage, or relaxes a
threshold. A tier that cannot be measured is reported as ``UNKNOWN``.
"""

from __future__ import annotations

__all__ = ["checksums", "hf_payload", "provenance"]
