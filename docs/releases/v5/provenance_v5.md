## Provenance

release `460654496f423d88` · library `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` · graph `3aa89d8875c9ad673ee86c39b76fb15b57399efe`

| Tier | Count | Unit | Status | Rule |
|---|---:|---|---|---|
| `declared_sources` | 105 | documents | MEASURED | documents stated in sigir2027_verified_v5/manifests/corpus_manifest.json ('canonical_documents' list) |
| `ingested_sources` | 80 | sources | MEASURED | distinct source_id present in the passage corpus |
| `rights_qualified_sources` | 61 | sources | MEASURED | at least one passage with rights_scope_disposition == CONDITIONAL_TEXT_SCOPE_REVIEW |
| `development_staged_passages` | 13504 | passages | MEASURED | rights_scope_disposition == CONDITIONAL_TEXT_SCOPE_REVIEW; staged, not qualified |
| `evidence_qualified_passages` | 0 | passages | UNMEASURED | non-empty quality_flags AND a quality_review other than PENDING/NULL |
| `serving_eligible_passages` | 0 | passages | MEASURED | production_authorized is true in the rights manifest |

### Eight-Population Breakdown (Phase A3)

| # | Population | Count | Status | Rule |
|---|---|---:|---|---|
| `1_declared_documents` | documents | 105 | MEASURED | canonical_documents in sigir2027_verified_v5/manifests/corpus_manifest.json ('canonical_documents' list) |
| `2_discovered_documents` | records (itemized; never summed with ingested) | 548 | MEASURED | canonical declared PDFs + non-payload HF archive files + catalogue-only Pearson titles |
| `3_ingested_documents` | sources / passages | 80 sources / 23352 passages | MEASURED | distinct source_id and total passage rows in cumulative_passages.jsonl |
| `4_rights_qualified_sources` | sources | 61 | MEASURED | distinct sources with >=1 passage having CONDITIONAL_TEXT_SCOPE_REVIEW |
| `5_development_staged` | sources / passages (staged, NOT qualified) | 61 sources / 13504 passages | MEASURED | rights_scope_disposition == CONDITIONAL_TEXT_SCOPE_REVIEW |
| `6_evidence_qualified_passages` | passages | 0 | UNMEASURED | non-empty quality_flags AND quality_review not in {PENDING, NULL} |
| `7_serving_eligible_passages` | passages | 0 | MEASURED | production_authorized is true in the rights manifest |
| `8_quarantined_passages` | passages | 9848 | MEASURED | rights_scope_disposition == HOLD |

Domains: 20 release labels against 12 canonical domains — 5 exact, 14 proposed aliases (unapproved), 1 with no canonical domain.

Canonical domains with no release label: Automata Theory, Compiler Design, Information Security

| Release label | Canonical domain | Mapping | Sources | Passages | Staged | Quarantined |
|---|---|---|---:|---:|---:|---:|
| `Artificial Intelligence` | AI & Machine Learning | PROPOSED_ALIAS | 2 | 265 | 0 | 265 |
| `Computer Architecture` | Computer Architecture | EXACT_MATCH | 6 | 754 | 445 | 309 |
| `Computer Networks` | Computer Networks | EXACT_MATCH | 8 | 2427 | 2427 | 0 |
| `Computer Vision` | AI & Machine Learning | PROPOSED_ALIAS | 5 | 558 | 124 | 434 |
| `DSA_Discrete_Mathematics` | Data Structures & Algorithms | PROPOSED_ALIAS | 10 | 531 | 490 | 41 |
| `Database Systems` | Database Systems | EXACT_MATCH | 7 | 538 | 354 | 184 |
| `Deep Learning` | AI & Machine Learning | PROPOSED_ALIAS | 2 | 148 | 53 | 95 |
| `Distributed Systems` | — | NO_CANONICAL_DOMAIN | 3 | 1607 | 1607 | 0 |
| `Information Retrieval` | AI & Machine Learning | PROPOSED_ALIAS | 4 | 789 | 162 | 627 |
| `Linear Algebra` | Mathematics for ML | PROPOSED_ALIAS | 4 | 1676 | 232 | 1444 |
| `Machine Learning` | AI & Machine Learning | PROPOSED_ALIAS | 3 | 2085 | 0 | 2085 |
| `Natural Language Processing` | AI & Machine Learning | PROPOSED_ALIAS | 2 | 128 | 128 | 0 |
| `Operating Systems` | Operating Systems | EXACT_MATCH | 4 | 1811 | 1707 | 104 |
| `Optimization` | Mathematics for ML | PROPOSED_ALIAS | 4 | 1383 | 183 | 1200 |
| `Probability` | Probability & Statistics | PROPOSED_ALIAS | 3 | 226 | 226 | 0 |
| `Software Engineering` | Software Engineering | EXACT_MATCH | 4 | 1379 | 1379 | 0 |
| `Statistics` | Probability & Statistics | PROPOSED_ALIAS | 4 | 1595 | 192 | 1403 |
| `algorithms` | Data Structures & Algorithms | PROPOSED_ALIAS | 1 | 1116 | 0 | 1116 |
| `data_structures` | Data Structures & Algorithms | PROPOSED_ALIAS | 1 | 538 | 0 | 538 |
| `discrete_mathematics` | Mathematics for ML | PROPOSED_ALIAS | 3 | 3798 | 3795 | 3 |
