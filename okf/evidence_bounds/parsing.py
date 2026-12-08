"""String-aware JSON recovery for model output.

Replaces the fragile ``find('{')`` / ``rfind('}')`` slice that truncated or
corrupted output in the earlier ingestion pipeline. Handles code fences, prose
around the object, braces inside strings, escaped quotes, and multiple objects.

Kept dependency-free and deterministic so it can be used unchanged on CPU in
Colab and in the hosted runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

FENCE_MARKER = "```"
EXPECTED_KEYS = ("concepts", "relationships")


@dataclass(frozen=True)
class ParseOutcome:
    """Parsed payload plus the reason if none could be recovered."""

    payload: dict[str, Any] | None
    error: str | None
    candidate_count: int


def strip_code_fences(text: str) -> str:
    """Remove Markdown fence lines without touching content."""
    if FENCE_MARKER not in text:
        return text
    return "\n".join(
        line for line in text.splitlines() if not line.strip().startswith(FENCE_MARKER)
    ).strip()


def balanced_objects(text: str) -> list[str]:
    """Return every top-level balanced ``{...}`` span, string- and escape-aware."""
    spans: list[str] = []
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start >= 0:
                spans.append(text[start : index + 1])
                start = -1
    return spans


def recover_json_object(raw: str) -> ParseOutcome:
    """Recover the first JSON object carrying an expected top-level key."""
    if not raw or not raw.strip():
        return ParseOutcome(None, "empty_output", 0)
    spans = balanced_objects(strip_code_fences(raw.strip()))
    if not spans:
        return ParseOutcome(None, "no_balanced_object", 0)
    last_error = "no_parsable_object"
    for span in spans:
        try:
            parsed = json.loads(span)
        except json.JSONDecodeError as error:
            last_error = f"json_decode_error: {error}"
            continue
        if isinstance(parsed, dict) and any(key in parsed for key in EXPECTED_KEYS):
            return ParseOutcome(parsed, None, len(spans))
        last_error = "parsed_object_missing_expected_keys"
    return ParseOutcome(None, last_error, len(spans))
