"""THE LIVE DB IS NOT ITS OWN BACKUP (ARCHITECT, addendum 613 item 5; #1219). `_verify_backup` refused a --backup
under this project's data/ (law 5) but took any other path to the live file: the live DB named by its own path, or by a
hard link to it, passed every later check (it opens read-only, its integrity is ok, its count equals the live DB's,
because it IS the live DB), and the --apply then wrote with no independent copy behind it. The check added after the
data/ one refuses a --backup that is the same file as the live DB (`Path.samefile`: by path or by hard link), naming
the check, exit 2, nothing written.

Each of the seven writing commands that call `_verify_backup` is driven here to that call, with the live DB's own path
and a hard link to it as --backup: exit 2, the check's REFUSED line, the DB file byte-for-byte as it was, and no
provider or exchange call (every write / provider entry point the command reaches after the check is stubbed to record
it; `requests` is stubbed to record any HTTP request). Every DB is a throwaway SQLite file under tmp_path; nothing reads
or writes data/ (the data/-order test points cli's own __file__ at a tmp_path project, so its data/ is a tmp folder)."""
import dataclasses
import hashlib
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import click
import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.adapters.kalshi import KalshiAdapter
from tests import test_kalshi_history_anchored_chain as C
from tests import test_kalshi_history_identity_hold as T

db, alcs, waits = T.db, T.alcs, T.waits          # the identity hold's fixtures (a migrated throwaway DB), by name

CHECK = "REFUSED [check: not the live DB]"
DATA_CHECK = "REFUSED [check: not under the project's data/]"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sidecars(path):
    return sorted(p.name for p in Path(path).parent.iterdir() if p.name.startswith(Path(path).name + "-"))


def _backup(src, dst):
    a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dst))
    with b:
        a.backup(b)                                  # the .backup API, as the operator takes it
    a.close()
    b.close()
    return Path(dst)


def target(kind, live, tmp_path):
    """--backup as the live DB's own path, or as a hard link to it (another name, the same file)."""
    if kind == "the live path":
        return Path(live)
    link = tmp_path / "links" / "hardlink-to-live.db"
    link.parent.mkdir(parents=True, exist_ok=True)
    os.link(str(live), str(link))
    assert link.samefile(live) and link != Path(live)
    return link


KINDS = ["the live path", "a hard link to it"]


@pytest.fixture
def net(monkeypatch):
    """Any HTTP request through requests is recorded and refused: a test that reaches one fails on the record."""
    import requests
    got = []

    def refused(self, method, url, *a, **kw):
        got.append((method, url))
        raise AssertionError(f"a test made an HTTP request: {method} {url}")
    monkeypatch.setattr(requests.sessions.Session, "request", refused)
    return got


@pytest.fixture
def live(tmp_path, monkeypatch):
    """A throwaway live DB of its own: the app's engine, its sessions and cli's settings.database_url (merge-teams
    opens that one directly) all name tmp_path/live/live.db; the laptop's MLB path (no fallback). A few rows so the
    file is not empty."""
    import cli
    import src.db.database as dbm
    from src.db.schema import Competition, Match, MatchStatus, Sport, Team

    path = tmp_path / "live" / "live.db"
    path.parent.mkdir()
    url = f"sqlite:///{path}"
    eng = create_engine(url, future=True)
    monkeypatch.setattr(dbm, "_engine", eng)
    monkeypatch.setattr(dbm, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                          expire_on_commit=False))
    monkeypatch.setattr(cli, "settings", dataclasses.replace(cli.settings, database_url=url))
    monkeypatch.delenv("SP_SKIP_FAMILIES", raising=False)
    dbm.init_db()
    with dbm.session_scope() as s:
        comp = Competition(sport=Sport.MLB, code="MLB", name="MLB", area="USA", type="LEAGUE")
        h, a = Team(sport=Sport.MLB, name="Home Club"), Team(sport=Sport.MLB, name="Away Club")
        s.add_all([comp, h, a])
        s.flush()
        s.add(Match(sport=Sport.MLB, competition_id=comp.id, season="2026", status=MatchStatus.SCHEDULED,
                    utc_date=datetime(2026, 10, 18, 21, 8), home_team_id=h.id,
                    away_team_id=a.id))
    eng.dispose()
    yield path
    eng.dispose()


def _stub(monkeypatch, calls, obj, name):
    """Replace obj.name with a recorder that refuses (so even a run past the check writes nothing)."""
    def rec(*a, **kw):
        calls.append(name)
        raise RuntimeError(f"reached {name} past the backup check")
    monkeypatch.setattr(obj, name, rec)


def stubs(monkeypatch):
    """Every entry point the five DB commands reach after `_verify_backup`: their writers and provider adapters."""
    import cli
    from src.ingestion import match_dedupe as md
    from src.ingestion import mlb_orphans as mo
    from src.ingestion import mlb_twins as mt
    from src.ingestion import team_merge as tm
    from src.walters import clv_restate as cr
    calls = []
    for obj, name in ((md, "run"), (md, "orphans"), (cli, "_dedupe_orphans"), (tm, "plan"), (tm, "apply"),
                      (mo, "run"), (cli, "_adapter_for_competition"), (mt, "run"), (cr, "restate")):
        _stub(monkeypatch, calls, obj, name)
    return calls


# The minimum each command needs to reach `_verify_backup` (read from each body): merge-teams a parsable --pair;
# retire-orphans MLB, no fallback, a digit season, a DB file and --match-ids; dedupe-mlb-twins a DB file and --gamepks.
DB_COMMANDS = {
    "dedupe-matches": ["dedupe-matches", "--competition", "NCAA", "--apply"],
    "merge-teams": ["merge-teams", "--apply", "--pair", "1:2"],
    "retire-orphans": ["retire-orphans", "--competition", "MLB", "--season", "2026", "--apply", "--match-ids", "1"],
    "dedupe-mlb-twins": ["dedupe-mlb-twins", "--apply", "--gamepks", "849816"],
    "clv-restate": ["clv-restate", "--apply"],
}


def _refused_and_untouched(res, live_path, before_sha, before_side, calls, net):
    assert res.exit_code == 2, res.output
    assert CHECK in res.output, res.output
    assert "backup verified:" not in res.output
    assert sha(live_path) == before_sha
    assert sidecars(live_path) == before_side
    assert calls == [] and net == []


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("command", list(DB_COMMANDS))
def test_each_db_command_refuses_the_live_db_as_its_backup(live, tmp_path, monkeypatch, net, command, kind):
    import cli
    calls = stubs(monkeypatch)
    bp = target(kind, live, tmp_path)
    before_sha, before_side = sha(live), sidecars(live)
    res = CliRunner().invoke(cli.cli, DB_COMMANDS[command] + ["--backup", str(bp)])
    _refused_and_untouched(res, live, before_sha, before_side, calls, net)
    assert str(Path(live).resolve()) in res.output              # the line names the live file it is


@pytest.mark.parametrize("command", list(DB_COMMANDS))
def test_each_db_command_still_takes_a_genuine_backup(live, tmp_path, monkeypatch, net, command):
    """No false refusal: an independent .backup copy passes `_verify_backup` and the command goes on to its first
    stubbed step (which refuses, so nothing is written here either)."""
    import cli
    calls = stubs(monkeypatch)
    (tmp_path / "bk").mkdir()
    good = _backup(live, tmp_path / "bk" / "good.backup")
    before_sha = sha(live)
    res = CliRunner().invoke(cli.cli, DB_COMMANDS[command] + ["--backup", str(good)])
    assert CHECK not in res.output
    assert "backup verified:" in res.output, res.output
    assert len(calls) == 1 and net == []
    assert sha(live) == before_sha


# ---- the two exchange commands (their writing mode: no --dry-run) ---------------------------------------------------

@pytest.fixture
def exchange(monkeypatch):
    """Every exchange call the kalshi commands make goes through KalshiAdapter._get: recorded and refused here."""
    got = []

    def rec(self, path, params=None):
        got.append(path)
        raise AssertionError(f"an exchange call: {path}")
    return got, (lambda: monkeypatch.setattr(KalshiAdapter, "_get", rec))


@pytest.mark.parametrize("kind", KINDS)
def test_place_held_refuses_the_live_db_as_its_backup(alcs, tmp_path, exchange, net, kind):
    import cli
    T._monday(alcs)                                  # the Monday pull, by the tests' own fake exchange (no network)
    got, arm = exchange
    arm()
    bp = target(kind, alcs, tmp_path)
    before_sha, before_side, before_rows = sha(alcs), sidecars(alcs), T.rows()
    assert before_rows[f"{T.E16}-TB"]["match_id"] is None
    res = CliRunner().invoke(cli.cli, ["kalshi-history", "place-held", "--ticker", f"{T.E16}-TB", "--match-id",
                                       str(T.G4), "--ruling", T.RULING, "--backup", str(bp)])
    _refused_and_untouched(res, alcs, before_sha, before_side, got, net)
    assert T.rows() == before_rows


@pytest.mark.parametrize("kind", KINDS)
def test_place_chain_refuses_the_live_db_as_its_backup(alcs, tmp_path, exchange, net, kind):
    import cli
    C.world(alcs)                                    # E17 and E19 held behind the anchor E16, ruled onto 50550
    got, arm = exchange
    arm()
    bp = target(kind, alcs, tmp_path)
    before_sha, before_side, before_rows = sha(alcs), sidecars(alcs), T.rows()
    res = CliRunner().invoke(cli.cli, ["kalshi-history", "place-chain", "--anchor", T.E16, "--ruling", T.RULING,
                                       "--backup", str(bp)])
    _refused_and_untouched(res, alcs, before_sha, before_side, got, net)
    assert T.rows() == before_rows and T.rows()[f"{T.E17}-TB"]["match_id"] is None


def test_place_held_still_takes_a_genuine_backup(alcs, tmp_path, monkeypatch, net):
    """No false refusal on the exchange path: an independent .backup verifies and the row is placed (the tests' own
    fake exchange answers the candle call)."""
    import cli
    T._monday(alcs)
    fake = T.Fake(candles={f"{T.E16}-TB": T.candles_at(T.K4)})
    monkeypatch.setattr(KalshiAdapter, "_get", lambda self, path, params=None: fake._get(path, params))
    (tmp_path / "bk").mkdir()
    good = _backup(alcs, tmp_path / "bk" / "good.backup")
    res = CliRunner().invoke(cli.cli, ["kalshi-history", "place-held", "--ticker", f"{T.E16}-TB", "--match-id",
                                       str(T.G4), "--ruling", T.RULING, "--backup", str(good)])
    assert res.exit_code == 0, res.output
    assert CHECK not in res.output and "backup verified:" in res.output
    assert T.rows()[f"{T.E16}-TB"]["match_id"] == T.G4 and net == []


# ---- (a) _live_db_files --------------------------------------------------------------------------------------------

def _point(monkeypatch, bind_url, settings_url):
    import cli
    import src.db.database as dbm
    monkeypatch.setattr(dbm, "SessionLocal", SimpleNamespace(kw={"bind": SimpleNamespace(url=bind_url)}))
    monkeypatch.setattr(cli, "settings", dataclasses.replace(cli.settings, database_url=settings_url))


def test_live_db_files_names_the_bind_s_file_and_the_settings_file(tmp_path, monkeypatch):
    import cli
    a, b = tmp_path / "bound.db", tmp_path / "configured.db"
    a.write_bytes(b"")
    b.write_bytes(b"")
    _point(monkeypatch, f"sqlite:///{a}", f"sqlite:///{b}")
    assert cli._live_db_files() == [a.resolve(), b.resolve()]
    _point(monkeypatch, f"sqlite:///{a}", f"sqlite:///{a}?mode=ro")            # one file, named once; query dropped
    assert cli._live_db_files() == [a.resolve()]
    _point(monkeypatch, f"sqlite:///file:{a}?mode=ro&uri=true", "postgresql://u@h/db")   # file: URI form
    assert cli._live_db_files() == [a.resolve()]


def test_live_db_files_is_empty_without_a_sqlite_file(tmp_path, monkeypatch):
    import cli
    _point(monkeypatch, "postgresql://u@h/db", "mysql://u@h/db")                # non-SQLite: no file
    assert cli._live_db_files() == []
    _point(monkeypatch, "sqlite://", "sqlite:///:memory:")                      # in memory: no file
    assert cli._live_db_files() == []
    missing = tmp_path / "nope" / "missing.db"
    _point(monkeypatch, f"sqlite:///{missing}", f"sqlite:///{missing}")         # a file that does not exist
    assert cli._live_db_files() == []
    assert not missing.exists() and not missing.parent.exists()                # and nothing was created
    d = tmp_path / "adir"
    d.mkdir()
    _point(monkeypatch, f"sqlite:///{d}", "sqlite://")                          # a directory is not a file
    assert cli._live_db_files() == []


def test_live_db_files_reads_the_decoded_path_never_the_url_string(tmp_path, monkeypatch):
    """#1219's review (P2): str(engine.url) percent-encodes '#', '@', ':' and non-ASCII, so a parse of the string
    form misses such a file and the live DB passes as its own backup. The path is SQLAlchemy's decoded url.database,
    for a URL object (the bind) and a string (DATABASE_URL, escaped or not); sqlite+pysqlite is SQLite too."""
    import cli
    from sqlalchemy import create_engine
    d = tmp_path / "Jos\u00e8 #1 @x:y"
    d.mkdir()
    live = d / "live.db"
    live.write_bytes(b"")
    eng = create_engine("sqlite:///" + str(live))
    # str(eng.url) percent-encodes these characters under SQLAlchemy 2.1, not under 2.0: the parse must not care
    _point(monkeypatch, eng.url, "sqlite://")
    assert cli._live_db_files() == [live.resolve()]
    from urllib.parse import quote
    from sqlalchemy.engine import make_url
    esc = "sqlite:///" + quote(str(live))                                      # an escaped DATABASE_URL: SQLAlchemy
    opened = Path(make_url(esc).database)                                      # 2.1 decodes it, 2.0 keeps it literal;
    opened.parent.mkdir(parents=True, exist_ok=True)                           # the file the engine opens is named
    opened.write_bytes(b"") if not opened.exists() else None
    _point(monkeypatch, "sqlite://", esc)
    assert opened.resolve() in cli._live_db_files()
    _point(monkeypatch, "sqlite+pysqlite:///" + str(live), "sqlite://")        # the dialect+driver form
    assert cli._live_db_files() == [live.resolve()]
    eng.dispose()


def test_live_db_files_names_the_literal_file_merge_teams_opens(tmp_path, monkeypatch):
    """Codex P2 on #1220: merge-teams opens settings.database_url.replace("sqlite:///", "") with sqlite3, escapes
    kept literally, while SQLAlchemy decodes them. Where both files exist, both are live and both are named."""
    import cli
    decoded = tmp_path / "a b.db"
    literal = tmp_path / "a%20b.db"
    decoded.write_bytes(b"")
    literal.write_bytes(b"")
    from sqlalchemy.engine import make_url
    url = "sqlite:///" + str(tmp_path) + "/a%20b.db"
    _point(monkeypatch, "sqlite://", url)
    got = cli._live_db_files()
    assert literal.resolve() in got                                            # the file merge-teams opens
    assert Path(make_url(url).database).resolve() in got                       # the file the engine opens: a b.db
    # under SQLAlchemy 2.1, which decodes the escape; a%20b.db itself under 2.0, which keeps it literal
    lp = tmp_path / "x.db"
    lp.write_bytes(b"")
    _point(monkeypatch, "sqlite://", "sqlite:///" + str(lp))                   # plain: one file, named once
    assert cli._live_db_files() == [lp.resolve()]


def test_live_db_files_does_not_expand_a_tilde(tmp_path, monkeypatch):
    """#1219's review (nit): SQLite opens sqlite:///~/x.db as the literal ./~/x.db; so does this."""
    import cli
    monkeypatch.chdir(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    (home / "x.db").write_bytes(b"")                                           # what expanduser would name
    (tmp_path / "~").mkdir()
    (tmp_path / "~" / "x.db").write_bytes(b"")                                 # what SQLite opens
    _point(monkeypatch, "sqlite:///~/x.db", "sqlite://")
    assert cli._live_db_files() == [(tmp_path / "~" / "x.db").resolve()]


def test_live_db_files_reads_the_real_bind(live):
    import cli
    assert cli._live_db_files() == [Path(live).resolve()]


# ---- (b) a genuine .backup copy passes _verify_backup -------------------------------------------------------------

def test_a_genuine_backup_copy_passes_verify_backup(live, tmp_path, capsys):
    import cli
    from src.db.schema import Match
    (tmp_path / "bk").mkdir()
    good = _backup(live, tmp_path / "bk" / "sports.backup")
    before = sha(live)
    assert cli._verify_backup(str(good), "matches", Match) == str(good.resolve())
    out = capsys.readouterr().out
    assert "backup verified:" in out and "matches 1 = live" in out
    assert sha(live) == before


@pytest.mark.parametrize("kind", KINDS)
def test_verify_backup_refuses_the_live_file_directly(live, tmp_path, kind):
    import cli
    from src.db.schema import Match
    bp = target(kind, live, tmp_path)
    with pytest.raises(click.UsageError) as e:
        cli._verify_backup(str(bp), "matches", Match)
    assert str(e.value.message).startswith(CHECK)


# ---- (c) the order: data/ first --------------------------------------------------------------------------------

def test_a_backup_under_data_gets_the_data_refusal_first(tmp_path, monkeypatch):
    """The live DB lives under data/ (as it does on the laptop) and --backup names it: the data/ check comes first and
    is the one that refuses. cli's __file__ points at a tmp_path project, so its data/ is a tmp folder: the
    checkout's data/ is never read or written."""
    import cli
    import src.db.database as dbm
    from src.db.schema import Match
    proj = tmp_path / "proj"
    (proj / "data").mkdir(parents=True)
    path = proj / "data" / "sports.db"
    url = f"sqlite:///{path}"
    eng = create_engine(url, future=True)
    monkeypatch.setattr(dbm, "_engine", eng)
    monkeypatch.setattr(dbm, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                          expire_on_commit=False))
    monkeypatch.setattr(cli, "settings", dataclasses.replace(cli.settings, database_url=url))
    monkeypatch.setattr(cli, "__file__", str(proj / "cli.py"))
    calls = stubs(monkeypatch)
    dbm.init_db()
    eng.dispose()
    assert cli._live_db_files() == [path.resolve()]          # it IS the live DB, so both checks would refuse it
    before = sha(path)
    with pytest.raises(click.UsageError) as e:
        cli._verify_backup(str(path), "matches", Match)
    assert str(e.value.message).startswith(DATA_CHECK) and CHECK not in str(e.value.message)
    res = CliRunner().invoke(cli.cli, ["clv-restate", "--apply", "--backup", str(path)])
    assert res.exit_code == 2 and DATA_CHECK in res.output and CHECK not in res.output, res.output
    assert sha(path) == before and calls == []
    eng.dispose()
