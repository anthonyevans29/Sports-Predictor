# Exports mirror (F2.5)

**Ruled** (ARCHITECT 2026-10-03, verbatim): "EXPORTS MIRROR lane (F2.5): (1) a private repo
Sports-Predictor-exports; the HOST pushes exports/ after every chain step (push-only deploy key,
generated on the host; Anthony adds the public half in the repo's deploy keys). Layout: host/
<date>/<file>, plus host/latest/<kind>.json (newest per kind, rewritten each push). Retention 14
days of dated folders; weekly history squash so the repo stays small. Files stay on the host
too. (2) The LAPTOP pushes the same way to laptop/ (writer of record) at the end of the morning
chain — then compare_exports runs as a GitHub Action on push and posts the DIVERGENT/clean
verdict as a commit status; pull_exports over Tailscale becomes optional. (3) Cockpit: a "Load
latest from host" control that fetches host/latest/* via the GitHub API with a fine-grained
read-only token the operator pastes once (stored in the browser, never in a file). Desk files
only (F1c). Receipt: tonight's 16:00 nhl-daily run visible in the repo within a minute."

## Pieces (all in this repo)

| Piece | Where | What |
|---|---|---|
| Mirror script | `deploy/hosting/exports_mirror.py` | `push --role host\|laptop` · `squash` · `keygen` |
| Host hook | `deploy/hosting/sp_run.py` `mirror_after_step`, `mirror_publish` | a snapshot after EVERY chain step under its lock, the push once the lock is released (736 item 3; below); non-fatal, ≤ 90 s, receipted (`kind: mirror`); off until `SP_EXPORTS_MIRROR_REMOTE` is set |
| Weekly squash | `sp-exports-squash.timer` (Sun 06:10 UTC) | one orphan commit, force-pushed; a no-op until configured |
| Verdict Action | `deploy/exports-mirror/compare.yml` | shipped into the mirror by every push as `.github/workflows/compare.yml`, with `tools/compare_exports.py` |
| Cockpit control | `tools/cockpit.html` "Load latest from host" and a date box | PRIMARY since Cockpit v2 (2026-11-09, ARCHITECT addendum 307 item 2): the operator's own claude.ai GitHub connector, read-only, `get_file_contents` on the mirror → `host/latest/` (or `host/<date>` and `laptop/<date>`, one file per kind, the newest stamp) → dispatched by kind to the normal load path (F1c refuses files without desk blocks; `*_results*` to the ledger's grading intake; `window_24h` to Next 24h). FALLBACK: the F2.5 token box (GitHub contents API), folded |

Layout in the mirror: `host/<YYYY-MM-DD>/<file>` and `laptop/<YYYY-MM-DD>/<file>`, with the date
taken from the file's UTC mtime. Only top-level `exports/*.json|*.md` are mirrored; subfolders
(raw provider caches) are not, except the one kept subtree, `exports/bulletins/` (below). `host/latest/<kind>.json` and `laptop/latest/<kind>.json` hold the
newest file per kind (the name with its date/time stamp removed) and are rewritten each push.
Dated folders older than 14 days are deleted (their tracked contents, by `git rm`; addendum 277 item 1, below).
`exports/` itself is never modified.

The kept subtree (ARCHITECT 2026-11-04, addendum 250 item 4, the bulletins lane, #826, verbatim): "exports_mirror.py
gains ONE kept subtree: `exports/bulletins/**` is copied verbatim to `<role>/bulletins/**` (suffixes .md and .png there;
the top-level rule is unchanged), NEVER pruned by RETENTION_DAYS (the dated-folder rule applies to `<role>/<date>/` only;
the weekly squash keeps files, as it does today), and NO JSON is ever written under it, so the compare's `*.json` Action
glob never sees a bulletin and the compare is untouched (no new kind, no new mask, kind_of unchanged)." As built
(`exports_mirror.bulletin_plan`): every regular `.md` and `.png` file under `exports/bulletins/` goes to
`<role>/bulletins/<the same relative path>` (`<FAMILY>/<date>/` and `<FAMILY>/weeks/` kept as they are), byte for byte,
whatever its mtime (no retention window), and is copied again when its bytes change. It is never pruned: the prune reads
only `<role>/<YYYY-MM-DD>/` folders, so neither `<role>/bulletins/` nor a dated folder nested in it is ever deleted. A
bulletin removed from `exports/` stays in the mirror, as a dated copy whose source is gone stays until its folder expires
(the push copies; it never deletes a copy for a missing source). Never copied, and receipted (the push's result carries
`skipped`, path and reason, and its console line `bulletins: N skipped (<reason> <count> · …)`, the line the chain hooks'
mirror receipts keep): any other suffix (a `.json` above all, so no JSON is ever written under the subtree; an upper-case
`.PNG` too), a symlink anywhere (file or folder, the subtree's own root included: never followed, in or out of the
subtree), anything that is not a regular file, a `.git` path component (git cannot carry it), a folder that cannot be
read, a file the push cannot read when it copies it (no read permission, or gone since the plan: `unreadable: <error>`),
a file swapped since the plan for a symlink (the file or a folder above it) or for a FIFO or anything else that is not
a regular file (#851 R2-2, addendum 381 item 3(v): the push reads each bulletin with every folder from `exports/` down
opened by dir fd and `O_NOFOLLOW`, the file with `O_NOFOLLOW|O_NONBLOCK`, and `fstat` requiring a regular file:
`symlink: not followed` or `not a regular file`, never read through a link, never blocked on a FIFO),
and a path git itself refuses (`git refused the path`; git decides, by `add --force --ignore-errors` over the bulletins the push
carries, not a list kept in the mirror: under core.protectNTFS, git's default, `.git`'s other spellings `GIT~1`, `.git.`, `.git `).
The destination is never followed either (Codex on #847): the mirror's own tree may already track a symlink, so before a
bulletin is read back or written, every component from `<role>/` down to the file is `lstat`'ed, and a bulletin is
skipped, receipted, when the path there holds a symlink (the role folder, `bulletins/`, a family or date folder, or the
file itself, a relative escape or an absolute link: `destination path has a symlink`), a component above the file that
is not a folder (`destination path has a non-folder`), or a file that is not a regular file (`destination not a regular
file`); what the mirror tracks there is left as it is (never unlinked, never written through), missing folders are made
only below real ones, and git's own check never walks a `<role>/` or `<role>/bulletins/` that is not a real folder. A
component the index holds as a submodule (a gitlink: git checks one out as an empty real folder, so an lstat never sees
it) is refused the same way (`destination path has a submodule`), matched by its text and by its checkout folder's
`(st_dev, st_ino)` (#851 R2-3: on a case-insensitive clone, the macOS laptop's, `bulletins/nfl` IS a gitlink
`bulletins/NFL`'s folder; a gitlink with no folder is matched by its text), git's own check never takes a `<role>/` or
`<role>/bulletins/` submodule as its pathspec (git's add exits 128 there), and it removes only the folders a refused
file's unlink emptied.
One bad bulletin is local to that file: a copy git refused is removed from the working clone (it is the push's own
planned copy), so it never jams a later push, and the top-level files and the other bulletins still go. No `exports/bulletins/`:
nothing happens. The compare is untouched: the Action picks the newest
`YYYY-MM-DD` folder both writers hold (`bulletins/` never matches), and the `*.json` glob finds nothing under
`<role>/bulletins/`. The renderer's own writer refusing a `.json` under the subtree comes with the renderer (step 1's
second PR). What fills the subtree (ARCHITECT 2026-11-10, addendum 321 item 2, step 1c): the closing run and the slate
stage render their kept file's pairs into `exports/bulletins/` just before their own push (`closing.bulletin_hook`), so
that push carries them to `<role>/bulletins/` (the laptop's MLB closing: `laptop/bulletins/`); a render that fails or is
refused is receipted and notified, and the push proceeds without the pair.

What a push publishes (ARCHITECT 2026-11-06, addendum 277 item 1, R2-1 on #847, verbatim): "the mirror publishes ONLY
the paths its plan copied. The whole-tree `add -A` is main's mechanism, and it means any stray file in the clone — a
leftover of a killed run, a file another writer dropped there — goes to the mirror unplanned; the mirror is private, and
the Desk's privacy rules still say nothing leaves a machine that was not planned to. The fix is the add limited to
planned paths (never `git clean -fd`: the mirror deletes nothing it did not plan either); a leftover from a killed run is
then never published and the next run's receipt names it as untracked-and-skipped." As built: no whole-tree add. The
push stages, by name (the list goes to git on stdin, NUL-separated, as literal pathspecs), exactly the dated and latest
copies of the top-level plan, the bulletins it carried (minus the skipped and the refused),
`tools/compare_exports.py` and `.github/workflows/compare.yml`, with `git add --force`: the list is the plan, so no
ignore rule (a stray untracked `.gitignore`, or a `.git/info/exclude` entry) vetoes a planned path or makes the add
abort the push (core.protectNTFS still refuses a path; review of the fix). Its planned deletions go through `git rm` on tracked
paths only: the latest cleanup (a tracked `<role>/latest/` file no planned kind holds) and the prune (the tracked
contents of an expired `<role>/<YYYY-MM-DD>/` folder; `pruned` names the folders that held any). A planned path beyond a
symlink or inside a submodule is never staged (git refuses that pathspec, and the whole-tree add never carried it
either); the top-level rule never writes one (#852, below). Any other untracked file in the
working clone (a killed run's leftover whose source is gone, a file another writer dropped there: under `<role>/bulletins/`,
`<role>/`, `<role>/latest/`, an expired folder or the clone root) is not staged, so it never reaches the remote; it is
never deleted (no clean, no unlink); and every push names it, `untracked_skipped` (clone-relative paths) on the result
and `· untracked-and-skipped N (<first five paths>[, +K more])` on the console line, until the operator removes it. A
tracked file the plan does not write, edited in the clone by another writer between the sync and the add, is not staged
either (the remote keeps its tracked bytes); it is not untracked, so it is not on the receipt, and the next sync's
`reset --hard` puts the tracked bytes back, as on main. The weekly squash commits the index as the sync left it (the remote tip's tree), never a whole-tree add, and names the same
files on its result.

The top-level rule's destination (#852; ARCHITECT 2026-11-06, addendum 277 item 1, verbatim): "THE PRE-EXISTING HOLE
(main's top-level rule follows a tracked symlink out of the clone: the latest cleanup can unlink files OUTSIDE the clone,
the dated copy can write outside it, the prune can abort every push; a tracked submodule at <role> silently swallows the
day's files): NOT in #847, as Code says. RULED: a limitation Issue now (class the ledger's; the probe output quoted as
its receipt), and its OWN PR in the next free code slot — the review's fix as proposed (lstat every component as
_dest_refusal does; refuse a symlinked or submodule <role>, <role>/latest, <role>/<date>; receipt the skip; follow
nothing, unlink nothing through a link)." As built, by `_dest_refusal` itself (the bulletins' rule, not a copy of it):
every planned dated and latest copy's path is `lstat`'ed from `<role>/` down before it is read back or written, and a
symlink there (`<role>`, `<role>/latest`, `<role>/<date>` or the file itself, a relative escape or an absolute link:
`destination path has a symlink`), a component that is not a folder, a file that is not a regular file, or a component
the index holds as a submodule (`destination path has a submodule`) skips that copy: never written through, never
written into the submodule's folder, never staged. The latest cleanup never reads a `<role>/` or `<role>/latest/` that is
not a real folder and never removes a gitlink (a stale submodule entry there is skipped). The prune picks each expired
`<role>/<YYYY-MM-DD>` by its name, then `lstat`, never a stat through it, and `lstat`'s it again
(`_dest_refusal(..., folder=True)`): a symlinked one (whatever its target: a folder, a file, nothing, one whose stat
raises) or a submodule one is skipped, never followed, never unlinked, never removed, and the push goes on; inside a
real expired folder a submodule entry is skipped and the rest of its tracked contents go. Every skip is receipted:
`top_level_skipped` (role-relative path, reason) on the result and `· top-level: N skipped (<reason> <count> · …)` on
the console line, on every push it remains (the bulletins' own `skipped` is unchanged); the tracked link or submodule is
left as the mirror holds it, and the rest of the push (the other copies, the other expired folders, the bulletins, the
tools) proceeds.

The tools copy's destination (#858; ARCHITECT addendum 282 item 3, verbatim): "the tools copy (tools/compare_exports.py
and the workflow file written through a tracked link) is the same defect in the same module and is BUILT in #858 by the
same rule — each tool path through _dest_refusal, skipped and receipted, never written through". As built: each of
`tools/compare_exports.py` and `.github/workflows/compare.yml` is `lstat`'ed by `_dest_refusal` from the clone root down
before it is read back or written; a symlink at `tools/`, `.github/`, `.github/workflows/` or the file itself (a relative
escape or an absolute link: `destination path has a symlink`), a submodule the index holds there (`destination path has
a submodule`), a component that is not a folder or a file that is not a regular file skips that tool: never written
through, never written into the submodule's folder, never staged. Every skip is receipted: `tools_skipped`
(clone-relative path, reason) on the result and `· tools: N skipped (<reason> <count> · …)` on the console line, on
every push it remains; the tracked entry is left as the mirror holds it, and the other tool, the top-level copies and
the bulletins still go.

The Action compares the newest date that BOTH writers have pushed and posts commit status
`compare_exports`: success = clean, failure = DIVERGENT (a paired file differs, a pair does not parse, or a
PAIRED KIND is missing on a side for a complete day), error =
the comparator or the runner broke (not a data verdict), pending = NOTHING-TO-COMPARE (a paired kind awaiting the
other side on the runner's own UTC day, its description `awaiting <role>`; or no paired kind compared with rows in the
window, addendum 335 item 4(c)) or one side has not pushed that date yet. The full report is in the run's step summary.
NOTHING-TO-COMPARE (ARCHITECT 2026-11-11, addendum 334 item 3(a), verbatim): "a red status that
means "nothing to compare" is a false alarm — the verdict for zero compared files becomes
NOTHING-TO-COMPARE (neutral, not failure), DIVERGENT reserved for files that were compared and
differ". A commit status has four states (success, failure, error, pending) and no neutral one;
pending is the one that is neither green nor red, and its description begins `NOTHING-TO-COMPARE`
and counts the files on one side only. It is neither a pass nor a fail of the tag ritual's
step 1 (docs/RELEASES.md). Each machine's `exports_mirror.py push` ships its own copy of the comparator and the Action into the mirror, so until the host runs a tag that carries this change, a host-pushed commit runs v1.6.6's pair and a zero-compared day with a file on one side only still posts failure there; read the laptop-pushed commit's status, or run the comparator by hand, until then.

THE PAIRED KINDS (ARCHITECT 2026-11-11 08:45 ET, addendum 335 item 4(c), verbatim): "the comparator carries a declared
list of PAIRED KINDS — kinds both machines are ruled to produce every day (today: fixtures_NHL alone) — and a kind not
on it is EXPECTED ONE-SIDED (coverage, the window card, the UNL and league shadows, closings, slates, the MLB results
file), printed and counted, never a cause of DIVERGENT. CLEAN = at least one paired file compared with rows in the
window, every compared file identical, no paired kind missing on a side. DIVERGENT = a compared file differs, OR a
paired kind is present on one side and missing on the other for a date both machines pushed (a missing file is a
finding), OR a pair does not parse. NOTHING-TO-COMPARE = everything else, including a pair whose in-window rows are
empty on both sides (218 item 1: an empty window is reported, never a pass) — so the 12-24 gap reads neutral." Its
second DIVERGENT clause is corrected by addendum 336 item 4(2), quoted below (a complete day only). As
built (#924's build): `compare_exports.PAIRED_KINDS` declares fixtures_NHL (rows `fixtures`, the window the name's
date -1, 0, +1). A paired file's rows outside the window are counted per side and never compared, its `count` is
left out, and its host-only columns are left out and counted on their own line: every key named, no prefix
(`compare_exports.HOST_ONLY_KEYS`: market, close_unpriced, kalshi, kalshi_legs, kalshi_bid, kalshi_ask, away_bid,
away_ask, the four exec_cost columns, the four fee columns, k_track, input_quality, desk, desk_meta). THE MASK
(ARCHITECT 2026-11-11 09:35 ET, addendum 336 item 4), verbatim: "(1) THE MASK: `away_bid`, `away_ask` and `close_unpriced` are the same class — columns only the market machine fills — and are masked and counted with 335 item 4(b)'s list. The rule behind the list, pinned by a test: every key `_fixture_row` writes is either compared or on the declared mask, so a new key fails the test until it is placed — never masked by a prefix, never silently." The test reads `_fixture_row`
(tests/test_compare_exports_paired_kinds.py) and fails on a key that is neither compared
(`FIXTURE_COMPARED_KEYS`) nor on the mask nor machine-local (match_id). The file the
laptop writes is nhl-daily's own `export-fixtures --competition NHL` after its three single-day syncs (335 item
4(a)); the host is unchanged. The Action's status is the daily signal; a tag's step 1 is a hand run on the last
complete day's folder (335 item 4(f); docs/RELEASES.md step 1). THE PUSH TIMING (ARCHITECT 2026-11-11 09:35 ET,
addendum 336 item 4), verbatim: "(2) THE PUSH TIMING: a paired kind present on one side only reads DIVERGENT only for a COMPLETE day. For the comparator's own UTC date (the run's "today") the file's absence on the other side is "awaiting <role>" — NOTHING-TO-COMPARE, posted pending — because the other machine's export time may not have come; for any earlier date it is DIVERGENT ("paired kind missing on <role>"), which is what a tag's hand run on D-1 reads (335 item 4(f)). So the laptop's 12:2xZ commit reads pending, the host's 16:0xZ commit reads the pair, and a day one machine never exported reads red only when someone compares that finished day. 335 item 4(c)'s second DIVERGENT clause is corrected to this with this item quoted." THE WINDOW MUST BE READ (ARCHITECT 2026-11-11 10:50 ET, addendum 338 item 3, verbatim): "Code's fix is right as designed — a paired file counts toward CLEAN only once its declared rows list and its dated window were both read; otherwise its line reads "window NOT READ" and the verdict is NOTHING-TO-COMPARE, named on the verdict line; a hand compare of the undated `latest/` reads NOTHING-TO-COMPARE, which is correct (335 item 4(f): a tag's step 1 is a hand run on the DATED D-1 folder)." As built: a paired file on one side only reads `PAIRED KIND <kind>
awaiting <role>` when its name's last date (a range label's end) is the run's own UTC date or later, `missing on
<role> (a complete day)` when earlier, and `missing on <role> (undated: completeness unknown)` for an undated name; an awaited file outranks CLEAN (a run that also holds a clean pair reads NOTHING-TO-COMPARE) and a
DIVERGENT cause outranks it. The Action's pending description then reads `awaiting <role>: a paired kind not pushed
yet today`. Before the laptop carries the NHL lines, the host's 16:0xZ push reads `awaiting laptop` the same way, and
a hand run of an earlier day reads `missing on laptop`. AN UNPAIRED KIND ON BOTH SIDES (addendum 336 item 4),
verbatim: "(3) AN UNPAIRED KIND ON BOTH SIDES THAT DIFFERS: "never a cause of DIVERGENT" governs. A kind is compared FOR THE VERDICT only when a ruling has put it on PAIRED_KINDS — that ruling is what says both machines make it from the same inputs. An unpaired kind found on both sides is printed and counted as "unpaired, on both sides: identical" or "unpaired, on both sides: DIFFERS (not a verdict; pair it by ruling if both machines should make it)", so the difference is seen and certifies nothing. The `--paired-kinds '*'` rule for the cutover's PL check and the H2 dry run keeps the every-kind behavior, as built." Each host push runs the comparator its own tag shipped (v1.6.6 reads any one-sided file
DIVERGENT) until the host runs the tag that carries this build.

Machine state (#592 RULED, ARCHITECT 2026-10-18, addendum 128 item 3): "the compare treats kind `coverage` as "machine state": listed by presence on each side (one side, both sides, neither), never compared for content, never DIVERGENT, never counted toward or against criterion (a). Printed as its own line ("machine-state files: coverage laptop yes / host no")." The day's coverage
file travels as every kind does, dated and latest (`<role>/<date>/coverage_<date>.json` and
`<role>/latest/coverage.json`; option 3, the latest copy only, was declined: "the dated file is the day's
record"), and the compare never opens either copy. The Action compares the dated folders only, so it lists
the dated copy on that one line, never a verdict; the latest copy is the same kind and is listed the same way
when latest/ folders are compared by hand. The host's writer is the last step of `intl-daily`
(`coverage --json`, daily 07:20 UTC; #805, ARCHITECT 2026-11-03, addendum 225 item 5); before it deployed,
host/latest/coverage.json was the laptop's file of 2026-10-23. The Action runs the comparator the last push shipped (each push
copies its own machine's `compare_exports.py` into `tools/`), so the rule holds there only once both writers
run code that carries it.

The host's tally (#875, ARCHITECT 2026-11-08 07:50 ET, addendum 289 item 3: "a file under exports/, the mirror's
top-level rule carries it"): `results-tally --host-export`, the last step of `soccer-morning-after` (Sun/Mon/Tue
09:50 UTC) and of `pl-midweek-grade` (addendum 669 item 3, Form C; Wed/Thu/Fri 09:50 UTC, its
timer enabled on the host 2026-12-28, addendum 824 item 2), writes `exports/RESULTS.md` (kind `RESULTS`) and `exports/results_tally.json` (kind `results_tally`,
`results_tally_v1`). Both names are undated, so the top-level rule copies them as `host/<date>/RESULTS.md`,
`host/<date>/results_tally.json` (the date of each file's mtime) and `host/latest/RESULTS.md`,
`host/latest/results_tally.json`; this file's rules are unchanged. The compare is unchanged too: `results_tally.json` is
one more `only on host` line, as the host's shadow and closing files are, and RESULTS.md is counted as not matched by
`*.json`. How the compare should class the host's tally is an open item for the architect on #875. The Cockpit's "Load
latest from host" reads every `host/latest/*.json`; the tally carries no desk block, so it is listed there among the
files refused for lacking one.

## Operator setup (once)

1. **GitHub (Anthony):** create the PRIVATE repo `anthonyevans29/Sports-Predictor-exports`, empty.
2. **Host:** `sp` cannot write `/etc/sports-predictor`, so use one of these two:
   - **as sp (no root):** `sudo -u sp /opt/sports-predictor/venv/bin/python deploy/hosting/exports_mirror.py keygen`
     writes `~sp/.ssh/sp_exports_deploy_key` and prints the PUBLIC half. With `SP_EXPORTS_MIRROR_KEY` unset,
     the mirror falls back to that path. `--key PATH` puts it elsewhere; then set `SP_EXPORTS_MIRROR_KEY=PATH`
     in `host.env`.
   - **root step (key under /etc):**
     `sudo ssh-keygen -q -t ed25519 -N '' -C 'sp-exports-mirror (push-only)' -f /etc/sports-predictor/exports_deploy_key`
     then `sudo chown sp:sp /etc/sports-predictor/exports_deploy_key* && sudo chmod 600 /etc/sports-predictor/exports_deploy_key`.
     An installed `/etc` key is used when present.

   `keygen` aimed at an unwritable directory refuses and prints both routes.
3. **GitHub (Anthony):** repo → Settings → Deploy keys → add that public half with **write access**.
   It is a deploy key, so it reaches this repo only.
4. **Host `host.env`:**
   ```
   SP_EXPORTS_MIRROR_REMOTE=git@github.com:anthonyevans29/Sports-Predictor-exports.git
   SP_EXPORTS_MIRROR_ROLE=host
   ```
   Then, unless T11 already enabled and listed it (it is on the T11 list; a host that predates the list line
   does not hold it in `/etc/sports-predictor/timers.enabled`), the recipe ends with the timers.enabled line
   (ARCHITECT 2026-10-26, addendum 168 item 2):
   ```
   sudo systemctl enable --now sp-exports-squash.timer
   echo sp-exports-squash.timer | sudo tee -a /etc/sports-predictor/timers.enabled
   ```
   Setting the remote BEFORE the key works is harmless. The chain hook's pushes commit in the working
   clone and fail to push; the first push that can reach the remote sends those commits too
   ("incl. N earlier unpushed commit(s)"). The change test is against the remote's tip, never the local HEAD.
5. **Laptop:** its own deploy key the same way. `exports_mirror.py keygen` writes the DEFAULT
   `~/.ssh/sp_exports_deploy_key` (the laptop's key is at that default name; corrected by ARCHITECT
   2026-10-07, addendum 4 F). Add it with write access, then put the settings in the checkout's `.env`
   (read through `sp_common.setting`; the process environment wins):
   ```
   SP_EXPORTS_MIRROR_REMOTE=git@github.com:anthonyevans29/Sports-Predictor-exports.git
   SP_EXPORTS_MIRROR_ROLE=laptop
   # SP_EXPORTS_MIRROR_KEY only if the key is NOT at ~/.ssh/sp_exports_deploy_key
   ```
   and at the END of the morning chain:
   ```
   python deploy/hosting/exports_mirror.py push --role laptop --label morning
   ```
   An SSH remote whose key file does not exist is REFUSED with the path named (exit 2), never pushed
   keyless. An HTTPS remote does not use the key.
6. **Cockpit:** the PRIMARY path since Cockpit v2 (2026-11-09, ARCHITECT addendum 307 item 2) is the
   operator's own claude.ai GitHub connector, as him: GitHub's hosted MCP server on its read-only endpoint,
   one tool (`get_file_contents` on the mirror), its credential a fine-grained, one-repo, Contents: Read-only
   token held by the connector and recorded nowhere (not the repo, not an Issue). The FALLBACK, folded on the
   page, is the F2.5 token box: create a fine-grained token (repository access = only
   Sports-Predictor-exports, permission = Contents: Read-only) and paste it once into the Cockpit's mirror
   field. It is kept in that browser's localStorage, never in a file.

**Receipt (ruled):** after the deploy, tonight's 16:00 `nhl-daily` steps show as commits
`host: nhl-daily step N …` in the mirror within a minute, and the step receipts carry `kind: mirror, exit 0`.
Since 736 item 3 (739 item 1(b)), a chain's steps reach the mirror when the chain ends: as a rule one commit,
`host: nhl-daily step N …` for its last step (the earlier steps' entries left the queue under it), and one receipt
line `kind: mirror, exit 0` for the run.

## Off the database lock (ARCHITECT 2026-12-20, addendum 736 item 3; addendum 739)

**Ruled** (addendum 736 item 3(b), the reviewer's criterion adopted, verbatim): "1. ZERO NETWORK WAITS UNDER THE
DATABASE LOCK, in a chain and in a closing run, proved by a test that fails if a network call is made while the lock is
held; 2. what is to be published is snapshotted consistently under the lock, the publication is persisted as pending,
and the push runs after the lock is released, under a lock of its own; 3. three tests: an outage (the remote hanging,
and the remote failing fast), a restart with a publication pending, and a newer forecast written while an older
publication is pending. In each, a closing due in the window starts on time, pending files survive, the next
successful push carries them, and a stale retry never replaces a newer file; 4. a timeout or a failed push is counted
as a failure wherever exits are counted, never as a clean exit; generated, notified and mirrored are receipted as three
outcomes." Item 3(c): "The page goes out as now. The bulletin hook stays between the closing file's write and its
publication (250 item 3; 321 item 2(i)). A failed push is receipted and notified once, never fails a chain and never
runs a closing again. The mirror's contents, retention and squash are as they are."

Addendum 739 item 1, verbatim: "(a) THE QUEUE's DISK COST IS BOUNDED AND STATED in the PR body. An entry holds what
differs from the entry before it, or links to it, never a full copy of the exports a step. [...] (b) 'AFTER EVERY CHAIN
STEP' (F2.5, 2026-10-03) now means: a snapshot after every step, under the lock, and their publication when the lock is
released, oldest first. I accept that a long chain's files reach the mirror when the chain ends and not step by step.
(c) THE SILENT FETCH IS FIXED ON THE PUBLISHER's PATH IN THIS PR [...] 'changed nothing' counts only when the fetch
reached the remote; a fetch that fails is a failed publish and the entry stays pending."

As built:

- **The snapshot** (`exports_mirror.snapshot`, local only, taken by its caller under the DB lock): what a push plans
  (the top-level files of the 14-day window and the kept bulletins, read as the push reads them) goes into ONE pending
  entry, `<clone>-pending/q/<seq>-<pid>/` beside the working clone (never `/tmp`: the units run with PrivateTmp),
  written beside the queue and renamed into it once whole, its `manifest.json` last. A file unchanged since the newest
  pending entry (or the last published one, `base`) is a hard link to that entry's copy; a changed file is a copy.
- **The queue's disk** (739 item 1(a)): once an entry is queued, every older pending entry of the role that the next
  entry kept after it supersedes (that entry writes every one of its dated and bulletin paths, so pushing it leaves
  the mirror's tree exactly as pushing both in order would, and the older entry's bytes ride on that very push) is
  dropped at once, when the mirror's lock is free (never waited on: a publisher holding it is pushing them anyway).
  Never for a later entry beyond the next kept one: a push in between would retire it unpublished. So the queue holds
  `base` (at most one copy of the planned files), the newest pending entry (only the files that changed since the
  entry before it are new bytes; the rest are links), and an older entry only while it holds a path the next kept
  entry does not write: a file whose dated copy is of an earlier UTC day than its rewrite, or a file that has since
  left exports/ (even one that came back later). A file named by its date adds no surviving entry; a file kept under a
  FIXED name (no date in it, as `window_24h.json`) keeps the last entry taken before its first rewrite on a later UTC
  day. However long the remote is away, the queue holds AT MOST, for each UTC day of the outage, one entry per
  fixed-name file rewritten that day (and one per departure of a file from exports/), plus the newest entry; each
  holds new bytes only for the files that changed since the entry before it, every other file a hard link (two fixed
  names away three days, four snapshots a day: six entries, not twelve; a test pins it). An entry the publisher cannot
  read is set aside under `aside/` (kept, never pushed, never deleted) and receipted on every line that meets it; a
  killed snapshot's half-written folder is removed after an hour.
- **The publisher** (`exports_mirror.py publish`): under THE MIRROR's OWN LOCK (`<clone>.lock`, a flock; never the DB
  lock, taken by every writer of the clone: the publisher, a push by hand, the install's push and the weekly squash),
  waiting at most 60 s for it inside its bound. It pushes the pending entries oldest first, each by `push()` with the
  entry as its exports/ (an entry the next kept one supersedes is not pushed on its own), and an entry leaves the
  queue only once a push of it or of a later entry was taken by the remote or changed nothing. "Changed nothing" is
  read only when the fetch reached the remote (739 item 1(c)): a fetch that fails, with nothing to commit, is a failed
  publish (`fetch failed Nx, so "nothing changed" was not read from the remote ...`) and the entry stays pending; with
  something to commit the push is still tried and the remote's answer decides. A failed push stops the pass: it and
  every later entry stay pending, and the next successful push carries them, oldest first, so a stale entry is never
  pushed after a newer one (a failed attempt's local commit reaches the remote before the newer one, never after).
  Once a push is taken, the entries it superseded leave the queue BEFORE the pushed entry becomes `base`, so a stop
  between the two never leaves an older entry alone to be pushed over the newer. It refuses to start while the DB lock
  is held by its caller or an ancestor. A parent (a chain, a closing, the slate) runs it bounded at 90 s
  (`MIRROR_TIMEOUT_S`), its whole process group killed at the bound or when the parent is interrupted or stopped, then
  10 s of drain (`PUBLISH_DRAIN_S`); a git lock file a killed writer left in the clone is removed under the mirror's
  lock and named. Every call to the remote made under the mirror's lock is bounded on its own: each fetch and push
  (the squash's too) at 60 s (`GIT_NET_TIMEOUT_S`, a timeout is a failure, exit 124), and ssh with `ConnectTimeout=20`
  and `ServerAliveInterval=15`, `ServerAliveCountMax=3`, so no stalled connection holds the mirror's lock.
- **The mirror line** (kind `mirror`, one per publication): the entries the run queued, the publisher's exit (null and
  `timed_out` with `bound_s` at the bound; `refused` under the lock), the entries `published` and still `pending`,
  `left_queue` (this run's entries that left the queue before the pass: a later entry holds their bytes, or another
  publication pushed them), `aside`, and the three outcomes: `generated` (N queued), `mirrored` (pushed, failed (exit
  N), timed out after Ns, refused) and `notified` (none needed, taken (channel), NOT taken, notified before, being
  notified by another run). Each
  entry the run queued has its own `states` value: `published`, `pending` or `failed` (still pending at or before the
  entry whose push failed in this pass, `failed_entry`, or set aside); a caller decides by ITS OWN entry's state, never
  by the pass's exit, which counts other runs' entries too. A line whose exit is not 0 counts as failing in the
  receipts table (`sp_receipts.failed`). A failure is notified ONCE PER PUBLICATION, and only through the run that
  queued it: a run's notice covers its own entries still held and never notified, an entry is marked only when a
  channel took it, and a run whose entries were pushed, or carried by a later entry, sends none for another run's
  failure. Two runs holding the same entry (a watch tick and a closing run by hand both read the closings'
  written-down publications) send one notice: the run sending it holds a flock on the entry's folder, taken
  without waiting, from before its marker is read again until the marker is written; the other run's line says
  `being notified by another run`. The OS drops the claim with its process, and a notice no channel took leaves
  the entry unmarked for the next failing publication. A chain's exit and a closing's exit are unchanged by it.
- **A chain** (`sp_run`): after every step, under the lock the step ran under (the chain's, each freshen's, the
  re-card's), a snapshot; once every lock of the run is released, ONE publication. A snapshot that cannot be taken is
  a failing mirror line at its step (`snapshot_failed`, outcomes `generated: snapshot NOT taken`) and is NOTIFIED once
  for the run after its lock (`exports mirror snapshot NOT taken`), whether or not another step queued. The chain line
  carries `mirror: {exit, queued, published, pending[, left_queue][, timed_out][, snapshot_failed,
  snapshot_notified]}`. So a chain's files reach the mirror when
  the chain ends, not step by step (739 item 1(b)), as a rule in one commit named for the newest entry (with
  `(+N earlier pending)` when it carries older entries still queued that it supersedes).
- **A closing run**: the page, the closing file and the bulletin hook as before, then the snapshot under the lock (the
  closing line: `mirror: {queued: <entry>}`, outcomes `mirrored: pending`; a snapshot that cannot be taken is the old
  failed push: `push_failed`, receipted and notified, never run again). The publication is written down under the lock
  beside its entry (`closing-publications.json` in the pending root) and struck off once a publication ran for it, so a
  watch that stops between the lock's release and the push leaves it to the next tick. A watch tick publishes once,
  after its last due closing and outside every lock, unless another closing's T-35 is inside `publish_guard_s()` (the
  bound, its drain, its failure notice's bound and one tick: 90 + 10 + 57 + 60 s) of the clock: then it defers (the
  entry pending, the mark kept) and a later tick publishes it. The closing's failure notice is cut at that bound
  (`NOTIFY_MAX_S`, as the slate pages' and the resends' are); a notice cut there is not taken, and the next failing
  publication sends it again (504 item 4(b)). An MLB closing that cannot start while the tick's feed probe says the
  feed does not answer defers nothing (the slates' rule), nor does a start whose closing this tick refused and recorded
  as refused by the machine's settings (addendum 850 item 2); a refusal that clears by itself still defers. A closing run
  by hand publishes once it has released the lock.
- **The capture** (739 item 2 Q3): after the tick's publication; a closing run by hand takes its capture after its
  publisher, taking the lock again as the watch's captures do. A capture is skipped, coded `PUSH_FAILED`, only for a
  publication KNOWN to have failed (its own entry's state is `failed`); a publication pushed runs as before, whatever
  another entry of the pass did; one still pending (deferred, not asked, or behind a mirror lock held by another
  writer) is not a failure: the capture runs at its time and its line (and its console line) says
  `publication: pending`.
- **The slate** (739 item 2 Q2): the link, the bulletin hook and the snapshot under the lock; the lock released; the
  publisher; the page only once the slate's OWN entry is published (its state, never the pass's exit). Its entry not
  published fails the attempt (`failed: push`, `mirror push (exit N)`, `(timed out after Ns)` or `its entry pending`)
  and its notice is the attempt's RUN BY HAND line, sent once; the slate's page and its receipt line come after the
  lock's release. So that the attempt stays visible to 380.4's check under the lock until its line is written, it
  holds the family's slate in flight (a flock beside the chain lock, `<lock>.slate-<family>`), taken without
  waiting under the lock and released with its receipt line (the OS drops it with its process). Another watch
  process that takes the lock meanwhile is superseded (`why: a slate in flight in another process`): no second run,
  page or attempt.
- **A push by hand and the install's push** (`exports_mirror.py push`): the DB lock taken for the snapshot alone
  (waiting at most 600 s), released, then the publisher under the mirror's lock. Refused, nothing queued, under an
  ancestor's DB lock. **The weekly squash** runs under the mirror's lock (waiting at most 600 s); its contents are as
  they were.

What still waits under the DB lock (739 item 2 Q1, "Your (i) to (iv) STAY AS THEY ARE"): the inventory is on #1311,
each wait with its bound as the code has it.

**Published artifact: the CSP blocks api.github.com (confirmed by the architect, 2026-10-04).** In the
published Cockpit, "Load latest from host" fails ("Fetch failed"); the file picker still works there.
To use the control, run the Cockpit locally:

```
python scripts/cockpit_local.py --html ~/Downloads/cockpit.html   # a saved copy of the published artifact
```

It serves the page on `http://127.0.0.1:8765` (127.0.0.1 only, read-only), where the GitHub contents API is
reachable. Without `--html` it serves the repo copy `tools/cockpit.html`, which may lag the published one, and
says so.

**Cockpit v2 (2026-11-09, ARCHITECT addendum 307 item 2).** The published page reads the mirror through the
operator's connector, so the CSP note above applies to the token fallback only. The ledger (`bd_ledger_v1`,
fills included) lives in the artifact's own store under owner-only read and write rules; the browser's
localStorage is a cache the store overwrites on load. The connector's shapes, for whoever touches the page
next: a directory read arrives as the entries array in the result's `payload`; a FILE read arrives as two
content blocks (a status text block, then a resource block carrying the file), and the runtime's `payload`
is the first text block, the status line, so the page reads the content blocks first and `payload` only as
the fallback. A GitHub 5xx inside a tool error is retried once and named as GitHub's.

**The ledger is per origin.** The local page has its own localStorage, so its own ledger and token. Move the
ledger with "Export ledger (JSON)" → "Import ledger", and keep the same `--port` so the local origin stays the
same between runs.
