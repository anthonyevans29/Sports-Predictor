## 2026-12-03 (#1235: 1074-orientation-guard — a marked game still to play is not priced: the production predict, the soccer grade and the expansion shadow (ARCHITECT addendum 636 item 2, as ruled by addendum 642 item 1; DEV 3))
- **The production predict (src/walters/training.py `_generate_predictions_soccer`, so the `predict` command and the web refresh and admin job):** a SCHEDULED game whose row carries `provider_orientation` `reversed` or `mismatch` is held before the pass reads it. Nothing of it is written or deleted.
  - The command prints `predict_orientation_held N (...)`, zero included.
  - It prints `predict_orientation_held_rows M: match <id> prediction <row id> (<version>)` for a held game that still holds an earlier row (642 Q1(i)).
- **The grade (`evaluate_finished`, soccer only):** a marked finished game gets no outcome, and `evaluate_orientation_held N (...)` names it on every run (642 Q1(ii)). MLB is unchanged.
- **The expansion shadow (`shadow_entry`):** the file lists the game in `missing` with `orientation_reversed` or `orientation_mismatch`, and the command names each one by id.
- **Unchanged:** no stored row is touched, and the hooks replace lines in place in training.py. Today no Premier League row and no finished soccer row carries the mark (636 item 1(c)), so no stored prediction and no graded figure changes.
- **Order:** DEV 2's export and Desk PR on #1074 merges first (642 item 2(e)).
