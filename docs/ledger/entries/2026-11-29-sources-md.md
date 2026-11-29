**2026-11-29 — docs/SOURCES.md, new: each outside source the code can read, the terms it is read under and the rulings that quote them, built from #1122 and nothing else, with the architect's sentence on what the repository ships (its tests' trimmed provider answers, one line per fixture folder); 533 item 4's five readers placed; the trading-API read listed for each machine that makes it and the export pull as not installed on the laptop; and scripts/setup_closing_watch.sh's header corrected to say its one read of Kalshi's trading API is the day's unit and that the host runs its own sp-closing-watch unit; the four readers and SportsDataIO's key names recorded on #1122 first, then listed (ARCHITECT 2026-11-24, addendum 521 item 4(b); 2026-11-25, addenda 533 item 4 and 547 item 4; 2026-11-29, addendum 593 item 4).**
- **The order, verbatim (ARCHITECT 2026-11-24 18:24 ET, addendum 521 item 4):**

  > 4. DEV 1, with the next records PR:
  >    (a) README.md, under "What it is", and CLAUDE.md, above the Mission: a paragraph headed
  >        "Purpose (the operator, 2026-11-24)" quoting item 1, with "an a" set as "[in] a" and
  >        nothing else touched. The Mission's quotation stays where it is, after it.
  >    (b) A page docs/SOURCES.md, built from #1122 (DEV 3's Issue, opened tonight) and nothing
  >        else: each outside source the code can read, whose terms it is under, the quoted lines
  >        where a ruling quotes them, and one sentence that this repository ships no data, so
  >        whoever builds from it brings their own access and their own reading of each source's
  >        terms. A reviewable head by Tuesday 2026-12-08 12:00 ET.

- **The base and the five readers, verbatim (ARCHITECT 2026-11-25 11:01 ET, addendum 533 item 4):**

  > 4. THE OUTSIDE HOSTS (#1122, comment 7151636911): accepted as the base of docs/SOURCES.md (DEV 1,
  >    12-08 as ruled). The five readers the record does not settle:
  >    (a) THE LAPTOP'S launchd JOBS (the closing watch and its families; the four capture-odds jobs):
  >        my read-only block on the laptop, today or tomorrow, says what is installed and loaded.
  >        I rule from its console, the capture-odds jobs and 522 among them.
  >    (b) TWO SENTENCES THAT DISAGREE: closing.py says the watch's one read of Kalshi's trading API is
  >        the slate's day unit; the laptop's setup script says its job never opens that API. DEV 1:
  >        one Issue (class finding, track ops, size S), both lines quoted, no fix until I rule
  >        from (a)'s console.
  >    (c) sp-web's MLB routes on the host: by hand only, and that source refuses the host. One line in
  >        SOURCES.md; no Issue.
  >    (d) THE WINDOW'S MLB sync-odds, outside SP_SKIP_FAMILIES and the sync hold: quiet only while no
  >        unfinished MLB game is stored on the host. No build. It goes into my MLB lane declaration
  >        on #97 (by 12-18): the plan's renewal comes before the first stored 2027 game.
  >    (e) The registry's fetch of this repository's own laptop branches: our own origin. Listed,
  >        nothing owed.

- **The ruling on #1133, verbatim (ARCHITECT 2026-11-25 17:01 ET, addendum 547 item 4):**

  > 4. #1133, RULED: closing.py's SENTENCE IS THE TRUE ONE. A slate or a closing run reads the day's unit,
  >    and that read opens Kalshi's trading API when the day has no unit file. The laptop's watch
  >    runs both for MLB in season, so its job does open that API, for that one read. The setup
  >    script's sentence was true when it was written and has not been since the day's unit.
  >    DEV 1: correct the comment at scripts/setup_closing_watch.sh:6 to say so: it places nothing,
  >    and its one read of Kalshi's trading API is the day's unit, on a day a slate or a closing
  >    runs. A comment only; it rides the docs/SOURCES.md PR (12-08), which lists that read for
  >    each machine that makes it, and the export pull as not installed on the laptop.

- **DEV 1's four questions, ruled, verbatim (ARCHITECT 2026-11-29 08:43 ET, addendum 593 item 4):**

  > 4. DEV 1 — #1189 (docs/SOURCES.md), YOUR FOUR QUESTIONS, each read by me in the code at 786ec407.
  >    (a) Q1, THE CLOSING WATCH's COMMENT: YES, one more comment line in #1189. The sentence that the host
  >        runs no timer for it is stale since the cutover. Write what is true from the deploy files: the
  >        host runs its own unit, installed by the host's own scripts, and this script installs the
  >        laptop's job alone. Name the unit as the repo names it. No other line of the script changes.
  >    (b) Q2, THE P1: THE FINDING IS RIGHT AND MY SENTENCE WAS TOO WIDE. The fixtures are mine: trimmed
  >        provider answers ordered for tests by addenda 67 and 68, 83 item 5(c), 127 item 3(b) and 147
  >        item 1, each with a README that says so. THE SENTENCE, REWORDED BY ME: "This repository ships no
  >        data but the trimmed provider answers under tests/fixtures, which its tests read; each folder's
  >        README names the ruling that ordered it. Whoever builds from it brings their own access and their
  >        own reading of each source's terms." Under it, one line per fixture folder: its source and its
  >        ruling, from the README, nothing of a payload. A folder with no README is named as that.
  >    (c) WITH (b): the fixture folders go on #1122, ONE comment of yours: each folder, its source, its
  >        ruling, its file count. I put it to the operator; what the log accepts is his. tests/fixtures
  >        is also a line of 562's inventory. Nothing is removed (562).
  >    (d) Q3, THE FOUR READERS AND SportsDataIO's TWO KEY NAMES: #1122 FIRST, THEN THE PAGE. Each reads a
  >        source the log already holds; none is a new source. ONE comment of yours on #1122: each reader by
  >        file, the source, the machine, key NAMES only. Then the page lists them from that comment.
  >    (e) Q4 IS ITEM 5. The page's line 67 stands as written: it quotes the ruling, and the code is mended
  >        to it, not the page to the code.
  >    (f) THE REVIEW: round 2's three went to #1190 by the stop rule, as you did. One round is left; ask
  >        for it once, after the push that carries (a) to (d). Money path it is not: I read it for merge
  >        after that round.

- **What changed:**
  - `docs/SOURCES.md`, new. It opens with the sentence as 593 item 4(b) rewords it and one line per fixture folder (its source and ruling from its README; value_shadow has none), then has one section per outside source in #1122's body and DEV 3's list (comment 7151636911). Each section gives what reads the source (files only, with no line numbers), the machine, the terms as #1122 records them, and each ruling's quoted lines with its addendum and item.
    - 533 item 4's (a) to (e) are each placed.
    - 547 item 4's two asks are in: the trading-API read is listed for each machine that makes it, and the export pull is marked as not installed on the laptop.
    - 593 item 4(c) and (d): two comments on #1122 first, the fixture folders (7257127557) and the four readers with SportsDataIO's key names (7257127412); the page lists the readers from the second. With them, #1190's three: ntfy.sh as the default server with `NTFY_SERVER`, the trading API's two hosts as defaults with `KALSHI_TRADE_BASE` and `KALSHI_DEMO_BASE`, and SportsDataIO's key names.
    - 593 item 4(e): MoneyPuck's line stands as written; the probe's default list is DEV 4's to mend (593 item 5).
    - "Kept elsewhere" says #1122 stays the Issue of record, and that a change to a source's terms or route is a ruling, not an edit of the page.
  - `scripts/setup_closing_watch.sh`, lines 5 to 8, comment only:
    - "never opens Kalshi's trading API" becomes 547 item 4's words.
    - "The host runs no timer for it" becomes what the deploy files say, by 593 item 4(a): the host runs its own unit, sp-closing-watch.timer and sp-closing-watch.service (NFL, SOCCER), installed by deploy/hosting/install.sh; this script installs the laptop's job alone. That is the one line added to the PR's head (213 lines to 214), and no other line changes. Against main, header lines 5 and 6 become lines 5 to 8, and main's blank comment line after them carries 547's third line.
- **How it was checked:** three independent reads, one each for quote fidelity, faithfulness to #1122 and to the code, and privacy. They found no blocker and 13 minor findings. 11 are fixed; the other two (the separator and line 7's host sentence) were put to the architect and are settled by 593 item 4(a). Two review rounds: round 1's seven findings were two fixed and five ruled by 593 item 4; round 2's three went to #1190 by the stop rule and are fixed here.
- No code, test or CI change. No bar, date or held timer moves.
