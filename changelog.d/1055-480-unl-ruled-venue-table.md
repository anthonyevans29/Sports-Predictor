## 2026-12-31 (#1055: 480-unl-ruled-venue-table — the national teams' venue flag comes from a ruled table (ARCHITECT 2026-11-23, addendum 480 item 1; rebuilt by 841 item 5(c); #276, #220))
- **src/ingestion/intl_venue_lines.json:** the table, as data: one line per venue id. It holds the two ruled lines, 2618 (Andorra) and 3989 (Spain), and no other.
- **src/ingestion/intl_venues.py:** a ruled line decides; with no line the stored country stands only where the provider's by-id answer names the same one; the rest is unknown, with its cause in the row's `rule`.
  - A played game's flag moves only by the receipted `intl-venue-override --apply`. A game to come is derived at once.
  - A row keeps the country it was stored with while its venue id stands.
- **cli.py `intl-venue-override [--db COPY] [--venues-dir DIR] [--by-id-dir DIR] [--apply]`:** new; a dry run by default. **`intl-venue-sync`:** `--by-id-dir`, `--max-by-id-calls`, and two count lines.
- **tests/test_intl_venue_override.py:** 70 cases, with invented venue ids. Nothing was run on a stored game.
