"""MLB MARKET-ONLY (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 2, GATE-CLASS).

Item 2(a): "NO MLB ROW IS A DESK CALL: no model-edge call, no venue call, no Kalshi-only call, no units, no position."
Item 2(b): "THE FORM IS 214's, as #778 built it for the NFL. The chain runs for an MLB row as it does today; then the row
is turned PASS, units 0, pass kind market_only. The chain's own call, units, class, pass kind and reasons ride in
market_only_hold, for the record only. The value shadow and the exec block follow the chain's own kind. It is not
passAll. It is TYPED, as 483 item 5(c) ruled for the NFL's: the rule and its words change only with the ruling that
lifts them, never by a registry read." Item 2(d): "Tests pin: no engine can produce an MLB PLAY;
the frozen golden's MLB rows run with the rule off, as its NFL rows do, and are unchanged; no NFL or soccer row moves."
Item 2(e): "K1 AND K3 ARE NOT CHANGED HERE."

Pins: (1) the three ruled lines verbatim, the one pass kind, the policy version not bumped; (2) no engine can produce an
MLB PLAY: a battery of MLB rows that are calls, shadows and holds with the rule off (asserted, so the battery is live),
every one PASS 0 market_only with the rule on, through the model engine, the parlays, the venue engine (a fixtures file,
the export's own hook and a Next-24h card row); (3) the hold carries the chain's own call, the value shadow and the exec
block follow the chain's kind; (4) a Kalshi-only row keeps K1's kind in its hold; (5) the frozen golden runs with the
rule off and, with it on, only its MLB rows move; (6) no NFL or soccer row moves; (7) typed, never a registry read;
(8) desk_meta and the switch. The ruled lines are written out here, not imported, so the file fails on main.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

from src.walters import desk_policy as dp
from src.walters.venue import kalshi_exec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = datetime(2026, 12, 21, 17, 0, tzinfo=timezone.utc)
MS = float((NOW - datetime(1970, 1, 1, tzinfo=timezone.utc)) // timedelta(milliseconds=1))
REASON = "mlb v2 uncertified (addendum 744): market-only until a successor is certified and confirmed"   # 2(c)
TAG = "market-only: mlb v2 uncertified (addendum 744)"                                                   # 2(c)
VENUE_REASON = "MLB market-only (addendum 744): no units, no position — no venue call"                   # 2(c)
NFL_REASON = "nfl_elo_v1 uncertified (addendum 214): market-only until the confirmation read"
STAKED = ("PLAY", "LADDER", "VENUE")


def at(minutes):
    return (NOW + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S")


def pred(home, p_home, fair_h, comp="MLB", *, when=300, books=9, bid=0.54, ask=0.55, **kw):
    """A two-way predictions row with Kalshi legs (no clock in the ticker) and the K-track quotes (the NFL file's)."""
    s = {"NFL": "KXNFLGAME", "MLB": "KXMLBGAME", "NHL": "KXNHLGAME"}[comp]
    r = {"home_team": home, "away_team": f"{home} away", "utc_date": at(when), "competition": comp,
         "stage": "regular",
         "kalshi_legs": {"HOME": {"ticker": f"{s}-26DEC21{home.upper()}-H", "bid": bid, "ask": ask},
                         "AWAY": {"ticker": f"{s}-26DEC21{home.upper()}-A", "bid": round(1 - ask, 2),
                                  "ask": round(1 - bid, 2)}},
         "prediction": {"probabilities": {"home_win": p_home, "draw": None, "away_win": round(1 - p_home, 4)},
                        "tier": "lean"},
         "market": ({"bookmaker_count": books, "fair_prob": {"HOME": fair_h, "AWAY": round(1 - fair_h, 4)}}
                    if fair_h is not None else {"bookmaker_count": 0}),
         "input_quality": {"injuries": {"home": {"count": 2, "qb_listed": []}, "away": {"count": 3, "qb_listed": []}}}}
    r.update(kalshi_exec(bid, ask, comp, two_way=True))
    r.update(kw)
    return r


def soccer(home, probs, fair, **kw):
    r = {"home_team": home, "away_team": f"{home} away", "utc_date": at(300), "competition": "PL",
         "prediction": {"probabilities": dict(zip(("home_win", "draw", "away_win"), probs)), "tier": "lean"},
         "market": {"bookmaker_count": 8, "fair_prob": dict(zip(("HOME", "DRAW", "AWAY"), fair))}}
    r.update(kw)
    return r


def annotate(sport, rows, **kw):
    doc = {"sport": sport, "predictions": [json.loads(json.dumps(r)) for r in rows], **kw}
    dp.annotate(doc, now=NOW)
    return doc


def desk(sport, *rows, **kw):
    return {r["home_team"]: r["desk"] for r in annotate(sport, rows, **kw)["predictions"]}


# The MLB battery: one row per path the Desk's chain can take for an MLB row (POLICY["MLB"]: eLad INF, so no LADDER).
def mlb_rows():
    return [
        pred("Play", 0.62, 0.57),                                   # edge 5pp: a PLAY without the rule
        pred("Big", 0.67, 0.55),                                    # 12pp > 8pp: the MLB quarantine shadow
        pred("Value", 0.55, 0.60),                                  # the pick HOME -5pp; an AWAY +5pp value shadow
        pred("Floor", 0.56, 0.55),                                  # below the floor
        pred("NoRef", 0.62, None, when=600),                        # no book, before T-60
        pred("KalOnly", 0.64, None, when=30),                       # books absent at T-60: K1 suspends it
        pred("Started", 0.62, 0.57, when=-30),                      # started
        pred("Post", 0.62, 0.57, stage="postseason"),               # a postseason PLAY at half units
        pred("ExecHalf", 0.595, 0.55),                              # exec-halved PLAY
    ]


HOMES = [r["home_team"] for r in mlb_rows()]


@pytest.fixture
def both():
    """Per test (conftest's autouse pins are function-scoped)."""
    with dp.mlb_market_only_rule_off():
        off = desk("mlb", *mlb_rows())
    on = desk("mlb", *mlb_rows())
    return off, on


# --------------------------------------------------------------------------------------------------- (1) --

def test_the_three_ruled_lines_verbatim_the_one_kind_and_the_version():
    assert dp.MLB_MARKET_ONLY_REASON == REASON
    assert dp.MLB_MARKET_ONLY_TAG == TAG
    assert dp.MLB_MARKET_ONLY_VENUE_REASON == VENUE_REASON and "\u2014" in dp.MLB_MARKET_ONLY_VENUE_REASON
    assert dp.MLB_MARKET_ONLY_KIND == "market_only" == dp.NFL_MARKET_ONLY_KIND
    assert dp.MLB_MARKET_ONLY_SPORTS == ("MLB",) and dp.NFL_MARKET_ONLY_SPORTS == ("NFL",)     # two switches, not one
    assert dp.MLB_MARKET_ONLY_RULE == {"on": True}                                            # on from its merge
    assert dp.MLB_MARKET_ONLY_KIND not in dp.NO_CALL_KINDS                                    # chain_kind decides
    assert dp.POLICY_VERSION == "v1.2"                                                        # 217 item 1's precedent
    assert dp.POLICY["MLB"] == {"eMin": 4, "eLad": dp.INF, "eHair": 15, "pMin": 0, "qNever": False}   # the chain stays


# --------------------------------------------------------------------------------------------------- (2) --

def test_the_battery_is_live_with_the_rule_off(both):
    off, _ = both
    assert (off["Play"]["call"], off["Play"]["units"]) == ("PLAY", 1) and off["Play"]["order"] is not None
    assert (off["Big"]["call"], off["Big"]["shadow_units"]) == ("PASS", 1)
    assert any(t.startswith("quarantine") for t in off["Big"]["tags"])
    assert off["Value"]["value_shadow"] is not None and off["Value"]["value_shadow"]["side"] == "AWAY"
    assert off["Floor"]["pass_kind"] == "floor" and off["NoRef"]["pass_kind"] == "noref"
    assert off["KalOnly"]["pass_kind"] == "kalshi_only_suspended" and "kalshi_only_hold" in off["KalOnly"]
    assert off["Started"]["pass_kind"] == "started"
    assert (off["Post"]["call"], off["Post"]["units"]) == ("PLAY", 0.5)
    assert (off["ExecHalf"]["call"], off["ExecHalf"]["units"]) == ("PLAY", 0.5)
    assert not any("market_only_hold" in d for d in off.values())
    with dp.mlb_market_only_rule_off(), dp.kalshi_only_suspension_off():
        ko = desk("mlb", pred("KalOnly", 0.60, None, when=30))["KalOnly"]
    assert (ko["call"], ko["units"], ko["reference"]) == ("PLAY", 0.5, "kalshi_only")    # K1 off: a Kalshi-only PLAY


@pytest.mark.parametrize("home", HOMES)
def test_every_mlb_row_is_pass_units_0_market_only_with_the_ruled_reason(both, home):
    d = both[1][home]
    assert (d["engine"], d["call"], d["units"], d["cls"], d["pass_kind"]) == (
        "model_edge", "PASS", 0, "pass", "market_only")
    assert d["reasons"] == [REASON] and d["reason"] == REASON and d["order"] is None
    assert d["tags"][-1] == TAG and "ladder_exec" not in d
    assert d["venue"]["eligible"] is False


def test_no_mlb_play_with_k1_off_or_the_stale_rule_on(monkeypatch):
    with dp.kalshi_only_suspension_off():
        d = desk("mlb", pred("KalOnly", 0.60, None, when=30))["KalOnly"]
    assert (d["call"], d["units"], d["reference"]) == ("PASS", 0, "kalshi_only")
    assert d["market_only_hold"]["would_call"] == "PLAY"
    monkeypatch.setitem(dp.STALE_PRICE_RULE, "on", True)
    stale = pred("Stale", 0.62, 0.57)
    stale["market"]["books_captured_at"] = "2026-12-21T16:00:00Z"
    with dp.mlb_market_only_rule_off():
        off = desk("mlb", stale, run_started_at="2026-12-21T16:30:00Z")["Stale"]
    assert off["pass_kind"] == dp.STALE_PRICE_KIND                                    # the stale rule's PASS
    on = desk("mlb", stale, run_started_at="2026-12-21T16:30:00Z")["Stale"]
    assert (on["call"], on["units"], on["pass_kind"], on["reasons"]) == ("PASS", 0, "market_only", [REASON])


def test_no_engine_can_produce_an_mlb_play_through_any_switch_combination():
    """Every MLB battery row, under every on/off of the switches that can turn an MLB row (K1, the quarantine, the
    started, kickoff-clock, exec and stale rules): with the rule on, never a staked call or units."""
    switches = [dp.KALSHI_ONLY_MLB_SUSPENDED, dp.MLB_QUARANTINE, dp.STARTED_RULE, dp.KICKOFF_CLOCK_RULE,
                dp.EXEC_RULES, dp.EXEC_NON_POSITIVE, dp.STALE_PRICE_RULE]
    was = [s["on"] for s in switches]
    try:
        for mask in range(1 << len(switches)):
            for i, s in enumerate(switches):
                s["on"] = bool(mask >> i & 1)
            for home, d in desk("mlb", *mlb_rows()).items():
                assert d["call"] not in STAKED and d["units"] == 0 and d["order"] is None, (mask, home)
                assert d["pass_kind"] == "market_only" and d["venue"]["eligible"] is False, (mask, home)
    finally:
        for s, w in zip(switches, was):
            s["on"] = w


def test_no_mlb_parlay_leg_and_no_position():
    mlb = {"sport": "mlb", "predictions": [pred("M1", 0.62, 0.57), pred("M2", 0.63, 0.58), pred("M3", 0.62, 0.57)]}
    with dp.mlb_market_only_rule_off():
        before = dp.parlays_doc([("mlb.json", json.loads(json.dumps(mlb)))], now=NOW)
    assert before["live_legs"] == 3 and any(l["sport"] == "MLB" for t in before["tickets"] for l in t["legs"])
    doc = dp.parlays_doc([("mlb.json", mlb)], now=NOW)
    assert doc["live_legs"] == 0 and doc["tickets"] == []
    calls = dp.evaluate(mlb, MS)["calls"]
    assert calls and all(c["call"] == "PASS" and c["units"] == 0 for _, c in calls)
    assert dp.rank_parlays(calls) == [] and dp.qb_shared_risk(calls, []) == []


def fixture_row(home="New York Yankees", away="Boston Red Sox"):
    """A market-only MLB fixtures row the venue engine would call without its holds (books vs Kalshi 7.15pp)."""
    return {"home_team": home, "away_team": away, "status": "scheduled", "utc_date": at(240),
            "market": {"bookmaker_count": 5, "fair_prob": {"HOME": 0.4735, "AWAY": 0.5265},
                       "captured_at": (NOW - timedelta(minutes=30)).replace(tzinfo=None).isoformat()},
            "kalshi": {"status": "two_sided", "prob": {"HOME": 0.545, "AWAY": 0.455}},
            "kalshi_legs": {"HOME": {"ticker": "KXMLBGAME-26DEC21BOSNYY-NYY", "bid": 0.53, "ask": 0.55},
                            "AWAY": {"ticker": "KXMLBGAME-26DEC21BOSNYY-BOS", "bid": 0.44, "ask": 0.46}}}


def _fixtures(**kw):
    """export-fixtures --competition MLB --desk: the export's own hook (src/walters/export.py), on its payload's shape."""
    payload = {"competition_code": "MLB", "contains_predictions": False, "fixtures": [fixture_row()]}
    return dp.maybe_annotate(json.loads(json.dumps(payload)), True, now=NOW, **kw)["fixtures"][0]["desk"]


def test_no_mlb_venue_call_whatever_the_quote_age_hold_does(tmp_path):
    summary = str(tmp_path / "no_summary.json")
    with dp.quote_age_rule_off():
        with dp.mlb_market_only_rule_off():
            was = _fixtures(summary_path=summary)
            was_w = dp.window_venue({**fixture_row(), "competition": "MLB", "engine": "market_only"}, MS)
        assert (was["call"], was["units"]) == ("VENUE", 0.25) and was_w["eligible"] is True   # the battery is live
        d = _fixtures(summary_path=summary)
        w = dp.window_venue({**fixture_row(), "competition": "MLB", "engine": "market_only"}, MS)
        a = dp.annotate({"competition_code": "MLB", "fixtures": [fixture_row()]}, now=NOW)["fixtures"][0]["desk"]
    for x in (d, a):
        assert (x["engine"], x["call"], x["units"], x["order"], x["cls"]) == ("venue_edge", "PASS", 0, None, "pass")
        assert x["reason"] == VENUE_REASON
    assert w["eligible"] is False and w["reason"] == VENUE_REASON
    d = _fixtures(summary_path=summary)                                               # with every hold as it is
    assert (d["call"], d["units"], d["reason"]) == ("PASS", 0, VENUE_REASON)


# --------------------------------------------------------------------------------------------------- (3) --

SHADOW_FIELDS = ("edge_pp", "model_p", "market_ref", "reference", "tier", "pick", "shadow_units", "exec",
                 "value_shadow", "venue", "kalshi_only_hold")


@pytest.mark.parametrize("home", HOMES)
def test_the_hold_carries_the_chains_own_call_and_every_shadow_field_is_the_chains(both, home):
    off, on = both
    a, b = off[home], on[home]
    for k in SHADOW_FIELDS:
        assert b.get(k) == a.get(k), (home, k)
    assert b["tags"] == a["tags"] + [TAG]
    h = b["market_only_hold"]
    assert h == {"rule": "addendum 744 (MLB market-only)", "certification": "uncertified",
                 "would_call": a["call"], "would_units": a["units"], "would_cls": a["cls"],
                 "would_pass_kind": a["pass_kind"], "would_reasons": a["reasons"], "would_reason": a["reason"],
                 "staked": False}


def test_the_value_shadow_and_the_exec_block_follow_the_chains_own_kind(both):
    off, on = both
    v = on["Value"]["value_shadow"]
    assert v is not None and v == off["Value"]["value_shadow"] and v["staked"] is False
    assert on["Started"]["value_shadow"] is None and on["Started"]["exec"] is None            # started: no decision
    assert on["KalOnly"]["value_shadow"] is None and on["KalOnly"]["exec"] is None            # K1: a no-call kind
    assert on["Play"]["exec"] is not None and on["Play"]["exec"] == off["Play"]["exec"]       # priced as the chain sized
    assert on["ExecHalf"]["exec"] is not None and on["ExecHalf"]["exec"] == off["ExecHalf"]["exec"]
    assert dp.is_quarantine_shadow({"call": on["Big"]["call"], "shadowUnits": on["Big"]["shadow_units"],
                                    "tags": on["Big"]["tags"]})                               # the shadow goes on
    _, c = next((r, c) for r, c in dp.evaluate({"sport": "mlb", "predictions": [pred("Started", 0.62, 0.57, when=-30)]},
                                               MS)["calls"])
    assert c["passKind"] == "market_only" and dp.chain_kind(c) == "started"


def test_rescore_names_a_published_mlb_play_as_mlb_market_only():
    with dp.mlb_market_only_rule_off():
        doc = annotate("mlb", [pred("Play", 0.62, 0.57)])
    assert doc["predictions"][0]["desk"]["call"] == "PLAY"
    (x,) = dp.rescore(doc)
    assert (x["addendum_call"], x["addendum_units"], x["verdict"], x["pass_reason"], x["chain_pass_kind"]) == (
        "PASS", 0, "mlb market-only", REASON, None)
    with dp.nfl_market_only_rule_off():
        nfl = annotate("nfl", [pred("Play", 0.64, 0.55, "NFL")])
    (y,) = dp.rescore(nfl)
    assert (y["verdict"], y["pass_reason"]) == ("nfl market-only", NFL_REASON)                # NFL's, byte for byte


# --------------------------------------------------------------------------------------------------- (4) --

def test_a_kalshi_only_mlb_row_keeps_k1s_kind_in_its_hold(both):
    off, on = both
    d = on["KalOnly"]
    assert (d["call"], d["units"], d["pass_kind"], d["reasons"]) == ("PASS", 0, "market_only", [REASON])
    assert d["market_only_hold"]["would_pass_kind"] == "kalshi_only_suspended"
    assert d["market_only_hold"]["would_reasons"] == off["KalOnly"]["reasons"] == [dp.KALSHI_ONLY_SUSPENDED_REASON]
    assert d["kalshi_only_hold"] == off["KalOnly"]["kalshi_only_hold"]                       # K3's record, unchanged
    assert d["tags"] == ["kalshi-only suspended (MLB)", TAG] and d["market_ref"] is None


def test_desk_rescore_still_counts_a_kalshi_only_mlb_play_as_suspended(tmp_path):
    """cli.py desk-rescore: the published Kalshi-only PLAY (K1 off at publication) is suspended by K1 under the current
    Desk and then turned by 744; its verdict reads MLB MARKET-ONLY and it is counted, and not priced, as K1 made it."""
    from click.testing import CliRunner

    import cli
    with dp.mlb_market_only_rule_off(), dp.kalshi_only_suspension_off():
        doc = annotate("mlb", [pred("KalOnly", 0.60, None, when=30)])
    assert doc["predictions"][0]["desk"]["call"] == "PLAY"
    (x,) = dp.rescore(doc)
    assert (x["verdict"], x["chain_pass_kind"]) == ("mlb market-only", "kalshi_only_suspended")
    f = tmp_path / "mlb.json"
    f.write_text(json.dumps(doc))
    out = tmp_path / "receipt.md"
    res = CliRunner().invoke(cli.cli, ["desk-rescore", str(f), "--out", str(out)])
    assert res.exit_code == 0, res.output
    text = out.read_text()
    assert "not priced: no order under the suspension" in text and "MLB MARKET-ONLY" in text
    assert "1 MLB PLAY(s) now PASS under the kalshi-only suspension" in text


def test_desk_rescore_still_counts_an_mlb_play_the_quarantine_shadows_as_quarantined(tmp_path):
    """cli.py desk-rescore: a published MLB PLAY at 12pp (the big-edge quarantine off at publication) is a quarantine
    shadow under the current chain and then turned by 744; its verdict reads MLB MARKET-ONLY and it is counted
    quarantined, as the chain made it (spec item 6: K1, K3 and quarantine counts kept)."""
    from click.testing import CliRunner

    import cli
    was = dp.MLB_QUARANTINE["on"]
    dp.MLB_QUARANTINE["on"] = False
    try:
        with dp.mlb_market_only_rule_off():
            doc = annotate("mlb", [pred("Big", 0.67, 0.55)])
    finally:
        dp.MLB_QUARANTINE["on"] = was
    assert (doc["predictions"][0]["desk"]["call"], doc["predictions"][0]["desk"]["units"]) == ("PLAY", 1)
    (x,) = dp.rescore(doc)
    assert (x["verdict"], x["chain_pass_kind"], x["chain_quarantined"]) == ("mlb market-only", None, True)

    def receipt(name):
        f = tmp_path / f"{name}.json"
        f.write_text(json.dumps(doc))
        out = tmp_path / f"{name}.md"
        res = CliRunner().invoke(cli.cli, ["desk-rescore", str(f), "--out", str(out)])
        assert res.exit_code == 0, res.output
        return out.read_text()
    line = "1 PLAY(s) now QUARANTINED (PASS, quarantine shadow) under the current Desk"
    on = receipt("on")
    assert "MLB MARKET-ONLY" in on and line in on
    with dp.mlb_market_only_rule_off():
        off = receipt("off")
    assert "· QUARANTINED" in off and line in off                                  # the same count, rule off or on
    with dp.mlb_market_only_rule_off():
        (y,) = dp.rescore(doc)
    assert (y["verdict"], y["chain_quarantined"]) == ("quarantined", True)


def test_the_305_receipt_reads_no_mlb_market_only_row_as_an_nfl_would_be_play(tmp_path, capsys):
    """scripts/exec_non_positive_receipt.py: its would-be block is #446's, the NFL's (closing.WOULD_BE_FAMILIES); an MLB
    market-only row holding a PLAY carries the same pass kind and is not counted there (MLB's would-be lines are 744
    item 3(d)'s); the NFL's would-be row still is."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("exec_non_positive_receipt_744",
                                                  os.path.join(ROOT, "scripts", "exec_non_positive_receipt.py"))
    rcpt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rcpt)
    for sport, comp, p, fair, name in (("mlb", "MLB", 0.62, 0.57, "closing_MLB_2027-03-24T1700Z.json"),
                                       ("nfl", "NFL", 0.64, 0.55, "closing_NFL_2026-12-21T1800Z.json")):
        row = pred("Play", p, fair, comp)
        row["match_id"] = 101
        doc = annotate(sport, [row])
        assert doc["predictions"][0]["desk"]["market_only_hold"]["would_call"] == "PLAY"
        doc.update(closing={"match_ids": [101]}, exported_at="2026-12-21T16:00:00Z")
        (tmp_path / name).write_text(json.dumps(doc))
    assert rcpt.run(tmp_path, None, None) == 0
    out = capsys.readouterr().out
    would = out.split("WOULD-BE PLAYs (NFL market-only, #446: a record, uncertified, unstaked, never a call): ")[1]
    assert would.startswith("1 row(s)") and would.splitlines()[1] == "  by family: {'NFL': 1}"


# --------------------------------------------------------------------------------------------------- (5) --

def _battery():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import desk_battery as b
    return b


def test_base_v11_clears_the_rule_and_restores_it():
    """The frozen golden (tests/test_desk_golden.py, desk_battery.check_against_golden under base_v11) runs with the
    rule off, as its NFL rows run with 214 off; the switch comes back as it was."""
    assert dp.MLB_MARKET_ONLY_RULE["on"] is True
    with dp.base_v11():
        assert dp.MLB_MARKET_ONLY_RULE["on"] is False and dp.NFL_MARKET_ONLY_RULE["on"] is False
        d = desk("mlb", pred("Play", 0.62, 0.57))["Play"]
        assert d["call"] == "PLAY"
    assert dp.MLB_MARKET_ONLY_RULE["on"] is True
    with dp.mlb_market_only_rule_off():
        with dp.base_v11():
            pass
        assert dp.MLB_MARKET_ONLY_RULE["on"] is False                                     # restored as it was, off
    with dp.addendum_off():
        assert dp.MLB_MARKET_ONLY_RULE["on"] is True                                      # rescore's base arm: on


def test_the_frozen_golden_holds_with_the_rule_on_in_the_world():
    b = _battery()
    assert dp.MLB_MARKET_ONLY_RULE["on"] is True
    results = b.check_against_golden()
    assert results and all(n > 0 and not bad for _, n, bad in results)
    assert dp.MLB_MARKET_ONLY_RULE["on"] is True


def test_golden_battery_only_mlb_rows_change_with_the_rule_on():
    """With the rule forced ON inside base_v11 (as the NFL file does for 214): every non-MLB call, value and venue row is
    the frozen JS exactly; every MLB call is PASS 0 with the ruled reason, its shadow fields the frozen JS's; the MLB
    value rows unchanged; the MLB venue rows (model rows: 'model sport') unchanged."""
    b = _battery()
    g = b.load_golden()
    now_ms = b.now_ms(b.GOLDEN_NOW)
    turned = 0
    with dp.base_v11():
        dp.MLB_MARKET_ONLY_RULE["on"] = True
        try:
            for sc in g["scenarios"]:
                docs = list(b.scenario_docs(sc["seed"], b.GOLDEN_NOW, sc["reversed"]).values())
                sport = {f"{r['game']}|{r['utc']}": r["sport"] for d in docs
                         for part in ("calls", "venue") for r, _ in dp.evaluate(d, now_ms, sc["counts"])[part]}
                py = b.py_extract(docs, now_ms, sc["counts"])
                pairs = list(zip(sc["js"]["calls"], py["calls"]))
                assert len(sc["js"]["calls"]) == len(py["calls"]) and all(j["key"] == r["key"] for j, r in pairs)
                mlb = [(j, r) for j, r in pairs if sport[r["key"]] == "MLB"]
                assert mlb and len(mlb) < len(pairs)
                assert [r["key"] for j, r in pairs if sport[r["key"]] != "MLB" and not b.same(j, r)] == []
                for j, r in mlb:
                    turned += j["call"] != "PASS"
                    assert (r["call"], r["units"], r["cls"], r["reasons"], r["passKind"]) == (
                        "PASS", 0, "pass", [REASON], "market_only"), r["key"]
                    assert all(b.same(j[k], r[k]) for k in ("edge", "shadowUnits", "mktRef", "kalOnly", "exec")), r["key"]
                    assert r["tags"] == j["tags"] + [TAG], r["key"]
                for part in ("values", "venue"):
                    assert b.golden_diffs(sc["js"][part], py[part]) == [], part
        finally:
            dp.MLB_MARKET_ONLY_RULE["on"] = False
    assert dp.MLB_MARKET_ONLY_RULE["on"] is True                                          # base_v11 restored it
    assert turned > 0                                       # the battery holds MLB calls the rule turns PASS


# --------------------------------------------------------------------------------------------------- (6) --

def _mixed():
    nfl = [pred("NflPlay", 0.64, 0.55, "NFL"), pred("NflQuar", 0.75, 0.55, "NFL", market_divergence_pp=20.0,
                                                    quarantine=True), pred("NflKal", 0.64, None, "NFL", when=30)]
    socc = [soccer("SocPlay", (0.60, 0.22, 0.18), (0.52, 0.26, 0.22)),
            soccer("SocLadder", (0.17, 0.214, 0.616), (0.30, 0.252, 0.448)),
            soccer("SocFloor", (0.50, 0.26, 0.24), (0.49, 0.27, 0.24))]
    nhl = [pred("Bruins", 0.75, 0.55, "NHL")]
    return {"nfl": nfl, "soccer": socc, "nhl": nhl, "mlb": mlb_rows()}


def _run_all(nfl_on: bool):
    out = {}
    for sport, rows in _mixed().items():
        if nfl_on:
            doc = annotate(sport, rows)
        else:
            with dp.nfl_market_only_rule_off():
                doc = annotate(sport, rows)
        meta = dict(doc["desk_meta"])
        meta.pop("mlb_market_only_rule")
        out[sport] = ({r["home_team"]: r["desk"] for r in doc["predictions"]}, meta)
    return out


@pytest.mark.parametrize("nfl_on", [True, False])
def test_no_nfl_soccer_or_nhl_row_moves(nfl_on):
    with dp.mlb_market_only_rule_off():
        off = _run_all(nfl_on)
    on = _run_all(nfl_on)
    for sport in ("nfl", "soccer", "nhl"):
        assert on[sport] == off[sport], sport                                     # whole dict equality, every row
    assert on["mlb"][0] != off["mlb"][0] and on["mlb"][1] == off["mlb"][1]
    calls = {s: {h: d["call"] for h, d in on[s][0].items()} for s in ("nfl", "soccer")}
    assert calls["soccer"]["SocPlay"] == "PLAY"                                   # a soccer PLAY stays a PLAY
    assert (calls["soccer"]["SocLadder"], calls["soccer"]["SocFloor"]) == ("LADDER", "PASS")    # the battery is live
    assert set(calls["nfl"].values()) == ({"PASS"} if nfl_on else {"PLAY", "PASS"})
    nfl_holds = [d["market_only_hold"]["rule"] for d in on["nfl"][0].values() if "market_only_hold" in d]
    assert nfl_holds == (["addendum 214 (NFL market-only)"] * 3 if nfl_on else [])


# --------------------------------------------------------------------------------------------------- (7) --

def test_typed_never_a_registry_read(monkeypatch, both):
    from src.walters import registry

    def refused(*a, **k):
        raise AssertionError("the Desk's MLB rule read the registry (744 item 2(b): typed)")
    monkeypatch.setattr(registry, "certification_of", refused)
    on = desk("mlb", *mlb_rows())
    assert on == both[1]
    assert all(d["pass_kind"] == "market_only" and d["market_only_hold"]["certification"] == "uncertified"
               for d in on.values())
    import ast
    tree = ast.parse(open(dp.__file__, encoding="utf-8").read())
    imported = [(getattr(n, "module", None) or "", a.name) for n in ast.walk(tree)
                if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names]
    assert [m for m in imported if "registry" in m[0] or "registry" in m[1] or "certification_of" in m[1]] == []
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "certification_of"
             or isinstance(n, ast.Name) and n.id == "certification_of"]
    assert calls == []                                    # the module imports no registry and calls no certification_of


# --------------------------------------------------------------------------------------------------- (8) --

def test_desk_meta_says_the_rule_is_on_and_the_switch_turns_it_off_and_back():
    doc = annotate("mlb", [pred("Play", 0.62, 0.57)])
    assert doc["desk_meta"]["mlb_market_only_rule"] is True
    assert doc["desk_meta"]["nfl_market_only_rule"] is True and doc["desk_meta"]["policy_version"] == "v1.2"
    with dp.mlb_market_only_rule_off():
        assert dp.MLB_MARKET_ONLY_RULE["on"] is False
        off = annotate("mlb", [pred("Play", 0.62, 0.57)])
        assert off["desk_meta"]["mlb_market_only_rule"] is False
        assert off["predictions"][0]["desk"]["call"] == "PLAY"
    assert dp.MLB_MARKET_ONLY_RULE["on"] is True
    keys = list(doc["desk_meta"])
    assert keys.index("mlb_market_only_rule") == keys.index("nfl_market_only_rule") + 1     # beside the NFL's


def test_the_bulletin_lists_the_rule_beside_the_nfls():
    sys.path.insert(0, os.path.join(ROOT, "deploy", "hosting"))
    import bulletin as bl
    i = bl.META_RULES.index("nfl_market_only_rule")
    assert bl.META_RULES[i + 1] == "mlb_market_only_rule"


# ------------------------------------------------------------------------------------------- the Cockpit --

def _cockpit():
    return open(os.path.join(ROOT, "tools", "cockpit.html"), encoding="utf-8").read()


def test_the_cockpit_shows_mlb_as_it_shows_the_nfl():
    import re
    html = _cockpit()
    assert re.search(r"<b>MLB</b> — PASS all <span[^>]*>\(market-only, addendum 744 of 2026-12-21: mlb v2 uncertified "
                     r"until a successor is certified and confirmed; no venue call, no Kalshi-only call\)</span>", html)
    assert re.search(r"<b>NFL</b> — PASS all <span[^>]*>\(market-only since 2026-11-02, addendum 214: nfl_elo_v1 "
                     r"uncertified until the confirmation read\)</span>", html)                 # the NFL's, unchanged
    assert "mktOnlyBy[r.sport]=(mktOnlyBy[r.sport]||0)+1" in html
    assert "passSummary({passes,passNoRef,passFloor,passStarted,passShadow,passKoSusp,passMktOnly,passExecNonPos," \
           "passThinClose},mktOnlyBy)" in html     # addendum 650 item 1(f) (#1364): the thin close's own count too


@pytest.mark.skipif(__import__("shutil").which("node") is None, reason="node not installed")
def test_the_cockpit_summary_names_each_sports_market_only_count(tmp_path):
    import re
    import subprocess
    html = _cockpit()
    fn = re.search(r"^function passSummary\(.*?^\}", html, re.S | re.M).group(0)
    z = dict(passes=0, passNoRef=0, passFloor=0, passStarted=0, passShadow=0, passKoSusp=0, passMktOnly=0,
             passExecNonPos=0)
    cases = [({**z, "passes": 4, "passMktOnly": 4}, {"MLB": 4}),
             ({**z, "passes": 11, "passMktOnly": 11}, {"NFL": 11}),
             ({**z, "passes": 7, "passNoRef": 1, "passMktOnly": 5}, {"NFL": 3, "MLB": 2}),
             ({**z, "passes": 3, "passMktOnly": 3}, None)]
    f = tmp_path / "c.js"
    f.write_text(fn + f"\nconsole.log(JSON.stringify({json.dumps(cases)}.map(([n,m])=>passSummary(n,m))));")
    out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert out == [" (0 no reference · 0 below floor · 4 market-only (MLB, uncertified))",
                   " (0 no reference · 0 below floor · 11 market-only (NFL, uncertified))",
                   " (1 no reference · 0 below floor · 2 market-only (MLB, uncertified) · 3 market-only (NFL, "
                   "uncertified) · 1 other)",
                   " (0 no reference · 0 below floor · 3 market-only (NFL, uncertified))"]
