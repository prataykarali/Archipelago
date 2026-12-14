# DOMAIN MAPPING REVIEW (proposal; owner approval PENDING for all rows)

Source: `SOURCE_MASTER_REGISTRY.csv`; full table `DOMAIN_MAPPING_REVIEW.csv`. Canonical keys (12): os, dbms, dsa, net, cmp, aut, math, prob, sec, ai, se, coa.

- **exact:** Operating Systems→os, Database Systems→dbms, Computer Networks→net, Computer Architecture→coa, Software Engineering→se, Probability→prob, Artificial Intelligence→ai, discrete_mathematics→math, algorithms→dsa, data_structures→dsa.
- **broad:** Machine Learning, Deep Learning, Computer Vision, Natural Language Processing→ai; Information Retrieval→ai (owner may prefer its own domain); Linear Algebra, Optimization→math.
- **unresolved:** Statistics (math vs prob); Distributed Systems (3 sources / 1,607 passages, kept isolated); UNASSIGNED (43 declared-only, no label).
- **cross-domain:** DSA_Discrete_Mathematics (10 sources / 531 passages) needs a per-source split into dsa/math.
- **Canonical domains with no raw label:** cmp, aut, sec (zero V5 passages; show as zero-verified, not populated).

Passage counts per raw label are in the CSV and sum to 23,352. No record or label was changed.
