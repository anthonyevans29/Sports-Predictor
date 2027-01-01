"""ARCHITECT 2026-10-23, addendum 158 item 3(a): cups Step B, the LIVE T-15 observation store (observe-cup-lineups),
on a throwaway SQLite file (the fresh_db fixture below) with a fake adapter and a fake clock (no network)."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from src.db.schema import MatchStatus, Sport
from src.ingestion import cup_lineups_live as live

pytestmark = pytest.mark.usefixtures("fresh_db")


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    """A throwaway DB of its own (tests/test_lineups_history.py's fresh_db): the app's engine, its sessions and the
    mode=ro reader (venue_quote_age.db_file_path) all point at it; cwd = tmp_path."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    from src.walters import venue_quote_age
    path = tmp_path / "fresh.db"
    eng = create_engine(f"sqlite:///{path}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                         expire_on_commit=False))
    monkeypatch.setattr(venue_quote_age, "db_file_path", lambda: path)
    monkeypatch.chdir(tmp_path)
    db.init_db()
    yield path
    eng.dispose()

KO = datetime(2026, 10, 28, 20, 0)
HOME_SRC, AWAY_SRC = "541", "529"


def _setup(migrated=True, fixture_id="1500100", status=MatchStatus.SCHEDULED, code="CL"):
    from sqlalchemy import text

    from src.db.database import session_scope
    from src.db.schema import Competition, Match, Team
    with session_scope() as s:
        c = Competition(sport=Sport.SOCCER, code=code, name=code, area="X", type="CUP")
        h = Team(sport=Sport.SOCCER, name="Real Madrid", external_ids={"api_football": int(HOME_SRC)})
        a = Team(sport=Sport.SOCCER, name="Barcelona", external_ids={"api_football": int(AWAY_SRC)})
        s.add_all([c, h, a])
        s.flush()
        s.add(Match(id=900, sport=Sport.SOCCER, competition_id=c.id, season="2026/27", utc_date=KO, status=status,
                    home_team_id=h.id, away_team_id=a.id,
                    external_ids={"api_football": fixture_id} if fixture_id else {}))
        if migrated:
            s.execute(text(f"CREATE TABLE {live.MIGRATION_MARKER} (id INTEGER PRIMARY KEY, script TEXT, "
                           "migrated_at DATETIME)"))
            s.execute(text(f"INSERT INTO {live.MIGRATION_MARKER} VALUES (1, 'migrate_cup_lineup_observations.py', "
                           "'2026-10-23 00:00:00')"))


def _slots(team, names, starter=True):
    return [{"team_source_id": team, "formation": "4-3-3", "is_starter": starter, "player_name": n,
             "player_position": "M", "shirt_number": i} for i, n in enumerate(names, 1)]


ELEVEN_H = [f"H{i}" for i in range(11)]
ELEVEN_A = [f"A{i}" for i in range(11)]


class FakeAdapter:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def list_lineup_confirmed(self, fid):
        self.calls.append(fid)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def _rows():
    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import CupLineupObservation as Obs
    with session_scope() as s:
        rows = list(s.execute(select(Obs).order_by(Obs.scheduled_at)).scalars())
        s.expunge_all()
    return rows


def test_the_label_poll_the_first_complete_and_a_correction_are_appended_never_replaced():
    _setup()
    full = _slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A) + _slots(HOME_SRC, ["HB1"], starter=False)
    changed = _slots(HOME_SRC, ELEVEN_H[:10] + ["H-late-change"]) + _slots(AWAY_SRC, ELEVEN_A)
    ad = FakeAdapter([full, full, changed])
    t15 = live.tick(KO - timedelta(minutes=15), adapter=ad, clock=lambda: KO - timedelta(minutes=14, seconds=50))
    assert [r["poll_label"] for r in t15.rows] == ["T-15"] and t15.remaining == 2
    live.tick(KO - timedelta(minutes=5), adapter=ad, clock=lambda: KO - timedelta(minutes=5))
    live.tick(KO + timedelta(minutes=10), adapter=ad, clock=lambda: KO + timedelta(minutes=10))
    rows = _rows()
    assert [(r.poll_label, r.status, r.is_first_complete, r.differs_from_first) for r in rows] == [
        ("T-15", "complete", True, None), ("T-5", "complete", False, False), ("T+10", "complete", False, True)]
    first = rows[0]
    assert first.scheduled_at == KO - timedelta(minutes=15) and first.observed_at == KO - timedelta(minutes=14, seconds=50)
    assert first.home_starters == 11 and first.away_starters == 11 and not first.late
    assert len(first.lineup["home"]["starters"]) == 11 and first.lineup["home"]["bench"][0]["name"] == "HB1"
    assert "H-late-change" not in {p["name"] for p in first.lineup["home"]["starters"]}   # the first is kept as it was
    assert ad.calls == ["1500100"] * 3


def test_a_rerun_never_asks_a_poll_that_has_a_row():
    _setup()
    ad = FakeAdapter([_slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A)])
    live.tick(KO - timedelta(minutes=14), adapter=ad)
    t = live.tick(KO - timedelta(minutes=13), adapter=ad)
    assert t.due == 0 and not t.rows and ad.calls == ["1500100"]


def test_failed_partial_empty_late_and_missed_rows_are_explicit():
    _setup()
    ad = FakeAdapter([RuntimeError("HTTP 500"), _slots(HOME_SRC, ELEVEN_H[:9]) + _slots("999", ELEVEN_A), []])
    live.tick(KO - timedelta(minutes=15), adapter=ad)                                       # T-15: the call raises
    live.tick(KO - timedelta(minutes=5), adapter=ad, clock=lambda: KO + timedelta(minutes=1))   # T-5 asked 6 min late
    live.tick(KO + timedelta(minutes=10), adapter=ad)                                       # T+10: empty answer
    rows = {r.poll_label: r for r in _rows()}
    assert rows["T-15"].status == "failed" and rows["T-15"].error == "RuntimeError: HTTP 500"
    assert rows["T-5"].status == "partial" and rows["T-5"].late and rows["T-5"].unmapped_sides == 1
    assert (rows["T-5"].home_starters, rows["T-5"].away_starters) == (9, 0)
    assert rows["T+10"].status == "empty" and not any(r.is_first_complete for r in rows.values())


def test_a_poll_long_past_its_time_gets_a_missed_row_and_no_call():
    _setup()
    ad = FakeAdapter([])
    t = live.tick(KO + timedelta(minutes=50), adapter=ad)        # every poll is past its time by more than 30 minutes
    rows = {r.poll_label: r for r in _rows()}
    assert ad.calls == [] and t.due == 3 and {r.status for r in rows.values()} == {"missed"}
    assert rows["T-15"].observed_at is None and not rows["T-15"].late


def test_it_refuses_without_the_migration_and_a_dry_run_writes_nothing():
    _setup(migrated=False)
    with pytest.raises(live.Refused, match="migrate_cup_lineup_observations.py has not run"):
        live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([]))
    ad = FakeAdapter([])
    t = live.tick(KO - timedelta(minutes=15), dry_run=True, adapter=ad)
    assert ad.calls == [] and t.rows[0]["status"] == "(dry run: would ask)" and _rows() == []
    assert "DRY RUN: no call, nothing written" in live.tick_lines(t, True)[0]


def test_not_games_and_no_fixture_id_are_handled():
    _setup(status=MatchStatus.POSTPONED)
    assert live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([])).fixtures == 0


def test_a_fixture_with_no_provider_id_gets_a_failed_row_and_no_call():
    _setup(fixture_id=None)
    ad = FakeAdapter([])
    live.tick(KO - timedelta(minutes=15), adapter=ad)
    (row,) = _rows()
    assert row.status == "failed" and "no API-Football fixture id" in row.error and ad.calls == []


def test_drop_db_drops_the_marker(tmp_path, monkeypatch):
    """init-db --force: drop_all() drops mapped tables only, so the unmapped marker is dropped by name (the
    ncaa_cfbd_labels_migration convention, Codex on #333); otherwise init_db() recreates an empty table that reads
    as migrated. On a DB of its own: drop_db() acts on the module engine."""
    from sqlalchemy import create_engine, inspect
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    from src.walters import venue_quote_age
    eng = create_engine(f"sqlite:///{tmp_path / 'drop.db'}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(venue_quote_age, "db_file_path", lambda: tmp_path / "drop.db")
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                         expire_on_commit=False))
    db.init_db()
    _setup()
    assert inspect(eng).has_table(live.MIGRATION_MARKER)
    db.drop_db()
    db.init_db()
    assert not inspect(eng).has_table(live.MIGRATION_MARKER)
    with pytest.raises(live.Refused, match="migrate_cup_lineup_observations.py has not run"):
        live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([]))


# ---- Codex on #662 ---------------------------------------------------------------------------------------------------

def test_codex_662_a_missing_db_file_is_refused_and_never_created(tmp_path, monkeypatch):
    """P2: session_scope() on a missing SQLite file creates it (the engine's connect hooks). A dry run and a run that
    will refuse both refuse before any session opens, and leave no file behind; the dry run reads mode=ro."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    from src.walters import venue_quote_age
    missing = tmp_path / "nope.db"            # its directory exists: SQLite would create the file on a connect
    eng = create_engine(f"sqlite:///{missing}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                         expire_on_commit=False))
    monkeypatch.setattr(venue_quote_age, "db_file_path", lambda: missing)
    for dry in (True, False):
        with pytest.raises(live.Refused, match="no DB file at"):
            live.tick(KO - timedelta(minutes=15), dry_run=dry, adapter=FakeAdapter([]))
    assert not missing.exists()


def test_codex_662_a_dry_run_reads_through_the_read_only_session(monkeypatch):
    """P2: --dry-run never opens the app's session_scope (which commits and runs the connect hooks)."""
    import src.db.database as db
    _setup()

    def no_scope():
        raise AssertionError("a dry run opened session_scope()")
    monkeypatch.setattr(db, "session_scope", no_scope)
    t = live.tick(KO - timedelta(minutes=15), dry_run=True, adapter=FakeAdapter([]))
    assert t.fixtures == 1 and [r["status"] for r in t.rows] == ["(dry run: would ask)"]


def test_codex_662_no_key_refuses_before_any_row_is_written(monkeypatch):
    """P1: at T+20 the T-15 poll is missed (no call) and T-5 / T+10 need the provider; with no API key the adapter
    refuses BEFORE the missed row is written, so a refusal writes nothing."""
    import dataclasses

    from src.adapters import api_football
    monkeypatch.setattr(api_football, "settings", dataclasses.replace(api_football.settings, api_football_key=""))
    _setup()
    with pytest.raises(live.Refused, match="API-Football key is required"):
        live.tick(KO + timedelta(minutes=20))
    assert _rows() == []


def test_codex_662_no_provider_call_due_builds_no_adapter(monkeypatch):
    """P1, the other side: a plan with no provider call (every poll missed) never builds the adapter, so a missing
    key does not stop the explicit missed rows."""
    import dataclasses

    from src.adapters import api_football
    monkeypatch.setattr(api_football, "settings", dataclasses.replace(api_football.settings, api_football_key=""))
    _setup()
    t = live.tick(KO + timedelta(minutes=50))
    assert {r.status for r in _rows()} == {"missed"} and len(t.rows) == 3


def test_codex_662_a_re_dated_fixture_starts_a_fresh_poll_set_and_keeps_the_old_rows():
    """P1: the rows are keyed by the kickoff instance. After a schedule sync moves Match.utc_date, the new kickoff's
    polls are due (the old kickoff's rows do not block them), its first complete row is its own, and a later poll
    compares against THAT first; the old rows are kept as they were (append-only)."""
    from src.db.database import session_scope
    from src.db.schema import Match
    _setup()
    old = _slots(HOME_SRC, ["OLD"] + ELEVEN_H[1:]) + _slots(AWAY_SRC, ELEVEN_A)
    new = _slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A)
    ad = FakeAdapter([old, new, new])
    live.tick(KO - timedelta(minutes=15), adapter=ad)
    ko2 = KO + timedelta(days=1)
    with session_scope() as s:
        s.get(Match, 900).utc_date = ko2
    t = live.tick(ko2 - timedelta(minutes=15), adapter=ad)
    assert t.due == 1 and t.rows[0]["kickoff_at"] == ko2
    live.tick(ko2 - timedelta(minutes=5), adapter=ad)
    rows = _rows()
    assert [(r.kickoff_at, r.poll_label, r.status, r.is_first_complete, r.differs_from_first) for r in rows] == [
        (KO, "T-15", "complete", True, None),
        (ko2, "T-15", "complete", True, None),
        (ko2, "T-5", "complete", False, False)]
    assert "OLD" in {p["name"] for p in rows[0].lineup["home"]["starters"]}     # the old row, as it was
    assert ad.calls == ["1500100"] * 3


def test_codex_662_the_unique_key_holds_the_kickoff_instance():
    from src.db.schema import CupLineupObservation as Obs
    (uq,) = [c for c in Obs.__table__.constraints if c.name == "uq_cup_lineup_obs_match_kickoff_poll"]
    assert [c.name for c in uq.columns] == ["match_id", "kickoff_at", "poll_label"]
    assert Obs.__table__.c.kickoff_at.nullable is False


def test_codex_662_an_insert_another_run_beat_is_counted_already_observed_not_a_crash():
    """P1: a poll another run stored between our due-check and our insert is skipped and counted, never a crash; the
    row stored first stands."""
    from src.db.database import session_scope
    from src.db.schema import CupLineupObservation as Obs
    _setup()
    full = _slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A)

    class Racer(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            with session_scope() as s:      # the other run stores the T-15 poll first
                s.add(Obs(match_id=900, competition="CL", fixture_source_id=fid, kickoff_at=KO, poll_label="T-15",
                          scheduled_at=KO - timedelta(minutes=15), observed_at=KO - timedelta(minutes=15),
                          status="complete", lineup=live.lineup_of(full, live._fixtures(s, ("CL",), KO)[0])[0],
                          home_starters=11, away_starters=11, unmapped_sides=0, is_first_complete=True))
            return super().list_lineup_confirmed(fid)
    t = live.tick(KO - timedelta(minutes=15), adapter=Racer([full]))
    assert t.already == 1 and t.rows == [] and len(_rows()) == 1
    assert "already observed 1" in live.tick_lines(t, False)[0]


def test_a_tick_with_no_poll_due_takes_no_lock_and_still_refuses_an_unmigrated_store(monkeypatch):
    """ARCHITECT 2026-10-27, addendum 169 item 4(i): the host's timer ticks every five minutes; a tick with nothing due
    reads mode=ro and ends without the chains' DB lock, and an unmigrated store is still refused as a real tick does."""
    _setup()
    taken = []

    class Lock:
        def __enter__(self):
            taken.append(True)

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(live, "_db_lock", lambda wait=True: Lock())
    t = live.tick(KO - timedelta(hours=1), adapter=FakeAdapter([]))        # every poll still ahead
    assert t.due == 0 and t.remaining == 3 and taken == [] and _rows() == []
    t = live.tick(KO - timedelta(hours=5), adapter=FakeAdapter([]))        # no fixture within 3 h
    assert t.fixtures == 0 and taken == []
    full = _slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A)
    t = live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([full]))   # the T-15 poll due: the lock, a row
    assert taken == [True] and len(_rows()) == 1


def test_a_lock_free_tick_still_refuses_an_unmigrated_store(tmp_path):
    _setup(migrated=False)
    with pytest.raises(live.Refused, match="migrate_cup_lineup_observations.py has not run"):
        live.tick(KO - timedelta(hours=1), adapter=FakeAdapter([]))


# --- THE PREMIER LEAGUE (ARCHITECT 2026-12-30, addendum 836 item 1; #1406) --------------------------------------------

def _table_counts(path):
    import sqlite3
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {n: con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        con.close()


def test_836_the_default_set_is_the_four_cups_and_the_premier_league_and_the_history_ingest_keeps_its_four():
    """1(b), 1(d): the host's tick names no competition, so the default set is what it reads. The history ingest's set
    (the exam's cups) is another set and does not gain the league: it writes the `lineups` table (1(f))."""
    import inspect

    from src.ingestion import lineups_history
    assert live.COMPETITIONS == ("CL", "UEL", "EFL", "FAC", "PL")
    assert lineups_history.COMPETITIONS == ("CL", "UEL", "EFL", "FAC")
    for fn in (live.tick, live.run):
        assert inspect.signature(fn).parameters["codes"].default == live.COMPETITIONS
    with pytest.raises(lineups_history.Refused, match="--competition PL is not one of CL, UEL, EFL, FAC"):
        lineups_history.run_lineups_history("PL", "2026/27", dry_run=True, adapter=FakeAdapter([]), max_calls=1)


def test_836_a_league_game_gets_its_three_polls_by_default_and_nothing_else_is_written(fresh_db):
    """1(b): the same store, polls, statuses and append-only rule, no column of its own. 1(f): no row of the lineups
    table, nor of any other table, is written."""
    _setup(code="PL")
    before = _table_counts(fresh_db)
    full = _slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A) + _slots(HOME_SRC, ["HB1"], starter=False)
    changed = _slots(HOME_SRC, ELEVEN_H[:10] + ["H-late-change"]) + _slots(AWAY_SRC, ELEVEN_A)
    ad = FakeAdapter([full, full, changed])
    for m in (15, 5, -10):
        at = KO - timedelta(minutes=m)
        live.tick(at, adapter=ad, clock=lambda at=at: at)                                       # no competition named
    assert [(r.competition, r.poll_label, r.status, r.is_first_complete, r.differs_from_first) for r in _rows()] == [
        ("PL", "T-15", "complete", True, None), ("PL", "T-5", "complete", False, False),
        ("PL", "T+10", "complete", False, True)]
    assert ad.calls == ["1500100"] * 3                                                          # three calls a game
    after = _table_counts(fresh_db)
    assert before["lineups"] == 0 and after == {**before, "cup_lineup_observations": 3}


def test_836_the_command_with_no_option_reads_the_five_and_takes_the_league_by_name(monkeypatch):
    """1(d): sp-cup-observe.service runs `observe-cup-lineups` with no option (test_hosting_pack pins its ExecStart),
    so the command's default reaches the host with the tag and no unit changes."""
    from click.testing import CliRunner

    import cli
    asked = []
    monkeypatch.setattr(live, "run", lambda codes, **k: asked.append((codes, k["loop"], k["dry_run"])) or 0)
    for argv in ([], ["--competition", "PL"], ["--competition", "CL", "--competition", "PL", "--dry-run"]):
        r = CliRunner().invoke(cli.cli, ["observe-cup-lineups", *argv])
        assert r.exit_code == 0, r.output
    assert asked == [(("CL", "UEL", "EFL", "FAC", "PL"), False, False), (("PL",), False, False),
                     (("CL", "PL"), False, True)]
    r = CliRunner().invoke(cli.cli, ["observe-cup-lineups", "--competition", "ELC"])
    assert r.exit_code == 2 and asked[3:] == []                                    # no other league joins by name


def test_836_the_players_own_id_is_kept_beside_the_name_and_an_id_alone_never_makes_a_correction():
    """1(e): the stored row holds the provider's own id of each player, null where the slot carries none. The elevens
    are still compared by name, so a kickoff whose first row was stored before the ids came differs from nothing."""
    _setup(code="PL")

    def with_ids(slots, base):
        return [{**s, "player_source_id": str(base + i)} for i, s in enumerate(slots)]
    home, away = _slots(HOME_SRC, ELEVEN_H), _slots(AWAY_SRC, ELEVEN_A)
    bench = _slots(AWAY_SRC, ["AB1"], starter=False)
    ad = FakeAdapter([home + away, with_ids(home, 100) + with_ids(away, 200) + with_ids(bench, 300)])
    live.tick(KO - timedelta(minutes=15), adapter=ad)
    live.tick(KO - timedelta(minutes=5), adapter=ad)
    first, later = _rows()
    assert {p["id"] for p in first.lineup["home"]["starters"]} == {None}
    assert [(p["name"], p["id"]) for p in later.lineup["home"]["starters"]] == [
        (n, str(100 + i)) for i, n in enumerate(ELEVEN_H)]
    assert later.lineup["away"]["bench"] == [{"name": "AB1", "id": "300", "pos": "M", "number": 1}]
    assert (first.is_first_complete, later.is_first_complete, later.differs_from_first) == (True, False, False)


def test_836_the_receipt_prints_counts_and_never_a_name_or_a_players_id():
    """832 item 1(e): the tick's lines say counts only, so nothing of a line-up reaches the host's journal."""
    _setup(code="PL")
    slots = [{**s, "player_source_id": f"77{i:03d}"}
             for i, s in enumerate(_slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A))]
    out = "\n".join(live.tick_lines(live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([slots])), False))
    assert "PL match 900 T-15" in out and "starters home 11 away 11" in out
    assert not [s for s in slots if s["player_source_id"] in out]
    assert not [n for n in ELEVEN_H + ELEVEN_A if n in out]


def test_836_no_module_but_its_own_reads_the_store():
    """1(f): "Nothing prices from this store and no line-up reader sees it [...] No export, page, bulletin or Desk rule
    reads the store." Every source file on disk that names the table or its class, or imports the module, and why each
    may: the table's definition (schema.py), its own module, its command (cli.py), its migration (a count and a time),
    drop_db's marker line (database.py), a comment (migrate_availability_record.py), and dedupe-matches (match_dedupe.py,
    addendum 842 item 4(d), #1408: it reads the kickoffs of a pair's polls, and only to refuse the pair). A file that
    only mentions the store is added here; a file that would READ it needs a ruling first. The check is per file: it
    does not see a new reader inside a file already listed, nor the generic walks over every table (dedupe-matches
    re-points the observations of a retired row it does not refuse, as it does every table's; the deploy's row
    counts)."""
    import re
    from pathlib import Path
    imports = re.compile(r"cup_lineups_live\s+import\b|\bimport\s+(?:[\w.]+\.)?cup_lineups_live\b")
    root = Path(live.__file__).resolve().parents[2]
    files = [root / "cli.py", *root.glob("*.py"), *(p for d in ("src", "scripts", "deploy", "tools")
                                                     for p in (root / d).rglob("*") if p.is_file())]
    named = set()
    for p in files:
        if p.suffix in (".pyc", ".db") or "__pycache__" in p.parts:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if "CupLineupObservation" in text or live.TABLE in text or imports.search(text):
            named.add(p.relative_to(root).as_posix())
    assert named == {"cli.py", "migrate_availability_record.py", "migrate_cup_lineup_observations.py",
                     "src/db/database.py", "src/db/schema.py", "src/ingestion/cup_lineups_live.py",
                     "src/ingestion/match_dedupe.py"}


# --- THE LOCK (ARCHITECT 2026-12-31, addendum 842 item 4(b); #1406) ---------------------------------------------------

FULL = _slots(HOME_SRC, ELEVEN_H) + _slots(AWAY_SRC, ELEVEN_A)


def _two_games():
    """One kickoff, two games: match 900 of a cup and match 901 of the Premier League."""
    from src.db.database import session_scope
    from src.db.schema import Competition, Match
    _setup(code="CL")
    with session_scope() as s:
        m = s.get(Match, 900)
        c = Competition(sport=Sport.SOCCER, code="PL", name="PL", area="X", type="LEAGUE")
        s.add(c)
        s.flush()
        s.add(Match(id=901, sport=Sport.SOCCER, competition_id=c.id, season="2026/27", utc_date=KO,
                    status=MatchStatus.SCHEDULED, home_team_id=m.home_team_id, away_team_id=m.away_team_id,
                    external_ids={"api_football": "1500101"}))


def test_842_the_provider_is_asked_with_the_lock_free_and_each_row_takes_it_alone(monkeypatch):
    """4(b): "the tick asks the provider outside the DB lock and takes the lock for each write alone", the cups' polls
    as the league's. While a poll is asked, a closing could take the lock: the probe takes it, waiting for nothing. With
    the lock free, each answer is written before the next poll is asked."""
    from contextlib import contextmanager
    _two_games()
    real, log = live._db_lock, []

    @contextmanager
    def lock(wait=True):
        with real(wait):
            log.append(("lock", len(_rows())))
            yield
            log.append(("let go", len(_rows())))
    monkeypatch.setattr(live, "_db_lock", lock)

    class Probe(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            real()                                     # puts deploy/hosting on the path
            import sp_common
            assert not sp_common.lock_held_by_caller()
            with sp_common.db_lock(timeout_s=0):
                log.append(("ask", fid))
            return super().list_lineup_confirmed(fid)
    t = live.tick(KO - timedelta(minutes=15), adapter=Probe([FULL, FULL]))
    assert [(r["competition"], r["status"]) for r in t.rows] == [("CL", "complete"), ("PL", "complete")]
    assert log == [("ask", "1500100"), ("lock", 0), ("let go", 1), ("ask", "1500101"), ("lock", 1), ("let go", 2)]


def test_842_a_run_stopped_while_it_asks_keeps_what_it_asked_before():
    """A tick killed at its second call (the unit's time limit, a reboot) has already stored the first game's row."""
    _two_games()

    class Killed(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            if self.calls:
                raise KeyboardInterrupt
            return super().list_lineup_confirmed(fid)
    with pytest.raises(KeyboardInterrupt):
        live.tick(KO - timedelta(minutes=15), adapter=Killed([FULL]))
    assert [(r.match_id, r.poll_label, r.status) for r in _rows()] == [(900, "T-15", "complete")]


def test_842_a_lock_another_process_holds_is_waited_for_only_when_all_are_asked(monkeypatch):
    """The lock file held by another process, as a chain on the host holds it: both games are asked while it is held,
    then the tick waits, and writes both when it comes free, each row still under a take of its own. A lock that never
    comes free raises, never a silent loss."""
    import fcntl
    from contextlib import contextmanager
    _two_games()
    live._db_lock()                                    # puts deploy/hosting on the path
    import sp_common
    real, takes = live._db_lock, []

    @contextmanager
    def lock(wait=True):
        with real(wait):
            before = len(_rows())
            yield
            takes.append((before, len(_rows())))
    monkeypatch.setattr(live, "_db_lock", lock)
    ad = FakeAdapter([FULL, FULL, FULL, FULL])
    sp_common.lock_path().parent.mkdir(parents=True, exist_ok=True)
    with open(sp_common.lock_path(), "a+") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        waits = []

        def comes_free(seconds):
            waits.append((len(ad.calls), len(_rows())))
            fcntl.flock(other, fcntl.LOCK_UN)
        monkeypatch.setattr(sp_common.time, "sleep", comes_free)
        t = live.tick(KO - timedelta(minutes=15), adapter=ad)
        assert waits == [(2, 0)] and len(t.rows) == 2 and not t.already
        assert takes == [(0, 1), (1, 2)]
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        monkeypatch.setattr(sp_common, "sync_lock", lambda on_wait=None: sp_common.db_lock(timeout_s=0))
        with pytest.raises(TimeoutError):
            live.tick(KO - timedelta(minutes=5), adapter=ad)
    assert len(ad.calls) == 4 and len(_rows()) == 2


def test_842_a_held_lock_delays_the_write_and_not_the_stamp(monkeypatch):
    """4(b): "The stored observed time stays the answer's." Another run holds the lock from before the tick until the
    tick waits for it. Both games are asked meanwhile, and both rows keep their answer's own time, six minutes and
    more before the lock came free; neither is late."""
    import threading
    _two_games()
    live._db_lock()                                    # puts deploy/hosting on the path
    import sp_common
    held, waiting, at = threading.Event(), threading.Event(), {"now": KO - timedelta(minutes=15)}

    def another_run():
        with sp_common.db_lock():
            held.set()
            assert waiting.wait(30)
            at["rows while held"] = len(_rows())
            at["now"] = KO - timedelta(minutes=8)

    def on_print(line, **k):                           # the one line a run prints when it finds the lock held
        assert "waiting for the DB lock" in line
        waiting.set()
    monkeypatch.setattr(live, "print", on_print, raising=False)

    class Probe(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            at["now"] += timedelta(seconds=20)
            return super().list_lineup_confirmed(fid)
    other = threading.Thread(target=another_run)
    other.start()
    assert held.wait(30)
    ad = Probe([FULL, FULL])
    t = live.tick(KO - timedelta(minutes=15), adapter=ad, clock=lambda: at["now"])
    other.join(30)
    assert waiting.is_set() and at["rows while held"] == 0 and len(t.rows) == 2
    assert at["now"] == KO - timedelta(minutes=8)                       # the clock when the rows could be written
    assert sorted((r.match_id, r.observed_at, r.late) for r in _rows()) == [
        (900, KO - timedelta(minutes=14, seconds=40), False), (901, KO - timedelta(minutes=14, seconds=20), False)]


def test_842_a_failed_a_missed_and_an_empty_poll_take_the_lock_too_and_keep_their_time(monkeypatch):
    """Every status is a write under the lock, each with a take of its own, and a failed call is stamped with the time
    it failed, never with the tick's."""
    from contextlib import contextmanager
    _setup(code="PL")
    real, takes, at = live._db_lock, [], {"now": KO + timedelta(minutes=20)}

    @contextmanager
    def lock(wait=True):
        with real(wait):
            takes.append(len(_rows()))
            yield
    monkeypatch.setattr(live, "_db_lock", lock)

    class Slow(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            at["now"] += timedelta(seconds=40)
            return super().list_lineup_confirmed(fid)
    live.tick(at["now"], adapter=Slow([RuntimeError("no answer"), []]), clock=lambda: at["now"])
    assert takes == [0, 1, 2]
    assert [(r.poll_label, r.status, r.observed_at) for r in _rows()] == [
        ("T-15", "missed", None), ("T-5", "failed", KO + timedelta(minutes=20, seconds=40)),
        ("T+10", "empty", KO + timedelta(minutes=21, seconds=20))]


def test_842_a_dry_run_takes_no_lock(monkeypatch):
    def never(wait=True):
        raise AssertionError("a dry run took the DB lock")
    _setup(code="PL")
    monkeypatch.setattr(live, "_db_lock", never)
    t = live.tick(KO - timedelta(minutes=5), dry_run=True)
    assert t.due == 2 and _rows() == []


def test_842_two_ticks_at_once_never_store_one_poll_twice():
    """4(b): both ticks have planned and asked the same poll before either writes. One row is stored; the other tick
    counts the poll as already observed and changes nothing of the row."""
    import threading
    _setup(code="PL")
    both_asked, out = threading.Barrier(2, timeout=30), []
    other = _slots(HOME_SRC, ["ANOTHER"] + ELEVEN_H[1:]) + _slots(AWAY_SRC, ELEVEN_A)

    class Together(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            both_asked.wait()
            return super().list_lineup_confirmed(fid)
    ticks = [threading.Thread(target=lambda ans=ans: out.append(
        live.tick(KO - timedelta(minutes=15), adapter=Together([ans])))) for ans in (FULL, other)]
    for th in ticks:
        th.start()
    for th in ticks:
        th.join(60)
    (row,) = _rows()
    assert sorted((len(t.rows), t.already) for t in out) == [(0, 1), (1, 0)]
    (stored,) = [t.rows[0] for t in out if t.rows]
    assert row.lineup == stored["lineup"] and row.is_first_complete and row.differs_from_first is None


def test_842_a_row_is_placed_against_what_another_run_stored_while_it_was_asked():
    """The T-15 and T-5 polls are asked together, late. Another run stores the T-15 poll meanwhile, so this tick skips
    its own and sets its T-5 row against that first complete one, never a second "first"."""
    _setup(code="PL")
    changed = _slots(HOME_SRC, ELEVEN_H[:10] + ["H-late-change"]) + _slots(AWAY_SRC, ELEVEN_A)

    class Overlapped(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            if not self.calls:
                live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([FULL]))
            return super().list_lineup_confirmed(fid)
    t = live.tick(KO - timedelta(minutes=5), adapter=Overlapped([changed, changed]))
    assert t.already == 1 and [r["poll_label"] for r in t.rows] == ["T-5"]
    assert [(r.poll_label, r.is_first_complete, r.differs_from_first) for r in _rows()] == [
        ("T-15", True, None), ("T-5", False, True)]


def test_842_a_row_is_placed_against_what_the_locks_holder_stored_before_letting_go(monkeypatch):
    """The place is read under the lock: the run that held it stored a complete row last, and the row that waited is
    set against that one."""
    import fcntl

    from src.db.database import session_scope
    from src.db.schema import CupLineupObservation as Obs
    _setup(code="PL")
    live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([[]]))
    import sp_common
    changed = _slots(HOME_SRC, ELEVEN_H[:10] + ["H-late-change"]) + _slots(AWAY_SRC, ELEVEN_A)
    with open(sp_common.lock_path(), "a+") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def stores_and_lets_go(seconds):
            with session_scope() as s:
                s.add(Obs(match_id=900, competition="PL", fixture_source_id="1500100", kickoff_at=KO, poll_label="T+10",
                          scheduled_at=KO + timedelta(minutes=10), observed_at=KO + timedelta(minutes=10),
                          status="complete", lineup=live.lineup_of(FULL, live._fixtures(s, ("PL",), KO)[0])[0],
                          home_starters=11, away_starters=11, unmapped_sides=0, is_first_complete=True))
            fcntl.flock(other, fcntl.LOCK_UN)
        monkeypatch.setattr(sp_common.time, "sleep", stores_and_lets_go)
        live.tick(KO - timedelta(minutes=5), adapter=FakeAdapter([changed]))
    assert [(r.poll_label, r.status, r.is_first_complete, r.differs_from_first) for r in
            sorted(_rows(), key=lambda r: r.scheduled_at)] == [
        ("T-15", "empty", False, None), ("T-5", "complete", False, True), ("T+10", "complete", True, None)]


def test_842_a_game_whose_row_went_while_it_was_asked_gets_no_row_and_is_counted():
    """A dedupe takes no DB lock and can retire the match row at any moment. The app runs with foreign_keys off:
    without the check the store would keep a row that points at no game."""
    from src.db.database import session_scope
    from src.db.schema import Match
    _two_games()

    class Deduped(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            if fid == "1500100":
                with session_scope() as s:
                    s.delete(s.get(Match, 900))
            return super().list_lineup_confirmed(fid)
    t = live.tick(KO - timedelta(minutes=15), adapter=Deduped([FULL, FULL]))
    assert t.gone == 1 and [r.match_id for r in _rows()] == [901]
    assert "not stored 1 (the match row went while the provider was asked)" in live.tick_lines(t, False)[0]


def test_842_a_dedupe_still_in_progress_at_the_write_is_seen(fresh_db):
    """The dedupe has deleted the match row and not committed yet when the tick writes. The insert waits for it (SQLite
    has one writer), and the check that follows the insert finds the game gone."""
    import sqlite3
    import threading
    _setup(code="PL")
    con = sqlite3.connect(fresh_db, isolation_level=None, check_same_thread=False)

    class Deduping(FakeAdapter):
        def list_lineup_confirmed(self, fid):
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM matches WHERE id = 900")
            threading.Timer(0.5, lambda: con.execute("COMMIT")).start()
            return super().list_lineup_confirmed(fid)
    t = live.tick(KO - timedelta(minutes=15), adapter=Deduping([FULL]))
    con.close()
    assert (t.gone, t.rows, _rows()) == (1, [], [])


def test_842_an_insert_that_meets_the_unique_key_is_counted_and_a_different_error_is_raised(fresh_db):
    """A writer outside the lock stores the poll between this tick's read under the lock and its insert."""
    import sqlite3

    from sqlalchemy import event
    from sqlalchemy.exc import IntegrityError

    from src.db.schema import CupLineupObservation as Obs
    _setup(code="PL")

    def outside_the_lock(mapper, connection, o):
        con = sqlite3.connect(fresh_db)
        con.execute(f"INSERT INTO {live.TABLE} (match_id, competition, kickoff_at, poll_label, scheduled_at, status, late,"
                    " is_first_complete, source, created_at) VALUES (900, 'PL', ?, 'T-15', ?, 'empty', 0, 0, 'other', ?)",
                    [f"{d:%Y-%m-%d %H:%M:%S.%f}" for d in (o.kickoff_at, o.scheduled_at, KO)])
        con.commit()
        con.close()
    event.listen(Obs, "before_insert", outside_the_lock)
    try:
        t = live.tick(KO - timedelta(minutes=15), adapter=FakeAdapter([FULL]))
    finally:
        event.remove(Obs, "before_insert", outside_the_lock)
    (row,) = _rows()
    assert (t.already, t.rows, row.source, row.status) == (1, [], "other", "empty")

    def no_status(mapper, connection, o):
        o.status = None
    event.listen(Obs, "before_insert", no_status)
    try:
        with pytest.raises(IntegrityError, match="NOT NULL"):
            live.tick(KO - timedelta(minutes=5), adapter=FakeAdapter([FULL]))
    finally:
        event.remove(Obs, "before_insert", no_status)
