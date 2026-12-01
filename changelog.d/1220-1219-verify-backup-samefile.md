## 2026-11-30 (#1220: 1219-verify-backup-samefile — the law-5 gate refuses the live database as its own backup (addendum 613 item 5; #1219; money path))
- **cli.py `_verify_backup`:** a `--backup` that is the live database file itself or a hard link to it is refused, `REFUSED [check: not the live DB]`, exit 2, nothing written. It follows the data/ check. The live file(s) come from the new `_live_db_files()`: the sessions' bind and `settings.database_url`, read from SQLAlchemy's own parse (`url.database`).
- **Covers all seven callers:** dedupe-matches, merge-teams, retire-orphans, dedupe-mlb-twins, clv-restate, kalshi-history place-held and place-chain.
- **Tests:** tests/test_1219_verify_backup_samefile.py (30, new). Each command is pinned with the live path and a hard link. A genuine .backup copy still passes, and the order holds.
- No other check, option or stored row changes. No prediction output changes.
