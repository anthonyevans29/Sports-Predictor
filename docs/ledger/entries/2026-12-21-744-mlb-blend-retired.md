**2026-12-21 — The market blend leaves the live MLB path, and MLB's configuration is frozen (#746). No MLB row the live path prices is blended, whatever the stored configuration says: the stored probability is the OFF arm's one call, to the float. factor_breakdown market_blend carries retired "addendum 744". `set-config` and `set-home-boost` refuse for MLB, one line, exit 2, before any read or write. No model_versions row is written; the version stays v2 (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 4). DEV 4 (Lane D), #1330.**
- **The order (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 4), verbatim, whole:**

  > 4. THE BLEND (499 Q6's own addendum; 632 item 2(b)).
  >    (a) WHAT IT DOES TODAY, read in training.py and in DEV 2's section F. Where the production row's
  >        configuration enables it and a priced book close is stored at predict time, the stored home and away
  >        probabilities are the model's pulled toward the books' by the stored weight and renormalised. The
  >        figure before the blend is not stored. Totals and run outputs are never blended. The Desk reads the
  >        stored figure and never the blend's record: at weight 0.5 the edge it measures against that same market
  >        is half the model's, a pick can change sides, and the graded divergence from the close is in part the
  >        close against itself. improve's replay and the recorded OFF arm are raw.
  >    (b) RULED: THE BLEND LEAVES THE LIVE MLB PATH. No MLB row the live path prices from the 2027 season on is
  >        blended, whatever the stored configuration says. By code, as 601 item 4(g) did for the layer: no row of
  >        model_versions is written on either machine, and the version stays "v2".
  >    (c) WHY. The doctrine of 2026-09-25: the market is a reference, never a model feature. The only form of
  >        this model a test of ours has read is the raw one. Under item 2 nothing is sized from the figure, so
  >        the one thing the blend did for a call is gone, and what it would leave is a record that measures the
  >        market half against itself. And v2's 2027 record is the arm a successor is scored against, raw (499
  >        Q6), with no blend in either arm (632 item 2(b)).
  >    (d) THE RECORD KEY. factor_breakdown's market_blend stays on every MLB row the path prices: applied false,
  >        enabled false, w null, market_home null, market_away null, and one new key, retired, value "addendum
  >        744". A reader that must tell a 2027 row from a 2026 row reads that key, never an absence (601 item
  >        4(e)'s rule). The stored parameters are left as they are.
  >    (e) THE PARITY TEST of 601 item 4(d) moves from the figure before the blend to the stored figure itself: on
  >        the same fixture rows, profiles and config, with stored book rows and without, the stored home
  >        probability equals the OFF arm's one call, to the float.
  >    (f) THE CONFIGURATION IS FROZEN (499 Q9). set-config and set-home-boost refuse for MLB, every field, before
  >        any write: one named line citing this item, exit 2. This takes in 601 item 4(f) A25, which leaves PR
  >        TWO. The parameters stay in the stored row and in the dataclass. train --sport mlb is untouched: it
  >        mints a candidate row and promotes nothing, and once #1325 is on a machine no command promotes one
  >        there.
  >    (g) DEV 4 — ONE GATE-CLASS PR for (b), (d), (e) and (f): lane mlb-retire is yours by 561, and this is a new
  >        order in it. Its body quotes the recorded run (OFF 0.690177, ON 0.688769, 1,553 games) and runs no
  >        walk; none on 2026, which is retired (499 Q4). It lists each reader of section F whose printed words
  >        claim a blend ("the model number is unblended without books" among them) and what each says after; a
  >        reader that only prints the stored figure needs no change. It comes after #1325 in training.py: build
  >        on it. A reviewable head by Tue 2027-01-19 12:00 ET; my read by Fri 2027-01-22.
  >    (h) STANDING FROM NOW, until that PR is on a machine: nobody runs set-config or set-home-boost there, from
  >        the command line or from any page.

- **The recorded run, quoted; no walk run (4(g)):** mlb-pitchers-v1, n 1553, OFF 0.690177 (ll_off 0.6901771522903986), ON 0.688769 (ll_on 0.6887685961079708), delta 0.0014085561824277448 against the bar 0.005, REJECT (addendum 266), production_version v2. The bar did not move.
- **Acceptance, on the head:** each line is in the PR body's table with its test.
  - 4(b) no blend under any stored configuration: blend off, on at 0.5, on at 1.0, the recorded run's, and w 0.
  - 4(b) no model_versions write.
  - 4(d) the record, exactly, in key order, a new dict per row.
  - 4(e) the stored home probability equals the OFF arm's one call and improve's replay form, to the float, on 2 games with a priced close and 3 without.
  - 4(f) 132 refused invocations, each leaving every row count, every model_versions row and the database dump unchanged, exit 2 and one line. Spies show nothing is called, and train --sport mlb is untouched.
  - Full suite with the test of 749 item 2(e) below: 11,096 passed, 24 skipped, 5 xfailed.
  - Full suite with the test of 753 item 5(a) below: 11,095 passed, 26 skipped, 5 xfailed in a scratch clone; the two extra skips read old commits a clone lacks, and pass in the checkout.
- **The readers (4(g)):**
  - K1 ("the model number is unblended without books") and K3 ("equal footing") are unchanged, by 744 item 2(e).
  - The actionable receipt reads the 744 record as "model alone", which is true.
  - recheck, calibration-market, market-alignment and clv-report now say the blend priced 2026 rows only, and that the configuration is frozen.
  - Every other section F reader prints the stored figure and needs no change.
- **Asked of the architect on #1092 (7918132726), built in form (a) and ruled as built (addendum 746 item 4):**
  - Q1: the MLB diagnostics with open windows would pool 2026 and 2027 rows (5(d)). Only their words changed here; their scoping is #1331's, to be ordered by the architect's own item before 744 item 7(b)'s release (746 item 4(a)).
  - Q2: no season guard in code. The architect's count was read on 2026-12-22 (749 item 3): no 2026 row is SCHEDULED on the laptop, two are on the host, where nothing prices MLB; what becomes of the two is ruled with 744 item 6.
- **One test added at the architect's asking (ARCHITECT 2026-12-22 07:51 ET, addendum 749 item 2(e)), verbatim:** "SEVEN FIELDS ARE NOT STORED AND COME FROM THE CODE's DEFAULTS, as baseball.py reads at main 1eb62097: pitcher_anchor_mode, pitcher_damping, recal_lo 0.60, recal_hi 0.70, recal_target 0.555, market_blend_w 0.5, run_shrink_mean 4.4. A default that moved would change v2 with no row touched. THE FREEZE OF 744 item 4(f) COVERS THEM. DEV 4 — ONE TEST IN #1330, at my asking (747 item 1(c)): it pins, field by field, the configuration the live path builds from those 13 stored keys, the seven defaults among them, so that a moved default fails CI."
  - The test stores 749 item 2(b)'s 13 keys (canonical JSON 302 bytes, sha256 4244429782bb2c3ed74429be43ae0cad0a37d66ba4294abe42b3cf609d94d411), runs the live path and reads the configuration handed to predict_game. The row also carries an edit log, as production's does (749 item 2(a)); the log sets no field.
- **A second test at the architect's asking (ARCHITECT 2026-12-22 09:53 ET, addendum 753 item 5(a)), verbatim:** "THE THREE NUMBERS (training.py: the 30 finished games below which earlier seasons are read, the 1,000 earlier rows, the middle total line): YES, THE FREEZE COVERS THEM. 744 item 5 freezes the reference arm, not a list of fields: whatever prices a 2027 row is in it, and a moved number there would change v2 as silently as a moved default (749 item 2(e)). One more test in #1330 pins the three by value where the live path reads them. #1330's head moves once for it; my read stays Fri 2027-01-22."
  - The test runs the live path and reads what it hands on: at 30 finished games no earlier season is read and at 29 it is; of 1,002 earlier games the latest 1,000 are read; the line is the sorted lines' middle one, the upper of the two when the count is even. Each number moved in a copy, up and down, fails it.
  - No line of code moved for it. The live function's other numbers round figures for the row's own record.
  - Each of the seven defaults, moved in turn, fails it; so does a field added to the dataclass. A moved default of a stored field does not: the row overrides it.
- **Left as the order leaves them, on #1331:**
  - the stale blend and set-config texts in baseball.py, close.py and card.py (fenced);
  - show-config's "Live value";
  - the shrink-sweep and editor hints;
  - the diagnostics' pooling;
  - the shared fixtures' idempotence.
