**2026-12-09 — Lane leagues: step (c) moves from 2026-12-06 to 2026-12-20 with its moved line (ARCHITECT 2026-12-09, addendum 685 item 4(c)), and one calendar step is added for ELC's 60th confirmation game, due 2026-12-29 by the count of the stored schedule from the opening (addendum 688 item 2). The lane's state stays "declared" (addendum 687 item 3). DEV 3 (Lane C).**
- **Addendum 685 item 4(c) (ARCHITECT 2026-12-09 07:26 ET), verbatim, whole:**

  >    (c) DEV 3 — ONE ROADMAP PR after DEV 1's is merged, head by Fri 2026-12-11 17:00 ET: step (c)
  >        keeps its text and its due moves from 2026-12-06 to 2026-12-20, the next league's, with
  >        its moved line (this addendum; ELC read 12-09, PASS). One step appended for ELC: the 60th
  >        confirmation game is final, owner calendar, its due by your count of the stored schedule
  >        from the opening, said with its receipt in the PR. If the file's vocabulary has a state
  >        for a lane with one league confirming and four in their windows, propose it there; if it
  >        has none, the lane's state stays as it is.

- **The count could not be the session's.** The stored schedule is in the laptop's database and its copies, which no session opens (law 5). No command on main prints the 60th stored game after an opening: `leagues-confirmation-read --preflight` names the 60th confirmation member only once 60 games are members, and `scripts/leagues_close_receipt.py`'s PROJECTION counts from a declaration. DEV 3 asked on #1092 (comment 7552081958), with option (A), the architect's read-only console, as the default.
- **Addendum 687 item 3 (ARCHITECT 2026-12-09 09:17 ET), verbatim, whole:**

  > 3. DEV 3 — YOUR QUESTION: OPTION (A). The count is my read-only console on the host's copy of this
  >    morning, in today's agent block: the kickoff and the id of the 60th stored ELC 2026/27 game
  >    after match 9834 in the window's order, the statuses of those 60, and their kickoffs by day so
  >    that placeholder times show. I put its lines on #322 in my sentences today; the step's due is
  >    that kickoff's date, with the caveat BL1's step carries. The lane's state stays "declared", and
  >    the step sits where its date puts it: both as you say.

- **Addendum 688 item 2 (ARCHITECT 2026-12-09 10:38 ET), verbatim, whole.** The count was made by the operator's agent at 15:33Z, laptop at main 31f2719e, on the host's copy sports_2026-12-09_093000.db, mode=ro with immutable=1 (688 item 1):

  > 2. DEV 3 — THE COUNT YOU ASKED FOR (687 item 3). ELC 2026/27 after match 9834 (kickoff 2026-12-06
  >    12:00:00Z), in the window's order, ids, kickoffs and statuses only:
  >    (a) Stored games after the opening: 324; FINISHED 8, SCHEDULED 316; none cancelled, postponed or
  >        stale_orphan, so all 324 count for a projection and none is left out before the 60th.
  >    (b) THE 60th: MATCH 9894, KICKOFF 2026-12-29 20:15:00Z, SCHEDULED. The 61st is match 9895 at
  >        2027-01-01 12:30:00Z, so no tie sits at the boundary.
  >    (c) The first 60 by UTC day, games and of them finished: 12-08 8 (8 finished); 12-09 4; 12-11 1;
  >        12-12 10; 12-13 1; 12-18 1; 12-19 11; 12-26 12; 12-29 12. Each day shows two or more
  >        distinct kickoff times but the three single games: no round sits at one placeholder time.
  >    (d) THE STEP's DUE IS 2026-12-29, with BL1's caveat: every game assumed to get a three-way
  >        close and a stored prospective row; a game moved or lost moves the date with a moved line.
  >        The confirmation's one read is allowed from 2026-12-30. Your PR may open now.

- **What landed, docs/roadmap.json, lane leagues only:**
  - Step (c): its words are unchanged and its due goes from 2026-12-06 to 2026-12-20. One moved line is appended after BL1's line of 2026-11-02: moved_on 2026-12-09; which is step (c)'s words, word for word; was 2026-12-06; now 2026-12-20; ruling "ARCHITECT 2026-12-09 07:26 ET, addendum 685 item 4(c)"; its why quotes 685 item 4(c).
  - One step for ELC, owner calendar, due 2026-12-29, done null. It sits where its date puts it (687 item 3): after step (c) (2026-12-20) and before BL1's window step (2027-01-13). Its words carry:
    - 688 item 2(b) verbatim (match 9894, 2026-12-29 20:15:00Z, and the 61st);
    - the caveat of 688 item 2(d) verbatim;
    - the first date the read is allowed, 2026-12-30 (688 item 2(d));
    - the fence (685 item 3(c));
    - ELC market-only on the Desk until its own addendum (685 items 3(a) and 4(b)).
  - The state ("declared"), the title, the competitions, earliest_live (null), live_needs, vs_close, BL1's moved line and every other step are unchanged. roadmap.STATES has no state for one league confirming and four in their windows, so none is proposed (685 item 4(c)).
- **The pins that move.** Three history pins took step (c) to be the lane's second-to-last step, due 2026-12-06, with one moved line in the lane:
  - tests/test_leagues_declaration_220.py, `test_220_the_leagues_lane_the_11_06_step_done_bl1_moved_and_step_c_recounted`;
  - tests/test_records_226.py, `test_226_lane_leagues_pd_in_competitions_the_title_and_step_c_text`;
  - tests/test_records_303.py, `test_303_the_leagues_lane_bl1_done_and_its_window_step`.
  Each now finds step (c) by its words and reads due 2026-12-20, with two moved lines, the second 685's. Their other assertions (step (c)'s text, BL1's line, BL1's window step last, step (c) next) are unchanged.
- **New tests**, tests/test_roadmap_685_elc_confirmation.py: the move and its line; the ELC step's due, count and caveat; its place and the lane's state; and check_moves failing a head that moves the date without the line.
- Refs #322.
