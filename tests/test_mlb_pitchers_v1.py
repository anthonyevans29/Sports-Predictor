"""mlb-pitchers-v1 (ARCHITECT 2026-10-31 11:45 ET, addendum 190; lane mlb-pitchers, #507): the harness, on synthetic
rows only. Throwaway SQLite files (tests/conftest.py's DATABASE_URL, or files under tmp_path); never data/, never the
real ledger (a tmp copy of docs/registry/experiments.json; the ids and the reservation in tmp).

  - OFF unchanged: run_backtest()'s default output equals a verbatim copy of the pre-change walk (`_ref_walk`), and
    the pitcher layer's p_home_off equals that walk's home probability per match id.
  - ON equals the 2026 live construction: the ON arm's PitcherStats and shrunk p_home equal a FROZEN COPY of the 2026
    live path's resolver and shrink (training.py at 1944e5f1, verbatim) on a DB whose pitcher_season_stats /
    bullpen_season_stats rows equal the as-of sums. The live path itself no longer reads a pitcher (ARCHITECT
    2026-11-30, addendum 601 item 4): "ON equals the live path" is RETIRED (601 item 4(h)) and THE PARITY TEST takes
    its place (the live path's stored home probability (744 item 4(e)) IS the OFF arm's call, to the float; the total
    line does not move it).
  - The classification equals the receipt's; the cohort is the both-sides-on-a-path games.
  - The fence; the freeze and the run's refusals; INVALID; the verdict arithmetic; the entry (its one run and the
    REJECT, addendum 266, read from the real registry; the fixtures put a tmp copy back to declared and unrun); the lane.
"""
import hashlib
import importlib.util
import json
import math
import os
import sqlite3
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from src.db.database import init_db, session_scope
from src.db.schema import (Base, BullpenSeasonStats, Competition, Match, MatchParticipant, MatchStatus, ModelVersion,
                           Odds, PitcherAppearance, PitcherSeasonStats, Prediction, Sport, Team)
from src.models.baseball import BaseballConfig, PitcherStats, estimate_run_profiles, predict_game
from src.walters import backtest as bt
from src.walters import mlb_pitcher_asof as asof
from src.walters import mlb_pitchers_gate as mp
from src.walters import ncaa_backtest as nb
from src.walters import registry as reg

ROOT = Path(__file__).resolve().parents[1]
SRC = asof.SOURCE


# ===================================================================================================== OFF unchanged --

def _ref_walk(season="2025", competition_code="MLB", shrink_frac_override=None, scope=None, pitchers=None, ons=None):
    """TODAY'S WALK, verbatim (src/walters/backtest.py run_backtest at origin/main 78566ff5, after its fences),
    extended only to carry m.id and p_home (`homes`), to take the session scope (default session_scope), and, given
    `pitchers` {match id: (home PitcherStats, away PitcherStats)}, to append the independent ON reference
    (m.id, the live shrink of predict_game(hp, ap, home_pitcher=home, away_pitcher=away)) to `ons`."""
    from src.walters.backtest import _load_production_config
    from src.db.schema import Match, MatchStatus, Competition
    results = []
    totals_rows = []  # richer rows for the totals-model head-to-head
    homes = []        # (m.id, pred.p_home): the extension
    with (scope or session_scope)() as s:
        comp = s.execute(
            select(Competition).where(Competition.code == competition_code)
        ).scalar_one_or_none()
        if not comp:
            return None
        cfg = _load_production_config(s)
        if shrink_frac_override is not None:
            import dataclasses
            cfg = dataclasses.replace(cfg, run_shrink_enabled=True,
                                      run_shrink_frac=shrink_frac_override)

        games = list(s.execute(
            select(Match).where(
                Match.competition_id == comp.id,
                Match.season == season,
                Match.status == MatchStatus.FINISHED,
                Match.home_score.isnot(None),
                Match.away_score.isnot(None),
            ).order_by(Match.utc_date.asc())
        ).scalars())

        if not games:
            return None

        # incremental history: list of prior-game dicts, grown as we advance
        history: list[dict] = []
        # we must not leak SAME-DAY games either; process strictly by date, and
        # only add a game to history after it's been predicted.
        for m in games:
            # build profiles from history so far (games strictly before this one)
            if len(history) >= 40:  # need a minimum base to be meaningful
                profiles = estimate_run_profiles(history)
                hp = profiles.get(m.home_team_id)
                ap = profiles.get(m.away_team_id)
                if hp and ap:
                    pred = predict_game(hp, ap, home_pitcher=None,
                                        away_pitcher=None, config=cfg)
                    probs = {"home": pred.p_home, "away": pred.p_away}
                    side = max(probs, key=probs.get)
                    p = probs[side]
                    actual_home_won = m.home_score > m.away_score
                    won = 1 if ((side == "home") == actual_home_won) else 0
                    # projected total (home_xr+away_xr) vs actual — for the
                    # totals-bias confirmation (no market line needed; the
                    # projection-band bias read doesn't use one).
                    proj_total = (pred.home_xr or 0) + (pred.away_xr or 0)
                    actual_total = m.home_score + m.away_score
                    results.append((p, won, proj_total, actual_total))
                    homes.append((m.id, pred.p_home))
                    if pitchers is not None and m.id in pitchers:            # the extension: the ON reference
                        h_ps, a_ps = pitchers[m.id]
                        p_on = predict_game(hp, ap, home_pitcher=h_ps, away_pitcher=a_ps, config=cfg)
                        ons.append((m.id, asof.missing_starter_shrink(p_on.p_home, p_on.p_away, h_ps, a_ps)[0]))
                    # richer row for the totals-model head-to-head (leakage-free:
                    # run rates are point-in-time from prior games only)
                    totals_rows.append((
                        p, won, proj_total, actual_total,
                        hp.runs_scored_per_game, hp.runs_allowed_per_game,
                        ap.runs_scored_per_game, ap.runs_allowed_per_game,
                        cfg.league_runs_per_game, m.venue,
                    ))
            # now add this game to history for future predictions
            history.append({
                "home_team_id": m.home_team_id, "away_team_id": m.away_team_id,
                "home_score": m.home_score, "away_score": m.away_score,
                "utc_date": m.utc_date,
            })

    return results, totals_rows, homes


OFF_COMP, OFF_SEASON = "MLBPH", "2091"


def _off_season(s, comp_code=OFF_COMP, season=OFF_SEASON):
    """A synthetic season: 6 teams, 66 finished games (pairs at a shared kickoff, a tie, a postseason game, a game
    without scores, a scheduled game). Returns the finished game ids in kickoff order."""
    comp = s.execute(select(Competition).where(Competition.code == comp_code)).scalar_one_or_none()
    if comp is not None:
        return [m.id for m in s.execute(select(Match).where(Match.competition_id == comp.id,
                                                            Match.status == MatchStatus.FINISHED)
                                        .order_by(Match.utc_date, Match.id)).scalars()]
    comp = Competition(sport=Sport.MLB, code=comp_code, name=comp_code, area="US", type="LEAGUE")
    s.add(comp)
    s.flush()
    teams = [Team(sport=Sport.MLB, name=f"{comp_code} T{i}") for i in range(6)]
    s.add_all(teams)
    s.flush()
    t0 = datetime(int(season), 4, 1, 17, 5)
    ids = []
    for k in range(66):
        h, a = k % 6, (k + 1 + k // 6) % 6
        if h == a:
            a = (a + 1) % 6
        at = t0 + timedelta(hours=4 * (k // 2))           # two games share each kickoff
        hs, as_ = 1 + (k * 7) % 6, 1 + (k * 5) % 5
        if k == 50:
            hs = as_ = 4                                   # a tie (an away win in today's walk)
        m = Match(sport=Sport.MLB, competition_id=comp.id, season=season, utc_date=at, status=MatchStatus.FINISHED,
                  stage="F" if k == 65 else "R", home_team_id=teams[h].id, away_team_id=teams[a].id,
                  home_score=hs, away_score=as_)
        s.add(m)
        s.flush()
        ids.append(m.id)
    s.add(Match(sport=Sport.MLB, competition_id=comp.id, season=season, utc_date=t0 + timedelta(days=60),
                status=MatchStatus.FINISHED, stage="R", home_team_id=teams[0].id, away_team_id=teams[1].id))
    s.add(Match(sport=Sport.MLB, competition_id=comp.id, season=season, utc_date=t0 + timedelta(days=61),
                status=MatchStatus.SCHEDULED, stage="R", home_team_id=teams[2].id, away_team_id=teams[3].id))
    return ids


@pytest.fixture
def off_db():
    init_db()
    with session_scope() as s:
        return _off_season(s)


def test_off_default_output_is_byte_identical_to_todays_walk(off_db):
    res, tot, homes = _ref_walk(OFF_SEASON, OFF_COMP)
    assert len(res) == 66 - 40 and len(homes) == len(res)
    assert bt.run_backtest(season=OFF_SEASON, competition_code=OFF_COMP) == res
    assert bt.run_backtest(season=OFF_SEASON, competition_code=OFF_COMP, return_totals_rows=True) == tot
    res2, tot2, _ = _ref_walk(OFF_SEASON, OFF_COMP, shrink_frac_override=0.3)
    assert bt.run_backtest(season=OFF_SEASON, competition_code=OFF_COMP, shrink_frac_override=0.3) == res2
    assert repr(bt.run_backtest(season=OFF_SEASON, competition_code=OFF_COMP)) == repr(res)
    assert bt.run_backtest(season="1999", competition_code=OFF_COMP) is None
    assert bt.run_backtest(season=OFF_SEASON, competition_code="NO-SUCH") is None


def test_the_pitcher_layer_rows_carry_todays_home_probability_per_match_id(off_db):
    _, _, homes = _ref_walk(OFF_SEASON, OFF_COMP)
    ref = dict(homes)
    neutral = (PitcherStats("h", None, True), PitcherStats("a", None, True))       # multiplier 1, no shrink
    unknown = (PitcherStats("h", None, False), PitcherStats("a", None, False))     # both missing: 0.76
    warm = off_db[:5]                                                              # in the 40-game warm-up
    inputs = {mid: (neutral if i % 2 else unknown) for i, mid in enumerate(off_db[38:])}
    inputs.update({mid: neutral for mid in warm})
    rows = bt.run_backtest(season=OFF_SEASON, competition_code=OFF_COMP, pitcher_layer=True, pitcher_inputs=inputs)
    assert [r[0] for r in rows] == [mid for mid, _ in homes if mid in inputs]        # walk order, priced games only
    assert not set(warm) & {r[0] for r in rows}
    with session_scope() as s:
        ms = {m.id: m for m in s.execute(select(Match).where(Match.id.in_([r[0] for r in rows]))).scalars()}
        for mid, at, won, p_off, p_on in rows:
            assert p_off == ref[mid]
            assert at == ms[mid].utc_date and won == (ms[mid].home_score > ms[mid].away_score)
            if inputs[mid] is neutral:
                assert p_on == p_off
            else:
                ph, pa = 0.5 + (p_off - 0.5) * 0.76, 0.5 + ((1 - p_off) - 0.5) * 0.76
                assert p_on == pytest.approx(ph / (ph + pa), abs=1e-15)
    tie = [r for r in rows if ms[r[0]].home_score == ms[r[0]].away_score]
    assert tie and tie[0][2] is False                                              # a tie is not a home win
    # the default output is untouched by the flag's existence
    assert bt.run_backtest(season=OFF_SEASON, competition_code=OFF_COMP) == _ref_walk(OFF_SEASON, OFF_COMP)[0]


def test_the_walk_runs_on_a_given_read_only_session_with_the_copys_production_config(tmp_path, monkeypatch):
    p = tmp_path / "copy.db"
    eng = create_engine(f"sqlite:///{p}")
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        ids = _off_season(s, "MLB", "2026")
        s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version="v2", status="production",
                           parameters={"baseball_config": {"run_shrink_enabled": True, "pitcher_damping": 0.5}}))
        s.commit()
    eng.dispose()
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    with mp.readonly_session(p) as s:
        assert bt._load_production_config(s).run_shrink_enabled is True
        res, _, homes = _ref_walk("2026", "MLB", scope=lambda: nullcontext(s))
        assert bt.run_backtest(season="2026", competition_code="MLB", session=s) == res
        inputs = {mid: (PitcherStats("h", 3.1, True), PitcherStats("a", None, False)) for mid in ids}
        held = tmp_path / "held.started.json"                   # the sealed read stands only on a reservation
        held.write_text("{}")
        monkeypatch.setattr(mp, "RESERVATION", str(held))
        rows = bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs=inputs,
                               session=s, sealed_read=True)
    assert [(r[0], r[3]) for r in rows] == homes and all(r[3] != r[4] for r in rows)
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before                    # read-only: the copy is untouched


# ===================================================================================================== ON equals live --

LV_COMP, LV_SEASON = "MLBLV", "2094"
# the as-of sums per starter (outs, er, gs) and per team (season (outs, er), recent window (outs, er))
STARTERS = {"pA": (90, 12, 5), "pB": (12, 2, 0), "pD": (25, 7, 2), "pE": (40, 5, 1)}      # pB: an opener (GS 0)
BULLPENS = {0: ((150, 20), (30, 6)),        # the recent window at exactly 10 IP: weighted
            1: ((120, 15), (29, 3)),        # just under 10 IP: not weighted
            3: ((90, 10), None), 5: ((60, 9), None)}            # teams 2 and 4: no bullpen row
# (home team, home starter, away team, away starter); None = listed without a source id; "pC" = no prior appearance
LV_GAMES = [(0, "pA", 1, "pE"),            # blend with the recent window / blend, window just under, eff-IP capped
            (2, "pA", 3, "pB"),            # starter + league bullpen / opener: half-weighted bullpen
            (5, "pC", 4, "pC"),            # no-prior starter: half-weighted / neither: neutral (era None)
            (3, None, 2, "pD"),            # no source id: half-weighted / starter + league bullpen
            (4, "pE", 0, "pB")]            # starter + league bullpen / opener with the recent-window bullpen
CONFIGS = {"mlbpv1-default": {},
           "mlbpv1-variant": {"starter_eff_ip_enabled": True, "pitcher_anchor_mode": "league", "pitcher_damping": 0.5,
                              "league_era": 4.0, "run_shrink_enabled": True}}


def _side(team, psid):
    bp = BULLPENS.get(team)
    return {"name": psid or "", "starter": STARTERS.get(psid) if psid else None,
            "bullpen": bp[0] if bp else None, "recent": bp[1] if bp else None}


# 601 item 4(d): the parity test's fixture carries what the 2026 path read beside the profiles: a hitter's park, a
# pitcher's park and book TOTALS lines (a median of three, one, none), so a park factor or a total line that reached
# the home probability would show. (venue, [TOTALS lines]) per LV game.
LV_EXTRAS = [("Coors Field", [8.5, 11.5, 9.5]), ("Petco Park", [7.5]), (None, []), ("Coors Field", [10.5]),
             (None, [6.5, 12.5, 9.0])]
# ARCHITECT 2026-12-21, addendum 744 item 4(e): the parity holds "with stored book rows and without". 1X2 book rows per
# LV game, captured two hours before first pitch: two complete books, none, one complete book, a HOME-only capture
# (no complete book: the close is unpriced), none. Two games have a priced close, three do not.
LV_1X2 = [((1.62, 2.40), (1.65, 2.30)), None, ((3.10, 1.40),), "HOME-only", None]
# 744 item 4(d): the record on every MLB row the live path prices, in its key order
REC_744 = {"applied": False, "enabled": False, "w": None, "market_home": None, "market_away": None,
           "retired": "addendum 744"}
# the recorded run's configuration (docs/registry/experiments.json, mlb-pitchers-v1, run.result): production v2's
# stored baseball_config, the blend on at 0.5
_RECORDED = next(e for e in json.loads((ROOT / "docs" / "registry" / "experiments.json").read_text())
                 if e.get("id") == "mlb-pitchers-v1")["run"]["result"]
# the parity test's configurations: CONFIGS (the blend off) and two with the blend on in the stored configuration
PARITY_CONFIGS = {**CONFIGS, "mlbpv1-blend-on": {"market_blend_enabled": True, "market_blend_w": 0.5},
                  "mlbpv1-recorded": _RECORDED["baseball_config"]}


def _live_db():
    """The live path's DB: the stored rows equal the as-of sums (era = 27 er / outs, IP = outs / 3; the bullpen's
    recent_era only from 10 IP, as sync_bullpen_stats stores it). The 1X2 book rows of LV_1X2 are there and the price
    does not read them (744 item 4(b), (e)); the venues and the TOTALS lines of LV_EXTRAS (601 item 4(d): the park
    factor and the line, which the pitcher-less price does not read)."""
    init_db()
    with session_scope() as s:
        comp = s.execute(select(Competition).where(Competition.code == LV_COMP)).scalar_one_or_none()
        if comp is not None:
            return [m.id for m in s.execute(select(Match).where(Match.competition_id == comp.id,
                                                                Match.status == MatchStatus.SCHEDULED)
                                            .order_by(Match.utc_date)).scalars()]
        comp = Competition(sport=Sport.MLB, code=LV_COMP, name=LV_COMP, area="US", type="LEAGUE")
        s.add(comp)
        s.flush()
        teams = [Team(sport=Sport.MLB, name=f"{LV_COMP} T{i}") for i in range(6)]
        s.add_all(teams)
        s.flush()
        t0 = datetime(2094, 5, 1, 23, 5)
        for k in range(36):
            h, a = k % 6, (k + 1 + k // 6) % 6
            if h == a:
                a = (a + 1) % 6
            s.add(Match(sport=Sport.MLB, competition_id=comp.id, season=LV_SEASON, utc_date=t0 + timedelta(days=k),
                        status=MatchStatus.FINISHED, home_team_id=teams[h].id, away_team_id=teams[a].id,
                        home_score=1 + (k * 7) % 7, away_score=1 + (k * 3) % 5))
        out = []
        for i, (h, hp, a, ap) in enumerate(LV_GAMES):
            m = Match(sport=Sport.MLB, competition_id=comp.id, season=LV_SEASON,
                      utc_date=t0 + timedelta(days=40, hours=i), status=MatchStatus.SCHEDULED,
                      home_team_id=teams[h].id, away_team_id=teams[a].id, venue=LV_EXTRAS[i][0])
            s.add(m)
            s.flush()
            out.append(m.id)
            for k, line in enumerate(LV_EXTRAS[i][1]):
                for sel in ("OVER", "UNDER"):
                    s.add(Odds(match_id=m.id, bookmaker=f"bk{k}", market="TOTALS", selection=sel, price_decimal=1.91,
                               line=line, captured_at=m.utc_date - timedelta(hours=3), source="lv"))
            books = LV_1X2[i]
            if books == "HOME-only":
                s.add(Odds(match_id=m.id, bookmaker="b0", market="1X2", selection="HOME", price_decimal=1.8,
                           captured_at=m.utc_date - timedelta(hours=2), source="lv744"))
            elif books:
                for k, (ph, pa) in enumerate(books):
                    for sel, price in (("HOME", ph), ("AWAY", pa)):
                        s.add(Odds(match_id=m.id, bookmaker=f"b{k}", market="1X2", selection=sel,
                                   price_decimal=price, captured_at=m.utc_date - timedelta(hours=2), source="lv744"))
            for team, psid in ((teams[h], hp), (teams[a], ap)):
                s.add(MatchParticipant(match_id=m.id, team_id=team.id, role="starting_pitcher", kind="confirmed",
                                       player_source_id=psid, player_name=psid or "unknown"))
        for psid, (outs, er, gs) in STARTERS.items():
            s.add(PitcherSeasonStats(player_source_id=psid, player_name=psid, season=LV_SEASON, games_started=gs,
                                     innings_pitched=outs / 3, earned_runs=er, era=27 * er / outs))
        for t, ((outs, er), rc) in BULLPENS.items():
            rec = rc if rc and rc[0] / 3 >= asof.RECENT_MIN_IP else None
            s.add(BullpenSeasonStats(team_id=teams[t].id, season=LV_SEASON, innings_pitched=outs / 3, earned_runs=er,
                                     era=27 * er / outs, recent_era=27 * rec[1] / rec[0] if rec else None,
                                     recent_innings_pitched=rc[0] / 3 if rc else None))
        for v, c in CONFIGS.items():
            s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version=v, status="candidate",
                               parameters={"baseball_config": c}))
    return out


def _ref_resolver_2026(s, cfg, season):
    """THE 2026 LIVE RESOLVER, FROZEN (src/walters/training.py at 1944e5f1, _generate_predictions_mlb, the block
    between the run profiles and the upcoming games, VERBATIM, re-indented; ARCHITECT 2026-11-30, addendum 601 item
    4(h): "the ON arm's own computation and the as-of module stay pinned, for the 2027 candidate"). It left the live
    path with the layer; this copy keeps the ON arm's construction pinned to what 2026 priced. Returns the resolver."""
    from src.db.schema import MatchParticipant
    from src.models.baseball import PitcherStats

    # Pitcher stats by player_source_id → blended starter+bullpen ERA.
    # Starters come from sync_pitchers (probable starters per game),
    # season ERA from sync_pitcher_stats, bullpen ERA from
    # sync_bullpen_stats. The blend + shrinkage happens in
    # _resolve_pitcher below.
    # Lookups by match_id/team_id → starting pitcher (name + source_id)
    pitcher_by_match_team: dict[tuple[int, int], tuple[str, str | None]] = {}
    for p in s.execute(
        select(MatchParticipant).where(MatchParticipant.role == "starting_pitcher")
    ).scalars():
        pitcher_by_match_team[(p.match_id, p.team_id)] = (
            p.player_name, p.player_source_id,
        )

    # Phase 11: pitcher ERA lookup. Pull season ERA for any pitcher in
    # pitcher_by_match_team. Wraps a defensive sample-shrinkage so a
    # pitcher with very few innings doesn't dominate the prediction.
    from src.db.schema import PitcherSeasonStats, BullpenSeasonStats
    # THE GAME'S SEASON (ARCHITECT 2026-10-23, addendum 162 item 1(b)): a pitcher's row is keyed by
    # (source_id, season) and read for the game's own season (Match.season as stored), never another
    # season's; no row for it is "no stats" (the missing-starter shrink below).
    # (source_id, season) -> (era, ip, games_started)
    pitcher_era_by_source_season: dict[tuple[str, str], tuple[float, float, int]] = {}
    source_ids_needed = {
        sid for (_, sid) in pitcher_by_match_team.values()
        if sid is not None
    }
    if source_ids_needed:
        for ps in s.execute(
            select(PitcherSeasonStats).where(
                PitcherSeasonStats.player_source_id.in_(source_ids_needed)
            )
        ).scalars():
            if ps.era is not None and ps.innings_pitched > 0:
                pitcher_era_by_source_season[(ps.player_source_id, ps.season)] = (
                    ps.era, ps.innings_pitched, ps.games_started or 0,
                )

    # Phase 12.2: load bullpen ERA per team for the season.
    # team_id -> (era, ip)
    bullpen_era_by_team_id: dict[int, tuple[float, float]] = {}
    # Phase 12.4: also track the season/recent split for visibility
    bullpen_detail_by_team_id: dict[int, dict] = {}
    # Recent bullpen form blend weight — same 70/30 shape as offense
    # recent-form. Deliberately moderate: bullpen performance is noisy,
    # three bad outings can be collapse or just variance.
    BULLPEN_RECENT_WEIGHT = 0.30
    for bp in s.execute(
        select(BullpenSeasonStats).where(BullpenSeasonStats.season == season)
    ).scalars():
        if bp.era is None or bp.innings_pitched <= 0:
            continue
        season_era = bp.era
        # Blend in recent form if available
        effective_era = season_era
        if bp.recent_era is not None:
            effective_era = ((1 - BULLPEN_RECENT_WEIGHT) * season_era
                             + BULLPEN_RECENT_WEIGHT * bp.recent_era)
        bullpen_era_by_team_id[bp.team_id] = (effective_era, bp.innings_pitched)
        bullpen_detail_by_team_id[bp.team_id] = {
            "season_era": round(season_era, 2),
            "recent_era": round(bp.recent_era, 2) if bp.recent_era is not None else None,
            "effective_era": round(effective_era, 2),
            "recent_ip": bp.recent_innings_pitched,
        }

    # Starter typically pitches ~5.5 IP, bullpen ~3.5 IP in modern MLB.
    # Blend at those weights for an "effective whole-game ERA" the
    # opponent will face.
    STARTER_WEIGHT = 5.5 / 9.0  # 0.611
    BULLPEN_WEIGHT = 3.5 / 9.0  # 0.389
    # Bullpen halflife is larger than starter halflife: bullpens
    # aggregate over many pitchers and innings, so their ERA is more
    # stable. Most teams hit 50+ IP within the first month of the
    # season; this mainly handles April / season-start cases.
    BULLPEN_HALFLIFE_IP = 50.0

    from src.models.baseball import starter_shrink_weight
    # (match_id, team_id) -> raw→shrunk starter trail for factor_breakdown,
    # so the export shows WHAT the model actually used, not just raw stats.
    starter_detail_by_key: dict[tuple[int, int], dict] = {}

    def _resolve_pitcher(match_id: int, team_id: int, match_season: str) -> PitcherStats | None:
        """
        Return PitcherStats with a blended starter+bullpen ERA.

        The starter ERA contributes 61% (5.5 IP / 9), the bullpen ERA
        contributes 39% (3.5 IP / 9). Both are shrunk toward league
        average by IP before blending. The result represents the
        expected ERA the opponent's hitters will face over the whole
        game, not just the starter.

        Behavior table:
          - Starter has stats, team has bullpen stats → full blend
          - Starter is a reliever (games_started==0) → use only
            bullpen ERA (the team will likely use bullpen-game pattern)
          - Starter has no stats but team has bullpen → use bullpen
            weighted at 50% (with 50% neutral) — neutral on the
            unknown half, bullpen on the known half
          - No data at all → era=None (neutral, handled by
            _pitcher_multiplier)
        """
        key = (match_id, team_id)
        if key not in pitcher_by_match_team:
            return None
        name, source_id = pitcher_by_match_team[key]

        # 1) Resolve starter component (shrunk toward league avg)
        starter_era = None
        if source_id and (source_id, match_season) in pitcher_era_by_source_season:
            era, ip, gs = pitcher_era_by_source_season[(source_id, match_season)]
            if gs == 0:
                # Reliever being used as opener / bullpen game.
                # Skip starter component entirely.
                starter_era = None
            else:
                # Sample shrinkage toward league avg, 30 IP halflife.
                # Effective IP may be capped at per_start × GS (Phase
                # 12.9, config-gated) so relief-heavy innings don't
                # masquerade as starter evidence.
                eff_ip, w = starter_shrink_weight(ip, gs, cfg)
                starter_era = w * era + (1 - w) * cfg.league_era
                starter_detail_by_key[key] = {
                    "raw_era": round(era, 2),
                    "ip": round(ip, 1),
                    "gs": gs,
                    "effective_ip": round(eff_ip, 1),
                    "shrink_w": round(w, 3),
                    "shrunk_era": round(starter_era, 2),
                }

        # 2) Resolve bullpen component (shrunk toward league avg)
        bullpen_era = None
        if team_id in bullpen_era_by_team_id:
            bp_era, bp_ip = bullpen_era_by_team_id[team_id]
            w = bp_ip / (bp_ip + BULLPEN_HALFLIFE_IP)
            bullpen_era = w * bp_era + (1 - w) * cfg.league_era

        # 3) Blend
        if starter_era is not None and bullpen_era is not None:
            blended = (STARTER_WEIGHT * starter_era +
                       BULLPEN_WEIGHT * bullpen_era)
            return PitcherStats(name=name, era=blended, starter_known=True)
        elif starter_era is not None:
            # No bullpen data — blend starter with league avg for bullpen
            blended = (STARTER_WEIGHT * starter_era +
                       BULLPEN_WEIGHT * cfg.league_era)
            return PitcherStats(name=name, era=blended, starter_known=True)
        elif bullpen_era is not None:
            # Bullpen-game or unknown starter — use bullpen ERA but pull
            # halfway to league avg to reflect that we don't know what
            # the starter portion looks like. Starter is NOT known here.
            blended = 0.5 * bullpen_era + 0.5 * cfg.league_era
            return PitcherStats(name=name, era=blended, starter_known=False)
        else:
            # No data at all — starter unknown
            return PitcherStats(name=name, era=None, starter_known=False)

    return _resolve_pitcher


def _ref_shrink_2026(pred, home_pitcher, away_pitcher):
    """The 2026 live path's Phase 12.3 shrink, FROZEN (training.py at 1944e5f1, after predict_game), verbatim."""
    # Phase 12.3: missing-starter uncertainty.
    # When a starter is unknown, the model has been treating the
    # missing data as league-average, which produces falsely
    # confident predictions (calibration diagnostic showed the
    # 60-70% bins were overconfident, and several of those games
    # had null starters). Less information should mean less
    # confidence, so we shrink the win probabilities toward 50/50
    # proportional to how much starter info is missing.
    #
    # One side unknown → shrink factor 0.88 (mild pull)
    # Both sides unknown → shrink factor 0.76 (stronger pull)
    # This only touches games with missing starters; games with
    # both starters confirmed are unaffected.
    missing = 0
    if home_pitcher is None or not home_pitcher.starter_known:
        missing += 1
    if away_pitcher is None or not away_pitcher.starter_known:
        missing += 1
    if missing > 0:
        shrink = 0.88 if missing == 1 else 0.76
        p_home_adj = 0.5 + (pred.p_home - 0.5) * shrink
        p_away_adj = 0.5 + (pred.p_away - 0.5) * shrink
        # Renormalize (no draws in baseball, so they should sum to 1
        # already, but guard against drift)
        tot = p_home_adj + p_away_adj
        pred.p_home = p_home_adj / tot
        pred.p_away = p_away_adj / tot
    return pred.p_home, pred.p_away


@pytest.mark.parametrize("version", sorted(CONFIGS))
def test_the_on_arm_equals_a_frozen_copy_of_the_2026_live_resolver_on_rows_equal_to_the_as_of_sums(version):
    """Replaces "ON equals the live path" (retired, 601 item 4(h)): the ON arm's PitcherStats and its shrunk p_home
    equal, exactly, what the 2026 live resolver and shrink computed from stored rows equal to the as-of sums, on the
    same profiles and config. Every branch of the construction is walked (5 blends, 5 half-weighted or neutral)."""
    from dataclasses import replace

    ids = _live_db()
    cfg = BaseballConfig(**CONFIGS[version])
    paths = Counter()
    with session_scope() as s:
        resolve = _ref_resolver_2026(s, cfg, LV_SEASON)
        comp = s.execute(select(Competition).where(Competition.code == LV_COMP)).scalar_one()
        finished = list(s.execute(select(Match).where(Match.competition_id == comp.id,
                                                      Match.status == MatchStatus.FINISHED)).scalars())
        profiles = estimate_run_profiles([{"home_team_id": m.home_team_id, "away_team_id": m.away_team_id,
                                           "home_score": m.home_score, "away_score": m.away_score,
                                           "utc_date": m.utc_date} for m in finished])
        for mid, (h, hp, a, ap) in zip(ids, LV_GAMES):
            m = s.get(Match, mid)
            live = (resolve(m.id, m.home_team_id, m.season), resolve(m.id, m.away_team_id, m.season))
            on = (asof.pitcher_stats_asof(_side(h, hp), cfg), asof.pitcher_stats_asof(_side(a, ap), cfg))
            for lv, o in zip(live, on):
                assert (lv.era, lv.starter_known) == (o.era, o.starter_known)
                paths[("blend" if o.starter_known and o.era is not None else "half/neutral" if not o.starter_known
                       else "?")] += 1
            pred = predict_game(profiles[m.home_team_id], profiles[m.away_team_id], *on, cfg)
            ref = _ref_shrink_2026(replace(pred), *live)
            assert asof.missing_starter_shrink(pred.p_home, pred.p_away, *on) == ref           # exact
    assert paths["blend"] == 5 and paths["half/neutral"] == 5


def row_park(s, mid):
    fb = s.execute(select(Prediction).where(Prediction.match_id == mid)).scalar_one().factor_breakdown
    assert "park_notes" not in fb
    return fb["park_factor"] if "park_factor" in fb else "ABSENT"


def _parity_versions():
    """Every PARITY_CONFIGS row, added if absent: independent of _live_db's early return (another test may have
    removed MLB model_versions rows since the first build)."""
    with session_scope() as s:
        for v, c in PARITY_CONFIGS.items():
            if s.execute(select(ModelVersion).where(ModelVersion.version == v)).scalar_one_or_none() is None:
                s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version=v, status="candidate",
                                   parameters={"baseball_config": c}))


@pytest.mark.parametrize("version", sorted(PARITY_CONFIGS))
def test_744_parity_the_stored_home_probability_is_the_off_arms_call(version, monkeypatch):
    """THE PARITY TEST (ARCHITECT 2026-11-30, addendum 601 item 4(d), verbatim: "P3, THE PARITY TEST compares the figure
    BEFORE the blend, on the same fixture rows, profiles and config, and shows that the total line does not move the
    home probability. It is one call with the same arguments, so I expect equality to the float"), MOVED by ARCHITECT
    2026-12-21, addendum 744 item 4(e), verbatim: "THE PARITY TEST of 601 item 4(d) moves from the figure before the
    blend to the stored figure itself: on the same fixture rows, profiles and config, with stored book rows and
    without, the stored home probability equals the OFF arm's one call, to the float." On rows that list a starter
    with stats and a bullpen on every game, at a hitter's and a pitcher's park, with TOTALS lines and with 1X2 book
    rows on two games' priced closes (LV_1X2): the live path's one call carries no pitcher and no factor adjustment;
    its home probability equals, to the float, the OFF arm's call (backtest.run_backtest's form) and improve's replay
    form on the same profiles and config, with the line and without it; the STORED probability is that figure, no
    shrink and no blend after it, under configurations with the blend off, on at 0.5, and the recorded run's."""
    import src.models.baseball as bb
    from src.walters.close import close_1x2, outcomes_for, priced
    from src.walters.training import _generate_predictions_mlb

    assert _RECORDED["production_version"] == "v2"
    assert _RECORDED["baseball_config"]["market_blend_enabled"] is True
    assert _RECORDED["baseball_config"]["market_blend_w"] == 0.5
    ids = _live_db()
    _parity_versions()
    calls = []
    real = bb.predict_game

    def spy(**kw):
        out = real(**kw)
        calls.append((kw, out.p_home, out.p_away))
        return out
    monkeypatch.setattr(bb, "predict_game", spy)
    _generate_predictions_mlb(LV_COMP, LV_SEASON, model_version=version)
    monkeypatch.setattr(bb, "predict_game", real)
    assert len(calls) == len(LV_GAMES)
    cfg = BaseballConfig(**PARITY_CONFIGS[version])
    with_books = without = 0
    with session_scope() as s:
        comp = s.execute(select(Competition).where(Competition.code == LV_COMP)).scalar_one()
        finished = list(s.execute(select(Match).where(Match.competition_id == comp.id,
                                                      Match.status == MatchStatus.FINISHED)).scalars())
        profiles = estimate_run_profiles([{"home_team_id": m.home_team_id, "away_team_id": m.away_team_id,
                                           "home_score": m.home_score, "away_score": m.away_score,
                                           "utc_date": m.utc_date} for m in finished])
        lines_seen = []
        for mid, (venue, lines), (kw, p_home, p_away) in zip(ids, LV_EXTRAS, calls):
            m = s.get(Match, mid)
            assert set(kw) == {"home_profile", "away_profile", "config", "market_total_line"}   # no pitcher, no factor
            hp, ap = profiles[m.home_team_id], profiles[m.away_team_id]
            assert (kw["home_profile"], kw["away_profile"], kw["config"]) == (hp, ap, cfg)    # same profiles, config
            assert kw["market_total_line"] == (sorted(lines)[len(lines) // 2] if lines else None)   # still passed
            lines_seen.append(kw["market_total_line"])
            off = real(hp, ap, home_pitcher=None, away_pitcher=None, config=cfg)          # backtest.py's OFF call
            replay = real(home_profile=hp, away_profile=ap, config=cfg)                  # improve's replay call
            assert p_home == off.p_home == replay.p_home and p_away == off.p_away         # to the float
            for line in (None, 6.5, 9.5, 13.5):                                           # the line moves no side
                assert real(hp, ap, config=cfg, market_total_line=line).p_home == off.p_home
            if venue:                                     # the park the 2026 path applied would have moved it
                from src.models.factors import park_factor_adjustment
                park = park_factor_adjustment(venue, sport_is_baseball=True)
                assert real(hp, ap, config=cfg, factor_adjustment=park).p_home != off.p_home
                # ARCHITECT 2026-11-30, addendum 610 item 3(1): park_factor / park_notes are NOT WRITTEN on a row
                # that carries the key ("the price read no park"); main wrote round(park.home_xg_multiplier, 3)
                assert row_park(s, mid) == "ABSENT"
            row = s.execute(select(Prediction).where(Prediction.match_id == mid)).scalar_one()
            # 744 item 4(e): the STORED figure is the OFF arm's one call, to the float: no shrink, no blend after it
            assert row.home_win_prob == p_home == off.p_home == replay.p_home
            assert row.away_win_prob == p_away == off.p_away
            assert row.factor_breakdown["pitcher_layer"] == "retired"
            assert row.factor_breakdown["market_blend"] == REC_744                       # 744 item 4(d)
            book = list(s.execute(select(Odds).where(Odds.match_id == mid, Odds.market == "1X2")).scalars())
            cl = close_1x2(book, m.utc_date, outcomes_for(m.sport)) if book else None
            if priced(cl):
                with_books += 1
                if cfg.market_blend_enabled and cfg.market_blend_w != 0:      # the 2026 arithmetic would have moved it
                    w, fair = cfg.market_blend_w, cl["fair"]
                    h = (1 - w) * off.p_home + w * fair["HOME"]
                    a = (1 - w) * off.p_away + w * fair["AWAY"]
                    assert h / (h + a) != row.home_win_prob
            else:
                without += 1
        assert any(x is not None for x in lines_seen) and None in lines_seen
        assert with_books == 2 and without == 3                                  # with stored book rows and without
    # the listing is there and the price did not read it: a pitcher fed to the same call would have moved it
    kw0 = calls[0][0]
    with_pitchers = real(kw0["home_profile"], kw0["away_profile"], PitcherStats("x", 2.0, True),
                         PitcherStats("y", 6.0, True), cfg)
    assert with_pitchers.p_home != calls[0][1]


def test_the_constructed_sides_cover_every_branch_of_the_live_construction():
    cfg = BaseballConfig()
    full = asof.pitcher_stats_asof(_side(0, "pA"), cfg)
    no_recent = asof.pitcher_stats_asof({**_side(0, "pA"), "recent": None}, cfg)
    assert full.starter_known and full.era != no_recent.era                        # the 10.0 IP window is weighted
    under = asof.pitcher_stats_asof(_side(1, "pA"), cfg)
    assert under.era == asof.pitcher_stats_asof({**_side(1, "pA"), "recent": None}, cfg).era    # 9.67 IP: not
    assert asof.pitcher_stats_asof(_side(2, "pA"), cfg).starter_known                         # starter + league pen
    opener = asof.pitcher_stats_asof(_side(3, "pB"), cfg)
    assert not opener.starter_known and opener.era is not None                     # GS 0: half-weighted bullpen
    neutral = asof.pitcher_stats_asof(_side(4, "pC"), cfg)
    assert (neutral.era, neutral.starter_known) == (None, False)
    capped = BaseballConfig(starter_eff_ip_enabled=True)
    assert (asof.pitcher_stats_asof(_side(1, "pE"), capped).era != asof.pitcher_stats_asof(_side(1, "pE"), cfg).era)
    # the shrink: none missing unchanged; one 0.88; two 0.76; renormalised
    k = PitcherStats("k", 3.0, True)
    u = PitcherStats("u", None, False)
    assert asof.missing_starter_shrink(0.6, 0.4, k, k) == (0.6, 0.4)
    assert asof.missing_starter_shrink(0.6, 0.4, k, u)[0] == pytest.approx(0.5 + 0.1 * 0.88)
    assert asof.missing_starter_shrink(0.6, 0.4, None, u)[0] == pytest.approx(0.5 + 0.1 * 0.76)


# ===================================================================================================== classification --

def _receipt_mod():
    spec = importlib.util.spec_from_file_location("mlb_pitcher_asof_receipt_t507",
                                                  ROOT / "tests" / "test_mlb_pitcher_asof_receipt.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _pregame_everywhere(p):
    """Every game gets both sides' starting_pitcher listed at kickoff (the boxscore starter's id where one exists)."""
    con = sqlite3.connect(p)
    for gid, kick, h, a in con.execute("SELECT id, utc_date, home_team_id, away_team_id FROM matches").fetchall():
        for team, pid in ((h, "p1"), (a, "p2")):
            con.execute("INSERT INTO match_participants (match_id, team_id, role, kind, player_name, player_source_id, "
                        "source, refreshed_at) VALUES (?, ?, 'starting_pitcher', 'confirmed', ?, ?, 'mlb_stats_api', ?)",
                        (gid, team, pid, pid, kick))
    con.commit()
    con.close()


def test_the_classification_is_the_receipts_and_the_cohort_is_both_sides_on_a_path(tmp_path):
    rt = _receipt_mod()
    p = tmp_path / "copy.db"
    rt.build(p)
    for variant in (False, True):
        if variant:
            _pregame_everywhere(p)
        con = sqlite3.connect(p)
        d = asof.load(con, "2025")
        con.close()
        cls = asof.classify(d, "2025")
        c = asof.reconstruct(d)
        assert cls["counts"] == c                                                  # the receipt's counts, unchanged
        per_side = Counter(g[side]["label"] for g in cls["games"].values() for side in asof.SIDES)
        assert per_side == Counter({k: v for k, v in c.items() if k.startswith("P ")})
        assert len(cls["games"]) == c["regular games read"] == 5
        one = {mid: Counter(g[side]["label"] for side in asof.SIDES) for mid, g in cls["games"].items()}
        want = sorted(mid for mid, o in one.items() if sum(o[k] for k in asof.PATHS) == 2)
        assert asof.cohort_ids(cls) == want
        for g in cls["games"].values():
            for side in asof.SIDES:
                x = g[side]
                if x["label"] not in asof.PATHS:
                    assert x["starter"] is None and x["bullpen"] is None and x["recent"] is None
                assert (x["starter"] is not None) == (x["label"] in (asof.PATHS[0], asof.PATHS[1]))
                assert (x["bullpen"] is not None) == (x["label"] in (asof.PATHS[0], asof.PATHS[2]))
        if not variant:
            assert want == []                                                      # no game has both sides on a path
        else:
            # g0..g4 at T0 + 0, 1, 2, 2, 3 days; every side listed at kickoff (p1 home, p2 away)
            assert len(want) == 1
            con = sqlite3.connect(p)
            g4 = con.execute("SELECT id FROM matches WHERE external_ids LIKE '%5004%'").fetchone()[0]
            con.close()
            g = cls["games"][g4]
            # g4 home: p1's prior g0 + g1 starts (36 outs, ER 4, GS 2) and H's g0 relief r1 (9 outs, ER 1)
            assert (g["home"]["label"], g["home"]["starter"], g["home"]["bullpen"], g["home"]["recent"]) == \
                (asof.PATHS[0], (36, 4, 2), (9, 1), None)
            # g4 away: p2's prior g0 has earned_runs NULL: not reconstructable, so g4 is not in the cohort
            assert g["away"]["label"].startswith("P not reconstructable") and g4 not in want


def test_the_recent_window_carries_its_earned_runs(tmp_path):
    p = tmp_path / "w.db"
    eng = create_engine(f"sqlite:///{p}")
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        comp = Competition(sport=Sport.MLB, code="MLB", name="MLB", area="US", type="LEAGUE")
        h = Team(sport=Sport.MLB, name="Hawks", external_ids={SRC: "147"})
        a = Team(sport=Sport.MLB, name="Owls", external_ids={SRC: "111"})
        s.add_all([comp, h, a])
        s.flush()
        early = Match(sport=Sport.MLB, competition_id=comp.id, season="2026", utc_date=datetime(2026, 6, 1, 17, 0),
                      status=MatchStatus.FINISHED, stage="R", home_team_id=h.id, away_team_id=a.id,
                      external_ids={SRC: "1"})
        late = Match(sport=Sport.MLB, competition_id=comp.id, season="2026", utc_date=datetime(2026, 6, 11, 23, 0),
                     status=MatchStatus.FINISHED, stage="R", home_team_id=h.id, away_team_id=a.id,
                     external_ids={SRC: "2"})
        s.add_all([early, late])
        s.flush()
        for pid, outs, er in (("r1", 18, 2), ("r2", 12, 3)):
            s.add(PitcherAppearance(match_id=early.id, source_game_id="1", game_date=early.utc_date,
                                    team_source_id="147", pitcher_id=pid, outs=outs, is_starter=False, earned_runs=er))
        s.add(MatchParticipant(match_id=late.id, team_id=h.id, role="starting_pitcher", kind="confirmed",
                               player_name="new", player_source_id="new", refreshed_at=late.utc_date))
        late_id = late.id
        s.commit()
    eng.dispose()
    con = sqlite3.connect(p)
    cls = asof.classify(asof.load(con, "2026"), "2026")
    con.close()
    side = cls["games"][late_id]["home"]
    assert side == {"label": asof.PATHS[2], "name": "new", "starter": None, "bullpen": (30, 5), "recent": (30, 5)}
    ps = asof.pitcher_stats_asof(side, BaseballConfig())
    bp_era = 27 * 5 / 30
    eff = 0.7 * bp_era + 0.3 * bp_era
    w = 10 / (10 + 50)
    assert ps.starter_known is False and ps.era == pytest.approx(0.5 * (w * eff + (1 - w) * 4.2) + 0.5 * 4.2)


# ===================================================================================================== the ledger --

@pytest.fixture
def ledger(tmp_path, monkeypatch):
    """A tmp copy of the real registry; the ids and the reservation in tmp (tests/test_ncaa_elo_v2.py's pattern). The
    real entry holds the frozen cohort, the one run and the REJECT verdict (ARCHITECT 2026-11-06 09:25 ET, addendum
    266); the copy's entry is put back to declared, unfrozen and unrun, so the harness's mechanics stay exercised as
    built (the ncaa-elo-v1r precedent, #393; nfl-elo-v2's, addendum 265)."""
    p = tmp_path / "experiments.json"
    entries = json.loads((ROOT / "docs" / "registry" / "experiments.json").read_text())
    e = next(x for x in entries if x["id"] == mp.EID)
    e.update({"status": "declared", "test_cohort": None, "run": None, "verdict": None})
    p.write_text(json.dumps(entries, indent=2) + "\n")
    monkeypatch.setattr(reg, "LEDGER", str(p))
    monkeypatch.setattr(reg, "IDS_DIR", str(tmp_path / "ids"))
    monkeypatch.setattr(mp, "RESERVATION", str(tmp_path / "mlb-pitchers-v1.started.json"))
    monkeypatch.setattr(reg, "cross_ref_guard", lambda eid, no_fetch=False, repo=None: f"guard {eid}: stub")
    return p


def _edit(ledger, fn):
    entries = json.loads(Path(ledger).read_text())
    out = []
    for e in entries:
        if e["id"] == mp.EID:
            e = fn(e)
        if e is not None:
            out.append(e)
    Path(ledger).write_text(json.dumps(out, indent=2) + "\n")


# ===================================================================================================== the fence --

def test_the_fence_refuses_the_pitcher_layer_on_2026_while_declared_and_unrun_and_when_absent(ledger):
    for season in ("2026", None, " 2026 "):
        why = mp.fence_walk("MLB", season)
        assert why and mp.FENCE_TEXT in why and "declared and unrun" in why
        with pytest.raises(mp.PitcherFenceRefused) as ex:
            bt.run_backtest(season=season, competition_code="mlb", pitcher_layer=True, pitcher_inputs={})
        assert isinstance(ex.value, nb.FenceRefused) and "mlb-pitchers-gate" in str(ex.value)
    assert mp.fence_walk("MLB", "2025") is None and mp.fence_walk("NFL", "2026") is None
    bt.run_backtest(season="2026", competition_code="MLB")                         # OFF: never fenced
    bt.run_backtest(season="2025", competition_code="MLB", pitcher_layer=True, pitcher_inputs={})
    with pytest.raises(mp.PitcherFenceRefused) as ex:                              # Codex on #748 (P1): the flag
        bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs={},
                        sealed_read=True)                                          # alone, no reservation: refused
    assert "sealed_read without the gate's reservation" in str(ex.value) and mp.FENCE_TEXT in str(ex.value)
    assert not os.path.exists(mp.reservation_path())
    Path(mp.reservation_path()).write_text("{}")                                   # the gate's own walk, reserved
    bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs={},
                    sealed_read=True)
    assert mp.sealed_refusal("MLB", "2025") is None and mp.sealed_refusal("NFL", "2026") is None
    os.remove(mp.reservation_path())
    _edit(ledger, lambda e: None)                                                  # absent: fails closed
    assert "absent from the registry" in mp.fence_walk("MLB", "2026")
    with pytest.raises(mp.PitcherFenceRefused):
        bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs={})


def test_the_fence_lifts_once_the_run_is_recorded(ledger):
    reg.record_run(mp.EID, [1, 2, 3], {"verdict": "REJECT"}, reg.LEDGER, reg.IDS_DIR)
    assert mp.run_recorded() and mp.fence_walk("MLB", "2026") is None
    bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs={})


def test_a_fenced_walk_reaching_the_cli_is_refused_exit_2_never_a_traceback(ledger, monkeypatch):
    import cli
    real = bt.run_backtest
    monkeypatch.setattr(bt, "run_backtest", lambda **kw: real(pitcher_layer=True, pitcher_inputs={}, **kw))
    r = CliRunner().invoke(cli.cli, ["backtest", "--season", "2026", "--competition", "MLB"])
    assert r.exit_code == 2 and "REFUSED" in r.output and "Traceback" not in r.output
    assert "mlb-pitchers-v1" in r.output


# ===================================================================================================== the gate copy --

N_GAMES, FIRST_LISTED = 60, 45


def _gate_copy(path: Path, first_listed=FIRST_LISTED, production=True, config=None, rookie_away=()):
    """A 2026 copy: 6 teams (statsapi ids), 60 regular games (3 a day, two sharing a kickoff), each with both
    starters (a three-man rotation per team) and a relief appearance per side, earned runs complete; the
    starting_pitcher rows listed 3 hours before kickoff from game `first_listed` on (so the cohort is games 45-59:
    every side a blend); a production MLB model (baseball_config `config`, default {run_shrink_enabled: True}). A game
    index in `rookie_away` lists an away starter with no prior appearance (an asymmetric game: the away side's
    bullpen half-weighted, starter unknown; the shrink applies)."""
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        comp = Competition(sport=Sport.MLB, code="MLB", name="MLB", area="US", type="LEAGUE")
        teams = [Team(sport=Sport.MLB, name=f"G T{i}", external_ids={SRC: str(100 + i)}) for i in range(6)]
        s.add_all([comp, *teams])
        s.flush()
        starts = Counter()
        t0 = datetime(2026, 5, 1, 17, 5)
        for k in range(N_GAMES):
            day, slot = divmod(k, 3)
            pairs = [(0, 1), (2, 3), (4, 5)] if day % 2 == 0 else [(1, 2), (3, 4), (5, 0)]
            h, a = pairs[slot] if day % 3 else pairs[slot][::-1]
            at = t0 + timedelta(days=day, hours=(0, 0, 3)[slot])
            m = Match(sport=Sport.MLB, competition_id=comp.id, season="2026", utc_date=at, status=MatchStatus.FINISHED,
                      stage="R", home_team_id=teams[h].id, away_team_id=teams[a].id, home_score=1 + (k * 7) % 6,
                      away_score=1 + (k * 5) % 5, external_ids={SRC: str(9000 + k)})
            s.add(m)
            s.flush()
            for t in (h, a):
                sp = f"t{t}s{starts[t] % 3}"
                starts[t] += 1
                s.add(PitcherAppearance(match_id=m.id, source_game_id=str(9000 + k), game_date=at,
                                        team_source_id=str(100 + t), pitcher_id=sp, outs=15 + k % 4, is_starter=True,
                                        earned_runs=k % 4))
                s.add(PitcherAppearance(match_id=m.id, source_game_id=str(9000 + k), game_date=at,
                                        team_source_id=str(100 + t), pitcher_id=f"t{t}r{k % 2}", outs=9 + k % 3,
                                        is_starter=False, earned_runs=k % 3))
                if k >= first_listed:
                    lp = f"rookie{k}" if (t == a and k in rookie_away) else sp
                    s.add(MatchParticipant(match_id=m.id, team_id=teams[t].id, role="starting_pitcher",
                                           kind="confirmed", player_name=lp, player_source_id=lp,
                                           refreshed_at=at - timedelta(hours=3)))
        if production:
            s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version="v2", status="production",
                               parameters={"baseball_config": config or {"run_shrink_enabled": True}}))
        s.commit()
    eng.dispose()
    return path


def _cohort_of(path):
    return asof.cohort_ids(mp.classify_copy(Path(path)))


@pytest.fixture
def gate(ledger, tmp_path, monkeypatch):
    p = _gate_copy(tmp_path / "copy.db")
    ids = _cohort_of(p)
    monkeypatch.setattr(mp, "COHORT_N", len(ids))
    return {"db": p, "ids": ids, "tmp": tmp_path}


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_the_synthetic_copy_has_a_fifteen_game_cohort_all_blends(gate):
    cls = mp.classify_copy(gate["db"])
    assert len(gate["ids"]) == N_GAMES - FIRST_LISTED
    assert {cls["games"][i][s]["label"] for i in gate["ids"] for s in asof.SIDES} == {asof.PATHS[0]}


def test_freeze_writes_the_cohort_file_and_test_cohort_then_the_run_scores_it_and_records_once(gate, monkeypatch):
    import cli
    before = _sha(gate["db"])
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-freeze", "--db", str(gate["db"])])
    assert r.exit_code == 0, r.output
    assert "cohort 15 (declared 15)" in r.output and "NOTHING SCORED" in r.output
    f = Path(reg.IDS_DIR) / "mlb-pitchers-v1.cohort.txt"
    assert f.read_text() == "\n".join(str(i) for i in gate["ids"]) + "\n"
    e = reg.get(mp.EID, reg.LEDGER)
    tc = e["test_cohort"]
    assert tc["n"] == 15 and tc["ids_sha256"] == reg._ids_sha(gate["ids"])
    assert tc["ids_file"] == "docs/registry/ids/mlb-pitchers-v1.cohort.txt" and "confirmation_cohort" not in e
    assert tc["basis"]["games_by_sides_on_a_path"] == {"both": 15, "one": 0, "neither": 45}
    assert sum(tc["basis"]["by_month"].values()) == 15 and tc["basis"]["rule"] == mp.COHORT_RULE
    fp = tc["fingerprint"]                                                         # addendum 193 item 1
    assert set(fp["parts"]) == {"games", "appearances", "starters", "config"} and fp["rule"] == mp.FINGERPRINT_RULE
    assert fp["parts"]["games"]["n"] == 60 and fp["parts"]["config"]["n"] == 1 and "fingerprint " in r.output
    assert e["status"] == "declared" and e["run"] is None
    assert not os.path.exists(mp.reservation_path())                               # the freeze reserves nothing
    calls = []
    real_rr = reg.record_run
    monkeypatch.setattr(reg, "record_run", lambda *a, **k: calls.append(a) or real_rr(*a, **k))
    real_bt = bt.run_backtest

    def walk(**kw):
        assert os.path.exists(mp.reservation_path())                               # reserved before the first read
        assert kw["sealed_read"] is True and kw["pitcher_layer"] is True and kw["season"] == "2026"
        return real_bt(**kw)
    monkeypatch.setattr(bt, "run_backtest", walk)
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-gate", "--db", str(gate["db"])])
    assert r.exit_code == 0, r.output
    assert "scored 15 (the cohort exactly)" in r.output and "VERDICT (computed; the architect rules): " in r.output
    assert len(calls) == 1 and calls[0][0] == mp.EID and sorted(calls[0][1]) == gate["ids"]
    e = reg.get(mp.EID, reg.LEDGER)
    assert e["status"] == "run" and e["run"]["n_scored"] == 15 and e["run"]["result"]["verdict"] in ("PASS", "REJECT")
    assert (Path(reg.IDS_DIR) / "mlb-pitchers-v1.txt").read_text() == f.read_text()
    res = e["run"]["result"]
    assert res["delta"] == res["ll_off"] - res["ll_on"] and res["production_version"] == "v2"
    assert res["baseball_config"]["run_shrink_enabled"] is True
    assert json.loads(Path(mp.reservation_path()).read_text())["cohort_sha256"] == tc["ids_sha256"]
    assert _sha(gate["db"]) == before                                              # the copy never written
    # recorded: the fence is lifted, and a second run refuses (declared and unrun no longer holds)
    assert mp.fence_walk("MLB", "2026") is None
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-gate", "--db", str(gate["db"])])
    assert r.exit_code == 2 and "REFUSED" in r.output and "read once" in r.output


# a production config pitcher_stats_asof reads (league_era, the effective-IP cap), so a default-config build shows
RICH_CONFIG = {"run_shrink_enabled": True, "league_era": 4.0, "starter_eff_ip_enabled": True, "pitcher_damping": 0.5}


@pytest.mark.parametrize("config,rookies", [(None, ()), (RICH_CONFIG, (50, 53))], ids=["default", "asymmetric-rich"])
def test_the_run_scores_both_arms_from_the_same_walk_as_the_reference(ledger, tmp_path, monkeypatch, config, rookies):
    """Both arms pinned to an independent reference: OFF to today's walk; ON to the same walk's profiles fed the
    inputs built HERE from the classification's home and away sides on the copy's production config (built here, not
    by the gate), home as home_pitcher, then the live shrink. The asymmetric copy (a half-weighted away side, the
    shrink applied) on a config pitcher_stats_asof reads makes a home/away swap or a default-config build visible."""
    db = _gate_copy(tmp_path / "copy.db", config=config, rookie_away=rookies)
    ids = _cohort_of(db)
    monkeypatch.setattr(mp, "COHORT_N", len(ids))
    mp.freeze(db)
    r = mp.run(db)
    cfg = BaseballConfig(**(config or {"run_shrink_enabled": True}))
    cls = mp.classify_copy(Path(db))
    inputs = {i: (asof.pitcher_stats_asof(cls["games"][i]["home"], cfg),
                  asof.pitcher_stats_asof(cls["games"][i]["away"], cfg)) for i in ids}
    ons = []
    with mp.readonly_session(Path(db)) as s:
        _, _, homes = _ref_walk("2026", "MLB", scope=lambda: nullcontext(s), pitchers=inputs, ons=ons)
    ref, ref_on = dict(homes), dict(ons)
    assert sorted(ref_on) == ids
    con = sqlite3.connect(db)
    won = {i: hs > as_ for i, hs, as_ in con.execute("SELECT id, home_score, away_score FROM matches")}
    con.close()
    n = len(ids)
    off = math.fsum(mp.ll_home(ref[i], won[i]) for i in ids) / n
    on = math.fsum(mp.ll_home(ref_on[i], won[i]) for i in ids) / n
    assert r["ll_off"] == off and r["ll_on"] == on and r["n"] == n                 # both arms, exactly
    assert r["verdict"] == mp.verdict(off, on) and r["baseball_config"] == cfg.as_dict()
    assert all(cls["games"][i]["home"]["starter"] for i in ids)
    if not rookies:
        assert r["paths"] == {"blend: starter and bullpen / blend: starter and bullpen": n}
        return
    half = [i for i in ids if not inputs[i][1].starter_known]
    assert len(half) == 2 and all(inputs[i][0].starter_known for i in half)
    assert r["paths"]["blend: starter and bullpen / bullpen half-weighted, starter unknown"] == 2
    # the pins bite: a swap of the sides, or the defaults, moves p_on on the asymmetric games
    for i in half:
        h_ps, a_ps = inputs[i]
        assert (asof.pitcher_stats_asof(cls["games"][i]["home"], BaseballConfig()).era != h_ps.era)
        swapped = [(m, (inputs[m][1], inputs[m][0]) if m == i else inputs[m]) for m in ids]
        ons_sw = []
        with mp.readonly_session(Path(db)) as s:
            _ref_walk("2026", "MLB", scope=lambda: nullcontext(s), pitchers=dict(swapped), ons=ons_sw)
        assert dict(ons_sw)[i] != ref_on[i]


def test_freeze_and_run_call_the_cross_ref_guard_and_a_refusal_writes_nothing(gate, monkeypatch):
    """#329 (RULED 2026-10-08): the guard runs before any write in freeze() and before the reservation in run(); a
    refusal names the ref and writes nothing (tests/test_soccer_expansion_confirm.py:206's pin)."""
    db = gate["db"]
    calls = []

    def refusing(eid, no_fetch=False, repo=None):
        calls.append((eid, no_fetch))
        raise reg.RegistryError("stale ref origin/laptop/x holds a different mlb-pitchers-v1.cohort.txt")

    def passing(eid, no_fetch=False, repo=None):
        calls.append((eid, no_fetch))
        return f"guard {eid}: stub"
    walked = []
    real_bt = bt.run_backtest
    monkeypatch.setattr(bt, "run_backtest", lambda **kw: walked.append(kw) or real_bt(**kw))
    cohort = Path(reg.IDS_DIR) / "mlb-pitchers-v1.cohort.txt"
    monkeypatch.setattr(reg, "cross_ref_guard", refusing)
    for nf in (True, False):
        with pytest.raises(mp.GateRefused, match="stale ref origin/laptop/x"):
            mp.freeze(db, no_fetch=nf)
    assert calls == [(mp.EID, True), (mp.EID, False)]
    assert not cohort.exists() and reg.get(mp.EID, reg.LEDGER)["test_cohort"] is None
    monkeypatch.setattr(reg, "cross_ref_guard", passing)
    seen = []
    r = mp.freeze(db, no_fetch=True, echo=seen.append)
    assert calls[-1] == (mp.EID, True) and seen == [f"guard {mp.EID}: stub"] and r["guard"] == seen[0]
    assert cohort.exists()
    monkeypatch.setattr(reg, "cross_ref_guard", refusing)
    with pytest.raises(mp.GateRefused, match="stale ref origin/laptop/x"):
        mp.run(db, no_fetch=True)
    assert calls[-1] == (mp.EID, True)
    assert not os.path.exists(mp.reservation_path()) and not walked                 # nothing reserved, nothing read
    e = reg.get(mp.EID, reg.LEDGER)
    assert e["status"] == "declared" and e["run"] is None
    monkeypatch.setattr(reg, "cross_ref_guard", passing)
    mp.run(db, no_fetch=False)
    assert calls[-1] == (mp.EID, False) and len(walked) == 1
    assert json.loads(Path(mp.reservation_path()).read_text())["guard"] == f"guard {mp.EID}: stub"


def test_a_hash_or_question_mark_in_the_copys_path_keeps_mode_ro_and_reads_that_file(gate):
    """readonly_session hands sqlite3 open_ro's percent-encoded URI: a '#' or '?' cannot cut the filename (opening or
    creating the shorter path read-write) or drop mode=ro."""
    for d in ("bk#1", "q?x"):
        cut = gate["tmp"] / d.split("#")[0].split("?")[0]
        decoy = _gate_copy(cut, config={"run_shrink_enabled": False})              # a database at the cut path
        with sqlite3.connect(decoy) as con:
            con.execute("UPDATE model_versions SET version = 'decoy'")
        decoy_sha = _sha(decoy)
        (gate["tmp"] / d).mkdir()
        p = gate["tmp"] / d / "copy.db"
        p.write_bytes(Path(gate["db"]).read_bytes())
        assert mp.check_db(p) == p.resolve()
        before = _sha(p)
        with mp.readonly_session(p) as s:
            version, cfg = mp.production_config(s)
            files = [row[2] for row in s.connection().exec_driver_sql("PRAGMA database_list")]
            with pytest.raises(Exception, match="readonly"):
                s.connection().exec_driver_sql("CREATE TABLE zz (x INTEGER)")
        assert version == "v2" and cfg.run_shrink_enabled is True and files == [str(p)]
        assert _sha(p) == before and _sha(decoy) == decoy_sha
    assert sorted(x.name for x in gate["tmp"].iterdir() if x.suffix == "" and x.is_file()) == ["bk", "q"]


def test_a_fresh_wal_backup_copy_opens_immutable_and_leaves_no_sidecar(gate):
    """Addendum 198 item 6(ii): a fresh .backup copy is a WAL-mode file with no sidecars; open_ro and readonly_session
    open it with immutable=1 beside mode=ro, read it, and create no -wal/-shm beside it (a plain mode=ro open creates
    both, and refuses where it cannot)."""
    live = gate["tmp"] / "wal-live.db"
    with sqlite3.connect(gate["db"]) as src, sqlite3.connect(live) as dst:
        src.backup(dst)
    with sqlite3.connect(live) as dst:
        dst.execute("PRAGMA journal_mode=WAL")
    d = gate["tmp"] / "walcopy"
    d.mkdir()
    p = d / "copy.db"
    src = sqlite3.connect(live)
    bk = sqlite3.connect(p)
    src.backup(bk)
    bk.close()
    src.close()
    assert sorted(x.name for x in d.iterdir()) == ["copy.db"] and p.read_bytes()[18:20] == bytes([2, 2])
    before = _sha(p)
    con = mp.open_ro(p)
    con.close()
    with mp.readonly_session(p) as s:
        assert mp.production_config(s)[0] == "v2"
    assert sorted(x.name for x in d.iterdir()) == ["copy.db"] and _sha(p) == before


def test_a_missing_copy_path_component_creates_nothing(gate):
    """No file is created at a cut path when nothing is there (the reproduction's empty 0-byte 'bk')."""
    (gate["tmp"] / "bk#2").mkdir()
    p = gate["tmp"] / "bk#2" / "copy.db"
    p.write_bytes(Path(gate["db"]).read_bytes())
    with mp.readonly_session(p) as s:
        assert mp.production_config(s)[0] == "v2"
    assert not (gate["tmp"] / "bk").exists()


def test_from_a_worktree_the_main_checkouts_data_and_hard_links_into_data_are_refused(gate, tmp_path, monkeypatch):
    """The fence keys on every data/: the code checkout's own (DATA_DIR here, elsewhere) and, from a git worktree, the
    main checkout's (git's common dir's parent); and on identity, so a hard link to a data/ file outside data/ is the
    same file."""
    import shutil
    import subprocess
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    main = tmp_path / "main"
    main.mkdir()
    g = ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false", "-C", str(main)]
    subprocess.run(g + ["init", "-q"], check=True)
    subprocess.run(g + ["commit", "-q", "--allow-empty", "-m", "init"], check=True)
    wt = main / ".claude" / "worktrees" / "wt"
    subprocess.run(g + ["worktree", "add", "-q", "--detach", str(wt)], check=True)
    (main / "data").mkdir()
    live = main / "data" / "sports.db"
    live.write_bytes(Path(gate["db"]).read_bytes())
    monkeypatch.setattr(reg, "ROOT", str(wt))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setattr(mp, "DATA_DIR", str(elsewhere))
    assert mp._main_checkout_data() == (main / "data").resolve()
    for p in (live, wt / ".." / ".." / ".." / "data" / "sports.db"):
        with pytest.raises(mp.GateRefused, match="law 5"):
            mp.check_db(p)
    link = tmp_path / "hardlink.db"
    os.link(live, link)
    with pytest.raises(mp.GateRefused, match="hard link into the repo's data/"):
        mp.check_db(link)
    own = elsewhere / "sports.db"
    own.write_bytes(b"x")
    link2 = tmp_path / "hardlink2.db"
    os.link(own, link2)
    with pytest.raises(mp.GateRefused, match="hard link into the repo's data/"):
        mp.check_db(link2)
    copy = tmp_path / "copy_outside.db"
    copy.write_bytes(live.read_bytes())                                            # a real copy passes
    assert mp.check_db(copy) == copy.resolve()
    with pytest.raises(mp.GateRefused, match="law 5"):
        mp.freeze(live)
    assert reg.get(mp.EID, reg.LEDGER)["test_cohort"] is None


def test_an_unreadable_registry_or_a_failed_record_is_refused_exit_2_never_a_traceback(gate, monkeypatch):
    import cli
    db = gate["db"]
    good = Path(reg.LEDGER).read_text()
    Path(reg.LEDGER).write_text(good[: len(good) // 2])                            # truncated: JSONDecodeError
    with pytest.raises(mp.GateRefused, match="cannot be read"):
        mp.declared_unrun()
    why = mp.fence_walk("MLB", "2026")
    assert "cannot be read" in why and "fails closed" in why and mp.FENCE_TEXT in why
    with pytest.raises(mp.PitcherFenceRefused):
        bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs={})
    for cmd in ("mlb-pitchers-freeze", "mlb-pitchers-gate"):
        r = CliRunner().invoke(cli.cli, [cmd, "--db", str(db)])
        assert r.exit_code == 2 and "REFUSED: " in r.output and "cannot be read" in r.output, r.output
        assert "Traceback" not in r.output and isinstance(r.exception, SystemExit)
    Path(reg.LEDGER).write_text(good)
    mp.freeze(db)

    def broken(*a, **k):
        raise OSError("No space left on device")
    monkeypatch.setattr(reg, "record_run", broken)
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-gate", "--db", str(db)])
    assert r.exit_code == 2 and isinstance(r.exception, SystemExit), r.output
    assert "VERDICT (computed; the architect rules): " in r.output                 # the console printed first
    assert "REFUSED: run computed and reserved but not recorded: OSError: No space left on device" in r.output
    assert "Traceback" not in r.output and os.path.exists(mp.reservation_path())
    assert reg.get(mp.EID, reg.LEDGER)["run"] is None


def test_freeze_refusals(gate, monkeypatch):
    db = gate["db"]
    cohort = Path(reg.IDS_DIR) / "mlb-pitchers-v1.cohort.txt"
    for bad, says in ((None, "--db PATH is required"), (gate["tmp"] / "absent.db", "never creates one"),
                      (ROOT / "data" / "sports.db", "law 5")):
        with pytest.raises(mp.GateRefused, match=says):
            mp.freeze(bad)
    assert not (gate["tmp"] / "absent.db").exists()
    monkeypatch.setattr(mp, "COHORT_N", 16)
    with pytest.raises(mp.GateRefused, match="gives 15 cohort games, not the declared 16"):
        mp.freeze(db)
    assert not cohort.exists() and reg.get(mp.EID, reg.LEDGER)["test_cohort"] is None
    monkeypatch.setattr(mp, "COHORT_N", 15)
    mp.freeze(db)
    with pytest.raises(mp.GateRefused, match="already frozen"):
        mp.freeze(db)
    _edit(reg.LEDGER, lambda e: {**e, "test_cohort": None})
    with pytest.raises(mp.GateRefused, match="already exists without a frozen test_cohort"):
        mp.freeze(db)
    cohort.unlink()
    Path(mp.reservation_path()).write_text('{"started_at": "2026-11-06T15:00:00Z"}\n')
    with pytest.raises(mp.GateRefused, match="a run was started"):
        mp.freeze(db)
    os.unlink(mp.reservation_path())
    for state in ({"status": "run", "run": {"run_at": "x"}}, {"status": "closed"}):
        _edit(reg.LEDGER, lambda e, st=state: {**e, **st})
        with pytest.raises(mp.GateRefused, match="must be declared and unrun"):
            mp.freeze(db)
    _edit(reg.LEDGER, lambda e: None)
    with pytest.raises(mp.GateRefused, match="status absent"):
        mp.freeze(db)


def test_a_db_under_data_or_the_apps_own_database_is_refused_never_read(gate, monkeypatch):
    data = gate["tmp"] / "data"
    data.mkdir()
    under = data / "copy.db"
    under.write_bytes(Path(gate["db"]).read_bytes())
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    link = gate["tmp"] / "link.db"
    link.symlink_to(under)
    for p in (under, link, data):
        with pytest.raises(mp.GateRefused, match="law 5"):
            mp.check_db(p)
    from config import settings
    with pytest.raises(mp.GateRefused, match="the app's configured database"):
        mp.check_db(settings.database_url.replace("sqlite:///", ""))
    assert mp.check_db(gate["db"]) == Path(gate["db"]).resolve()


def test_run_refusals_before_any_read(gate, monkeypatch):
    import cli
    db = gate["db"]
    walked = []
    monkeypatch.setattr(bt, "run_backtest", lambda **kw: walked.append(kw))
    with pytest.raises(mp.GateRefused, match="no frozen test_cohort"):
        mp.run(db)
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-freeze"])
    assert r.exit_code == 2 and "REFUSED: --db PATH is required" in r.output and "Traceback" not in r.output
    mp.freeze(db)
    cohort = Path(reg.IDS_DIR) / "mlb-pitchers-v1.cohort.txt"
    good = cohort.read_text()
    # a tampered file (sha mismatch)
    ids = list(gate["ids"])
    cohort.write_text("\n".join(str(i) for i in ids[:-1] + [ids[-1] + 1000]) + "\n")
    with pytest.raises(mp.GateRefused, match="does not match its sha256/count"):
        mp.run(db)
    cohort.write_text(good)
    # a changed set, consistent file and sha: the copy's re-classification is not it
    other = ids[1:] + [ids[0] - 1]
    _edit(reg.LEDGER, lambda e: {**e, "test_cohort": {**e["test_cohort"], "ids_sha256": reg._ids_sha(other)}})
    cohort.write_text("\n".join(str(i) for i in sorted(other)) + "\n")
    with pytest.raises(mp.GateRefused, match="is not the frozen cohort: 1 frozen id"):
        mp.run(db)
    _edit(reg.LEDGER, lambda e: {**e, "test_cohort": {**e["test_cohort"], "ids_sha256": reg._ids_sha(ids)}})
    cohort.write_text(good)
    # the copy moved: one cohort game's starters no longer listed -> 14
    moved = gate["tmp"] / "moved.db"
    moved.write_bytes(Path(db).read_bytes())
    con = sqlite3.connect(moved)
    con.execute("DELETE FROM match_participants WHERE match_id = ?", (ids[3],))
    con.commit()
    con.close()
    with pytest.raises(mp.GateRefused, match="gives 14 cohort games, not 15"):
        mp.run(moved)
    # no production config on the copy
    noprod = _gate_copy(gate["tmp"] / "noprod.db", production=False)
    with pytest.raises(mp.GateRefused, match="no production MLB model"):
        mp.run(noprod)
    # Codex on #748 (P1): a newer production MLB row of another family would be the walk's row: refused
    other = gate["tmp"] / "otherfam.db"
    other.write_bytes(Path(db).read_bytes())
    con = sqlite3.connect(other)
    cols = [r[1] for r in con.execute("PRAGMA table_info(model_versions)")]
    row = dict(zip(cols, con.execute("SELECT * FROM model_versions WHERE status='production'").fetchone()))
    row.update(id=row["id"] + 100, model_family="mlb_other_family", version="x1",
               parameters=json.dumps({"baseball_config": {"run_shrink_enabled": False}}))
    con.execute(f"INSERT INTO model_versions ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    con.commit()
    con.close()
    with pytest.raises(mp.GateRefused, match="is not the live family's"):
        mp.run(other)
    # missing / under data
    for bad, says in ((None, "required"), (gate["tmp"] / "absent.db", "never creates one"),
                      (ROOT / "data" / "sports.db", "law 5")):
        with pytest.raises(mp.GateRefused, match=says):
            mp.run(bad)
    assert not walked and not os.path.exists(mp.reservation_path())                 # nothing reserved, nothing read
    # an existing reservation refuses
    Path(mp.reservation_path()).write_text('{"started_at": "2026-11-06T15:00:00Z"}\n')
    with pytest.raises(mp.GateRefused, match="a run was started at 2026-11-06T15:00:00Z"):
        mp.run(db)
    os.unlink(mp.reservation_path())
    # the CLI: REFUSED, exit 2, never a traceback
    for args in ([], ["--db", str(gate["tmp"] / "absent.db")]):
        r = CliRunner().invoke(cli.cli, ["mlb-pitchers-gate", *args])
        assert r.exit_code == 2 and "REFUSED: " in r.output and "Traceback" not in r.output
    _edit(reg.LEDGER, lambda e: {**e, "status": "closed"})
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-gate", "--db", str(db)])
    assert r.exit_code == 2 and "must be declared and unrun" in r.output
    assert not walked


def test_an_unpriceable_cohort_game_makes_the_run_invalid_printed_and_recorded(ledger, tmp_path, monkeypatch):
    import cli
    db = _gate_copy(tmp_path / "early.db", first_listed=0)           # every game listed: the warm-up is in the cohort
    ids = _cohort_of(db)
    monkeypatch.setattr(mp, "COHORT_N", len(ids))
    mp.freeze(db)
    r = CliRunner().invoke(cli.cli, ["mlb-pitchers-gate", "--db", str(db)])
    assert r.exit_code == 0, r.output
    assert "INVALID: " in r.output and "no figure of either arm is printed" in r.output and "log-loss" not in r.output
    e = reg.get(mp.EID, reg.LEDGER)
    res = e["run"]["result"]
    assert res["verdict"] == "INVALID" and res["unpriced_n"] >= 40 and "ll_off" not in res
    assert res["unpriced_ids"] == sorted(res["unpriced_ids"]) and set(res["unpriced_ids"]) <= set(ids)
    assert e["run"]["n_scored"] == len(ids)


def test_the_verdict_arithmetic_reads_the_bar_literally():
    assert mp.BAR == 0.0050
    assert mp.verdict(0.0050, 0.0) == "PASS"                                       # exactly at the bar
    assert mp.verdict(math.nextafter(0.0050, 0.0), 0.0) == "REJECT"                # just under
    assert mp.verdict(0.69, 0.69) == "REJECT"                                      # a tie of the arms
    assert mp.verdict(0.70, 0.69) == "PASS" and mp.verdict(0.69, 0.70) == "REJECT"
    rows = [(1, datetime(2026, 6, 1), True, 0.5, 0.6), (2, datetime(2026, 6, 2), False, 0.5, 0.45),
            (3, datetime(2026, 7, 1), True, 0.5, 1.0), (4, datetime(2026, 7, 2), False, 0.5, 1.0)]
    r = mp.score(rows, [1, 2, 3, 4])
    lls_on = [-math.log(0.6), -math.log(0.55), -math.log(1.0), -math.log(1e-12)]
    assert r["ll_off"] == pytest.approx(math.log(2)) and r["ll_on"] == pytest.approx(sum(lls_on) / 4)
    assert r["brier_on"] == pytest.approx((0.16 + 0.2025 + 0.0 + 1.0) / 4) and r["brier_off"] == pytest.approx(0.25)
    assert list(r["by_month"]) == ["2026-06", "2026-07"] and r["by_month"]["2026-06"]["n"] == 2
    assert r["verdict"] == "REJECT"                                                # a floored miss outweighs it
    r = mp.score(rows[:2], [1, 2])
    assert r["verdict"] == "PASS" and r["delta"] == r["ll_off"] - r["ll_on"]
    assert mp.score([(1, datetime(2026, 6, 1), True, 0.5, 0.5)], [1])["verdict"] == "REJECT"     # tie
    inv = mp.score(rows[:2], [1, 2, 9])
    assert inv["verdict"] == "INVALID" and inv["unpriced_ids"] == [9] and "ll_off" not in inv


@pytest.mark.parametrize("p_on,verdict", [(0.6, "PASS"), (0.4, "REJECT"), (0.5, "REJECT")])
def test_pass_reject_and_a_tie_end_to_end_on_constructed_rows(gate, monkeypatch, p_on, verdict):
    mp.freeze(gate["db"])
    monkeypatch.setattr(bt, "run_backtest", lambda **kw: [(i, datetime(2026, 6, 1), True, 0.5, p_on)
                                                          for i in kw["pitcher_inputs"]])
    r = mp.run(gate["db"])
    assert r["verdict"] == verdict and r["ll_off"] == pytest.approx(math.log(2))
    lines = mp.run_lines(r)
    assert any(line.startswith(f"  log-loss OFF {r['ll_off']!r}") for line in lines)        # unrounded, repr
    assert lines[-1].endswith(verdict)
    mp.record(r)
    assert reg.get(mp.EID, reg.LEDGER)["run"]["result"]["verdict"] == verdict


# ===================================================================================================== the entry --

# 190 item 3, verbatim, as declared (2026-10-31T15:45:00Z): the gate text never changes
DECLARED_GATE_SHA256 = "3d633bb4408d4f26eb7e5eca110bb39906cf0cac43deb975bcd1360502ec1030"


COHORT_SHA256 = "5d2cc5d913fa7411b1345350d5957149ef13a99b4a52fd8db40be67557e82233"     # the #507 console's
FINGERPRINT_SHA256 = "696182d5817f0bae3630dec8d2ed42a1ce85be2c6394e07756877b13b116ded5"


def test_the_entry_holds_its_frozen_cohort_its_one_run_and_the_reject_with_the_verbatim_plan():
    e = reg.get(mp.EID)
    assert e is not None, "mlb-pitchers-v1 must be declared in docs/registry/experiments.json"
    # ARCHITECT 2026-11-06 09:25 ET, addendum 266: the freeze and the one run as the laptop wrote them (87abf190) and
    # the verdict REJECT (registry.record_verdict: status closed); the declaration below is unchanged
    assert (e["status"], e["verdict"]["verdict"], e["verdict"]["at"]) == ("closed", "REJECT", "2026-11-06T14:25:00Z")
    assert e["verdict"]["ruling"].startswith("ARCHITECT 2026-11-06 09:25 ET, addendum 266, verbatim")
    for said in ("log-loss OFF 0.690177 · ON 0.688769 · OFF − ON = 0.001409 against the bar 0.0050 → REJECT",
                 "Nothing promotes; the pitcher layer stays OFF in production; no constant moves.",
                 # item 2 whole: its first sentence is the reading itself, the finding item 3 carries to #97
                 'Item 2: "2. THE READING, for the record: the as-of pitcher layer is a small, real improvement that '
                 "grows as the season's appearance history accrues (negative in May on 122 games with thin as-of sums, "
                 "flat in June, positive from July)",
                 "1,553 games is the test, 0.0014 is the answer. The MLB `improve` bar of 0.0050 (63 item 4) stands.",
                 "the lane closes as RUN AND REJECTED with the finding of item 2 carried to #97's design brief",
                 "LIFTS with the recorded verdict — the layer may be read for receipts again, and never for a price "
                 "without a declaration."):
        assert said in e["verdict"]["ruling"], said
    run = e["run"]
    assert (run["run_at"], run["n_scored"], run["ids_sha256"], run["prior_read_count"]) == (
        "2026-11-06T14:12:32Z", 1553, COHORT_SHA256, 0)
    r = run["result"]
    assert (r["verdict"], r["n"], r["bar"], r["production_version"]) == ("REJECT", 1553, 0.005, "v2")
    assert (round(r["ll_off"], 6), round(r["ll_on"], 6), round(r["delta"], 6)) == (0.690177, 0.688769, 0.001409)
    assert r["delta"] == r["ll_off"] - r["ll_on"] and mp.verdict(r["ll_off"], r["ll_on"]) == "REJECT"
    assert (round(r["brier_off"], 5), round(r["brier_on"], 5), round(r["home_win_rate"], 4)) == (0.24852, 0.24783,
                                                                                                0.5261)
    assert {m: v["n"] for m, v in r["by_month"].items()} == {"2026-05": 122, "2026-06": 369, "2026-07": 358,
                                                             "2026-08": 409, "2026-09": 295}
    assert (r["cohort_sha256"], r["fingerprint_sha256"]) == (COHORT_SHA256, FINGERPRINT_SHA256)
    tc = e["test_cohort"]
    assert (tc["n"], tc["ids_sha256"], tc["ids_file"]) == (1553, COHORT_SHA256,
                                                            "docs/registry/ids/mlb-pitchers-v1.cohort.txt")
    assert tc["fingerprint"]["sha256"] == FINGERPRINT_SHA256
    assert tc["basis"]["games_by_sides_on_a_path"] == {"both": 1553, "one": 67, "neither": 809}
    # the frozen cohort and the scored ids: one content, the sha registry._ids_sha writes; the reservation kept as the
    # record that the one run was spent; a second run is refused on the real entry
    cohort = (ROOT / tc["ids_file"]).read_text()
    assert (ROOT / run["ids_file"]).read_text() == cohort
    ids = [int(x) for x in cohort.split()]
    assert len(ids) == len(set(ids)) == 1553 and reg._ids_sha(ids) == COHORT_SHA256
    started = json.loads((ROOT / "docs" / "registry" / f"{mp.EID}.started.json").read_text())
    assert (started["id"], started["cohort_n"], started["cohort_sha256"]) == (mp.EID, 1553, COHORT_SHA256)
    with pytest.raises(mp.GateRefused, match="must be declared and unrun"):
        mp.declared_unrun()
    assert e["declared_at"] == "2026-10-31T15:45:00Z" and e["sport"] == "mlb"
    assert all(e.get(k) for k in reg.DECLARE_FIELDS)
    assert e["declaration"] == "docs/specs/mlb-pitchers-v1.md" and (ROOT / e["declaration"]).is_file()
    assert hashlib.sha256(e["gate"].encode()).hexdigest() == DECLARED_GATE_SHA256
    assert e["gate"].startswith("THE METRIC AND THE BAR: mean log-loss of the home-win probability over the 1553")
    assert mp.FENCE_TEXT in e["gate"]
    assert e["confirmation_plan"] is None and "confirmation_cohort" not in e
    assert e["cohort"] == {"n_declared": 1553, "rule": e["cohort"]["rule"], "counted_on": "the 10-31 console"}
    assert set(e["arms"]) == {"on", "off"} and e["arms"]["off"].endswith("(as src/walters/backtest.py runs today)")
    assert e["live_needs"].startswith("WHAT THE VERDICT DOES (live_needs): PASS")
    assert "#746" in e["snapshot_note"] and "no third arm is run" in e["snapshot_note"]
    assert e["ratified"].startswith("ARCHITECT 2026-10-31 11:45 ET, addendum 190 (pre-run, frozen")
    assert reg._retired_refusal(e["test_set"], e["id"]) is None and reg.prior_reads(e["test_set"], None, mp.EID) == []
    assert mp.COHORT_N == 1553 and mp.BAR == 0.0050 and mp.EID == e["id"]
    # the ledger stays registry.save's format (indent 2, a trailing newline)
    raw = (ROOT / "docs" / "registry" / "experiments.json").read_text()
    assert raw == json.dumps(json.loads(raw), indent=2) + "\n"
    # appended, never inserted: every entry after it was declared after it (pl-availability-v1, addendum 198)
    ids = [x["id"] for x in reg.load()]
    assert all(x["declared_at"] > e["declared_at"] for x in reg.load()[ids.index(mp.EID) + 1:])


def test_the_2026_fence_is_lifted_on_the_real_registry_by_the_recorded_run_and_verdict():
    """ARCHITECT 2026-11-06 09:25 ET, addendum 266 item 3: "the MLB backtest's pitcher-layer fence on 2026 (190's
    precedent) LIFTS with the recorded verdict — the layer may be read for receipts again, and never for a price
    without a declaration." The fence keys on the recorded run (fence_walk, no code change); the run and the verdict
    reach main in one merge. The gate itself stays refused (a second run of the entry never happens)."""
    e = reg.get(mp.EID)
    assert e["run"] and e["verdict"]["verdict"] == "REJECT" and mp.run_recorded()
    for season in ("2026", None, " 2026 "):
        assert mp.fence_walk("MLB", season) is None and mp.sealed_refusal("MLB", season) is None
    bt.run_backtest(season="2026", competition_code="MLB", pitcher_layer=True, pitcher_inputs={})   # receipts again
    with pytest.raises(mp.GateRefused, match="must be declared and unrun"):
        mp.declared_unrun()


def test_the_roadmap_lane_mlb_pitchers_closes_run_and_rejected():
    """ARCHITECT 2026-11-06 09:25 ET, addendum 266 item 4: "the roadmap lane mlb-pitchers: the 11-06 step done with
    the console as its receipt, the lane's state the vocabulary's word for run-and-rejected, no date moves (none
    existed)"; item 3: "the lane closes as RUN AND REJECTED"."""
    from src import roadmap as rm
    doc = json.loads((ROOT / "docs" / "roadmap.json").read_text())
    assert rm.validate(doc) == []
    (ln,) = [x for x in doc["lanes"] if x["lane"] == "mlb-pitchers"]
    assert (ln["issue"], ln["registry_id"], ln["competitions"], ln["state"], ln["earliest_live"]) == (
        507, mp.EID, ["MLB"], "closed", None)
    assert [(s["owner"], s["due"]) for s in ln["steps"]] == [
        ("code", "2026-10-28"), ("architect", "2026-10-31"), ("code", "2026-11-05"), ("architect", "2026-11-06")]
    assert [s["done"]["date"] for s in ln["steps"]] == ["2026-10-28", "2026-10-31", "2026-11-01", "2026-11-06"]
    last = ln["steps"][3]
    assert last["what"].startswith("the one run on the laptop and the verdict (190 item 7")
    assert last["done"]["receipt"].startswith("the console on #507 (issuecomment-6686854988: the laptop, "
                                              "2026-11-06T14:12Z, main 0ad8b82a")
    assert last["done"]["receipt"].endswith("the verdict REJECT, ARCHITECT 2026-11-06 09:25 ET, addendum 266")
    assert rm.next_step(ln) is None
    # no date moved: the one moved line is 190 item 6's scope line of 10-31, unchanged
    assert [(m["moved_on"], m["was"], m["now"]) for m in ln["moved"]] == [("2026-10-31", "2026-10-31", "2026-10-31")]
    assert ln["live_needs"].startswith("RUN AND REJECTED 2026-11-06 (ARCHITECT 2026-11-06 09:25 ET, addendum 266)")
    assert ("the lane closes as RUN AND REJECTED with the finding of item 2 carried to #97's design brief"
            in ln["live_needs"])
    assert ln["live_needs"].endswith("As declared: MLB is live. The lane's exit is a measured contribution of the "
                                     "pitcher layer, on or off, before the 2027 season; a layer that does not clear "
                                     "the margin is retired from the live model by a ruling. A PASS also requires the "
                                     "live path to read the as-of sums and never the snapshot before opening day "
                                     "(addendum 190 items 4–5; #746).")


def test_the_spec_holds_addendum_190_verbatim_and_the_readings():
    spec = (ROOT / "docs" / "specs" / "mlb-pitchers-v1.md").read_text()
    e = reg.get(mp.EID)
    assert e["gate"] in spec and e["live_needs"] in spec and e["arms"]["on"] in spec
    for r in ("(a)", "(b)", "(c)", "(d)", "(e)", "(f)", "(g)", "(h)"):
        assert f"**{r}" in spec


def test_no_confirmation_freeze_can_overwrite_the_test_cohort_file(gate):
    """Code's reading (a): the test cohort's file has the confirmation cohort's name; the registry's own
    freeze_confirmation_cohort refuses this entry (not confirming; after a PASS, no confirmation_plan)."""
    mp.freeze(gate["db"])
    f = Path(reg.IDS_DIR) / "mlb-pitchers-v1.cohort.txt"
    frozen = f.read_text()
    with pytest.raises(reg.RegistryError, match="not in a confirmation window"):
        reg.freeze_confirmation_cohort(mp.EID, [1], {}, reg.LEDGER, reg.IDS_DIR)
    reg.record_run(mp.EID, gate["ids"], {"verdict": "PASS"}, reg.LEDGER, reg.IDS_DIR)
    reg.record_verdict(mp.EID, "PASS", "test", reg.LEDGER)
    with pytest.raises(reg.RegistryError, match="no executable confirmation_plan"):
        reg.freeze_confirmation_cohort(mp.EID, [1], {}, reg.LEDGER, reg.IDS_DIR)
    assert f.read_text() == frozen and reg.frozen_cohort(reg.get(mp.EID, reg.LEDGER)) is None


# ============================================================================================ Codex on #748, round 1 --

def test_a_ledger_save_failure_removes_the_cohort_file_and_freezes_nothing(gate, monkeypatch):
    """Codex on #748 (P2): a freeze whose ledger save fails leaves no cohort file behind (a later freeze would refuse
    on it) and test_cohort null; the CLI reads REFUSED, exit 2."""
    def boom(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(reg, "save", boom)
    with pytest.raises(mp.GateRefused) as ex:
        mp.freeze(gate["db"], no_fetch=True)
    assert "could not be completed" in str(ex.value) and "nothing frozen" in str(ex.value)
    assert not os.path.exists(os.path.join(reg.IDS_DIR, mp.COHORT_FILE))
    assert mp._entry()[mp.COHORT_KEY] is None


def test_the_cross_ref_guard_holds_a_test_cohort_as_the_cohort_kind():
    """Codex on #748 (P2): the #329 guard's cohort kind reads test_cohort as well as confirmation_cohort, so a ref whose
    ledger froze mlb-pitchers-v1's test cohort without its file still holds a cohort (the guard refuses on it)."""
    tc = {"n": 3, "ids_sha256": "x", "ids_file": "docs/registry/ids/mlb-pitchers-v1.cohort.txt"}
    led = json.dumps([{"id": mp.EID, "test_cohort": tc, "run": None}]).encode()
    st = reg._guard_state(mp.EID, lambda rel: led if rel.endswith("experiments.json") else None)
    assert st["cohort"] is not None and st["run record"] is None and st["reservation"] is None
    bare = json.dumps([{"id": mp.EID, "test_cohort": None, "run": None}]).encode()
    assert reg._guard_state(mp.EID, lambda rel: bare if rel.endswith("experiments.json") else None)["cohort"] is None
    conf = json.dumps([{"id": "x", "confirmation_cohort": tc}]).encode()               # the confirmation kind as before
    assert reg._guard_state("x", lambda rel: conf if rel.endswith("experiments.json") else None)["cohort"] is not None


# ================================================================================ the fingerprint (addendum 193) --

def _swapped(gate, name, sql, *args):
    """A copy of the frozen copy with one row changed (the cohort ids unchanged)."""
    p = gate["tmp"] / name
    p.write_bytes(Path(gate["db"]).read_bytes())
    con = sqlite3.connect(p)
    con.execute(sql, args)
    con.commit()
    con.close()
    assert _cohort_of(p) == gate["ids"]                                             # the same 1553 (here 15) ids
    return p


def test_a_swapped_copy_with_the_same_ids_refuses_and_the_frozen_copy_passes(gate, monkeypatch):
    """Addendum 193 item 1 (and item 4's tests): the freeze records the copy's fingerprint; a copy with the same cohort
    ids and one changed score, one changed earned run or another production config is refused before the
    reservation, as a finding (never a re-freeze, never a run on the other copy); the frozen copy runs."""
    mp.freeze(gate["db"], no_fetch=True)
    frozen = mp._entry()[mp.COHORT_KEY]["fingerprint"]
    walked = []
    monkeypatch.setattr(bt, "run_backtest", lambda **kw: walked.append(kw) or [])
    cid = gate["ids"][4]
    score = _swapped(gate, "score.db", "UPDATE matches SET home_score = home_score + 1 WHERE id = ?", cid)
    er = _swapped(gate, "er.db", "UPDATE pitcher_appearances SET earned_runs = earned_runs + 1 WHERE id = "
                                 "(SELECT MIN(id) FROM pitcher_appearances WHERE match_id = ?)", cid)
    conf = _swapped(gate, "conf.db", "UPDATE model_versions SET parameters = ? WHERE status = 'production'",
                    json.dumps({"baseball_config": {"run_shrink_enabled": False}}))
    for p, part in ((score, "games"), (er, "appearances"), (conf, "config")):
        with pytest.raises(mp.GateRefused) as ex:
            mp.run(p, no_fetch=True)
        msg = str(ex.value)
        assert "the copy is not the frozen one" in msg and f"{part} (n " in msg and "#507" in msg
        assert "never a re-freeze" in msg and "nothing reserved" in msg
        assert mp.fingerprint_mismatch(frozen, mp.fingerprint(p, *_prod(p)))
    assert not walked and not os.path.exists(mp.reservation_path())                 # nothing reserved, nothing read
    assert mp.fingerprint_mismatch(frozen, mp.fingerprint(gate["db"], *_prod(gate["db"]))) is None
    r = mp.run(gate["db"], no_fetch=True)                                           # the frozen copy runs
    assert walked and os.path.exists(mp.reservation_path()) and r["fingerprint_sha256"] == frozen["sha256"]


def test_a_frozen_cohort_without_a_fingerprint_refuses_the_run(gate):
    mp.freeze(gate["db"], no_fetch=True)
    _edit(reg.LEDGER, lambda e: {**e, "test_cohort": {k: v for k, v in e["test_cohort"].items() if k != "fingerprint"}})
    with pytest.raises(mp.GateRefused, match="carries no fingerprint"):
        mp.run(gate["db"], no_fetch=True)
    assert not os.path.exists(mp.reservation_path())


def test_the_fingerprint_is_the_rows_not_their_order_or_the_file(gate, tmp_path):
    """The same rows in another file (a VACUUM INTO copy) give the same fingerprint; the read writes nothing."""
    before = _sha(gate["db"])
    a = mp.fingerprint(gate["db"], *_prod(gate["db"]))
    other = tmp_path / "vacuumed.db"
    con = sqlite3.connect(gate["db"])
    con.execute("VACUUM INTO ?", (str(other),))
    con.close()
    assert mp.fingerprint(other, *_prod(other)) == a and _sha(gate["db"]) == before


def _prod(p):
    with mp.readonly_session(Path(p)) as s:
        return mp.production_config(s)


# ============================================================================ #749 (addendum 194 item 2), items 1-3 --

def test_749_1_a_failed_reservation_write_removes_the_file_and_spends_nothing(gate, monkeypatch):
    """A write that fails after the exclusive create (a full disk) leaves no reservation: the one run is not spent,
    the refusal names it, and the next reservation goes through."""
    real = mp.json.dump

    def half(obj, f, *a, **k):
        f.write('{"id": "mlb-pi')
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(mp.json, "dump", half)
    with pytest.raises(mp.GateRefused) as ex:
        mp.reserve({"db": "x"}, no_fetch=True)
    assert "could not be written" in str(ex.value) and "not spent" in str(ex.value)
    assert not os.path.exists(mp.reservation_path())
    monkeypatch.setattr(mp.json, "dump", real)
    assert mp.reserve({"db": "x"}, no_fetch=True) == mp.reservation_path()
    assert json.loads(Path(mp.reservation_path()).read_text())["id"] == mp.EID


def test_749_2_a_non_numeric_cohort_token_refuses_naming_the_file(gate):
    mp.freeze(gate["db"], no_fetch=True)
    f = Path(reg.IDS_DIR) / mp.COHORT_FILE
    f.write_text(f.read_text() + "<<<<<<< HEAD\n")
    with pytest.raises(mp.GateRefused) as ex:
        mp.run(gate["db"], no_fetch=True)
    assert "docs/registry/ids/mlb-pitchers-v1.cohort.txt" in str(ex.value) and "not an id" in str(ex.value)
    assert not os.path.exists(mp.reservation_path())


@pytest.mark.parametrize("where", ["reload", "save-truncated"])
def test_749_3_any_failure_in_the_freeze_sequence_leaves_nothing(gate, monkeypatch, where):
    """One rollback around the whole sequence: a failure in the ledger's reload after the cohort file is written, or a
    save that truncates the ledger and then fails, removes the cohort file and puts the ledger's bytes back; the next
    freeze goes through."""
    before = Path(reg.LEDGER).read_bytes()
    cohort = Path(reg.IDS_DIR) / mp.COHORT_FILE
    if where == "reload":
        real = reg.load

        def flaky(*a, **k):                         # fails only inside the sequence, once the file is written
            if cohort.exists():
                raise OSError(5, "Input/output error")
            return real(*a, **k)
        monkeypatch.setattr(reg, "load", flaky)
        restore = ("load", real)
    else:
        real = reg.save

        def boom(entries, path=reg.LEDGER):
            with open(path, "w") as fh:
                fh.write('[{"id": "trunc')
            raise OSError(28, "No space left on device")
        monkeypatch.setattr(reg, "save", boom)
        restore = ("save", real)
    with pytest.raises(mp.GateRefused) as ex:
        mp.freeze(gate["db"], no_fetch=True)
    msg = str(ex.value)
    assert "could not be completed" in msg and "the cohort file is removed" in msg
    assert ("the ledger was not written" if where == "reload" else "the ledger is as it was") in msg
    assert not cohort.exists() and Path(reg.LEDGER).read_bytes() == before
    monkeypatch.setattr(reg, *restore)
    mp.freeze(gate["db"], no_fetch=True)                                            # the next freeze goes through
    assert cohort.exists() and mp._entry()[mp.COHORT_KEY]["n"] == len(gate["ids"])


def test_751_a_failure_before_the_save_never_overwrites_another_commands_ledger_update(gate, monkeypatch):
    """Codex on #751: the ledger changed by someone else after the snapshot, then this freeze fails before its own
    save: the rollback leaves that update in place (only this call's save is ever undone)."""
    cohort = Path(reg.IDS_DIR) / mp.COHORT_FILE
    real = reg.load

    def flaky(*a, **k):
        if cohort.exists():                         # another command's update lands, then the reload fails
            Path(reg.LEDGER).write_text(Path(reg.LEDGER).read_text().replace('"status": "declared"',
                                                                             '"status": "declared" ', 1))
            raise OSError(5, "Input/output error")
        return real(*a, **k)
    monkeypatch.setattr(reg, "load", flaky)
    with pytest.raises(mp.GateRefused, match="the ledger was not written"):
        mp.freeze(gate["db"], no_fetch=True)
    assert '"status": "declared" ' in Path(reg.LEDGER).read_text() and not cohort.exists()


def test_751_a_reservation_that_cannot_be_removed_says_so(gate, monkeypatch):
    """Codex on #751: when the cleanup of a half-written reservation fails too, the refusal says the file remains and
    must be removed by hand, never that the run is not spent."""
    def half(obj, f, *a, **k):
        f.write("{")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(mp.json, "dump", half)

    def no_rm(p):
        raise OSError(30, "Read-only file system")
    monkeypatch.setattr(mp.os, "remove", no_rm)
    with pytest.raises(mp.GateRefused) as ex:
        mp.reserve({"db": "x"}, no_fetch=True)
    assert "could NOT be removed" in str(ex.value) and "by hand" in str(ex.value)
    assert "not spent" not in str(ex.value)


def test_941_a_hard_link_to_a_file_in_a_subfolder_of_data_is_refused(gate, tmp_path, monkeypatch):
    """#941 (ARCHITECT 2026-11-11 19:50 ET, addendum 347 item 3, verbatim in part): "the fence walking data/ recursively
    by device and inode, a test with a link under data/backups/". The identity pass read only data/'s direct children,
    so a hard link outside data/ to data/backups/<file> passed the fence every --db has used since 11-01. data/ here is
    a scratch DATA_DIR, never the repo's (law 5)."""
    data = tmp_path / "scratch-data"
    (data / "backups" / "deeper").mkdir(parents=True)
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    monkeypatch.setattr(mp, "_main_checkout_data", lambda: None)
    for i, where in enumerate((data / "backups", data / "backups" / "deeper", data)):
        f = where / f"sports_2026-11-11_{i}.db"
        f.write_bytes(Path(gate["db"]).read_bytes())
        link = tmp_path / f"outside_{i}.db"
        os.link(f, link)
        with pytest.raises(mp.GateRefused, match="hard link into the repo's data/") as e:
            mp.check_db(link)
        assert str(f) in str(e.value)                                     # names the file it is the same as
    copy = tmp_path / "a_real_copy.db"
    copy.write_bytes(Path(gate["db"]).read_bytes())                      # same bytes, another inode: passes
    assert mp.check_db(copy) == copy.resolve()
    loop = data / "backups" / "loop"
    loop.symlink_to(data, target_is_directory=True)                       # a link loop cannot hold the walk
    assert mp.check_db(copy) == copy.resolve()


def test_941_a_folder_data_links_to_is_data_for_the_fence(gate, tmp_path, monkeypatch):
    """Code's pre-push review of #941: with data/backups a symlink to a folder outside data/, the literal
    data/backups/<f>, the real file it names and a hard link to it all passed (os.walk without following links, and
    the resolved path lands outside data/). Folders are followed now, each visited once, and a path under a folder
    data/ links to is refused as under data/."""
    data = tmp_path / "scratch-data"
    data.mkdir()
    elsewhere = tmp_path / "elsewhere" / "backups"
    elsewhere.mkdir(parents=True)
    (data / "backups").symlink_to(elsewhere, target_is_directory=True)
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    monkeypatch.setattr(mp, "_main_checkout_data", lambda: None)
    real = elsewhere / "sports_2026-11-11.db"
    real.write_bytes(Path(gate["db"]).read_bytes())
    hard = tmp_path / "outside_hard.db"
    os.link(real, hard)
    for p in (data / "backups" / real.name, real):
        with pytest.raises(mp.GateRefused, match="a folder the repo's data/"):
            mp.check_db(p)
    with pytest.raises(mp.GateRefused, match="hard link into the repo's data/"):
        mp.check_db(hard)
    (elsewhere / "back").symlink_to(data, target_is_directory=True)      # a loop through the link: walked once
    copy = tmp_path / "a_real_copy.db"
    copy.write_bytes(Path(gate["db"]).read_bytes())
    assert mp.check_db(copy) == copy.resolve()


def test_941_what_the_walk_cannot_read_refuses_and_a_missing_data_or_a_dangling_link_does_not(gate, tmp_path,
                                                                                                monkeypatch):
    """Law 4 (conservative unknowns): a folder under data/ that cannot be listed REFUSES, never a silent pass; so does a
    tree too deep to walk. A data/ that does not exist holds nothing, and a dangling symlink names no file."""
    data = tmp_path / "scratch-data"
    (data / "locked").mkdir(parents=True)
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    monkeypatch.setattr(mp, "_main_checkout_data", lambda: None)
    copy = tmp_path / "a_real_copy.db"
    copy.write_bytes(Path(gate["db"]).read_bytes())
    (data / "gone.db").symlink_to(tmp_path / "never-there.db")           # dangling: nothing to compare
    assert mp.check_db(copy) == copy.resolve()
    scandir0 = os.scandir

    def locked(path="."):
        if Path(path) == data / "locked":
            raise PermissionError(13, "Permission denied", str(path))
        return scandir0(path)
    monkeypatch.setattr(os, "scandir", locked)
    with pytest.raises(mp.GateRefused, match="cannot read .*locked.* under data/"):
        mp.check_db(copy)
    monkeypatch.setattr(os, "scandir", scandir0)

    walk0 = os.walk

    def too_deep(*a, **k):
        raise RecursionError("maximum recursion depth exceeded")
    monkeypatch.setattr(os, "walk", too_deep)
    with pytest.raises(mp.GateRefused, match="too deep to walk"):
        mp.check_db(copy)
    monkeypatch.setattr(os, "walk", walk0)
    monkeypatch.setattr(mp, "DATA_DIR", str(tmp_path / "no-data-here"))       # a data/ that does not exist
    assert mp.check_db(copy) == copy.resolve()


def test_942_an_entry_that_vanishes_or_a_folder_listed_as_a_file_refuses(gate, tmp_path, monkeypatch):
    """Codex P2s on #942 (law 4): an entry os.walk listed that is gone before its stat (a transient sidecar) REFUSES,
    never a FileNotFoundError traceback; a folder os.walk listed among the files (its DirEntry.is_dir() raised, so
    os.walk put it in names and did not descend) REFUSES, never a subtree left out of the identity check."""
    data = tmp_path / "scratch-data"
    (data / "sub").mkdir(parents=True)
    (data / "x.db-wal").write_bytes(b"")
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    monkeypatch.setattr(mp, "_main_checkout_data", lambda: None)
    copy = tmp_path / "a_real_copy.db"
    copy.write_bytes(Path(gate["db"]).read_bytes())
    stat0 = os.stat

    def vanished(path, *a, **k):
        if Path(path) == data / "x.db-wal":
            raise FileNotFoundError(2, "No such file or directory", str(path))
        return stat0(path, *a, **k)
    monkeypatch.setattr(os, "stat", vanished)
    with pytest.raises(mp.GateRefused, match="cannot read .*x.db-wal.* under data/"):
        mp.check_db(copy)
    monkeypatch.setattr(os, "stat", stat0)
    walk0 = os.walk

    def misfiled(top, *a, **k):
        for root, dirs, names in walk0(top, *a, **k):
            if Path(root) == data:
                names = [*names, *dirs]                                  # "sub" listed as a file, not walked
                dirs[:] = []
            yield root, dirs, names
    monkeypatch.setattr(os, "walk", misfiled)
    with pytest.raises(mp.GateRefused, match="listed as a file but it is a folder"):
        mp.check_db(copy)
    monkeypatch.setattr(os, "walk", walk0)
    assert mp.check_db(copy) == copy.resolve()


def test_942_a_folder_link_that_cannot_be_resolved_refuses(gate, tmp_path, monkeypatch):
    """Codex P2 on #942 (round 2): a folder link re-pointed into a loop, or whose readlink fails, between os.walk's
    listing and its resolve() made Path.resolve() raise (RuntimeError before Python 3.13, OSError from 3.13) as a
    traceback. It REFUSES now (law 4), never a traceback and never a pass."""
    data = tmp_path / "scratch-data"
    data.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (data / "backups").symlink_to(elsewhere, target_is_directory=True)
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    monkeypatch.setattr(mp, "_main_checkout_data", lambda: None)
    copy = tmp_path / "a_real_copy.db"
    copy.write_bytes(Path(gate["db"]).read_bytes())
    resolve0 = Path.resolve
    for exc in (RuntimeError("Symlink loop from 'backups'"), OSError(40, "Too many levels of symbolic links")):
        def raising(self, *a, exc=exc, **k):
            if self == data / "backups":
                raise exc
            return resolve0(self, *a, **k)
        monkeypatch.setattr(Path, "resolve", raising)
        with pytest.raises(mp.GateRefused, match="cannot resolve .*backups.* under data/"):
            mp.check_db(copy)
    monkeypatch.setattr(Path, "resolve", resolve0)
    assert mp.check_db(copy) == copy.resolve()


def test_947_an_unreadable_data_root_or_db_stat_refuses_and_only_absence_reads_as_absent(gate, tmp_path, monkeypatch):
    """#947 (Codex round 3 on #942, two P2s, law 4): `os.path.lexists(data)` swallowed every OSError, so a data/ (or a
    parent) that could not be read read as absent and the identity pass never ran; and `os.stat(--db)` mapped every
    OSError to "no file", so a transient failure skipped the identity comparison. Now only FileNotFoundError and
    NotADirectoryError read as absent; any other OSError refuses, naming what could not be read."""
    data = tmp_path / "scratch-data"
    data.mkdir()
    monkeypatch.setattr(mp, "DATA_DIR", str(data))
    monkeypatch.setattr(mp, "_main_checkout_data", lambda: None)
    copy = tmp_path / "a_real_copy.db"
    copy.write_bytes(Path(gate["db"]).read_bytes())
    lstat0, stat0 = os.lstat, os.stat
    data_s, copy_s = str(data), str(copy.resolve())     # resolved before the patch: resolve() itself stats on 3.12

    def root_denied(p, *a, **k):
        if os.fspath(p) == data_s:
            raise PermissionError(13, "Permission denied", str(p))
        return lstat0(p, *a, **k)
    monkeypatch.setattr(os, "lstat", root_denied)
    with pytest.raises(mp.GateRefused, match="cannot read .*scratch-data.* under data/"):
        mp.check_db(copy)
    monkeypatch.setattr(os, "lstat", lstat0)

    def db_denied(p, *a, **k):
        if os.fspath(p) == copy_s:
            raise PermissionError(13, "Permission denied", str(p))
        return stat0(p, *a, **k)
    monkeypatch.setattr(os, "stat", db_denied)
    with pytest.raises(mp.GateRefused, match="cannot stat --db"):
        mp.check_db(copy)
    monkeypatch.setattr(os, "stat", stat0)

    assert mp.check_db(copy) == copy.resolve()                                # readable: passes, as before
    monkeypatch.setattr(mp, "DATA_DIR", str(tmp_path / "no-data-here"))       # a data/ that does not exist: absent
    assert mp.check_db(copy) == copy.resolve()
    monkeypatch.setattr(mp, "DATA_DIR", str(copy / "data"))                   # a parent that is a file: absent
    assert mp.check_db(copy) == copy.resolve()
    with pytest.raises(mp.GateRefused, match="no file at"):                   # a missing --db: still "no file at"
        mp.check_db(tmp_path / "missing.db")
