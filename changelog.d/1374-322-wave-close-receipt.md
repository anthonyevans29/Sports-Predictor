## 2026-12-25 (#1374: 322-wave-close-receipt — the second wave's closes after an instant, by cause, on a copy (ARCHITECT 2026-12-24, addendum 795 item 3(C)))
- **scripts/wave_close_receipt.py** (new, read-only, counts only): `--db COPY --after INSTANT [--codes ...]`. Per league of the six, the finished regular-round games that kick off strictly after the instant, those with a three-way Kalshi close, and the misses by cause, in all, over the full rounds and per round. Each miss is named by match id, round and kickoff.
- One rule and one fence: the close is the close record's own (`paper._guarded_three_way`), the copy is opened by `leagues_close_receipt.py`'s fence and read-only engine, and the rounds are placed by `soccer_v23.placement_with_source`.
- Tests in tests/test_wave_close_receipt.py; the row in docs/CLI.md; the line and the count in scripts/README.md.
- No model, gate, export, Desk call or stored row changes. The receipt was not run on any database of the project. Refs #322.
