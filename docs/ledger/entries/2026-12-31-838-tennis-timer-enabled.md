**2026-12-31 — #838: the tennis timer is on, on the host, and off THE HELD LIST, which names no timer; 25 enabled (ARCHITECT 2026-12-31 07:23 ET, addendum 838 item 2). The runbook, three tests and the lines that called the timer off. DEV 1 (Lane A), #1419.**
- **The order, addendum 838 item 2, verbatim:**
  > 2. THE HOLD OF 288 ITEM 5 IS LIFTED, by the block it names. DEV 1 — the record now, as 834 item 5(e) and 835
  >    item 4 have it: the tennis timer off THE HELD LIST, 25 enabled, the list naming no timer until #1342 brings
  >    its template; the three tests of tests/test_hold_search_recipe.py changed in that same record. It changes
  >    tests, so it is its own PR and I read it before it merges. DEV 4 — when it is on main, merge main into
  >    #1342 and into #1343 and give the heads.
- **As addendum 834 item 5(e) (ARCHITECT 2026-12-30 13:21 ET) has it, verbatim:**
  >    (e) AFTER ITS CONSOLE IS READ, and not before: DEV 1 records the timer off THE HELD LIST, with 25 enabled.
  >        The list then names no timer until #1342 brings the lane's sp-inferred template; DEV 4's #1342 and
  >        #1343 take that count. The first PAPER record's due stays 2027-01-11.
- **And addendum 835 item 4 (ARCHITECT 2026-12-30 17:01 ET), verbatim:**
  > 4. DEV 4 and DEV 1 — THE HELD LIST (834 item 5(e)), DEV 4's report of 18:38Z. The order is as DEV 4 gives it:
  >    my read of the tennis block's console; then DEV 1's record on main; then DEV 4 merges main into #1342 and
  >    into #1343 and gives the new heads. DEV 1: the three tests of tests/test_hold_search_recipe.py that do not
  >    allow a list naming no timer change in that same record, each with 834 item 5(e) quoted beside it, and
  >    nothing before I have read the console. DEV 4: your trial of your other five on #1394 and #1395 is heard,
  >    and so is item 5 of your report.
- **docs/specs/hosting-h1.md:** the timer's row leaves THE HELD LIST and stands under Lifted with 838 items 1(d), 1(e) and 2 and 834 item 5(e) quoted. The table says *(none)*, the set check's line reads `HELD=""`, and the enabled timers read 25. The Schedule row, T11's paragraph and the timer's recipe say it is enabled. The timer keeps its class, `TIMERS_BY_BLOCK` (356 item 2). 332 item 2(b)'s sentence on this block carries its amendment (834 item 5(c)).
- **The set check with no timer held:** run as the runbook has it, against a stand-in for systemctl, it passes with every listed timer active, prints no `held` line, and fails with one missing. The recipe's commands did not change, only the names on its `HELD=` line.
- **tests/test_hold_search_recipe.py, the three tests of 835 item 4,** each with 834 item 5(e) beside it:
  - the marking of a held timer is read on a copy of the runbook that holds the tennis timer, so it stays tested while the list names none; the runbook as it stands prints the timer plain;
  - the line and the table still name the same timers, and may both name none, which the table then says in its one row;
  - in what the search prints, the timers marked are the held ones and no other.
- **CLAUDE.md, README.md, docs/CLI.md and docs/SOURCES.md:** the lines that called the timer held, or its enabling still to come, say it is enabled, with 838 cited.
- **What did not change:** no code, unit file, chain, model, gate, bar, export, Desk call or roadmap date. The roadmap's step, the first PAPER record, is marked by DEV 4 on the architect's read (838 item 4). Refs #838.
