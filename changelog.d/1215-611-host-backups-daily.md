## 2026-11-30 (#1215: 611-host-backups-daily — the host's provider backup is daily; the laptop's copy is pulled by hand)
- **docs/specs/hosting-h1.md** says what is now so, each line citing addendum 611:
  - P1's backups line and H0-14's first layer read daily, by the operator's decision of 2026-11-30;
  - H0-14's second layer reads as 611 item 1(b): the off-provider copy is pulled by hand by the architect's block, and the nightly job stays loaded;
  - H0-2's line is as written, with one sentence that the daily choice is the operator's own.
- By addendum 612 item 5: the provider's window, 03:00 to 07:00 ET; the first prune, reviewed and run on 2026-11-30; and the nightly prune applying only after the architect says its setting is on.
- No price is written that the document did not already hold. Nothing else in the file moves.
- Docs only. No code, test or CI change. Refs #1092.
