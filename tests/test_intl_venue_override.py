"""THE RULED VENUE TABLE (ARCHITECT 2026-11-23, addendum 480 item 1; 160 item 2's keyed override; rebuilt by 841 item
5(c); #1055, #276, #220). Each database here is a throwaway file of its own. Every venue id but the two ruled lines' is
invented, and so are the countries and the grounds (841 item 5(c): "its tests use invented ids").

480 item 1: "(a) THE CORRECTED FLAGS COME FROM A RULED TABLE IN THE REPOSITORY [...] (b) WHERE NO LINE EXISTS the stored
country stands, on one condition: the by-id answer names the same country. [...] (d) An id that names different grounds
under different countries [...] is UNKNOWN unless a line of mine rules it; venue 0, and any stored id that is not a
provider id, is UNKNOWN. [...] (e) No line is ever written from a score, a market price or a model's figure. The table
changes only by an addendum that names the line."
"""
import inspect
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from src.ingestion import intl_venues as iv

R = iv.NEUTRAL_V3_RULE
CLOCK = datetime(2091, 3, 1, 12)          # the run's clock: _world's games are played by then, FUTURE is to come
FUTURE = datetime(2091, 6, 1, 18)
LINES = [{"venue_id": 990001, "country": "Alba", "addendum": 901, "ruled": "2091-01-08", "basis": "ruled by name and "
          "city"},
         {"venue_id": 990002, "country": "UNKNOWN", "addendum": 901, "ruled": "2091-01-08", "basis": "name and city do "
          "not settle it"}]


@pytest.fixture(autouse=True)
def no_real_provider(monkeypatch):
    """857 item 1(f): no test here can build the provider's adapter, whatever keys the machine holds."""
    from src.adapters.api_football import APIFootballAdapter
    monkeypatch.setattr(APIFootballAdapter, "__init__", lambda self, *a, **k: pytest.fail("the real adapter was built"))


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db

    eng = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                         expire_on_commit=False))
    db.init_db()
    yield tmp_path / "fresh.db"
    eng.dispose()


@pytest.fixture
def table(tmp_path, monkeypatch):
    """A table of invented lines in place of the repo's; call it to write other lines."""
    path = tmp_path / "lines.json"

    def write(lines):
        path.write_text(json.dumps({"lines": lines}))
    write(LINES)
    monkeypatch.setattr(iv, "LINES_PATH", path)
    return write


def _world(rows, code="UNL", season="2091", first=980_000):
    """rows: key -> (home country, venue id, stored venue country, stored neutral_v3, rule) or, with a sixth value, its
    kickoff. A row whose stored rule is None gets no intl_match_venue row: the ingest creates it."""
    from src.db.database import session_scope
    from src.db.schema import Competition, IntlMatchVenue, Match, MatchStatus, Sport, Team
    ids = {}
    with session_scope() as s:
        comp = Competition(sport=Sport.SOCCER, code=code, name=code, area="I", type="INTL")
        s.add(comp)
        teams = {x.area: x for x in s.execute(select(Team)).scalars()}

        def team(area, name):
            if area not in teams:
                teams[area] = Team(sport=Sport.SOCCER, name=name, area=area)
                s.add(teams[area])
            s.flush()
        team("Visitors", "Visitors")
        away = teams["Visitors"]
        for i, (key, (home, vid, vc, flag, rule, *kickoff)) in enumerate(rows.items()):
            team(home, f"{home} XI")
            m = Match(sport=Sport.SOCCER, competition_id=comp.id, season=season, status=MatchStatus.SCHEDULED,
                      utc_date=kickoff[0] if kickoff else datetime(2091, 2, 1 + i, 18), home_team_id=teams[home].id,
                      away_team_id=away.id, external_ids={"api_football": str(first + i)})
            s.add(m)
            s.flush()
            ids[key] = m.id
            if rule is not None:
                s.add(IntlMatchVenue(match_id=m.id, venue_id=vid, venue_country=vc, home_country=home, neutral_v3=flag,
                                     rule=rule, derived_at=datetime(2091, 1, 1)))
    return ids


def _stored(ids):
    """key -> (neutral_v3, stored venue country, rule)"""
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue
    with session_scope() as s:
        got = {r.match_id: (r.neutral_v3, r.venue_country, r.rule) for r in s.execute(select(IntlMatchVenue)).scalars()}
    return {k: got.get(v) for k, v in ids.items()}


def _flags(ids):
    return {k: v and v[0] for k, v in _stored(ids).items()}


def _stamps(ids):
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue
    with session_scope() as s:
        return {k: s.get(IntlMatchVenue, v).derived_at for k, v in ids.items()}


def _v(vid, country, name="Ground", city="Town"):
    return {"id": vid, "name": name, "city": city, "country": country}


def _saves(tmp_path, venues: dict, countries: dict, by_id: dict | None = None):
    """The saved /fixtures answer (_world's i-th game at the i-th venue), the saved /venues?country answers and the kept
    by-id answers (id -> the country it names, None for an id not served, or a whole payload)."""
    save, vd = tmp_path / "save", tmp_path / "venues"
    save.mkdir(exist_ok=True)
    (vd / "by_id").mkdir(parents=True, exist_ok=True)
    (save / "fixtures_1.json").write_text(json.dumps({"response": [
        {"fixture": {"id": 980_000 + i, "venue": {"id": vid}}} for i, vid in enumerate(venues.values())]}))
    for country, served in countries.items():
        (vd / f"venues_{iv._slug(country)}.json").write_text(json.dumps({"response": served}))
    for vid, c in (by_id or {}).items():
        payload = c if isinstance(c, dict) else {"response": [_v(vid, c)] if c else []}
        (vd / "by_id" / f"venue_id_{vid}.json").write_text(json.dumps(payload))
    return str(save), str(vd)


class Provider:
    """Answers /venues?id from a dict (id -> country, or an exception to raise); any other call fails the test."""

    def __init__(self, by_id=None):
        self.by_id, self.asked = by_id or {}, []

    def _get(self, path, params):
        assert path == "venues" and set(params) == {"id"}, (path, params)
        self.asked.append(params["id"])
        c = self.by_id[params["id"]]
        if isinstance(c, Exception):
            raise c
        return {"response": [_v(params["id"], c)] if c else []}


# ---- the table ---------------------------------------------------------------------------------------------------

def test_the_repos_table_holds_the_two_ruled_lines_and_no_other():
    """841 item 5(c): "holding the two lines that stand and no other"; 480 item 1(c): "Each line says the country and its
    basis"; 1(e), in the file's own words."""
    raw = json.loads(iv.LINES_PATH.read_text())
    assert raw == {
        "ruling": iv.TABLE_RULING,
        "changes": "The table changes only by an addendum that names the line (480 item 1(e)). No line is ever written "
                   "from a score, a market price or a model's figure.",
        "lines": [{"venue_id": 2618, "country": "Andorra", "addendum": 160, "ruled": "2026-10-23", "basis":
                   "Andorra's national stadium; the provider's own answer by id names Andorra (addendum 428 item 2(a))"},
                  {"venue_id": 3989, "country": "Spain", "addendum": 428, "ruled": "2026-11-19", "basis":
                   "the provider's own answer by id names Spain; seven nations are listed at home at the one ground "
                   "(addendum 428 item 2(c))"}]}
    assert list(iv.load_lines().values()) == raw["lines"]


@pytest.mark.parametrize("change, why", [
    ({"venue_id": 0}, "is not a provider id"), ({"venue_id": -3}, "is not a provider id"),
    ({"venue_id": "990003"}, "is not a provider id"), ({"venue_id": True}, "is not a provider id"),
    ({"venue_id": 990001}, "has a line already"), ({"country": ""}, "one line of text"),
    ({"country": None}, "one line of text"), ({"country": "unknown"}, "an unknown ground is written UNKNOWN"),
    ({"basis": " "}, "one line of text"), ({"basis": "a\nb"}, "one line of text"),
    ({"addendum": 0}, "addendum's number"),
    ({"addendum": "901"}, "addendum's number"), ({"ruled": "08/01/2091"}, "is not a date"), ({"score": "1-0"}, "keys"),
])
def test_a_line_that_is_not_one_is_refused_with_its_place_and_nothing_is_read(table, change, why):
    table([LINES[0], {**LINES[1], "venue_id": 990003, **change}])
    with pytest.raises(iv.VenueError, match="line 2: .*" + why):
        iv.load_lines()


@pytest.mark.parametrize("key", sorted(LINES[0]))
def test_a_line_without_one_of_its_keys_is_refused(table, key):
    """480 item 1(c): "Each line says the country and its basis"; 1(e): "only by an addendum that names the line"."""
    table([LINES[0], {k: v for k, v in LINES[1].items() if k != key}])
    with pytest.raises(iv.VenueError, match="line 2: its keys are not addendum, basis, country, ruled, venue_id"):
        iv.load_lines()


@pytest.mark.parametrize("text", ["", "{", "[]", '{"line": []}'])
def test_a_table_that_cannot_be_read_is_refused(tmp_path, text):
    p = tmp_path / "t.json"
    p.write_text(text)
    with pytest.raises(iv.VenueError, match="REFUSED: the ruled venue table t.json"):
        iv.load_lines(p)
    with pytest.raises(iv.VenueError, match="REFUSED"):
        iv.load_lines(tmp_path / "missing.json")


# ---- the derivation ----------------------------------------------------------------------------------------------

def _src(answers=None, grounds=None, lines=LINES):
    return iv.Sources({o["venue_id"]: {**o, "country": None if o["country"] == "UNKNOWN" else o["country"]} for o in
                       lines}, {v: c if isinstance(c, dict) else {"response": [_v(v, c)] if c else []}
                                for v, c in (answers or {}).items()}, grounds or {})


@pytest.mark.parametrize("vid, stored, answers, grounds, flag_at_alba, why", [
    # a line decides whatever the provider says, and says UNKNOWN too
    (990001, "Borduria", {990001: "Borduria"}, {990001: ["x"]}, False, iv.LINE),
    (990001, None, {}, {}, False, iv.LINE),
    (990002, "Alba", {990002: "Alba"}, {}, None, iv.LINE),
    # no line: the two answers agree, whatever the country
    (990010, "Alba", {990010: "ÁLBA"}, {}, False, iv.AGREES),
    (990010, "Borduria", {990010: "Borduria"}, {}, True, iv.AGREES),
    # no line: the condition fails
    (990010, "Alba", {990010: "Borduria"}, {}, None, iv.OTHER),
    (990010, "Alba", {990010: None}, {}, None, "not served by id"),
    (990010, "Alba", {990010: {"errors": {"id": "The Id field cannot be this."}, "response": []}}, {}, None,
     "refused by id"),
    (990010, "Alba", {990010: {"response": [_v(990010, None)]}}, {}, None, "served by id without a country"),
    (990010, "Alba", {990010: {"response": [_v(990010, "Alba"), _v(990010, "Borduria")]}}, {}, None,
     "served by id under more than one country"),
    (990010, "Alba", {990010: {"response": [_v(990011, "Alba")]}}, {}, None, "not served by id"),    # another id's row
    (990010, "Alba", {}, {}, None, iv.NOT_ASKED),
    # (d): different grounds before the by-id answer; venue 0 and any id that is not the provider's
    (990010, "Alba", {990010: "Alba"}, {990010: ["x"]}, None, iv.TWO_GROUNDS),
    (0, "Alba", {0: "Alba"}, {}, None, iv.NOT_ID),
    (-7, "Alba", {}, {}, None, iv.NOT_ID),
    # no country stored: unknown as it always was, with nothing to ask
    (0, None, {}, {}, None, iv.NO_COUNTRY),
    (990010, None, {990010: "Alba"}, {}, None, iv.NO_COUNTRY),
    (None, None, {}, {}, None, iv.NO_COUNTRY),
    (None, "Alba", {}, {}, None, iv.NO_COUNTRY),      # 857 item 1(f): a null id, whatever country stands by it
])
def test_480_the_flag_of_one_row(vid, stored, answers, grounds, flag_at_alba, why):
    flag, rule, basis = iv.derive(vid, stored, "Alba", _src(answers, grounds))
    assert (flag, basis) == (flag_at_alba, why)
    if why in (iv.AGREES, iv.NO_COUNTRY):
        assert rule == R                                                      # nothing changed: the rule text neither
    else:
        assert rule.startswith(f"{R} · {iv.RULED_TAG}: venue {vid} ") and len(rule) <= 512       # the column's width
        assert ("-> Alba (addendum 901, ruled 2091-01-08)" in rule or "-> UNKNOWN (addendum 901" in rule
                if why == iv.LINE else f"unknown, no line ({why}; 480 item 1)" in rule)
    assert iv.derive(vid, stored, None, _src(answers, grounds))[0] is None     # an unknown home country: unknown


def test_a_third_nations_game_at_a_ruled_ground_is_neutral():
    assert iv.derive(990001, "Borduria", "Borduria", _src())[0] is True
    assert iv.provider_flag("Borduria", "Borduria") is False


@pytest.mark.parametrize("a, b, differ", [
    (_v(990020, "Alba"), _v(990020, "Borduria"), False),                                  # one ground, two lists
    (_v(990020, "Alba", city="Tówn"), _v(990020, "Borduria", city="town"), False),
    (_v(990020, "Alba", city="Town"), _v(990020, "Borduria", city="Port"), True),
    (_v(990020, "Alba", name="North"), _v(990020, "Borduria", name="South"), True),       # one city's name, two grounds
    (_v(990020, "Alba", city=None), _v(990020, "Borduria"), False),                         # the name alone tells
    (_v(990020, "Alba", name=None, city=None), _v(990020, "Borduria"), True),               # nothing tells: law 4
    (_v(990020, "Alba", city="Town"), _v(990020, "Alba", city="Port"), False),            # one country: not (d)'s case
])
def test_480_d_different_grounds_under_different_countries(tmp_path, a, b, differ):
    _, vd = _saves(tmp_path, {}, {"Alba": [a, _v(990021, "Alba")], "Borduria": [b]})
    assert set(iv.two_grounds(iv.saved_grounds(vd))) == ({990020} if differ else set())


def test_saved_grounds_says_when_no_country_answer_was_read_and_refuses_one_it_cannot_read(tmp_path):
    assert iv.saved_grounds(None) is None and iv.saved_grounds(tmp_path) is None and iv.two_grounds(None) is None
    _saves(tmp_path, {}, {}, {990020: "Alba"})
    assert iv.saved_grounds(tmp_path / "venues") is None                       # a by-id answer is no country answer
    (tmp_path / "venues" / "venues_alba.json").write_text("{")
    with pytest.raises(iv.VenueError, match="REFUSED: the saved answer .*venues_alba.json"):
        iv.saved_grounds(tmp_path / "venues")
    unread = []
    assert iv.saved_grounds(tmp_path / "venues", unread) == {} and unread == ["venues_alba.json"]


# ---- the daily ingest --------------------------------------------------------------------------------------------

def _sync(save, vd, client=None, now=CLOCK, **k):
    return iv.sync(save, venues_dir=vd, client=client or Provider(), now=now, **k)


def _counts(r):
    """The counts of one run that are not zero."""
    assert tuple(r["table"]) == iv.TABLE_COUNTS
    return {k: n for k, n in r["table"].items() if n}


def _asked(r):
    return {k: r["by_id"][k] for k in ("calls", "kept", "not_asked", "stopped")}


COUNTRIES = {"Alba": [_v(990010, "Alba"), _v(990001, "Alba"), _v(990002, "Alba"), _v(990011, "Alba"),
                      _v(990030, "Alba", city="Town")],
             "Borduria": [_v(990001, "Borduria"), _v(990012, "Borduria"), _v(990030, "Borduria", city="Port")]}


def test_431_a_game_to_come_and_a_new_row_are_derived_at_once_and_their_grounds_asked_once(fresh_db, tmp_path, table):
    """480 item 1(b) for a ground first seen: one call by id, kept, replayed on the next run. 431 item 2(c): a game to
    come takes the table at once, whatever its stored rule."""
    rows = {"line": ("Alba", 990001, "Borduria", True, R, FUTURE), "agrees": ("Alba", 990010, "Alba", False, R, FUTURE),
            "other": ("Alba", 990011, "Alba", False, R, FUTURE), "new, played": ("Borduria", 990012, None, None, None),
            "grounds": ("Alba", 990030, None, None, None, FUTURE), "no venue": ("Alba", None, None, None, None, FUTURE),
            "unserved": ("Alba", 990099, None, None, None, FUTURE), "zero": ("Alba", 0, None, None, None, FUTURE),
            "new": ("Alba", 990010, None, None, None, FUTURE)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, COUNTRIES)
    p = Provider({990010: "Alba", 990011: "Borduria", 990012: "Borduria"})
    r = _sync(save, vd, p)
    assert p.asked == [990010, 990011, 990012]                 # a line, (d), no id and no country need no answer
    assert not list(Path(vd).rglob("*.part"))
    assert _flags(ids) == {"line": False, "agrees": False, "other": None, "new, played": False, "grounds": None,
                           "no venue": None, "unserved": None, "zero": None, "new": False}
    got = _stored(ids)
    assert got["line"][1] == "Borduria" and "venue 990001 -> Alba" in got["line"][2]   # the provider's country is kept
    assert got["agrees"][2] == got["no venue"][2] == got["zero"][2] == R
    assert iv.OTHER in got["other"][2] and iv.TWO_GROUNDS in got["grounds"][2]
    assert _asked(r) == {"calls": 3, "kept": 0, "not_asked": 0, "stopped": None}
    assert _counts(r) == {"to_come": 2, "finished": 1}
    assert r["finished"] == [(ids["new, played"], "no row", "home")]           # 857 item 1(b): "a new row" too, once played
    stamps, again = _stamps(ids), _sync(save, vd)                              # a provider that would refuse any call
    assert _asked(again) == {"calls": 0, "kept": 3, "not_asked": 0, "stopped": None} and _counts(again) == {}
    assert _stored(ids) == got and _stamps(ids) == stamps                      # derived_at moves only with the row


def test_160_a_played_rows_flag_moves_by_apply_alone_and_the_daily_run_never_puts_it_back(fresh_db, tmp_path, table):
    rows = {"line": ("Alba", 990001, "Borduria", True, R), "visitor": ("Borduria", 990001, "Borduria", False, R),
            "unknown": ("Alba", 990002, "Alba", False, R), "other": ("Alba", 990011, "Alba", False, R),
            "agrees": ("Alba", 990010, "Alba", False, R), "not asked": ("Borduria", 990012, "Borduria", False, R)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, COUNTRIES, {990010: "Alba", 990011: "Borduria"})
    before, stamps = _stored(ids), _stamps(ids)
    p = Provider({990012: "Borduria"})
    r = _sync(save, vd, p)
    assert p.asked == [] and r["by_id"]["calls"] == 0                          # it asks nothing for a played game
    assert _stored(ids) == before and _stamps(ids) == stamps
    assert _counts(r) == {"played_pending": 4, "played_not_asked": 1}
    with pytest.raises(iv.OverrideRefused, match="1 venue ids have no line and no by-id answer kept") as e:
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert len(e.value.result["flag_changed"]) == 4 and _stored(ids) == before
    _saves(tmp_path, {k: r[1] for k, r in rows.items()}, {}, {990012: "Borduria"})      # intl-venue-by-id keeps it
    done = iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert done["applied"] and {x["match_id"] for x in done["flag_changed"]} == {
        ids[k] for k in ("line", "visitor", "unknown", "other")}
    applied, moved = _stored(ids), _stamps(ids)
    assert _flags(ids) == {"line": False, "visitor": True, "unknown": None, "other": None, "agrees": False,
                           "not asked": False}
    assert applied["line"][1] == "Borduria"                                    # as served; derived as ruled
    assert {k for k in ids if moved[k] != stamps[k]} == {"line", "visitor", "unknown", "other"}
    r = _sync(save, vd)
    assert _counts(r) == {}
    assert _stored(ids) == applied and _stamps(ids) == moved
    dry = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert dry["flag_changed"] == [] and dry["rule_only"] == 0 and dry["unchanged"] == 6


@pytest.mark.parametrize("change", ["the line goes", "the line says another country", "the game moves off the ground"])
def test_431_after_apply_a_change_waits_for_the_next_apply_when_played_and_is_taken_at_once_when_to_come(
        fresh_db, tmp_path, table, change):
    rows = {"played": ("Alba", 990001, "Borduria", True, R), "to come": ("Alba", 990001, "Borduria", True, R, FUTURE),
            "beside": ("Borduria", 990012, "Borduria", False, R)}               # its home country's answer is read
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, COUNTRIES, {990001: "Borduria", 990012: "Borduria"})
    iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    applied = _stored(ids)
    assert _flags(ids) == {"played": False, "to come": False, "beside": False}
    if change == "the line goes":
        table([LINES[1]])
    elif change == "the line says another country":
        table([{**LINES[0], "country": "Borduria", "addendum": 902}, LINES[1]])
    else:
        _saves(tmp_path, {k: 990012 for k in rows}, {})
    r = _sync(save, vd)
    got = _stored(ids)
    assert (got["played"][0], got["played"][2]) == (applied["played"][0], applied["played"][2])
    # with no line, two lists name one ground and both answers name Borduria; the other ground is Borduria's too
    assert got["to come"][0] is True
    assert _counts(r) == {"to_come": 1, "played_pending": 1}
    dry = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert [(x["match_id"], x["before"], x["after"]) for x in dry["flag_changed"]] == [(ids["played"], False, True)]


def test_a_later_run_that_asked_other_countries_never_changes_a_stored_country_or_a_played_flag(fresh_db, tmp_path,
                                                                                               table):
    """433 item 2(a): a ground stands under every country that lists it, and a run reads the answers of its own home
    countries alone. The row keeps the country it was stored with: a second list, or none, is no news about it."""
    rows = {"played": ("Alba", 990010, "Alba", False, R), "to come": ("Alba", 990010, "Alba", False, R, FUTURE),
            "elsewhere": ("Alba", 990013, "Syldavia", True, R), "borduria": ("Borduria", 990012, "Borduria", False, R)}
    ids = _world(rows)
    two_lists = {"Alba": [_v(990010, "Alba")], "Borduria": [_v(990010, "Borduria"), _v(990012, "Borduria")]}
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, two_lists,
                      {990010: "Alba", 990012: "Borduria", 990013: "Syldavia"})
    before = _stored(ids)
    r = _sync(save, vd)
    assert _stored(ids) == before and _counts(r) == {}


def test_two_rows_of_one_ground_stored_under_two_countries_keep_their_own(fresh_db, tmp_path, table):
    """What the ingest before this one could store: each row's own country is what the condition reads."""
    ids = _world({"a": ("Alba", 990020, "Alba", False, R), "b": ("Alba", 990020, "Borduria", None, R)})
    save, vd = _saves(tmp_path, dict.fromkeys(ids, 990020), BOTH, {990020: "Alba"})
    _sync(save, vd)
    assert [_stored(ids)[k][1] for k in "ab"] == ["Alba", "Borduria"]
    r = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert (r["unchanged"], r["rule_only"], list(r["fails"])) == (1, 1, [990020])


def test_a_home_country_that_changes_is_stored_and_a_played_flag_still_waits(fresh_db, tmp_path, table):
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue, Match, Team
    ids = _world({"played": ("Alba", 990010, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"played": 990010}, COUNTRIES, {990010: "Alba"})
    with session_scope() as s:
        s.get(Team, s.get(Match, ids["played"]).home_team_id).area = "Borduria"
    assert _counts(_sync(save, vd)) == {"played_pending": 1} and _flags(ids) == {"played": False}
    with session_scope() as s:
        assert s.get(IntlMatchVenue, ids["played"]).home_country == "Borduria"


def test_a_played_known_flag_that_would_move_with_no_line_in_play_waits_for_apply_too(fresh_db, tmp_path, table):
    """The provider names another ground for a game already played: both grounds plain, both answers agreeing."""
    ids = _world({"moved": ("Alba", 990010, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"moved": 990012}, {"Alba": [_v(990012, "Borduria")]}, {990012: "Borduria"})
    r = _sync(save, vd)
    assert _stored(ids)["moved"] == (False, "Borduria", R) and r["table"]["played_pending"] == 1
    dry = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert [(x["venue_id"], x["before"], x["after"]) for x in dry["flag_changed"]] == [(990012, False, True)]


def test_160_a_ground_named_late_never_moves_a_played_flag_without_the_receipt(fresh_db, tmp_path, table):
    """440 item 1(b): cohort fixtures sit at venue 0 with an unknown flag. A ground the provider names for them later is
    a flag that moves, so it is --apply's, under 160 item 3's stop; the daily run counts them and writes the ground."""
    rows = {f"g{i}": ("Alba", 0, None, None, R) for i in range(3)} | {
        "next": ("Alba", 990010, "Alba", False, R, FUTURE)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: 990010 for k in rows}, COUNTRIES)
    for _ in range(2):
        r = _sync(save, vd, Provider({990010: "Alba"}))
        assert _flags(ids) == {"g0": None, "g1": None, "g2": None, "next": False}
        assert _counts(r) == {"played_pending": 3}
    cohort = {ids[f"g{i}"] for i in range(3)}
    dry = iv.rederive(cohort_ids=cohort, venues_dir=vd)
    assert dry["cohort_moving"] == 3 and {(x["before"], x["after"]) for x in dry["flag_changed"]} == {(None, False)}
    with pytest.raises(iv.OverrideRefused, match="3 cohort fixtures move"):
        iv.rederive(apply=True, cohort_ids=cohort, venues_dir=vd)
    assert _flags(ids)["g0"] is None


def test_a_derivation_this_step_began_is_finished_by_it_once_the_ground_is_asked(fresh_db, tmp_path, table):
    """857 item 1(b): "THE FIRST FLAG AT A GROUND IS THE DAILY RUN's, ALSO AFTER THE KICKOFF". A new row of a game
    already played, and a game that kicks off before its new ground was asked: neither is new or to come the next day,
    and each is asked until it is answered. A line or a failed condition ends it as well."""
    soon = datetime(2091, 3, 1, 18)
    rows = {"new, played": ("Alba", 990010, None, None, None), "kicks off": ("Alba", 990013, "Alba", False, R, soon),
            "ruled": ("Alba", 990014, None, None, None, soon)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {"new, played": 990010, "kicks off": 990011, "ruled": 990014},     # it moved ground
                      {"Alba": [_v(i, "Alba") for i in (990010, 990011, 990014)]})
    r = _sync(save, vd, max_by_id_calls=0)
    assert _flags(ids) == dict.fromkeys(ids) and _asked(r) == {"calls": 0, "kept": 0, "not_asked": 3,
                                                               "stopped": "the call cap (0) reached"}
    assert _counts(r) == {"to_come": 1, "unasked": 3, "unasked_was_known": 1}
    day2 = datetime(2091, 3, 2, 12)
    r = _sync(save, vd, now=day2, max_by_id_calls=0)
    assert _counts(r) == {"unasked": 3} and r["by_id"]["not_asked"] == 3        # still said, though nothing changed
    assert r["finished"] == []
    table([{**LINES[0], "venue_id": 990014, "country": "Borduria"}])
    p = Provider({990010: "Alba", 990011: "Borduria"})
    r = _sync(save, vd, p, now=day2)
    assert sorted(p.asked) == [990010, 990011] and _counts(r) == {"finished": 3}
    assert r["finished"] == [(ids["new, played"], "unknown", "home"), (ids["kicks off"], "unknown", "unknown"),
                             (ids["ruled"], "unknown", "neutral")]
    assert _flags(ids) == {"new, played": False, "kicks off": None, "ruled": True}
    assert _stored(ids)["new, played"][2] == R and iv.OTHER in _stored(ids)["kicks off"][2]
    assert _counts(_sync(save, vd, now=day2)) == {}


def test_a_first_flag_is_no_flag_yet_where_the_played_game_moved_to_another_ground_not_asked(fresh_db, tmp_path, table):
    """Its row follows the ground, still unasked and unknown; nothing is finished and no row is named."""
    unasked = iv.derive(990010, "Alba", "Alba", iv.Sources())[1]
    ids = _world({"g": ("Alba", 990010, "Alba", None, unasked)})
    save, vd = _saves(tmp_path, {"g": 990011}, COUNTRIES)
    r = _sync(save, vd, max_by_id_calls=0)
    assert _counts(r) == {"unasked": 1} and r["finished"] == [] and "venue 990011" in _stored(ids)["g"][2]
    r = _sync(save, vd, Provider({990011: "Alba"}))
    assert r["finished"] == [(ids["g"], "unknown", "home")] and _flags(ids) == {"g": False}


def test_an_unknown_game_that_kicks_off_before_its_ground_was_asked_is_finished_by_the_daily_run(fresh_db, tmp_path,
                                                                                                  table):
    """857 item 1(a) keeps "a row that holds a stored flag"; this one holds none. No list names its ground at first,
    then one does and the call by id fails; it kicks off, and its first flag there is still the daily run's (1(b))."""
    ids = _world({"g": ("Alba", 990050, None, None, None, datetime(2091, 3, 5, 18)),
                  "b": ("Borduria", None, None, None, None, FUTURE)})
    save, vd = _saves(tmp_path, {"g": 990050, "b": None}, COUNTRIES)
    _sync(save, vd)
    assert _stored(ids)["g"] == (None, None, R)
    _saves(tmp_path, {"g": 990050, "b": None}, {"Borduria": [*COUNTRIES["Borduria"], _v(990050, "Borduria")]})
    r = _sync(save, vd, Provider({990050: RuntimeError("HTTP 500")}), now=datetime(2091, 3, 2, 12))
    assert _counts(r) == {"to_come": 1, "unasked": 1} and iv.NOT_ASKED in _stored(ids)["g"][2]
    p = Provider({990050: "Borduria"})
    r = _sync(save, vd, p, now=datetime(2091, 3, 6, 12))
    assert p.asked == [990050] and r["finished"] == [(ids["g"], "unknown", "neutral")]
    assert _stored(ids)["g"] == (True, "Borduria", R)


def test_857_a_flag_with_no_country_beside_it_is_kept_and_its_ground_asked(fresh_db, tmp_path, table):
    """A played game moved to a ground no list names keeps its flag with no country; a new date sets it to come."""
    ids = _world({"g": ("Alba", 990099, None, False, R, FUTURE)})
    save, vd = _saves(tmp_path, {"g": 990099}, COUNTRIES)
    r = _sync(save, vd, max_by_id_calls=0)
    assert _counts(r) == {"to_come_not_asked": 1} and r["by_id"]["not_asked"] == 1
    assert _stored(ids)["g"] == (False, None, R)


def test_857_not_asked_is_no_news_a_row_keeps_its_flag_until_its_ground_has_its_answer(fresh_db, tmp_path, table):
    """857 item 1(a): "A row that holds a stored flag, at the ground it was stored with, keeps its flag and its rule
    while that ground has no by-id answer kept here, to come or played, and is counted on a line of its own; the ground
    of a game to come is still asked, the soonest kickoff first." A new row, and one to come whose ground has changed,
    are unknown."""
    old = f"{R} · {iv.RULED_TAG}: venue 990011 -> Alba (addendum 900, ruled 2091-01-02)"       # its line is gone since
    rows = {"june": ("Alba", 990010, "Alba", False, R, FUTURE), "april": ("Borduria", 990014, "Alba", True, R,
                                                                         datetime(2091, 4, 1)),
            "line gone": ("Alba", 990011, "Borduria", False, old, datetime(2091, 5, 1)),
            "played": ("Alba", 990015, "Alba", False, R), "moved": ("Alba", 990013, "Alba", False, R, FUTURE),
            "new": ("Alba", 990017, None, None, None, FUTURE)}
    ids = _world(rows)
    alba = {"Alba": [_v(i, "Alba") for i in (990010, 990011, 990014, 990015, 990016, 990017)], "Borduria": []}
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()} | {"moved": 990016}, alba)
    before, stamps = _stored(ids), _stamps({k: v for k, v in ids.items() if k != "new"})
    down = {v: RuntimeError("HTTP 500") for v in (990010, 990011, 990014, 990015, 990016, 990017)}
    for client, cap in ((None, 0), (Provider(down), 60)):                      # the cap, then a provider that is down
        r = _sync(save, vd, client, max_by_id_calls=cap)
        got = _stored(ids)
        for k in ("june", "april", "line gone", "played"):
            assert got[k] == before[k] and _stamps(ids)[k] == stamps[k]
        assert got["moved"][0] is None and got["new"][0] is None and iv.NOT_ASKED in got["moved"][2]
        assert {k: r["table"][k] for k in ("to_come_not_asked", "played_not_asked", "unasked")} == {
            "to_come_not_asked": 3, "played_not_asked": 1, "unasked": 2}
        assert r["by_id"]["not_asked"] == 5
    p = Provider({990010: "Alba", 990011: "Borduria", 990014: "Borduria", 990016: "Alba", 990017: "Alba"})
    r = _sync(save, vd, p)
    assert p.asked == [990014, 990011, 990010, 990016, 990017]              # the soonest first; none for the played one
    assert _flags(ids) == {"june": False, "april": None, "line gone": True, "played": False, "moved": False,
                           "new": False}
    assert _counts(r) == {"to_come": 4, "played_not_asked": 1}                 # june's flag and rule are what they were
    assert r["finished"] == []                                                 # none of them had kicked off


def test_an_unknown_that_a_line_set_is_not_filled_by_the_daily_run(fresh_db, tmp_path, table):
    ids = _world({"g": ("Alba", 990002, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"g": 990002}, COUNTRIES, {990002: "Alba"})
    iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    table([LINES[0]])                                                          # the UNKNOWN line goes
    assert _flags(ids) == {"g": None}
    assert _sync(save, vd)["table"]["played_pending"] == 1 and _flags(ids) == {"g": None}


def test_the_soonest_game_is_asked_first_and_the_cap_leaves_the_rest_for_the_next_run(fresh_db, tmp_path, table):
    rows = {"december": ("Alba", 990010, None, None, None, datetime(2091, 12, 1)),
            "tomorrow": ("Alba", 990014, "Alba", False, R, datetime(2091, 3, 2)),
            "played": ("Alba", 990011, None, None, None)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()},
                      {"Alba": [_v(990010, "Alba"), _v(990011, "Alba"), _v(990014, "Alba")]})
    p = Provider({990010: "Alba", 990011: "Alba", 990014: "Alba"})
    r = _sync(save, vd, p, max_by_id_calls=1)
    assert p.asked == [990014] and _flags(ids) == {"december": None, "tomorrow": False, "played": None}
    assert _asked(r) == {"calls": 1, "kept": 0, "not_asked": 2, "stopped": "the call cap (1) reached"}
    r = _sync(save, vd, p, max_by_id_calls=1)
    assert p.asked == [990014, 990010] and _asked(r)["kept"] == 1
    r = _sync(save, vd, p, max_by_id_calls=1)
    assert p.asked[-1] == 990011 and _flags(ids) == dict.fromkeys(ids, False) and r["by_id"]["stopped"] is None


def test_a_ground_whose_call_fails_every_day_never_keeps_the_others_waiting(fresh_db, tmp_path, table):
    rows = {k: ("Alba", v, None, None, None, FUTURE) for k, v in (("a", 990010), ("b", 990011), ("c", 990014))}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()},
                      {"Alba": [_v(990010, "Alba"), _v(990011, "Alba"), _v(990014, "Alba")]})
    left = Path(vd) / "by_id" / "venue_id_990011.json.part"
    left.write_text("a killed run's")
    p = Provider({990010: RuntimeError("HTTP 500"), 990011: "Alba", 990014: "Alba"})
    r = _sync(save, vd, p)
    assert p.asked == [990010, 990011, 990014] and _flags(ids) == {"a": None, "b": None, "c": False}
    assert r["by_id"]["not_asked"] == 2 and r["by_id"]["calls"] == 3
    assert "HTTP 500" in r["by_id"]["stopped"] and "could not be kept" in r["by_id"]["stopped"]
    assert "cap" not in r["by_id"]["stopped"] and left.read_text() == "a killed run's"


def test_three_failed_calls_end_the_asking_and_the_ingest_still_writes(fresh_db, tmp_path, table):
    rows = {str(i): ("Alba", 990040 + i, None, None, None, FUTURE) for i in range(5)} | {
        "line": ("Alba", 990001, None, None, None, FUTURE)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()},
                      {"Alba": [_v(990040 + i, "Alba") for i in range(5)]})
    limit = {"errors": {"requests": "You have reached the request limit"}, "response": []}

    class Limited(Provider):
        def _get(self, path, params):
            self.asked.append(params["id"])
            return limit
    p = Limited()
    r = _sync(save, vd, p)
    assert len(p.asked) == 3 and _flags(ids) == dict.fromkeys(ids) | {"line": False}
    assert r["by_id"]["not_asked"] == 5 and "3 calls failed: no more asked in this run" in r["by_id"]["stopped"]
    assert not list((Path(vd) / "by_id").glob("venue_id_*"))                    # a limit is no answer about a ground


BOTH = {"Alba": [_v(990020, "Alba")], "Borduria": [_v(990020, "Borduria")]}


@pytest.mark.parametrize("by_id, stored, country, flag", [
    ("Alba", None, "Alba", False), ("Borduria", None, "Borduria", True),         # the one both answers name
    ("Syldavia", None, "Alba", None),                                         # neither: unknown, the first by name kept
    ("Alba", "Borduria", "Borduria", None),                                   # one ground, one country: its rows' own
])
@pytest.mark.parametrize("borduria_plays_too", [False, True])
def test_433_a_new_rows_country_is_chosen_from_every_saved_list_whatever_the_day_read(fresh_db, tmp_path, table, by_id,
                                                                                      stored, country, flag,
                                                                                      borduria_plays_too):
    rows = {"new": ("Alba", 990020, None, None, None, FUTURE)}
    if stored:
        rows["held"] = ("Alba", 990020, stored, True, R)
    if borduria_plays_too:
        rows["other"] = ("Borduria", 990012, "Borduria", False, R)
    ids = _world(rows)
    lists = BOTH | {"Borduria": BOTH["Borduria"] + [_v(990012, "Borduria")]}
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, lists, {990020: by_id, 990012: "Borduria"})
    if not stored:                                       # the by-id answer chooses: no country is stored until it is there
        _sync(save, vd, by_id_dir=str(tmp_path / "none yet"), max_by_id_calls=0)
        assert _stored(ids)["new"][:2] == (None, None) and iv.NOT_ASKED in _stored(ids)["new"][2]
        r = iv.rederive(cohort_ids=set(), venues_dir=vd)         # the re-derivation reads it as the next run stores it
        assert [x["after"] for x in r["flag_changed"]] == [flag][:flag is not None]
    _sync(save, vd)
    assert _stored(ids)["new"][:2] == (flag, country)
    assert ids["new"] not in [x["match_id"] for x in iv.rederive(cohort_ids=set(), venues_dir=vd)["flag_changed"]]


class Lists(Provider):
    """Answers /venues?country from a dict too (country -> its rows)."""

    def __init__(self, countries, by_id=None):
        super().__init__(by_id)
        self.countries = countries

    def _get(self, path, params):
        return {"response": self.countries[params["country"]]} if set(params) == {"country"} else super()._get(
            path, params)


@pytest.mark.parametrize("by_id", ["Alba", "Borduria"])
def test_a_ruled_grounds_country_is_the_by_id_answers_too_and_none_until_it_is_there(fresh_db, tmp_path, table, by_id):
    """The line decides the flag; the stored country stays the provider's (160 item 3's own flag), so where the provider
    lists the ground under two it is never the first by name. Its answer is asked for last."""
    rows = {"line": ("Alba", 990001, None, None, None, datetime(2091, 5, 1)),
            "plain": ("Alba", 990010, None, None, None, FUTURE)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, COUNTRIES)
    p = Provider({990001: by_id, 990010: "Alba"})
    _sync(save, vd, p, max_by_id_calls=1)
    assert p.asked == [990010] and _stored(ids)["line"][:2] == (False, None) and _stored(ids)["plain"][1] == "Alba"
    assert iv.rederive(cohort_ids=set(), venues_dir=vd)["unchanged"] == 2
    _sync(save, vd, p)
    assert p.asked == [990010, 990001] and _stored(ids)["line"][:2] == (False, by_id)
    assert iv.rederive(cohort_ids=set(), venues_dir=vd)["unchanged"] == 2


def test_a_ruled_id_of_different_grounds_takes_its_country_from_the_by_id_answer(fresh_db, tmp_path, table):
    """480 item 1(d): "UNKNOWN unless a line of mine rules it". The line decides the flag; the answer, the country."""
    table([{**LINES[0], "venue_id": 990030, "country": "Alba"}])
    ids = _world({"line": ("Alba", 990030, None, None, None, FUTURE)})
    save, vd = _saves(tmp_path, {"line": 990030}, COUNTRIES)
    _sync(save, vd, max_by_id_calls=0)
    assert _stored(ids)["line"][:2] == (False, None)
    _sync(save, vd, Provider({990030: "Borduria"}))
    assert _stored(ids)["line"][:2] == (False, "Borduria")


@pytest.mark.parametrize("kickoff", [datetime(2091, 2, 1), datetime(2091, 3, 5)])      # played; kicks off in between
def test_a_ruled_grounds_country_is_still_asked_for_once_its_game_is_played(fresh_db, tmp_path, table, kickoff):
    ids = _world({"line": ("Alba", 990001, None, None, None, kickoff),
                  "b": ("Borduria", None, None, None, None, FUTURE)})
    save, vd = _saves(tmp_path, {"line": 990001, "b": None}, COUNTRIES)
    p, later = Provider({990001: "Borduria"}), datetime(2091, 3, 9)
    _sync(save, vd, p, max_by_id_calls=0)
    first = _stored(ids)["line"]
    r = iv.sync(save, venues_dir=vd, client=p, now=later, max_by_id_calls=0)
    assert first[:2] == (False, None) and _stored(ids)["line"] == first and r["by_id"]["not_asked"] == 1
    iv.sync(save, venues_dir=vd, client=p, now=later)
    iv.sync(save, venues_dir=vd, client=p, now=later)
    assert p.asked == [990001] and _stored(ids)["line"] == (False, "Borduria", first[2])


def test_a_ruled_ground_listed_under_two_countries_needs_no_folder(fresh_db, tmp_path, table):
    ids = _world({"line": ("Alba", 990001, None, None, None, FUTURE), "b": ("Borduria", None, None, None, None, FUTURE)})
    save, _ = _saves(tmp_path, {"line": 990001, "b": None}, {})
    iv.sync(save, client=Lists(COUNTRIES), now=CLOCK)
    assert _stored(ids)["line"][:2] == (False, None)


def test_a_played_row_with_no_country_is_never_given_the_first_by_name(fresh_db, tmp_path, table):
    ids = _world({"played": ("Alba", 990020, None, None, R)})
    save, vd = _saves(tmp_path, {"played": 990020}, BOTH)
    r = _sync(save, vd)
    assert _stored(ids)["played"] == (None, None, R) and _counts(r) == {"played_not_asked": 1}


def test_480_d_is_read_from_the_days_own_answers_where_no_folder_keeps_them(fresh_db, tmp_path, table):
    """--by-id-dir alone: the country answers are asked and not saved, and different grounds are still told apart."""
    ids = _world({"grounds": ("Alba", 990030, None, None, None, FUTURE),
                  "b": ("Borduria", 990012, None, None, None, FUTURE)})
    save, _ = _saves(tmp_path, {"grounds": 990030, "b": 990012}, {})
    p = Lists(COUNTRIES, {990030: "Alba", 990012: "Borduria"})
    iv.sync(save, client=p, now=CLOCK, by_id_dir=str(tmp_path / "kept"))
    assert p.asked == [990012] and _flags(ids) == {"grounds": None, "b": False}
    assert iv.TWO_GROUNDS in _stored(ids)["grounds"][2]


def test_a_ground_no_longer_served_is_no_news_of_a_played_game_and_unknown_for_one_to_come(fresh_db, tmp_path, table):
    ids = _world({"played": ("Alba", 990010, "Alba", False, R), "to come": ("Alba", 990010, "Alba", False, R, FUTURE)})
    save, vd = _saves(tmp_path, {"played": None, "to come": None}, COUNTRIES, {990010: "Alba"})
    before, stamps = _stored(ids), _stamps(ids)
    assert [_counts(_sync(save, vd)) for _ in range(2)] == [{"to_come": 1}, {}]
    assert _stored(ids)["played"] == before["played"] and _stamps(ids)["played"] == stamps["played"]
    assert _flags(ids)["to come"] is None


@pytest.mark.parametrize("bad", ["{", '{"response": 7}', '{"response": null}', '{"response": [7]}'])
def test_a_saved_answer_that_cannot_be_read_is_asked_again_or_named_and_never_stops_the_day(fresh_db, tmp_path, table,
                                                                                            bad):
    """The chain's later steps hang on this one: a file the day does not need is named, one it needs is asked again."""
    rows = {"a": ("Alba", 990010, None, None, None, FUTURE), "b": ("Alba", 990011, None, None, None, FUTURE)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, {}, {990011: "Alba"})
    for name in ("venues_syldavia.json", "venues_alba.json", "by_id/venue_id_990010.json"):
        (Path(vd) / name).write_text(bad)

    class ByCountry(Provider):
        def _get(self, path, params):
            if "country" in params:
                self.asked.append(params["country"])
                return {"response": COUNTRIES["Alba"]}
            return super()._get(path, params)
    p = ByCountry()
    r = _sync(save, vd, p)
    assert p.asked == ["Alba"] and r["calls"] == 1                              # never the by-id file: it is there
    assert r["by_id"]["unread"] == ["venues_syldavia.json", "venue_id_990010.json"]
    assert _flags(ids) == {"a": None, "b": False} and r["by_id"]["not_asked"] == 1 and r["by_id"]["stopped"] is None
    assert json.loads((Path(vd) / "venues_alba.json").read_text())["response"] == COUNTRIES["Alba"]
    assert not list(Path(vd).rglob("*.part"))


def test_a_ground_to_ask_with_no_folder_to_keep_the_answer_in_is_refused_and_nothing_is_written(fresh_db, tmp_path,
                                                                                               table):
    ids = _world({"a": ("Alba", 990010, None, None, None, FUTURE)})
    save, _ = _saves(tmp_path, {"a": 990010}, {})

    class ByCountry(Provider):
        def _get(self, path, params):
            return {"response": COUNTRIES["Alba"]} if "country" in params else super()._get(path, params)
    with pytest.raises(iv.VenueError, match="1 grounds need the provider's answer by id .* name --venues-dir"):
        iv.sync(save, client=ByCountry(), now=CLOCK)
    assert _stored(ids) == {"a": None}


def test_the_by_id_folder_is_never_under_data_and_a_bad_table_stops_the_ingest_before_any_call(fresh_db, tmp_path,
                                                                                               table):
    _world({"a": ("Alba", 990010, None, None, None, FUTURE)})
    save, vd = _saves(tmp_path, {"a": 990010}, COUNTRIES)
    with pytest.raises(iv.VenueError, match=r"under data/ \(law 5\)"):
        iv.sync(save, venues_dir=vd, by_id_dir=str(tmp_path / "data" / "x"), root=str(tmp_path))
    table([{**LINES[0], "country": ""}])
    p = Provider({990010: "Alba"})
    with pytest.raises(iv.VenueError, match="ruled venue table"):
        _sync(save, vd, p)
    assert p.asked == []


def test_431_a_row_with_no_stored_kickoff_is_treated_as_played():
    assert iv._to_come(None, CLOCK) is False and iv._to_come(CLOCK, CLOCK) is False
    assert iv._to_come(datetime(2091, 3, 1, 12, 1), CLOCK) is True


def test_429_resolve_is_untouched_and_never_reads_the_by_id_folder(tmp_path):
    """429 item 1(d): "intl_venue_resolved untouched and resolve() left as it is"."""
    text = inspect.getsource(iv.resolve) + inspect.getsource(iv.venue_catalog)
    assert not any(x in text for x in ("load_lines", "derive(", "Sources", '"by_id"'))
    _, vd = _saves(tmp_path, {}, {"Alba": [_v(990010, "Alba")]}, {990077: "Borduria"})
    assert set(iv.venue_catalog(vd)) == {990010}


# ---- the re-derivation and its receipt ---------------------------------------------------------------------------

def _case(tmp_path, n=1, **more):
    """n played games of Alba at 990001, each flagged neutral by the provider's Borduria."""
    rows = {f"g{i}": ("Alba", 990001, "Borduria", True, R) for i in range(n)} | more
    ids = _world(rows)
    _, vd = _saves(tmp_path, {}, COUNTRIES, {990010: "Alba", 990011: "Borduria"})
    return ids, vd


def test_the_receipt_whole(fresh_db, tmp_path, table):
    """160 item 2(b): "every row whose neutral_v3 changes, by competition-season, with the cohort fixtures among them
    named"; 427 item 3(c): before and after."""
    table([*LINES, {**LINES[0], "venue_id": 990055, "country": "Alab"}])     # no row has the id, nor spells the country
    ids, vd = _case(tmp_path, 1, visitor=("Borduria", 990001, "Borduria", False, R),
                    fine=("Alba", 990010, "Alba", False, R), zero=("Alba", 0, "Alba", False, R),
                    other=("Alba", 990011, "Alba", False, R), two=("Alba", 990030, "Alba", False, R),
                    waits=("Alba", 990012, "Borduria", True, R), named=("Alba", 990077, None, None, R),
                    late=("Alba", 990010, "Alba", None, R),
                    gone=("Alba", None, None, None, f"{R} · {iv.RULED_TAG}: venue 990001 -> Alba"))
    more = _world({"g": ("Alba", 990011, "Alba", False, R), "h": ("Syldavia", 990001, "Borduria", None, R)},
                  code="WCQ_X", season="2090", first=990_000)
    (Path(vd) / "venues_syldavia.json").write_text(json.dumps({"response": []}))
    before = _stored({**ids, **more})
    r = iv.rederive(cohort_ids={ids["g0"], more["g"]}, venues_dir=vd)
    assert _stored({**ids, **more}) == before                                  # a dry run writes nothing
    assert iv.rederive_lines(r) == f"""\
{iv.PROVIDER_ROWS}
INTL-VENUE-OVERRIDE ({iv.TABLE_RULING}) · DRY RUN: nothing written · the ruled table has 3 lines:
  - venue 990001 -> Alba · addendum 901, ruled 2091-01-08 · ruled by name and city
  - venue 990002 -> UNKNOWN · addendum 901, ruled 2091-01-08 · name and city do not settle it
  - venue 990055 -> Alab · addendum 901, ruled 2091-01-08 · ruled by name and city
  lines at an id no stored row has: 2 (990002, 990055) · lines whose country no stored row spells so (every game there \
reads neutral; read the spelling): 1 (990055)
  by-id answers read from {vd}/by_id · saved country answers read from {vd}
  rows read (a venue id, a flag, or a rule that names the table) 12: a ruled line 3 (ids 1) · both answers name one \
country 2 (ids 1) · no stored country 2 (ids 1) · the stored id is not a provider id 1 (ids 1) · different grounds \
under different countries 1 (ids 1) · the by-id answer names another country 2 (ids 1) · no by-id answer kept here 1 (ids 1)
  ids with no country to compare, neither stored nor in a saved country answer (unknown): 1 (990077)
  THE CONDITION FAILS AND NO LINE RULES IT (unknown): 3 ids
    - venue 0 · the stored id is not a provider id: 1 games
    - venue 990011 · the by-id answer names another country: 2 games
    - venue 990030 · different grounds under different countries: 1 games · Alba: Ground, Town; Borduria: Ground, Port
  neutral_v3 changes 8 · rule text only 1 · unchanged 2 · left as stored, no by-id answer kept 1 · the confirmation \
cohort: given (2) · cohort fixtures among the changes 2
  UNL 2091: 6
    - match {ids["g0"]} · 2091-02-01 · Alba XI v Visitors · venue 990001 (provider: Borduria; a ruled line) · home \
country Alba · neutral_v3 neutral -> home · COHORT FIXTURE
    - match {ids["visitor"]} · 2091-02-02 · Borduria XI v Visitors · venue 990001 (provider: Borduria; a ruled line) · \
home country Borduria · neutral_v3 home -> neutral
    - match {ids["zero"]} · 2091-02-04 · Alba XI v Visitors · venue 0 (provider: Alba; the stored id is not a provider \
id) · home country Alba · neutral_v3 home -> unknown
    - match {ids["other"]} · 2091-02-05 · Alba XI v Visitors · venue 990011 (provider: Alba; the by-id answer names \
another country) · home country Alba · neutral_v3 home -> unknown
    - match {ids["two"]} · 2091-02-06 · Alba XI v Visitors · venue 990030 (provider: Alba; different grounds under \
different countries) · home country Alba · neutral_v3 home -> unknown
    - match {ids["late"]} · 2091-02-09 · Alba XI v Visitors · venue 990010 (provider: Alba; both answers name one \
country) · home country Alba · neutral_v3 unknown -> home
  WCQ_X 2090: 2
    - match {more["g"]} · 2091-02-01 · Alba XI v Visitors · venue 990011 (provider: Alba; the by-id answer names another \
country) · home country Alba · neutral_v3 home -> unknown · COHORT FIXTURE
    - match {more["h"]} · 2091-02-02 · Syldavia XI v Visitors · venue 990001 (provider: Borduria; a ruled line) · home \
country Syldavia · neutral_v3 unknown -> neutral""".split("\n")


def test_a_line_whose_country_only_home_teams_spell_is_no_spelling_to_read(fresh_db, tmp_path, table):
    """The first game a line makes home: no stored ground carries the country yet, the home team does."""
    table([{**LINES[0], "country": "Syldavia"}])
    _, vd = _case(tmp_path, 0, g=("Syldavia", 990001, "Borduria", True, R))
    assert iv.rederive(cohort_ids=set(), venues_dir=vd)["lines_unmatched"] == []


def test_a_row_whose_rule_alone_changes_is_written_by_apply_and_is_no_fixture_that_moves(fresh_db, tmp_path, table):
    ids, vd = _case(tmp_path, 0, **{f"u{i}": ("Alba", 990002, "Alba", None, R) for i in range(3)})
    save, _ = _saves(tmp_path, dict.fromkeys(ids, 990002), {})
    assert _counts(_sync(save, vd)) == {"played_pending": 3}
    stamps = _stamps(ids)
    r = iv.rederive(apply=True, cohort_ids=set(ids.values()), venues_dir=vd)
    assert (r["rule_only"], r["flag_changed"], r["cohort_moving"], r["applied"]) == (3, [], 0, True)
    assert all(flag is None and "venue 990002 -> UNKNOWN" in rule for flag, _, rule in _stored(ids).values())
    assert all(_stamps(ids)[k] != stamps[k] for k in ids) and _counts(_sync(save, vd)) == {}


def test_the_re_derivation_reads_no_column_of_a_score(fresh_db, tmp_path, table):
    """480 item 1(e)."""
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    _, vd = _case(tmp_path)
    said = []

    def note(conn, cur, stmt, *a):
        said.append(stmt.lower())
    event.listen(Engine, "before_cursor_execute", note)
    try:
        assert iv.rederive(venues_dir=vd)["cohort"] == "frozen (60 ids)"             # the cohort's own read included
    finally:
        event.remove(Engine, "before_cursor_execute", note)
    assert any("intl_match_venue" in x for x in said)
    assert not any(w in x for x in said for w in ("score", "full_time_result", "odds", "prediction"))


def test_160_more_than_two_cohort_fixtures_stop_and_apply_is_refused_with_nothing_written(fresh_db, tmp_path, table):
    ids, vd = _case(tmp_path, 3)
    before = _stored(ids)
    r = iv.rederive(cohort_ids=set(ids.values()), venues_dir=vd)
    assert "STOP: 3 cohort fixtures move (more than two)" in iv.rederive_lines(r)[-1]
    with pytest.raises(iv.OverrideRefused, match="3 cohort fixtures move") as e:
        iv.rederive(apply=True, cohort_ids=set(ids.values()), venues_dir=vd)
    assert _stored(ids) == before and len(e.value.result["flag_changed"]) == 3
    assert "DRY RUN: nothing written" in iv.rederive_lines(e.value.result)[1]          # a refused --apply says so too
    r = iv.rederive(apply=True, cohort_ids={ids["g0"], ids["g1"]}, venues_dir=vd)
    text = iv.rederive_lines(r)
    assert r["applied"] and not any("STOP" in ln or "DRY RUN" in ln for ln in text)     # two do not stop it
    assert sum("neutral_v3 neutral -> home" in ln for ln in text) == 3                  # the receipt per row (160 2(b))
    assert _flags(ids)["g2"] is False


def test_apply_is_refused_with_the_cohort_unread_and_with_no_saved_country_answer(fresh_db, tmp_path, table,
                                                                                  monkeypatch):
    ids, vd = _case(tmp_path)
    monkeypatch.setattr(iv.vb, "cohort_ids", lambda: (None, "not read: RegistryError: no registry"))
    r = iv.rederive(venues_dir=vd)
    assert any("cohort fixtures among the changes UNKNOWN (cohort not read)" in ln for ln in iv.rederive_lines(r))
    with pytest.raises(iv.OverrideRefused, match="cohort could not be read"):
        iv.rederive(apply=True, venues_dir=vd)
    nowhere = str(tmp_path / "nowhere")
    r = iv.rederive(cohort_ids=set(), venues_dir=nowhere)
    assert any(f"NOT READ, none under {nowhere}: ids that name different grounds are not known here · NO ANSWER THERE "
               "for stored home countries: 1 (Alba); --apply is refused" in ln for ln in iv.rederive_lines(r))
    with pytest.raises(iv.OverrideRefused, match=r"no saved country answer .* for stored home countries: 1 \(Alba\)"):
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=nowhere, by_id_dir=f"{vd}/by_id")
    assert _flags(ids) == {"g0": True}


def test_867_apply_is_refused_while_a_stored_home_country_has_no_saved_answer(fresh_db, tmp_path, table):
    """A ground stands under two countries at different places only where both answers are read (480 item 1(d)): with
    one of them missing --apply would keep a flag that the whole folder says is unknown. The country counts wherever it
    is stored, a row with no venue among them; the dry run says so before."""
    ids, vd = _case(tmp_path, 0, a=("Alba", 990030, "Alba", False, R), b=("Borduria", None, None, None, R),
                    c=("Syldavia", 990010, "Alba", True, R), d=(None, 990010, "Alba", None, R))
    for name, served in (("alba", COUNTRIES["Alba"]), ("borduria", COUNTRIES["Borduria"]), ("syldavia", [])):
        (Path(vd) / f"venues_{name}.json").write_text(json.dumps({"response": served}))
    for vid in (990010, 990030):
        (Path(vd) / "by_id" / f"venue_id_{vid}.json").write_text(json.dumps({"response": [_v(vid, "Alba")]}))
    whole = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert whole["unsaved"] == [] and [x["match_id"] for x in whole["flag_changed"]] == [ids["a"]]
    assert "NO ANSWER THERE" not in "\n".join(iv.rederive_lines(whole))
    (Path(vd) / "venues_borduria.json").unlink()
    dry = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert dry["unsaved"] == ["Borduria"] and dry["flag_changed"] == []            # what --apply would have kept
    assert any(ln.endswith(f"saved country answers read from {vd} · NO ANSWER THERE for stored home countries: 1 "
                           "(Borduria); --apply is refused") for ln in iv.rederive_lines(dry))
    (Path(vd) / "venues_syldavia.json").unlink()
    with pytest.raises(iv.OverrideRefused, match=re.escape(
            f"no saved country answer (venues_*.json) under {vd} for stored home countries: 2 (Borduria, Syldavia); "
            "which ids name different grounds is not read whole (480 item 1(d)); nothing written")) as e:
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert e.value.result["unsaved"] == ["Borduria", "Syldavia"] and not e.value.result["applied"]
    assert _flags(ids) == {"a": False, "b": None, "c": True, "d": None}
    for name, served in (("borduria", COUNTRIES["Borduria"]), ("syldavia", [])):        # an empty list is an answer
        (Path(vd) / f"venues_{name}.json").write_text(json.dumps({"response": served}))
    assert iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)["applied"] and _flags(ids)["a"] is None


@pytest.mark.parametrize("served", [{"response": None}, {"errors": [], "results": 0}, {"response": {}}], ids=json.dumps)
def test_867_a_country_answer_is_never_kept_in_a_shape_the_next_run_refuses(fresh_db, tmp_path, table, served):
    """The day goes on without it, as it did; the folder is then short of that country, and --apply names it."""
    ids = _world({"a": ("Alba", 990010, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"a": 990010}, {}, {990010: "Alba"})

    class Bad(Provider):
        def _get(self, path, params):
            return served if "country" in params else super()._get(path, params)
    r = _sync(save, vd, Bad())
    assert r["calls"] == 1 and r["by_id"]["unread"] == [] and _flags(ids) == {"a": False}
    assert not list(Path(vd).glob("venues_*"))
    with pytest.raises(iv.OverrideRefused, match=r"no saved country answer .* for stored home countries: 1 \(Alba\)"):
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)


NO_ANSWERS = [7, True, "x", None, {}, {"response": 7}, {"response": None}, {"response": {}}, {"response": "Alba"},
              {"response": 0}, {"errors": []}, {"response": [7]}, {"response": [_v(990010, "Alba"), None]}, []]


@pytest.mark.parametrize("payload", NO_ANSWERS, ids=json.dumps)
def test_867_a_saved_answer_whose_response_is_no_list_of_venues_is_a_refusal(fresh_db, tmp_path, table, payload):
    """Of a country or of one id, dry run or --apply: named and refused, never a traceback, never read as empty."""
    ids, vd = _case(tmp_path, 0, a=("Alba", 990010, "Alba", True, R))
    (Path(vd) / "venues_alba.json").write_text(json.dumps({"response": COUNTRIES["Alba"]}))
    for name in ("venues_alba.json", "by_id/venue_id_990010.json"):
        f = Path(vd) / name
        good = f.read_text()
        f.write_text(json.dumps(payload))
        for apply_ in (False, True):
            with pytest.raises(iv.OverrideRefused, match=f"{f.name} cannot be read .*nothing written"):
                iv.rederive(apply=apply_, cohort_ids=set(), venues_dir=vd)
        f.write_text(good)
    assert _flags(ids) == {"a": True}
    assert iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)["applied"]                   # the folder as it was


def test_867_a_missing_answer_is_named_before_the_cohort_stop_it_would_raise_by_itself(fresh_db, tmp_path, table):
    """Three cohort games at a ground of two countries are unknown, and stay so on the whole folder. With one answer
    missing the ground reads as one and all three seem to move: the folder is what to mend, not a stop (160 item 3)."""
    ids, vd = _case(tmp_path, 0, **{k: ("Alba", 990030, "Alba", None, f"{R} · {iv.RULED_TAG}: x") for k in "abc"},
                    d=("Borduria", 990012, "Borduria", False, R))
    for vid, country in ((990030, "Alba"), (990012, "Borduria")):
        (Path(vd) / "by_id" / f"venue_id_{vid}.json").write_text(json.dumps({"response": [_v(vid, country)]}))
    cohort = {ids[k] for k in "abc"}
    assert iv.rederive(cohort_ids=cohort, venues_dir=vd)["cohort_moving"] == 0
    (Path(vd) / "venues_borduria.json").unlink()
    with pytest.raises(iv.OverrideRefused, match=r"for stored home countries: 1 \(Borduria\);") as e:
        iv.rederive(apply=True, cohort_ids=cohort, venues_dir=vd)
    assert e.value.result["cohort_moving"] == 3 and set(_flags(ids).values()) == {None, False}


def test_867_an_answer_that_lands_while_the_folder_is_read_is_not_taken_for_read(fresh_db, tmp_path, table,
                                                                                 monkeypatch):
    """The daily run may keep a country's answer just after --apply has read the folder."""
    ids, vd = _case(tmp_path, 0, a=("Alba", 990030, "Alba", False, R), b=("Borduria", None, None, None, R))
    (Path(vd) / "by_id" / "venue_id_990030.json").write_text(json.dumps({"response": [_v(990030, "Alba")]}))
    late = Path(vd) / "venues_borduria.json"
    text, real = late.read_text(), iv.saved_grounds
    late.unlink()

    def read(*a):
        rows = real(*a)
        late.write_text(text)
        return rows
    monkeypatch.setattr(iv, "saved_grounds", read)
    with pytest.raises(iv.OverrideRefused, match=r"for stored home countries: 1 \(Borduria\);"):
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert _flags(ids)["a"] is False


@pytest.mark.parametrize("served", [{"response": None}, {"errors": [], "results": 0}, {"response": 7}, 7],
                         ids=json.dumps)
def test_867_a_by_id_answer_is_never_kept_in_a_shape_the_next_run_refuses(tmp_path, served):
    """Served so, it is a call that failed: asked again. The provider's refusal of the id is kept and replayed as
    served (437 item 2(b)), with no response beside it too."""
    said = {990010: served, 990011: {"errors": {"id": "The Id field cannot be this."}}}

    class Client:
        def _get(self, path, params):
            return said[params["id"]]
    r = iv.vb.fetch([990011, 990010], tmp_path, client=Client())                    # asked in the ids' order
    assert r["answers"] == {} and r["calls"] == 1 and "its response is no list of venues" in r["stopped"]
    assert not list(tmp_path.iterdir()) and r["not_asked"] == [990010, 990011]
    said[990010] = {"response": [_v(990010, "Alba")]}
    r = iv.vb.fetch([990010, 990011], tmp_path, client=Client())
    assert r["answers"] == said and r["calls"] == 2 and r["stopped"] is None
    assert iv.vb.fetch([990010, 990011], tmp_path, plan_only=True)["answers"] == said


def test_the_cohort_is_the_registrys_frozen_one_and_unread_is_never_empty(fresh_db, tmp_path, table, monkeypatch):
    from src.walters import intl_elo as ie
    from src.walters import registry as reg
    ids, vd = _case(tmp_path)
    cohort = reg.frozen_cohort(reg.get(ie.EID_V2))
    assert len(set(cohort)) == 60 and iv.rederive(venues_dir=vd)["cohort"] == "frozen (60 ids)"
    monkeypatch.setattr(reg, "frozen_cohort", lambda e: [*cohort[1:], ids["g0"]])
    assert iv.rederive(venues_dir=vd)["cohort_moving"] == 1                            # the registry's ids are the stop's
    monkeypatch.setattr(reg, "frozen_cohort", lambda e: None)
    with pytest.raises(iv.OverrideRefused, match="cohort could not be read .*no frozen cohort"):
        iv.rederive(apply=True, venues_dir=vd)

    def broken(eid):
        raise reg.RegistryError("no registry")
    for get, why in ((broken, "not read: RegistryError"), (lambda eid: None, "not in the registry")):
        monkeypatch.setattr(reg, "get", get)
        with pytest.raises(iv.OverrideRefused, match=f"cohort could not be read .*{why}"):
            iv.rederive(apply=True, venues_dir=vd)
    assert _flags(ids) == {"g0": True}


def test_a_kept_answer_or_a_table_that_cannot_be_read_refuses_the_re_derivation(fresh_db, tmp_path, table):
    ids, vd = _case(tmp_path, 0, a=("Alba", 990010, "Alba", True, R))
    kept = Path(vd) / "by_id" / "venue_id_990010.json"
    kept.write_text("{")
    with pytest.raises(iv.OverrideRefused, match="venue_id_990010.json cannot be read .*nothing written"):
        iv.rederive(cohort_ids=set(), venues_dir=vd)
    table([{**LINES[0], "ruled": "soon"}])
    with pytest.raises(iv.OverrideRefused, match="the ruled venue table lines.json, line 1: .*nothing written"):
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert _flags(ids) == {"a": True}


def test_a_database_error_is_a_refusal(fresh_db, tmp_path, table, monkeypatch):
    from sqlalchemy.exc import OperationalError
    ids, vd = _case(tmp_path)

    def broken(*a):
        raise OperationalError("SELECT", {}, Exception("database is locked"))
    monkeypatch.setattr(iv, "_rederive", broken)
    for apply_ in (False, True):
        with pytest.raises(iv.OverrideRefused, match="database is locked.*nothing written"):
            iv.rederive(apply=apply_, cohort_ids=set(), venues_dir=vd)
    assert _flags(ids) == {"g0": True}


def test_apply_with_a_session_is_refused_a_copy_is_never_written(fresh_db, table):
    from src.db.database import session_scope
    with session_scope() as s:
        with pytest.raises(iv.OverrideRefused, match="--apply with --db is refused"):
            iv.rederive(apply=True, s=s)


@pytest.mark.parametrize("by_id, after", [("Alba", False), ("Borduria", True), ("Syldavia", None)])
@pytest.mark.parametrize("held", [None, "Borduria"])
def test_857_c_apply_never_reads_not_asked_as_unknown(fresh_db, tmp_path, table, by_id, after, held):
    """857 item 1(c), the architect's sequence: "a played game stored home; the provider now serves it at another
    ground, which two saved country answers list, with no by-id answer kept. The daily run keeps the flag and stores the
    new id with no country." The dry run read "no stored country" and home to unknown, on a cohort fixture, and --apply
    went through. "That state reads as not asked, in the dry run and in --apply, and --apply is refused while one such row
    stands." Once the answer is there, the row reads as the daily run will store it; `held`: beside another row of that
    ground, whose country is then the ground's."""
    rows = {"g": ("Alba", 990010, "Alba", False, R)} | ({"beside": ("Alba", 990020, held, True, R)} if held else {})
    ids = _world(rows)
    save, vd = _saves(tmp_path, dict.fromkeys(rows, 990020), BOTH)
    cohort = {ids["g"]}
    assert _counts(_sync(save, vd)) == {"played_not_asked": len(rows)}
    assert _stored(ids)["g"] == (False, held, R)                                # one ground, one country: its rows' own
    before = _stored(ids)
    dry = iv.rederive(cohort_ids=cohort, venues_dir=vd)
    assert (dry["flag_changed"], dry["rule_only"], dry["cohort_moving"]) == ([], 0, 0)
    assert dict(dry["bases"]) == {iv.NOT_ASKED: len(rows)}
    assert f"left as stored, no by-id answer kept {len(rows)} · " in "\n".join(iv.rederive_lines(dry))
    with pytest.raises(iv.OverrideRefused, match="1 venue ids have no line and no by-id answer kept"):
        iv.rederive(apply=True, cohort_ids=cohort, venues_dir=vd)
    assert _stored(ids) == before
    _saves(tmp_path, {}, {}, {990020: by_id})                                  # intl-venue-by-id asks it and keeps it
    after = after if held in (None, by_id) else None                    # another country than the ground's rows hold

    def moves():
        return [(x["match_id"], x["before"], x["after"], x["venue_country"], x["basis"]) for x in
                iv.rederive(cohort_ids=cohort, venues_dir=vd)["flag_changed"]]
    first = moves()
    assert [x[:3] for x in first if x[0] == ids["g"]] == ([] if after is False else [(ids["g"], False, after)])
    save, _ = _saves(tmp_path, dict.fromkeys(rows, 990020), {})
    _sync(save, vd)                                                      # it stores the country; the flag still waits
    assert _flags(ids)["g"] is False and _stored(ids)["g"][1] is not None and moves() == first
    iv.rederive(apply=True, cohort_ids=cohort, venues_dir=vd)
    assert _flags(ids)["g"] is after and _counts(_sync(save, vd)) == {}


def test_160_three_unknown_cohort_rows_with_no_country_stop_apply_before_the_daily_run_stores_one(fresh_db, tmp_path,
                                                                                                   table):
    """440 item 1(b)'s rows at venue 0, whose ground is named later and stands in two lists: kept with no country until
    the answer is there. The first dry run after it shows the three moves, not the one after the next daily run."""
    ids = _world({f"g{i}": ("Alba", 0, None, None, R) for i in range(3)})
    save, vd = _saves(tmp_path, dict.fromkeys(ids, 990020), BOTH)
    assert _counts(_sync(save, vd)) == {"played_not_asked": 3}
    _saves(tmp_path, dict.fromkeys(ids, 990020), {}, {990020: "Alba"})
    for _ in range(2):
        r = iv.rederive(cohort_ids=set(ids.values()), venues_dir=vd)
        assert r["cohort_moving"] == 3 and {(x["before"], x["after"]) for x in r["flag_changed"]} == {(None, False)}
        with pytest.raises(iv.OverrideRefused, match="3 cohort fixtures move"):
            iv.rederive(apply=True, cohort_ids=set(ids.values()), venues_dir=vd)
        assert _counts(_sync(save, vd)) == {"played_pending": 3} and _flags(ids) == dict.fromkeys(ids)


@pytest.mark.parametrize("by_id, flag, why", [("Syldavia", None, iv.OTHER), (None, None, "not served by id"),
                                              ("Borduria", True, iv.AGREES)])
def test_857_c_apply_agrees_with_itself_and_writes_no_country(fresh_db, tmp_path, table, by_id, flag, why):
    """With no daily run in between: the dry run after --apply changes nothing, and the cause stays in the rule."""
    ids = _world({"g": ("Alba", 990010, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"g": 990020}, BOTH)
    _sync(save, vd)
    _saves(tmp_path, {"g": 990020}, {}, {990020: by_id})
    assert len(iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)["flag_changed"]) == 1
    applied = _stored(ids)["g"]
    assert applied[:2] == (flag, None) and (why in applied[2] or why == iv.AGREES and applied[2] == R)
    for apply_ in (False, True):
        r = iv.rederive(apply=apply_, cohort_ids=set(), venues_dir=vd)
        assert (r["flag_changed"], r["rule_only"], r["unchanged"]) == ([], 0, 1) and dict(r["bases"]) == {why: 1}
    assert _stored(ids)["g"] == applied
    assert _counts(_sync(save, vd)) == {} and _stored(ids)["g"] == (flag, "Borduria" if flag else "Alba", applied[2])


def test_857_c_apply_is_refused_for_a_row_not_asked_that_holds_no_flag_too(fresh_db, tmp_path, table):
    ids = _world({"new": ("Alba", 990010, None, None, None), "ruled": ("Alba", 990001, "Borduria", True, R)})
    save, vd = _saves(tmp_path, {"new": 990010, "ruled": 990001}, COUNTRIES)
    r = _sync(save, vd, max_by_id_calls=0)
    assert _counts(r) == {"unasked": 1, "played_pending": 1} and r["finished"] == []   # a new row that waits: later
    with pytest.raises(iv.OverrideRefused, match="1 venue ids have no line and no by-id answer kept"):
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert _flags(ids) == {"new": None, "ruled": True}


def test_both_readers_take_the_first_country_by_name_at_an_id_of_different_grounds(fresh_db, tmp_path, table):
    """Its kept by-id answer names one ground of two (480 item 1(d)): it chooses no country, for either of them."""
    ids = _world({"g": ("Alba", 990030, None, False, R)})
    save, vd = _saves(tmp_path, {"g": 990030}, COUNTRIES, {990030: "Borduria"})
    for _ in range(2):
        x, = iv.rederive(cohort_ids=set(), venues_dir=vd)["flag_changed"]
        assert (x["venue_country"], x["after"], x["basis"]) == ("Alba", None, iv.TWO_GROUNDS)
        _sync(save, vd)
        assert _stored(ids)["g"] == (False, "Alba", R)


@pytest.mark.parametrize("by_id, after", [("Alba", None), ("Borduria", True)])
def test_857_c_a_row_with_no_country_reads_as_its_grounds_other_rows_do(fresh_db, tmp_path, table, by_id, after):
    """Before the daily run has stored it and after: one ground, one country, that of the rows that hold it."""
    ids = _world({"g": ("Alba", 990020, None, False, R), "beside": ("Alba", 990020, "Borduria", True, R)})
    save, vd = _saves(tmp_path, dict.fromkeys(ids, 990020), BOTH, {990020: by_id})
    for _ in range(2):
        r = iv.rederive(cohort_ids=set(), venues_dir=vd)
        assert [(x["after"], x["venue_country"]) for x in r["flag_changed"] if x["match_id"] == ids["g"]] == [
            (after, "Borduria")]
        _sync(save, vd)
    assert _stored(ids)["g"] == (False, "Borduria", R)


def test_857_a_ground_no_country_answer_lists_is_not_asked_for_a_played_flag_and_unknown_for_one_to_come(
        fresh_db, tmp_path, table):
    """There is no country to compare: the played row's flag still waits for the answer by id, and is never read as
    unknown before it; the game to come has moved, so it is unknown, with nothing to ask."""
    ids = _world({"played": ("Alba", 990010, "Alba", False, R), "to come": ("Alba", 990010, "Alba", False, R, FUTURE)})
    save, vd = _saves(tmp_path, dict.fromkeys(ids, 990099), COUNTRIES)
    r = _sync(save, vd)                                                        # a provider that would refuse any call
    assert _counts(r) == {"to_come": 1, "played_not_asked": 1} and r["by_id"]["not_asked"] == 0
    assert _stored(ids) == {"played": (False, None, R), "to come": (None, None, R)}
    with pytest.raises(iv.OverrideRefused, match="1 venue ids have no line and no by-id answer kept") as e:
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert e.value.result["flag_changed"] == [] and _flags(ids)["played"] is False
    _saves(tmp_path, {}, {}, {990099: "Alba"})
    r = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert [(x["before"], x["after"], x["basis"]) for x in r["flag_changed"]] == [(False, None, iv.NO_COUNTRY)]


def test_a_ruled_grounds_receipt_names_no_country_where_none_is_stored(fresh_db, tmp_path, table):
    ids = _world({"g": ("Alba", 990001, None, True, R)})
    _, vd = _saves(tmp_path, {}, COUNTRIES)
    r = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert [(x["match_id"], x["after"], x["venue_country"]) for x in r["flag_changed"]] == [(ids["g"], False, None)]


def test_857_c_an_unknown_row_at_such_a_ground_reads_as_not_asked_too(fresh_db, tmp_path, table):
    ids = _world({"g": ("Alba", 0, None, None, R)})
    save, vd = _saves(tmp_path, {"g": 990020}, BOTH)
    assert _counts(_sync(save, vd)) == {"played_not_asked": 1} and _stored(ids)["g"] == (None, None, R)
    assert dict(iv.rederive(cohort_ids=set(), venues_dir=vd)["bases"]) == {iv.NOT_ASKED: 1}


def test_857_f_a_null_venue_id_is_unknown_whatever_country_stands_beside_it(fresh_db, tmp_path, table):
    """No writer stores such a row today; one that stood would be --apply's when played, and the daily run's to come."""
    ids = _world({"played": ("Alba", None, "Alba", False, R), "to come": ("Alba", None, "Alba", False, R, FUTURE)})
    bare = _world({"bare": ("Alba", None, None, True, R)}, code="WCQ_X", first=990_000)
    save, vd = _saves(tmp_path, dict.fromkeys(ids), COUNTRIES)
    r = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert {(x["match_id"], x["after"], x["venue_country"]) for x in r["flag_changed"]} == {
        (ids["played"], None, "Alba"), (ids["to come"], None, "Alba"), (bare["bare"], None, None)}
    text = [ln for ln in iv.rederive_lines(r) if "    - match " in ln]
    assert len(text) == 3 and all("; no venue id) · " in ln for ln in text)
    assert _counts(_sync(save, vd)) == {"to_come": 1, "played_pending": 1}
    assert _flags(ids) == {"played": False, "to come": None}
    r = iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    assert {(x["match_id"], x["before"], x["after"]) for x in r["flag_changed"]} == {
        (ids["played"], False, None), (bare["bare"], True, None)}
    assert _flags(ids) == {"played": None, "to come": None} and _counts(_sync(save, vd)) == {}


# ---- the commands ------------------------------------------------------------------------------------------------

def _run(args, command="intl-venue-override"):
    from click.testing import CliRunner

    from cli import cli
    return CliRunner().invoke(cli, [command, *args])


def _copy(src: Path, tmp_path) -> Path:
    """A .backup-API copy outside data/ (law 5: never a file copy, never under data/)."""
    dst = tmp_path / "copy" / "sports.db"
    dst.parent.mkdir()
    a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dst))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    return dst


def test_the_command_is_a_dry_run_until_apply_and_reads_the_folders_it_is_given(fresh_db, tmp_path, table, monkeypatch):
    ids, vd = _case(tmp_path, 1, waits=("Alba", 990010, "Alba", False, R))
    monkeypatch.setattr(iv.vb, "cohort_ids", lambda: (set(), "frozen (0 of 60)"))
    out = _run(["--venues-dir", vd])
    assert out.exit_code == 0, out.output
    assert "DRY RUN: nothing written" in out.output and "neutral_v3 neutral -> home" in out.output
    assert _flags(ids)["g0"] is True
    out = _run(["--venues-dir", vd, "--by-id-dir", str(tmp_path / "empty"), "--apply"])
    assert out.exit_code == 2 and "neutral_v3 neutral -> home" in out.output         # the rows print, then the refusal
    assert out.output.rstrip().endswith(f"`intl-venue-by-id --db COPY --out-dir {tmp_path / 'empty'}` asks and keeps "
                                        "them; nothing written")
    assert "DRY RUN: nothing written" in out.output and _flags(ids)["g0"] is True
    out = _run(["--venues-dir", vd, "--apply"])
    assert out.exit_code == 0 and "DRY RUN" not in out.output and _flags(ids)["g0"] is False
    assert f"match {ids['g0']} · 2091-02-01 · Alba XI v Visitors" in out.output      # the receipt per row it wrote


def test_the_command_reads_a_copy_under_346s_fence_and_leaves_it_byte_for_byte(fresh_db, tmp_path, table, monkeypatch):
    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    ids, vd = _case(tmp_path)
    monkeypatch.setattr(iv.vb, "cohort_ids", lambda: (set(), "frozen (0 of 60)"))
    monkeypatch.setattr(mp, "_data_dirs", lambda: [(tmp_path / "data").resolve()])      # never this checkout's own
    copy = _copy(fresh_db, tmp_path)
    sha = us.copy_sha256(copy)
    out = _run(["--db", str(copy), "--venues-dir", vd])
    assert out.exit_code == 0, out.output
    head, rest = out.output.split("\n", 1)
    assert head == (f"--db {copy.resolve()} · sha256 {sha} · a .backup copy, opened "
                    f"{mp.COPY_URI_QUERY.lstrip('?')} (the app's database is not read)")
    assert rest == _run(["--venues-dir", vd]).output                           # the same receipt as on the store
    assert us.copy_sha256(copy) == sha and not us.copy_sidecars(copy)
    out = _run(["--db", str(copy), "--venues-dir", vd, "--apply"])
    assert out.exit_code == 2 and out.output.startswith("REFUSED: --apply writes the app's database and never a copy")
    assert us.copy_sha256(copy) == sha and _flags(ids)["g0"] is True
    out = _run(["--db", str(copy), "--venues-dir", vd, "--by-id-dir", str(tmp_path / "elsewhere")])
    assert f"by-id answers read from {tmp_path / 'elsewhere'} · saved country answers read from {vd}" in out.output
    real = iv.rederive

    def beside(**k):
        r = real(**k)
        copy.with_name(copy.name + "-shm").write_bytes(b"")
        return r

    def changed(**k):
        r = real(**k)
        with open(copy, "ab") as fh:
            fh.write(b"x")
        return r
    for wrapped, why in ((beside, "-shm appeared beside it"), (changed, "changed during the read (sha256")):
        monkeypatch.setattr(iv, "rederive", wrapped)
        out = _run(["--db", str(copy), "--venues-dir", vd])
        assert out.exit_code == 2 and why in out.output and "neutral_v3 changes" not in out.output
        copy.with_name(copy.name + "-shm").unlink(missing_ok=True)
    monkeypatch.setattr(iv, "rederive", real)
    out = _run(["--db", str(tmp_path / "missing.db")])
    assert out.exit_code == 2 and out.output.startswith("REFUSED:") and not (tmp_path / "missing.db").exists()
    copy.with_name(copy.name + "-wal").write_bytes(b"")
    out = _run(["--db", str(copy), "--venues-dir", vd])
    assert out.exit_code == 2 and out.output.startswith("REFUSED:") and "-wal" in out.output


def test_a_missing_database_is_refused_and_never_created(tmp_path, monkeypatch):
    """Law 5; the 2026-10-06 incident: the dry run reads mode=ro; --apply checks the file before it opens a writer."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    missing = tmp_path / "sub" / "sports.db"
    eng = create_engine(f"sqlite:///{missing}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True))
    for args in ([], ["--apply"]):
        out = _run(args)
        assert out.exit_code == 2 and out.output.startswith("REFUSED: no DB file at")
    assert not missing.parent.exists()


def test_the_daily_console_prints_its_counts_at_zero_too(fresh_db, tmp_path, table):
    """Law 2: a run that counted none reads apart from a build without the count."""
    _world({"a": ("Alba", 990010, "Alba", False, R, datetime(2020, 1, 1))})
    save, vd = _saves(tmp_path, {"a": 990010}, COUNTRIES, {990010: "Alba"})
    out = _run(["--from-dir", save, "--venues-dir", vd], "intl-venue-sync")
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()
    assert ("  by-id answers (480 item 1(b)): grounds with one kept 1 · /venues?id calls this run 0 · grounds to ask "
            "still without one 0 · games unknown until it is there 0 (with a known flag at another ground before 0)") in lines
    assert ("  kept as stored, no by-id answer for their ground yet (857 item 1(a)): games still to come 0 · played 0"
            ) in lines
    assert ("  the ruled venue table: 2 lines · games still to come changed at once 0 · played games: pending "
            "intl-venue-override --apply 0 · a first flag at their ground written after the kickoff (857 item 1(b)) 0"
            ) in lines
    assert not any("    - match " in ln for ln in lines)
    assert lines[1].startswith("  /venues?country calls this run 0 · ") and "CANNOT BE READ" not in out.output


def test_the_daily_command_reads_the_real_clock_and_says_what_it_did(fresh_db, tmp_path, table):
    """431 item 2(c) through the command: a game of 2020 is played and one of 2999 is to come, at one ruled ground."""
    past, far = datetime(2020, 1, 1), datetime(2999, 1, 1)
    unasked = iv.derive(990010, "Alba", "Alba", iv.Sources())[1]
    rows = {"played": ("Alba", 990001, "Borduria", True, R, past),
            "to come": ("Alba", 990001, "Borduria", True, R, far), "waits": ("Alba", 990013, "Alba", False, R, far),
            "left": ("Alba", 990011, "Alba", False, R, past), "keeps": ("Alba", 990010, "Alba", False, R, far),
            "keeps too": ("Alba", 990010, "Alba", False, R, far),
            "first": ("Alba", 990002, "Alba", None, unasked, past),
            "second": ("Alba", 990014, "Alba", None, unasked, past), "new": ("Alba", 990014, None, None, None, past),
            "new, ruled unknown": ("Alba", 990002, None, None, None, past)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()} | {"waits": 990010}, COUNTRIES, {990014: "Alba"})
    (Path(vd) / "by_id" / "venue_id_990011.json").write_text("{")
    out = _run(["--from-dir", save, "--venues-dir", vd, "--max-by-id-calls", "0"], "intl-venue-sync")
    assert out.exit_code == 0, out.output
    assert _flags(ids) == {"played": True, "to come": False, "waits": None, "left": False, "keeps": False,
                           "keeps too": False, "first": None, "second": False, "new": False,
                           "new, ruled unknown": None}
    assert ("grounds with one kept 1 · /venues?id calls this run 0 · grounds to ask still without one 1 · games unknown "
            "until it is there 1 (with a known flag at another ground before 1) · NOT ALL ASKED: the call cap (0) reached"
            ) in out.output
    assert "(857 item 1(a)): games still to come 2 · played 1\n" in out.output
    assert "changed at once 2 · played games: pending intl-venue-override --apply 1 · " in out.output
    # 857 item 1(b): "the console names each such row whose kickoff has passed, by our match id with its flag before and
    # after"
    assert ("a first flag at their ground written after the kickoff (857 item 1(b)) 4\n"
            f"    - match {ids['first']} · neutral_v3 unknown -> unknown\n"
            f"    - match {ids['second']} · neutral_v3 unknown -> home\n"
            f"    - match {ids['new']} · neutral_v3 no row -> home\n"
            f"    - match {ids['new, ruled unknown']} · neutral_v3 no row -> unknown\n") in out.output
    assert "CANNOT BE READ, passed over (move each aside and re-run): venue_id_990011.json\n" in out.output


def test_857_f_no_test_of_the_daily_command_can_build_the_real_adapter(fresh_db, tmp_path, table):
    """With a ground to ask, or a country, the command goes to the provider: here it ends the test that let it."""
    _world({"a": ("Alba", 990010, None, None, None, datetime(2999, 1, 1))})
    save, vd = _saves(tmp_path, {"a": 990010}, COUNTRIES)
    for folder in (vd, str(tmp_path / "empty")):
        with pytest.raises(pytest.fail.Exception, match="the real adapter was built"):
            _run(["--from-dir", save, "--venues-dir", folder], "intl-venue-sync")


def test_the_commands_pass_their_options_on_and_a_refusal_leaves_with_2(monkeypatch):
    default = {k: p.default for k, p in inspect.signature(iv.sync).parameters.items() if k.startswith("max_")}
    said = {}

    def sync(save_dir, **k):
        said.update(k, save_dir=save_dir)
        raise iv.VenueError("REFUSED: as asked")
    monkeypatch.setattr(iv, "sync", sync)
    out = _run(["--from-dir", "S"], "intl-venue-sync")
    assert out.exit_code == 2 and out.output == "REFUSED: as asked\n"
    assert said == {"save_dir": "S", "venues_dir": None, "plan_only": False, "max_calls": 230, "by_id_dir": None,
                    "max_by_id_calls": 60}
    assert default == {"max_calls": 230, "max_by_id_calls": 60}
    _run(["--from-dir", "S", "--venues-dir", "V", "--plan", "--max-calls", "7", "--by-id-dir", "B", "--max-by-id-calls",
          "9"], "intl-venue-sync")
    assert said == {"save_dir": "S", "venues_dir": "V", "plan_only": True, "max_calls": 7, "by_id_dir": "B",
                    "max_by_id_calls": 9}
    said.clear()

    def rederive(**k):
        said.update(k)
        raise iv.OverrideRefused("as asked")
    monkeypatch.setattr(iv, "rederive", rederive)
    assert _run([]).exit_code == 2
    assert said == {"apply": False, "venues_dir": "exports/intl_venues", "by_id_dir": None}
    _run(["--venues-dir", "V", "--by-id-dir", "B", "--apply"])
    assert said == {"apply": True, "venues_dir": "V", "by_id_dir": "B"}
    assert iv.by_id_folder("V") == "V/by_id" and iv.by_id_folder("V", "B") == "B" and iv.by_id_folder(None) is None


# ---- a reader of the flag ------------------------------------------------------------------------------------------

def test_the_home_abroad_receipt_names_the_country_the_flag_came_from(fresh_db, tmp_path, table):
    """160 item 1 reads that receipt's venue countries: a game a line makes neutral is not "abroad" at home."""
    from src.db.database import session_scope
    from src.walters import intl_home_abroad as ha
    ids, vd = _case(tmp_path, 0, ruled=("Borduria", 990001, "Borduria", False, R),
                    plain=("Borduria", 990010, "Alba", True, R), pending=("Borduria", 990001, "Syldavia", True, R))
    with session_scope() as s:
        before = ha.receipt(s)["teams"][0]
    assert before["venue_countries"] == {"Alba": 1, "Syldavia": 1}              # no row names the table yet: as stored
    iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    with session_scope() as s:
        after = ha.receipt(s)
    assert after["teams"][0]["abroad"] == 3 and after["teams"][0]["venue_countries"] == {"Alba": 3}
    assert "the ruled line's where one decides the row" in ha.format_receipt(after)
    # a line that changes or goes: until --apply the flag is still the old line's, and so is the country named
    for lines in ([{**LINES[0], "country": "Borduria", "addendum": 905}], []):
        table(lines)
        with session_scope() as s:
            assert ha.receipt(s)["teams"][0]["venue_countries"] == {"Alba": 3}


@pytest.mark.parametrize("rule, country", [
    (None, None), ("", None), (R, None),
    (iv.derive(990001, "Borduria", "Alba", iv.Sources({990001: {"country": "Côte (North)", "addendum": 901,
                                                                "ruled": "2091-01-08"}}))[1], "Côte (North)"),
    (iv.derive(990001, "Borduria", "Alba", iv.Sources({990001: {"country": None, "addendum": 901,
                                                                "ruled": "2091-01-08"}}))[1], None),
    (iv.derive(990010, "Alba", "Alba", iv.Sources())[1], None),                         # no line: "not asked"
])
def test_the_country_of_a_line_is_read_back_from_the_rows_own_rule(rule, country):
    assert iv.ruled_country(rule) == country
