"""#1182 (ARCHITECT 2026-11-27, addendum 583 item 2(a); ruled 2026-11-28, addendum 590 item 5(a)): THE DESK CLASS.

590 item 5(a), verbatim: "Q1, VENUE: a logged VENUE call with units is a Desk call. The class is a fill matched to a
logged straight or ladder with units, of either engine. 583's "PLAY or LADDER" named what the Desk writes today and is
read so." One derived field, worked out at every read like the book: the port (src/walters/ledger_fills.py desk_call,
fill_class, calls_by_id, classify_fills) and the page (tools/cockpit.html deskCall, fillClass, callsById,
classifyFills). The page's own functions run under node on the same synthetic cases and must give the same class.

Synthetic only: invented teams, tickers and ids; no ledger export is read."""
import json
import shutil
import subprocess

import pytest

from src.walters import ledger_fills as lf
from src.walters.k_receipt import _real_call
from tests.test_cockpit_fill_units import _const, _fn, _html

CALLS = {
    "play": {"id": "c-play", "call_type": "straight", "engine": "model_edge", "units": 1},
    "venue": {"id": "c-venue", "call_type": "straight", "engine": "venue_edge", "units": 0.25},
    "ladder": {"id": "c-ladder", "call_type": "ladder", "engine": "model_edge", "units": 0.5},
    "void": {"id": "c-void", "call_type": "straight", "engine": "model_edge", "units": 1, "void_redated": True},
    "zero": {"id": "c-zero", "call_type": "straight", "engine": "model_edge", "units": 0},
    "none_units": {"id": "c-none", "call_type": "straight", "engine": "model_edge"},
    "quarantine": {"id": "c-quar", "call_type": "quarantine_shadow", "engine": "model_edge", "units": 0.5},
    "value": {"id": "c-value", "call_type": "value_shadow", "engine": "model_edge", "units": 0},
    "parlay_leg": {"id": "c-leg", "call_type": "parlay_leg", "engine": "model_edge", "units": 1},
    "no_type": {"id": "c-notype", "engine": "model_edge", "units": 1},
    "other_engine": {"id": "c-other", "call_type": "straight", "engine": "something_else", "units": 1},
}
DESK_CALLS = {"play", "venue", "ladder", "void", "other_engine"}

BOOKS = ("system_matched", "system_pick_unlogged", "off_book_sports", "fun")


def cases():
    out = []
    for k, c in CALLS.items():
        for b in BOOKS:
            out.append({"name": f"{k}/{b}", "m": {"book": b, "call_id": c["id"]}})
    out += [{"name": "matched, no call id", "m": {"book": "system_matched", "call_id": None}},
            {"name": "matched, unknown id", "m": {"book": "system_matched", "call_id": "nobody"}},
            {"name": "matched, id absent", "m": {"book": "system_matched"}}]
    return out


def py_class(m):
    return lf.fill_class(m, lf.calls_by_id(list(CALLS.values())))


@pytest.mark.parametrize("key", sorted(CALLS))
def test_the_desk_call_is_a_logged_straight_or_ladder_with_units_of_either_engine(key):
    assert lf.desk_call(CALLS[key]) is (key in DESK_CALLS)


@pytest.mark.parametrize("key", sorted(CALLS))
def test_the_k_receipts_real_call_is_the_desk_call(key):
    """One predicate: the K-receipt's eligibility reads the same set the class reads."""
    assert _real_call(CALLS[key]) is lf.desk_call(CALLS[key])


@pytest.mark.parametrize("case", cases(), ids=lambda c: c["name"])
def test_a_fill_is_the_desks_only_when_system_matched_to_a_desk_call(case):
    m = case["m"]
    want = (m.get("book") == "system_matched" and m.get("call_id") is not None
            and any(c["id"] == m["call_id"] for k, c in CALLS.items() if k in DESK_CALLS))
    assert py_class(m) == (lf.DESK if want else lf.OUTSIDE_THE_DESK)


def test_the_first_call_of_an_id_wins():
    first = {"id": "dup", "call_type": "straight", "engine": "model_edge", "units": 1}
    later = {"id": "dup", "call_type": "value_shadow", "engine": "model_edge", "units": 0}
    assert lf.fill_class({"book": "system_matched", "call_id": "dup"}, lf.calls_by_id([first, later])) == lf.DESK
    assert lf.fill_class({"book": "system_matched", "call_id": "dup"}, lf.calls_by_id([later, first])) == \
        lf.OUTSIDE_THE_DESK


def test_the_class_text_never_uses_the_bare_word_outside():
    assert lf.FILL_CLASSES == ("desk", "outside_the_desk")
    assert all(c != "outside" for c in lf.FILL_CLASSES)


def test_classify_fills_derives_the_class_over_any_stored_key():
    """The export stores no class: a stored fill_class is overwritten at the read, as the book is."""
    L = {"calls": [], "fills": [{"ticker": "KXMVESPORTS-26OCT04-ABC", "fill_class": "desk", "book": "system_matched"}]}
    row = lf.classify_fills(L)[0]
    assert row["book"] == "fun" and row["fill_class"] == lf.OUTSIDE_THE_DESK


# ---- the page twin, under node ------------------------------------------------------------------------------------

def _page(tmp_path, body):
    html = _html()
    js = "\n".join([_const(html, "FILL_CLASSES"), _fn(html, "isShadow"), _fn(html, "deskCall"),
                    _fn(html, "fillClass"), _fn(html, "callsById"), body])
    f = tmp_path / "desk_class.js"
    f.write_text(js)
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@needs_node
def test_the_page_and_the_port_give_the_same_class_on_every_case(tmp_path):
    got = _page(tmp_path, "\n".join([
        f"const calls={json.dumps(list(CALLS.values()))}, cs={json.dumps(cases())};",
        "const byId=callsById(calls);",
        "const desk=Object.fromEntries(calls.map(c=>[c.id,deskCall(c)]));",
        "console.log(JSON.stringify({classes:FILL_CLASSES, desk, out:cs.map(c=>[c.name, fillClass(c.m,byId)])}));"]))
    assert got["classes"] == list(lf.FILL_CLASSES)
    assert got["desk"] == {c["id"]: lf.desk_call(c) for c in CALLS.values()}
    assert dict(got["out"]) == {c["name"]: py_class(c["m"]) for c in cases()}


@needs_node
def test_the_page_keeps_the_first_call_of_an_id_too(tmp_path):
    first = {"id": "dup", "call_type": "straight", "engine": "model_edge", "units": 1}
    later = {"id": "dup", "call_type": "value_shadow", "engine": "model_edge", "units": 0}
    got = _page(tmp_path, "\n".join([
        f"const a={json.dumps([first, later])}, b={json.dumps([later, first])};",
        "const m={book:'system_matched',call_id:'dup'};",
        "console.log(JSON.stringify([fillClass(m,callsById(a)), fillClass(m,callsById(b))]));"]))
    assert got == [lf.DESK, lf.OUTSIDE_THE_DESK]


def test_the_page_derives_the_class_in_classify_fills_after_the_book():
    src = _fn(_html(), "classifyFills")
    assert "fill_class:fillClass(m,byId)" in src and "byId=callsById(calls)" in src
    assert src.index("...m,") < src.index("fill_class:")


# ---- executed CLV reads the Desk's fills -----------------------------------------------------------------------------

def _graded(cid, **kw):
    c = {"id": cid, "log_date": "2026-09-27", "sport": "MLB", "game": "New York Yankees @ Boston Red Sox",
         "home": "Boston Red Sox", "away": "New York Yankees", "kickoff": "2026-09-27T17:05:00", "status": "graded",
         "pick": "HOME", "tier": "lean", "engine": "model_edge", "call_type": "straight", "units": 1,
         "close_ref": {"fair": {"HOME": 0.6, "AWAY": 0.4}}}
    c.update(kw)
    return c


FILL = {"id": "f1", "ticker": "KXMLBGAME-26SEP271305NYYBOS-BOS", "side": "yes", "qty": 2, "entry": 0.5,
        "title": "Boston wins — New York Y"}


@pytest.mark.parametrize("kw, counted", [({}, True), ({"engine": "venue_edge", "units": 0.25}, True),
                                         ({"call_type": None}, False)])
def test_executed_clv_reads_the_desks_fills_alone(kw, counted):
    """A system_matched fill counts in executed CLV only where its call is a Desk call. A call with units but no
    straight or ladder type is matched by the matcher (book system_matched) and is not a Desk call: its fill is
    outside the Desk and moves no position (590 item 5(a); the plan's (a) 2)."""
    c = _graded("g1", **kw)
    (f,) = lf.classify_fills({"calls": [c], "fills": [FILL]})
    assert f["book"] == "system_matched"
    assert f["fill_class"] == (lf.DESK if counted else lf.OUTSIDE_THE_DESK)
    pos = lf.executed_positions({"calls": [c], "fills": [FILL]})["pos"]
    assert len(pos) == (1 if counted else 0)
    if counted:
        assert abs(pos[0]["clv"] - (0.6 - 0.5)) < 1e-12


def test_executed_clv_derives_the_class_for_a_row_built_without_it():
    c = _graded("g1", call_type=None)
    rows = [{k: v for k, v in r.items() if k != "fill_class"} for r in lf.classify_fills({"calls": [c],
                                                                                          "fills": [FILL]})]
    assert lf.executed_positions({"calls": [c]}, fills=rows)["pos"] == []
    assert len(lf.executed_positions({"calls": [_graded("g1")]}, fills=rows)["pos"]) == 1


# ---- the two totals, never summed (590 item 5(c)) -------------------------------------------------------------------

def _books_const(html):
    i = html.index("const BOOKS=[")
    return html[i:html.index("]];", i) + 3]


def _fx(book, cls, staked, fees, pre, net, fid):
    return {"id": fid, "book": book, "fill_class": cls, "category": f"{book} cat", "staked": staked, "fees": fees,
            "pnl_pre": pre, "pnl_net": net, "fee_class_open": "taker", "closed": None, "opened": None}


TOTAL_FILLS = [_fx("system_matched", "desk", 10.0, 0.5, 2.0, 1.5, "a"),
               _fx("system_matched", "outside_the_desk", 4.0, 0.2, -1.0, -1.2, "b"),
               _fx("off_book_sports", "outside_the_desk", 3.0, 0.1, 0.5, 0.4, "c"),
               _fx("fun", "outside_the_desk", 1.0, 0.05, -0.5, -0.55, "d")]


def _totals(tmp_path):
    html = _html()
    stubs = ("function classifyFills(L){ return L.fills; }\nfunction exposureHeadline(){ return 'EXPOSURE'; }\n"
             "function fillExposure(){ return null; }\nfunction fillOrderIndex(){ return null; }\n"
             "function exposureHTML(){ return ''; }\nconst rows=[], fileParlays=null;")
    js = "\n".join([_books_const(html), _const(html, "CLASS_TOTALS"), _const(html, "TOTALS_NOTE"),
                    _const(html, "ACCOUNT_SUM_LABEL"), _const(html, "LOT_SALE_SENTENCE"), stubs]
                   + [_fn(html, n) for n in ("esc", "fillAgg", "trailing30", "feeClassSummary", "lotReading",
                                             "lotSoldByExitAlone", "lotCounts", "deskLotLine", "byClass", "realizedLines", "realizedHTML")]
                   + [f"const L={json.dumps({'fills': TOTAL_FILLS})};",
                      "console.log(JSON.stringify({lines:realizedLines(L), html:realizedHTML(L)}));"])
    f = tmp_path / "totals.js"
    f.write_text(js)
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


@needs_node
def test_the_copied_block_prints_two_totals_and_never_the_account(tmp_path):
    got = _totals(tmp_path)
    lines = got["lines"]
    desk = next(ln for ln in lines if ln.startswith("DESK TOTAL"))
    outside = next(ln for ln in lines if ln.startswith("OUTSIDE THE DESK"))
    assert desk.split()[2:4] == ["1", "$10.00"] and outside.split()[3:5] == ["3", "$8.00"]
    assert not any("$18.00" in ln for ln in lines)                 # the account's sum is in no line of the block
    assert not any(ln.startswith("TOTAL") for ln in lines)
    assert "never summed (addendum 590 item 5(c))" in "\n".join(lines)
    for who in ("the Desk", "outside the Desk"):
        assert any(ln.startswith(f"{who}: fees = ") for ln in lines)
        assert any(ln.startswith(f"{who}: trailing 30d: ") for ln in lines)
        assert any(ln.startswith(f"{who}: fee class (open legs, fee vs formula): ") for ln in lines)
    # the book rows stay as built: a system_matched fill outside the Desk is in its book row and in the outside total
    sm = next(ln for ln in lines if ln.startswith("system-matched"))
    assert sm.split()[1:3] == ["2", "$14.00"]


@needs_node
def test_the_card_keeps_one_account_row_labelled_and_splits_its_lines_by_class(tmp_path):
    h = _totals(tmp_path)["html"]
    assert h.count("<td>ACCOUNT SUM (for reconciling with Kalshi&#39;s own statement; no figure of the record)</td>"
                   "<td>4</td><td>$18.00</td>") == 1
    assert "<td>DESK TOTAL</td><td>1</td><td>$10.00</td>" in h
    assert "<td>OUTSIDE THE DESK</td><td>3</td><td>$8.00</td>" in h
    assert "$18.00" in h                                            # only on the labelled account row
    assert h.count("$18.00") == 1
    assert "<td>TOTAL</td>" not in h
    for who in ("the Desk", "outside the Desk"):
        assert f'<div class="summary">{who}: ' in h
        assert f"{who} · Fee class (open legs, fee vs formula — #93): " in h
        assert f"{who} · Trailing 30 days (by close time): " in h


# ---- the K-receipt (590 item 5; 583 item 2(d) as 590 item 5(e)) ---------------------------------------------------

def test_the_k_receipt_reads_the_desks_fills_and_counts_the_classes_and_the_named_calls():
    from datetime import datetime

    from src.walters import k_receipt as K
    lo, hi = datetime(2026, 9, 1), datetime(2026, 10, 30)
    desk_c = _graded("g1")
    odd = _graded("g2", call_type=None, kickoff="2026-09-27T23:05:00")          # units, no type: not a Desk call
    void = _graded("g3", void_redated="re-dated 2026-09-28", kickoff="2026-09-27T17:05:00", pick="AWAY")
    f_desk = dict(FILL, id="f1")
    f_odd = dict(FILL, id="f2", ticker="KXMLBGAME-26SEP271905NYYBOS-BOS")
    L = {"calls": [desk_c, odd, void], "fills": [f_desk, f_odd]}
    rec = K.reconcile(L, lo, hi)
    lg = rec["ledger"]
    assert lg["classes"] == {"desk": 1, "outside_the_desk": 1}
    assert lg["matched_not_desk"] == 1 and lg["system_matched"] == 1
    assert lg["named_calls"] == 1                                   # g1 alone: g2 is not a Desk call
    assert [r["call_id"] for r in rec["rows"] if r["disposition"] == "MATCHED"] == ["g1"]
    txt = "\n".join(K.format_fills(L, lo, hi))
    assert "classes (addendum 590 item 5): the Desk 1 · outside the Desk 1" in txt
    assert ("583 item 2(d), the whole ledger: logged Desk calls (units, not void) that at least one Desk fill "
            "names 1") in txt
    assert "system_matched fills whose call is not a Desk call: 1 (outside the Desk" in txt


def test_the_named_count_leaves_a_void_call_out_and_reads_the_whole_ledger():
    from datetime import datetime

    from src.walters import k_receipt as K
    c = _graded("g1", void_redated="re-dated 2026-09-28")
    L = {"calls": [c], "fills": [FILL]}
    assert lf.classify_fills(L)[0]["fill_class"] == lf.DESK          # 590 names no void rule: still the Desk's fill
    assert K.reconcile(L, datetime(2026, 9, 1), datetime(2026, 10, 30))["ledger"]["named_calls"] == 0
    # outside the window, the call still counts in the whole-ledger line
    L2 = {"calls": [_graded("g1")], "fills": [FILL]}
    assert K.reconcile(L2, datetime(2030, 1, 1), datetime(2030, 2, 1))["ledger"]["named_calls"] == 1


# ---- the early arm (590 item 5(d)) ------------------------------------------------------------------------------------

def _outside_row(i, breach=True, unread=False, cls="outside_the_desk"):
    from tests.test_early_arm import lot
    r = lot(i, breach=breach, unread=unread)
    r.update(arm=None, fill_class=cls, ticker=r["ticker"].rsplit("-", 1)[0] + "-ZZZ")    # same event, not a lot
    return r


def test_the_arm_counts_beside_each_breach_the_games_resting_on_an_outside_fill_alone():
    """The breach stands ("any fill", 283 item 4): game 0's breach rests on an outside fill alone; game 1's on the
    arm's own lot; game 2's on both. The read prints the breach count unchanged, and beside it the one game."""
    from src.walters import early_arm as ea
    from tests.test_early_arm import lot
    rows = [lot(i) for i in range(30)]
    rows.append(_outside_row(0))
    rows[1]["arm_breach"], rows[1]["breach_why"] = True, ea.BREACH_OPENED
    rows[2]["arm_breach"], rows[2]["breach_why"] = True, ea.BREACH_OPENED
    rows.append(_outside_row(2))
    t = ea.arm_table(rows)
    assert t["read"] == ea.READ_BREACH and t["read_blocking"] == 3 and t["breach_games"] == 3
    assert t["breach_games_outside_only"] == 1 and t["read_outside_only"] == 1
    ln = next(x for x in ea.table_lines(t) if x.startswith("THE READ"))
    assert "breach in the thirty: 3 games" in ln
    assert "of these, resting on a fill outside the Desk alone: 1 games (590 item 5(d)" in ln
    assert ln.endswith("no verdict: the continuation is the architect's ruling on the record")
    arm = next(x for x in ea.table_lines(t) if x.startswith("ARM BREACH"))
    assert "games whose breach rests on a fill outside the Desk alone 1, not read 0" in arm


def test_a_desk_fill_outside_the_arm_is_not_an_outside_fill():
    """A Desk fill on the arm's event that is not one of its lots (an ordinary row) is the Desk's, never outside."""
    from src.walters import early_arm as ea
    from tests.test_early_arm import lot
    rows = [lot(i) for i in range(30)] + [_outside_row(0, cls="desk")]
    t = ea.arm_table(rows)
    assert t["breach_games"] == 1 and t["breach_games_outside_only"] == 0 and t["read_outside_only"] == 0


def test_the_held_line_of_a_breach_not_read_carries_the_count_too():
    from src.walters import early_arm as ea
    from tests.test_early_arm import lot
    rows = [lot(i) for i in range(30)] + [_outside_row(0, breach=False, unread=True)]
    t = ea.arm_table(rows)
    assert t["read"] == ea.READ_BREACH_UNREAD and t["read_outside_only"] == 1
    ln = next(x for x in ea.table_lines(t) if x.startswith("THE READ"))
    assert "HELD: breach not read in the thirty: 1 games" in ln and "¢" not in ln
    assert "resting on a fill outside the Desk alone: 1 games" in ln


def test_an_interest_row_is_outside_the_desk():
    from src.walters import early_arm as ea
    L = {"calls": [], "fills": [{"id": "i1", "ticker": "", "title": "Interest", "type": "interest", "pnl_net": 0.01}]}
    rows = ea.attribute(L, None, pages={"by_event": {}}, prematch={"by_event": {}, "untimed": set()})
    interest = [r for r in rows if r.get("kind") == ea.INTEREST_KIND]
    assert len(interest) == 1 and interest[0]["fill_class"] == lf.OUTSIDE_THE_DESK


# ---- the review findings, each pinned ------------------------------------------------------------------------------

def test_qb_hold_a_desk_fill_whose_call_the_row_cannot_identify_is_never_outside_the_desk():
    """Review P1: a Desk fill whose call has no match id (or a kickoff past the drift) is counted apart as untied,
    never as a fill outside the Desk, and never listed."""
    import scripts.qb_hold_receipt as qb
    from tests.test_qb_hold_receipt import BUF_CELLS, _call_1101, _cockpit_entry, _rows_1101
    f = _cockpit_entry(BUF_CELLS)
    c = {k: v for k, v in _call_1101().items() if k != "match_id"}
    L = {"calls": [c], "fills": [f]}
    assert lf.classify_fills(L)[0]["fill_class"] == lf.DESK
    pos = qb.positions(L, _rows_1101())
    assert pos["by_row"] == {} and pos["outside"] == set() and pos["untied"] == {15149}
    pos = qb.positions({"calls": [_call_1101()], "fills": [f]}, _rows_1101())
    assert pos["by_row"] and pos["untied"] == set() and pos["outside"] == set()


def _vs(i, home, away, kickoff, pick="HOME", sport="MLB"):
    return {"id": f"vs{i}", "call_type": "value_shadow", "sport": sport, "home": home, "away": away, "pick": pick,
            "kickoff": kickoff, "log_date": kickoff[:10], "game": f"{away} @ {home}", "units": 0,
            "shadow_units": 0.25, "status": "open"}


def test_value_shadow_one_fill_is_one_game_never_a_series():
    """Review P1: one outside fill on the middle game of a three-game series counts one game, not three."""
    import scripts.value_shadow_receipt as vsr
    L = {"calls": [_vs(1, "Boston Red Sox", "New York Yankees", "2026-09-14T23:05:00"),
                   _vs(2, "Boston Red Sox", "New York Yankees", "2026-09-15T23:05:00"),
                   _vs(3, "Boston Red Sox", "New York Yankees", "2026-09-16T23:05:00")],
         "fills": [{"id": "f", "ticker": "KXMLBGAME-26SEP151905NYYBOS-BOS", "side": "yes", "qty": 2, "entry": 0.5,
                    "title": "Boston wins — New York Y"}]}
    assert vsr.read(L)["games_with_outside_fill"] == 1


def test_value_shadow_two_calls_on_one_game_count_one_game():
    """Review P2: a value side that flips between log days is a second call on the same game: one game."""
    import scripts.value_shadow_receipt as vsr
    a = _vs(1, "Boston Red Sox", "New York Yankees", "2026-09-15T23:05:00", pick="HOME")
    b = dict(_vs(2, "Boston Red Sox", "New York Yankees", "2026-09-15T23:05:00", pick="AWAY"), log_date="2026-09-14")
    L = {"calls": [a, b], "fills": [{"id": "f", "ticker": "KXMLBGAME-26SEP151905NYYBOS-BOS", "side": "yes",
                                     "qty": 2, "entry": 0.5, "title": "Boston wins — New York Y"}]}
    assert vsr.read(L)["games_with_outside_fill"] == 1


def test_the_page_derives_a_missing_class_in_executed_positions_as_the_port_does():
    src = _fn(_html(), "executedPositions")
    assert "FILL_CLASSES.includes(f.fill_class)?f.fill_class:fillClass(f,byId)" in src and "callsById(L.calls)" in src


@needs_node
def test_an_empty_class_prints_n_a_never_a_made_up_zero(tmp_path):
    global TOTAL_FILLS
    keep = TOTAL_FILLS
    try:
        TOTAL_FILLS = [f for f in keep if f["fill_class"] != "desk"]
        lines = _totals(tmp_path)["lines"]
    finally:
        TOTAL_FILLS = keep
    fee = next(ln for ln in lines if ln.startswith("the Desk: fees = "))
    assert fee == "the Desk: fees = n/a (not a loss) · avg fill n/a · fee per $ staked n/a"


def test_the_parity_script_compares_the_class():
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "scripts" / "ledger_fills_parity_verify.py"
    assert '"fill_class")' in p.read_text() and "590 item 5(a)" in p.read_text()


# ---- Codex round 1 on #1188 ----------------------------------------------------------------------------------------

def test_value_shadow_a_date_only_fill_is_one_game_never_a_series():
    """Codex P1: a ticker with no HHMM gives _start_nearest no start: the fill still goes to ONE game (its date's)."""
    import scripts.value_shadow_receipt as vsr
    L = {"calls": [_vs(1, "Boston Red Sox", "New York Yankees", "2026-09-14T23:05:00"),
                   _vs(2, "Boston Red Sox", "New York Yankees", "2026-09-15T23:05:00"),
                   _vs(3, "Boston Red Sox", "New York Yankees", "2026-09-16T23:05:00")],
         "fills": [{"id": "f", "ticker": "KXMLBGAME-26SEP15NYYBOS-BOS", "side": "yes", "qty": 2, "entry": 0.5,
                    "title": "Boston wins — New York Y"}]}
    assert vsr.read(L)["games_with_outside_fill"] == 1
    assert vsr.outside_fill_games(L) == {vsr.game_key(L["calls"][1])}


def test_value_shadow_a_doubleheaders_two_games_stay_two():
    """Codex P2: two games, same teams and date, different kickoffs, each with its own timed fill: two games."""
    import scripts.value_shadow_receipt as vsr
    L = {"calls": [_vs(1, "Boston Red Sox", "New York Yankees", "2026-09-27T17:05:00"),
                   _vs(2, "Boston Red Sox", "New York Yankees", "2026-09-27T23:05:00")],
         "fills": [{"id": "a", "ticker": "KXMLBGAME-26SEP271305NYYBOS-BOS", "side": "yes", "qty": 2, "entry": 0.5,
                    "title": "Boston wins — New York Y"},
                   {"id": "b", "ticker": "KXMLBGAME-26SEP271905NYYBOS-BOS", "side": "yes", "qty": 2, "entry": 0.5,
                    "title": "Boston wins — New York Y"}]}
    assert vsr.read(L)["games_with_outside_fill"] == 2


def test_the_held_line_reads_a_known_desk_breach_on_the_same_game():
    """Codex P2: a game with a known breach on a Desk fill and an unread breach on an outside fill is not "resting on
    an outside fill alone" on the HELD line, as it is not on the breach line."""
    from src.walters import early_arm as ea
    from tests.test_early_arm import lot
    rows = [lot(i) for i in range(30)]
    rows[0]["arm_breach"], rows[0]["breach_why"] = True, ea.BREACH_OPENED         # the arm's own lot: a Desk fill
    rows.append(_outside_row(0, breach=False, unread=True))
    t = ea.arm_table(rows)
    assert t["read"] == ea.READ_BREACH_UNREAD and t["read_outside_only"] == 0
    assert t["breach_games_outside_only"] == 0 and t["breach_unread_games_outside_only"] == 0
