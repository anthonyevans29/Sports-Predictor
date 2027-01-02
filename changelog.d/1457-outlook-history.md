## 2027-01-01 (#1457: the Cockpit's Model view, how the outlook changed)
- **tools/cockpit.html:** the third part of "Why the model saw it this way" (ARCHITECT addenda 646 item 2(c) and 834 item 3(13)). At its own tap the page reads one game's earlier comparisons from the mirror's dated folders and shows, for each: the model's chances, the bookmakers', Kalshi's, the names on the two injury lists and how old each price was. Where an old price hides a move it says we cannot tell.
- **Nothing is read before the tap,** and then that game's own files: the round's day files, the hourly refresh's, and the run before its kick-off. Where one of them marks another game as held, that game's run before kick-off is read as well. What those files say of the other games loaded counts too, a hold above all, on the cards, the Live board and the last match day.
- **A call that is never answered** ends the search after 30 seconds, here and on the last match day.
- **The reader's place is kept** when a search ends: the card, the open part, the row of the Live board or the last match day stays where it was on the screen.
- **The gaps are said on the view:** each day's list is kept as it was last written, so a comparison made in between may be missing.
- **scripts/cockpit_model_view_verify.py:** the tap, in a real browser. **tests/test_cockpit_outlook_history.py:** each sentence, each file asked for, and the host's own names.
- No export, Desk, model, store or timer change. Refs #1266.
