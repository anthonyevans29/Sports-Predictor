**2027-01-02 — leagues-elc-v1's confirmation, read ONCE on 60 more games: NOT CONFIRMED. The laptop's record branch merged byte-identical, and the test pins of the recorded state (ARCHITECT 2027-01-02, addenda 877 item 3, 878 items 1 to 4, 879 item 3). The candidate's mean log-loss is 1.162814 against the close's 1.115752 on the same 60 games, above by 0.047063. The entry is closed; ELC stays market-only on the Desk. The bar did not move. DEV 1 (Lane A), #1461.**
- **The order, addendum 879 item 3, verbatim:**

  > 3. THE CHAMPIONSHIP's RECORD IS ON ITS BRANCH (878 item 4).
  >    (a) THE BRANCH, by the operator's block at 13:18Z: laptop/leagues-elc-v1-confirmation-record at
  >        d3a1a2d31b190576e16e15d9f32f8b7c89a74ca5, one commit on main be75c0d8. I fetched it and read it myself.
  >        Three files and nothing else: docs/registry/experiments.json,
  >        docs/registry/ids/leagues-elc-v1.confirm.txt (60 lines, the file's sha256 45530ef0e3d5d70a) and
  >        docs/registry/leagues-elc-v1.confirm.started.json. In experiments.json one entry differs from main's,
  >        leagues-elc-v1, in two keys, confirmation and status; 29 entries before and after, in the same order.
  >    (b) THE CONFIRMATION as the command wrote it: at 2027-01-02T13:06:52Z; outcome NOT_CONFIRMED; n_scored 60;
  >        ids_sha256 10fe8d70ac096da5; the 60 members are matches 9835 to 9894, distinct, and the ids file is
  >        those 60; log_loss 1.1628144628870236 and reference_log_loss 1.1157515067300305; the opening match 9834
  >        at 2026-12-06T12:00:00Z and the first game match 9835 at 2026-12-08T19:45:00Z; none took no slot; the
  >        audit 60 present, none missing, no finding; the copy's sha256, the pages' digest and count, my word of
  >        877 item 3 and the fingerprint, each as the preflight and the read printed them; the ruling is 877 item
  >        3(c)'s, equal by its sha256 (d38cc42534553227). The status is closed.
  >    (c) DEV 1 — THE RECORD PR IS YOURS NOW: that branch, byte-identical, nothing added to it (684 item 3(c)).
  >        It is the first merge after the tag is cut.
  >    (d) CLAUDE.md's SOCCER PARAGRAPH, in your next records PR. The sentence on leagues-elc-v1 keeps its words
  >        to "(addendum 685);" and what follows them there, from "ELC is CONFIRMING" to "its own addendum.", is
  >        replaced by:
  >        "its confirmation on 60 more at the same bar was read ONCE on 2027-01-02 and was NOT CONFIRMED
  >        (1.162814 against the close's 1.115752 on the same 60 games, above by 0.047063; addendum 878); the
  >        entry is closed, ELC stays market-only on the Desk and shadow through 2026/27, and the successor lane
  >        (#656) carries it. The bar did not move."
  >    (e) DEV 3 — THE ROADMAP PR (878 item 4(c)): lane leagues' step "ELC's confirmation" is done 2027-01-02,
  >        with this receipt, and no other key of the lane changes:
  >        "addenda 877, 878 and 879 (ARCHITECT 2027-01-02): leagues-elc-v1's confirmation was read ONCE by the
  >        operator's block at 13:06Z on the host's copy of 2027-01-02 09:30Z, on the 60 games after match 9834
  >        (matches 9835 to 9894): NOT_CONFIRMED, the candidate's mean log-loss 1.1628144628870236 against the
  >        close's 1.1157515067300305 on the same 60 games, above by 0.047063; the entry is closed; the record is
  >        commit d3a1a2d3. ELC stays market-only on the Desk and shadow through 2026/27 and the successor lane
  >        (#656) carries it. The bar did not move."
  >        It merges after the record PR.

- **The merge:** laptop/leagues-elc-v1-confirmation-record at d3a1a2d3, `--no-ff`, on main be75c0d8. Three files and no other, all under docs/registry; `git diff d3a1a2d3 HEAD -- docs/registry` is empty. The outcome is in the branch; nothing is recorded here.
- **The fence:** with the record the Championship's fence ends, as the unchanged code reads it (`leagues_window.lifted`: a recorded confirmation; 448 item 1(b); 685 item 3(c); 878 item 3(c)). After it the Championship's games are under 694 item 2(d), in 878 item 3(c)'s words: "nobody computes a figure of a successor on them until a declaration says so."
- **What that moves, with no code change:** the close's own record (src/walters/paper.py, the RESULTS.md section) takes its cut from the same fence. While ELC was confirming, its games from match 9834's kickoff on were counted as fenced and not scored (687 item 2(b)). From the merge the laptop's tally scores them too, so ELC's line there changes its count and figures; the host's does once a tag carries this registry. The line is the market's own, PAPER, never a call and no figure of the candidate (687 item 2(b)).
- **Tests:** three in tests/test_leagues_declaration_220.py and tests/test_leagues_window.py pinned ELC as confirming with its fence up, and failed on the merge. They now pin the recorded state: status closed, the window's PASS as it was, the confirmation's outcome, instant, count, two figures, plan and opening, and no fence. PD, SA, FL1 and BL1 keep their pins.
- **Not here:** CLAUDE.md's sentence rides the next records PR (879 item 3(d)); the roadmap's done mark is DEV 3's PR, after this one (3(e)); addenda 877 to 879 are recorded whole in the day-end records PR.
- **What did not change:** no code, model, gate, bar, export, Desk call, timer or roadmap date. Refs #322, #656.
