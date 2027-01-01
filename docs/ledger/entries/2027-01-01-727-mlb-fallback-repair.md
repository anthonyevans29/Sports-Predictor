**2027-01-01 — #727, the host's two mispaired MLB twins: the repair that holds, as one command (ARCHITECT 2027-01-01 10:23 ET, addendum 873 item 3(b)-(d)). One new module, one command, its tests. DEV 4 (Lane D), #1456.**
- **The order, addendum 873 item 3(b), in part:**
  > the provider's game number goes to the row of its own game; the twin that held it is retired as the
  > laptop's dedupe retired it there, and its prediction is left as that dedupe left it on the laptop, mark
  > included; the wrong note leaves the row that receives the number.
- **The three repairs, run on a throwaway database that the fallback's own sync filled.** Retiring the twin alone: the next sync makes it a played game again. Retiring it and freeing the number: the wrong note stays on the real row, and where the game's other row holds no number and the provider does not list its game, the next sync writes the other game's score on it. Giving the number to its own row: the next sync changes nothing.
- **A correction of DEV 4's own words** (comment 8281891507 on #726): the second repair was said to be able to write a wrong score on the real game's row. On the rows as the sync leaves them it does not: the row that stays already holds a number of its own. What remains there is the wrong note.
- **The record.** The host never asks the league's feed, so the dry run reads the laptop's copy beside the host's: the two games' scores (addendum 174 item 5(c)) and the two retired rows' marks come from there.
- **Two things beyond the order's words.** The row that receives the number also takes the provider's own status and result words, which the next sync would write there: without them that sync would change it. The twin keeps its wrong score, labelled "fallback mispaired", as addendum 174 item 5(c) rules.
- **What stays open:** the five predictions of addendum 870 item 3(f), the plan's to propose on #97. Two of them are on these twins, and the mark keeps a grading run off them.
- **What did not change:** no row id stands in the code; no migrate file; nothing under deploy/hosting/; no model, bar, export, Desk call or timer. Part of #727. Refs #97, #569, #726.
