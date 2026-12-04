**2026-12-04 — #1074, the Cockpit half: a withheld row keeps its place in the Desk table as a PASS with its reason, is counted, and its null price renders safely (DEV 2, addendum 647 item 2(9)).**
- **Ruling (verbatim, 647 item 2(9)):** "ONE SMALL PR on tools/cockpit.html and its tests, a reviewable head by Tue 2026-12-15 12:00 ET: a row that carries prediction_withheld keeps its place in the Desk table as a PASS with the reason, is counted in the PASS count, and renders its null price safely; nothing else changes."
- **Built:**
  - `normalize` keeps the row only when it has its Desk block.
  - The Desk table renders it as the file's PASS with the reason, and its pick and price cells read "—".
  - The PASS count includes it, under "other".
  - It enters no call list, venue table, card view or Claude prompt.
  - A slate of withheld rows alone sends nothing to Claude and enables no Audit or Log control, as before, when such a file loaded no row.
- **Not changed:** the export, the Desk and the golden parity. The live page is the architect's to republish.
