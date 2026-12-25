## 2026-12-22 (#1336: nfl-tally-logloss-line — The tally's NFL "Mean log-loss" line says its n and its tie convention)
- **src/walters/export.py (results-tally, the NFL section):** the "Mean log-loss" line gains its n and the words "every graded game; a tie scored as a home loss, the gate's convention; the vs-close line leaves ties out" (ARCHITECT 2026-12-22, addendum 752 item 7(a)). The number is unchanged and no other line moves.
- **tests/test_1335_nfl_tally_logloss_line.py:** the line pinned whole on the real grade, with a tie among its games.
- Nothing parses the line. No model, gate, bar, call or export row changes. Refs #1335.
