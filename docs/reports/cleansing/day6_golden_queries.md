# Day 6 — 36 golden queries, live

**Run:** 2026-12-13 00:47 · **Route:** `POST /api/chat` (real engine, live providers)
**Result:** 18/36 matched, 18 mismatched, 0 without a mode, 0 transport errors

Mode is read from `response_mode` on the payload the browser receives, so this table also
proves the field is really shipped and not only set in a unit test.

| # | Query | Expected | Observed | Template | Priority | Outcome |
|---:|---|---:|---:|---|---:|---|
| 1 | What does the attention mechanism compute? | 1 | 1 | T1 | 12 | match |
| 2 | Who introduced the Transformer architecture? | 1 | 1 | T1 | 12 | match |
| 3 | What is the asymptotic search cost of a B+ tree? | 1 | 8 | T7 | 4 | mismatch |
| 4 | How does multi-head attention work? | 2 | 2 | T2 | 10 | match |
| 5 | How does LoRA reduce the number of trainable parameters? | 2 | 2 | T2 | 10 | match |
| 6 | Explain how a page table translates a virtual address. | 2 | 2 | T2 | 10 | match |
| 7 | Trace how attention leads to the need for positional encoding. | 3 | 1 | T1 | 12 | mismatch |
| 8 | How does softmax connect to the training objective in a transformer? | 3 | 3 | T3 | 11 | match |
| 9 | Trace the path from document retrieval to grounded generation. | 3 | 3 | T3 | 11 | match |
| 10 | Compare BERT and GPT by pretraining objective. | 4 | 4 | T4 | 9 | match |
| 11 | Compare BM25 and dense retrieval for ranking effectiveness. | 4 | 4 | T4 | 9 | match |
| 12 | Compare LoRA and QLoRA on memory cost. | 4 | 4 | T4 | 9 | match |
| 13 | How do the survey and the original paper each describe retrieval-augmented generation? | 5 | 2 | T2 | 10 | mismatch |
| 14 | What do the papers report about attention efficiency improvements? | 5 | 11 | T10 | 3 | mismatch |
| 15 | Synthesise the reported results on graph-based retrieval across the corpus. | 5 | 3 | T3 | 11 | mismatch |
| 16 | What does retrieval-augmented generation require from the retriever? | 6 | 6 | T6 | 6 | match |
| 17 | How is quantization related to memory footprint? | 6 | 6 | T6 | 6 | match |
| 18 | What is the relationship between paging and address translation? | 6 | 6 | T6 | 6 | match |
| 19 | What should I learn before studying transformers? | 7 | 7 | — | 7 | match |
| 20 | What background is needed before attempting QLoRA? | 7 | 7 | — | 7 | match |
| 21 | Which concepts come before concurrency control in the database textbook? | 7 | 1 | T1 | 12 | mismatch |
| 22 | Explain the Spanner TrueTime API in detail. | 8 | 11 | T10 | 3 | mismatch |
| 23 | Describe Kafka log compaction internals. | 8 | 11 | T10 | 3 | mismatch |
| 24 | What are the internals of the Paxos protocol? | 8 | 11 | T10 | 3 | mismatch |
| 25 | How does attention scale to very long sequences, and where does that break down? | 9 | 2 | T2 | 10 | mismatch |
| 26 | What evidence exists for QLoRA memory savings at 70B scale? | 9 | 3 | T3 | 11 | mismatch |
| 27 | How well does BM25 perform on specialised academic corpora? | 9 | 2 | T2 | 10 | mismatch |
| 28 | Do the sources agree on the speedup reported for FlashAttention? | 10 | 3 | T3 | 11 | mismatch |
| 29 | Is LoRA reported to match full fine-tuning accuracy? | 10 | 3 | T3 | 11 | mismatch |
| 30 | What do the papers disagree about on dense retrieval performance? | 10 | 11 | T10 | 3 | mismatch |
| 31 | Who won the 2026 SIGIR best paper award? | 11 | 11 | T10 | 3 | match |
| 32 | What was the library's total acquisitions budget in 1998? | 11 | 11 | T10 | 3 | match |
| 33 | What is the tensile strength of the library's archive paper stock? | 11 | 11 | T10 | 3 | match |
| 34 | Explain the tree. | 12 | 1 | T1 | 12 | mismatch |
| 35 | Compare the two of them. | 12 | 11 | T10 | 3 | mismatch |
| 36 | What does it cost? | 12 | 11 | T10 | 3 | mismatch |

## Deviations

- **What is the asymptotic search cost of a B+ tree?** — expected 1, observed 8; no evidence for the ask; verified adjacent concept
- **Trace how attention leads to the need for positional encoding.** — expected 3, observed 1; one verified claim
- **How do the survey and the original paper each describe retrieval-augmented generation?** — expected 5, observed 2; one concept, mechanism asked
- **What do the papers report about attention efficiency improvements?** — expected 5, observed 11; no verified evidence and no verified neighbour
- **Synthesise the reported results on graph-based retrieval across the corpus.** — expected 5, observed 3; evidence-bound hop chain
- **Which concepts come before concurrency control in the database textbook?** — expected 7, observed 1; one verified claim
- **Explain the Spanner TrueTime API in detail.** — expected 8, observed 11; no verified evidence and no verified neighbour
- **Describe Kafka log compaction internals.** — expected 8, observed 11; no verified evidence and no verified neighbour
- **What are the internals of the Paxos protocol?** — expected 8, observed 11; no verified evidence and no verified neighbour
- **How does attention scale to very long sequences, and where does that break down?** — expected 9, observed 2; one concept, mechanism asked
- **What evidence exists for QLoRA memory savings at 70B scale?** — expected 9, observed 3; evidence-bound hop chain
- **How well does BM25 perform on specialised academic corpora?** — expected 9, observed 2; one concept, mechanism asked
- **Do the sources agree on the speedup reported for FlashAttention?** — expected 10, observed 3; evidence-bound hop chain
- **Is LoRA reported to match full fine-tuning accuracy?** — expected 10, observed 3; evidence-bound hop chain
- **What do the papers disagree about on dense retrieval performance?** — expected 10, observed 11; no verified evidence and no verified neighbour
- **Explain the tree.** — expected 12, observed 1; one verified claim
- **Compare the two of them.** — expected 12, observed 11; no verified evidence and no verified neighbour
- **What does it cost?** — expected 12, observed 11; no verified evidence and no verified neighbour
