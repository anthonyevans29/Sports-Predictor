"""#1379: the file merge-teams opens (ARCHITECT 2026-12-25 10:17 ET, addendum 808 item 2(a); 500 item 3(c)):
"(i) the dry run opens its file read-only, and refuses a file that is absent, creating nothing; (ii) --db COPY on the
dry run, the copy opened as 198 item 6(ii) has it, and refused with --apply; (iii) --apply refuses an absent live file
before it opens anything; (iv) a test for each, the absent-file tests asserting that no file exists afterwards."
Every database here is a throwaway file under tmp_path; never data/."""
import dataclasses
import hashlib
import os
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import cli
import src.db.database as dbm
from src.db.schema import Base, Competition, CompetitionTeam, Match, MatchStatus, Sport, Team
from src.ingestion import team_merge as tm

SRC = "api_american_football"
SIDECARS = ("-wal", "-shm", "-journal")


def run(*args):
    r = CliRunner().invoke(cli.cli, ["merge-teams", *args])
    assert r.exception is None or isinstance(r.exception, SystemExit), r.exception
    return r.exit_code, r.output


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def flat(text):
    return " ".join(text.split())


def names(folder):
    return sorted(p.name for p in Path(folder).iterdir())


@pytest.fixture
def fake_data(tmp_path, monkeypatch):
    """The --db fence's data/ is a folder of the test, never the checkout's."""
    from src.walters import mlb_pitchers_gate as mp
    data = tmp_path / "fake-data"
    data.mkdir()
    monkeypatch.setattr(mp, "_data_dirs", lambda: [data.resolve()])
    return data


@pytest.fixture
def point(tmp_path, monkeypatch, fake_data):
    """Point the app (its sessions, its engine, cli's and config's settings) at live/live.db, which does not exist."""
    import config
    path = tmp_path / "live" / "live.db"
    path.parent.mkdir()
    url = f"sqlite:///{path}"
    eng = create_engine(url, future=True)
    monkeypatch.setattr(dbm, "_engine", eng)
    monkeypatch.setattr(dbm, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                          expire_on_commit=False))
    new = dataclasses.replace(cli.settings, database_url=url)
    monkeypatch.setattr(cli, "settings", new)
    monkeypatch.setattr(config, "settings", new)
    yield path
    eng.dispose()


def fill(path):
    """One candidate pair, 'Hawai'i' and 'Hawai&#x27;i', each with a game on its own day. Returns the two ids."""
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        comp = Competition(sport=Sport.NFL, code="NCAA", name="NCAA", area="USA", type="LEAGUE")
        ts = [Team(sport=Sport.NFL, name=n, external_ids={SRC: i})
              for n, i in (("Hawai'i", "59"), ("Hawai&#x27;i", "901"), ("Wyoming", "70"))]
        s.add_all([comp, *ts])
        s.flush()
        for t, day in ((ts[0], 5), (ts[1], 12)):
            s.add(Match(sport=Sport.NFL, competition_id=comp.id, season="2026", status=MatchStatus.FINISHED,
                        utc_date=datetime(2026, 9, day, 20, 0), home_team_id=t.id, away_team_id=ts[2].id))
        s.add(CompetitionTeam(competition_id=comp.id, team_id=ts[1].id, season="2026"))
        s.commit()
        ids = ts[0].id, ts[1].id
    eng.dispose()
    return ids


@pytest.fixture
def live(point):
    return point, fill(point)


def backup(src, dst, wal=False):
    a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dst))
    a.backup(b)                                                      # the .backup API
    if wal:
        b.execute("PRAGMA journal_mode=WAL")
    a.close()
    b.close()
    return Path(dst)


def no_open(monkeypatch):
    """Every open the command could take fails the test: a refusal must come before all of them."""
    def boom(*a, **k):
        raise AssertionError("opened")
    monkeypatch.setattr(sqlite3, "connect", boom)
    monkeypatch.setattr(cli, "_verify_backup", boom)
    monkeypatch.setattr(dbm, "session_scope", boom)


# ------------------------------------------------------------------ (i) the dry run: read-only, never created

def test_the_dry_run_refuses_an_absent_file_and_creates_nothing(point, monkeypatch):
    rc, out = run()
    assert rc == 2 and flat(out) == flat(f"MERGE-TEAMS REFUSED: no database at {point}; merge-teams never creates one "
                                         "(law 5); nothing read")
    assert not point.exists() and names(point.parent) == []
    point.parent.rmdir()                                             # nor the folder it would stand in
    rc, out = run()
    assert rc == 2 and "never creates one" in flat(out) and not point.parent.exists()
    no_open(monkeypatch)
    assert run()[0] == 2                                             # refused before any open


def test_the_dry_run_cannot_write_its_file(live, monkeypatch):
    """SQLite itself refuses a write on the dry run's connection, and the file is byte for byte as it was."""
    path, (keep, other) = live
    before, real, tried = sha(path), tm.plan, []

    def plan(con):
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            con.execute("UPDATE teams SET name = 'x'")
        tried.append(1)
        return real(con)
    monkeypatch.setattr(tm, "plan", plan)
    rc, out = run()
    assert rc == 0 and tried == [1], out
    assert f"[candidate] --pair {keep}:{other}" in out and "references read from the live DB:" in out
    assert "MERGE-TEAMS · DRY RUN (nothing written) · candidate pairs 1 · listed and left 0" in out
    assert sha(path) == before and names(path.parent) == ["live.db"]


def test_the_dry_run_reads_a_wal_mode_live_file_with_rows_still_in_its_wal(live):
    """The live file's shape: WAL mode, a writer holding it open, a committed row not yet in the main file."""
    path, _ids = live
    w = sqlite3.connect(str(path))
    w.execute("PRAGMA journal_mode=WAL")
    w.execute("PRAGMA wal_autocheckpoint=0")
    w.execute("INSERT INTO teams (sport, name, external_ids) VALUES ('NFL', 'Texas A&amp;M', '{}')")
    w.commit()
    try:
        rc, out = run()
        assert rc == 0 and "carrying an HTML entity, by sport: NFL 2" in flat(out), out
    finally:
        w.close()


def test_a_wal_mode_live_file_nothing_holds_open_keeps_its_bytes(live):
    """The live file's usual shape. SQLite makes the -wal and the -shm on a read-only open and cannot remove them (as
    readonly_scope's open does); the database's own bytes do not change, and nothing else appears."""
    path, _ids = live
    w = sqlite3.connect(str(path))
    w.execute("PRAGMA journal_mode=WAL")
    w.close()
    assert names(path.parent) == ["live.db"]
    before = sha(path)
    rc, out = run()
    assert rc == 0 and "candidate pairs 1" in out and sha(path) == before
    assert set(names(path.parent)) <= {"live.db", "live.db-wal", "live.db-shm"}
    wal = path.with_name("live.db-wal")
    assert not wal.exists() or wal.stat().st_size == 0               # nothing waiting to be written


def test_a_live_file_sqlite_cannot_open_is_refused_in_one_line(live, monkeypatch):
    """No permission to read it, as SQLite reports it (a test run as root cannot be refused by the file's mode)."""
    def denied(*a, **k):
        raise sqlite3.OperationalError("unable to open database file")
    monkeypatch.setattr(sqlite3, "connect", denied)
    rc, out = run()
    assert rc == 2 and flat(out) == flat(f"MERGE-TEAMS REFUSED: {live[0]} cannot be read (OperationalError: unable to "
                                         "open database file); nothing written")


@pytest.mark.parametrize("err", [PermissionError(13, "Permission denied"), RuntimeError("Symlink loop")])
def test_a_live_path_that_cannot_be_checked_is_refused_in_one_line(live, monkeypatch, err):
    def boom(self, *a, **k):
        raise err
    with monkeypatch.context() as m:
        m.setattr(Path, "is_file", boom)
        rc, out = run()
    assert rc == 2 and f"cannot be read ({type(err).__name__}: " in flat(out) and "nothing read" in flat(out)


def test_a_directory_at_the_live_path_is_no_database(point):
    point.mkdir()
    rc, out = run()
    assert rc == 2 and "no database at" in flat(out) and names(point) == []


@pytest.mark.parametrize("name", ["a#b.db", "a%20b.db", "a b.db"])
def test_the_live_files_name_is_read_literally(live, monkeypatch, name):
    path, _ids = live
    odd = path.with_name(name)
    path.rename(odd)
    monkeypatch.setattr(cli, "settings", dataclasses.replace(cli.settings, database_url=f"sqlite:///{odd}"))
    rc, out = run()
    assert rc == 0 and "candidate pairs 1" in out and names(odd.parent) == [name]


def test_an_empty_file_is_refused_in_one_line_and_stays_empty(point):
    """What the old dry run left behind where no file had stood: 0 bytes."""
    point.touch()
    rc, out = run()
    assert rc == 2 and "cannot be read (OperationalError: no such table: teams)" in flat(out)
    assert point.stat().st_size == 0 and names(point.parent) == ["live.db"]


# --------------------------------------------------------------------------------------- (ii) --db COPY

@pytest.mark.parametrize("wal", [False, True])
def test_a_copy_reads_as_the_live_file_does_and_is_left_as_it_was(live, tmp_path, wal):
    path, _ids = live
    copy = backup(path, tmp_path / "copy.db", wal)
    before, live_before = sha(copy), sha(path)
    rc, want = run()
    rc2, out = run("--db", str(copy))
    assert (rc, rc2) == (0, 0), out
    head, _, rest = flat(out).partition("(mode=ro + immutable=1) ")
    assert head.strip() == f"MERGE-TEAMS · reads the copy {copy}"
    assert rest == flat(want).replace("read from the live DB:", "read from the copy:")
    assert sha(copy) == before and sha(path) == live_before
    assert not any(copy.with_name(copy.name + s).exists() for s in SIDECARS)


def test_a_copy_is_opened_with_immutable_beside_mode_ro(live, tmp_path, monkeypatch):
    copy, real, opened = backup(live[0], tmp_path / "copy.db"), sqlite3.connect, []

    def connect(db, *a, **k):
        opened.append(str(db))
        return real(db, *a, **k)
    monkeypatch.setattr(sqlite3, "connect", connect)
    assert run("--db", str(copy))[0] == 0
    assert opened == [copy.as_uri() + "?mode=ro&immutable=1"]        # the one open: the live file is not touched


def test_a_copy_is_read_where_no_live_file_exists_and_none_is_made(point, tmp_path):
    copy = tmp_path / "copy.db"
    fill(copy)
    rc, out = run("--db", str(copy))
    assert rc == 0 and "candidate pairs 1" in out and names(point.parent) == []


def test_db_with_apply_is_refused_before_any_open(live, tmp_path, monkeypatch):
    path, (keep, other) = live
    copy = backup(path, tmp_path / "copy.db")
    before = sha(copy), sha(path)
    with monkeypatch.context() as m:
        no_open(m)
        for db, *extra in ((str(copy),), (str(copy), "--pair", f"{keep}:{other}", "--backup", str(copy)), ("",)):
            rc, out = run("--db", db, "--apply", *extra)
            assert rc == 2 and "REFUSED: --db reads a copy and a copy is never written" in flat(out)
    assert (sha(copy), sha(path)) == before


def test_an_absent_copy_is_refused_and_not_created(live, tmp_path, monkeypatch):
    gone = tmp_path / "gone" / "copy.db"
    no_open(monkeypatch)
    rc, out = run("--db", str(gone))
    assert rc == 2 and out.startswith("MERGE-TEAMS REFUSED: ") and "no file at" in flat(out)
    assert not gone.exists() and not gone.parent.exists()


@pytest.mark.parametrize("case", ["the live file", "a hard link to it", "under data/", "a sidecar", "empty"])
def test_a_copy_that_is_none_is_refused_before_any_open(live, tmp_path, fake_data, monkeypatch, case):
    path, _ids = live
    copy = backup(path, tmp_path / "copy.db")
    db, words = {"the live file": (path, "configured database"), "a hard link to it": (tmp_path / "l.db", "configured "
                 "database"), "under data/": (fake_data / "c.db", "law 5"), "a sidecar": (copy, "-wal sidecar"),
                 "empty": ("", "--db is empty")}[case]
    if case == "a hard link to it":
        os.link(path, db)
    elif case == "under data/":
        backup(path, db)
    elif case == "a sidecar":
        copy.with_name("copy.db-wal").touch()
    no_open(monkeypatch)
    rc, out = run("--db", str(db))
    assert rc == 2 and out.startswith("MERGE-TEAMS REFUSED: ") and words in flat(out), out


def test_the_file_the_sessions_are_bound_to_is_live_too(live, tmp_path, monkeypatch):
    """The app's sessions bound to another file than the configured one: that file is live, never a copy."""
    bound = backup(live[0], tmp_path / "bound.db")
    eng = create_engine(f"sqlite:///{bound}")
    monkeypatch.setattr(dbm, "SessionLocal", sessionmaker(bind=eng))
    no_open(monkeypatch)
    rc, out = run("--db", str(bound))
    assert rc == 2 and "is the live DB: --db reads a .backup copy only" in flat(out)
    eng.dispose()


def test_a_copy_that_is_not_a_database_is_refused_in_one_line(live, tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_text("not a database " * 100)
    rc, out = run("--db", str(bad))
    assert rc == 2 and "cannot be read (DatabaseError: file is not a database)" in flat(out)


# ------------------------------------------------------------------------------------------ (iii) --apply

def test_apply_refuses_an_absent_live_file_before_it_opens_anything(point, tmp_path, monkeypatch):
    """The backup named is good: the refusal is the live file's, and the backup is not opened either."""
    good = tmp_path / "good.backup"
    keep, other = fill(good)
    with monkeypatch.context() as m:
        no_open(m)
        rc, out = run("--apply", "--pair", f"{keep}:{other}", "--backup", str(good))
    assert rc == 2 and "never creates one" in flat(out)
    assert not point.exists() and names(point.parent) == []
    assert run("--apply", "--pair", f"{keep}:{other}", "--backup", str(good))[0] == 2      # and with every open real
    assert not point.exists() and names(point.parent) == []


def test_apply_refuses_when_the_file_the_sessions_open_is_absent(live, tmp_path, monkeypatch):
    """A percent escape in the URL: this command names the file literally, SQLAlchemy 2.1 decodes it. The backup check
    counts the live teams through a session, whose open would create that second file."""
    path, (keep, other) = live
    good = backup(path, tmp_path / "good.backup")
    eng = create_engine(f"sqlite:///{path.with_name('other.db')}")
    monkeypatch.setattr(dbm, "SessionLocal", sessionmaker(bind=eng))
    no_open(monkeypatch)
    rc, out = run("--apply", "--pair", f"{keep}:{other}", "--backup", str(good))
    assert rc == 2 and "other.db; merge-teams never creates one" in flat(out) and names(path.parent) == ["live.db"]
    eng.dispose()


def test_the_sessions_file_is_checked_as_sqlalchemy_opens_it(live, tmp_path, monkeypatch):
    """link/../live.db: the system follows the link before the '..', SQLAlchemy drops both as text. Here the first is
    the live file and the second is absent; a session's open would create it."""
    path, (keep, other) = live
    good = backup(path, tmp_path / "good.backup")
    (path.parent / "real").mkdir()
    here = tmp_path / "here"
    here.mkdir()
    (here / "link").symlink_to(path.parent / "real")
    odd = f"{here}/link/../live.db"
    assert Path(odd).samefile(path)
    monkeypatch.setattr(cli, "settings", dataclasses.replace(cli.settings, database_url=f"sqlite:///{odd}"))
    eng = create_engine(f"sqlite:///{odd}")
    monkeypatch.setattr(dbm, "SessionLocal", sessionmaker(bind=eng))
    rc, out = run("--apply", "--pair", f"{keep}:{other}", "--backup", str(good))
    assert rc == 2 and "never creates one" in flat(out) and names(here) == ["link"]
    eng.dispose()


@pytest.mark.parametrize("err", [PermissionError(13, "Permission denied"), RuntimeError("Symlink loop")])
def test_a_copy_that_cannot_be_compared_with_the_live_file_is_refused(live, tmp_path, monkeypatch, err):
    def boom():
        raise err
    copy = backup(live[0], tmp_path / "copy.db")
    monkeypatch.setattr(cli, "_live_db_files", boom)
    rc, out = run("--db", str(copy))
    assert rc == 2 and f"cannot be checked against it ({type(err).__name__}: " in flat(out)


def test_the_applys_own_open_never_creates_a_file(live, tmp_path, monkeypatch):
    """The live file goes between the check and the apply's own open (mode=rw): refused, not made again."""
    path, (keep, other) = live
    good = backup(path, tmp_path / "good.backup")
    monkeypatch.setattr(cli, "_verify_backup", lambda *a: path.unlink())
    rc, out = run("--apply", "--pair", f"{keep}:{other}", "--backup", str(good))
    assert rc == 2 and "cannot be read (OperationalError: " in flat(out) and names(path.parent) == []


def test_apply_still_merges_the_named_pair(live, tmp_path):
    path, (keep, other) = live
    good = backup(path, tmp_path / "good.backup")
    rc, out = run("--apply", "--pair", f"{keep}:{other}", "--backup", str(good))
    assert rc == 0 and f"MERGED team {other} into {keep}" in flat(out) and "teams 3 -> 2" in flat(out), out
    con = sqlite3.connect(str(path))
    assert [r[0] for r in con.execute("SELECT id FROM teams WHERE id IN (?, ?)", (keep, other))] == [keep]
    assert con.execute("SELECT COUNT(*) FROM matches WHERE home_team_id = ?", (keep,)).fetchone()[0] == 2
    con.close()


# --------------------------------------------------------------------------------------------- the docs

def test_the_cli_md_row_names_the_option():
    text = (Path(cli.__file__).parent / "docs" / "CLI.md").read_text(encoding="utf-8")
    row = next(ln for ln in text.splitlines() if ln.startswith("| `merge-teams` |"))
    assert "`--db COPY`" in row and "`mode=ro` with `immutable=1`" in row and "addendum 808 item 2(a)" in row
