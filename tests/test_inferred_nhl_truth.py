"""THE NHL PILOT'S ANSWERS (inferred-layer PR 3; ARCHITECT 2026-12-03, addendum 634 items 2(f) and 4;
docs/specs/inferred-layer.md sections 7.1 to 7.3): src/availability/inferred_nhl_truth.py on a throwaway database, then
on a copy of it. The clubs are real names; every goalie, id and game is invented.

Pins: who started, by both readings and in their order; the name rule and its every refusal; the two baselines as of the
claim; when a claim is settled; the games offered; and how a copy is opened."""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import src.db.database as db
from src.availability import inferred_nhl_truth as tr
from src.availability import nhl_landing as nl
from src.availability import record as rec
from src.db.schema import MatchStatus, NHLGoalieAppearance
from src.private import store as st
from tests.test_inferred_nhl import AWAY, HOME, OTHER, add, base, club, game  # noqa: F401  (base is a fixture)

UTC = timezone.utc
START = datetime(2027, 2, 3, 0, 0)                     # 7 pm on February 2 in New York
LATE, MORNING = timedelta(minutes=90), timedelta(hours=8)
ABBREVS = {HOME: "TOR", AWAY: "BOS", OTHER: "NYR"}
ONE, TWO, THREE = 8470001, 8470002, 8470003
NAMES = {ONE: "A. Quillfeather", TWO: "B. Thackeray", THREE: "C. Zebrowski"}


@pytest.fixture
def world(base):                                       # noqa: F811
    return World(base)


class World:
    def __init__(self, base):                          # noqa: F811
        self.base, self.n, self.nhl_id = base, 0, 2026020000

    def match(self, start=START, home=HOME, away=AWAY, game_id=None, status=MatchStatus.FINISHED, **over):
        """One stored NHL match; returns (its api_hockey id, its row id)."""
        self.n += 1
        game_id = game_id or str(500 + self.n)
        return game_id, game(self.base, game_id, start, home, away, status, **over)

    def goalies(self, match_id, start=START, nhl_id=None, game_type=2, **sides):
        """The boxscore's rows: home={goalie id: is_starter}, away=...; the club's abbreviation goes with the side."""
        if nhl_id is None:
            self.nhl_id += 1
            nhl_id = self.nhl_id
        for side, them in sides.items():
            abbrev = them.pop("abbrev", ABBREVS[HOME if side == "home" else AWAY])
            for goalie_id, starter in them.items():
                add(NHLGoalieAppearance(nhl_game_id=nhl_id, match_id=match_id, game_start=start, game_type=game_type,
                                        side=side, team_abbrev=abbrev, goalie_id=goalie_id,
                                        goalie_name=NAMES.get(goalie_id, f"X. Nobody{goalie_id}"), is_starter=starter))
        return nhl_id

    def poll(self, nhl_id, label, at, kickoff=START, status="complete", match_id=None, **sides):
        """One poll of the landing watch, naming goalies by side."""
        what = nl.BOXSCORE if label == nl.EVENTUAL[0] else nl.LANDING
        kind = "eventual_starter" if what == nl.BOXSCORE else "projected_starter"
        r = rec.write_observation(
            {"sport": "nhl", "source": nl.SOURCE, "endpoint": nl.game_url(nhl_id, what), "match_id": match_id,
             "status": status, "fetched_at": None if status == "missed" else at, "kickoff_at": kickoff, "poll_label": label, "scheduled_at": at,
             "error": "no answer" if status == "failed" else None},
            [{"kind": kind, "source_player_id": str(goalie_id), "player_name": "D. Planted", "team_id": None,
              "source_team": "X", "match_id": match_id, "attrs": {"side": side, "source_match_id": str(nhl_id)}}
             for side, them in sides.items() for goalie_id in them])
        assert r.written

    def copy(self):
        with db.readonly_scope() as s:
            return tr.Copy(s)

    def settle(self, game_id, name=NAMES[ONE], side="home", start=START, lead=LATE):
        return self.copy().settle({"api_hockey": game_id}, side, name, start.replace(tzinfo=UTC),
                                  (start - lead).replace(tzinfo=UTC))

    def played(self, days, start=START, **sides):
        """One earlier game of the two clubs, so that its goalies are in their pools."""
        at = start - timedelta(days=days)
        return self.goalies(self.match(at)[1], at, **sides)


@pytest.fixture
def tonight(world):
    """A game that both clubs' pools know the goalies of: ONE started for the home side, TWO for the away side."""
    world.played(4, home={ONE: True}, away={TWO: True})
    world.played(2, home={THREE: True, ONE: False}, away={TWO: True})
    world.game_id, world.match_id = world.match()
    world.nhl_id_tonight = world.goalies(world.match_id, home={ONE: True}, away={TWO: True})
    return world


# ---- the truth -----------------------------------------------------------------------------------------------------

def test_the_one_starter_is_the_truth_and_a_reliever_never_is(tonight):
    a = tonight.settle(tonight.game_id)
    assert (a.settled, a.cause, a.goalie_id, a.truth_id) == (True, None, ONE, ONE)
    game_id, match_id = tonight.match(START + timedelta(days=1))
    tonight.goalies(match_id, START + timedelta(days=1), home={THREE: True, ONE: False}, away={TWO: True})
    a = tonight.settle(game_id, start=START + timedelta(days=1))
    assert (a.goalie_id, a.truth_id) == (ONE, THREE)                      # he played in relief: named, and wrong


@pytest.mark.parametrize("flags", [{ONE: None, THREE: None}, {ONE: True, THREE: True}, {ONE: False}])
def test_without_one_starter_the_watchs_single_eventual_starter_is_the_truth(tonight, flags):
    start = START + timedelta(days=1)
    game_id, match_id = tonight.match(start)
    nhl_id = tonight.goalies(match_id, start, home=dict(flags))
    assert tonight.settle(game_id, start=start).cause == tr.NO_STARTER
    tonight.poll(nhl_id, "T+20", start + timedelta(minutes=20), start, home=[ONE], away=[TWO])
    a = tonight.settle(game_id, start=start)
    assert (a.cause, a.truth_id) == (None, ONE)


def test_two_goalies_in_net_or_an_id_that_is_none_is_no_truth(tonight):
    for n, seen in enumerate(([ONE, THREE], ["not an id"], []), start=1):
        start = START + timedelta(days=n)
        game_id, match_id = tonight.match(start)
        nhl_id = tonight.goalies(match_id, start, home={ONE: None, THREE: None})
        tonight.poll(nhl_id, "T+20", start + timedelta(minutes=20), start, away=[TWO], home=seen)
        assert tonight.settle(game_id, start=start).cause == tr.NO_STARTER, seen


def test_a_club_without_an_abbreviation_is_its_own_cause(tonight):
    start = START + timedelta(days=1)
    game_id, match_id = tonight.match(start)
    tonight.goalies(match_id, start, home={ONE: True, "abbrev": None})
    a = tonight.settle(game_id, start=start)
    assert (a.cause, a.truth_id, a.goalie_id) == (tr.NO_CLUB, ONE, None)
    start += timedelta(days=1)
    game_id, match_id = tonight.match(start)
    nhl_id = tonight.goalies(match_id, start, home={ONE: True})
    tonight.goalies(match_id, start, nhl_id, home={THREE: False, "abbrev": "BOS"})
    assert tonight.settle(game_id, start=start).cause == tr.NO_CLUB       # or two of them


# ---- the name ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["A. Quillfeather", "a quillfeather", "Á.  QUILLFEATHER", "A.Quillfeather ",
                                  "A-Quillfeather", "A. Quillfeather 35"])
def test_a_name_is_matched_exactly_once_both_are_normalised(tonight, name):
    assert tonight.settle(tonight.game_id, name).goalie_id == ONE


@pytest.mark.parametrize("name", ["Q. Quillfeather", "Quillfeather", "Alma Quillfeather", "A. Quillfeathers", "", None,
                                  "...", "B. Thackeray"])
def test_no_other_form_of_a_name_and_no_other_clubs_goalie_is_matched(tonight, name):
    a = tonight.settle(tonight.game_id, name)
    assert (a.settled, a.cause, a.goalie_id) == (True, tr.NOT_IN_POOL, None)


def test_two_goalies_of_one_club_with_one_name_are_ambiguous(tonight):
    """One goalie's many games are one goalie; two goalies of one short name are never told apart by a guess."""
    assert tonight.settle(tonight.game_id).cause is None                  # ONE is in the pool twice
    at = START - timedelta(days=3)
    twin = NHLGoalieAppearance(nhl_game_id=2026021999, game_start=at, side="away", team_abbrev="TOR", goalie_id=8479999,
                               goalie_name="A. Quillfeather", is_starter=True)
    add(twin)
    assert tonight.settle(tonight.game_id).cause == tr.AMBIGUOUS


def test_the_pool_is_this_season_before_the_claim(world):
    """A goalie whose only games are last season's, or start after the claim was made, is not in it."""
    world.played(300, home={ONE: True})                                    # April 2026: the season before
    game_id, match_id = world.match()
    world.goalies(match_id, home={ONE: True})
    assert world.settle(game_id).cause == tr.NOT_IN_POOL
    world.goalies(None, START - LATE, home={ONE: True})                    # at the claim's own instant: not before it
    assert world.settle(game_id).cause == tr.NOT_IN_POOL
    world.goalies(None, START - LATE - timedelta(seconds=1), home={ONE: True})
    assert world.settle(game_id).goalie_id == ONE


# ---- the baselines ---------------------------------------------------------------------------------------------------

def test_the_last_games_starter_is_read_as_of_the_claim(tonight):
    """Two days ago THREE started for the home club. A game of its own after the claim changes nothing."""
    assert tonight.settle(tonight.game_id).baselines[tr.LAST_GAME] == THREE
    tonight.played(-1, home={TWO: True})
    assert tonight.settle(tonight.game_id).baselines[tr.LAST_GAME] == THREE
    assert tonight.settle(tonight.game_id, NAMES[TWO], "away").baselines[tr.LAST_GAME] == TWO
    tonight.played(1, home={ONE: None, THREE: None})                       # its last game names no one starter
    assert tonight.settle(tonight.game_id).baselines[tr.LAST_GAME] is None


def test_a_later_game_whose_goalies_are_not_stored_leaves_no_last_game(tonight):
    """A boxscore that failed on its one day: the game before it is not the club's last, and its starter says nothing
    of this one. A game of another club, one called off, and the claimed game's own row change nothing."""
    tonight.match(START - timedelta(days=1), OTHER, AWAY)
    tonight.match(START - timedelta(days=1), OTHER, HOME, status=MatchStatus.POSTPONED)
    assert tonight.settle(tonight.game_id).baselines[tr.LAST_GAME] == THREE
    assert tonight.settle(tonight.game_id, NAMES[TWO], "away").baselines[tr.LAST_GAME] is None
    for status in (MatchStatus.SCHEDULED, MatchStatus.FINISHED):          # a day's sync that was missed: still SCHEDULED
        tonight.match(START - timedelta(days=1), OTHER, HOME, status=status)
        a = tonight.settle(tonight.game_id)
        assert (a.cause, a.truth_id, a.baselines[tr.LAST_GAME]) == (None, ONE, None)


@pytest.mark.parametrize("moved", [timedelta(0), timedelta(hours=2)])
def test_a_game_that_began_before_its_claim_is_neither_its_own_last_game_nor_its_pool(tonight, moved):
    """The league moved the start up, and the stored one was still the old one when the late read came; a later sync may
    have moved the row since."""
    start = START + timedelta(days=5)
    game_id, match_id = tonight.match(start - moved)
    tonight.goalies(match_id, start - timedelta(hours=2), home={8470009: True}, away={TWO: True})
    a = tonight.settle(game_id, start=start)
    assert (a.cause, a.truth_id, a.baselines[tr.LAST_GAME]) == (None, 8470009, ONE)
    assert tonight.settle(game_id, "X. Nobody", start=start).cause == tr.NOT_IN_POOL


def test_the_listing_is_the_last_poll_at_or_before_the_claim(tonight):
    nhl_id = tonight.nhl_id_tonight
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] is None   # no poll at all
    tonight.poll(nhl_id, "T-120", START - timedelta(minutes=120), home=[THREE], away=[TWO])
    tonight.poll(nhl_id, "T-90", START - LATE, home=[TWO])
    tonight.poll(nhl_id, "T-60", START - timedelta(minutes=60), home=[ONE])
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] == TWO    # at the claim's own instant: it counts
    assert tonight.settle(tonight.game_id, lead=timedelta(minutes=100)).baselines[tr.LISTING] == THREE
    assert tonight.settle(tonight.game_id, NAMES[TWO], "away").baselines[tr.LISTING] is None     # T-90 named none there
    assert tonight.settle(tonight.game_id, lead=MORNING).baselines[tr.LISTING] is None


def test_a_poll_that_did_not_read_the_page_says_nothing_and_an_empty_one_says_nobody(tonight):
    nhl_id = tonight.nhl_id_tonight
    tonight.poll(nhl_id, "T-120", START - timedelta(minutes=120), home=[THREE])
    tonight.poll(nhl_id, "T-90", START - timedelta(minutes=95), status="failed")
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] == THREE
    tonight.poll(nhl_id + 1, "T-90", START - timedelta(minutes=92), home=[TWO])     # another game's, of the same evening
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] == THREE
    tonight.poll(nhl_id, "T-60", START - timedelta(minutes=91), status="empty")
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] is None


def test_the_last_game_and_the_pool_are_the_leagues_games_not_the_schedules_rows(tonight):
    """The claimed game listed twice: neither of its rows is a later game of the club, and its goalies, linked to the
    other row, are in no pool of its own. The last game's own row may start some minutes after the league's hour."""
    start = START + timedelta(days=5)
    game_id, match_id = tonight.match(start)
    _, second = tonight.match(start - timedelta(hours=2))
    tonight.goalies(second, start - timedelta(hours=2), home={THREE: True}, away={TWO: True})
    _, last = tonight.match(START + timedelta(days=2, minutes=7))
    tonight.goalies(last, START + timedelta(days=2), home={TWO: True})
    a = tonight.settle(game_id, NAMES[THREE], start=start)
    assert (a.truth_id, a.baselines[tr.LAST_GAME]) == (THREE, TWO)


# ---- when a claim is settled -----------------------------------------------------------------------------------------

def test_a_claim_waits_for_its_goalies_until_a_week_of_later_games_is_stored(tonight):
    start = START + timedelta(days=1)
    game_id, _ = tonight.match(start)
    assert not tonight.settle(game_id, start=start).settled
    later = start + tr.WAIT - timedelta(seconds=1)
    tonight.goalies(None, later, home={ONE: True})
    assert not tonight.settle(game_id, start=start).settled
    tonight.goalies(None, start + tr.WAIT, home={ONE: True})
    a = tonight.settle(game_id, start=start)
    assert (a.settled, a.cause) == (True, tr.NOT_STORED)
    assert tonight.settle("no such game", start=start).cause == tr.NOT_STORED


def test_an_empty_copy_settles_nothing(world):
    assert not world.settle(world.match()[0]).settled


def test_a_game_played_at_another_time_gives_the_claim_no_truth(tonight):
    """The claim named a starter for the evening it was made for. Twelve hours is match_dedupe.py's own nearness."""
    for days, hours, cause in ((30, 12, None), (40, 13, tr.MOVED), (50, 24 * 20, tr.MOVED)):
        made_for = START + timedelta(days=days)
        game_id, match_id = tonight.match(made_for + timedelta(hours=hours))
        tonight.goalies(match_id, made_for + timedelta(hours=hours), home={ONE: True})
        assert tonight.settle(game_id, start=made_for).cause == cause, hours


def test_an_id_used_again_in_another_season_is_not_that_seasons_game(tonight):
    """#902: a provider can use a game id again."""
    old = START - timedelta(days=365)
    tonight.goalies(tonight.match(old, game_id=tonight.game_id)[1], old, home={THREE: True})
    assert tonight.settle(tonight.game_id).truth_id == ONE
    tonight.match(START + timedelta(days=2), game_id=tonight.game_id)      # twice in one season: neither is chosen
    assert not tonight.settle(tonight.game_id).settled


@pytest.mark.parametrize("on_the_new_row", [False, True])
def test_a_game_listed_again_under_a_new_id_keeps_its_old_ids_claim(tonight, on_the_new_row):
    """Two rows of one game, before and after match_dedupe.py makes one of them, and once the provider's next listing
    has made a second again: either id finds the goalies and names one game, and the game is offered under both."""
    from src.db.schema import Match
    from src.ingestion import match_dedupe
    start = START + timedelta(days=3)
    old, first = tonight.match(start)
    new, second = tonight.match(start + timedelta(hours=1))
    tonight.goalies(second if on_the_new_row else first, start, home={ONE: True}, away={TWO: True})

    def look():
        copy = tonight.copy()
        offered = copy.offered(start.replace(tzinfo=UTC), (start + timedelta(hours=2)).replace(tzinfo=UTC))
        return [tonight.settle(i, start=start) for i in (old, new)], [g.keys for g in offered]

    before = look()
    assert [(a.cause, a.truth_id) for a in before[0]] == [(None, ONE)] * 2
    assert before[0][0].game == before[0][1].game == tonight.nhl_id
    assert before[1] == [(f"api_hockey:{old}", f"api_hockey:{new}")]
    with db.session_scope() as s:
        assert "refused" not in match_dedupe.merge(s, s.get(Match, first), s.get(Match, second), "api_hockey")
    assert look() == before
    tonight.match(start, game_id=old)
    assert look() == before
    _, stranger = tonight.match(start, HOME, OTHER, game_id=old)            # one id on two games: neither is guessed
    tonight.goalies(stranger, start, home={TWO: True})
    assert [a.settled for a in look()[0]] == [False, True]


def test_two_listings_that_start_within_the_hour_have_no_truth(tonight):
    """The goalie sync links the game's goalies to neither row (match_lookup.find_match), and nothing here guesses."""
    from src.db.schema import Sport
    from src.ingestion.match_lookup import find_match
    start = START + timedelta(days=3)
    ids = [tonight.match(start + timedelta(minutes=m))[0] for m in (0, 30)]
    with db.session_scope() as s:
        assert find_match(s, Sport.NHL, HOME, AWAY, start) is None
        assert find_match(s, Sport.NHL, HOME, AWAY, START) is not None
    tonight.goalies(None, start, home={ONE: True}, away={TWO: True})
    assert [tonight.settle(i, start=start).settled for i in ids] == [False, False]
    tonight.goalies(None, start + timedelta(days=7), home={ONE: True})
    assert [tonight.settle(i, start=start).cause for i in ids] == [tr.NOT_STORED] * 2
    assert tr.NOT_STORED == "no truth: no goalies are stored under the game's row"            # they are stored, unlinked


def test_the_same_clubs_the_other_way_round_do_not_lend_their_goalies(tonight):
    """A side is a club: a row that has the two the other way round would give the claim the other club's goalie."""
    start = START + timedelta(days=3)
    game_id, _ = tonight.match(start)
    _, turned = tonight.match(start, AWAY, HOME)
    tonight.goalies(turned, start, home={TWO: True, "abbrev": "BOS"}, away={ONE: True, "abbrev": "TOR"})
    assert not tonight.settle(game_id, start=start).settled


def test_a_partial_poll_is_read_and_one_made_for_another_start_is_not(tonight):
    old = START - timedelta(days=5)
    tonight.poll(tonight.nhl_id_tonight, "T-120", old - timedelta(minutes=120), old, home=[TWO])
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] is None
    tonight.poll(tonight.nhl_id_tonight, "T-120", START - timedelta(minutes=120), home=[THREE], status="partial")
    tonight.poll(tonight.nhl_id_tonight, "T-105", START - timedelta(minutes=99), status="missed")
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] == THREE


def test_the_last_poll_is_by_its_fetch_time_whatever_order_they_were_written_in(tonight):
    for minutes, goalie in ((100, THREE), (110, TWO)):
        tonight.poll(tonight.nhl_id_tonight, f"T-{minutes}", START - timedelta(minutes=minutes), home=[goalie])
    assert tonight.settle(tonight.game_id).baselines[tr.LISTING] == THREE


def test_two_games_of_clubs_with_no_id_are_not_taken_for_one(world):
    from src.db.schema import Sport, Team
    a, b, c, d = (add(Team(sport=Sport.NHL, name=f"Club {n}", external_ids={})) for n in "abcd")
    day = datetime(2027, 3, 1)
    world.match(day, a, b), world.match(day, c, d)
    assert len(world.copy().offered(day.replace(tzinfo=UTC), (day + timedelta(days=1)).replace(tzinfo=UTC))) == 2


def test_the_same_two_clubs_two_days_later_are_another_game(world):
    day = datetime(2027, 3, 1)
    world.match(day), world.match(day + timedelta(days=2))
    assert len(world.copy().offered(day.replace(tzinfo=UTC), (day + timedelta(days=3)).replace(tzinfo=UTC))) == 2


# ---- the season and the games offered --------------------------------------------------------------------------------

def test_the_regular_season_is_over_at_its_first_playoff_game(tonight):
    tonight.goalies(None, datetime(2026, 9, 25, 23, 0), game_type=1, home={ONE: True})     # a preseason game ends nothing
    assert tonight.copy().season_over("2026-27") is None
    first = datetime(2027, 4, 17, 23, 0)
    for at in (first + timedelta(days=1), first):
        tonight.goalies(None, at, game_type=3, home={ONE: True})
    tonight.goalies(None, first - timedelta(days=365), game_type=3, home={ONE: True})
    assert tonight.copy().season_over("2026-27") == first.replace(tzinfo=UTC)
    assert tonight.copy().season_over("2025-26") == (first - timedelta(days=365)).replace(tzinfo=UTC)


def test_the_games_offered_are_the_schedules_each_once(world):
    day = datetime(2027, 3, 1)
    a, _ = world.match(day)
    late, _ = world.match(day + timedelta(hours=3), OTHER, AWAY, status=MatchStatus.SCHEDULED)
    twin, _ = world.match(day + timedelta(hours=5), AWAY, OTHER)           # one pair within twelve hours: one game
    world.match(day + timedelta(hours=1), OTHER, HOME, status=MatchStatus.POSTPONED)
    world.match(day + timedelta(hours=1), OTHER, HOME, status=MatchStatus.CANCELLED)
    world.match(day + timedelta(hours=23), OTHER, HOME, ids={})            # no id: offered, and nothing can claim it
    world.match(day + timedelta(hours=24), HOME, AWAY)
    world.match(day - timedelta(seconds=1), HOME, OTHER)
    got = world.copy().offered(day.replace(tzinfo=UTC), (day + timedelta(hours=24)).replace(tzinfo=UTC))
    assert [(g.keys, g.start.hour) for g in got] == [
        ((f"api_hockey:{a}",), 0), ((f"api_hockey:{late}", f"api_hockey:{twin}"), 3), ((), 23)]


# ---- the copy --------------------------------------------------------------------------------------------------------

def backup(tmp_path, name="copy.db"):
    """A .backup copy of the throwaway database, as sp_backup.py makes one."""
    src, out = sqlite3.connect(tmp_path / "sports-test.db"), sqlite3.connect(tmp_path / name)
    with out:
        src.backup(out)
    src.close(), out.close()
    return tmp_path / name


def test_a_copy_is_read_and_named_by_its_path_and_sha256(tonight, tmp_path):
    path = backup(tmp_path)
    before = path.read_bytes()
    copy, said = tr.read_copy(str(path))
    a = copy.settle({"api_hockey": tonight.game_id}, "home", NAMES[ONE], START.replace(tzinfo=UTC),
                    (START - LATE).replace(tzinfo=UTC))
    assert (a.goalie_id, a.truth_id) == (ONE, ONE)
    assert said == {"path": str(path), "sha256": st._sha256(path)} and path.read_bytes() == before


def test_a_copy_that_is_none_is_refused(tonight, tmp_path, monkeypatch):
    path = backup(tmp_path)
    for asked, why in ((None, "--sports-copy PATH is required"), (tmp_path / "gone.db", "no file at"),
                       (tmp_path / "sports-test.db", "sports-test.db")):
        with pytest.raises(st.Refused, match=why):
            tr.read_copy(asked)
    empty = tmp_path / "empty.db"
    empty.write_bytes(b"")
    with pytest.raises(st.Refused, match="cannot be read"):
        tr.read_copy(empty)
    (tmp_path / "copy.db-wal").write_bytes(b"x")
    with pytest.raises(st.Refused, match="copy.db-wal beside it"):
        tr.read_copy(path)
    (tmp_path / "copy.db-wal").unlink()
    real, beside = tr.Copy, tmp_path / "copy.db-shm"
    for meanwhile in (lambda: beside.write_bytes(b""), lambda: path.open("ab").write(b"x")):
        monkeypatch.setattr(tr, "Copy", lambda s: (real(s), meanwhile())[0])
        with pytest.raises(st.Refused, match="changed while it was read"):
            tr.read_copy(path)
        beside.unlink(missing_ok=True)


def test_no_goalies_name_is_in_what_is_given_back(tonight):
    copy = tonight.copy()
    said = repr(copy.settle({"api_hockey": tonight.game_id}, "home", NAMES[ONE], START.replace(tzinfo=UTC),
                            (START - LATE).replace(tzinfo=UTC))) + repr(copy) + repr(copy.offered(
                                datetime(2027, 1, 1, tzinfo=UTC), datetime(2027, 3, 1, tzinfo=UTC)))
    assert not any(name.split(". ")[1] in said for name in NAMES.values())
