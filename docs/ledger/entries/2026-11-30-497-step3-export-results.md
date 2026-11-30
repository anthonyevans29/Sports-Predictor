**2026-11-30 — 497 step (3), export-results, the mlb MLB call, a truthful exit: a slate day whose results export raised now ends the run with `export-results: N slate day(s) failed (results export raised) for mlb MLB: <dates>` and exit 1, after everything it printed and wrote before; a day with no graded game stays the routine state, `No graded games for <day> (not evaluated yet, or none that day).`, exit 0; every soccer path and every other competition is unchanged, byte for byte, so the soccer swallow stays #1102's own item; no sp_run, stop rule or go_on changes (addendum 497 Q1, Q2, Q4 and item 2; 551 item 1(e) with 557 item 3 Q1; #1102).**
- **Ruling (497 Q1), verbatim:**

  >    Q1. A ROUTINE STATE EXITS 0 AND PRINTS ONE LINE THAT NAMES IT (no open markets, a holdout too
  >        small to compare, a day with no game). No code of its own: a code only the laptop reads
  >        would mean two things on two machines. The line's words are pinned by a test.

- **Ruling (497 Q2), verbatim:**

  >    Q2. export-results: the mlb MLB call alone first, as you scoped it. The swallow under the soccer
  >        results export is ADDED TO #1102 as its own item and is not touched yet: a non-zero there
  >        stops soccer-morning-after before the host's tally, so it ships only with my ruling on that
  >        chain's go_on, which is a stop rule and is mine.

- **Ruling (497 Q4), verbatim:**

  >    Q4. YES, THEY COUNT. Each PR states, as a count of requests and never as money, the most
  >        requests per day its command's reruns can add, beside the provider's daily limit by name.

- **Ruling (497 item 2), verbatim, its sentence in its line context:**

  > 2. THE ORDER, yours with two changes: (0) the dropped-rows count of Q7; (1) dedupe-matches;
  >    (2) improve; (3) export-results, the mlb MLB call; (4) results-tally by Q8; (5) nhl-goalie-sync
  >    by Q6; (6) sync-teams NCAA; (7) the three Kalshi commands with Q3's throttle; (8) sync-matches
  >    LAST, and not before I have ruled, chain by chain, which chains go on past it. Each is its own
  >    money-path PR; none touches sp_run, a stop rule or a go_on.

- **Ruling (551 item 1(e)), verbatim:**

  >    (e) THE THREE TEXTS YOU NAME AS NOW STALE (the routine's docstring, the README's paragraph, the
  >        CLI page's row) are corrected in your next records PR, comments and prose only. FROM STEP
  >        (2) ON, each step's own PR corrects its own line in those three texts; a comment in the
  >        routine's file is not its code, and 497 item 2 is not touched by it.

- **Ruling (557 item 3 Q1), verbatim:**

  >    Q1. THE RUNBOOK'S COPY (docs/specs/h2-cutover-runbook.md, the list of commands that can end a
  >        failure with exit 0) TAKES THE SAME CORRECTION IN #1157, prose only. It is a fourth text of
  >        the same statement, the operator and I read the runbook, and a stale count there is not
  >        left until step (2). You were right to ask before touching a text I had not named. FROM
  >        STEP (2) ON, 551 item 1(e) reads FOUR texts: each step's own PR corrects its own line in
  >        all four.

- **What landed:**
  - The failure: a slate day whose writer (src/walters/export.py export_results) raised, a DB or SQL error in its query, the grading close, a closing or slate file read, the totals pulse or the JSON dump; under `--days N` also an earlier day that raised after the writer, counted "failed" as before. The red `✗ Results export failed: <e>` line, unchanged, is printed as before: no file is written for a day whose writer raised, and an earlier day that raised after its writer may have its file on disk (cli.py's own red line says so); then, after every line the run printed (the `results window:` line included under `--days N`) and every file it wrote, `export-results: N slate day(s) failed (results export raised) for mlb MLB: <dates>` is the very last line, and the run exits 1.
  - The scope (Q2): `Sport.MLB` with the code exactly `MLB`, that is `--sport mlb` or `--sport baseball` with `--competition MLB` and the bare command's defaults, whatever `--days`; the laptop routine's step 4 and mlb-morning's step are this call. Every other sport and competition, soccer-morning-after's `--days 7`, soccer-refresh's bare PL call and an mlb code other than `MLB` included, keeps its output and exit 0 byte for byte.
  - The routine state (Q1): a day with no graded game already prints one line that names it, `No graded games for <day> (not evaluated yet, or none that day).`, writes the file with count 0 and exits 0. It is unchanged (no second line is added, so step 4's off-season output is identical), and its words are now pinned by a test.
  - Unchanged exits: an unknown competition code refuses, exit 2; an exception after the writer at `--days 1` (the file write among them) was already a traceback with exit 1.
  - The proof by test, tests/test_497_step3_export_results.py (25): each failing mlb MLB run's output is the same run's with the new helper made a no-op (the base command) plus the one last line; each soccer and other-competition run with a failing writer is identical to the base, exit 0, and the soccer lines are pinned literally.
  - The four texts (551 item 1(e); 557 item 3 Q1), prose only: deploy/hosting/laptop_routine.py's docstring, README.md's routine paragraph, docs/CLI.md's laptop_routine row and docs/specs/h2-cutover-runbook.md's routine paragraph now name seven of the twelve: built on main when they said nine, this branch said eight, and after #1210 (497 step (2), improve) merged on 2026-11-30, main was merged in and they say seven; export-results (step 4, the mlb MLB call) leaves the list with its own note after improve's; dedupe's "the nine" now reads "those above" / "them". tests/test_laptop_routine.py pins the docstring. docs/CLI.md's export-results row gains its Exit paragraph.
- **Q4, the count:** the most requests per day this command's reruns can add is **0**, against API-Sports' daily limit (the Baseball API plan, on the free tier since 2026-11-25) and the MLB Stats API's. export-results calls no provider: it reads the database and the local closing and slate files under exports/ (chains.py lists it in UNMETERED). The laptop routine runs it once a day as step 4 and retries no step; no host timer runs it (sp-mlb-morning.timer is not enabled, and the MLB sync hold is on); a retry by sp_run, were the timer ever enabled, would read no provider either, and the new line matches none of its transient classes (a test pins it).
- **What changes for a reader of exits:** on a day the mlb MLB results export raises, the laptop routine's step 4 reads `exit 1`, its last line the named line, and the routine exits 1; the next step still runs. On the host, mlb-morning's export-results step would stop that chain before results-tally if the timer were ever enabled (it is not); that is the chain's ruled stop rule, unchanged.
- **Not in this PR:** sp_run, chains.py, closing.py, bootstrap.py and laptop_routine.py's code; a stop rule or a go_on; the soccer results export's swallow under soccer-morning-after and soccer-refresh (added to #1102 by 497 Q2, not touched); src/walters/export.py; any prediction output, model or threshold.
- Nothing here moves a bar, a date or a held timer.
