## 2026-12-31 (#1434: dedupe-matches refuses a pair whose two rows both hold a line-up poll of one kickoff (ARCHITECT 2026-12-31, addendum 842 item 4(d)))
- **`dedupe-matches --apply`:** such a pair is one `REFUSED keeper K / newer N: ...` line that names the kickoff, and the run goes on to its other pairs. Before, the merge met the live line-up store's key and the command stopped with an `IntegrityError`.
- **The store** (`cup_lineup_observations`): nothing of a refused pair is re-pointed or deleted. Polls of different kickoffs, or on one row alone, still move with their row.
- **The dry run** lists the pair as planned, as it does every refusal made at the apply. No table, chain, price or export changes. Refs #1408.
