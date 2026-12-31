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
- **One hole shut on the way:** an edit to a PR that is already closed set the card to In progress again, which would undo the return for good. The move is now for an open PR only, and the edit of one closed unmerged returns its cards instead (846 item 1(c), below).
- **A mistyped number in a merge's closing lines** no longer stops the closes and the returns after it. When they are done the run fails and names the number.
- **What the board cannot tell:** who moved a card. One the operator set to In progress by hand goes back as well when a PR that declares its Issue is closed unmerged.
- **Two limits left as they are.** A PR from a fork counts as an open PR, as the order's words have it, but a fork's run holds no board token: a card kept for such a PR is not returned when it closes. And an edit that takes the line out is lost if its run is dropped for a newer event of the same PR.
- **What it does not do:** it goes looking for no card that stands wrong today; #620 and #322 are the operator's, by hand (841 item 3(b)). Should #322 still read Done when this is on main, the next event on the Issue takes it to Queue. The saved views in the doc change in a records PR (841 item 3(c)).
- **The six views leave the taxonomy file too, by ARCHITECT 2026-12-31 09:37 ET, addendum 843 item 6, verbatim:** "Q1, the six views in the taxonomy file and the test that reads it: YES TO THE CHANGE, BUT NOT IN THE RECORDS PR. It changes a test, so it rides #1420 as one more commit, which I read." `.github/ledger/taxonomy.json` loses its "views" list, which no code read, and the taxonomy's test says that it holds none. The labels, the milestones and the board's fields are untouched.
- **The one fix round, ARCHITECT 2026-12-31 09:57 ET, addendum 846 item 1, verbatim in its three parts:**
  >    (a) THE DOC SAYS WHAT THE SCRIPT DOES. Your second thing beside the order is wider than its row: the script
  >        takes ANY open Issue's card out of Done at its next label change, edit or reopening, a card set to Done
  >        by hand included. RULED, IN WORDS: NO OPEN ISSUE's CARD RESTS IN DONE. Done means closed, and an Issue
  >        ends by its PR or by a quoted ruling (rule 2 of the ledger), never by a hand on a card. The table's row
  >        says so, and the row for a PR says that a reopened one sets In progress.
  >    (b) A MISTYPED CLOSING NUMBER AT A MERGE STILL ENDS ITS RUN RED. As built, a number that names no Issue is
  >        a word in a green run, and the red run was the only notice there was. Keep what you built it for: the
  >        later closes and the returns all finish. Then the run fails, naming the number.
  >    (c) THE PR SIDE MENDS A DROPPED RUN AS THE ISSUE SIDE DOES. An edit, then a close without merging, then
  >        another edit inside one run's length: the close's run is dropped and the card stays In progress with no
  >        open PR declaring it, which is #632's own fault again. An edit of a closed, unmerged PR runs the return
  >        for its declared numbers, under the same guards.
- **As built:** (a) the doc's table and the script's docstring; the script already did it. (b) `close_on_merge` finishes the closes and the returns, then raises with the number and what was done; the `close-merged` replay does the same. (c) an edit of a PR closed unmerged runs `return_cards` for each number it declares, and for one that the edit itself takes out, which it declared until then. A merged PR's edit returns nothing: where a merge's own run is dropped its Issues stay open, and the `close-merged` replay is the cure, as before.
- **docs/LEDGER.md:** the table of events only.
- **What did not change:** the workflow file, its permissions, the closing rules, the labels; no app code, database, export, model or Desk call. Refs #1405.
track:ops,class:finding,sport:all,size:S
