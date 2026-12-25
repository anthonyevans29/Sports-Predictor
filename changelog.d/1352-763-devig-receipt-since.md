## 2026-12-23 (#1352: 763-devig-receipt-since — the NFL snapshot de-vig receipt takes --since, for the read after the tag (addendum 763 item 2 point 6; #1141))
- **`scripts/nfl_snapshot_devig_receipt.py --since INSTANT`** limits part (c), the comparison, to last sessions captured at or after the instant. It counts how many re-derive by the close's rule, how many by the pooled one and how many by neither, and beside them those that both rules give.
  - An instant without its offset is refused, and nothing is read.
  - Without the argument every line and the JSON are what they were.
- **Tests:** 10 new cases in tests/test_nfl_snapshot_devig_receipt.py.
- Read-only. No bar and no held timer moves. Refs #1141.
