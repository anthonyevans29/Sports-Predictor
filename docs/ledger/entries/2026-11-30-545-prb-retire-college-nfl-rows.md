**2026-11-30 — The retirement command, retire-college-nfl-rows: the college competition's memberships and matches of the NFL set retired by the shape, every season, a row going only with one NFL twin and nothing on it, every other row refused and named with exit 2, the whole run refused on a wrong set, the placeholder exempt by its primary id; a dry run by default, the apply in one post-checked transaction (addendum 545 items 1 and 2, PR-B; addendum 542 item 2; DEV 3's plan, #1127 comment 7175101137; #1127).**
- **Ruling (545 items 1 and 2), verbatim:**

  > 1. DEV 3 — YOUR PLAN ON #1127 (comment 7175101137) IS READ WHOLE AND ACCEPTED, nine days early, with
  >    your report of 21:52Z beside it. (a) to (g) stand as you wrote them. THE SIX:
  >    Q1. DELETE, after every count is zero. A mark would leave the row where the pages you named
  >        still show it. The block's own backup is the way back.
  >    Q2. EVERY SEASON. The shape governs; an NFL club has no college game in any year.
  >    Q3. ALL OF THEM: no twin or two, the pair reversed, another kickoff within 12 hours, a score
  >        the NFL row lacks or contradicts, any row that hangs on it, and the row whose id is the
  >        table's highest.
  >    Q4. BOTH. An NFL set of more than 32, or a set team with no NFL row, refuses the whole run: it
  >        would mean the set is wrong, and a wrong set is the one way this command could reach a
  >        real college team. And a membership stays while its team still holds a college match
  >        the command did not remove.
  >    Q5. NO OVERRIDE IN THIS BUILD. A refused row stays, named, and exits 2. If the preflight on
  >        either machine's copy refuses one, I rule that row then, and the remedy is its own
  >        change with its own review. An option that takes ids is not built for a case nobody
  >        has seen.
  >    Q6. YES: the placeholder is exempt, by its primary id, in PR-A and in the command's set,
  >        each pinned with a test in which the placeholder holds an NFL membership (527 item 1(7)).
  >    ONE LINE MORE FROM YOU, by code, no run, on #1127 by Friday 12-04: does the paper record's
  >    count of that row enter any figure it keeps, or only a count of finished games?
  >
  > 2. DEV 1 BUILDS BOTH, each its own PR, money-path, to the plan as ruled.
  >    PR-A, 542 item 1(a) alone (stop rule (5)): a reviewable head by Friday 2026-12-04 12:00 ET. It
  >        stops the list growing: two clubs on Tuesday, six on Wednesday.
  >    PR-B, the command retire-college-nfl-rows: a reviewable head by Tuesday 2026-12-15 12:00 ET.
  >    Then, per machine and from that machine's own read: my preflight on a copy, and the apply
  >    in my OPERATOR ONLY block after its backup; on the host after the tag that carries both.
  >    If either date cannot stand beside 497's steps, say so today; I move a date of mine, never
  >    a review.
  >    UNTIL THE APPLY: nothing is removed or edited by hand on either machine, and the local pages
  >    that show row 66178 under college are known to be wrong about it. MINE: I read tomorrow
  >    morning's college Kalshi line for a refusal that names one of the six clubs.

- **What landed:**
  - `src/ingestion/college_nfl_retire.py` (new). `find()` is read-only and runs unchanged on the live file (mode=ro), on a copy (mode=ro + immutable=1) and inside the apply's transaction.
  - The set: `IngestionService._nfl_members` (any season, PR-A's set), less the placeholder by `is_placeholder_team` on its primary `api_american_football` id (Q6), never an id a merge recorded.
  - Every season (Q2): the college competition's memberships of a set team, and its matches either of whose teams is in the set.
  - A match is planned `retire (NFL twin N)` only with ONE NFL row of the same home and away ids (`score_orientation.orientation` SAME) at the equal kickoff, its status neither STALE_ORPHAN nor CANCELLED, and nothing on it. Every other match is `REFUSED —` with each reason (Q3): no NFL twin; two NFL twins; the pair reversed in the NFL competition within 12h; the pair at another kickoff within 12h (`match_dedupe.WINDOW_H`); a score the NFL row lacks or contradicts (`score_orientation.SCORE_PAIRS` and full_time_result, wherever the college row holds one); rows hanging on it (`match_dedupe._fk_tables`, every column referencing matches.id); record rows on it (`match_dedupe.record_rows_on`); its id the table's highest (matches.id has no AUTOINCREMENT).
  - A membership is refused while its team holds a college match this run does not remove (Q4), or has team_ratings on the college competition (plan (b)).
  - Whole-run refusals, nothing written, exit 2: a set of more than 32 (`nfl_backtest.NFL_EXPECTED_TEAMS`, pinned equal); a set team with no matches row in the NFL competition (Q4); the ORM's references to matches.id and the live file's (PRAGMA foreign_key_list) disagreeing (plan (b)); a live foreign key naming competition_teams; the record unreadable.
  - The receipt: one `[match]` line per college row (id, season, kickoff, teams, status, score, `provider_orientation`, the mark that goes with the row), one `[membership]` line per membership, `record rows on retired match ids: N` (`record_line`), `fingerprint <sha256>`, then `retire-college-nfl-rows · DRY-RUN (nothing written)|APPLIED · memberships N · matches N · refused N`, or `retire-college-nfl-rows: nothing to retire` (plan (f), exit 0, dry run and apply alike).
  - `cli.py retire-college-nfl-rows`: a dry run by default on the live file mode=ro (no file: refused, never created); `--db COPY`, the preflight, through `mlb_pitchers_gate.check_db` (never under data/, never the configured DB), never the live file and never with a sidecar; `--apply --backup PATH --fingerprint HEX` (plan (e)) under the DB lock, `_verify_backup` on matches first. The apply plans again inside BEGIN IMMEDIATE and is refused, nothing written, on any other fingerprint. It then deletes by Core DELETE (each membership by competition, team and season; each match by id) and post-checks in the same transaction: total_changes equals the plan, every deleted key gone, nothing referencing a deleted id, the NFL competition's matches and memberships and the teams table unchanged. Any failure is `ROLLED BACK (nothing written): <why>`, exit 1.
  - No option takes ids (Q5): the options are `--db`, `--apply`, `--backup` and `--fingerprint`, pinned. A refused row stays, named, exit 2; the rest of an apply is written.
  - docs/CLI.md: the command's row, after merge-teams, with Q1 to Q6 verbatim.
  - Tests: `tests/test_545_retire_college_nfl_rows.py` (new, 81), on throwaway DBs and copies under tmp_path only.
- **Choices named for the architect:**
  - "Not retired" is read as a status other than STALE_ORPHAN, and CANCELLED is read as no twin too (the conservative side). The reversed pair and the other kickoff refuse whatever the NFL row's status.
  - "The pair reversed" (Q3) is read within 12 hours of the college row's kickoff, as "another kickoff" is; Q3's words bound only the second. Unbounded, every divisional rematch would refuse every college row of its pair. A reversed NFL row at the equal kickoff with no SAME twin still refuses as no twin.
  - "A set team with no NFL row" is read as no matches row in the NFL competition, any season and any status. The 32 are counted after the placeholder's exemption.
  - team_ratings on the college competition refuse that team's memberships only, not its matches.
  - A membership stays while its team holds a college match of ANY season this run does not remove (Q4, read literally): every membership of that team stays.
  - The whole-run refusals on the two reference lists, a reference to competition_teams and an unreadable record are the plan's (b) read as refusing the whole run; a machine whose table predates a foreign key would trip the first. The guards run first, even where there is nothing to retire.
  - An apply with a refused row deletes the rows planned retire and exits 2 (Q5's "a refused row stays, named, and exits 2" read per row; Q4 alone refuses a whole run).
  - `--fingerprint` binds the apply to the dry run it follows; it takes no ids. It is the sha256 of every receipt line the dry run printed above it (each row's season, kickoff, teams, status, score and provider_orientation with its plan and reasons), so a change to anything the operator read refuses the apply, a row still planned retire included (Codex P1 on #1217). A write that changes no printed line does not move it.
  - `--backup` is refused when it is the live file or a hard link to it (`samefile`), beside `_verify_backup`'s checks (Codex P1 on #1217); `_verify_backup` itself, shared with the other --apply commands, is unchanged.
  - A DB behind the code in the apply's own read rolls back with exit 1 (the dry run before it refuses with exit 2).
- **Not in this PR:** no apply and no run on any machine (the architect's preflight on each machine's copy and the OPERATOR ONLY block follow); no chain, closing-watch or laptop-routine step; service.py, sync-teams and PR-A unchanged; no stored row touched. NCAA has no model: no prediction output changes, no gate applies.
- Nothing here moves a bar, a date or a held timer.
