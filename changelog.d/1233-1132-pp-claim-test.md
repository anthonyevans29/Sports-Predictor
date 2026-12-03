## 2026-12-03 (#1233: 1132-pp-claim-test — the (P,P) claim's test, alone: a strict expected failure and four pins (test only; no prediction, export or Desk output changes))
- **tests/test_ncaa_placeholder_rekey.py (ARCHITECT addendum 601 item 5 Q1, DEV 3):** `test_a_pp_listing_never_claims_another_pp_row`, four cases (two in the 12-hour pass, two in the placeholder pass), `xfail(strict=True, raises=AssertionError)`.
  - On main each case fails with (created, rekeyed, rekey_refused) (0, 1, 0) against the ruled (0, 0, 1): a new-id (P,P) listing re-keys the lone stored (P,P) row of another game.
- **Four pins, green on main:** two stored (P,P) rows (0, 0, 1); A's id listed (0, 0, 1); no stored (P,P) row (1, 0, 0); an (X,P) placeholder row re-keyed by a new (X,P) id (0, 1, 0).
- **Next:** the rule is a later PR (money-path), after the architect reads this result.
