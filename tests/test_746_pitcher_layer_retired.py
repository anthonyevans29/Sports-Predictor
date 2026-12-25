"""THE PITCHER LAYER's RETIREMENT, PR ONE (ARCHITECT 2026-11-30, addendum 601 item 4; #746; 469; GATE-CLASS).

  (a) "A row says two things and keeps them apart: WHAT WAS LISTED [...] and WHAT THE PRICE READ (of a pitcher,
      nothing). [...] A default never decides: where a key is gone, each reader is changed in so many words."
  (b) The live probability is THE OFF ARM's one call: the two profiles and the config, no pitcher, no factor
      adjustment, no shrink (the parity itself, to the float, is tests/test_mlb_pitchers_v1.py's
      test_744_parity_*; here the replay's form, the stored figure and the source).
  (e) SHAPE D: the layer's keys are not written; ONE key, pitcher_layer "retired", in factor_breakdown and in the
      export's input_quality MLB block.
  (f) A1 (and A22 through it), A2, A5 on the export; A12, A13 (tests/test_closing_runs.py) and A15
      (tests/test_bulletin.py) are pinned beside their own frames; here the closing's key reader.

Throwaway DB only (tests/conftest.py); nothing under data/, no network, no real ledger.
"""
import inspect
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

COMP, SEASON, VERSION = "MLB746", "2095", "pl746-test"
KO = datetime(2095, 7, 1, 23, 5)
# 601 item 4(e): every group NOT WRITTEN
LAYER_KEYS = ("home_pitcher", "away_pitcher", "home_starter_known", "away_starter_known", "missing_starter_shrink",
              "home_pitcher_era", "away_pitcher_era", "home_starter_detail", "away_starter_detail",
              "home_bullpen_era", "away_bullpen_era", "home_bullpen_detail", "away_bullpen_detail",
              "league_era", "pitcher_anchor_mode")
# (tag, home team, away team, home starter listed, away starter listed): STRONG is a lopsided game (team 0 scores
# many and allows few, team 5 the reverse) with the away starter NOT listed, the case the 2026 cap labelled "lean"
GAMES = (("STRONG", 0, 5, True, False), ("BOTH", 1, 2, True, True), ("NONE", 3, 4, False, False))


def _build():
    """60 finished games among six teams of distinct strength, three scheduled games (GAMES), a starter with a season
    row and a bullpen row with a large recent swing where listed. {tag: match_id}."""
    from src.db.database import init_db, session_scope
    from src.db.schema import (BullpenSeasonStats, Competition, Match, MatchParticipant, MatchStatus, ModelVersion,
                               PitcherSeasonStats, Sport, Team)

    init_db()
    with session_scope() as s:
        c = s.query(Competition).filter_by(code=COMP).one_or_none()
        if c is not None:
            ms = s.query(Match).filter(Match.competition_id == c.id, Match.status == MatchStatus.SCHEDULED).all()
            return {m.external_ids["t746"]: m.id for m in ms}
        c = Competition(sport=Sport.MLB, code=COMP, name="746 fixture", area="US", type="LEAGUE")
        s.add(c)
        s.flush()
        teams = [Team(sport=Sport.MLB, name=f"T746 {i}") for i in range(6)]
        s.add_all(teams)
        s.flush()
        t0 = KO - timedelta(days=70)
        for g in range(60):
            hi, ai = g % 6, (g + 1 + g // 6) % 6
            if hi == ai:
                ai = (ai + 1) % 6
            s.add(Match(sport=Sport.MLB, competition_id=c.id, season=SEASON, utc_date=t0 + timedelta(days=g),
                        status=MatchStatus.FINISHED, home_team_id=teams[hi].id, away_team_id=teams[ai].id,
                        home_score=9 - hi + g % 2, away_score=9 - ai + g % 3))
        out = {}
        for i, (tag, h, a, h_listed, a_listed) in enumerate(GAMES):
            m = Match(sport=Sport.MLB, competition_id=c.id, season=SEASON, utc_date=KO + timedelta(hours=i),
                      status=MatchStatus.SCHEDULED, home_team_id=teams[h].id, away_team_id=teams[a].id,
                      external_ids={"t746": tag}, venue="Coors Field")
            s.add(m)
            s.flush()
            out[tag] = m.id
            for team, listed, side in ((teams[h], h_listed, "h"), (teams[a], a_listed, "a")):
                if listed:
                    sid = f"t746-{tag}-{side}"
                    s.add(MatchParticipant(match_id=m.id, team_id=team.id, role="starting_pitcher", kind="probable",
                                           player_source_id=sid, player_name=f"P {sid}"))
                    s.add(PitcherSeasonStats(player_source_id=sid, player_name=f"P {sid}", season=SEASON, games=10,
                                             games_started=10, innings_pitched=60.0, era=2.5))
        for t in teams:
            s.add(BullpenSeasonStats(team_id=t.id, season=SEASON, innings_pitched=150.0, earned_runs=60, era=3.6,
                                     recent_era=6.4, recent_innings_pitched=12.0))
        s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version=VERSION, status="candidate",
                           parameters={"baseball_config": {"market_blend_enabled": False}}))
    return out


def _predict():
    from src.walters.training import _generate_predictions_mlb

    ids = _build()
    _generate_predictions_mlb(COMP, SEASON, model_version=VERSION)
    return ids


def _fb(mid):
    from src.db.database import session_scope
    from src.db.schema import Prediction

    with session_scope() as s:
        return dict(s.query(Prediction).filter_by(match_id=mid).one().factor_breakdown or {})


def _set_fb(mid, fb):
    from src.db.database import session_scope
    from src.db.schema import Prediction

    with session_scope() as s:
        s.query(Prediction).filter_by(match_id=mid).one().factor_breakdown = fb


def _rows():
    from src.db.schema import Sport
    from src.walters.export import _collect_rows

    return {r["match_id"]: r for r in _collect_rows(sport=Sport.MLB, start_date=KO - timedelta(days=1),
                                                    end_date=KO + timedelta(days=1), competition_code=COMP,
                                                    statuses=None)}


# ================================================================================================ (b) and (e) ==

def test_the_one_key_is_the_models_own_constant_and_the_closings_copy():
    from src.models import baseball as bb
    import closing as cl

    assert (bb.PITCHER_LAYER_KEY, bb.PITCHER_LAYER_RETIRED) == ("pitcher_layer", "retired")
    assert (cl.PITCHER_LAYER_KEY, cl.PITCHER_LAYER_RETIRED) == (bb.PITCHER_LAYER_KEY, bb.PITCHER_LAYER_RETIRED)
    assert bb.pitcher_layer_retired({"pitcher_layer": "retired"}) is True
    for fb in (None, {}, {"pitcher_layer": "on"}, {"pitcher_layer": True}, {"home_starter_known": True}, "retired"):
        assert bb.pitcher_layer_retired(fb) is False, fb


def test_shape_d_no_layer_key_is_written_and_the_one_key_is_on_every_row():
    ids = _predict()
    for tag, mid in ids.items():
        fb = _fb(mid)
        assert not set(LAYER_KEYS) & set(fb), tag
        assert fb["pitcher_layer"] == "retired"
        # kept: the run profiles, the boost, the venue, the score and run outputs, the blend's record.
        for k in ("home_rs_pg", "away_ra_pg", "home_run_boost", "venue", "most_likely_score", "p_one_run",
                  "p_blowup", "p_home_blowup", "p_away_blowup", "market_blend"):
            assert k in fb, (tag, k)
        # ARCHITECT 2026-11-30, addendum 610 item 3(1): park_factor and park_notes are NOT WRITTEN on a row that
        # carries the key ("the price read no park"). main wrote park_factor 1.21 here (this fixture's venue).
        assert "park_factor" not in fb and "park_notes" not in fb, tag


def test_the_snapshot_fed_resolver_and_the_two_price_terms_left_the_live_path():
    """601 item 4(e): "The snapshot-fed resolver leaves training.py"; (b): the park factor and the shrink leave the
    price. Read from the source of the live function itself."""
    from src.walters import training

    src = inspect.getsource(training._generate_predictions_mlb)
    code = "\n".join(ln.split("#")[0] for ln in src.splitlines())             # code, not the comments that name them
    for gone in ("_resolve_pitcher", "PitcherSeasonStats", "BullpenSeasonStats", "MatchParticipant", "PitcherStats",
                 "starter_shrink_weight", "factor_adjustment=", "home_pitcher=", "away_pitcher=", "0.76", "0.88"):
        assert gone not in code, gone
    assert "market_total_line=market_total" in code                          # 601 item 4(c): the line is passed
    # 601 item 4(e): "if anything else imports it, stop and say so". Nothing in the shipped code defines, imports or
    # reads a _resolve_pitcher (an AST read: names in comments and docstrings, which narrate 2026, do not count; the
    # frozen 2026 copy lives in tests/test_mlb_pitchers_v1.py, outside the shipped code, as the ON arm's pin)
    import ast
    shipped = [ROOT / "cli.py", *(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py"),
               *(ROOT / "deploy").rglob("*.py")]
    hits = []
    for f in shipped:
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            named = (node.name if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else
                     node.id if isinstance(node, ast.Name) else
                     node.attr if isinstance(node, ast.Attribute) else None)
            if named == "_resolve_pitcher" or (isinstance(node, ast.alias) and "_resolve_pitcher" in node.name):
                hits.append(f"{f.relative_to(ROOT)}:{getattr(node, 'lineno', '?')}")
    assert len(shipped) > 50 and not hits, hits


def test_improves_replay_is_the_same_call_without_the_line(monkeypatch):
    """601 item 4(b): "improve's replay is the same call". Its predict_game receives the two profiles and the config,
    nothing else; the live path's receives those and the total line, nothing else; with the same profiles and config
    the two home probabilities are one float."""
    import src.models.baseball as bb
    from src.db.database import session_scope
    from src.db.schema import Competition, Match, MatchStatus
    from src.walters import training

    ids = _predict()
    seen = []
    real = bb.predict_game

    def spy(*a, **kw):
        out = real(*a, **kw)
        seen.append((a, kw, out.p_home))
        return out
    monkeypatch.setattr(bb, "predict_game", spy)
    with session_scope() as s:
        comp = s.query(Competition).filter_by(code=COMP).one()
        holdout = (s.query(Match).filter(Match.competition_id == comp.id, Match.status == MatchStatus.FINISHED)
                   .order_by(Match.utc_date.desc()).limit(3).all())
        assert training._score_model_on_holdout_mlb(s, VERSION, holdout) is not None
    replay = list(seen)
    seen.clear()
    training._generate_predictions_mlb(COMP, SEASON, model_version=VERSION)
    live = list(seen)
    monkeypatch.setattr(bb, "predict_game", real)
    assert replay and len(live) == len(ids)
    for a, kw, p in replay:
        assert a == () and set(kw) == {"home_profile", "away_profile", "config"}
        assert p == real(kw["home_profile"], kw["away_profile"], None, None, kw["config"]).p_home
    for a, kw, p in live:
        assert a == () and set(kw) == {"home_profile", "away_profile", "config", "market_total_line"}
        assert p == real(home_profile=kw["home_profile"], away_profile=kw["away_profile"], config=kw["config"]).p_home


def test_744_the_blend_left_the_live_path_and_the_stored_figure_is_the_off_call(monkeypatch):
    """ARCHITECT 2026-12-21, addendum 744 item 4(b): "No MLB row the live path prices from the 2027 season on is
    blended, whatever the stored configuration says." On the K6 fixture with the blend on in the stored configuration,
    the call is the OFF call, to the float, and the stored probability IS that figure on every game, the priced book
    close included; the record is 744 item 4(d)'s. (601 item 4(d) kept the blend; main stored the blend of this figure
    on the BLEND game, applied True.)"""
    import mlb_blend_fixture as F
    import src.models.baseball as bb
    from src.db.database import session_scope
    from src.db.schema import ModelVersion, Sport
    from src.models.baseball import BaseballConfig

    F.build()
    with session_scope() as s:                  # build() does not re-add it once the competition exists
        if s.query(ModelVersion).filter_by(version=F.V_ON).one_or_none() is None:
            s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version=F.V_ON, status="candidate",
                               parameters={"baseball_config": {"market_blend_enabled": True, "market_blend_w": 0.5}}))
    seen = []
    real = bb.predict_game

    def spy(**kw):
        out = real(**kw)
        seen.append((kw, out.p_home, out.p_away))
        return out
    monkeypatch.setattr(bb, "predict_game", spy)
    on = F.run(F.V_ON)
    monkeypatch.setattr(bb, "predict_game", real)
    cfg = BaseballConfig(market_blend_enabled=True, market_blend_w=0.5)
    for kw, ph, pa in seen:
        assert set(kw) == {"home_profile", "away_profile", "config", "market_total_line"} and kw["config"] == cfg
        off = real(kw["home_profile"], kw["away_profile"], home_pitcher=None, away_pitcher=None, config=cfg)
        assert (ph, pa) == (off.p_home, off.p_away)
    assert len(seen) == len(F.GAMES)                                  # in kickoff order: F.GAMES' order
    rec_744 = {"applied": False, "enabled": False, "w": None, "market_home": None, "market_away": None,
               "retired": "addendum 744"}
    for g in F.GAMES:                                                 # the model alone: the OFF figure, stored as is
        assert on[g][2]["market_blend"] == rec_744, g
        assert (on[g][0], on[g][1]) == seen[F.GAMES.index(g)][1:], g


# ======================================================================================================= (f) ==

def test_a1_the_tier_cap_is_removed_in_so_many_words_on_a_retired_row():
    """A1: "THE TIER CAP IS REMOVED, in so many words: the export passes starter_known True and says why;
    tier_capped_by_starter reads false." STRONG's away starter is not listed and its pick is >= the lean bar: the 2026
    cap would have made it a capped lean; the retired row is strong, not capped."""
    from src.web.preview import TIER_LEAN_MAX, classify_tier

    ids = _predict()
    pr = _rows()[ids["STRONG"]]["prediction"]
    assert pr["top_pick_prob"] >= TIER_LEAN_MAX
    assert pr["tier"] == "strong" and pr["tier_capped_by_starter"] is False and pr["actionable"] is True
    assert classify_tier(pr["top_pick_prob"], starter_known=False)["capped_by_starter"] is True   # the argument kept


def test_a1_a_2026_row_keeps_its_cap_and_the_key_decides_not_an_absence():
    """A 2026 row (no pitcher_layer key, starter_known False) is capped as before. A row that carries the key with a
    stray starter_known False is not: the key decides, in so many words (601 item 4(a))."""
    ids = _predict()
    mid = ids["STRONG"]
    fb = _fb(mid)
    try:
        _set_fb(mid, {**{k: v for k, v in fb.items() if k != "pitcher_layer"}, "home_starter_known": True,
                      "away_starter_known": False})
        pr = _rows()[mid]["prediction"]
        assert pr["tier"] == "lean" and pr["tier_capped_by_starter"] is True
        _set_fb(mid, {**fb, "away_starter_known": False})
        pr = _rows()[mid]["prediction"]
        assert pr["tier"] == "strong" and pr["tier_capped_by_starter"] is False
    finally:
        _set_fb(mid, fb)


def test_a22_the_actionable_receipts_tier_reads_the_key_as_the_export_does():
    from src.walters import mlb_actionable as MA

    assert MA.tier_of(0.65, {"pitcher_layer": "retired"})["tier"] == "strong"
    assert MA.tier_of(0.65, {"pitcher_layer": "retired", "away_starter_known": False})["capped_by_starter"] is False
    assert MA.tier_of(0.65, {"away_starter_known": False})["capped_by_starter"] is True            # a 2026 row
    assert MA.tier_of(0.65, {})["tier"] == "strong"                                                # as before


def test_a2_input_quality_keeps_what_was_listed_and_nulls_what_the_price_read():
    """A2: "listed and kind stay. stats, shrink_w, starters_known and missing_starter_shrink are NULL, never false (law
    4)"; (e): pitcher_layer "retired" in input_quality's MLB block."""
    ids = _predict()
    rows = _rows()
    iq = rows[ids["STRONG"]]["input_quality"]
    assert iq["home_starter"] == {"listed": True, "kind": "probable", "stats": None, "shrink_w": None}
    assert iq["away_starter"] == {"listed": False, "stats": None, "shrink_w": None}
    assert iq["starters_known"] is None and iq["missing_starter_shrink"] is None
    assert iq["pitcher_layer"] == "retired"
    both, none = rows[ids["BOTH"]]["input_quality"], rows[ids["NONE"]]["input_quality"]
    assert both["home_starter"]["listed"] is both["away_starter"]["listed"] is True
    assert none["home_starter"]["listed"] is none["away_starter"]["listed"] is False
    for q in (both, none):
        assert q["starters_known"] is None and q["pitcher_layer"] == "retired"
    # A3, kept: what was listed, with its season line, as information
    assert rows[ids["STRONG"]]["pitchers"]["home"]["era"] == 2.5 and rows[ids["STRONG"]]["pitchers"]["away"] is None


def test_a2_a_2026_row_reads_as_before():
    ids = _predict()
    mid = ids["STRONG"]
    fb = _fb(mid)
    detail = {"raw_era": 2.5, "ip": 60.0, "gs": 10, "effective_ip": 60.0, "shrink_w": 0.667, "shrunk_era": 3.07}
    try:
        _set_fb(mid, {**{k: v for k, v in fb.items() if k != "pitcher_layer"}, "home_starter_known": True,
                      "away_starter_known": False, "missing_starter_shrink": 0.88, "home_starter_detail": detail})
        iq = _rows()[mid]["input_quality"]
        assert iq["home_starter"] == {"listed": True, "kind": "probable", "stats": True, "ip": 60.0, "gs": 10,
                                      "shrink_w": 0.667, "ip_capped": False}
        assert iq["away_starter"] == {"listed": False, "stats": False}
        assert iq["starters_known"] == {"home": True, "away": False} and iq["missing_starter_shrink"] == 0.88
        assert "pitcher_layer" not in iq
    finally:
        _set_fb(mid, fb)


def test_a5_the_bullpen_swing_flag_and_its_size_are_null_on_a_retired_row():
    """A5: "bullpen_swing_flag and max_bullpen_swing are NULL". The fixture's bullpens swing 2.8 runs (3.6 season, 6.4
    recent): a 2026 row carrying the detail flags it; the retired row carries no detail and says null, not false."""
    ids = _predict()
    mid = ids["BOTH"]
    pr = _rows()[mid]["prediction"]
    assert pr["bullpen_swing_flag"] is None and pr["max_bullpen_swing"] is None
    fb = _fb(mid)
    det = {"season_era": 3.6, "recent_era": 6.4, "effective_era": 4.44, "recent_ip": 12.0}
    try:
        _set_fb(mid, {**{k: v for k, v in fb.items() if k != "pitcher_layer"}, "home_bullpen_detail": det})
        pr = _rows()[mid]["prediction"]
        assert pr["bullpen_swing_flag"] is True and pr["max_bullpen_swing"] == 2.8
        _set_fb(mid, {k: v for k, v in fb.items() if k != "pitcher_layer"})
        pr = _rows()[mid]["prediction"]
        assert pr["bullpen_swing_flag"] is False and pr["max_bullpen_swing"] is None              # 2026, no detail
    finally:
        _set_fb(mid, fb)


def test_the_closing_reads_the_key_on_the_export_row():
    """A13's reader (tests/test_closing_runs.py pins the page): desk_rows carries pitcher_layer_retired only on a row
    whose prediction.factor_breakdown carries the key; a 2026 row's Desk row is unchanged."""
    import closing as cl

    assert cl.pitcher_layer_retired({"prediction": {"factor_breakdown": {"pitcher_layer": "retired"}}}) is True
    for r in ({}, {"prediction": None}, {"prediction": {"factor_breakdown": None}},
              {"prediction": {"factor_breakdown": {"home_starter_known": False}}}):
        assert cl.pitcher_layer_retired(r) is False, r


# ----- ARCHITECT 2026-11-30, addendum 610 item 3(4): the MLB CSV shape gains ONE column, pitcher_layer, appended
# last so that no column moves: "retired" on a row that carries the key, empty on a row that does not.

MAIN_MLB_CSV_HEADER = [
    "match_id", "utc_date", "competition", "home_team", "away_team", "status", "actual_home_score",
    "actual_away_score", "top_pick", "top_pick_prob", "tier", "actionable", "stronger_expression",
    "bullpen_swing_flag", "max_bullpen_swing", "p_home", "p_draw", "p_away", "expected_home", "expected_away",
    "to_advance_home_prob", "to_advance_away_prob", "best_home_price", "best_home_book", "best_away_price",
    "best_away_book", "edge_home_pp", "edge_away_pp", "log_loss", "top_pick_hit", "clv_pp", "home_last_5",
    "away_last_5", "home_pitcher_name", "home_pitcher_era", "away_pitcher_name", "away_pitcher_era",
]


def _csv_row(mid, fb):
    row = {"match_id": mid, "utc_date": "2030-04-01T23:05:00Z", "competition": "MLB", "home_team": "Home",
           "away_team": "Away", "status": "SCHEDULED", "actual_home_score": None, "actual_away_score": None}
    if fb is not None:
        row["prediction"] = {"top_pick": "HOME", "top_pick_prob": 0.55,
                             "probabilities": {"home_win": 0.55, "draw": None, "away_win": 0.45},
                             "expected_home": 4.6, "expected_away": 4.1, "factor_breakdown": fb}
    return row


def test_610_csv_appends_pitcher_layer_last_and_moves_no_column():
    import csv as _csv
    from io import StringIO
    from src.db.schema import Sport
    from src.walters.export import _to_csv

    no_fb = _csv_row(5, {})
    no_fb["prediction"]["factor_breakdown"] = None
    rows = [_csv_row(1, {"pitcher_layer": "retired"}), _csv_row(2, {"home_starter_known": True}),
            _csv_row(3, None), _csv_row(4, {"pitcher_layer": "on"}), no_fb]
    out = list(_csv.reader(StringIO(_to_csv(rows, Sport.MLB))))
    header = out[0]
    # main's MLB header (origin/main 1944e5f1, 37 columns), every column where it was: the listed-starter name and
    # ERA columns stay (610 item 3(4): "The listed ERA columns stay (A4)"); pitcher_layer is the one column after it
    assert header[:-1] == MAIN_MLB_CSV_HEADER and header[-1] == "pitcher_layer"
    assert [r[-1] for r in out[1:]] == ["retired", "", "", "", ""]
    # not an MLB column: no other sport's shape gains it
    assert "pitcher_layer" not in _to_csv([_csv_row(5, {"pitcher_layer": "retired"})], Sport.NFL).splitlines()[0]
