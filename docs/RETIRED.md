# docs/RETIRED.md — files that left the tracked tree

One line for each file the clean-up removed: its path, its last commit before it left, and why (ARCHITECT
2026-11-26, addendum 562 item 4(b): "Any other file that leaves gets one line in a new docs/RETIRED.md: its path,
its last commit and why. Git keeps the file and the record's citations stay true. No archive folder."). A file is
read back with `git show <last commit>:<path>`. What leaves is ruled by the architect from the inventory (#1164),
with the operator's yes on the list (562 item 4(e)).

## The first list (ARCHITECT 2026-12-23 10:57 ET, addendum 768 item 2; the operator's yes at 10:54 ET, item 1)

### PR 1: the top-level file and the four scripts (768 item 4(a))

- `wc_diag.py` — last commit bfa5f9fb (2026-09-29). Nothing names it, and it opens the live database's path (768 item 2(a)).
- `scripts/ledger_backfill_gen.py` — last commit 6a3f4734 (2026-09-29). It built .github/ledger/backfill.json for the ledger backfill of 2026-09-29; nothing imports or runs it (768 item 2(c)). The file it made, .github/ledger/backfill.json, stays.
- `scripts/ncaa_phase0_probe.py` — last commit ca58cc2f (2026-09-25). The NCAA Phase 0 probe, a one-off read of the American football provider; nothing imports or runs it (768 item 2(c); #1122, comment 7999474606).
- `scripts/nhl_phase0_probe.py` — last commit afdddfe3 (2026-09-23). The NHL Phase 0 probe, a one-off read of the hockey provider; nothing imports or runs it (768 item 2(c); #1122, comment 7999474606).
- `scripts/nhl_score_probe.py` — last commit 2621433c (2026-09-23). The NHL score-shape probe, a one-off read of the hockey provider for the null-scores defect; nothing imports or runs it (768 item 2(c); #1122, comment 7999474606).
