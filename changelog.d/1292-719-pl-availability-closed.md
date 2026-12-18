## 2026-12-15 (#1292: 719-pl-availability-closed — lane pl-availability: the one read done on 2026-12-15 and the lane closed with its ruling, REJECT (ARCHITECT 2026-12-15, addendum 719 item 5; 721 item 7))
- **docs/roadmap.json, lane pl-availability:** the step "the one read and the verdict" (due 2026-12-15) is done on 2026-12-15. Its receipt is addendum 719 item 1, verbatim and whole.
- The lane's state is "closed", by the file's fourth rule ("A lane a ruling ends stays in the file, its state closed, with the ruling").
- live_needs begins with 719 item 3(d)'s ruling words, verbatim. The earlier text is kept after them, as the closed lanes mlb-pitchers and nfl-v2 carry theirs (721 item 7).
- earliest_live stays null; no date moves; no other lane changes.
- **tests/test_pl_availability.py:** the lane's pin is renamed `test_the_roadmap_lane_validates_and_is_closed`. It now holds the closed state, the step done with its receipt, no next step, and the ruling at the head of live_needs.
- No bar and no held timer moves. Refs #754.
