## 2026-11-29 (#1189: sources-md — docs/SOURCES.md from #1122 (addendum 521 item 4(b); 533 item 4; 547 item 4) and setup_closing_watch.sh's trading-API comment corrected)
- **docs/SOURCES.md, new:** each outside source the code can read, the terms it is read under, and the rulings that quote those terms. It is built from #1122 (DEV 3's list, comment 7151636911, the base) and nothing else, and opens with the sentence that this repository ships no data, so whoever builds from it brings their own access and their own reading of each source's terms.
  - 533 item 4's five readers are placed: the laptop's launchd jobs as 547 read them; Kalshi's trading-API read for each machine that makes it; sp-web's MLB routes; the window's MLB sync-odds; this repository's own origin.
  - The export pull is marked as not installed on the laptop (547 item 4).
- **scripts/setup_closing_watch.sh, comment only (547 item 4):** the header now says the watch places nothing, and its one read of Kalshi's trading API is the day's unit, on a day a slate or a closing runs. The file keeps its line count.
- No code, test or CI change. Refs #1122.
