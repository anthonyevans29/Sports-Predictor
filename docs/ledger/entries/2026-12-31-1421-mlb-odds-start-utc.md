**2026-12-31 — #1421: the bulk read of MLB's book odds takes each game's start in UTC, not in the machine's own clock (ARCHITECT 2026-12-31 09:48 ET, addendum 844 item 5). DEV 4 (Lane D), #1424.**
- **The ruling, verbatim (844 item 5(a) to (c)):**

  > (a) THE CURE IS YOURS: one small PR, the one line to UTC, with a test that runs under both clocks. A head
  >     by Fri 2027-01-22 12:00 ET, long before the first odds read of 2027.
  > (b) NO STORED 2026 ROW IS REPAIRED (744 item 5(d)).
  > (c) THE COUNT IS WANTED, and it is my block's, on the laptop's copy, in Saturday's morning block: the pairs
  >     you name and where their book prices stand, counts only, with one line of the laptop's time zone. Your
  >     further count for #97, the 2026 games by the UTC hour of their start, rides the same block.

- **What was wrong:** src/adapters/api_baseball.py turned the provider's start into the machine's local time and dropped the zone. The field is documented as UTC, and `find_match` compares it with our stored start, which is UTC. On a machine on Eastern time each start was read four hours early in the season.
- **What it could do:** on a doubleheader alone. With 3 to 7 hours between the two starts, game 2's prices went to game 1; at 8 hours, to no game. Games of one series on different days were never touched. On a machine whose clock is UTC nothing was wrong.
- **What changes:** that one line, and its import. The per-game read in the same sync already used UTC.
- **What does not:** no stored row, model, bar, export, Desk call or timer. Nothing runs the read today: the season is over and the Baseball plan is on the free tier.
- **The Issue stays open** for the count of 5(c), which says whether it bit in 2026. Refs #1421, #97.
