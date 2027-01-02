"""THE NHL PILOT'S INPUTS FROM sports.db (inferred-layer PR 2; addendum 634 items 2(d) and 2(f);
docs/specs/inferred-layer.md sections 1.3, 5 and 7.1). src/availability/inferred_nhl.py on a throwaway database that is
always read through readonly_scope() (mode=ro), as the reader reads the live one. The clubs are real names; every
goalie, id and game is invented.

Pins: what a Game holds; every cause a stored game is left out by, and which game it was; the refusals; the pool's two
clubs, season, time and counts; the landing projection never read; SELECTs alone; and Stored, the plug the commands
hand to the reader and the bench."""
import hashlib
import json
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

import migrate_availability_record as mig
import src.db.database as db
from src.availability import inferred_nhl as inh
from src.availability import record as rec
from src.db.schema import Competition, Match, MatchStatus, NHLGoalieAppearance, Sport, Team
from src.ingestion.score_orientation import MISMATCH, REVERSED, with_orientation_key
from src.private import inferred_text as it
from src.private import store as st

UTC = timezone.utc
START = datetime(2027, 1, 14, 0, 0)                    # 7 pm on January 13 in New York
NOW = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
FIRST, LAST = NOW, NOW + timedelta(hours=24)
HOME, AWAY, OTHER = "Toronto Maple Leafs", "Boston Bruins", "New York Rangers"
CLUB_IDS = {HOME: "71", AWAY: "72", OTHER: "73"}
PROJECTED = "P. Fernsworth"                            # planted as the landing page's projected starter, nowhere else


@pytest.fixture
def base(tmp_path, monkeypatch):
    """A throwaway sports.db in WAL mode, as the live file is, with the availability record's own migration run, the NHL
    competition and three clubs. Returns {club: its row id}."""
    path = tmp_path / "sports-test.db"
    engine = create_engine(f"sqlite:///{path}", future=True)
    monkeypatch.setattr(db, "_engine", engine)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=engine, autoflush=False, future=True,
                                                         expire_on_commit=False))
    monkeypatch.chdir(tmp_path)
    with engine.connect() as c:
        assert c.exec_driver_sql("PRAGMA journal_mode=WAL").scalar() == "wal"
    db.init_db()
    assert mig.main() == 0
    with db.session_scope() as s:
        comp = Competition(sport=Sport.NHL, code="NHL", name="National Hockey League", area="USA", type="LEAGUE")
        clubs = {n: Team(sport=Sport.NHL, name=n, external_ids={"api_hockey": i}) for n, i in CLUB_IDS.items()}
        s.add_all([comp, *clubs.values()])
        s.flush()
        ids = {n: t.id for n, t in clubs.items()}
    yield {**ids, "NHL": 1}
    engine.dispose()


def add(row) -> int:
    with db.session_scope() as s:
        s.add(row)
        s.flush()
        return row.id


def game(base, game_id="501", start=START, home=HOME, away=AWAY, status=MatchStatus.SCHEDULED, ids=None, **over) -> int:
    """One stored NHL match; `ids` is its external_ids where the plain {"api_hockey": game_id} will not do."""
    return add(Match(sport=Sport.NHL, competition_id=base["NHL"], utc_date=start, status=status,
                     home_team_id=base.get(home, home), away_team_id=base.get(away, away),
                     external_ids={"api_hockey": game_id} if ids is None else ids, **{"season": "2026", **over}))


def club(n) -> int:
    """One more club, for a test whose games must not be of one pair."""
    return add(Team(sport=Sport.NHL, name=f"Club {n}", external_ids={"api_hockey": f"8{n}"}))


_NHL_GAME = iter(range(2026020001, 2026029999))


def played(base, side, name, start=datetime(2027, 1, 5), home=HOME, away=AWAY, match_id=0) -> None:
    """One goalie's row in a finished game of these clubs; match_id=None leaves it unlinked."""
    n = next(_NHL_GAME)
    if match_id == 0:
        match_id = game(base, f"9{n}", start, home, away, MatchStatus.FINISHED)
    add(NHLGoalieAppearance(nhl_game_id=n, match_id=match_id, game_start=start, side=side, goalie_id=n,
                            goalie_name=name))


def between(first=FIRST, last=LAST):
    with db.readonly_scope() as s:
        return inh.games_between(s, first, last)


def stamp(start) -> str:
    return f"{start:%Y-%m-%dT%H:%M:%SZ}"


def counted(first=FIRST, last=LAST):
    """(the games, how many are left out by cause)."""
    games, left_out = between(first, last)
    return games, Counter(g.cause for g in left_out)


def by_id(game_id="501"):
    with db.readonly_scope() as s:
        return inh.game_by_id(s, game_id)


def pool(before=NOW, game_id="501"):
    with db.readonly_scope() as s:
        return inh.pool(s, inh.game_by_id(s, game_id), before)


@contextmanager
def statements():
    """Every statement any engine runs inside the block."""
    seen = []

    def note(_conn, _cursor, statement, *_rest):
        seen.append(statement)
    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield seen
    finally:
        event.remove(Engine, "before_cursor_execute", note)


# --- What a game holds ------------------------------------------------------

def test_a_game_holds_the_clubs_the_start_and_the_providers_ids(base):
    row_id = game(base, "501", ids={"api_hockey": "501", "kept": "as stored"})
    g = by_id()
    assert (g.key, g.home, g.away) == ("api_hockey:501", HOME, AWAY)
    assert (g.home_provider_id, g.away_provider_id) == ("71", "72")
    assert g.start == START.replace(tzinfo=UTC) and g.start.utcoffset() == timedelta(0)
    assert g.start_utc == "2027-01-14T00:00:00Z"
    assert g.provider_ids == {"api_hockey": "501"} and g.external_ids == {"api_hockey": "501", "kept": "as stored"}
    assert between() == ((g,), ())
    assert row_id not in vars(g).values()              # spec 1.3: never sports.db's own row id


@pytest.mark.parametrize("start,et", [
    (datetime(2027, 1, 14, 0, 0), date(2027, 1, 13)),              # 7 pm the evening before
    (datetime(2027, 1, 14, 4, 59), date(2027, 1, 13)),             # winter: midnight in New York is 05:00Z
    (datetime(2027, 1, 14, 5, 0), date(2027, 1, 14)),
    (datetime(2027, 4, 2, 3, 59), date(2027, 4, 1)),               # summer time: it is 04:00Z
    (datetime(2027, 4, 2, 4, 0), date(2027, 4, 2)),
    (datetime(2027, 3, 14, 4, 59), date(2027, 3, 13)),             # the clock goes forward on March 14
    (datetime(2027, 3, 15, 3, 59), date(2027, 3, 14)),
    (datetime(2027, 3, 15, 4, 0), date(2027, 3, 15)),
    (datetime(2026, 11, 1, 4, 0), date(2026, 11, 1)),              # and back on November 1
    (datetime(2026, 11, 2, 4, 59), date(2026, 11, 1)),
])
def test_the_date_is_the_us_eastern_one(base, start, et):
    game(base, start=start)
    assert by_id().date_et == et


def test_an_id_stored_as_a_number_is_text(base):
    game(base, ids={"api_hockey": 501})
    assert by_id(501) == by_id("501") == by_id(" 501 ")
    assert by_id().provider_ids == {"api_hockey": "501"} and by_id().key == "api_hockey:501"


# --- The games of a window --------------------------------------------------

def test_the_window_holds_both_its_ends_and_is_in_start_order(base):
    for i, start in (("1", LAST), ("7", FIRST), ("5", NOW + timedelta(hours=9)), ("3", NOW + timedelta(hours=9)),
                     ("8", FIRST - timedelta(seconds=1)), ("9", LAST + timedelta(seconds=1))):
        game(base, i, start.replace(tzinfo=None), home=club(i))
    games, left_out = between()
    assert [g.key for g in games] == ["api_hockey:7", "api_hockey:3", "api_hockey:5", "api_hockey:1"]
    assert not left_out


def test_a_window_given_in_another_zone_is_the_same_window(base):
    game(base)
    et = timezone(timedelta(hours=-5))
    assert between(FIRST.astimezone(et), LAST.astimezone(et)) == between()


def test_only_the_nhls_games_are_read(base):
    """A competition's code is its own only within its sport, so both are read."""
    other = add(Competition(sport=Sport.NFL, code="NHL", name="Another sport's", area="USA", type="LEAGUE"))
    cup = add(Competition(sport=Sport.NHL, code="CUP", name="Another hockey competition", area="USA", type="CUP"))
    add(Match(sport=Sport.NFL, competition_id=other, season="2026", utc_date=START, status=MatchStatus.SCHEDULED,
              home_team_id=base[HOME], away_team_id=base[AWAY], external_ids={"api_hockey": "501"}))
    add(Match(sport=Sport.NHL, competition_id=cup, season="2026", utc_date=START, status=MatchStatus.SCHEDULED,
              home_team_id=base[HOME], away_team_id=base[AWAY], external_ids={"api_hockey": "502"}))
    assert between() == ((), ())
    game(base)                                         # another sport's row with this id does not make it ambiguous
    assert [g.key for g in between()[0]] == ["api_hockey:501"]


def test_every_status_but_scheduled_is_left_out_and_counted(base):
    for n, status in enumerate(MatchStatus):
        game(base, str(n), status=status, home=club(n))
    games, left_out = counted()
    assert len(games) == 1
    assert left_out == {f"status {s.value}": 1 for s in MatchStatus if s is not MatchStatus.SCHEDULED}


def test_a_status_the_adapter_does_not_know_stays_in(base):
    """Law 4: an unmapped provider code is stored SCHEDULED, with the code beside it."""
    game(base, status_raw="XYZ")
    assert len(between()[0]) == 1 and by_id().key == "api_hockey:501"


@pytest.mark.parametrize("ids", [{}, {"api_hockey": None}, {"api_hockey": " "}, {"another": "501"},
                                 '{"api_hockey": "501"}', ["501"]])
def test_a_game_with_no_provider_id_is_left_out_and_counted(base, ids):
    game(base, ids=ids)
    assert between() == ((), (inh.LeftOut(None, stamp(START), inh.NO_GAME_ID),))


@pytest.mark.parametrize("ids", [None, '{"api_hockey": "9"}', ["9"], 9])
def test_ids_that_are_no_object_do_not_stop_the_read_of_another_game(base, ids):
    """Every stored row's id is read to find a shared one, so one odd row of an old season would otherwise stop all."""
    old = game(base, "9", start=datetime(2024, 1, 5), status=MatchStatus.FINISHED)
    with db.session_scope() as s:
        s.execute(text("UPDATE matches SET external_ids = :v WHERE id = :n"), {"v": json.dumps(ids), "n": old})
    game(base)
    assert [g.key for g in between()[0]] == ["api_hockey:501"] and by_id().key == "api_hockey:501"


def test_a_game_whose_club_has_no_provider_id_or_no_row_is_left_out_and_counted(base):
    bare = add(Team(sport=Sport.NHL, name="A club with no id", external_ids={}))
    game(base, "1", home=bare)
    game(base, "2", away=bare)
    game(base, "3", home=987654)                       # no such team: an inner join would drop the game unseen
    assert counted() == ((), {inh.NO_CLUB_ID: 3})
    with pytest.raises(st.Refused, match=inh.NO_CLUB_ID):
        by_id("3")


def test_two_stored_rows_with_one_id_name_no_game(base):
    game(base, "501")
    game(base, "501", home=OTHER)
    game(base, "502", away=OTHER)
    games, left_out = counted()
    assert [g.key for g in games] == ["api_hockey:502"] and left_out == {inh.SHARED_ID: 2}
    with pytest.raises(st.Refused, match=inh.SHARED_ID):
        by_id("501")


def test_an_id_used_again_in_another_season_is_never_the_wrong_seasons_game(base):
    """#902: a provider reused its ids across seasons. The other row is far outside the window and is still seen."""
    game(base, "501", start=datetime(2025, 3, 1), status=MatchStatus.FINISHED, season="2024")
    game(base, "501")                                  # the old row is the first found: its status is not the cause
    assert counted() == ((), {inh.SHARED_ID: 1})
    with pytest.raises(st.Refused, match=inh.SHARED_ID):
        by_id("501")


@pytest.mark.parametrize("over", [{}, {"home": AWAY, "away": HOME}, {"status": MatchStatus.FINISHED},
                                  {"status": MatchStatus.LIVE}, {"start": START - timedelta(hours=12)}, {"ids": {}}])
def test_two_stored_rows_of_one_pair_at_one_time_are_one_game_and_neither_is_read(base, over):
    """match_dedupe.py's duplicate pair: a college resync that missed re-keyed ids left such pairs."""
    game(base, "501")
    game(base, "777", **{"start": START + timedelta(hours=12), **over})
    games, left_out = counted()
    assert games == () and left_out[inh.TWO_ROWS] >= 1
    with pytest.raises(st.Refused, match=inh.TWO_ROWS):
        by_id("501")


def test_a_pair_that_meets_again_or_whose_other_row_is_off_is_read(base):
    """A moved game is the case: its old row is postponed or retired and the new one, under another id, is played."""
    game(base, "501")
    game(base, "600", start=START + timedelta(hours=12, seconds=1), home=AWAY, away=HOME)
    game(base, "601", away=OTHER)                      # one club in common is not the pair
    for n, off in enumerate((MatchStatus.POSTPONED, MatchStatus.CANCELLED, MatchStatus.STALE_ORPHAN)):
        game(base, f"70{n}", status=off)
    assert [g.key for g in between()[0]] == ["api_hockey:501", "api_hockey:601", "api_hockey:600"]
    assert by_id("501").key == "api_hockey:501"


@pytest.mark.parametrize("mark", [REVERSED, MISMATCH])
def test_a_game_the_provider_lists_with_other_sides_is_left_out_and_counted(base, mark):
    """The mark is written by the sync's own writer, so its key and its words are the real ones."""
    game(base, ids=with_orientation_key({"api_hockey": "501"}, mark))
    assert counted() == ((), {inh.SIDES_UNCONFIRMED: 1})
    with pytest.raises(st.Refused, match=inh.SIDES_UNCONFIRMED):
        by_id("501")


def test_each_game_left_out_is_named_once_by_the_first_cause(base):
    game(base, status=MatchStatus.POSTPONED, ids=with_orientation_key({}, MISMATCH), home=987654)
    assert between() == ((), (inh.LeftOut(None, stamp(START), "status postponed"),))


def test_the_games_left_out_are_named_with_their_starts_in_start_order(base):
    """The pilot's report counts the game-sides offered (634 item 4(h)): the status or the mark a game was left out for
    may have changed by then, so the run says which game it was."""
    game(base, "502", start=START + timedelta(hours=1), status=MatchStatus.LIVE, away=OTHER)
    game(base, "501", ids=with_orientation_key({"api_hockey": "501"}, MISMATCH))
    assert between()[1] == (
        inh.LeftOut("api_hockey:501", stamp(START), inh.SIDES_UNCONFIRMED),
        inh.LeftOut("api_hockey:502", stamp(START + timedelta(hours=1)), "status live"))


def test_a_game_asked_for_by_id_is_refused_when_absent_or_not_to_be_played(base):
    with pytest.raises(st.Refused, match="no stored NHL game holds the api_hockey id '501'"):
        by_id("501")
    with pytest.raises(st.Refused):                    # a match stored with no id is not found by a blank one
        game(base, ids={})
        by_id("")
    game(base, "502", status=MatchStatus.CANCELLED)
    with pytest.raises(st.Refused, match="status cancelled"):
        by_id("502")


def test_a_time_with_no_offset_is_refused(base):
    game(base)
    naive = NOW.replace(tzinfo=None)
    for call in (lambda: between(naive, LAST), lambda: between(FIRST, naive), lambda: pool(before=naive),
                 lambda: between("2027-01-13T15:00:00Z", LAST)):
        with pytest.raises(st.Refused, match="offset"):
            call()


# --- The pool ---------------------------------------------------------------

def test_the_pool_is_both_clubs_goalies_by_side_whatever_club_they_met(base):
    game(base)
    played(base, "home", "A. Homeside", home=HOME, away=OTHER)
    played(base, "away", "B. Roadside", home=OTHER, away=HOME)
    played(base, "away", "C. Visitor", home=OTHER, away=AWAY)
    played(base, "home", "D. Stranger", home=OTHER, away=HOME)                    # the other club's own goalie
    played(base, "away", "E. Stranger", home=AWAY, away=OTHER)
    got = pool()
    assert got.names == ("A. Homeside", "B. Roadside", "C. Visitor") and not got.left_out


def test_a_pool_name_is_there_once_and_as_stored(base):
    game(base)
    for start in (datetime(2026, 11, 1), datetime(2026, 12, 1)):
        played(base, "home", "Å. Bjørkvåg", start)
    played(base, "away", "Å. Bjørkvåg")                                           # traded between the two clubs
    assert pool().names == ("Å. Bjørkvåg",)


def test_the_pool_holds_only_games_that_started_before(base):
    game(base)
    played(base, "home", "A. Before", NOW.replace(tzinfo=None) - timedelta(seconds=1), away=OTHER)
    played(base, "home", "B. Then", NOW.replace(tzinfo=None), away=OTHER)
    played(base, "home", "C. Later", START, away=OTHER)
    assert pool().names == ("A. Before",)


def test_the_season_is_read_from_the_starts_never_from_the_stored_season(base):
    """Spec 7.1: nhl_goalies.season_label, 1 July to 30 June."""
    game(base, season="1999")
    played(base, "home", "A. First", datetime(2026, 7, 1))
    played(base, "home", "B. Lastyear", datetime(2026, 6, 30, 23, 59))
    played(base, "home", "C. Longago", datetime(2025, 1, 5))
    assert pool().names == ("A. First",)


def test_the_last_day_of_a_season_still_sees_its_first(base):
    game(base, start=datetime(2028, 6, 30, 23, 0))     # a season with a 29 February in it: the longest there is
    played(base, "home", "A. First", datetime(2027, 7, 1))
    assert pool(before=datetime(2028, 6, 30, 12, 0, tzinfo=UTC)).names == ("A. First",)


def test_a_row_that_cannot_be_placed_or_named_is_left_out_and_counted(base):
    game(base)
    played(base, "home", "A. Kept")
    played(base, "home", None)
    played(base, "away", "  ")
    played(base, "home", None, home=OTHER)                                        # not these clubs' row at all
    played(base, "home", "B. Unlinked", match_id=None)
    played(base, "home", "C. Dangling", match_id=987654)
    played(base, "home", "D. Clubless", home=add(Team(sport=Sport.NHL, name="A club with no id", external_ids={})))
    played(base, "home", "E. Lastseason", datetime(2026, 3, 1), match_id=None)
    got = pool()
    assert got.names == ("A. Kept",) and got.left_out == {inh.NO_CLUB: 3, inh.NO_NAME: 2}


def test_a_club_with_no_game_yet_has_an_empty_pool(base):
    game(base)
    assert pool() == inh.Pool((), {})


def test_no_goalies_name_is_in_the_pools_repr(base):
    game(base)
    played(base, "home", "Q. Zebrowitz")
    assert "Zebrowitz" not in repr(pool()) and pool().names == ("Q. Zebrowitz",)


def test_the_landing_projection_never_comes_back(base):
    """634 item 2(f): "the landing projection kept out of the model's inputs". One is stored for this very game, by the
    record's own writer, and nothing this module returns holds it, nor does it read a table that does."""
    match_id = game(base)
    played(base, "home", "A. Played")
    r = rec.write_observation(
        {"sport": Sport.NHL, "source": "nhl_api_landing", "endpoint": "https://example.test/landing",
         "status": "complete", "fetched_at": NOW.replace(tzinfo=None) - timedelta(hours=1), "match_id": match_id},
        [{"kind": "projected_starter", "source_player_id": "8470001", "player_name": PROJECTED,
          "team_id": base[HOME], "match_id": match_id, "attrs": {"side": "home", "source_match_id": "2026020650"}}])
    assert r.written and r.assertions == 1
    with statements() as seen:
        got = [between(), by_id(), pool(), pool().names]
    assert PROJECTED not in str(got) and "8470001" not in str(got) and pool().names == ("A. Played",)
    assert seen and not any("availability" in s for s in seen)


# --- Read only --------------------------------------------------------------

def test_everything_works_on_a_read_only_session_and_writes_nothing(base, tmp_path):
    game(base)
    played(base, "home", "A. Played")
    path = tmp_path / "sports-test.db"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    with statements() as seen:
        with db.readonly_scope() as s:
            with pytest.raises(OperationalError, match="readonly"):               # the session really is mode=ro
                s.execute(text("DELETE FROM matches"))
            s.rollback()
            seen.clear()
            g = inh.game_by_id(s, "501")
            assert inh.games_between(s, FIRST, LAST) == ((g,), ())
            assert inh.pool(s, g, NOW).names == ("A. Played",)
            assert not s.new and not s.dirty
    assert len(seen) == 3 and all(x.lstrip().upper().startswith("SELECT") for x in seen)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


# --- What the trim is handed ------------------------------------------------

def test_the_trim_takes_a_game_and_its_pool_as_they_are(base):
    game(base)
    played(base, "home", "T. Quillfeather")
    g, goalies = by_id(), pool()
    page = ["Quillfeather led the club off the ice.", "The Bruins visit Toronto on January 13.",
            "The Bruins visit Toronto on January 14.", "The rink has new boards."]
    kept = it.trim(page, g.home, g.away, goalies.names, g.date_et)
    assert kept.arms == {"pool": 1, "clubs_and_date": 1} and kept.dropped_other == 2


# --- The plug the commands hand to the reader and the bench ------------------

def test_the_plug_asks_the_same_questions_each_on_a_read_only_session_of_its_own(base, monkeypatch):
    game(base)
    played(base, "home", "A. Played")
    played(base, "away", "B. Later", datetime(2027, 1, 13, 18, 0), home=OTHER)    # after NOW, and before the game
    real, opened = db.readonly_scope, []

    @contextmanager
    def counted():
        opened.append("open")
        with real() as s:
            yield s
        opened.append("closed")
    monkeypatch.setattr(inh, "readonly_scope", counted)
    stored = inh.Stored()
    g = stored.game_by_id("501")
    assert g == by_id() and stored.games_between(FIRST, LAST) == between() and stored.pool(g, NOW) == pool()
    assert pool().names == ("A. Played",)
    assert opened == ["open", "closed"] * 3            # none is left open while a page is fetched or a call is made


def test_the_plugs_element_and_prompt_are_the_pilots():
    """634 item 4(a) names the element; the prompt is the one the repo ships, and it loads."""
    from src.private import request as rq
    assert inh.Stored.element == "nhl_starting_goalie"
    assert rq.load_prompt(inh.Stored.prompt_file).version == "1"


def test_the_plug_refuses_a_missing_database_and_makes_none(tmp_path, monkeypatch):
    path = tmp_path / "none" / "sports.db"
    engine = create_engine(f"sqlite:///{path}", future=True)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=engine))
    with pytest.raises(st.Refused, match="^no DB file at"):
        inh.Stored().game_by_id("501")
    assert not path.parent.exists()


def test_a_refusal_of_the_plug_is_the_modules_own(base):
    with pytest.raises(st.Refused, match="no stored NHL game holds the api_hockey id '501'"):
        inh.Stored().game_by_id("501")
