# Releases — main is BETA, production is tags

Ruled by the architect on 2026-09-30.

| | Tracks | Moves when |
|---|---|---|
| **BETA** | `main`; the laptop tracks it | every merge. Fast iteration continues as now. |
| **PRODUCTION** | the latest `vX.Y.Z` tag; the host runs it | only when the architect's ruling cuts a tag |

The host never pulls `main` again.

`deploy/hosting/sp_deploy.py` fetches tags and checks out the latest
`vX.Y.Z` as a detached HEAD, or the exact `--tag` you pass for a rollback or
a pin. If origin has no release tag, the deploy refuses and the host stays
where it is. It never falls back to `main`.

## What names the running release
`sp_common.running_release()` returns one of these:

| Value | Meaning |
|---|---|
| `v1.0.0` | HEAD sits exactly on a release tag (production) |
| `BETA main@<sha>` | HEAD is on a branch |
| `UNTAGGED@<sha>` | HEAD is detached, not on any tag |
| null | git is unreadable (law 4) |

It shows up in four places:
- **Every receipts-log line** has a `release` field: boot, chain, step,
  backup, page and deploy.
- **The boot receipt** prints `running <tag>`.
- **Every chain's final line** prints `running <tag>`.
- **`sp_receipts.py`** prints the running release in its header. Chain,
  boot and deploy rows carry it in the key line.

## Promotion ritual
The ritual for every tag, v1.0.0 and hotfixes included, with no exceptions:

1. **CI green, the host's receipts clean, and the day's compare run and
   read** (ARCHITECT 2026-11-02 11:35 ET, addendum 218 item 1, #782; from the
   tag after v1.6.2), verbatim: "CI green on the tag's commit, the host's
   receipts since the last tag with no failing row (sp_receipts), AND the
   day's compare run and read — it certifies the machine-neutral files it
   can still see and names any divergence; an empty window is reported, not
   treated as a pass of anything it did not compare". The comparator is
   `deploy/hosting/compare_exports.py`; paste its verdict and the receipts'
   line. Through v1.6.2 step 1 read: "The day's laptop-vs-host compare
   passes. The parallel week's comparator, `deploy/hosting/compare_exports.py`,
   becomes the release gate. Paste its verdict." Since the cutover the laptop
   writes no production page, so that compare certified only the
   machine-neutral files (one on 2026-11-02; #782).
   A compare that compared no paired file with rows in its window (addendum
   335 item 4(c), below) reads `NOTHING-TO-COMPARE` (exit 3; the
   mirror's status pending) and is neither a pass nor a fail of step 1: the
   gap is named. ARCHITECT 2026-11-11,
   addendum 334 item 3, verbatim: "since MLB's close there is no kind both
   machines export on the same day, so the tag ritual's step 1 cannot pass or
   fail until spring", and of the tags until the off-season comparison is
   ruled: "Until then a tag's step 1 is recorded as 332 item 4 recorded
   v1.6.6's: the gap named, the tag ruled on CI and the PRs' own receipts."
   **The off-season comparison (ARCHITECT 2026-11-11 08:45 ET, addendum 335 item 4, #924), verbatim:** (a)
   "It certifies what step 1 exists for — that main on the laptop and the
   tag on the host turn the same provider answers into the same rows through the shared ingestion and
   `_fixture_row` path — and nothing about the market, the Desk or any model, which the release Issue says in
   those words." (f) "WHICH COMPARE IS THE DAY'S: a tag's step 1 reads the last COMPLETE day's folder (D-1 for a
   morning tag: the pair completes at the host's 16:0xZ push), by a hand run of the comparator pasted in the tag
   block as v1.6.3's was; the mirror's commit status is the daily signal, not the ritual's record." The hand run
   is `python3 deploy/hosting/compare_exports.py <mirror>/laptop/<D-1> <mirror>/host/<D-1> --since 0` from the
   tag's checkout (the paired kinds as declared; the verdict rule is 335 item 4(c) as 336 item 4 corrects it, in
   the comparator's docstring). D-1 is a complete day on the run's own UTC date, so a paired kind missing on a
   side reads DIVERGENT there (ARCHITECT 2026-11-11 09:35 ET, addendum 336 item 4(2), verbatim: "for any earlier
   date it is DIVERGENT ("paired kind missing on <role>"), which is what a tag's hand run on D-1 reads (335 item
   4(f))."); a run on D itself reads `awaiting <role>` until both machines have pushed. Until the laptop's block carries the NHL lines (from the day after #924's build merges), step 1
   stays as 334 item 3 records it, above.
   Until the host runs the tag that carries NOTHING-TO-COMPARE, its own
   pushes ship v1.6.6's comparator back into the mirror, so a zero-compared
   day still reads red on host-pushed commits: read the laptop-pushed commit's
   status, or run the comparator by hand.

2. **Compile the ledger fragments, then draft the release notes.** On `main`
   (Anthony's lane, or a PR whose only change is the fold):
   ```
   python3 scripts/ledger.py compile --commit
   ```
   This folds `changelog.d/` and `docs/ledger/entries/` into CHANGELOG.md /
   BACKLOG.md in date order, deletes them, and commits that alone
   (ARCHITECT-RULE 2026-10-02; docs/LEDGER.md). The notes are then the
   CHANGELOG slice since the previous tag, written to the notes file the
   tag step reads (`logs/` is gitignored):
   ```
   mkdir -p logs && python3 scripts/release_notes.py --to <sha> > logs/release_notes_vX.Y.Z.txt
   ```
   `mkdir -p logs` first: a fresh or cleaned checkout has no `logs/`, and the redirect fails before the script
   runs (#560). This is read-only. A section whose body changed since the previous tag
   is listed as AMENDED. The script exits non-zero when it cannot read
   CHANGELOG.md, and the file then holds only its `✗` line: never tag from
   such a file.
3. **The architect rules the tag.** Anthony cuts it and pushes it:
   ```
   git tag -a vX.Y.Z <sha> --cleanup=verbatim -F logs/release_notes_vX.Y.Z.txt
   git push origin vX.Y.Z
   ```
   Claude Code never cuts or pushes a tag.
   - `--cleanup=verbatim` is required from v1.5.0 on (ARCHITECT 2026-10-16,
     addendum 88 item 3; #557). Without it, git's default cleanup strips
     every line beginning with `#`. That is the notes' header and every
     `## ` section heading.
   - v1.4.0 was cut with `-F` alone and lost those lines (see the release
     record below). A tag never moves, so it stands as cut.
4. **The ledger records the release.** Open an Issue labelled `release`
   (plus track:H, class:lane, sport:all, size:S) on the per-release
   milestone `vX.Y.Z`. Paste the notes and the compare verdict into it.
5. **Deploy on the host** (ARCHITECT 2026-10-22, addendum 154 item 2), in two
   calls. The recommended first call is the dry run: it fetches, names the
   target and prints the plan, and changes nothing.
   ```
   sudo -u sp venv/bin/python deploy/hosting/sp_deploy.py --tag vX.Y.Z --dry-run
   ```
   1. The deploy: `sudo -u sp venv/bin/python deploy/hosting/sp_deploy.py
      [--tag vX.Y.Z]` (default: the latest tag). Its receipt names the from
      and to releases and any new `migrate_*.py` files.
   2. The migration command the deploy prints, verbatim. It runs as the
      service user with host.env loaded and holds one DB lock across the
      daily backup and every migration, in order.
      When the deploy instead prints "src/db/schema.py changed in this
      range and the plan lists no new migration" (ARCHITECT 2026-11-12,
      addendum 354 item 2(b), #950), it prints no command. Read the range's
      PRs for the migration that applies the change before the DB is used; a
      schema change ships with its own new `migrate_<what>.py`
      (CONTRIBUTING.md).
   - Never pass `--run-migrations` to the deploy call itself. It runs ONLY
     the migrations (it returns before the checkout) and validates the names
     against the CURRENT checkout. On the old release a new file "is not a
     migrate_*.py file": refused, nothing changed (v1.5.0's first attempt,
     2026-10-22).
   - A migration with no DB file at the configured path refuses ("no database
     at <path>; a migration never creates one — law 5"), exit 1, and writes
     nothing (addendum 112 item 1, #524).
   - A new unit file (ARCHITECT 2026-11-09 09:55 ET, addendum 304 item 2, for
     the next tag on; v1.6.5's first timer block ran `enable` before `install.sh`),
     verbatim: "when the tag ships a new unit file, `sudo bash
     deploy/hosting/install.sh` (idempotent; enables nothing) before the
     enable".

## Release record
One line per tag, from v1.4.0 on. Each release's Issue carries its notes and
its compare verdict.

| Tag | Cut (UTC) | Commit | Tag object | Release Issue |
|---|---|---|---|---|
| `v1.4.0` | 2026-10-16 14:18:21Z | `684462e3d5078ff2c906db73362a220917bf1fcb` | `253bacd00327446936cdb16ea37a76deafc20ff1` | #556 |
| `v1.5.0` | 2026-10-22 13:24:24Z | `d15b9981edfa74379dd01089f7de23db51353d45` | `358777b00f6d39de1a92f97052f3756d9b89e5c1` | #647 |
| `v1.6.0` | 2026-10-26 12:07:29Z | `4c106f5097cd4a47817d6a5cf988b7b9f21c00e6` | `01fa5d615cb0c9142b94ef816d0eb6e6d7f6f5da` | #678 |
| `v1.6.1` | 2026-10-28 12:45:48Z | `23f86e3794a7c075eb7b668e980e2f41ee90ad8f` | `fd3fd51b0179b9fe97dc1b07f00843d69150bf15` | #777 (record backfilled 2026-11-02 (addendum 213 item 2)) |
| `v1.6.2` | 2026-11-02 14:14:20Z | `98181976f9f4c98c2c3f6e3c8e576e8082d6477f` | `db8fde9c6680b46e77f843b0a5c2e779295bc9dd` | #776 (step 1 as it stood) |
| `v1.6.3` | 2026-11-03 12:59:11Z | `0c88f5cc4e9332bade5efd2043def40ab37a5def` | `7312627b5b39fc5f38e71718edb9d9cbd3f7be00` | #806 (step 1 as rewritten, #782) |
| `v1.6.4` | 2026-11-05 13:03:31Z | `284c575847379d545408bf88bb3939041e253ad8` | `fbb6e46a9348d2430b61ab475c3b5faa84b10025` | #837 (step 1 as rewritten, #782) |
| `v1.6.5` | 2026-11-09 13:46:27Z | `5f9cf13dc935ed5fdaf220772e8e8ccfea06dfc4` | `dae246a9edf64e0ad953f75d7a0c08e145f62f62` | #898 (step 1 as rewritten, #782) |
| `v1.6.6` | 2026-11-10 20:11:06Z | `8aa27a89b3e0018e8ad229f321cab3e02acec212` | `0e7844aca0254cb6b17c383f0971166ef749ecab` | #917 |
| `v1.6.7` | 2026-11-12 15:19:06Z | `6792cefec6acc3f9254a97e2ba10fc530ce1f6eb` | `577e444a9d16f9d4979faa7d587a1ce2a1d15255` | #949 |
| `v1.6.8` | 2026-11-13 21:13:23Z | `b3c5fbcf0791ff9201136d57882b80d33f01a474` | `5a88468c646ae2198790da448b11d4ddf7befbe1` | #990 |
| `v1.6.9` | 2026-11-15 19:57:26Z | `482de3fdc4ee81ee532733975fd127999d6b7843` | `eb3becef4f5f24524cefa803923c463e416e908c` | #1027 |
| `v1.6.10` | 2026-11-21 12:57:39Z | `67f02dfc1bdcd30ab7860dd1cc5c78737908a1d8` | `a081dceded6b897f3f3623de16518bdd0acb9bdd` | #1061 |
| `v1.6.11` | 2026-11-25 14:54:00Z | `3b63269b5463ebddde57bf3781bf79caeca7ae54` | `4d4f00497517db7d332a08521f35343b65bfcd62` | #1138 |
| `v1.6.12` | 2026-11-27 17:41:07Z | `412003a7cb8d3e115ff11b316f0384978536f5b1` | `d86021de71bec0189b60efd82869f90f6fc67efd` | #1173 |
| `v1.6.13` | 2026-11-28 17:09:39Z | `019a1e2fca4205f0bcb3bf50419dcae8fa989d0e` | `57429b5844e9130000de296f14cb133250a6fe27` | #1184 |
| `v1.6.14` | 2026-12-01 14:56:52Z | `07de3583e5cc7ee4848232eb2f31e748b5bb49aa` | `90eb79d368c4c9b2bca4387bb35bfb03297b5c53` | #1225 |
| `v1.6.15` | 2026-12-20 17:04:59Z | `8f071805c531b2e2f01875d675c1a75f0b12a22e` | `5105ee3b90ddcca4a7ee192acfa7da0025d4a46b` | #1326 |
| `v1.6.16` | 2026-12-27 14:07:16Z | `e72c1edd0d5a7265e763ef7d57387d2f5bd0216b` | `76ca0d8a262f6bf86f17d43626ad2a3caa54f30b` | #1388 |

- **v1.4.0** (ARCHITECT 2026-10-16, addendum 87). The commit is the ledger
  compile over 53a0e83, the #551 merge over c546168.
  - Its tag message lost every line of the notes beginning with `#`
    (addendum 88 item 3; #557). Cut with `-F` and git's default cleanup,
    it lacks the header ("# Release notes · 684462e… · since v1.3.0") and
    all 105 `## ` section headings: 106 lines.
  - The section bodies are all there, but without their headings they run
    on with nothing between them.
  - The full notes are in #556: `python3 scripts/release_notes.py --to
    684462e3d5078ff2c906db73362a220917bf1fcb` (105 sections since v1.3.0,
    no AMENDED line).
- **v1.5.0** (ARCHITECT 2026-10-22, addendum 154 item 1). The commit is the
  #645 merge: the ledger compile ffe4097 (43 changelog sections, 47 ledger
  entries) over 1552e8c. The tag was cut by the operator.
  - **Compare:** day 4 of 5, ruled PASS for the release gate (09:30 ET). The
    tool read DIVERGENT on 3 files, every divergence in an allowed class:
    code-version skew (the host on v1.4.0, the laptop on ancestors of
    d15b998) and capture timing. There was no data or logic disagreement.
  - **The tag message:** the first tag cut with `--cleanup=verbatim`. It
    keeps the header and all 43 `## ` section headings (44 lines beginning
    with `#`; the v1.4.0 lesson closed). It matches `python3
    scripts/release_notes.py --to d15b9981edfa74379dd01089f7de23db51353d45`
    line for line, plus one trailing blank line. No AMENDED line.
  - **Deploy:** on the host at 13:40:09Z (v1.4.0 -> v1.5.0, 176 files, exit
    0). Both new migrations ran under one lock after backup
    `sports_2026-10-22_134012.db` (integrity ok): `migrate_injury_player_source_id.py`,
    then `migrate_match_series_fields.py`.
  - **Day 5:** ruled PASS (ARCHITECT 2026-10-23 08:30 ET, addendum 155 item
    9), with both sides on d15b998. The tool read DIVERGENT on 5 files, none
    a code-version skew. The classes were capture timing, the host's NFL
    cohort from its bootstrap, and the 37 NCAA placeholder rows of
    item 8: `sp-ncaa-schedule.timer` was never installed on the host. The
    operator installed it at 12:32Z. v1.5.0 is CONFIRMED as production; the
    host stays on the tag.
  - #647 carries the notes (in four parts) and addendum 154 item 1 verbatim.
- **v1.6.0** (ARCHITECT 2026-10-26, addendum 168 item 1): the cutover's tag. The commit is the ledger compile
  4c106f50 (17 changelog fragments, 19 ledger entries) over 9659224 (#671, the fence switch off, and #672). The tag was
  cut by the operator: tagger stamp 2026-10-26 12:07:29Z (08:07:29 ET); the architect's record reads 08:11 ET,
  the push after the clean-tree gate (below).
  - **Compare:** the day's compare at 07:30 ET read DIVERGENT on 9 files, every one named code-version skew;
    ruled PASS for the release gate. Host receipts over 24h: 0 failing.
  - **The tag message:** `--cleanup=verbatim`, the header and all 17 `## ` section headings kept (18 lines beginning
    with `#`). It matches `python3 scripts/release_notes.py --to 4c106f5097cd4a47817d6a5cf988b7b9f21c00e6` line
    for line, plus one trailing blank line. No AMENDED line.
  - **The release block's clean-tree gate:** the fold commit had been made on the laptop by an earlier run of the
    release block and not pushed; the gate caught it, the push followed and the block re-ran clean. Not a finding
    (addendum 168 item 1: "the gate worked").
  - **Deploy, with the timers stopped (addendum 167 item 3):** on the host at 13:43Z (v1.5.0 -> v1.6.0, 59 files),
    after `pause` (13:43:19Z, 16 timers stopped, no chain running) and before `install`. Why that order: v1.6.0
    carries #671 (the fence switch off), and a host on its old database must never run a fence-off tag with its
    timers live (addendum 167 item 2). The migration command ran as printed: backup `sports_2026-10-26_134323.db`
    (integrity ok), then `migrate_cup_lineup_observations.py`. The fence check printed `{'on': False}`.
  - **Every receipt from `install` on names v1.6.0** (addendum 167 item 3); the preflight's names v1.5.0. The
    cutover's receipt at 13:45:11Z: running v1.6.0, flag host.
  - #678 carries the notes and addendum 168 item 1 verbatim.
- **v1.6.1** (record backfilled 2026-11-02, ARCHITECT 2026-11-02 09:55 ET, addendum 213 item 2: the ritual's step 4
  was missed on 10-28). The commit is the ledger compile 23f86e37 (22 changelog fragments, 25 ledger entries) over
  7fb77030 (#717); the tag addendum 168's postscript named for #674 (the timers retirement). Tagger stamp
  2026-10-28 12:45:48Z (08:45:48 ET).
  - **The tag message:** the header and all 22 `## ` section headings kept (23 lines beginning with `#`). It matches
    `python3 scripts/release_notes.py --to 23f86e3794a7c075eb7b668e980e2f41ee90ad8f` line for line, plus one trailing
    blank line. No AMENDED line.
  - **Compare:** addendum 168's postscript line ("the tag v1.6.1 Wednesday morning after that day's compare"), quoted
    on #777. BACKLOG holds no separate line with that compare's own VERDICT.
  - **Deploy:** `sp_deploy.py --tag v1.6.1` on 10-28; its timers line read the new runbook with the old release's
    parser (addendum 174 item 4; fixed by #725).
  - #777 carries the notes and addendum 213 item 2 verbatim.
- **v1.6.2** (ARCHITECT 2026-11-02 09:30 ET, addendum 212 item 2(b)). The commit is the ledger compile 98181976
  (26 changelog fragments, 26 ledger entries) over 9eebd349 (#770); it carries #766, #767, #771, #773, #768 and #770.
  The tag was cut by the operator: tagger stamp 2026-11-02 14:14:20Z (09:14:20 ET).
  - **The tag message:** `--cleanup=verbatim`, the header and all 26 `## ` section headings kept (27 lines beginning
    with `#`). It matches `python3 scripts/release_notes.py --to 98181976f9f4c98c2c3f6e3c8e576e8082d6477f` line
    for line, plus one trailing blank line. No AMENDED line.
  - **Deploy:** "11-02 14:22Z deploy exit 0 v1.6.1 -> v1.6.2 (98181976)" (addendum 212).
  - **Compare (step 1 as it stood, addendum 218 item 1):** PASS (ARCHITECT 2026-11-02 08:50 ET, addendum 210
    item 1): one file compared, `mlb_all_scored.json`, 879 rows both sides, 0 diffs; five host-only files, each
    explained (the writer-of-record split; the operator's undated Kalshi trade-API probe). Verbatim on #776.
  - #776 carries the notes (two comments; they exceed one Issue body) and the deploy receipt.
- **v1.6.3** (ARCHITECT 2026-11-03 08:20 ET, addendum 228: "v1.6.3 is PRODUCTION"). The commit is the ledger
  compile 0c88f5cc (12 changelog fragments, 12 ledger entries) over 6f6b9dac (#801). The tag was cut by the operator:
  tagger stamp 2026-11-03 12:59:11Z (07:59:11 ET). Verbatim (228 item 1): "tag v1.6.3: annotated, tag object
  7312627b5b39fc5f38e71718edb9d9cbd3f7be00 on the fold commit 0c88f5cc4e9332bade5efd2043def40ab37a5def (the ledger
  fold of main 6f6b9dac: 12 changelog fragments and 12 ledger entries folded), cut 2026-11-03T12:59:11Z by the
  operator's block, 12 headings kept, notes = the CHANGELOG slice since v1.6.2; CI success on the commit."
  - **The tag message:** `--cleanup=verbatim`, the header and all 12 `## ` section headings kept (13 lines beginning
    with `#`). It matches `python3 scripts/release_notes.py --to 0c88f5cc4e9332bade5efd2043def40ab37a5def` line
    for line. No AMENDED line.
  - **Step 1 (rewritten, #782):** PASS, addendum 227, as 228 item 1 records it, verbatim: "step 1 (rewritten, #782):
    CI green on the commit; the host's receipts since the v1.6.2 deploy 550 rows, 0 failing; the compare of 11-03
    (--since 1) 1 file compared (mlb_all_scored.json, 879 rows, 0 diffs), 6 host-only files each in a known class
    (closing_NFL and nfl_NFL_results: writer of record; unl_shadow: intl-daily host-only; window_24h;
    kalshi_trade_probe.json; soccer_expansion_shadow_2026-11-03_095246.json: the export switch, host-only by 178 R6) —
    PASS, addendum 227."
  - **Deploy:** verbatim (228 item 1): "deploy: receipt "11-03 13:00 deploy exit 0 v1.6.2 -> v1.6.3 (0c88f5cc)", 80
    files, no migration, requirements unchanged, timer files unchanged (the 3 MLB_LAPTOP_ONLY timers held off by T11
    as before); running_release v1.6.3; the checkout carries nfl-elo-v1's entry, the four leagues' entries and the
    market-only reason."
  - **Carries:** git's `v1.6.2..v1.6.3` holds twelve PRs: #774, #775, #778, #779, #784, #785, #793, #796, #797, #799,
    #800, #801 (62 commits with the fold commit; 61 to 6f6b9dac). Addendum 228 item 1's list ("carries: #775, #778,
    #779, #784, #785, #793, #796, #797, #799, #800, #801 (61 commits since v1.6.2).") omits #774: it merged at
    cbe4698e on 2026-11-02 at 14:42Z, after v1.6.2's cut at 14:14:20Z, so git puts it in v1.6.3. The record keeps
    git's twelve; the architect has been told.
  - #806 carries the notes (in comments; they exceed one Issue body) and the deploy receipt.
- **v1.6.4** (ARCHITECT 2026-11-05 08:05 ET, addendum 255, the tag ruling; ARCHITECT 2026-11-05 09:30 ET, addendum 257
  item 1: "Production is v1.6.4"): a migration tag. The commit is the ledger compile 284c5758 (16 changelog fragments, 16
  ledger entries) over 87a5766b (#828). The tag was cut by the operator: tagger stamp 2026-11-05 13:03:31Z
  (08:03:31 ET); the ruling's header reads 08:05 ET. Verbatim (255 item 2): "RULING: v1.6.4 is CUT on 87a5766b (the fold commit on it), A
  MIGRATION TAG: the release block now; the deploy block in its window (09:15–10:50 ET or 11:15–12:15 ET, never
  :00–:10); its dry run must name exactly migrate_ncaa_cfbd_pregame.py and nothing else; the migration by the deploy's
  own printed command (backup, then the migration, one lock); the four markers read back. Then the CFBD hand-run block
  (the first host read; Sunday's chain repeats it). Then, and only then, #831 by my block when Code names its head."
  - **The tag message:** the header and all 16 `## ` section headings kept (17 lines beginning with `#`). It matches
    `python3 scripts/release_notes.py --to 284c575847379d545408bf88bb3939041e253ad8` line for line (332 lines). No
    AMENDED line.
  - **Step 1 (rewritten, #782):** PASS, addendum 255 item 1, its three clauses read from the Tailscale console of
    12:40Z: (a) the compare (--since 1, the laptop at 87a5766b, the host at v1.6.3), "ONE compared file,
    mlb_all_scored.json, 879 = 879 rows, 0 diffs", three host-only files each explained by its kind (window_24h.json,
    unl_shadow_2026-11-05_0720.json, kalshi_trade_probe.json), none a divergence; (b) the receipts since the v1.6.3
    deploy (48h), "every row exit 0", "No failing row; the release block's awk gate reads 0"; (c) the reads.
  - **Deploy, with its migration:** verbatim (257 item 1): "THE DEPLOY (receipts 14:15Z): v1.6.3 -> v1.6.4 (284c5758,
    76 files), the dry run naming exactly migrate_ncaa_cfbd_pregame.py; the migration by the deploy's printed command
    under one lock after the backup sports_2026-11-05_141512.db (integrity ok); four NCAA markers present; the registry
    on the host carries nfl-elo-v2 and the four leagues' entries; the rehearsal module present and dormant. Production
    is v1.6.4 (docs/RELEASES.md by Code's records PR, the deploy row as the receipt)." The deploy row is this record's
    receipt. git agrees: `git diff --stat v1.6.3 v1.6.4` reads 76 files changed, and the one new `migrate_*.py` among
    them is `migrate_ncaa_cfbd_pregame.py`.
  - **Carries:** git's `v1.6.3..v1.6.4` holds sixteen PRs: #802, #804, #808, #809, #810, #812, #814, #816, #817, #818,
    #819, #820, #822, #824, #825, #828 (83 commits with the fold commit; 82 to 87a5766b). Counted from `git log
    --merges --oneline v1.6.3..v1.6.4`: 25 merge commits, of which 16 are "Merge pull request #N" and 9 merge `main`
    into a branch; sixteen PRs, as the fold's sixteen fragments and the notes' sixteen sections.
  - **Release Issue:** #837 (ritual step 4), opened 2026-11-05 by ARCHITECT 2026-11-05 10:35 ET, addendum 260 item 1:
    the notes line for line, the tag, 255 item 1's verdict and receipts, the deploy and migration rows, 255 item 2
    verbatim. The deploy row of addendum 257 item 1 is the receipt this record carries.

- **v1.6.5** (ARCHITECT 2026-11-09 08:45 ET, addendum 300, the tag ruling, as Release Issue #898 quotes it; the form
  confirmed by addendum 301 item 4): a migration tag. The commit is the ledger compile 5f9cf13d (30 changelog
  fragments, 31 ledger entries) over 2336a77a (#888's merge). The tag was cut and pushed by the operator from the
  architect's block: tagger stamp 2026-11-09 13:46:27Z (08:46:27 ET). Verbatim (300 item 1, as #898 quotes it): "1.
  THE TAG: `v1.6.5` on 5f9cf13dc935ed5fdaf220772e8e8ccfea06dfc4, `--cleanup=verbatim -F logs/release_notes_v1.6.5.txt`
  (429 lines, 30 sections, 1 AMENDED line), cut and pushed by the operator from my block after CI is green on
  5f9cf13d. Claude Code never cuts or pushes a tag." Correction (addendum 301 item 3, as #898 quotes it): "the notes
  carry 0 AMENDED sections."
  - **The tag message:** 430 lines; 31 lines begin with `#` (the header and all 30 `## ` section headings). It matches
    `python3 scripts/release_notes.py --to 5f9cf13dc935ed5fdaf220772e8e8ccfea06dfc4` line for line (429 lines), apart
    from one trailing blank line in the tag message, as on v1.6.4. No AMENDED section (301 item 3).
  - **Step 1 (rewritten, #782):** addendum 300, as #898 quotes it: the compare, laptop/2026-11-09 vs host/2026-11-09,
    0 JSON compared, 7 on one side only, every one a machine-specific kind by design, "VERDICT DIVERGENT by the
    comparator's rule and REPORTED here as "nothing comparable today, nothing certified by it"" (addendum 218 item 1);
    the host's receipts since v1.6.4, 3,994 lines with 2 failing rows, both one step of one run (nhl-daily 11-05
    16:02Z, the exports-mirror push step refused once, the chain exit 0 steps 8/8), and 0 failing rows since 11-06.
  - **Deploy, with its migration:** THE DEPLOY RECORD, verbatim (ARCHITECT 2026-11-09 09:55 ET, addendum 304 item 2:
    "every figure from the operator's consoles of this morning, the host's receipts carrying them"). The deploy rows
    are this record's receipt. git agrees: `git diff --stat v1.6.4 v1.6.5` reads 126 files changed, and the one new
    `migrate_*.py` among them is `migrate_availability_record.py` (#831, #841).
    - "13:47Z deploy: v1.6.4 (284c5758) → v1.6.5 (5f9cf13d), 126 files; receipt row `deploy 0 · v1.6.4 -> v1.6.5
      (5f9cf13d)`; the deploy named one new migration and the three shipped timers not in timers.enabled."
    - "13:49Z the migration command, verbatim as printed, one lock: `backup:daily 0 · sports_2026-11-09_134946.db
      integrity=ok · f2c52596cf5d`; `migrations 0`; migrate_availability_record.py created availability_observations
      and availability_assertions, 7 triggers, 10 of 10 declared indexes, and wrote the marker
      availability_record_migration (migrated_at 2026-11-09 13:49:58Z)."
    - "14:12Z the availability 2025 read FIRST (T11's watermark rule): AVAILABILITY-NFLVERSE observation #1 ·
      complete · depth_charts_2025.csv · HTTP 200 · rows read 554,215 · loads 221 · rows asserted 554,215 · one
      partial team group (LAC, 2025-12-18, 8 of 72 rows) · payload sha256 f5a4aa3fa70150e8 · exit 0."
    - "14:14Z the NBA first load on the host (bootstrap order): sync-competitions basketball created 1; sync-teams
      NBA 2026 created 30; sync-matches NBA 2026 created 1,266 (orientation_reversed 0 · teams_mismatch_refused 0);
      sync-kalshi-nba KXNBAGAME 64 markets · matched 28 · 28 prices stored · unmatched 36 (outside the run's window) ·
      ambiguous 0 · in-play 0."
    - "14:16Z the unit files: `install.sh` installed 34 unit files (host.env untouched, nothing enabled by it); then
      `systemctl enable --now sp-nba-daily.timer sp-availability-daily.timer` exit 0; both active, next runs Tue
      06:47Z and Tue 08:45Z; sp-tennis-daily.timer installed, disabled, inactive; timers.enabled 20 names, no
      duplicate. MY MISS, recorded as such: my first timer block ran `enable` before `install.sh` ("Unit file
      sp-nba-daily.timer does not exist") and, reading the pipeline's exit from `tail`, appended the two names to
      timers.enabled anyway; the fix block put the units in place and enabled both; the file's end state is right.
      RELEASES.md step 5 gains one line for the next tag: "when the tag ships a new unit file, `sudo bash
      deploy/hosting/install.sh` (idempotent; enables nothing) before the enable"."
    - "The receipts since the deploy: 0 failing."
    - "The compare of the day, as 300 item 0 reads it; the one failing row since v1.6.4 explained there."
  - **Carries:** git's `v1.6.4..v1.6.5` holds twenty-nine PRs: #831, #832, #834, #836, #841, #842, #843, #846, #847,
    #848, #854, #856, #857, #858, #861, #863, #864, #866, #867, #868, #869, #870, #874, #877, #880, #884, #886, #887,
    #888 (207 commits with the fold commit). Counted from `git log --merges --oneline v1.6.4..v1.6.5`: 63 merge
    commits, of which 29 are "Merge pull request #N"; thirty CHANGELOG sections, one more than the PRs, because #846
    carries two (the nfl-elo-v2 and mlb-pitchers-v1 verdict records).
  - **Release Issue:** #898 (ritual step 4), opened 2026-11-09 by ARCHITECT 2026-11-09 08:45 ET, addendum 300 item 3:
    the notes line for line, the tag, the compare verdict and the receipts, addendum 300 item 1 verbatim. The deploy
    and migration rows join it from the deploy's console (step 5).
- **v1.6.6** (ARCHITECT 2026-11-10 15:00 ET, addendum 324, the tag ruling, as Release Issue #917 quotes it): not a
  migration tag. The commit is the ledger compile 8aa27a89 (11 changelog fragments, 12 ledger entries) over 97bc8c50
  (#914's merge). The tag was cut and pushed by the operator from the architect's block: tagger stamp 2026-11-10
  20:11:06Z (15:11:06 ET). Verbatim (324 item 2): "THE TAG: v1.6.6 on 8aa27a89, `--cleanup=verbatim -F
  logs/release_notes_v1.6.6.txt`, by the operator's block once CI is green on the fold commit (the block checks).
  Code opens the release Issue "Release v1.6.6 (8aa27a89)" on a v1.6.6 milestone with the eleven PRs, the deploy
  record appended from the operator's consoles as they come (the form of 304 item 2). Codex-free: a tag is not a PR."
  - **The tag message:** 152 lines; 12 lines begin with `#` (the header and all 11 `## ` section headings). It matches
    `python3 scripts/release_notes.py --to 8aa27a89b3e0018e8ad229f321cab3e02acec212` line for line (151 lines, exit 0),
    apart from one trailing blank line in the tag message, as on v1.6.4 and v1.6.5. The one AMENDED hit is a quoted
    phrase, not a section (324 item 1).
  - **Step 1 (ARCHITECT 2026-11-10 18:55 ET, addendum 332 item 4, verbatim):** "step 1 (the laptop-vs-host compare) on
    11-10: compare_exports DIVERGENT — 0 compared, 11 one-side-only — which certifies nothing on a Tuesday in MLB's
    off-season (no kind both machines export that day); the tag was ruled on the fold's green CI and the eleven PRs'
    own receipts (324 item 1), the compare's gap recorded, not waived".
  - **No migration; one requirements change:** `git diff --stat v1.6.5 v1.6.6` reads 60 files changed, and no file
    under `migrations/` changed. requirements.txt gains `matplotlib>=3.8` (#894), which `sp_deploy` installs by its own
    rule (324 item 1).
  - **The day, verbatim (ARCHITECT 2026-11-10 16:40 ET, addendum 331 item 4):** "v1.6.6 cut (8aa27a89, 15:11 ET) and
    deployed (20:26Z); the host OS upgraded and rebooted (17:05Z, kernel 6.8.0-149) with the effective
    unattended-upgrades config confirmed; #902 restored on both machines (the laptop 00:26Z, the host 20:57Z) with the
    hold lifted (21:13Z); eleven PRs folded into the tag and two more merged after it; the Cockpit at v39." The
    deploy's own receipt line (324 item 3(b): v1.6.5 → v1.6.6, matplotlib installed, no migration, timers untouched)
    joins #917 from the operator's console.
  - **After the deploy, in order (the architect's blocks, 324 item 3, each read on #917 and #902):**
    - the exposure read and the timer SET check, both clean (327 items 1-2);
    - the #902 remedy by the chain's own step and the dry run, clean (328 items 1-2);
    - the apply, read clean (329 items 1-2);
    - `sp-ncaa-market.timer` re-enabled at 21:13Z, whose `Persistent=true` catch-up run read clean (330, 331 item 3).
  - **Carries:** git's `v1.6.5..v1.6.6` holds eleven PRs: #894, #897, #900, #903, #904, #906, #909, #910, #911, #912,
    #914 (83 commits with the fold commit). Counted from `git log --merges v1.6.5..v1.6.6`: 15 merge commits, of
    which 11 are "Merge pull request #N"; eleven CHANGELOG sections, one per PR.
  - **Not in the tag:** #913 (the Cockpit's build stamp; the artifact is the deployable, republished as v39) and #916
    (the bulletin hooks, which ride v1.6.7) merged after it (main e5c9ea41). The next tag's span opens with these two
    (331 item 1).
  - **Release Issue:** #917 (ritual step 4), opened 2026-11-10 by ARCHITECT 2026-11-10 15:00 ET, addendum 324 item 2:
    the notes line for line, the tag, and 324 items 1 and 2 verbatim. The deploy rows join it from the operator's
    consoles.
- **v1.6.7** (ARCHITECT 2026-11-12 09:50 ET, addendum 349, the tag ruling, as Release Issue #949 quotes it): a
  migration tag whose migration the deploy's plan did not list (below). The commit is the ledger compile 6792cefe (16
  changelog fragments, 17 ledger entries) over 09259889 (#936's merge). The tag was cut and pushed by the operator from
  the architect's block once CI was green on the fold (smoke 14:45:35Z, smoke-py310 14:51:43Z): tagger stamp
  2026-11-12 15:19:06Z (10:19:06 ET). Verbatim (349 item 3, in part): "v1.6.7 IS RULED on 6792cefe: the tag by the
  operator's block once CI is green on the fold commit, `--cleanup=verbatim -F` the notes."
  - **The tag message:** 197 lines and 51,699 bytes as stored (`git cat-file -p v1.6.7`); 17 lines begin with `#` (the
    header and all 16 `## ` section headings). It is byte-identical to `python3 scripts/release_notes.py --to
    6792cefec6acc3f9254a97e2ba10fc530ce1f6eb` (197 lines, exit 0). `git for-each-ref --format='%(contents)'` prints
    one more newline, which is the trailing blank line the earlier entries name. No AMENDED line.
  - **Step 1 (349 item 3, verbatim):** "STEP 1 (the compare), recorded as 334 item 3 says: no paired file existed
    before today — the first fixtures_NHL pair is today's (the laptop's file is on the mirror at 90afdb5a, reading
    pending, awaiting host), so the tag is ruled on the fold's CI and the sixteen PRs' own receipts, the gap named;
    from the NEXT tag step 1 is a hand run on the last complete day's folder (335 item 4(f))."
  - **The migration, named by the block, not printed by the plan:** #933's poll key changes `src/db/schema.py` (the
    partial unique index `uq_avail_obs_source_endpoint_scheduled` and the insert trigger
    `trg_availability_observations_poll_guard`). `migrate_availability_record.py`, unchanged in the range, applies
    both, because it reads its triggers and indexes from `schema.py`. No `migrate_*.py` file was new or modified in
    `v1.6.6..v1.6.7`, so `sp_deploy`'s plan listed none and printed no command; the architect's deploy block named it
    (349 item 4). The plan's blind spot is #950. requirements.txt unchanged; two unit files added
    (`sp-availability-observe.service` and `.timer`, shipped disabled).
  - **The deploy record, verbatim (ARCHITECT 2026-11-12 10:35 ET, addendum 350 item 1, in part):** "`DRY RUN: would
    deploy v1.6.6 -> v1.6.7 (6792cefe)`, exit 0; `✓ deploy v1.6.6 -> v1.6.7 (6792cefe, 68 files)`, exit 0,
    requirements unchanged; its timers line names sp-availability-observe.timer and sp-tennis-daily.timer as shipped
    and not enabled (as ruled) and the three MLB_LAPTOP_ONLY. THE MIGRATION, by `sp_deploy.py --expect 6792cefe…
    --run-migrations migrate_availability_record.py` under one DB lock: `✓ backup sports_2026-11-12_152050.db
    integrity=ok`; exactly two created lines — `+ Created trigger trg_availability_observations_poll_guard`, `+
    Created index uq_avail_obs_source_endpoint_scheduled` — and 18 kept; 8 triggers, 11 of 11 declared indexes; the
    marker kept (migrated_at 2026-11-09 13:49:58); 4 observations and 1,332,030 assertions stored; exit 0. Receipts:
    deploy 0, backup:daily 0 (203a39adbaa3), migrations 0. After: the timer set CLEAN (20 expected, 20 active), the
    checkout clean. PRODUCTION = v1.6.7." The deploy ran 2026-11-12T15:20–15:21Z on sp-vps-1 (kernel 6.8.0-149, no
    reboot pending).
  - **After the tag** (the record follows the host the same day, ARCHITECT 2026-11-12 16:00 ET, addendum 360 item 5):
    - The nflverse feed's step is done on the 08:45Z availability-daily run, read by name (350 item 2; roadmap lane
      availability-record).
    - **`sp-availability-observe.timer` was ENABLED on the host at 15:23–15:25Z.** The architect's own block enabled it,
      not the deploy block (350 item 3). The NHL landing watch has collected since. Verbatim (ARCHITECT 2026-11-12 10:55
      ET, addendum 354 item 1, in part): "the operator enabled sp-availability-observe at 15:23–15:25Z by my block (both
      unit files identical to the tag; the dry run exit 0; the first tick at 15:25:02Z wrote observation #5, a MISSED
      row for a T-120 poll that was due before the watch existed; the timer set CLEAN at 21)". The host's timer set is
      21 from then on: the deploy's 20 plus this one.
    - **The first fixtures_NHL pair under v1.6.7's comparator is CLEAN.** Verbatim (ARCHITECT 2026-11-12 11:25 ET,
      addendum 355 item 2, as Release Issue #949's "After the tag" carries it): "First fixtures_NHL pair under v1.6.7's
      comparator, 2026-11-12: CLEAN — 24 rows compared in the window on each side, 0 diffs; 37 outside the window on
      each side, not compared; 420 host-only columns masked and counted; status `success` on the host's 16:00:38Z push
      (bc96d6e0), `pending` (awaiting host) on the laptop's 12:55Z push before it. First real compare verdict since MLB
      closed. It certifies the shared ingestion and fixture-row path on NHL, nothing about the market, the Desk or any
      model (335 item 4(a))." The read itself (355 item 1) is on #949.
    - The bulletin hooks (#916) run from this tag: the first hooked one is the 11-12 NFL closing (349 item 5).
  - **Carries:** git's `v1.6.6..v1.6.7` holds sixteen PRs: #913, #916, #918, #919, #922, #923, #925, #927, #929, #931,
    #933, #934, #935, #936, #938, #939 (89 commits with the fold commit, 68 files). Counted from `git log --merges
    v1.6.6..v1.6.7`: 21 merge commits, of which 16 are "Merge pull request #N"; sixteen CHANGELOG sections, one per
    PR.
  - **Not in the tag:** #942 (the `check_db` fence walking data/ by device and inode): its head moved during the window
    and it took the next one (349 item 1). It merged after the tag, with #948 (the three `intl-elo-confirm --db`
    nits, #940) (main 1e51c287). The next tag's span opens with these two.
  - **Release Issue:** #949 (ritual step 4), opened 2026-11-12 by ARCHITECT 2026-11-12 09:50 ET, addendum 349 item
    3: the notes line for line, the tag, 349 items 2 and 3 verbatim, and the deploy record of 350 item 1.
- **v1.6.8** (ARCHITECT, addendum 373, the tag ruling, as Release Issue #990 quotes it): no migration, and none was
  due. The commit is the #989 merge b3c5fbcf, the ledger compile afc17728 (32 changelog fragments, 32 ledger entries)
  over 1790723d (#988's merge), as v1.5.0's was the #645 merge. The tag was cut and pushed by the operator from the
  architect's block once CI read green on the tag's commit: tagger stamp 2026-11-13 21:13:23Z (16:13:23 -0500). The
  block's first run at 15:58 ET stopped on CI in progress and cut nothing (374 item 1). Verbatim (373 item 3):
  "THE RULING: v1.6.8 IS RULED ON b3c5fbcf0791ff9201136d57882b80d33f01a474. The commit is the #989 merge, the ledger
  compile afc17728 over 1790723d, as v1.5.0's was the #645 merge. The operator cuts and pushes it with my block once
  clause 1(a) reads green; the deploy follows by my block (no migration, requirements.txt unchanged, three unit files
  shipped and neither installed nor enabled). Then 371 item 5(c)'s order."
  - **Step 1 (373 item 1, verbatim):**
    - (a): "CI ON THE TAG'S COMMIT: b3c5fbcf0791ff9201136d57882b80d33f01a474 (the #989 merge, 15:54:40 ET); its two
      smoke jobs were still running when I wrote this, and the tag block refuses to cut until every check on that sha
      reads success or skipped. #989's own head afc17728 was green at the merge (seven checks success, one skipped)."
    - (b): "THE HOST'S RECEIPTS SINCE THE v1.6.7 TAG, read on the host at 19:47Z by my block: 727 lines (1,354 with the
      step rows), ONE failing row, named: the failure page of 11-13 06:00Z for sp-availability-observe.service,
      delivered — one run of 317 of the NHL landing watch exited 1 on a ReadTimeout of the league's schedule read at
      06:00:32Z. It is a provider read that timed out on a watch that stores what it sees and marks what it misses; no
      chain failed, no step failed, nothing of the release under test is at fault. Explained, and not a bar to the tag
      (v1.6.5 was ruled the same way on two explained rows). The timers 21 expected and 21 active, none missing or
      stray; no failed unit; the checkout clean on v1.6.7 (6792cefe); no reboot pending."
    - (c): "THE COMPARE: 2026-11-13 CLEAN, as 371 item 3 records it." That record, verbatim (371 item 3):
      "2026-11-13 CLEAN. fixtures_NHL, 21 rows each side, 0 differences; 45 rows outside the window each side; 362
      host-only columns; the host's push 5840a88 at 16:01:04Z, status success. My hand run of v1.6.7's own comparator
      on laptop/2026-11-13 against host/2026-11-13 agrees. Second CLEAN day of two."
  - **Step 2 (373 item 2, verbatim):** "#989 merged by exact head afc17728 (one commit, the compile on 1790723d). I
    re-ran scripts/ledger.py compile on 1790723d in a scratch worktree before the merge and got the tree
    69e65b0742bc57858a9191188c62e5ca08d20ccb, the PR head's own; the merge commit b3c5fbcf carries the same tree, 0
    fragments pending. The notes, written on the laptop from b3c5fbcf: 323 lines, 32 sections since v1.6.7, no AMENDED
    line, no ✗ line."
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.8`): 323 lines and 83,500 bytes (its final newline included); 33 lines begin with `#` (the header and all 32
      `## ` section headings).
    - It is byte-identical to `python3 scripts/release_notes.py --to b3c5fbcf0791ff9201136d57882b80d33f01a474` (323
      lines, exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line. The one occurrence of the word quotes v1.6.7's record inside #951's section.
  - **The tag, verbatim (ARCHITECT, addendum 374 item 1):** "THE TAG (the ritual's step 3, the operator's console,
    16:13 ET): "CI on b3c5fbcf: fragments=skipped smoke-py310=success smoke=success"; "notes: 323 lines · 32 sections ·
    first line: # Release notes · b3c5fbcf0791ff9201136d57882b80d33f01a474 (b3c5fbcf) · since v1.6.7"; "PUSHED
    v1.6.8"; "tag object: 5a88468c646ae2198790da448b11d4ddf7befbe1 · points at:
    b3c5fbcf0791ff9201136d57882b80d33f01a474 · tagger: 2026-11-13 16:13:23 -0500". My own read of origin after it: the
    tag object 5a88468c, its commit b3c5fbcf (main's head), 32 sections in its message. The first run of the block at
    15:58 ET stopped on CI in progress and cut nothing; that is clause 1(a) of 373 doing its work."
  - **The deploy record, verbatim (ARCHITECT, addendum 374 item 2):** "THE DEPLOY (the operator's console, the host at
    2026-11-13T21:14Z, by my block): before, "release before: v1.6.7 · 6792cefe · reboot pending: no"; "DRY RUN: would
    deploy v1.6.7 -> v1.6.8 (b3c5fbcf)", dry run exit 0; "✓ deploy v1.6.7 -> v1.6.8 (b3c5fbcf, 83 files)"; "· shipped
    timers not in /etc/sports-predictor/timers.enabled: 3 on MLB_LAPTOP_ONLY (held off by T11) · 3 on TIMERS_BY_BLOCK
    (held off by T11)"; deploy exit 0; "after: v1.6.8 · b3c5fbcf0791ff9201136d57882b80d33f01a474". The receipt row: "|
    11-13 21:14 | sp-vps-1 | deploy | 0 |  | v1.6.7 -> v1.6.8 (b3c5fbcf) |  |". No migration ran and none was due.
    After: "timers.enabled 21 names · expected active 21 · active 21 · missing: none · stray: none";
    sp-tennis-daily.timer disabled; sp-ncaamb-daily.timer and sp-availability-graph.timer not-found (their unit files
    are in the checkout, 3 of 3, and none is in /etc/systemd/system: install.sh has not run for them and runs only in
    my enabling blocks); sp-availability-observe.timer active; git status empty; no failed unit."
  - **The state after it, verbatim (ARCHITECT, addendum 374 item 3):** "THE STATE, for both: production is v1.6.8 on
    b3c5fbcf; main is b3c5fbcf; the HELD LIST on the host is sp-tennis-daily.timer, sp-ncaamb-daily.timer,
    sp-availability-graph.timer. Nothing on the host has installed the graph engine's requirements, the probe's
    reader, or any NCAAMB row. The next three host steps are mine, each by its own block and none tonight: the graph
    engine's install and first run; the injury probe's report phase (structure-only console); the goalie agreement
    receipt on a host backup copy." PRODUCTION = v1.6.8.
  - **What changed for the host, read from git (`v1.6.7..v1.6.8`):**
    - `src/db/schema.py` and every `migrate_*.py` are unchanged, and so is `requirements.txt`.
    - Two side requirements files are new: `requirements-graph.txt` (#943) and `requirements-probe-pdf.txt` (#970).
      `sp_deploy` names neither and installs neither; the architect's blocks install them, by hash.
    - Three unit files are new, shipped and neither installed nor enabled: `sp-availability-graph.service` and
      `.timer` (#943), and `sp-ncaamb-daily.timer` (#957).
    - The held set after the deploy is unchanged: sp-tennis-daily, sp-ncaamb-daily and sp-availability-graph.
  - **Carries:** git's `v1.6.7..v1.6.8` holds 164 commits and 83 files. Of its 40 merge commits, 33 are "Merge pull
    request #N" on main's first parent: the 32 PRs the notes carry, one CHANGELOG section each, and the fold PR #989.
    The 32: #942, #943, #946, #948, #951, #952, #954, #957, #958, #961, #962, #963, #964, #966, #967, #968, #970, #971,
    #973, #974, #975, #976, #977, #978, #980, #981, #982, #983, #984, #985, #987, #988. #942 and #948 were v1.6.7's
    "Not in the tag". #943 and #946 merged after the v1.6.7 tag's commit and before #951 (371 item 5(a)).
  - **Release Issue:** #990 (ritual step 4), opened 2026-11-13 by ARCHITECT, addendum 374 item 4.
    - It carries 373 items 1–3 and 374 items 1–3 verbatim, the 32 from git, and the record line.
    - It also carries the notes in two comments. GitHub stores three of their characters differently, all in #981's
      section; the byte-identical copy is the tag.
- **v1.6.9** (ARCHITECT, addendum 400 item 3, the tag ruling, as Release Issue #1027 quotes it): no migration, and none was
  due. The commit is the #1025 merge 482de3fd, the ledger compile f6c8ba27 (22 changelog fragments, 23 ledger entries)
  over ff8042fe (#1022's merge), as v1.6.8's was the #989 merge. The tag was cut and pushed by the operator from the
  architect's block once CI read green on the tag's commit: tagger stamp 2026-11-15 19:57:26Z (14:57:26 -0500).
  Verbatim (400 item 3): "RULED: v1.6.9 IS CUT ON 482de3fd. The operator cuts and pushes it by my block (step 3), then
  deploys it on the host by my block. After the deploy, by my blocks and in this order, as 398 item 4 has it: the
  graph (unit reinstalled, one first run, the timer enabled only on ok), then the goalies (one hand run from
  2026-10-01, a backup first, then the coverage read on a backup copy)."
  - **Step 1:** (a) the compare, verbatim (395 item 3): "DEV 1 — THE DAY'S COMPARE, for v1.6.9's step 1 whenever the
    operator calls it: 2026-11-15, v1.6.8's own comparator (b3c5fbcf) on the mirror at 7ecb70b, laptop/2026-11-15
    against host/2026-11-15. VERDICT CLEAN. fixtures_NHL: rows laptop 21, host 21, diffs 0;
    42 rows a side outside the window; 363 host-only columns; code-version skew named (laptop e3f55ee2, host
    b3c5fbcf); 9 files expected one-sided; exit 0. The host's nhl-daily export landed at 16:00:40Z." (b) the host's
    receipts since the v1.6.8 tag, verbatim (399 item 1): "v1.6.9 STEP 1(b), THE HOST'S RECEIPTS SINCE THE v1.6.8 TAG
    — READ. By my block on the host at 2026-11-15T17:23Z: host on v1.6.8 (b3c5fbcf), up 12 h 53 min, no reboot
    pending; the window read 45 h. 1,253 chain and unit rows, 3 failing; with step rows 2,356, 9 failing. Every
    failing row, NAMED: (a) 11-14 13:08Z, the failure page for sp-availability-graph.service: the row 398 item 2(b)
    named before the read. The journal has that one start and that one failure (the --db fence refusing under the
    unit's sandbox; fixed on main by #996). The timer is disabled and inactive. (b) 11-15 15:06Z,
    sp-chain@window.service, exit 1, steps 16/22, and its failure page (delivered). NOT named before the read; read
    now by a second block (17:25Z). Its six failing steps are the two single-day sync-matches for UNL 2026/27, CNL
    2025/26 and FRIENDLIES_INT 2026, each answered by API-Football (src/adapters/api_football.py:252) with "Free plans
    do not have access to this season", each in 1.3 to 3.1 s, none retried. The SAME six commands exit 0 in every
    other window run of the day, the 14:05Z run before it and the 16:05Z and 17:05Z runs after it included. That
    answer appears in no other of the 18,795 receipt rows the file holds (from 11-01). The weekly full-season chain at
    06:00Z and every other soccer step of the day exit 0. READ AS: the provider treating the key as a free-plan key
    for about one minute. Not a defect of the code being tagged, and not of v1.6.8. The operator is checking the
    subscription's own page (the plan it shows, its renewal date, a payment attempted today). (c) The landing watch:
    482 runs finished, 0 failed, since the v1.6.8 deploy. (d) Timers: timers.enabled 21 names, 21 expected active, 21
    active, none missing, none stray. No failed unit. The checkout is clean. STEP 1(b) IS MET: every failing row is
    named. Step 1(a) was met by 395 item 3. Step 1(c) is the tag block's." (c) CI on the tag's commit, with step 1 met
    in full, verbatim (400 item 2): "STEP 1 IS MET IN FULL: (a) the day's compare CLEAN (395 item 3); (b) the host's
    receipts since the
    v1.6.8 tag, every failing row named (399 item 1); (c) CI green on 482de3fd (smoke and smoke-py310 success;
    fragments skipped), read at 13:24 ET, and read again by the tag block before it cuts."
  - **Step 2 (400 item 1, verbatim):** "THE FOLD IS IN (step 2). #1025 merged at f6c8ba27 by my block; main is
    482de3fdc4ee81ee532733975fd127999d6b7843, tree de6cbfff, the tree my own compile on ff8042fe gave. No fragment
    pending. The release notes were written on the merge commit: 361 lines, 22 sections, no AMENDED line, no failing
    line, as my preview on the fold's head read. Your span count is accepted: 22 PR merges and 3 merges of main into
    PR branches since b3c5fbcf."
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.9`): 361 lines and 47,754 bytes (its final newline included); 23 lines begin with `#`
      (the header and all 22 `## ` section headings).
    - It is byte-identical to `python3 scripts/release_notes.py --to 482de3fdc4ee81ee532733975fd127999d6b7843` (361 lines,
      exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line. The one `✗` sits inside #1021's section and quotes the goalie step's own failure line.
  - **The tag, the deploy and the state after it, verbatim (ARCHITECT, addendum 402 item 1):** "v1.6.9 IS TAGGED AND
    DEPLOYED. (a) THE TAG (step 3), by my block, the operator's hand: CI read again on 482de3fd (smoke and smoke-py310
    success, fragments skipped); the notes file 361 lines, 22 sections, its first line naming the commit; git tag -a
    v1.6.9 --cleanup=verbatim -F the notes; pushed. Tag object eb3becef4f5f24524cefa803923c463e416e908c, pointing at
    482de3fdc4ee81ee532733975fd127999d6b7843, tagger time 2026-11-15 14:57:26 -0500 (19:57:26Z). (b) THE DEPLOY, by my
    block on the host at 2026-11-15T19:57Z: release before v1.6.8 (b3c5fbcf), no reboot pending; the dry run "would
    deploy v1.6.8 -> v1.6.9 (482de3fd)", exit 0; the deploy "v1.6.8 -> v1.6.9 (482de3fd, 47 files)", exit 0; HEAD is
    482de3fd; the deploy's receipt row at 11-15 19:57, exit 0. Shipped timers not in timers.enabled: 3 on
    MLB_LAPTOP_ONLY and 3 on TIMERS_BY_BLOCK, held off by T11, as before. (c) AFTER IT: timers.enabled 21 names, 21
    expected active, 21 active, none missing, none stray; sp-tennis-daily.timer disabled, sp-ncaamb-daily.timer not
    installed, sp-availability-graph.timer disabled; the landing watch's timer active; no failed unit; the checkout
    clean." PRODUCTION = v1.6.9.
  - **What changed for the host, read from git (`v1.6.8..v1.6.9`):**
    - `src/db/schema.py`, every `migrate_*.py`, `requirements.txt` and both side requirements files are unchanged.
    - Three deploy files changed: `deploy/hosting/chains.py` (#1021, the daily goalie step in nhl-daily, UNMETERED, its
      `go_on`), `deploy/hosting/exports_mirror.py` (#1000) and `deploy/hosting/systemd/sp-availability-graph.service`
      (#996, the unit's sandbox lines). No unit file was added: the pack ships 27 timers, as at v1.6.8.
    - The held set right after the deploy is unchanged: sp-tennis-daily, sp-ncaamb-daily and sp-availability-graph (402
      item 1(c)).
  - **After the deploy, by the architect's blocks (398 item 4; 402 item 3):**
    - The graph, 2026-11-15T20:01Z on v1.6.9 (ARCHITECT, addendum 404 item 1, verbatim in part): "THE GRAPH IS BUILT ON
      THE HOST IN ITS NODE SHAPE AND ITS TIMER IS ENABLED". The first run by the unit: systemctl start exit 0,
      Result=success, 247.7 s, 1,346,489 assertion nodes equal to the record's assertions; "ok": true, buffer_pool
      268435456, memory_limit 1610612736 (404 item 1(c)-(d)). sp-availability-graph.timer enabled, next run 2026-11-16
      10:20:00 UTC; 22 timers active, none missing, none stray (404 item 1(e)). "THE HELD LIST ON THE HOST IS NOW TWO:
      sp-tennis-daily.timer (installed, disabled) and sp-ncaamb-daily.timer (not installed)."
    - The goalie backfill, 2026-11-15T20:13Z to 20:18Z on v1.6.9 (ARCHITECT, addendum 405 item 1, verbatim in part):
      "THE HOST'S GOALIE BACKFILL RAN (389 item 4(c); 398 item 4(b))." The dry run and the real run for 2026-10-01 ..
      2026-11-15 each read schedule_calls 7 and boxscore_calls 317, all 200, nothing refused; rows_written 1268, exit 0,
      under the chains' own database lock. After it, on a backup copy: 18,066 appearance rows, 4,517 games, 325
      finished 2026-27 regular-season games with both starters, the same as the laptop (405 item 1(d)-(e)). A hand
      run, not under sp_run: it has no receipt row, and 405 and #1027's comment are its record (405 item 2). From
      2026-11-16 16:00Z nhl-daily's own step keeps it current.
    - "v1.6.9's DAY, CLOSED: tagged, deployed, the graph built and its timer on, the goalie record caught up on both
      machines, KXNCAAMBGAME's table of 313 lines on main and replayed." (405 item 4, verbatim in part.)
  - **Carries:** git's `v1.6.8..v1.6.9` holds 118 commits and 47 files. Of its 26 merge commits, 23 are "Merge pull
    request #N" on main's first parent: the 22 PRs the notes carry, one CHANGELOG section each, and the fold PR #1025;
    the other 3 merge main into PR branches (#1017's, #1004's, #1007's). The 22: #991, #993, #994, #996, #997, #998,
    #999, #1000, #1002, #1004, #1005, #1006, #1007, #1011, #1012, #1014, #1015, #1016, #1017, #1019, #1021, #1022. Not
    in the tag: #1023 (the 60 hand-ruled KXNCAAMBGAME lines), merged after the tag by the architect's block (400 item
    5; 402 item 4); it opens the next span.
  - **Release Issue:** #1027 (ritual step 4), opened 2026-11-15 by ARCHITECT, addendum 402 item 2. It was put on its
    milestone v1.6.9 on 2026-11-21, as a backfill: it had been opened with none (ARCHITECT, addendum 439 item 2(a)).
    - It carries 395 item 3, 399 item 1, 400 items 1-3 and 402 item 1 verbatim, what the release puts on the host as 402
      item 2 names it, the 22 from git, and the record line.
    - It also carries the notes in one comment; read back from GitHub, the comment is the tag message character for
      character, with the server's attribution footer after it. The byte-identical copy is the tag.
    - Addenda 404 (the graph's first run and its enable) and 405 (the goalie backfill) are each pasted verbatim in a
      comment of its own (402 item 3; each addendum's heading).
- **v1.6.10** (ARCHITECT, addendum 436 item 1, as Release Issue #1061 quotes it): no migration, and none was due. The
  commit is the #1060 merge 67f02dfc, as v1.6.9's was the #1025 merge: the ledger compile d824529b (17 changelog
  fragments, 20 ledger entries) over e65457ef (#1036's merge). Its tree e93c87c5 is the tree of the architect's own
  compile (435 item 3(a); 436 item 1(b)). The tag was ruled Friday 18:52 ET and cut by the operator Saturday (436 item
  1(c)); it is on origin, as Code fetched it. Its tagger stamp is 2026-11-21 12:57:39Z (07:57:39 -0500). Verbatim (436 item 1, its heading):
  "v1.6.10 IS PRODUCTION (the ritual, each step by my block)."
  - **Step 1 (436 item 1(a), verbatim):** "STEP 1. The host's receipts since the v1.6.9 tag, read Friday 12:55Z: 2,212
    lines (4,087 with the step rows), 0 failing; the landing watch 1,236 runs finished, 0 failed; the graph unit 6
    starts, 0 failed; timers 22 of 22; no failed unit; the checkout clean. The compare, by hand with 67f02dfc's
    comparator and --since 0: 2026-11-19 CLEAN (fixtures_NHL 26 rows each side, 0 diffs) and 2026-11-20 CLEAN (19 each,
    0 diffs); the code-version skew named on both."
  - **Step 2 (436 item 1(b), verbatim):** "STEP 2. The fold, #1060, merged at d824529b: main 67f02dfc, tree e93c87c5 (my
    own compile's); 17 changelog fragments and 20 ledger entries folded; the notes 170 lines, 17 sections, no AMENDED
    line, no failing line. CI green on 67f02dfc." The fold's ruling (435 item 3) is quoted whole in #1061.
  - **Step 3, the tag (436 item 1(c), verbatim):** "STEP 3. Ruled Friday 18:52 ET; cut by the operator Saturday:
    v1.6.10, tag object a081dceded6b897f3f3623de16518bdd0acb9bdd on 67f02dfc1bdcd30ab7860dd1cc5c78737908a1d8, tagger
    stamp 2026-11-21 07:57:39 -0500 (12:57:39Z), --cleanup=verbatim; the message keeps the header and all 17 section
    headings."
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.10`): 170 lines and 18,735 bytes (its final newline included); 18 lines begin with `#`
      (the header and all 17 `## ` section headings).
    - It is byte-identical to `python3 scripts/release_notes.py --to 67f02dfc1bdcd30ab7860dd1cc5c78737908a1d8` (170
      lines, exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line and no `✗`. The one `FAILED` is inside #1039's section, where it quotes the probe's own
      `VERDICT FAILED` label.
  - **Step 5, the deploy and the state after it (436 item 1(d), verbatim):** "STEP 5. On the host at 12:58Z: v1.6.9 to
    v1.6.10 (67f02dfc, 27 files), exit 0; no migration, no unit file, requirements unchanged; timers 22 of 22, the two
    held units as they were; the college football table on the checkout reads the ruled sha256 0698c81d...; no failed
    unit; a clean checkout." PRODUCTION = v1.6.10.
  - **A gap, named (436 item 1(e), verbatim):** "A GAP, NAMED: the deploy block read the last 12 hours of receipts (592
    lines, 0 failing). I wrote it for Friday evening and it ran Saturday morning, so the receipts from Friday 12:55Z to
    Saturday 00:58Z were not read before the deploy. My next host read covers them, and I record what it finds."
  - **After the deploy, the gap closed (ARCHITECT 2026-11-21 08:15 ET, addendum 438 item 1, verbatim):** "THE
    POST-DEPLOY READ (436 item 1(e)'s gap, closed). The host at 13:13Z on v1.6.10 (67f02dfc): the receipts of the last
    25 hours, from before Friday's read, 1,258 lines (2,429 with the step rows), 0 failing; the landing watch 269 runs
    finished, 0 failed; the graph unit one start, 0 failed, its timer enabled and active; timers 22 of 22, none missing
    or stray; no failed unit; a clean checkout; no reboot pending. The host's first college football file on the tag
    (fixtures_NCAA_2026-11-21.json, exported 13:00:35Z, git_sha 67f02dfc, 148 rows, 125 with a Kalshi quote) places
    KXNCAAFGAME-26NOV21ARKTEX on Arkansas at Texas, ARK away and TEX home; Friday's file on v1.6.9 held no quote on that
    game. The table is doing on the host what the replay said it would."
  - **What changed for the host, read from git (`v1.6.9..v1.6.10`):**
    - `src/db/schema.py`, every `migrate_*.py`, `requirements.txt` and both side requirements files are unchanged.
    - No file under `deploy/` changed. The pack ships 27 timers, as at v1.6.9.
    - KXNCAAFGAME's name table (#1036), 264 lines, sha256 `0698c81d7c05e1c4fdcf30d7a09f95f9e34ba5812e077139a3e93dd7fc0b903e`:
      the Friday replay was ruled CLEAN and the table to the host in this tag (435 item 2).
    - KXNCAAMBGAME's 60 hand-ruled lines (#1023), 313 lines in all; the proposer's and the replay's lines (#1033); the
      graph rebuild's `peak` (#1031); the read-only `scripts/ncaa_listing_probe.py` (#1039), run by hand only.
  - **Carries:** git's `v1.6.9..v1.6.10` holds 76 commits and 27 files. Of its 22 merge commits, 18 are "Merge pull
    request #N" on main's first parent: the 17 PRs the notes carry, one CHANGELOG section each, and the fold PR #1060;
    the other 4 merge main into PR branches (two in #1036's, one in #1054's, one in #1023's). The 17: #1023, #1028,
    #1030, #1031, #1032, #1033, #1034, #1036, #1037, #1039, #1040, #1042, #1043, #1045, #1046, #1049, #1054. Not in the
    tag: #1056, #1059 and #1057, merged after the tag by the architect's block, each by its exact head (436 item 3);
    they open the next span.
  - **Release Issue:** #1061 (ritual step 4), opened 2026-11-21 by ARCHITECT, addendum 436 item 2, on the milestone
    v1.6.10 (addendum 439 item 2(a): the runbook's step 4 governs).
    - It carries 435 item 3 and 436 item 1 verbatim, what the release puts on the host, the 17 from git, and the record
      line.
    - It also carries the notes in one comment (7063157208). Read back from GitHub, the comment is the script's output
      character for character, with the server's attribution footer after it. The byte-identical copy is the tag.
    - Addendum 438 item 1 (the post-deploy read that closes 436 item 1(e)'s gap) is pasted verbatim in a comment of its
      own.
- **v1.6.11** (ARCHITECT 2026-11-25 09:41 ET, addendum 528 item 1): no migration, and none was due. The commit is the
  #1121 merge 3b63269b, as v1.6.10's was the #1060 merge: the ledger compile 1688ea48 (36 changelog fragments, 38
  ledger entries) over 9fcd5e8d (#1113's merge). Its tree 0dedefdb is the tree of the architect's own compile on
  9fcd5e8d (512 item 1(a); 514 item 1). The tag was cut by the operator's own hand from the architect's block and is on
  origin, as Code fetched it. Its tagger stamp is 2026-11-25 14:54:00Z (09:54:00 -0500). Verbatim (528 item 1, its
  heading): "v1.6.11 IS RULED: THE TAG IS CUT ON 3b63269b." **NOT DEPLOYED:** the deploy's day is left open until the
  architect gives it (528 item 3), and the host stays on v1.6.10 until his read after its own reboot (530 item 1(c)).
  PRODUCTION stays v1.6.10.
  - **Step 1 (528 item 1, verbatim):** "The three conditions are met: (a) CI is green on 3b63269b. (b) The compare of
    2026-11-24 is CLEAN (525 item 2). (c) THE HOST'S RECEIPTS SINCE THE v1.6.10 TAG, by the operator's block at 14:38Z:
    98 hours; 3,165 rows, 6,017 with the steps; 0 failing. The landing watch: 1,076 runs, none failed. The graph unit:
    none failed. Timers: 22 named, 22 active, none missing, none stray. No failed unit; the checkout is clean on
    v1.6.10. The operator has the tag block. It reads CI itself and refuses a tag that exists."
  - **Step 1(b), the compare (ARCHITECT 2026-11-25 08:09 ET, addendum 525 item 2, verbatim):** "THE DAY'S COMPARE
    (2026-11-24) IS CLEAN, by the repo's own tool on the mirror at 3b63269b: one paired kind compared, fixtures_NHL, 11
    rows a side in the window, no difference; twelve files one-sided as expected; the skew named is the laptop's
    498a9295 against the host's 67f02dfc. With CI green on 3b63269b that is two of the tag's three conditions. The third
    is the host's receipts since the v1.6.10 tag, by the operator's block this morning."
  - **Step 2, the fold (ARCHITECT 2026-11-24 17:07 ET, addendum 512 item 1, verbatim in part, to (b)):** "THE v1.6.11 FOLD, #1121, IS
    READ AT 1688ea48 AND IS MERGE-READY WHEN ITS CI IS GREEN. (a) It was cut from 9fcd5e8d, as expected. I ran the
    ledger compile on that main myself and got the fold's tree, 0dedefdb: BACKLOG.md, CHANGELOG.md and 74 deleted
    fragment files, 36 sections and 38 entries, nothing else. The review found nothing. (b) The release notes on the
    fold's commit, my preview: exit 0, 565 lines, 36 sections, no AMENDED line and no failing line." And its merge
    (ARCHITECT 2026-11-24 17:24 ET, addendum 514 item 1, verbatim): "THE FOLD IS MERGED. #1121 at 1688ea48 was merged
    by the operator's agent from my block at about 17:23 ET; the first run stopped rightly while CI was running. MAIN IS
    3b63269b, its tree the fold's, 0dedefdb, with no fragment pending. The release notes are written on the laptop:
    exit 0, 565 lines, 36 sections, no AMENDED line and no failing line, as my preview had them." #1121 merged
    2026-11-24T22:23:20Z. #1116 was not on main at 17:00 ET, so the fold did not carry it, and the fold's body says so
    (508 item 1(c); 512 item 2).
  - **Main held, then released (514 item 2 in part and 528 item 3 whole, verbatim):** "MAIN IS HELD AT 3b63269b UNTIL v1.6.11 IS CUT.
    Nothing merges and nobody pushes to main before the tag." Then: "MAIN IS RELEASED WHEN THE TAG IS ON GITHUB, and not
    a minute before. Then the five waiting PRs merge by my one block, which reads the tag first: #1116, #1115, #1117,
    #1124, #1126. DEV 1: the records PR follows #1116's merge; the release record names the tag's day and leaves the
    deploy's day open until I give it."
  - **Step 3, the tag, read from git:** tag object `4d4f00497517db7d332a08521f35343b65bfcd62` on
    `3b63269b5463ebddde57bf3781bf79caeca7ae54` (tree `0dedefdb24d121185a366788d6523fb3dfd47524`); tagger timestamp
    1795618440 -0500, which is 2026-11-25 09:54:00 -0500 (14:54:00Z), the tag's day 2026-11-25.
  - **The tag and the merges, read by the architect on GitHub (ARCHITECT 2026-11-25 10:11 ET, addendum 530 item 1(a)
    to (d), verbatim):** "(a) v1.6.11 is cut: the tag object 4d4f0049 points at 3b63269b, tagged 2026-11-25 09:54 ET by
    the operator's own hand, its message the notes file whole (565 lines, 36 sections). (b) By my block, after the tag:
    #1116 at 39f1cc21, #1115 at 14cc90be, #1117 at 2934ceea, #1124 at 6edc4515, #1126 at 1dd09e8d. MAIN IS 1dd09e8d AND
    IS NO LONGER HELD. (c) THE DEPLOY IS NOT TODAY (528): the host stays on v1.6.10 until my read after its own reboot.
    Nothing merged today is on the host, and no session writes as if it were. (d) The roadmap on main prints overdue:
    0."
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.11`): 565 lines and 77,738 bytes (its final newline included); 37 lines begin with
      `#` (the header and all 36 `## ` section headings). Its first line reads "# Release notes ·
      3b63269b5463ebddde57bf3781bf79caeca7ae54 (3b63269b) · since v1.6.10".
    - It is byte-identical to `python3 scripts/release_notes.py --to 3b63269b5463ebddde57bf3781bf79caeca7ae54` (565
      lines, exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line, no `✗` and no `FAIL`.
  - **The deploy (528 item 2, verbatim):** "THE DEPLOY IS NOT TODAY. The same console reads "reboot pending: YES". My
    deploy block refuses on a pending reboot and I keep that refusal: one change at a time on the host. The host
    reboots itself at 04:30 UTC when a security upgrade asks (322 item 1). The deploy follows my read of the host after
    that reboot, on the day the operator chooses. NOTHING WAITS ON IT: main is released by the tag, not by the
    deploy." The deploy's day: open, until the architect gives it (528 item 3).
  - **What changed for the host, read from git (`v1.6.10..v1.6.11`):**
    - `src/db/schema.py`, every `migrate_*.py`, `requirements.txt` and both side requirements files are unchanged
      (514 item 3: "schema.py, requirements.txt and the unit files are unchanged and there is no migration").
    - Three deploy/hosting files changed, all three named as 514 item 3 rules: `deploy/hosting/laptop_routine.py`, new
      (#1096, the laptop's morning steps as one command; it runs on the laptop); `deploy/hosting/sp_window_page.py`
      (#1104, the window page carries the registry's certification for each model row); and
      `deploy/hosting/compare_exports.py` (#1064, with soccer-v23's dormant PASS shadow on the host's PL pages). No unit
      file was added or changed: the pack ships 27 timers, as at v1.6.10.
  - **Carries:** git's `v1.6.10..v1.6.11` holds 161 commits and 63 files. Of its 50 merge commits, 37 are "Merge pull
    request #N" on main's first parent: the 36 PRs the notes carry, one CHANGELOG section each, and the fold PR #1121.
    The other 13 merge into PR branches: main or another branch four times into #1096's, three times into #1086's,
    twice into #1075's and once each into #1085's, #1077's and #1056's; and fcbfff35 merges the laptop's PD
    substitution commit 371aca2c into #1088's (addendum 460 item 3). The 36: #1056, #1057, #1059, #1062, #1063, #1064,
    #1065, #1066, #1068, #1069, #1070, #1071, #1075, #1076, #1077, #1080, #1082, #1083, #1085, #1086, #1088, #1090,
    #1091, #1094, #1095, #1096, #1097, #1099, #1100, #1101, #1103, #1104, #1105, #1106, #1107, #1113. Not in the tag:
    #1116 (39f1cc21), #1115 (14cc90be), #1117 (2934ceea), #1124 (6edc4515) and #1126 (1dd09e8d), merged after the tag
    by the architect's one block, which read the tag first (528 item 3; 530 item 1(b)); they open the next span.
  - **The host's MLB hold, set after the tag and on v1.6.10 (ARCHITECT 2026-11-25 10:26 ET, addendum 531 item 1,
    verbatim in part):** "THE MLB SYNC HOLD ON THE HOST (522), by my OPERATOR block, 15:22Z, on v1.6.10." **The host
    holds MLB from 2026-11-25, lifted only by the architect's block with the plan's renewal before the 2027 season**
    (531 item 1(d), whose words are "the host holds MLB from 2026-11-25, lifted only by my block with the plan's renewal
    before the 2027 season (522 item 4)"; corrected by ARCHITECT 2026-11-25 13:42 ET, addendum 537 item 3 Q2, verbatim in part:
    "MY ERROR IN 531 item 1(d): the cite is 522 items 3(b) and 3(d), not item 4."; the lift as 522 item 3(b) rules it,
    "I lift it by block when the plan is back", and 522 item 3(d): "The plan must be back before the first 2027 game the
    live path prices"). It is not a file
    of the tag: one bare line naming MLB in the host's env file (531 item 1(a)), and "No timer, unit or chain changed"
    (531 item 1(c)). The hosting spec's section O carries it beside `SP_SYNC_HOLD`, with 531 item 1(a) to (c) whole.
  - **Release Issue:** #1138 (ritual step 4), opened 2026-11-25 on ARCHITECT 2026-11-25 13:42 ET, addendum 537 item 3
    Q3, on the milestone v1.6.11. Verbatim (537 item 3 Q3): "OPEN THE RELEASE ISSUE NOW. The tag exists; the Issue names
    the tag's day and says the deploy waits for the host's own reboot. The deploy's lines are added the day it runs."
    - It is "Release v1.6.11 (3b63269b)", labelled release, track:H, class:lane, sport:all and size:S, in the form of
      v1.6.10's #1061. It names the tag's day (cut 2026-11-25, 14:54:00Z) and says the deploy waits for the host's own
      reboot (528 item 2; 530 item 1(c)). The deploy's lines are added the day it runs.
    - It carries the notes in two comments (7171823071 and 7171823693). Read back from GitHub, each with the server's
      attribution footer after it, the two bodies joined by one blank line are the tag message character for character
      (77,642 characters, its final newline included).
- **v1.6.12** (ARCHITECT 2026-11-27 12:10 ET, addendum 578 item 2): no migration, and none was due. The commit is the
  #1171 merge 412003a7, as v1.6.11's was the #1121 merge: the ledger compile a152b22d (32 changelog fragments, 33
  ledger entries) over 6d511184 (#1170's merge). Its tree 5132fedc is the tree of the architect's own compile on
  6d511184 (577 item 1(a)). The tag was cut by the operator's own hand from the architect's block and is on origin, as
  Code fetched it. Its tagger stamp is 2026-11-27 17:41:07Z (12:41:07 -0500). ONE TAG AND ONE DEPLOY (565 item 2(e),
  for a REJECT; 573 item 4(f)): it carries the record of soccer-v23's one run and its REJECT (#1170) and every merge
  since v1.6.11, and the host went from v1.6.10 to v1.6.12 in one deploy; v1.6.11 was never deployed by itself.
  **DEPLOYED 2026-11-27 18:25Z. PRODUCTION = v1.6.12** (580 item 2).
  - **Step 1, the tag's three conditions (577 item 2, verbatim):** "2. THE TAG's THREE CONDITIONS (docs/RELEASES.md),
    for v1.6.12: (a) THE HOST's RECEIPTS: read this morning by the operator's block (572 item 1(a)): 0 failing rows in
    the 47 hours since Wednesday's read, which itself held 0 over 98 hours; 22 timers, clean; no failed unit. (b) THE
    DAY's COMPARE (2026-11-26) IS CLEAN, by the repo's own tool on the mirror at main 6d511184: one paired kind
    compared, fixtures_NHL, 27 rows a side in the window, no difference; nine files one-sided as expected; the skew
    named is the laptop's 8de2a3ac against the host's 67f02dfc. (c) CI ON THE FOLD's MERGE COMMIT: the tag block reads
    it itself and stops if it is not green. Then ONE tag and ONE deploy, v1.6.10 to v1.6.12, by the operator's blocks,
    clear of 17:25Z to 17:45Z and 19:20Z to 19:45Z (572 item 2) beside the standing windows. DEV 1: the Release Issue
    at the tag, as you say."
  - **Step 2, the fold (577 item 1 and 578 item 1, verbatim):** "1. DEV 1 — THE FOLD, #1171, IS READ WHOLE AT a152b22d
    AND IS MERGE-READY. (a) I ran the compile on main 6d511184 myself: the same tree, 5132fedc, and pending reads 0
    after it. The diff is BACKLOG.md, CHANGELOG.md and 65 deleted fragments, 32 and 33. (b) Every check of the head is
    a success; no review thread. (c) The release notes on the fold's commit, by my own run: exit 0, 499 lines, 32
    sections, no AMENDED line and no failing line. They agree with yours. (d) Its merge block is with the operator;
    the block writes the notes file for the tag." Then: "1. THE FOLD, by the agent's block, read by me: #1171 merged
    at a152b22d; main is 412003a7cb8d3e115ff11b316f0384978536f5b1, its tree 5132fedc, the fold's; pending fragments 0
    and 0. The notes file for the tag, written on that commit: exit 0, 499 lines, 32 sections, no AMENDED line, no
    failing line; its first line names the commit." #1171 merged 2026-11-27T17:07:32Z.
  - **The tag ruled (578 item 2, verbatim):** "2. THE TAG v1.6.12 IS RULED, on 412003a7, by the operator's block
    (docs/RELEASES.md; 577 item 2): the host's receipts hold 0 failing rows; the day's compare, 2026-11-26, is CLEAN;
    and the block reads CI on 412003a7 itself and cuts nothing until every check is a success. It carries the 32
    sections since v1.6.11, soccer-v23's record of REJECT among them."
  - **Step 3, the tag, read from git:** tag object `d86021de71bec0189b60efd82869f90f6fc67efd` on
    `412003a7cb8d3e115ff11b316f0384978536f5b1` (tree `5132fedc2dfe2ebc458f8350e15ff5f123aa467b`); tagger timestamp
    1795801267 -0500, which is 2026-11-27 12:41:07 -0500 (17:41:07Z), the tag's day 2026-11-27.
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.12`): 499 lines and 97,657 bytes (its final newline included); 33 lines begin with
      `#` (the header and all 32 `## ` section headings). Its first line reads "# Release notes ·
      412003a7cb8d3e115ff11b316f0384978536f5b1 (412003a7) · since v1.6.11".
    - It is byte-identical to `python3 scripts/release_notes.py --to 412003a7cb8d3e115ff11b316f0384978536f5b1` (499
      lines, exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line and no `FAIL`. Its one `✗` is quoted inside #1128's section ("starting with neither ✓ nor ✗"),
      not a failing line.
  - **Step 5, the deploy.** The first attempt (579 item 1, verbatim): "1. THE FIRST DEPLOY ATTEMPT, 18:02Z, by the
    operator's block: STOPPED, nothing deployed, as built. The host is on v1.6.10, clean, 22 timers, no reboot
    pending; the dry run named v1.6.12. The receipts of the last 12 hours hold ONE failing row: the bulletin run of
    17:31Z, exit 2." The exception (579 item 3, verbatim): "3. THE DEPLOY GOES AHEAD ON ONE NAMED EXCEPTION, MINE TO
    NAME. The rule that a failing row stops a deploy stands. This row is explained, it is the same on both versions,
    and the deploy neither mends nor worsens it. The second block deploys only if every failing row of the last 12
    hours is a bulletin run that left with 2, and the host's own receipts name the pattern order_text and no other.
    Any other failing row stops it as before." The second block (580 item 1, verbatim): "1. THE DEPLOY, the operator's
    second block, 18:25Z, read whole by me. (a) BEFORE: the host on v1.6.10 at 67f02dfc, up 1 day 13 hours, no reboot
    pending. The receipts of the last 12 hours: 689 lines, one failing row, the 17:31Z bulletin run that left with 2;
    no failing row of any other kind; the host's own receipts name the pattern order_text and no other for it. That is
    579's named exception and nothing more. (b) THE DRY RUN named v1.6.10 to v1.6.12 (412003a7) and left with 0. (c)
    THE DEPLOY left with 0: v1.6.10 to v1.6.12, 127 files; HEAD is 412003a7cb8d3e115ff11b316f0384978536f5b1, the tag's
    commit; its receipt row is in the log at 18:25Z. No migration, no requirements change. The line on shipped timers
    reads as it did before: 3 on MLB_LAPTOP_ONLY and 2 on TIMERS_BY_BLOCK, held off. (d) AFTER: timers.enabled 22
    names, 22 active, none missing, none stray; the tennis timer disabled and the college basketball one not
    installed, as held; both availability timers active; no failed unit; the checkout clean. (e) ON THE CHECKOUT: the
    registry's soccer-v23 entry reads closed, REJECT, 14:05:22Z; the MLB sync hold line stands, one line naming MLB;
    the second wave's script and the book-gap receipt are present for the next block." And (580 item 2, verbatim): "2.
    v1.6.12 IS PRODUCTION FROM 18:25Z. v22 is the live soccer model; the v23 shadow is dormant by its recorded REJECT.
    The first pages it writes are today's 19:25Z closings; I read them." install.sh was not run (579 item 5 Q2: "A
    comment-only difference in a unit file's /etc copy needs no reinstall"); step 5 above stands as written.
  - **What changed for the host, read from git (`v1.6.10..v1.6.12`, the deploy's span: 320 commits, 127 files):**
    - `src/db/schema.py`, every `migrate_*.py` (27 at each end), `requirements.txt` and both side requirements files
      are unchanged. No setting is added that the host's env file must carry (578 item 3).
    - One unit file differs, `deploy/hosting/systemd/sp-closing-watch.service`, in comment lines alone (#1117); the
      pack ships 27 timers and 12 services at v1.6.10, v1.6.11 and v1.6.12.
    - Under `deploy/hosting/`: `laptop_routine.py` new (#1096, then #1119, #1123, #1150 and #1157; the laptop's
      command); `closing.py` (#1117, #1131, #1136), `pull_backup.py` (#1154, #1159; it runs on the laptop),
      `sp_run.py` (#1119, #1123, #1150), `sp_receipts.py` (#1117), `sp_window_page.py` (#1104) and
      `compare_exports.py` (#1064) changed.
  - **Carries:** git's `v1.6.11..v1.6.12` holds 159 commits and 93 files. Of its 46 merge commits, 33 are "Merge pull
    request #N" on main's first parent: the 32 PRs the notes carry, one CHANGELOG section each, and the fold PR #1171.
    The other 13: twelve merge main into PR branches (three times into #1119's, twice into #1123's, once each into
    #1117's, #1145's, #1148's, #1150's, #1157's, #1161's and #1162's), and d0dc8425 merges
    laptop/soccer-v23-run-record (9e959a3c) into #1170's. The 32: #1115, #1116, #1117, #1119, #1123, #1124, #1126,
    #1128, #1129, #1131, #1134, #1136, #1137, #1139, #1143, #1144, #1145, #1148, #1150, #1151, #1153, #1154, #1156,
    #1157, #1159, #1160, #1161, #1162, #1165, #1167, #1168, #1170. Not in the tag: none.
  - **Release Issue:** #1173 (ritual step 4), opened 2026-11-27 at the tag on ARCHITECT 2026-11-27 12:10 ET, addendum
    578 item 4 ("DEV 1 — the Release Issue at the tag, its figures read again from git"), on the milestone v1.6.12.
    - It is "Release v1.6.12 (412003a7)", labelled release, track:H, class:lane, sport:all and size:S, in the form of
      v1.6.11's #1138.
    - It carries the notes in two comments (7224731828 and 7224732799). Read back from GitHub, each with the server's
      attribution footer after it, the two bodies joined are the tag message character for character (97,568
      characters).
    - The deploy's console is its comment 7225633042, and addendum 580 is placed whole there (7225628713).
    - On 580 item 3's ruling, quoted verbatim, "v1.6.12 is live on the host from 2026-11-27T18:25Z and carries every
      merge of v1.6.10 and v1.6.11 (ARCHITECT, addendum 580)", #1061 (v1.6.10) and #1138 (v1.6.11) are closed.

- **v1.6.13** (ARCHITECT 2026-11-28 09:29 ET, addendum 586 item 2), a patch tag: no migration, and none was due. The
  commit is the #1181 merge 019a1e2f, as v1.6.12's was the #1171 merge: the ledger compile 1fd62e08 (4 changelog
  fragments, 4 ledger entries) over 64a63510 (#1180's merge). Its tree c5c2cbcc is the tree of the architect's own
  compile on 64a63510 (585 item 2(a)). The order is 582 item 2, as 584 item 3(a) amends it: the fold was cut only once
  #1178, #1179 and #1180 were all on main, so the tag carries the three. The tag was cut by the operator's own hand from
  the architect's block and is on origin, as Code fetched it. Its tagger stamp is 2026-11-28 17:09:39Z (12:09:39 -0500).
  The host went from v1.6.12 to v1.6.13 in one deploy. **DEPLOYED 2026-11-28 17:10Z. PRODUCTION = v1.6.13** (588 item
  1).
  - **The tag ruled, and its conditions (586 item 2, verbatim):** "2. v1.6.13 IS RULED, ON 019a1e2f, BY THE OPERATOR's
    BLOCK, UNDER THESE CONDITIONS: (a) THE DAY's COMPARE, 2026-11-27: CLEAN (582 item 2(b)). (b) THE HOST's RECEIPTS:
    the tag block reads them itself, first and read-only, over the last 24 hours. Its gate opens only if every failing
    row is a bulletin run that left with 2 and the host's own receipts name the pattern order_text and no other. Any
    other failing row, or a host it cannot read, and no tag is cut. This is 582 item 2(c) done by the block, so the
    operator need not wait on my read between two pastes; I read the console after. (c) CI ON 019a1e2f: read by the same
    block, which stops while a job still runs. (d) THE DEPLOY, v1.6.12 to v1.6.13, is its own block and reads the
    receipts again, with 579's named exception. No migration, no requirement, nothing under deploy/, no unit and no
    timer. (e) DEV 1 — the Release Issue at the tag; then the records PR, as you say. NOTHING ELSE MERGES BEFORE THE
    TAG; #1183 waits for the next ordinary tag."
  - **Step 2, the fold (585 item 2 and 586 item 1, verbatim):** "2. DEV 1 — #1181 (the fold) IS MERGE-READY AT 1fd62e08,
    one commit on 64a63510. (a) I ran the ledger compile on main myself: the same tree, c5c2cbcc. The diff is
    BACKLOG.md, CHANGELOG.md, four fragments and four entries deleted; nothing pending after it. (b) The release notes
    on that commit, by my run: exit 0, 67 lines, 4 sections, no AMENDED line. (c) Since v1.6.12 the code that changes is
    the guard's pattern, the env reader's one clause, the copy helper with one line of the pitcher reader, and sixteen
    read-only scripts. Nothing under deploy/, no migration, no requirement. (d) Its merge block is with the operator,
    for the agent; it stops while CI is still running. NOTHING ELSE MERGES BEFORE THE TAG. The records PR waits, as you
    say." Then: "1. THE FOLD's CONSOLE IS READ WHOLE: #1181 merged at 1fd62e08, MERGEABLE/CLEAN, every check a success,
    no open thread. Main is 019a1e2f; its tree is c5c2cbcc, the fold's and my own compile's; nothing pending. The notes
    file was written for that commit: exit 0, 67 lines, 4 sections, no AMENDED line." #1181 merged 2026-11-28T14:10:21Z.
  - **Step 3, the tag (587 item 1, verbatim):** "1. THE TAG BLOCK's CONSOLE IS READ WHOLE. v1.6.13 is cut and pushed by
    the operator's block. (a) THE HOST's RECEIPTS, read first by the block at 17:09Z on v1.6.12 (412003a7): 1,374 lines
    in 24 hours, 3 failing, each a bulletin run that left with 2 (11-27 17:31Z, 11-28 12:30Z and 14:25Z), and the host's
    own receipts name the pattern order_text and no other. The gate opened. Those are the three pages that held a
    LADDER; nothing else failed since the deploy. (b) CI on 019a1e2f: smoke and smoke-py310 a success, fragments
    skipped. (c) THE TAG: object 57429b58, on 019a1e2fca4205f0bcb3bf50419dcae8fa989d0e, the #1181 merge; tagger stamp
    2026-11-28 12:09:39 -0500; message the notes file, 67 lines, 4 sections. I read the same object and commit from
    GitHub. (d) DEV 1 — the Release Issue now, its figures read from git. The records PR after the deploy's console is
    read, as you planned."
  - **The tag, read from git:** tag object `57429b5844e9130000de296f14cb133250a6fe27` on
    `019a1e2fca4205f0bcb3bf50419dcae8fa989d0e` (tree `c5c2cbcc7af97ca719fcdbfc42f1c846a013975f`); tagger timestamp
    1795885779 -0500, which is 2026-11-28 12:09:39 -0500 (17:09:39Z), the tag's day 2026-11-28.
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.13`): 67 lines and 7,856 bytes (its final newline included); 5 lines begin with `#`
      (the header and all 4 `## ` section headings). Its first line reads "# Release notes ·
      019a1e2fca4205f0bcb3bf50419dcae8fa989d0e (019a1e2f) · since v1.6.12".
    - It is byte-identical to `python3 scripts/release_notes.py --to 019a1e2fca4205f0bcb3bf50419dcae8fa989d0e` (67
      lines, exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line and no `✗`. Its one `FAIL` match is quoted inside #1175's section (CLAUDE.md's NHL line: "each
      FAILED at the same gate"), not a failing line.
  - **Step 5, the deploy (588 item 1, verbatim):** "1. THE DEPLOY BLOCK's CONSOLE IS READ WHOLE. The host runs v1.6.13
    from 17:10Z on 2026-11-28. (a) BEFORE: v1.6.12 at 412003a7; no reboot pending; 1,374 receipt lines in 24 hours, 3
    failing, the same three bulletin runs as 587 item 1(a), pattern order_text and no other. (b) THE DEPLOY: the dry run
    left with 0 naming v1.6.13; the deploy left with 0, v1.6.12 to v1.6.13, 55 files; HEAD is
    019a1e2fca4205f0bcb3bf50419dcae8fa989d0e, the tag's commit; its receipt row is written. No migration and no
    requirement were named. (c) AFTER: 22 timers expected and 22 active, none missing, none stray; the tennis timer
    disabled and the college basketball one not installed, as held; both availability timers active; the registry on the
    checkout reads soccer-v23 closed and REJECT; the MLB sync hold line is one line naming MLB; the checkout is clean;
    no failed unit. (d) WHAT IS LIVE: #1178's pattern, #1179's clause, #1180's helper and scripts." And (588 item 2,
    verbatim): "2. THE FIRST PROOF OF #1178 ON THE HOST is the next page that holds a LADDER: Sunday's PL slate (9282),
    then its closing at 13:30Z. I read both and say on this channel whether a bulletin was written. Today's 16:55Z
    closing held no LADDER and proves nothing either way."
  - **What changed for the host, read from git (`v1.6.12..v1.6.13`, the deploy's span: 24 commits, 55 files):**
    - `src/db/schema.py`, every `migrate_*.py` (27 at each end), every `requirements*.txt` and all of `deploy/` are
      unchanged (`git diff --name-status v1.6.12 v1.6.13 --` on them prints nothing). The pack ships 27 timers and 12
      services at v1.6.12 and v1.6.13. No setting is added that the host's env file must carry.
    - What is live (588 item 1(d)): #1178's pattern (`src/privacy_patterns.py`, the bulletins' guard: the one token X2
      exempt, the cents arm), #1179's clause (`src/walters/desk_policy.py` `_env_file`: a host.env it cannot decode reads as
      HOST_ENV_UNREADABLE, the role unknown and nothing after it read; a checkout .env it cannot decode reads as {},
      the role unset), and #1180's helper (`src/walters/db_copy.py`) with its 16 hand-run scripts.
  - **Carries:** git's `v1.6.12..v1.6.13` holds 24 commits and 55 files. Its 5 merge commits are all "Merge pull request
    #N" on main's first parent: the 4 PRs the notes carry, one CHANGELOG section each, and the fold PR #1181. The 4:
    #1175, #1178, #1179, #1180. Not in the tag: none.
  - **Release Issue:** #1184 (ritual step 4), opened 2026-11-28T17:15:31Z at the tag on ARCHITECT 2026-11-28 09:29 ET,
    addendum 586 item 2(e) ("DEV 1 — the Release Issue at the tag; then the records PR, as you say."), on the
    milestone v1.6.13. It matches 587 item 1(d) ("DEV 1 — the Release Issue now, its figures read from git."), which was
    posted at 17:10Z and read after it.
    - It is "Release v1.6.13 (019a1e2f)", labelled release, track:H, class:lane, sport:all and size:S, in the form of
      v1.6.12's #1173. It carries the notes inline (7,840 characters).
    - 587 and 588 are placed whole there (7242884688 and 7242884951); 588 item 1 is the deploy's console in the
      architect's words.

- **v1.6.14** (ARCHITECT 2026-12-01 09:39 ET, addendum 620 item 2), a patch tag: no migration, and none was due. The
  commit is the #1222 merge 07de3583, as v1.6.13's was the #1181 merge: the ledger compile 18baeeb4 (23 changelog
  fragments, 23 ledger entries) over f76f53ed (#1220's merge). Its tree 64512661 is the tree of the architect's own
  compile on f76f53ed (618 item 1(a)). The order is 616 item 1: the fold at the 08:00 ET read of 2026-12-01, and nothing
  else merged between the fold's merge and the tag (616 item 1(b); 621 item 3 ended it). The tag was cut by the
  operator's own hand from the architect's block and is on origin, as Code fetched it. Its tagger stamp is 2026-12-01
  14:56:52Z (09:56:52 -0500). The host went from v1.6.13 to v1.6.14 in one deploy. **DEPLOYED 2026-12-01 14:58Z.
  PRODUCTION = v1.6.14** (622 item 1(b)).
  - **The tag ruled, and its conditions (620 item 2, verbatim):** "2. THE TAG IS RULED: v1.6.14 on 07de3583, cut by the
    operator's block and by nothing else. (a) THE CONDITIONS I HOLD: the day's compare is CLEAN (617 item 3); the fold
    is the compile and is merged (item 1). THE CONDITIONS THE BLOCK READS ITSELF, and it cuts no tag unless each holds:
    every host receipt since the v1.6.13 deploy with no failing row; CI a success on 07de3583; the notes file made for
    that commit. (b) THE HOUR IS THE OPERATOR's. He is travelling today and runs the host's part from a network of his
    choosing, today or after; 445 item 5 stands. The host runs v1.6.13 until then and nothing is lost by the wait. (c)
    UNTIL THE TAG IS CUT NOTHING MERGES (616 item 1(b)), whatever the day: #1221 and #1223 wait, and so does anything
    that turns green meanwhile. If the wait runs past Wednesday I say so here and rule what may merge. (d) THE SAME
    SITTING, after the deploy: the disk's line, the prune's line printed and set (612 item 4), the book-gap receipt with
    its BOOKS line (#1186), and the backup pulled to the laptop (611 item 1(b)). (e) DEV 1: the Release Issue when the
    tag is on the remote, not before."
  - **Step 2, the fold (618 item 1, verbatim):** "1. THE FOLD, #1222 at 18baeeb4, one commit on f76f53ed: MERGE-READY.
    (a) I ran the compile myself in a scratch worktree at f76f53ed and wrote its tree: 64512661, the fold's own, to the
    last character. The diff is BACKLOG.md, CHANGELOG.md and 46 deleted files, 23 fragments and 23 entries; pending
    reads 0 and 0 after it. (b) The release notes on the fold's commit, by the repository's own script: exit 0, 256
    lines, 23 sections, no AMENDED line and no failing line. Every check on 18baeeb4 is a success and no review thread
    is open. (c) Its merge block is with the agent. NOTHING ELSE MERGES until the tag is cut (616 item 1(b)): #1221 and
    #1223 wait. (d) THE TAG's GATE, as the operator's block reads it: every host receipt since the v1.6.13 deploy, and
    any failing row closes it; CI on the fold's merge commit; the notes file made for that commit. The deploy block
    reads the receipts again and prints the disk's line first. (e) DEV 1: your slip is noted and closed: nothing was
    created, and the fold's tree is the compile's alone, as (a) shows."
    Then (620 item 1, verbatim): "1. #1222 MERGED at 18baeeb4 by the agent's block, 14:31:45Z as the API serves it. Main
    is 07de3583; its tree is 64512661, the compile's (618 item 1(a)). The block wrote the notes file on that commit: 256
    lines, 23 sections, no AMENDED line and no failing line, as my preview had them." #1222 merged 2026-12-01T14:31:45Z.
  - **Step 3, the tag (621 item 1, verbatim):** "1. v1.6.14 IS CUT AND ON THE REMOTE, by the operator's block: the tag
    object 90eb79d3, pointing at 07de3583, the tagger's time 2026-12-01 09:56:52 -0500. I read it back from the remote
    myself: the same object, the same commit, a message of 23 sections. (a) THE GATE AS THE BLOCK READ IT, on its third
    run: the host on v1.6.13 at 019a1e2f; 260 receipts since the v1.6.13 deploy and no failing row; CI on 07de3583 a
    success on both runs; the notes file made for that commit, 256 lines. (b) ITS TWO EARLIER RUNS CUT NOTHING, each
    rightly: at 14:39Z CI was still running; at 14:54Z the laptop could not reach GitHub, so the CI read came back empty
    and the block stopped. (c) THE HOST's DISK, the block's first line (612 item 6): 40 GB used of 77, 53%."
  - **The tag, read from git:** tag object `90eb79d368c4c9b2bca4387bb35bfb03297b5c53` on
    `07de3583e5cc7ee4848232eb2f31e748b5bb49aa` (tree `6451266182f627048504124c481607c6961fabc5`); tagger timestamp
    1796137012 -0500, which is 2026-12-01 09:56:52 -0500 (14:56:52Z), the tag's day 2026-12-01.
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.14`): 256 lines and 44,905 bytes (its final newline included); 24 lines begin with
      `#` (the header and all 23 `## ` section headings). Its first line reads "# Release notes ·
      07de3583e5cc7ee4848232eb2f31e748b5bb49aa (07de3583) · since v1.6.13".
    - It is byte-identical to `python3 scripts/release_notes.py --to 07de3583e5cc7ee4848232eb2f31e748b5bb49aa` (256
      lines, exit 0). `git for-each-ref --format='%(contents)'` prints one more newline, as on the earlier entries.
    - No AMENDED line. Its one `✗` is quoted inside #1166's section (the failure's documented words, 563 item 4, Q3),
      and its one line that matches `FAIL`, in the same section, holds the name `OWN_CHECK_FAILURES` and the notice's
      documented words `Closing <label>: FAILED: stale predictions`; neither is a failing line.
  - **Step 5, the deploy (622 item 1, verbatim):** "1. THE DEPLOY, by the operator's block, read from its console. (a)
    BEFORE: the disk 40 GB used of 77, 53% (612 item 6); the host on v1.6.13 at 019a1e2f, no reboot pending; 260
    receipts since the v1.6.13 deploy, no failing row. (b) THE DRY RUN named v1.6.13 to v1.6.14 at 07de3583 and left
    with 0. THE DEPLOY left with 0: 83 files; the checkout is v1.6.14 at 07de3583, the tag's commit; its receipt row
    reads 14:58Z, exit 0. No migration and no requirements line was printed, as 616 item 2 expected. (c) AFTER: the 22
    names of the enabled list are the 22 active timers, none missing and none stray; the tennis timer disabled and the
    NCAA men's timer not installed, as THE HELD LIST has them; both availability timers active; no failed unit; the
    checkout's status empty; the MLB sync hold's line still names MLB alone. (d) ON THE CHECKOUT: the fill matcher's
    ticker table (#1206) and the pitcher layer's key (#1209) are present, and the registry reads soccer-v23 closed,
    REJECT, as recorded."
    And (622 item 2, verbatim): "2. FROM 14:58Z THE HOST's PAGES ARE v1.6.14's: the bulletin's QB lines and BOOKS line,
    the Desk's words at the ladder edge, the NFL closing's certification word. Today's Premier League closing (19:25Z)
    is the first closing on it; I read it and its bulletin."
  - **The host read after the deploy, the prune and the pull (623 items 1, 2 and 4, verbatim):** "1. THE HOST READ, by
    the operator's block at 14:59Z, on v1.6.14 at 07de3583: the disk 40 GB used of 77, 53%; 35 receipts in the last two
    hours and no failing row, the deploy's among them; the checkout's status empty before and after; no sidecar beside
    the copy that was read." "2. THE PRUNE's SETTING IS ON (612 item 4 is done). (a) The host's env file held one line
    for the setting and it read off. The block replaced that one line by the bare line that turns it on: 35 lines before
    and after, two changed lines (the old one out, the new one in), none other; the file as it was is kept beside it
    under a dated name; owner and mode unchanged. (b) AS THE CODE READS IT: apply is ON. The 05:30Z timer deletes from
    tonight on, by the rule that stood: dailies older than 14 days outside the newest 14 files, event backups older than
    30 days. (c) A SLIP OF MINE IN THE BLOCK's WORDS: its line said no file would be named so soon after Monday's prune,
    and the plan named 2. The rule explains them: a day has passed, so the dailies of the oldest kept day have crossed
    14 days. I did not print their names; DEV 1, the first applied receipt tonight says which, and #1216's plan takes it
    as its first row." "4. THE BACKUP, pulled to the laptop by the job's own script (611 item 1(b)): today's 09:30Z
    copy, verified, exit 0; the laptop holds 30 copies."
  - **What changed for the host, read from git (`v1.6.13..v1.6.14`, the deploy's span: 102 commits, 83 files):**
    - `src/db/schema.py`, every `migrate_*.py` (27 at each end) and every `requirements*.txt` are unchanged. Under
      `deploy/` three files changed and nothing else: `deploy/hosting/bulletin.py` (#1183, #1209),
      `deploy/hosting/closing.py` (#1166, #1208, #1209) and `deploy/hosting/laptop_routine.py` (#1210, #1212). The pack
      ships 27 timers and 12 services at v1.6.13 and v1.6.14. The `SP_*` names read outside tests are the same 35 at
      both tags.
    - What is live (622 items 1(d) and 2): the fill matcher's ticker table (#1206), the pitcher layer's key (#1209: the
      MLB pitcher layer leaves the live price), the bulletin's QB lines (#1183), the Desk's words at the ladder edge
      (#1191) and the NFL closing's certification word (#1208). The BOOKS line 622 item 2 names is #1187's, in the
      read-only book-gap receipt (`scripts/closing_book_gap_receipt.py`), which the host's checkout carries; #1187
      changed nothing under `deploy/`, and the bulletin's own books lines are as they were at v1.6.13.
  - **Carries:** git's `v1.6.13..v1.6.14` holds 102 commits and 83 files. 24 of its 29 merge commits are "Merge pull
    request #N" on main's first parent: the 23 PRs the notes carry, one CHANGELOG section each, and the fold PR #1222.
    The 23: #1166, #1183, #1185, #1187, #1188, #1189, #1191, #1193, #1195, #1196, #1200, #1204, #1205, #1206, #1207,
    #1208, #1209, #1210, #1211, #1212, #1215, #1218, #1220. 618 item 2 counts 23 PRs and 28 merge commits of every kind
    to f76f53ed. Not in the tag: none.
  - **Release Issue:** #1225 (ritual step 4), opened 2026-12-01T15:04:37Z at the tag on ARCHITECT 2026-12-01 09:57 ET,
    addendum 621 item 4 ("DEV 1: the Release Issue for v1.6.14 now (616 item 1(f)), its deploy line left open until I
    record the deploy."), on the milestone v1.6.14. 622 item 4 names its deploy line: "DEV 1: the Release Issue's deploy
    line is item 1(b)."
    - It is "Release v1.6.14 (07de3583)", labelled release, track:H, class:lane, sport:all and size:S, in the form of
      v1.6.13's #1184. It carries the notes inline, and 618 item 1, 620 item 2, 621 item 1 and 622 item 1 quoted whole.

- **v1.6.15** (ARCHITECT 2026-12-20 11:59 ET, addendum 740 item 3), in form a migration tag: one new migrate file,
  `migrate_private_0001.py` (#1238), which created nothing on the host (741 item 2(d)). The release is the operator's
  decision of 2026-12-20 11:18 ET (740 item 1). The commit is the fold 8f071805 on 1322ea9d (#1308's merge): one
  commit made by the operator's own hand from the architect's block, with no PR, folding 68 changelog fragments and 70
  ledger entries into BACKLOG.md and CHANGELOG.md, 138 files deleted (740 item 2). Its tree d74ae0e6 is the tree of
  the architect's own compile at 1322ea9d (740 item 2(a)). Nothing merged between the fold and the tag (740 item
  3(c)). The tag was cut by the operator's own hand from the architect's block and is on origin, as Code fetched it.
  Its tagger stamp is 2026-12-20 17:04:59Z (12:04:59 -0500). The host went from v1.6.14 to v1.6.15 in one deploy.
  **DEPLOYED 2026-12-20 18:33Z. PRODUCTION = v1.6.15** (741 item 2(c)).
  - **The operator's decision (740 item 1, verbatim):** "1. THE OPERATOR's DECISION, at 11:18 ET today: the release is
    today. The host has run v1.6.14 since 2026-12-01 and main was 68 merges on, at 1322ea9d. No session was waited for
    and none is needed before the deploy."
  - **Step 2, the fold (740 item 2, verbatim):** "2. THE FOLD, 8f071805 on 1322ea9d, one commit, made by the
    operator's own hand in his lane from my block (RELEASES.md step 2 allows his lane or a PR; 616's order was
    v1.6.14's own): 68 changelog fragments and 70 ledger entries into BACKLOG.md and CHANGELOG.md, 138 files deleted,
    nothing else. Committed at 16:37:03Z as the API serves it, and pushed by the same block. (a) I ran the compile
    myself first, in a scratch worktree at 1322ea9d, and wrote its tree: d74ae0e6. The block pushed only because the
    laptop's fold had that tree to the last character, and GitHub serves the same tree on 8f071805. (b) The release
    notes on the fold, by the repository's own script: exit 0, 646 lines, 68 sections, no AMENDED line and no failing
    line, on the laptop as in my rehearsal."
  - **The tag ruled, and its conditions (740 item 3, verbatim):** "3. THE TAG IS RULED: v1.6.15 on
    8f071805c531b2e2f01875d675c1a75f0b12a22e, cut by the operator's block and by nothing else. In form a migration
    tag: one new migrate file, which migrates nothing today (item 5(b)). (a) STEP 1, AS I HOLD IT. CI on 8f071805,
    read by me before this post: smoke and smoke-py310 each a success, the later of them at 16:59:04Z; the fragments
    check skipped, as on a push. THE HOST's RECEIPTS since the v1.6.14 deploy, by the operator's read-only block at
    16:39Z: 16,168 lines from 2026-12-01T14:58:19Z, NO FAILING ROW; one boot in the window, on 12-10, exit 0; no chain
    running, no failed unit, the 23 enabled timers all active. THE DAY's COMPARE, Saturday 2026-12-19's complete
    folders, by the repository's own tool, run by me on the mirror and again by the operator's block from the fold's
    checkout: one paired file, fixtures_NHL, 30 rows on each side, no difference, VERDICT CLEAN, the code-version skew
    named. It certifies the shared ingestion path and nothing about the market, the Desk or any model (335 item 4(a)).
    (b) WHAT THE BLOCK READS ITSELF, and it cuts nothing unless each holds: main is the fold on both sides; CI green
    on it; the notes file is that commit's, 646 lines and 68 sections; the tag does not exist. (c) NOTHING MERGES
    until the tag is cut. After it the queue is as it was. (d) THE DEPLOY, the same sitting, by the operator's block,
    clear of today's NFL closes: from 13:12 to 15:15 ET or from 16:35 to 19:30 ET, never in the first ten minutes of
    an hour; the block reads the host's clock and refuses outside them. In order, each step only if the one before
    read as expected: the dry run, which must name v1.6.15, exactly migrate_private_0001.py and the requirements
    install, and nothing else; the deploy; the migration command as the deploy prints it; install.sh for the unit
    files, which enables nothing (304 item 2); the reads. The disk's line is first (612 item 6). The newest backup is
    pulled to the laptop after (611 item 1(b)) and I count the host's marks on it (703 item 3(c)). (e) DEV 1: the
    Release Issue when the tag is on the remote, not before, and the record in docs/RELEASES.md by your records PR."
  - **Step 3, the tag (741 item 1, verbatim):** "1. THE TAG: v1.6.15, cut and pushed by the operator's block. The tag
    object 5105ee3b points at 8f071805, its tagger stamp 17:04:59Z, its message the 68 sections of the notes: read
    back by me from the remote at 17:05Z, and DEV 1's Release Issue #1326 says the same from its own fetch."
  - **The tag, read from git:** tag object `5105ee3b90ddcca4a7ee192acfa7da0025d4a46b` on
    `8f071805c531b2e2f01875d675c1a75f0b12a22e` (tree `d74ae0e65dad2feeb4e1859c464a3a1a7754961e`); tagger timestamp
    1797786299 -0500, which is 2026-12-20 12:04:59 -0500 (17:04:59Z), the tag's day 2026-12-20.
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.15`): 646 lines and 94,180 bytes (its final newline included); 69 lines begin with
      `#` (the header and all 68 `## ` section headings). Its first line reads "# Release notes ·
      8f071805c531b2e2f01875d675c1a75f0b12a22e (8f071805) · since v1.6.14".
    - It is byte-identical to `python3 scripts/release_notes.py --to 8f071805c531b2e2f01875d675c1a75f0b12a22e` (646
      lines, exit 0, run in a checkout of the tag). `git for-each-ref --format='%(contents)'` prints one more newline,
      as on the earlier entries. 740 item 2(b) gives the same 646 lines and 68 sections.
    - No AMENDED line and no `✗`. Its one line that matches `FAIL` holds the code names `CLOSING_FAILED`,
      `CLOSING_FILE_FAILED` and `PUSH_FAILED`, quoted in a section; it is not a failing line.
  - **Step 5, the deploy (741 item 2, verbatim):** "2. THE DEPLOY, by the operator's block, read from its console.
    Each step ran only because the one before it read as expected. (a) BEFORE, at 18:33Z: the disk 42 GB used of 77,
    55% (612 item 6); the host on v1.6.14 at 07de3583, the checkout's status empty, no chain running, no reboot
    pending, the host's clock inside the window of 740 item 3(d). (b) THE DRY RUN named v1.6.14 to v1.6.15 at
    8f071805, exactly migrate_private_0001.py and the requirements install, no refusal, and left with 0. (c) THE
    DEPLOY left with 0. The install found every package the host held already satisfied and added the one pinned
    package. 141 files; the checkout is v1.6.15 at 8f071805, the tag's commit; its receipt row reads 18:33Z, exit 0.
    (d) THE MIGRATION COMMAND, the one the deploy printed, character for character, left with 0: the daily backup
    sports_2026-12-20_183313.db, integrity ok; no private store, none backed up; migrate_private_0001.py created
    nothing, as 740 item 3 expected. (e) install.sh left with 0: 40 unit files, nothing enabled. The masking line is
    in the installed chain, watch and web units; the midweek timer's file is installed and disabled; the tennis timer
    is disabled. THE HELD LIST stands. (f) AFTER: the 23 names of the enabled list are the 23 active timers, none
    missing and none stray; no failed unit; the checkout's status empty; 49 receipt rows in the last hour, none
    failing, the deploy's, the backup's and the migration's among them, each exit 0; a tick of the closing watch on
    the new checkout a success at 18:35:04Z. (g) ON THE CHECKOUT: the registry reads 28 entries, pl-availability-v1
    closed, REJECT, and leagues-elc-v1 confirming, PASS, as recorded; the thin-close switch off and the stale-price
    switch off, the quote-age rule on. (h) THE WEB PACKAGES (740 item 4): the pinned package is the one addition;
    every other version reads after as it read before. (i) THE MLB SYNC HOLD: its line named MLB alone at 16:39Z, on
    v1.6.14, by the operator's read; the deploy writes no setting. I read the line on v1.6.15 at Monday's sitting."
    And (741 item 3, verbatim): "3. FROM 18:33Z THE HOST's PAGES ARE v1.6.15's. The first closing on it is the NFL's
    at 20:30Z; I read it, and the capture's one refusing line behind it (740 item 5(b)). Monday's Premier League
    closing is the first on it for the Desk's own league; I read its page."
  - **The pull and the host's marks (742 items 1 and 2, verbatim):** "1. THE PULL (611 item 1(b)), by the operator's
    block, read from its console. The installed job's own program left with 0 after 9.5 minutes. The copy is
    sports_2026-12-20_183313.db, the backup the migration command took at the change of tag (741 item 2(d)):
    1,265,565,696 bytes, integrity ok. Its sha256 as the laptop computed it equals its sidecar's, and its first twelve
    characters are those of the host's own receipt row. No -wal, -shm or -journal file beside it. The laptop holds 39
    copies. The nightly job's last receipts before it are failures at its list step: the laptop was not on the tailnet
    at that hour. No fault of the program, and nothing is asked of DEV 4." "2. THE HOST's MARKS on that copy (703 item
    3(c)), opened read-only and immutable: 36 rows. (a) NCAA, mismatch: 32, all played, as before. (b) NCAAMB,
    reversed: 3, all played, one more than the copy of 12-18 held. (c) NCAAMB, mismatch: 1, still to play, match 60807
    as before. (d) Moved ids still to play: 1, where ten opens the retire rule again. Not reached. (e) No soccer and
    no baseball row carries a mark, so the guard that v1.6.15 brought (740 item 5(a)) withholds no page on the host
    today. 63,115 match rows on the copy."
    And (742 item 3, verbatim): "3. THE SITTING IS COMPLETE: the fold, the tag, the deploy, the migration, the unit
    files and the pull, each by the operator's hand from my block and each read from its console. What 740 item 6
    names is Monday's."
  - **The host's web packages (740 item 4, verbatim):** "4. THE HOST's WEB PACKAGES (669 item 4(c), owed before this
    tag): THEY DO NOT FOLLOW CI's WITH THIS TAG. (a) What the deploy does by itself: requirements.txt changed in the
    span by #1248's one pin, so the deploy runs its install, with no upgrade flag. It adds the pinned package, which
    the host does not hold, and leaves every package the host holds where it is, since each already meets its floor.
    (b) I order no upgrade of the web framework on the host. Nothing the host runs needs one: the admin page, on
    loopback, is all that the web layer serves there. (c) The gap stays named on #1249 as it stands: CI tests the web
    layer on a newer framework than production runs. Closing it means holding both to one set of versions, which is
    work of its own and is not ordered here. (d) The deploy restarts nothing, so the web service keeps the process it
    started. Its restart on the new tag, and its state after, is read by my block at Monday's host sitting. The
    versions before and after stay in the operator's console and my notes."
  - **What the span changes on the host, as the architect read it (740 item 5, verbatim):** "5. WHAT THE SPAN CHANGES
    ON THE HOST, as I read the diff from v1.6.14 to the fold: 141 files. (a) ON AT THE DEPLOY, with no switch; the
    larger ones. A game still to play whose sides the provider disputes is not priced: the export withholds it and the
    Desk passes it as venue unconfirmed (#1235, #1237; 636 item 2; 642 item 2). The host's copy of 12-18 held no
    soccer or baseball row so marked and still to play, so no page changes by it today. A new-id listing with the
    placeholder on both sides is refused (#1243). A LADDER on a DRAW pick is null and labelled (#1272; 651, ruling B).
    The NBA Cup's knockout games are read under the NBA (#1246), and KXNCAAMBGAME's table gains its 44 ruled lines
    (#1284). The grader's value-shadow cohort is named as the grader's (#1285) and a confirming league's fence says
    what it is (#1276). The registry carries three records the host lacked: leagues-elc-v1 confirming,
    pl-availability-v1 REJECT, and the NFL's 2026 spent (#1274, #1291, #1304). Of the retired arm, 719 item 4(a)
    already said what the pages then print: "the record of a retired rule and is no read". 719 item 4(d) to (f) stand
    whole until my addendum of Wednesday. (b) SHIPPED AND OFF, each until my own block or addendum. The thin-close
    rule, its switch off (#1261; 650 item 1(g)). The backup source's capture (#1255, #1258): from the deploy on, its
    hook runs after each NFL and Premier League closing and refuses before any request while its two names are unset:
    one receipt line each time, exit 0. The midweek grading chain and its timer, on the held list (#1263, #1265). The
    inferred layer's private stores (#1238): no folder is set, so the daily backup and the prune print one line each
    and the migration creates nothing; the service units, the backup's apart, gain the masking line (642 item 3 Q1).
    The college retirement command (#1217), run on the host by my block alone. (c) NOT IN THE SPAN: the work items of
    736. None of them is merged. (d) No model's constants, no gate, no threshold and no frozen shadow's constants move
    by this tag. The first Premier League closing on it is Monday's one game, and I read its page."
  - **What changed for the host, read from git (`v1.6.14..v1.6.15`, the deploy's span: 286 commits, 141 files):**
    - `src/db/schema.py` is unchanged. One migrate file is added, `migrate_private_0001.py` (#1238): 27 `migrate_*.py`
      files at the root at v1.6.14 and 28 at v1.6.15. `requirements.txt` adds one pin, `opentelemetry-api<1.46`, with
      its comment (#1248), and nothing else.
    - Under `deploy/`, 25 files: four new, `deploy/hosting/sp_private.py` (#1238), `deploy/hosting/odds_capture.py`
      (#1255), `deploy/hosting/odds_capture_read.py` (#1258) and `deploy/hosting/systemd/sp-pl-midweek-grade.timer`
      (#1265); 21 changed: `deploy/hosting/chains.py` (#1265), `closing.py` and `sp_receipts.py` (#1255),
      `etc/host.env.example` (#1238, #1255), `exports_mirror.py`, `pull_exports.py`, `sp_backup.py`, `sp_deploy.py`,
      `sp_migrate.py` and `sp_prune.py` (#1238), and 11 of the 12 `.service` files (#1238; `sp-backup.service` is the
      one unchanged). The pack ships 27 timers and 12 services at v1.6.14, and 28 timers (25 of them
      `Persistent=true`) and 12 services at v1.6.15.
    - The `SP_*` names read outside tests, by `git grep -ohE '\bSP_[A-Z0-9_]+' <tag> -- ':!tests' | sort -u`: 38 at
      v1.6.14 and 44 at v1.6.15. The six added are `SP_INFERRED_DAILY_CALLS`, `SP_INFERRED_DAILY_TOKENS`,
      `SP_ODDS_CAPTURE_FILE`, `SP_ODDS_CAPTURE_TABLES`, `SP_PRIVATE_DIR` and `SP_PRIVATE_LOCKS_HELD`; none is removed.
      This method differs from the one behind v1.6.14's "35", so the two counts are not compared.
  - **Carries:** git's `v1.6.14..v1.6.15` holds 286 commits and 141 files (32,011 insertions, 463 deletions). 68 of
    its 83 merge commits are "Merge pull request #N" on main's first parent: the 68 PRs the notes carry, one CHANGELOG
    section each, each merge sha equal to the PR's merge commit as the API serves it. The one other first-parent
    commit is the fold 8f071805. The 68: #1112, #1198, #1213, #1217, #1221, #1223, #1224, #1226, #1227, #1228, #1229,
    #1232, #1233, #1234, #1235, #1236, #1237, #1238, #1239, #1241, #1243, #1245, #1246, #1247, #1248, #1254, #1255,
    #1256, #1257, #1258, #1259, #1261, #1262, #1263, #1265, #1267, #1269, #1270, #1271, #1272, #1273, #1274, #1275,
    #1276, #1277, #1278, #1279, #1280, #1281, #1282, #1283, #1284, #1285, #1286, #1288, #1289, #1291, #1292, #1293,
    #1295, #1297, #1299, #1301, #1302, #1304, #1306, #1307 and #1308. Not in the tag: none.
  - **Release Issue:** #1326 (ritual step 4), opened 2026-12-20T17:54:53Z at the tag on ARCHITECT 2026-12-20 11:59 ET,
    addendum 740 item 3(e) ("DEV 1: the Release Issue when the tag is on the remote, not before, and the record in
    docs/RELEASES.md by your records PR."), on the milestone v1.6.15.
    - It is "Release v1.6.15 (8f071805)", labelled release, track:H, class:lane, sport:all and size:S, in the form of
      v1.6.14's #1225. It quotes 740 items 2 to 6 whole. The notes do not fit in its body, so two comments hold them
      as the script printed them (7891629606 and 7891629974).
    - 741 item 5(a) names its deploy section: "The Release Issue's deploy section is item 2, whole." The body was
      updated at 19:03:09Z to quote it, and at 19:04:19Z to point its pull line to 742 item 1. 741 and 742 are placed
      whole there (7892672173 and 7892694298).

- **v1.6.16** (ARCHITECT 2026-12-27 09:04 ET, addendum 814 item 3), in form a migration tag: one new migrate file,
  `migrate_availability_source_words.py` (#1357), the feed's step (814 item 5(b)). The commit is the fold e72c1edd on
  5fb0152b (#1378's merge): one commit made by the operator's own hand from the architect's block, with no PR, folding
  31 changelog fragments and 31 ledger entries into BACKLOG.md and CHANGELOG.md, 62 files deleted (814 item 2). Its tree
  fea53b9c is the tree of the architect's rehearsal on 5fb0152b (813 item 4; 814 item 2). Nothing merged between the
  fold and the tag (814 item 3(c)). The tag was cut by the operator's block and is on origin, as Code fetched it. Its
  tagger stamp is 2026-12-27 14:07:16Z (09:07:16 -0500). The host went from v1.6.15 to v1.6.16 in one deploy.
  **DEPLOYED 2026-12-27 19:12Z. PRODUCTION = v1.6.16** (817 item 1).
  - **Step 2, the fold (814 item 2, verbatim):** "2. THE FOLD, e72c1edd on 5fb0152b, one commit by the operator's own
    hand from my block: 31 changelog fragments and 31 ledger entries into BACKLOG.md and CHANGELOG.md, 62 files deleted,
    nothing else, committed at 12:57:45Z as the API serves it. Its tree is fea53b9c, the tree of my rehearsal on
    5fb0152b (813 item 4), and the block pushed only on that equality. The release notes on it, by the repository's own
    script: exit 0, 241 lines, 31 sections, no AMENDED line and no failing line."
  - **The tag ruled, and its conditions (814 item 3, verbatim):** "3. THE TAG IS RULED: v1.6.16 on
    e72c1edd0d5a7265e763ef7d57387d2f5bd0216b, cut by the operator's block and by nothing else. In form a migration tag:
    one new migrate file, the feed's step (item 5(b)). (a) STEP 1, AS I HOLD IT. CI on e72c1edd, read by me: smoke and
    smoke-py310 each a success, the later of them at 13:20:14Z; the fragments check skipped, as on a push. THE HOST's
    RECEIPTS since the v1.6.15 deploy, by the operator's read-only block at 13:36Z: 3,809 lines from
    2026-12-20T18:33:13Z, NO FAILING ROW; one boot in the window, on 12-25, exit 0; no chain running, no failed unit,
    the 23 enabled timers all active and the two held ones disabled. THE DAY's COMPARE, Saturday 2026-12-26, by the
    repository's own tool from the fold's checkout: one paired file, fixtures_NHL, 14 rows on each side in the window,
    no difference, VERDICT CLEAN, the code-version skew named. It certifies what 740 item 3(a) said of it and no more.
    (b) WHAT THE BLOCK READS ITSELF, and it cuts nothing unless each holds: main is the fold on both sides; CI green on
    it; the notes file is that commit's, 241 lines and 31 sections; the tag does not exist. (c) NOTHING MERGES until the
    tag is cut (802 item 4; 813 item 3). After it #1386 merges by my block once I have read it, and the queue is as it
    was. (d) THE DEPLOY, the same sitting, by the operator's block, after the Premier League round's last closing page
    (802 item 1): from 13:35 to 15:15 ET or from 16:35 to 19:30 ET, never in the first ten minutes of an hour; the block
    reads the host's clock and refuses outside them. In order, each step only if the one before read as expected: the
    dry run, which must name v1.6.16, exactly migrate_availability_source_words.py and no requirements install; the
    deploy; the host's count of soccer team rows against the count of item 6, and the step does not run where they
    differ; the step, by the command the deploy prints (807 item 4(a)); the record's state after it; the reads. NO
    install.sh: no unit file, timer or install script changed in the span. The rest is v1.6.15's (740 item 3(d)): the
    disk's line first, the newest backup pulled after, the host's marks counted on it. (e) DEV 1: the Release Issue when
    the tag is on the remote, not before, and the record in docs/RELEASES.md (802 item 5)."
  - **Step 3, the tag (815 item 1, verbatim):** "1. THE TAG IS CUT, by the operator's block: v1.6.16 on e72c1edd, the
    tag object 76ca0d8a, tagged at 14:07:16Z as the API serves it. The block cut it only after it had read what 814 item
    3(b) lists, and its console is with me: main the fold on both sides, smoke and smoke-py310 a success, the notes 241
    lines and 31 sections naming the commit, no such tag here or on the remote. The tag's message is the notes file but
    for the one blank line a tag message ends with. DEV 1: the Release Issue now (814 item 3(e))."
  - **The tag, read from git:** tag object `76ca0d8a262f6bf86f17d43626ad2a3caa54f30b` on
    `e72c1edd0d5a7265e763ef7d57387d2f5bd0216b` (tree `fea53b9c68a6506ed06e8d485f95262ce437f789`); tagger timestamp
    1798380436 -0500, which is 2026-12-27 09:07:16 -0500 (14:07:16Z), the tag's day 2026-12-27. The commit has one
    parent, `5fb0152b501825a81c6f6d176f05645e20f5e283` (#1378's merge), and its commit stamp is 2026-12-27 07:57:45
    -0500 (12:57:45Z), the minute 814 item 2 gives. It changes 64 files: BACKLOG.md and CHANGELOG.md, and the 62
    deleted, 31 under `changelog.d/` and 31 under `docs/ledger/entries/`.
  - **The tag message:**
    - Stored (`git cat-file -p v1.6.16`): 241 lines and 54,930 bytes (its final newline included; 54,859 characters); 32
      lines begin with `#` (the header and all 31 `## ` section headings). Its first line reads "# Release notes ·
      e72c1edd0d5a7265e763ef7d57387d2f5bd0216b (e72c1edd) · since v1.6.15".
    - It is byte-identical to `python3 scripts/release_notes.py --to e72c1edd0d5a7265e763ef7d57387d2f5bd0216b` (241
      lines, exit 0, run in a checkout of the tag; `cmp` silent). `git for-each-ref --format='%(contents)'` prints one
      more newline (242 lines), as on the earlier entries. 814 item 2 and 815 item 1 give the same 241 lines and 31
      sections. The 31 sections name exactly the 31 PRs under Carries below.
    - No AMENDED line and no `✗`, and no line matches `FAIL`.
  - **Step 5, the deploy (817 item 1, verbatim):** "1. DEPLOYED, by the operator's block; its console is with me whole.
    At 19:12Z the host was on v1.6.15 at 8f071805, its checkout clean, no chain running, no reboot pending. The dry run
    named v1.6.16 at e72c1edd and exactly the one migration, and spoke of no requirements install. The deploy left with
    0: v1.6.15 to v1.6.16, 122 files, nothing installed. The checkout is the tag at e72c1edd and git status is empty.
    The receipts hold the deploy's row at 19:12Z, exit 0. v1.6.16 IS PRODUCTION FROM 2026-12-27 19:12Z, 14:12 ET." And
    (817 item 2, verbatim): "2. THE THIN-CLOSE RULE IS READ FROM 19:12Z ON 2026-12-27 (814 item 5(a); 765 item 1(f)).
    Every page the host exported today before that minute is v1.6.15's, as the private mirror's pages say of themselves,
    the round's last Premier League closing page among them, exported at 18:25Z. The new checkout reads thin-close on,
    MLB market-only on, the stale-price switch off." And (817 item 3, verbatim): "3. THE FEED's STEP RAN ON THE HOST
    (807 item 4(a)), in the same sitting, each gate met. (a) The host's soccer team rows were 1,755 with the newest id
    2661, equal to the copy's (814 item 6(d)). (b) By the command the deploy printed, character for character: the daily
    backup first, sports_2026-12-27_191212.db, integrity ok; then the step. The insert guard was replaced in one
    transaction and the other seven triggers were left untouched. Exit 0, no rollback, no refusal, no traceback. (c) THE
    RECORD AFTER, read-only: the guard names four words, the feed's last. The other seven triggers' text has the hash it
    had on both copies and on the laptop. 2,869 observations and 1,524,720 assertions: three observations and six
    assertions more than this morning's copy held, the three by the NHL source. (d) From now a soccer injuries sync on
    the host is recorded. I read its first line at Monday's sitting. The payloads' keep is ruled by Mon 2027-01-04 (807
    item 4(d)). (e) THE LAPTOP's STEP is the operator's own block today: a fresh backup, the laptop's own dry run on a
    scratch copy of it, then the step (808 item 1(b))." And (817 item 4, verbatim): "4. AFTER THE DEPLOY, as the block
    read: 31 receipt lines in the hour and none failing, the deploy's, the backup's and the migrations' rows each exit
    0; the 23 enabled timers active, none missing, none stray; no failed unit; the closing watch's first tick on the new
    checkout left with 0 at 19:14:04Z; the registry reads 29 entries and chains.py lists the wave's six codes. No
    install.sh ran, no setting was written, no timer was touched and the web service was not restarted (814 item 4). The
    first closing pages on the tag are tonight's NFL ones, market-only; I read them from the mirror."
  - **The pull, the host's marks and the laptop's step (818 items 1 and 2, verbatim):** "1. THE PULL after the deploy,
    by the operator's block: the backup the migration command took at the change of tag, sports_2026-12-27_191212.db, is
    on the laptop since 19:26Z, its sha256 the host's own and its integrity ok. THE HOST's MARKS on it (703 item 3(c)):
    51 rows carry the provider's orientation mark, where the copy of 12-23 held 38. Played, 50: NCAA mismatch 32, as
    before; NCAAMB reversed 16, where it was 5; NCAAMB mismatch 2, new. Still to play, 1: the same NCAAMB row as before,
    a mismatch, so the retire rule's ten is not near. None outside the two college competitions. The rise is in played
    college basketball rows; the host's weekly pass was to carry its two basketball lines for the first time this
    morning (725 item 3), and I read its receipt at Monday's sitting." "2. THE LAPTOP's STEP IS DONE (817 item 3(e)), by
    the operator's block at 19:27Z, on main 8890cf79; its console is with me whole. (a) A fresh backup first,
    318,701,568 bytes, integrity ok, kept among the laptop's backups. (b) The step twice on a scratch copy of that
    backup, every line of the verdict yes. The app was shown to point at the scratch copy for that, and then, with no
    setting, at the laptop's own file for the step. (c) THE STEP, once, on the laptop's file: exit 0, the one trigger
    replaced, the other seven the same by hash, which is the host's hash; no row moved, the laptop's record holding
    none; integrity ok. (d) So the guard names four words on both machines and the feed's migration has run wherever it
    has to. 808 item 1(a) stands until the fix of #1379 is on a tag." And (818 item 5, verbatim): "5. THE RELEASE's
    SITTING IS COMPLETE: the fold, the tag, the deploy, the step on both machines, the pull. Monday's sitting is as 814
    item 7 lists it."
  - **The host's web packages (814 item 4, verbatim):** "4. THE HOST's WEB PACKAGES (740 item 4): requirements.txt did
    not change in the span, so the deploy installs nothing, and the gap stays named on #1249 as 740 item 4(c) left it.
    The deploy restarts nothing. The host's web service has been up since 2026-12-25, the day the host booted, so it
    serves v1.6.15's code; its restart on the new tag is Monday's sitting, and until then the admin page's new refusal
    (#1300) is not live there."
  - **What the span changes on the host, as the architect read it (814 item 5, verbatim):** "5. WHAT THE SPAN CHANGES ON
    THE HOST, as I read the diff from v1.6.15 to the fold: 122 files, by 31 merged PRs and the fold, each PR read by me
    before its merge. (a) THE THIN-CLOSE RULE IS READ FROM THE DEPLOY (765 item 1(f); the operator's yes, 766; #1358).
    From the deploy's minute a staked soccer call that stands on fewer than four complete bookmakers at the close is a
    PASS, typed thin_close. The first pages under it are those the host exports after the deploy; today's three Premier
    League closing pages are v1.6.15's. No published call, ledger line or results row is rewritten (765 item 1(f)). The
    stale-price switch stays off. The addendum that records the deploy gives its minute. (b) THE FEED RIDES (807 item 4;
    #1357). From the deploy a soccer injuries sync notes its read for the availability record. The step adds the feed's
    word to the record's insert guard and moves no row (807 item 1(b)). Until it has run, a sync prints its one line
    that its reads are not recorded, which is no finding (807 item 1(c)). The payloads are kept until I rule the keep,
    by Mon 2027-01-04 (807 item 4(d)). THE LAPTOP's step is its own OPERATOR ONLY block after the deploy, opening with
    the laptop's own dry run on a scratch copy of a fresh backup (808 item 1(b)). (c) THE SECOND WAVE RIDES (807 item 3
    left it to this addendum; #1305, with #1376 on main as 802 item 2 required). EL1, SCO, NED, CZE, AUT and SUI,
    market-only capture and nothing else: one sync-matches line each at the end of the daily international chain's
    syncs, one capture-only Kalshi step each in the window's table, no shadow export, no venue call and no Desk call. A
    line move on them is logged and not paged. (d) ALSO ON AT THE DEPLOY: every MLB call a PASS at 0u, typed, and the
    registry entry mlb-v2 (#1332, #1333); the retired Premier League candidate priced and scored no more (#1354); the
    promoted set names its three clubs (#1348); the twin guard in dedupe-matches (#1303), with which an apply on the
    college competition stays by my block alone (781 item 4(a)); the window page's body, urgent changes first and a
    count of what it does not show (#1376); the injury factor receipt prices no game at or after the pot's cut (#1353).
    The registry holds 29 entries, leagues-pd-v1 confirming and leagues-sa-v1 closed among them (#1337). (e) HELD AS
    BEFORE: sp-tennis-daily.timer and sp-pl-midweek-grade.timer. (f) NOT IN THE SPAN, and each fence stands as written:
    #1355, so nobody runs sync-odds-football by hand on the laptop (763 item 2 point 7); #1363, which waits for my word
    after this tag (807 item 4(c)); #1325 and #1330; the fix of #1379, so 808 item 1(a) stands on both machines. (g) No
    model's constants, no gate, no threshold and no frozen shadow's constants move by this tag."
  - **What changed for the host, read from git (`v1.6.15..v1.6.16`, the deploy's span: 117 commits, 122 files):**
    - One migrate file is added, `migrate_availability_source_words.py` (#1357): 28 `migrate_*.py` files at the root at
      v1.6.15 and 29 at v1.6.16. `src/db/schema.py` and `migrate_availability_record.py` change in the same PR (#1357):
      the record's source words gain the feed's. `requirements.txt` is unchanged (`git diff v1.6.15 v1.6.16 --
      requirements.txt` prints nothing), so the deploy installs nothing (814 item 4).
    - Under `deploy/`, 6 files, all changed and none new: `deploy/hosting/bulletin.py` (#1332), `chains.py` and
      `sp_run.py` (#1305), `coverage_map.py` (#1333, #1305), `sp_notify.py` (#1376) and `sp_window_page.py` (#1376,
      #1305, #1364). No file under `deploy/hosting/systemd/` and no install script changes in the span (814 item 3(d)).
      The pack ships 28 timers (25 of them `Persistent=true`) and 12 services at both tags.
    - The `SP_*` names read outside tests, by `git grep -ohE '\bSP_[A-Z0-9_]+' <tag> -- ':!tests' | sort -u`: 44 at
      v1.6.15 and 44 at v1.6.16, the same 44 names; none is added and none removed.
  - **Carries:** git's `v1.6.15..v1.6.16` holds 117 commits and 122 files (16,820 insertions, 1,154 deletions). 31 of
    its 44 merge commits are "Merge pull request #N" on main's first parent: the 31 PRs the notes carry, one CHANGELOG
    section each, each merge sha equal to the PR's merge commit as the API serves it. The one other first-parent commit
    is the fold e72c1edd. The other 13 merge commits are merges inside PR branches. The 31: #1290, #1300, #1303, #1305,
    #1324, #1329, #1332, #1333, #1334, #1336, #1337, #1339, #1345, #1346, #1348, #1351, #1352, #1353, #1354, #1357,
    #1358, #1361, #1364, #1366, #1369, #1370, #1372, #1373, #1376, #1378 and #1384. Not in the tag: none.
  - **Release Issue:** #1388 (ritual step 4), opened 2026-12-27T14:39:44Z at the tag on ARCHITECT 2026-12-27 09:04 ET,
    addendum 814 item 3(e) ("DEV 1: the Release Issue when the tag is on the remote, not before, and the record in
    docs/RELEASES.md (802 item 5)"), and ARCHITECT 2026-12-27 09:10 ET, addendum 815 item 1 ("DEV 1: the Release Issue
    now (814 item 3(e))."), on the milestone v1.6.16.
    - It is "Release v1.6.16 (e72c1edd)", labelled release, track:H, class:lane, sport:all and size:S, in the form of
      v1.6.15's #1326. It quotes 814 items 2, 3, 4, 5 and 7 and 815 item 1 whole. The notes do not fit in its body, so
      one comment holds them as the script printed them (8122847031). ARCHITECT 2026-12-27 11:14 ET, addendum 816 item 3
      (verbatim in part): "DEV 1, 14:40Z — seen: 814's three placements and the Release Issue #1388 on its milestone."
    - 817 item 5(b) (verbatim in part): "DEV 1: the Release Issue's body and the docs/RELEASES.md record now say
      deployed at 19:12Z (802 item 5)". The body was updated at 19:34:28Z to say so and to quote 817 item 1 whole. 814
      is placed whole on #1249, #1052 and #1108 (8122734929, 8122735354 and 8122735696); 817 on #1052 (8128694833); 818
      on #1052, #1108 and #1186 (8128695299, 8128695809 and 8128696177).

## Hotfix path
A hotfix gets a patch tag (`vX.Y.Z+1`) through the same ritual. There is no
direct-to-host path and no exceptions.

To cut the tag from a commit that is not on `main`'s tip, the fix still
lands on `main` first, via PR, and Anthony merges it. The tag then goes on
that merged commit.

## First pin: cutting v1.0.0
v1.0.0 is cut from current `main` once the host is pinned to it.

1. Merge the release-model PR.
2. Run the host's last `main`-style update, so the new `sp_deploy.py` is on
   disk:
   ```
   sudo -u sp git -C <checkout> fetch origin main
   sudo -u sp git -C <checkout> merge --ff-only origin/main
   ```
3. Run step 1 of the ritual, the compare.
4. The architect rules v1.0.0 and Anthony pushes the tag.
5. Run `sp_deploy.py`. The receipt reads `BETA main@<sha> -> v1.0.0`.
6. Check that every later receipt line carries `"release": "v1.0.0"`.
