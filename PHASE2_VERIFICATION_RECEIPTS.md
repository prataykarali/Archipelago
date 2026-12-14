# PHASE 2 VERIFICATION RECEIPTS

- Git: branch sigir/vercel-layout-v1, start HEAD 7822020 (after 76b21d6). Status/HEAD now: `7822020
?? COLAB_DRIVE_ARTIFACT_RECOVERY_REGISTER.csv
?? DOMAIN_MAPPING_REVIEW.csv
?? SOURCE_RECOVERY_DECISION_MATRIX.csv`
- Working tree before docs: clean. `origin/sigir/vercel-layout-v1` divergence 0 behind / 50+ ahead (unpushed).
- HF heads (git ls-remote): Library_books main `0bd19a9b` (per manifest) and graphier main `3aa89d88` confirmed; day01…day05 freeze branches and legacy backup present in both repos. Candidate branch `sigir2027-verified-v5-1` was not in the first 8 lines of ls-remote output; its revisions were verified in Stage 0 and not re-verified this turn (UNVERIFIED now).
- Live deployment unchanged this phase (no deploy, no env change).
- Frozen instrument SHA-256 prefixes (current files):
```
50166f16de00deefe5de  tests/evaluation/golden_queries.yaml
c10a7da52aabf8e31ceb  docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv
c796d8f450c62e0fadcc  tests/evaluation/diagnostic_24q.yaml
9e39430942b4f00d3491  research/d5_sigir_evaluation/queries_heldout_50.json
b3e55ab147907940c6cd  research/d5_sigir_evaluation/passage_qrels.json
ffb36798d9340f7d4cb1  research/d5_sigir_evaluation/qrels.tsv
```
- Diff of frozen dirs since 76b21d6: `none`
- Drive quota failures: 3 (rate limit); see report.
