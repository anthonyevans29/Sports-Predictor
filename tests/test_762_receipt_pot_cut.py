"""ADDENDUM 762 ITEM 4(c) (ARCHITECT 2026-12-23; finding #425): scripts/soccer_injury_factor_receipt.py "leaves out every
game that kicks off at or after the pot's cut, as soccer_v23.py holds it, counted under its own reason and never priced,
in both of its blocks, the guard's isolation block too. No argument lifts it." The rows here are synthetic, in a
throwaway file under tmp_path. That pl-availability-v1's fence stays as built beside it is pinned in
tests/test_pl_availability.py."""
import inspect
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import scripts.soccer_injury_factor_receipt as rc
from src.db.schema import (Base, Competition, Match, MatchStatus, ModelVersion, Odds, Prediction, PredictionOutcome,
                           Sport, Team)
from src.walters import soccer_v23 as v23

CUT = datetime(2026, 10, 30, 15, 0)
HXG, AXG, RHO = 0.76, 1.822, -0.10


@pytest.fixture()
def s(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'receipt.db'}")
    Base.metadata.create_all(eng)
    with Session(eng) as sess:
        yield sess
    eng.dispose()


def graded(s, kickoffs, code="RPC", season="2026/27") -> list[int]:
    """One graded prediction per kickoff, whole for both blocks: 8 and 0 listed, the factor's own note, two books at 4h
    before kickoff, computed 3h before it. Returns the prediction ids."""
    comp = Competition(sport=Sport.SOCCER, code=code, name=code, area="X", type="LEAGUE")
    s.add_all([comp, ModelVersion(sport=Sport.SOCCER, model_family=rc.FAMILY, version=f"v-{code}", status="retired",
                                  parameters={"poisson": {"dixon_coles_rho": RHO, "max_goals": 10}})])
    s.flush()
    p, ids = rc.one_x_two(HXG, AXG, RHO, 10), []
    for i, ko in enumerate(kickoffs):
        h, a = Team(sport=Sport.SOCCER, name=f"{code} H{i}"), Team(sport=Sport.SOCCER, name=f"{code} A{i}")
        s.add_all([h, a])
        s.flush()
        m = Match(sport=Sport.SOCCER, competition_id=comp.id, season=season, utc_date=ko, status=MatchStatus.FINISHED,
                  home_team_id=h.id, away_team_id=a.id, home_score=0, away_score=2)
        s.add(m)
        s.flush()
        pr = Prediction(match_id=m.id, model_version=f"v-{code}", home_win_prob=p["HOME"], draw_prob=p["DRAW"],
                        away_win_prob=p["AWAY"], expected_home_score=HXG, expected_away_score=AXG,
                        computed_at=ko - timedelta(hours=3),
                        factor_breakdown={"home_injuries_count": 8, "away_injuries_count": 0,
                                          "factor_notes": ["home missing 8 (-24% xG)"]})
        s.add(pr)
        s.flush()
        s.add(PredictionOutcome(prediction_id=pr.id))
        for bk in ("b1", "b2"):
            for sel, f in {"HOME": 0.300, "DRAW": 0.252, "AWAY": 0.448}.items():
                s.add(Odds(match_id=m.id, bookmaker=bk, market="1X2", selection=sel, price_decimal=1 / f,
                           captured_at=ko - timedelta(hours=4), source="t"))
        ids.append(pr.id)
    s.commit()
    return ids


def nothing_priced(monkeypatch):
    """Every reading or pricing step of either block fails the test."""
    def boom(*a, **k):
        raise AssertionError("a game at or after the cut was read or priced")
    for name in ("one_x_two", "guard_calls", "desk_row", "as_of_reference", "poisson_as_of", "note_mismatch", "floored"):
        monkeypatch.setattr(rc, name, boom)
    monkeypatch.setattr("src.walters.close.grading_close", boom)


def test_the_cut_is_the_one_soccer_v23_holds_and_its_declaration_filled():
    assert rc.pot_cut() == CUT == v23.parse_instant(v23.RECOMMENDED["cut"])
    reg = json.loads((Path(rc.ROOT) / "docs" / "registry" / "experiments.json").read_text())
    entries = [e for e in (reg if isinstance(reg, list) else reg["experiments"]) if e.get("id") == v23.EID]
    assert [v23.parse_instant(e[v23.SLOTS_KEY]["cut"]) for e in entries] == [CUT]


def test_the_cut_is_read_never_copied_and_an_unreadable_one_refuses(s, monkeypatch):
    graded(s, [CUT - timedelta(days=2)])
    assert len(rc.rows(s, "RPC")[0]) == 1
    monkeypatch.setitem(v23.RECOMMENDED, "cut", "2026-10-20T15:00:00Z")          # the receipt follows the module
    rs, skipped = rc.rows(s, "RPC")
    assert rs == [] and skipped[rc.PAST_CUT] == 1
    nothing_priced(monkeypatch)
    for bad in (None, "", "2026-10-30", "soon"):
        monkeypatch.setitem(v23.RECOMMENDED, "cut", bad)
        with pytest.raises(SystemExit, match="not a UTC instant: nothing is priced"):
            rc.rows(s, "RPC")


def test_before_the_cut_is_priced_at_it_and_after_it_is_left_out_of_both_blocks(s):
    ids = graded(s, [CUT - timedelta(minutes=1), CUT, CUT + timedelta(minutes=1), CUT + timedelta(days=40)])
    rs, skipped = rc.rows(s, "RPC")
    assert [x["prediction_id"] for x in rs] == ids[:1]
    assert rs[0]["desk_on"]["pass_kind"] == "injuries_one_sided"                 # the guard's block evaluated that one
    assert skipped == {"no injury counts": 0, "no expected goals": 0, rc.PAST_CUT: 3}
    sm = rc.summary(rs)
    assert sm["all"]["n"] == sm["all_rows_reference"]["n"] == 1
    assert sm["guard"]["n"] == sm["guard_all_rows_reference"]["n"] == sm["guard"]["one_sided"] == 1
    out = []
    rc.report(rs, skipped, "RPC", True, echo=out.append)
    assert out[0].endswith(f"left out: no injury counts 0, no expected goals 0, {rc.PAST_CUT} 3")
    assert out[1].startswith("  the pot's cut, as src/walters/soccer_v23.py holds it: 2026-10-30T15:00:00Z")
    assert not [o for o in out for i in ids[1:] if o.startswith(f"  {i} ·")]     # --list: no row of a game left out


def test_a_game_at_or_after_the_cut_is_never_read_or_priced(s, monkeypatch):
    graded(s, [CUT, CUT + timedelta(days=1)])
    nothing_priced(monkeypatch)
    rs, skipped = rc.rows(s, "RPC")
    assert rs == [] and skipped[rc.PAST_CUT] == 2


@pytest.mark.parametrize("code,season", [("RPX", "2026/27"), ("RPY", "2027/28")])
def test_the_cut_holds_for_every_competition_and_season(s, monkeypatch, code, season):
    graded(s, [CUT + timedelta(days=300)], code=code, season=season)
    nothing_priced(monkeypatch)
    assert rc.rows(s, code)[1][rc.PAST_CUT] == 1


def test_no_argument_lifts_it(s, monkeypatch, capsys):
    """The arguments are the three there were, rows() takes no switch, and every way to run it counts the game."""
    assert list(inspect.signature(rc.rows).parameters) == ["s", "competition"]
    with pytest.raises(SystemExit):
        rc.main(["--help"])
    assert set(re.findall(r"^\s+(?:-\w, )?(--[a-z-]+)", capsys.readouterr().out, re.M)) == {
        "--help", "--competition", "--db", "--list"}
    graded(s, [CUT + timedelta(days=1)])
    nothing_priced(monkeypatch)
    monkeypatch.setattr(rc, "open_db", lambda arg: (s, "test"))
    monkeypatch.setattr(s, "close", lambda: None)
    for extra in ([], ["--list"], ["--db", "x.db"], ["--db", "x.db", "--list"]):
        assert rc.main(["--competition", "RPC", *extra]) == 0
        out = capsys.readouterr().out
        assert "RPC: graded predictions with injury counts 0 " in out and f"{rc.PAST_CUT} 1" in out
