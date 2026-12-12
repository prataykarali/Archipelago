# Authenticated browser leg — findings (D2, run before Day 6)

**Gate:** `scripts/cleansing/auth_gate.py`
**Verdict:** 25/25 checks passed across 3 configured roles; **faculty unconfigured and reported, not waived**
**Run:** 2026-12-12, Chromium 160.0.8195.19 / Playwright 1.66.0, auth **required**
**Report:** `docs/reports/cleansing/auth_gate/auth_gate_results.json` · shots `signed-in-*.png` · per-run `server_*.log`

```bash
ARCHIPELAGO_AUTH_REQUIRED=1 .venv/bin/python scripts/cleansing/auth_gate.py
```

## Results

| Role | Identity | Sign-in | Chat | Quota | Graph/sources hidden | Video | Password leak |
|---|---|---|---|---|---|---|---|
| student | masked | 1.8 s | 3614 ch, idle 14.7 s | 401 → **200** | yes | playing | none |
| librarian | masked | 4.8 s | 4183 ch, idle 17.3 s | 401 → **200** | yes | playing | none |
| administrator | masked | 3.8 s | 2692 ch, idle 9.8 s | 401 → **200** | yes | playing | none |
| faculty | — | **BLOCKED** | — | — | — | — | — |

Anonymous baseline asserted first: `/api/chat/quota → 401` before sign-in, so the signed-in 200
is meaningful rather than always-true. This **retires the exemption** the anonymous gate had to
carry; `browser_gate.py` still exempts it because it runs signed-out by design.

## The auth model, as read from the code (not assumed)

`host_inference/ui/login.html` builds a synthetic identity — there is no email sign-in:

```
email = f"{username}@{role}.iem.archipelago.invalid"
```

then Supabase `POST /auth/v1/token?grant_type=password`, then `POST /api/auth/session` with the
access token to receive HttpOnly session cookies. Roles: `student`, `faculty`, `librarian`,
`administrator`. `scripts/supabase_provision_users.py` allows only
`{"student", "librarian", "administrator"}`, so **faculty has no provisioning path**.

## Blockers (named, not skipped)

1. **faculty — no username exists.** No provisioning path, no username in the repo, and none
   supplied. Needs the account identifier from the owner.
2. **`sigirguest` does not exist in this project.** The supplied pair authenticates against a
   *different* Supabase project (the `archipelago-sigir.vercel.app` deployment). Verified against
   the project configured in `.env` (`spllaastejfwclllfndp`): auth health 200, 14 users, all four
   role domains present, and `sigirguest@student.iem.archipelago.invalid` absent. So the failure
   "Invalid login credentials" is *identity not in this project*, not a gate defect.
3. **student is the enrollment-number account** (`12024002028038`, documented in
   `docs/reports/S6_FINAL_ARCHIPELAGO_ACCEPTANCE.md`), not `sigirguest`.

## Findings

- **Intermittent chat stall, unresolved.** In the first authenticated run, **2 of 6 account-turns**
  produced no text and never released the composer (student and administrator), while auth, quota
  and role checks passed. Three subsequent runs produced **0 stalls** in 9 turns. No 4xx/5xx was
  captured during the stalled turns and no server-side error survives from that run. Classified as
  **intermittent**, not role-specific — the earlier "administrator is broken" reading was wrong.
  The gate now records failed request URLs and console errors per account, and preserves each
  run's server log, so the next occurrence is diagnosable instead of unfalsifiable.
- **Expected signed-out noise during sign-in:** one `401 /api/auth/me` from the login page's
  pre-flight session probe and one `storage-key.js` throw ("Sign in before accessing saved data").
  Both occur *before* the session cookie exists; harmless, and recorded rather than silenced.
- **§8 and §14 hold for signed-in users**, not just anonymous ones: graph and the separate sources
  panel stay invisible, and exactly one visible clip keeps playing, for every configured role.
- **Credential hygiene verified in-gate:** the password string is asserted absent from the rendered
  page and from console output; screenshots are taken only after the login form has left the DOM;
  the report stores masked identities; usernames come from the repo's own acceptance reports, never
  from guessing or enumeration.

## What this changes for Day 6

Nothing in the mode/template/scrubber work depends on these results, so the Day 6 plan stands. Two
things were removed from Day 6's risk list: the quota exemption (now resolved), and the assumption
that role gating would surface structural defects (it did not — three roles behave identically
once warm).

Faculty remains the only unevidenced role, and point 15/role-gated acceptance stays open until its
identifier is supplied.
