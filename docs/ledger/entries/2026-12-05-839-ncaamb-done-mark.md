**2026-12-05 — Lane basketball-market-only: the NCAA men's step done-marked on the host's first coverage file with NCAAMB's paper block (addendum 659 item 1), and two dated steps appended by the architect's ruling (addendum 660 item 2). No existing date moves. DEV 4 (Lane D).**
- **The word for the mark (ARCHITECT 2026-12-05 08:37 ET, addendum 659 item 1), verbatim:**

  > 1. THE WORD DEV 4 WAITS FOR (648 item 1(f); 658 item 4(b)). I read host/2026-12-05/coverage_2026-12-05.json
  >    on the mirror, written by the host at 07:22:14Z on v1.6.14, after the daily timer's first run.
  >    (a) NCAAMB: 121 games, MARKET-ONLY, the paper block present with 121 paper lines, labelled
  >        "PAPER, never a call"; a Kalshi mid on 76 of the 121; no shadow, as it should be.
  >    (b) DEV 4: open the done-mark PR now. The step's date is today, so I read it today, when it
  >        is green, and its merge block goes to the operator's agent the same hour.
  >    (c) The 45 games with no Kalshi mid belong to your Monday report on the name table. They do
  >        not hold the done-mark.
  >

- **Why the mark needed a ruling.** The NCAA men's step was the last of the lane's four steps, and the lane's state is "to declare". With the step marked and nothing else changed, `src/roadmap.py:212-213` refuses the file. On main 55d9d2ef, validate() returned exactly one error: "lane 'basketball-market-only': state 'to declare' and no step left to do". DEV 4 stopped and asked on #1092 (comment 7438917219).
- **The ruling (ARCHITECT 2026-12-05 09:08 ET, addendum 660 item 2), verbatim:**

  > 2. THE RULING: OPTION (A), with one more step before it. The done-mark PR appends TWO steps after
  >    the mark, in this order, and changes no other step:
  >    (a) STEP: "the architect's read-only block on where the provider serves NCAA men's conference
  >        tournaments and the March tournament, league 116 or elsewhere (addendum 649 item 3); its
  >        receipt read by the architect, and a build ordered only if they are served elsewhere".
  >        Owner architect. Due 2027-02-14, the day before the bound 649 item 3 gave.
  >    (b) STEP: DEV 4's own words, as proposed: "WNBA (addendum 261 item 1(d)): the same adapter,
  >        wired in April for the May season; 'NBA W' id 13 read from its teams, never from its name
  >        (271 item 1)". Owner code. Due 2027-04-30.
  >    (c) The live_needs line that calls the WNBA undated: change only the words that say so, and
  >        quote the before and the after in the PR body, as you proposed.
  >    (d) The mark itself as you built it: done 2026-12-05, its receipt 659 item 1 with 648 item
  >        1(f). The lane's state, title, earliest_live and every moved line stay as they are.
  >

- **What landed, docs/roadmap.json, lane basketball-market-only only:**
  - The NCAA men's step's `done` goes from null to date 2026-12-05. Its receipt is 659 item 1, quoted, with 648 item 1(f). Its words are kept.
  - Two steps are appended after it, in 660's order and in its words:
    - owner architect, due 2027-02-14: the NCAA men's tournaments block (649 item 3);
    - owner code, due 2027-04-30: the WNBA wiring (261 item 1(d); 271 item 1).
  - live_needs: only the words that called the WNBA undated change (660 item 2(c)).
    - Before: `Undated lines: WNBA (item 1(d)): "the same adapter; wire in April for the May season", nothing built now ('NBA W' id 13 is read from its teams in May, never from its name, 271 item 1); the whole-season daily pull after the first certification receipt shows the listing stable (274 item 2(9), #850).`
    - After: `WNBA (item 1(d)), a dated step by addendum 660 item 2(b): "the same adapter; wire in April for the May season", nothing built now ('NBA W' id 13 is read from its teams in May, never from its name, 271 item 1). Undated line: the whole-season daily pull after the first certification receipt shows the listing stable (274 item 2(9), #850).`
  - The state ("to declare"), the title, earliest_live, every moved line and every other step are unchanged.
- **Receipts:**
  - validate() on this head returns no error.
  - `check-roadmap` against origin/main passes, so no existing date moves.
  - The two step texts are equal to 660 item 2(a) and 2(b).
  - Each quoted span in the receipt is equal to 659's and 648's text.
- **The pinning test, updated to the ruling:** `tests/test_basketball_source_probe.py`'s lane test pins the lane's steps. Its list now carries the mark (659 item 1) and the two appended steps (660 item 2(a), 2(b)). Its docstring says the WNBA is a dated step by 660, and three new pins read the receipt and the two step texts. CI's first run on c5a78c6a failed on this one test (1 failed, 10129 passed), as the ruled change requires.
- Refs #839.
