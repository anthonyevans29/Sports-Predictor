**2026-12-14 — #1268's small PR: the grader's value-shadow cohort named as the grader's in results-tally and nfl_predict's comments; docs/CLI.md's unanchored cases completed; one test runs the real grade_nfl through results-tally's NFL section (ARCHITECT 2026-12-14 09:40 ET, addendum 711 item 5(d); PR #1285). Words, docs and tests only. DEV 2 (Lane B).**
- **The ruling, in part (addendum 711 item 5), verbatim:**

  > (b) value_shadow: THE NAMES STAY; THE WORDS THAT CALL TWO COHORTS ONE ARE CORRECTED. The grader's
  >     is the value side at the anchor; the Desk's is decided at the page. Three places say
  >     otherwise: results-tally's text that the cohort is "counted on graded.value_shadow", and the
  >     two comments in nfl_predict.py that call the grader's cohort the Cockpit's.
  > (d) ONE SMALL PR, DEV 2, words, docs and tests only, a head by Fri 2027-01-08 12:00 ET: (i) the
  >     three places of (b), the printed line naming the grader's cohort as the grader's; (ii)
  >     docs/CLI.md's "null when unanchored" completed (no anchor, no priced close, or an anchor edge
  >     of exactly zero); (iii) THE HOLE YOU FOUND: one test that runs the real grade_nfl through
  >     results-tally's NFL section and fails when a key the section reads is absent. No key, no
  >     stored figure and no file's shape changes. #1268 stays open, as a limitation.

- **What landed:**
  - (i) results-tally's line now names the cohort as "the grader's (the value side at the earliest pre-kickoff book anchor; not the Desk's desk.value_shadow, decided at the page)". The comment at `VALUE_FLOOR_PP` and `value_side_grade`'s docstring no longer call the grader's cohort the Cockpit's.
  - (ii) docs/CLI.md's `nfl-grade` row lists the three cases. The results row's code comment carries the same words.
  - (iii) tests/test_1268_nfl_tally_real_grade.py: the real `grade_nfl` runs through results-tally. Its dict records each key the section reads, and the test fails on any key absent from what `grade_nfl` returned. Both of `grade_nfl`'s returns are covered, with a re-dated game and with every game void. Renaming `value_shadow_n`, `mean_value_side_clv_pp` or `redated_rows` in `grade_nfl` alone fails it; each was tried by hand and restored.
- **Left as they print:** three labels name the first case alone. They are `grade_nfl`'s console `unanchored — no pre-kickoff book snapshot`, its per-game `value=— (no anchor)`, and results-tally's `— (no games with a pre-kickoff book snapshot yet)`. docs/CLI.md now says so, and the ruling did not name them.
- **Review before the PR:** an independent two-lens review (words against code; the test) confirmed one P2. The test never ran a re-dated game, so the section's read of `redated_rows` went unchecked. It was fixed before the PR opened, with two nits on the fragments' words.
- Refs #1268.
