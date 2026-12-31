"""#1089 for scripts/ncaa_rekey_receipt.py (ARCHITECT 2026-11-27 20:05 ET, addendum 582 item 4): the app's configured
database keeps its open (sp_common.ro_connect; open_read, #421's fallback, under --reconstruct-merges); any other --db
is a copy, opened mode=ro&immutable=1 with no fallback, refused before any open (exit 2, nothing read) under data/,
with a sidecar beside it, or absent. Copies here are throwaway WAL files in tmp; the provider is never asked."""
import sqlite3
import sys
from pathlib import Path

import pytest

from src.walters import db_copy as dc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ncaa_rekey_receipt as rr  # noqa: E402

NOW = "2092-10-03T16:48:00"


def _tables(con):
    con.execute("CREATE TABLE competitions (id INTEGER PRIMARY KEY, code TEXT, sport TEXT DEFAULT 'NFL')")
    con.execute("CREATE TABLE teams (id INTEGER PRIMARY KEY, name TEXT, sport TEXT DEFAULT 'NFL', short_name TEXT, "
                "tla TEXT, area TEXT, founded INTEGER, venue TEXT, external_ids TEXT)")
    con.execute("CREATE TABLE matches (id INTEGER PRIMARY KEY, competition_id INTEGER, home_team_id INTEGER, "
                "away_team_id INTEGER, utc_date TEXT, status TEXT, status_raw TEXT, home_score INTEGER, "
                "away_score INTEGER, external_ids TEXT)")
    con.execute("CREATE TABLE odds (id INTEGER PRIMARY KEY, match_id INTEGER REFERENCES matches(id))")
    con.execute("CREATE TABLE odds_snapshots (id INTEGER PRIMARY KEY, match_id INTEGER REFERENCES matches(id))")
    con.execute("INSERT INTO competitions (id, code) VALUES (1, 'C1089')")
    con.execute("INSERT INTO teams (id, name) VALUES (1, 'Georgia 1089'), (2, 'Alabama 1089')")
    con.execute("INSERT INTO matches VALUES (7, 1, 2, 1, '2092-10-03T19:48:00', 'SCHEDULED', 'NS', NULL, NULL, "
                "'{\"api_american_football\": \"23612\"}')")
    con.commit()


def wal_copy(p: Path) -> Path:
    """A fresh .backup-like copy: a WAL-mode file with the receipt's tables, its sidecars checkpointed away."""
    con = sqlite3.connect(p)
    con.execute("PRAGMA journal_mode=WAL")
    _tables(con)
    con.close()
    for s in dc.SIDECARS:
        p.with_name(p.name + s).unlink(missing_ok=True)
    return p


def _no_open(monkeypatch):
    """Every open the script could take fails the test: the refusal must come before any of them."""
    def boom(*a, **k):
        raise AssertionError("opened")
    monkeypatch.setattr(rr.c, "ro_connect", boom)
    monkeypatch.setattr(rr, "open_read", boom)
    monkeypatch.setattr(dc, "connect_copy", boom)
    monkeypatch.setattr(sqlite3, "connect", boom)


def test_a_copy_is_read_through_immutable_and_leaves_no_sidecar(tmp_path, capsys):
    p = wal_copy(tmp_path / "copy.db")
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW, "--ids", "7"]) == 0
    out = capsys.readouterr().out
    assert "(read-only, copy: mode=ro&immutable=1)" in out
    assert "1. rows 1 ·" in out and "id 7 · Georgia 1089 @ Alabama 1089" in out
    assert dc.sidecars(p) == []                                       # no -wal, no -shm beside it


def test_reconstruct_on_a_copy_takes_the_copy_open_not_the_fallback(tmp_path, capsys, monkeypatch):
    p = wal_copy(tmp_path / "copy.db")
    pre = tmp_path / "pre.backup"                                     # rollback-journal file: the --backup's own open
    con = sqlite3.connect(pre)
    _tables(con)
    con.close()
    opened = []
    real = rr.open_read

    def record(path):
        opened.append(Path(path))
        return real(path)
    monkeypatch.setattr(rr, "open_read", record)
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW, "--reconstruct-merges",
                    "--backup", str(pre)]) == 0
    out = capsys.readouterr().out
    assert "RECONSTRUCTION: merges 0" in out
    assert opened == [pre]                                            # the --db copy never reaches open_read
    assert dc.sidecars(p) == []


def test_a_copy_with_a_wal_sidecar_is_refused_exit_2_nothing_opened(tmp_path, capsys, monkeypatch):
    p = wal_copy(tmp_path / "copy.db")
    p.with_name(p.name + "-wal").write_bytes(b"")
    _no_open(monkeypatch)
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW]) == dc.EXIT_REFUSED == 2
    out = capsys.readouterr().out
    assert out.startswith("REFUSED: ") and "-wal sidecar (copy.db-wal)" in out and "NCAA RE-KEY RECEIPT" not in out


def test_an_absent_db_is_refused_exit_2_and_not_created(tmp_path, capsys, monkeypatch):
    p = tmp_path / "absent.db"
    _no_open(monkeypatch)
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW]) == 2
    out = capsys.readouterr().out
    assert out.startswith("REFUSED: ") and "no file at" in out and "NCAA RE-KEY RECEIPT" not in out
    assert not p.exists() and dc.sidecars(p) == []
    assert "nothing created, nothing read" in out and "the gate never creates one" not in out


def test_a_copy_under_data_is_refused_exit_2_nothing_opened(tmp_path, capsys, monkeypatch):
    from src.walters import mlb_pitchers_gate as mp
    data = tmp_path / "data"                                          # a tmp data/: the repo's own is never touched
    data.mkdir()
    p = wal_copy(data / "x.db")
    monkeypatch.setattr(mp, "_data_dirs", lambda: [data.resolve()])
    _no_open(monkeypatch)
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW]) == 2
    out = capsys.readouterr().out
    assert out.startswith("REFUSED: ") and "under the repo's data/" in out and "NCAA RE-KEY RECEIPT" not in out
    assert len(out.strip().splitlines()) == 1 and dc.sidecars(p) == []


def test_an_empty_db_is_refused_exit_2_nothing_opened(capsys, monkeypatch):
    _no_open(monkeypatch)
    assert rr.main(["--competition", "C1089", "--db", "", "--now", NOW]) == 2
    out = capsys.readouterr().out
    assert out.startswith("REFUSED: --db is empty: ") and "NCAA RE-KEY RECEIPT" not in out
    assert len(out.strip().splitlines()) == 1


@pytest.mark.parametrize("kind", ["not_sqlite", "missing_table"])
def test_an_unreadable_copy_is_refused_one_line_exit_2(tmp_path, capsys, kind):
    p = tmp_path / "bad.db"
    if kind == "not_sqlite":
        p.write_bytes(b"this is not a SQLite file at all, nothing but bytes" * 100)
    else:                                                             # a SQLite file without the odds table
        con = sqlite3.connect(p)
        con.execute("CREATE TABLE competitions (id INTEGER PRIMARY KEY, code TEXT)")
        con.execute("CREATE TABLE teams (id INTEGER PRIMARY KEY, name TEXT)")
        con.commit()
        con.close()
    before = sorted(x.name for x in tmp_path.iterdir())
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW]) == 2
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith(f"REFUSED: --db {p.resolve()}: cannot be read through")
    assert ("DatabaseError" if kind == "not_sqlite" else "OperationalError") in lines[0]
    assert "NCAA RE-KEY RECEIPT" not in out and "Traceback" not in out
    assert sorted(x.name for x in tmp_path.iterdir()) == before       # nothing created beside it


UNREADABLE = {        # what the copy lacks or holds -> the error's class and SQLite's own words, never a stored value
    "a column the ORM maps": ("ALTER TABLE teams DROP COLUMN short_name", "OperationalError: no such column: "
                                                                          "teams.short_name"),
    "a sport our enum lacks": ("UPDATE competitions SET sport = 'CURLING 842'", "LookupError"),
    "text that is not UTF-8": ("UPDATE teams SET name = CAST(X'FF383432' AS TEXT)", "OperationalError"),
    "ids that are not JSON": ("UPDATE teams SET external_ids = '{842'", "JSONDecodeError"),
    "a column load() reads": ("ALTER TABLE matches DROP COLUMN status_raw", "OperationalError: no such column: "
                                                                            "status_raw")}


@pytest.mark.parametrize("extra", [[], ["--reconstruct-merges"]])
@pytest.mark.parametrize("case", sorted(UNREADABLE))
def test_a_copy_that_opens_and_cannot_be_read_whole_is_refused_one_line_exit_2(tmp_path, capsys, monkeypatch, case, extra):
    """Addendum 842 item 1(b)(i): "a copy that the ORM cannot read now ends in a traceback: it is refused in the script's
    own one line". The live file keeps its traceback: its fault is the machine's, not an argument's."""
    sql, said = UNREADABLE[case]
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    _tables(con)
    con.execute(sql)
    con.commit()
    con.close()
    before = p.read_bytes()
    argv = ["--competition", "C1089", "--now", NOW, *extra, *(["--backup", str(p)] if extra else [])]
    assert rr.main([*argv, "--db", str(p)]) == 2
    out = capsys.readouterr().out
    assert out == (f"REFUSED: --db {p.resolve()}: the copy cannot be read whole ({said}); no fallback; no count "
                   "printed\n")
    assert p.read_bytes() == before and [x.name for x in tmp_path.iterdir()] == ["old.db"]
    monkeypatch.setattr(rr, "db_kind", lambda arg: ("live", p))
    with pytest.raises(Exception) as e:
        rr.main(argv)
    assert not isinstance(e.value, SystemExit) and capsys.readouterr().out == ""


def test_a_bug_of_ours_is_never_read_as_a_bad_copy(tmp_path, capsys, monkeypatch):
    p = wal_copy(tmp_path / "copy.db")

    def bug(*a):
        raise KeyError("ours")
    monkeypatch.setattr(rr, "placeholder_ids", bug)
    with pytest.raises(KeyError):
        rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW])
    assert "REFUSED" not in capsys.readouterr().out


def test_reconstruct_on_an_unreadable_copy_is_refused_one_line_exit_2(tmp_path, capsys, monkeypatch):
    p = wal_copy(tmp_path / "copy.db")
    pre = tmp_path / "pre.backup"
    con = sqlite3.connect(pre)
    _tables(con)
    con.close()

    def unreadable(path):                                             # the copy turns unreadable after main's probe
        raise dc.CopyRefused(f"REFUSED: --db {path}: cannot be read through a mode=ro&immutable=1 URI "
                             "(DatabaseError: file is not a database); no fallback; nothing read")
    real = rr.open_copy
    calls = []

    def second_fails(path):
        calls.append(path)
        return real(path) if len(calls) == 1 else unreadable(path)
    monkeypatch.setattr(rr, "open_copy", second_fails)
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW, "--reconstruct-merges",
                    "--backup", str(pre)]) == 2
    out = capsys.readouterr().out
    assert out.strip().splitlines()[-1].startswith("REFUSED: --db ") and "RECONSTRUCTION" not in out
    assert dc.sidecars(p) == []


def test_the_configured_database_keeps_its_live_open(tmp_path, capsys, monkeypatch):
    p = wal_copy(tmp_path / "live.db")
    monkeypatch.setattr(dc, "app_db", lambda: p.resolve())
    calls = []
    real = rr.c.ro_connect

    def record(path):
        calls.append(path)
        return real(path)
    monkeypatch.setattr(rr.c, "ro_connect", record)

    def no_copy(*a, **k):
        raise AssertionError("copy open taken for the live file")
    monkeypatch.setattr(dc, "connect_copy", no_copy)
    assert rr.main(["--competition", "C1089", "--db", str(p), "--now", NOW]) == 0
    assert calls == [Path(str(p))]
    out = capsys.readouterr().out
    assert f"db {p} (read-only) ·" in out and "immutable" not in out


def test_no_db_keeps_the_live_open(tmp_path, capsys, monkeypatch):
    p = wal_copy(tmp_path / "configured.db")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{p}")
    calls = []
    real = rr.c.ro_connect

    def record(path):
        calls.append(path)
        return real(path)
    monkeypatch.setattr(rr.c, "ro_connect", record)
    monkeypatch.setattr(dc, "classify", lambda db: pytest.fail("classify asked without a --db"))
    assert rr.main(["--competition", "C1089", "--now", NOW]) == 0
    assert calls == [p]
    assert f"db {p} (read-only) ·" in capsys.readouterr().out


def test_the_db_help_line_says_the_rule(capsys):
    with pytest.raises(SystemExit):
        rr.main(["--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    for words in ("configured database keeps its open", "mode=ro&immutable=1", "under data/", "-wal/-shm/-journal",
                  "absent", "the live file's alone",
                  "a machine whose configuration is not loaded reads its own live file as a copy under data/ and "
                  "refuses (addendum 582 item 4)"):
        assert words in help_text


@pytest.mark.parametrize("extra", [[], ["--reconstruct-merges"]])
def test_a_copy_sqlite_cannot_open_is_refused_one_line_exit_2(tmp_path, capsys, monkeypatch, extra):
    """A copy that passes the fence but that SQLite cannot open through mode=ro&immutable=1 (db_copy.connect_copy's
    CopyRefused, commit 7a66e7f8): through main, exactly one REFUSED line naming the path, exit 2, no traceback, no
    receipt, nothing created beside it. The stub refuses only an immutable=1 URI; every other connect is the real one."""
    p = wal_copy(tmp_path / "copy.db")
    pre = tmp_path / "pre.backup"                                     # rollback-journal file: the --backup's own open
    con = sqlite3.connect(pre)
    _tables(con)
    con.close()
    real = dc.sqlite3.connect
    refused = []

    def stub(database, *a, **k):
        if "immutable=1" in str(database):
            refused.append(str(database))
            raise sqlite3.OperationalError("unable to open database file")
        return real(database, *a, **k)
    monkeypatch.setattr(dc.sqlite3, "connect", stub)
    args = ["--competition", "C1089", "--db", str(p), "--now", NOW] + (extra and extra + ["--backup", str(pre)])
    before = sorted(x.name for x in tmp_path.iterdir())
    assert rr.main(args) == dc.EXIT_REFUSED == 2
    cap = capsys.readouterr()
    out = cap.out
    assert cap.err == ""
    lines = out.strip().splitlines()
    assert refused == [dc.copy_uri(p.resolve())]                       # the copy open was asked, once, and failed
    assert len(lines) == 1
    assert lines[0] == (f"REFUSED: --db {p.resolve()}: cannot be opened through a mode=ro&immutable=1 URI "
                        "(OperationalError); no fallback; nothing read")
    assert "NCAA RE-KEY RECEIPT" not in out and "RECONSTRUCTION" not in out and "Traceback" not in out
    assert sorted(x.name for x in tmp_path.iterdir()) == before       # nothing created beside it
    assert dc.sidecars(p) == []
