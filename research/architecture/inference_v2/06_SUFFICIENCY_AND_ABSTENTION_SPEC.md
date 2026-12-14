# 06. Sufficiency and Abstention State Machine (`I7`)

## Canonical Sufficiency States
1. `SUFFICIENT`: >=1 qualified passage covers all decomposed query sub-claims without unresolved contradictions.
2. `PARTIAL`: Qualified evidence supports at least one sub-claim, while other sub-claims lack coverage. **Must not be erased by downstream structural templates.**
3. `INSUFFICIENT`: Retrieval succeeded (`ok=True`), but zero passages pass Gate `I6`. Forces `OP-1` abstention.
4. `AMBIGUOUS`: Multiple distinct interpretations or underspecified domain entities without disambiguating context.
5. `CONFLICTED`: Scoped conflict detector finds mutually incompatible quantitative/conceptual assertions **within the top-k retrieved qualified passages** (replaces broken global 364-passage polling).
6. `UNVERIFIABLE`: Claim requires verified V5 multi-hop graph edges while `v5_accepted_semantic_edges == 0` (`verified_hops = 0` invariant).
7. `RETRIEVAL_ERROR`: Retrieval engine failed (`ok=False`). Forces fail-closed `OP-4` operational error notice instead of false "not in library" claims.
