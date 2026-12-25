**2026-12-23 — The NFL snapshot de-vig receipt takes one argument, --since, for the read after the tag that carries the new writer (ARCHITECT 2026-12-23 09:40 ET, addendum 763 item 2 point 6). DEV 4 (Lane D).**
- **The ruling, verbatim:**

  > 6. THE RECEIPT AFTER THE TAG: (C), its own small read-only PR, by the same date. One argument that limits
  >    the receipt's comparison to sessions fetched at or after a given instant, so that the read after the
  >    tag counts the new sessions alone: how many re-derive by the close's rule, how many by the pooled one,
  >    how many by neither. Without it I would be reading the cut out of a monthly table.

- `scripts/nfl_snapshot_devig_receipt.py --since INSTANT` limits part (c) alone. A last session before kickoff that is older than the instant is one more named cause. The rest are re-derived from their stored offers by both rules and counted; a session that both rules give (one complete book, for one) is counted beside them.
- Without the argument every line and the JSON are what they were. Read-only, as before: a copy opened mode=ro and immutable=1, no network, no book name, no price.
- No bar, no date and no held timer moves. Refs #1141.
