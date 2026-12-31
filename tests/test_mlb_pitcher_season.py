"""THE GAME'S SEASON (ARCHITECT 2026-10-23, addendum 162 item 1(b)): the 2026 live MLB pitcher lookup selected the row
of the game's season (Match.season as stored), explicitly; a pitcher with no row for that season was "no stats" and took
the missing-starter shrink, never another season's row. The export's pitcher block reads the same row.
The receipt script (scripts/mlb_pitcher_season_receipt.py) names the old read's row against the new one.

THE PITCHER LAYER's RETIREMENT (ARCHITECT 2026-11-30, addendum 601 item 4(e), (h): "tests/test_mlb_pitcher_season.py is
rewritten to (e)"): the live path no longer looks a pitcher up. It writes none of the layer's keys (the name and
starter_known, the shrink, the blended ERA and starter_detail, the bullpen keys, league_era and pitcher_anchor_mode)
and ONE key in their place, pitcher_layer "retired"; its price is the same whatever pitcher rows are stored. The
export's pitcher block (what was listed, 601 item 4(f) A3) still reads the game's season. The receipt (A24, PR TWO)
reads 2026 rows: its tests stand the stored predictions in for 2026 rows (`_as_2026_rows`).
Throwaway DB only (tests/conftest.py)."""
import importlib.util
import re
from datetime import datetime, timedelta

COMP = "MLBPS"
SEASON = "2094"
PRIOR = "2093"
KO = datetime(2094, 7, 1, 23, 5)
VERSION = "ps-season-test"


def _build():
    """60 finished games, two scheduled. TWO: the home starter holds a 2094 row (era 2.00) stored BEFORE a 2093 row
    (era 9.00), so the old read (the last row yielded) took 2093. ONLY_PRIOR: the home starter holds a 2093 row
    only. Both away starters hold a 2094 row. {tag: match_id}."""
    from src.db.database import init_db, session_scope
    from src.db.schema import (Competition, Match, MatchParticipant, MatchStatus, ModelVersion, PitcherSeasonStats,
                               Sport, Team)

    init_db()
    with session_scope() as s:
        c = s.query(Competition).filter_by(code=COMP).one_or_none()
        if c is not None:
            ms = s.query(Match).filter(Match.competition_id == c.id, Match.status == MatchStatus.SCHEDULED).all()
            return {m.external_ids["ps"]: m.id for m in ms}
        c = Competition(sport=Sport.MLB, code=COMP, name="PS fixture", area="US", type="LEAGUE")
        s.add(c)
        s.flush()
        teams = [Team(sport=Sport.MLB, name=f"PS T{i}") for i in range(4)]
        s.add_all(teams)
        s.flush()
        t0 = KO - timedelta(days=70)
        for g in range(60):
            hi, ai = g % 4, (g + 1 + g // 4) % 4
            if hi == ai:
                ai = (ai + 1) % 4
            s.add(Match(sport=Sport.MLB, competition_id=c.id, season=SEASON, utc_date=t0 + timedelta(days=g),
                        status=MatchStatus.FINISHED, home_team_id=teams[hi].id, away_team_id=teams[ai].id,
                        home_score=1 + hi + g % 2, away_score=1 + ai + g % 3))

        def row(sid, season, era):
            s.add(PitcherSeasonStats(player_source_id=sid, player_name=f"P{sid}", season=season, games=10,
                                     games_started=10, innings_pitched=60.0, era=era))
            s.flush()

        row("ps-1", SEASON, 2.00)          # stored first: the old read's dict was overwritten by the 2093 row
        row("ps-1", PRIOR, 9.00)
        row("ps-2", PRIOR, 9.00)           # no 2094 row: no stats this season
        row("ps-3", SEASON, 4.00)
        row("ps-4", SEASON, 4.00)
        out = {}
        for i, (tag, home_sid, away_sid) in enumerate((("TWO", "ps-1", "ps-3"), ("ONLY_PRIOR", "ps-2", "ps-4"))):
            m = Match(sport=Sport.MLB, competition_id=c.id, season=SEASON, utc_date=KO + timedelta(hours=i),
                      status=MatchStatus.SCHEDULED, home_team_id=teams[2 * i].id, away_team_id=teams[2 * i + 1].id,
                      stage="W", external_ids={"ps": tag})
            s.add(m)
            s.flush()
            out[tag] = m.id
            for team, sid in ((m.home_team_id, home_sid), (m.away_team_id, away_sid)):
                s.add(MatchParticipant(match_id=m.id, team_id=team, role="starting_pitcher", kind="probable",
                                       player_source_id=sid, player_name=f"P{sid}"))
        s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version=VERSION, status="candidate",
                           parameters={"baseball_config": {"market_blend_enabled": False}}))
    return out


def _predict():
    from src.db.database import session_scope
    from src.db.schema import Prediction
    from src.walters.training import _generate_predictions_mlb

    ids = _build()
    _generate_predictions_mlb(COMP, SEASON, model_version=VERSION)
    with session_scope() as s:
        return {tag: dict(s.query(Prediction).filter_by(match_id=mid).one().factor_breakdown or {})
                for tag, mid in ids.items()}, ids


# 601 item 4(e): the groups NOT WRITTEN on a row the pitcher-less path prices
LAYER_KEYS = ("home_pitcher", "away_pitcher", "home_starter_known", "away_starter_known", "missing_starter_shrink",
              "home_pitcher_era", "away_pitcher_era", "home_starter_detail", "away_starter_detail",
              "home_bullpen_era", "away_bullpen_era", "home_bullpen_detail", "away_bullpen_detail",
              "league_era", "pitcher_anchor_mode")


def test_the_live_path_writes_no_layer_key_and_the_one_retired_key():
    fb, _ = _predict()
    for tag in ("TWO", "ONLY_PRIOR"):            # a starter with the game's season row, and one with another's only
        assert not set(LAYER_KEYS) & set(fb[tag]), tag
        assert fb[tag]["pitcher_layer"] == "retired"


def test_the_price_reads_no_pitcher_row_of_any_season():
    """What 162 item 1(b) pinned (the game's season row, never another's) no longer reaches the price: the live
    probability is the same with the stored pitcher rows as without them, and no shrink pulls ONLY_PRIOR."""
    from src.db.database import session_scope
    from src.db.schema import Prediction

    _, ids = _predict()
    with session_scope() as s:
        before = {t: s.query(Prediction).filter_by(match_id=m).one().home_win_prob for t, m in ids.items()}
    _sql("UPDATE pitcher_season_stats SET era = era + 3.0 WHERE player_source_id LIKE 'ps-%'")
    try:
        from src.walters.training import _generate_predictions_mlb
        _generate_predictions_mlb(COMP, SEASON, model_version=VERSION)
        with session_scope() as s:
            after = {t: s.query(Prediction).filter_by(match_id=m).one().home_win_prob for t, m in ids.items()}
    finally:
        _sql("UPDATE pitcher_season_stats SET era = era - 3.0 WHERE player_source_id LIKE 'ps-%'")
    assert after == before


def test_the_export_pitcher_block_reads_the_same_row():
    from src.db.schema import Sport
    from src.walters.export import _collect_rows

    _, ids = _predict()
    rows = {r["match_id"]: r for r in _collect_rows(sport=Sport.MLB, start_date=KO - timedelta(days=1),
                                                    end_date=KO + timedelta(days=1), competition_code=COMP,
                                                    statuses=None)}
    assert rows[ids["TWO"]]["pitchers"]["home"]["era"] == 2.00
    assert rows[ids["ONLY_PRIOR"]]["pitchers"]["home"]["era"] is None
    assert rows[ids["ONLY_PRIOR"]]["pitchers"]["away"]["era"] == 4.00


def _receipt():
    spec = importlib.util.spec_from_file_location("ps_receipt", "scripts/mlb_pitcher_season_receipt.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _as_2026_rows(ids):
    """Stand the stored predictions in for 2026 rows, the rows the A24 receipt reads (601 item 4(e): the live path no
    longer writes the layer's keys): the away sides' detail and both names, as the 2026 live path stored them on this
    fixture (ps-3 / ps-4 hold a 2094 row at era 4.00; the home sides are set by each test). A 2026 row carries no
    pitcher_layer key (601 item 4(e): the key marks a row the pitcher-less path priced), so the stand-in drops the one
    the live path wrote: a stand-in never carries the retired key and the layer's keys together."""
    from src.db.database import session_scope
    from src.db.schema import Prediction
    from src.models.baseball import PITCHER_LAYER_KEY

    for tag, home, away in (("TWO", "Pps-1", "Pps-3"), ("ONLY_PRIOR", "Pps-2", "Pps-4")):
        with session_scope() as s:
            p = s.query(Prediction).filter_by(match_id=ids[tag]).one()
            fb = dict(p.factor_breakdown or {})
            assert fb.pop(PITCHER_LAYER_KEY) == "retired"          # the live path wrote it; the stand-in drops it
            p.factor_breakdown = fb
        _set_detail(ids[tag], "away", 4.0, name=away)
        _set_detail(ids[tag], "home", None, name=home)
    with session_scope() as s:
        for tag in ("TWO", "ONLY_PRIOR"):
            fb = s.query(Prediction).filter_by(match_id=ids[tag]).one().factor_breakdown
            assert PITCHER_LAYER_KEY not in fb and fb["away_pitcher"] == ("Pps-3" if tag == "TWO" else "Pps-4")


def _set_detail(match_id, side, era, name=None):
    """Stand in for a prediction the old read made: its stored starter detail (None: no detail) and starter name."""
    from src.db.database import session_scope
    from src.db.schema import Prediction

    with session_scope() as s:
        p = s.query(Prediction).filter_by(match_id=match_id).one()
        fb = dict(p.factor_breakdown or {})
        fb[f"{side}_starter_detail"] = None if era is None else {"raw_era": era, "ip": 60.0, "gs": 10}
        if name is not None:
            fb[f"{side}_pitcher"] = name
        p.factor_breakdown = fb


def _sql(stmt, **params):
    from sqlalchemy import text

    from src.db.database import session_scope

    with session_scope() as s:
        s.execute(text(stmt), params)


def _run_receipt(capsys):
    import os

    mod = _receipt()
    db = os.environ["DATABASE_URL"].replace("sqlite:///", "")
    assert mod.main(["--db", db, "--date", f"{KO:%Y-%m-%d}", "--season", SEASON, "--competition", COMP]) == 0
    return capsys.readouterr().out


def test_the_receipt_reads_what_the_old_read_took_from_the_stored_detail(capsys):
    from src.walters.export import MLB_POSTSEASON_GAME_TYPES

    assert set(_receipt().POSTSEASON) == set(MLB_POSTSEASON_GAME_TYPES)
    _, ids = _predict()
    _as_2026_rows(ids)
    _set_detail(ids["TWO"], "home", 9.0)            # the old read took the 2093 row
    _set_detail(ids["ONLY_PRIOR"], "home", 9.0)     # the old read took the only (2093) row
    out = _run_receipt(capsys)
    assert "S2 pitchers with more than one season stored: " in out and "seasons 2093,2094: " in out
    assert re.search(r"NEW read: row \d+ season 2094 \(era 2\.0.* the old read could take 1 other season row", out)
    assert "NEW read: none · the old read could take 1 other season row(s)" in out
    s4 = out.split("S4 ")[1]
    assert "2 row(s) on 2 game(s) · 4 side(s)" in s4
    assert "  only the game's season: 2" in s4
    assert "  two seasons: the old read took another: 1  (CHANGED)" in s4
    assert "  another season only: now no stats: 1  (CHANGED)" in s4
    assert "LIVE PROBABILITY CHANGES on 2 game(s)" in s4
    assert re.search(rf"match {ids['TWO']}: prediction \d+ home: row \d+ season 2093 .* -> row \d+ season 2094", s4)
    assert re.search(rf"match {ids['ONLY_PRIOR']}: prediction \d+ home: row \d+ season 2093 .* -> none", s4)

    _set_detail(ids["TWO"], "home", 2.0)            # the old read took the game's season: unchanged
    _set_detail(ids["ONLY_PRIOR"], "home", None)    # no starter component then (opener or no row), none now
    s4 = _run_receipt(capsys).split("S4 ")[1]
    assert "  two seasons: the old read took the game's: 1" in s4 and "  no starter stats then or now: 1" in s4
    assert "live probability changes: none" in s4


def test_the_receipt_never_infers_a_row_it_cannot_place(capsys):
    _, ids = _predict()
    _as_2026_rows(ids)
    _set_detail(ids["TWO"], "home", 5.5)            # equals no row now (a refresh, a later row): undetermined
    _set_detail(ids["ONLY_PRIOR"], "home", 5.5)     # the one other row does not match: never inferred from it
    s4 = _run_receipt(capsys).split("S4 ")[1]
    assert "  undetermined: 2" in s4 and "live probability changes: none" in s4
    assert s4.count("the stored detail equals no row now") == 2

    _sql("UPDATE pitcher_season_stats SET era = 2.0 WHERE player_source_id = 'ps-1' AND season = :s", s=PRIOR)
    try:                                            # both seasons round to the stored detail: ambiguous
        _set_detail(ids["TWO"], "home", 2.0)
        s4 = _run_receipt(capsys).split("S4 ")[1]
        assert "the stored detail equals rows of two seasons" in s4
    finally:
        _sql("UPDATE pitcher_season_stats SET era = 9.0 WHERE player_source_id = 'ps-1' AND season = :s", s=PRIOR)

    _set_detail(ids["TWO"], "home", 9.0, name="Someone Else")   # the listing was overwritten since
    s4 = _run_receipt(capsys).split("S4 ")[1]
    assert "the stored starter Someone Else is not the one listed now (Pps-1)" in s4
    _set_detail(ids["TWO"], "home", 9.0, name="Pps-1")

    _sql("UPDATE match_participants SET player_source_id = '' WHERE match_id = :m AND player_source_id = 'ps-4'",
         m=ids["ONLY_PRIOR"])
    try:                                            # listed, no source id: its own count, not "no starter listed"
        s4 = _run_receipt(capsys).split("S4 ")[1]
        assert "  listed without a source id: 1" in s4 and "  no starter listed: 0" in s4
    finally:
        _sql("UPDATE match_participants SET player_source_id = 'ps-4' WHERE match_id = :m AND player_source_id = ''",
             m=ids["ONLY_PRIOR"])


def test_the_export_shows_no_stats_where_the_model_had_none():
    from src.db.schema import Sport
    from src.walters.export import _collect_rows

    _, ids = _predict()
    _sql("UPDATE pitcher_season_stats SET innings_pitched = 0 WHERE player_source_id = 'ps-3'")
    try:                                            # the 2026 model's filter (era set, innings > 0) applies here
        rows = {r["match_id"]: r for r in _collect_rows(sport=Sport.MLB, start_date=KO - timedelta(days=1),
                                                        end_date=KO + timedelta(days=1), competition_code=COMP,
                                                        statuses=None)}
        assert rows[ids["TWO"]]["pitchers"]["away"]["era"] is None
        assert rows[ids["TWO"]]["pitchers"]["home"]["era"] == 2.00
    finally:
        _sql("UPDATE pitcher_season_stats SET innings_pitched = 60.0 WHERE player_source_id = 'ps-3'")
