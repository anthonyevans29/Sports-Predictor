**2026-12-27 — One test file imports cli at its head, so a stub it sets can no longer stay in cli for the rest of a run (ARCHITECT 2026-12-26 08:25 ET, addendum 813 item 5; #1385). DEV 4 (Lane D).**
- **The ruling, verbatim, in part:** "BUILD THE FIX: the one line in that test file, no product code, its own small PR, opened after the tag is cut, a head by Tue 2026-12-29 12:00 ET."
- **The cause:** `cli.py:27` takes `init_db` from `src.db.database` when cli is first imported and keeps it. `tests/test_386_nhl_season_receipt.py` replaced that name with a stub that raises, and only then imported cli. If no earlier file had imported cli, cli kept the stub, and `init-db --force` met it in `tests/test_ncaa_cfbd_labels.py::test_init_db_force_cli_drops_the_marker`.
- **The fix:** `import cli` at the head of that file. The stub there still does its work: `nhl-goalie-coverage` takes `init_db` from the module when it runs.
- **Receipts:** the two files in one run, the NHL file first: 1 failed and 27 passed without the line; 28 passed with it.
- **The other files, read on main at 5fb0152b:** 68 test files replace a name in `src.db.database`. Each was run alone, and this one alone left a stub in cli. A single test picked out of a file and run first was not covered.
- No product code, model, export, Desk call or stored row changes. No bar, no date and no held timer moves. Closes #1385.
