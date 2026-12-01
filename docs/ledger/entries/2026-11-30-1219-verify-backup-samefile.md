**2026-11-30 — #1219: _verify_backup refuses the live database, by path or a hard link, as --backup, for every --apply command that calls it (addendum 613 item 5; money path).**
- **The ruling (ARCHITECT 2026-11-30 16:53 ET, addendum 613 item 5), verbatim:**

  > 5. DEV 1 — YOUR Q1 (the shared _verify_backup accepts the live file, or a hard link to it, as
  >    --backup, for seven --apply commands on main): YES, AS YOUR DEFAULT. One small money-path PR
  >    of its own, the samefile check in the shared function, each of the seven pinned by a test, a
  >    head by Friday 2026-12-11 12:00 ET. Open its Issue today. Each block of mine makes a fresh
  >    copy under a free name before an --apply, which is why this has not bitten; it is no reason
  >    to leave it.
  >    #1217 (PR-B) with its Q3 reading, and #1213 with the six readings of #1214 (DEV 2), are read
  >    whole and ruled by Monday 2026-12-07. Nothing is pushed for them before.

- **What landed:**
  - `cli._live_db_files()` (new): the live database file(s) an --apply writes, read from SQLAlchemy's own parse (`url.database`, the file the engine opens, under SQLAlchemy 2.0 and 2.1 alike), for the sessions' bind and for `settings.database_url` (merge-teams opens that one directly). Only SQLite files that exist count; a non-file URL, an in-memory URL or a missing file gives none, and nothing is created. '~' is not expanded, as SQLite does not expand it. The file merge-teams opens itself (`settings.database_url` with `sqlite:///` cut off, escapes kept literally) is named too (Codex P2 on #1220).
  - `cli._verify_backup`: after the data/ check, a backup that is the same file as a live one (`Path.samefile`: the path itself or a hard link) is refused, `REFUSED [check: not the live DB]: ...`, a UsageError, exit 2, before anything is opened or written. No other check changes and no command's options change.
  - The seven commands that call it: dedupe-matches, merge-teams, retire-orphans, dedupe-mlb-twins, clv-restate, kalshi-history place-held and kalshi-history place-chain.
  - Tests: `tests/test_1219_verify_backup_samefile.py` (new, 30). Each of the seven commands runs with the live path and with a hard link as --backup: exit 2, the refusal line, the file's sha256 and sidecars unchanged, no step after the gate reached, no provider or exchange call. A genuine .backup copy still passes, for the five database commands and place-held. The data/ refusal still comes first. `_live_db_files` reads the bind, the settings URL, the file: URI form, a percent-encoded path and the sqlite+pysqlite form, and gives none for a non-SQLite, in-memory or missing file.
  - Mutation checks: with the samefile check disabled, all fourteen command tests fail (the five database commands print `backup verified`; the two Kalshi commands reach the exchange's stub); with it moved ahead of the data/ check, the order test fails.
  - #1217 (PR-B) carries its own check for retire-college-nfl-rows; whichever of the two merges second folds it into this one.
- **Not in this PR:** no stored row, no other gate, no option. Nothing was run on any machine. No prediction output changes.
- Nothing here moves a bar, a date or a held timer.
