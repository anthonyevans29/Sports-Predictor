"""#1186, THE THIN-CLOSE RULE (ARCHITECT 2026-12-04 09:36 ET, addendum 650 item 1, RULED on DEV 2's map 7317160109,
behaviour (iii): "no call on that row, Desk-only, placed LAST"):

- (a) "on a soccer row whose reference is the books, a PLAY or a LADDER becomes PASS when the close's session holds
  fewer than four complete books. It drops the call and holds nothing, as stale_price does, and its kind joins
  NO_CALL_KINDS."
- (b) the count is the complete books (market.bookmaker_count), "never the quoted count. FOUR." PASSCLASS's three
  stands beside it.
- (c) the reason, verbatim: "PASS: N complete bookmaker(s) at the close, fewer than four; no call on a thin reference
  (addendum 650)."
- (d) soccer alone; placed last, it turns a staked call and nothing else.
- (f) its switch OFF in base_v11, the golden unmoved, its own desk_meta flag, its rescore verdict and counter.
- (g) the architect turns it on by an addendum: the switch shipped off (#1261).
- THE SWITCH IS ON (ARCHITECT 2026-12-23, addendum 765 item 1(d) and (e), and 766 item 1, the operator's yes): "The
  switch's line on; the files' flag reading on; the golden and the rule's tests as the switch needs them." The shipped
  default is pinned to turn a thin PLAY and LADDER; the rule's own pins keep the `on` fixture so each arm is explicit,
  and a test of the Desk before the rule holds the switch off itself (thin_close_rule_off). A page as published before
  the tag is built under thin_close_rule_off (765 item 1(f): "The page as published stands").

Synthetic rows only (tests/test_1102_stale_price_rule.py's shapes, with invented counts). No database, no network.
"""
import ast
import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from src.walters import desk_policy as dp
from tests.test_1102_stale_price_rule import (ABSENT, BEFORE, NOW, desks, floor_pass, mlb_play, nfl_books, row,
                                              soccer_ladder, soccer_play)
from tests.test_1102_stale_price_rule import annotate as _annotate

REASON = ("PASS: {} complete bookmaker(s) at the close, fewer than four; no call on a thin reference "
          "(addendum 650).")


@pytest.fixture
def on(monkeypatch):
    """The rule with its switch on, as addenda 765 item 1(d) and 766 turned it (the shipped switch is on; the fixture
    keeps the arm explicit)."""
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", True)


def books(r, n, quoted=ABSENT):
    """The row with its close's complete-books count set to `n` (and the quoted count, when given)."""
    r = json.loads(json.dumps(r))
    r["market"]["bookmaker_count"] = n
    if quoted is not ABSENT:
        r["market"]["bookmaker_count_quoted"] = quoted
    return r


def annotate(rows, sport="soccer"):
    return _annotate(rows, sport, ABSENT)     # no run start: the stale-price rule is off for the file (532 Q3)


def one(r, sport="soccer"):
    doc = annotate([r], sport)
    return doc["predictions"][0]["desk"], doc


def thin(d, n):
    return (d["call"], d["units"], d["cls"], d["pass_kind"], d["tags"], d["reasons"], d["reason"]) == (
        "PASS", 0, "pass", "thin_close", ["thin_close"], [REASON.format(n)], REASON.format(n))


# =========================================================================================== the shipped switch ==

def test_the_switch_is_on_and_turns_a_thin_close():
    """765 item 1(e): "The switch's line on; the files' flag reading on". The switch's line is {"on": True}: with no
    fixture, a PLAY and a LADDER on one, two and three books are PASS thin_close with the ruled reason, on four and nine
    they call as before, and every file says true."""
    tree = ast.parse(Path(dp.__file__).read_text())
    line = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) ==
                "THIN_CLOSE_RULE")
    assert ast.literal_eval(line.value) == {"on": True} and dp.THIN_CLOSE_RULE == {"on": True}
    for few in (1, 2, 3):
        doc = annotate([books(soccer_play(), few), books(soccer_ladder(), few)])
        assert all(thin(d, few) for d in desks(doc).values())
        assert doc["desk_meta"]["thin_close_rule"] is True
    for enough in (4, 9):
        doc = annotate([books(soccer_play(), enough), books(soccer_ladder(), enough)])
        assert [d["call"] for d in desks(doc).values()] == ["PLAY", "LADDER"]
        assert doc["desk_meta"]["thin_close_rule"] is True


def test_held_off_the_desk_is_the_desk_before_the_rule():
    """thin_close_rule_off() is the Desk before the rule (the comparison arm): a PLAY and a LADDER on none, one, two
    and three books call exactly as on nine, the file says false, and the switch is on again after it."""
    with dp.thin_close_rule_off():
        for few in (0, 1, 2, 3):
            rows = [books(soccer_play(), few), books(soccer_ladder(), few)]
            doc = annotate(rows)
            assert [d["call"] for d in desks(doc).values()] == ["PLAY", "LADDER"]
            assert desks(doc) == desks(annotate([books(soccer_play(), 9), books(soccer_ladder(), 9)]))
            assert doc["desk_meta"]["thin_close_rule"] is False
    assert dp.THIN_CLOSE_RULE == {"on": True}


def test_the_constants_as_ruled():
    assert dp.THIN_CLOSE_KIND == "thin_close" and dp.THIN_CLOSE_KIND in dp.NO_CALL_KINDS
    assert dp.THIN_CLOSE_REASON.format(2) == REASON.format(2)                                     # 650 item 1(c)
    assert dp.THIN_CLOSE == {"minBooks": 4, "sports": ("SOCCER",)}                                # 650 item 1(b), (d)
    assert dp.PASSCLASS["minBooks"] == 3                                  # "PASSCLASS's three stays what it is"
    assert dp.NO_CALL_KINDS.index(dp.THIN_CLOSE_KIND) == dp.NO_CALL_KINDS.index(dp.STALE_PRICE_KIND) + 1


# ============================================================================================ the rule, turned on ==

@pytest.mark.parametrize("few", [1, 2, 3])
def test_a_soccer_play_or_ladder_on_fewer_than_four_books_is_pass_thin_close(on, few):
    """650 item 1(a), (c): PASS by _no_call with the ruled reason naming the count; it holds nothing."""
    p, _ = one(books(soccer_play(), few))
    lad, _ = one(books(soccer_ladder(), few))
    for d in (p, lad):
        assert thin(d, few)
        assert d["exec"] is None and d["order"] is None and d["value_shadow"] is None and d["shadow_units"] == 0
        assert "ladder_exec" not in d and d["edge_pp"] is None and d["reference"] == "books"
        assert not {"kalshi_only_hold", "market_only_hold", "kickoff_clock"} & set(d)


@pytest.mark.parametrize("enough", [4, 5, 9])
def test_four_or_more_books_is_unchanged(on, enough):
    """"FOUR": four complete books is not fewer than four. The call is the switch-off call byte for byte."""
    rows = [books(soccer_play(), enough), books(soccer_ladder(), enough)]
    got = desks(annotate(rows))
    with dp.thin_close_rule_off():
        assert got == desks(annotate(rows))
    assert [d["call"] for d in got.values()] == ["PLAY", "LADDER"]


def test_the_count_is_the_complete_books_never_the_quoted(on):
    """650 item 1(b): "never the quoted count". Two complete of nine quoted turns; nine complete of two quoted (a shape
    the export never writes) does not."""
    d, _ = one(books(soccer_play(), 2, quoted=9))
    assert thin(d, 2)
    d, _ = one(books(soccer_play(), 9, quoted=2))
    assert d["call"] == "PLAY"


@pytest.mark.parametrize("odd", [None, ABSENT, "2", 2.0, True, [2]])
def test_a_count_that_is_not_a_whole_number_is_not_read_as_thin(on, odd):
    """As PASSCLASS reads it: an absent, null or non-integer count is never a thin close (an older or hand-made file).
    The call is the switch-off call."""
    r = soccer_play()
    if odd is ABSENT:
        r["market"].pop("bookmaker_count")
    else:
        r["market"]["bookmaker_count"] = odd
    d, _ = one(r)
    with dp.thin_close_rule_off():
        assert d == one(r)[0]
    assert d["call"] == "PLAY"
    assert dp.thin_close_count({"books": odd if odd is not ABSENT else None}) is None


def test_a_pass_keeps_its_own_kind(on):
    """650 item 1(d): "a floor, a no-reference or a shadow PASS keeps its own kind." A soccer floor PASS on three books
    stays floor; on two it stays PASSCLASS's noref relabel; a soccer no-call PASS (both injury lists empty, addendum
    503) on one book keeps its own kind and reason. (A soccer row is never a quarantine shadow: POLICY's qNever is
    False for SOCCER.) Each is the switch-off desk block byte for byte."""
    fl = row(4, "Floortown", 0.47, fair_h=0.46, fair_d=0.27, draw=0.26, comp="PL", series="KXEPLGAME",
             bid=0.44, ask=0.45)
    empty = books(soccer_play(9), 1)
    empty["input_quality"] = {"injuries": {"home": {"count": 0, "synced_at": None},
                                           "away": {"count": 0, "synced_at": None}}}
    cases = [books(fl, 3), books(fl, 2), empty]
    got = [one(r)[0] for r in cases]
    with dp.thin_close_rule_off():
        assert got == [one(r)[0] for r in cases]
    assert (got[0]["call"], got[0]["pass_kind"]) == ("PASS", "floor")
    assert (got[1]["call"], got[1]["pass_kind"]) == ("PASS", "noref")
    assert "books 2 < 3 → thin reference" in got[1]["reason"]
    assert (got[2]["call"], got[2]["pass_kind"]) == ("PASS", dp.INJURIES_BOTH_EMPTY_KIND)


# addendum 744 item 2: an MLB row is this test's staked vehicle; the MLB rule off, as main ran it
@pytest.mark.usefixtures("mlb_market_only_off")
def test_another_sport_is_never_turned(on):
    """650 item 1(d): "Not MLB (K1 stands as it is) and not the NFL (market-only)." An MLB PLAY on one book stays a
    PLAY; an NFL row on one book stays PASS market_only; the same rows read as soccer would turn (the guard is the
    sport, not the row)."""
    m, _ = one(books(mlb_play(), 1), "mlb")
    assert m["call"] == "PLAY"
    n, _ = one(books(nfl_books(), 1), "nfl")
    assert (n["call"], n["pass_kind"]) == ("PASS", dp.NFL_MARKET_ONLY_KIND)
    with dp.nfl_market_only_rule_off():
        n2, _ = one(books(nfl_books(), 1), "nfl")
    assert n2["call"] == "PLAY"
    for sport in ("INTL", "MLB", "NFL", "NHL"):
        assert dp.thin_close({"sport": sport, "books": 1, "mkt": 0.5}, {"call": "PLAY"}) == {"call": "PLAY"}


def test_a_call_on_the_kalshi_only_reference_is_not_turned(on):
    """"whose reference is the books": the rule reads the call's own reference (kalOnly), as desk_block writes it."""
    r = {"sport": "SOCCER", "books": 1, "mkt": 0.5}
    c = {"call": "PLAY", "kalOnly": True}
    assert dp.thin_close(r, c) is c
    assert dp.thin_close(r, {"call": "PLAY", "kalOnly": False})["passKind"] == "thin_close"


def test_it_is_last_so_a_row_both_stale_and_thin_keeps_stale_price(on, monkeypatch):
    """Placed LAST (650 item 1): the stale-price rule turns the row first, and a PASS is never turned again."""
    from tests.test_1102_stale_price_rule import F1
    monkeypatch.setitem(dp.STALE_PRICE_RULE, "on", True)
    d = _annotate([books(soccer_play(books=BEFORE), 2)], "soccer", F1)["predictions"][0]["desk"]
    assert d["pass_kind"] == dp.STALE_PRICE_KIND
    d = _annotate([books(soccer_play(), 2)], "soccer", F1)["predictions"][0]["desk"]
    assert thin(d, 2)


def test_a_turned_row_leaves_the_parlay_legs(on):
    a = annotate([books(soccer_play(), 1)])
    b = annotate([books(soccer_play(), 9)])
    assert dp.parlays_doc([("a.json", a)], now=NOW)["live_legs"] == 0
    assert dp.parlays_doc([("b.json", b)], now=NOW)["live_legs"] == 1


def test_the_export_files_say_the_switch(on):
    keys = list(annotate([soccer_play()])["desk_meta"])
    assert keys.index("thin_close_rule") == keys.index("stale_price_rule") + 1
    assert annotate([soccer_play()])["desk_meta"]["thin_close_rule"] is True
    with dp.thin_close_rule_off():
        assert annotate([soccer_play()])["desk_meta"]["thin_close_rule"] is False
    assert "thin_close_rule" not in dp.parlays_doc([("a", annotate([soccer_play()]))], now=NOW)["desk_meta"]


# =========================================================================================== base_v11 and golden ==

def test_base_v11_holds_the_switch_off_and_restores_it(on):
    with dp.base_v11():
        assert dp.THIN_CLOSE_RULE["on"] is False
        d, doc = one(books(soccer_play(), 1))
    assert d["call"] == "PLAY" and doc["desk_meta"]["thin_close_rule"] is False
    assert dp.THIN_CLOSE_RULE["on"] is True
    with dp.addendum_off():                         # desk-rescore's before side holds the rule as it is
        assert dp.THIN_CLOSE_RULE["on"] is True
    with dp.thin_close_rule_off():
        assert dp.THIN_CLOSE_RULE["on"] is False
    assert dp.THIN_CLOSE_RULE["on"] is True


def test_the_desk_golden_holds_with_the_switch_on_and_off(monkeypatch):
    """650 item 1(f): "the golden unmoved"; 765 item 1(e): "the golden [...] as the switch needs" it. The battery runs
    under base_v11, which holds the switch off, so the golden holds with the switch on as shipped and held off alike."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import desk_battery as b
    with dp.thin_close_rule_off():
        assert all(n > 0 and not bad for _, n, bad in b.check_against_golden())
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", True)
    assert all(n > 0 and not bad for _, n, bad in b.check_against_golden())


# ========================================================================================== rescore and counter ==

def _published(r, sport="soccer"):
    with dp.thin_close_rule_off():         # a page as published before the tag turned the rule on (765 item 1(f))
        doc = annotate([r], sport)
    assert doc["predictions"][0]["desk"]["call"] == "PLAY"
    return doc


def test_rescore_names_a_published_play_the_rule_now_passes(monkeypatch):
    doc = _published(books(soccer_play(), 2))
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", True)
    rows = dp.rescore(doc)
    assert [x["verdict"] for x in rows] == ["thin close"]
    assert rows[0]["addendum_call"] == "PASS" and rows[0]["pass_reason"] == REASON.format(2)
    assert rows[0]["exec_cost"] is None and rows[0]["addendum_units"] == 0
    assert [x["verdict"] for x in dp.rescore(_published(books(soccer_play(), 4)))] == ["unchanged"]


def test_desk_rescore_counts_thin_close_apart(monkeypatch, tmp_path):
    import cli
    doc = _published(books(soccer_play(), 1))
    doc["predictions"].append(_published(books(soccer_play(2), 9))["predictions"][0])
    f = tmp_path / "closing.json"
    f.write_text(json.dumps(doc))
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", True)
    out = tmp_path / "r.md"
    r = CliRunner().invoke(cli.cli, ["desk-rescore", str(f), "--out", str(out)])
    assert r.exit_code == 0, r.output
    assert "2 PLAY(s) re-scored · 0 would have been halved under #87 v1.1 rule 3" in r.output
    assert ("1 soccer PLAY(s) now PASS on a thin close (fewer than four complete bookmakers at the close; addendum 650 "
            "item 1) — not counted as halved") in r.output
    hit = [ln for ln in r.output.splitlines() if ln.endswith("· THIN CLOSE")]
    assert len(hit) == 1 and "exec — (no executable quote)" in hit[0]
    assert out.read_text().count("THIN CLOSE") == 1


def test_desk_rescore_with_the_switch_off_prints_no_thin_close_line(monkeypatch, tmp_path):
    import cli
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", False)          # the switch held off in the rescoring process
    f = tmp_path / "closing.json"
    f.write_text(json.dumps(_published(books(soccer_play(), 1))))
    r = CliRunner().invoke(cli.cli, ["desk-rescore", str(f), "--out", str(tmp_path / "r.md")])
    assert r.exit_code == 0, r.output
    assert "thin close" not in r.output and "THIN CLOSE" not in r.output


def _published_pair(n):
    with dp.thin_close_rule_off():                  # the file as published, before an addendum turns the rule on
        doc = annotate([books(soccer_play(), n), books(soccer_ladder(), n)])
    assert [p["desk"]["call"] for p in doc["predictions"]] == ["PLAY", "LADDER"]
    return doc


def test_rescore_counts_a_published_ladder_the_rule_turns_and_no_other_ladder(monkeypatch):
    """650 item 1(g) reads "how many published calls it turns", and the rule turns a LADDER (item 1(a)). A published
    LADDER is re-scored only where the current Desk turns it PASS thin_close; with the switch off, or on four books,
    the receipt reads the published PLAYs alone, as since #87."""
    with dp.thin_close_rule_off():                                                               # switch off
        assert [x.get("published_call") for x in dp.rescore(_published_pair(2))] == ["PLAY"]
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", True)
    rows = dp.rescore(_published_pair(2))
    assert [(x["published_call"], x["verdict"], x["addendum_call"]) for x in rows] == [
        ("PLAY", "thin close", "PASS"), ("LADDER", "thin close", "PASS")]
    assert rows[1]["pass_reason"] == REASON.format(2) and rows[1]["addendum_units"] == 0
    assert [(x["published_call"], x["verdict"]) for x in dp.rescore(_published_pair(4))] == [("PLAY", "unchanged")]


def test_desk_rescore_names_a_turned_ladder_apart_from_the_plays(monkeypatch, tmp_path):
    import cli
    f = tmp_path / "closing.json"
    f.write_text(json.dumps(_published_pair(3)))
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", True)
    r = CliRunner().invoke(cli.cli, ["desk-rescore", str(f), "--out", str(tmp_path / "r.md")])
    assert r.exit_code == 0, r.output
    assert "· 1 PLAY(s) · 1 LADDER(s) the thin close now turns · unit basis" in r.output
    assert "1 PLAY(s) re-scored · 0 would have been halved under #87 v1.1 rule 3" in r.output
    assert ("1 soccer PLAY(s) now PASS on a thin close (fewer than four complete bookmakers at the close; addendum 650 "
            "item 1) — not counted as halved") in r.output
    assert ("1 soccer LADDER(s) now PASS on a thin close (addendum 650 item 1(a)); a published LADDER is re-scored "
            "only for this rule, and is not among the PLAY(s) re-scored") in r.output
    lad = [ln for ln in r.output.splitlines() if "· LADDER published" in ln]
    assert len(lad) == 1 and lad[0].endswith("→ PASS · THIN CLOSE")
