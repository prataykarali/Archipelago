# Release SHA-256 manifest reconciliation

Reconstructed from the bytes at the pinned revision. The shipped manifest is preserved
unchanged beside each new one; no digest was regenerated to make a check pass.

### `Prataykarali/Library_books` @ `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`

- shipped manifest entries: 10
- files present in payload: 117
- entries covered by both: 9

| Status | Entries | Meaning |
|---|---:|---|
| `MATCH` | 4 | path exists and the bytes still hash to the recorded value |
| `CONTENT_MISMATCH` | 0 | path exists but the bytes hash differently: content changed after the manifest |
| `MOVED_SAME_CONTENT` | 2 | path was moved during the layout migration; bytes unchanged |
| `MOVED_AND_CHANGED` | 0 | path was moved and the bytes also changed: two changes, both reported |
| `RENAMED_SAME_CONTENT` | 3 | path and filename changed (e.g. digest-suffix dropped), matched uniquely by SHA-256 |
| `AMBIGUOUS_BASENAME` | 0 | path is gone and more than one file now shares its basename; not resolved |
| `UNRESOLVABLE_PATH` | 0 | path is gone and no file with its basename or SHA-256 exists |
| `OUTSIDE_PAYLOAD` | 1 | entry never pointed inside the release payload |

<details><summary>Moved or renamed entries</summary>

- `sigir2027_verified_v5/RELEASE_MANIFEST.json` -> `sigir2027_verified_v5/manifests/RELEASE_MANIFEST.json` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/index/v5_safe_passages_metadata_only.jsonl` -> `sigir2027_verified_v5/indexes/v5_safe_passages_metadata_only.jsonl` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/fix01h_passage_processing_manifest_df71639ef28821e2.json` -> `sigir2027_verified_v5/manifests/fix01h_passage_processing_manifest.json` (RENAMED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json` -> `sigir2027_verified_v5/manifests/fix01h_source_processing_review_manifest.json` (RENAMED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/unresolved_locator_exclusions_d8afeef93ae1e97e.json` -> `sigir2027_verified_v5/manifests/unresolved_locator_exclusions.json` (RENAMED_SAME_CONTENT)

</details>

<details><summary>Not in the shipped manifest (108)</summary>

- `sigir2027_verified_v5/documents/books/AMAKOBE-SE-LIFECYCLE-2026.pdf`
- `sigir2027_verified_v5/documents/books/ASPNES-DISTRIBUTED-SYSTEMS-2020.pdf`
- `sigir2027_verified_v5/documents/books/Deisenroth_Math_For_ML.pdf`
- `sigir2027_verified_v5/documents/books/ERICKSON-ALGORITHMS.pdf`
- `sigir2027_verified_v5/documents/books/HEFFERON-LINALG-4E.pdf`
- `sigir2027_verified_v5/documents/books/HILDEBRAND-OPTIMIZATION-BOOK1.pdf`
- `sigir2027_verified_v5/documents/books/HIRVONEN-SUOMELA-DA2020-2025.pdf`
- `sigir2027_verified_v5/documents/books/KELLER-TROTTER-COMB-2017.pdf`
- `sigir2027_verified_v5/documents/books/LEVIN-DMOI3-2021.pdf`
- `sigir2027_verified_v5/documents/books/MIT-MCS-2018.pdf`
- `sigir2027_verified_v5/documents/books/ODS-PSEUDOCODE.pdf`
- `sigir2027_verified_v5/documents/books/OPENINTRO-STATISTICS-4E.pdf`
- `sigir2027_verified_v5/documents/books/SPRINGER-AUTOML-2019.pdf`
- `sigir2027_verified_v5/documents/books/SPRINGER-METALEARNING.pdf`
- `sigir2027_verified_v5/documents/books/SPRINGER-NTCIR-EVALUATION-2020.pdf`
- `sigir2027_verified_v5/documents/books/WATT-ENG-DBDESIGN-2014.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/00_Dialogue.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/01_Introduction.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/02_CPU_Virtualization.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/03_Process_API.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/04_Limited_Direct_Execution.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/05_CPU_Scheduling.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/06_Address_Spaces.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/07_Address_Translation.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/09_TLBs.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/10_Concurrency_Intro.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/11_Locks.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/12_Semaphores.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/13_Common_Bugs.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/14_IO_Devices.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/15_RAID.pdf`
- `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/16_Log_Structured_FS.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-BERT-2019.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-BINARY-PASSAGE-RETRIEVAL.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-DPR-2020.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-ELMO-2018.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-ROCKETQA-2021.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-SBERT-2019.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-VISUAL-GROUNDING-2024.pdf`
- `sigir2027_verified_v5/documents/papers/ACL-VISUAL-ICL-2024.pdf`
- `sigir2027_verified_v5/documents/papers/Bahdanau2014_Attention.pdf`
- `sigir2027_verified_v5/documents/papers/Bai2022_ConstitutionalAI.pdf`
- `sigir2027_verified_v5/documents/papers/Brown2020_GPT3.pdf`
- `sigir2027_verified_v5/documents/papers/Dettmers2023_QLoRA.pdf`
- `sigir2027_verified_v5/documents/papers/Devlin2018_BERT.pdf`
- `sigir2027_verified_v5/documents/papers/Edge2024_GraphRAG.pdf`
- `sigir2027_verified_v5/documents/papers/Goodfellow2014_GAN.pdf`
- `sigir2027_verified_v5/documents/papers/Ho2020_DDPM.pdf`
- `sigir2027_verified_v5/documents/papers/Hochreiter1997_LSTM.pdf`
- `sigir2027_verified_v5/documents/papers/Hu2021_LoRA.pdf`
- `sigir2027_verified_v5/documents/papers/Karpukhin2020_DPR.pdf`
- `sigir2027_verified_v5/documents/papers/Kingma2013_VAE.pdf`
- `sigir2027_verified_v5/documents/papers/Kipf2016_GCN.pdf`
- `sigir2027_verified_v5/documents/papers/Krizhevsky2012_AlexNet.pdf`
- `sigir2027_verified_v5/documents/papers/Kwon2023_vLLM.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-CP-2022-26.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-DISC-2025-6.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ESA-2018-43.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ESA-2024-84.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ESA-2025-81.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ESEM-2026-49.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ESEM-2026-51.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ESEM-2026-88.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICALP-2016-50.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICALP-2025-55.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICALP-2025-97.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICDT-2025-15.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICDT-2025-17.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICDT-2026-10.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICDT-2026-14.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICDT-2026-24.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ICDT-2026-27.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ISAAC-2022-4.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2017-2.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2017-45.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2019-28.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2021-53.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2022-5.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2024-13.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITCS-2025-20.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-ITP-2025-21.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-SEA-2020-25.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-SEA-2021-3.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-SEA-2025-23.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-SEA-2026-18.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-STACS-2018-18.pdf`
- `sigir2027_verified_v5/documents/papers/LIPICS-STACS-2023-36.pdf`
- `sigir2027_verified_v5/documents/papers/LeCun1998_ConvNets.pdf`
- `sigir2027_verified_v5/documents/papers/Lewis2020_RAG.pdf`
- `sigir2027_verified_v5/documents/papers/Ouyang2022_InstructGPT.pdf`
- `sigir2027_verified_v5/documents/papers/Rafailov2023_DPO.pdf`
- `sigir2027_verified_v5/documents/papers/Rumelhart1986_Backpropagation.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-AUTOML-SURVEY-2024.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-CNN-CV-REVIEW.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-DEEP-LEARNING-SURVEY.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-DISTRIBUTED-DRL-SURVEY.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-INVERSE-RL-SURVEY.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-OBJECT-DETECTION-SURVEY.pdf`
- `sigir2027_verified_v5/documents/papers/SPRINGER-SEMANTIC-SEGMENTATION-REVIEW.pdf`
- `sigir2027_verified_v5/documents/papers/Vaswani2017_Attention_Is_All_You_Need.pdf`
- `sigir2027_verified_v5/documents/papers/Velickovic2017_GAT.pdf`
- `sigir2027_verified_v5/documents/papers/Wei2022_ChainOfThought.pdf`
- `sigir2027_verified_v5/documents/papers/Willard2023_Outlines.pdf`
- `sigir2027_verified_v5/documents/papers/Yao2022_ReAct.pdf`
- `sigir2027_verified_v5/manifests/SHA256SUMS.json`
- `sigir2027_verified_v5/manifests/corpus_manifest.json`
- `sigir2027_verified_v5/passages/cumulative_passages.jsonl`

</details>

### `Prataykarali/graphier` @ `3aa89d8875c9ad673ee86c39b76fb15b57399efe`

- shipped manifest entries: 110
- files present in payload: 117
- entries covered by both: 109

| Status | Entries | Meaning |
|---|---:|---|
| `MATCH` | 103 | path exists and the bytes still hash to the recorded value |
| `CONTENT_MISMATCH` | 0 | path exists but the bytes hash differently: content changed after the manifest |
| `MOVED_SAME_CONTENT` | 6 | path was moved during the layout migration; bytes unchanged |
| `MOVED_AND_CHANGED` | 0 | path was moved and the bytes also changed: two changes, both reported |
| `RENAMED_SAME_CONTENT` | 0 | path and filename changed (e.g. digest-suffix dropped), matched uniquely by SHA-256 |
| `AMBIGUOUS_BASENAME` | 0 | path is gone and more than one file now shares its basename; not resolved |
| `UNRESOLVABLE_PATH` | 0 | path is gone and no file with its basename or SHA-256 exists |
| `OUTSIDE_PAYLOAD` | 1 | entry never pointed inside the release payload |

<details><summary>Moved or renamed entries</summary>

- `sigir2027_verified_v5/RELEASE_MANIFEST.json` -> `sigir2027_verified_v5/manifests/RELEASE_MANIFEST.json` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/embeddings/safe_passage_row_index.jsonl` -> `sigir2027_verified_v5/indexes/safe_passage_row_index.jsonl` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/fix01h_passage_processing_manifest_df71639ef28821e2.json` -> `sigir2027_verified_v5/manifests/fix01h_passage_processing_manifest_df71639ef28821e2.json` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json` -> `sigir2027_verified_v5/manifests/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` -> `sigir2027_verified_v5/manifests/fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` (MOVED_SAME_CONTENT)
- `sigir2027_verified_v5/ledgers/unresolved_locator_exclusions_d8afeef93ae1e97e.json` -> `sigir2027_verified_v5/manifests/unresolved_locator_exclusions_d8afeef93ae1e97e.json` (MOVED_SAME_CONTENT)

</details>

<details><summary>Not in the shipped manifest (8)</summary>

- `sigir2027_verified_v5/graph/cumulative_concepts.jsonl`
- `sigir2027_verified_v5/manifests/SHA256SUMS.json`
- `sigir2027_verified_v5/tables/CANDIDATE_SLOT.parquet`
- `sigir2027_verified_v5/tables/CandidateConcept.parquet`
- `sigir2027_verified_v5/tables/CandidatePair.parquet`
- `sigir2027_verified_v5/tables/EvidencePassage.parquet`
- `sigir2027_verified_v5/tables/MENTIONED_IN.parquet`
- `sigir2027_verified_v5/tables/PAIR_CONTEXT.parquet`

</details>

<details><summary>Duplicate basenames</summary>

- `__init__.py`: `sigir2027_verified_v5/okf/__init__.py`, `sigir2027_verified_v5/okf/cleanup_parts/__init__.py`, `sigir2027_verified_v5/okf/eval/__init__.py`, `sigir2027_verified_v5/okf/eval/gold/__init__.py`, `sigir2027_verified_v5/okf/evidence_bounds/__init__.py`, `sigir2027_verified_v5/okf/extraction/__init__.py`, `sigir2027_verified_v5/okf/graph/__init__.py`, `sigir2027_verified_v5/okf/graph/evidence/__init__.py`, `sigir2027_verified_v5/okf/pilot/__init__.py`, `sigir2027_verified_v5/okf/pipeline/__init__.py`, `sigir2027_verified_v5/okf/relations/__init__.py`
- `_base.py`: `sigir2027_verified_v5/okf/cleanup_parts/_base.py`, `sigir2027_verified_v5/okf/eval/_base.py`
- `_deps.py`: `sigir2027_verified_v5/okf/eval/gold/_deps.py`, `sigir2027_verified_v5/okf/extraction/_deps.py`, `sigir2027_verified_v5/okf/graph/evidence/_deps.py`, `sigir2027_verified_v5/okf/pipeline/_deps.py`, `sigir2027_verified_v5/okf/relations/_deps.py`

</details>

