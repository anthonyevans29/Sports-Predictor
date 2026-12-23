**2026-12-23 — The thin-close rule's display, 650 item 1(f)'s second small PR: the Cockpit tags a PASS of kind `thin_close` "thin close" and counts it on its own in the Desk summary, and the window card's pager prints it "PASS thin-close" (ARCHITECT 2026-12-04 09:36 ET, addendum 650 item 1(f); dated by 2026-12-23 addendum 767 item 6). PR #1364. DEV 2 (Lane B).**
- **The order, verbatim:**

  > 650 item 1(f): "THE PR IS THE RULE ALONE (the stop rule's item 5): its switch OFF in base_v11, the golden
  > unmoved, its own desk_meta flag, its rescore verdict and counter, its tests. A reviewable head by Wed
  > 2026-12-16 12:00 ET. The Cockpit's tag and count and the window card's label follow as a second small PR."
  > 650 item 1(h): "THE PHONE PAGE is unchanged. A call the rule turns already reads as a PASS that was a call."
  > 767 item 6: "ONE DATE: 650 item 1(f)'s second small PR, the Cockpit's tag and count and the window card's label
  > for a row the rule turned, takes a reviewable head by Wed 2027-01-06 12:00 ET. The tag that carries the switch
  > does not wait for it: until it lands a turned row reads as a PASS, which it is."

- **What changed:**
  - `tools/cockpit.html`: `passKindTag` labels `thin_close` "thin close"; `passSummary` counts it on its own and subtracts it from "other"; `policy()` counts the file's kind into `passThinClose` and passes it to the summary. The pattern is 305's (309 item 5(b): "`passKindTag` labels `exec_non_positive` ("exec ≤ 0"); `passSummary` counts the kind on its own"). A turned row is a no-call (`_no_call`: edge null, units 0, no order, exec block or value shadow), so its edge and units read "—" and it is never claimed. It is not greyed, as exec ≤ 0 is not. `COCKPIT_BUILD` is this PR's.
  - `deploy/hosting/sp_window_page.py`: `_call_text` maps `thin_close` to "PASS thin-close", beside "PASS no-ref", "PASS floor" and "PASS market-only". Every call text goes through it: the row, the delta, the digest. The docstring has a THE THIN CLOSE paragraph.
  - Tests: two new files, both arms of the switch set by the test (never its shipped value, which #1358 changes); two summary-call pins updated.
- **Code's readings, put to the architect in the PR body:**
  - "The window card's label" is the pager's `_call_text`, where 473 item 3(c)'s label went and where a turned row reads a bare "PASS" today, as 767 item 6 says. The Cockpit's Next-24h table shows no Desk call at all, so it is not touched. "The phone page" of 650 item 1(h) is the closing run's page, whose line already reads "PASS · was PLAY".
  - The words are not ruled: "thin close" on the Cockpit (its tags are spaced; the rescore's verdict word), "thin-close" on the pager (its words are hyphenated). Neither says "thin reference", which is already the no-reference class's reason.
  - No help line, greying, Card view or Next-24h change: 650 and 767 order the tag, the count and the label alone (747 item 1(c)).
- **Unchanged:** the Desk, its switch and every call; the exports; window.py (it already copies `pass_kind`); closing.py's page; bulletin.py. Refs #1186.
