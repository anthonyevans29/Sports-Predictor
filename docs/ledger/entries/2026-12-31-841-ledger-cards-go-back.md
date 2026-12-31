**2026-12-31 — #1405: a card goes back when what moved it ends: a PR closed unmerged, a closing line edited out, a merge without the limitation's phrase; and a reopened Issue's card leaves Done (ARCHITECT 2026-12-31 09:14 ET, addendum 841 item 3(a)). The ledger's script, its taxonomy file, its tests and its doc. DEV 1 (Lane A), #1420.**
- **The order, addendum 841 item 3(a), verbatim:**
  > 3. #1405 RULED (836 item 5(b); DEV 1's three questions on the Issue).
  >    (a) Q1: (A) AND (B). The two cards by the operator's hand now. And DEV 1 — one small PR: scripts/ledger.py,
  >        its tests and the doc's table of events. A PR closed without merging returns each card it had moved, to
  >        Queue, or to Waiting on condition for a limitation, only where the card still reads In progress and no
  >        other open PR declares the same Issue. A reopened Issue's card leaves Done the same way. Both further
  >        forms go in it: a PR edited so that its closing line is gone, and a merge against a limitation without
  >        the rule's phrase, which the doc's rule 3 already says. A reviewable head by Fri 2027-01-08 12:00 ET.
  >        No app code, database or export is touched.
- **Why:** PR #632 moved #431 and #620 to In progress on 2026-10-20 and was closed without merging on 2026-10-30; the ledger did nothing. #322's card went to Done when #326 merged on 2026-10-08, the Issue was reopened the next day, and the ledger did nothing.
- **scripts/ledger.py:** `return_cards` sends each card a PR declared back to Queue, or to Waiting on condition for a limitation, only where the card reads In progress, the Issue is open and no other open PR declares it (the open PRs' bodies, read live, by the ledger's own rule for a closing line). It runs at three points: a PR closed unmerged; an edit that takes the closing line out of an open PR; a merge against a limitation without "Resolves limitation", after the merge's own closes (the `close-merged` replay runs the same code).
- **A reopened Issue:** a card that reads Done goes to Queue, or to Waiting on condition for a limitation. Where an open PR declares the Issue it goes to In progress. The Issue's state is read live, and any later event on it does the same: the workflow drops a waiting run when a newer event comes, so the reopening's own run may never start. A close that the bot undoes sends the card by the same rule.
- **One hole shut on the way:** an edit to a PR that is already closed set the card to In progress again, which would undo the return for good. The move is now for an open PR only.
- **A mistyped number in a merge's closing lines** no longer stops the closes and the returns after it; the run's line says "no such Issue".
- **What the board cannot tell:** who moved a card. One the operator set to In progress by hand goes back as well when a PR that declares its Issue is closed unmerged.
- **Two limits left as they are.** A PR from a fork counts as an open PR, as the order's words have it, but a fork's run holds no board token: a card kept for such a PR is not returned when it closes. And an edit that takes the line out is lost if its run is dropped for a newer event of the same PR.
- **What it does not do:** it goes looking for no card that stands wrong today; #620 and #322 are the operator's, by hand (841 item 3(b)). Should #322 still read Done when this is on main, the next event on the Issue takes it to Queue. The saved views in the doc change in a records PR (841 item 3(c)).
- **The six views leave the taxonomy file too, by ARCHITECT 2026-12-31 09:37 ET, addendum 843 item 6, verbatim:** "Q1, the six views in the taxonomy file and the test that reads it: YES TO THE CHANGE, BUT NOT IN THE RECORDS PR. It changes a test, so it rides #1420 as one more commit, which I read." `.github/ledger/taxonomy.json` loses its "views" list, which no code read, and the taxonomy's test says that it holds none. The labels, the milestones and the board's fields are untouched.
- **docs/LEDGER.md:** the table of events only.
- **What did not change:** the workflow file, its permissions, the closing rules, the labels; no app code, database, export, model or Desk call. Refs #1405.
track:ops,class:finding,sport:all,size:S
