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


def _world(rows, code="UNL", season="2091"):
    """rows: key -> (home country, venue id, stored venue country, stored neutral_v3, rule) or, with a sixth value, its
    kickoff. A row whose stored rule is None gets no intl_match_venue row: the ingest creates it."""
    from src.db.database import session_scope
    from src.db.schema import Competition, IntlMatchVenue, Match, MatchStatus, Sport, Team
    ids = {}
    with session_scope() as s:
        comp = Competition(sport=Sport.SOCCER, code=code, name=code, area="I", type="INTL")
        away = Team(sport=Sport.SOCCER, name="Visitors", area="Visitors")
        s.add_all([comp, away])
        s.flush()
        teams = {}
        for i, (key, (home, vid, vc, flag, rule, *kickoff)) in enumerate(rows.items()):
            if home not in teams:
                teams[home] = Team(sport=Sport.SOCCER, name=f"{home} XI", area=home)
                s.add(teams[home])
                s.flush()
            m = Match(sport=Sport.SOCCER, competition_id=comp.id, season=season, status=MatchStatus.SCHEDULED,
                      utc_date=kickoff[0] if kickoff else datetime(2091, 2, 1 + i, 18), home_team_id=teams[home].id,
                      away_team_id=away.id, external_ids={"api_football": str(980_000 + i)})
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
    """841 item 5(c): "holding the two lines that stand and no other"."""
    got = iv.load_lines()
    assert {v: (o["country"], o["addendum"], o["ruled"]) for v, o in got.items()} == {
        2618: ("Andorra", 160, "2026-10-23"), 3989: ("Spain", 428, "2026-11-19")}
    raw = json.loads(iv.LINES_PATH.read_text())
    assert raw["ruling"] == iv.TABLE_RULING and "only by an addendum" in raw["changes"]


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
    assert iv.provider_flag("Borduria", "Borduria") is False                  # the stored flags' side (160 item 3)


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
    assert set(iv.two_grounds(vd)) == ({990020} if differ else set())


def test_two_grounds_says_when_no_country_answer_was_read_and_refuses_one_it_cannot_read(tmp_path):
    assert iv.two_grounds(None) is None and iv.two_grounds(tmp_path) is None
    _saves(tmp_path, {}, {}, {990020: "Alba"})
    assert iv.two_grounds(tmp_path / "venues") is None                         # a by-id answer is no country answer
    (tmp_path / "venues" / "venues_alba.json").write_text("{")
    with pytest.raises(iv.VenueError, match="REFUSED: the saved answer .*venues_alba.json"):
        iv.two_grounds(tmp_path / "venues")


# ---- the daily ingest --------------------------------------------------------------------------------------------

def _sync(save, vd, client=None, **k):
    return iv.sync(save, venues_dir=vd, client=client or Provider(), now=CLOCK, **k)


COUNTRIES = {"Alba": [_v(990010, "Alba"), _v(990001, "Alba"), _v(990002, "Alba"), _v(990011, "Alba"),
                      _v(990030, "Alba", city="Town")],
             "Borduria": [_v(990001, "Borduria"), _v(990012, "Borduria"), _v(990030, "Borduria", city="Port")]}


def test_431_a_game_to_come_and_a_new_row_are_derived_at_once_and_their_grounds_asked_once(fresh_db, tmp_path, table):
    """480 item 1(b) for a ground first seen: one call by id, kept, replayed on the next run. 431 item 2(c): a game to
    come takes the table at once, whatever its stored rule."""
    rows = {"line": ("Alba", 990001, "Borduria", True, R, FUTURE), "agrees": ("Alba", 990010, "Alba", False, R, FUTURE),
            "other": ("Alba", 990011, "Alba", False, R, FUTURE), "new, played": ("Borduria", 990012, None, None, None),
            "grounds": ("Alba", 990030, None, None, None, FUTURE), "no venue": ("Alba", None, None, None, None, FUTURE),
            "unserved": ("Alba", 990099, None, None, None, FUTURE), "zero": ("Alba", 0, None, None, None, FUTURE)}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()}, COUNTRIES)
    p = Provider({990010: "Alba", 990011: "Borduria", 990012: "Borduria"})
    r = _sync(save, vd, p)
    assert p.asked == [990010, 990011, 990012]                 # a line, (d), no id and no country need no answer
    assert _flags(ids) == {"line": False, "agrees": False, "other": None, "new, played": False, "grounds": None,
                           "no venue": None, "unserved": None, "zero": None}
    got = _stored(ids)
    assert got["line"][1] == "Borduria" and "venue 990001 -> Alba" in got["line"][2]   # the provider's country is kept
    assert got["agrees"][2] == got["no venue"][2] == got["zero"][2] == R
    assert iv.OTHER in got["other"][2] and iv.TWO_GROUNDS in got["grounds"][2]
    assert r["by_id"] == {"calls": 3, "kept": 0, "not_asked": 0, "stopped": None}
    assert r["table"] == {"to_come": 2, "played_pending": 0, "played_not_asked": 0}
    stamps, again = _stamps(ids), _sync(save, vd)                              # a provider that would refuse any call
    assert again["by_id"] == {"calls": 0, "kept": 3, "not_asked": 0, "stopped": None}
    assert again["table"] == {"to_come": 0, "played_pending": 0, "played_not_asked": 0}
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
    assert r["table"] == {"to_come": 0, "played_pending": 4, "played_not_asked": 1}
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
    assert r["table"] == {"to_come": 0, "played_pending": 0, "played_not_asked": 0}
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
    assert r["table"] == {"to_come": 1, "played_pending": 1, "played_not_asked": 0}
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
    assert _stored(ids) == before and r["table"] == {"to_come": 0, "played_pending": 0, "played_not_asked": 0}


def test_a_played_known_flag_that_would_move_with_no_line_in_play_waits_for_apply_too(fresh_db, tmp_path, table):
    """The provider names another ground for a game already played: both grounds plain, both answers agreeing."""
    ids = _world({"moved": ("Alba", 990010, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"moved": 990012}, {"Alba": [_v(990012, "Borduria")]}, {990012: "Borduria"})
    r = _sync(save, vd)
    assert _stored(ids)["moved"] == (False, "Borduria", R) and r["table"]["played_pending"] == 1
    dry = iv.rederive(cohort_ids=set(), venues_dir=vd)
    assert [(x["venue_id"], x["before"], x["after"]) for x in dry["flag_changed"]] == [(990012, False, True)]


@pytest.mark.parametrize("rule", [
    "v3", f"{R} · {iv.RULED_TAG}: venue 990010 unknown, no line ({iv.NOT_ASKED}; 480 item 1)"])
def test_a_ground_named_late_is_filled_by_the_daily_run_when_both_answers_agree(fresh_db, tmp_path, table, rule):
    ids = _world({"late": ("Alba", None, None, None, rule), "ruled": ("Alba", None, None, None, rule),
                  "other": ("Alba", None, None, None, rule)})
    save, vd = _saves(tmp_path, {"late": 990010, "ruled": 990001, "other": 990011}, COUNTRIES,
                      {990010: "Alba", 990011: "Borduria"})
    r = _sync(save, vd)
    assert _flags(ids) == {"late": False, "ruled": None, "other": None}
    assert _stored(ids)["late"][2] == R and r["table"]["played_pending"] == 2     # a line, and a failure, are receipted


def test_an_unknown_that_a_line_set_is_not_filled_by_the_daily_run(fresh_db, tmp_path, table):
    ids = _world({"g": ("Alba", 990002, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"g": 990002}, COUNTRIES, {990002: "Alba"})
    iv.rederive(apply=True, cohort_ids=set(), venues_dir=vd)
    table([LINES[0]])                                                          # the UNKNOWN line goes
    assert _flags(ids) == {"g": None}
    assert _sync(save, vd)["table"]["played_pending"] == 1 and _flags(ids) == {"g": None}


def test_the_cap_and_a_call_that_fails_leave_the_ground_unknown_until_it_is_asked(fresh_db, tmp_path, table):
    rows = {k: ("Alba", v, None, None, None, FUTURE) for k, v in (("a", 990010), ("b", 990011), ("c", 990014))}
    ids = _world(rows)
    save, vd = _saves(tmp_path, {k: r[1] for k, r in rows.items()},
                      {"Alba": [_v(990010, "Alba"), _v(990011, "Alba"), _v(990014, "Alba")]})
    p = Provider({990010: "Alba", 990011: RuntimeError("HTTP 500"), 990014: "Alba"})
    r = _sync(save, vd, p)
    assert _flags(ids) == {"a": False, "b": None, "c": None} and p.asked == [990010, 990011]
    assert r["by_id"]["not_asked"] == 2 and "HTTP 500" in r["by_id"]["stopped"]
    assert iv.NOT_ASKED in _stored(ids)["b"][2]
    p = Provider({990011: "Alba", 990014: "Alba"})
    r = _sync(save, vd, p, max_by_id_calls=1)
    assert _flags(ids) == {"a": False, "b": False, "c": None} and p.asked == [990011]
    assert "the call cap (1) reached" in r["by_id"]["stopped"]
    assert _sync(save, vd, p)["table"]["to_come"] == 1 and _flags(ids) == {"a": False, "b": False, "c": False}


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


def test_the_receipt_names_the_lines_the_failing_ids_and_every_change(fresh_db, tmp_path, table):
    table([*LINES, {**LINES[0], "venue_id": 990055, "country": "Alab"}])      # no row has the id, nor spells the country
    ids, vd = _case(tmp_path, 1, visitor=("Borduria", 990001, "Borduria", False, R),
                    fine=("Alba", 990010, "Alba", False, R), other=("Alba", 990011, "Alba", False, R),
                    two=("Alba", 990030, "Alba", False, R), waits=("Alba", 990012, "Borduria", True, R),
                    zero=("Alba", 0, None, None, R))
    before = _stored(ids)
    r = iv.rederive(cohort_ids={ids["g0"]}, venues_dir=vd)
    assert _stored(ids) == before                                              # a dry run writes nothing
    text = iv.rederive_lines(r)
    assert text[0].endswith("DRY RUN: nothing written · the ruled table has 3 lines:")
    assert "  - venue 990002 -> UNKNOWN · addendum 901, ruled 2091-01-08 · name and city do not settle it" in text
    assert ("  lines at an id no stored row has: 2 (990002, 990055) · lines whose country no stored row spells so (every "
            "game there reads neutral; read the spelling): 1 (990055)") in text
    assert (f"  rows with a venue id 7: {iv.LINE} 2 (ids 1) · {iv.AGREES} 1 (ids 1) · {iv.NO_COUNTRY} 1 (ids 1) · "
            f"{iv.TWO_GROUNDS} 1 (ids 1) · {iv.OTHER} 1 (ids 1) · {iv.NOT_ASKED} 1 (ids 1)") in text
    i = text.index("  THE CONDITION FAILS AND NO LINE RULES IT (unknown): 2 ids")
    assert text[i + 1:i + 3] == [
        f"    - venue 990011 · {iv.OTHER}: 1 games",
        f"    - venue 990030 · {iv.TWO_GROUNDS}: 1 games · Alba: Ground, Town; Borduria: Ground, Port"]
    assert ("  neutral_v3 changes 4 · rule text only 0 · unchanged 2 · left as stored, no by-id answer kept 1 · the "
            "confirmation cohort: given (1) · cohort fixtures among the changes 1") in text
    assert "  UNL 2091: 4" in text and not any("STOP" in ln for ln in text)
    assert (f"    - match {ids['g0']} · 2091-02-01 · Alba XI v Visitors · venue 990001 (provider: Borduria; {iv.LINE}) · "
            "home country Alba · neutral_v3 neutral -> home · COHORT FIXTURE") in text
    assert sum("COHORT FIXTURE" in ln for ln in text) == 1


def test_160_more_than_two_cohort_fixtures_stop_and_apply_is_refused_with_nothing_written(fresh_db, tmp_path, table):
    ids, vd = _case(tmp_path, 3)
    before = _stored(ids)
    r = iv.rederive(cohort_ids=set(ids.values()), venues_dir=vd)
    assert "STOP: 3 cohort fixtures move (more than two)" in iv.rederive_lines(r)[-1]
    with pytest.raises(iv.OverrideRefused, match="3 cohort fixtures move") as e:
        iv.rederive(apply=True, cohort_ids=set(ids.values()), venues_dir=vd)
    assert _stored(ids) == before and len(e.value.result["flag_changed"]) == 3
    assert iv.rederive(apply=True, cohort_ids={ids["g0"], ids["g1"]}, venues_dir=vd)["applied"]
    assert _flags(ids)["g2"] is False


def test_apply_is_refused_with_the_cohort_unread_and_with_no_saved_country_answer(fresh_db, tmp_path, table,
                                                                                  monkeypatch):
    ids, vd = _case(tmp_path)
    monkeypatch.setattr(iv, "_cohort_ids", lambda s: (None, "not read: RegistryError: no registry"))
    r = iv.rederive(venues_dir=vd)
    assert any("cohort fixtures among the changes UNKNOWN (cohort not read)" in ln for ln in iv.rederive_lines(r))
    with pytest.raises(iv.OverrideRefused, match="cohort could not be read"):
        iv.rederive(apply=True, venues_dir=vd)
    nowhere = str(tmp_path / "nowhere")
    r = iv.rederive(cohort_ids=set(), venues_dir=nowhere)
    assert any(f"NOT READ, none under {nowhere}" in ln for ln in iv.rederive_lines(r))
    with pytest.raises(iv.OverrideRefused, match="no saved country answer"):
        iv.rederive(apply=True, cohort_ids=set(), venues_dir=nowhere, by_id_dir=f"{vd}/by_id")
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


def test_apply_with_a_session_is_refused_a_copy_is_never_written(fresh_db, table):
    from src.db.database import session_scope
    with session_scope() as s:
        with pytest.raises(iv.OverrideRefused, match="--apply with --db is refused"):
            iv.rederive(apply=True, s=s)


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
    monkeypatch.setattr(iv, "_cohort_ids", lambda s: (set(), "frozen (0 of 60)"))
    out = _run(["--venues-dir", vd])
    assert out.exit_code == 0, out.output
    assert "DRY RUN: nothing written" in out.output and "neutral_v3 neutral -> home" in out.output
    assert _flags(ids)["g0"] is True
    out = _run(["--venues-dir", vd, "--by-id-dir", str(tmp_path / "empty"), "--apply"])
    assert out.exit_code == 2 and "neutral_v3 neutral -> home" in out.output         # the rows print, then the refusal
    assert out.output.rstrip().endswith("intl-venue-by-id asks and keeps them; nothing written")
    assert _flags(ids)["g0"] is True
    out = _run(["--venues-dir", vd, "--apply"])
    assert out.exit_code == 0 and "DRY RUN" not in out.output and _flags(ids)["g0"] is False


def test_the_command_reads_a_copy_under_346s_fence_and_leaves_it_byte_for_byte(fresh_db, tmp_path, table, monkeypatch):
    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    ids, vd = _case(tmp_path)
    monkeypatch.setattr(iv, "_cohort_ids", lambda s: (set(), "frozen (0 of 60)"))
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
    _world({"a": ("Alba", 990010, "Alba", False, R)})
    save, vd = _saves(tmp_path, {"a": 990010}, COUNTRIES, {990010: "Alba"})
    out = _run(["--from-dir", save, "--venues-dir", vd], "intl-venue-sync")
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()
    assert ("  by-id answers (480 item 1(b)): 1 kept before this run · 0 asked in it · 0 not yet asked (unknown until "
            "they are)") in lines
    assert ("  the ruled venue table: 2 lines · fixtures still to come derived under it at once 0 · played fixtures "
            "pending intl-venue-override --apply 0 · played fixtures left as stored, no by-id answer kept 0") in lines
