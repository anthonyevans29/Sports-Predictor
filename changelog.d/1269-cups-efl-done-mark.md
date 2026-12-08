## 2026-12-08 (#1269: cups-efl-done-mark — lane cups: EFL Step A done-marked on 2026-10-27, one architect step appended, two live_needs sentences reworded (ARCHITECT 2026-12-08, addendum 677 item 2 Q3; addendum 678 item 5))
- **docs/roadmap.json, lane cups:** EFL Step A is done on 2026-10-27; its receipt is #106 comment 6453014863 and 677 item 2 Q3, which corrects 200 item 4(b). Its due (2026-12-15) and the moved line of 2026-11-01 stay as written.
- **One step appended (678 item 5):** owner architect, due 2027-06-15, in the ruling's words. It covers what happens after the 2026/27 season: a cup candidate on the harness of a soccer candidate that has passed its own bar, or the lane closed. The lane stays "to declare".
- **live_needs:** "EFL Step A (12-15) gates nothing" becomes "EFL Step A (done 2026-10-27) gated nothing". The one way back now names the next soccer candidate that passes its own bar (677 item 2 Q1), no longer soccer-v23.
- **tests/test_roadmap.py:** one pin finds EFL Step A by its words, not as the lane's last step; its assertions are unchanged.
- No bar, no held timer and no date the roadmap holds moves. Refs #106.
