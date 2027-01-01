"""REPAIR-MLB-FALLBACK (#727; ARCHITECT 2027-01-01, addendum 873 item 3(b)-(c)): on the host a stored copy of a game
took the api-sports number and the score of the same clubs' other game. The world is synthetic, and its two files are
made by the repo's own code from one base file: THE HOST's by mlb_apisports.sync_matches (the fallback gives the copy
the other game's number, as it did in 2026), THE LAPTOP's by dedupe-mlb-twins (class 2) and retire-orphans. The row ids
are this file's own, none of them the host's: no row id stands in the code.

  clubs Hawks, Owls: 101 a game (FINISHED 3-4), 102 its SCHEDULED copy (one game number), 103 their other game five
    hours later (FINISHED 9-8); the three rows stand as addendum 870 item 3(b) describes the host's.
  clubs Jays, Rays: 111, 112, 113 the same, a day later.
  the World Series, Hawks and Jays: 201-205 (Hawks in five; 203 to 205 at the Jays' park), 206 and 207 never played,
    each with a prediction. Beside it, and never part of it: 211 and 212, the two clubs' games of the regular season,
    and 213, another pair's game of the same stage."""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, func, select

Z = datetime.fromisoformat
NOW = Z("2027-01-02T12:00")
U = Z("2026-07-07T17:10")
CLUBS = {1: "Hawks", 2: "Owls", 3: "Jays", 4: "Rays"}
# (id, game number, start, status, home club, away club, home runs, away runs, stage, series game number)
ROWS = [(101, "700001", U, "FINISHED", 1, 2, 3, 4, "R", None),
        (102, "700001", U, "SCHEDULED", 1, 2, None, None, "R", None),
        (103, "700002", U + timedelta(hours=5), "FINISHED", 1, 2, 9, 8, "R", None),
        (111, "700011", U + timedelta(days=1), "FINISHED", 3, 4, 2, 0, "R", None),
        (112, "700011", U + timedelta(days=1), "SCHEDULED", 3, 4, None, None, "R", None),
        (113, "700012", U + timedelta(days=1, hours=5), "FINISHED", 3, 4, 1, 6, "R", None),
        *[(200 + n, f"70020{n}", Z("2026-10-23T00:08") + timedelta(days=n), "FINISHED" if n < 6 else "SCHEDULED",
           *((3, 1, *((1, 5) if n < 6 else (None, None))) if n in (3, 4, 5) else
             (1, 3, *((5, 1) if n == 1 else (0, 7) if n == 2 else (None, None)))), "W", n) for n in range(1, 8)],
        (211, "700211", Z("2026-06-01T18:00"), "FINISHED", 3, 1, 4, 2, "R", None),
        (212, "700212", Z("2026-06-02T18:00"), "FINISHED", 1, 3, 2, 4, "R", None),
        (213, "700213", Z("2026-10-20T18:00"), "FINISHED", 2, 4, 4, 2, "W", 1)]
SERVED = {101: 801, 103: 802, 111: 811, 113: 812, **{200 + n: 820 + n for n in range(1, 6)},
          **{i: 1000 + i for i in (211, 212, 213)}}
TWINS, UNPLAYED = [102, 112], [206, 207]
ALL = ",".join(map(str, TWINS + UNPLAYED))


class Fallback:
    """The api-sports client: the season's played games, each once, with its own number, time and score."""
    requests_remaining = 9

    def __init__(self, leave_out=()):
        self.out = set(leave_out)

    def list_teams(self, season):
        return [{"id": k, "name": v, "code": None} for k, v in CLUBS.items()]

    def _get(self, path, params=None):
        by = {r[0]: r for r in ROWS}
        return {"response": [
            {"id": num, "date": by[i][2].strftime("%Y-%m-%dT%H:%M:%S+00:00"), "status": {"short": "FT", "long": "FT"},
             "teams": {"home": {"id": by[i][4], "name": CLUBS[by[i][4]]}, "away": {"id": by[i][5],
                                                                                   "name": CLUBS[by[i][5]]}},
             "scores": {"home": {"total": by[i][6]}, "away": {"total": by[i][7]}}}
            for i, num in SERVED.items() if i not in self.out]}


class Statsapi:
    """retire-orphans' one call: the postseason as played, the two unplayed games dropped."""

    def postseason_params(self, season, types):
        return {"season": season}

    def postseason_answer(self, season, types):
        return {"dates": [{"date": "2026-10-23", "games": [{"gamePk": int(r[1])} for r in ROWS
                                                           if r[8] == "W" and r[0] not in UNPLAYED]}]}


@contextmanager
def on(path):
    """The app bound to `path` (the two files are two machines)."""
    from sqlalchemy.orm import sessionmaker

    import src.db.database as dbm
    eng = create_engine(f"sqlite:///{path}", future=True)
    was = dbm._engine, dbm.SessionLocal
    dbm._engine, dbm.SessionLocal = eng, sessionmaker(bind=eng, autoflush=False, future=True, expire_on_commit=False)
    try:
        yield
    finally:
        dbm._engine, dbm.SessionLocal = was
        eng.dispose()


def copy(src, dst):
    a, b = sqlite3.connect(src), sqlite3.connect(dst)
    a.backup(b)
    a.close()
    b.close()
    return str(dst)


def seed(path):
    import migrate_match_series_fields as mig
    import src.db.database as dbm
    from src.db.schema import (Competition, Match, MatchStatus, Prediction, PredictionHistory, Sport, Team)
    with on(path):
        dbm.init_db()
        assert mig.main() == 0
        with dbm.session_scope() as s:
            comp = Competition(sport=Sport.MLB, code="MLB", name="MLB", area="USA", type="LEAGUE")
            teams = {k: Team(sport=Sport.MLB, name=v, external_ids={"mlb_stats_api": str(k)}) for k, v in CLUBS.items()}
            s.add_all([comp, *teams.values()])
            s.flush()
            for i, pk, at, st, h, a, hr, ar, stage, n in ROWS:
                s.add(Match(id=i, sport=Sport.MLB, competition_id=comp.id, season="2026", stage=stage, utc_date=at,
                            status=MatchStatus[st], home_team_id=teams[h].id, away_team_id=teams[a].id, home_score=hr,
                            away_score=ar, external_ids={"mlb_stats_api": pk}))
            s.flush()
            dbm.write_match_series(s, [(r[0], {"series_game_number": r[9], "games_in_series": 7}) for r in ROWS
                                       if r[8] == "W"])
            for i in (102, 112, 206, 207):        # computed in October: months after the twins' games were played
                s.add(Prediction(match_id=i, model_version="mlb-v2", computed_at=Z("2026-10-19T23:34"),
                                 home_win_prob=0.55, away_win_prob=0.45, factor_breakdown={"k": i}))
            s.add(PredictionHistory(match_id=102, model_version="mlb-v2", computed_at=Z("2026-10-18T23:34"),
                                    home_win_prob=0.5, away_win_prob=0.5))


def fallback_run(client=None):
    from src.ingestion import mlb_apisports as fb
    return fb.sync_matches(client or Fallback(), "2026")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """{base, host, laptop}: the base file, the host's after its fallback, the laptop's after its two commands."""
    import src.timeutil as tu
    from src.ingestion import mlb_orphans as mo
    from src.ingestion import mlb_twins as mt
    monkeypatch.setenv("SP_LOCK", str(tmp_path / "db.lock"))
    monkeypatch.setattr(tu, "utc_now_naive", lambda: NOW)
    w = {k: tmp_path / f"{k}.db" for k in ("base", "host", "laptop")}
    seed(w["base"])
    copy(w["base"], w["host"])
    copy(w["base"], w["laptop"])
    with on(w["laptop"]):
        assert len(mt.run(apply=True, named=["700001", "700011"])["merged"]) == 2
        assert mo.run("2026", Statsapi(), apply=True, named=UNPLAYED, now=NOW)["applied_ids"] == UNPLAYED
    with on(w["host"]):
        fallback_run()
    return w


def rows(path, table="matches"):
    """{id: row} with every column, by raw SQL; external_ids parsed."""
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    try:
        out = {r["id"]: dict(r) for r in con.execute(f"SELECT * FROM {table}")}
    finally:
        con.close()
    for r in out.values():
        if "external_ids" in r:
            r["external_ids"] = json.loads(r["external_ids"])
    return out


def everything(path):
    con = sqlite3.connect(path)
    try:
        return list(con.iterdump())
    finally:
        con.close()


def state(path, i):
    r = rows(path)[i]
    return r["status"], r["home_score"], r["away_score"]


def patch(path, i, pop=(), put=None, **cols):
    from src.db.database import session_scope
    from src.db.schema import Match, MatchStatus
    with on(path), session_scope() as s:
        m = s.get(Match, i)
        m.external_ids = {**{k: v for k, v in m.external_ids.items() if k not in pop}, **(put or {})}
        for k, v in cols.items():
            setattr(m, k, MatchStatus[v] if k == "status" else v)


def add(path, i, like, ext, **over):
    """A new row `i`, as row `like` is, with its own external ids."""
    from src.db.database import session_scope
    from src.db.schema import Match
    with on(path), session_scope() as s:
        m = s.get(Match, like)
        s.add(Match(id=i, external_ids=ext, **{**{c: getattr(m, c) for c in (
            "sport", "competition_id", "season", "stage", "utc_date", "status", "home_team_id", "away_team_id",
            "home_score", "away_score")}, **over}))


def swap(path, i):
    """Row `i` with its home and away clubs the other way round."""
    r = rows(path)[i]
    patch(path, i, home_team_id=r["away_team_id"], away_team_id=r["home_team_id"])


def run(path, *args):
    import cli
    with on(path):
        r = CliRunner().invoke(cli.cli, ["repair-mlb-fallback", "--season", "2026", *args])
    assert r.exception is None or isinstance(r.exception, SystemExit), r.output + repr(r.exception)
    return r.exit_code, r.output


def dry(w, tmp_path, n=0):
    """The dry run on fresh copies, with another database as the app's own."""
    a, b = (copy(w[k], tmp_path / f"copy_{k}_{n}.db") for k in ("host", "laptop"))
    return run(w["base"], "--db", a, "--record", b)


def apply(w, tmp_path, n=0, **kw):
    rc, out = dry(w, tmp_path, n)
    hit = re.search(r"--match-ids (\S+) --fingerprint ([0-9a-f]{64})", out)
    assert hit, out
    args = {"ids": hit[1], "fp": hit[2], **kw}
    return run(w["host"], "--apply", "--backup", copy(w["host"], tmp_path / f"backup_{n}.db"), "--match-ids",
               args["ids"], "--fingerprint", args["fp"])


# ------------------------------------------------------------------------------------ how it came, and three repairs --

def test_the_fallback_itself_gives_the_copy_the_other_game_s_number_and_score(world):
    """Addendum 870 item 3(b)'s state, made by the sync: the copy holds the other game's score at the other game's time,
    and the other game's own row holds no number and the note that the fallback did not serve it."""
    got = rows(world["host"])
    for game, twin, own in ((101, 102, 103), (111, 112, 113)):
        assert got[game]["external_ids"]["api_baseball"] == str(SERVED[game])
        x = got[twin]["external_ids"]
        assert x["api_baseball"] == str(SERVED[own]) and Z(x["api_baseball_utc"]) == Z(got[own]["utc_date"])
        assert state(world["host"], twin) == state(world["host"], own) != state(world["host"], game)
        assert got[own]["external_ids"]["api_baseball_note"] == "apisports-unavailable"
        assert "api_baseball" not in got[own]["external_ids"]
    with on(world["host"]):                                      # and dedupe-mlb-twins refuses both
        from src.ingestion import mlb_twins as mt
        assert len(mt.run()["refused"]) == 2


def test_repair_1_the_status_alone_is_undone_by_the_next_sync(world):
    """The sync looks a row up by the fallback's number whatever its status, so the retired twin is a FINISHED game
    again, with the other game's score."""
    patch(world["host"], 102, pop=["mlb_stats_api"], put={"mlb_stats_api_prev": ["700001"]}, status="STALE_ORPHAN")
    assert state(world["host"], 102)[0] == "STALE_ORPHAN"
    with on(world["host"]):
        fallback_run()
    assert state(world["host"], 102) == ("FINISHED", 9, 8)


def test_repair_2_a_freed_number_goes_where_the_next_pairing_puts_it(world):
    """The number belongs to no row, so the sync pairs it again: with the first row of the two clubs near it that holds
    no number. Where the game's own row (101) holds none and the fallback does not list its game, that is 101, and the
    other game's score goes over the right one. Where 101 holds its number, as the sync left it here, the number does
    reach 103, and the wrong note stays on it."""
    freed = {"pop": ["mlb_stats_api", "api_baseball"], "put": {"mlb_stats_api_prev": ["700001"],
                                                               "api_baseball_prev": ["802"]}, "status": "STALE_ORPHAN"}
    keyed = copy(world["host"], world["host"].with_name("keyed.db"))
    patch(world["host"], 102, **freed)
    patch(world["host"], 101, pop=["api_baseball"])
    with on(world["host"]):
        fallback_run(Fallback(leave_out=[101]))
    assert state(world["host"], 101) == ("FINISHED", 9, 8)                           # it was 3-4
    patch(keyed, 102, **freed)
    with on(keyed):
        fallback_run()
    assert state(keyed, 101) == ("FINISHED", 3, 4)
    ext = rows(keyed)[103]["external_ids"]
    assert ext["api_baseball"] == "802" and ext["api_baseball_note"] == "apisports-unavailable"


def test_repair_3_the_command_s_holds_the_next_sync_leaves_every_row_as_the_repair_left_it(world, tmp_path):
    rc, out = apply(world, tmp_path)
    assert rc == 0, out
    left = everything(world["host"])
    with on(world["host"]):
        r = fallback_run()
    assert everything(world["host"]) == left
    assert (r["created"], r["linked_existing"], r["dh_marked"], r["finished"]) == (0, 0, [], len(SERVED))


# ------------------------------------------------------------------------------------------------------ the dry run --

def test_the_dry_run_prints_the_plan_by_our_own_row_ids_and_writes_nothing(world, tmp_path):
    a, b = copy(world["host"], tmp_path / "h.db"), copy(world["laptop"], tmp_path / "l.db")
    files = {f: open(f, "rb").read() for f in (a, b, world["base"])}
    here = sorted(p.name for p in tmp_path.iterdir())
    rc, out = run(world["base"], "--db", a, "--record", b)
    assert rc == 0, out
    assert all(open(f, "rb").read() == v for f, v in files.items())
    assert sorted(p.name for p in tmp_path.iterdir()) == here                 # no sidecar, no lock: nothing beside them
    L = out.splitlines()
    assert L[0] == "repair-mlb-fallback · DRY RUN (nothing written) · mode=ro + immutable=1"
    assert ("  [twin] match 102 is the game of match 101 stored twice, and holds the fallback number and the score of "
            "match 103") in L
    assert ("      match 103: receives the number, loses the note apisports-unavailable, takes full_time_result, "
            "status_raw") in L
    assert ("      match 101: kept as it is (a fallback number of its own: yes) · re-pointed to it: "
            "prediction_history 2, predictions 1 · left on 102: nothing") in L
    assert "      predictions marked dedupe_569, never graded: 1" in L
    assert ("  [unplayed] match 206: to STALE_ORPHAN with retire-orphans' mark, nothing else on it changed · receipt 1 "
            "ABSENT (the record's row (206 there) was retired on 2027-01-02, when the provider's answer no longer "
            "listed the game) · receipt 2 DECIDED (decided in game 5, before game 6) · a fallback number: no") in L
    assert L[-1] == ("repair-mlb-fallback · DRY RUN (nothing written) · twins 2 · unplayed games 2 · refused 0 · left "
                     "as they are 0")
    assert f"--apply --backup PATH --match-ids {ALL} --fingerprint " in L[-2]
    body = re.sub(r"\(sha256 \w+\)|--fingerprint \w+", "", out.replace(a, "").replace(b, ""))
    for word in [*CLUBS.values(), *(r[1] for r in ROWS), *map(str, SERVED.values()), "9-8", "3-4", "0.55"]:
        assert word not in body                                # no club, no game number, no score, no price


def test_the_dry_run_opens_both_copies_read_only_and_immutable(world, tmp_path, monkeypatch):
    connect, seen = sqlite3.connect, []
    a, b = copy(world["host"], tmp_path / "h.db"), copy(world["laptop"], tmp_path / "l.db")
    monkeypatch.setattr(sqlite3, "connect", lambda *x, **k: (seen.append(str(x[0])), connect(*x, **k))[1])
    assert run(world["base"], "--db", a, "--record", b)[0] == 0
    for f in (a, b):
        opened = [x for x in seen if f in x]
        assert opened and all(x.endswith("?mode=ro&immutable=1") for x in opened), opened


def test_what_is_not_this_command_s_is_counted_and_left(world, tmp_path):
    """Before the fallback ran, both pairs are dedupe-mlb-twins' class 2. Another season's pair is not read at all, and
    the record of another season is no record."""
    from src.db.schema import MatchStatus
    a, b = copy(world["base"], tmp_path / "before.db"), copy(world["laptop"], tmp_path / "l.db")
    rc, out = run(world["base"], "--db", a, "--record", b)
    assert rc == 0 and "(dedupe-mlb-twins' to judge, not read here): 2" in out
    assert "twins 0 · unplayed games 2 · refused 0" in out.splitlines()[-1]
    for i in (101, 102, 103):
        patch(world["host"], i, season="2025")
    add(world["host"], 104, 113, {"mlb_stats_api": "700012"}, status=MatchStatus.STALE_ORPHAN)     # a row long retired
    rc, out = dry(world, tmp_path)
    assert rc == 0 and "--match-ids 112,206,207 " in out and "not read here): 0" in out
    con = sqlite3.connect(world["laptop"])
    con.execute("UPDATE matches SET season = '2025'")
    con.commit()
    con.close()
    rc, out = dry(world, tmp_path, 1)
    assert rc == 2 and "--record" in out.splitlines()[-1] and "nothing written" in out.splitlines()[-1], out


# ------------------------------------------------------------------------------------------------------- the apply --

def test_the_apply_leaves_the_retired_rows_as_the_laptop_s_commands_left_them(world, tmp_path):
    before, tables = rows(world["host"]), ("predictions", "prediction_history")
    preds = {t: rows(world["host"], t) for t in tables}
    rc, out = apply(world, tmp_path)
    assert rc == 0, out
    host, laptop = rows(world["host"]), rows(world["laptop"])
    assert {i for i in host if host[i] != before[i]} == {101, 102, 103, 111, 112, 113, 206, 207}
    assert set(host) == set(before)
    for game, twin, own in ((101, 102, 103), (111, 112, 113)):
        x, y = host[twin]["external_ids"], laptop[twin]["external_ids"]
        assert host[twin]["status"] == laptop[twin]["status"] == "STALE_ORPHAN"
        assert {k: x[k] for k in y} == y                       # every key the laptop's dedupe wrote, its mark included
        assert set(x) - set(y) == {"api_baseball_prev", "api_baseball_utc", "mlb_stats_api_score_label"}
        assert x["api_baseball_prev"] == [str(SERVED[own])]
        assert x["mlb_stats_api_score_label"] == "fallback mispaired"
        assert host[own]["external_ids"] == {"mlb_stats_api": before[own]["external_ids"]["mlb_stats_api"],
                                             "api_baseball": str(SERVED[own])}
        assert host[game]["external_ids"] == {**laptop[game]["external_ids"], "api_baseball": str(SERVED[game])}
        for i, may in ((game, {"external_ids"}), (twin, {"external_ids", "status"}),
                       (own, {"external_ids", "status_raw", "full_time_result"})):
            assert {c for c in host[i] if host[i][c] != before[i][c]} == may
    assert all(host[i] == laptop[i] for i in UNPLAYED)
    for t in tables:                                           # none deleted, none added, each where the laptop has it
        assert set(rows(world["host"], t)) == set(preds[t])
        assert rows(world["host"], t) == rows(world["laptop"], t)
    marks = {i: json.loads(r["factor_breakdown"]) for i, r in rows(world["host"], "predictions").items()}
    assert [m.get("dedupe_569", {}).get("from_match") for m in marks.values()] == [102, 112, None, None]


def test_after_the_apply_a_grading_run_scores_none_of_these_predictions(world, tmp_path):
    from src.db.database import session_scope
    from src.db.schema import PredictionOutcome, Sport
    from src.walters.training import evaluate_finished
    assert apply(world, tmp_path)[0] == 0
    with on(world["host"]):
        evaluate_finished(sport=Sport.MLB)
        with session_scope() as s:
            assert s.execute(select(func.count()).select_from(PredictionOutcome)).scalar() == 0


def test_a_second_apply_changes_nothing(world, tmp_path):
    rc, out = dry(world, tmp_path)
    fp = re.search(r"--fingerprint ([0-9a-f]{64})", out)[1]
    assert apply(world, tmp_path, 1)[0] == 0
    left = everything(world["host"])
    rc, out = run(world["host"], "--apply", "--backup", copy(world["host"], tmp_path / "b2.db"), "--match-ids", ALL,
                  "--fingerprint", fp)
    assert rc == 0 and out.splitlines()[-1] == "repair-mlb-fallback: nothing to repair"
    assert everything(world["host"]) == left
    rc, out = dry(world, tmp_path, 2)
    assert rc == 0 and out.splitlines()[-1] == "repair-mlb-fallback: nothing to repair" and "--fingerprint" not in out


def test_the_apply_runs_under_the_chains_db_lock_its_backup_check_included(world, tmp_path, monkeypatch):
    import cli
    from src.ingestion import mlb_fallback_repair as fr
    from src.ingestion.service import _db_lock
    _db_lock()                                                 # puts deploy/hosting on the path
    import sp_common
    seen, check, repair = [], cli._verify_backup, fr.repair
    monkeypatch.setattr(cli, "_verify_backup", lambda *a: (seen.append(sp_common.lock_held_by_caller()), check(*a))[1])
    monkeypatch.setattr(fr, "repair", lambda *a: (seen.append(sp_common.lock_held_by_caller()), repair(*a))[1])
    assert apply(world, tmp_path)[0] == 0
    assert seen == [True, True] and not sp_common.lock_held_by_caller()


def test_an_apply_whose_rows_are_not_repaired_never_says_there_is_nothing_to_repair(world, tmp_path):
    """Exit 0 and "nothing to repair" belong to rows this command has retired: not to another season's file, nor to
    rows that no longer hold their receipts (here a game of the series is LIVE, and both twins' kept rows are)."""
    import cli
    rc, out = dry(world, tmp_path)
    fp = re.search(r"--fingerprint ([0-9a-f]{64})", out)[1]
    args = ["--apply", "--backup", copy(world["host"], tmp_path / "b.db"), "--match-ids", ALL, "--fingerprint", fp]
    with on(world["host"]):
        r = CliRunner().invoke(cli.cli, ["repair-mlb-fallback", "--season", "2025", *args])
    assert r.exit_code == 2 and f"not planned for repair: {ALL.replace(',', ', ')}" in r.output
    for i in (101, 111, 205):
        patch(world["host"], i, status="LIVE")
    left = everything(world["host"])
    rc, out = run(world["host"], *args)
    assert rc == 2 and f"not planned for repair: {ALL.replace(',', ', ')}" in out and "nothing to repair" not in out
    assert everything(world["host"]) == left


def test_an_apply_on_a_file_another_writer_holds_is_refused_in_one_line(world, tmp_path, monkeypatch):
    from src.ingestion import mlb_fallback_repair as fr
    rc, out = dry(world, tmp_path)
    fp = re.search(r"--fingerprint ([0-9a-f]{64})", out)[1]
    connect = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: connect(*a, **{"timeout": 0.05, **k}))
    con = connect(world["host"], isolation_level=None)
    con.execute("BEGIN IMMEDIATE")
    said = []
    try:
        assert fr.repair(world["host"], "2026", set(TWINS + UNPLAYED), fp, "x", said.append) == 2
    finally:
        con.close()
    assert said == ["REFUSED (nothing written): the file cannot be taken for writing (database is locked); run it "
                    "again"]


@pytest.mark.parametrize("when, says", [("write", "ROLLED BACK (nothing written): interrupted"),
                                        ("commit", "INTERRUPTED at the commit: ")])
def test_an_interrupt_says_what_is_known(world, tmp_path, monkeypatch, when, says):
    from sqlalchemy.engine.base import RootTransaction

    from src.ingestion import mlb_fallback_repair as fr
    rc, out = dry(world, tmp_path)
    fp = re.search(r"--fingerprint ([0-9a-f]{64})", out)[1]
    left, said = everything(world["host"]), []
    where, commit = ((fr, "write"), None) if when == "write" else ((RootTransaction, "commit"), RootTransaction.commit)

    def stop(*a):
        if commit is not None:
            commit(*a)                                           # the commit stands, and the interrupt comes after it
        raise KeyboardInterrupt
    monkeypatch.setattr(*where, stop)
    with pytest.raises(KeyboardInterrupt):
        fr.repair(world["host"], "2026", set(TWINS + UNPLAYED), fp, "x", said.append)
    assert said[-1].startswith(says)
    assert (everything(world["host"]) == left) is (when == "write")


def test_a_database_error_is_printed_without_the_statement_s_values(world, tmp_path):
    con = sqlite3.connect(world["host"])
    con.execute("CREATE TRIGGER no BEFORE UPDATE ON matches WHEN OLD.id = 103 "
                "BEGIN SELECT RAISE(ABORT, 'not now'); END")
    con.commit()
    con.close()
    left = everything(world["host"])
    rc, out = apply(world, tmp_path)
    assert rc == 1 and out.splitlines()[-1] == "ROLLED BACK (nothing written): IntegrityError: not now"
    assert everything(world["host"]) == left


def _both_rows(**kw):
    return lambda p: [patch(p, i, **kw) for i in (101, 102)]


def _history(path):
    from src.db.database import session_scope
    from src.db.schema import PredictionHistory
    with on(path), session_scope() as s:
        s.add(PredictionHistory(match_id=102, model_version="mlb-v2", computed_at=NOW, home_win_prob=0.5,
                                away_win_prob=0.5))


def _other_prediction(path):
    from src.db.database import session_scope
    from src.db.schema import Prediction
    with on(path), session_scope() as s:
        s.get(Prediction, 1).id = 99


HOUR = timedelta(hours=1)
MOVED = {                                                        # since the dry run, each alone
    "the kept row's score": lambda p: patch(p, 111, home_score=3),
    "the score of the number's game": lambda p: [patch(p, i, home_score=7) for i in (102, 103)],
    "the twins' game number": _both_rows(put={"mlb_stats_api": "700031"}),
    "the own row's game number": lambda p: patch(p, 103, put={"mlb_stats_api": "700032"}),
    "the fallback number": lambda p: patch(p, 102, put={"api_baseball": "899"}),
    "the time the fallback gave": lambda p: [patch(p, 102, put={"api_baseball_utc": (U + 4 * HOUR).isoformat()}),
                                             patch(p, 103, utc_date=U + 4 * HOUR)],
    "the twin's start": lambda p: patch(p, 102, utc_date=U + HOUR),
    "the kept row's start": lambda p: patch(p, 101, utc_date=U + HOUR),
    "a reference more": _history,
    "another prediction": _other_prediction,
    "what the own row lacks": lambda p: patch(p, 103, status_raw="FT"),
    "a game of the series": lambda p: patch(p, 203, home_score=2),
    "an unplayed game's number": lambda p: patch(p, 206, put={"mlb_stats_api": "700033"}),
    "an unplayed game's start": lambda p: patch(p, 207, utc_date=Z("2026-10-31T00:08")),
    "an unplayed game numbered": lambda p: patch(p, 206, put={"api_baseball": "826"}),
}


@pytest.mark.parametrize("what", MOVED)
def test_an_apply_on_a_file_that_moved_since_the_dry_run_writes_nothing(world, tmp_path, what):
    rc, out = dry(world, tmp_path)
    fp = re.search(r"--fingerprint ([0-9a-f]{64})", out)[1]
    MOVED[what](world["host"])
    left = everything(world["host"])
    rc, out = run(world["host"], "--apply", "--backup", copy(world["host"], tmp_path / "b.db"), "--match-ids", ALL,
                  "--fingerprint", fp)
    assert rc == 2 and out.splitlines()[-1].startswith("REFUSED (nothing written): this plan's fingerprint is "), out
    assert everything(world["host"]) == left


@pytest.mark.parametrize("ids, want", [
    ("102,206,207", "fingerprint"),                                  # a row the dry run planned is not named
    (ALL + ",103", "named, and not planned for repair: 103"),
    ("101,103", "named, and not planned for repair: 101, 103"),
])
def test_an_apply_that_is_not_the_dry_run_s_plan_writes_nothing(world, tmp_path, ids, want):
    rc, out = dry(world, tmp_path)
    fp = re.search(r"--fingerprint ([0-9a-f]{64})", out)[1]
    left = everything(world["host"])
    rc, out = run(world["host"], "--apply", "--backup", copy(world["host"], tmp_path / "b.db"), "--match-ids", ids,
                  "--fingerprint", fp)
    assert rc == 2 and "REFUSED (nothing written): " in out and want in out.splitlines()[-1], out
    assert everything(world["host"]) == left


def test_a_write_the_plan_does_not_name_is_rolled_back(world, tmp_path, monkeypatch):
    from src.db.schema import Match, Prediction
    from src.ingestion import mlb_fallback_repair as fr
    write = fr.write

    def more(s, plan, at):
        write(s, plan, at)
        s.get(Match, 201).home_score = 6
        s.get(Match, 101).away_score = 5                                          # the kept row, in the plan
        s.delete(s.execute(select(Prediction).where(Prediction.match_id == 206)).scalar_one())
        s.flush()
    monkeypatch.setattr(fr, "write", more)
    left = everything(world["host"])
    rc, out = apply(world, tmp_path)
    assert rc == 1 and "ROLLED BACK (nothing written)" in out
    for i, col in ((101, "away_score"), (201, "home_score")):
        assert f"matches {i} changed in {col}, which the plan does not name" in out
    assert "predictions 3 is gone" in out and "predictions holds 3 rows, 4 before" in out
    assert everything(world["host"]) == left


def _off(i, *keys):
    """A write() that leaves `keys` off row `i` at its end."""
    from src.db.schema import Match

    def more(s):
        m = s.get(Match, i)
        m.external_ids = {k: v for k, v in m.external_ids.items() if k not in keys}
    return more


@pytest.mark.parametrize("make, left", [
    (None, "102, 112, 206, 207"),                                                 # nothing was written at all
    (lambda: _off(102, "mlb_stats_api_score_label"), "102"),
    (lambda: _off(206, "mlb_stats_api_orphaned_at"), "206"),
    (lambda: _off(113, "api_baseball"), "112"),                                   # the number did not reach its game
])
def test_a_write_that_did_not_repair_every_named_row_is_rolled_back(world, tmp_path, monkeypatch, make, left):
    from src.ingestion import mlb_fallback_repair as fr
    write = fr.write

    def less(s, plan, at):
        if make:
            write(s, plan, at)
            make()(s)
            s.flush()
    monkeypatch.setattr(fr, "write", less)
    was = everything(world["host"])
    rc, out = apply(world, tmp_path)
    assert rc == 1
    assert out.splitlines()[-1] == f"ROLLED BACK (nothing written): RuntimeError: not repaired after the writes: {left}"
    assert everything(world["host"]) == was


def test_a_file_whose_status_check_has_no_retired_status_is_refused(world, tmp_path, monkeypatch):
    from src.ingestion import match_dedupe as md
    monkeypatch.setattr(md, "_check_allows_orphan", lambda s: "this file takes no STALE_ORPHAN")
    was = everything(world["host"])
    rc, out = apply(world, tmp_path)
    assert rc == 2 and out.splitlines()[-1] == "REFUSED (nothing written): this file takes no STALE_ORPHAN"
    assert everything(world["host"]) == was


def test_the_game_s_row_without_a_fallback_number_never_receives_the_other_game_s(world, tmp_path):
    """mlb_twins.merge, left to itself, hands the twin's number to the row that stays. Here that is the other game's,
    and the next sync would write the other game's score on it: repair 2's first case."""
    patch(world["host"], 101, pop=["api_baseball"])
    rc, out = apply(world, tmp_path)
    assert rc == 0 and "match 101: kept as it is (a fallback number of its own: no)" in out
    assert "api_baseball" not in rows(world["host"])[101]["external_ids"]
    with on(world["host"]):
        fallback_run(Fallback(leave_out=[101]))
    assert state(world["host"], 101) == ("FINISHED", 3, 4)
    assert rows(world["host"])[103]["external_ids"]["api_baseball"] == "802"


# ------------------------------------------------------------------------------- refused, or left, never guessed --

def _graded(w):
    from src.db.database import session_scope
    from src.db.schema import Prediction, PredictionOutcome
    with on(w["host"]), session_scope() as s:
        p = s.execute(select(Prediction).where(Prediction.match_id == 102)).scalar_one()
        s.add(PredictionOutcome(prediction_id=p.id, log_loss=0.5))


NOTE = {"api_baseball_note": "apisports-unavailable"}


def _both(w):
    add(w["host"], 104, 101, {"mlb_stats_api": "700009", **NOTE})
    patch(w["host"], 101, put={"api_baseball_utc": U.isoformat()})


@pytest.mark.parametrize("make, why", [
    (lambda w: patch(w["host"], 102, pop=["api_baseball"]), "neither row holds a fallback number whose own game"),
    (lambda w: patch(w["host"], 103, status="LIVE"), "neither row holds a fallback number whose own game"),
    (lambda w: patch(w["host"], 103, put={"api_baseball": "899"}), "neither row holds a fallback number whose own"),
    (lambda w: swap(w["host"], 103), "neither row holds a fallback number whose own game"),
    (lambda w: swap(w["host"], 101), "the two rows are not of the same home and away clubs"),
    (_both, "both rows hold a fallback number whose own game"),
    (lambda w: add(w["host"], 104, 103, {"mlb_stats_api": "700002"}), "103 does not hold a game number of its own"),
    (lambda w: patch(w["host"], 102, season="2025"), "not two live rows of this season and competition"),
    (lambda w: patch(w["host"], 103, pop=["api_baseball_note"]), "neither row holds a fallback number whose own game"),
    (lambda w: patch(w["host"], 103, home_score=7), "neither row holds a fallback number whose own game"),
    (lambda w: patch(w["host"], 103, utc_date=U + timedelta(hours=4)), "neither row holds a fallback number whose own"),
    (lambda w: patch(w["host"], 103, pop=["mlb_stats_api"]), "103 does not hold a game number of its own"),
    (lambda w: patch(w["host"], 201, put={"api_baseball": "802"}), "the fallback number on 102 stands on 201 too"),
    (lambda w: add(w["host"], 104, 103, {"mlb_stats_api": "700009", **NOTE}), "two rows answer to the fallback number "
     "on 102: 103, 104"),
    (_graded, "1 prediction(s) on 102 are graded, against the other game's score"),
    (lambda w: patch(w["laptop"], 101, home_score=8), "the record's row of match 101's game number (101 there) is not"),
    (lambda w: add(w["laptop"], 104, 101, {"mlb_stats_api": "700001"}), "the record holds 2 live rows of match 101's"),
    (lambda w: patch(w["laptop"], 103, status="POSTPONED"), "the record's row of match 103's game number (103 there)"),
    (lambda w: patch(w["laptop"], 101, status="STALE_ORPHAN"), "the record holds 0 live rows of match 101's game"),
])
def test_a_twin_the_shape_or_the_record_does_not_settle_is_refused_and_named(world, tmp_path, make, why):
    make(world)
    rc, out = dry(world, tmp_path)
    assert rc == 2
    line = next(ln for ln in out.splitlines() if ln.startswith("  [REFUSED]"))
    assert line.startswith("  [REFUSED] matches 101, 102: ") and why in line, line
    assert out.splitlines()[-1].endswith("twins 1 · unplayed games 2 · refused 1 · left as they are 0")
    assert "--match-ids 112,206,207 " in out                                          # the others stand on their own
    before = rows(world["host"])
    rc, out = apply(world, tmp_path, 1)
    shape = "record" not in why                     # the apply reads no record: there the twin is only "not named"
    assert rc == (2 if shape else 0) and ("  [REFUSED] matches 101, 102: " in out) is shape
    assert "  [stays] match 102: a mispaired twin, not named" in out or shape
    assert {i for i, x in rows(world["host"]).items() if x != before[i]} == {111, 112, 113, 206, 207}


@pytest.mark.parametrize("make, why", [
    (lambda w: patch(w["laptop"], 206, pop=["mlb_stats_api_orphaned_at"]), "no receipt 1 · receipt 1 NO RECEIPT (the "
     "record's row (206 there) is STALE_ORPHAN, without the mark of a game the provider dropped)"),
    (lambda w: patch(w["laptop"], 206, status="SCHEDULED"), "(206 there) is SCHEDULED)"),
    (lambda w: patch(w["laptop"], 206, pop=["mlb_stats_api"]), "the record holds 0 rows of its game number, not one"),
    (lambda w: add(w["laptop"], 208, 206, {"mlb_stats_api": "700206"}), "the record holds 2 rows of its game number"),
    (lambda w: patch(w["host"], 205, home_score=5, away_score=1), "not decided"),
    (lambda w: patch(w["host"], 205, home_score=2, away_score=2), "no receipt 2"),
])
def test_an_unplayed_game_without_both_receipts_stays_as_it_is(world, tmp_path, make, why):
    make(world)
    rc, out = dry(world, tmp_path)
    line = next(ln for ln in out.splitlines() if ln.startswith("  [stays] match 206: "))
    assert rc == 0 and why in line and "2-2" not in out, line
    before = rows(world["host"])[206]
    rc, out = apply(world, tmp_path, 1)
    assert rc == 0 and rows(world["host"])[206] == before                          # the other rows are repaired


def test_a_game_number_on_three_live_rows_is_refused_and_one_row_never_answers_to_two_twins(world, tmp_path):
    utc = rows(world["host"])[102]["external_ids"]["api_baseball_utc"]          # 121 twins 120, and holds a second
    add(world["host"], 120, 101, {"mlb_stats_api": "700021"})                   # number of 103's game
    add(world["host"], 121, 102, {"mlb_stats_api": "700021", "api_baseball": "803", "api_baseball_utc": utc})
    add(world["laptop"], 120, 101, {"mlb_stats_api": "700021"})
    patch(world["host"], 201, put={"mlb_stats_api": "700011"}, status="SCHEDULED")
    rc, out = dry(world, tmp_path)
    L = out.splitlines()
    assert rc == 2
    assert "  [REFUSED] matches 101, 102: 103 answers to another twin's number too · nothing is written on them" in L
    assert "  [REFUSED] matches 120, 121: 103 answers to another twin's number too · nothing is written on them" in L
    assert any(ln.startswith("  [REFUSED] matches 111, 112, 201: not two live rows of this season") for ln in L)
    assert "twins 0 · " in L[-1]


def test_an_unplayed_game_the_fallback_numbered_is_retired_keeps_the_number_and_says_what_a_later_read_can_do(
        world, tmp_path):
    """The order retires it by the laptop's rule, which does not ask for the fallback's number. The number stays: taken
    off, a later read of a list that still names the game would add a row."""
    class Lists(Fallback):
        def _get(self, path, params=None):
            r = super()._get(path, params)
            return {"response": r["response"] + [{
                "id": 826, "date": "2026-10-29T00:08:00+00:00", "status": {"short": "NS", "long": "Not Started"},
                "teams": {"home": {"id": 1, "name": "Hawks"}, "away": {"id": 3, "name": "Jays"}}, "scores": {}}]}
    with on(world["host"]):
        fallback_run(Lists())
    assert rows(world["host"])[206]["external_ids"]["api_baseball"] == "826"
    rc, out = apply(world, tmp_path)
    assert rc == 0 and "(decided in game 5, before game 6) · a fallback number: yes, and it stays: " in out
    left = everything(world["host"])
    with on(world["host"]):
        fallback_run()                                           # the list no longer names it: nothing moves
    assert everything(world["host"]) == left
    with on(world["host"]):
        assert fallback_run(Lists())["created"] == 0             # the list still names it: as the plan said
    assert state(world["host"], 206)[0] == "SCHEDULED"


def test_a_season_with_nothing_to_repair(world, tmp_path):
    a, b = copy(world["laptop"], tmp_path / "a.db"), copy(world["base"], tmp_path / "b.db")
    rc, out = run(world["base"], "--db", a, "--record", b)               # the laptop's own file: its two commands ran
    assert rc == 0 and out.splitlines()[-1] == "repair-mlb-fallback: nothing to repair"


def test_the_refusals_of_the_command(world, tmp_path):
    a, b = copy(world["host"], tmp_path / "a.db"), copy(world["laptop"], tmp_path / "b.db")
    fp, left = "0" * 64, everything(world["host"])
    (tmp_path / "text.db").write_text("not a database")
    for args, why in [
            ((), "the dry run reads two copies"),
            (("--db", a), "the dry run reads two copies"),
            (("--db", a, "--record", b, "--fingerprint", fp), "read only with --apply"),
            (("--apply", "--db", a), "--db and --record are the dry run's"),
            (("--apply", "--match-ids", "102"), "--apply needs --match-ids and --fingerprint"),
            (("--apply", "--match-ids", "102", "--fingerprint", "abc"), "not the 64 lower-case hex"),
            (("--apply", "--match-ids", "102", "--fingerprint", fp), "--apply needs --backup PATH"),
            (("--db", a, "--record", copy(a, tmp_path / "c.db")), "are the same file or two copies of it"),
            (("--db", a, "--record", str(tmp_path / "none.db")), "REFUSED: --record"),
            (("--db", str(tmp_path / "text.db"), "--record", b), "REFUSED: --db")]:
        rc, out = run(world["host"], *args)
        assert rc == 2 and why in out, (args, out)
    assert not (tmp_path / "none.db").exists()
    (tmp_path / "a.db-wal").write_bytes(b"x")
    rc, out = run(world["host"], "--db", a, "--record", b)
    assert rc == 2 and "has a -wal sidecar" in out
    import cli
    r = CliRunner().invoke(cli.cli, ["repair-mlb-fallback", "--season", "2026/27", "--db", a, "--record", b])
    assert r.exit_code == 2 and "--season takes the stored MLB season" in r.output
    gone = tmp_path / "no_such.db"
    rc, out = run(gone, "--apply", "--backup", a, "--match-ids", "102", "--fingerprint", fp)
    assert rc == 2 and "no database" in out and not gone.exists()
    assert everything(world["host"]) == left
