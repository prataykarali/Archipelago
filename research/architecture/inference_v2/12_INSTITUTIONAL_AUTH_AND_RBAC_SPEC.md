# 12. Institutional Auth and RBAC Specification (Workstream D)

- **Canonical Roles Observed in Repo:** `student`, `faculty`, `librarian`, `administrator` (`host_inference/hostapp/security.py` & `routes/auth.py`). Do not invent `Researcher` or `Reviewer` roles until owner governance creates them.
- **Fixes Required:**
  1. Server-side session/role enforcement on HTML research/analytics/librarian routes in `routes/pages.py` (no relying on client JS redirects alone).
  2. Restrict `/api/analytics/*` and `/api/graph/{page,subgraph}` appropriately by role (`faculty`/`librarian`/`administrator` vs `student` scoped view).
  3. Preserve unauthenticated redirect/401 fail-closed semantics on protected endpoints.
