#!/usr/bin/env python3
"""SQLite online-backup (the `.backup` API — sqlite3_backup via Python's
Connection.backup, the same mechanism as the sqlite3 CLI's `.backup`), then
PRAGMA integrity_check on the COPY, sha256, a `.sha256` sidecar and a receipt.
The check opens the copy ?mode=ro&immutable=1 (sp_common.copy_integrity), so
no -shm/-wal is made beside the .partial (ARCHITECT 2026-10-15, addendum 72
item 4, #517); a failed run removes every *.partial* in the folder.

    sp_backup.py daily        -> sports_YYYY-MM-DD.db   (second run same day: _HHMM suffix)
    sp_backup.py prerefresh   -> sports_YYYY-MM-DD_prerefresh_HHMM.db
    (precleanup               -> sports_YYYY-MM-DD_precleanup_HHMM.db, taken by
                                 remove_allstar_rows.py before its delete)
Event backups (any `_pre…` suffix) never count as the day's daily backup.

Never `cp` of the live file; never writes under data/ (law 5). The source is
opened read-only. Exit 0 only when the copy is complete and integrity is ok.

`daily` then backs up the private stores (sp_private.backup_all; addendum 642
item 3 Q2): one line while SP_PRIVATE_DIR is unset, else a "private-backup"
receipt per source. A private failure is receipted as failing and never
changes this exit.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sp_common as c  # noqa: E402


def backup_dir() -> Path:
    return Path(c.setting("SP_BACKUP_DIR") or Path.home() / "backups" / "sports-predictor")


def target_name(kind: str, now) -> str:
    day = now.strftime("%Y-%m-%d")
    if kind in ("prerefresh", "precleanup"):
        return f"sports_{day}_{kind}_{now.strftime('%H%M')}.db"
    return f"sports_{day}.db"


def run_backup(kind: str, lock: bool = True) -> dict:
    src = c.db_path()
    dest_dir = backup_dir()
    c.refuse_under_data(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    now = c.utc_now()
    dest = dest_dir / target_name(kind, now)
    if dest.exists():  # never overwrite an existing backup
        dest = dest.with_name(dest.stem + f"_{now.strftime('%H%M%S')}.db")
    tmp = dest.with_suffix(".db.partial")
    rec = {"kind": "backup", "backup_kind": kind, "file": dest.name, "exit": 1,
           "sha256": None, "integrity": None, "bytes": None}
    try:
        ctx = c.db_lock() if lock else _null()
        with ctx:
            s = c.ro_connect(src)
            d = sqlite3.connect(tmp)
            try:
                s.backup(d)
            finally:
                d.close()
                s.close()
        os.chmod(tmp, 0o600)
        # addendum 72 item 4 (#517): the copy is opened immutable, as pull_backup's is since #526. The mode=ro open
        # made a .partial-shm and a .partial-wal beside a WAL copy on Linux, and nothing removed them.
        rec["integrity"] = c.copy_integrity(tmp)
        if rec["integrity"] != "ok":
            raise RuntimeError(f"integrity_check: {rec['integrity']}")
        tmp.rename(dest)
        rec["sha256"] = c.sha256_file(dest)
        rec["bytes"] = dest.stat().st_size
        dest.with_name(dest.name + ".sha256").write_text(f"{rec['sha256']}  {dest.name}\n")
        rec["exit"] = 0
    except Exception as e:  # receipt first, then fail loudly
        rec["error"] = c.redact(f"{type(e).__name__}: {e}")
        for p in dest_dir.glob("*.partial*"):        # the .partial and anything beside it (addendum 72 item 4)
            p.unlink(missing_ok=True)
    c.append_receipt(rec)
    return rec


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def todays_daily() -> Path | None:
    """Today's (UTC) daily backup if present AND its sidecar sha matches."""
    d = backup_dir()
    day = c.utc_now().strftime("%Y-%m-%d")
    for p in sorted(d.glob(f"sports_{day}*.db")):
        if "_pre" in p.name:  # event backups (prerefresh / precleanup) are not dailies
            continue
        side = p.with_name(p.name + ".sha256")
        if side.exists() and side.read_text().split()[0] == c.sha256_file(p):
            return p
    return None


# The private stores' daily backup (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 642 item 3 Q2): "while
# the NAME is unset, one line and the exit unchanged. Once set, a failed private backup is (b): receipted as failing
# under a kind of its own while the unit leaves clean. A shadow pilot's store does not hold the sports backup's unit."
# The same words as sp_private.UNSET_LINE. They are kept here so that, while the name is unset, the daily run never
# imports sp_private.
PRIVATE_UNSET_LINE = "private: SP_PRIVATE_DIR unset — no private store"


def private_configured() -> bool:
    """SP_PRIVATE_DIR set and not empty, read as src.private.store.setting_value reads it (stripped). Unset and empty
    both mean no private store."""
    return bool((c.setting("SP_PRIVATE_DIR") or "").strip())


def private_daily() -> None:
    """The private backups, after the sports backup is done and receipted, whatever its exit (642 item 3 Q2).
    sp_private is imported HERE, never at module level: run_backup's callers (sp_run, bootstrap, remove_allstar_rows,
    sp_cutover, sp_deploy) import this module, and a broken src/private must stop none of them (critique F3). Any
    failure, the import included, is a failing "private-backup" receipt. Nothing here changes main()'s exit."""
    if not private_configured():
        print(PRIVATE_UNSET_LINE)
        return
    try:
        import sp_private
        sp_private.backup_all("daily")
    except (Exception, SystemExit) as e:  # noqa: BLE001 - receipted as failing; the unit leaves clean (642 Q2)
        rec = c.append_receipt({"kind": "private-backup", "backup_kind": "daily", "source": None, "file": None,
                                "exit": 1, "sha256": None, "integrity": None, "bytes": None,
                                "error": c.redact(f"{type(e).__name__}: {e}")})
        print(f"✗ private-backup daily: error={rec['error']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("kind", choices=["daily", "prerefresh"])
    a = ap.parse_args(argv)
    c.load_host_env()
    rec = run_backup(a.kind)
    mark = "✓" if rec["exit"] == 0 else "✗"
    print(f"{mark} backup {rec['backup_kind']}: {rec['file']} integrity={rec['integrity']} "
          f"sha256={(rec['sha256'] or '-')[:16]} bytes={rec['bytes']}"
          + (f" error={rec['error']}" if rec.get("error") else ""))
    if a.kind == "daily":           # daily only: prerefresh and run_backup's other callers back up no private store
        private_daily()
    return rec["exit"]              # the sports run's exit only (642 item 3 Q2)


if __name__ == "__main__":
    sys.exit(main())
