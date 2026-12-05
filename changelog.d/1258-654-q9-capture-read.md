## 2026-12-05 (#1258: 654-q9-capture-read — the capture's read, 645 item 3(h), read-only; no prediction, export or Desk output changes)
- **deploy/hosting/odds_capture_read.py (new):** host only, read-only, run by the architect's OPERATOR block (654 Q9: its own small PR). It reads in 645 item 3(h)'s fixed form.
  - At the 40th Premier League close captured, and apart at the 40th NFL close. Before the 40th it prints a first look that rules nothing.
  - On `desk.pick` (Q10): our reference less the capture's de-vigged average, made by `close.close_1x2`, our close's own contract. Kalshi less the capture. Each figure is the middle and the 90th centile of its size, in three bands of our books' age.
  - The count of closes where the Desk's rule gives another call with the reference swapped. The rule runs at the page's own as_of, counts and unit. The NFL's count reads the market-only hold's `would_call`, on its own line.
  - Every unknown is counted apart, never a figure.
  - It prints nothing of the service's answer, writes nothing and opens no database. Exit 0 when read, 2 when refused.
- **docs/specs/hosting-h1.md:** one row. **tests/test_odds_capture_read.py:** 58 tests, synthetic tables only.
- **Receipts:** the read's tests with the capture's and the closing's, 315 passed. The full suite: 10300 passed, 24 skipped, 9 xfailed.
- **docs/ledger/entries/2026-12-05-654-q9-capture-read.md:** the entry. Refs #1244, #1092.
