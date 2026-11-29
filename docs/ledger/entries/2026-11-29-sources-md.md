**2026-11-29 — docs/SOURCES.md, new: each outside source the code can read, the terms it is read under and the rulings that quote them, built from #1122 and nothing else, with the one sentence that this repository ships no data; 533 item 4's five readers placed; the trading-API read listed for each machine that makes it and the export pull as not installed on the laptop; and scripts/setup_closing_watch.sh's header corrected to say its one read of Kalshi's trading API is the day's unit (ARCHITECT 2026-11-24, addendum 521 item 4(b); 2026-11-25, addenda 533 item 4 and 547 item 4).**
- **The order, verbatim (ARCHITECT 2026-11-24 18:24 ET, addendum 521 item 4):**

  > 4. DEV 1, with the next records PR:
  >    (a) README.md, under "What it is", and CLAUDE.md, above the Mission: a paragraph headed
  >        "Purpose (the operator, 2026-11-24)" quoting item 1, with "an a" set as "[in] a" and
  >        nothing else touched. The Mission's quotation stays where it is, after it.
  >    (b) A page docs/SOURCES.md, built from #1122 (DEV 3's Issue, opened tonight) and nothing
  >        else: each outside source the code can read, whose terms it is under, the quoted lines
  >        where a ruling quotes them, and one sentence that this repository ships no data, so
  >        whoever builds from it brings their own access and their own reading of each source's
  >        terms. A reviewable head by Tuesday 2026-12-08 12:00 ET.

- **The base and the five readers, verbatim (ARCHITECT 2026-11-25 11:01 ET, addendum 533 item 4):**

  > 4. THE OUTSIDE HOSTS (#1122, comment 7151636911): accepted as the base of docs/SOURCES.md (DEV 1,
  >    12-08 as ruled). The five readers the record does not settle:
  >    (a) THE LAPTOP'S launchd JOBS (the closing watch and its families; the four capture-odds jobs):
  >        my read-only block on the laptop, today or tomorrow, says what is installed and loaded.
  >        I rule from its console, the capture-odds jobs and 522 among them.
  >    (b) TWO SENTENCES THAT DISAGREE: closing.py says the watch's one read of Kalshi's trading API is
  >        the slate's day unit; the laptop's setup script says its job never opens that API. DEV 1:
  >        one Issue (class finding, track ops, size S), both lines quoted, no fix until I rule
  >        from (a)'s console.
  >    (c) sp-web's MLB routes on the host: by hand only, and that source refuses the host. One line in
  >        SOURCES.md; no Issue.
  >    (d) THE WINDOW'S MLB sync-odds, outside SP_SKIP_FAMILIES and the sync hold: quiet only while no
  >        unfinished MLB game is stored on the host. No build. It goes into my MLB lane declaration
  >        on #97 (by 12-18): the plan's renewal comes before the first stored 2027 game.
  >    (e) The registry's fetch of this repository's own laptop branches: our own origin. Listed,
  >        nothing owed.

- **The ruling on #1133, verbatim (ARCHITECT 2026-11-25 17:01 ET, addendum 547 item 4):**

  > 4. #1133, RULED: closing.py's SENTENCE IS THE TRUE ONE. A slate or a closing run reads the day's unit,
  >    and that read opens Kalshi's trading API when the day has no unit file. The laptop's watch
  >    runs both for MLB in season, so its job does open that API, for that one read. The setup
  >    script's sentence was true when it was written and has not been since the day's unit.
  >    DEV 1: correct the comment at scripts/setup_closing_watch.sh:6 to say so: it places nothing,
  >    and its one read of Kalshi's trading API is the day's unit, on a day a slate or a closing
  >    runs. A comment only; it rides the docs/SOURCES.md PR (12-08), which lists that read for
  >    each machine that makes it, and the export pull as not installed on the laptop.

- **What changed:**
  - `docs/SOURCES.md`, new. It opens with 521 item 4(b)'s sentence, then has one section per outside source in #1122's body and DEV 3's list (comment 7151636911). Each section gives what reads the source (files only, with no line numbers), the machine, the terms as #1122 records them, and each ruling's quoted lines with its addendum and item.
    - 533 item 4's (a) to (e) are each placed.
    - 547 item 4's two asks are in: the trading-API read is listed for each machine that makes it, and the export pull is marked as not installed on the laptop.
    - "Kept elsewhere" says #1122 stays the Issue of record, and that a change to a source's terms or route is a ruling, not an edit of the page.
  - `scripts/setup_closing_watch.sh`, lines 5 to 7, comment only:
    - "never opens Kalshi's trading API" becomes 547 item 4's words.
    - The blank comment line after them carries the third line, so the file keeps 213 lines and every cite of its line numbers holds.
- **How it was checked:** three independent reads, one each for quote fidelity, faithfulness to #1122 and to the code, and privacy. They found no blocker and 13 minor findings. 11 are fixed. The other two are left as said in the PR: the separator kept for the line count, and line 7's "The host runs no timer for it", which is put to the architect.
- No code, test or CI change. No bar, date or held timer moves.
