"""The private stores' backup and prune on the host (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 634
items 2(k), 2(l) and 5; addendum 642 item 3 Q2 and Q4; docs/specs/inferred-layer.md sections 2 and 4; #1114 item 13).

Imported LAZILY, never at module level, by sp_backup.main (daily only), sp_prune.main and sp_deploy.run_migrations,
so a broken src/private can never stop the sports backup, the chains or a deploy (PR 1 critique F3). It imports
src.private.store, so it puts the checkout's root on sys.path first (the units run `python deploy/hosting/...`, so
sys.path[0] is deploy/hosting; bulletin.py's precedent).

- backup_all(kind): every source's store.db gets sp_backup's own recipe (sp_backup.run_backup): a read-only open,
  `.backup` into `<file>.partial`, chmod 0600, integrity_check on the copy opened immutable, rename, sha256 and a
  `.sha256` sidecar. Each source is backed up UNDER ITS SOURCE LOCK, taken non-blocking (spec 4: a held lock is that
  source's failure, never a wait). The copy goes into the source's own folder, PRIVATE_BACKUP_DIR/<source>/
  <source>_YYYY-MM-DD.db (#1114 item 13, option 1), with _HHMMSS added on a same-day repeat, never overwriting. A
  failed run removes only that folder's *.partial* files. Each source gets one receipt of kind "private-backup",
  never "backup", because sp_cutover reads any kind=="backup" receipt as the sports backup.
- prune_plan(dir, now): per source folder, the private backups' retention (634 2(k)): a file goes when it is older
  than 14 days AND is not among its source's newest 14. Only names matching that source's one pattern
  (store.backup_re) are ever considered.
- prune_report(): REPORT-ONLY (642 item 3 Q4): it receipts what it would delete as kind "private-prune" with
  "applied": false. SP_PRUNE_APPLY does not apply it. PRIVATE_PRUNE_APPLY is the code's own switch.
- backup_for_migration(): run_migrations' private backup (spec 1.4). It takes every store's lock first; one held
  lock refuses before anything is backed up. It backs every store up, refuses on any failure, and yields while
  holding the locks, with HELD_ENV naming them for the migrate children (critique F9: a refusal comes before the
  first migration runs).

Nothing here creates SP_PRIVATE_DIR, PRIVATE_BACKUP_DIR or a source's folder (the enabling block and private-init
do). The one folder it makes is PRIVATE_BACKUP_DIR/<source>/ (0700), under the source's lock, and only when
<source>/store.db exists. sp_common is only called, never edited (637 item 1).
"""
from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import sp_common as c  # noqa: E402

if str(HERE.parents[1]) not in sys.path:
    sys.path.insert(0, str(HERE.parents[1]))
import src.private.store as st  # noqa: E402

BACKUP_KIND = "private-backup"
PRUNE_KIND = "private-prune"
# The one line printed when SP_PRIVATE_DIR is unset or empty, with no receipt and the exit unchanged (642 item 3
# Q2). sp_backup.PRIVATE_UNSET_LINE has the same words. sp_backup prints its own copy so that, while the name is
# unset, the daily run never imports this module.
UNSET_LINE = "private: SP_PRIVATE_DIR unset — no private store"

# 634 item 2(k): "the sports backups' own rule, a file goes when it is older than 14 days and is not among its
# source's newest 14". These are constants as ruled, not SP_KEEP_DAILY / SP_RETAIN_DAYS.
PRIVATE_KEEP = 14
PRIVATE_RETAIN_DAYS = 14
# turned on by a small patch after the architect's block reviews a first private prune (642 item 3 Q4)
PRIVATE_PRUNE_APPLY = False


def configured() -> bool:
    """SP_PRIVATE_DIR is set and not empty (store.setting_value, which sp_backup.private_configured mirrors)."""
    return st.setting_value() is not None


def _err(e: BaseException) -> str:
    return c.redact(f"{type(e).__name__}: {e}")


# ---------------------------------------------------------------------------
# The sources
# ---------------------------------------------------------------------------

def find_sources(root: Path) -> tuple[list, list]:
    """(sources, refused) under `root`, by the same rule as migrate_private_0001.find_stores (a test pins that they
    agree). A source is a valid name whose real folder holds a regular store.db. (name, reason) is listed for a valid
    name that is a symlink, or whose store.db is not a regular file. Names that are not sources (.locks, an .init-*
    staging folder, a stray file) are passed over, as is a folder with no store.db."""
    sources, refused = [], []
    for entry in sorted(os.listdir(root)):
        try:
            st.check_source(entry)
        except st.Refused:
            continue
        p = root / entry
        if p.is_symlink():
            refused.append((entry, f"{p} is a symlink: a source's folder is a real folder, never a link"))
            continue
        if not p.is_dir():
            continue
        s = p / st.STORE_FILE
        if s.is_symlink() or (os.path.lexists(s) and not s.is_file()):
            refused.append((entry, f"{s} is not a regular file"))
        elif s.is_file():
            sources.append(entry)
    return sources, refused


# ---------------------------------------------------------------------------
# The backup (sp_backup.run_backup's recipe, per source, under its lock)
# ---------------------------------------------------------------------------

def _record(kind: str, source: str | None) -> dict:
    return {"kind": BACKUP_KIND, "backup_kind": kind, "source": source, "file": None, "exit": 1,
            "sha256": None, "integrity": None, "bytes": None}


def _clean_partials(dest_dir: Path | None) -> None:
    """Remove the .partial and anything beside it (sp_backup's "*.partial*", addendum 72 item 4), in this source's
    own folder only. Never a link and never a folder."""
    if dest_dir is None or dest_dir.is_symlink() or not dest_dir.is_dir():
        return
    for p in dest_dir.glob("*.partial*"):
        if p.is_symlink() or p.is_file():
            p.unlink(missing_ok=True)


def _copy_locked(source: str, root: Path, broot: Path, kind: str) -> dict:
    """One source's backup, with its lock ALREADY HELD by the caller. Returns the record, not yet receipted."""
    rec = _record(kind, source)
    dest_dir = None
    try:
        store = st.require_store(source, root)          # under the lock: it must still be there (spec 4)
        st.roll_back(store)                             # a crash inside a commit leaves what "ro" cannot read past
        dest_dir = st.backup_source_dir(source, broot)
        dest_dir.mkdir(mode=st.FOLDER_MODE, exist_ok=True)
        os.chmod(dest_dir, st.FOLDER_MODE)              # mkdir's mode is cut by the umask
        now = c.utc_now()
        dest = dest_dir / st.backup_name(source, now)
        if os.path.lexists(dest):                       # never overwrite an existing backup (sp_backup.py:48-49)
            dest = dest_dir / st.backup_name(source, now, repeat=True)
            if os.path.lexists(dest):
                raise FileExistsError(f"{dest.name} already exists; a backup is never overwritten")
        rec["file"] = dest.name
        tmp = dest.with_name(dest.name + ".partial")
        s = c.ro_connect(store)
        d = sqlite3.connect(tmp)
        try:
            s.backup(d)
        finally:
            d.close()
            s.close()
        os.chmod(tmp, st.STORE_MODE)
        # the copy is opened immutable, as sp_backup's is (addendum 72 item 4), so nothing is made beside it
        rec["integrity"] = c.copy_integrity(tmp)
        if rec["integrity"] != "ok":
            raise RuntimeError(f"integrity_check: {rec['integrity']}")
        tmp.rename(dest)
        rec["sha256"] = c.sha256_file(dest)
        rec["bytes"] = dest.stat().st_size
        side = dest.with_name(dest.name + ".sha256")
        side.write_text(f"{rec['sha256']}  {dest.name}\n")
        os.chmod(side, st.STORE_MODE)
        rec["exit"] = 0
    except Exception as e:  # noqa: BLE001 - the receipt says why; the caller decides what a failure stops
        rec["error"] = _err(e)
        _clean_partials(dest_dir)
    return rec


def _print(rec: dict) -> None:
    mark = "✓" if rec["exit"] == 0 else "✗"
    who = rec.get("source") or "-"
    print(f"{mark} private-backup {rec['backup_kind']} {who}: {rec.get('file') or '-'} "
          f"integrity={rec.get('integrity')} sha256={(rec.get('sha256') or '-')[:16]} bytes={rec.get('bytes')}"
          + (f" error={rec['error']}" if rec.get("error") else ""))


def _receipt(rec: dict) -> dict:
    c.append_receipt(rec)
    _print(rec)
    return rec


def failed_receipt(kind: str, error: str, source: str | None = None) -> dict:
    """A failing private-backup receipt for a failure that is not one source's copy: the folder refused, an
    unreadable source, or (from sp_backup) the import of this module."""
    rec = _record(kind, source)
    rec["error"] = error
    return _receipt(rec)


def backup_all(kind: str = "daily") -> list:
    """Back up every private store, each under its own source lock, with one "private-backup" receipt per source.
    A refused folder, or an entry that looks like a source but is not a real one, gets its own failing receipt. A
    failure in one source never stops the others. Returns the records. Exits nothing: under 642 item 3 Q2 the
    caller's exit is the sports backup's alone.

    SP_PRIVATE_DIR unset or empty: the one line, no receipt, an empty list."""
    if not configured():
        print(UNSET_LINE)
        return []
    try:
        root = st.private_dir()
        broot = st.private_backup_dir()
        sources, refused = find_sources(root)
    except Exception as e:  # noqa: BLE001 - a refused or unreadable folder is one failing receipt
        return [failed_receipt(kind, _err(e))]
    out = [failed_receipt(kind, f"not backed up: {why}", source=name) for name, why in refused]
    if not sources and not refused:
        print(f"private: no store under {root}; nothing to back up")
    for source in sources:
        try:
            with st.source_lock(source, root):
                rec = _copy_locked(source, root, broot, kind)
        except Exception as e:  # noqa: BLE001 - a held lock (st.Refused) is that source's failure, never a wait
            rec = _record(kind, source)
            rec["error"] = _err(e)
        out.append(_receipt(rec))
    return out


@contextmanager
def backup_for_migration(kind: str = "premigrate"):
    """run_migrations' private backup (spec 1.4), under the deploy's own db_lock, before any migrate_private_* file
    runs. In order:
    1. SP_PRIVATE_DIR unset or empty: the one line; yields [] (nothing to back up or hold).
    2. Every store's lock is taken non-blocking BEFORE any store is opened. If any lock is held, each held store is
       printed ("! <source>: lock held — not backed up, not migrated") and receipted, every lock taken is released,
       and st.Refused is raised. Nothing is backed up and no migration may run (critique F9).
    3. Every store is backed up (one "private-backup" receipt each, backup_kind `kind`). Any failure raises
       st.Refused and no migration may run.
    4. It yields the sources while still holding their locks, with HELD_ENV naming them, so the migrate file run as
       a child migrates them without locking (store.source_lock(inherited_ok=True)). The locks are released on exit.
    A refused folder raises st.Refused (the deploy returns 1). The caller catches st.Refused."""
    if not configured():
        print(UNSET_LINE)
        yield []
        return
    root = st.private_dir()
    broot = st.private_backup_dir()
    sources, refused = find_sources(root)
    if refused:
        for name, why in refused:
            failed_receipt(kind, f"not backed up, not migrated: {why}", source=name)
        raise st.Refused(f"{len(refused)} private source(s) refused ({', '.join(n for n, _ in refused)}); "
                         "no migration ran")
    with ExitStack() as stack:
        held = []
        for source in sources:
            try:
                stack.enter_context(st.source_lock(source, root))
            except st.Refused as e:
                held.append(source)
                print(f"! {source}: lock held — not backed up, not migrated")
                failed_receipt(kind, f"lock held — not backed up, not migrated: {e}", source=source)
        if held:
            raise st.Refused(f"private lock(s) held: {', '.join(held)}; nothing backed up, no migration ran")
        recs = [_receipt(_copy_locked(source, root, broot, kind)) for source in sources]
        bad = [r["source"] for r in recs if r["exit"] != 0]
        if bad:
            raise st.Refused(f"private backup failed for {', '.join(bad)}; no migration ran")
        with st.held_marker(sources):
            yield sources


# ---------------------------------------------------------------------------
# The prune (634 2(k); report-only, 642 item 3 Q4)
# ---------------------------------------------------------------------------

def prune_plan(d: Path, now: datetime) -> dict:
    """{source: [paths that would go]} for every source folder under the private backups folder `d`, by the ruled
    14/14 rule. Only names matching that source's own pattern count (store.backup_re), so `foo`'s rule never reaches
    `foo_bar`'s files, and a .partial, a .sha256 or a stray file is never planned. A link (folder or file) is never
    followed. A folder that disappears mid-run, for example in a destroy, is passed over (critique F21). An
    impossible date is never planned (law 4: what cannot be dated is not deleted)."""
    out: dict = {}
    try:
        entries = sorted(os.listdir(d))
    except FileNotFoundError:
        return out
    for name in entries:
        try:
            st.check_source(name)
        except st.Refused:
            continue
        sub = Path(d) / name
        if sub.is_symlink() or not sub.is_dir():
            continue
        rx = st.backup_re(name)
        dated = []
        try:
            files = sorted(os.listdir(sub))
        except (FileNotFoundError, NotADirectoryError):
            continue
        for fname in files:
            m = rx.match(fname)
            if not m:
                continue
            p = sub / fname
            if p.is_symlink() or not p.is_file():
                continue
            try:
                day = datetime.strptime(m.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            dated.append((day, p))
        dated.sort(reverse=True)
        protected = {p for _, p in dated[:PRIVATE_KEEP]}
        out[name] = sorted(p for day, p in dated
                           if p not in protected and now - day > timedelta(days=PRIVATE_RETAIN_DAYS))
    return out


def prune_report() -> dict | None:
    """The private prune, after the sports plan (sp_prune.main). REPORT-ONLY while PRIVATE_PRUNE_APPLY is False: one
    "private-prune" receipt with "applied": false and the files it would delete, by source. It takes no source lock
    (the prune unit cannot see the live stores; it reads the backups only).

    SP_PRIVATE_DIR unset or empty: the one line, no receipt, None. A refused folder raises; sp_prune.main receipts
    that as a failing private-prune."""
    if not configured():
        print(UNSET_LINE)
        return None
    st.private_dir(must_exist=False)                    # the overlap refusals only: this unit cannot see the stores
    broot = st.private_backup_dir()
    plan = prune_plan(broot, c.utc_now())
    apply = PRIVATE_PRUNE_APPLY is True
    if apply:
        for paths in plan.values():
            for p in paths:
                p.unlink(missing_ok=True)
                side = p.with_name(p.name + ".sha256")
                if side.is_symlink() or side.is_file():
                    side.unlink(missing_ok=True)
    files = {src: [p.name for p in paths] for src, paths in plan.items()}
    n = sum(len(v) for v in files.values())
    rec = c.append_receipt({"kind": PRUNE_KIND, "exit": 0, "applied": apply, "files": files})
    named = {k: v for k, v in files.items() if v}
    print(f"private: {'deleted' if apply else 'would delete (report-only)'}: {n} {named}")
    return rec
