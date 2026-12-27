"""A GAME WHOSE SIDES THE PROVIDER DISPUTES GETS NO MODEL PRICE (ARCHITECT 2026-12-03 13:58 ET, addendum 642 item 2, on
#1074). Verbatim:
"(a) THE EXPORT: for a game still to play that carries the mark, reversed or mismatch, the row is written with its
market and Kalshi blocks as now, its prediction WITHHELD whatever Prediction row is stored, and the reason beside it, by
the mark's own readers (score_orientation).
(b) THE DESK: a row withheld for that reason, and for no other, gets a Desk block: PASS, no pick, no model price, the
reason in words ("venue unconfirmed: the provider's listing and the stored row disagree on the sides; no model price").
So the slate and the closing page the rest of their games, and missing_from_export is not raised by it.
(c) TESTS on synthetic rows: [...] a stored earlier Prediction row is not exported.
(d) No stored row is written or deleted."

The export half, on a throwaway SQLite file of its own (SessionLocal rebound under tmp_path); the slate and closing
halves are in tests/test_slate_run.py and tests/test_closing_runs.py (test_642_*)."""
import ast
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.ingestion import score_orientation as so
from src.walters import desk_policy as dp

ROOT = Path(__file__).resolve().parent.parent
KICK = datetime(2030, 1, 5, 15, 0)                    # far ahead: every row is still to play under any clock
SNAPS = [("HOME", 0.48, 0.47, 0.49), ("DRAW", 0.27, 0.26, 0.28), ("AWAY", 0.25, 0.24, 0.26)]


@pytest.fixture
def iso(tmp_path, monkeypatch):
    from src.db import database
    from src.db.schema import Base
    path = tmp_path / "iso642.db"
    eng = create_engine(f"sqlite:///{path}", future=True)
    Base.metadata.create_all(eng)
    monkeypatch.setattr(database, "_engine", eng)
    monkeypatch.setattr(database, "SessionLocal",
                        sessionmaker(bind=eng, autoflush=False, autocommit=False, future=True, expire_on_commit=False))
    monkeypatch.chdir(tmp_path)
    yield path
    eng.dispose()


def _game(s, tag, *, mark=None, status=None, probs=(0.55, 0.25, 0.20), preds=1, code="PL", books=True):
    from sqlalchemy import select
    from src.db.schema import Competition, Match, MatchStatus, Odds, OddsSnapshot, Prediction, Sport, Team
    comp = s.execute(select(Competition).where(Competition.code == code)).scalar_one_or_none()
    if comp is None:
        comp = Competition(sport=Sport.SOCCER, code=code, name=code, area="X", type="LEAGUE")
        s.add(comp)
        s.flush()
    h = Team(sport=Sport.SOCCER, name=f"{tag} Home", external_ids={"t": f"{tag}h"})
    a = Team(sport=Sport.SOCCER, name=f"{tag} Away", external_ids={"t": f"{tag}a"})
    s.add_all([h, a])
    s.flush()
    ext = {"api_football": f"{tag}-id"}
    if mark:
        ext[so.PROVIDER_ORIENTATION_KEY] = mark
    m = Match(sport=Sport.SOCCER, competition_id=comp.id, season="2029/30", utc_date=KICK,
              status=status or MatchStatus.SCHEDULED, home_team_id=h.id, away_team_id=a.id, external_ids=ext)
    s.add(m)
    s.flush()
    for i in range(preds):                                # an earlier row and a later one: both stored, neither read
        s.add(Prediction(match_id=m.id, model_version="soccer_elo_poisson_v22", home_win_prob=probs[0] + i * 0.01,
                         draw_prob=probs[1], away_win_prob=round(1 - probs[0] - i * 0.01 - probs[1], 4)))
    for sel, mid, bid, ask in SNAPS:
        s.add(OddsSnapshot(match_id=m.id, market="ML", selection=sel, devig_prob=mid, n_books=1,
                           captured_at=KICK - timedelta(hours=2), source="kalshi", yes_bid=bid, yes_ask=ask))
    for bk in (("b1", "b2", "b3") if books else ()):       # the books path: fair_prob, best price, model_prob, edge
        for sel, price in (("HOME", 2.1), ("DRAW", 3.6), ("AWAY", 4.2)):
            s.add(Odds(match_id=m.id, bookmaker=bk, market="1X2", selection=sel, price_decimal=price,
                       captured_at=KICK - timedelta(hours=1)))
    return m.id


def _export(desk=False, code="PL"):
    from src.db.schema import Sport
    from src.walters.export import export_predictions
    doc = json.loads(export_predictions(sport=Sport.SOCCER, start_date=KICK - timedelta(days=1),
                                        end_date=KICK + timedelta(days=1), competition_code=code, desk=desk))
    return doc, {r["match_id"]: r for r in doc["predictions"]}


def _dump(path):
    con = sqlite3.connect(path)
    try:
        return list(con.iterdump())
    finally:
        con.close()


def _set_mark(path, mid, mark):
    con = sqlite3.connect(path)
    try:
        ext = json.loads(con.execute("SELECT external_ids FROM matches WHERE id = ?", (mid,)).fetchone()[0])
        if mark is None:
            ext.pop(so.PROVIDER_ORIENTATION_KEY, None)
        else:
            ext[so.PROVIDER_ORIENTATION_KEY] = mark
        con.execute("UPDATE matches SET external_ids = ? WHERE id = ?", (json.dumps(ext), mid))
        con.commit()
    finally:
        con.close()


# ======================================================================================== (a) the export ==

@pytest.mark.parametrize("mark", [so.REVERSED, so.MISMATCH])
def test_a_a_marked_game_still_to_play_is_written_with_its_markets_and_no_prediction(iso, mark):
    """(a) and (c)'s third clause: two stored Prediction rows (an earlier and a later); neither is exported; the row
    carries the mark and the reason; its market and Kalshi blocks are the blocks the same game had unmarked, less only
    what was computed from the model's price."""
    from src.db.database import session_scope
    with session_scope() as s:
        mid = _game(s, "w", preds=2)
    _, before = _export()
    assert before[mid]["prediction"] is not None and "prediction_withheld" not in before[mid]
    _set_mark(iso, mid, mark)
    _, after = _export()
    r = after[mid]
    assert r["prediction"] is None
    assert r["prediction_withheld"] == mark and r["prediction_reason"] == dp.VENUE_UNCONFIRMED_REASON
    blob = json.dumps(r)
    assert before[mid]["prediction"]["probabilities"]["home_win"] == 0.56     # the export reads the latest row
    assert '0.56' not in blob and '"model_version": "soccer_elo_poisson_v22"' not in blob
    # the market and Kalshi blocks as now: every key the same, but those built from the (withheld) model price
    model_keys = {"model_edge_pp", "edge_pp", "vs_book_pp", "model_prob"}

    def strip(d):
        if isinstance(d, dict):
            return {k: strip(v) for k, v in d.items() if k not in model_keys}
        return d
    assert strip(r["market"]) == strip(before[mid]["market"])
    for k in ("kalshi_bid", "kalshi_ask", "exec_cost_taker", "kalshi_legs", "utc_date", "home_team", "away_team"):
        assert r.get(k) == before[mid].get(k), k
    assert r["market"]["kalshi"]["normalized"] is True and r["market"]["kalshi"]["prob"]
    assert r["market"]["bookmaker_count"] == 3                                        # the books path ran
    assert {k: v["fair_prob"] for k, v in r["market"]["selections"].items()} == {"HOME": 0.48, "DRAW": 0.28,
                                                                                 "AWAY": 0.24}
    assert before[mid]["market"]["selections"]["HOME"].get("model_prob") is not None
    assert all(v.get("model_prob") is None and v.get("edge_pp") is None for v in r["market"]["selections"].values())


def test_a_unmarked_and_same_rows_are_byte_identical_and_a_played_marked_game_keeps_its_prediction(iso):
    """Only the two marks withhold. An unmarked row, a row marked 'same' (never written today, read anyway) and a
    FINISHED marked row (the mark survives a game's end; a played game keeps its prediction for the record) carry
    their prediction and no withheld key."""
    from src.db.database import session_scope
    from src.db.schema import MatchStatus
    with session_scope() as s:
        plain = _game(s, "p")
        same = _game(s, "s")
        done = _game(s, "f", status=MatchStatus.FINISHED)
    _, before = _export()
    _set_mark(iso, same, so.SAME)
    _set_mark(iso, done, so.REVERSED)
    _, after = _export()
    for mid in (plain, same, done):
        assert after[mid]["prediction"] is not None and "prediction_withheld" not in after[mid]
    for mid in (plain, same):
        assert json.dumps(after[mid], sort_keys=True) == json.dumps(before[mid], sort_keys=True)


@pytest.mark.parametrize("status", ["LIVE", "POSTPONED", "CANCELLED"])
def test_a_still_to_play_is_every_status_but_finished(iso, status):
    """'Still to play' as built (for the architect's ruling, listed on the PR): every status but FINISHED."""
    from src.db.database import session_scope
    from src.db.schema import MatchStatus
    with session_scope() as s:
        mid = _game(s, "l", mark=so.REVERSED, status=getattr(MatchStatus, status))
    from src.walters import export as ex
    assert getattr(MatchStatus, status) not in ex.WITHHELD_PLAYED_STATUSES
    _, rows = _export()
    assert rows[mid]["prediction"] is None and rows[mid]["prediction_withheld"] == so.REVERSED


def test_d_the_export_writes_and_deletes_no_stored_row(iso):
    """(d): the database is the same before and after exports of marked games, with and without the Desk."""
    from src.db.database import session_scope
    with session_scope() as s:
        _game(s, "r", mark=so.REVERSED, preds=2)
        _game(s, "m", mark=so.MISMATCH)
        _game(s, "u")
    before = _dump(iso)
    _export()
    _export(desk=True)
    assert _dump(iso) == before


# ========================================================================================== (b) the Desk ==

def test_b_the_desk_gives_a_withheld_row_a_pass_with_the_ruled_words_end_to_end(iso):
    """(b) through the export's own --desk path: PASS, no pick, no model price, the reason in the ruled words; the
    block has every key a normal PASS block has (the Cockpit and closing read the same shape); an unmarked game in
    the same doc is priced as today."""
    from src.db.database import session_scope
    with session_scope() as s:
        w = _game(s, "w", mark=so.REVERSED)
        u = _game(s, "u")
    doc, rows = _export(desk=True)
    d = rows[w]["desk"]
    assert (d["call"], d["pick"], d["units"], d["model_p"], d["edge_pp"], d["tier"]) == ("PASS", None, 0, None, None,
                                                                                           None)
    assert d["reason"] == dp.VENUE_UNCONFIRMED_REASON == ("venue unconfirmed: the provider's listing and the stored "
                                                          "row disagree on the sides; no model price")
    assert d["pass_kind"] == dp.VENUE_UNCONFIRMED_KIND and d["reasons"] == [dp.VENUE_UNCONFIRMED_REASON]
    assert rows[u]["desk"]["model_p"] is not None
    assert set(d) == set(rows[u]["desk"]), set(d) ^ set(rows[u]["desk"])


def test_b_the_excuse_is_narrow_a_probless_row_for_any_other_cause_gets_no_desk():
    """(b) "for that reason, and for no other": a row with no prediction and no mark, a row whose withheld value is
    anything but the two names, and a model_shadow doc get no Desk block, as today."""
    now = datetime(2030, 1, 5, 12, 0)
    base = {"match_id": 1, "home_team": "H", "away_team": "A", "competition": "PL", "status": "SCHEDULED",
            "utc_date": "2030-01-05T15:00:00", "prediction": None, "market": {"bookmaker_count": 0}}
    for extra in ({}, {"prediction_withheld": None}, {"prediction_withheld": "same"},
                  {"prediction_withheld": "REVERSED"}):
        doc = dp.annotate({"sport": "soccer", "predictions": [{**base, **extra}]}, now=now)
        assert "desk" not in doc["predictions"][0], extra
    doc = dp.annotate({"sport": "soccer", "engine": "model_shadow",
                       "predictions": [{**base, "prediction_withheld": "reversed"}]}, now=now)
    assert "desk" not in doc["predictions"][0]
    for mark in dp.WITHHELD_MARKS:
        doc = dp.annotate({"sport": "soccer", "predictions": [{**base, "prediction_withheld": mark}]}, now=now)
        assert doc["predictions"][0]["desk"]["pass_kind"] == dp.VENUE_UNCONFIRMED_KIND


def test_b_pins_the_desks_literals_to_the_marks_own_readers_and_its_stdlib_import_line():
    """desk_policy keeps its stdlib-only module imports, so it names the marks as literals: pinned here to
    score_orientation's own constants. The kind is a no-call kind (never a pick on any page)."""
    assert set(dp.WITHHELD_MARKS) == {so.REVERSED, so.MISMATCH}
    assert dp.VENUE_UNCONFIRMED_KIND in dp.NO_CALL_KINDS
    tree = ast.parse((ROOT / "src" / "walters" / "desk_policy.py").read_text())
    top = {(n.module if isinstance(n, ast.ImportFrom) else a.name).split(".")[0]
           for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
           for a in (n.names if isinstance(n, ast.Import) else [n])}
    assert "src" not in top and "sqlalchemy" not in top, top


def test_a_the_pl_candidate_and_v23_keys_say_withheld_never_none_stored(iso, monkeypatch):
    """On the host the PL row carries the candidate keys (pl_availability.export_fields) and, were soccer-v23's
    shadow on, its v23_* keys. Off the host both are absent, so both are stood in here with their own shapes: on a
    withheld row the figures are null and the reason is "withheld: <the reason>", never "no v22 prediction is stored"
    (the retired candidate's goes on to say why no price is printed at all, addendum 762 item 2(b));
    an unmarked row keeps what the two functions return."""
    from src.db.database import session_scope
    from src.walters import export as ex
    from src.walters import pl_availability as pla
    figs = {"home_win": 0.5, "draw": 0.3, "away_win": 0.2}

    def cand(pred, comp, m=None):
        return {"candidate_version": "pl-availability-v1", "candidate_probabilities": figs if pred else None,
                "candidate_missing": [] if pred else None,
                "candidate_reason": None if pred else "no v22 prediction is stored for this fixture"}

    def v23(s, pred, comp, m):
        return {"v23_version": "soccer-v23", "v23_probabilities": figs if pred else None,
                "v23_availability": "off", "v23_label": "shadow", "v23_reason": None if pred else "none stored"}
    monkeypatch.setattr(pla, "export_fields", cand)
    monkeypatch.setattr(ex, "_v23_fields", v23)
    with session_scope() as s:
        w = _game(s, "w", mark=so.REVERSED)
        u = _game(s, "u")
    _, rows = _export()
    why = f"withheld: {dp.VENUE_UNCONFIRMED_REASON}"
    assert (rows[w]["candidate_version"], rows[w]["candidate_probabilities"], rows[w]["candidate_missing"],
            rows[w]["candidate_reason"]) == ("pl-availability-v1", None, None, f"{why}; {pla.RETIRED_TEXT}")
    assert (rows[w]["v23_version"], rows[w]["v23_probabilities"], rows[w]["v23_reason"]) == ("soccer-v23", None, why)
    assert rows[u]["candidate_probabilities"] == figs and rows[u]["candidate_reason"] is None
    assert rows[u]["v23_probabilities"] == figs and rows[u]["v23_reason"] is None


# ========================================================================== the Next-24h card (window.py) ==

def test_the_window_card_never_brings_back_an_older_files_price_for_a_withheld_game(iso, tmp_path):
    """642 item 2(a) on the card the operator is paged from: the card copies its model from the exports on disk and
    skips a row with no prediction, so an older file's priced row (and its Desk PLAY) would come back for a game a
    newer export withholds. The card reads the mark from the stored row: no model, market-only, the reason beside it;
    an unmarked game keeps its model row from the same file as today."""
    from src.db.database import session_scope
    from src.walters import window
    with session_scope() as s:
        w = _game(s, "w")
        u = _game(s, "u")
    older, _ = _export(desk=True)                        # both priced, before the mark
    ex_dir = tmp_path / "exports"
    ex_dir.mkdir()
    (ex_dir / "soccer_PL_2030-01-04_to_2030-01-07.json").write_text(json.dumps(older))
    now = KICK - timedelta(hours=3)
    card = {r["match_id"]: r for r in window.build_card(now=now, export_dir=str(ex_dir))["fixtures"]}
    assert card[w]["model"] is not None and "prediction_withheld" not in card[w]
    def same(r):                                          # the model row's file and stamp follow the newest file
        return json.dumps({**r, "model": {k: v for k, v in r["model"].items() if k not in ("source_file",
                                                                                           "exported_at")}},
                          sort_keys=True, default=str)
    before_u = same(card[u])
    _set_mark(iso, w, so.MISMATCH)
    newer, _ = _export(desk=True)
    newer["exported_at"] = "2099-01-01T00:00:00Z"
    (ex_dir / "soccer_PL_2030-01-05_to_2030-01-08.json").write_text(json.dumps(newer))
    card = {r["match_id"]: r for r in window.build_card(now=now, export_dir=str(ex_dir))["fixtures"]}
    assert card[w]["model"] is None and card[w]["engine"] == "market_only" and card[w]["edge_pp"] is None
    assert card[w]["prediction_withheld"] == so.MISMATCH
    assert card[w]["prediction_reason"] == dp.VENUE_UNCONFIRMED_REASON
    assert same(card[u]) == before_u and card[u]["model"]["source_file"] == "soccer_PL_2030-01-05_to_2030-01-08.json"


def test_the_window_withholds_on_the_export_families_only():
    """The card withholds on the families whose export withholds (MLB, soccer): the NFL export is outside 642 item 2
    (642 item 1 Q6), so an NFL row is left as it is, as its export leaves it."""
    from src.db.schema import Sport
    from src.walters import export as ex
    assert ex.WITHHELD_SPORTS == {Sport.MLB, Sport.SOCCER}
