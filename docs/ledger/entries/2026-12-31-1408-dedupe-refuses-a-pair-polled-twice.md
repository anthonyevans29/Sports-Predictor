**2026-12-31 — #1408: dedupe-matches refuses a pair whose two rows both hold a line-up poll of the same kickoff, in one line and by cause (ARCHITECT 2026-12-31 09:26 ET, addendum 842 item 4(d)). DEV 3 (Lane C), #1434.**
- **The order, addendum 842 item 4(d), verbatim:**

  > (d) #1408, WHICH THIS WIDENS from the four cups to the cups and the league. STANDING UNTIL ITS CURE IS ON A
  >     TAG: nobody runs dedupe-matches with apply by hand on a soccer competition the store takes. THE CURE,
  >     DEV 3, a small PR, a reviewable head by Fri 2027-01-08 12:00 ET: a pair whose two rows both hold a poll
  >     of the same kickoff is REFUSED in one line, by cause, as the command's other refusals are; nothing of
  >     the store is re-pointed or deleted, since the store only appends; with its test.

- **What was wrong.** The live line-up store allows one row for each game, kickoff and poll. `_fk_tables` in `src/ingestion/match_dedupe.py` reads a table as "one entry a game" only where the key has one or two columns, so this one was not seen as such a table. The re-point met the key and the run ended in an error. Nothing was stored wrongly: the transaction rolled back whole.
- **What it does now.** `merge()` reads the kickoffs of both rows' polls before it writes anything. One in common refuses the pair. The check sits in `merge()`, so the pair path and `--orphans` share it.
- **"A poll of the same kickoff" is read as any poll, not the same poll alone.** T-15 on one row and T-5 on the other meet no key and would have merged into one game with the polls of two rows, each marked against its own first complete one.
- **Not refused:** polls of different kickoffs, or on one row alone. They move with their row as before, and none is lost.
- **The standing rule outlives the merge:** no hand run with apply on a soccer competition the store takes until the cure is on a tag.
- **The allow-list** in `tests/test_cup_lineups_live.py` (836 item 1(f)) gains `match_dedupe.py` with its reason: it reads the kickoffs of a pair's polls, and only to refuse the pair.
