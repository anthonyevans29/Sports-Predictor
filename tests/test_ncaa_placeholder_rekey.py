"""NCAA PLACEHOLDER RE-KEY (ARCHITECT 2026-10-09, addendum 30 item 3, amending the second re-key ruling of
2026-10-05): "For NCAA, a stored SCHEDULED row at the provider's TBD kickoff holds its natural key for its whole
game day. An unknown incoming id for the same home and away team, at a real kickoff within 24 hours of that
placeholder, re-keys that row. Every refusal of the 12-hour rule applies as it stands: the stored id still in the
listing, a row already claimed in the run, more than one candidate, the pair swapped. A row at a real kickoff
keeps the 12-hour window." NFL is untouched.

The receipt (addendum 30 item 2): on the host, Georgia @ Alabama held 8376 at 04:00Z and the listing carried the
game as 47665 at 23:30Z; the 12-hour rule created the second row."""
import sys
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from src.adapters.normalized import NormalizedMatch
from src.db.database import init_db, session_scope
from src.db.schema import Competition, Match, MatchStatus, Sport, Team
from src.ingestion import placeholder
from src.ingestion.service import IngestionService

SRC = "api_american_football"
PH = datetime(2093, 10, 10, 4, 0)            # the provider's TBD kickoff (midnight US Eastern)
REAL = datetime(2093, 10, 10, 23, 30)        # the announced kickoff, 19.5h later: beyond the 12-hour window
_made: list = []


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    yield
    with session_scope() as s:
        s.query(Match).filter(Match.id.in_(_made)).delete(synchronize_session=False)
        s.query(Team).filter(Team.name.like("NPR %")).delete(synchronize_session=False)
        s.query(Competition).filter(Competition.code == "NPRNFL").delete(synchronize_session=False)


class FakeAdapter:
    source_name = SRC

    def __init__(self, listing):
        self.listing = listing

    def list_matches(self, code, season=None, date_from=None, date_to=None):
        return self.listing


def _world(code, tag):
    """The competition (NCAA is shared with other test modules: get-or-create) and six fresh teams."""
    init_db()
    with session_scope() as s:
        c = s.execute(select(Competition).where(Competition.code == code)).scalars().first()
        if c is None:
            c = Competition(sport=Sport.NFL, code=code, name=code, area="USA", type="LEAGUE")
            s.add(c)
        ts = [Team(sport=Sport.NFL, name=f"NPR {tag} T{i}", external_ids={SRC: f"npr{tag}t{i}"}) for i in range(6)]
        s.add_all(ts)
        s.flush()
        return c.id, [t.id for t in ts]


def _match(cid, tids, h, a, sid, when, status=MatchStatus.SCHEDULED):
    with session_scope() as s:
        m = Match(sport=Sport.NFL, competition_id=cid, season="2093", utc_date=when, status=status,
                  status_raw="NS", home_team_id=tids[h], away_team_id=tids[a], external_ids={SRC: sid})
        s.add(m)
        s.flush()
        _made.append(m.id)
        return m.id


def _nm(code, tag, h, a, sid, when):
    return NormalizedMatch(sport=Sport.NFL, competition_code=code, season="2093", utc_date=when,
                           status=MatchStatus.SCHEDULED, home_team_source_id=f"npr{tag}t{h}",
                           away_team_source_id=f"npr{tag}t{a}", source=SRC, source_id=sid, status_raw="NS")


def _sync(code, listing):
    r = IngestionService(FakeAdapter(listing)).sync_matches(code, "2093")
    with session_scope() as s:
        _made.extend(m.id for m in s.execute(select(Match).where(Match.external_ids.isnot(None))).scalars()
                     if (m.external_ids or {}).get(SRC) in {nm.source_id for nm in listing} and m.id not in _made)
    return r


def _rows(cid, tids, h, a):
    with session_scope() as s:
        return s.execute(select(func.count(Match.id)).where(
            Match.competition_id == cid, Match.home_team_id == tids[h], Match.away_team_id == tids[a])).scalar()


def test_the_receipt_script_and_the_sync_share_one_placeholder_definition():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    import ncaa_rekey_receipt as rr
    assert rr.is_placeholder_kickoff is placeholder.is_placeholder_kickoff
    assert rr.placeholder_resolved is placeholder.placeholder_resolved


def test_a_placeholder_row_is_rekeyed_by_its_announced_kickoff_under_a_new_id():
    """Fails on main: the stored row at 04:00Z under an id the listing does not carry, the listing's same pair at
    23:30Z that day under a new id -> main created a second row. Ruled: the first row is re-keyed, the old id kept
    in its history."""
    cid, tids = _world("NCAA", "a")
    row = _match(cid, tids, 0, 1, "8376", PH)
    r = _sync("NCAA", [_nm("NCAA", "a", 0, 1, "47665", REAL)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 1, 0)
    assert _rows(cid, tids, 0, 1) == 1
    with session_scope() as s:
        m = s.get(Match, row)
        assert m.external_ids[SRC] == "47665" and m.external_ids[f"{SRC}_prev"] == ["8376"]
        assert [(e["from"], e["to"], e["via"]) for e in m.external_ids[f"{SRC}_rekeys"]] == [("8376", "47665", "sync")]
        assert m.utc_date == REAL and m.status == MatchStatus.SCHEDULED


def test_a_row_at_a_real_kickoff_keeps_the_12_hour_window():
    """The limit: the stored row at a REAL kickoff 13 hours from the incoming one -> a second row, as today."""
    cid, tids = _world("NCAA", "b")
    row = _match(cid, tids, 0, 1, "9001", datetime(2093, 10, 10, 10, 30))
    r = _sync("NCAA", [_nm("NCAA", "b", 0, 1, "9002", REAL)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (1, 0, 0)
    assert _rows(cid, tids, 0, 1) == 2
    with session_scope() as s:
        assert s.get(Match, row).external_ids[SRC] == "9001"


def test_beyond_24_hours_of_the_placeholder_a_second_row_is_created():
    cid, tids = _world("NCAA", "c")
    _match(cid, tids, 0, 1, "9101", PH)
    r = _sync("NCAA", [_nm("NCAA", "c", 0, 1, "9102", datetime(2093, 10, 11, 4, 30))])   # 24.5h
    assert (r.created, r.rekeyed, r.rekey_refused) == (1, 0, 0)


def test_every_12_hour_refusal_applies_under_the_placeholder_window():
    cid, tids = _world("NCAA", "d")
    # the stored id still in the listing -> refused, not created
    _match(cid, tids, 0, 1, "9201", PH)
    # a row already claimed in the run: two new ids for one placeholder row -> the second refused
    _match(cid, tids, 2, 3, "9301", PH)
    # a doubled game (addendum 33 item 1): the placeholder row and its second row at a real kickoff 10.5h from
    # the incoming -> the 12-hour rule decides, as on main: the real-kickoff row is re-keyed, the placeholder
    # row is untouched (eb53a44 refused it as two candidates)
    ph_row = _match(cid, tids, 4, 5, "9401", PH)
    real_row = _match(cid, tids, 4, 5, "9402", datetime(2093, 10, 10, 13, 0))
    listing = [_nm("NCAA", "d", 0, 1, "9201", PH), _nm("NCAA", "d", 0, 1, "9202", REAL),
               _nm("NCAA", "d", 2, 3, "9302", REAL), _nm("NCAA", "d", 2, 3, "9303", REAL),
               _nm("NCAA", "d", 4, 5, "9403", REAL)]
    r = _sync("NCAA", listing)
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 2, 2)
    assert (_rows(cid, tids, 0, 1), _rows(cid, tids, 2, 3), _rows(cid, tids, 4, 5)) == (1, 1, 2)
    with session_scope() as s:
        assert s.get(Match, real_row).external_ids[SRC] == "9403"
        assert s.get(Match, real_row).external_ids[f"{SRC}_prev"] == ["9402"]
        ph = s.get(Match, ph_row)
        assert ph.external_ids == {SRC: "9401"} and ph.utc_date == PH


def test_two_placeholder_rows_for_one_pair_are_refused():
    """More than one placeholder candidate (addendum 33 item 1) -> refused, nothing created or re-keyed."""
    cid, tids = _world("NCAA", "g")
    _match(cid, tids, 0, 1, "9701", PH)
    _match(cid, tids, 0, 1, "9702", PH)
    r = _sync("NCAA", [_nm("NCAA", "g", 0, 1, "9703", REAL)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 0, 1)
    assert _rows(cid, tids, 0, 1) == 2
    with session_scope() as s:
        assert sorted((m.external_ids or {}).get(SRC) for m in s.execute(select(Match).where(
            Match.competition_id == cid, Match.home_team_id == tids[0])).scalars()) == ["9701", "9702"]


def test_the_pair_swapped_is_refused_under_the_placeholder_window():
    cid, tids = _world("NCAA", "e")
    _match(cid, tids, 1, 0, "9501", PH)                       # stored home/away swapped, at the placeholder
    r = _sync("NCAA", [_nm("NCAA", "e", 0, 1, "9502", REAL)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 0, 1)
    assert _rows(cid, tids, 0, 1) == 0


def test_nfl_is_untouched_a_0400z_row_keeps_the_12_hour_window():
    cid, tids = _world("NPRNFL", "f")
    row = _match(cid, tids, 0, 1, "9601", PH)
    r = _sync("NPRNFL", [_nm("NPRNFL", "f", 0, 1, "9602", REAL)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (1, 0, 0)
    with session_scope() as s:
        assert s.get(Match, row).external_ids[SRC] == "9601"


# ------------------------------------------------------------------ the (P,P) claim (#1132; addendum 601 item 5)
# ARCHITECT 2026-11-30, addendum 601 item 5, on DEV 3's plan (#1132, 7169705028): "the natural key is the season and the
# two team ids, so two games that both name the placeholder on both sides hold one key, and a new-id listing takes the
# lone stored row its own listing does not name. Your reading holds as an inference; the test decides it." Q1: "THE TEST
# ALONE FIRST, as you default it: its own PR, the case marked an expected failure, strict, your four pins green. If it
# does not fail as written, say so and stop". Q2: "(P,P) ONLY." Q3: "BOTH PASSES." Q4: an id in a stored row's own
# history stays exempt. Q5: "NOBODY HEALS BY HAND (545 item 2). The refused listing is counted and named on each run's
# console."
# P is the provider's TBD team (addendum 500 Q2: "ONE ID, 345 ... never matched by name"): one Sport.NFL team carrying
# PLACEHOLDER_TEAM_ID under the source, got or created, as tests/test_scores_by_team.py's _placeholder. Every case has its
# own season, so its (season, P, P) natural key is its own; the rows are built raw, as above.
from src.ingestion.placeholder import PLACEHOLDER_TEAM_ID, is_placeholder_team


def _ph_team():
    """(our id, P's provider id) of the ONE placeholder team, got or created (named "NPR ...": the module's cleanup
    removes it only if this module made it)."""
    init_db()
    with session_scope() as s:
        for t in s.execute(select(Team).where(Team.sport == Sport.NFL)).scalars():
            if (t.external_ids or {}).get(SRC) == PLACEHOLDER_TEAM_ID:
                return t.id, PLACEHOLDER_TEAM_ID
        t = Team(sport=Sport.NFL, name="NPR placeholder by id", external_ids={SRC: PLACEHOLDER_TEAM_ID})
        s.add(t)
        s.flush()
        return t.id, PLACEHOLDER_TEAM_ID


def _ncaa_id():
    """The college competition, got or created (shared with other modules, as _world's); no team is made."""
    init_db()
    with session_scope() as s:
        c = s.execute(select(Competition).where(Competition.code == "NCAA")).scalars().first()
        if c is None:
            c = Competition(sport=Sport.NFL, code="NCAA", name="NCAA", area="USA", type="LEAGUE")
            s.add(c)
            s.flush()
        return c.id


def _row(cid, season, home_id, away_id, sid, when):
    with session_scope() as s:
        m = Match(sport=Sport.NFL, competition_id=cid, season=season, utc_date=when, status=MatchStatus.SCHEDULED,
                  status_raw="NS", home_team_id=home_id, away_team_id=away_id, external_ids={SRC: sid})
        s.add(m)
        s.flush()
        _made.append(m.id)
        return m.id


def _listing(season, home_sid, away_sid, sid, when):
    return NormalizedMatch(sport=Sport.NFL, competition_code="NCAA", season=season, utc_date=when,
                           status=MatchStatus.SCHEDULED, home_team_source_id=home_sid, away_team_source_id=away_sid,
                           source=SRC, source_id=sid, status_raw="NS")


def _sync_season(season, listing):
    r = IngestionService(FakeAdapter(listing)).sync_matches("NCAA", season)
    with session_scope() as s:
        _made.extend(m.id for m in s.execute(select(Match).where(Match.external_ids.isnot(None))).scalars()
                     if (m.external_ids or {}).get(SRC) in {nm.source_id for nm in listing} and m.id not in _made)
    return r


def _live_pp(cid, season, p):
    """The live (season, P, P) rows of the college competition: (id, provider id, kickoff, status)."""
    with session_scope() as s:
        return sorted((m.id, (m.external_ids or {}).get(SRC), m.utc_date, m.status) for m in s.execute(select(Match).where(
            Match.competition_id == cid, Match.season == season, Match.home_team_id == p, Match.away_team_id == p,
            Match.status.notin_([MatchStatus.CANCELLED, MatchStatus.STALE_ORPHAN]))).scalars())


def _preconditions(cid, season, p, n_pp):
    """Asserted with pytest.fail, never assert: written for #1233's strict expected failure (raises=AssertionError), so
    a precondition that does not hold fails the test outright; kept so after the rule (638 item 4(b))."""
    with session_scope() as s:
        ph = [t.id for t in s.execute(select(Team).where(Team.sport == Sport.NFL)).scalars()
              if is_placeholder_team((t.external_ids or {}).get(SRC))]
    if ph != [p]:
        pytest.fail(f"precondition: exactly one placeholder team, got {ph}")
    live = _live_pp(cid, season, p)
    if len(live) != n_pp:
        pytest.fail(f"precondition: {n_pp} live ({season}, P, P) row(s), got {live}")


# (A's kickoff, B's kickoff): two pairs the 12-hour pass reaches, two only the placeholder pass reaches (Q3: both)
PP_CASES = {
    "12h-same-day": ("2081", datetime(2081, 10, 10, 19, 0), datetime(2081, 10, 10, 20, 0)),
    "12h-across-utc-midnight": ("2082", datetime(2082, 10, 10, 20, 0), datetime(2082, 10, 11, 2, 0)),
    "placeholder-later-that-day": ("2083", datetime(2083, 10, 10, 4, 0, 0), datetime(2083, 10, 10, 19, 0)),
    "placeholder-the-day-before": ("2084", datetime(2084, 10, 10, 4, 0, 0), datetime(2084, 10, 9, 8, 0)),
}


# THE RULE (addendum 638 item 4(b), verbatim: "It turns the strict mark into a pass"): the expected failure of #1233
# is a pass. The result it recorded (638 item 4(a)): "the claim is confirmed on main in all four cases, (0, 1, 0) where
# (0, 0, 1) is ruled".
@pytest.mark.parametrize("season,a_when,b_when", list(PP_CASES.values()), ids=list(PP_CASES))
def test_a_pp_listing_never_claims_another_pp_row(season, a_when, b_when, caplog):
    """Stored A: (P,P), SCHEDULED, in the college competition, under an id the listing does not carry. The listing: B
    alone, (P,P), under a new id, within the 12-hour window of A or within the placeholder window of A's 04:00Z kickoff.
    Ruled (Q2, Q3, Q5): refused and counted, the refused listing named (Q5: "counted and named on each run's
    console"), nothing stored; A untouched. Before the rule A took B's id, (0, 1, 0) (#1233's strict expected failure,
    read by 638 item 4(a)). Any other count fails the test outright (pytest.fail)."""
    cid = _ncaa_id()
    p, psid = _ph_team()
    a_sid, b_sid = f"pp{season}a", f"pp{season}b"
    a = _row(cid, season, p, p, a_sid, a_when)
    _preconditions(cid, season, p, 1)
    with caplog.at_level("WARNING", logger="src.ingestion.service"):
        r = _sync_season(season, [_listing(season, psid, psid, b_sid, b_when)])
    counts = (r.created, r.rekeyed, r.rekey_refused)
    if counts not in {(0, 0, 1), (0, 1, 0)}:
        pytest.fail(f"neither the ruled refusal (0, 0, 1) nor main's re-key (0, 1, 0): {counts}")
    assert counts == (0, 0, 1)
    assert _live_pp(cid, season, p) == [(a, a_sid, a_when, MatchStatus.SCHEDULED)]
    with session_scope() as s:
        assert s.get(Match, a).external_ids == {SRC: a_sid}
    assert any(b_sid in rec.getMessage() for rec in caplog.records if rec.levelname == "WARNING"), \
        [rec.getMessage() for rec in caplog.records]


# The four pins (#1132's plan): green on main and after the rule; on counts and the rows' state, never a reason's text.

def test_pin_two_stored_pp_rows_refuse_a_new_pp_listing():
    season = "2085"
    cid = _ncaa_id()
    p, psid = _ph_team()
    _row(cid, season, p, p, "pp2085a", datetime(2085, 10, 10, 19, 0))
    _row(cid, season, p, p, "pp2085c", datetime(2085, 10, 10, 20, 0))
    _preconditions(cid, season, p, 2)
    r = _sync_season(season, [_listing(season, psid, psid, "pp2085b", datetime(2085, 10, 10, 21, 0))])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 0, 1)
    assert [x[1] for x in _live_pp(cid, season, p)] == ["pp2085a", "pp2085c"]


def test_pin_a_stored_pp_row_whose_id_is_listed_is_not_claimed():
    season = "2086"
    cid = _ncaa_id()
    p, psid = _ph_team()
    a_when = datetime(2086, 10, 10, 19, 0)
    _row(cid, season, p, p, "pp2086a", a_when)
    _preconditions(cid, season, p, 1)
    r = _sync_season(season, [_listing(season, psid, psid, "pp2086a", a_when),
                              _listing(season, psid, psid, "pp2086b", datetime(2086, 10, 10, 20, 0))])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 0, 1)
    assert [x[1] for x in _live_pp(cid, season, p)] == ["pp2086a"]


def test_pin_a_pp_listing_with_no_stored_pp_row_is_created():
    season = "2087"
    cid = _ncaa_id()
    p, psid = _ph_team()
    _preconditions(cid, season, p, 0)
    r = _sync_season(season, [_listing(season, psid, psid, "pp2087b", datetime(2087, 10, 10, 19, 0))])
    assert (r.created, r.rekeyed, r.rekey_refused) == (1, 0, 0)
    assert [x[1] for x in _live_pp(cid, season, p)] == ["pp2087b"]


def test_pin_an_xp_row_at_the_placeholder_is_rekeyed_by_a_new_xp_id_at_a_real_kickoff():
    """Q2, verbatim: "(P,P) ONLY. A named side ties a listing to one game; the (X,P) re-key stays as ruled." """
    season = "2088"
    cid, tids = _world("NCAA", "xp")
    p, psid = _ph_team()
    x = tids[0]
    a = _row(cid, season, x, p, "xp2088a", datetime(2088, 10, 10, 4, 0, 0))
    _preconditions(cid, season, p, 0)
    real = datetime(2088, 10, 10, 23, 30)
    r = _sync_season(season, [_listing(season, "nprxpt0", psid, "xp2088b", real)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 1, 0)
    with session_scope() as s:
        m = s.get(Match, a)
        assert m.external_ids[SRC] == "xp2088b" and m.external_ids[f"{SRC}_prev"] == ["xp2088a"]
        assert (m.home_team_id, m.away_team_id, m.utc_date) == (x, p, real)


# The rule's three pins (ARCHITECT 2026-12-03, addendum 638 item 4(b), verbatim: "pins your three unpinned cases: an id
# in a stored row's own history stays exempt (Q4); a row with one named side is still re-keyed in the 12-hour pass
# (Q2); two new listings in one run with no stored row read (1, 0, 1), the first created and the second refused and
# named."). On counts and the rows' state, and the refused listing's id on the console (Q5).

def test_pin_q4_an_id_in_a_stored_pp_rows_own_history_goes_back_to_that_row():
    """Q4, verbatim: "YES, EXEMPT: an id in a stored row's own history is the provider's record of that game and is
    read before the natural key, as today." Stored A: (P,P) under pp2089a2, pp2089a1 in its history; the listing (P,P)
    under pp2089a1 within 12 hours: A takes it back, (0, 1, 0)."""
    season = "2089"
    cid = _ncaa_id()
    p, psid = _ph_team()
    a_when = datetime(2089, 10, 10, 19, 0)
    a = _row(cid, season, p, p, "pp2089a2", a_when)
    with session_scope() as s:
        m = s.get(Match, a)
        m.external_ids = {SRC: "pp2089a2", f"{SRC}_prev": ["pp2089a1"]}
    _preconditions(cid, season, p, 1)
    r = _sync_season(season, [_listing(season, psid, psid, "pp2089a1", datetime(2089, 10, 10, 20, 0))])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 1, 0)
    assert [x[:2] for x in _live_pp(cid, season, p)] == [(a, "pp2089a1")]
    with session_scope() as s:
        assert s.get(Match, a).external_ids[f"{SRC}_prev"] == ["pp2089a1", "pp2089a2"]


@pytest.mark.parametrize("named", ["home", "away"])
def test_pin_q2_a_row_with_one_named_side_is_rekeyed_in_the_12_hour_pass(named):
    """Q2, verbatim: "(P,P) ONLY. A named side ties a listing to one game; the (X,P) re-key stays as ruled." Stored A at
    a real kickoff, one side named and one P; the listing the same pair under a new id an hour later: re-keyed by the
    12-hour pass, (0, 1, 0), whichever side is named."""
    season = "2090" if named == "home" else "2091"
    cid, tids = _world("NCAA", f"q2{named[0]}")
    p, psid = _ph_team()
    x, xsid = tids[0], f"nprq2{named[0]}t0"
    h, a_ = (x, p) if named == "home" else (p, x)
    hs, as_ = (xsid, psid) if named == "home" else (psid, xsid)
    a_when, b_when = datetime(int(season), 10, 10, 19, 0), datetime(int(season), 10, 10, 20, 0)
    a = _row(cid, season, h, a_, f"q2{season}a", a_when)
    _preconditions(cid, season, p, 0)
    r = _sync_season(season, [_listing(season, hs, as_, f"q2{season}b", b_when)])
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 1, 0)
    with session_scope() as s:
        m = s.get(Match, a)
        assert m.external_ids[SRC] == f"q2{season}b" and m.external_ids[f"{SRC}_prev"] == [f"q2{season}a"]
        assert (m.home_team_id, m.away_team_id, m.utc_date) == (h, a_, b_when)


def test_pin_two_new_pp_listings_in_one_run_create_the_first_and_refuse_the_second(caplog):
    """638 item 4(b): "two new listings in one run with no stored row read (1, 0, 1), the first created and the second
    refused and named." No stored (P,P) row; two (P,P) listings an hour apart under two new ids."""
    season = "2092"
    cid = _ncaa_id()
    p, psid = _ph_team()
    _preconditions(cid, season, p, 0)
    first = datetime(2092, 10, 10, 19, 0)
    with caplog.at_level("WARNING", logger="src.ingestion.service"):
        r = _sync_season(season, [_listing(season, psid, psid, "pp2092b1", first),
                                  _listing(season, psid, psid, "pp2092b2", datetime(2092, 10, 10, 20, 0))])
    assert (r.created, r.rekeyed, r.rekey_refused) == (1, 0, 1)
    assert [(x[1], x[2]) for x in _live_pp(cid, season, p)] == [("pp2092b1", first)]
    named = [rec.getMessage() for rec in caplog.records if rec.levelname == "WARNING"]
    assert any("pp2092b2" in m for m in named) and not any("pp2092b1 NOT created" in m for m in named), named
    # the rule's own refusal, not only the older still-listed guard (which also refuses the second on main)
    assert any("pp2092b2" in m and "placeholder team on both sides" in m for m in named), named


def test_a_pp_listing_meeting_a_stored_row_and_a_row_created_this_run_is_refused_not_crashed(caplog):
    """Review (P1): the second listing's candidates are a stored (P,P) row (an id) and the first listing's row,
    created this run and not yet flushed (no id). Refused and named, the run whole: (1, 0, 1)."""
    season = "2079"
    cid = _ncaa_id()
    p, psid = _ph_team()
    a = _row(cid, season, p, p, "pp2079a", datetime(2079, 10, 10, 19, 0))
    _preconditions(cid, season, p, 1)
    with caplog.at_level("WARNING", logger="src.ingestion.service"):
        r = _sync_season(season, [_listing(season, psid, psid, "pp2079b1", datetime(2079, 10, 10, 6, 0)),     # 13h
                                  _listing(season, psid, psid, "pp2079b2", datetime(2079, 10, 10, 12, 30))])  # 6.5h
    assert (r.created, r.rekeyed, r.rekey_refused) == (1, 0, 1)
    assert [x[1] for x in _live_pp(cid, season, p)] == ["pp2079a", "pp2079b1"]
    with session_scope() as s:
        assert s.get(Match, a).external_ids == {SRC: "pp2079a"}
    msg = [rec.getMessage() for rec in caplog.records if rec.levelname == "WARNING" and "pp2079b2" in rec.getMessage()]
    assert len(msg) == 1 and f"row(s) {a}, a row created in this run" in msg[0], msg


def test_the_nfl_competition_keeps_its_12_hour_pass_for_a_pp_listing():
    """Not ruled for the NFL (#1132 is the college finding; 601 item 5 names no other competition): the refusal reads
    the college competition only, as the placeholder fill does (527 item 2 answer 2), so the NFL reads as on main,
    (0, 1, 0). Named on the PR for the architect; this pin moves only with a ruling."""
    season = "2078"
    _world("NPRNFL", "pn")                       # the NFL-side competition of this module
    p, psid = _ph_team()
    with session_scope() as s:
        cid = s.execute(select(Competition).where(Competition.code == "NPRNFL")).scalars().first().id
    a = _row(cid, season, p, p, "pn2078a", datetime(2078, 10, 10, 19, 0))
    r = IngestionService(FakeAdapter([NormalizedMatch(
        sport=Sport.NFL, competition_code="NPRNFL", season=season, utc_date=datetime(2078, 10, 10, 20, 0),
        status=MatchStatus.SCHEDULED, home_team_source_id=psid, away_team_source_id=psid, source=SRC,
        source_id="pn2078b", status_raw="NS")])).sync_matches("NPRNFL", season)
    assert (r.created, r.rekeyed, r.rekey_refused) == (0, 1, 0)
    with session_scope() as s:
        assert s.get(Match, a).external_ids[SRC] == "pn2078b"
