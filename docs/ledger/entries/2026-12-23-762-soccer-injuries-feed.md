**2026-12-23 — The soccer injuries sync's list goes into the availability record at each fetch (ARCHITECT 2026-12-23, addendum 762 item 3; #1052). Built and in review; its migration and its first run are by the architect's blocks after a tag. DEV 4 (Lane D).**
- **The ruling, verbatim: points (a) and (b) in part, and (f):**

  > (a) WHICH LIST IS ASSERTED: the list the sync writes to the injuries table, which is the list v22 is given:
  >     the adapter's one entry for each name, inside the 14-day keep. One injury_status assertion for each
  >     entry, the player's name verbatim, its attrs carrying the type, the reason, the position, and the
  >     entry's fixture id and fixture date. THE RAW ANSWER is kept as the observation's payload with its
  >     sha256, by a raw-bytes hook in the adapter's fetch, under logs/availability as the writer requires. [...]
  > (b) HOW AN ENTRY THAT DROPS OFF CLOSES: it does not. [...] THE LIST AT AN INSTANT is read from the
  >     team's latest observation at or before it whose status is complete or empty: its assertions if
  >     complete, the empty list if empty. A failed fetch is passed over, as the sync itself keeps the old rows
  >     after one. It is read through history(), the one path. The open intervals as_of gives for this source
  >     are not a list and nothing reads them as one [...]
  > (f) THE GUARD's CHANGE: the observations' insert guard is dropped and recreated with the four words by a
  >     named step of the migration script, in one transaction, the guard's SQL printed before and after and
  >     every other trigger shown untouched. It runs by my OPERATOR ONLY block on each machine, after the
  >     .backup, after the tag that carries it. No session runs it on a real store.

- **The step's file on a machine** is `migrate_availability_source_words.py`, with no arguments: a new file that runs the record's migration, so that the deploy lists it (354 item 2(a)).
- **Until that step has run on a machine** its store refuses the new source word. The sync runs as before there, and one line of its output says the reads were not recorded and why.
- Nothing reads the record's soccer facts for a figure. soccer-v23's reader keeps its refusal; 263 item 25's "I rule the mapping with it" is amended by 762 item 3(e): a mapping is ruled inside a declared candidate that reads the record.
- No bar, no date and no held timer moves; no prediction changes. Refs #1052, #830.
