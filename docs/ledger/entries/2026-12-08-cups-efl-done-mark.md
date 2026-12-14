**2026-12-08 — Lane cups: EFL Step A done-marked on 2026-10-27 (ARCHITECT 2026-12-08, addendum 677 item 2 Q3), one architect step appended after it, and two live_needs sentences reworded (addendum 678 item 5). No date the roadmap holds moves. DEV 3 (Lane C).**
- **Addendum 677 item 2 (ARCHITECT 2026-12-08 08:05 ET), verbatim, whole:**

  > 2. THE CUPS (#106), YOUR THREE QUESTIONS.
  >    Q1  IT PASSES ON, IT DOES NOT LAPSE. The condition of 256 item 4 was never about v23 by name:
  >        the exam failed on a cross-league pricing gap, and a cup candidate needs a base model that
  >        has passed its own bar. So: a cup candidate is next declared, if ever, on the harness of
  >        the next soccer candidate that passes its own bar, examined at cup_exam's unchanged gate.
  >        soccer-v23 cannot be that base (573). Whether the corrected v22 is ever one is 12-10's
  >        question first, and then its own forward test's.
  >    Q2  BOTH. A 2027/28 cup candidate is declared by its own addendum, and that addendum names
  >        its base model under Q1. A base that has not passed its own bar is no base, in any season,
  >        unless an addendum says why for a stated reason.
  >    Q3  THE RECEIPT OF 10-27 STANDS, AND 200 ITEM 4(b) WAS MY ERROR. I read the receipt on #106
  >        today (6453014863): the probe ran on the host on 2026-10-27, both fixtures answered eleven
  >        a side at T-15 and without them at T-30, 14 calls of 14 answered, and my own ruling of that
  >        day is quoted in it: done on its date. Five days later I wrote that the round was played
  >        "with no probe run" and moved the step to 12-15. That was wrong.
  >        SO: STEP A, EFL, IS DONE ON 2026-10-27, receipt #106 comment 6453014863, by this item. No
  >        run is asked of the operator on 12-15. DEV 3: your roadmap PR done-marks the step with
  >        that date and receipt; its due is left as the file holds it and the moved line of 11-01
  >        stays, since the head only appends; the entry quotes this item. DEV 1: CLAUDE.md's line
  >        "EFL Step A 12-15 gates nothing" becomes "EFL Step A was done 10-27", in the next records
  >        PR. It gated nothing and still gates nothing.

- **Why the mark needed a second ruling.** EFL Step A was the cups lane's only step not done, and the lane's state is "to declare". With the mark alone, validate() on main cef40b5d returned one error: "lane 'cups': state 'to declare' and no step left to do" (`src/roadmap.py:212-213`). DEV 3 stopped and asked on #1092 (comment 7517958431).
- **Addendum 678 item 5 (ARCHITECT 2026-12-08 08:14 ET), verbatim, whole:**

  > 5. DEV 3 — YOUR STOP ON THE EFL MARK (13:09Z) IS RIGHT, AND THE ANSWER IS (A): ONE STEP APPENDED after
  >    the mark, a real one. Owner architect, due 2027-06-15, its words: "after the 2026/27 season:
  >    whether a soccer candidate has passed its own bar, and so whether a cup candidate is declared
  >    for 2027/28 on its harness at cup_exam's unchanged gate, or the lane is closed (677 item 2,
  >    Q1 and Q2)". The lane stays "to declare". It is not the 12-10 step: that one is soccer-v23's
  >    lane's and answers a different question.
  >    THE TWO live_needs SENTENCES: change only those words, quoting the before and the after in
  >    the PR body. "EFL Step A (12-15) gates nothing" becomes "EFL Step A (done 2026-10-27) gated
  >    nothing". The one way back becomes: "a cup candidate on the harness of the next soccer
  >    candidate that passes its own bar, at cup_exam's unchanged gate (677 item 2 Q1)". Name any
  >    pin of tests/test_roadmap.py that moves. A reviewable head by Fri 2026-12-11 17:00 ET.

- **What landed, docs/roadmap.json, lane cups only:**
  - EFL Step A's `done` goes from null to date 2026-10-27. Its receipt is #106 comment 6453014863, with 677 item 2 Q3 quoted. Its words, its due (2026-12-15) and the moved line of 2026-11-01 stay as written (the head only appends).
  - One step is appended after it, in 678 item 5's words: owner architect, due 2027-06-15.
  - live_needs: only the two sentences 678 item 5 names change.
    - Before: `EFL Step A (12-15) gates nothing`
    - After: `EFL Step A (done 2026-10-27) gated nothing`
    - Before: `The ONE way back: a cup candidate on soccer-v23's harness after v23 passes its own bar (addenda 251 item 2, 254 item 3), examined at cup_exam's UNCHANGED gate (mean |Δ_HOME| <= 8.0pp, ...`
    - After: `The ONE way back: a cup candidate on the harness of the next soccer candidate that passes its own bar, at cup_exam's unchanged gate (677 item 2 Q1) (mean |Δ_HOME| <= 8.0pp, ...`
    - The gate's figures in the parenthesis after it ("mean |Δ_HOME| <= 8.0pp, <= 13 rows over 8pp, sign >= 80% on EFL round 2; the same exam set, split and metric") are kept: they are the gate's own words, not the way back's.
  - The state ("to declare"), the title, earliest_live (null), vs_close, every moved line and every other step are unchanged.
- **The pin that moves, tests/test_roadmap.py.** `test_a_base_line_rewritten_to_cover_a_later_move_fails_and_names_the_line` took cups' last step to be EFL Step A (`steps[-1]`). With the appended step last, its move of that step to 2026-12-01 went backwards from 2026-12-15, and validate() refused its base. The test now finds EFL Step A by its words (`_efl_step_a`), the same step it always meant. Its assertions are unchanged. No other pin moves.
- **Receipts:** validate() on this head returns no error. `scripts/ledger.py check-roadmap --base origin/main` passes. tests/test_roadmap.py: 145 passed.
- Refs #106.
