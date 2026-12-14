**2026-12-14 — desk-no-side-shadow-v1's receipt built: scripts/pl_no_side_shadow_receipt.py, read-only and unstaked, from the sibling pl_positive_edge_receipt's readers (ARCHITECT 2026-12-14 17:10 ET, addendum 716 item 5; #1287). DEV 2 (Lane B).**
- **The order, in part (addendum 716 item 5), verbatim:**

  > 5. DEV 2: THE BUILD, one read-only PR. scripts/pl_no_side_shadow_receipt.py, the sibling of
  >    scripts/pl_positive_edge_receipt.py, built from that script's readers and not beside them.
  >    (a) The database first; --db on a copy opened mode=ro with immutable=1 (198 item 6(ii)); the
  >        keys it reads printed with the output; cuts by kickoff for 3(b) and 3(d).
  >    (b) The counts-only form of 3(g) is the default. A read form prints the members; n, hits and
  >        the hit rate; the close-implied NO rate and its half-width; the model's mean; the mean gap;
  >        the return a unit at the close's fair NO price, before spread and fee; z with A named; and
  >        COMPUTED VERDICT by item 3.

- **What landed:** the rule of 716 item 2 and the reads of item 3, as frozen there; the counts form by default and the read form behind `--read`; the cells of 5(c); the sibling's readers reused (its `read_db` with an open session, `closing_entry`, `call_label`, `stats`), its own output unchanged.
- **Questions put on #1287 under 5(e)** (the season; what "pending" counts; rounding the 0.50; the read form's gating) and their answers: see #1287.
- **Exact verdicts:** z against 1.96 and the hits against the sum of (q + A) are compared in rational arithmetic on the close's stored prices, so "exactly 1.96 rejects" and "a tie rejects" hold as written, with no rounding; only the gap (and the 0.50, as proposed on #1287) is rounded to nine places.
- **The closing files' machine:** match ids are each machine's own, so the closing files read must be the same machine's as the database: with the host's pulled copy, the laptop's `exports/host/`. Entries of other teams are counted and printed.
- **Review before the PR:** an independent four-lens review (the rule, the sibling's refactor, the fences, the tests) with adversarial verification found no fault in the refactor. It confirmed P2s, all fixed before the PR opened: the verdict's printed figures could show a tie beside PASS; the closing files' machine was unnamed; the keys line left out the run start; a confirmation short of 60 after a gate PASS, the copy's immutable open and the after-open refusal were untested. The order of members that kick off together was put on #1287.
- **No figure on a stored game** (716 item 4(b)): the tests run on invented rows, and the first run on stored rows is the architect's block.
- Refs #1287.
