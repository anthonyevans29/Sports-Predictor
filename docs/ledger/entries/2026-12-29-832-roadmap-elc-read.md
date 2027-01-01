**2026-12-29 — #322: lane leagues, the step "ELC's confirmation" moves from 2026-12-29 to 2026-12-31, by its moved line (ARCHITECT 2026-12-29 17:19 ET, addendum 832 item 3(b) and (c)). A roadmap record alone. DEV 3 (Lane C), #1401.**
- **The order, addendum 832 item 3(b) and (c), verbatim:**
  > (b) MOVED LINE, lane leagues, the step "ELC's confirmation": its due goes from 2026-12-29 to 2026-12-31.
  >     Why: the step's text has the read on the day after the 60th game, and the read is made at the first
  >     host sitting after that game, Thu 2026-12-31, which 688 item 2(d) allows; whether the game is final
  >     with its close and its stored row is what Thursday's preflight reads. Its text and its owner are
  >     unchanged, and it is not marked done.
  > (c) DEV 3 — one roadmap PR, a reviewable head by Wed 2026-12-30 12:00 ET, and nothing else in it: that
  >     step's due with its moved line, quoting (b). Wednesday's morning console will print the step as overdue
  >     once, since the PR merges after it; that is expected and is no finding.
- **docs/roadmap.json:** that step's due, and the lane's third moved line, which names the step word for word and quotes (b) whole. Nothing else in the file changes, and no other date moves.
- **What the roadmap prints:** overdue 0 on 2026-12-30 and on 2026-12-31. If the step is not marked done by then, 2027-01-01 prints it overdue by a day.
- **Tests:** tests/test_roadmap_685_elc_confirmation.py pinned the old date; it now pins the new one, and one new test reads the moved line and shows that the check fails without it. Four other test files pinned the lane's count of moved lines at two; they now say three and name the third.
- **What did not change:** no code, model, bar, export, Desk call or timer. No figure was computed on any ELC game: the fence stands until the confirmation is recorded (685 item 3(c)). Refs #322.
