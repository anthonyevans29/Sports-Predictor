"""THE SOCCER INJURIES FEED INTO THE AVAILABILITY RECORD (ARCHITECT 2026-12-23, addendum 762 item 3; #1052;
src/availability/soccer_injuries.py). Held to, each with its test: the list asserted is the list the injuries table was
given (3(a)); the raw answer kept with its sha256; the list at an instant (3(b)) with an entry that dropped, absent from
it and still open under as_of; the fixture's keys (3(c)); the hook's three failures, the sync's exit and rows unchanged
(3(g)); no provider call added; the migration script's named step (3(f)); the receipt line's files and bytes and the
earlier file named for equal bytes (3(h)); no chain step's exit moved by a soccer injury fact (3(e)).
Throwaway SQLite files, synthetic answers, no network; payloads go to the test's own tmp directory."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta

import pytest
from click.testing import CliRunner
from sqlalchemy import text

import migrate_availability_record as mig
from src.availability import record as rec
from src.availability import soccer_injuries as si
from src.db import schema
from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)

SEASON = "2026/27"
NOW = datetime(2026, 12, 26, 14, 0)
OLD_WORDS = ("nflverse_depth_charts", "nhl_api_landing", "sportsdataio_goalies")


@pytest.fixture
def store(iso_db, tmp_path, monkeypatch):  # noqa: F811
    """iso_db with the app's ENGINE on the same file (the migration reads it), migrated, and the payloads' root here."""
    from src.db import database
    monkeypatch.setattr(database, "_engine", database.SessionLocal.kw["bind"])
    monkeypatch.setattr(si, "PAYLOAD_BASE", tmp_path)
    assert mig.main() == 0
    return tmp_path


class Resp:
    def __init__(self, body, status=200):
        self.content = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.status_code = status

    def json(self):
        return json.loads(self.content)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"{self.status_code} for the injuries read")


def answer(team, *entries):
    """A synthetic /injuries answer: entries are (name, fixture id, fixture datetime or None[, type, reason])."""
    out = []
    for name, fid, at, *more in entries:
        typ, reason = (*more, "Missing Fixture", "Knee Injury")[:2] if len(more) < 2 else more[:2]
        out.append({"player": {"id": 7, "name": name, "type": typ, "reason": reason, "position": None},
                    "team": {"id": int(team)},
                    "fixture": {"id": fid, "date": at.isoformat() + "+00:00" if at else None,
                                "timestamp": int(at.timestamp()) if at else None}})
    return {"get": "injuries", "parameters": {"team": team}, "errors": [], "results": len(out), "response": out}


class Clock:
    def __init__(self, at=NOW):
        self.at = at

    def __call__(self):
        self.at += timedelta(milliseconds=250)
        return self.at


@pytest.fixture
def adapter(monkeypatch):
    """The real soccer adapter with a scripted session: `a.answers[team] = a Resp, a body, or an exception`."""
    from src.adapters import api_football as af
    from src.ingestion import service as sv
    a = af.APIFootballAdapter(api_key="k" * 32)
    a.answers, a.asked = {}, []
    monkeypatch.setattr(a, "_throttle", lambda: None)
    monkeypatch.setattr(af.time, "sleep", lambda s: None)
    clock = Clock()
    a.clock = clock
    monkeypatch.setattr(af, "utc_now_naive", clock)
    monkeypatch.setattr(sv, "utc_now_naive", clock)

    def get(url, params=None, timeout=None):
        a.asked.append((url, dict(params or {})))
        got = a.answers[str(params["team"])]
        got = got.pop(0) if isinstance(got, list) else got
        if isinstance(got, Exception):
            raise got
        return got if isinstance(got, Resp) else Resp(got)
    monkeypatch.setattr(a._session, "get", get)
    return a


def teams(*ids) -> dict:
    """PL with one team per provider id: {provider id: our team id}."""
    from src.db.database import session_scope
    from src.db.schema import Competition, CompetitionTeam, Sport, Team
    out = {}
    with session_scope() as s:
        c = Competition(sport=Sport.SOCCER, code="PL", name="PL", area="X", type="LEAGUE")
        s.add(c)
        s.flush()
        for i in ids:
            t = Team(sport=Sport.SOCCER, name=f"Club {i}", external_ids={"api_football": str(i)})
            s.add(t)
            s.flush()
            s.add(CompetitionTeam(competition_id=c.id, team_id=t.id, season=SEASON))
            out[str(i)] = t.id
    return out


def sync(a, *team_ids):
    from src.ingestion.service import IngestionService
    svc = IngestionService(a)
    return svc.sync_injuries_for_teams(list(team_ids), SEASON) if team_ids else svc.sync_injuries("PL", SEASON)


def table() -> list[tuple]:
    from src.db.database import session_scope
    from src.db.schema import Injury
    with session_scope() as s:
        return [(r.team_id, r.player_name, r.type, r.reason, r.player_position, r.fixture_source_id)
                for r in s.query(Injury).order_by(Injury.id)]


def observations() -> list:
    from src.db.database import session_scope
    from src.db.schema import AvailabilityObservation as O
    with session_scope() as s:
        return s.query(O).order_by(O.id).all()


def assertions(oid=None) -> list:
    from src.db.database import session_scope
    from src.db.schema import AvailabilityAssertion as A
    with session_scope() as s:
        q = s.query(A).order_by(A.id)
        return (q.filter(A.observation_id == oid) if oid else q).all()


def the_list(team, at):
    from src.db.database import readonly_scope
    with readonly_scope() as s:
        return si.list_at(s, team, at)


def names(got):
    return None if got is None else [e["player_name"] for e in got.entries]


SOON, LAST, OLD = NOW + timedelta(days=1), NOW - timedelta(days=5), NOW - timedelta(days=30)


# ---- the adapter's fetch ---------------------------------------------------------------------------------------------

def test_the_fetch_keeps_the_answer_as_served_and_returns_the_rows_it_did(adapter):
    body = json.dumps(answer("42", ("Ben Synth", 9, SOON)), indent=3).encode()        # bytes no re-dump would give
    adapter.answers["42"] = Resp(body)
    got = adapter.list_injuries("42", SEASON)
    assert got == [{"player_name": "Ben Synth", "player_position": None, "reason": "Knee Injury",
                    "type": "Missing Fixture", "fixture_source_id": "9", "fixture_date": SOON.isoformat() + "+00:00"}]
    raw = adapter.last_injuries_answer
    assert (raw.body, raw.http_status) == (body, 200) and raw.fetched_at is not None
    assert raw.endpoint == "https://v3.football.api-sports.io/injuries?team=42&season=2026"
    assert adapter.asked == [("https://v3.football.api-sports.io/injuries", {"team": "42", "season": 2026})]
    assert "k" * 32 not in raw.endpoint and rec.endpoint_refusal(raw.endpoint) is None


def test_a_rate_limited_read_keeps_the_second_answer(adapter):
    ok = answer("42", ("Ben Synth", 9, SOON))
    adapter.answers["42"] = [Resp(b"slow down", 429), Resp(ok)]
    assert len(adapter.list_injuries("42", SEASON)) == 1 and len(adapter.asked) == 2
    assert json.loads(adapter.last_injuries_answer.body) == ok and adapter.last_injuries_answer.http_status == 200


def test_a_read_that_never_answered_names_its_url_and_no_clock(adapter):
    adapter.answers["42"] = ConnectionError("no route")
    with pytest.raises(ConnectionError):
        adapter.list_injuries("42", SEASON)
    raw = adapter.last_injuries_answer
    assert raw.endpoint.endswith("team=42&season=2026") and (raw.fetched_at, raw.http_status, raw.body) == (None,) * 3


# ---- what one sync records -------------------------------------------------------------------------------------------

def test_the_list_asserted_is_the_list_the_table_was_given(store, adapter, capsys):
    ids = teams(42)
    adapter.answers["42"] = answer(
        "42", ("Ben Synth", 9, SOON, "Questionable", "Knock"), ("Åsa Nåme-Jr.", 8, LAST),
        ("Long Gone", 3, OLD), ("No Date", None, None), ("Ben Synth", 5, OLD))
    sync(adapter)
    (o,) = observations()
    rows = assertions()
    assert [(r.team_id, r.player_name, r.attrs["type"], r.attrs["reason"], r.attrs["position"],
             r.attrs["entry_fixture_id"]) for r in rows] == table()
    assert [r.player_name for r in rows] == ["Ben Synth", "Åsa Nåme-Jr.", "No Date"]  # Long Gone: out of the keep
    assert rows[0].attrs == {"type": "Questionable", "reason": "Knock", "position": None, "entry_fixture_id": "9",
                             "entry_fixture_date": SOON.isoformat() + "+00:00"}
    for r in rows:                                                                             # 3(c)
        assert not {"source_match_id", "match_id"} & set(r.attrs)
        assert (r.kind, r.match_id, r.player_id, r.source_player_id, r.source_team, r.team_id, r.source_stamp) == (
            "injury_status", None, None, None, "42", ids["42"], None)
        assert r.recorded_at == o.fetched_at
    assert (o.source, o.status, o.rows_asserted, o.http_status, o.match_id, o.poll_label) == (
        "api_football_injuries", "complete", 3, 200, None, None)
    # the provider's WHOLE answer stays recoverable, byte for byte, the dropped entry in it
    kept = store / o.payload_path
    assert o.payload_path.startswith(f"logs/availability/api_football_injuries/{o.fetched_at:%Y-%m-%d}/")
    assert hashlib.sha256(kept.read_bytes()).hexdigest() == o.payload_sha256
    assert json.loads(kept.read_bytes()) == adapter.answers["42"] and b"Long Gone" in kept.read_bytes()
    out = capsys.readouterr().out
    assert (f"availability record (api_football_injuries): 1 observation(s) (complete 1), 3 assertion(s); payloads "
            f"written: 1 file(s), {kept.stat().st_size} bytes\n") in out
    assert "Synth" not in out                                                                  # counts, never a name


def test_empty_failed_and_all_older_than_the_keep(store, adapter, capsys):
    teams(1, 2, 3)
    adapter.answers = {"1": answer("1"), "2": RuntimeError("boom api_token=abcdef123456"),
                       "3": answer("3", ("Long Gone", 3, OLD))}
    r = sync(adapter)
    by = {si._team_of(o.endpoint): o for o in observations()}
    assert {k: (o.status, o.rows_asserted) for k, o in by.items()} == {
        "1": ("empty", 0), "2": ("failed", 0), "3": ("complete", 0)}
    assert by["1"].payload_path and by["3"].payload_path  # an empty answer is kept too
    assert (by["2"].payload_path, by["2"].payload_sha256, by["2"].http_status) == (None, None, None)
    assert by["2"].fetched_at is not None and by["2"].error.startswith("RuntimeError: boom")
    assert "abcdef123456" not in by["2"].error
    assert len(r.failed_reads) == 1 and r.empty_answers == ["Club 1"]
    assert "3 observation(s) (complete 1, empty 1, failed 1), 0 assertion(s)" in capsys.readouterr().out
    later = NOW + timedelta(days=1)
    assert names(the_list("1", later)) == [] and names(the_list("3", later)) == []
    assert the_list("2", later) is None and the_list("77", later) is None  # no list known: not an empty one


def test_a_team_the_provider_was_never_asked_for_has_no_observation(store, adapter):
    from src.db.database import session_scope
    from src.db.schema import Team
    ids = teams(42)
    with session_scope() as s:
        s.get(Team, ids["42"]).external_ids = {}
    r = sync(adapter, ids["42"], 999)
    assert adapter.asked == [] and observations() == [] and len(r.failed_reads) == 2


# ---- 3(b): the list at an instant ------------------------------------------------------------------------------------

def test_an_entry_that_dropped_is_absent_from_the_list_and_still_open_under_as_of(store, adapter):
    """762 item 3(b): "a test pins an entry that dropped, absent from the list at a later instant and still open under
    as_of". A failed fetch is passed over; an empty answer is a list of none; an entry that returns is on it again."""
    from src.db.database import readonly_scope
    ids = teams(4, 42)                                                      # 42 is read last: the newest "team=4..."
    a, b = ("Ay Stays", 9, SOON), ("Bee Drops", 9, SOON)
    adapter.answers["4"] = answer("4", ("Other Club", 9, SOON))
    at = []
    for got in (answer("42", a, b), ConnectionError("x"), answer("42", a), answer("42"), answer("42", b)):
        adapter.answers["42"] = got
        sync(adapter)
        at.append(adapter.clock.at)
        adapter.clock.at += timedelta(hours=1)
    assert the_list("42", at[0] - timedelta(hours=2)) is None
    assert [names(the_list("42", t)) for t in at] == [
        ["Ay Stays", "Bee Drops"], ["Ay Stays", "Bee Drops"], ["Ay Stays"], [], ["Bee Drops"]]
    assert the_list("42", at[1]).observation_id == the_list("42", at[0]).observation_id  # the failed one passed over
    assert the_list("42", at[3]).status == "empty"
    assert names(the_list("4", at[4])) == ["Other Club"]                    # "team=4" is not "team=42"
    assert the_list("42", at[0]).entries[0] == {
        "player_name": "Ay Stays", "team_id": ids["42"], "type": "Missing Fixture", "reason": "Knee Injury",
        "position": None, "entry_fixture_id": "9", "entry_fixture_date": SOON.isoformat() + "+00:00"}
    with readonly_scope() as s:                                             # NOT a list: every entry ever seen is open
        open_ = {f.interval.last.player_name for f in rec.as_of(s, "soccer", at[3], team="42")}
    assert open_ == {"Ay Stays", "Bee Drops"}
    import cli as cli_mod                                                   # the one command that prints them says so
    out = CliRunner().invoke(cli_mod.cli, ["availability", "--sport", "soccer", "--team", "42", "--as-of",
                                           at[3].isoformat() + "Z"]).output
    assert "2 fact(s) in force" in out and "open intervals, not a team's list" in out
    assert si.SOURCE not in rec.SNAPSHOT_SOURCES and si.SOURCE not in rec.SOURCE_MATCH_IDS
    assert rec.SOURCES[si.SOURCE] is None and rec.attributions([si.SOURCE]) == []                # 3(d)


def test_our_own_team_id_never_names_another_clubs_list(store, adapter):
    """history()'s team filter also reads our team_id where the text is a number; a club whose provider id is another
    club's own id gets its own entries alone."""
    ids = teams(900, 901)
    from src.db.database import session_scope
    from src.db.schema import Team
    with session_scope() as s:                                              # club 901's provider id = club 900's own id
        s.get(Team, ids["901"]).external_ids = {"api_football": str(ids["900"])}
    adapter.answers = {"900": answer("900", ("Nine Hundred", 9, SOON)),
                       str(ids["900"]): answer("1", ("Other", 9, SOON))}
    sync(adapter)
    assert names(the_list("900", NOW + timedelta(days=1))) == ["Nine Hundred"]
    assert names(the_list(str(ids["900"]), NOW + timedelta(days=1))) == ["Other"]


# ---- 3(h): payloads --------------------------------------------------------------------------------------------------

def test_equal_bytes_name_the_earlier_file_while_it_holds_them(store, adapter, capsys):
    teams(42)
    adapter.answers["42"] = answer("42", ("Ben Synth", 9, SOON))
    sync(adapter)
    adapter.clock.at += timedelta(days=1)                                   # another day's folder would be another path
    capsys.readouterr()
    sync(adapter)
    one, two = observations()
    assert (one.payload_path, one.payload_sha256) == (two.payload_path, two.payload_sha256) and two.rows_asserted == 1
    assert ("payloads written: 0 file(s), 0 bytes; 1 unchanged, naming the earlier file") in capsys.readouterr().out
    files = lambda: sorted(p.name for p in store.rglob("*team_42.json"))    # noqa: E731
    assert len(files()) == 1
    (store / one.payload_path).write_bytes(b"altered")                      # no longer those bytes: kept afresh
    sync(adapter)
    three = observations()[-1]
    assert three.payload_path != one.payload_path and len(files()) == 2
    assert hashlib.sha256((store / three.payload_path).read_bytes()).hexdigest() == three.payload_sha256
    adapter.answers["42"] = answer("42", ("Ben Synth", 9, SOON), ("New One", 9, SOON))
    sync(adapter)
    adapter.answers["42"] = answer("42", ("Ben Synth", 9, SOON))  # equal to an older one, not to the last kept
    sync(adapter)
    assert len(files()) == 4


def test_an_answer_the_record_refuses_is_a_failed_row_that_names_its_file(store, adapter, capsys):
    ids = teams(42, 43)
    adapter.answers = {"42": answer("42", ("N" * 129, 9, SOON)), "43": answer("43", ("Ben Synth", 9, SOON))}
    sync(adapter)
    bad, good = observations()
    assert (bad.status, bad.rows_asserted, good.status) == ("failed", 0, "complete")
    assert "player_name is longer than 128" in bad.error and (store / bad.payload_path).is_file()
    assert [r[0] for r in table()] == [ids["42"], ids["43"]]                 # the sync kept both
    assert "(complete 1, failed 1)" in capsys.readouterr().out


def test_a_200_the_adapter_could_not_read_is_a_failed_row_that_keeps_its_answer(store, adapter):
    """762 item 3(a), "THE RAW ANSWER is kept": the bytes of an answer that arrived and could not be read are the only
    evidence of what was served. A status that is not 200 keeps none. Both are passed over by the list."""
    teams(1, 2)
    adapter.answers = {"1": answer("1", ("Ben Synth", 9, SOON)), "2": answer("2", ("Cy Synth", 9, SOON))}
    sync(adapter)
    adapter.answers = {"1": Resp(b"<html>maintenance</html>"), "2": Resp(b"no", 404)}
    sync(adapter)
    bad, refused = observations()[2:]
    assert (bad.status, bad.http_status) == ("failed", 200) and bad.error
    assert (store / bad.payload_path).read_bytes() == b"<html>maintenance</html>"
    assert (refused.status, refused.http_status, refused.payload_path) == ("failed", 404, None)
    assert names(the_list("1", adapter.clock.at)) == ["Ben Synth"] and names(the_list("2", adapter.clock.at)) == [
        "Cy Synth"]


# ---- 3(g): the hook never touches the sync ---------------------------------------------------------------------------

def _games(*pairs) -> str:
    """A scheduled PL match per pair of our team ids: their ids, as the closing names them to --match-ids."""
    from src.db.database import session_scope
    from src.db.schema import Competition, Match, MatchStatus, Sport
    with session_scope() as s:
        c = s.query(Competition).filter_by(code="PL").one()
        out = [Match(sport=Sport.SOCCER, competition_id=c.id, season=SEASON, utc_date=SOON,
                     status=MatchStatus.SCHEDULED, home_team_id=h, away_team_id=a) for h, a in pairs]
        s.add_all(out)
        s.flush()
        return ",".join(str(m.id) for m in out)


def _command(monkeypatch, adapter, *more):
    """`sync-injuries` as a chain runs it: (exit code, its lines without the record's own, the injuries rows)."""
    import cli as cli_mod
    monkeypatch.setattr(cli_mod, "_adapter_for_competition", lambda code: adapter)
    r = CliRunner().invoke(cli_mod.cli, ["sync-injuries", "--competition", "PL", "--season", SEASON, *more])
    lines = r.output.splitlines()
    mine = [x for x in lines if "availability record" in x]
    return r.exit_code, [x for x in lines if x not in mine], table(), mine


def _break_hook(monkeypatch):
    def boom(reads):
        raise ValueError("the hook raised")
    monkeypatch.setattr(si, "record_reads", boom)


def _unmigrate(monkeypatch):
    from src.db import database
    with database._engine.begin() as c:
        c.execute(text(f"DROP TABLE {rec.MIGRATION_MARKER}"))


def _guard_sql(words) -> str:
    want = next(sql for n, _t, sql in schema.AVAILABILITY_TRIGGERS if n == mig.OBS_GUARD)
    new = schema._sql_words(schema.AVAILABILITY_SOURCES)
    assert want.count(new) == 1
    return want.replace(new, schema._sql_words(words))


def _old_guard(monkeypatch=None):
    """The store as every machine holds it until the step has run: the guard of the three words."""
    from src.db import database
    with database._engine.begin() as c:
        c.execute(text(f"DROP TRIGGER {mig.OBS_GUARD}"))
        c.execute(text(_guard_sql(OLD_WORDS)))


def _locked(monkeypatch):
    from sqlalchemy.exc import OperationalError

    def boom(*a, **k):
        boom.waits += 1
        raise OperationalError("INSERT", {}, Exception("database is locked"))
    boom.waits = 0
    monkeypatch.setattr(rec, "write_observation", boom)
    return boom


@pytest.mark.parametrize("breaks,said", [
    (_break_hook, "NOT RECORDED, the hook failed (ValueError); the injuries sync stands"),
    (_unmigrate, "3 read(s) NOT RECORDED: migrate_availability_record.py has not run on this store"),
    (_old_guard, "3 read(s) NOT RECORDED: the store's source guard does not name this source"),
    (_locked, "3 read(s) NOT RECORDED: the database refused the write (Exception)")])
@pytest.mark.parametrize("form", ["plain", "strict", "closing"])
def test_the_syncs_exit_rows_and_lines_are_the_same_when_the_hook_cannot_write(store, adapter, monkeypatch, breaks,
                                                                              said, form):
    """762 item 3(g): "One test for each of these, showing the sync's exit and its rows unchanged: the hook raising; a
    store not migrated; a store whose guard is still the old one." With a failed read, so --strict exits 1 both times;
    and a locked database, which costs one wait and not one per team. `closing` is the closing chain's own form, the
    covered games by id (chains.py, _CLOSING_ADD): the service's other method, with its own hook."""
    ids = teams(1, 2, 3)
    adapter.answers = {"1": answer("1", ("Ben Synth", 9, SOON)), "2": answer("2"), "3": ConnectionError("no route")}
    more = {"plain": [], "strict": ["--strict"],
            "closing": ["--match-ids", _games((ids["1"], ids["2"]), (ids["3"], ids["1"])), "--strict"]}[form]
    want = _command(monkeypatch, adapter, *more)
    assert want[0] == (0 if form == "plain" else 1) and "3 observation(s)" in want[3][0]
    n, files = len(observations()), len(list(store.rglob("*.json")))
    adapter.answers["1"] = Resp(json.dumps(adapter.answers["1"], indent=2).encode())  # new bytes: a file would be kept
    asked = len(adapter.asked)
    lock = breaks(monkeypatch)
    got = _command(monkeypatch, adapter, *more)
    assert breaks is not _locked or lock.waits == 1
    assert got[:3] == want[:3] and [r[1] for r in got[2]] == ["Ben Synth"]             # the exit, the lines, the rows
    assert len(adapter.asked) - asked == 3                                             # one read a team, as before
    assert len(got[3]) == 1 and said in got[3][0]
    assert len(observations()) == n and len(list(store.rglob("*.json"))) == files      # nothing half written


def test_a_stream_that_cannot_be_written_is_not_the_syncs_failure(store, adapter, monkeypatch):
    """The web paths printed nothing before this hook: its one line on a dead stdout must not fail a stored sync."""
    import sys

    class Dead:
        def write(self, *a):
            raise OSError(5, "Input/output error")

        flush = write
    teams(1)
    adapter.answers = {"1": answer("1", ("Ben Synth", 9, SOON))}
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", Dead())
        r = sync(adapter)
    assert r.created == 1 and [x[1] for x in table()] == ["Ben Synth"] and len(observations()) == 1


def test_the_closings_tail_and_key_line_still_read_the_commands_last_lines(store, adapter, monkeypatch):
    """The record's line is printed BEFORE the command's own summary: the closing's five-line tail keeps its
    EMPTY-ANSWER line last, and a step's receipt line reads what it read."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy" / "hosting"))
    import closing
    teams(1, 2)
    adapter.answers = {"1": answer("1", ("Ben Synth", 9, SOON)), "2": answer("2")}
    code, lines, _, mine = _command(monkeypatch, adapter)
    import cli as cli_mod
    out = CliRunner().invoke(cli_mod.cli, ["sync-injuries", "--competition", "PL", "--season", SEASON]).output
    tail = out.strip().splitlines()[-5:]
    assert code == 0 and tail[-1].startswith("EMPTY-ANSWER (PL): 1 team(s)") and tail[-2].startswith("✓ Injuries (PL)")
    assert closing.empty_answers(["sync-injuries"], tail) == ["Club 2"]
    assert mine and out.index("availability record") < out.index("✓ Injuries")


def test_another_sports_adapter_is_never_recorded(store, capsys):
    from src.ingestion.service import IngestionService
    ids = teams(42)
    from src.db.database import session_scope
    from src.db.schema import Team
    with session_scope() as s:
        s.get(Team, ids["42"]).external_ids = {"api_american_football": "42"}
    ad = type("A", (), {"source_name": "api_american_football", "last_injuries_answer": object(),
                        "list_injuries": lambda self, sid, season: [{"player_name": "QB", "current_status": True}]})()
    IngestionService(ad).sync_injuries_for_teams([ids["42"]], "2026")
    assert len(table()) == 1 and observations() == [] and "availability record" not in capsys.readouterr().out


# ---- 3(f): the migration script's named step -------------------------------------------------------------------------

def _stored() -> dict:
    from src.db import database
    with database._engine.connect() as c:
        return mig._triggers(c)


def test_the_guard_step_replaces_one_trigger_in_one_transaction_and_says_so(store, adapter, capsys):
    teams(42)
    adapter.answers["42"] = answer("42", ("Ben Synth", 9, SOON))
    sync(adapter)
    rows = [(o.id, o.payload_sha256) for o in observations()]
    _old_guard()
    before = _stored()
    assert "api_football_injuries" not in before[mig.OBS_GUARD]
    capsys.readouterr()
    assert mig.main() == 0
    out, after = capsys.readouterr().out, _stored()
    assert "STEP SOURCE-VOCABULARY-GUARD (addendum 762 item 3(f))" in out
    assert f"  before: {before[mig.OBS_GUARD]}\n" in out and f"  after:  {after[mig.OBS_GUARD]}\n" in out
    assert "'api_football_injuries'" in after[mig.OBS_GUARD]
    assert {k: v for k, v in after.items() if k != mig.OBS_GUARD} == {
        k: v for k, v in before.items() if k != mig.OBS_GUARD} and len(after) == 8
    assert "every other trigger untouched (7): " in out
    assert all(k in out.split("untouched (7): ")[1].splitlines()[0] for k in after if k != mig.OBS_GUARD)
    assert [(o.id, o.payload_sha256) for o in observations()] == rows                  # no row touched
    assert mig.main() == 0  # run twice: kept, nothing dropped
    assert "· Kept: it already names every word; nothing dropped" in capsys.readouterr().out and _stored() == after
    sync(adapter)
    assert len(observations()) == 2                                                    # and the feed writes again


def test_a_step_that_fails_between_the_drop_and_the_create_leaves_the_old_guard(store, monkeypatch, capsys):
    _old_guard()
    before = _stored()
    bad = tuple((n, t, "CREATE TRIGGER nonsense" if n == mig.OBS_GUARD else sql)
                for n, t, sql in schema.AVAILABILITY_TRIGGERS)
    monkeypatch.setattr(mig, "AVAILABILITY_TRIGGERS", bad)
    from src.db import database
    assert mig.source_vocabulary_guard(database._engine) is False
    assert _stored() == before                                                         # the DROP was rolled back
    assert "rolled back" in capsys.readouterr().out
    monkeypatch.setattr(mig, "source_vocabulary_guard", lambda engine: False)
    monkeypatch.setattr(mig, "AVAILABILITY_TRIGGERS", schema.AVAILABILITY_TRIGGERS)
    assert mig.main() == 1                                                             # a failed step is the exit's


def test_the_deploy_lists_a_new_file_that_runs_the_same_migration():
    """Addendum 354 item 2(a) (#950): a change to the stored schema ships with a NEW migrate_<what>.py, which "may do no
    more than call the idempotent migration"."""
    import migrate_availability_source_words as words
    assert words.main is mig.main


def test_the_new_guard_still_refuses_an_unknown_word(store):
    from src.db import database
    raw = ("INSERT INTO availability_observations (sport, source, endpoint, fetched_at, status, late, rows_asserted, "
           "created_at) VALUES ('SOCCER', :w, 'x', '2026-12-26 14:00:00', 'empty', 0, 0, '2026-12-26 14:00:00')")
    with database._engine.begin() as c:
        c.execute(text(raw), {"w": "api_football_injuries"})
    with pytest.raises(Exception, match="source is not in the vocabulary"), database._engine.begin() as c:
        c.execute(text(raw), {"w": "api_football"})


# ---- 3(e): no chain step's exit moves --------------------------------------------------------------------------------

def _fact(at):
    rec.write_observation({"sport": "soccer", "source": si.SOURCE, "status": "complete", "fetched_at": at,
                           "endpoint": "https://v3.football.api-sports.io/injuries?team=42&season=2026"},
                          [si.assertion({"player_name": "Ben Synth", "type": "Missing Fixture", "reason": "Knee",
                                         "fixture_source_id": "9", "fixture_date": None}, 1, "42")])


def _run(store, steps, page):
    """Each step's exit and output, and the page the last one wrote without its clocks. The receipts another test left
    in this process are drained first: a chain's step is a process of its own."""
    import cli as cli_mod
    from src.walters import soccer_v23_shadow as sh
    from src.walters.training import take_orientation_receipts
    sh.take_receipts()
    take_orientation_receipts()
    out = [(r.exit_code, r.output) for r in (CliRunner().invoke(cli_mod.cli, list(x)) for x in steps)]
    got = json.loads((store / page).read_text())
    got.pop("exported_at", None)
    for r in got.get("predictions", ()):
        (r.get("prediction") or {}).pop("computed_at", None)
    return out, got


def test_a_soccer_injury_fact_moves_no_soccer_steps_exit_page_or_line(store, monkeypatch):
    """762 item 3(e): "on a store that holds a soccer injury fact, that no chain step's exit changes, the dormant v23
    shadow export's among them", and v23's own record reader still refuses it. The steps before the kickoff."""
    from src.db.database import readonly_scope
    from src.walters import soccer_v23 as sv
    from src.walters import soccer_v23_shadow as sh
    from tests.test_pl_availability import KICK, MIXED, _world
    _world(MIXED)
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    monkeypatch.setattr(sh, "env_now", lambda: KICK - timedelta(hours=20))
    steps = (["predict", "--sport", "soccer", "--competition", "PL", "--season", SEASON],
             ["evaluate", "--sport", "soccer"],
             ["export-predictions", "--sport", "soccer", "--competition", "PL", "--status", "scheduled",
              "--start", "2026-11-07", "--end", "2026-11-09", "--out", "page.json"])
    want = _run(store, steps, "page.json")
    _fact(KICK - timedelta(days=2))
    got = _run(store, steps, "page.json")
    assert [c for c, _ in want[0]] == [0, 0, 0], want[0]
    assert got == want and len(got[1]["predictions"]) == 1
    assert sum("dormant (" in o for _, o in got[0]) == 2  # the shadow's line, in both steps
    with readonly_scope() as s, pytest.raises(sv.GateRefused, match="api_football_injuries injury_status 1"):
        sv.StoreRecord(s).at(KICK)
    assert sv.SOCCER_SOURCES == ()  # no mapping is ruled with this PR


def test_the_graded_page_and_the_records_own_chain_step_are_the_same_beside_a_soccer_fact(store):
    """3(e) again: the steps after the game, with a graded row on the page, and `availability-nflverse`, the one chain
    step that reads and writes this record: it is scoped to its own source."""
    from src.db.database import session_scope
    from src.db.schema import Match, MatchStatus, Result
    from tests import test_availability_nflverse as nfl
    from tests.test_pl_availability import KICK, MIXED, _predict, _world
    mid = _world(MIXED)
    _predict()
    with session_scope() as s:
        m = s.get(Match, mid)
        m.status, m.home_score, m.away_score = MatchStatus.FINISHED, 2, 1
        m.full_time_result = Result.HOME
    steps = (["evaluate", "--sport", "soccer"],
             ["export-results", "--sport", "soccer", "--competition", "PL", "--date", "2026-11-08", "--out", "r.json"])
    assert _run(store, steps, "r.json")[0][0][0] == 0                                  # graded, once
    want = _run(store, steps, "r.json")
    _fact(KICK - timedelta(days=2))
    got = _run(store, steps, "r.json")
    assert [c for c, _ in want[0]] == [0, 0] and got == want and got[1]["count"] == 1, want
    nfl._teams("BAL")
    chart = str(nfl._write(store / "depth_charts_2026.csv", nfl._chart(nfl.D1, "BAL", 6)))
    r = CliRunner().invoke(nfl._cli(), ["availability-nflverse", "--file", chart])
    assert r.exit_code == 0, r.output
    assert sorted(o.source for o in observations()) == [si.SOURCE, "nflverse_depth_charts"]
