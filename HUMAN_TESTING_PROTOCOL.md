# HUMAN TESTING PROTOCOL (Tracks A & B)

## 1. Seven-Step Independent Annotation Workflow

1. **Pre-flight Check:** Verify hashes & blinding integrity by running `/usr/bin/python3 scripts/phase4_eval_metrics.py validate-handover` -> must return `"valid": true`.
2. **Independent Track A Pass (`REV-A-2026`, `REV-B-2026`):** Each reviewer receives an **independent** blank copy of `HUMAN_TESTING_GRAPH_SET.csv` (`864` items in `12` batches of `72`). Annotators work **blind** to model scores, lanes, splits (`HUMAN_TESTING_BLINDING_MANIFEST.json`), and one another's labels.
3. **Independent Track B Pass (`REV-A-2026`, `REV-B-2026`):** Each reviewer receives an **independent** blank copy of `HUMAN_TESTING_QUERY_SET.csv` (`92` non-protected queries), strictly blind to expected system mode labels, predictions, and Protected 50Q.
4. **Compute Pre-Adjudication Agreement:** Run `/usr/bin/python3 scripts/phase4_eval_metrics.py score-track-a` reporting raw agreement, Cohen's $\kappa$, Krippendorff's $\alpha$, Gwet's AC1, positive-class F1, directional agreement, and pair-clustered bootstrap 95% CIs (`calibration_split` vs `held_out_validation_split` kept separate via `HUMAN_TESTING_BLINDING_MANIFEST.json`).
5. **Independent Blind Adjudication (`ADJ-2026`):** Export all Track A & Track B disagreements into `HUMAN_TESTING_ADJUDICATION_TEMPLATE.csv` (stripping `REV-A`/`REV-B` IDs and keeping model scores hidden). `ADJ-2026` resolves final labels, direction, and supporting evidence IDs.
6. **Freeze Adjudicated Gold:** Save frozen adjudicated outputs with SHA-256 receipts **without overwriting** original `HUMAN_TESTING_*` templates or FIX07 (`1,728`-slot ledger).
7. **System Evaluation & Failure Retention:** Score system predictions against frozen gold via `score-track-b`, preserving every mismatch, abstention error, unsupported claim, and timeout (`keploy` was not installed in the build environment; live authenticated smoke testing awaits owner-approved session).
