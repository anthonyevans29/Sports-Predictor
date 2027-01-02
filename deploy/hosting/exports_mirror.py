#!/usr/bin/env python3
"""
EXPORTS MIRROR (F2.5, ARCHITECT 2026-10-03): "a private repo
Sports-Predictor-exports; the HOST pushes exports/ after every chain step
(push-only deploy key, generated on the host; Anthony adds the public half in
the repo's deploy keys). Layout: host/<date>/<file>, plus
host/latest/<kind>.json (newest per kind, rewritten each push). Retention 14
days of dated folders; weekly history squash so the repo stays small. Files
stay on the host too. (2) The LAPTOP pushes the same way to laptop/ (writer of
record) at the end of the morning chain — then compare_exports runs as a
GitHub Action on push and posts the DIVERGENT/clean verdict as a commit
status; pull_exports over Tailscale becomes optional."

    exports_mirror.py push   [--role host|laptop] [--exports DIR] [--label TEXT]
    exports_mirror.py squash                      # weekly: one orphan commit, force-pushed
    exports_mirror.py keygen [--key PATH]         # host: make the deploy key, print the PUBLIC half

Config (host.env on the host; the checkout's .env on the laptop; the process environment wins. Read through
sp_common.setting, ARCHITECT 2026-10-07 addendum 2 item 8b):
  SP_EXPORTS_MIRROR_REMOTE  git@github.com:anthonyevans29/Sports-Predictor-exports.git
                            (unset = mirror disabled: `push` prints so and exits 0)
  SP_EXPORTS_MIRROR_KEY     the deploy key's private half. Unset: /etc/sports-predictor/exports_deploy_key
                            when that file exists (installed by root), else ~/.ssh/sp_exports_deploy_key
                            of the running user (sp cannot write /etc/sports-predictor; keygen --key PATH).
                            An SSH remote whose key file does not exist is REFUSED, never pushed without a
                            key (ARCHITECT 2026-10-07, addendum 4 F: a KEY naming a missing file ran git keyless)
  SP_EXPORTS_MIRROR_DIR     the working clone (default <repo>/logs/exports-mirror)
  SP_EXPORTS_MIRROR_ROLE    host | laptop (default host)

Layout written by a push (role = host or laptop):
  <role>/<YYYY-MM-DD>/<file>   every top-level exports/*.json|*.md written in the
                               last RETENTION_DAYS (the date is the file's UTC mtime)
  <role>/latest/<kind>.json    the newest file per kind (kind = the name with its
                               date/time stamp removed), rewritten each push
  tools/compare_exports.py     + .github/workflows/compare.yml (the verdict Action)
The day's coverage file (`coverage --json`, exports/coverage_<date>.json; ARCHITECT 2026-10-18, addendum 125 item 2(a):
"the mirror carries it (laptop/latest/coverage.json, host/latest after the cutover)") is a kind like any other:
<role>/<date>/coverage_<date>.json and <role>/latest/coverage.json, by the rule above (tests/test_exports_mirror.py).
Dated folders older than RETENTION_DAYS are deleted. COPIES only: exports/ is
never modified. Subdirectories of exports/ (raw provider caches) are not mirrored, but ONE: the kept subtree below.

THE KEPT SUBTREE (ARCHITECT 2026-11-04, addendum 250 item 4, the bulletins lane, #826): "exports_mirror.py gains ONE
kept subtree: `exports/bulletins/**` is copied verbatim to `<role>/bulletins/**` (suffixes .md and .png there; the
top-level rule is unchanged), NEVER pruned by RETENTION_DAYS (the dated-folder rule applies to `<role>/<date>/` only;
the weekly squash keeps files, as it does today), and NO JSON is ever written under it, so the compare's `*.json`
Action glob never sees a bulletin and the compare is untouched (no new kind, no new mask, kind_of unchanged)."
  <role>/bulletins/<rel>       every exports/bulletins/<rel> whose name ends .md or .png, at its own relative path
                               (<FAMILY>/<date>/ and <FAMILY>/weeks/ kept as they are), whatever its mtime
  Never pruned: expired() reads only <role>/<YYYY-MM-DD>/ folders, so <role>/bulletins/ (and any dated folder
  nested in it) is never deleted; a bulletin removed from exports/ stays in the mirror, as a dated copy whose
  source is gone stays until its folder expires (the push copies, it never deletes a copy for a missing source).
  Never copied, and RECEIPTED (law 2: the push's result carries `skipped`, its console line the count by reason):
  any other suffix (a .json above all: no JSON is ever written under the subtree by the mirror), a symlink (file
  or folder, the subtree's own root included: never followed, in or out of the subtree), anything that is not a
  regular file, a path with a `.git` component (git cannot carry it), a folder that cannot be read, a file that
  cannot be read when the push copies it (no read permission, or gone since the plan: `unreadable: <error>`), a
  source swapped since the plan for a symlink, file or folder above it, or for a FIFO or anything else that is not a
  regular file (#851 R2-2: read with every folder opened by dir fd and the file with O_NOFOLLOW|O_NONBLOCK, fstat
  requiring a regular file: `symlink: not followed` / `not a regular file`, never read through, never blocked on), and a
  path git itself refuses (`git refused the path`: git decides, by `add --force --ignore-errors`, not a list kept here;
  with core.protectNTFS, its default, that is `.git`'s other spellings GIT~1, `.git.`, `.git `). The DESTINATION is
  never followed either (Codex on #847): the mirror's own tree may already track a symlink, so before a bulletin is
  read back or written, every component from <role>/ down to the file is lstat'ed, and a symlink there (the role
  folder, bulletins/, a family or date folder, or the file itself: `destination path has a symlink`), a component
  above the file that is not a folder (`destination path has a non-folder`) or a file that is not a regular file
  (`destination not a regular file`) skips that bulletin, receipted; what the mirror tracks there is left as it is
  (never unlinked, never written through), the missing folders are made only below real ones, and git's own check
  never walks a <role>/ or <role>/bulletins/ that is not a real folder. A submodule the index holds on the path
  (a gitlink checks out as an empty real folder) is refused too (`destination path has a submodule`), by its text
  and by its checkout folder's (st_dev, st_ino) (#851 R2-3: on a case-insensitive clone, the macOS laptop's,
  `bulletins/nfl` IS a gitlink `bulletins/NFL`'s folder), and git's check never walks into one. One bad bulletin
  is local to that file: a copy git refused is removed from the working clone (it is the push's own planned copy),
  so it never jams a later push, and the top-level files and the other bulletins still go.
  Absent exports/bulletins/: nothing happens.

WHAT A PUSH PUBLISHES (ARCHITECT 2026-11-06, addendum 277 item 1, R2-1 on #847): "the mirror publishes ONLY the paths
its plan copied [...] The fix is the add limited to planned paths (never `git clean -fd`: the mirror deletes nothing
it did not plan either); a leftover from a killed run is then never published and the next run's receipt names it as
untracked-and-skipped." Never a whole-tree `add -A`: the push stages, by name (git reads the list on stdin,
NUL-separated, as literal pathspecs), exactly the dated and latest copies of the top-level plan, the kept bulletins it
carried (minus the skipped and the refused), tools/compare_exports.py and .github/workflows/compare.yml, with
`--force` (the list is the plan: no ignore rule, a stray untracked .gitignore or a .git/info/exclude entry, vetoes a
planned path or makes the add abort the push; core.protectNTFS still refuses); its planned
deletions go through `git rm` on TRACKED paths only (the latest cleanup: a tracked <role>/latest/ file no planned kind
holds; the prune: the tracked contents of an expired <role>/<YYYY-MM-DD>/ folder, `pruned` naming the folders that
held any). A planned path beyond a symlink or inside a submodule is never staged (git refuses that pathspec, and the
whole-tree add never carried it either); the top-level rule never writes one (#852, below). Any
OTHER untracked file in the working clone (a killed run's leftover whose source is gone, a file another writer dropped
there, under <role>/bulletins/, <role>/, <role>/latest/, an expired folder or the clone root) is not staged, so it never
reaches the remote; it is never deleted (no clean, no unlink); and every push names it: `untracked_skipped`
(clone-relative paths) on the result and `· untracked-and-skipped N (<first five paths>[, +K more])` on the console
line. A TRACKED file the plan does not write, edited in the clone by another writer between the sync and the add, is
not staged either (the remote keeps its tracked bytes); it is not untracked, so it is not on the receipt, and the next
sync's `reset --hard` puts the tracked bytes back, as on main. The weekly squash commits the index as the sync left it
(the remote tip's tree), never a whole-tree add, and names the same files on its result.

THE TOP-LEVEL RULE'S DESTINATION (#852; ARCHITECT 2026-11-06, addendum 277 item 1): "THE PRE-EXISTING HOLE (main's
top-level rule follows a tracked symlink out of the clone: the latest cleanup can unlink files OUTSIDE the clone, the
dated copy can write outside it, the prune can abort every push; a tracked submodule at <role> silently swallows the
day's files): [...] RULED: [...] the review's fix as proposed (lstat every component as _dest_refusal does; refuse a
symlinked or submodule <role>, <role>/latest, <role>/<date>; receipt the skip; follow nothing, unlink nothing through a
link)." As built, by _dest_refusal itself (one rule, the bulletins' own): every planned dated and latest copy's path is
lstat'ed from <role>/ down before it is read back or written, and a symlink there (<role>, <role>/latest, <role>/<date>
or the file itself, a relative escape or an absolute link: `destination path has a symlink`), a component that is not a
folder, a file that is not a regular file, or a component the index holds as a submodule (`destination path has a
submodule`) skips that copy: never written through, never written into the submodule's folder, never staged. The latest
cleanup never reads a <role>/ or <role>/latest/ that is not a real folder, and never removes a gitlink (a stale
submodule entry there is skipped). The prune picks each expired <role>/<YYYY-MM-DD> by its name, then lstat, never a
stat through it, and lstat's it again (_dest_refusal, folder=True): a symlinked one (whatever its target: a folder, a
file, nothing, one whose stat raises) or a submodule one is skipped, never followed, never unlinked, never removed,
and the push goes on; inside a real expired folder a submodule entry is skipped and the rest of its tracked contents
go. Every skip is RECEIPTED: `top_level_skipped` (role-relative path, reason) on the result and `· top-level: N skipped
(<reason> <count> · …)` on the console line, on every push it remains; the tracked link or submodule is left as the
mirror holds it; the rest of the push (the other copies, the other expired folders, the bulletins, the tools) proceeds.

THE TOP-LEVEL RULE'S SOURCE (ARCHITECT 2026-12-03, addendum 642 item 3 Q6, inferred layer PR 1): "LINKS IN THE
MIRROR's SOURCE: (a). PR 1 adds the skip, receipted as a link not followed, on the top-level rule as the bulletins
subtree has it, with its test. It is a carrier's own safety and inside 637 item 1(a)." As built (top_level_files): the
top of exports/ is read by lstat, never stat, so a symlink there is never followed. A link whose name the rule would
carry (*.json, *.md) is skipped, never planned, never read, never pushed, whatever it points to (a file inside
exports/, a private folder, nothing), and RECEIPTED on `top_level_skipped` as (its name in exports/, `symlink: not
followed`), the bulletins' own reason, on every push it remains, with `· top-level: N skipped (...)` on the console
line. Only regular files are selected. A selected file swapped for a link (or a non-regular file) after the selection
is never read through it: each top-level copy is read by _read_planned, the bulletins' own O_NOFOLLOW read, and skipped
with its reason on `top_level_skipped` (role-relative destination path, reason). A destination entry always holds a
"/" (<date>/<name> or latest/<name>); a source entry is a bare name.

THE TOOLS COPY'S DESTINATION (#858; ARCHITECT addendum 282 item 3): "the tools copy (tools/compare_exports.py and the
workflow file written through a tracked link) is the same defect in the same module and is BUILT in #858 by the same
rule — each tool path through _dest_refusal, skipped and receipted, never written through". As built: each of
tools/compare_exports.py and .github/workflows/compare.yml is lstat'ed by _dest_refusal from the clone root down before
it is read back or written; a symlink at tools/, .github/, .github/workflows/ or the file itself (relative or absolute:
`destination path has a symlink`), a submodule the index holds there (`destination path has a submodule`), a component
that is not a folder or a file that is not a regular file skips that tool: never written through, never written into
the submodule's folder, never staged. RECEIPTED: `tools_skipped` (clone-relative path, reason) on the result and
`· tools: N skipped (<reason> <count> · …)` on the console line, on every push it remains; the tracked entry stays as
the mirror holds it; the other tool, the top-level copies and the bulletins still go.
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import json
import os
import re
import shutil
import signal
import stat as st
import subprocess
import sys
import time
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import sp_common as c  # noqa: E402  (setting(): environment, host.env, the checkout's .env)
RETENTION_DAYS = 14
BRANCH = "main"
SUFFIXES = (".json", ".md")
BULLETINS = "bulletins"                     # addendum 250 item 4: exports/bulletins/** -> <role>/bulletins/**
BULLETIN_SUFFIXES = (".md", ".png")         # the only suffixes ever written under <role>/bulletins/ (never .json)
STAMP = re.compile(r"_?\d{4}-\d{2}-\d{2}(?:[T_]\d{2}:?\d{2}(?::?\d{2})?Z?)?")
WORKFLOW_SRC = REPO / "deploy" / "exports-mirror" / "compare.yml"
ETC_KEY = Path("/etc/sports-predictor/exports_deploy_key")


def _today() -> date:
    """The mirror's one clock (UTC date): the retention window of a snapshot, a push and a publisher's pass."""
    return datetime.now(timezone.utc).date()


def key_path() -> Path:
    """The deploy key push and keygen both use: SP_EXPORTS_MIRROR_KEY, else an installed
    /etc/sports-predictor key, else ~/.ssh/sp_exports_deploy_key (writable by the service user)."""
    env = c.setting("SP_EXPORTS_MIRROR_KEY")
    if env:
        return Path(env).expanduser()
    if ETC_KEY.is_file():
        return ETC_KEY
    return Path(os.path.expanduser("~")) / ".ssh" / "sp_exports_deploy_key"


REFUSE_SSH = "sh -c 'echo \"REFUSED: SSH transport with no deploy key (exports_mirror)\" >&2; exit 1' --"


def ssh_remote(remote: str) -> bool:
    """git's own rule (Codex on #335): a URL ("scheme://") is SSH when its scheme names ssh (ssh://, git+ssh://,
    ssh+git://); otherwise a remote is scp-like, so SSH, when a ':' comes before any '/' (git@host:p, u@h:p,
    host:p, [::1]:p). A local path (/x, ./x, ../x, ~/x) is not. An unsure call errs towards SSH, so a missing key
    is refused rather than pushed keyless."""
    r = remote.strip()
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://", r)
    if m:
        return "ssh" in m.group(1).lower().split("+")
    if r.startswith(("/", "./", "../", "~")):
        return False
    colon, slash = r.find(":"), r.find("/")
    return colon > 0 and (slash == -1 or colon < slash)


def key_refusal(remote: str) -> str | None:
    """None when the push may run; else the stated refusal (ARCHITECT 2026-10-07, addendum 4 F)."""
    if not ssh_remote(remote):
        return None
    k = key_path()
    if k.is_file():
        return None
    named = c.setting("SP_EXPORTS_MIRROR_KEY")
    return (f"REFUSED: the deploy key {k} does not exist"
            + (" (SP_EXPORTS_MIRROR_KEY names it)" if named else " (the default path; SP_EXPORTS_MIRROR_KEY unset)")
            + f" and the remote {remote} is SSH: git would run with no key and be refused. Fix the key path "
            "(exports_mirror.py keygen prints the default) — the mirror never falls back silently.")


def kind_of(name: str) -> str:
    """fixtures_NCAA_2026-10-03.json -> fixtures_NCAA; unl_shadow_2026-10-03_1200 -> unl_shadow;
    window_24h.json -> window_24h. Every date range piece goes (a_to_b)."""
    stem = name.rsplit(".", 1)[0]
    stem = STAMP.sub("", stem).replace("_to", "")
    return re.sub(r"__+", "_", stem).strip("_") or stem


def plan(files: list[tuple[str, float]], role: str, today: date) -> dict:
    """files = [(name, mtime_epoch)] at the top of exports/. Returns
    {"dated": {dest: name}, "latest": {dest: name}} for the retention window."""
    lo = today - timedelta(days=RETENTION_DAYS - 1)
    dated, newest = {}, {}
    for name, mt in files:
        d = datetime.fromtimestamp(mt, tz=timezone.utc).date()
        if d < lo or not name.endswith(SUFFIXES):
            continue
        dated[f"{role}/{d.isoformat()}/{name}"] = name
        k = kind_of(name)
        if k not in newest or mt > newest[k][1]:
            newest[k] = (name, mt)
    latest = {f"{role}/latest/{k}{Path(n).suffix}": n for k, (n, _) in newest.items()}
    return {"dated": dated, "latest": latest}


def top_level_files(exports: Path) -> tuple[list[tuple[str, float]], list[tuple[str, str]]]:
    """THE TOP-LEVEL SELECTION (642 item 3 Q6). Returns ([(name, mtime_epoch)] of the REGULAR files at the top of
    exports/, [(name, "symlink: not followed")] of the links whose names end in SUFFIXES). Read by lstat, never stat:
    a link is never followed, so a link `exports/x.md` into a private folder is never planned. A link with any other
    name was never a candidate (plan() drops other suffixes silently) and is passed over, as is anything else that is
    not a regular file (a folder, a FIFO) and an entry gone since the listing. Absent exports/: ([], [])."""
    files: list[tuple[str, float]] = []
    linked: list[tuple[str, str]] = []
    if not exports.is_dir():
        return files, linked
    for p in exports.iterdir():
        try:
            lst = p.lstat()
        except OSError:
            continue
        if st.S_ISLNK(lst.st_mode):
            if p.name.endswith(SUFFIXES):
                linked.append((p.name, "symlink: not followed"))
        elif st.S_ISREG(lst.st_mode):
            files.append((p.name, lst.st_mtime))
    return files, sorted(linked)


def _read_planned(exports: Path, src: Path) -> tuple[bytes | None, str | None]:
    """A planned bulletin's bytes, or (None, why). #851 R2-2 (ARCHITECT, addendum 381 item 3(v); the fix quoted on
    the thread: "`os.open` with `O_NOFOLLOW|O_NONBLOCK`, `fstat` requiring a regular file, and the parent folders
    walked by dir fd"): the plan lstat'ed each path, but a source swapped AFTER the plan for a symlink (the file or a
    folder above it) or a FIFO is never read through the link and never blocked on. Each folder from exports/ down is
    opened by name relative to its parent's fd with O_NOFOLLOW (a link there: "symlink: not followed", the plan's own
    reason), the file the same way with O_NONBLOCK (a FIFO opens at once), and fstat must say a regular file ("not a
    regular file"). Any other failure: "unreadable: <the error's class>", as before."""
    parts = src.relative_to(exports).parts
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fds: list[int] = []
    try:
        fds.append(os.open(exports, os.O_RDONLY | os.O_DIRECTORY))
        for part in parts[:-1]:
            try:
                fds.append(os.open(part, flags_dir, dir_fd=fds[-1]))
            except OSError as e:                          # Linux: ENOTDIR for a link under O_DIRECTORY|O_NOFOLLOW
                if e.errno in (errno.ENOTDIR, errno.ELOOP) and st.S_ISLNK(
                        os.stat(part, dir_fd=fds[-1], follow_symlinks=False).st_mode):
                    return None, "symlink: not followed"
                raise
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fds[-1])
        fds.append(fd)
        if not st.S_ISREG(os.fstat(fd).st_mode):
            return None, "not a regular file"
        chunks = []
        while True:
            b = os.read(fd, 1 << 20)
            if not b:
                break
            chunks.append(b)
        return b"".join(chunks), None
    except OSError as e:
        if e.errno == errno.ELOOP:
            return None, "symlink: not followed"
        if e.errno == errno.ENXIO:                        # a socket (or a FIFO with no reader on some systems)
            return None, "not a regular file"
        return None, f"unreadable: {e.__class__.__name__}"
    finally:
        for f in reversed(fds):
            os.close(f)


def _shown(rel: str) -> str:
    """A path as text that always prints (a name that is not UTF-8 shows its bytes escaped)."""
    return os.fsencode(rel).decode("utf-8", "backslashreplace")


def bulletin_plan(exports: Path, role: str) -> dict:
    """THE KEPT SUBTREE (addendum 250 item 4). Returns {"kept": {dest: src Path}, "skipped": [(rel, why)]}:
    dest = <role>/bulletins/<rel> for every regular .md / .png file under exports/bulletins/, at its own relative
    path, whatever its date (no retention window here). Never followed: a symlink anywhere (the subtree's root
    included). Skipped with the reason, never copied: any other suffix (a .json above all), a symlink, a non-regular
    file, a `.git` path component, an unreadable folder. Absent subtree: {"kept": {}, "skipped": []}. The push adds
    two reasons of its own, per file: a kept file it cannot read, and a path git refuses (_refused_by_git)."""
    root = exports / BULLETINS
    kept: dict[str, Path] = {}
    skipped: list[tuple[str, str]] = []
    if root.is_symlink():
        return {"kept": kept, "skipped": [(BULLETINS, "symlink: not followed")]}
    if not root.is_dir():
        return {"kept": kept, "skipped": skipped}

    def unreadable(e: OSError) -> None:
        try:
            where = Path(e.filename).relative_to(exports).as_posix()
        except (TypeError, ValueError):
            where = BULLETINS
        skipped.append((where, f"unreadable folder: {e.__class__.__name__}"))

    for dirpath, dirnames, filenames in os.walk(root, onerror=unreadable, followlinks=False):
        here = Path(dirpath)
        keep_dirs = []
        for d in sorted(dirnames):
            rel = (here / d).relative_to(exports).as_posix()
            if (here / d).is_symlink():
                skipped.append((rel, "symlink: not followed"))
            elif d.lower() == ".git":                  # git refuses .git (and .GIT) as a path component
                skipped.append((rel, "a .git path: git cannot carry it"))
            else:
                keep_dirs.append(d)
        dirnames[:] = keep_dirs                       # os.walk descends only into these
        for f in sorted(filenames):
            p = here / f
            rel = p.relative_to(exports).as_posix()
            try:
                mode = p.lstat().st_mode
            except OSError as e:
                skipped.append((rel, f"unreadable: {e.__class__.__name__}"))
                continue
            if st.S_ISLNK(mode):
                skipped.append((rel, "symlink: not followed"))
            elif not st.S_ISREG(mode):
                skipped.append((rel, "not a regular file"))
            elif not f.endswith(BULLETIN_SUFFIXES):
                skipped.append((rel, "suffix: not .md or .png"))
            else:
                kept[f"{role}/{rel}"] = p
    return {"kept": kept, "skipped": skipped}


def skipped_line(skipped: list[tuple[str, str]], what: str = "bulletins") -> str:
    """The console's count by reason: "bulletins: 2 skipped (suffix: not .md or .png 1 · symlink: not followed 1)";
    what="top-level" for the top-level rule's own skips (#852), what="tools" for the tools copy's (#858)."""
    by: dict[str, int] = {}
    for _, why in skipped:
        by[why] = by.get(why, 0) + 1
    return f"{what}: {len(skipped)} skipped (" + " · ".join(f"{w} {n}" for w, n in by.items()) + ")"


def expired(role_dir: Path, today: date) -> list[Path]:
    """The <role>/<YYYY-MM-DD> entries older than the retention window: by NAME first, then lstat, never a stat through
    the entry (#852 review: a tracked link's target is never read, so a target whose stat raises never aborts the
    push). A real folder or a symlink of any target (dangling, a file, a folder) is listed: the prune's _dest_refusal
    (folder=True) refuses and receipts every link; an entry lstat cannot read is listed for the same receipt."""
    lo = today - timedelta(days=RETENTION_DAYS - 1)
    out = []
    for p in role_dir.iterdir() if role_dir.is_dir() else []:
        try:
            if date.fromisoformat(p.name) >= lo:
                continue
        except ValueError:
            continue
        try:
            mode = p.lstat().st_mode
        except FileNotFoundError:
            continue
        except OSError:
            out.append(p)
            continue
        if st.S_ISDIR(mode) or st.S_ISLNK(mode):
            out.append(p)
    return out


# 736 item 3: every writer of the clone holds the mirror's own lock, so a git call to the remote that never ends would
# hold it, and every bounded publisher behind it would give up. Each call to the remote (fetch, push) is bounded here,
# and an SSH connection that stops answering is dropped by ssh itself.
GIT_NET_TIMEOUT_S = 60
SSH_BOUNDS = "-o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3"


def _git(clone: Path, *args, check=True, capture=True, text=True, input=None, timeout: float | None = None):
    """`git -C <clone> ...`. With `timeout` (a call to the remote), a call still running at it is killed and returns
    exit 124 with a `fatal:` line saying so (raised as CalledProcessError under `check`), never an exception of its
    own, so every caller reads it as the failed call it is."""
    env = dict(os.environ)
    env["GIT_LITERAL_PATHSPECS"] = "1"          # addendum 277 item 1: a planned path is a path, never a glob
    key = str(key_path())
    if os.path.isfile(key):
        env["GIT_SSH_COMMAND"] = f"ssh -i {key} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new {SSH_BOUNDS}"
    else:
        # Codex on #335: a url.<base>.insteadOf / pushInsteadOf rewrite can turn an HTTPS remote into SSH at push
        # time, past ssh_remote(). With no key file, any SSH transport git starts is REFUSED here, so a push can
        # never run on an agent or default identity; HTTPS is unaffected.
        env["GIT_SSH_COMMAND"] = REFUSE_SSH
    argv = ["git", "-C", str(clone), *args]
    # git stays in its caller's process group, so a publisher killed at its bound takes git and its transport with it
    # (run_publisher's killpg). At `timeout` git itself is killed; its transport (ssh, a remote helper) reads from git
    # and ends with it, and holds nothing of the mirror's lock (the lock's descriptor is never inherited).
    try:
        return subprocess.run(argv, check=check, env=env, text=text, capture_output=capture, input=input,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        said = f"fatal: git {args[0] if args else ''} timed out after {timeout:.0f}s (killed)"
        r = subprocess.CompletedProcess(argv, 124, "" if text else b"", said if text else said.encode())
        if check:
            raise subprocess.CalledProcessError(124, argv, r.stdout, r.stderr) from None
        return r


def _ensure_clone(clone: Path, remote: str) -> None:
    if not (clone / ".git").is_dir():
        clone.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "-b", BRANCH, str(clone)], check=True)
        _git(clone, "remote", "add", "origin", remote)
        _git(clone, "config", "user.name", c.setting("SP_EXPORTS_MIRROR_AUTHOR", "sp-exports-mirror"))
        _git(clone, "config", "user.email", "sp-exports-mirror@localhost")
    else:                                   # host.env's remote may have changed since the clone was made
        _git(clone, "remote", "set-url", "origin", remote, check=False)


def _sync_to_remote(clone: Path) -> str | None:
    """Start from the remote's tip (the other writer's pushes kept); a fresh repo has no tip. Returns None when the
    fetch reached the remote, else why it did not. ARCHITECT 2026-12-20, addendum 739 item 1(c): ""changed nothing"
    counts only when the fetch reached the remote; a fetch that fails is a failed publish and the entry stays
    pending." A failed fetch still leaves the clone at the last tip it fetched (as before), so a push that does go
    through is judged against that tip and the remote refuses it if it moved."""
    f = _git(clone, "fetch", "-q", "origin", check=False, timeout=GIT_NET_TIMEOUT_S)
    if _git(clone, "rev-parse", "--verify", "-q", f"origin/{BRANCH}", check=False).returncode == 0:
        _git(clone, "checkout", "-q", "-B", BRANCH, f"origin/{BRANCH}")
        _git(clone, "reset", "-q", "--hard", f"origin/{BRANCH}")
    if f.returncode == 0:
        return None
    lines = [x.strip() for x in (f.stderr or "").splitlines() if x.strip()]
    said = next((x for x in lines if x.startswith("fatal:")), lines[-1] if lines else "")      # git's own reason
    return f"fetch failed (exit {f.returncode}): " + c.redact(said)[-160:]


def _unpushed(clone: Path) -> int:
    """Local commits the remote does not have (all of them when the remote has no branch yet)."""
    if _git(clone, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
        return 0                            # unborn branch: nothing committed locally
    if _git(clone, "rev-parse", "--verify", "-q", f"origin/{BRANCH}", check=False).returncode != 0:
        return int(_git(clone, "rev-list", "--count", "HEAD").stdout.strip() or 0)
    return int(_git(clone, "rev-list", "--count", f"origin/{BRANCH}..HEAD").stdout.strip() or 0)


class _Gitlinks(frozenset):
    """The submodule entries as NFC paths (a frozenset, as before) plus `inodes`: the (st_dev, st_ino) of each one's
    checkout folder that exists as a real folder (#851 R2-3, ARCHITECT, addendum 381 item 3(v): "match submodules by
    `(st_dev, st_ino)` of their checkout folder, keeping the text check for a gitlink with no folder"). On a
    case-insensitive clone (the macOS laptop) `bulletins/nfl` IS a gitlink `bulletins/NFL`'s folder, which the text
    check alone never sees."""

    def __new__(cls, paths=(), inodes=frozenset()):
        self = super().__new__(cls, paths)
        self.inodes = frozenset(inodes)
        return self


def _is_gitlink_folder(gitlinks: frozenset[str], mode_st) -> bool:
    """True when an lstat result is a real folder that is a submodule's checkout folder, by its (st_dev, st_ino)."""
    return st.S_ISDIR(mode_st.st_mode) and (mode_st.st_dev, mode_st.st_ino) in getattr(gitlinks, "inodes", ())


def _gitlinks(clone: Path, role: str | None = None) -> frozenset[str]:
    """The submodule entries (gitlinks, mode 160000) the clone's index holds at or under <role>/ (no role: anywhere in
    the index), as NFC paths: git checks one out as an empty REAL folder, so an lstat never sees it (review of #847's
    round-1 fix). With each one's checkout folder by (st_dev, st_ino) on `.inodes` (#851 R2-3): lstat'ed, never
    followed, and only when it is a real folder (a gitlink with no folder is matched by its text alone)."""
    out = _git(clone, "ls-files", "-s", "-z", *(("--", role) if role else ()), text=False).stdout
    paths = [unicodedata.normalize("NFC", os.fsdecode(e.split(b"\t", 1)[1]))
             for e in out.split(b"\0") if e.startswith(b"160000 ") and b"\t" in e]
    inodes = set()
    for rel in paths:
        try:
            got = (clone / rel).lstat()
        except OSError:
            continue
        if st.S_ISDIR(got.st_mode):
            inodes.add((got.st_dev, got.st_ino))
    return _Gitlinks(paths, inodes)


def _dest_refusal(clone: Path, dest: str, gitlinks: frozenset[str] = frozenset(), folder: bool = False) -> str | None:
    """None when <clone>/<dest> may be read and written as a plain file; else why not (Codex on #847). Every component
    from <role>/ down to the file is lstat'ed, never followed: a symlink anywhere on the path (the mirror's own tree
    may track one, and a relative or absolute link would carry the write out of the clone), a component above the
    file that is not a folder, or a file that is not a regular file is refused. A component the index holds as a
    submodule (one of `gitlinks`, from _gitlinks) is refused before its lstat: its checkout is an empty real folder,
    and a write into it is one git never carries. A component that does not exist ends the walk: everything below
    it is made by mkdir as real folders under real folders. folder=True (the prune's expired <role>/<date>/, #852): the
    last component must be a real folder too, else "destination path has a non-folder"."""
    parts = Path(dest).parts
    p = clone
    for i, part in enumerate(parts):
        p = p / part
        if unicodedata.normalize("NFC", "/".join(parts[:i + 1])) in gitlinks:
            return "destination path has a submodule"
        try:
            got = p.lstat()
        except FileNotFoundError:
            return None
        except OSError as e:
            return f"destination unreadable: {e.__class__.__name__}"
        mode = got.st_mode
        if _is_gitlink_folder(gitlinks, got):           # #851 R2-3: the same folder under another casing
            return "destination path has a submodule"
        if st.S_ISLNK(mode):
            return "destination path has a symlink"
        if (i < len(parts) - 1 or folder) and not st.S_ISDIR(mode):
            return "destination path has a non-folder"
        if i == len(parts) - 1 and not folder and not st.S_ISREG(mode):
            return "destination not a regular file"
    return None


def _nfc(rel: str) -> str:
    return unicodedata.normalize("NFC", rel)


def _real_path(clone: Path, rel: str, gitlinks: frozenset[str], last_is_dir: bool) -> bool:
    """True when every component of <clone>/<rel> above the last is a REAL folder (lstat'ed, never followed) that the
    index does not hold as a submodule, and the last is a real folder (last_is_dir) or something that is not a folder
    (a file to stage). Git refuses a pathspec beyond a symlink or inside a submodule (exit 128, the whole push lost),
    and main's whole-tree add never carried a path there either: such a path is never staged (addendum 277 item 1)."""
    parts = Path(rel).parts
    p = clone
    for i, part in enumerate(parts):
        p = p / part
        if _nfc("/".join(parts[:i + 1])) in gitlinks:
            return False
        try:
            got = p.lstat()
        except OSError:
            return False
        if _is_gitlink_folder(gitlinks, got):           # #851 R2-3: never a pathspec inside a case-folded submodule
            return False
        mode = got.st_mode
        if (i < len(parts) - 1 or last_is_dir) and not st.S_ISDIR(mode):
            return False
        if i == len(parts) - 1 and not last_is_dir and st.S_ISDIR(mode):
            return False
    return True


def _pathspec_input(clone: Path, paths: list[str]) -> bytes:
    """The NUL-separated pathspec file git reads from stdin (`--pathspec-from-file=- --pathspec-file-nul`): any number
    of paths, any bytes in a name, no command-line limit. A git that precomposes Unicode (macOS's default) matches the
    names it reads from disk in NFC, so the paths are sent in NFC there."""
    pre = _git(clone, "config", "--bool", "core.precomposeunicode", check=False).stdout.strip() == "true"
    return b"\0".join(os.fsencode(_nfc(p) if pre else p) for p in paths)


def _stage(clone: Path, paths: list[str], ignore_errors: bool = False) -> subprocess.CompletedProcess | None:
    """`git add` of exactly these paths, nothing else (addendum 277 item 1: "the add limited to planned paths").
    `--force`: the list IS the plan, so no ignore rule vetoes a path in it (review of the fix: a stray untracked
    .gitignore, or a .git/info/exclude entry, made git's add exit 1 on a planned path, and a stray is never deleted,
    so every later push would abort). It changes nothing else git checks: core.protectNTFS still refuses a path."""
    if not paths:
        return None
    return _git(clone, "add", "--force", *(("--ignore-errors",) if ignore_errors else ()), "--pathspec-from-file=-",
                "--pathspec-file-nul", check=not ignore_errors, text=False, input=_pathspec_input(clone, paths))


def _tracked(clone: Path, rel: str) -> list[str]:
    """The paths the index holds at or under <rel>."""
    out = _git(clone, "ls-files", "-z", "--", rel, text=False).stdout
    return [os.fsdecode(q) for q in out.split(b"\0") if q]


def _untracked(clone: Path) -> list[str]:
    """Every file in the working clone the index does not hold, after the push staged its plan: a leftover of a killed
    run, a file another writer dropped there. Never staged, never deleted; the receipt names each (addendum 277 item
    1: "untracked-and-skipped"). Git never lists a file inside a submodule's folder here."""
    out = _git(clone, "ls-files", "--others", "-z", text=False).stdout
    return sorted(_shown(os.fsdecode(q)) for q in out.split(b"\0") if q)


def untracked_line(untracked: list[str], shown: int = 5) -> str:
    """The console's segment: "untracked-and-skipped 2 (host/stray.md, stray.txt)", the first `shown` paths, the rest
    counted; a control character (a newline in a name) printed escaped, so the receipt stays one line."""
    def one(rel: str) -> str:
        return "".join(ch if ch.isprintable() else repr(ch)[1:-1] for ch in rel)
    more = f", +{len(untracked) - shown} more" if len(untracked) > shown else ""
    return f"untracked-and-skipped {len(untracked)} (" + ", ".join(one(u) for u in untracked[:shown]) + more + ")"


def _refused_by_git(clone: Path, role: str, carried: list[str], gitlinks: frozenset[str] = frozenset()) -> list[str]:
    """Git decides which paths under <role>/bulletins/ it carries (review of the kept subtree's PR): `add
    --force --ignore-errors` of exactly the bulletins this push carries (`carried`: clone-relative
    <role>/bulletins/<rel>, each one past _dest_refusal; addendum 277 item 1, never the folder as a whole; no ignore
    rule vetoes one, _stage) stages every one git accepts and refuses the rest (with core.protectNTFS, git's default,
    `.git`'s other spellings GIT~1, `.git.` and `.git ` among them), so a carried path not in the index afterwards is
    one git refused. Each is removed from the working clone (it is this
    push's own planned copy, so it never sits there as an untracked leftover), with only the folders its unlink emptied
    (deepest first, never <role>/bulletins/ itself); nothing else under <role>/bulletins/ is read, walked or removed
    (the mirror deletes nothing it did not plan). Returns their paths under <role>/ (bulletins/<rel>, the plan's form).
    Bytes throughout: a name that is not UTF-8 never breaks the read. Names are compared in NFC on both sides, so a git
    that precomposes Unicode (macOS's default) never reads a decomposed name on disk as refused. Never run unless
    <role>/ and <role>/bulletins/ are both real folders and neither is a submodule (Codex on #847: a tracked symlink
    there would carry git's check out of the clone; review of its fix: a pathspec inside a submodule makes git's add
    exit 128 and abort the push)."""
    sub = clone / role / BULLETINS
    if not carried or {role, f"{role}/{BULLETINS}"} & gitlinks:
        return []
    for p in (clone / role, sub):
        try:
            if not st.S_ISDIR(p.lstat().st_mode):
                return []
        except OSError:
            return []
    r = _stage(clone, carried, ignore_errors=True)
    if r.returncode not in (0, 1):                  # 1 = some path refused; anything else is not a path's fault
        raise subprocess.CalledProcessError(r.returncode, r.args, r.stdout, r.stderr)
    indexed = {_nfc(q) for q in _tracked(clone, f"{role}/{BULLETINS}")}
    refused, emptied = [], set()
    for rel in carried:
        if _nfc(rel) in indexed:
            continue
        p = clone / rel
        if p.is_file() and not p.is_symlink():
            p.unlink()
            emptied.add(p.parent)
        refused.append(rel[len(role) + 1:])
    for d in sorted(emptied, key=lambda q: len(q.parts), reverse=True):
        while d != sub and d.is_dir() and not d.is_symlink() and not os.listdir(d):
            os.rmdir(d)                                   # the refused file's now-empty folder, and its emptied parents
            d = d.parent
    return sorted(refused)


def push(role: str, exports: Path, label: str, remote: str, clone: Path, today: date | None = None,
         attempts: int = 3, carried: dict | None = None) -> dict:
    today = today or _today()
    files, linked = top_level_files(exports)                     # 642 item 3 Q6: a top-level link is never followed
    bp = bulletin_plan(exports, role)                             # addendum 250 item 4: the kept subtree
    if carried:                                                   # 736 item 3: a pending entry's push carries the skips
        linked = sorted(linked + [tuple(x) for x in carried.get("top_level_skipped") or []])   # its snapshot found
        bp = {"kept": bp["kept"], "skipped": list(bp["skipped"]) + [tuple(x) for x in carried.get("skipped") or []]}
    late: list[tuple[str, str]] = []                              # the push's own skips, per attempt
    top: list[tuple[str, str]] = []                               # #852: the top-level rule's skips, per attempt
    tools: list[tuple[str, str]] = []                             # #858: the tools copy's skips, per attempt

    def _extra() -> dict:                                         # receipted whenever anything was left out
        skipped = [(_shown(rel), why) for rel, why in bp["skipped"] + late]
        return {**({"skipped": skipped} if skipped else {}),
                **({"top_level_skipped": [(_shown(rel), why) for rel, why in top]} if top else {}),
                **({"tools_skipped": list(tools)} if tools else {}),
                **({"untracked_skipped": untracked} if untracked else {})}
    _ensure_clone(clone, remote)
    untracked: list[str] = []
    last_why = "no attempt"
    for attempt in range(1, attempts + 1):
        fetch_err = _sync_to_remote(clone)
        pl = plan(files, role, today)
        copied, late, top, tools, fresh, planned, carried = 0, [], list(linked), [], set(), [], []
        gl = _gitlinks(clone)                                     # review of #847's round 1: submodules, by the index
        for dest, name in {**pl["dated"], **pl["latest"]}.items():
            why = _dest_refusal(clone, dest, gl)                  # #852: never through a tracked link or into a
            if why:                                               # submodule at <role>, <role>/latest, <role>/<date>
                top.append((dest[len(role) + 1:], why))
                continue
            src, dst = exports / name, clone / dest
            data, why = _read_planned(exports, src)               # 642 item 3 Q6: never through a link swapped in
            if why:                                               # after the selection (the bulletins' own read)
                top.append((dest[len(role) + 1:], why))
                continue
            planned.append(dest)                                  # addendum 277 item 1: staged by name, nothing else
            if dst.exists() and dst.read_bytes() == data:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            copied += 1
        for dest, src in bp["kept"].items():                      # one bad bulletin is local to that file
            dst = clone / dest
            why = _dest_refusal(clone, dest, gl)                  # Codex on #847: never through a tracked link
            if why:
                late.append((dest[len(role) + 1:], why))
                continue
            data, why = _read_planned(exports, src)               # read whole first: never a half-written copy
            if why:                                               # #851 R2-2: swapped, unreadable or gone since
                late.append((dest[len(role) + 1:], why))          # the plan
                continue
            carried.append(dest)
            if dst.is_file() and dst.read_bytes() == data:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            copied += 1
            fresh.add(dest)
        # The planned deletions go through git on TRACKED paths only (addendum 277 item 1: the mirror deletes nothing
        # it did not plan): an untracked file in latest/ or in an expired dated folder is left on disk and receipted.
        # #852: never through a link (a linked <role>/ or <role>/latest/ is never read; a linked expired folder is
        # skipped), never a submodule (a gitlink is never removed): each skip receipted on top_level_skipped.
        pruned = []

        def _rm(paths: list[str]) -> bool:                        # tracked paths only, gitlinks never among them
            subs = [q for q in paths if _nfc(q) in gl]
            top.extend((q[len(role) + 1:], "destination path has a submodule") for q in subs)
            gone = [q for q in paths if _nfc(q) not in gl]
            if gone:
                _git(clone, "rm", "-q", "-f", "--pathspec-from-file=-", "--pathspec-file-nul", text=False,
                     input=_pathspec_input(clone, gone))
            return bool(gone)
        if _real_path(clone, role, gl, last_is_dir=True):
            if _real_path(clone, f"{role}/latest", gl, last_is_dir=True):     # latest/ is rewritten each push
                want = {_nfc(d) for d in pl["latest"]}
                _rm([q for q in _tracked(clone, f"{role}/latest") if _nfc(q) not in want])
            for p in sorted(expired(clone / role, today)):
                rel = f"{role}/{p.name}"
                why = _dest_refusal(clone, rel, gl, folder=True)
                if why:
                    top.append((p.name, why))
                    continue
                if _rm(_tracked(clone, rel)):
                    pruned.append(p.name)
        for src, rel in ((HERE / "compare_exports.py", "tools/compare_exports.py"),
                         (WORKFLOW_SRC, ".github/workflows/compare.yml")):
            why = _dest_refusal(clone, rel, gl)                   # #858 (282 item 3): never through a tracked link or
            if why:                                               # into a submodule at tools/, .github/, .github/workflows/
                tools.append((rel, why))                          # or the file itself: skipped, receipted, never staged
                continue
            dest = clone / rel
            if src.exists() and (not dest.exists() or dest.read_bytes() != src.read_bytes()):
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
            if os.path.lexists(dest):
                planned.append(rel)
        for rel in _refused_by_git(clone, role, carried, gl):     # git decides; removed from the clone
            late.append((rel, "git refused the path"))
            if f"{role}/{rel}" in fresh:
                copied -= 1
        _stage(clone, [q for q in planned if _real_path(clone, q, gl, last_is_dir=False)])
        untracked = _untracked(clone)                             # never staged, never deleted: receipted
        staged = _git(clone, "diff", "--cached", "--quiet", check=False).returncode != 0
        # ARCHITECT 2026-10-03 (host first push): "changed" is judged against the REMOTE's tip, not
        # the local HEAD — a commit left by a push that failed (remote set before the key worked)
        # is not on an empty remote, and must not read as "nothing changed".
        unpushed = _unpushed(clone)
        if not staged and not unpushed:
            if fetch_err:                 # 739 item 1(c): judged against a tip that was not read now: not published
                last_why = fetch_err
                continue
            return {"role": role, "pushed": False, "copied": 0, "pruned": pruned, "why": "nothing changed", **_extra()}
        if staged:
            _git(clone, "commit", "-q", "-m", f"{role}: {label} · {copied} file(s) · pruned {len(pruned)}")
        r = _git(clone, "push", "-q", "origin", f"HEAD:{BRANCH}", check=False, timeout=GIT_NET_TIMEOUT_S)
        if r.returncode == 0:
            sha = _git(clone, "rev-parse", "HEAD").stdout.strip()
            return {"role": role, "pushed": True, "copied": copied, "pruned": pruned, "sha": sha,
                    "attempt": attempt, "unpushed_before": unpushed, **_extra()}
        last_why = f"push rejected {attempts}x: {(r.stderr or '').strip()[-200:]}"
    if last_why.startswith("fetch failed"):           # the last attempt's fetch failed and nothing was to commit
        last_why = (f"fetch failed {attempts}x, so \"nothing changed\" was not read from the remote "
                    + last_why[len("fetch failed "):])
    return {"role": role, "pushed": False, "copied": copied, "pruned": pruned, "why": last_why, **_extra()}


def squash(remote: str, clone: Path) -> dict:
    """Weekly: the current tree as ONE orphan commit, force-pushed (the repo stays small). The commit is the index as
    the sync left it, the remote tip's tree exactly (`reset --hard`; `checkout --orphan` keeps the index), never a
    whole-tree add (addendum 277 item 1): an untracked file in the clone is not in it, is left on disk, and the result
    names it (`untracked_skipped`)."""
    _ensure_clone(clone, remote)
    _sync_to_remote(clone)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    untracked = _untracked(clone)
    _git(clone, "checkout", "-q", "--orphan", "squash-tmp")
    _git(clone, "commit", "-q", "-m", f"weekly squash {stamp} (history before this date dropped; files kept)")
    _git(clone, "branch", "-q", "-M", BRANCH)
    r = _git(clone, "push", "-q", "--force", "origin", f"{BRANCH}:{BRANCH}", check=False,
             timeout=GIT_NET_TIMEOUT_S)
    return {"squashed": r.returncode == 0, "why": (r.stderr or "").strip()[-200:] if r.returncode else None,
            **({"untracked_skipped": untracked} if untracked else {})}


# ------------------------------------------------------------------------------- THE PENDING QUEUE (736 item 3) --
# ARCHITECT 2026-12-20, addendum 736 item 3(b), the reviewer's criterion adopted: "1. ZERO NETWORK WAITS UNDER THE
# DATABASE LOCK, in a chain and in a closing run [...]; 2. what is to be published is snapshotted consistently under
# the lock, the publication is persisted as pending, and the push runs after the lock is released, under a lock of its
# own; 3. [...] pending files survive, the next successful push carries them, and a stale retry never replaces a newer
# file; 4. a timeout or a failed push is counted as a failure wherever exits are counted, never as a clean exit".
# 3(c): "The mirror's contents, retention and squash are as they are."
#
# AS BUILT. A SNAPSHOT (snapshot(); no network, taken by its caller under the DB lock) copies what a push plans out of
# exports/ (the top-level files of the retention window and the kept bulletins, each with its bytes and its mtime, read
# by _read_planned as the push reads them) into ONE PENDING ENTRY, <clone>-pending/q/<seq>-<pid>/, written beside the
# queue and renamed into it only once whole (its manifest.json last), so a killed snapshot leaves no entry. The skips
# the snapshot finds in exports/ (a link, an unreadable file) travel in its manifest and the push receipts them as its
# own. An unchanged file (the same size, mtime, ctime, inode and device as in the newest entry or the last published
# one) is a hard link to that entry's copy: an entry is never written after it is queued, so a link is the same bytes.
# THE PUBLISHER (publish(); `exports_mirror.py publish`) holds THE MIRROR's OWN LOCK (mirror_lock: a flock on
# <clone>.lock, never db_lock, which every writer of the clone takes: push, publish, install's push, the squash) and
# pushes the pending entries OLDEST FIRST, each by push(), with the entry as its exports/. An entry whose every dated
# and bulletin path the NEXT entry kept after it also writes is not pushed on its own (coalesce: pushing that entry
# leaves the mirror's tree exactly as pushing both in order would; latest/ is always the last push's). An entry leaves
# the queue only once a push of it, or of a later entry, was taken by the remote or changed nothing as read from the
# remote (a fetch that failed reads nothing: 739 item 1(c), _sync_to_remote); a snapshot drops at once every older
# entry a newer one supersedes, so the queue's disk is bounded (739 item 1(a), prune_superseded); a push that fails
# stops the pass and every entry from it on stays pending, so the next successful push carries them, oldest first: a
# stale entry is never pushed after a newer one. The publisher refuses to start while the DB lock is held by its caller
# or an ancestor (run_publisher and publish both: lock_held_by_caller).
PENDING_Q = "q"                     # the queue: one folder per pending entry, named <seq>-<pid> (oldest first)
PENDING_BASE = "base"               # the last published entry, kept only as the hard-link base of the next snapshot
PENDING_ASIDE = "aside"             # an entry the publisher cannot read (no manifest, another role): kept, receipted
PENDING_NOTIFIED = "notified"       # one empty file per entry whose failure was notified (once per publication)
ENTRY_FILES = "exports"             # an entry's copy of exports/ (push() reads it as its exports/)
MANIFEST = "manifest.json"          # an entry's record, written last: an entry without it is not an entry
PUBLISH_TIMEOUT_S = 90              # the publisher's bound (F2.5's 90 s per push), its whole process group killed at it
PUBLISH_DRAIN_S = 10                # after the kill at the bound, the wait for the child's last output
MIRROR_LOCK_WAIT_S = 60             # the publisher's wait for the mirror's lock, inside its bound
SQUASH_LOCK_WAIT_S = 600            # the weekly squash's wait for the mirror's lock
SNAPSHOT_LOCK_WAIT_S = 600          # `push` by hand: its wait for the DB lock its snapshot is taken under
TMP_STALE_S = 3600                  # a half-written entry folder (a killed snapshot) is removed after an hour
RESULT_PREFIX = "EXPORTS-MIRROR-PUBLISH "    # the publisher's one machine line (its parent reads it)


def clone_dir() -> Path:
    return Path(c.setting("SP_EXPORTS_MIRROR_DIR") or c.REPO / "logs" / "exports-mirror")


def pending_root(clone: Path | None = None) -> Path:
    """<clone>-pending, beside the working clone: never /tmp (the units run with PrivateTmp, which is gone when the
    unit stops), never inside the clone (git would see it)."""
    clone = clone or clone_dir()
    return clone.with_name(clone.name + "-pending")


def mirror_lock_path(clone: Path | None = None) -> Path:
    clone = clone or clone_dir()
    return clone.with_name(clone.name + ".lock")


@contextmanager
def mirror_lock(clone: Path, wait_s: float):
    """THE MIRROR's OWN LOCK (736 item 3(b)2): an exclusive flock on <clone>.lock, polled each second until `wait_s`
    (TimeoutError then). Never db_lock and never its process lock: a publisher holds no DB lock, and the DB lock's
    holders never wait on this one. Its fd is close-on-exec, so a git child never holds it after its parent is gone."""
    p = mirror_lock_path(clone)
    p.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max(0.0, wait_s)
    with open(p, "a+") as f:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"the mirror's lock {p} was held past {wait_s:.0f}s") from None
                time.sleep(min(1.0, left))
        try:
            yield p
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _entries(root: Path) -> list[Path]:
    q = root / PENDING_Q
    return sorted((p for p in q.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name) \
        if q.is_dir() else []


def pending_ids(root: Path | None = None) -> list[str]:
    """The entries waiting, oldest first (no network)."""
    return [p.name for p in _entries(root or pending_root())]


def _read_manifest(entry: Path) -> dict | None:
    try:
        m = json.loads((entry / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return m if isinstance(m, dict) and isinstance(m.get("top"), dict) and isinstance(m.get("bulletins"), dict) \
        else None


def _seq_of(name: str) -> int:
    try:
        return int(name.split("-", 1)[0])
    except ValueError:
        return 0


def _next_seq(root: Path) -> int:
    """Oldest first is the order taken: the clock's nanoseconds, never below the last entry's (a clock stepped back
    never puts a newer entry before an older one). Entries are taken under the DB lock, one at a time."""
    last = max([_seq_of(p.name) for p in _entries(root)]
               + [int((_read_manifest(root / PENDING_BASE) or {}).get("seq") or 0)], default=0)
    return max(time.time_ns(), last + 1)


def _sig(lst: os.stat_result) -> list[int]:
    return [lst.st_size, lst.st_mtime_ns, lst.st_ctime_ns, lst.st_ino, lst.st_dev]


def _fsync_dir(p: Path) -> None:
    try:
        fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _dedupe_base(root: Path) -> tuple[Path | None, dict]:
    """The entry an unchanged file is linked from: the newest pending one, else the last published one."""
    for e in reversed(_entries(root)):
        m = _read_manifest(e)
        if m is not None:
            return e, m
    b = root / PENDING_BASE
    m = _read_manifest(b)
    return (b, m) if m is not None else (None, {})


def _take(exports: Path, rel: str, dst: Path, base: Path | None,
          base_rec: dict | None) -> tuple[dict | None, str | None]:
    """One file into an entry: a hard link to the base entry's copy when the source is unchanged since that entry
    (its size, mtime, ctime, inode and device), else its bytes read as the push reads them (_read_planned) and
    written with the source's mtime. Returns (record, None) or (None, why the push would skip it)."""
    src = exports / rel
    try:
        lst = src.lstat()
    except OSError as e:
        return None, f"unreadable: {e.__class__.__name__}"
    sig = _sig(lst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if base is not None and base_rec and base_rec.get("sig") == sig:
        try:
            os.link(base / ENTRY_FILES / rel, dst)
            return {"sig": sig, "mtime_ns": lst.st_mtime_ns, "size": lst.st_size, "linked": True}, None
        except OSError:
            pass                                    # the base was published and replaced meanwhile: read it again
    data, why = _read_planned(exports, src)
    if why:
        return None, why
    with open(dst, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.utime(dst, ns=(lst.st_atime_ns, lst.st_mtime_ns))
    return {"sig": sig, "mtime_ns": lst.st_mtime_ns, "size": len(data), "linked": False}, None


def snapshot(exports: Path, role: str, label: str, root: Path | None = None, today: date | None = None,
             meta: dict | None = None) -> dict:
    """ONE PENDING ENTRY (736 item 3(b)2), local only: its caller holds the DB lock, so no writer is mid-write in
    exports/. Returns {"id", "files", "bulletins", "linked", "copied", "skipped"} once the entry is in the queue;
    raises (nothing queued, the half-written folder removed) when it cannot be written."""
    root = root or pending_root()
    today = today or _today()
    (root / PENDING_Q).mkdir(parents=True, exist_ok=True)
    for t in root.glob(".tmp-*"):                   # a killed snapshot's leftover, once it is an hour old
        try:
            if time.time() - t.lstat().st_mtime > TMP_STALE_S:
                shutil.rmtree(t, ignore_errors=True)
        except OSError:
            pass
    for t in [*root.glob(".gone-*"), *root.glob(".old-base-*")]:    # a removal cut short: already out of the queue
        shutil.rmtree(t, ignore_errors=True)
    seq = _next_seq(root)
    eid = f"{seq:020d}-{os.getpid()}"
    tmp = root / f".tmp-{eid}"
    lo = today - timedelta(days=RETENTION_DAYS - 1)
    files, linked = top_level_files(exports)
    bp = bulletin_plan(exports, role)
    base, base_m = _dedupe_base(root)
    man: dict = {"id": eid, "seq": seq, "role": role, "label": label,
                 "taken_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "meta": meta or {},
                 "top": {}, "bulletins": {}, "top_level_skipped": [list(x) for x in linked],
                 "skipped": [list(x) for x in bp["skipped"]]}
    tmp.mkdir(parents=True)
    try:
        for name, mt in sorted(files):
            if not name.endswith(SUFFIXES) or datetime.fromtimestamp(mt, tz=timezone.utc).date() < lo:
                continue                            # plan() never carries it: not taken
            rec, why = _take(exports, name, tmp / ENTRY_FILES / name, base, (base_m.get("top") or {}).get(name))
            if why:
                man["top_level_skipped"].append([name, why])
            else:
                man["top"][name] = rec
        for dest, src in sorted(bp["kept"].items()):
            rel = src.relative_to(exports).as_posix()
            rec, why = _take(exports, rel, tmp / ENTRY_FILES / rel, base, (base_m.get("bulletins") or {}).get(rel))
            if why:
                man["skipped"].append([rel, why])
            else:
                man["bulletins"][rel] = rec
        (tmp / ENTRY_FILES).mkdir(exist_ok=True)
        with open(tmp / MANIFEST, "w", encoding="utf-8") as f:
            json.dump(man, f)               # ASCII: a name that is not UTF-8 is kept as its escapes
            f.flush()
            os.fsync(f.fileno())
        _fsync_dir(tmp)
        os.rename(tmp, root / PENDING_Q / eid)
        _fsync_dir(root / PENDING_Q)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    recs = list(man["top"].values()) + list(man["bulletins"].values())
    dropped = prune_superseded(root, role, today)       # 739 item 1(a): the queue's disk is bounded
    return {"id": eid, "files": len(man["top"]), "bulletins": len(man["bulletins"]),
            "linked": sum(1 for r in recs if r["linked"]), "copied": sum(1 for r in recs if not r["linked"]),
            "skipped": len(man["top_level_skipped"]) + len(man["skipped"]), "superseded": dropped}


def _paths(man: dict, role: str, today: date) -> set[str]:
    """Every mirror path a push of this entry writes and a later push does not rewrite wholesale: its dated copies
    (the push's own plan, at the push's `today`) and its bulletins. latest/ is left out: the last push decides it."""
    pl = plan([(n, r["mtime_ns"] / 1e9) for n, r in man["top"].items()], role, today)
    return set(pl["dated"]) | {f"{role}/{rel}" for rel in man["bulletins"]}


def coalesce(entries: list[tuple[Path, dict]], role: str, today: date) -> list[tuple[Path, dict]]:
    """The entries to push, oldest first: an entry is left out when the NEXT entry kept after it writes every one of
    its paths (_paths). Pushing the rest in order leaves the mirror's tree exactly as pushing every entry in order
    would. The next KEPT entry, never any later one: the entry left out rides on the very next push, so every entry
    up to a push that the remote took was carried by it (publish retires them; entry_states reads them published)
    and every one up to a push that failed rode on that push. An entry whose path the next kept entry does not write
    (a file that left exports/ and came back later) is pushed itself, never retired by a push that did not carry it."""
    ps = [_paths(m, role, today) for _, m in entries]
    keep, nxt = [], None
    for i in range(len(entries) - 1, -1, -1):          # newest first: the newest is always kept
        if nxt is None or not ps[i] <= ps[nxt]:
            keep.append(entries[i])
            nxt = i
    return keep[::-1]


def _drop(root: Path, e: Path) -> None:
    """An entry leaves the queue whole: renamed out of q/ first (one step), then removed; a removal cut short leaves
    a `.gone-*` folder the next snapshot sweeps, never a half entry in the queue. Its notice marker goes with it."""
    gone = root / f".gone-{e.name}"
    try:
        os.rename(e, gone)
    except OSError:
        return
    shutil.rmtree(gone, ignore_errors=True)
    try:
        (root / PENDING_NOTIFIED / e.name).unlink()
    except OSError:
        pass


def _retire(root: Path, done: list[Path]) -> None:
    """Published: the older entries go FIRST, then the newest becomes the base of the next snapshot's links (the old
    base removed). In that order a stop anywhere leaves no entry in the queue older than one already on the remote:
    cut short before the swap, the newest is still queued and its next push changes nothing; never an older entry
    alone, which the next pass would push over the newer bytes (736 item 3(b)3)."""
    if not done:
        return
    newest = done[-1]
    for e in done[:-1]:
        _drop(root, e)
    _fsync_dir(root / PENDING_Q)
    old = root / f".old-base-{newest.name}"
    b = root / PENDING_BASE
    if b.exists():
        os.rename(b, old)
    os.rename(newest, b)
    _fsync_dir(root)
    _fsync_dir(root / PENDING_Q)
    shutil.rmtree(old, ignore_errors=True)
    try:
        (root / PENDING_NOTIFIED / newest.name).unlink()
    except OSError:
        pass


def _lock_of(root: Path) -> Path:
    """The mirror's lock file of the clone whose queue is `root` (<clone>-pending beside <clone>.lock)."""
    return root.with_name(root.name[:-len("-pending")] + ".lock") if root.name.endswith("-pending") else \
        root.with_name(root.name + ".lock")


def prune_superseded(root: Path, role: str, today: date) -> list[str]:
    """ARCHITECT 2026-12-20, addendum 739 item 1(a): "THE QUEUE's DISK COST IS BOUNDED AND STATED [...] An entry holds
    what differs from the entry before it, or links to it, never a full copy of the exports a step." Once a new entry
    is queued, every pending entry of this role that the NEXT entry kept after it supersedes (coalesce's rule: that
    entry writes every one of its dated and bulletin paths, so pushing it leaves the mirror's tree exactly as pushing
    both in order would) is dropped at once: its newest bytes are in that entry, by copy or by link, and ride on its
    push. So however long the remote is away, the queue holds the newest entry and only the older ones that carry a path
    the next kept entry does not write (a dated copy of an earlier UTC day than its rewrite, or a file that left
    exports/, even one that came back later). Only when the mirror's lock is FREE at that moment: never waited on (the
    caller holds the DB lock; a publisher holding the mirror's lock is pushing them anyway). Returns the ids dropped."""
    lock = _lock_of(root)
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        with open(lock, "a+") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return []
            try:
                good = []
                for e in _entries(root):
                    m = _read_manifest(e)
                    if m is not None and m.get("role") == role:
                        good.append((e, m))
                keep = {e.name for e, _ in coalesce(good, role, today)}
                gone = [e for e, _ in good if e.name not in keep]
                for e in gone:
                    _drop(root, e)
                return [e.name for e in gone]
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
    except OSError:
        return []


def clear_stale_git_locks(clone: Path) -> list[str]:
    """A git lock file left in the clone by a writer killed at its bound (git writes `index.lock`, `HEAD.lock`, a
    ref's `.lock` only while it runs). Called with the MIRROR's LOCK HELD, which every writer of the clone takes, so
    any lock file there now is a leftover: removed, and named on the result, so it never jams every later push."""
    g = clone / ".git"
    out = []
    if not g.is_dir():
        return out
    for p in sorted(g.rglob("*.lock")):
        try:
            if p.is_file() and not p.is_symlink():
                p.unlink()
                out.append(p.relative_to(clone).as_posix())
        except OSError:
            pass
    return out


def publish(role: str, remote: str, clone: Path, root: Path | None = None, today: date | None = None,
            attempts: int = 3, deadline: float | None = None) -> dict:
    """THE PUBLISHER's pass (736 item 3(b)2-3), its caller holding the mirror's lock and no DB lock. Pushes the pending
    entries oldest first (coalesce), each by push(); an entry leaves the queue once a push of it or of a later entry
    was taken or changed nothing; a push that fails stops the pass, and it and every later entry stay pending. New
    entries queued meanwhile are taken in the same pass while `deadline` (time.monotonic()) allows. Returns
    {"role", "published": [ids], "pending": [ids], "pushes": [push results], "aside": [[id, why]], "ok": bool} and,
    when a push failed, "failed_entry": the entry it pushed (every pending entry up to it rode on that push)."""
    root = root or pending_root(clone)
    today = today or _today()
    out: dict = {"role": role, "published": [], "pending": [], "pushes": [], "aside": [], "ok": True}
    stale = clear_stale_git_locks(clone)
    if stale:
        out["stale_git_locks"] = stale
    for _ in range(3):                                  # a later pass takes what was queued during the first
        good: list[tuple[Path, dict]] = []
        for e in _entries(root):
            m = _read_manifest(e)
            why = ("no readable manifest" if m is None else
                   f"role {m.get('role')!r}, this machine's is {role!r}" if m.get("role") != role else None)
            if why:                                     # never pushed, never deleted: set aside and receipted
                (root / PENDING_ASIDE).mkdir(parents=True, exist_ok=True)
                os.rename(e, root / PENDING_ASIDE / e.name)
                out["aside"].append([e.name, why])
                out["ok"] = False
                continue
            good.append((e, m))
        if not good:
            break
        failed = False
        keep = coalesce(good, role, today)
        for e, m in keep:
            if deadline is not None and time.monotonic() > deadline:
                out.update(ok=False, why="the bound came before every entry was pushed")
                failed = True
                break
            earlier = [x for x, _ in good if x.name < e.name and not any(x is k for k, _ in keep)]
            label = m.get("label") or "push"
            if earlier:
                label += f" (+{len(earlier)} earlier pending)"
            r = push(role, e / ENTRY_FILES, label, remote, clone, today=today, attempts=attempts, carried=m)
            r = {**r, "entry": e.name}
            out["pushes"].append(r)
            if r["pushed"] or r.get("why") == "nothing changed":
                done = [x for x, _ in good if x.name <= e.name and x.exists()]
                _retire(root, done)
                out["published"] += [x.name for x in done]
            else:               # every entry up to this one stays pending: its push carried their bytes and failed
                out.update(ok=False, why=r.get("why"), failed_entry=e.name)
                failed = True
                break
        if failed:
            break
    out["pending"] = pending_ids(root)
    return out


def run_publisher(label: str, timeout_s: float = PUBLISH_TIMEOUT_S) -> dict:
    """THE PARENT's SIDE (sp_run, closing): `exports_mirror.py publish` as a child in a session of its own, bounded
    at `timeout_s`, its whole process group (git and ssh with it) killed at the bound, so no orphan holds the clone.
    REFUSED, nothing started, while the DB lock is held by this thread or an ancestor (736 item 3(b)1).
    Returns {"exit": int|None, "tail": [...], "seconds", "result": the child's machine line or None, and
    "timed_out"/"bound_s" or "refused" when so}."""
    t0 = time.monotonic()
    if c.lock_held_by_caller():
        return {"exit": None, "refused": "the DB lock is held: the push waits for its release (736 item 3)",
                "tail": ["REFUSED: the DB lock is held by this run; the publication stays pending"], "seconds": 0.0,
                "result": None}
    argv = [sys.executable, str(HERE / "exports_mirror.py"), "publish", "--label", label]
    try:
        p = subprocess.Popen(argv, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             errors="replace", start_new_session=True)
    except OSError as e:
        return {"exit": None, "tail": [f"{type(e).__name__}: {e}"], "seconds": round(time.monotonic() - t0, 1),
                "result": None}
    try:
        out, _ = p.communicate(timeout=timeout_s)
        rc, timed_out = p.returncode, False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            out, _ = p.communicate(timeout=PUBLISH_DRAIN_S)
        except subprocess.TimeoutExpired:
            out = ""
        rc, timed_out = None, True
    except BaseException:               # an interrupt, a stop: the child is in a session of its own, so no signal
        try:                            # reaches it but this; no publisher outlives its parent holding the lock
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        raise
    lines = (out or "").strip().splitlines()
    result = None
    for ln in reversed(lines):
        if ln.startswith(RESULT_PREFIX):
            try:
                result = json.loads(ln[len(RESULT_PREFIX):])
            except ValueError:
                pass
            break
    shown = [c.redact(x) for x in lines if not x.startswith(RESULT_PREFIX)][-3:]
    r = {"exit": rc, "tail": shown, "seconds": round(time.monotonic() - t0, 1), "result": result}
    if timed_out:
        r.update(timed_out=True, bound_s=timeout_s, tail=shown + [f"timed out after {timeout_s:.0f}s: killed"])
    return r


def failure_what(rec: dict) -> str:
    """A failed publication in a few words, for its notice: "exit 1", "timed out after 90s", "refused (...)"."""
    return ("timed out after %ds" % rec["bound_s"] if rec.get("timed_out") else
            "refused (the DB lock was held)" if rec.get("refused") else f"exit {rec.get('exit')}")


def outcomes(rec: dict) -> dict:
    """736 item 3(b)4: "generated, notified and mirrored are receipted as three outcomes", on the mirror line: what
    this run QUEUED (its snapshots), whether the push MIRRORED it (pushed, failed, timed out, refused), and whether a
    failure was NOTIFIED (taken by a channel, not taken, notified before, being notified by another run, or none
    needed)."""
    n = rec.get("notified") or {}
    mirrored = ("pushed" if rec.get("exit") == 0 else
                "timed out after %ss" % rec.get("bound_s") if rec.get("timed_out") else
                "refused" if rec.get("refused") else
                "failed (exit %s)" % rec.get("exit") if rec.get("exit") is not None else "failed (not run)")
    notified = ("none needed" if rec.get("exit") == 0 else
                "taken (%s)" % n["took"] if n.get("took") else
                "notified before" if n.get("already") else
                "being notified by another run" if n.get("in_flight") else
                "none needed (this run's publications were pushed)" if n.get("own_pushed") else
                "none (this run queued nothing)" if n.get("none_queued") else
                "by the run whose later entry carries this run's" if n.get("carried") else
                "NOT taken" if "took" in n else "not sent")
    return {"generated": "%d queued" % len(rec.get("queued") or []), "mirrored": mirrored, "notified": notified}


def entry_states(root: Path, queued: list[str], published: list[str], pending: list[str],
                 failed_entry: str | None) -> dict:
    """Each publication a run queued, after a publisher's pass (local reads only): "published", its entry retired by
    a push the remote took or that changed nothing as read from it, in this pass or in another (out of the queue at or
    below the last published entry, `base`); "failed", KNOWN TO HAVE FAILED (739 item 2 Q3): still pending and at or
    below the entry whose push failed in this pass (pushed oldest first, every pending entry up to it rode on that
    push), or out of the queue above the last published entry and below that entry (pruned into a later entry, 739
    1(a), whose push carried its bytes), or set aside (never pushed); else "pending": still queued and not reached (the
    mirror's lock held, the bound, a refusal, a timeout with no result line, an earlier entry's push failing first), or
    out of the queue above the last published entry and not below a failed one (a later entry holds its bytes and is
    not yet pushed). A caller decides by its OWN entry's state, never by the pass's exit (which counts every entry the
    pass listed, other runs' with them)."""
    base_seq = int((_read_manifest(root / PENDING_BASE) or {}).get("seq") or 0)
    out = {}
    for e in queued:
        if e in published:
            out[e] = "published"
        elif e in pending:
            out[e] = "failed" if failed_entry and e <= failed_entry else "pending"
        elif (root / PENDING_ASIDE / e).exists():
            out[e] = "failed"
        else:           # out of the queue above base: pruned into the next entry queued after it (739 1(a)), which
            #             carries its bytes; below the entry whose push failed, it rode on that push
            out[e] = ("published" if _seq_of(e) <= base_seq else
                      "failed" if failed_entry and e < failed_entry else "pending")
    return out


def publication_failed(rec: dict | None) -> bool:
    """A publisher's outcome that is not a clean exit (736 item 3(b)4): any exit but 0, a timeout and a refusal
    included."""
    return rec is not None and rec.get("exit") != 0


def publish_after_lock(unit: str, run_id: str, label: str, queued: list[str], notify=None,
                       timeout_s: float = PUBLISH_TIMEOUT_S) -> dict | None:
    """THE MIRRORED OUTCOME (736 item 3(b)4), for a chain or a closing run once its DB lock is released: runs the
    publisher (run_publisher) and writes ONE receipt line, kind "mirror": the entries this run queued, the publisher's
    exit (null and `timed_out` at the bound), the entries published and still pending, and `left_queue`: those of
    this run's entries that left the queue before the pass (a later entry holds their bytes, 739 item 1(a), or another
    publication pushed them). A line whose exit is not 0 counts as failing (sp_receipts). A failure is notified ONCE
    PER PUBLICATION, by the run that queued it: `notify(text, what)` (the caller's own channel, returning a dict with
    `took`; `what` the failure's short form, "exit 1", "timed out after 90s") is called only when an entry of THIS
    run's that did not go out (entry_states, on the line as `states`) has never been notified, and an entry is marked
    only when a channel took it; another run's entry that failed in the same pass is that run's to notify. Two runs
    holding one entry send one notice (_claim_notice). Mirror off (no SP_EXPORTS_MIRROR_REMOTE): nothing, None.
    Never raises; never changes its caller's exit."""
    try:
        if not c.setting("SP_EXPORTS_MIRROR_REMOTE"):
            return None
        r = run_publisher(label, timeout_s)
        res = r.get("result") or {}
        root = pending_root()
        pend = res.get("pending") if isinstance(res.get("pending"), list) else pending_ids(root)
        rec = {"kind": "mirror", "unit": unit, "run_id": run_id, "queued": list(queued), "exit": r["exit"],
               "tail": r["tail"], "seconds": r["seconds"], "published": res.get("published") or [],
               "pending": pend}
        left = [e for e in queued if e not in rec["published"] and e not in pend
                and not (root / PENDING_ASIDE / e).exists()]
        if left:                # left the queue before this pass: a later entry holds their bytes (pruned, 739 1(a)),
            rec["left_queue"] = left    # or another publication pushed them

        for k in ("timed_out", "bound_s", "refused"):
            if k in r:
                rec[k] = r[k]
        if res.get("aside"):
            rec["aside"] = res["aside"]
        if res.get("failed_entry"):
            rec["failed_entry"] = res["failed_entry"]
        rec["states"] = entry_states(root, rec["queued"], rec["published"], pend, res.get("failed_entry"))
        if publication_failed(rec):
            # Notified once per publication, by the run that queued it: this run's own entries that did not go out
            # (another run's entry that failed in this pass is that run's to notify, by its own publisher).
            mine = [e for e in rec["queued"] if rec["states"][e] != "published"]
            held = [e for e in mine if e in pend or (root / PENDING_ASIDE / e).exists()]    # still here to mark
            fresh = [e for e in held if not (root / PENDING_NOTIFIED / e).exists()]
            claims, busy = {}, []           # one run at a time notifies an entry (_claim_notice)
            for e in (fresh if notify is not None else []):
                h = _claim_notice(root, e)
                if h is None:
                    busy.append(e)
                elif (root / PENDING_NOTIFIED / e).exists():    # notified meanwhile, read again under the claim
                    _release(h)
                else:
                    claims[e] = h
            if notify is not None:
                fresh = [e for e in fresh if e in claims]
            what = failure_what(rec)
            if not rec["queued"]:
                rec["notified"] = {"took": None, "none_queued": True}
            elif not mine:
                rec["notified"] = {"took": None, "own_pushed": True}
            elif not held:          # pruned: a later entry holds their bytes, and its run notifies its own
                rec["notified"] = {"took": None, "carried": True}
            try:                    # the claims are held until the markers are written, whatever the notice did
                if fresh and notify is not None:
                    text = (f"exports mirror push FAILED ({what}) · {len(pend)} publication(s) pending, the oldest "
                            f"{_taken_at(root, pend[0]) if pend else '?'} · the next push from this machine carries "
                            f"them · {unit} {run_id}")
                    try:
                        n = notify(text, what) or {}
                    except Exception as e:  # noqa: BLE001 - a notice that raised is receipted as not taken
                        n = {"took": None, "error": type(e).__name__}
                    rec["notified"] = {k: n.get(k) for k in ("took", "error", "cut_at_bound_s") if k in n}
                    if n.get("took"):
                        (root / PENDING_NOTIFIED).mkdir(parents=True, exist_ok=True)
                        for e in fresh:
                            (root / PENDING_NOTIFIED / e).touch()
                elif busy:          # another run is sending this run's notice now: its own line says if one took it
                    rec["notified"] = {"took": None,
                                       "in_flight": "another run is notifying this run's pending publications"}
                elif not fresh and held:
                    rec["notified"] = {"took": None,
                                       "already": "this run's pending publications were notified before"}
            finally:
                for h in claims.values():
                    _release(h)
        rec["outcomes"] = outcomes(rec)
        c.append_receipt(rec)
        print(f"· exports mirror: " + ("pushed" if rec["exit"] == 0 else "NOT pushed")
              + f" · published {len(rec['published'])} · pending {len(rec['pending'])}"
              + (f" · {' | '.join(rec['tail'][-1:])}" if rec["exit"] != 0 and rec["tail"] else ""), flush=True)
        return rec
    except Exception as e:  # noqa: BLE001 - never fails its caller
        rec = {"kind": "mirror", "unit": unit, "run_id": run_id, "queued": list(queued), "exit": None,
               "error": c.redact(f"{type(e).__name__}: {e}")[:300]}
        if notify is not None:              # no marker can be read here: notified for this run, as a failure is
            try:
                n = notify(f"exports mirror push FAILED (the publisher could not be run: {type(e).__name__}) · "
                           f"{unit} {run_id}", f"the publisher could not be run: {type(e).__name__}") or {}
            except Exception as e2:  # noqa: BLE001
                n = {"took": None, "error": type(e2).__name__}
            rec["notified"] = {k: n.get(k) for k in ("took", "error", "cut_at_bound_s") if k in n}
        rec["outcomes"] = outcomes(rec)
        try:
            c.append_receipt(rec)
        except Exception:  # noqa: BLE001
            pass
        print(f"· exports mirror: NOT pushed ({type(e).__name__})", flush=True)
        return rec


def _claim_notice(root: Path, eid: str):
    """THE NOTICE's CLAIM (#1327 review): one run at a time sends an entry's failure notice. Two runs whose jobs hold
    the same entry (a watch tick and a closing run by hand, both reading the closings' written-down publications)
    each ran the publisher, which the mirror's lock serializes but releases before the notice, and each read no
    marker while the other was still sending: two pages for one publication. The claim is a flock on the entry's own
    folder (in the queue, or set aside), taken WITHOUT WAITING (no notice waits on another's: publish_guard_s()
    reserves one notice's bound) and held until the marker is written: the open folder's fd, or None while another
    run holds it. The OS drops it with its process and the run releases it once its notice is sent, taken or not, so
    it is never a stale reservation (the marker alone says notified), and it leaves with its entry. An entry not on
    disk here (out of the queue meanwhile): True, its notice sent unclaimed, as before."""
    for where in (PENDING_Q, PENDING_ASIDE):
        try:
            fd = os.open(root / where / eid, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
        except OSError:
            os.close(fd)
            return True
        return fd
    return True


def _release(claim) -> None:
    if claim is not True and claim is not None:
        os.close(claim)                         # closing the folder's fd drops its flock


def _taken_at(root: Path, eid: str) -> str:
    m = _read_manifest(root / PENDING_Q / eid) or {}
    return m.get("taken_at") or "?"


def snapshot_here(label: str, role: str, meta: dict | None = None) -> dict:
    """A snapshot of this checkout's exports/ into this machine's queue (the callers' one call: sp_run, closing)."""
    return snapshot(c.REPO / "exports", role, label, pending_root(), meta=meta)


def keygen(key: str) -> int:
    parent = Path(key).parent
    if not os.path.exists(key) and not os.access(parent if parent.exists() else parent.parent, os.W_OK):
        print(f"REFUSED: {parent} is not writable by {os.environ.get('USER') or 'this user'}. Either\n"
              f"  (a) generate it where you can write and point the mirror at it:\n"
              f"        exports_mirror.py keygen --key ~/.ssh/sp_exports_deploy_key\n"
              f"        then set SP_EXPORTS_MIRROR_KEY=~/.ssh/sp_exports_deploy_key in host.env\n"
              f"        (unset, the mirror already falls back to that path), or\n"
              f"  (b) the root step, keeping {key}:\n"
              f"        sudo ssh-keygen -q -t ed25519 -N '' -C 'sp-exports-mirror (push-only)' -f {key}\n"
              f"        sudo chown sp:sp {key} {key}.pub && sudo chmod 600 {key}")
        return 2
    if os.path.exists(key):
        print(f"exists: {key} (not regenerated). PUBLIC half:")
    else:
        Path(key).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "sp-exports-mirror (push-only)",
                        "-f", key], check=True)
        os.chmod(key, 0o600)
        print(f"created {key}. Add this PUBLIC half as a deploy key WITH write access on "
              "Sports-Predictor-exports (Settings → Deploy keys):")
    print(Path(key + ".pub").read_text().strip())
    return 0


def _push_line(role: str, r: dict | None, out: dict | None = None) -> str:
    """The console line a push prints, unchanged (the last push of the pass); a pass with no push says why."""
    if r is None:
        return (f"EXPORTS-MIRROR {role}: nothing pending" if out is not None and not out.get("aside") else
                f"EXPORTS-MIRROR {role}: not pushed — " + (out or {}).get("why", "?"))
    line = (f"EXPORTS-MIRROR {r['role']}: " + (f"pushed {r['copied']} file(s) @ {r['sha'][:8]} (attempt {r['attempt']})"
                                              + (f" · incl. {r['unpushed_before']} earlier unpushed commit(s)"
                                                 if r.get("unpushed_before") else "")
                                              if r["pushed"] else f"not pushed — {r['why']}")
            + (f" · pruned {r['pruned']}" if r["pruned"] else "")
            + (f" · {skipped_line(r['skipped'])}" if r.get("skipped") else "")
            + (f" · {skipped_line(r['top_level_skipped'], 'top-level')}" if r.get("top_level_skipped") else "")
            + (f" · {skipped_line(r['tools_skipped'], 'tools')}" if r.get("tools_skipped") else "")
            + (f" · {untracked_line(r['untracked_skipped'])}" if r.get("untracked_skipped") else ""))
    return line


def _publish_cli(role: str, remote: str, clone: Path, within_s: float) -> int:
    """`publish` (and the second half of `push`): the mirror's lock, then one pass (publish), its lines and exit:
    0 when every entry the pass listed was published (or none was pending), 1 otherwise (a failed push, the bound
    reached first, a lock that stayed held, an entry set aside). A timed-out child is its parent's to count."""
    t0 = time.monotonic()
    if c.lock_held_by_caller():                     # 736 item 3(b)1: never a network call under the DB lock
        print("REFUSED: the DB lock is held by this process or an ancestor; the publication stays pending and is "
              "pushed once it is released (736 item 3)")
        print(RESULT_PREFIX + json.dumps({"role": role, "published": [], "pending": pending_ids(pending_root(clone)),
                                          "refused": "db lock held"}))
        return 1
    try:
        with mirror_lock(clone, min(MIRROR_LOCK_WAIT_S, within_s)):
            out = publish(role, remote, clone, pending_root(clone),
                          deadline=t0 + within_s)
    except TimeoutError as e:
        print(f"EXPORTS-MIRROR {role}: not pushed — {e}")
        print(RESULT_PREFIX + json.dumps({"role": role, "published": [], "pending": pending_ids(pending_root(clone)),
                                          "why": "mirror lock held"}))
        return 1
    last = out["pushes"][-1] if out["pushes"] else None
    for eid, why in out["aside"]:
        print(f"✗ pending entry {eid} set aside ({why}): never pushed, never deleted; receipted")
    if out.get("stale_git_locks"):
        print(f"· removed {len(out['stale_git_locks'])} stale git lock file(s) a killed writer left: "
              + ", ".join(out["stale_git_locks"][:5]))
    print(RESULT_PREFIX + json.dumps({k: out[k] for k in ("role", "published", "pending", "aside", "ok")}
                                     | {k: out[k] for k in ("why", "failed_entry", "stale_git_locks") if out.get(k)}))
    print(f"· publications: {len(out['published'])} published, {len(out['pending'])} pending"
          + (f", {len(out['aside'])} set aside" if out.get("aside") else ""))
    print(_push_line(role, last, out))              # the push's own console line stays the last line, as before
    return 0 if out["ok"] else 1            # an entry queued after the pass's last listing waits, not failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="exports mirror (F2.5)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push")
    p.add_argument("--role", default=c.setting("SP_EXPORTS_MIRROR_ROLE", "host"), choices=("host", "laptop"))
    p.add_argument("--exports", default=str(REPO / "exports"))
    p.add_argument("--label", default="push")
    p.add_argument("--within", type=float, default=PUBLISH_TIMEOUT_S - 10,
                   help="seconds the publisher's pass may start pushes for (default: the bound less 10)")
    q = sub.add_parser("publish")
    q.add_argument("--role", default=c.setting("SP_EXPORTS_MIRROR_ROLE", "host"), choices=("host", "laptop"))
    q.add_argument("--label", default="publish")
    q.add_argument("--within", type=float, default=PUBLISH_TIMEOUT_S - 10)
    sub.add_parser("squash")
    k = sub.add_parser("keygen")
    k.add_argument("--key", default=None, help="default: SP_EXPORTS_MIRROR_KEY, an installed "
                   "/etc/sports-predictor key, else ~/.ssh/sp_exports_deploy_key")
    a = ap.parse_args(argv)
    if a.cmd == "keygen":
        return keygen(str(Path(a.key).expanduser()) if a.key else str(key_path()))
    remote = c.setting("SP_EXPORTS_MIRROR_REMOTE")
    if not remote:
        print("exports mirror disabled (SP_EXPORTS_MIRROR_REMOTE unset in the environment, host.env and .env)")
        return 0
    why = key_refusal(remote)
    if why:
        print(why)
        return 2
    clone = clone_dir()
    if a.cmd == "squash":                           # the mirror's lock (736 item 3(b)2): the clone's other writer
        try:
            with mirror_lock(clone, SQUASH_LOCK_WAIT_S):
                clear_stale_git_locks(clone)
                r = squash(remote, clone)
        except TimeoutError as e:
            print(f"EXPORTS-MIRROR squash: not run — {e}")
            return 1
        print(f"EXPORTS-MIRROR squash: {r}")
        return 0 if r["squashed"] else 1
    if a.cmd == "publish":
        return _publish_cli(a.role, remote, clone, a.within)
    # push (by hand, install's push): a snapshot of --exports under the DB lock, then the publisher, as a chain does
    if c.lock_held_by_caller():
        print("REFUSED: the DB lock is held by this process or an ancestor: a push never waits on the network under "
              "it (736 item 3); nothing queued or pushed")
        return 1
    try:
        with c.db_lock(timeout_s=SNAPSHOT_LOCK_WAIT_S,
                       on_wait=lambda lp: print(f"· waiting for the DB lock {lp} to take the snapshot", flush=True)):
            sn = snapshot(Path(a.exports), a.role, a.label, pending_root(clone))
    except TimeoutError as e:
        print(f"EXPORTS-MIRROR {a.role}: not pushed — {e}; nothing queued")
        return 1
    print(f"· queued {sn['id']}: {sn['files']} file(s), {sn['bulletins']} bulletin(s) ({sn['linked']} linked, "
          f"{sn['copied']} copied)")
    return _publish_cli(a.role, remote, clone, a.within)


if __name__ == "__main__":
    sys.exit(main())
