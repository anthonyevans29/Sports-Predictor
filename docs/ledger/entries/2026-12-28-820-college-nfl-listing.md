**2026-12-28 — #1072: the one college listing that names NFL teams, its team rows by day; refused as built, nothing written (ARCHITECT 2026-12-28 07:49 ET, addendum 820 item 1(b)). A record alone: no code, no stored row. DEV 4 (Lane D), #0000.**
- **The order, addendum 820 item 1(b), verbatim:**
  > (b) DEV 4 — the one listing the college match sync refuses each day for its NFL-member teams named our team
  >     rows 1089 and 1065 on Saturday and on Sunday, and names 1076 and 1066 today. Refused as built, nothing
  >     written, the count still 1. Log it attributed in BACKLOG, by our row ids alone, and say in your report
  >     which Issue holds it. Nothing else is ordered on it.
- **The Issue that holds it is #1072** (comment 8151248437): the finding on this same listing, from which match 66178 was created.
- **The team rows it named, by day:** 2026-11-22, 1089 and 1084, stored as match 66178 (445 item 3(a)); 11-23, 1067 and 1065 (451 item 4(b)); 11-30, 1092 and 1075, and 12-01, 1089 and 1068 (617 item 2(b)); 12-19, 1089 and 1068, and 12-20, 1083 and 1079 (735 item 4(c)); 12-26 and 12-27, 1089 and 1065, and 12-28, 1076 and 1066 (820 item 1(b)). Nine days, seven different pairs.
- **The cause on record is the provider's** (500 item 1(c), read by id): "the same game id served one NFL game when we stored it and serves another NFL game today." Why the pair changes from day to day is not known, and no read of the provider is ordered for it.
- **Nothing is written, and no stored game is touched.** 500 Q9's refusal stands before every write of the listing. It could only mark a stored row that holds the listing's id, and none does: match 66178 left the laptop on 2026-12-11 (705 item 1), and 781 item 2(a) says "no stored game holds" the listing.
- **What did not change:** no code, model, gate, bar, export, Desk call or stored row. Refs #1072, #1108.
