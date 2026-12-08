"""Deterministic Unicode-to-token span alignment and offset auditor (ACADEMIC-02D).

Addresses the 20 fast-vs-slow tokenizer offset mismatch windows and 2 whitespace
alignment windows observed in ACADEMIC-02C/02D without mutating raw passage
character lengths or silently shifting offsets.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

REPLACEMENT_CHAR = "\ufffd"
ASCII_CONTROL_UPPER = 0x20
ASCII_DEL = 0x7F
ALLOWED_CONTROL_CHARS: frozenset[str] = frozenset({"\t", "\n", "\r"})

MISMATCH_NONE = "ALIGNED"
MISMATCH_WHITESPACE_ONLY = "WHITESPACE_BOUNDARY_DRIFT"
MISMATCH_OFFSET_DRIFT = "TOKEN_OFFSET_MISMATCH"
MISMATCH_LENGTH = "TOKEN_COUNT_MISMATCH"
MISMATCH_OUT_OF_BOUNDS = "OFFSET_OUT_OF_BOUNDS"


@dataclass(frozen=True)
class CharSpanCheck:
    """Validation result for a 0-based [start_char, end_char) character span."""

    valid: bool
    reason: str
    sliced_text: str
    start_char: int
    end_char: int


@dataclass(frozen=True)
class OffsetMismatch:
    """One detected discrepancy between fast and slow tokenizer offset pairs."""

    token_index: int
    fast_span: tuple[int, int]
    slow_span: tuple[int, int]
    kind: str


@dataclass(frozen=True)
class TokenizerAlignmentReport:
    """Summary of comparing fast vs slow tokenizer character offsets on one window."""

    aligned: bool
    canonical_safe: bool
    mismatch_kind: str
    total_tokens_compared: int
    whitespace_only_drifts: int
    substantive_mismatches: int
    mismatches: tuple[OffsetMismatch, ...]
    canonical_spans: tuple[tuple[int, int], ...]


def sanitize_pdf_control_chars(text: str) -> str:
    """Replace disallowed PDF control glyphs 1:1 with U+FFFD, preserving offsets."""
    chars: list[str] = []
    for ch in text:
        code = ord(ch)
        if (code < ASCII_CONTROL_UPPER and ch not in ALLOWED_CONTROL_CHARS) or code == ASCII_DEL:
            chars.append(REPLACEMENT_CHAR)
        else:
            chars.append(ch)
    return "".join(chars)


def validate_char_span(
    text: str,
    start_char: int,
    end_char: int,
    *,
    expected_surface: str | None = None,
) -> CharSpanCheck:
    """Verify that [start_char, end_char) is strictly in bounds and matches expected text."""
    text_len = len(text)
    if start_char < 0 or end_char <= start_char or end_char > text_len:
        return CharSpanCheck(
            valid=False,
            reason=MISMATCH_OUT_OF_BOUNDS,
            sliced_text="",
            start_char=start_char,
            end_char=end_char,
        )
    sliced = text[start_char:end_char]
    if not sliced.strip():
        return CharSpanCheck(
            valid=False,
            reason=MISMATCH_WHITESPACE_ONLY,
            sliced_text=sliced,
            start_char=start_char,
            end_char=end_char,
        )
    if expected_surface is not None and sliced != expected_surface:
        if sliced.strip() == expected_surface.strip():
            return CharSpanCheck(
                valid=False,
                reason=MISMATCH_WHITESPACE_ONLY,
                sliced_text=sliced,
                start_char=start_char,
                end_char=end_char,
            )
        return CharSpanCheck(
            valid=False,
            reason=MISMATCH_OFFSET_DRIFT,
            sliced_text=sliced,
            start_char=start_char,
            end_char=end_char,
        )
    return CharSpanCheck(
        valid=True,
        reason=MISMATCH_NONE,
        sliced_text=sliced,
        start_char=start_char,
        end_char=end_char,
    )


def trim_span_whitespace(text: str, start_char: int, end_char: int) -> tuple[int, int]:
    """Tighten leading/trailing whitespace on a valid span without altering content."""
    text_len = len(text)
    start = max(0, min(start_char, text_len))
    end = max(start, min(end_char, text_len))
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (start, end)


def audit_fast_slow_offsets(
    text: str,
    fast_offsets: Sequence[tuple[int, int]],
    slow_offsets: Sequence[tuple[int, int]],
) -> TokenizerAlignmentReport:
    """Audit fast-vs-slow tokenizer offset parity and produce canonical trimmed spans.

    Whitespace-only boundary differences (where trimmed non-whitespace content
    matches identically) are classified as ``WHITESPACE_BOUNDARY_DRIFT`` and
    resolved deterministically to the trimmed span; any content mismatch or
    token-count divergence fails ``canonical_safe=False``.
    """
    text_len = len(text)
    if len(fast_offsets) != len(slow_offsets):
        return TokenizerAlignmentReport(
            aligned=False,
            canonical_safe=False,
            mismatch_kind=MISMATCH_LENGTH,
            total_tokens_compared=min(len(fast_offsets), len(slow_offsets)),
            whitespace_only_drifts=0,
            substantive_mismatches=abs(len(fast_offsets) - len(slow_offsets)),
            mismatches=(),
            canonical_spans=(),
        )

    mismatches: list[OffsetMismatch] = []
    canonical: list[tuple[int, int]] = []
    ws_drifts = 0
    substantive = 0

    for idx, (f_span, s_span) in enumerate(zip(fast_offsets, slow_offsets, strict=True)):
        f_start, f_end = f_span
        s_start, s_end = s_span
        if (
            f_start < 0
            or s_start < 0
            or f_end < f_start
            or s_end < s_start
            or f_end > text_len
            or s_end > text_len
        ):
            substantive += 1
            mismatches.append(OffsetMismatch(idx, f_span, s_span, MISMATCH_OUT_OF_BOUNDS))
            continue

        if f_span == s_span:
            canonical.append(f_span)
            continue

        f_trim = trim_span_whitespace(text, f_start, f_end)
        s_trim = trim_span_whitespace(text, s_start, s_end)
        if (
            f_trim[0] < f_trim[1]
            and f_trim == s_trim
            and text[f_trim[0] : f_trim[1]] == text[s_trim[0] : s_trim[1]]
        ):
            ws_drifts += 1
            mismatches.append(OffsetMismatch(idx, f_span, s_span, MISMATCH_WHITESPACE_ONLY))
            canonical.append(f_trim)
        else:
            substantive += 1
            mismatches.append(OffsetMismatch(idx, f_span, s_span, MISMATCH_OFFSET_DRIFT))

    if substantive > 0:
        kind = MISMATCH_OFFSET_DRIFT
        if any(m.kind == MISMATCH_OUT_OF_BOUNDS for m in mismatches):
            kind = MISMATCH_OUT_OF_BOUNDS
        return TokenizerAlignmentReport(
            aligned=False,
            canonical_safe=False,
            mismatch_kind=kind,
            total_tokens_compared=len(fast_offsets),
            whitespace_only_drifts=ws_drifts,
            substantive_mismatches=substantive,
            mismatches=tuple(mismatches),
            canonical_spans=(),
        )

    if ws_drifts > 0:
        return TokenizerAlignmentReport(
            aligned=False,
            canonical_safe=True,
            mismatch_kind=MISMATCH_WHITESPACE_ONLY,
            total_tokens_compared=len(fast_offsets),
            whitespace_only_drifts=ws_drifts,
            substantive_mismatches=0,
            mismatches=tuple(mismatches),
            canonical_spans=tuple(canonical),
        )

    return TokenizerAlignmentReport(
        aligned=True,
        canonical_safe=True,
        mismatch_kind=MISMATCH_NONE,
        total_tokens_compared=len(fast_offsets),
        whitespace_only_drifts=0,
        substantive_mismatches=0,
        mismatches=(),
        canonical_spans=tuple(canonical),
    )
