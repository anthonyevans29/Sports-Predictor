## 2026-12-04 (#1248: pin-opentelemetry-api — CI: opentelemetry-api pinned below 1.46; no prediction, export or Desk output changes)
- **requirements.txt:** `opentelemetry-api<1.46`, with a comment that says why.
  - opentelemetry-api 1.46.0 (PyPI, 2026-12-04 17:20Z) changed `get_logger` to take one argument.
  - fastapi 0.165.1's request telemetry calls it with four, so every request raised TypeError. Since then the smoke job fails 12 web tests on any fresh install, main included.
- **Receipts:** main's requirements, fresh: 12 failed, 17 passed. With the pin: 29 passed. The tests that read requirements.txt: 688 passed, 14 skipped.
- **The host:** the tag that carries this line runs sp_deploy's `pip install -r requirements.txt` there, because the file changed.
- **docs/ledger/entries/2026-12-04-pin-opentelemetry-api.md:** the entry. Refs #1092.
