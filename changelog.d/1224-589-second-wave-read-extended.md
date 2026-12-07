## 2026-12-01 (#1224: 589-second-wave-read-extended — the second wave's read takes the eleven pot codes, a pairing mode and leg spreads (read-only tooling; no prediction, export or Desk output changes))
- **scripts/second_wave_read.py (ARCHITECT addendum 589 item 4, DEV 3):** counts only, no ticker wired, no row written.
  - `copy --codes`, default the eleven pot codes: rows by season and status, and the whole-season list's YES or NO per code.
  - `pairing` (new): each candidate series' open events against a copy's stored fixtures through `kalshi_match.place`, as PAIRED / PAIRED IN PART / REFUSED / UNPAIRED counts by ticker first; a refusal is counted, never resolved; two competition rows under a code refuse it; none reads NOT STORED.
  - `kalshi`: each series' leg spreads in whole cents as bucket counts, with the count within and over the sync's own guard; no quote printed.
- **tests/test_second_wave_read.py:** every call faked; the copy a throwaway file under tmp_path, its bytes unchanged.
- **Not yet run:** its runs are the architect's blocks.
