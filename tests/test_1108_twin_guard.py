"""#1108: THE TWIN GUARD (ARCHITECT 2026-11-25 11:01 ET, addendum 533 item 1, ruling DEV 3's plan, #1108 comment
7165446448, "as planned"; the case of addendum 703 item 5 and 711 item 7(d)).

A row with the provider's placeholder team (P: the team whose PRIMARY provider id is PLACEHOLDER_TEAM_ID, "345") on a side
is never merged as a twin, never relinked and never marked an orphan by a date search (533 Q1, Q2, Q5); a pair whose two
rows both hold a score and the scores differ is never merged (703 item 5). Each refusal is counted; nothing else moves.
The plan's tests T1 to T7, then find_pairs' (N1 to N4). Synthetic rows only, on the throwaway test DB; no provider call.
"""
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from src.adapters.normalized import NormalizedMatch
from src.db.database import init_db, session_scope
from src.db.schema import Competition, Match, MatchStatus, Sport, Team
from src.ingestion import match_dedupe as md
from src.ingestion.placeholder import PLACEHOLDER_TEAM_ID
from src.ingestion.score_orientation import PROVIDER_ORIENTATION_KEY
from src.ingestion.service import REKEY_SOURCES
from src.timeutil import utc_now_naive

SRC = "api_american_football"
OTHER_SRC = "api_hockey"                               # a source outside REKEY_SOURCES (T7)
CODE = "TG1"
NOW = utc_now_naive().replace(microsecond=0)
PAST = NOW - timedelta(days=1)


def _drop():
    with session_scope() as s:
        cids = [c.id for c in s.execute(select(Competition).where(Competition.code == CODE)).scalars()]
        s.query(Match).filter(Match.competition_id.in_(cids)).delete(synchronize_session=False)
        s.query(Team).filter(Team.name.like(f"{CODE} %")).delete(synchronize_session=False)
        s.query(Competition).filter(Competition.id.in_(cids)).delete(synchronize_session=False)


class World:
    """One competition, real teams T0..T7 (provider ids TG1t<i>), the placeholder team P (provider id "345") and a team
    NAMED like the placeholder without its id (T5's). `src` is the source the rows and teams are keyed by."""

    def __init__(self, src=SRC):
        self.src, self.ids = src, {}
        init_db()
        _drop()
        with session_scope() as s:
            c = Competition(sport=Sport.NFL, code=CODE, name=CODE, area="US", type="LEAGUE")
            ts = [Team(sport=Sport.NFL, name=f"{CODE} T{i}", external_ids={src: f"{CODE}t{i}"}) for i in range(8)]
            p = Team(sport=Sport.NFL, name=f"{CODE} placeholder by id", external_ids={src: PLACEHOLDER_TEAM_ID})
            tbd = Team(sport=Sport.NFL, name=f"{CODE} TBD", external_ids={src: f"{CODE}tbd"})
            # a team holding the placeholder's id only as a MERGED id (team_merge's "<source>_also"): not P (533 Q2)
            also = Team(sport=Sport.NFL, name=f"{CODE} merged", external_ids={src: f"{CODE}t8",
                                                                            f"{src}_also": [PLACEHOLDER_TEAM_ID]})
            s.add_all([c, *ts, p, tbd, also])
            s.flush()
            self.cid, self.t, self.p, self.tbd, self.also = c.id, [x.id for x in ts], p.id, tbd.id, also.id

    def team(self, k):
        return {"P": self.p, "TBD": self.tbd}.get(k, self.t[k] if isinstance(k, int) else None)

    def sid(self, k):
        return {"P": PLACEHOLDER_TEAM_ID, "TBD": f"{CODE}tbd"}.get(k, f"{CODE}t{k}")

    def row(self, key, h, a, sid, when, status=MatchStatus.SCHEDULED, score=None, ext=None):
        with session_scope() as s:
            m = Match(sport=Sport.NFL, competition_id=self.cid, season="2026", utc_date=when, status=status,
                      home_team_id=self.team(h), away_team_id=self.team(a), external_ids={self.src: sid, **(ext or {})},
                      home_score=score[0] if score else None, away_score=score[1] if score else None)
            s.add(m)
            s.flush()
            self.ids[key] = m.id

    def nm(self, h, a, sid, when, status=MatchStatus.SCHEDULED):
        return NormalizedMatch(sport=Sport.NFL, competition_code=CODE, season="2026", utc_date=when, status=status,
                               home_team_source_id=self.sid(h), away_team_source_id=self.sid(a), source=self.src,
                               source_id=sid, status_raw="NS")


class Provider:
    def __init__(self, games):
        self.games, self.calls = games, []

    def get_game(self, sid, code):
        self.calls.append(("id", sid))
        hit = [g for g in self.games if g.source_id == sid]
        return (True, hit[0]) if hit else (False, None)

    def list_matches(self, code, season=None, date_from=None, date_to=None):
        self.calls.append(("date", date_from))
        return [g for g in self.games if g.utc_date.strftime("%Y-%m-%d") == date_from]


@pytest.fixture
def world():
    w = World()
    yield w
    _drop()



def _actions(r):
    return {p["id"]: p for p in r["plan"]}


def _state(mid):
    with session_scope() as s:
        m = s.get(Match, mid)
        return None if m is None else (m.status, dict(m.external_ids or {}), m.home_score, m.away_score)


def _count():
    with session_scope() as s:
        cid = s.execute(select(Competition.id).where(Competition.code == CODE)).scalar_one()
        return s.execute(select(func.count()).select_from(Match).where(Match.competition_id == cid)).scalar()


def test_the_placeholder_is_read_by_primary_id_and_only_where_the_fill_serves(world):
    """533 Q2: the primary id, as the fill reads it; the plan's (b): empty for a source the fill does not serve. The
    team NAMED like the placeholder is not P (never by name)."""
    assert SRC in REKEY_SOURCES and OTHER_SRC not in REKEY_SOURCES
    with session_scope() as s:
        p = md.placeholder_team_ids(s, Sport.NFL, SRC)
        assert world.p in p and world.tbd not in p and not set(world.t) & p
        assert world.also not in p                         # the primary id only, never a merged one (533 Q2)
        assert md.placeholder_team_ids(s, Sport.NFL, OTHER_SRC) == frozenset()


# ------------------------------------------------------------------------------------------------ --orphans (plan (e))

def test_t1_two_placeholder_games_30h_apart_are_not_merged(world):
    """T1: (P,P) games 30h apart, one stale and absent, the other live: today one component and a merge (H1 MERGE);
    guarded, each P row stands alone, and the absent one is refused before any search."""
    world.row("stale", "P", "P", "9001", PAST)
    world.row("live", "P", "P", "9002", PAST + timedelta(hours=30))
    prov = Provider([world.nm("P", "P", "9002", PAST + timedelta(hours=30))])
    r = md.orphans(CODE, prov, source=SRC, apply=True, now=NOW)
    a = _actions(r)
    assert a[world.ids["stale"]]["action"] == "refused"
    assert a[world.ids["stale"]]["why"] == md.PLACEHOLDER_REFUSAL
    assert "merge" not in r["counts"] and r["counts"]["refused"] == 1
    assert _count() == 2                                                       # nothing deleted
    assert _state(world.ids["stale"])[0] == MatchStatus.SCHEDULED
    assert ("date", (PAST).strftime("%Y-%m-%d")) not in prov.calls             # no date search for it


def test_t2_an_unheld_placeholder_listing_does_not_relink(world):
    """T2: one unheld (P,P) listing at +1d: today the absent (P,P) row matches it by "345" and relinks to another game
    (H2 RELINK); guarded, refused, its id unchanged."""
    world.row("stale", "P", "P", "9101", PAST)
    prov = Provider([world.nm("P", "P", "9199", PAST + timedelta(days=1))])
    r = md.orphans(CODE, prov, source=SRC, apply=True, now=NOW)
    p = _actions(r)[world.ids["stale"]]
    assert p["action"] == "refused" and p["why"] == md.PLACEHOLDER_REFUSAL
    st = _state(world.ids["stale"])
    assert st[0] == MatchStatus.SCHEDULED and st[1][SRC] == "9101" and f"{SRC}_prev" not in st[1]


def test_t3_a_placeholder_on_one_side_is_refused_and_stays_scheduled(world):
    """T3: (P,B) with (X,B) listed: today no search can match P, so it is planned an orphan and marked STALE_ORPHAN at
    apply (H3 ORPHAN); guarded, refused and still SCHEDULED after --apply; the other side is never searched alone."""
    world.row("pb", "P", 1, "9201", PAST)
    prov = Provider([world.nm(2, 1, "9299", PAST)])
    r = md.orphans(CODE, prov, source=SRC, apply=True, now=NOW)
    p = _actions(r)[world.ids["pb"]]
    assert p["action"] == "refused" and p["why"] == md.PLACEHOLDER_REFUSAL
    assert "orphan" not in r["counts"]
    assert _state(world.ids["pb"])[0] == MatchStatus.SCHEDULED
    assert not [c for c in prov.calls if c[0] == "date"]


def test_t4_a_found_placeholder_row_keeps_its_by_id_path(world):
    """T4: a found P row whose id serves (X,Y) keeps its by-id path and its label (the plan's (c))."""
    world.row("found", "P", 1, "9301", PAST)
    prov = Provider([world.nm(3, 4, "9301", PAST)])
    r = md.orphans(CODE, prov, source=SRC, apply=False, now=NOW)
    assert _actions(r)[world.ids["found"]]["action"] == "live_other_game"


def test_t5_a_team_named_like_the_placeholder_takes_todays_path(world):
    """T5: a team named TBD without the id "345" is not P (never by name): planned an orphan, as today."""
    world.row("tbd", "TBD", 1, "9401", PAST)
    prov = Provider([world.nm(2, 1, "9499", PAST)])
    r = md.orphans(CODE, prov, source=SRC, apply=False, now=NOW)
    assert _actions(r)[world.ids["tbd"]]["action"] == "orphan"


def test_t6_a_real_twin_beside_placeholder_rows_merges_as_today(world):
    """T6: a real pair's stale twin beside (P,P) rows: the real pair merges as today; the P rows are untouched."""
    world.row("real_old", 3, 2, "9501", NOW + timedelta(days=2))
    world.row("real_new", 3, 2, "9502", NOW + timedelta(days=2, hours=30))
    world.row("pp", "P", "P", "9503", PAST)
    prov = Provider([world.nm(3, 2, "9502", NOW + timedelta(days=2, hours=30))])
    r = md.orphans(CODE, prov, source=SRC, apply=True, now=NOW)
    a = _actions(r)
    assert a[world.ids["real_old"]]["action"] == "merge"
    assert a[world.ids["pp"]]["action"] == "refused"
    assert _state(world.ids["real_new"]) is None or _state(world.ids["real_old"]) is None    # one row of the pair left
    assert _state(world.ids["pp"])[0] == MatchStatus.SCHEDULED


def test_t7_a_source_outside_the_fill_takes_todays_path():
    """T7: a source outside REKEY_SOURCES: no P, so the (P,P) twin merges as today (the plan's (b), the fill's gate)."""
    w = World(src=OTHER_SRC)
    try:
        w.row("stale", "P", "P", "9601", PAST)
        w.row("live", "P", "P", "9602", PAST + timedelta(hours=30))
        prov = Provider([w.nm("P", "P", "9602", PAST + timedelta(hours=30))])
        r = md.orphans(CODE, prov, source=OTHER_SRC, apply=False, now=NOW)
        assert _actions(r)[w.ids["stale"]]["action"] == "merge"
        with session_scope() as s:
            pairs, rc = md.find_pairs(s, CODE, OTHER_SRC)
        assert "refused_placeholder_team" not in rc
    finally:
        _drop()


# ----------------------------------------------------------------------------------------------- find_pairs (533 Q5)

@pytest.mark.parametrize("pair", [("P", "P"), ("P", 1), (1, "P")], ids=["PP", "PB", "BP"])
def test_n1_find_pairs_skips_a_placeholder_pair_under_its_own_count(world, pair):
    """N1: two rows of one stored pair with P on a side, 2h apart, distinct ids: today a pair and --apply merges them;
    guarded, one skip under its own count, and --apply writes nothing."""
    world.row("a", *pair, "9701", NOW + timedelta(days=1))
    world.row("b", *pair, "9702", NOW + timedelta(days=1, hours=2))
    with session_scope() as s:
        pairs, rc = md.find_pairs(s, CODE, SRC)
    assert pairs == [] and rc["refused_placeholder_team"] == 1
    r = md.run(CODE, SRC, apply=True)
    assert r["merged"] == 0 and r["report"]["refused_placeholder_team"] == 1 and _count() == 2


@pytest.mark.parametrize("shape", ["three-rows", "same-id"])
def test_n1_the_placeholder_skip_comes_before_the_other_refusals(world, shape):
    """533 Q5's "one skip, its own count": a placeholder cluster of three rows, or a placeholder pair sharing one id, is
    counted under refused_placeholder_team alone, never under refused_cluster_gt2 or refused_same_or_missing_source_id."""
    t0 = NOW + timedelta(days=1)
    if shape == "three-rows":
        for i, k in enumerate(("a", "b", "c")):
            world.row(k, "P", "P", f"975{i}", t0 + timedelta(hours=i))
    else:
        world.row("a", "P", 1, "9760", t0)
        world.row("b", "P", 1, "9760", t0 + timedelta(hours=1))
    with session_scope() as s:
        pairs, rc = md.find_pairs(s, CODE, SRC)
    assert pairs == [] and dict(rc) == {"refused_placeholder_team": 1}


def test_n2_the_count_is_its_own_and_a_real_pair_still_merges(world):
    """N2: the placeholder skip is counted apart from the existing refusals, and a real pair beside it merges as today."""
    world.row("pa", "P", "P", "9801", NOW + timedelta(days=1))
    world.row("pb", "P", "P", "9802", NOW + timedelta(days=1, hours=2))
    world.row("ra", 1, 2, "9803", NOW + timedelta(days=1))
    world.row("rb", 1, 2, "9804", NOW + timedelta(days=1, hours=2))
    r = md.run(CODE, SRC, apply=True)
    assert r["merged"] == 1 and r["report"] == {"refused_placeholder_team": 1}
    assert _count() == 3 and _state(world.ids["pa"]) and _state(world.ids["pb"])


def test_n3_two_played_rows_whose_scores_differ_are_not_merged(world):
    """N3, the case of 703 item 5 / 711 item 7(d): one game held twice under two provider ids, both played, the scores
    differ. Today --apply keeps the lower id and writes the newer row's score onto it; guarded, refused under its own
    count, both rows and both scores unchanged. Which row is right is not the code's to choose (law 4)."""
    when = PAST - timedelta(days=20)
    world.row("labelled", 1, 2, "9901", when, MatchStatus.FINISHED, score=(31, 24), ext={f"{SRC}_prev": ["9900"]})
    world.row("bare", 1, 2, "9902", when, MatchStatus.FINISHED, score=(28, 21))
    with session_scope() as s:
        pairs, rc = md.find_pairs(s, CODE, SRC)
    assert pairs == [] and rc["refused_contradicting_scores"] == 1
    r = md.run(CODE, SRC, apply=True)
    assert r["merged"] == 0 and _count() == 2
    assert _state(world.ids["labelled"])[2:] == (31, 24) and _state(world.ids["bare"])[2:] == (28, 21)


@pytest.mark.parametrize("scores", [((31, 24), (31, 24)), ((31, 24), None), (None, None)],
                         ids=["equal", "one-unplayed", "both-unplayed"])
def test_n3_scores_that_agree_or_are_absent_take_todays_path(world, scores):
    """N3's other side: equal scores, or a side with none, pair as today (only a contradiction is refused)."""
    when = NOW + timedelta(days=1) if scores == (None, None) else PAST - timedelta(days=20)
    st = MatchStatus.FINISHED
    world.row("a", 1, 2, "9911", when, st if scores[0] else MatchStatus.SCHEDULED, score=scores[0])
    world.row("b", 1, 2, "9912", when + timedelta(hours=1), st if scores[1] else MatchStatus.SCHEDULED,
              score=scores[1])
    with session_scope() as s:
        pairs, rc = md.find_pairs(s, CODE, SRC)
    assert len(pairs) == 1 and "refused_contradicting_scores" not in rc


@pytest.mark.parametrize("newer_key, kept", [("mismatch", "mismatch"), ("reversed", "reversed"), (None, None)],
                         ids=["mismatch", "reversed", "none"])
def test_n4_the_pair_merge_keeps_the_deleted_rows_orientation_key_with_its_id(world, newer_key, kept):
    """N4, 652 item 3(e): on the pair path (take_state) the keeper takes the deleted newer row's provider id, and with it
    that row's orientation key, mismatch included; where the newer row had none, the keeper's own key goes (295 item
    5(a): the key is the id's row's, never the other row's). The guard does not change merge()."""
    world.row("keeper", 1, 2, "9921", NOW + timedelta(days=1), ext={PROVIDER_ORIENTATION_KEY: "reversed"})
    world.row("newer", 1, 2, "9922", NOW + timedelta(days=1, hours=2),
              ext={PROVIDER_ORIENTATION_KEY: newer_key} if newer_key else None)
    r = md.run(CODE, SRC, apply=True)
    assert r["merged"] == 1 and _state(world.ids["newer"]) is None
    ext = _state(world.ids["keeper"])[1]
    assert ext[SRC] == "9922" and ext.get(PROVIDER_ORIENTATION_KEY) == kept


@pytest.mark.parametrize("args", [(), ("--apply", "--backup", "x.backup")], ids=["dry-run", "apply"])
def test_the_cli_prints_the_count_with_no_routine_line_and_exits_0(world, monkeypatch, args):
    """The CLI's pair path: a placeholder pair refused at detection is a duplicate reported for review, not the routine
    "no duplicate pairs" state (as refused_cluster_gt2, tests/test_dedupe_exit.py); exit 0; --apply writes nothing."""
    from click.testing import CliRunner

    import cli as climod
    world.row("a", "P", 1, "9931", NOW + timedelta(days=1))
    world.row("b", "P", 1, "9932", NOW + timedelta(days=1, hours=2))
    monkeypatch.setattr(climod, "_verify_backup", lambda *a, **k: "verified (test)")   # law 5's check: not under test
    res = CliRunner().invoke(climod.cli, ["dedupe-matches", "--competition", CODE, *args])
    assert res.exit_code == 0, res.output
    assert "duplicate pairs 0 · {'refused_placeholder_team': 1}" in res.output, res.output
    assert md.NOTHING_TO_MERGE_LINE not in res.output
    assert _count() == 2
