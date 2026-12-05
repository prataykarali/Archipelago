"""Pure-Python deterministic %PDF-1.4 generator for full-text E2E fixtures."""

from __future__ import annotations

import hashlib

PAGE_WIDTH_PT = 612
PAGE_HEIGHT_PT = 792
TOP_Y_PT = 750
LEFT_X_PT = 72
HEADING_FONT_SIZE = 12
BODY_FONT_SIZE = 10
VERTICAL_BLOCK_GAP_PT = 36
CATALOG_OBJ_ID = 1
PAGES_OBJ_ID = 2
FONT_OBJ_ID = 3
FIRST_DYNAMIC_OBJ_ID = 4

PDF_SECTION_BLOCKS: tuple[tuple[int, str, str], ...] = (
    (
        1,
        "1. Abstract",
        "We evaluate Sparse Attention Graph Networks on SciBench-2025 with deterministic evaluation.",
    ),
    (
        1,
        "2. Methodology",
        "Our model uses a 6-layer sparse graph transformer with AdamW optimizer and seed 42.",
    ),
    (
        1,
        "3. Experiments",
        "Experiments run on SciBench-2025 comparing against BM25 and DenseRetriever baselines.",
    ),
    (
        2,
        "4. Results",
        "Reported F1 reaches 84.6 percent over BM25 baseline with p less than 0.01 across three seeds.",
    ),
    (
        2,
        "6. Limitations",
        "Limitations include English-only coverage and higher memory footprint beyond 8192 tokens.",
    ),
)

VERIFIABLE_EVIDENCE_QUOTES: dict[str, str] = {
    "abstract": "Sparse Attention Graph Networks on SciBench-2025",
    "methods": "6-layer sparse graph transformer with AdamW optimizer and seed 42",
    "experiments": "SciBench-2025 comparing against BM25 and DenseRetriever baselines",
    "results": "Reported F1 reaches 84.6 percent over BM25 baseline",
    "limitations": "English-only coverage and higher memory footprint beyond 8192 tokens",
}


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_page_stream(entries: list[tuple[str, str]]) -> bytes:
    """Render each heading and body in distinct BT..ET blocks >=36pt apart."""
    commands: list[str] = []
    y_cursor = TOP_Y_PT
    for heading, body in entries:
        commands.append(
            f"BT /F1 {HEADING_FONT_SIZE} Tf {LEFT_X_PT} {y_cursor} Td "
            f"({_escape_pdf_text(heading)}) Tj ET"
        )
        y_cursor -= VERTICAL_BLOCK_GAP_PT
        commands.append(
            f"BT /F1 {BODY_FONT_SIZE} Tf {LEFT_X_PT} {y_cursor} Td ({_escape_pdf_text(body)}) Tj ET"
        )
        y_cursor -= VERTICAL_BLOCK_GAP_PT
    return ("\n".join(commands) + "\n").encode("latin-1")


def build_deterministic_pdf_bytes() -> bytes:
    """Build a valid multi-page %PDF-1.4 document with parseable section blocks."""
    pages_grouped: dict[int, list[tuple[str, str]]] = {}
    for page_num, heading, body in PDF_SECTION_BLOCKS:
        pages_grouped.setdefault(page_num, []).append((heading, body))

    page_numbers = sorted(pages_grouped)
    objects: dict[int, bytes] = {}
    page_ids: list[int] = []
    next_id = FIRST_DYNAMIC_OBJ_ID

    for page_num in page_numbers:
        page_id = next_id
        stream_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)
        stream_bytes = _build_page_stream(pages_grouped[page_num])
        objects[page_id] = (
            f"<< /Type /Page /Parent {PAGES_OBJ_ID} 0 R "
            f"/MediaBox [0 0 {PAGE_WIDTH_PT} {PAGE_HEIGHT_PT}] "
            f"/Resources << /Font << /F1 {FONT_OBJ_ID} 0 R >> >> "
            f"/Contents {stream_id} 0 R >>"
        ).encode("ascii")
        objects[stream_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"endstream"
        )

    kids_ref = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[CATALOG_OBJ_ID] = f"<< /Type /Catalog /Pages {PAGES_OBJ_ID} 0 R >>".encode("ascii")
    objects[PAGES_OBJ_ID] = f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(page_ids)} >>".encode(
        "ascii"
    )
    objects[FONT_OBJ_ID] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    total_objs = next_id - 1
    for obj_id in range(1, total_objs + 1):
        offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        out.extend(objects[obj_id])
        out.extend(b"\nendobj\n")

    xref_offset = len(out)
    out.extend(f"xref\n0 {total_objs + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs + 1):
        out.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {total_objs + 1} /Root {CATALOG_OBJ_ID} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def deterministic_pdf_sha256() -> str:
    """Return the SHA-256 hex digest of build_deterministic_pdf_bytes()."""
    return hashlib.sha256(build_deterministic_pdf_bytes()).hexdigest()
