"""THE ASSESSMENT's 14 SYNTHETIC CASES (ARCHITECT 2026-12-20, addendum 736 item 6), plus 6(o).

Each case pins TODAY's behaviour (main 1322ea9d): the value is computed here from the code and
compared with the addendum's figure, to the precision the addendum states it. Every input is
synthetic (dataclasses and plain namespaces); nothing here opens a session or reads a database.

A FLAGGED case pins a behaviour that item 5 records as a finding or a limitation. Its docstring
names that Issue; a change to its pinned value is deliberate, made by the PR that resolves the
Issue, never by a refactor that happens to move it.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from types import SimpleNamespace as NS

from src.models import nhl_xg
from src.models.baseball import (BaseballConfig, TeamRunProfile, _negbin_vector,
                                 _recalibrate_favorite_prob, predict_game)
from src.models.poisson import CompetitionScoringContext, PoissonConfig, TeamStrength, predict_match
from src.walters.close import THREE_WAY, close_1x2, priced
from src.walters.evaluation import score_over_under
from src.walters.nfl_backtest import NFLEloConfig, _expected_home, _State, _update
from src.walters.venue import kalshi_home_prob

KO = datetime(2039, 3, 1, 15, 0)   # a synthetic kickoff; no stored game


# ---------------------------------------------------------------------------
# MLB (src/models/baseball.py)
# ---------------------------------------------------------------------------

def _mlb_even_call():
    """6(a)/(b)'s call: profiles (4.5, 4.5) both sides, home_run_boost 0, recalibration off, line 8.0."""
    cfg = BaseballConfig(home_run_boost=0.0, recal_enabled=False)
    return predict_game(TeamRunProfile(4.5, 4.5), TeamRunProfile(4.5, 4.5),
                        config=cfg, market_total_line=8.0)


def test_736_a_mlb_tie_split_leans_home():
    """6(a). FLAGGED, 5(e), Issue #1314 (limitation, MLB v2, frozen: the tie split leans to the home
    side; the away share is taken after the home figure has been raised in predict_game). A change
    to these pinned values is deliberate."""
    p = _mlb_even_call()
    assert round(p.p_home, 11) == 0.50138233671
    assert round(p.p_away, 11) == 0.49861766329


def test_736_b_mlb_even_call_sums_to_one():
    """6(b). The same call: home plus away is 1."""
    p = _mlb_even_call()
    assert math.isclose(p.p_home + p.p_away, 1.0, rel_tol=0.0, abs_tol=1e-15)


def test_736_c_mlb_recalibration_map_edges():
    """6(c). FLAGGED, 5(d), Issue #1313 (limitation, MLB v2, frozen: the recalibration map is neither
    continuous nor monotone). The default config. A change to these pinned values is deliberate."""
    cfg = BaseballConfig()
    assert cfg.recal_enabled is True                      # the default config carries the map
    got = {x: round(_recalibrate_favorite_prob(x, cfg), 6) for x in (0.5999, 0.6000, 0.6999, 0.7000)}
    assert got == {0.5999: 0.5999, 0.6000: 0.5550, 0.6999: 0.599955, 0.7000: 0.7000}


def test_736_d_whole_number_line_graded_under():
    """6(d). FLAGGED, 5(g), Issue #1316 (limitation: a whole-number totals line; score_over_under
    grades a total equal to the line as Under). A change to this pinned grading is deliberate."""
    correct, notes = score_over_under(0.4, 0.6, 8, 8.0)
    assert correct is True
    assert "under" in notes and "over" not in notes


def _grid_mass_outside(mean: float) -> float:
    """1 minus the sum of _negbin_vector(mean, dispersion_k, max_runs) squared, in percent."""
    cfg = BaseballConfig()
    v = _negbin_vector(mean, cfg.dispersion_k, cfg.max_runs)
    return 100.0 * (1.0 - float(v.sum()) ** 2)


def test_736_e_mlb_grid_cap_at_4_5():
    """6(e). FLAGGED, 5(f), Issue #1315 (limitation, MLB v2, frozen: the score grid's cap of 20 runs).
    A change to this pinned value is deliberate."""
    cfg = BaseballConfig()
    assert (cfg.dispersion_k, cfg.max_runs) == (4.0, 20)
    assert round(_grid_mass_outside(4.5), 6) == 0.078091


def test_736_f_mlb_grid_cap_at_7():
    """6(f). FLAGGED, 5(f), Issue #1315 (the score grid's cap of 20 runs), at 7.0 runs. A change to
    this pinned value is deliberate."""
    assert round(_grid_mass_outside(7.0), 6) == 1.868128


# ---------------------------------------------------------------------------
# Football (src/models/poisson.py)
# ---------------------------------------------------------------------------

def _football_over(home_attack: float, away_attack: float) -> float:
    """predict_match at ratings 1500 and 1500, context (1.0, 1.0), rho 0, line 2.5: Over in percent."""
    p = predict_match(1500.0, 1500.0, TeamStrength(attack=home_attack), TeamStrength(attack=away_attack),
                      CompetitionScoringContext(avg_goals_per_team_per_match=1.0, home_field_goal_boost=1.0),
                      PoissonConfig(dixon_coles_rho=0.0, default_total_line=2.5))
    assert (p.home_xg, p.away_xg) == (home_attack, away_attack)   # the rates are the attacks
    return 100.0 * p.p_over


def _exact_over_2_5(lam_home: float, lam_away: float) -> float:
    """The exact Poisson P(total >= 3), in percent, computed two independent ways that must agree:
    the closed form of the summed Poisson, and a direct double sum on a 150-goal grid."""
    lam = lam_home + lam_away
    closed = 1.0 - math.exp(-lam) * (1.0 + lam + lam * lam / 2.0)

    def pmf(m: float, k: int) -> float:
        return math.exp(-m + k * math.log(m) - math.lgamma(k + 1))

    under = sum(pmf(lam_home, i) * pmf(lam_away, j) for i in range(3) for j in range(3) if i + j <= 2)
    total = sum(pmf(lam_home, i) for i in range(151)) * sum(pmf(lam_away, j) for j in range(151))
    direct = total - under
    assert math.isclose(closed, direct, rel_tol=0.0, abs_tol=1e-13)
    return 100.0 * closed


def test_736_g_football_over_at_1_5_a_side():
    """6(g). Attacks 1.5 and 1.5: Over 57.680882%, the exact Poisson figure 57.680992%."""
    assert round(_football_over(1.5, 1.5), 6) == 57.680882
    assert round(_exact_over_2_5(1.5, 1.5), 6) == 57.680992


def test_736_h_football_grid_cap_at_5_and_1():
    """6(h). FLAGGED, 5(h), Issue #1317 (limitation: the football grid's cap of 10 goals a side).
    Attacks 5.0 and 1.0: 92.433592% for the exact 93.803120%. A change to the pinned model value is
    deliberate."""
    assert round(_football_over(5.0, 1.0), 6) == 92.433592
    assert round(_exact_over_2_5(5.0, 1.0), 6) == 93.803120


def test_736_i_football_grid_cap_at_7_and_1():
    """6(i). FLAGGED, 5(h), Issue #1317 (the football grid's cap of 10 goals a side). Attacks 7.0 and
    1.0: 88.772523% for the exact 98.624603%. A change to the pinned model value is deliberate."""
    assert round(_football_over(7.0, 1.0), 6) == 88.772523
    assert round(_exact_over_2_5(7.0, 1.0), 6) == 98.624603


# ---------------------------------------------------------------------------
# The close (src/walters/close.py) and the venue (src/walters/venue.py)
# ---------------------------------------------------------------------------

def _odds(sel: str, price: float, minutes_before: int, book: str = "bk1"):
    return NS(bookmaker=book, selection=sel, price_decimal=price, market="1X2", line=None,
              captured_at=KO - timedelta(minutes=minutes_before))


def test_736_j_close_one_incomplete_capture_is_unpriced():
    """6(j). close_1x2, three-way: one book's home 1.5 and away 5.0 one minute before the start and
    nothing else is not priced."""
    rows = [_odds("HOME", 1.5, 1), _odds("AWAY", 5.0, 1)]
    cl = close_1x2(rows, KO, THREE_WAY)
    assert cl is not None and not priced(cl)
    assert cl["fair"] is None and cl["books"] == 0 and cl["books_quoted"] == 1
    assert cl["missing"] == {"bk1": ["DRAW"]}


def test_736_k_close_joins_two_responses_in_one_session():
    """6(k). FLAGGED, 5(k), Issue #1320 (limitation: the close's ten-minute session (#207) joins two
    responses of one book that fall inside it, an older complete one and a newer incomplete one; no
    change is ordered, item 8(a)). 6(j)'s rows plus that book's 2.0, 3.0 and 4.0 nine minutes before
    the start: priced, fair 0.555556, 0.277778 and 0.166667. A change to these pinned values is
    deliberate."""
    rows = [_odds("HOME", 1.5, 1), _odds("AWAY", 5.0, 1),
            _odds("HOME", 2.0, 9), _odds("DRAW", 3.0, 9), _odds("AWAY", 4.0, 9)]
    cl = close_1x2(rows, KO, THREE_WAY)
    assert priced(cl) and cl["books"] == 1
    assert {k: round(v, 6) for k, v in cl["fair"].items()} == {"HOME": 0.555556, "DRAW": 0.277778,
                                                               "AWAY": 0.166667}


def _kalshi(sel: str, prob: float, minutes_before: int):
    return NS(source="kalshi", selection=sel, devig_prob=prob,
              captured_at=KO - timedelta(minutes=minutes_before))


def test_736_l_venue_price_read_across_captures():
    """6(l). FLAGGED, 5(c), Issue #1312 (finding: the venue's price read across captures); item 4(e)3:
    this case turns from its pinned value to no price in whichever of item 4's PR and item 6's merges
    second. kalshi_home_prob, three-way: legs 0.42, 0.29 and 0.29 at 120 minutes before the start and
    home 0.48 and away 0.26 at 60 gave home 0.466019, each leg read from its newest row across the two
    captures. Item 4's PR (#1328, venue.ONE_CAPTURE_RULE on), the second of the two to merge, reads the
    board's capture alone, the one at 60, which lacks the draw: no price. The change is deliberate (item
    4(e)3); the rule's off arm, 0.466019, stays pinned in tests/test_736_one_capture.py."""
    snaps = [_kalshi("HOME", 0.42, 120), _kalshi("DRAW", 0.29, 120), _kalshi("AWAY", 0.29, 120),
             _kalshi("HOME", 0.48, 60), _kalshi("AWAY", 0.26, 60)]
    out = kalshi_home_prob(snaps, KO, three_way=True)
    assert out is None


# ---------------------------------------------------------------------------
# NHL shot model (src/models/nhl_xg.py)
# ---------------------------------------------------------------------------

def _shot(x: float) -> nhl_xg.Shot:
    """A home shot at an attended net, home defending left (so it attacks x = +89), at y 3.0."""
    return nhl_xg.Shot(nhl_game_id=1, match_id=None, game_start=KO, game_type=2, event_type="shot-on-goal",
                       period=1, period_type="REG", side="home", owner_side="home", x=x, y=3.0,
                       shot_type="wrist", situation_code="1551", home_defending_side="left")


def test_736_m_nhl_shot_behind_the_net_reads_as_in_front():
    """6(m). FLAGGED, 5(i), Issue #1318 (limitation, the NHL shot model: distance is the absolute gap
    to the goal line, so a shot from behind the net at x = 94 reads as one in front at x = 84). A
    change to these pinned values is deliberate."""
    front, behind = nhl_xg.prepare(_shot(84.0)), nhl_xg.prepare(_shot(94.0))
    for p in (front, behind):
        assert p.excluded is None
        assert round(p.distance, 6) == 5.830952
        assert round(p.angle, 6) == 30.963757


# ---------------------------------------------------------------------------
# NFL v1 Elo (src/walters/nfl_backtest.py)
# ---------------------------------------------------------------------------

def test_736_n_nfl_regression_applied_after_pricing_and_tie_update():
    """6(n). FLAGGED, 5(j), Issue #1319 (limitation, NFL v1, frozen conventions: a team's season
    regression is applied in the update of its first game of a season, after that game is priced;
    a tie is a half in the rating update). Ratings 1600 and 1400 last seen in season 2029:
    _expected_home is 0.806528; after _update of a 7-7 game of season 2030 it is 0.757639. A change
    to these pinned values is deliberate."""
    cfg = NFLEloConfig()
    st = _State(ratings={1: 1600.0, 2: 1400.0}, last_season={1: "2029", 2: "2029"})
    assert round(_expected_home(cfg, st, 1, 2), 6) == 0.806528
    _update(cfg, st, 1, 2, "2030", 7, 7)
    assert round(_expected_home(cfg, st, 1, 2), 6) == 0.757639


# ---------------------------------------------------------------------------
# 6(o): the grid beside the map (5(f))
# ---------------------------------------------------------------------------

def _mlb_o(away_rs: float, recal: bool, max_runs: int) -> float:
    cfg = BaseballConfig(home_run_boost=0.0, run_shrink_enabled=False, league_runs_per_game=9.0,
                         dispersion_k=4.0, market_blend_enabled=False, recal_enabled=recal, max_runs=max_runs)
    return predict_game(TeamRunProfile(6.0, 4.5), TeamRunProfile(away_rs, 4.5), config=cfg).p_home


def test_736_o_mlb_grid_beside_the_map():
    """6(o), apart from the 14. The grid beside the map: 5(f), Issue #1315 (the score grid's cap of 20
    runs; beside 5(d)'s two edges a small raw shift becomes a large move). Home probability for
    profiles (6.0, 4.5) against (away, 4.5), in the order recalibration off at max_runs 20, off at
    100, on at 20, on at 100; and max_runs 150 equals 100 to twelve places in each. A change to these
    pinned values is deliberate."""
    expected = {
        3.74: (0.69925570, 0.70034981, 0.59966506, 0.70034981),
        4.80: (0.59962381, 0.60071944, 0.59962381, 0.55532375),
        4.00: (0.67399025, 0.67513622, 0.58829561, 0.58881130),
    }
    for away_rs, want in expected.items():
        got = tuple(round(_mlb_o(away_rs, recal, mr), 8)
                    for recal, mr in ((False, 20), (False, 100), (True, 20), (True, 100)))
        assert got == want, (away_rs, got)
        for recal in (False, True):
            assert round(_mlb_o(away_rs, recal, 150), 12) == round(_mlb_o(away_rs, recal, 100), 12)
