"""The second wave makes no venue call (ARCHITECT 2026-12-18, addendum 731 item 4(a), #322).

Q2, verbatim: "Q2: a new set, its own reason, no switch."
Q7, verbatim: "Q7: none, as CL has none; a prediction row on a wave league is a finding for me the same day, and the
map prints it."
ARCHITECT 2026-12-08, addendum 678 item 2, verbatim in part: "MARKET-ONLY CAPTURE AND NOTHING ELSE: the six leagues'
fixtures, their bookmaker prices and Kalshi's three-way prices; no model, no gate, no venue call, no Desk call (the
CL's template)."

The Desk's stop for the six (desk_policy.WAVE_VENUE_COMPS), in tests/test_cl_venue_stop.py's form, on each of the six:
it comes before the venue computation, so nothing is held; it does not lift with the quote-age hold, and it has no
switch of its own. Synthetic rows only: no DB, no network, never data/."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.adapters.kalshi import KalshiAdapter
from src.walters import desk_policy as dp
from src.walters import export, paper, venue

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))

import chains  # noqa: E402

WAVE = ("EL1", "SCO", "NED", "CZE", "AUT", "SUI")                   # addendum 678 item 1, in WAVE_CODES' order
NOW = datetime(2026, 12, 18, 16, 0, tzinfo=timezone.utc)
MS = NOW.timestamp() * 1000


def stop(code):
    """The plan's reason, word for word (#322, comment 7522047829, Q2's default; 731 item 4: "BUILD IT AS PLANNED").
    The same on each of the six: the code is not in it."""
    return "market-only wave league: no venue call (678 item 2)"


def card_row(comp, ko_h=3, ask=True):
    """A window-card row that, in a venue-eligible competition, the engine would measure: ten fresh books, a two-sided
    Kalshi block 7pp under the books on HOME, and an executable ask (test_cl_venue_stop.card_row's numbers)."""
    ko = (NOW + timedelta(hours=ko_h)).strftime("%Y-%m-%dT%H:%M:%S")
    row = {"engine": "market_only", "competition": comp, "utc_date": ko, "status": "scheduled",
           "home_team": "Home Side", "away_team": "Away Side",
           "market": {"bookmaker_count": 10, "fair_prob": {"HOME": 0.62, "AWAY": 0.16, "DRAW": 0.22},
                      "captured_at": (NOW - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%S")},
           "kalshi": {"status": "two_sided", "prob": {"HOME": 0.55, "AWAY": 0.20, "DRAW": 0.25}}}
    if ask:
        ev = f"{KalshiAdapter.SOCCER_GAME_SERIES.get(comp, 'KXEPLGAME')}-26DEC18HOMAWA"
        row["kalshi_legs"] = {"HOME": {"ticker": f"{ev}-HOM", "bid": 0.54, "ask": 0.55},
                              "AWAY": {"ticker": f"{ev}-AWA", "bid": 0.19, "ask": 0.20},
                              "DRAW": {"ticker": f"{ev}-TIE", "bid": 0.24, "ask": 0.25}}
    return row


@pytest.mark.parametrize("code", WAVE)
def test_the_window_card_wave_row_stops_with_its_own_reason(code):
    v = dp.window_venue(card_row(code), MS)
    assert (v["eligible"], v["reason"], v["side"]) == (False, stop(code), None), v
    assert "quote_age_hold" not in v                       # the stop comes before the computation: nothing is held


@pytest.mark.parametrize("code", WAVE)
def test_the_stop_does_not_lift_with_the_quote_age_hold(code):
    with dp.quote_age_rule_off():
        v = dp.window_venue(card_row(code), MS)
    assert (v["eligible"], v["reason"], v["side"]) == (False, stop(code), None)


@pytest.mark.parametrize("code", WAVE)
def test_the_stop_comes_before_in_play_as_the_cl_stop_does(code):
    assert dp.window_venue(card_row(code, ko_h=-1), MS)["reason"] == stop(code)


@pytest.mark.parametrize("code", WAVE)
def test_a_wave_fixtures_file_row_passes_with_no_order(code):
    doc = {"competition_code": code, "fixtures": [card_row(code)]}
    dp.annotate(doc, now=NOW)
    d = doc["fixtures"][0]["desk"]
    assert d["call"] == "PASS" and d["order"] is None and d["reason"] == stop(code), d


@pytest.mark.parametrize("code", WAVE)
def test_no_switch_the_stop_holds_in_the_frozen_battery_and_the_rescore(code):
    """'no switch': base_v11() (the frozen golden's policy, every later rule's switch off) and addendum_off()
    (desk-rescore's "before" side) both keep the stop; CL's stop, which has its own switch, lifts in base_v11()."""
    with dp.base_v11():
        assert dp.window_venue(card_row(code), MS)["reason"] == stop(code)
        assert dp.window_venue(card_row("CL"), MS)["reason"] != dp.SKEW_TEST_VENUE_REASON.format("CL")
    with dp.addendum_off():
        assert dp.window_venue(card_row(code), MS)["reason"] == stop(code)


def test_a_live_league_and_the_neighbours_with_the_same_numbers_are_unchanged():
    pl = dp.window_venue(card_row("PL"), MS)
    assert pl["side"] == "HOME" and "wave" not in pl["reason"]   # measured (and held by the quote-age rule today)
    assert dp.window_venue(card_row("CL"), MS)["reason"] == dp.SKEW_TEST_VENUE_REASON.format("CL")
    assert dp.window_venue(card_row("UNL"), MS)["reason"] == "single venue — no pair (UNL)"
    assert dp.window_venue(card_row("ELC"), MS)["reason"].startswith("shadow league (ELC, soccer-expansion-v1)")
    for held_out in ("POR", "TUR", "GRE", "EL2", "BEL"):          # 678 item 1(a)-(b): not in the wave, no stop of it
        assert "wave" not in dp.window_venue(card_row(held_out), MS)["reason"], held_out


def test_the_stop_is_the_venue_engines_alone_the_model_path_is_unchanged():
    """Q7: no refusal on the model path. A model row of a wave league keeps the venue charter's own reason (the stop
    reads market-only rows only) and is never the shadow league's PASS (SHADOW_VENUE_COMPS keys the model path)."""
    for code in WAVE:
        v = dp.venue_edge({"marketOnly": False, "sport": "SOCCER", "comp": code, "utc": "", "fairAll": {},
                           "books": 0, "booksAt": None, "kalProb": None, "src": {}, "threeWay": True,
                           "kExec": None}, MS)
        assert v["reason"] == "model sport — model_edge only (venue charter: market-only family)", code
        assert code not in dp.SHADOW_VENUE_COMPS


def test_the_stop_is_keyed_on_the_ruled_set_pinned_to_the_chains_tuple():
    """The Desk cannot import deploy/ (its module imports are stdlib only), so its literal is pinned here to
    deploy/hosting/chains.py WAVE_CODES, order included."""
    assert dp.WAVE_VENUE_COMPS == chains.WAVE_CODES == WAVE
    for code in WAVE:
        assert dp.WAVE_VENUE_REASON == stop(code)


def test_the_six_are_market_only_in_the_export_and_join_the_three_way_close():
    """731 item 4(b): "With the export's entry the six read MARKET-ONLY." A soccer code there joins
    paper.three_way_comps (the close record's three-way list)."""
    assert set(WAVE) <= set(export._MARKET_ONLY_REASON)
    for code in WAVE:
        assert "market-only (addendum 678 item 2): no model declared, no call" in export._MARKET_ONLY_REASON[code]
    assert set(WAVE) <= set(paper.three_way_comps())


def test_the_set_is_its_own_and_the_six_are_in_neither_venue_map():
    """Q2's "a new set": never the five's (SHADOW_VENUE_COMPS, which keys the model path's PASS and the predict
    refusal) nor CL's (SKEW_TEST_VENUE_COMPS, which has a switch). No series of the six is costed or priced."""
    assert not set(WAVE) & set(dp.SHADOW_VENUE_COMPS)
    assert not set(WAVE) & set(dp.SKEW_TEST_VENUE_COMPS)
    assert not set(WAVE) & set(venue.KALSHI_SERIES_BY_COMPETITION)
    series = {KalshiAdapter.SOCCER_GAME_SERIES[c] for c in WAVE}
    assert len(series) == 6
    assert not series & set(venue.KALSHI_FEE_M)
    assert not series & set(venue.KALSHI_SERIES_BY_COMPETITION.values())
