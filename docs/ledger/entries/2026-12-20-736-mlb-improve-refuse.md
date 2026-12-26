**2026-12-20 — The legacy MLB improvement loop is retired as a promotion path (#1310). `improve --sport mlb` and `ratify-candidate --sport mlb` refuse before any read or write, one line, exit 2, in #209's form. The improve step leaves deploy/hosting/laptop_routine.py and mlb-morning in deploy/hosting/chains.py. Two texts in src/models/baseball.py are corrected, as text only. No prediction path changes (ARCHITECT 2026-12-20 10:07 ET, addendum 736 item 2). DEV 4 (Lane D), #1325.**
- **The order (ARCHITECT 2026-12-20 10:07 ET, addendum 736 item 2), verbatim, whole:**

  > 2. DEV 4 — THE MLB IMPROVEMENT LOOP IS RETIRED AS A PROMOTION PATH. ONE GATE-CLASS PR.
  >    (a) WHAT I READ (src/walters/training.py). improve() trains the candidate (train_fresh, line
  >        1572) before it sets the holdout's cutoff (line 1576). _train_fresh_mlb takes
  >        league_runs_per_game from every finished game, the holdout's among them, and that number
  >        scales both sides' expected runs. The holdout's minimum of 30 is counted before the
  >        scorer skips a tie, a thin history or a missing profile. The replay takes prior games by
  >        scheduled start. So the comparison is no evidence for a promotion. Its size on any past
  >        forecast is not measured. No recorded verdict rests on it: mlb-pitchers-v1 was a separate
  >        paired walk. Every chain that runs the loop passes --hold-on-pass, so nothing was promoted.
  >    (b) RULED. improve --sport mlb REFUSES before its first write, in the form #209 gave soccer's:
  >        nothing evaluated, trained, compared or written, one named line, exit 2. ratify-candidate
  >        --sport mlb refuses the same way. evaluate, train and every prediction path are
  >        untouched. No row of model_versions is deleted or edited.
  >    (c) WITH IT, by this item though the two files are Lane B's: the improve step leaves
  >        deploy/hosting/laptop_routine.py and deploy/hosting/chains.py, with the tests that count
  >        their steps. And two texts in src/models/baseball.py are corrected, TEXT ONLY: the
  >        docstring of _recalibrate_favorite_prob, which calls "monotonic, continuity-preserving"
  >        a map that is neither (item 5(d)), and the comment that says the recalibration is
  >        disabled by default where the default is on.
  >    (d) ACCEPTANCE, each named in the PR body with its test and its result:
  >        1. the refusal writes nothing: every table's row count is the same before and after;
  >        2. exit 2 and the one line, for improve and for ratify-candidate;
  >        3. the routine's dry run lists one step fewer and no chain names improve;
  >        4. baseball.py's executable code is identical before and after, shown by comparing the
  >           two versions' syntax trees with docstrings set aside;
  >        5. every MLB prediction test and pin passes unchanged.
  >    (e) NOT IN THIS PR: v2's map, tie split, grid and constants. They are frozen and recorded.
  >    (f) DEV 1, in the records PR after this one merges: in CLAUDE.md's MLB paragraph the clause
  >        "candidate `improve` rejections are routine and CORRECT (bar: 0.0050 log-loss)" becomes
  >        "the legacy `improve --sport mlb` loop is REFUSED (addendum 736 item 2): its candidate
  >        was trained on its own holdout, so it was never a gate; an MLB model change goes
  >        through a declared candidate and its gate (bar: 0.0050 log-loss)".
  >    (g) A reviewable head by Mon 2027-01-04 12:00 ET. My read by Thu 2027-01-07.

- **Acceptance 736 item 2(d), on the head:** each line is in the PR body's table with its test by name and its result (item 9).
  1. Nothing is written: a snapshot of every table's row count, every model_versions row and the database dump is identical across 7 invocations.
  2. Each invocation exits 2 with the one line.
  3. The dry run lists 25 entries where it listed 26, and no chain names improve.
  4. baseball.py's syntax tree with docstrings set aside has the fingerprint c8201a9b… for both 1322ea9d and the head.
  5. The MLB prediction tests and pins pass unchanged: 99 and 366, as on the base.
- **Where the phrase was:** "monotonic, continuity-preserving" stood in the comment above `recal_enabled` (src/models/baseball.py:106 on 1322ea9d), beside "Disabled by default". The docstring made claims of the same kind. Both texts are corrected.
- **A finding named in the PR:** 2(a)'s "every chain … passes --hold-on-pass" holds, but the localhost admin page's improve job called `improve(sport=MLB)` with no hold, so a PASS there would have promoted. The refusal closes it. Whether it was ever used is recorded in model_versions, which no session reads.
- **Left as the order leaves them:**
  - v2's map, tie split, grid and constants (2(e)), and the loop's body.
  - CLAUDE.md's MLB clause, which is DEV 1's records PR after this merges (2(f)).
  - The stale texts in fenced files, listed in the PR for the architect.
- The finding is #1310; this PR closes it.
