**2026-12-20 — The assessment's 14 synthetic cases, and 6(o), enter the suite: each pins today's behaviour to the value addendum 736 item 6 gives, computed by the test from the code; every flagged case names its Issue of item 5 (#1312 to #1320). Tests only; no source, bar or prediction output moves.**
- **The order (ARCHITECT 2026-12-20 10:07 ET, addendum 736 item 6, #1092 comment 7889040241), verbatim:**

  > 6. DEV 1 — THE ASSESSMENT's 14 SYNTHETIC CASES ENTER THE SUITE. ONE PR, tests only.
  >    Each case pins TODAY's behaviour to the value below, computed by the test from the code and
  >    compared with it. A flagged case's docstring names its Issue of item 5 and says a change to
  >    it is deliberate. Nothing reads a database. If a value does not reproduce, stop and say so.
  >    (a) MLB, profiles (4.5, 4.5) both sides, home_run_boost 0, recalibration off, total line 8.0:
  >        home 0.50138233671, away 0.49861766329. FLAGGED, 5(e).
  >    (b) the same call: home plus away is 1.
  >    (c) MLB, _recalibrate_favorite_prob with the default config: 0.5999 gives 0.5999, 0.6000
  >        gives 0.5550, 0.6999 gives 0.599955, 0.7000 gives 0.7000. FLAGGED, 5(d).
  >    (d) score_over_under(0.4, 0.6, 8, 8.0) is graded correct as Under. FLAGGED, 5(g).
  >    (e) MLB, _negbin_vector(4.5, dispersion_k, max_runs): 1 minus its sum squared is 0.078091%.
  >        FLAGGED, 5(f).
  >    (f) the same at 7.0: 1.868128%. FLAGGED, 5(f).
  >    (g) football, predict_match at ratings 1500 and 1500, context (1.0, 1.0), rho 0, line 2.5,
  >        attacks 1.5 and 1.5: Over 57.680882%, the exact Poisson figure 57.680992%.
  >    (h) the same at attacks 5.0 and 1.0: 92.433592% for 93.803120%. FLAGGED, 5(h).
  >    (i) the same at 7.0 and 1.0: 88.772523% for 98.624603%. FLAGGED, 5(h).
  >    (j) close_1x2, three-way, one book's home 1.5 and away 5.0 one minute before the start and
  >        nothing else: not priced.
  >    (k) the same with that book's 2.0, 3.0 and 4.0 nine minutes before the start added: priced,
  >        fair 0.555556, 0.277778 and 0.166667. FLAGGED, 5(k).
  >    (l) kalshi_home_prob, three-way, legs 0.42, 0.29 and 0.29 at 120 minutes before the start
  >        and home 0.48 and away 0.26 at 60: home 0.466019. FLAGGED, 5(c); item 4(e)3.
  >    (m) NHL, prepare on two shots that differ only in x, 84.0 and 94.0, at y 3.0: both distance
  >        5.830952 and angle 30.963757. FLAGGED, 5(i).
  >    (n) NFL, ratings 1600 and 1400 last seen in season 2029: _expected_home is 0.806528; after
  >        _update of a 7-7 game of season 2030 it is 0.757639. FLAGGED, 5(j).
  >    (o) APART FROM THE 14, its own test: the grid beside the map (5(f)). Config: home_run_boost 0,
  >        run_shrink_enabled off, league_runs_per_game 9.0, dispersion_k 4.0, market blend off;
  >        profiles (6.0, 4.5) against (away, 4.5). Home probability in this order of four:
  >        recalibration off at max_runs 20, off at 100, on at 20, on at 100:
  >        away 3.74: 0.69925570, 0.70034981, 0.59966506, 0.70034981;
  >        away 4.80: 0.59962381, 0.60071944, 0.59962381, 0.55532375;
  >        away 4.00: 0.67399025, 0.67513622, 0.58829561, 0.58881130.
  >        And max_runs 150 equals 100 to twelve places in each.
  >    A reviewable head by Mon 2027-01-04 12:00 ET. My read by Thu 2027-01-07.

- **What landed:** tests/test_736_assessment_cases.py (new, 15 tests: (a) to (n) and 6(o)). Every value reproduced from main 1322ea9d at the precision the addendum states; none was left out. The exact Poisson figures of (g) to (i) are computed in the test independently of the capped grid. Every input is synthetic; nothing opens a session or reads a database.
- **Flagged cases and their Issues:** (a) #1314; (c) #1313; (d) #1316; (e), (f) and 6(o) #1315; (h), (i) #1317; (k) #1320; (l) #1312 (it turns to no price in whichever of this PR and 736 item 4's PR merges second, 4(e)3); (m) #1318; (n) #1319. A change to a flagged value is deliberate.
