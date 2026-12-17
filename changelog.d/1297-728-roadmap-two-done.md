## 2026-12-17 (#1297: 728-roadmap-two-done — lanes nfl-qb and availability-record: the two steps of 2026-12-17 done on Thursday's consoles; the availability lane's line says the NBA's documents are closed by access (addendum 728 item 4(d)))
- **docs/roadmap.json:**
  - Lane nfl-qb: the quarterback agreement receipt (owner code, due 2026-12-17) is done 2026-12-17 on the console of 728 item 4(b). Its receipt quotes item 4 whole. The lane's next step is the architect's ruling on it, due 2027-02-16.
  - Lane availability-record: the NBA injury report's direct-document probe on the host (owner architect, due 2026-12-17) is done 2026-12-17 on the console of 728 item 3(b). Its receipt quotes 3(b) whole. Every step of the lane is done, and it stays live.
  - The availability lane's line: "The NBA's documents are closed by access for this season, as the index is, and no NBA feed is ordered (addendum 728 item 3(b); 553 item 2(f))." This replaces 553's sentence on the one-document probe.
  - No due, moved line, state or earliest_live changes. No other lane is touched.
- **Tests:** five tests that pinned either step as not done, the old line or the next step now pin 728. One new test pins both done marks and the line. The CLAUDE.md check accepts exactly one of two sentences, 553's or 728 item 4(e)'s, so it passes before and after DEV 1's records PR.
- No bar and no held timer moves. Refs #427, #830.
