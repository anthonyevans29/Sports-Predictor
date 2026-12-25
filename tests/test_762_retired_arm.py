"""ADDENDUM 762 ITEM 2(b)-(c) (ARCHITECT 2026-12-23; #1349): "THE PRICE AND THE SCORE END; THE COUNT STAYS." The host's
predict pass prices no candidate; the exports print no candidate probability and no candidate score for a game outside
the window's 60, "whatever a stored row holds"; the keys stay; the two counts for each side stay.

THE PROOF 2(c) asks for: "a test that v22's stored rows and exported rows are the same field for field with the change
and without it, the candidate's keys apart". "Without it" is tests/golden/pl_rows_before_762.json: the four scenes below
run through this file's own v22_rows on main at cb13e74c, before any source line moved (SP_762_CAPTURE=1 under pytest,
which refuses to write once the pass prices no candidate). Throwaway SQLite files only."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.db.schema import MatchStatus, Sport
from src.walters import pl_availability as pa
from src.walters import registry as reg
from tests.test_pl_availability import (CAND, KICK, MIXED, OPENS, SPEC, _export, _graded, _pl, _predict, _results, _squads,
                                        _world)
from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)

GOLDEN = Path(__file__).resolve().parent / "golden" / "pl_rows_before_762.json"
CAPTURE = os.environ.get("SP_762_CAPTURE") == "1"
CAPPED = ([("home", f"Fwd{i}", "Missing Fixture", "1001", "Attacker") for i in range(7)]
          + [("home", "Q", "Questionable", "1001", "Attacker"), ("away", "E", "Missing Fixture", "77", "Attacker")])
SCENES = {"mixed lists": (MIXED, False), "mixed lists, lineups and XI live": (MIXED, True),
          "a capped side": (CAPPED, False), "no injuries": ([], False)}
CLOCKS = ("computed_at",)                       # the run's own clock: in the stored row and the prediction block


def norm(x):
    """Floats at 12 significant digits (sum() differs in its last bit between Python 3.10 and 3.12), clocks left out."""
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if k not in CLOCKS}
    if isinstance(x, (list, tuple)):
        return [norm(v) for v in x]
    return float(f"{x:.12g}") if isinstance(x, float) else x


def v22_rows(scene: str, monkeypatch) -> tuple[dict, dict]:
    """One PL fixture on the host: the predict pass, its slate page, then the game finished and graded and its results
    page. Returns (v22's rows, the candidate's keys taken out of them)."""
    from src.db.database import session_scope
    from src.db.schema import Match, Odds, Prediction, PredictionOutcome, Result
    from src.walters.evaluation import score_1x2
    from src.walters.export import export_results
    injuries, squads = SCENES[scene]
    fx = _world(injuries)
    if squads:
        _squads(fx)
    with session_scope() as s:
        for bk in ("bk1", "bk2"):
            for sel, px in (("HOME", 2.0), ("DRAW", 3.4), ("AWAY", 3.8)):
                s.add(Odds(match_id=fx, bookmaker=bk, market="1X2", selection=sel, price_decimal=px,
                           captured_at=KICK - timedelta(hours=1)))
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    _predict()
    slate = _export()
    with session_scope() as s:
        p = s.query(Prediction).one()
        stored = {c.name: getattr(p, c.name) for c in Prediction.__table__.columns}
        stored["factor_breakdown"] = dict(stored["factor_breakdown"])
        m = s.get(Match, fx)
        m.status, m.home_score, m.away_score, m.status_raw = MatchStatus.FINISHED, 2, 0, "FT"
        m.home_score_90, m.away_score_90 = 2, 0
        sc = score_1x2(p.home_win_prob, p.draw_prob, p.away_win_prob, "H")
        s.add(PredictionOutcome(prediction_id=p.id, actual_result=Result.HOME, actual_home_score=2,
                                actual_away_score=0, top_pick_hit=True, log_loss=sc.log_loss,
                                brier_score=sc.brier_score))
    page = json.loads(export_results(sport=Sport.SOCCER, start_date=KICK - timedelta(days=1),
                                     end_date=KICK + timedelta(days=1), competition_code="PL"))
    (row,), (res,) = slate.pop("predictions"), page.pop("results")
    cand = {"stored": stored["factor_breakdown"].pop(pa.FB_KEY), "slate": {k: row.pop(k) for k in pa.ROW_KEYS},
            "results": res.pop(pa.RESULT_KEY)}
    for d in (slate, page):
        for k in ("exported_at", "git_sha"):
            d.pop(k, None)
    return norm({"stored": stored, "slate page": slate, "slate row": row, "results page": page, "results row": res}), cand


@pytest.mark.skipif(not CAPTURE, reason="the golden is captured once, before the change (SP_762_CAPTURE=1)")
def test_capture_the_golden(iso_db, monkeypatch, tmp_path_factory):  # noqa: F811
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.db import database
    from src.db.schema import Base
    out = {}
    for i, scene in enumerate(SCENES):
        eng = create_engine(f"sqlite:///{tmp_path_factory.mktemp('cap') / f'{i}.db'}", future=True)
        Base.metadata.create_all(eng)
        monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=eng, autoflush=False, autocommit=False,
                                                                   future=True, expire_on_commit=False))
        out[scene], cand = v22_rows(scene, monkeypatch)
        assert "p_home" in cand["stored"], "this tree prices no candidate: the golden is of the pass before the change"
    GOLDEN.write_text(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


@pytest.mark.parametrize("scene", list(SCENES))
def test_v22s_rows_are_the_same_field_for_field_with_the_change_and_without_it(iso_db, monkeypatch, scene):  # noqa: F811
    got, _ = v22_rows(scene, monkeypatch)
    want = json.loads(GOLDEN.read_text())[scene]
    assert set(got) == set(want)
    for part in want:
        assert json.loads(json.dumps(got[part])) == want[part], part


@pytest.mark.parametrize("scene", list(SCENES))
def test_the_candidates_keys_stay_with_the_counts_and_no_price_or_score(iso_db, monkeypatch, scene):  # noqa: F811
    _, cand = v22_rows(scene, monkeypatch)
    n = cand["stored"]["missing"]
    assert cand["stored"] == {"version": pa.EID, "base_version": "v22", "missing": n}
    assert n == {"mixed lists": {"home": {"model": 4, "candidate": 2}, "away": {"model": 2, "candidate": 0}},
                 "a capped side": {"home": {"model": 8, "candidate": 7}, "away": {"model": 1, "candidate": 0}},
                 "no injuries": {"home": {"model": 0, "candidate": 0}, "away": {"model": 0, "candidate": 0}},
                 }.get(scene, {"home": {"model": 4, "candidate": 2}, "away": {"model": 2, "candidate": 0}})
    assert cand["slate"] == {"candidate_version": pa.EID, "candidate_probabilities": None, "candidate_missing": n,
                             "candidate_reason": pa.RETIRED_TEXT}
    assert cand["results"] == {"version": pa.EID, "probabilities": None, "missing": n, "log_loss": None,
                               "brier_score": None, "reason": pa.RETIRED_TEXT}


# ================================================================================== the window's 60, and every other game --

@pytest.fixture
def record(tmp_path, monkeypatch):
    """write(ids, **entry) -> a tmp registry whose pl-availability-v1 entry records a run over `ids` and its verdict."""
    monkeypatch.setattr(reg, "LEDGER", str(tmp_path / "experiments.json"))
    monkeypatch.setattr(reg, "IDS_DIR", str(tmp_path / "ids"))
    (tmp_path / "ids").mkdir()

    def write(ids, sha=None, **kw):
        (tmp_path / "ids" / "pl-availability-v1.txt").write_text("".join(f"{i}\n" for i in ids))
        e = {"id": pa.EID, "declared_at": pa.DECLARED_AT_TEXT, "window_opens_at": "2026-11-07T12:30:00Z",
             "status": "closed", "verdict": {"verdict": "REJECT"},
             "run": {"ids_file": "docs/registry/ids/pl-availability-v1.txt", "ids_sha256": sha or reg._ids_sha(ids)}}
        (tmp_path / "experiments.json").write_text(json.dumps([{**e, **kw}]))
    return write


def _finished_rows() -> dict:
    from src.walters.export import export_predictions
    return {r["match_id"]: r for r in json.loads(export_predictions(
        sport=Sport.SOCCER, start_date=datetime(2026, 10, 1), end_date=datetime(2027, 1, 1), competition_code="PL",
        statuses=[MatchStatus.FINISHED]))["predictions"]}


COUNTS = {"home": {"model": 3, "candidate": 1}, "away": {"model": 1, "candidate": 0}}


def test_the_sixty_keep_their_figures_and_a_game_outside_them_has_none_whatever_its_row_holds(
        iso_db, monkeypatch, record):  # noqa: F811
    """Both games' stored rows hold a price, as the rows written before the tag do: only the recorded one prints it."""
    import math
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    t = _pl()
    _graded(1, OPENS, t[:2])
    _graded(2, OPENS + timedelta(days=40), t[2:4])
    record([1])
    slate, res = _finished_rows(), {r["match_id"]: r["candidate"] for r in _results()}
    assert slate[1]["candidate_probabilities"] == dict(zip(("home_win", "draw", "away_win"), CAND))
    assert slate[1]["candidate_reason"] is None and slate[1]["candidate_missing"] == COUNTS
    assert res[1]["probabilities"] == dict(zip(("home_win", "draw", "away_win"), CAND)) and res[1]["reason"] is None
    assert res[1]["log_loss"] == pytest.approx(-math.log(CAND[0])) and res[1]["missing"] == COUNTS
    assert res[1]["brier_score"] == pytest.approx(((CAND[0] - 1) ** 2 + CAND[1] ** 2 + CAND[2] ** 2) / 3)
    assert {k: slate[2][k] for k in pa.ROW_KEYS} == {
        "candidate_version": pa.EID, "candidate_probabilities": None, "candidate_missing": COUNTS,
        "candidate_reason": pa.RETIRED_TEXT}
    assert res[2] == {"version": pa.EID, "probabilities": None, "missing": COUNTS, "log_loss": None,
                      "brier_score": None, "reason": pa.RETIRED_TEXT}
    assert set(res[1]) == set(res[2]) and {k for k in slate[1]} == {k for k in slate[2]}      # the keys stay


def test_a_game_not_shown_to_be_one_of_the_sixty_is_outside_them(iso_db, monkeypatch, record, tmp_path):  # noqa: F811
    """Law 4: no run, no ids file, ids that are not the recorded sha256's, an unreadable registry, an id of another
    season: no price is printed on a guess."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    t = _pl()
    _graded(1, OPENS, t[:2])
    record([1])
    assert _finished_rows()[1]["candidate_probabilities"] is not None
    record([1], sha=reg._ids_sha([1, 2]))
    assert pa.window_ids() == frozenset() and _finished_rows()[1]["candidate_reason"] == pa.RETIRED_TEXT
    record([1], run=None)
    assert pa.window_ids() == frozenset() and _finished_rows()[1]["candidate_probabilities"] is None
    record([1])
    (tmp_path / "ids" / "pl-availability-v1.txt").unlink()
    assert pa.window_ids() == frozenset()
    record([1])
    (tmp_path / "ids" / "pl-availability-v1.txt").write_text("one\n")
    assert pa.window_ids() == frozenset()
    (tmp_path / "experiments.json").write_text("{not json")
    assert pa.window_ids() == frozenset()
    record([1])
    from types import SimpleNamespace as N
    assert pa.in_window(N(id=1, season="2026/27")) and not pa.in_window(N(id=1, season="2027/28"))
    assert not pa.in_window(N(id=2, season="2026/27")) and not pa.in_window(None)


@pytest.mark.parametrize("text", ["null", "5", '{"a": 1}', "[1]", '["s"]', "[{}]", '[{"x": 1}]',
                                  '[{"id": "pl-availability-v1", "run": "a string"}]',
                                  '[{"id": "pl-availability-v1", "run": {"ids_file": 7, "ids_sha256": "x"}}]',
                                  '[{"id": "pl-availability-v1", "run": ["a list"]}]'])
def test_a_registry_of_a_wrong_shape_never_stops_v22s_slate(iso_db, monkeypatch, record, tmp_path, text):  # noqa: F811
    """Every PL row of the host asks window_ids, a game still to play too. On main a scheduled row never read the
    registry, so a file that parses and is no list of entries may not stop the page now."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    _world(MIXED)
    _predict()
    (tmp_path / "experiments.json").write_text(text)
    assert pa.window_ids() == frozenset()
    (row,) = _export()["predictions"]
    assert row["prediction"]["probabilities"] and row["candidate_probabilities"] is None
    assert row["candidate_reason"] == pa.RETIRED_TEXT and row["candidate_missing"] is not None


def test_the_real_record_holds_the_sixty_of_the_one_read():
    ids = pa.window_ids()
    assert len(ids) == pa.WINDOW_GAMES == 60 and {9247, 9312, 9316} <= ids                   # addendum 719 item 3(e)


def test_the_reason_cites_both_rulings_and_the_spec_holds_the_text():
    assert "addendum 719" in pa.RETIRED_TEXT and "addendum 762 item 2" in pa.RETIRED_TEXT
    spec = SPEC.read_text()
    assert "THE PRICE AND THE SCORE END; THE COUNT STAYS." in spec
    doc = " ".join(pa.__doc__.split())
    quote = ("From the next tag the host's predict pass prices no candidate, and the exports print no candidate "
             "probability and no candidate score for a game outside the window's 60, whatever a stored row holds: those "
             "fields are null, each with one reason that cites 719 and this item. The keys stay, so no reader's shape "
             "changes, and no page already exported is rewritten.")
    assert quote in " ".join(spec.replace("\n> ", " ").split()) and quote in doc
