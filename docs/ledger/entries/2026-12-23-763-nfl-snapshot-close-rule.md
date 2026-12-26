**2026-12-23 — The NFL and college 1X2 snapshot is written under the close's own rule (ARCHITECT 2026-12-18, addendum 731 item 2; 2026-12-23 09:40 ET, addendum 763). Built and in review; it reaches the record at the tag that carries it. DEV 4 (Lane D).**
- **The ruling (ARCHITECT 2026-12-23 09:40 ET, addendum 763 item 2), verbatim, points 1 to 4 and 8:**

  > 1. THE CUTOFF: (B). A fetch stamped at or after the kickoff writes no session, strictly before as the
  >    page's close reads. An in-game price is never a close (the contract's first line). The Odds rows are
  >    replaced as today. In the PR body say what the other two writers do with such a fetch, read and not
  >    changed; if either writes a session from one, DEV 1 opens an Issue for it.
  > 2. ROWS AND NO COMPLETE BOOK: (C). One progress line a game, the competition and the teams, never a book;
  >    the ids in the result; cli.py untouched; the summary still the last line.
  > 3. THE PROVIDER STAMP: (A), the oldest over the rows the close priced, by the helper the other two writers
  >    use.
  > 4. THE TWO RECORD LINES: (i) as you say, in place. (ii) YES, that is "corrected in it": a record is
  >    corrected by a later dated line that quotes it, never by editing the old one. The fragment quotes the
  >    line of 10-02 and says what held from 10-02 to the tag.
  > 8. WHERE THE CUT FALLS: YES, that is enough, with point 6's argument. No marker and no second source
  >    string: either would split every reader's series for two rules that sit within a tenth of a point of
  >    each other (731 item 2(b)). The fragment and the release record name the cut; the release record names
  >    the deploy's instant.

- **What changes:** `sync_odds_nfl` (src/ingestion/service.py) calls `close.close_1x2` over the fetch's Odds rows as stored, as `sync_odds` and the MLB writer already do. It alone passes our kickoff as the cutoff, strictly before. A session is written only where a complete book stands; n_books counts complete books; one book's two bets count once.
- **THE CUT:** every session `sync_odds_nfl` stored before the tag that carries this PR is pooled (every 1X2 offer, normalised once) and stays as stored. Both kinds sit under one source string with no marker. A hand-run `sync-odds --competition NFL` or `NCAA` already stored its sessions by the close's rule under the same string, and no column tells them apart. There is no backfill.
- **A finding, not changed here:** `sync_odds`, the general writer, passes no cutoff. A game whose fetch lands after its kickoff inside a run gets a session stamped after kickoff. The MLB writer refuses such a game whole. 763 item 2 point 1 gives the Issue to DEV 1.
- No bar, no date and no held timer moves; no prediction changes. close.py is imported, not edited. Refs #1141.
