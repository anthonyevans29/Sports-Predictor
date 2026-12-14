"""desk-no-side-shadow-v1's receipt (ARCHITECT 2026-12-14 17:10 ET, addendum 716 items 2, 3 and 5; #1287):
scripts/pl_no_side_shadow_receipt.py. Every row here is invented (716 item 4(b)): the boundary rows read through the
rule with the database read replaced by invented rows, and one throwaway SQLite file, built here outside data/, read as
a --db copy through the sibling's own reader."""
from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pytest

import scripts.pl_no_side_shadow_receipt as ns
from src.walters.pl_availability import RESULT_KEY
from tests.test_pl_positive_edge_receipt import db_world, result_row
from tests.test_void_redated import write_closing

LOOK = "2026-11-01T15:00:00"          # the look back: before 2026-12-14T00:00:00Z
FWD = "2026-12-20T15:00:00"           # the forward cut: on or after 2026-12-15T00:00:00Z
# A member by default: the close puts AWAY at 0.40 where the model has 0.25, a gap of +15 points on AWAY, the model's
# AWAY at 0.25 (0.50 or less). The NO on AWAY at q = 0.60. A home win (2-1) is a HIT; an away win (0-1) a miss.
MODEL, CLOSE = (0.45, 0.30, 0.25), (0.30, 0.30, 0.40)


def row(mid, date=LOOK, model=MODEL, close=CLOSE, score=(2, 1), **extra):
    """A results row as export.result_row writes it (the sibling's test builder), the model and the close given."""
    return result_row(mid, p=model, fair=close, hit=None, score=score, date=date, **extra)


def world(monkeypatch, rows):
    """The database read replaced by invented rows: the sibling's read_db returns them, in its own shape."""
    @contextmanager
    def fake(db):
        yield None, "invented rows (a test)"
    monkeypatch.setattr(ns, "ro_session", fake)
    monkeypatch.setattr(ns.pe, "read_db", lambda since, session=None: {
        "rows": {r["match_id"]: (f"prediction {r['match_id']}", r) for r in rows}, "files": [], "unreadable": [],
        "not_pl": [], "rows_read": len(rows), "dupes": [], "source": "db", "since": since})


def run(tmp_path, monkeypatch, rows, read=False):
    world(monkeypatch, rows)
    out = []
    res = ns.report(tmp_path, read_form=read, echo=out.append)
    return "\n".join(out), res


def causes(res):
    return {k: [x["match_id"] for x in v] for k, v in res["left"].items() if v}


def figures(text: str) -> list[str]:
    """The marks of a figure (3(g): no hit, no rate, no return and no z before a read's number) found in the text."""
    marks = {"a member line": re.search(r"disputed (HOME|DRAW|AWAY) \(", text), "a verdict": "COMPUTED VERDICT" in text,
             "z": "\n  z " in text, "a return": "return a unit" in text, "a rate": "close-implied NO rate" in text,
             "hits": " · hits " in text, "cells": "CELLS" in text}
    return [k for k, v in marks.items() if v]


# ---- 716 item 5(d): the seven named cases -------------------------------------------------------------------------

def test_a_gap_of_exactly_ten_is_in_and_nine_ninety_nine_is_out(tmp_path, monkeypatch):
    # (0.35 - 0.25) x 100 is 9.999999999999998 in floats: nine places make it 10.00, in
    ten = row(1, model=(0.40, 0.35, 0.25), close=(0.30, 0.35, 0.35))
    below = row(2, model=(0.40, 0.35, 0.25), close=(0.3001, 0.35, 0.3499))
    _, res = run(tmp_path, monkeypatch, [ten, below])
    assert [m["match_id"] for m in res["members"]] == [1]
    assert res["members"][0]["gap_pp"] == 10.0 and res["members"][0]["side"] == "AWAY"
    assert causes(res) == {"below": [2]}


def test_a_model_probability_of_exactly_one_half_is_in_and_above_is_out(tmp_path, monkeypatch):
    half = row(1, model=(0.20, 0.30, 0.50), close=(0.15, 0.25, 0.60))        # AWAY +10 at a model 0.50: in
    above = row(2, model=(0.15, 0.30, 0.55), close=(0.10, 0.25, 0.65))       # AWAY +10 at 0.55: the model has the side
    _, res = run(tmp_path, monkeypatch, [half, above])
    assert [m["match_id"] for m in res["members"]] == [1]
    assert causes(res) == {"model_above": [2]}
    assert ns.is_member(10.0, 0.5000000000000001)        # float noise above one half reads as one half (nine places)
    assert not ns.is_member(10.0, 0.500000001)


def test_two_sides_tied_at_the_top_are_left_out_and_counted(tmp_path, monkeypatch):
    tie = row(1, model=(0.50, 0.25, 0.25), close=(0.20, 0.40, 0.40))        # DRAW +15 and AWAY +15
    _, res = run(tmp_path, monkeypatch, [tie])
    assert res["members"] == [] and causes(res) == {"tie": [1]}
    assert ns.disputed({"HOME": -30.0, "DRAW": 15.0, "AWAY": 15.0}) is None


def test_a_z_of_exactly_one_ninety_six_rejects():
    assert ns.gate_verdict(30, 1.96) == ns.REJECTED
    assert ns.gate_verdict(30, 1.9600000000000002) == ns.REJECTED        # float noise on 1.96: nine places, rejects
    assert ns.gate_verdict(30, 1.960001) == ns.PASS
    assert ns.gate_verdict(31, -1.0) == ns.REJECTED                      # 30 or more and no PASS: REJECTED


def test_the_confirmations_tie_rejects():
    assert ns.confirm_verdict(60, 30, 30.0) == ns.REJECTED
    assert ns.confirm_verdict(60, 30, 29.999999999999996) == ns.REJECTED  # a sum that is 30 but for float noise
    assert ns.confirm_verdict(60, 31, 30.0) == ns.PASS
    assert ns.confirm_verdict(59, 59, 1.0) == ns.NO_VERDICT


def test_a_match_of_2026_12_14_is_in_neither_set(tmp_path, monkeypatch):
    rows = [row(1, date="2026-12-13T23:59:59"), row(2, date="2026-12-14T00:00:00"), row(3, date="2026-12-14T20:00:00"),
            row(4, date="2026-12-14T23:59:59"), row(5, date="2026-12-15T00:00:00")]
    _, res = run(tmp_path, monkeypatch, rows)
    assert causes(res) == {"the_day": [2, 3, 4]}
    assert [m["match_id"] for m in res["reads"]["look"]] == [1]
    assert [m["match_id"] for m in res["reads"]["forward"]] == [5]


def test_twenty_nine_members_give_no_verdict(tmp_path, monkeypatch):
    rows = [row(i, date=f"2026-10-{i:02d}T15:00:00") for i in range(1, 30)]
    text, res = run(tmp_path, monkeypatch, rows, read=True)
    assert len(res["reads"]["gate"]["members"]) == 29 and res["reads"]["gate"]["pending"] == 1
    assert res["verdicts"]["gate"] == ns.NO_VERDICT and "COMPUTED VERDICT" not in text
    assert "its number is not reached: counts only (3(g))" in text and figures(text) == []
    assert ns.gate_verdict(29, 9.9) == ns.NO_VERDICT


# ---- the cuts and the reads (716 item 3) --------------------------------------------------------------------------

def test_with_fewer_than_thirty_in_the_look_back_the_gate_takes_the_first_thirty_in_kickoff_order(tmp_path,
                                                                                                   monkeypatch):
    look = [row(i, date=f"2026-11-{i:02d}T15:00:00") for i in range(1, 11)]                 # 10 in the look back
    fwd = [row(100 + i, date=f"2027-01-{i:02d}T15:00:00") for i in range(1, 31)]            # 30 forward
    _, res = run(tmp_path, monkeypatch, look + fwd)
    g, c = res["reads"]["gate"], res["reads"]["confirm"]
    assert [m["match_id"] for m in g["members"]] == list(range(1, 11)) + list(range(101, 121))
    assert g["reached"] and g["from_look"] == 10
    assert [m["match_id"] for m in c["members"]] == list(range(121, 131)) and c["pending"] == 50


def test_thirty_or_more_in_the_look_back_are_the_gate_read_whole(tmp_path, monkeypatch):
    look = [row(i, date=f"2026-10-{(i % 28) + 1:02d}T{10 + i // 28:02d}:00:00") for i in range(1, 36)]   # 35
    fwd = [row(100 + i, date=f"2027-01-{i:02d}T15:00:00") for i in range(1, 6)]
    _, res = run(tmp_path, monkeypatch, look + fwd)
    g, c = res["reads"]["gate"], res["reads"]["confirm"]
    assert len(g["members"]) == 35 and g["from_look"] == 35
    assert [m["match_id"] for m in c["members"]] == [101, 102, 103, 104, 105]


def gate_pass_then(confirm_hits: int):
    """30 look-back hits (a gate PASS), then 60 forward members whose NO is at q = 0.47 (q + A = 0.50 each, a sum of 30
    over the 60), `confirm_hits` of them hits."""
    m, c = (0.42, 0.25, 0.33), (0.27, 0.20, 0.53)                          # AWAY +20 at a model 0.33; q = 0.47
    look = [row(i, date=f"2026-11-{i:02d}T15:00:00", model=m, close=c) for i in range(1, 31)]
    fwd = [row(100 + i, date=f"2027-01-{(i % 28) + 1:02d}T{10 + i // 28:02d}:00:00", model=m, close=c,
               score=(2, 1) if i <= confirm_hits else (0, 1)) for i in range(1, 61)]
    return look + fwd


def test_the_read_form_computes_the_gate_and_the_confirmations_tie_rejects(tmp_path, monkeypatch):
    text, res = run(tmp_path, monkeypatch, gate_pass_then(30), read=True)
    assert res["verdicts"] == {"gate": ns.PASS, "confirm": ns.REJECTED}
    assert "COMPUTED VERDICT, the gate read: PASS" in text and "COMPUTED VERDICT, the confirmation: REJECTED" in text
    text, res = run(tmp_path, monkeypatch, gate_pass_then(31), read=True)
    assert res["verdicts"] == {"gate": ns.PASS, "confirm": ns.PASS}


def test_a_rejected_gate_closes_the_confirmation(tmp_path, monkeypatch):
    rows = [row(i, date=f"2026-11-{i:02d}T15:00:00", score=(0, 1)) for i in range(1, 31)]      # 30 misses
    rows += [row(100 + i, date=f"2027-01-{(i % 28) + 1:02d}T{10 + i // 28:02d}:00:00") for i in range(1, 61)]
    text, res = run(tmp_path, monkeypatch, rows, read=True)
    assert res["verdicts"] == {"gate": ns.REJECTED, "confirm": ns.NO_VERDICT}
    assert "closed (gate REJECTED): no figure of its own" in text
    assert "COMPUTED VERDICT, the confirmation" not in text


def test_the_counts_form_lists_no_member_and_no_figure(tmp_path, monkeypatch):
    text, res = run(tmp_path, monkeypatch, gate_pass_then(31))
    assert len(res["members"]) == 90
    assert figures(text) == [] and "verdicts" not in text
    assert "THE GATE READ (716 item 3(b), 3(c)): 30 of 30 members" in text
    assert "THE CONFIRMATION (716 item 3(d)): 60 of 60 forward members after the gate read's last · pending 0" in text


# ---- the statistic and the table (716 items 3(a), 5(b), 5(c)) ------------------------------------------------------

def test_z_and_the_table_by_hand(tmp_path, monkeypatch):
    rows = [row(1), row(2, score=(0, 1)), row(3, model=(0.60, 0.15, 0.25), close=(0.30, 0.15, 0.55), score=(1, 1))]
    _, res = run(tmp_path, monkeypatch, rows)
    ms = sorted(res["members"], key=lambda m: m["match_id"])
    assert [m["q"] for m in ms] == pytest.approx([0.60, 0.60, 0.45])
    assert [m["hit"] for m in ms] == [True, False, True]
    bar = (0.60 + 0.03) * 2 + (0.45 + 0.03)
    z = (2 - bar) / (0.60 * 0.40 * 2 + 0.45 * 0.55) ** 0.5
    assert ns.z_of(ms) == pytest.approx(z)
    t = ns.table(ms)
    assert (t["n"], t["hits"]) == (3, 2)
    assert t["implied"] == pytest.approx((0.60 + 0.60 + 0.45) / 3)
    assert t["model"] == pytest.approx((0.75 + 0.75 + 0.75) / 3)
    assert t["mean_gap_pp"] == pytest.approx((15 + 15 + 30) / 3)
    assert t["ret"] == pytest.approx(((1 / 0.60 - 1) - 1 + (1 / 0.45 - 1)) / 3)


def test_the_cells(tmp_path, monkeypatch):
    rows = [row(1), row(2, model=(0.60, 0.15, 0.25), close=(0.30, 0.15, 0.55)),
            row(3, model=(0.25, 0.30, 0.45), close=(0.40, 0.30, 0.30), score=(1, 0)),        # HOME disputed, a miss
            row(4)]
    rows[3]["graded"]["close_book_stamp_age_h"] = 30
    _, res = run(tmp_path, monkeypatch, rows)
    c = ns.cells(res["members"])
    assert c["side"] == {"HOME": {"n": 1, "hits": 0}, "DRAW": {"n": 0, "hits": 0}, "AWAY": {"n": 3, "hits": 3}}
    assert c["gap"] == {"n": 1, "hits": 1} and c["stale"] == {"n": 1, "hits": 1}
    assert c["no_closing_row"] == {"n": 4, "hits": 3} and all(v["n"] == 0 for v in c["call"].values())


# ---- what is left out (716 item 2(b), 2(f), law 4) ----------------------------------------------------------------

def test_no_close_a_kalshi_close_no_result_no_probabilities_and_a_void_are_counted(tmp_path, monkeypatch):
    unpriced = row(1, close=None)
    zero = row(2, close=(0.0, 0.40, 0.60))
    kalshi = row(3)
    kalshi["graded"]["close_reference"] = "kalshi_only"
    nores = row(4)
    nores["actual"]["result"] = None
    noprob = row(5)
    noprob["predicted"]["draw_prob"] = None
    void = row(6, redated="void: re-dated 2026-11-01 15:00Z → 2026-11-08 15:00Z")
    text, res = run(tmp_path, monkeypatch, [unpriced, zero, kalshi, nores, noprob, void])
    assert causes(res) == {"no_close": [1, 2], "not_book": [3], "ungraded": [4], "no_probs": [5], "void": [6]}
    assert "no close: match 1" in text and "close not the book close: match 3" in text and "void: match 6" in text


def test_the_closing_files_give_the_desks_final_call_and_their_void(tmp_path, monkeypatch):
    called = row(1, date="2026-11-01T15:00:00")
    moved = row(2, date="2026-11-08T20:00:00")
    write_closing(tmp_path, datetime(2026, 11, 1, 14, 40), [
        {"match_id": 1, "utc_date": "2026-11-01T15:00:00", "home_team": "Home 1", "away_team": "Away 1",
         "desk": {"call": "PASS", "pass_kind": "floor"}},
        {"match_id": 2, "utc_date": "2026-11-08T15:00:00", "home_team": "Home 2", "away_team": "Away 2",
         "desk": {"call": "PASS"}}], fam="SOCCER")
    _, res = run(tmp_path, monkeypatch, [called, moved])
    assert [(m["match_id"], m["call"]) for m in res["members"]] == [(1, "PASS")]
    assert causes(res) == {"void": [2]} and res["left"]["void"][0]["by"] == "the closing files on disk"


def test_the_candidates_arm_is_never_read(tmp_path, monkeypatch):
    class Poison(dict):
        def __getitem__(self, k):
            raise AssertionError("the pl-availability arm was read")
        get = items = keys = values = __iter__ = __len__ = __getitem__
    r = row(1)
    r[RESULT_KEY] = Poison()
    _, res = run(tmp_path, monkeypatch, [r])
    assert [m["match_id"] for m in res["members"]] == [1]


# ---- the database: the sibling's reader, a --db copy opened mode=ro&immutable=1 (716 item 5(a)) -------------------

class _NoSettings:
    """db_world builds its throwaway file and results files; its settings swap is skipped, so the file reads as a copy,
    not the app's configured database."""
    def setattr(self, *a, **k):
        pass


def test_a_copy_is_read_through_the_siblings_reader(tmp_path):
    db = db_world(tmp_path, _NoSettings())
    out = []
    res = ns.report(tmp_path, db=str(db), echo=out.append)
    text = "\n".join(out)
    assert "a copy (mode=ro&immutable=1, no fallback)" in text
    # PL 21's latest prediction (0.25, 0.20, 0.55) at a close of (0.35, 0.25, 0.40): HOME +10.00 at 0.25, a member;
    # PL 23 (0.62, 0.20, 0.18) at (0.50, 0.25, 0.25): AWAY +7, under the line; 22 (#569), 24 (ELC), 25 (July): no row
    assert [m["match_id"] for m in res["members"]] == [21] and causes(res) == {"below": [23]}
    assert not (Path(str(db) + "-wal").exists() or Path(str(db) + "-shm").exists())


def test_a_copy_with_a_sidecar_is_refused_exit_2(tmp_path, capsys):
    db = db_world(tmp_path, _NoSettings())
    Path(str(db) + "-wal").write_bytes(b"")
    assert ns.main(["--db", str(db), "--exports", str(tmp_path)]) == 2
    assert "sidecar" in capsys.readouterr().out


def test_a_missing_copy_is_refused_exit_2_never_created(tmp_path, capsys):
    missing = tmp_path / "absent.db"
    assert ns.main(["--db", str(missing), "--exports", str(tmp_path)]) == 2
    assert not missing.exists() and "REFUSED" in capsys.readouterr().out


def test_the_constants_are_frozen_here():
    assert (ns.P_MAX, ns.GAP_PP, ns.ALLOWANCE, ns.GATE_N, ns.GATE_Z, ns.CONFIRM_N, ns.CELL_GAP_PP) == \
        (0.50, 10.0, 0.03, 30, 1.96, 60, 20.0)
    assert (ns.LOOK_BACK_BEFORE.isoformat(), ns.FORWARD_FROM.isoformat()) == ("2026-12-14T00:00:00",
                                                                             "2026-12-15T00:00:00")
