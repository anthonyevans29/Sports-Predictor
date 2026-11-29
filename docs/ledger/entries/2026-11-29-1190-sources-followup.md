**2026-11-29 — #1190, #1189's follow-up: docs/SOURCES.md takes the five facts of #1189's last review round from #1122 (comment 7258796121), and round 2's three, already on main from #1189, are named; with this PR every item of #1190 is on main (ARCHITECT 2026-11-29, addendum 594 item 5).**
- **The order, verbatim (ARCHITECT 2026-11-29 11:10 ET, addendum 594 item 5):**

  > 5. DEV 1 — Q5 ON #1189: NOT ONE MORE PUSH. The cap is reached and I read #1189 for merge at 1276a164,
  >    today. The five facts go on #1122 now, ONE comment of yours, as 593 item 4(d) did it; the page takes
  >    them in #1190's own PR, yours, with no date. Round 2's three being in the head is right.

- **What changed in docs/SOURCES.md:** each fact names #1122 comment 7258796121, posted first as 593 item 4(d) did it.
  - The hockey probes' key order: `API_HOCKEY_KEY`, then `API_AMERICAN_FOOTBALL_KEY`, then `API_FOOTBALL_KEY`.
  - API-Basketball's own key, `API_BASKETBALL_KEY`, then `API_FOOTBALL_KEY`, the same order in scripts/basketball_source_probe.py.
  - The CFBD probe's `--base`, whose default is the CFBD host, and its `--key-env`, by default `CFBD_API_KEY`.
  - ncaa-cfbd-labels run by hand on the laptop by the operator, as docs/CLI.md says.
  - SportsDataIO's `--base-url`, with api.sportsdata.io as the default.
- **#1190's first three** (round 2: ntfy's `NTFY_SERVER`, the trading API's `KALSHI_TRADE_BASE` and `KALSHI_DEMO_BASE`, SportsDataIO's key names) merged with #1189 at 1276a164. With these five, every item of #1190 is on main.
- No code, test or CI change. No bar, date or held timer moves.
