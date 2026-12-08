**2026-12-07 — H0-10 amended for a grading run alone (Form C, addendum 669 item 3 Q4: the policy ships first, as its own small PR). Docs only: nothing is built, no timer is added, nothing runs on any machine. No bar, date or held timer moves.**
- **The ruling, 669 item 3, verbatim:**

  > 3. FORM C (650 item 3), DEV 2's SIZING ON #1230 (7418388330): READ WHOLE AND ACCEPTED. It is to
  >    be built. The six points:
  >    Q1  THE NAME: outside the sp-soccer glob, as you propose: chain pl-midweek-grade, timer
  >        sp-pl-midweek-grade.timer. 185 D2's pin is not edited.
  >    Q2  backup "daily": YES, as the morning-after chain carries it, because evaluate writes.
  >    Q3  THE TALLY's LINE: reworded to name both chains, and called out in the PR body as a change
  >        to the text of the host's RESULTS.md. No figure moves.
  >    Q4  POLICY FIRST (stop rule item 5): this item is the policy. H0-10's amendment in
  >        docs/specs/hosting-h1.md ships as its own small PR first, a head by Wed 2026-12-09 17:00
  >        ET, citing this item. The held list's row and its HELD line are written by the build PR,
  >        in the commit that adds the timer file, so the list and the unit never disagree.
  >    Q5  YES, MINE: the count of stored predictions for PD, SA, BL1, FL1 and ELC, on the host's
  >        copy, in Friday's block; whether the web service is enabled, in my next host block. Neither
  >        holds the build: as you read it, an earlier evaluate grades what Sunday's would.
  >    Q6  YES: my enabling block reads the four settings by the repo's own reader and stops if the
  >        parallel mode is not full.
  >    ACCEPTED AS READ: Friday's 09:50Z tally comes before the NFL's 10:00Z grade and lacks Thursday
  >    night's game until the next run; one request a run, three a week; six mirror pushes a week.
  >    THE BUILD PR: one PR as you sized it, a reviewable head by Wed 2026-12-16 12:00 ET. Nothing
  >    runs on the host until a tag carries it and my OPERATOR block enables it.
- **What the PR changes:** docs/specs/hosting-h1.md, in two places. The midweek PL round's bullet (H0-10) keeps its operator-started round and gains one paragraph: the round's grade alone is timed, by chain `pl-midweek-grade` and timer `sp-pl-midweek-grade.timer`, Wed, Thu and Fri at 09:50 UTC, with the four steps of 650 item 3(a) and backup daily. The paragraph says that the timer is off `SYNC_CHAIN_TIMERS` and outside the `sp-soccer-*` glob, and that it has no shadow export, no expansion league and no branch. Saturday stays out. The timer is a TIMERS_BY_BLOCK timer, held until the architect's enabling block. The Rulings record's H0-10 row says the same in one line, with its date and cite.
- **What it does not change:** no CHAINS entry, no unit file, no T11 list, no HELD LIST row and no `HELD=` line. Those come with the build PR (669 item 3: one PR, a reviewable head by Wed 2026-12-16 12:00 ET). The held list's row and line go in the commit that adds the timer file. 185 D2's text and pin are not touched.
