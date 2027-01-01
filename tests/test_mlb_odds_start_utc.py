"""THE MLB BOOKS' ODDS CARRY THEIR GAME'S START IN UTC, WHATEVER THE MACHINE'S CLOCK (#1421).

ARCHITECT 2026-12-31 09:48 ET, addendum 844 item 5(a), verbatim in part: "THE CURE IS YOURS: one small PR, the one line
to UTC, with a test that runs under both clocks."

The bulk read turned the provider's start into the machine's own local time and dropped the zone, where OddsRow says UTC
and find_match compares it with our stored start, which is UTC. On a machine on Eastern time each start was read four
hours early in the season, so game 2 of a doubleheader could be taken for game 1.

Invented clubs on the throwaway database (tests/conftest.py), in a year no other test uses; no network. Every row a test
creates is removed after it."""
import itertools
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from src.adapters.api_baseball import APIBaseballClient
from src.db.database import init_db, session_scope
from src.db.schema import Competition, Match, MatchStatus, Odds, OddsSnapshot, Sport, Team
from src.ingestion import service as svc

G1 = datetime(2045, 7, 8, 17, 10)          # 13:10 in New York, in summer time
CLOCKS = ("UTC", "America/New_York")
_seq = itertools.count(1)


@pytest.fixture(params=CLOCKS)
def clock(request, monkeypatch):
    """The machine's own zone, set for one test and put back after it."""
    monkeypatch.setenv("TZ", request.param)
    time.tzset()
    # the clock did change: 12:00 UTC on a July day reads 12:00 or 8:00 here
    assert datetime.fromtimestamp(1_783_512_000).hour == {"UTC": 12, "America/New_York": 8}[request.param]
    yield request.param
    monkeypatch.undo()
    time.tzset()


def _block(gid, home, away, start: str, px_home="1.80", px_away="2.10") -> dict:
    """One game of the provider's odds answer, one book quoting the moneyline."""
    return {"game": {"id": gid, "date": start, "teams": {"home": {"name": home}, "away": {"name": away}}},
            "bookmakers": [{"name": "Alphabook", "bets": [{"name": "Home/Away", "values": [
                {"value": "Home", "odd": px_home}, {"value": "Away", "odd": px_away}]}]}]}


@pytest.mark.parametrize("start, want", [
    ("2045-07-08T17:10:00+00:00", G1),
    ("2045-07-08T17:10:00Z", G1),
    ("2045-07-08T13:10:00-04:00", G1),                         # the same instant, written in Eastern time
    ("2045-07-09T00:40:00+00:00", datetime(2045, 7, 9, 0, 40)),  # an evening game: the UTC day is the next one
    ("2045-11-06T01:30:00+00:00", datetime(2045, 11, 6, 1, 30)),  # in winter time
    ("2045-07-08T17:10:00", G1),                               # no zone served: taken as written, as before
], ids=["+00:00", "Z", "-04:00", "evening", "winter", "no zone"])
def test_the_start_is_read_in_utc_under_either_clock(clock, start, want):
    rows = list(APIBaseballClient(api_key="x")._parse_game_odds(_block(1, "Alpha", "Bravo", start)))
    assert len(rows) == 2 and {r.commence_time for r in rows} == {want}


@pytest.fixture
def pair(monkeypatch):
    """Two games of one pair of clubs, the second `gap_hours` after the first, on the throwaway database."""
    init_db()
    made = {"comp": [], "team": [], "match": []}

    def make(gap_hours):
        n = next(_seq)
        with session_scope() as s:
            comp = Competition(sport=Sport.MLB, code=f"UT{n}", name=f"ut{n}", area="US", type="LEAGUE")
            home, away = (Team(sport=Sport.MLB, name=f"{w}{n} Utclock") for w in ("Alphans", "Bravans"))
            s.add_all([comp, home, away])
            s.flush()
            games = [Match(sport=Sport.MLB, competition_id=comp.id, season="2045", status=MatchStatus.SCHEDULED,
                           utc_date=G1 + timedelta(hours=h), home_team_id=home.id, away_team_id=away.id)
                     for h in (0, gap_hours)]
            s.add_all(games)
            s.flush()
            made["comp"].append(comp.id)
            made["team"] += [home.id, away.id]
            made["match"] += [m.id for m in games]
            return home.name, away.name, [m.id for m in games]
    monkeypatch.setattr(svc, "utc_now_naive", lambda: G1 - timedelta(hours=3))
    yield make
    with session_scope() as s:
        for model in (Odds, OddsSnapshot):
            s.query(model).filter(model.match_id.in_(made["match"])).delete(synchronize_session=False)
        s.query(Match).filter(Match.id.in_(made["match"])).delete(synchronize_session=False)
        s.query(Team).filter(Team.id.in_(made["team"])).delete(synchronize_session=False)
        s.query(Competition).filter(Competition.id.in_(made["comp"])).delete(synchronize_session=False)


@pytest.mark.parametrize("gap", [3, 5, 7, 8, 9])
def test_each_game_of_a_doubleheader_keeps_its_own_price_under_either_clock(clock, pair, monkeypatch, gap):
    """Through the real client, the real sync and the real match finder. On an Eastern clock the old line put game 2's
    prices on game 1 for starts 3 to 7 hours apart, and on no game at 8."""
    home, away, (one, two) = pair(gap)
    blocks = [_block(gid, home, away, f"{ko:%Y-%m-%dT%H:%M:%S}+00:00", px, "2.10")
              for gid, ko, px in ((9001, G1, "1.80"), (9002, G1 + timedelta(hours=gap), "1.55"))]

    def answer(self, path, params=None):             # the bulk odds read; every other read is empty
        return {"response": blocks if path == "odds" and "game" not in (params or {}) else []}
    monkeypatch.setenv("API_BASEBALL_KEY", "x")
    monkeypatch.setattr(APIBaseballClient, "_get", answer)
    svc.IngestionService(SimpleNamespace(source_name="mlb_stats_api")).sync_odds_mlb(season=2045)
    with session_scope() as s:
        got = {mid: [o.price_decimal for o in s.execute(select(Odds).where(
            Odds.match_id == mid, Odds.selection == "HOME")).scalars()] for mid in (one, two)}
    assert got == {one: [1.80], two: [1.55]}
