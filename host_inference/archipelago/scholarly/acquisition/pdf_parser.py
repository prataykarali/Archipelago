"""Scientific PDF Structure Parser.

Extracts text, page numbers, bounding boxes, and section headings from scientific PDFs using PyMuPDF,
with graceful SOURCE_UNAVAILABLE handling when PyMuPDF is not installed.
"""

from __future__ import annotations

import logging
from pathlib import Path
import re
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

logger = logging.getLogger("archipelago.scholarly.parser")

MAX_HEADING_CHARS = 60
ROUND_BBOX_DIGITS = 2
MIN_BLOCK_TUPLE_LEN = 5

SECTION_PATTERNS = [
    (r"(?i)^(?:1\.?\s*)?abstract\b", "abstract"),
    (r"(?i)^(?:1\.?\s*)?introduction\b", "introduction"),
    (r"(?i)^(?:2\.?\s*)?related\s+work\b", "related_work"),
    (r"(?i)^(?:[2-4]\.?\s*)?(?:methodology|methods?|model|approach|architecture)\b", "methods"),
    (
        r"(?i)^(?:[3-5]\.?\s*)?(?:empirical\s+)?(?:experiments|experimental\s+setup|evaluation)\b",
        "experiments",
    ),
    (
        r"(?i)^(?:(?:dataset|data)\s+(?:preparation|collection)|\w+\s+experiments)\b",
        "experiments",
    ),
    (r"(?i)^(?:[4-6]\.?\s*)?(?:results|analysis|discussion)\b", "results"),
    (r"(?i)^(?:[5-7]\.?\s*)?(?:ablation\s+study|ablations)\b", "ablation"),
    (r"(?i)^(?:[6-8]\.?\s*)?(?:limitations|failure\s+modes)\b", "limitations"),
    (r"(?i)^(?:[6-9]\.?\s*)?(?:future\s+work|future\s+directions)\b", "future_work"),
    (r"(?i)^(?:[7-9]\.?\s*)?(?:conclusion|concluding\s+remarks)\b", "conclusion"),
    (
        r"(?i)^(?:reproducibility(?:\s+statement)?|code\s+and\s+data\s+availability|"
        r"data\s+availability|code\s+availability|artifact\s+appendix)\b",
        "reproducibility",
    ),
    (r"(?i)^(?:acknowledg(?:e)?ments?|funding|grants?|financial\s+support)\b", "funding"),
    (
        r"(?i)^(?:ethics(?:\s+statement)?|competing\s+interests|conflict\s+of\s+interest|"
        r"broader\s+impact)\b",
        "ethics",
    ),
]


def parser_available() -> bool:
    """Return True when PyMuPDF (fitz) is available in the runtime."""
    return fitz is not None


class PDFParser:
    """Parses scientific PDFs into structured sections and page spans."""

    def _parse_open_doc(self, doc: Any, artifact_sha256: str) -> dict[str, Any]:
        num_pages = len(doc)
        pages_data: list[dict[str, Any]] = []
        sections: dict[str, list[dict[str, Any]]] = {}
        current_section = "preamble"

        for page_idx in range(num_pages):
            page = doc[page_idx]
            page_num = page_idx + 1
            blocks = page.get_text("blocks")

            for block in blocks:
                if len(block) < MIN_BLOCK_TUPLE_LEN:
                    continue
                x0, y0, x1, y1, text = block[0], block[1], block[2], block[3], block[4].strip()
                if not text:
                    continue
                matched_sec = self._detect_section(text)
                if matched_sec:
                    current_section = matched_sec
                span_record = {
                    "page": page_num,
                    "section": current_section,
                    "bbox": [
                        round(x0, ROUND_BBOX_DIGITS),
                        round(y0, ROUND_BBOX_DIGITS),
                        round(x1, ROUND_BBOX_DIGITS),
                        round(y1, ROUND_BBOX_DIGITS),
                    ],
                    "text": text,
                    "char_start": 0,
                    "char_end": len(text),
                }
                sections.setdefault(current_section, []).append(span_record)

            pages_data.append({"page": page_num, "text": page.get_text()})

        doc.close()
        return {
            "num_pages": num_pages,
            "artifact_sha256": artifact_sha256,
            "pages": pages_data,
            "sections": sections,
        }

    def parse_pdf(self, pdf_path: str | Path, artifact_sha256: str) -> dict[str, Any]:
        """Parse PDF file into sections, page texts, and provenance spans."""
        if fitz is None:
            raise RuntimeError("PyMuPDF (fitz) is not installed.")
        doc = fitz.open(str(pdf_path))
        return self._parse_open_doc(doc, artifact_sha256)

    def parse_pdf_bytes(self, pdf_bytes: bytes, artifact_sha256: str) -> dict[str, Any]:
        """Parse in-memory PDF bytes without writing to disk."""
        if fitz is None:
            raise RuntimeError("PyMuPDF (fitz) is not installed.")
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        return self._parse_open_doc(doc, artifact_sha256)

    def safe_parse_pdf_bytes(
        self, pdf_bytes: bytes, artifact_sha256: str
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Parse in-memory PDF bytes, returning (None, FieldStatus) on unavailable parser/error."""
        if fitz is None:
            return None, FieldStatus.SOURCE_UNAVAILABLE.value
        try:
            return self.parse_pdf_bytes(pdf_bytes, artifact_sha256), None
        except Exception as exc:
            logger.warning("In-memory PDF parse failed: %s", type(exc).__name__)
            return None, FieldStatus.FETCH_FAILED.value

    def _detect_section(self, text: str) -> str | None:
        """Check if text is a section header."""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            return None
        first_line = (
            " ".join(lines[:2]) if lines[0].rstrip(".").isdigit() and len(lines) > 1 else lines[0]
        )
        if len(first_line) > MAX_HEADING_CHARS:
            return None
        first_line = re.sub(r"^(?:[IVX]+)[.)]\s+", "", first_line, flags=re.I)
        for pattern, sec_name in SECTION_PATTERNS:
            if re.match(pattern, first_line):
                return sec_name
        return None
