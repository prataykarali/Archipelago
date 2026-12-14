# 05. Evidence Qualification 8-Gate Specification (`I6`)

Every candidate passage retrieved in `I2` enters `stages/qualify_gate.py` and must pass all 8 deterministic checks before qualifying as supporting evidence:
1. **Gate 1 — Provenance Identity:** Valid non-empty `source_id`, `passage_id`, and resolved canonical/legacy title (never raw filesystem slug if metadata exists).
2. **Gate 2 — Rights & Tier Check:** Reject quarantined (`V5_QUARANTINED`) or blocked commercial sources (`license_gate.py`); permit only explicitly authorized active fixture (`corpus_v4_3`) or diagnostic dev mode when toggled.
3. **Gate 3 — Modifier-Head Lexical Guard:** If query contains a technical modifier-head phrase, at least one modifier+head pair or qualified synonym must align, preventing off-topic unigram hijacks.
4. **Gate 4 — Score & Calibration Floor:** Normalized evidence score exceeds configured abstention threshold `tau_qualify`.
5. **Gate 5 — Offset & Span Integrity:** Character/page offsets (`page`, `offset_start`, `offset_end`) must be internally consistent (`0 <= start <= end` when provided) and non-fabricated.
6. **Gate 6 — External Link & HF Redirect Integrity:** Links must point to verified pinned HF revisions or verified Open-Access DOIs (no guessed URLs or `/blob/main/` assumptions).
7. **Gate 7 — Domain Alignment:** Domain tag reconciled against canonical taxonomy; unmapped records remain explicit rather than defaulting to AI & ML.
8. **Gate 8 — Deduplication & Per-Source Cap:** Collapses duplicate chunk hits from the same document page before synthesis.
