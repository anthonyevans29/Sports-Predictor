**2026-12-15 — desk-no-side-shadow-v1's receipt built: scripts/pl_no_side_shadow_receipt.py, read-only and unstaked, from the sibling pl_positive_edge_receipt's readers (ARCHITECT 2026-12-14 17:10 ET, addendum 716 item 5; #1287). DEV 2 (Lane B).**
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
- **Five questions put on #1287 under 5(e), answered by addendum 717 item 3 (ARCHITECT 2026-12-14 20:39 ET), verbatim (whole):**

  > 3. DEV 2, #1287: YOUR FIVE QUESTIONS AND YOUR TWO CHANGES. Each answer completes 716 before any
  >    figure of the cohort exists. None changes a constant or a mark.
  >    Q1, THE SEASON: yes. The stored season "2026/27", by one optional season argument on the
  >        sibling's reader, the sibling's own output unchanged. A read whose number is not reached by
  >        the season's last graded game stays at counts only, with no verdict, and I rule then.
  >    Q2, PENDING: both readings, as two lines. (i) What the read still needs: 30 less n, or 60 less
  >        n. (ii) One count line, so that a read cannot be short without saying so: of the stored PL
  >        2026/27 matches inside the read's kickoff cut, how many have a graded row and how many
  >        have none, the latter by their stored status. It reads no price and no prediction of an
  >        ungraded match.
  >    Q3, THE 0.50: yes. The model's probability of the side is rounded to nine places before "0.50
  >        or less", as the gap is before its own line.
  >    Q4, THE READ FORM: yes, to each of its four lines as you wrote them.
  >    YOUR FOUR STATED READINGS: yes to each. A row without its three probabilities is left out and
  >        counted; the tie is checked before 2(d)'s line; the database is the only source of rows;
  >        the availability arm beside the published probabilities is never read, and a test says so.
  >    Q5, THE ORDER INSIDE ONE KICKOFF: kickoff, then the match id of the database read. An id is
  >        a storage order, and all 380 of the season's were stored before this rule existed, so no
  >        figure of the cohort can have chosen it. Print the rule on the CUTS line. Not the whole
  >        slot: 30 and 60 are the declared numbers.
  >    CHANGE (1), THE EXACT COMPARISON: accepted. The gate: d greater than 0 and d squared greater
  >        than 3.8416 times the sum of q(1 - q), with d the hits less the sum of (q + A). The
  >        confirmation: hits greater than the sum of (q + A). That is 716 item 3 without a rounding
  >        I never wrote.
  >    CHANGE (2), THE CLOSING FILES OF THE DATABASE'S OWN MACHINE: accepted as you state it. The PR
  >        body names the two arguments and I read the pairing there.
  >    A GAP OF MINE IN 716, CLOSED HERE: item 3(d) did not name the confirmation's database. It is the
  >        gate read's source: the newest pulled copy of the host's database on the laptop at the read.
  >    Open the PR when it is ready; the head date stands. 716 item 4(b) stands: nothing is run on a
  >    stored game, the counts form included, before my block.

- **What the answers changed in the build:** the season (Match.season "2026/27") through the sibling's `read_db`, whose new `season` argument defaults to every season so its own output is unchanged; Q2's second line, the stored matches of each cut with a graded row and without, by stored status, reading a match's id, kickoff, status, season and competition only; 3(d)'s database named in the docstring and docs/CLI.md. Q3, Q4, Q5 and the two changes were already built as proposed.
- **Exact verdicts:** z against 1.96 and the hits against the sum of (q + A) are compared in rational arithmetic on the close's stored prices, so "exactly 1.96 rejects" and "a tie rejects" hold as written, with no rounding; only the gap and the 0.50 (717 item 3 Q3) are rounded to nine places. Accepted by 717 item 3, change (1).
- **The closing files' machine:** match ids are each machine's own, so the closing files read must be the same machine's as the database: with the host's pulled copy, the laptop's `exports/host/`. Entries of other teams are counted and printed. Accepted by 717 item 3, change (2).
- **Review before the PR:** an independent four-lens review (the rule, the sibling's refactor, the fences, the tests) with adversarial verification found no fault in the refactor. It confirmed P2s, all fixed before the PR opened: the verdict's printed figures could show a tie beside PASS; the closing files' machine was unnamed; the keys line left out the run start; a confirmation short of 60 after a gate PASS, the copy's immutable open and the after-open refusal were untested. The order of members that kick off together was put on #1287 as Q5 and ruled by 717 item 3.
- **No figure on a stored game** (716 item 4(b)): the tests run on invented rows, and the first run on stored rows is the architect's block.
- Refs #1287.
