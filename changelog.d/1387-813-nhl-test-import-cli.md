## 2026-12-27 (#1387: 813-nhl-test-import-cli — one test file imports cli at its head (ARCHITECT 2026-12-26, addendum 813 item 5))
- `tests/test_386_nhl_season_receipt.py` imports `cli` before any of its tests runs, so the `init_db` stub it sets can no longer stay in `cli` for the rest of a run. A run of chosen files that met that stub failed in `tests/test_ncaa_cfbd_labels.py`.
- Tests only. No product code, model, export, Desk call or stored row changes. Closes #1385.
