**2026-12-31 — #322: lane leagues, the step "ELC's confirmation" moves from 2026-12-31 to 2027-01-02, by its moved line (ARCHITECT 2026-12-31 08:02 ET, addendum 839 item 2(f) and (g)). A roadmap record alone. DEV 3 (Lane C), #1414.**
- **The order, addendum 839 item 2(f) and (g), verbatim:**
  > (f) MOVED LINE, lane leagues, the step "ELC's confirmation": its due goes from 2026-12-31 to 2027-01-02.
  >     Why: today's preflight counts 49 of the 60 final on the host's copy; Tuesday's eleven are made final
  >     there by Friday's chain of 2027-01-01 14:00Z, so the first sitting whose copy can hold them is
  >     Saturday's, which the operator has taken. Its text and its owner are unchanged, and it is not marked
  >     done.
  > (g) DEV 3 — one roadmap PR and nothing else in it: that step's due with its moved line, quoting (f). A
  >     reviewable head by today 15:00 ET; it merges with Friday's morning. Friday's morning console may print
  >     the step as overdue once, and that is expected. This is the slip that 833 item 4(d) named.
- **docs/roadmap.json:** that step's due, and the lane's fourth moved line, which names the step word for word and quotes (f) whole. Nothing else in the file changes, and no other date moves.
- **What the roadmap prints:** overdue 0 on 2027-01-01 and on 2027-01-02. If the step is not marked done by then, 2027-01-03 prints it overdue by a day.
- **Tests:** tests/test_roadmap_685_elc_confirmation.py pinned the old date; it now pins the new one, and one new test reads the moved line and shows that the check fails without it. Four other test files pinned the lane's count of moved lines at three; they now say four and name the fourth.
- **What did not change:** no code, model, bar, export, Desk call or timer. No figure was computed on any ELC game: the fence stands until the confirmation is recorded (685 item 3(c), 839 item 2(h)). Refs #322.
