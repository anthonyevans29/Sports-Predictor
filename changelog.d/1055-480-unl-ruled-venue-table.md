## 2026-12-31 (#1055: 480-unl-ruled-venue-table — the national teams' venue flag comes from a ruled table (ARCHITECT 2026-11-23, addendum 480 item 1; rebuilt by 841 item 5(c); #276, #220))
- **src/ingestion/intl_venue_lines.json:** the table, as data: one line per venue id. It holds the two ruled lines, 2618 (Andorra) and 3989 (Spain), and no other.
- **src/ingestion/intl_venues.py:** a ruled line decides; with no line the stored country stands only where the provider's by-id answer names the same one; the rest is unknown, with its cause in the row's `rule`.
  - A played game's flag moves only by the receipted `intl-venue-override --apply`; the daily run counts it as pending. A game to come is derived at once.
  - **Not asked is no news (addendum 857 item 1(a), (c)):** a row keeps its flag at the ground it was stored with until that ground has its by-id answer, and `--apply` never reads such a row as unknown. The first flag at a ground is the daily run's, also after the kickoff; the console names each such row (1(b)).
  - The daily run asks the by-id answer for the grounds of games to come and of new rows, the soonest first, and keeps each. **Cost: one call a ground, once, at most 60 a run.**
  - The country a row holds no longer depends on which countries the day read. Where the provider lists a new row's ground under several, the by-id answer chooses, a ground with a line included; none is stored until it is there.
- **cli.py `intl-venue-override [--db COPY] [--venues-dir DIR] [--by-id-dir DIR] [--apply]`:** new; a dry run by default. **`intl-venue-sync`:** `--by-id-dir`, `--max-by-id-calls`, and three count lines.
- **src/walters/intl_home_abroad.py:** the receipt names the ruled line's country where a line decided the flag, read from the row's own rule.
- **tests/test_intl_venue_override.py:** 126 cases, with invented venue ids. **tests/test_intl_elo_v2.py** takes an invented table, so a ruled line moves the pin test alone. Nothing was run on a stored game.
