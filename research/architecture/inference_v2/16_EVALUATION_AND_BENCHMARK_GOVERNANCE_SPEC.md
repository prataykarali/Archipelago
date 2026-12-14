# 16. Evaluation and Benchmark Governance Specification (Workstream E)

All 9 frozen artifacts remain untouched byte-for-byte:
- `golden_queries.yaml` (`50166f16...`) — Day-6 36Q (21/34 clean descriptive baseline)
- `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` (`c10a7da5...`)
- `diagnostic_24q.yaml` (`c796d8f4...`)
- `queries_heldout_50.json` (`9e394309...`) — PROTECTED, never inspect/tune
- `passage_qrels.json` (`b3e55ab1...`), `qrels.tsv` (`ffb36798...`)
- `okf_graph.json` (`9818ac0e...`), `okf_graph_v2_d14.json` (`4f6861e6...`), `okf_graph_metadata_v4_3.json` (`939cc30a...`)

New evaluation runners (`scripts/eval/eval_retrieval_ir.py`, `eval_grounding_abstention.py`, `run_inference_v2_smoke_eval.py`) compute Recall@k, MRR, nDCG@k, `lexical_entailment_proxy_v1`, Risk-Coverage, AURC, and ECE strictly over local **`SYNTHETIC_TEST_FIXTURE_ONLY`** fixtures or authorized diagnostic runs — never claiming human-verified benchmark results.
