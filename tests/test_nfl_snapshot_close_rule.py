"""THE NFL AND COLLEGE 1X2 SNAPSHOT IS WRITTEN UNDER THE CLOSE'S OWN RULE (#1141).

ARCHITECT 2026-12-18, addendum 731 item 2 (the order) and 2026-12-23 09:40 ET, addendum 763 item 2 (the ten points).
sync_odds_nfl calls close.close_1x2 over the fetch's Odds rows as stored, strictly before our kickoff: a session only
where a complete book stands, n_books the count of complete books, one book's two bets counted once, no books floor.

763 item 2 point 10, verbatim: "THE TESTS: none dropped. Three added. (i) On the same stored rows the session's fair
equals the fair the page's close reads, digit for digit: that equality is the whole point of the PR. (ii) A zero in one
game no longer rolls back the run: the other games of the run are written, and the PR body names this as a change of
behaviour. (iii) Where no session is written, the exit and every count of the summary are what they were."

ARCHITECT 2026-12-31 09:48 ET, addendum 844 item 2(a), amends point 10(ii), verbatim in part: "A SERVED PRICE AT OR
BELOW ZERO IS NO PRICE AND IS NOT STORED. The writer leaves that row out, whatever its market; names the game once in a
progress line, never the book; and lists the game in the result under a key of its own. The game's other rows and the
run's other games are written, as 10(ii) has it."

Synthetic offers on the throwaway database (tests/conftest.py), a fake provider and a fake clock in a year no other
test uses; no network. Every row a test creates is removed after it."""
import itertools
from collections import Counter
from datetime import datetime, timedelta

import pytest
from click.testing import CliRunner
from sqlalchemy import select

from src.adapters.api_american_football import APIAmericanFootballAdapter, RateLimited
from src.adapters.normalized import NormalizedOdds
from src.db.database import attach_source_times, init_db, session_scope
from src.db.schema import Competition, Match, MatchStatus, Odds, OddsSnapshot, Sport, Team
from src.ingestion import service as svc
from src.ingestion.score_orientation import PROVIDER_ORIENTATION_KEY, REVERSED
from src.walters.close import close_1x2, outcomes_for

AF = "api_american_football"
KO = datetime(2044, 3, 5, 18, 0)
NOW = KO - timedelta(hours=3)
BOOKS = ("Alphabook", "Betabook", "Gammabook", "Deltabook")
A, B, C, D = BOOKS
_seq = itertools.count(1)


class World:
    """The fake provider and clock of one test. `answers` maps a provider game id to its fetches in order (the last one
    repeats); a fetch is a list of offers or an exception. `lag` moves the clock before a fetch returns."""

    def __init__(self):
        self.now, self.lag, self.answers, self.calls = NOW, {}, {}, Counter()
        self.matches, self.teams, self.comps = [], [], []

    def game(self, code="CRN", ko=KO, ext=None) -> int:
        with session_scope() as s:
            comp = s.execute(select(Competition).where(Competition.code == code)).scalar_one_or_none()
            if comp is None:
                comp = Competition(sport=Sport.NFL, code=code, name=code, area="US", type="LEAGUE")
                s.add(comp)
                s.flush()
                self.comps.append(comp.id)
            n = next(_seq)
            ts = [Team(sport=Sport.NFL, name=f"CR{side} {n}") for side in ("H", "A")]
            s.add_all(ts)
            s.flush()
            m = Match(sport=Sport.NFL, competition_id=comp.id, season="2044", status=MatchStatus.SCHEDULED, utc_date=ko,
                      home_team_id=ts[0].id, away_team_id=ts[1].id, external_ids={AF: f"cr{n}", **(ext or {})})
            s.add(m)
            s.flush()
            self.matches.append(m.id)
            self.teams += [t.id for t in ts]
            return m.id

    def gid(self, mid) -> str:
        with session_scope() as s:
            return s.get(Match, mid).external_ids[AF]

    def serve(self, mid, *fetches, lag=None):
        g = self.gid(mid)
        self.answers[g] = list(fetches)
        self.lag[g] = lag or timedelta(0)

    def fetch(self, gid):
        got = self.answers[gid][min(self.calls[gid], len(self.answers[gid]) - 1)]
        self.calls[gid] += 1
        self.now += self.lag[gid]
        if isinstance(got, Exception):
            raise got
        return [NormalizedOdds(match_source_id=gid, source=AF, captured_at=self.now, **x) for x in got]

    def run(self, *mids):
        msgs = []
        r = svc.sync_odds_nfl(progress=msgs.append, match_ids=set(mids or self.matches))
        return r, msgs


@pytest.fixture
def world(monkeypatch):
    init_db()
    w = World()
    monkeypatch.setattr(svc, "utc_now_naive", lambda: w.now)
    monkeypatch.setattr(svc, "_odds_sleep", lambda x: setattr(w, "now", w.now + timedelta(seconds=x)))
    monkeypatch.setattr(APIAmericanFootballAdapter, "list_odds", lambda self, gid: w.fetch(gid))
    yield w
    with session_scope() as s:
        for model in (Odds, OddsSnapshot):
            s.query(model).filter(model.match_id.in_(w.matches)).delete(synchronize_session=False)
        s.query(Match).filter(Match.id.in_(w.matches)).delete(synchronize_session=False)
        s.query(Team).filter(Team.id.in_(w.teams)).delete(synchronize_session=False)
        s.query(Competition).filter(Competition.id.in_(w.comps)).delete(synchronize_session=False)


def _o(book, sel, px, market="1X2", line=None, upd=None) -> dict:
    return dict(bookmaker=book, selection=sel, price_decimal=px, market=market, line=line, source_updated_at=upd)


def _two(book, home, away, **kw) -> list[dict]:
    return [_o(book, "HOME", home, **kw), _o(book, "AWAY", away, **kw)]


def _fair(*books) -> dict:
    """Each book normalised on its own, then averaged: the close's rule, by hand."""
    h = [(1 / p) / (1 / p + 1 / q) for p, q in books]
    return {"HOME": sum(h) / len(h), "AWAY": 1 - sum(h) / len(h)}


def _sessions(mid) -> list[dict]:
    """The stored 1X2 book sessions of a match, oldest first."""
    with session_scope() as s:
        rows = attach_source_times(s, s.execute(select(OddsSnapshot).where(
            OddsSnapshot.match_id == mid, OddsSnapshot.source == AF).order_by(OddsSnapshot.id)).scalars())
        out: dict = {}
        for x in rows:
            assert x.market == "1X2" and x.line is None
            g = out.setdefault(x.captured_at, {"at": x.captured_at, "fair": {}, "n_books": set(), "upd": set()})
            assert x.selection not in g["fair"]                     # one row a side
            g["fair"][x.selection] = x.devig_prob
            g["n_books"].add(x.n_books)
            g["upd"].add(x.source_updated_at)
        return [out[k] for k in sorted(out)]


def _board(mid) -> list[tuple]:
    with session_scope() as s:
        return [(o.bookmaker, o.market, o.selection, o.price_decimal, o.captured_at) for o in s.execute(
            select(Odds).where(Odds.match_id == mid, Odds.source == AF).order_by(Odds.id)).scalars()]


def _page_fair(mid) -> dict:
    """The page's own read of the stored rows (nfl_predict.export_nfl_predictions): every 1X2 Odds row of the match,
    close_1x2 strictly before kickoff, the sport's outcomes."""
    with session_scope() as s:
        m = s.get(Match, mid)
        rows = list(s.execute(select(Odds).where(Odds.match_id == mid, Odds.market == "1X2")).scalars())
        return close_1x2(rows, m.utc_date, outcomes_for(m.sport))["fair"]


def _set_columns():
    import migrate_odds_source_updated_at as mig
    assert mig.main() == 0


# ------------------------------------------------------------------------------------------ the rule, and the page

def test_two_books_of_differing_overround_are_averaged_after_each_is_normalised(world):
    """The pooled value (each side's average implied, then one normalisation) differs whenever the overrounds do."""
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 2.10) + _two(B, 1.50, 2.20))
    r, _ = world.run()
    (g,) = _sessions(mid)
    want = _fair((1.80, 2.10), (1.50, 2.20))
    assert g["fair"] == pytest.approx(want, abs=1e-12) and g["n_books"] == {2} and g["at"] == NOW
    ih, ia = (1 / 1.80 + 1 / 1.50) / 2, (1 / 2.10 + 1 / 2.20) / 2
    assert abs(g["fair"]["HOME"] - ih / (ih + ia)) > 1e-4                      # not the pooled value
    assert sum(g["fair"].values()) == pytest.approx(1.0, abs=1e-12)
    assert (r["created"], r["games"], r["snapshots"], r["no_session"]) == (4, 1, 2, {})


@pytest.mark.parametrize("offers", [
    _two(A, 1.80, 2.10) + _two(B, 1.50, 2.20) + _two(C, 1.91, 1.91),
    _two(A, 1.80, 2.10) + [_o(B, "HOME", 1.50)] + _two(C, 1.67, 2.35),
    _two(A, 1.83, 2.07) + _two(A, 1.79, 2.13) + _two(D, 1.77, 2.19),
], ids=["three complete", "one one-sided", "one book's two bets"])
def test_the_session_equals_the_fair_the_pages_close_reads_digit_for_digit(world, offers):
    """763 item 2 point 10(i): the same floats, not a tolerance; and the market-only page's block, as it rounds them."""
    from src.walters.export import _fixture_row
    mid = world.game()
    world.serve(mid, offers)
    world.run()
    (g,) = _sessions(mid)
    assert g["fair"] == _page_fair(mid)
    with session_scope() as s:
        mk = _fixture_row(s, s.get(Match, mid), "CRN", Counter(), Counter())["market"]
    assert mk["fair_prob"] == {k: round(v, 4) for k, v in g["fair"].items()}
    assert {mk["bookmaker_count"]} == g["n_books"]


def test_the_same_offers_through_the_general_writer_give_the_same_session(world):
    """sync_odds already writes under the rule: the two writers agree on the fair and on n_books."""
    offers = _two(A, 1.80, 2.10) + _two(B, 1.50, 2.20) + [_o(C, "AWAY", 2.6)] + _two(D, 1.72, 2.25)
    mid = world.game()
    world.serve(mid, offers)
    world.run()
    (mine,) = _sessions(mid)

    class General:
        source_name = "cr_general"

        def list_odds(self, gid):
            return world.fetch(gid)
    with session_scope() as s:
        m = s.get(Match, mid)
        m.external_ids = {**m.external_ids, "cr_general": m.external_ids[AF]}
    svc.IngestionService(General()).sync_odds("CRN", match_ids={mid})
    with session_scope() as s:
        theirs = {x.selection: (x.devig_prob, x.n_books) for x in s.execute(select(OddsSnapshot).where(
            OddsSnapshot.match_id == mid, OddsSnapshot.source == "cr_general")).scalars()}
    assert theirs == {k: (v, 3) for k, v in mine["fair"].items()} and mine["n_books"] == {3}


def test_a_college_game_is_written_by_the_same_rule_and_named_as_college(world):
    """College rides the same writer (Sport.NFL): thin boards, often one book on one side."""
    thin, bare = world.game("NCAA"), world.game("NCAA")
    world.serve(thin, _two(A, 1.05, 11.0) + [_o(B, "HOME", 1.04)] + _two(A, 1.9, 1.9, market="SPREADS", line=-17.5))
    world.serve(bare, [_o(A, "HOME", 1.02)])
    r, msgs = world.run()
    (g,) = _sessions(thin)
    assert g["fair"] == pytest.approx(_fair((1.05, 11.0)), abs=1e-12) and g["n_books"] == {1}
    assert _sessions(bare) == [] and r["no_session"] == {"no complete book": [bare]}
    assert [x for x in msgs if "no 1X2 session" in x and x.strip().startswith("· NCAA: ")] != []


# ------------------------------------------------------------------------------ what a complete book is, and is not

def test_a_one_sided_book_beside_a_complete_one_takes_no_part(world):
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 2.10) + [_o(B, "HOME", 1.40), _o(C, "HOME", 1.35)])
    r, _ = world.run()
    (g,) = _sessions(mid)
    assert g["fair"] == pytest.approx(_fair((1.80, 2.10)), abs=1e-12)
    assert g["n_books"] == {1}                                      # was 3, the offers on the fuller side
    assert len(_board(mid)) == 4 and r["created"] == 4             # every offer is still stored


@pytest.mark.parametrize("second", [
    [_o(A, "HOME", 1.40)],
    [_o(A, "AWAY", 3.10)],
    [_o(A, "HOME", 1.80), _o(B, "AWAY", 2.10)],
    _two(A, 1.9, 1.9, market="SPREADS", line=-3.5),
], ids=["HOME only", "AWAY only", "HOME and AWAY from different books", "no 1X2 offer"])
def test_a_fetch_with_no_complete_book_writes_no_session_and_still_replaces_the_board(world, second):
    """A complete fetch, then one with no complete book: the first session is kept, no second one is written, and the
    Odds rows are the second fetch's alone. The page has no book price then either."""
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 2.10) + _two(B, 1.75, 2.15), second)
    world.run()
    before = _sessions(mid)
    world.now += timedelta(hours=1)
    r, msgs = world.run()
    assert _sessions(mid) == before and len(before) == 1
    assert _board(mid) == [(o["bookmaker"], o["market"], o["selection"], o["price_decimal"], NOW + timedelta(hours=1))
                           for o in second]
    assert r["no_session"] == {"no complete book": [mid]} and r["not_priced"] == {}
    with session_scope() as s:
        m = s.get(Match, mid)
        teams = f"{m.away_team.name} @ {m.home_team.name}"
    assert [x for x in msgs if "no 1X2 session" in x] == [
        f"    · CRN: no 1X2 session for {teams} (no complete book; its odds rows are stored)"]


def test_one_books_two_bets_count_once(world):
    """The provider's "Home/Away" and "Moneyline" both map to 1X2: one book, the first bet served, as the close's own
    tie-break takes it."""
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 2.10) + _two(A, 1.60, 2.50) + _two(B, 1.70, 2.30))
    world.run()
    (g,) = _sessions(mid)
    assert g["n_books"] == {2} and g["fair"] == pytest.approx(_fair((1.80, 2.10), (1.70, 2.30)), abs=1e-12)
    assert len(_board(mid)) == 6


def test_a_leg_the_adapter_drops_leaves_its_book_incomplete(world, monkeypatch):
    """Through the real parser: a null and an unreadable price are dropped there, so each book holds one side."""
    def book(name, home, away):
        return {"name": name, "bets": [{"name": "Moneyline", "values": [{"value": "Home", "odd": home},
                                                                        {"value": "Away", "odd": away}]}]}
    monkeypatch.undo()                                             # the real list_odds, its request alone faked
    monkeypatch.setattr(svc, "utc_now_naive", lambda: world.now)
    monkeypatch.setattr(svc, "_odds_sleep", lambda x: None)
    mid = world.game()
    payload = {"response": [{"bookmakers": [book(A, "1.80", None), book(B, "n/a", "2.10"), book(C, "1.70", "2.30")]}]}
    monkeypatch.setattr(APIAmericanFootballAdapter, "_get", lambda self, path, params=None: payload)
    world.run()
    (g,) = _sessions(mid)
    assert g["n_books"] == {1} and g["fair"] == pytest.approx(_fair((1.70, 2.30)), abs=1e-12)
    assert [(b, sel) for b, _, sel, _, _ in _board(mid)] == [(A, "HOME"), (B, "AWAY"), (C, "HOME"), (C, "AWAY")]


def test_a_zero_in_one_game_no_longer_rolls_back_the_run(world):
    """763 item 2 point 10(ii), as 844 item 2(a) amends it. The pooled pass divided by every price, so one zero raised
    and the whole run's rows were rolled back. The zero is no price and is not stored: its book is incomplete, every
    other row and every other game is written."""
    first, zero, last, only = (world.game() for _ in range(4))
    world.serve(first, _two(A, 1.80, 2.10))
    world.serve(zero, _two(A, 0.0, 2.10) + _two(B, 1.70, 2.30))
    world.serve(last, _two(A, 1.60, 2.50))
    world.serve(only, _two(A, 0.0, 2.10))
    r, _ = world.run()
    assert (r["created"], r["games"], r["snapshots"]) == (8, 4, 6)
    for mid, want in ((first, (1.80, 2.10)), (zero, (1.70, 2.30)), (last, (1.60, 2.50))):
        (g,) = _sessions(mid)
        assert g["fair"] == pytest.approx(_fair(want), abs=1e-12) and g["n_books"] == {1}
    assert _sessions(only) == [] and r["no_session"] == {"no complete book": [only]}
    assert sorted(r["not_a_price"]) == sorted([zero, only]) and r["not_priced"] == {}
    assert [(b, sel, px) for b, _, sel, px, _ in _board(zero)] == [
        (A, "AWAY", 2.10), (B, "HOME", 1.70), (B, "AWAY", 2.30)]


@pytest.mark.parametrize("bad", [0.0, -1.5], ids=["zero", "below zero"])
def test_no_row_at_or_below_zero_is_stored_and_the_session_still_equals_the_page(world, bad):
    """844 item 2(a), verbatim: "Tests: a zero in one book among several leaves no stored row of that fetch at or below
    zero, and the session's fair still equals the page's on the stored rows". In every market; every other row stays."""
    mid, clean = world.game(), world.game()
    good = (_two(A, 1.80, 2.10) + _two(C, 1.67, 2.35) + _two(A, 1.9, 1.95, market="SPREADS", line=-3.5)
            + [_o(A, "OVER", 1.87, market="TOTALS", line=44.5)])
    world.serve(mid, good[:2] + _two(B, 1.50, bad) + good[2:] + [
        _o(B, "HOME", bad, market="SPREADS", line=-3.5), _o(B, "UNDER", bad, market="TOTALS", line=44.5)])
    world.serve(clean, _two(A, 1.80, 2.10))
    r, msgs = world.run()
    assert [x[:4] for x in _board(mid)] == [
        (o["bookmaker"], o["market"], o["selection"], o["price_decimal"])
        for o in good[:2] + [_o(B, "HOME", 1.50)] + good[2:]]
    assert min(x[3] for x in _board(mid)) > 0
    (g,) = _sessions(mid)
    assert g["fair"] == _page_fair(mid) == pytest.approx(_fair((1.80, 2.10), (1.67, 2.35)), abs=1e-12)
    assert g["n_books"] == {2} and r["no_session"] == {} and r["not_priced"] == {}
    assert r["not_a_price"] == [mid] and (r["created"], r["games"], r["snapshots"]) == (10, 2, 4)
    with session_scope() as s:
        m = s.get(Match, mid)
        teams = f"{m.away_team.name} @ {m.home_team.name}"
    assert [x for x in msgs if "zero" in x] == [
        f"    · CRN: 3 served price(s) at or below zero not stored for {teams}"]      # the game once, and no book
    assert not [x for x in msgs for b in BOOKS if b in x]


def test_a_zero_in_a_games_one_book_writes_no_session_and_says_why(world):
    """844 item 2(a), verbatim: "a zero in a game's one book writes no session and says why"."""
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 0.0))
    r, msgs = world.run()
    assert _sessions(mid) == [] and [x[:4] for x in _board(mid)] == [(A, "1X2", "HOME", 1.80)]
    assert r["no_session"] == {"no complete book": [mid]} and r["not_a_price"] == [mid] and r["not_priced"] == {}
    assert sum("no 1X2 session" in x and "(no complete book; its odds rows are stored)" in x for x in msgs) == 1


def test_an_answer_with_no_price_above_zero_is_an_answer_with_no_rows(world):
    """The stored board and its session stay, as after an empty answer; the game is counted as not priced."""
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 2.10), _two(A, 0.0, 0.0))
    world.run()
    board, session = _board(mid), _sessions(mid)
    world.now += timedelta(hours=1)
    r, _ = world.run()
    assert _board(mid) == board and _sessions(mid) == session and len(board) == 2 and len(session) == 1
    assert r["not_a_price"] == [mid] and r["not_priced"] == {"no rows": [mid]} and r["no_session"] == {}
    assert (r["created"], r["games"], r["snapshots"]) == (0, 0, 0)


def test_a_reversed_row_beside_a_one_sided_book_is_priced_into_our_orientation(world):
    """Addendum 295 item 5(b) holds under the rule: the provider's HOME is our AWAY, and a one-sided book is out."""
    mid = world.game(ext={PROVIDER_ORIENTATION_KEY: REVERSED})
    world.serve(mid, _two(A, 1.50, 2.80) + [_o(B, "HOME", 1.45)])
    r, _ = world.run()
    (g,) = _sessions(mid)
    assert g["fair"] == pytest.approx(_fair((2.80, 1.50)), abs=1e-12) and g["n_books"] == {1}
    assert r["orientation_swapped"] == [mid] and g["fair"] == _page_fair(mid)
    assert [(b, sel) for b, _, sel, _, _ in _board(mid)] == [(A, "AWAY"), (A, "HOME"), (B, "AWAY")]


# ---------------------------------------------------------------------------------------- the stamp, and the cutoff

@pytest.mark.parametrize("lone", [NOW - timedelta(days=2), None], ids=["older", "unknown"])
def test_the_sessions_source_time_is_the_oldest_over_the_rows_the_close_priced(world, lone):
    """Point 3: a one-sided book's older or unknown stamp is not read; each Odds row keeps its own."""
    _set_columns()
    t1, t2 = NOW - timedelta(minutes=9), NOW - timedelta(minutes=40)
    mid = world.game()
    world.serve(mid, _two(A, 1.80, 2.10, upd=t1) + _two(B, 1.75, 2.15, upd=t2) + [_o(C, "HOME", 1.4, upd=lone)])
    world.run()
    (g,) = _sessions(mid)
    assert g["upd"] == {t2} and g["at"] == NOW
    with session_scope() as s:
        rows = attach_source_times(s, s.execute(select(Odds).where(Odds.match_id == mid)).scalars())
        assert {(o.bookmaker, o.source_updated_at) for o in rows} == {(A, t1), (B, t2), (C, lone)}


@pytest.mark.parametrize("before_ko, written", [(timedelta(seconds=1), True), (timedelta(0), False),
                                                (timedelta(minutes=-4), False)],
                         ids=["one second before", "at kickoff", "four minutes after"])
def test_a_fetch_stamped_at_or_after_kickoff_writes_no_session(world, before_ko, written):
    """Point 1, verbatim in part: "A fetch stamped at or after the kickoff writes no session, strictly before as the
    page's close reads." The Odds rows are replaced as today."""
    mid = world.game()
    world.now = KO - timedelta(minutes=5)
    world.serve(mid, _two(A, 1.80, 2.10), lag=timedelta(minutes=5) - before_ko)
    r, msgs = world.run()
    assert len(_board(mid)) == 2 and {x[4] for x in _board(mid)} == {KO - before_ko}
    assert [x["at"] for x in _sessions(mid)] == ([KO - before_ko] if written else [])  # the fetch's instant
    assert r["no_session"] == ({} if written else {"fetched at or after kickoff": [mid]})
    assert sum("(fetched at or after kickoff; its odds rows are stored)" in x for x in msgs) == int(not written)


def test_a_rate_limited_game_fetched_again_after_its_kickoff_writes_no_session(world):
    """The way it happens in one run: the game meets the limit before its kickoff and is served after the wait."""
    early, late = world.game(), world.game(ko=KO + timedelta(hours=3))
    world.now = KO - timedelta(seconds=30)
    world.serve(early, RateLimited("odds", 61), _two(A, 1.80, 2.10))
    world.serve(late, _two(A, 1.60, 2.50))
    r, _ = world.run()
    assert (r["rate_limited"], r["recovered"], r["games"]) == (1, 1, 2)
    assert _sessions(early) == [] and len(_board(early)) == 2 and len(_sessions(late)) == 1
    assert r["no_session"] == {"fetched at or after kickoff": [early]}


# ----------------------------------------------------------------------------------------------- the command's lines

def _command(world, *mids):
    import cli
    out = CliRunner().invoke(cli.cli, ["sync-odds-football", "--match-ids", ",".join(map(str, mids))])
    lines = [x for x in out.output.splitlines() if x.strip()]
    i = max(k for k, x in enumerate(lines) if x.startswith("✓ Football odds: "))
    return out, lines[:i], " ".join(x.strip() for x in lines[i:])


def test_where_no_session_is_written_the_exit_and_the_summary_are_what_they_were(world):
    """763 item 2 point 10(iii). A fetch with no 1X2 offer never wrote a session: its exit and its whole summary are
    unchanged to the letter. A one-sided fetch: the exit, the rows, the games and the per-competition counts are what
    they were, the not-priced line stays 0, and the snapshots count says what was written, which is nothing."""
    lines_only, one_sided = world.game(), world.game()
    world.serve(lines_only, _two(A, 1.9, 1.9, market="SPREADS", line=-3.5))
    world.serve(one_sided, [_o(A, "HOME", 1.40), _o(B, "HOME", 1.42)])
    for mid, created in ((lines_only, 2), (one_sided, 2)):
        out, above, summary = _command(world, mid)
        assert out.exit_code == 0, out.output
        assert summary == (f"✓ Football odds: created={created} across 1 games (CRN 1/1 priced/in window) "
                           "· book-consensus snapshots appended=0")
        assert above[-1].startswith("football_not_priced 0")        # the summary is still the last line
        assert sum("no 1X2 session" in x for x in above) == 1


def test_no_line_of_the_command_names_a_book(world):
    """Point 2: "One progress line a game, the competition and the teams, never a book"."""
    mids = [world.game() for _ in range(3)]
    world.serve(mids[0], _two(A, 1.80, 2.10) + _two(B, 1.75, 2.15))
    world.serve(mids[1], [_o(C, "HOME", 1.40)])
    world.serve(mids[2], [_o(D, "HOME", 1.40), _o(A, "AWAY", 3.1)])
    out, above, _ = _command(world, *mids)
    assert out.exit_code == 0, out.output
    assert not [b for b in BOOKS if b in out.output]
    assert sum("no 1X2 session" in x for x in above) == 2
