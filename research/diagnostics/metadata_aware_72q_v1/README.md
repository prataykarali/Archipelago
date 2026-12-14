# Archipelago — `metadata_aware_72q_v1` Diagnostic Suite

Versioned, read-only, metadata-aware diagnostic suite constructed against pinned Archipelago release `460654496f423d88` (`sigir/vercel-layout-v1`).

## Honest Snapshot Scope

- **Total target slots:** `72` (`12 canonical domains x 6 types A-F`)
- **Valid questions:** `36` (`24` `DEV_STAGED_ONLY` text-grounded diagnostic questions across `dbms`, `dsa`, `math`, `prob`, `ai`, `se`; `12` abstention/blocking questions across all `12` domains)
- **Unsupported slots (`NOT_SUPPORTED_BY_SNAPSHOT`):** `36` (`12` Type D graph slots due to `0` accepted semantic edges; `24` domain A/B/C/E slots across `os`, `net`, `cmp`, `aut`, `sec`, `coa` due to `0` verified-ID V5 passages)
- **Non-serving disclaimer:** Valid A/B/C/E questions reference `DEV_STAGED_ONLY` candidate passages (`serving_eligible = false`, `evidence_qualified = false`) with exact-SHA document identities. This suite does NOT declare V5 serving readiness and is strictly disjoint from `research/d5_sigir_evaluation/queries_heldout_50.json`.

## Reproduction & Validation Commands

```bash
/usr/bin/python3 scripts/validate_metadata_aware_72q.py --json
/usr/bin/python3 -m pytest -q --no-header -p no:cacheprovider tests/unit/test_metadata_aware_72q.py
```
