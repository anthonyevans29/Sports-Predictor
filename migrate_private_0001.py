"""
THE FIRST PRIVATE MIGRATE FILE (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 634 items 2(a), 2(l) and 5;
docs/specs/inferred-layer.md section 1.4; #1114 item 12). It applies src/private/schema.py to every private store that
exists, and creates nothing where none exists (spec 1.4: "it applies the schema to every private store that exists;
it creates nothing where none exists, so it is a no-op on a host with no stores"). A new store is made by
`cli.py private-init`, at the current schema, with this file recorded as applied (how='init'); this file carries the
schema onto a store that does not record it yet, and says Kept on one that does.

ORDER, per run:
1. refuse_missing_db(get_engine()) FIRST, before anything is read or printed (addendum 112 item 1; tests/
   test_migrate_guard.py runs every root migrate_*.py against a missing DB). This file never connects to sports.db:
   the app engine is built for the guard only, and an engine makes no connection until first used.
2. SP_PRIVATE_DIR unset or empty, or no <source>/store.db under it: ONE line, exit 0, nothing created (not even
   .locks/). SP_PRIVATE_DIR set but refused (relative, overlapping, absent, wrong owner or mode): one line, exit 1.
3. Per store, sorted by name:
   - THE LOCK (spec 4). When run_migrations holds the source's lock for its children, SP_PRIVATE_LOCKS_HELD names it
     from another pid and the store is migrated without locking; otherwise (a by-hand run) the lock is taken
     non-blocking, and a held lock means that store is SKIPPED, reported, and the run exits 1. Once held, the store
     must still exist (store.require_store): nothing here creates a source's folder or its store.db.
   - THE TYPE is read from the store's private_store row, never guessed: no row, an unreadable type, or a row naming
     another source than the folder is refused.
   - TYPE-SELECTIVE (#1114 item 12; 634 2(a)): only that type's tables, triggers and indexes are applied (CREATE ... IF
     NOT EXISTS: additive, idempotent, no row rewritten). A store that holds a table of ANOTHER type, or a table of
     its own type lacking a declared column, is refused: this file never drops or alters a table.
   - The checks run INSIDE the one transaction, before the private_migrations row is written: a store is recorded as
     migrated only when every table, column, trigger and index of its type is there. A refused store is rolled back
     whole.
   - The receipt, as migrate_availability_record.py's: "+ Created" or "· Kept" for each table, trigger and index (read
     BEFORE any table is created, since creating a table fires its after_create trigger hooks) and for the
     private_migrations row (a row this file finds, from private-init or an earlier run, is Kept with its own `how`).

RUN ORDER: on the host, sp_deploy's run_migrations backs up every private store under its lock before a
migrate_private_* file runs (spec 1.4). By hand: back the stores up first (law 5).

Usage:
    python migrate_private_0001.py
"""
from __future__ import annotations

import os
import sys
from contextlib import ExitStack
from datetime import datetime, timezone

from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateIndex

from src.db.database import get_engine
from src.db.migrate_guard import refuse_missing_db
from src.private import schema as ps
from src.private import store as st

MIGRATION_FILE = "migrate_private_0001.py"


class _StoreRefused(Exception):
    """This store is refused; its transaction is rolled back and nothing is recorded."""


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def find_stores(root):
    """(stores, refused): the valid source names under `root` whose folder holds a store.db, and (name, reason) for a
    valid name that is a symlink or whose store.db is not a regular file. Names that are not valid sources (.locks,
    an .init-* staging folder, a stray file) are not sources and are passed over; so is a folder with no store.db."""
    stores, refused = [], []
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
            stores.append(entry)
    return stores, refused


def _names(conn, kind: str) -> set:
    return {r[0] for r in conn.exec_driver_sql(
        "SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite_%'", (kind,))}


def _identity(conn):
    """(source, store_type) from the private_store row, each None when absent or unreadable (never guessed)."""
    try:
        row = conn.exec_driver_sql("SELECT source FROM private_store WHERE id = 1").fetchone()
    except Exception:  # noqa: BLE001 - no table, or an unreadable one: no identity (law 4)
        row = None
    return (row[0] if row else None), st.store_type(conn)


def migrate_store(source: str, root) -> str:
    """Apply this file to one store, already under its lock. Returns "written" or "kept"; raises _StoreRefused or
    st.Refused with the reason, after rolling the store's transaction back."""
    path = st.require_store(source, root)               # under the lock: it must still be there (spec 4)
    engine = st.engine_for(path, "rw")                  # "rw" never creates a file
    try:
        with engine.connect() as conn:                  # the store's identity and its objects BEFORE any DDL
            row_source, store_type = _identity(conn)
            before_t, before_tr, before_ix = _names(conn, "table"), _names(conn, "trigger"), _names(conn, "index")
        if row_source is None or store_type is None:
            raise _StoreRefused("no private_store row naming a store type: refused, never guessed (law 4)")
        if row_source != source:
            raise _StoreRefused(f"its private_store row names source {row_source!r}, not its folder's {source!r}")
        print(f"  type {store_type} (from its private_store row)")
        want_t = ps.TABLES_BY_TYPE[store_type]
        foreign = sorted(before_t - set(want_t))
        if foreign:                                     # #1114 item 12: a store holds its own type's tables only
            raise _StoreRefused(f"it holds table(s) not of type {store_type}: {', '.join(foreign)}")
        tables = ps.tables_for(store_type)
        want_tr = [name for name, _t, _sql in ps.triggers_for(store_type)]
        want_ix = sorted(ix.name for t in tables for ix in t.indexes)
        with engine.begin() as conn:
            # The sqlite3 driver opens a transaction before DML only, so DDL would commit as it runs: BEGIN here makes
            # the DDL, the checks and the row one transaction, and a refused store is rolled back whole. IMMEDIATE
            # takes SQLite's write lock up front.
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            for t in tables:
                print(("  · Kept" if t.name in before_t else "  + Created") + f" table {t.name}")
            ps.create_tables(conn, store_type)          # absent tables, then every trigger IF NOT EXISTS
            for name in want_tr:
                print(("  · Kept" if name in before_tr else "  + Created") + f" trigger {name}")
            for t in tables:                            # an index a table already there lacks (additive, by name)
                for ix in sorted(t.indexes, key=lambda i: i.name):
                    conn.execute(CreateIndex(ix, if_not_exists=True))
                    print(("  · Kept" if ix.name in before_ix else "  + Created") + f" index {ix.name}")
            # the checks, before anything is recorded (law 2: the receipt says what is not there)
            ins = inspect(conn)
            problems = []
            for t in tables:
                have = {c["name"] for c in ins.get_columns(t.name)}
                lacks = [c.name for c in t.columns if c.name not in have]
                if lacks:
                    problems.append(f"table {t.name} lacks column(s) {', '.join(lacks)} (this file alters no table)")
            missing = sorted((set(want_t) - _names(conn, "table")) | (set(want_tr) - _names(conn, "trigger"))
                             | (set(want_ix) - _names(conn, "index")))
            if missing:
                problems.append(f"missing after the run: {', '.join(missing)}")
            if problems:
                raise _StoreRefused("; ".join(problems) + "; rolled back")
            rec = conn.execute(text("SELECT how, applied_at FROM private_migrations WHERE file = :f"),
                               {"f": MIGRATION_FILE}).fetchone()
            if rec is None:
                at = _stamp()
                conn.execute(ps.private_migrations.insert().values(file=MIGRATION_FILE, applied_at=at, how="migrate"))
                print(f"  + Wrote private_migrations row {MIGRATION_FILE} (how migrate, applied_at {at})")
                outcome = "written"
            else:
                print(f"  · Kept private_migrations row {MIGRATION_FILE} (how {rec[0]}, applied_at {rec[1]})")
                outcome = "kept"
        with engine.connect() as conn:
            counts = ", ".join(f"{t} {conn.exec_driver_sql(f'SELECT COUNT(*) FROM {t}').scalar()}" for t in want_t)
            n_tr = len(set(want_tr) & _names(conn, "trigger"))
        print(f"  {len(want_t)} table(s), {n_tr} of {len(want_tr)} trigger(s), {len(want_ix)} index(es); "
              f"rows: {counts}")
        return outcome
    finally:
        engine.dispose()


def main() -> int:
    engine = get_engine()
    if refuse_missing_db(engine):                               # law 5: a migration never creates a database
        return 1
    try:
        root = st.private_dir()
    except st.NotConfigured:
        print(f"private: {st.SETTING} unset — no private store; nothing to migrate ({MIGRATION_FILE} creates none)")
        return 0
    except st.Refused as e:
        print(f"✗ REFUSED: {e}")
        return 1
    stores, refused = find_stores(root)
    if not stores and not refused:
        print(f"private: no private store under {root} — nothing to migrate ({MIGRATION_FILE} creates none)")
        return 0
    done = {"written": [], "kept": []}
    skipped = []
    for name, why in refused:
        print(f"== {name}\n  ✗ REFUSED: {why}")
    for source in stores:
        print(f"== {source} ({root / source / st.STORE_FILE})")
        with ExitStack() as stack:
            try:                                        # the lock first: a store is never opened before it (spec 1.4)
                lock = stack.enter_context(st.source_lock(source, root, inherited_ok=True))
            except st.Refused as e:
                print(f"  ! {e} — {source} skipped, not migrated")
                skipped.append(source)
                continue
            print(f"  lock held by the caller ({st.HELD_ENV})" if lock is None else f"  lock taken: {lock}")
            try:
                done[migrate_store(source, root)].append(source)
            except (_StoreRefused, st.Refused) as e:
                print(f"  ✗ REFUSED: {e} — not migrated, nothing recorded")
                refused.append((source, str(e)))
            except Exception as e:  # noqa: BLE001 - one store's failure is reported, and the others still run
                print(f"  ✗ FAILED: {type(e).__name__}: {e} — not migrated, nothing recorded")
                refused.append((source, str(e)))
    print(f"\nprivate stores: {len(done['written'])} migrated ({', '.join(done['written']) or '—'}), "
          f"{len(done['kept'])} kept ({', '.join(done['kept']) or '—'}), "
          f"{len(skipped)} skipped, lock held ({', '.join(skipped) or '—'}), "
          f"{len(refused)} refused ({', '.join(n for n, _ in refused) or '—'})")
    return 1 if skipped or refused else 0


if __name__ == "__main__":
    sys.exit(main())
