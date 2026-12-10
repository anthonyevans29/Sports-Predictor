**2026-12-10 — Lanes mlb-successor and tennis-market-only: two architect steps appended and one note added to tennis's live_needs, by the architect's ruling on DEV 4's six roadmap texts (addendum 695 items 2, 7(b) and 8). No state changes and no date moves. DEV 4 (Lane D).**
- **The order (ARCHITECT 2026-12-10 09:36 ET, addendum 695 item 8), verbatim:**

  > 8. THE ROADMAP, DEV 4: one small PR, head by Mon 2026-12-14 17:00 ET.
  >    (a) Lane mlb-successor, one step appended, owner architect, due 2027-01-05: "the architect's
  >        ruling on the feasibility read of #1231 (addendum 695 item 2)".
  >    (b) Lane tennis-market-only, one step appended, owner architect, due 2027-01-19: "Form A
  >        (#838, 7150800815 (h)): a declaration with its name, cohort, bar and interval written
  >        before any result, or a written no (addendum 695 item 7(b))". And its live_needs gains, at
  >        its end, this note and nothing else: 'NOTE (ARCHITECT 2026-12-10, addendum 695 item 8(b)):
  >        the GitHub match archive, closed by licence by 270 item 3, was reopened by the operator's
  >        decision of 2026-11-24 (addendum 518 item 2): fetched by the architect's block alone onto
  >        the laptop, nothing of it in the repo; a candidate may name it as history.'
  >    No state changes and no date moves.
  >

- **The two rulings the steps date (addendum 695), verbatim:**
  - Item 2:

  > 2. MLB. Your proposal 1 is taken: I RULE ON THE FEASIBILITY READ OF #1231 BY TUE 2027-01-05. The
  >    read's own date, 2026-12-22 12:00 ET, stands, and so does my lane declaration on #97 by
  >    2026-12-18. Since your text: the terms pages were read (688 item 7) and the operator accepted
  >    the MLB feed's notice as a known risk (689); your register says so already.
  >

  - Item 7(b):

  >    (b) ITS RULING IS MINE BY TUE 2027-01-19: a declaration with its name, cohort, bar and interval
  >        written before any result, or a written no. It says which certification makes the venue's
  >        rows the certified pot of 261 item 2(e), and its first question is what the bar is measured
  >        against: a tennis row has no home side, so the baseline a schedule gives the other sports
  >        is not there. No harness is built and nothing is computed on a tennis row before it.

- **What landed, docs/roadmap.json only:**
  - Lane mlb-successor: one step is appended after the feasibility read, owner architect, due 2027-01-05. Its words are 8(a)'s.
  - Lane tennis-market-only: one step is appended after the first PAPER record, owner architect, due 2027-01-19. Its words are 8(b)'s.
  - Lane tennis-market-only, live_needs: 8(b)'s note is appended at the end of the string, after one space. Nothing else in the string changes.
  - In both lanes, the state ("to declare"), the title, earliest_live, vs_close, every moved line and every existing step are unchanged. No other lane is touched.
- **Receipts:**
  - validate() on this head returns no error, and `python cli.py roadmap` exits 0.
  - `check-roadmap` against origin/main passes, so no existing date moves.
  - The two step texts and the note are equal to 8(a) and 8(b) after the addendum's line wraps are joined.
  - tests/test_tennis_source_probe.py pins the tennis lane's steps. It is updated to the fourth step, with pins on its text and on the note at the string's end. The 29 test files that name either lane or the roadmap pass: 1497 passed, 2 skipped.
- Refs #1231, #838.
