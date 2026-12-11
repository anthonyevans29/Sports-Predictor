"""THE CAPTURE's READ (ARCHITECT 2026-12-03, addendum 645 item 3(h); 654 item 2 Q9, Q10): deploy/hosting/odds_capture_read.py.

The capture's file is made by the capture itself (odds_capture.capture, in test_odds_capture_645's sandbox, its
fetch faked); the closing pages' rows carry real Desk blocks (desk_policy.annotate), so the changed-call count runs
through the Desk's own rule. Every table and every served name is SYNTHETIC (654 Q11/Q12 reading B). Nothing here
reaches the network or a database.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta

import pytest

from tests.test_odds_capture_645 import (  # noqa: F401  (cap is a fixture)
    HOSTING, KO, ROOT, RUN_ID, SERVED, T0, Cap, c, cap, event, import_closure, ROOTS)

import odds_capture_read as rd  # noqa: E402  (deploy/hosting is on sys.path: tests.test_closing_runs puts it there)
from src.walters import desk_policy as dp  # noqa: E402
from src.walters.close import close_1x2  # noqa: E402

NFL_RUN = "20261205T142500Z-closing-nfl"
KO_NAIVE = KO.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%S")


def _z(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def srow(mid, probs, fair, stamp=None, kalshi=None):
    """A Premier League row in the export's shape (src/walters/export.py _build_row): selections' fair_prob, the
    capture stamps, the model's probabilities."""
    mk = {"selections": {k: {"fair_prob": v, "edge_pp": 0.0} for k, v in zip(("HOME", "DRAW", "AWAY"), fair)},
          "bookmaker_count": 5, "bookmaker_count_quoted": 5, "books_captured_at": _z(T0),
          "books_source_updated_at": stamp}
    if kalshi is not None:
        mk["kalshi"] = {"raw_yes_prob": dict(kalshi), "raw_sum": 1.0, "prob": dict(kalshi), "normalized": True}
    return {"match_id": mid, "utc_date": KO_NAIVE, "competition": "PL", "season": "2026/27",
            "home_team": f"Home {mid}", "away_team": f"Away {mid}",
            "prediction": {"probabilities": dict(zip(("home_win", "draw", "away_win"), probs)), "tier": "lean"},
            "market": mk}


def nrow(mid, p_home, fair_h, stamp=None, kalshi_prob=None):
    """An NFL row in nfl_predict's shape: home_win_prob, fair_prob with fair_source 1X2, divergence and quarantine."""
    div = round((p_home - fair_h) * 100, 1)
    return {"match_id": mid, "utc_date": KO_NAIVE, "week": 14, "stage": "REGULAR",
            "home_team": f"Home {mid}", "away_team": f"Away {mid}",
            "prediction": {"home_win_prob": p_home, "away_win_prob": round(1 - p_home, 4), "tier": "lean"},
            "market": {"bookmaker_count": 5, "fair_prob": {"HOME": fair_h, "AWAY": round(1 - fair_h, 4)},
                       "fair_source": "1X2", "books_captured_at": _z(T0), "books_source_updated_at": stamp},
            "market_divergence_pp": div, "quarantine": abs(div) >= 15.0, "kalshi_prob": kalshi_prob}


def page(cap, fam, run_id, rows, name=None):
    """A closing page as closing.closing_doc writes it: the export (annotated by the Desk) plus the closing block."""
    doc = dp.annotate({"sport": "soccer" if fam == "SOCCER" else "nfl", "predictions": rows}, now=T0)
    doc["closing"] = {"family": fam, "start": _z(KO), "run_id": run_id, "match_ids": [r["match_id"] for r in rows],
                      "called_off": []}
    name = name or f"closing_{fam}_2026-12-05T1500Z.json"
    (cap.repo / "exports" / name).write_text(json.dumps(doc))
    return doc


# The sandbox's answer (test_odds_capture_645): two books, each 2.1 on the served home, 3.4 on the served away, 3.2
# on the draw; ev2 is served the other way round, so on 502 our HOME is the 3.4.
IMP = {"h": 1 / 2.1, "a": 1 / 3.4, "d": 1 / 3.2}
SUM3 = sum(IMP.values())
F_SAME = {"HOME": IMP["h"] / SUM3, "DRAW": IMP["d"] / SUM3, "AWAY": IMP["a"] / SUM3}
F_SWAP = {"HOME": IMP["a"] / SUM3, "DRAW": IMP["d"] / SUM3, "AWAY": IMP["h"] / SUM3}
SUM2 = IMP["h"] + IMP["a"]
F_NFL = {"HOME": IMP["h"] / SUM2, "AWAY": IMP["a"] / SUM2}


def soccer_world(cap):
    """501: PASS on our reference (edge 2), PLAY on the capture's (edge 8); stamp 30 minutes before kickoff.
    502: an AWAY PLAY both ways; stamp 180 minutes before kickoff (the middle band's edge). 503: PASS both ways; no
    stamp (no band)."""
    assert cap.run()["code"] == "OK"
    rows = [srow(501, (0.52, 0.24, 0.24), (0.50, 0.25, 0.25), stamp=_z(KO - timedelta(minutes=30)),
                 kalshi={"HOME": 0.47, "DRAW": 0.27, "AWAY": 0.26}),
            srow(502, (0.25, 0.25, 0.50), (0.30, 0.25, 0.45), stamp=_z(KO - timedelta(minutes=180))),
            srow(503, (0.40, 0.30, 0.30), (0.42, 0.30, 0.28), stamp=None)]
    return page(cap, "SOCCER", RUN_ID, rows)


def run_read(capsys):
    code = rd.main([])
    out = capsys.readouterr().out
    last = out.strip().splitlines()[-1]
    assert last.startswith(rd.TAG + " ")
    return code, out, json.loads(last[len(rd.TAG) + 1:])


# ================================================================================================ the form ==

def test_a_first_look_at_the_premier_league_reads_the_fixed_form(cap, capsys):
    doc = soccer_world(cap)
    assert doc["predictions"][0]["desk"]["call"] == "PASS" and doc["predictions"][1]["desk"]["call"] == "PLAY"
    code, out, res = run_read(capsys)
    assert code == 0
    pl = res["families"]["SOCCER"]
    assert pl["captured"] == 3 and pl["read"] == 3 and pl["first_look"] is True and pl["later_not_read"] == 0
    # our reference less the capture, on desk.pick: 501 HOME, 502 AWAY (ev2 served the other way round)
    assert pl["reference"]["under 60 minutes"] == {"n": 1, "middle": round(abs(0.50 - F_SAME["HOME"]) * 100, 2),
                                                   "p90": round(abs(0.50 - F_SAME["HOME"]) * 100, 2)}
    assert pl["reference"]["60 to 180"]["n"] == 1
    assert pl["reference"]["60 to 180"]["middle"] == round(abs(0.45 - F_SWAP["AWAY"]) * 100, 2)
    assert pl["reference"]["over 180"]["n"] == 0
    assert pl["kalshi"]["under 60 minutes"]["middle"] == round(abs(0.47 - F_SAME["HOME"]) * 100, 2)
    assert pl["changed"] == 1 and pl["rerun"] == 3 and pl["moves"] == {"PASS->PLAY": 1}
    # 700 item 2(d): only 501 holds both figures (502 has no Kalshi, 503 no band); Kalshi's 0.47 stood closer
    assert pl["closer"] == {"both": 1, "kalshi": 1, "ours": 0, "equal": 0}
    assert ("WHICH STOOD CLOSER TO THE CAPTURE (addendum 700 item 2(d)), of the 1 closes holding both figures: "
            "Kalshi's size the smaller on 1, ours on 0, equal on 0") in out
    assert pl["apart"] == {"Kalshi absent": 1, "our books' age unknown (no band)": 1}
    assert "A FIRST LOOK, before the 40th close; it rules nothing" in out
    assert "It moves no bar and places no order." in out
    nfl = res["families"]["NFL"]
    assert nfl["captured"] == 0 and nfl["rerun"] == 0


def test_the_nfl_reads_the_holds_would_call_on_a_line_of_its_own(cap, capsys):
    cap.closing("NFL", NFL_RUN, [601], name="closing_NFL_2026-12-05T1500Z.json")
    cap.answer = (200, {"x-requests-remaining": "470"}, [event("evN", "51", "52", draw=False)], None)
    assert cap.run("NFL", NFL_RUN)["code"] == "OK"
    doc = page(cap, "NFL", NFL_RUN, [nrow(601, 0.70, 0.70, stamp=_z(KO - timedelta(minutes=200)),
                                          kalshi_prob=0.66)])
    d = doc["predictions"][0]["desk"]
    assert d["call"] == "PASS" and d["market_only_hold"]["would_call"] == "PASS"      # edge 0 on our reference
    code, out, res = run_read(capsys)
    nfl = res["families"]["NFL"]
    assert code == 0 and nfl["changed"] == 1 and nfl["moves"] == {"PASS->PLAY": 1}   # edge 8.2 on the capture's
    assert nfl["reference"]["over 180"]["middle"] == round(abs(0.70 - F_NFL["HOME"]) * 100, 2)
    assert nfl["kalshi"]["over 180"]["middle"] == round(abs(0.66 - F_NFL["HOME"]) * 100, 2)
    assert nfl["closer"] == {"both": 1, "kalshi": 1, "ours": 0, "equal": 0}           # 700 item 2(d), per family
    line = [x for x in out.splitlines() if "NO CALL EXISTS TO CHANGE" in x]
    assert len(line) == 1 and "NFL IS MARKET-ONLY (addendum 214)" in line[0] and "would_call" in line[0]


def test_the_read_prints_nothing_of_the_service(cap, capsys):
    soccer_world(cap)
    _, out, _ = run_read(capsys)
    for name in SERVED.values():
        assert name not in out
    for word in ("bk0", "bk1", "ev1", "ev2", "Draw", "2.1", "3.4", "x-requests"):
        assert word not in out


def test_the_40th_close_and_the_closes_after_it(cap, capsys):
    """41 games captured: the first 40 by our kickoff are read; the 41st is counted, never read."""
    ids = list(range(700, 741))
    rows, lines = [], []
    for i, mid in enumerate(ids):
        ko = KO + timedelta(minutes=i)
        age = 300 if mid == ids[-1] else 100                  # the 41st by our kickoff alone is over 180
        r = srow(mid, (0.40, 0.30, 0.30), (0.42, 0.30, 0.28), stamp=_z(ko - timedelta(minutes=age)))
        r["utc_date"] = ko.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%S")
        rows.append(r)
        lines.append({"type": "game", "run_id": RUN_ID, "closing_file": "exports/closing_SOCCER_2026-12-05T1500Z.json",
                      "match_id": mid, "kickoff": _z(ko), "asked_at": _z(T0), "event_id": "e",
                      "books": [{"key": "bk0", "prices": [{"price": 2.1, "side": "home"}, {"price": 3.2, "side": "draw"},
                                                          {"price": 3.4, "side": "away"}]}]})
    page(cap, "SOCCER", RUN_ID, rows)
    cap.file.write_text("".join(json.dumps(x) + "\n" for x in reversed(lines)))     # file order is not the order
    code, out, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["captured"] == 41 and pl["read"] == 40 and pl["later_not_read"] == 1
    assert pl["first_look"] is False and pl["reference"]["60 to 180"]["n"] == 40
    assert pl["reference"]["over 180"]["n"] == 0             # the order is our kickoff's, never the file's
    assert "read at the 40th close (1 later closes not read)" in out


# ============================================================================================= the joins ==

def test_a_second_page_reads_each_capture_against_its_own_runs_page(cap, capsys):
    """The later page replaced exports/<name>; the earlier one is at logs/<run id>.<name> (closing.py). A game captured
    on both pages counts once, by its last line, read against the later page; the earlier line is read against its own
    kept page."""
    soccer_world(cap)
    name = "closing_SOCCER_2026-12-05T1500Z.json"
    (cap.repo / "logs").mkdir(exist_ok=True)
    (cap.repo / "exports" / name).rename(cap.repo / "logs" / f"{RUN_ID}.{name}")
    run2 = "20261205T143000Z-closing-soccer"
    cap.closing("SOCCER", run2, [501])
    cap.answer = (200, {"x-requests-remaining": "470"}, [event("ev1", "9001", "9002")], None)
    assert cap.run(run_id=run2, now=T0 + timedelta(minutes=5))["code"] == "OK"
    page(cap, "SOCCER", run2, [srow(501, (0.52, 0.24, 0.24), (0.51, 0.25, 0.24),
                                    stamp=_z(KO - timedelta(minutes=90)))])
    _, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert pl["captured"] == 3                      # 501 from the later page; 502 and 503 from the kept earlier one
    assert res["apart"] == {"game captured again (its last line read)": 1}
    assert pl["reference"]["60 to 180"]["n"] == 2   # 501 at 90 minutes now, beside 502 at 180
    assert pl["reference"]["under 60 minutes"]["n"] == 0


def test_a_later_capture_whose_page_is_gone_never_falls_back_to_an_earlier_line(cap, capsys):
    soccer_world(cap)
    ln = [x for x in cap.lines() if x.get("type") == "game" and x["match_id"] == 501][0]
    with open(cap.file, "a") as f:
        f.write(json.dumps({**ln, "run_id": "20261205T150000Z-closing-soccer"}) + "\n")
    _, _, res = run_read(capsys)
    assert res["apart"] == {"game captured again (its last line read)": 1}
    pl = res["families"]["SOCCER"]
    assert pl["captured"] == 3 and pl["apart"]["closing page not found for the line's run"] == 1
    assert pl["reference"]["under 60 minutes"]["n"] == 0


def test_a_line_whose_page_is_gone_or_another_runs_is_counted_apart(cap, capsys):
    soccer_world(cap)
    doc = json.loads((cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").read_text())
    doc["closing"]["run_id"] = "another-run"
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    _, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]                           # still the Premier League's closes captured (the name)
    assert res["apart"] == {} and pl["captured"] == 3
    assert pl["apart"] == {"closing page not found for the line's run": 3} and pl["rerun"] == 0


def test_a_close_whose_page_is_gone_holds_its_place_in_the_40(cap, capsys):
    """41 closes captured, the first by kickoff on a page that is gone: it is one of the 40 (counted apart), so the
    41st is not read (645 3(h): at the 40th close captured)."""
    ids = list(range(700, 741))
    rows, lines = [], []
    for i, mid in enumerate(ids):
        ko = KO + timedelta(minutes=i)
        age = 300 if mid == ids[-1] else 100
        r = srow(mid, (0.40, 0.30, 0.30), (0.42, 0.30, 0.28), stamp=_z(ko - timedelta(minutes=age)))
        r["utc_date"] = ko.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%S")
        rows.append(r)
        lines.append({"type": "game", "run_id": "gone-run" if mid == ids[0] else RUN_ID,
                      "closing_file": "exports/closing_SOCCER_2026-12-05T1500Z.json",
                      "match_id": mid, "kickoff": _z(ko), "asked_at": _z(T0), "event_id": "e",
                      "books": [{"key": "bk0", "prices": [{"price": 2.1, "side": "home"}, {"price": 3.2, "side": "draw"},
                                                          {"price": 3.4, "side": "away"}]}]})
    page(cap, "SOCCER", RUN_ID, rows)
    cap.file.write_text("".join(json.dumps(x) + "\n" for x in lines))
    _, out, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert pl["captured"] == 41 and pl["read"] == 40 and pl["later_not_read"] == 1
    assert pl["apart"]["closing page not found for the line's run"] == 1
    assert pl["reference"]["over 180"]["n"] == 0 and pl["reference"]["60 to 180"]["n"] == 39


def test_a_close_of_no_family_read_is_counted_at_the_files_level(cap, capsys):
    soccer_world(cap)
    ln = [x for x in cap.lines() if x.get("type") == "game" and x["match_id"] == 501][0]
    with open(cap.file, "a") as f:
        f.write(json.dumps({**ln, "run_id": "r9", "closing_file": "exports/closing_MLB_2026-12-05T1500Z.json"}) + "\n")
    _, _, res = run_read(capsys)
    assert res["apart"] == {"game captured again (its last line read)": 1, "closing page of no family read": 1}
    assert rd.name_family("exports/closing_NFL_2026-12-05T1500Z.json") == "NFL"
    assert rd.name_family("closing_NFL_x.json") is None and rd.name_family(None) is None


@pytest.mark.parametrize("rel", ["exports/../.env", "/etc/passwd", "exports/sub/closing_SOCCER_x.json",
                                 "logs/closing_SOCCER_x.json", "exports/other.json", None])
def test_a_closing_file_outside_exports_is_never_opened(cap, rel):
    assert rd.closing_doc(rel, RUN_ID, {}) is None


def test_a_torn_line_and_a_bad_game_line_are_counted(cap, capsys):
    soccer_world(cap)
    with open(cap.file, "a") as f:
        f.write('{"type": "game", "run_id": "x", "match_id": 9\n')
        f.write(json.dumps({"type": "game", "match_id": "501", "kickoff": _z(KO)}) + "\n")
        f.write("[1, 2]\n")
    _, out, res = run_read(capsys)
    assert res["torn"] == 2 and res["apart"]["game line unreadable"] == 1
    assert res["families"]["SOCCER"]["captured"] == 3


def test_a_withheld_row_has_no_side_and_no_figure(cap, capsys):
    assert cap.run()["code"] == "OK"
    rows = [srow(501, (0.52, 0.24, 0.24), (0.50, 0.25, 0.25), stamp=_z(KO - timedelta(minutes=30)))]
    w = srow(502, (0.4, 0.3, 0.3), (0.4, 0.3, 0.3))
    w["prediction"] = None
    w["prediction_withheld"] = "reversed"
    rows.append(w)
    doc = page(cap, "SOCCER", RUN_ID, rows)
    assert doc["predictions"][1]["desk"]["pick"] is None
    _, _, res = run_read(capsys)
    assert res["families"]["SOCCER"]["apart"]["no side priced (withheld or no Desk pick)"] == 1


def test_a_page_the_rerun_does_not_reproduce_is_never_counted_as_changed(cap, capsys):
    doc = soccer_world(cap)
    doc["predictions"][0]["desk"]["call"] = "LADDER"           # not what the rule gives on this row
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    _, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert pl["apart"]["re-run differs from the page (not counted as changed)"] == 1
    assert pl["changed"] == 0 and pl["rerun"] == 2


# ============================================================================================ the figures ==

def _line(books, asked=T0):
    return {"asked_at": _z(asked), "books": books}


def test_the_capture_is_de_vigged_by_our_close_contract():
    books = [{"key": "a", "prices": [{"price": 2.0, "side": "home"}, {"price": 2.0, "side": "away"}]},
             {"key": "b", "prices": [{"price": 1.5, "side": "home"}, {"price": 3.0, "side": "away"}]},
             {"key": "c", "prices": [{"price": 1.8, "side": "home"}]},                          # incomplete: out
             {"key": "d", "prices": [{"price": float("nan"), "side": "home"}, {"price": 2.0, "side": "away"}]},
             {"key": "e", "prices": [{"price": True, "side": "home"}, {"price": 2.0, "side": "away"}]},
             {"key": "f", "prices": [{"price": "2.0", "side": "home"}, {"price": 2.0, "side": "away"}]},
             {"key": "g", "prices": [{"price": 2.0, "side": None}, {"price": 2.0, "side": "away"}]}]
    got = rd.capture_fair(_line(books), KO.replace(tzinfo=None), ("HOME", "AWAY"))
    b = {"HOME": (1 / 1.5) / (1 / 1.5 + 1 / 3.0), "AWAY": (1 / 3.0) / (1 / 1.5 + 1 / 3.0)}
    assert got == pytest.approx({"HOME": (0.5 + b["HOME"]) / 2, "AWAY": (0.5 + b["AWAY"]) / 2})


def test_an_unpriced_capture_and_one_not_before_kickoff_have_no_figure():
    ko = KO.replace(tzinfo=None)
    one = [{"key": "a", "prices": [{"price": 2.0, "side": "home"}]}]
    assert rd.capture_fair(_line(one), ko, ("HOME", "AWAY")) is None
    two = [{"key": "a", "prices": [{"price": 2.0, "side": "home"}, {"price": 2.0, "side": "away"}]}]
    assert rd.capture_fair(_line(two, asked=KO), ko, ("HOME", "AWAY")) is None
    assert rd.capture_fair({"asked_at": None, "books": two}, ko, ("HOME", "AWAY")) is None


@pytest.mark.parametrize("minutes,want", [(0, rd.BANDS[0]), (59.9, rd.BANDS[0]), (60, rd.BANDS[1]),
                                          (180, rd.BANDS[1]), (180.5, rd.BANDS[2]), (-1, None)])
def test_the_bands_of_our_books_age_at_kickoff(minutes, want):
    ko = KO.replace(tzinfo=None)
    st = (KO - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    assert rd.band(ko, {"market": {rd.AGE_FIELD: st}}) == want
    assert rd.band(ko, {"market": {rd.AGE_FIELD: None}}) is None
    assert rd.band(ko, {"market": None}) is None


def test_the_middle_and_the_90th_centile_of_the_size():
    assert rd.size_stats([]) == {"n": 0, "middle": None, "p90": None}
    assert rd.size_stats([-3.0]) == {"n": 1, "middle": 3.0, "p90": 3.0}
    assert rd.size_stats([1, -2, 3, -4]) == {"n": 4, "middle": 2.5, "p90": 4.0}
    xs = list(range(1, 21))                                  # nearest rank: ceil(0.9 * 20) = the 18th
    assert rd.size_stats(xs)["p90"] == 18 and rd.size_stats(xs)["middle"] == 10.5
    assert rd.size_stats(list(range(1, 12)))["p90"] == 10    # ceil(9.9) = the 10th of 11


def test_the_nfl_swap_recomputes_the_quarantine_as_nfl_predict_does():
    r = nrow(601, 0.80, 0.70)
    assert r["quarantine"] is False
    s = rd.swapped_row("NFL", r, {"HOME": 0.6449, "AWAY": 0.3551})
    assert s["market"]["fair_prob"] == {"HOME": 0.6449, "AWAY": 0.3551} and s["market"]["fair_source"] == "1X2"
    assert s["market_divergence_pp"] == 15.5 and s["quarantine"] is True
    assert r["market"]["fair_prob"]["HOME"] == 0.70                       # the page's row is never touched
    s2 = rd.swapped_row("NFL", r, {"HOME": 0.65004, "AWAY": 0.34996})     # 14.996 rounds to 15.0: quarantined
    assert s2["market_divergence_pp"] == 15.0 and s2["quarantine"] is True


def test_our_nfl_reference_is_the_1x2_close_alone():
    r = nrow(601, 0.6, 0.55)
    assert rd.our_reference("NFL", r) == {"HOME": 0.55, "AWAY": 0.45}
    r["market"]["fair_source"] = "spread_derived"                         # the dark fallback: no figure (law 4)
    assert rd.our_reference("NFL", r) == {}
    r["market"] = None
    assert rd.our_reference("NFL", r) == {} and rd.our_reference("SOCCER", r) == {"HOME": None, "DRAW": None,
                                                                                  "AWAY": None}


def test_the_soccer_swap_moves_the_three_references_alone():
    r = srow(501, (0.52, 0.24, 0.24), (0.50, 0.25, 0.25), stamp="x")
    r["desk"] = {"call": "PASS"}
    s = rd.swapped_row("SOCCER", r, {"HOME": 0.44444, "DRAW": 0.3, "AWAY": 0.25556})
    assert {k: v["fair_prob"] for k, v in s["market"]["selections"].items()} == \
        {"HOME": 0.4444, "DRAW": 0.3, "AWAY": 0.2556}
    assert "desk" not in s and s["market"]["bookmaker_count"] == 5 and s["prediction"] == r["prediction"]
    assert s["market"]["selections"]["HOME"]["edge_pp"] == 0.0           # display fields kept as exported
    unpriced = srow(502, (0.5, 0.25, 0.25), (0, 0, 0))
    unpriced["market"] = None
    assert set(rd.swapped_row("SOCCER", unpriced, {"HOME": 0.4, "DRAW": 0.3, "AWAY": 0.3})["market"]["selections"]) \
        == {"HOME", "DRAW", "AWAY"}


# ======================================================================================== refusals, fence ==

def test_no_file_setting_refuses_and_reads_nothing(cap, monkeypatch, capsys):
    monkeypatch.delenv(rd.oc.FILE_SETTING)
    code, out, res = run_read(capsys)
    assert code == 2 and res["refused"].startswith("NO_FILE: ") and set(res) == {"refused"}
    assert "REFUSED" in out


def test_an_absent_file_refuses_and_an_empty_one_reads_zero(cap, capsys):
    code, _, res = run_read(capsys)
    assert code == 2 and res["refused"].startswith("NO_CAPTURE")
    cap.file.write_text("")
    code, _, res = run_read(capsys)
    assert code == 0 and res["lines"] == 0 and res["families"]["SOCCER"]["captured"] == 0


def test_the_read_writes_nothing_and_opens_no_database(cap, capsys, tmp_path):
    soccer_world(cap)
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file()}
    cap.db.unlink()                                          # nothing may create it again
    before.pop(cap.db)
    run_read(capsys)
    after = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file()}
    assert after == before


def test_the_fence_nothing_imports_the_read():
    closure = import_closure(ROOTS + ["deploy/hosting/odds_capture.py"])
    assert HOSTING / "odds_capture_read.py" not in closure
    src = (HOSTING / "odds_capture_read.py").read_text()
    for name in ("SP_ODDS_CAPTURE_FILE", "SP_ODDS_CAPTURE_TABLES", "odds_capture_tables"):
        assert name not in src


def test_the_read_uses_our_close_function_not_a_copy(monkeypatch):
    """capture_fair hands the capture's prices to close.close_1x2 itself: the same contract as the exported reference."""
    import src.walters.close as close_mod
    calls = []

    def spy(rows, before, outcomes):
        calls.append((rows, before, outcomes))
        return close_1x2(rows, before, outcomes)
    monkeypatch.setattr(close_mod, "close_1x2", spy)
    books = [{"key": "a", "prices": [{"price": 2.0, "side": "home"}, {"price": 2.0, "side": "away"}]}]
    got = rd.capture_fair(_line(books), KO.replace(tzinfo=None), ("HOME", "AWAY"))
    assert got == {"HOME": 0.5, "AWAY": 0.5} and len(calls) == 1
    rows, before, outcomes = calls[0]
    assert before == KO.replace(tzinfo=None) and outcomes == ("HOME", "AWAY")
    assert sorted((r.bookmaker, r.selection, r.price_decimal, r.market) for r in rows) == \
        [("a", "AWAY", 2.0, "1X2"), ("a", "HOME", 2.0, "1X2")]


# ====================================================================================== the review's fixes ==

def _nfl_boundary_row(ask=0.60):
    r = nrow(601, 0.617, 0.55, stamp=_z(KO - timedelta(minutes=90)), kalshi_prob=ask)
    r.update({"kalshi_bid": None, "kalshi_ask": ask, "kalshi_legs": {"HOME": {"ask": ask, "bid": None}}})
    return r


def test_a_page_of_pass_rows_is_re_run_at_its_own_unit_not_the_reference_fill(monkeypatch):
    """Every NFL row is PASS (addendum 214), so an NFL page has no order line and file_unit_basis reads None; the page's
    desk_meta.unit is its unit. At the 10-contract fill this row's exec gate refuses, at the page's unit it clears:
    the re-run must reproduce the page's would_call."""
    monkeypatch.setattr(dp, "UNIT_PIN", dp.unit_basis_usd(100))
    doc = dp.annotate({"sport": "nfl", "predictions": [_nfl_boundary_row()]}, now=T0)
    row = doc["predictions"][0]
    assert dp.file_unit_basis(doc) is None and row["desk"]["market_only_hold"]["would_call"] == "PLAY"
    monkeypatch.setattr(dp, "UNIT_PIN", None)                # the read never leans on a pin or a day file
    with dp.unit_override(dp.unit_unread("x", state="file")):
        at_fill = dp.evaluate({"sport": "nfl", "predictions": [{k: v for k, v in row.items() if k != "desk"}]},
                              (T0.replace(tzinfo=None) - datetime(1970, 1, 1)).total_seconds() * 1000.0,
                              doc["desk_meta"]["counts"])["calls"][0][1]
    assert rd._call(at_fill) == "PASS"                       # the case the fix is for
    assert rd.rerun(doc, {k: v for k, v in row.items() if k != "desk"}) == "PLAY"


@pytest.mark.parametrize("label,mode", [("1u = $25", "usd"), (dp.UNIT_UNREAD_LABEL, "unread"),
                                        (dp.LEGACY_CONTRACTS_LABEL, "contracts")])
def test_the_pages_unit_reads_from_desk_meta_when_no_row_has_an_order(label, mode):
    u = rd.page_unit({"predictions": [{"desk": {"call": "PASS", "order": None}}], "desk_meta": {"unit": {"label": label}}})
    assert u["mode"] == mode and u["state"] == "file"
    if mode == "usd":
        assert u["value"] == 25.0


@pytest.mark.parametrize("meta", [{}, {"unit": None}, {"unit": {"label": "1u = £5"}}, {"unit": {"label": None}}])
def test_a_page_whose_unit_or_as_of_does_not_read_is_counted_never_re_run(meta):
    with pytest.raises(rd.NoRerun, match="unit"):
        rd.page_unit({"predictions": [], "desk_meta": meta})
    with pytest.raises(rd.NoRerun, match="as_of"):
        rd.rerun({"predictions": [], "desk_meta": {"unit": {"label": "unit unread"}}}, {})


def test_a_page_without_desk_meta_counts_every_close_apart(cap, capsys):
    doc = soccer_world(cap)
    doc.pop("desk_meta")
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    _, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert pl["apart"] == {"the page's as_of does not read (not re-run)": 3} and pl["rerun"] == 0
    assert pl["reference"]["under 60 minutes"]["n"] == 0     # a close that cannot be re-run gives no figure at all
    assert pl["closer"] == {"both": 0, "kalshi": 0, "ours": 0, "equal": 0}               # nor a count (700 item 2(d))


def test_a_row_without_a_whole_reference_is_never_swapped_into_a_changed_call(cap, capsys):
    """A swap replaces our reference; it never adds one where the page had none (the page called it without one)."""
    assert cap.run()["code"] == "OK"
    bare = srow(501, (0.60, 0.20, 0.20), (0.5, 0.25, 0.25), stamp=_z(KO - timedelta(minutes=30)))
    bare["market"] = None
    half = srow(502, (0.25, 0.25, 0.50), (0.30, 0.25, 0.45), stamp=_z(KO - timedelta(minutes=30)))
    half["market"]["selections"]["DRAW"]["fair_prob"] = None
    doc = page(cap, "SOCCER", RUN_ID, [bare, half])
    assert doc["predictions"][0]["desk"]["call"] == "PASS"
    _, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert pl["changed"] == 0 and pl["rerun"] == 0
    assert pl["apart"]["our reference not whole: nothing to swap (not re-run)"] == 2
    assert pl["reference"]["under 60 minutes"]["n"] == 1    # 502's AWAY is ours, so its difference stands


@pytest.mark.parametrize("bad", [{"books": 5}, {"books": True}, {"books": [{"key": "a", "prices": 7}]},
                                 {"books": [{"key": "a", "prices": [{"price": 10 ** 400, "side": "home"}]}]},
                                 {"asked_at": "0001-01-01T00:00:00+14:00"}, {"kickoff": "0001-01-01T00:00:00+14:00"},
                                 {"closing_file": []}, {"closing_file": {}}, {"run_id": []}, {"run_id": {"a": 1}}])
def test_a_line_of_a_shape_no_writer_writes_is_counted_never_a_crash(cap, capsys, bad):
    soccer_world(cap)
    ln = [x for x in cap.lines() if x.get("type") == "game" and x["match_id"] == 501][0]
    with open(cap.file, "a") as f:
        f.write(json.dumps({**ln, **bad}) + "\n")
    code, _, res = run_read(capsys)
    assert code == 0 and res["families"]["SOCCER"]["read"] + sum(res["apart"].values()) >= 3


@pytest.mark.parametrize("v", [True, float("nan"), "0.5", [0.5]])
def test_a_page_value_that_is_not_a_number_is_never_a_figure(cap, capsys, v):
    doc = soccer_world(cap)
    doc["predictions"][0]["market"]["selections"]["HOME"]["fair_prob"] = v
    doc["predictions"][0]["market"]["kalshi"]["prob"]["HOME"] = v
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    code, out, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["reference"]["under 60 minutes"]["n"] == 0
    assert "NaN" not in out.splitlines()[-1]


def test_a_closing_file_outside_its_two_places_is_never_opened(cap, monkeypatch):
    """Only exports/<closing_*.json> and logs/<run_id>.<that name> are opened, and never through a symlink."""
    from pathlib import Path
    opened = []
    real = Path.read_text

    def spy(self, *a, **k):
        opened.append(self)
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", spy)
    good = {"closing": {"run_id": RUN_ID, "family": "SOCCER"}, "predictions": []}
    for rel in ("other.json", "logs/closing_SOCCER_x.json", ".env.json"):
        (cap.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (cap.repo / rel).write_text(json.dumps(good))
    for rel in ["exports/../other.json", "/etc/passwd", "exports/sub/closing_SOCCER_x.json", "logs/closing_SOCCER_x.json",
                "exports/other.json", "exports/../.env.json", None, 5]:
        assert rd.closing_doc(rel, RUN_ID, {}) is None
    assert opened == []
    target = cap.repo / "other.json"
    (cap.repo / "exports" / "closing_SOCCER_x.json").symlink_to(target)
    assert rd.closing_doc("exports/closing_SOCCER_x.json", RUN_ID, {}) is None and opened == []


def test_the_fence_no_file_but_its_own_names_the_read():
    named = []
    """No code names it (no import, no child argv, no unit, no timer): deploy/ with systemd/ and etc/, src/, scripts/,
    tools/ and cli.py. The docs may (its row in hosting-h1.md, the ledger)."""
    for p in [*(ROOT / "src").rglob("*"), *(ROOT / "deploy").rglob("*"), *(ROOT / "scripts").rglob("*"),
              *(ROOT / "tools").rglob("*"), ROOT / "cli.py"]:
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        if "odds_capture_read" in p.read_text(encoding="utf-8", errors="replace"):
            named.append(p.relative_to(ROOT).as_posix())
    assert named == ["deploy/hosting/odds_capture_read.py"]


def test_an_error_inside_one_close_is_counted_by_its_type_and_the_rest_are_read(cap, capsys, monkeypatch):
    soccer_world(cap)
    real = rd.capture_fair

    def flaky(line, kickoff, outcomes):
        if line["match_id"] == 502:
            raise KeyError("x")
        return real(line, kickoff, outcomes)
    monkeypatch.setattr(rd, "capture_fair", flaky)
    code, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["apart"]["close unreadable (KeyError)"] == 1 and pl["rerun"] == 2


@pytest.mark.parametrize("field", ["closing_file", "run_id"])
@pytest.mark.parametrize("v", [[], {}, ["exports/closing_SOCCER_2026-12-05T1500Z.json"]])
def test_a_closing_identifier_that_is_not_a_string_is_counted_and_the_rest_are_read(cap, capsys, field, v):
    """A list or an object in closing_file or run_id is no cache key: the close is counted apart and the file's other
    closes are read, never one TypeError for the whole read (Codex, #1258 round 1). With its name whole it still
    holds its place in its family's 40 (page not found there); with its name not a string it has no family."""
    soccer_world(cap)
    assert rd.closing_doc(v, RUN_ID, {}) is None and rd.closing_doc("exports/closing_SOCCER_x.json", v, {}) is None
    ln = [x for x in cap.lines() if x.get("type") == "game" and x["match_id"] == 501][0]
    with open(cap.file, "a") as f:
        f.write(json.dumps({**ln, field: v}) + "\n")
    code, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["rerun"] == 2
    if field == "closing_file":
        assert pl["read"] == 2 and res["apart"].get("closing page of no family read") == 1
    else:
        assert pl["read"] == 3 and pl["apart"].get("closing page not found for the line's run") == 1


@pytest.mark.parametrize("v,kept", [("0.6", True), (True, True), (False, True), ([0.6], False), ({"HOME": 0.6}, False)])
def test_an_nfl_kalshi_value_that_is_not_a_number_is_never_a_figure(cap, capsys, v, kept):
    """kalshi_prob is read raw before the Desk's helper, whose float() makes "0.6" 0.6 and True 1.0 (Codex, #1258
    round 1): counted apart, no Kalshi figure; our reference's figure stands. A list or an object there also stops
    the Desk's own re-run (its float() raises), so that close is counted by its error's type and every figure of it
    is dropped (the backstop), never a figure."""
    cap.closing("NFL", NFL_RUN, [601], name="closing_NFL_2026-12-05T1500Z.json")
    cap.answer = (200, {"x-requests-remaining": "470"}, [event("evN", "51", "52", draw=False)], None)
    assert cap.run("NFL", NFL_RUN)["code"] == "OK"
    doc = page(cap, "NFL", NFL_RUN, [nrow(601, 0.70, 0.70, stamp=_z(KO - timedelta(minutes=200)), kalshi_prob=0.66)])
    doc["predictions"][0]["kalshi_prob"] = v
    (cap.repo / "exports" / "closing_NFL_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    code, _, res = run_read(capsys)
    nfl = res["families"]["NFL"]
    assert code == 0 and nfl["kalshi"]["over 180"]["n"] == 0 and "Kalshi absent" not in nfl["apart"]
    if kept:
        assert nfl["reference"]["over 180"]["n"] == 1 and nfl["apart"].get("Kalshi value not a price") == 1
    else:
        assert nfl["reference"]["over 180"]["n"] == 0 and nfl["apart"] == {"close unreadable (TypeError)": 1}


@pytest.mark.parametrize("v", [True, "0.47", [0.47]])
def test_a_soccer_kalshi_value_that_is_not_a_number_is_never_a_figure(cap, capsys, v):
    """market.kalshi.prob is read raw: kal_normalize takes a bool for an int (True is 1), so a bool there would be a
    price; any value that is not a number is counted apart, never a figure (Codex, #1258 round 1)."""
    doc = soccer_world(cap)
    doc["predictions"][0]["market"]["kalshi"]["prob"]["DRAW"] = v
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    code, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["kalshi"]["under 60 minutes"]["n"] == 0 and pl["reference"]["under 60 minutes"]["n"] == 1
    assert pl["apart"].get("Kalshi value not a price") == 1


def test_the_raw_kalshi_check_reads_both_places():
    assert rd.kalshi_raw_ok({}) and rd.kalshi_raw_ok({"kalshi_prob": 0.6}) and rd.kalshi_raw_ok({"kalshi_prob": None})
    assert rd.kalshi_raw_ok({"market": {"kalshi": {"prob": {"HOME": 0.5, "DRAW": None, "AWAY": 0.3}}}})
    assert rd.kalshi_raw_ok({"market": {"kalshi": None}}) and rd.kalshi_raw_ok({"market": {"kalshi": {"x": 1}}})
    for bad in ({"kalshi_prob": "0.6"}, {"kalshi_prob": True}, {"kalshi_prob": float("nan")},
                {"market": {"kalshi": {"prob": {"HOME": True}}}}, {"market": {"kalshi": {"prob": [0.5]}}},
                {"market": {"kalshi": {"prob": {"HOME": "0.5"}}}}):
        assert not rd.kalshi_raw_ok(bad), bad


@pytest.mark.parametrize("v", [5.0, -0.3, 1.5, 1e308, -1e308])
def test_an_nfl_kalshi_value_out_of_range_is_never_a_figure(cap, capsys, v):
    """A number the Desk's helper takes without a range check (5.0 was a 438pp figure, 1e308 an infinite one) is
    counted apart, never a figure (#1258 round 1, the fix's own review)."""
    cap.closing("NFL", NFL_RUN, [601], name="closing_NFL_2026-12-05T1500Z.json")
    cap.answer = (200, {"x-requests-remaining": "470"}, [event("evN", "51", "52", draw=False)], None)
    assert cap.run("NFL", NFL_RUN)["code"] == "OK"
    doc = page(cap, "NFL", NFL_RUN, [nrow(601, 0.70, 0.70, stamp=_z(KO - timedelta(minutes=200)), kalshi_prob=0.66)])
    doc["predictions"][0]["kalshi_prob"] = v
    (cap.repo / "exports" / "closing_NFL_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    code, out, res = run_read(capsys)
    nfl = res["families"]["NFL"]
    assert code == 0 and nfl["kalshi"]["over 180"]["n"] == 0 and nfl["apart"].get("Kalshi value not a price") == 1
    assert "inf" not in out.lower()


@pytest.mark.parametrize("prob,flag", [({"HOME": 50.0}, True), ({"HOME": -0.47}, True), ({}, "false"), ({}, 1)])
def test_a_soccer_kalshi_out_of_range_or_a_flag_not_a_bool_is_never_a_figure(cap, capsys, prob, flag):
    doc = soccer_world(cap)
    k = doc["predictions"][0]["market"]["kalshi"]
    k["prob"].update(prob)
    k["normalized"] = flag
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    code, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["kalshi"]["under 60 minutes"]["n"] == 0 and pl["apart"].get("Kalshi value not a price") == 1


@pytest.mark.parametrize("draw", [None, "x"])
def test_soccer_kalshi_is_read_on_three_legs_when_our_draw_is_absent(cap, capsys, draw):
    """The Desk's helper normalizes over two legs when the fair it is handed has no DRAW: a page whose draw reference
    is absent got a two-leg Kalshi (20.41pp for 3.02). Soccer is always read on three."""
    doc = soccer_world(cap)
    doc["predictions"][0]["market"]["selections"]["DRAW"]["fair_prob"] = draw
    (cap.repo / "exports" / "closing_SOCCER_2026-12-05T1500Z.json").write_text(json.dumps(doc))
    code, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["kalshi"]["under 60 minutes"]["middle"] == round(abs(0.47 - F_SAME["HOME"]) * 100, 2)


def test_a_line_nested_past_the_limit_is_a_torn_line_never_a_crash(cap, capsys):
    soccer_world(cap)
    with open(cap.file, "a") as f:
        f.write("[" * 100000 + "]" * 100000 + "\n")
        f.write(json.dumps({"type": "game", "x": json.loads("[" * 50 + "]" * 50)})[:-1] + ', "y": '
                + "[" * 100000 + "]" * 100000 + "}\n")
    code, _, res = run_read(capsys)
    assert code == 0 and res["families"]["SOCCER"]["read"] == 3


@pytest.mark.parametrize("field,v", [("closing_file", "exports/closing_SOCCER_" + "A" * 300 + ".json"),
                                     ("run_id", "R" * 300)])
def test_a_name_past_the_file_systems_limit_is_a_page_not_found_never_a_crash(cap, capsys, field, v):
    soccer_world(cap)
    (cap.repo / "logs").mkdir(exist_ok=True)
    assert rd.closing_doc("exports/closing_SOCCER_" + "A" * 300 + ".json", RUN_ID, {}) is None
    ln = [x for x in cap.lines() if x.get("type") == "game" and x["match_id"] == 501][0]
    with open(cap.file, "a") as f:
        f.write(json.dumps({**ln, field: v}) + "\n")
    code, _, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    assert code == 0 and pl["read"] == 3 and pl["apart"].get("closing page not found for the line's run") == 1


# ===================================================================== which stood closer (addendum 700 item 2(d)) ==

def test_which_stood_closer_compares_the_two_sizes_on_the_pick():
    c_ = F_SAME["HOME"]
    assert rd.which_closer((0.50 - c_) * 100, (0.47 - c_) * 100) == "kalshi"
    assert rd.which_closer((0.45 - c_) * 100, (0.50 - c_) * 100) == "ours"
    assert rd.which_closer(-2.0, 3.0) == "ours" and rd.which_closer(3.0, -2.0) == "kalshi"   # sizes, not signs
    assert rd.which_closer((0.47 - c_) * 100, (0.47 - c_) * 100) == "equal"
    # the same distance on either side of the capture is a tie, whatever the float noise of the two subtractions
    assert ((c_ + 0.07) - c_) * 100 != -((c_ - 0.07) - c_) * 100             # the two subtractions differ by noise
    assert rd.which_closer(((c_ + 0.07) - c_) * 100, ((c_ - 0.07) - c_) * 100) == "equal"
    assert rd.which_closer(0.0, 0.0) == "equal"
    assert rd.which_closer(1.00001, 1.0) == "kalshi"                                         # 0.00001 pt still splits


@pytest.mark.parametrize("kal,want", [({"HOME": 0.53, "DRAW": 0.24, "AWAY": 0.23}, "ours"),
                                      ({"HOME": 0.50, "DRAW": 0.25, "AWAY": 0.25}, "equal"),
                                      ({"HOME": 0.47, "DRAW": 0.27, "AWAY": 0.26}, "kalshi")])
def test_the_closer_line_counts_each_close_holding_both_figures_once(cap, capsys, kal, want):
    """Counts only: the line holds no figure, and a close missing either figure is not one of them."""
    assert cap.run()["code"] == "OK"
    page(cap, "SOCCER", RUN_ID, [
        srow(501, (0.52, 0.24, 0.24), (0.50, 0.25, 0.25), stamp=_z(KO - timedelta(minutes=30)), kalshi=kal),
        srow(502, (0.25, 0.25, 0.50), (0.30, 0.25, 0.45), stamp=_z(KO - timedelta(minutes=200)),
             kalshi={"HOME": 0.30, "DRAW": 0.25, "AWAY": 0.45}),
        srow(503, (0.40, 0.30, 0.30), (0.42, 0.30, 0.28), stamp=None, kalshi={"HOME": 0.4, "DRAW": 0.3, "AWAY": 0.3})])
    code, out, res = run_read(capsys)
    pl = res["families"]["SOCCER"]
    # 501 as parametrised; 502 equal (Kalshi's 0.45 on the AWAY pick is our own); 503 has no band, so neither figure
    want_counts = {"kalshi": 0, "ours": 0, "equal": 1}
    want_counts[want] += 1
    assert code == 0 and pl["closer"] == {"both": 2, **want_counts}
    assert pl["kalshi"]["over 180"]["n"] == 1 and pl["reference"]["over 180"]["n"] == 1
    line = [x for x in out.splitlines() if x.startswith("  WHICH STOOD CLOSER")]
    assert len(line) == 2 and not any("pp" in x for x in line)                           # one per family, no figure
    assert "of the 2 closes holding both figures" in line[0] and "of the 0 closes holding both figures" in line[1]
    assert res["families"]["NFL"]["closer"] == {"both": 0, "kalshi": 0, "ours": 0, "equal": 0}
