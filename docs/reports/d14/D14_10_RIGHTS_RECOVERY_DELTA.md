# D14.10 rights recovery delta (new work, not historical evidence)

The existing 68-document D14.9 audit remains the baseline. The new
`corpus_v4_rights_verified_draft` is **incomplete and must not be staged**.
Its builder selects only individually verified source IDs, rewrites the
erroneous Morin edition label, carries source and license notices with each
passage, and records passage-ID/text hashes. The source inventory and exclusion
register are under `data/artifacts/corpus_v4_rights_verified_draft/`.

## Source replacement rationale

| Prior material | Decision | Replacement / current state |
| --- | --- | --- |
| OSTEP chapters without passage reuse grant | Exclude from V4 full text | New Open Education Hub operating-systems prose selections are in the draft under CC BY-SA 4.0; selected file versions and hashes are in the source inventory. |
| 23 arXiv-license papers and the unlicensed Deisenroth edition | Exclude from V4 full text | Keep discovery metadata and links; seek source versions with author-granted reuse terms or licensed academic replacements. |
| Shalev-Shwartz personal-use PDF | Exclude | New Dive into Deep Learning prose selections are in the draft under CC BY-SA 4.0; selected file versions and hashes are in the source inventory. |
| Ambiguous RFC/IETF extracts | Quarantine | New Bonaventure networking PDF is in the draft under its PDF's CC BY 3.0 notice; retain RFC metadata/links only until TLP obligations are checked. |
| Morin incorrectly labeled Python | Include exact pinned pseudocode edition 0.1Gβ | The publisher's site links CC BY 2.5 Canada; correct V4 title and notice. |
| RISC-V license previously unattached to artifact | Include exact pinned 20240411 PDF | PDF itself states CC BY 4.0; retain author citation. |
| Levin license previously unactioned | Include exact pinned third-edition PDF | PDF itself states CC BY-SA 4.0; extracted passages must carry adaptation and ShareAlike notices. |
| NIST FIPS 197 and SP 800-218 | Exclude from the globally distributable V4 draft | The available NIST statements establish US copyright status only. OWASP cryptographic-storage prose and MIT-licensed Twelve-Factor App prose replace the affected security and software-engineering selections. |
| Operating-systems TLB explanation | Add a narrowly scoped selection after the exposed development query returned no OS passage in its top five | Carl Burch's November 2012 *Principles of Virtual Memory* page explicitly licenses the work CC BY-SA 3.0 US. Five paragraphs from section 3.1 are pinned by exact HTML hash; figures are excluded. |

The local draft now covers all twelve declared domains with 15 source records
and 5,609 passages (SHA-256 `9c2645794f485d6ab27acdc31db05953fbd37604cc599f2b0f9aa3e23d7f5b99`). Its eight new source records are pinned selections from
[Dive into Deep Learning](https://d2l.ai/),
[OpenIntro Statistics](https://www.openintro.org/go/?id=license),
[Open Education Hub Operating Systems](https://open-education-hub.github.io/operating-systems/),
Bonaventure's *Computer Networking: Principles, Protocols and Practice*, and
Burke's *Theory of Computation Lecture Notes*, [OWASP Cheat Sheet Series](https://owasp.org/www-project-cheat-sheets/), [The Twelve-Factor App](https://12factor.net/), and [Carl Burch's virtual-memory text](https://www.cburch.com/books/vm/index.html). The exact source versions,
selected files, hashes, license evidence, and attribution notices are recorded
in `source_inventory.json`. This is **domain coverage in a local draft**, not
approval to stage: source extraction quality and third-party exceptions still
need review, and the runtime must display each source's required attribution
and license notice. The manifest remains
`DRAFT_INCOMPLETE_NOT_FOR_STAGING`.
The new PDF extraction omits identified front matter, bibliography, indexes,
and exercise-solution appendices. It still needs passage-level quality review.

The refreshed source status is `D14_10_V4_SOURCE_VALIDATION_STATUS_NEW_V2.json`:
13 of 15 source records match exact locally pinned artifacts or all pinned
component files. PostgreSQL and SQLite retain aggregate artifact hashes that
cannot be reproduced from the available component files. All 15 still require
passage-level third-party and extraction review. Automated quality triage
reported 89 corrupt-character, 310 likely truncated-end, 69 math-delimiter,
and 24 table-of-contents flags across the current draft; these are overlapping
heuristic counts, not human judgments. The exposed eight-query lexical trace
for this exact corpus is `eight_query_dev_retrieval_NEW_V2.json`: the OS query
now has one target-domain passage in the top five, compared with zero before
the focused addition. Domain matching alone does not establish semantic support.

The Hugging Face account `Prataykarali` is authenticated locally, but no
passage upload was made. The existing `Library_books` mirror includes sources
whose reuse rights remain unresolved in the D14.9 audit. Additional dataset
uploads require a separately identified rights-cleared target, extraction
review, and the applicable per-source attribution and ShareAlike notices.

The hosted V2 object remains in the private bucket at
`d10-s4/93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52.jsonl`.
The hosted V3 object remains at
`d14/6fe7f4d8cc27a91ebbf2e86c55267a661adf36f81425ed0cb7ab17c5f7ec4ffc.jsonl.gz`.
The V2 object is still the active runtime corpus per the earlier readiness
response. Its per-document rights audit is pending retrieval of the exact
object; its broad `open-access` label cannot establish reuse rights.

## Access observation, 28 November 2026

The signed-in Supabase browser session can open project
`edokbtmhztkhndmxetpy` and its private bucket. The Codex Supabase connector
still does not list that project, so connector administration is unavailable.
The protected Vercel staging URL opens in the browser, and the Archipelago
chat shows a genuine `sigirguest` application session. No authenticated B6
retrieval or reader test was run: the active V2 rights inventory remains
unverified and the V4 draft is not staged. Readiness and suggestions remain
on different corpus identities as recorded above.
