"""RETIRE COLLEGE NFL ROWS (ARCHITECT 2026-11-25 16:44 ET, addendum 545 items 1 and 2; #1127): the command
retire-college-nfl-rows, built to DEV 3's plan as ruled (src/ingestion/college_nfl_retire.py). Verbatim, 545 item 1:
"Q1. DELETE, after every count is zero. [...] Q2. EVERY SEASON. [...] Q3. ALL OF THEM: no twin or two, the pair
reversed, another kickoff within 12 hours, a score the NFL row lacks or contradicts, any row that hangs on it, and the
row whose id is the table's highest. Q4. BOTH. An NFL set of more than 32, or a set team with no NFL row, refuses the
whole run [...] And a membership stays while its team still holds a college match the command did not remove. Q5. NO
OVERRIDE IN THIS BUILD. A refused row stays, named, and exits 2. [...] Q6. YES: the placeholder is exempt, by its
primary id, in PR-A and in the command's set, each pinned with a test in which the placeholder holds an NFL membership
(527 item 1(7))."

Every test runs the command through CliRunner on a throwaway DB of its own (fresh_db, under pytest's tmp_path), with
synthetic teams, ids and scores; a copy is made with SQLite's backup API under tmp_path. Nothing here opens data/ or
a real database; the --db fence's data/ is pointed at a folder under tmp_path, except where the real fence's path
check is pinned (a path under the repo's data/ that does not exist, refused before anything is read)."""
import hashlib
import inspect
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import select, text

import cli
from src.db.schema import Competition, CompetitionTeam, Match, MatchStatus, Result, Sport, Team, TeamRating
from src.ingestion import college_nfl_retire as cnr
from src.ingestion import match_dedupe as md
from src.ingestion.placeholder import PLACEHOLDER_TEAM_ID
from tests.test_match_series_fields import fresh_db  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
AF = "api_american_football"
K = datetime(2026, 11, 22, 18, 0)
CMD = "retire-college-nfl-rows"
DRY = "DRY-RUN (nothing written)"


# ------------------------------------------------------------------------------------------------ helpers ----

def _s():
    from src.db.database import session_scope
    return session_scope()


def _comps(codes=("NCAA", "NFL")):
    with _s() as s:
        out = {}
        for code in codes:
            c = s.execute(select(Competition).where(Competition.code == code)).scalar_one_or_none()
            if c is None:
                c = Competition(sport=Sport.NFL, code=code, name=code, area="USA", type="LEAGUE", external_ids={})
                s.add(c)
                s.flush()
            out[code] = c.id
        return out


def _team(pid, name, nfl=(), ncaa=(), ext=None):
    """A Sport.NFL team with provider id `pid` (or `ext`), its NFL and college memberships by season: its id."""
    comps = _comps()
    with _s() as s:
        t = Team(sport=Sport.NFL, name=name, external_ids=dict(ext or {AF: pid}))
        s.add(t)
        s.flush()
        for code, seasons in (("NFL", nfl), ("NCAA", ncaa)):
            for season in seasons:
                s.add(CompetitionTeam(competition_id=comps[code], team_id=t.id, season=season))
        return t.id


def _match(code, home, away, utc=K, status=MatchStatus.FINISHED, season="2026", score=(21, 17), **kw):
    comps = _comps()
    hs, as_ = score if score is not None else (None, None)
    ftr = kw.pop("full_time_result", None if hs is None else
                 (Result.HOME if hs > as_ else Result.AWAY if as_ > hs else Result.DRAW))
    with _s() as s:
        m = Match(sport=Sport.NFL, competition_id=comps[code], season=season, utc_date=utc, status=status,
                  home_team_id=home, away_team_id=away, home_score=hs, away_score=as_, full_time_result=ftr,
                  external_ids=kw.pop("external_ids", {}), **kw)
        s.add(m)
        s.flush()
        return m.id


def _set(mid, **cols):
    with _s() as s:
        m = s.get(Match, mid)
        for k, v in cols.items():
            setattr(m, k, v)


def _world(filler=True):
    """The 66178 shape: two NFL clubs (NFL and college memberships, 2026), their NFL game and its college twin (the
    same pair, kickoff and score), and a real college game between two college teams, the table's highest id."""
    a = _team("1", "Pro A", nfl=["2026"], ncaa=["2026"])
    b = _team("2", "Pro B", nfl=["2026"], ncaa=["2026"])
    x = _team("901", "College X", ncaa=["2026"])
    y = _team("902", "College Y", ncaa=["2026"])
    nfl = _match("NFL", a, b)
    col = _match("NCAA", a, b)
    real = _match("NCAA", x, y) if filler else None
    return {"a": a, "b": b, "x": x, "y": y, "nfl": nfl, "col": col, "real": real}


def run(*args):
    r = CliRunner().invoke(cli.cli, [CMD, *args])
    return r.exit_code, r.output.splitlines()


def _live(eng):
    return Path(eng.url.database).resolve()


def _fp(lines):
    got = [ln.split()[-1] for ln in lines if ln.startswith("  fingerprint ")]
    assert len(got) == 1, lines
    return got[0]


def _backup(eng, tmp_path, name="bk.db"):
    bk = tmp_path / name
    src, dst = sqlite3.connect(_live(eng)), sqlite3.connect(bk)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    return bk


def _rows(sql, **p):
    with _s() as s:
        return [tuple(r) for r in s.execute(text(sql), p).all()]


def _match_ids():
    return [r[0] for r in _rows("SELECT id FROM matches ORDER BY id")]


def _memberships(code):
    return _rows("SELECT ct.team_id, ct.season FROM competition_teams ct JOIN competitions c ON c.id = "
                 "ct.competition_id WHERE c.code = :c ORDER BY ct.team_id, ct.season", c=code)


def _nfl_side():
    """Every NFL match row, every NFL membership row and every teams row, all columns (byte-identical check)."""
    return (_rows("SELECT m.* FROM matches m JOIN competitions c ON c.id = m.competition_id WHERE c.code = 'NFL' "
                  "ORDER BY m.id"),
            _rows("SELECT ct.* FROM competition_teams ct JOIN competitions c ON c.id = ct.competition_id "
                  "WHERE c.code = 'NFL' ORDER BY ct.team_id, ct.season"),
            _rows("SELECT * FROM teams ORDER BY id"))


def _n_refs():
    return len({(t.name, c.name) for t, c, _u in md._fk_tables()})


def _set_line(ids, exempt=()):
    return (f"  NFL set: {len(ids)} team(s) holding a membership of the NFL competition, any season: "
            f"{', '.join(str(i) for i in ids) or 'none'} · the placeholder exempt by its primary id: "
            + (", ".join(f"team {t}" for t in exempt) or "none"))


def _refs_line():
    n = _n_refs()
    return f"  references to matches.id: ORM {n} · live {n} · agree · references to competition_teams: live 0"


def _mline(mid, home, away, tail, season="2026", utc=K, status="FINISHED", score="21-17", orient="none"):
    return (f"  [match] {mid} season {season} {utc.isoformat()} home {home} away {away} status {status} score "
            f"{score} provider_orientation {orient}: {tail}")


def _filler(typ: str):
    t = (typ or "").upper()
    if "INT" in t:
        return 1
    if any(k in t for k in ("FLOAT", "REAL", "NUMERIC", "DECIMAL", "DOUBLE")):
        return 1.0
    if "BOOL" in t:
        return 0
    if "DATE" in t or "TIME" in t:
        return "2026-01-01 00:00:00"
    if "JSON" in t:
        return "{}"
    return "x"


def _insert(table, **over):
    """One row in `table` by raw SQL: every NOT NULL column with no default filled by its type, `over` on top."""
    with _s() as s:
        cols = s.execute(text(f'PRAGMA table_info("{table}")')).all()
        pks = [c for c in cols if c[5]]
        vals = {}
        for _cid, name, typ, notnull, dflt, pk in cols:
            if name in over:
                vals[name] = over[name]
            elif pk and len(pks) == 1 and "INT" in (typ or "").upper():
                continue                                    # the rowid
            elif notnull and dflt is None:
                vals[name] = _filler(typ)
        names = ", ".join(f'"{k}"' for k in vals)
        s.execute(text(f'INSERT INTO "{table}" ({names}) VALUES ({", ".join(":" + k for k in vals)})'), vals)


# ------------------------------------------------------------------------------------- the happy path ----

def test_the_66178_shape_dry_run_lists_both_writes_nothing_and_the_apply_deletes_both(fresh_db, tmp_path):
    w = _world()
    live = _live(fresh_db)
    before = hashlib.sha256(live.read_bytes()).hexdigest()
    rc, out = run()
    assert rc == 0, out
    fp = _fp(out)
    assert out == [
        f"RETIRE-COLLEGE-NFL-ROWS · {DRY} · live {live} (mode=ro)",
        _set_line([w["a"], w["b"]]),
        _refs_line(),
        _mline(w["col"], w["a"], w["b"], f"retire (NFL twin {w['nfl']})"),
        f"  [membership] team {w['a']} season 2026: retire",
        f"  [membership] team {w['b']} season 2026: retire",
        "  record rows on retired match ids: 0",
        f"  fingerprint {fp}",
        f"{CMD} · {DRY} · memberships 2 · matches 1 · refused 0",
    ]
    assert hashlib.sha256(live.read_bytes()).hexdigest() == before
    nfl_before = _nfl_side()

    bk = _backup(fresh_db, tmp_path)
    rc, out2 = run("--apply", "--backup", str(bk), "--fingerprint", fp)
    assert rc == 0, out2
    assert out2[0].startswith(f"backup verified: {bk.resolve()} · opened via uri mode=ro")
    assert out2[1] == f"RETIRE-COLLEGE-NFL-ROWS · APPLY · live {live} (one transaction, BEGIN IMMEDIATE, under the DB lock)"
    assert out2[2:-2] == out[1:-1]
    assert out2[-2:] == ["  rows deleted 3 (total_changes) · post-check ok",
                         f"{CMD} · APPLIED · memberships 2 · matches 1 · refused 0"]
    assert w["col"] not in _match_ids() and w["real"] in _match_ids() and w["nfl"] in _match_ids()
    assert _memberships("NCAA") == [(w["x"], "2026"), (w["y"], "2026")]
    assert _nfl_side() == nfl_before

    rc, out3 = run()                                                    # the second run finds nothing
    assert (rc, out3[-1]) == (0, cnr.NOTHING_LINE)


def test_every_season_is_found_and_retired(fresh_db, tmp_path):
    """545 Q2: memberships and matches of 2024, 2025 and 2026, every season."""
    seasons = ["2024", "2025", "2026"]
    a = _team("1", "Pro A", nfl=seasons, ncaa=seasons)
    b = _team("2", "Pro B", nfl=seasons, ncaa=seasons)
    pairs = []
    for i, season in enumerate(seasons):
        kick = K - timedelta(days=365 * (2 - i))
        pairs.append((_match("NFL", a, b, utc=kick, season=season), _match("NCAA", a, b, utc=kick, season=season)))
    filler = _match("NCAA", _team("901", "X"), _team("902", "Y"))
    rc, out = run()
    assert rc == 0, out
    for nfl, col in pairs:
        assert any(ln.startswith(f"  [match] {col} ") and ln.endswith(f": retire (NFL twin {nfl})") for ln in out)
    for t in (a, b):
        for season in seasons:
            assert f"  [membership] team {t} season {season}: retire" in out
    assert out[-1] == f"{CMD} · {DRY} · memberships 6 · matches 3 · refused 0"
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 0, out
    assert _match_ids() == sorted([n for n, _c in pairs] + [filler])
    assert _memberships("NCAA") == []


# -------------------------------------------------------------------------------------- Q3: the refusals ----

def _no_twin(w):
    _set(w["nfl"], utc_date=K + timedelta(days=2))
    return "no NFL twin (the same home and away, the equal kickoff, not STALE_ORPHAN or CANCELLED)"


def _two(w):
    n = _match("NFL", w["a"], w["b"])
    return f"two NFL twins: {w['nfl']}, {n}"


def _stale(w):
    _set(w["nfl"], status=MatchStatus.STALE_ORPHAN)
    return (f"no NFL twin (the same home and away, the equal kickoff, not STALE_ORPHAN or CANCELLED); at the equal "
            f"kickoff only {w['nfl']} STALE_ORPHAN")


def _cancelled(w):
    _set(w["nfl"], status=MatchStatus.CANCELLED)
    return (f"no NFL twin (the same home and away, the equal kickoff, not STALE_ORPHAN or CANCELLED); at the equal "
            f"kickoff only {w['nfl']} CANCELLED")


def _reversed_equal(w):
    n = _match("NFL", w["b"], w["a"], score=(17, 21))
    return f"the pair reversed in the NFL competition within 12h: {n}"


def _reversed_near(w):
    n = _match("NFL", w["b"], w["a"], utc=K + timedelta(hours=11), score=None, status=MatchStatus.SCHEDULED)
    return f"the pair reversed in the NFL competition within 12h: {n}"


def _other_kickoff_beside_twin(w):
    n = _match("NFL", w["a"], w["b"], utc=K + timedelta(hours=3))
    return f"the pair at another kickoff within 12h: {n}"


def _other_kickoff_alone(w):
    _set(w["nfl"], utc_date=K - timedelta(hours=12))
    return (f"no NFL twin (the same home and away, the equal kickoff, not STALE_ORPHAN or CANCELLED); the pair at "
            f"another kickoff within 12h: {w['nfl']}")


def _lacks(w):
    _set(w["nfl"], home_score=None, away_score=None, full_time_result=None, status=MatchStatus.SCHEDULED)
    return "a score the NFL row lacks: home_score, away_score, full_time_result"


def _contradicts(w):
    _set(w["nfl"], away_score=14)
    return "a score the NFL row contradicts: away_score"


def _contradicts_ht(w):
    _set(w["col"], home_score_ht=7, away_score_ht=3)
    _set(w["nfl"], home_score_ht=7, away_score_ht=0)
    return "a score the NFL row contradicts: away_score_ht"


def _contradicts_result(w):
    _set(w["nfl"], full_time_result=Result.AWAY)
    return "a score the NFL row contradicts: full_time_result"


def _observation(w):
    _insert("availability_observations", source="nhl_api_landing", status="complete", sport="NFL",
            match_id=w["col"], payload_sha256="x", fetched_at="2026-01-01 00:00:00")
    return "record rows on it: 1"


def _assertion(w):
    _insert("availability_observations", source="nhl_api_landing", status="complete", sport="NFL", match_id=None,
            payload_sha256="x", fetched_at="2026-01-01 00:00:00")
    with _s() as s:
        oid = s.execute(text("SELECT MAX(id) FROM availability_observations")).scalar()
    _insert("availability_assertions", observation_id=oid, sport="NFL", kind="inactive",
            recorded_at="2026-01-01 00:00:00", match_id=w["col"], player_name="Synthetic", source_team="SYN")
    return "record rows on it: 1"


REFUSALS = {"no twin": _no_twin, "two twins": _two, "a STALE_ORPHAN NFL row is no twin": _stale,
            "a CANCELLED NFL row is no twin": _cancelled, "reversed, the equal kickoff": _reversed_equal,
            "reversed within 12h": _reversed_near, "another kickoff beside the twin": _other_kickoff_beside_twin,
            "another kickoff alone": _other_kickoff_alone, "score lacks": _lacks, "score contradicts": _contradicts,
            "half-time contradicts": _contradicts_ht, "full_time_result contradicts": _contradicts_result,
            "an observation on it": _observation, "an assertion on it": _assertion}


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_each_refusal_keeps_the_row_named_and_exits_2(fresh_db, tmp_path, case):
    """545 Q3 and Q5: refused, named with its reason, the row stays; the team's memberships stay with it (Q4)."""
    w = _world()
    reason = REFUSALS[case](w)
    rc, out = run()
    assert rc == 2, out
    line = [ln for ln in out if ln.startswith(f"  [match] {w['col']} ")]
    assert len(line) == 1 and line[0].endswith(f": REFUSED — {reason}"), (line, reason)
    for t in (w["a"], w["b"]):
        assert (f"  [membership] team {t} season 2026: REFUSED — team {t} still holds college match(es) this run "
                f"does not remove: {w['col']}") in out
    assert out[-1] == f"{CMD} · {DRY} · memberships 0 · matches 0 · refused 3"
    before = (_match_ids(), _memberships("NCAA"))
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 2 and out[-1] == f"{CMD} · APPLIED · memberships 0 · matches 0 · refused 3", out
    assert (_match_ids(), _memberships("NCAA")) == before


@pytest.mark.parametrize("ref", sorted({(t.name, c.name) for t, c, _u in md._fk_tables()}))
def test_a_row_hanging_on_it_by_any_reference_refuses_it(fresh_db, ref):
    """545 Q3 "any row that hangs on it": every column referencing matches.id (the ORM's list, the live file's
    agreeing), one row each."""
    w = _world()
    table, col = ref
    _insert(table, **{col: w["col"]})
    rc, out = run()
    assert rc == 2, out
    line = [ln for ln in out if ln.startswith(f"  [match] {w['col']} ")]
    assert line and line[0].endswith(f": REFUSED — rows hang on it: {table}.{col} 1"), line


def test_the_tables_highest_id_is_refused(fresh_db):
    """545 Q3: matches.id has no AUTOINCREMENT; the next insert would reuse the highest id."""
    w = _world(filler=False)
    rc, out = run()
    assert rc == 2
    assert _mline(w["col"], w["a"], w["b"], f"REFUSED — its id is the table's highest (MAX(matches.id) {w['col']})"
                  ) in out


def test_a_retired_twin_beside_a_live_one_is_still_one_twin(fresh_db):
    w = _world()
    _match("NFL", w["a"], w["b"], status=MatchStatus.STALE_ORPHAN)
    rc, out = run()
    assert rc == 0 and _mline(w["col"], w["a"], w["b"], f"retire (NFL twin {w['nfl']})") in out


def test_the_provider_orientation_mark_is_printed_and_goes_with_the_row(fresh_db):
    w = _world()
    _set(w["col"], external_ids={AF: "66178", "provider_orientation": "mismatch"})
    rc, out = run()
    assert rc == 0
    assert _mline(w["col"], w["a"], w["b"], f"retire (NFL twin {w['nfl']})", orient="mismatch") in out


# ----------------------------------------------------------------------------------- Q4: the two guards ----

def _assert_whole_run_refused(rc, out, reason):
    assert rc == 2, out
    assert f"{cnr.WHOLE_RUN}: {reason}" in out
    assert not any(ln.startswith("  [match]") or ln.startswith("  [membership]") or "fingerprint" in ln
                   for ln in out)
    assert out[-1] == f"{CMD} · {DRY} · memberships 0 · matches 0 · REFUSED (the whole run)"


def test_a_set_of_more_than_32_refuses_the_whole_run(fresh_db):
    w = _world()
    extra = [_team(str(100 + i), f"Pro {i}", nfl=["2026"]) for i in range(31)]
    for i, t in enumerate(extra):
        _match("NFL", t, extra[(i + 1) % len(extra)], utc=K + timedelta(days=i + 1))
    ids = sorted([w["a"], w["b"], *extra])
    assert len(ids) == 33
    before = (_match_ids(), _memberships("NCAA"))
    rc, out = run()
    _assert_whole_run_refused(rc, out, f"the NFL set holds 33 teams, more than 32: {', '.join(map(str, ids))}")
    assert (_match_ids(), _memberships("NCAA")) == before


def test_a_set_team_with_no_nfl_row_refuses_the_whole_run(fresh_db):
    w = _world()
    lone = _team("77", "Listed Only", nfl=["2025"], ncaa=["2025"])
    rc, out = run()
    _assert_whole_run_refused(rc, out, f"set team(s) with no matches row in the NFL competition (any season, any "
                                       f"status): {lone}")
    assert w["col"] in _match_ids() and (lone, "2025") in _memberships("NCAA")


def test_a_membership_stays_while_its_team_holds_a_college_match_not_removed(fresh_db, tmp_path):
    """Q4's last sentence: team a also plays a real college opponent (refused: no NFL twin), so its membership stays;
    team b's only college match is retired, so b's membership goes."""
    w = _world()
    vs_college = _match("NCAA", w["a"], w["x"], utc=K + timedelta(days=7), season="2025")
    _match("NCAA", w["x"], w["y"], utc=K + timedelta(days=30))                    # keep the highest id elsewhere
    rc, out = run()
    assert rc == 2, out
    assert (f"  [membership] team {w['a']} season 2026: REFUSED — team {w['a']} still holds college match(es) this "
            f"run does not remove: {vs_college}") in out
    assert f"  [membership] team {w['b']} season 2026: retire" in out
    assert out[-1] == f"{CMD} · {DRY} · memberships 1 · matches 1 · refused 2"
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 2 and out[-1] == f"{CMD} · APPLIED · memberships 1 · matches 1 · refused 2", out
    assert out[-2] == "  rows deleted 2 (total_changes) · post-check ok"
    assert w["col"] not in _match_ids() and vs_college in _match_ids()
    assert (w["a"], "2026") in _memberships("NCAA") and (w["b"], "2026") not in _memberships("NCAA")


def test_team_ratings_on_the_college_competition_keep_that_teams_memberships(fresh_db):
    w = _world()
    with _s() as s:
        s.add(TeamRating(team_id=w["a"], competition_id=_comps()["NCAA"], rating_type="elo", value=1500.0,
                         as_of_date=K))
    rc, out = run()
    assert rc == 2
    assert f"  [membership] team {w['a']} season 2026: REFUSED — team_ratings on the college competition: 1" in out
    assert f"  [membership] team {w['b']} season 2026: retire" in out
    assert _mline(w["col"], w["a"], w["b"], f"retire (NFL twin {w['nfl']})") in out


# ---------------------------------------------------------------------------------- Q6: the placeholder ----

def test_the_placeholder_holding_an_nfl_membership_is_exempt_by_its_primary_id(fresh_db, tmp_path):
    """545 Q6 (527 item 1(7)): the placeholder holds an NFL membership, a college membership and college matches; it
    is not in the set, none of its rows is planned, and 32 real clubs beside it fire no guard."""
    w = _world()
    ph = _team(PLACEHOLDER_TEAM_ID, "TBD", nfl=["2026"], ncaa=["2026"])
    ph_games = [_match("NCAA", ph, w["x"], utc=K + timedelta(days=1), score=None, status=MatchStatus.SCHEDULED),
                _match("NCAA", w["y"], ph, utc=K + timedelta(days=2), score=None, status=MatchStatus.SCHEDULED)]
    extra = [_team(str(100 + i), f"Pro {i}", nfl=["2026"]) for i in range(30)]
    for i, t in enumerate(extra):
        _match("NFL", t, extra[(i + 1) % len(extra)], utc=K + timedelta(days=i + 1))
    _match("NCAA", w["x"], w["y"], utc=K + timedelta(days=60))
    ids = sorted([w["a"], w["b"], *extra])
    assert len(ids) == 32
    rc, out = run()
    assert rc == 0, out
    assert out[1] == _set_line(ids, exempt=[ph])
    assert not any(f"team {ph} season" in ln for ln in out if ln.startswith("  [membership]"))
    assert not any(ln.startswith(f"  [match] {g} ") for g in ph_games for ln in out)
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 0, out
    assert (ph, "2026") in _memberships("NCAA") and (ph, "2026") in _memberships("NFL")
    assert set(ph_games) <= set(_match_ids())


def test_a_team_carrying_the_placeholder_id_only_as_an_also_id_is_in_the_set(fresh_db):
    """"by its primary id": "345" under api_american_football_also is no placeholder (as PR-A pins it)."""
    w = _world()
    t = _team(None, "Merged Club", nfl=["2026"], ncaa=["2025"], ext={AF: "777", f"{AF}_also": [PLACEHOLDER_TEAM_ID]})
    _match("NFL", t, w["a"], utc=K + timedelta(days=3))
    _match("NCAA", w["x"], w["y"], utc=K + timedelta(days=30))
    rc, out = run()
    assert rc == 0, out
    assert out[1] == _set_line(sorted([w["a"], w["b"], t]))
    assert f"  [membership] team {t} season 2025: retire" in out


# ------------------------------------------------------------------------------- the references and record ----

def test_a_live_reference_the_orm_does_not_know_refuses_the_whole_run(fresh_db):
    _world()
    with _s() as s:
        s.execute(text("CREATE TABLE legacy_refs (id INTEGER PRIMARY KEY, match_id INTEGER REFERENCES matches(id))"))
    rc, out = run()
    _assert_whole_run_refused(rc, out, "the references to matches.id disagree: in the live file only: "
                                       "legacy_refs.match_id")
    n = _n_refs()
    assert (f"  references to matches.id: ORM {n} · live {n + 1} · DISAGREE · references to competition_teams: "
            f"live 0") in out


def test_a_live_reference_to_competition_teams_refuses_the_whole_run(fresh_db):
    _world()
    with _s() as s:
        s.execute(text("CREATE TABLE legacy_ct (id INTEGER PRIMARY KEY, team_id INTEGER "
                       "REFERENCES competition_teams(team_id))"))
    rc, out = run()
    _assert_whole_run_refused(rc, out, "a live foreign key names competition_teams: legacy_ct.team_id")


def test_an_unreadable_record_refuses_the_whole_run(fresh_db, monkeypatch):
    _world()
    monkeypatch.setattr(md, "_live_tables", lambda s: None)
    rc, out = run()
    _assert_whole_run_refused(rc, out, f"record rows on retired match ids: {md.RECORD_UNREADABLE}")


# ------------------------------------------------------------------------------------- the dry run reads ----

def test_the_dry_run_writes_nothing_and_reads_through_the_read_only_scope(fresh_db, monkeypatch):
    import src.db.database as db
    w = _world()
    live = _live(fresh_db)
    before = hashlib.sha256(live.read_bytes()).hexdigest()
    opened = []
    real = db.readonly_scope

    def spy():
        opened.append(1)
        return real()

    def boom():
        raise AssertionError("the dry run opened a read-write session")
    monkeypatch.setattr(db, "readonly_scope", spy)
    monkeypatch.setattr(db, "session_scope", boom)
    rc, out = run()
    assert rc == 0 and opened == [1], out
    assert _mline(w["col"], w["a"], w["b"], f"retire (NFL twin {w['nfl']})") in out
    assert hashlib.sha256(live.read_bytes()).hexdigest() == before


def test_no_database_file_is_refused_and_never_created(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    missing = tmp_path / "nowhere" / "none.db"
    eng = create_engine(f"sqlite:///{missing}")
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng))
    rc, out = run()
    assert rc == 2 and out == [f"no database at {missing.resolve()}; retire-college-nfl-rows never creates one — law 5"]
    assert not missing.exists() and not missing.parent.exists()


# ------------------------------------------------------------------------------------------------ --db copy ----

@pytest.fixture
def fake_data(tmp_path, monkeypatch):
    from src.walters import mlb_pitchers_gate as mp
    data = tmp_path / "fake-data"
    data.mkdir()
    monkeypatch.setattr(mp, "_data_dirs", lambda: [data.resolve()])
    return data


def test_the_copy_plans_exactly_what_the_live_dry_run_plans(fresh_db, tmp_path, fake_data):
    w = _world()
    rc, live_out = run()
    copy = _backup(fresh_db, tmp_path, "copy.db")
    sha = hashlib.sha256(copy.read_bytes()).hexdigest()
    rc2, out = run("--db", str(copy))
    assert (rc, rc2) == (0, 0), out
    assert out[0] == f"RETIRE-COLLEGE-NFL-ROWS · {DRY} · copy {copy.resolve()} (sha256 {sha}, mode=ro + immutable=1)"
    assert out[1:] == live_out[1:]
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == sha
    assert not any(copy.with_name(copy.name + s).exists() for s in ("-wal", "-shm", "-journal"))
    assert w["col"] in _match_ids()


def test_a_wal_mode_copy_with_no_sidecars_is_read_and_left_without_any(fresh_db, tmp_path, fake_data):
    """The production shape (198 item 6(ii)): a .backup copy of a WAL-mode DB is a WAL-mode file with no sidecars, which
    a plain mode=ro open cannot read without making them. immutable=1 reads it and leaves none."""
    _world()
    rc, live_out = run()
    copy = _backup(fresh_db, tmp_path, "walcopy.db")
    con = sqlite3.connect(copy)
    con.execute("PRAGMA journal_mode=WAL")
    con.commit()
    con.close()
    for sfx in ("-wal", "-shm", "-journal"):
        copy.with_name(copy.name + sfx).unlink(missing_ok=True)
    assert copy.read_bytes()[18:20] == b"\x02\x02"                       # the header says WAL
    sha = hashlib.sha256(copy.read_bytes()).hexdigest()
    rc2, out = run("--db", str(copy))
    assert (rc, rc2) == (0, 0), out
    assert out[1:] == live_out[1:]
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == sha
    assert not any(copy.with_name(copy.name + s).exists() for s in ("-wal", "-shm", "-journal"))


def test_a_copy_under_the_repos_data_is_refused_before_anything_is_read():
    p = ROOT / "data" / "no-such-copy-545.db"
    rc, out = run("--db", str(p))
    assert rc == 2 and out[0].startswith(f"RETIRE-COLLEGE-NFL-ROWS REFUSED: --db {p} resolves under the repo's data/")
    assert not p.exists()


def test_a_copy_with_a_sidecar_is_refused(fresh_db, tmp_path, fake_data):
    _world()
    copy = _backup(fresh_db, tmp_path, "copy.db")
    (tmp_path / "copy.db-wal").write_bytes(b"")
    rc, out = run("--db", str(copy))
    assert rc == 2 and out[0].startswith(f"RETIRE-COLLEGE-NFL-ROWS REFUSED: --db {copy} has a -wal sidecar")


def test_the_live_db_given_as_a_copy_is_refused(fresh_db, fake_data):
    rc, out = run("--db", str(_live(fresh_db)))
    assert rc == 2 and "is the live DB" in out[0]


def test_a_file_that_is_not_sqlite_is_refused(fresh_db, tmp_path, fake_data):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database at all" * 100)
    rc, out = run("--db", str(bad))
    assert rc == 2 and out[0].startswith(f"RETIRE-COLLEGE-NFL-ROWS REFUSED: --db {bad} cannot be read as this code's "
                                         "SQLite")


# ------------------------------------------------------------------------------------------- apply fences ----

@pytest.mark.parametrize("args, words", [
    (["--db", "x.db", "--apply"], "--db reads a copy and a copy is never written"),
    (["--backup", "x.db"], "--backup and --fingerprint are read only with --apply"),
    (["--fingerprint", "0" * 64], "--backup and --fingerprint are read only with --apply"),
    (["--apply", "--backup", "x.db"], "--apply without --fingerprint"),
    (["--apply", "--backup", "x.db", "--fingerprint", "ABC"], "is not the 64 lower-case hex characters"),
    (["--apply", "--fingerprint", "0" * 64], "REFUSED [check: --backup given]"),
])
def test_the_usage_fences_exit_2_and_write_nothing(fresh_db, args, words):
    w = _world()
    rc, out = run(*args)
    assert rc == 2 and words in "\n".join(out), out
    assert w["col"] in _match_ids()


def test_a_fingerprint_other_than_the_plans_is_refused_and_nothing_written(fresh_db, tmp_path):
    w = _world()
    rc, out = run()
    fp = _fp(out)
    _match("NCAA", w["a"], w["b"], utc=K + timedelta(days=200), season="2027")   # the DB changed since the dry run
    bk = _backup(fresh_db, tmp_path)
    before = (_match_ids(), _memberships("NCAA"))
    rc, out = run("--apply", "--backup", str(bk), "--fingerprint", fp)
    assert rc == 2, out
    assert any(ln.startswith(f"REFUSED (nothing written): --fingerprint {fp} is not this read's ") for ln in out)
    assert out[-1] == f"{CMD} · APPLY (nothing written) · memberships 0 · matches 0 · REFUSED (fingerprint)"
    assert (_match_ids(), _memberships("NCAA")) == before


def _season(w):
    _set(w["col"], season="2025")


def _score(w):
    _set(w["col"], home_score=24, away_score=17)
    _set(w["nfl"], home_score=24, away_score=17)


def _status(w):
    _set(w["col"], status=MatchStatus.SCHEDULED, home_score=None, away_score=None, full_time_result=None)


def _orientation(w):
    _set(w["col"], external_ids={AF: "66178", "provider_orientation": "mismatch"})


@pytest.mark.parametrize("change", [_season, _score, _status, _orientation],
                         ids=["season", "score", "status", "provider_orientation"])
def test_a_row_still_eligible_whose_printed_state_changed_is_refused(fresh_db, tmp_path, change):
    """Codex P1 on #1217: the fingerprint is over every line the operator read, so a row that is still planned
    retire but no longer prints as it did refuses the apply, nothing written."""
    w = _world()
    rc, out = run()
    assert rc == 0, out
    fp = _fp(out)
    change(w)
    rc, mid = run()
    assert rc == 0 and f"retire (NFL twin {w['nfl']})" in "\n".join(mid), mid   # still eligible
    assert _fp(mid) != fp
    before = (_match_ids(), _memberships("NCAA"))
    rc, out2 = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", fp)
    assert rc == 2, out2
    assert out2[-1] == f"{CMD} · APPLY (nothing written) · memberships 0 · matches 0 · REFUSED (fingerprint)"
    assert (_match_ids(), _memberships("NCAA")) == before


def test_the_live_db_or_a_hard_link_to_it_is_refused_as_the_backup(fresh_db, tmp_path):
    """Codex P1 on #1217: _verify_backup checks the place, the integrity and the count, not the file; the live
    file (or a hard link to it) passes those and is no recovery copy."""
    import os
    w = _world()
    rc, out = run()
    fp = _fp(out)
    live = _live(fresh_db)
    link = tmp_path / "link.db"
    os.link(live, link)
    for bk in (live, link):
        rc, out2 = run("--apply", "--backup", str(bk), "--fingerprint", fp)
        assert rc == 2, out2
        assert "REFUSED [check: not the live DB]" in "\n".join(out2), out2
        assert w["col"] in _match_ids()


def test_a_backup_behind_the_live_db_is_refused(fresh_db, tmp_path):
    w = _world()
    rc, out = run()
    bk = _backup(fresh_db, tmp_path)
    _match("NCAA", w["x"], w["y"], utc=K + timedelta(days=90))
    rc, out2 = run("--apply", "--backup", str(bk), "--fingerprint", _fp(out))
    assert rc == 2 and "REFUSED [check: matches count = live]" in "\n".join(out2), out2
    assert w["col"] in _match_ids()


# ------------------------------------------------------------------------------------------ the rollback ----

def test_a_post_check_failure_rolls_back_everything(fresh_db, tmp_path, monkeypatch):
    w = _world()
    rc, out = run()
    before = (_match_ids(), _memberships("NCAA"), _nfl_side())
    monkeypatch.setattr(cnr, "post_check", lambda *a, **k: ["injected"])
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 1, out
    assert out[-2:] == [f"{cnr.ROLLED_BACK}: injected",
                        f"{CMD} · APPLY (nothing written) · memberships 0 · matches 0 · ROLLED BACK"]
    assert (_match_ids(), _memberships("NCAA"), _nfl_side()) == before
    assert w["col"] in _match_ids()


def test_an_error_after_the_deletes_rolls_back_everything(fresh_db, tmp_path, monkeypatch):
    _world()
    rc, out = run()
    before = (_match_ids(), _memberships("NCAA"), _nfl_side())
    real = cnr.delete_planned

    def then_fail(conn, plan):
        real(conn, plan)
        raise RuntimeError("injected after the deletes")
    monkeypatch.setattr(cnr, "delete_planned", then_fail)
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 1, out
    assert f"{cnr.ROLLED_BACK}: RuntimeError: injected after the deletes" in out
    assert (_match_ids(), _memberships("NCAA"), _nfl_side()) == before


def test_the_post_check_counts_total_changes_against_the_plan(fresh_db, tmp_path, monkeypatch):
    """A delete that touched more rows than planned (simulated: one extra NFL membership deleted inside the same
    transaction) fails the post-check on total_changes and on the NFL count, and rolls back."""
    _world()
    rc, out = run()
    before = (_match_ids(), _memberships("NCAA"), _nfl_side())
    real = cnr.delete_planned

    def one_more(conn, plan):
        real(conn, plan)
        conn.exec_driver_sql("DELETE FROM competition_teams WHERE rowid = (SELECT MIN(rowid) FROM competition_teams "
                             "WHERE competition_id = (SELECT id FROM competitions WHERE code = 'NFL'))")
    monkeypatch.setattr(cnr, "delete_planned", one_more)
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 1, out
    assert any(ln.startswith(f"{cnr.ROLLED_BACK}: total_changes moved by 4, not the 3 planned") and
               "nfl memberships: 1, expected 2" in ln for ln in out), out
    assert (_match_ids(), _memberships("NCAA"), _nfl_side()) == before


# --------------------------------------------------------------------------------------- nothing to retire ----

def test_the_apply_holds_the_db_lock_and_the_reads_never_take_it(fresh_db, tmp_path, monkeypatch, fake_data):
    """Plan (e): the apply runs under the chains' DB lock (service._db_lock); the dry run and --db never take it."""
    import contextlib
    from src.ingestion import service
    state = {"held": False, "entered": 0, "applied_inside": None}

    @contextlib.contextmanager
    def lock():
        state["entered"] += 1
        state["held"] = True
        try:
            yield
        finally:
            state["held"] = False

    real_apply = cnr.apply

    def spy(*a, **k):
        state["applied_inside"] = state["held"]
        return real_apply(*a, **k)

    monkeypatch.setattr(service, "_db_lock", lock)
    monkeypatch.setattr(cnr, "apply", spy)
    _world()
    rc, out = run()
    assert rc == 0 and state["entered"] == 0, out
    rc, _ = run("--db", str(_backup(fresh_db, tmp_path, "c.db")))
    assert rc == 0 and state["entered"] == 0
    rc, out2 = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 0, out2
    assert state["entered"] == 1 and state["applied_inside"] is True and state["held"] is False


def test_a_whole_run_guard_that_appears_after_the_dry_run_refuses_the_apply(fresh_db, tmp_path):
    """The fingerprint leaves the guards out, so the apply checks them again inside its own transaction."""
    w = _world()
    rc, out = run()
    assert rc == 0, out
    fp = _fp(out)
    with _s() as s:
        s.execute(text("CREATE TABLE legacy_refs (id INTEGER PRIMARY KEY, match_id INTEGER REFERENCES matches(id))"))
    bk = _backup(fresh_db, tmp_path)
    before = (_match_ids(), _memberships("NCAA"))
    rc, out2 = run("--apply", "--backup", str(bk), "--fingerprint", fp)
    assert rc == 2, out2
    assert any(ln.startswith(f"{cnr.WHOLE_RUN}: the references to matches.id disagree") for ln in out2), out2
    assert out2[-1] == f"{CMD} · APPLY (nothing written) · memberships 0 · matches 0 · REFUSED (the whole run)"
    assert (_match_ids(), _memberships("NCAA")) == before and w["col"] in _match_ids()


def test_nothing_to_retire_exits_0_dry_run_and_apply_alike(fresh_db, tmp_path):
    a = _team("1", "Pro A", nfl=["2026"])
    b = _team("2", "Pro B", nfl=["2026"])
    _match("NFL", a, b)
    _match("NCAA", _team("901", "X", ncaa=["2026"]), _team("902", "Y", ncaa=["2026"]))
    rc, out = run()
    assert (rc, out[-1]) == (0, cnr.NOTHING_LINE), out
    rc, out2 = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert (rc, out2[-1]) == (0, cnr.NOTHING_LINE), out2


def test_the_college_competition_not_stored_is_nothing_to_retire(fresh_db):
    _comps(("NFL",))
    rc, out = run()
    assert rc == 0 and "  competition NCAA not stored" in out and out[-1] == cnr.NOTHING_LINE, out


def test_memberships_only_is_the_hosts_shape(fresh_db, tmp_path):
    """Plan (f): memberships N, matches 0: those memberships go, receipted."""
    a = _team("1", "Pro A", nfl=["2026"], ncaa=["2025", "2026"])
    b = _team("2", "Pro B", nfl=["2026"])
    _match("NFL", a, b)
    rc, out = run()
    assert rc == 0 and out[-1] == f"{CMD} · {DRY} · memberships 2 · matches 0 · refused 0", out
    rc, out = run("--apply", "--backup", str(_backup(fresh_db, tmp_path)), "--fingerprint", _fp(out))
    assert rc == 0 and out[-1] == f"{CMD} · APPLIED · memberships 2 · matches 0 · refused 0", out
    assert _memberships("NCAA") == [] and _memberships("NFL") == [(a, "2026"), (b, "2026")]


# ---------------------------------------------------------------------------------------- the build's pins ----

def test_no_option_takes_ids():
    """545 Q5: "An option that takes ids is not built for a case nobody has seen.\""""
    cmd = cli.cli.commands[CMD]
    assert sorted(o for p in cmd.params for o in p.opts) == ["--apply", "--backup", "--db", "--fingerprint"]


def test_the_set_bound_is_the_nfl_backtests_32():
    from src.walters.nfl_backtest import NFL_EXPECTED_TEAMS
    assert cnr.NFL_MAX == NFL_EXPECTED_TEAMS == 32


def test_the_command_reuses_the_read_only_helpers():
    src = inspect.getsource(cnr)
    for name in ("IngestionService._nfl_members", "is_placeholder_team", "md._fk_tables", "md.record_rows_on",
                 "md.record_line", "so.orientation", "so.SCORE_PAIRS"):
        assert name in src, name
    assert "WINDOW_H" in inspect.getsource(cnr._window)


def test_never_inside_the_watch():
    """Run only by the architect's OPERATOR ONLY block: no chain step, no laptop routine step, and no deploy/hosting
    file names the command."""
    sys.path.insert(0, str(ROOT / "deploy" / "hosting"))
    import chains
    steps = [st for chain in chains.CHAINS.values() for st in chain.get("steps", [])]
    assert steps and not any(CMD in str(st) for st in steps)
    for f in (ROOT / "deploy" / "hosting").rglob("*"):
        if f.is_file() and f.suffix in (".py", ".sh", ".service", ".timer", ".plist", ".json", ".txt"):
            t = f.read_text(errors="replace")
            assert CMD not in t and "college_nfl_retire" not in t, f


def test_the_cli_md_row():
    rows = [ln for ln in (ROOT / "docs" / "CLI.md").read_text().splitlines() if ln.startswith(f"| `{CMD}` ")]
    assert len(rows) == 1
    for words in ("addendum 545", "Q5", "Q6", "exit 2", "--fingerprint", "immutable=1"):
        assert words in rows[0], words
