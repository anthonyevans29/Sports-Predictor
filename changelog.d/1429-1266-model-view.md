## 2026-12-31 (#1429: the Cockpit's Model view)
- **tools/cockpit.html:** a "Model" tab (ARCHITECT addenda 646 items 2 to 5, 834 item 3 and 841 item 2). One card for each game with a live model, in a sports fan's words: the most likely outcome, the recommendation or why there is none, the model's chances beside the bookmakers' and Kalshi's, and how old each was. Below, the last match day and the record. Read-only. The tabs' order is Today, Next 24h, Model, Desk, Ledger, Card.
- **The fix round (ARCHITECT addendum 852 item 1):** a card stands only on its own day's list of live models; the page says a game kicked off only where the row shown is the run before kick-off's own; the held game's sentence and the count of bookmakers now say what is true of every case.
- **scripts/cockpit_model_view_verify.py:** the view in a real browser over made-up files; indexed in scripts/README.md.
- **tests/test_cockpit_model_view.py, tests/cockpit_words.py:** the sentences, the words the view never prints, the rules of which game has a card. They fail in CI where node is missing.
- No export, Desk, model, store or timer change. Refs #1266.
