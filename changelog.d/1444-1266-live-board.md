## 2026-12-31 (#1444: the Cockpit's Live board)
- **tools/cockpit.html:** a "Live board" tab (ARCHITECT addenda 646 items 3 to 5 and 834 item 3 (15) to (24)). Every game of the hourly card, grouped by the part of the day and the region: the favourite, the bookmakers' chance and Kalshi's, the difference in points, and how old the bookmakers' prices were. Read-only; it gives no recommendation.
- **The Model view:** a game the hourly card says is postponed or called off is named so before its start (addendum 852 item 1(b)), and a game with no start time says so (addendum 856 item 1(a)). A held game stays held when the file that said so is replaced (addendum 646 item 5(c)).
- **scripts/cockpit_live_board_verify.py:** the tab in a real browser from 320 to 1,100 pixels; indexed in scripts/README.md.
- **tests/test_cockpit_live_board.py:** each figure and sentence, the counts, and that every competition an adapter can store has a name and a region.
- No export, Desk, model, store or timer change. Refs #1266.
