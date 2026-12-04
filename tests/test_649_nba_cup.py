"""THE NBA CUP under our competition NBA (ARCHITECT 2026-12-04, addendum 649 item 2; DEV 4, #1242): the api_basketball
adapter reads provider league 422 ('NBA Cup', its knockout games) after league 12, inside one fence that never costs
league 12's read; a twin of a league-12 game of the same ask is refused and named; a kept Cup row carries the served
week label under external_ids["api_basketball_week"]; the stored certification counts rows by league.

Every payload here is SYNTHETIC (tests/test_basketball_wiring.py's shapes); no real row is copied. The provider is never
called: the adapter's _get is replaced. Throwaway DB only (tests/conftest.py); the stored receipt reads a copy built
under tmp_path, never data/. Item numbers below are the plan's (i) list."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from click.testing import CliRunner

from src.adapters import api_basketball as ab
from src.adapters.api_basketball import EXTRA_LEAGUES, LEAGUES, WEEK_KEY, APIBasketballAdapter, Refused
from src.db.schema import Sport
from tests.test_basketball_wiring import T0, FakeProvider, adapter_with, game, league, team

DAY = 86400
CUP_SEASONS = (2024, 2026, 2025)                       # whole years, out of order, as 649 item 1(a) says 422 serves
CUP_WEEK = "Synthetic Cup Quarter-finals"              # a synthetic label: not a whole number, so matchday stays None
D0 = datetime.fromtimestamp(T0, tz=timezone.utc).date().isoformat()
D1 = datetime.fromtimestamp(T0 + DAY, tz=timezone.utc).date().isoformat()
NOT_READ_TAIL = "· Cup listings not read 1; the league-12 read goes on and is written as today"


def cup_league(name="NBA Cup", seasons=CUP_SEASONS):
    return league(422, name, seasons)


def cup_game(gid, home, away, ts=T0, week=CUP_WEEK, **kw):
    g = game(gid, home=home, away=away, ts=ts, week=week, season=2026, **kw)
    g["league"] = {"id": 422, "name": "NBA Cup", "type": "Cup", "season": 2026, "logo": "synthetic"}
    return g


class CupFake(FakeProvider):
    """tests/test_ncaamb_certification_receipt.py's LeagueFake: /teams and /games keyed by (league, served season),
    with FakeProvider's date filter; `fail_cup` fails league 422's /games, `fail_nba` league 12's."""

    def __init__(self, games=None, teams=None, leagues=None, fail_cup=False, fail_nba=False):
        super().__init__(leagues=leagues if leagues is not None else [league(), cup_league()])
        self.by_league_games, self.by_league_teams = games or {}, teams or {}
        self.fail_cup, self.fail_nba = fail_cup, fail_nba

    def __call__(self, path, params=None):
        p = dict(params or {})
        if path in ("teams", "games"):
            self.calls.append((path, p))
            if self.adapter is not None:
                self.adapter._requests_remaining = self.remaining - len(self.calls)
                self.adapter.calls += 1
            if path == "games" and p.get("league") == 422 and self.fail_cup:
                raise RuntimeError("synthetic: league 422's listing failed")
            if path == "games" and p.get("league") == 12 and self.fail_nba:
                raise RuntimeError("synthetic: league 12's listing failed")
            src = self.by_league_teams if path == "teams" else self.by_league_games
            items = src.get((p.get("league"), p.get("season")), [])
            if "date" in p:
                items = [g for g in items if g.get("timestamp") is not None and datetime.fromtimestamp(
                    g["timestamp"], tz=timezone.utc).date().isoformat() == p["date"]]
            return {"errors": [], "response": items}
        return super().__call__(path, params)


def nba_games():
    return [game(31, home=101, away=102, ts=T0), game(32, home=103, away=104, ts=T0 + DAY)]


def fake(cup=None, nba=None, **kw):
    return CupFake(games={(12, "2026-2027"): nba if nba is not None else nba_games(),
                          (422, 2026): cup if cup is not None else []},
                   teams={(12, "2026-2027"): [team(i) for i in (101, 102, 103, 104)]}, **kw)


def cup_line(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith("api_basketball NBA Cup (league 422")]


# ---- 1. the map ----------------------------------------------------------------------------------------------------

def test_1_extra_leagues_holds_422_by_its_exact_name_and_leagues_is_unchanged():
    assert EXTRA_LEAGUES == {"NBA": ((422, "NBA Cup"),)}
    assert LEAGUES == {"NBA": (12, "NBA"), "NCAAMB": (116, "NCAA")}          # the pin (test_basketball_wiring.py:493)
    assert WEEK_KEY == "api_basketball_week"
    from src.ingestion import service
    assert service.WEEK_KEY == WEEK_KEY                                     # the two constants name one key
    comps = APIBasketballAdapter().list_competitions(Sport.BASKETBALL)      # no competition row for the Cup
    assert [(c.code, c.source_id) for c in comps] == [("NBA", "12"), ("NCAAMB", "116")]


# ---- 2. a Cup-only game is returned once under NBA ------------------------------------------------------------------

def test_2_a_cup_only_game_is_returned_once_under_nba_with_its_label_and_no_matchday(capsys):
    f = fake(cup=[cup_game(5001, 103, 101, ts=T0 + 2 * DAY)])
    a = adapter_with(f)
    ms = a.list_matches("NBA", "2026")
    assert [m.source_id for m in ms] == ["31", "32", "5001"]
    (m,) = [m for m in ms if m.source_id == "5001"]
    assert (m.competition_code, m.season, m.source, m.sport) == ("NBA", "2026", "api_basketball", Sport.BASKETBALL)
    assert m.extra_ids == {WEEK_KEY: CUP_WEEK} and m.matchday is None
    assert all(x.extra_ids is None for x in ms if x.source_id != "5001")    # league 12's rows carry no key
    assert f.calls == [("leagues", {}), ("games", {"league": 12, "season": "2026-2027"}),
                       ("games", {"league": 422, "season": 2026})]
    assert type(f.calls[-1][1]["season"]) is int                            # sent as served, never re-typed
    out = capsys.readouterr().out
    assert cup_line(out) == ["api_basketball NBA Cup (league 422, season 2026): 1 listed · 1 added under NBA · twins "
                             "of league 12 refused 0 · ids shared with league 12 refused 0 · not read 0"]
    assert a.last_extra[422]["added"] == ["5001"] and a.last_extra[422]["season"] == 2026


# ---- 3, 9, 12: end to end through the CLI (throwaway DB) ------------------------------------------------------------

def _clear():
    from src.db.database import session_scope
    from src.db.schema import Competition, CompetitionTeam, Match, Team
    with session_scope() as s:
        comp_ids = [c.id for c in s.query(Competition).filter(Competition.code.in_(("NBA", "NCAAMB")))]
        s.query(Match).filter(Match.competition_id.in_(comp_ids)).delete(synchronize_session=False)
        s.query(CompetitionTeam).filter(CompetitionTeam.competition_id.in_(comp_ids)).delete(synchronize_session=False)
        s.query(Team).filter(Team.sport == Sport.BASKETBALL).delete(synchronize_session=False)
        s.query(Competition).filter(Competition.code.in_(("NBA", "NCAAMB"))).delete(synchronize_session=False)


@pytest.fixture
def bb_db(monkeypatch):
    """conftest's throwaway DB, every NBA / NCAAMB row and every basketball team removed before and after (the
    nba_rows fixture of test_basketball_wiring.py, NCAAMB added); the CLI patches of its end-to-end test."""
    import cli
    from src.db.database import init_db
    init_db()
    _clear()
    monkeypatch.setattr(cli, "_mlb_fallback", lambda c: False)
    monkeypatch.setattr(cli, "utc_now_naive", lambda: datetime(2026, 11, 6, 12, 0))
    yield
    _clear()


def _use(monkeypatch, f):
    monkeypatch.setattr(APIBasketballAdapter, "_get", lambda self, path, params=None: f(path, params))


def _sync(*args):
    import cli
    res = CliRunner().invoke(cli.cli, list(args))
    assert res.exit_code == 0, (args, res.output, res.exception)
    return res.output


def _rows(code="NBA"):
    from sqlalchemy import text
    from src.db.database import session_scope
    with session_scope() as s:
        return {r[0]: r[1:] for r in s.execute(text(
            "SELECT json_extract(m.external_ids, '$.api_basketball'), "
            "json_type(m.external_ids, '$.api_basketball_week'), "
            "json_extract(m.external_ids, '$.api_basketball_week'), m.season, m.matchday, m.sport "
            "FROM matches m JOIN competitions c ON c.id = m.competition_id WHERE c.code = :c"), {"c": code})}


def _setup(monkeypatch, f, code="NBA"):
    _use(monkeypatch, f)
    _sync("sync-competitions", "--sport", "basketball")
    _sync("sync-teams", "--competition", code, "--season", "2026")


def test_3_end_to_end_a_cup_game_is_one_row_under_nba_carrying_the_key_and_no_competition_is_added(monkeypatch, bb_db):
    from sqlalchemy import text
    from src.db.database import session_scope
    f = fake(cup=[cup_game(5001, 103, 101, ts=T0 + 2 * DAY)])
    _setup(monkeypatch, f)
    for _ in range(2):                                                       # run twice: still one row
        out = _sync("sync-matches", "--competition", "NBA", "--season", "2026")
        assert "1 added under NBA" in out
        assert _rows()["5001"][:2] == ("text", CUP_WEEK)                     # on create, then on update
    assert _rows() == {"31": (None, None, "2026", None, "BASKETBALL"),       # json_type NULL: the key is absent
                       "32": (None, None, "2026", None, "BASKETBALL"),
                       "5001": ("text", CUP_WEEK, "2026", None, "BASKETBALL")}
    with session_scope() as s:
        comps = s.execute(text("SELECT code, external_ids FROM competitions WHERE sport = 'BASKETBALL'")).all()
        n5001 = s.execute(text("SELECT COUNT(*) FROM matches WHERE json_extract(external_ids, '$.api_basketball') "
                               "= '5001'")).scalar()
    assert sorted(c[0] for c in comps) == ["NBA", "NCAAMB"] and not [c for c in comps if "422" in str(c[1])]
    assert n5001 == 1
    assert ("teams", {"league": 422, "season": 2026}) not in f.calls        # 649 1(c): no /teams read for 422
    assert [c for c in f.calls if c[0] == "teams"] == [("teams", {"league": 12, "season": "2026-2027"})]


def test_3_a_failed_cup_listing_leaves_the_sync_exit_0_and_league_12_written_as_today(monkeypatch, bb_db):
    _setup(monkeypatch, fake(cup=[cup_game(5001, 103, 101)], fail_cup=True))
    out = _sync("sync-matches", "--competition", "NBA", "--season", "2026")
    assert "NOT READ: listing failed (RuntimeError: synthetic: league 422's listing failed)" in out
    assert set(_rows()) == {"31", "32"}


def test_9_a_cup_game_whose_team_is_not_stored_is_skipped_by_the_standing_line(monkeypatch, bb_db):
    _setup(monkeypatch, fake(cup=[cup_game(5001, 103, 101, ts=T0 + 2 * DAY),
                                  cup_game(5002, 888, 101, ts=T0 + 3 * DAY)]))
    out = _sync("sync-matches", "--competition", "NBA", "--season", "2026")
    assert "skipped 1 listing(s) of clubs not in the DB: 5002" in out
    assert set(_rows()) == {"31", "32", "5001"}
    from sqlalchemy import text
    from src.db.database import session_scope
    with session_scope() as s:                                               # no team is created by a game sync
        assert s.execute(text("SELECT COUNT(*) FROM teams WHERE sport = 'BASKETBALL'")).scalar() == 4


def test_12_on_update_a_null_label_never_blanks_a_stored_label_and_a_served_label_is_written(monkeypatch, bb_db):
    first = [cup_game(5001, 103, 101, ts=T0 + 2 * DAY), cup_game(5002, 104, 102, ts=T0 + 3 * DAY, week=None)]
    _setup(monkeypatch, fake(cup=first))
    _sync("sync-matches", "--competition", "NBA", "--season", "2026")
    got = _rows()
    assert got["5001"][:2] == ("text", CUP_WEEK)
    assert got["5002"][:2] == ("null", None)                                 # created with null: the key is present
    second = [cup_game(5001, 103, 101, ts=T0 + 2 * DAY, week=None),
              cup_game(5002, 104, 102, ts=T0 + 3 * DAY, week="Synthetic Cup Semi-finals")]
    _use(monkeypatch, fake(cup=second))
    _sync("sync-matches", "--competition", "NBA", "--season", "2026")
    got = _rows()
    assert got["5001"][:2] == ("text", CUP_WEEK)                             # the never-blank rule
    assert got["5002"][:2] == ("text", "Synthetic Cup Semi-finals")          # a served label is written
    assert got["31"][:2] == (None, None)


# ---- 4. a twin is refused, counted and named ------------------------------------------------------------------------

@pytest.mark.parametrize("home,away", [(102, 101), (101, 102)])             # either way round
def test_4_a_twin_is_refused_and_named_and_the_next_days_game_is_kept(capsys, home, away):
    f = fake(nba=[game(31, home=101, away=102, ts=T0)],
             cup=[cup_game(5001, home, away, ts=T0 + 3600), cup_game(5002, 101, 102, ts=T0 + DAY)])
    a = adapter_with(f)
    ms = a.list_matches("NBA", "2026")
    assert [m.source_id for m in ms] == ["31", "5002"]
    assert cup_line(capsys.readouterr().out) == [
        "api_basketball NBA Cup (league 422, season 2026): 2 listed · 1 added under NBA · twins of league 12 refused "
        "1: 5001 (twin of 31) · ids shared with league 12 refused 0 · not read 0"]
    assert a.last_extra[422]["twins"] == [("5001", ["31"])]


def test_4_a_twin_of_an_ft_game_and_its_canc_twin_names_both_league_12_ids(capsys):
    # league 12 serves an FT game and its CANC twin on one UTC day (272 item 3), the CANC one second: the Cup's line
    # names both ids in served order, never the last one alone
    nba = [game(31, short="FT", long="Game Finished", home=101, away=102, ts=T0, hs=100, as_=90),
           game(33, short="CANC", long="Game Cancelled", home=102, away=101, ts=T0 + 1800)]
    a = adapter_with(fake(nba=nba, cup=[cup_game(5001, 101, 102, ts=T0 + 3600)]))
    assert [m.source_id for m in a.list_matches("NBA", "2026")] == ["31", "33"]
    (ln,) = cup_line(capsys.readouterr().out)
    assert "twins of league 12 refused 1: 5001 (twin of 31 and 33) ·" in ln
    assert a.last_extra[422]["twins"] == [("5001", ["31", "33"])]


@pytest.mark.parametrize("cup_ts,twin", [
    (T0 - 3600, False),       # 23:30Z 11-04 against 00:30Z 11-05: one ET day (11-04), two UTC days: kept
    (T0 + 23 * 3600, True),   # 23:30Z 11-05 against 00:30Z 11-05: two ET days, one UTC day: a twin
])
def test_4_the_twin_day_is_the_utc_day_never_a_local_one(capsys, cup_ts, twin):
    # 649 item 2(d) names the UTC day; NBA tip-offs cluster on the UTC midnight, so the boundary is pinned both ways
    a = adapter_with(fake(nba=[game(31, home=101, away=102, ts=T0)], cup=[cup_game(5001, 102, 101, ts=cup_ts)]))
    assert [m.source_id for m in a.list_matches("NBA", "2026")] == (["31"] if twin else ["31", "5001"])
    (ln,) = cup_line(capsys.readouterr().out)
    assert ("twins of league 12 refused 1: 5001 (twin of 31) ·" if twin else "twins of league 12 refused 0 ·") in ln


def test_4_with_no_twin_the_line_reads_0(capsys):
    a = adapter_with(fake(cup=[cup_game(5001, 101, 103, ts=T0)]))          # same day, a different pair: no twin
    assert [m.source_id for m in a.list_matches("NBA", "2026")] == ["31", "32", "5001"]
    (ln,) = cup_line(capsys.readouterr().out)
    assert "twins of league 12 refused 0 ·" in ln and a.last_extra[422]["twins"] == []


# ---- 5. seasons served out of order ---------------------------------------------------------------------------------

@pytest.mark.parametrize("seasons", [(2024, 2026, 2025), (2026, 2025, 2024), (2025, 2024, 2026)])
def test_5_seasons_served_out_of_order_pick_2026_as_served(seasons):
    f = fake(cup=[cup_game(5001, 103, 101)], leagues=[league(), cup_league(seasons=seasons)])
    a = adapter_with(f)
    assert "5001" in [m.source_id for m in a.list_matches("NBA", "2026")]
    assert f.calls[-1] == ("games", {"league": 422, "season": 2026}) and type(f.calls[-1][1]["season"]) is int


# ---- 6. the Cup read never costs the NBA's --------------------------------------------------------------------------

def _boom_on_422(real):
    def kickoff(item):
        if (item.get("league") or {}).get("id") == 422:
            raise ValueError("synthetic: a Cup item that cannot be normalised")
        return real(item)
    return kickoff


@pytest.mark.parametrize("case,which,detail", [
    ("absent", "absent", "/leagues serves 0 leagues with id 422"),
    ("renamed", "renamed", "'NBA Cup Synthetic'"),
    ("renamed, case only", "renamed", "'NBA CUP'"),                       # the exact served name: case counts
    ("several leagues", "several leagues", "/leagues serves 2 leagues with id 422"),
    ("no season", "no season for 2026", "REFUSED: no served season starts with '2026'"),
    ("several seasons", "several seasons for 2026", "REFUSED: 2 served seasons start with '2026'"),
    ("listing failed", "listing failed", "RuntimeError: synthetic: league 422's listing failed"),
    ("normalisation raises", "read failed", "ValueError: synthetic: a Cup item that cannot be normalised"),
])
def test_6_any_cup_failure_leaves_league_12s_list_exactly_as_without_the_cup(monkeypatch, capsys, case, which, detail):
    leagues = {"absent": [league()],
               "renamed": [league(), cup_league(name="NBA Cup Synthetic")],
               "renamed, case only": [league(), cup_league(name="NBA CUP")],
               "several leagues": [league(), cup_league(), cup_league()],
               "no season": [league(), cup_league(seasons=(2024, 2025))],
               "several seasons": [league(), cup_league(seasons=(2026, "2026-2027"))]}.get(case)
    if case == "normalisation raises":
        monkeypatch.setattr(ab, "kickoff_utc", _boom_on_422(ab.kickoff_utc))
    cup = [cup_game(5001, 103, 101, ts=T0 + 2 * DAY)]
    f = fake(cup=cup, leagues=leagues, fail_cup=case == "listing failed")
    a = adapter_with(f)
    got = a.list_matches("NBA", "2026")                                      # no exception
    out = capsys.readouterr().out
    monkeypatch.setattr(ab, "EXTRA_LEAGUES", {})                             # the same listings, the Cup not read
    without = adapter_with(fake(cup=cup, leagues=leagues)).list_matches("NBA", "2026")
    capsys.readouterr()
    assert got == without and [m.source_id for m in got] == ["31", "32"]
    nr = [ln for ln in out.splitlines() if "NOT READ" in ln]
    assert len(nr) == 1, out
    assert nr[0].startswith(f"api_basketball NBA Cup (league 422): NOT READ: {which} (")
    assert detail in nr[0] and nr[0].endswith(NOT_READ_TAIL)
    assert not [ln for ln in out.splitlines() if "listed ·" in ln]
    assert a.last_extra[422]["not_read"] == which
    reads_422 = [c for c in f.calls if c[1].get("league") == 422]
    assert len(reads_422) == (1 if case in ("listing failed", "normalisation raises") else 0)


# ---- 7. a refused league 12 is a refusal, as now ---------------------------------------------------------------------

@pytest.mark.parametrize("leagues,msg", [
    ([league(seasons=("2025-2026",)), cup_league()], "no served season starts with '2026'"),
    ([league(name="NBA Synthetic"), cup_league()], "names league 12 'NBA Synthetic', not 'NBA'"),
])
def test_7_a_refused_league_12_raises_before_any_games_call(leagues, msg):
    f = fake(cup=[cup_game(5001, 103, 101)], leagues=leagues)
    with pytest.raises(Refused, match=msg):
        adapter_with(f).list_matches("NBA", "2026")
    assert [c[0] for c in f.calls] == ["leagues"]


def test_7_a_failed_league_12_listing_propagates_and_the_cup_is_not_read():
    f = fake(cup=[cup_game(5001, 103, 101)], fail_nba=True)
    with pytest.raises(RuntimeError, match="league 12's listing failed"):
        adapter_with(f).list_matches("NBA", "2026")
    assert not [c for c in f.calls if c[1].get("league") == 422]


def test_7_through_the_cli_a_refused_league_12_stores_nothing(monkeypatch, bb_db):
    import cli
    from src.db.database import session_scope
    from src.db.schema import Match
    f = fake(cup=[cup_game(5001, 103, 101)], leagues=[league(seasons=("2025-2026",)), cup_league()])
    _use(monkeypatch, f)
    _sync("sync-competitions", "--sport", "basketball")
    res = CliRunner().invoke(cli.cli, ["sync-matches", "--competition", "NBA", "--season", "2026"])
    assert res.exit_code != 0 and isinstance(res.exception, Refused)
    with session_scope() as s:
        assert s.query(Match).filter(Match.sport == Sport.BASKETBALL).count() == 0
    assert [c[0] for c in f.calls] == ["leagues"]                            # no /games call, the Cup's included


# ---- 8. a one-day ask reaches both; a range reads both whole listings ------------------------------------------------

def test_8_a_one_day_ask_sends_the_date_to_both_and_a_range_reads_both_whole(capsys):
    cup = [cup_game(5001, 103, 101, ts=T0 + 3600), cup_game(5002, 104, 102, ts=T0 + DAY + 3600)]
    f = fake(cup=cup)
    a = adapter_with(f)
    assert [m.source_id for m in a.list_matches("NBA", "2026", D0, D0)] == ["31", "5001"]
    assert f.calls[1:] == [("games", {"league": 12, "season": "2026-2027", "date": D0}),
                           ("games", {"league": 422, "season": 2026, "date": D0})]
    assert "RANGE" not in capsys.readouterr().out
    del f.calls[:]
    assert [m.source_id for m in a.list_matches("NBA", "2026", D0, D1)] == ["31", "32", "5001", "5002"]
    assert f.calls == [("games", {"league": 12, "season": "2026-2027"}), ("games", {"league": 422, "season": 2026})]
    out = capsys.readouterr().out
    assert out.count("RANGE ") == 1 and f"RANGE {D0}..{D1} is not supported by this provider" in out


# ---- 10. NCAAMB is untouched ----------------------------------------------------------------------------------------

def _ncaa_fake():
    g = game(7001, home=2001, away=2002, ts=T0, week="Synthetic Week 3")
    g["league"] = {"id": 116, "name": "NCAA", "type": "League", "season": "2026-2027", "logo": "synthetic"}
    return CupFake(leagues=[league(), cup_league(), league(116, "NCAA", ("2026-2027",))],
                   games={(116, "2026-2027"): [g], (422, 2026): [cup_game(5001, 103, 101)]},
                   teams={(116, "2026-2027"): [team(2001), team(2002)]})


def test_10_ncaamb_runs_no_new_line_and_carries_no_key(capsys):
    f = _ncaa_fake()
    a = adapter_with(f)
    (m,) = a.list_matches("NCAAMB", "2026")
    assert f.calls == [("leagues", {}), ("games", {"league": 116, "season": "2026-2027"})]
    assert m.extra_ids is None and a.last_extra == {}
    assert "NBA Cup" not in capsys.readouterr().out


def test_10_through_the_cli_the_ncaamb_row_has_no_week_key(monkeypatch, bb_db):
    f = _ncaa_fake()
    _setup(monkeypatch, f, code="NCAAMB")
    out = _sync("sync-matches", "--competition", "NCAAMB", "--season", "2026")
    assert "NBA Cup" not in out
    assert _rows("NCAAMB") == {"7001": (None, None, "2026", None, "BASKETBALL")}
    assert not [c for c in f.calls if c[1].get("league") == 422]


# ---- 11. a Cup id shared with league 12 is refused: league 12's row of that id is written as today ----------------

def test_11_a_cup_id_shared_with_league_12_is_refused_counted_and_named(capsys):
    no_kickoff = cup_game(5004, 101, 104, ts=None, date="")
    f = fake(cup=[cup_game(31, 103, 104, ts=T0 + 2 * DAY), cup_game(5003, 102, 104, ts=T0 + 3 * DAY), no_kickoff])
    a = adapter_with(f)
    assert [m.source_id for m in a.list_matches("NBA", "2026")] == ["31", "32", "5003"]   # one listing, one id once
    assert cup_line(capsys.readouterr().out) == [
        "api_basketball NBA Cup (league 422, season 2026): 3 listed · 1 added under NBA · twins of league 12 "
        "refused 0 · ids shared with league 12 refused 1: 31 · not read 1: 5004"]
    assert a.last_extra[422]["shared"] == ["31"] and a.last_extra[422]["added"] == ["5003"]


@pytest.mark.parametrize("cup31", [
    {"home": 103, "away": 104, "ts": T0 + 2 * DAY},                         # a different pair: no mismatch stamp
    {"home": 101, "away": 102, "ts": T0 + 2 * DAY},                         # the same pair, another day: no rewrite
])
def test_11_end_to_end_a_shared_id_leaves_league_12s_row_of_that_id_as_today(monkeypatch, bb_db, cup31):
    from sqlalchemy import text
    from src.db.database import session_scope

    def row31():
        with session_scope() as s:
            return s.execute(text("SELECT m.utc_date, m.status, m.home_team_id, m.away_team_id, m.external_ids "
                                  "FROM matches m WHERE json_extract(m.external_ids, '$.api_basketball') = '31'")).all()

    _setup(monkeypatch, fake())                                              # league 12 alone first: the row as today
    _sync("sync-matches", "--competition", "NBA", "--season", "2026")
    today = row31()
    _use(monkeypatch, fake(cup=[cup_game(31, **cup31)]))
    out = _sync("sync-matches", "--competition", "NBA", "--season", "2026")
    assert "ids shared with league 12 refused 1: 31" in out
    assert row31() == today and len(today) == 1
    assert json.loads(today[0][4]) == {"api_basketball": "31"}                # no week key, no mismatch stamp
    assert set(_rows()) == {"31", "32"}


def test_last_extra_is_cleared_first_so_a_refused_call_leaves_no_earlier_cup_result():
    f = fake(cup=[cup_game(5001, 103, 101, ts=T0 + 2 * DAY)])
    a = adapter_with(f)
    a.list_matches("NBA", "2026")
    assert a.last_extra[422]["added"] == ["5001"]
    with pytest.raises(Refused):
        a.list_matches("NBA", None)                                          # refused before any read
    assert a.last_extra == {}
    f.fail_nba = True
    a.last_extra = {422: {"stale": 1}}
    with pytest.raises(RuntimeError):
        a.list_matches("NBA", "2026")                                        # league 12's listing raises
    assert a.last_extra == {}


# ---- 13. the stored receipt counts rows by league --------------------------------------------------------------------

def _copy_with_cup(tmp_path, label):
    """test_nba_certification_receipt.py's `_copy` (7 league-12 rows of NBA 2026), plus one Cup row carrying the key."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from src.db.schema import Competition, Match, MatchStatus, Team
    from tests.test_nba_certification_receipt import _copy
    path = _copy(tmp_path)
    eng = create_engine(f"sqlite:///{path}")
    with Session(eng) as s:
        comp = s.query(Competition).filter(Competition.code == "NBA").one()
        ts = s.query(Team).order_by(Team.id).all()
        s.add(Match(sport=Sport.BASKETBALL, competition_id=comp.id, season="2026", utc_date=datetime(2026, 12, 20),
                    status=MatchStatus.SCHEDULED, status_raw="NS", home_team_id=ts[1].id, away_team_id=ts[2].id,
                    external_ids={"api_basketball": "5001", WEEK_KEY: label}))
        s.commit()
    eng.dispose()
    return path


def _receipt(capsys, path):
    from scripts import nba_certification_receipt as R
    code = R.main(["--db", str(path), "--season", "2026"])
    out = capsys.readouterr().out
    return code, out, json.loads(out.strip().splitlines()[-1].split(" ", 1)[1])


@pytest.mark.parametrize("label", [CUP_WEEK, None])                         # present with null counts too
def test_13_the_stored_receipt_counts_rows_by_league_and_its_exit_is_unchanged(tmp_path, capsys, label):
    from scripts import nba_certification_receipt as R
    base_dir, cup_dir = tmp_path / "base", tmp_path / "cup"
    base_dir.mkdir()
    cup_dir.mkdir()
    from tests.test_nba_certification_receipt import _copy
    code0, out0, tail0 = _receipt(capsys, _copy(base_dir))
    code, out, tail = _receipt(capsys, _copy_with_cup(cup_dir, label))
    assert code == code0 == R.OK, out
    assert tail["seasons"]["2026"]["by_league"] == {"12": 7, "422": 1}
    assert tail0["seasons"]["2026"]["by_league"] == {"12": 7, "422": 0}
    assert ("  rows by league (649 item 2(h); the Cup's key on the row, 649 item 2(e)): league 12 7 · league 422 1"
            in out.splitlines())
    assert "NBA 2026 (stored): 8 rows" in out


def test_13_an_unreadable_external_ids_is_counted_on_its_own_and_the_exit_is_unchanged(tmp_path, capsys):
    import sqlite3
    from scripts import nba_certification_receipt as R
    path = _copy_with_cup(tmp_path, CUP_WEEK)
    con = sqlite3.connect(str(path))                                         # the tmp_path copy only, never data/
    (mid,) = con.execute("SELECT MIN(id) FROM matches WHERE json_extract(external_ids, '$.api_basketball_week') "
                         "IS NULL AND json_type(external_ids, '$.api_basketball_week') IS NULL").fetchone()
    con.execute("UPDATE matches SET external_ids = '{not json' WHERE id = ?", (mid,))
    con.commit()
    con.close()
    code, out, tail = _receipt(capsys, path)                                 # no JSONDecodeError out of the phase
    assert code == R.OK, out
    assert tail["seasons"]["2026"]["by_league"] == {"12": 6, "422": 1}      # never taken for a league-12 row
    assert tail["seasons"]["2026"]["by_league_unreadable"] == [mid]
    assert (f"  rows by league (649 item 2(h); the Cup's key on the row, 649 item 2(e)): league 12 6 · league 422 1 "
            f"· external_ids unreadable (no league counted) 1: match {mid}") in out.splitlines()


def test_13_ncaamb_stored_receipt_prints_no_by_league_line(tmp_path, capsys):
    from scripts import nba_certification_receipt as R
    path = _copy_with_cup(tmp_path, CUP_WEEK)
    R.main(["--competition", "NCAAMB", "--db", str(path), "--season", "2026"])
    out = capsys.readouterr().out
    assert "rows by league" not in out and "by_league" not in out

