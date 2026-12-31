## 2026-12-31 (#1424: 1421-mlb-odds-start-utc — the bulk read of MLB's book odds takes each game's start in UTC (addendum 844 item 5; #1421))
- **src/adapters/api_baseball.py:** one line. The provider's start was turned into the machine's local time, where the field and the match finder expect UTC. On a machine on Eastern time, game 2 of a doubleheader could have its prices stored on game 1.
- **Tests:** tests/test_mlb_odds_start_utc.py, 22 tests, each under a UTC clock and an Eastern one. On the old line 9 of them fail, all under the Eastern clock.
- No stored 2026 row is repaired. No model, bar, export, Desk call or timer changes. Refs #1421, #97.
