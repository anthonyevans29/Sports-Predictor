**2026-12-28 — #838: lane tennis-market-only, the step "the first PAPER record" moves from 2026-12-28 to 2027-01-11, by its moved line (ARCHITECT 2026-12-28 08:08 ET, addendum 821 item 3(e) and (f)). A roadmap record alone. DEV 4 (Lane D), #0000.**
- **The order, addendum 821 item 3(c), (e) and (f), verbatim:**
  > (c) NOTHING IS LOST BY IT. This morning's laptop console reads no open market in KXATPMATCH and none in
  >     KXWTAMATCH. By the ATP's published 2027 calendar, as I read it today, its first tournaments after the
  >     United Cup begin on Mon 2027-01-04; the United Cup, from 01-01, is its own series and out of scope (269
  >     item 2).
  > (e) MOVED LINE, lane tennis-market-only, the step "the first PAPER record": its due goes from 2026-12-28 to
  >     2027-01-11. This amends 756 item 2(d)'s sentence that the step does not move. Why: the step is done by
  >     the first event of either series that the chain captures, and on its date the venue lists none open and
  >     the host's chain is not yet enabled. Its text and its owner are unchanged, and it is not marked done.
  > (f) DEV 4 — one roadmap PR today, a head by 17:00 ET, and nothing else in it: that step's due with its
  >     moved line, quoting (e) and (c). I read it when its CI is in, so that Tuesday's morning console prints
  >     overdue 0.
- **docs/roadmap.json:** that step's due, and the lane's first moved line, which names the step word for word and quotes (c) and (e) whole. Nothing else in the file changes, and no other date moves.
- **Read at both dates:** the roadmap's report counts overdue 0 on 2026-12-28 and on 2026-12-29.
- **Tests:** the lane's test in tests/test_tennis_source_probe.py pinned the old date and an empty moved list; it now pins the new date and the one move. One new test in tests/test_roadmap.py reads the moved line, and shows that the check fails without it.
- **What did not change:** no code, model, gate, bar, export, Desk call or timer. sp-tennis-daily.timer stays on THE HELD LIST (821 item 3(d)). Refs #838.
