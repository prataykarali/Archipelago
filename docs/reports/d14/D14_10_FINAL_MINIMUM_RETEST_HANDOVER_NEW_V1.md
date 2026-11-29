# D14.10 final minimum retest gate — isolated candidate

Date: 2026-11-29. This is a same-coder operational check, not independent verification. The original D14.9 reports and 45/45 protected artifacts remain unchanged. No held-out evaluation, D15 work, manuscript edit, or graph expansion was performed. The author subsequently explicitly requested promotion to the main alias.

## Versioned artifacts

| Artifact | Identity |
|---|---|
| Active corpus | `corpus_v4_3_minimum_retest_candidate`; 364 passages, 7 documents, 5 evidenced domains; SHA-256 `9fef26a62f23e86bb47eb62d9818b5de36b9bd0b6a1d263ac830efebde6c031b` |
| Parent V4.2 | SHA-256 `39ab7903ce5e6127d66694df1e8c13d3ed337c88a26a9fa9ab11f74e9a74ecf7`; 4,649 passages in 15-source scope. V4.3 excludes 4,285 passages and 8 sources. |
| Frozen graph topology | 631 concepts, 1,943 edges; original fixture SHA-256 `4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac`. |
| Candidate runtime graph | Metadata-only copy of the frozen topology; SHA-256 `939cc30a68cb0d0aed6e0ad0f69e29af0d7943ac263ad2f74c349e15dbaaefed`. The earlier graphier revision is `ef2c4140110e4341da02a99813ea4ac26646584b`. |
| Private Storage object | Research Supabase project `edokbtmhztkhndmxetpy`, bucket `archipelago-sigir-private`, object `d14-v4-3/9fef26a62f23e86bb47eb62d9818b5de36b9bd0b6a1d263ac830efebde6c031b.jsonl`. Dashboard download matched corpus SHA-256. |
| Original author retest packet | `D14_10_ORIGINAL_36Q_AUTHOR_RETEST_PACKET_NEW_V1.csv`; 36 query IDs; SHA-256 `ae0e24d5ec4491fcbe578cb1f0308ceb16475191c2fcd983ed7f5a438423317f`. |

The finalized local artifact is `data/artifacts/corpus_v4_3_minimum_retest_candidate/`. The tracked manifest and source-specific rights inventory are `D14_10_V4_3_FINAL_CORPUS_MANIFEST_NEW_V1.json` and `D14_10_V4_3_FINAL_SOURCE_RIGHTS_NEW_V1.json`. The raw passage file remains outside Git. All 364 passage records match the recorded per-source license, license URL, and attribution notice. The PostgreSQL and Twelve-Factor passages carry their complete required license text; CC BY-SA passages carry author, adaptation, version, and ShareAlike notices. This is a source-specific same-coder rights classification, not legal or independent review.

## Actual bounded scope

| Domain | Passages | Sources |
|---|---:|---:|
| Database Systems | 294 | PostgreSQL 16 official HTML; SQLite official HTML |
| Operating Systems | 33 | Carl Burch; Open Education Hub |
| AI & Machine Learning | 24 | Dive into Deep Learning prose selections |
| Information Security | 7 | OWASP prose selections |
| Software Engineering | 6 | The Twelve-Factor App |

The other seven graph domains have no included passages. A lexical candidate exists for 48 of 631 graph concepts; 583 have no lexical candidate. Lexical matching does not establish semantic support or graph-edge correctness. The eight excluded V4.2 sources and affected PDF, code-reference, figure, front-matter, contents, or corrupt fragments were not shipped in V4.3.

## Hosted candidate and checks

Final isolated deployment: `https://archipelago-sigir-54o5ldsx8-sigir1.vercel.app/` (deployment `dpl_87fhbvmeo6aUgW6WK19ZNHWpri6T`). Vercel reported Ready with `--skip-domain`, `productionUrl: null`, and `vercel_authentication` protection. Before promotion, the protected alias reported release `fe8887c878e27f1770690236513f0f6c79c37d7c`, 610 concepts and historical V2 (3,025 passages, 43 documents). Application JWT enforcement remained active.

On the final URL, `/api/readiness` reported 631 concepts, graph prefix `939cc30a68cb`, release `d14_10_v4_3_9fef26a6`, and a checksum-verified Supabase Storage load of exactly 364 passages and 7 documents under `corpus_v4_3_minimum_retest_candidate`. Local route checks confirmed that the V4.3 Library page renders only active sources, candidate document IDs resolve to the original source, and legacy PDF and page-view identifiers return 404.

Authenticated B6 on this exact final host used the author's `sigirguest` session. The `/chat` page showed `Student (sigirguest)` and `Online`; navigating to `/library` and back retained that session. Hosted suggestions listed only the five evidenced domains with counts 24, 294, 7, 33, and 6. The hosted Library displayed exactly seven sources, the full PostgreSQL required license notice, the full Twelve-Factor MIT notice, and source-specific CC BY-SA or public-domain links. A hosted `/read?doc=` navigation for the active SQLite document redirected to the official SQLite page. Browser tooling blocked direct display of JSON from `/api/reader/info`, so that endpoint has only local route verification.

The SQLite WAL chat query completed in 4,081.2 ms with three cited passages from `d14_10_reingest/database_systems/sqlite_html_20261129`, three original section links, public-domain and source-version metadata, and trace `d14_10_v4_3_9fef26a6 / 939cc30a68cb`, `STREAM STATUS complete`. The trace marked `CLAIM SUPPORT PARTIAL_OR_UNSUPPORTED` and `READER PAGE Not checked`; the answer should be reviewed by the author. The encryption-key-management query completed as a deterministic zero-citation abstention. The CYK query's first browser attempt timed out and restored the prompt; a retry completed in 62.1 ms as a deterministic zero-citation abstention, with no legacy textbook citation. Its graph inspector resolved `Syntax Analysis` with prerequisites `Context-Free Grammar (CFG)` and `Lexical Analysis`, and downstream `Abstract Syntax Tree`, `Intermediate Code Generation`, and `Semantic Analysis`. Its trace recorded two graph hops, no source documents, and `STREAM STATUS complete`. The timeout is a remaining reliability limitation.

On the earlier isolated candidates, an authenticated `sigirguest` session persisted across a fresh tab. The SQLite WAL query completed with three cited V4.3 passages, source-section navigation, source version, public-domain notice, and a trace carrying release `d14_10_v4_3_9fef26a6` / graph `939cc30a68cb`. The trace marked claim support `PARTIAL_OR_UNSUPPORTED` and reader page `Not checked`. The `7o271d9zu` host displayed the corrected seven-source Library and the full PostgreSQL license. Its weak security query abstained with zero citations, but a CYK no-passage query streamed an incomplete general answer. Local inspection found that a legacy licensed textbook citation could still enter that graph route before filtering. The final `54o5ldsx8` build filters citations to active V4.3 document IDs and gives deterministic complete abstention when there are no verified passages. The earlier hosted results cannot be substituted for checks on the final URL.

## Historical V2 containment

The exact supplied V2 object `93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52.jsonl` matched its SHA-256. Its 3,025 passages span 43 PDFs. Forty-one map to prior D14.9 quarantine decisions and two were absent from that audit. All 43 remain quarantined in `D14_10_EXACT_HOSTED_V2_RIGHTS_INVENTORY_NEW_V1.csv`; no unresolved V2 material was copied to the V4.3 object. The old immutable deployment and Storage object remain preserved, while the main alias no longer points to V2.

## Gate status

READY FOR AUTHOR RETEST on the isolated V4.3 candidate, subject to the disclosed same-coder and runtime limitations. The browser verified login persistence, chat completion, active-source citations and original-source navigation, seven-source Library, license display, graph prerequisite/downstream display, and bounded abstention. The student role's separate Graph Explorer route redirects to chat; graph navigation through that route remains unavailable to this test account. The CYK first-attempt timeout and partial claim-support flag on the SQLite answer are development-retest issues for the author, not claims of scientific correctness.

## Author-requested main promotion

The author explicitly authorized merge and alias promotion after the isolated check. The D14.10 candidate commit `fdfd425` was merged with the then-current remote `main` in a separate clean worktree, preserving uncommitted files in the local main checkout. Merge commit `82e0553c11a852e01ff6564eb2d1e075dd7eacc7` was pushed to `origin/main`. The main alias `https://archipelago-sigir.vercel.app/` was assigned to the verified immutable deployment `dpl_87fhbvmeo6aUgW6WK19ZNHWpri6T`. Post-assignment Vercel inspection identified the same deployment, and alias `/api/readiness` returned the exact 364-passage checksum, seven documents, 631 concepts, graph prefix `939cc30a68cb`, and release `d14_10_v4_3_9fef26a6`. The alias browser opened a sign-in form because that hostname had no active application session in the testing browser; no authenticated alias-side B6 run was performed. The prior protected deployment and V2 Storage object were preserved for rollback and historical audit.
