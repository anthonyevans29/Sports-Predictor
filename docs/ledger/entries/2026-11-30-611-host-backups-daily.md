**2026-11-30 — The operator's decision on the host's backups recorded in docs/specs/hosting-h1.md: the provider's backup of the host is daily (P1's backups line, H0-14's first layer), the off-provider copy is pulled to the laptop by hand (H0-14's second layer), and H0-2's line stands with one sentence that the daily choice is the operator's own (ARCHITECT 2026-11-30 15:41 ET, addendum 611 item 2); with the provider's window and the first prune, by addendum 612 item 5.**
- **Addendum 611 (ARCHITECT 2026-11-30 15:41 ET), verbatim:**

  > ARCHITECT 2026-11-30 15:41 ET (20:41Z, read from the clock) — addendum 611, THE OPERATOR's DECISION ON THE HOST's BACKUPS: THE PROVIDER's DAILY BACKUP IS ON, AND THE LAPTOP's COPY IS PULLED BY HAND; for DEV 1 (Lane A), one documents PR; DEV 4 (Lane D) for knowledge.
  > Posted on #1092. Record it in BACKLOG as usual; it goes on #1020.
  >
  > 1. THE DECISION, the operator's, today 15:36 to 15:40 ET, in his words: "Let's just enable backups on
  >    the service", "and then we can always do a manual host read off VPN", "I've switched us to a
  >    daily backup taken between 11 and 3AM". It ends the open decision on the nightly pull that has
  >    failed on every night the laptop's network mode kept the tailnet out (552 item 5; that mode is
  >    his and stays as it is).
  >    (a) THE PROVIDER's BACKUP OF THE HOST IS NOW DAILY, set by his own hand on the provider's panel.
  >        H0-14's first layer said weekly; daily is his choice. H0-2's ceiling is his own figure, and
  >        he chose daily knowing the provider's price for it is above weekly's.
  >    (b) THE OFF-PROVIDER COPY, H0-14's second layer, is now made BY HAND: my OPERATOR block pulls the
  >        host's newest backup to the laptop with the job's own script at every host sitting, and
  >        whenever a read needs a fresher copy. The nightly job stays loaded as it is: it costs
  >        nothing and it works on a night the tailnet is reachable.
  >    (c) A NIGHT THE JOB CANNOT REACH THE HOST IS NO LONGER A FAULT. My morning block says the age of
  >        the laptop's newest host copy and nothing more. No session changes the job, the laptop's
  >        network mode or anything on the host for this.
  >    (d) THE RESTORE RULE IS UNCHANGED and matters more now: an image holds the live database caught
  >        mid-write, which is discarded; the restore is from the newest file under the host's own
  >        backup folder, which the image also holds (docs/specs/hosting-h1.md, P1).
  >
  > 2. DEV 1 — ONE DOCUMENTS PR, small, a head by Friday 2026-12-04 17:00 ET: docs/specs/hosting-h1.md
  >    says what is now so. P1's backups line and H0-14's first layer read daily, by the operator's
  >    decision of 2026-11-30, each citing this addendum; H0-14's second layer reads as 1(b); H0-2's
  >    line is left as written, with one sentence beside it that the daily choice is the operator's
  >    own. No price is written that the document does not already hold. Nothing else in the file
  >    moves.
  >
  > 3. The newest comment I had seen before this post is my own 610, 7291173194.
  >
  > Nothing in this addendum moves a bar, a date on the roadmap or a held timer.

- **What changed in docs/specs/hosting-h1.md, item 2 line by line:**
  - P1's backups line: "Backups: ON (H0-14), DAILY since 2026-11-30, by the operator's decision", citing 611 item 1(a). The weekly figures the document already held (+20%, about $4.80; about $28.80 with the droplet) stay, said of weekly. No price is written for daily.
  - H0-14, first layer: DO backups ON, daily since 2026-11-30 by the operator's decision, weekly before it, citing 611 item 1(a).
  - H0-14, second layer: the off-provider copy is made by hand by the architect's OPERATOR block, at every host sitting and whenever a read needs a fresher copy. The nightly pull stays loaded and works on a night the tailnet is reachable, and a night it cannot reach the host is no longer a fault (611 items 1(b) and 1(c)).
  - H0-2: the ceiling's line as written, with one sentence that the daily backup is the operator's own choice, made knowing the provider's price for daily is above weekly's (611 item 1(a)).
  - Nothing else in the file moves. T12 (the nightly pull's setup) and the restore rule (P1, 611 item 1(d)) are unchanged.
- **Addendum 612 item 5's last paragraph (ARCHITECT 2026-11-30 15:52 ET), verbatim:**

  >    611 item 2's documents PR also takes the provider's window, 03:00 to 07:00 ET, set by the
  >    operator at 15:42 ET today in place of the window 611 quotes; and one sentence that the first
  >    prune was reviewed and run on 2026-11-30 (this addendum). It says the nightly prune applies
  >    only after I have said the setting is on.

- **What it added to docs/specs/hosting-h1.md:**
  - P1's backups line: the provider's window, 03:00 to 07:00 ET, set by the operator at 15:42 ET on 2026-11-30.
  - H0-14's row: "prune stays report-only until the first manual prune is reviewed" now reads that the first prune was reviewed and run on 2026-11-30 (612 item 3), and that the nightly prune applies only after the architect has said `SP_PRUNE_APPLY` is on (612 items 4 and 5).
  - The retention paragraph gains the same two facts. The timer table's "report-only" stays true until the setting is on.
  - Addendum 612 is recorded whole in the next records PR. Items 2 to 5 are on #1216, the new Issue of its item 5.
- Docs only. No bar, date or held timer moves.
