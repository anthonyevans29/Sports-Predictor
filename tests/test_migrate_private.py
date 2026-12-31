"""THE FIRST PRIVATE MIGRATE FILE (inferred-layer PR 1; addendum 634 items 2(a), 2(l) and 5; docs/specs/
inferred-layer.md section 1.4; #1114 item 12; plan section 5, tests/test_migrate_private.py).

Synthetic only: SP_PRIVATE_DIR and the private backups folder are tmp folders (0700), the stores are made by
store.init_store or by hand under them, and the sports DB the guard checks is a throwaway file under tmp_path. No
host.env and no checkout .env is read; nothing under data/ is created. The missing-DB refusal is
tests/test_migrate_guard.py's (it globs every root migrate_*.py).

Pins: no stores (or SP_PRIVATE_DIR unset) is one line, exit 0, nothing created; a refused SP_PRIVATE_DIR exits 1;
type-selective on mixed stores; Kept on a re-run and on a store init recorded; a held lock skips that store, reported,
exit 1, while the others are migrated; the caller's marker (another pid) migrates without the lock; a store with no
identity, a foreign table, another source's identity or a symlinked folder is refused; a refused store is rolled back
whole."""
import importlib.util
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from src.private import schema as ps
from src.private import store as st

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "migrate_private_0001.py"
FILE = "migrate_private_0001.py"
C = st._hosting("sp_common")


def _load():
    spec = importlib.util.spec_from_file_location("migrate_private_0001", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _folder(p, mode=0o700):
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, mode)
    return p


@pytest.fixture
def sports_db(tmp_path):
    """An existing (empty) sports DB file: the guard passes; this file never connects to it. In its own folder: the
    live DB's folder may not hold the private folder (store.private_dir's overlap refusal)."""
    p = tmp_path / "sports" / "sports.db"
    p.parent.mkdir()
    sqlite3.connect(str(p)).close()
    return p


@pytest.fixture
def mig(tmp_path, monkeypatch, sports_db):
    """The script as a module, its guard's engine on the tmp sports DB."""
    mod = _load()
    monkeypatch.setattr(mod, "get_engine", lambda: create_engine(f"sqlite:///{sports_db}"))
    return mod


@pytest.fixture
def priv(tmp_path, monkeypatch):
    """SP_PRIVATE_DIR and PRIVATE_BACKUP_DIR in tmp (0700); no host.env, no .env; the sports backups in tmp; no
    inherited lock marker. Returns the private folder."""
    monkeypatch.setattr(C, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(C, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv(st.HELD_ENV, raising=False)
    root = _folder(tmp_path / "private")
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", str(_folder(tmp_path / "private-backups")))
    return root


@pytest.fixture
def no_migrate_repo(tmp_path):
    """A repo root with no migrate_private_*.py: a store init'ed against it records no migrate file, as a store
    made before this file would."""
    r = tmp_path / "repo-without-0001"
    r.mkdir()
    return r


def _tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def _objects(db, kind):
    c = sqlite3.connect(str(db))
    try:
        return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite_%'",
                                        (kind,))}
    finally:
        c.close()


def _migrations(db):
    c = sqlite3.connect(str(db))
    try:
        return c.execute("SELECT file, how FROM private_migrations ORDER BY file").fetchall()
    finally:
        c.close()


def _hand_store(root, source, store_type, tables=None, identity=True, row_source=None):
    """A store made by hand: the common tables (or `tables`), and the private_store row unless identity=False."""
    d = _folder(root / source)
    db = d / "store.db"
    eng = st.engine_for(db, "rwc")
    with eng.begin() as conn:
        ps.metadata.create_all(conn, tables=[ps.metadata.tables[t] for t in (tables or ps.COMMON_TABLES)])
        if identity:
            conn.execute(ps.private_store.insert().values(id=1, source=row_source or source, store_type=store_type,
                                                          created_at="2026-12-03T00:00:00Z"))
    eng.dispose()
    return db


# --- No stores: one line, exit 0, nothing created (spec 1.4) ----------------

@pytest.mark.parametrize("how", ["absent", "empty"])
def test_sp_private_dir_unset_is_one_line_and_exit_0(mig, priv, monkeypatch, capsys, how):
    if how == "absent":
        monkeypatch.delenv("SP_PRIVATE_DIR")
    else:
        monkeypatch.setenv("SP_PRIVATE_DIR", "")
    before = _tree(priv.parent)
    assert mig.main() == 0
    out = capsys.readouterr().out
    assert out == f"private: SP_PRIVATE_DIR unset — no private store; nothing to migrate ({FILE} creates none)\n"
    assert _tree(priv.parent) == before


def test_no_store_under_the_folder_is_one_line_exit_0_and_creates_nothing(mig, priv, capsys):
    """Entries that are not stores (a staging folder, a lock folder name, a stray file, a valid name with no
    store.db) are passed over; nothing is created, not even .locks/."""
    _folder(priv / ".init-x-1")
    _folder(priv / "no_store_here")
    (priv / "README").write_text("x")
    before = _tree(priv)
    assert mig.main() == 0
    assert capsys.readouterr().out == (f"private: no private store under {priv} — nothing to migrate "
                                       f"({FILE} creates none)\n")
    assert _tree(priv) == before and not (priv / ".locks").exists()


def test_a_refused_sp_private_dir_exits_1_on_one_line(mig, priv, monkeypatch, capsys):
    monkeypatch.setenv("SP_PRIVATE_DIR", "relative/private")
    assert mig.main() == 1
    out = capsys.readouterr().out
    assert out.startswith("✗ REFUSED: SP_PRIVATE_DIR 'relative/private' is not an absolute path") and \
        out.count("\n") == 1


def test_a_missing_sports_db_is_refused_first(priv, tmp_path, monkeypatch, no_migrate_repo, capsys):
    """The guard comes first (test_migrate_guard runs it as a process; here in-process, with a store present)."""
    mod = _load()
    missing = tmp_path / "nowhere" / "sports.db"
    monkeypatch.setattr(mod, "get_engine", lambda: create_engine(f"sqlite:///{missing}"))
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    assert mod.main() == 1
    assert capsys.readouterr().out == f"no database at {missing.resolve()}; a migration never creates one — law 5\n"
    assert not missing.parent.exists() and _migrations(priv / "example_news" / "store.db") == []


# --- Type-selective on mixed stores (#1114 item 12) -------------------------

def test_mixed_stores_each_get_only_their_own_type(mig, priv, no_migrate_repo, capsys):
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    st.init_store("inferred_calls", "ledger", repo=no_migrate_repo)
    _hand_store(priv, "example_api", "api")                     # an api store by hand: init refuses type api
    assert mig.main() == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    for source, store_type in (("example_api", "api"), ("example_news", "inferred"), ("inferred_calls", "ledger")):
        db = priv / source / "store.db"
        assert _objects(db, "table") == set(ps.TABLES_BY_TYPE[store_type]), source
        assert _objects(db, "trigger") == {n for n, _t, _s in ps.triggers_for(store_type)}, source
        assert _migrations(db) == [(FILE, "migrate")], source
    assert "uq_inferred_call_inputs_call_facts" in _objects(priv / "example_news" / "store.db", "index")
    assert "+ Created table api_observations" in out and "+ Created table api_assertions" in out
    assert "+ Created table inferred_observations" not in out          # init made it: Kept
    assert "· Kept table inferred_observations" in out
    assert "private stores: 3 migrated (example_api, example_news, inferred_calls), 0 kept" in out


def test_a_store_lacking_a_trigger_or_an_index_gets_it_back(mig, priv, no_migrate_repo, capsys):
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    db = priv / "example_news" / "store.db"
    c = sqlite3.connect(str(db))
    c.execute("DROP TRIGGER trg_private_inferred_assertions_no_update")
    c.execute("DROP INDEX uq_inferred_call_inputs_call_facts")
    c.close()
    assert mig.main() == 0
    out = capsys.readouterr().out
    assert "+ Created trigger trg_private_inferred_assertions_no_update" in out
    assert "+ Created index uq_inferred_call_inputs_call_facts" in out
    assert "· Kept trigger trg_private_inferred_assertions_no_delete" in out
    assert {"trg_private_inferred_assertions_no_update"} <= _objects(db, "trigger")


# --- Kept ------------------------------------------------------------------

def test_a_store_init_recorded_is_kept_and_a_rerun_is_kept(mig, priv, capsys):
    st.init_store("example_news", "inferred")                  # the real root: records this file how=init
    db = priv / "example_news" / "store.db"
    assert _migrations(db) == [(FILE, "init")]
    assert mig.main() == 0
    out = capsys.readouterr().out
    assert "+ " not in out and f"· Kept private_migrations row {FILE} (how init" in out
    assert "private stores: 0 migrated (—), 1 kept (example_news)" in out
    assert _migrations(db) == [(FILE, "init")]


def test_a_rerun_after_a_migrate_is_kept_with_one_row(mig, priv, no_migrate_repo, capsys):
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    db = priv / "example_news" / "store.db"
    assert mig.main() == 0
    assert f"+ Wrote private_migrations row {FILE} (how migrate" in capsys.readouterr().out
    assert mig.main() == 0
    out = capsys.readouterr().out
    assert "+ " not in out and f"· Kept private_migrations row {FILE} (how migrate" in out
    assert _migrations(db) == [(FILE, "migrate")]


# --- The lock (spec 4) ------------------------------------------------------

def test_a_held_lock_skips_that_store_reports_it_and_exits_1(mig, priv, no_migrate_repo, capsys):
    st.init_store("held_news", "inferred", repo=no_migrate_repo)
    st.init_store("free_news", "inferred", repo=no_migrate_repo)
    with st.source_lock("held_news", priv):                    # another open file description: flock conflicts
        assert mig.main() == 1
    out = capsys.readouterr().out
    assert "held_news skipped, not migrated" in out and "is held by another process" in out
    assert "1 migrated (free_news)" in out and "1 skipped, lock held (held_news)" in out
    assert _migrations(priv / "held_news" / "store.db") == []
    assert _migrations(priv / "free_news" / "store.db") == [(FILE, "migrate")]


def test_a_lock_that_cannot_be_opened_skips_that_store_and_the_others_still_run(mig, priv, no_migrate_repo, capsys,
                                                                                tmp_path):
    """A linked lock file is that store's refusal, reported; the run goes on to the next store (review finding)."""
    st.init_store("linked_news", "inferred", repo=no_migrate_repo)
    st.init_store("free_news", "inferred", repo=no_migrate_repo)
    lock = priv / ".locks" / "linked_news.lock"
    lock.unlink()
    (tmp_path / "lock-target").write_text("")
    lock.symlink_to(tmp_path / "lock-target")
    assert mig.main() == 1
    out = capsys.readouterr().out
    assert "linked_news skipped, not migrated" in out and "cannot be opened" in out
    assert "Traceback" not in out and "1 migrated (free_news)" in out
    assert _migrations(priv / "linked_news" / "store.db") == []
    assert _migrations(priv / "free_news" / "store.db") == [(FILE, "migrate")]


def test_a_held_lock_in_another_process_is_skipped(mig, priv, no_migrate_repo, capsys):
    st.init_store("held_news", "inferred", repo=no_migrate_repo)
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import fcntl, os, sys, time; fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600); "
         "fcntl.flock(fd, fcntl.LOCK_EX); print('held', flush=True); time.sleep(30)",
         str(st.lock_file("held_news", priv))], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        assert mig.main() == 1
    finally:
        holder.kill()
        holder.wait()
    assert "held_news skipped, not migrated" in capsys.readouterr().out
    assert _migrations(priv / "held_news" / "store.db") == []


def test_the_callers_marker_migrates_without_the_lock(mig, priv, no_migrate_repo, monkeypatch, capsys):
    """run_migrations holds the lock and names the source in SP_PRIVATE_LOCKS_HELD from its own pid: the child
    migrates without trying the lock (which it could not take)."""
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    with st.source_lock("example_news", priv):
        monkeypatch.setenv(st.HELD_ENV, f"{os.getpid() + 1}:example_news")
        assert mig.main() == 0
    out = capsys.readouterr().out
    assert f"lock held by the caller ({st.HELD_ENV})" in out
    assert _migrations(priv / "example_news" / "store.db") == [(FILE, "migrate")]


def test_a_marker_from_this_pid_is_not_trusted(mig, priv, no_migrate_repo, monkeypatch, capsys):
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    with st.source_lock("example_news", priv):
        monkeypatch.setenv(st.HELD_ENV, f"{os.getpid()}:example_news")
        assert mig.main() == 1
    assert "example_news skipped, not migrated" in capsys.readouterr().out
    assert _migrations(priv / "example_news" / "store.db") == []


# --- Refusals: never guessed, never altered ---------------------------------

def test_a_store_with_no_identity_is_refused_and_nothing_is_created(mig, priv, capsys):
    db = _hand_store(priv, "nameless", "inferred", identity=False)
    assert mig.main() == 1
    out = capsys.readouterr().out
    assert "no private_store row naming a store type: refused, never guessed" in out
    assert _objects(db, "table") == set(ps.COMMON_TABLES) and _migrations(db) == []


def test_a_store_holding_another_types_table_is_refused(mig, priv, capsys):
    db = _hand_store(priv, "example_news", "inferred", tables=ps.COMMON_TABLES + ("inferred_calls",))
    assert mig.main() == 1
    assert "it holds table(s) not of type inferred: inferred_calls" in capsys.readouterr().out
    assert _objects(db, "table") == set(ps.COMMON_TABLES) | {"inferred_calls"} and _migrations(db) == []


def test_a_store_naming_another_source_is_refused(mig, priv, capsys):
    db = _hand_store(priv, "example_news", "inferred", row_source="other_news")
    assert mig.main() == 1
    assert "names source 'other_news', not its folder's 'example_news'" in capsys.readouterr().out
    assert _objects(db, "table") == set(ps.COMMON_TABLES)


def test_a_symlinked_source_folder_is_refused(mig, priv, tmp_path, no_migrate_repo, capsys):
    st.init_store("real_news", "inferred", repo=no_migrate_repo)
    elsewhere = _folder(tmp_path / "elsewhere")
    sqlite3.connect(str(elsewhere / "store.db")).close()
    (priv / "linked_news").symlink_to(elsewhere, target_is_directory=True)
    assert mig.main() == 1
    out = capsys.readouterr().out
    assert "linked_news" in out and "is a symlink" in out and "1 migrated (real_news)" in out
    assert _objects(elsewhere / "store.db", "table") == set()


def test_a_refused_store_is_rolled_back_whole(mig, priv, capsys):
    """A table of its type that lacks a declared column: the tables this run created in the same transaction are
    gone again, and nothing is recorded."""
    db = _hand_store(priv, "example_news", "inferred")
    common_triggers = _objects(db, "trigger")                  # the common tables' own, from their after_create hooks
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE inferred_observations (id INTEGER PRIMARY KEY, tier TEXT NOT NULL)")
    c.close()
    assert mig.main() == 1
    out = capsys.readouterr().out
    assert "table inferred_observations lacks column(s) text" in out and "rolled back" in out
    assert _objects(db, "table") == set(ps.COMMON_TABLES) | {"inferred_observations"}
    assert _objects(db, "trigger") == common_triggers and _migrations(db) == []


# --- The script as sp_deploy runs it: its own process ------------------------

def _run(env_extra, sports_db):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{sports_db}", **env_extra}
    env.pop(st.HELD_ENV, None)
    return subprocess.run([sys.executable, str(SCRIPT)], cwd=str(REPO), env=env, capture_output=True, text=True,
                          timeout=120)


def test_as_a_process_unset_is_one_line_exit_0(sports_db):
    r = _run({"SP_PRIVATE_DIR": ""}, sports_db)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout == f"private: SP_PRIVATE_DIR unset — no private store; nothing to migrate ({FILE} creates none)\n"


def test_as_a_process_a_store_is_migrated(priv, sports_db, tmp_path, no_migrate_repo):
    st.init_store("example_news", "inferred", repo=no_migrate_repo)
    r = _run({"SP_PRIVATE_DIR": str(priv), "SP_BACKUP_DIR": str(tmp_path / "backups")}, sports_db)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "private stores: 1 migrated (example_news)" in r.stdout
    assert _migrations(priv / "example_news" / "store.db") == [(FILE, "migrate")]
