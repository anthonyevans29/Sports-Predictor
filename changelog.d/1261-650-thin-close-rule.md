## 2026-12-06 (#1261: 650-thin-close-rule — the Desk's thin-close rule (addendum 650 item 1), ships off)
- **src/walters/desk_policy.py:** a soccer PLAY or LADDER on the books' reference whose close holds fewer than four complete books (`market.bookmaker_count`, never the quoted count) is PASS `thin_close`, with the ruled reason "PASS: N complete bookmaker(s) at the close, fewer than four; no call on a thin reference (addendum 650)."
  - It is placed last on `desk_call`'s return, after the stale-price rule.
  - It goes through `_no_call`: no order, exec block, value shadow, parlay leg or hold.
  - The kind is in `NO_CALL_KINDS`.
  - `THIN_CLOSE["minBooks"]` (four) stands beside `PASSCLASS["minBooks"]` (three), each with a comment saying what it is.
- **Its switch, `THIN_CLOSE_RULE`, ships OFF** (650 item 1(g)). It is held off in `base_v11()`, so the golden is unmoved. `thin_close_rule_off()` is added. desk_meta carries `thin_close_rule`.
- **The rescore verdict "thin close" and desk-rescore's counter.** A published LADDER is re-scored only where the rule now turns it, and is counted apart from the PLAYs.
- **Tests:** tests/test_650_thin_close_rule.py (28). Full suite: 10158 passed.
- Refs #1186.
