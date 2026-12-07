"""#1192 (ARCHITECT 2026-11-30, addendum 597 item 5; finding from 594 item 4): HOW A LOT CLOSED, read from the fill's own
stored fields, and the line that says it.

597 item 5, verbatim: "(a) THE THREE READINGS STAND AS YOU WRITE THEM: sold, by a close fee above zero or an exit
strictly inside 0 and 1; settled, by an exit of 0 or 1 with a close fee of zero, said as a reading and not as proof; not
established, by a null. The close time is no evidence and is not printed. (b) Q1: YES. THE LINE PRINTS ALL THREE COUNTS,
of the Desk's fills: sold before settlement, settled, not established. Law 4: the third is its own count, never folded.
Under the Desk's total, in the copied block and on the card, with the sentence of 594 item 4(c). (c) Q2, THE EXPOSURE: A
SOLD LOT COMES OUT OF ITS SUMS, and the line says how many came out. A lot that is not established STAYS IN, and the line
says how many: an exposure may be overstated and said so, never understated in silence. The line stays no figure of the
record. (d) ONE PR, the page and its port together, money path, synthetic fills only, no amount anywhere; the browser
scripts' checks with it."

#1214's six readings, ruled by addendum 670 item 1 (ARCHITECT 2026-12-07): R1 values of no shape stay not established and
both printed parentheticals say "a null or unreadable exit or close fee"; R2 a null exit with a close fee above zero reads
sold, as built; R3 the lot line says how many of the sold count rest on the exit alone ("K of them by the exit alone,
which also fits a settlement at a part value"), page and port together, the exposure unchanged; R4 lot_reading and
early_arm._sale each name the other and the difference, _sale unchanged; R5 "of every sport fill past the exclusions";
R6 one row is one close leg, an assumption said in lot_reading's docstring.

The port (src/walters/ledger_fills.py lot_reading, lot_counts, LOT_READINGS) and the page (tools/cockpit.html lotReading,
lotCounts, LOT_READINGS) run on the same synthetic cases and must agree. Synthetic only: invented tickers and ids; no
ledger export is read. The tests count; no test sums money and no amount is asserted."""
import inspect
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src.walters import ledger_fills as lf
from tests import test_1182_desk_class as T82
from tests import test_cockpit_fill_units as U
from tests.test_cockpit_fill_units import _const, _fn, _html

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

# 594 item 4(c), verbatim: the sentence the line carries
SENTENCE_594 = "the unit record reads each of those calls held to settlement while this section reads the sale"

S, T, N = lf.LOT_SOLD, lf.LOT_SETTLED, lf.LOT_NOT_ESTABLISHED
# (name, the fill's stored fields, the reading). A key left out is the pre-split import's absent key (#93).
CASES = [
    ("exit 0, close fee 0", {"exit": 0, "close_fee": 0}, T),
    ("exit 1, close fee 0", {"exit": 1, "close_fee": 0}, T),
    ("exit 1.0, close fee 0.0 (the CSV's floats)", {"exit": 1.0, "close_fee": 0.0}, T),
    ("exit 0.5, close fee 0: an exit strictly inside reads sold whatever the fee", {"exit": 0.5, "close_fee": 0}, S),
    ("exit 0.5, close fee null: the exit alone decides", {"exit": 0.5, "close_fee": None}, S),
    ("exit 0.5, close fee absent", {"exit": 0.5}, S),
    ("exit 0.01, close fee 0", {"exit": 0.01, "close_fee": 0}, S),
    ("exit 0.99, close fee 0", {"exit": 0.99, "close_fee": 0}, S),
    ("exit 1, close fee above zero: the fee alone decides", {"exit": 1, "close_fee": 0.02}, S),
    ("exit 0, close fee above zero", {"exit": 0, "close_fee": 0.02}, S),
    ("exit null, close fee above zero", {"exit": None, "close_fee": 0.02}, S),
    ("exit null, close fee 0: not established", {"exit": None, "close_fee": 0}, N),
    ("exit absent, close fee 0", {"close_fee": 0}, N),
    ("exit 1, close fee null: not established (a pre-split import)", {"exit": 1, "close_fee": None}, N),
    ("exit 1, close fee absent (the pre-split key)", {"exit": 1}, N),
    ("exit 0, close fee absent", {"exit": 0}, N),
    ("both null", {"exit": None, "close_fee": None}, N),
    ("neither key", {}, N),
    ("an exit above 1 is of no shape: not established", {"exit": 1.5, "close_fee": 0}, N),
    ("an exit below 0 is of no shape", {"exit": -0.1, "close_fee": 0}, N),
    ("a negative close fee on an exit of 1 is of no shape", {"exit": 1, "close_fee": -0.01}, N),
    ("an exit stored as a string is no number", {"exit": "0.5", "close_fee": 0}, N),
    ("a boolean is no number", {"exit": True, "close_fee": 0}, N),
    # the close time is no evidence: it moves no reading either way
    ("a close time with no exit and no close fee", {"closed": "2026-09-28T18:00:00-05:00"}, N),
    ("a close time long before the game, exit 1, close fee 0", {"exit": 1, "close_fee": 0,
                                                                "closed": "1999-01-01T00:00:00Z"}, T),
    ("an open time and a close time, exit 0.5", {"exit": 0.5, "close_fee": 0, "opened": "2026-09-27T07:00:00-05:00",
                                                 "closed": "2026-09-27T08:00:00-05:00"}, S),
]


def _page_readings(tmp_path, fills):
    js = "\n".join([_fn(_html(), "lotReading"), f"const F={json.dumps(fills)};",
                    "console.log(JSON.stringify(F.map(lotReading)));"])
    f = tmp_path / "lot_reading.js"
    f.write_text(js)
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


@pytest.mark.parametrize("name,fx,want", CASES, ids=[c[0] for c in CASES])
def test_the_port_reads_each_case(name, fx, want):
    assert lf.lot_reading(fx) == want


@needs_node
def test_the_page_reads_every_case_as_the_port_does(tmp_path):
    got = _page_readings(tmp_path, [fx for _, fx, _ in CASES])
    want = [w for _, _, w in CASES]
    assert got == want == [lf.lot_reading(fx) for _, fx, _ in CASES]


def test_the_three_readings_are_one_table_page_and_port():
    assert lf.LOT_READINGS == ("sold", "settled", "not_established")
    assert _const(_html(), "LOT_READINGS") == 'const LOT_READINGS=["sold","settled","not_established"];'


def test_the_close_time_is_never_read():
    """594 item 4 and 597 item 5(a): the close time is no evidence. Neither reader names it."""
    page = _fn(_html(), "lotReading")
    port = inspect.getsource(lf.lot_reading).split('"""')[-1]       # the body, past its docstring
    for src in (page, port):
        assert "closed" not in src and "opened" not in src


CLASSIFY_LEDGER = {"fills": [
    {"id": "a", "ticker": "KXNFLGAME-96OCT25BUFKC-KC", "side": "yes", "qty": 1, "entry": 0.5, "exit": 0.5,
     "close_fee": 0, "title": ""},
    {"id": "b", "ticker": "KXNFLGAME-96OCT25BUFKC-KC", "side": "yes", "qty": 1, "entry": 0.5, "exit": 1.0,
     "close_fee": 0, "title": ""},
    {"id": "c", "ticker": "KXNFLGAME-96OCT25BUFKC-KC", "side": "yes", "qty": 1, "entry": 0.5, "exit": 1.0,
     "title": ""}]}


def test_classify_fills_carries_the_reading_port():
    assert "lot_reading:lotReading(fx)" in _fn(_html(), "classifyFills")      # the page's source names it too
    rows = lf.classify_fills(CLASSIFY_LEDGER)
    assert [r["lot_reading"] for r in rows] == [S, T, N]


@needs_node
def test_classify_fills_carries_the_reading_page_run_as_the_port(tmp_path):
    """The page's own classifyFills, run under node through #1202's matcher harness, on the same three fills."""
    from tests.test_1202_ticker_order_by_family import _page as matcher_page
    got = matcher_page(tmp_path, f"console.log(JSON.stringify(classifyFills({json.dumps(CLASSIFY_LEDGER)})"
                                 ".map(f=>f.lot_reading)))")
    assert got == [S, T, N] == [r["lot_reading"] for r in lf.classify_fills(CLASSIFY_LEDGER)]


def test_the_parity_script_compares_the_reading():
    p = Path(__file__).resolve().parents[1] / "scripts" / "ledger_fills_parity_verify.py"
    assert '"lot_reading"' in p.read_text() and "597 item 5(a)" in p.read_text()


def test_lot_counts_keeps_every_reading_and_never_folds_the_third():
    fs = [fx for _, fx, _ in CASES]
    c = lf.lot_counts(fs)
    assert set(c) == set(lf.LOT_READINGS) | {lf.LOT_SOLD_BY_EXIT_ALONE}
    assert {w: c[w] for w in lf.LOT_READINGS} == {w: sum(1 for _, _, x in CASES if x == w) for w in lf.LOT_READINGS}
    assert sum(c[w] for w in lf.LOT_READINGS) == len(CASES)          # the sub-count is never a fourth reading
    assert c[lf.LOT_SOLD_BY_EXIT_ALONE] == len(BY_EXIT_ALONE)
    assert lf.lot_counts([]) == {"sold": 0, "settled": 0, "not_established": 0, "sold_by_exit_alone": 0}


# ---- 670 item 1 R3: the sold count's sub-count by the exit alone ------------------------------------------------------

# The CASES that read sold with no close fee above zero: the exit inside 0 and 1 alone decided (a zero, null, absent fee).
BY_EXIT_ALONE = {"exit 0.5, close fee 0: an exit strictly inside reads sold whatever the fee",
                 "exit 0.5, close fee null: the exit alone decides", "exit 0.5, close fee absent", "exit 0.01, close fee 0",
                 "exit 0.99, close fee 0", "an open time and a close time, exit 0.5"}


def test_the_sub_count_reads_only_sold_lots_with_no_fee_above_zero():
    got = {name for name, fx, _ in CASES if lf.lot_sold_by_exit_alone(fx)}
    assert got == BY_EXIT_ALONE
    for name, fx, want in CASES:
        if name in BY_EXIT_ALONE:
            assert want == S
    # a fee above zero decides on its own, whatever the exit: never by the exit alone
    assert not lf.lot_sold_by_exit_alone({"exit": 0.5, "close_fee": 0.01})
    # an unreadable fee does not decide: the exit alone does
    assert lf.lot_sold_by_exit_alone({"exit": 0.5, "close_fee": "0.01"})


@needs_node
def test_the_page_and_the_port_carry_the_sub_count_together(tmp_path):
    html = _html()
    fills = [fx for _, fx, _ in CASES] + [{"exit": 0.5, "close_fee": "0.01"}, {"exit": 0.5, "close_fee": 0.01}]
    js = "\n".join([_fn(html, "lotReading"), _fn(html, "lotSoldByExitAlone"), _fn(html, "lotCounts"),
                    f"const F={json.dumps(fills)};",
                    "console.log(JSON.stringify({each:F.map(lotSoldByExitAlone),counts:lotCounts(F)}));"])
    f = tmp_path / "by_exit.js"
    f.write_text(js)
    got = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert got["each"] == [lf.lot_sold_by_exit_alone(fx) for fx in fills]
    assert got["counts"] == lf.lot_counts(fills)
    assert got["counts"]["sold_by_exit_alone"] == len(BY_EXIT_ALONE) + 1


def test_the_exposure_is_unchanged_by_the_sub_count():
    """670 item 1 R3: "The exposure is unchanged: such a lot is closed either way and leaves the sums." """
    body = _fn(_html(), "fillExposure")
    assert "lotSoldByExitAlone" not in body and "sold_by_exit_alone" not in body
    assert 'if(lr==="sold"){ soldOut++; continue; }' in body


# ---- 670 item 1 R1, R4, R6: the words and the docstrings --------------------------------------------------------------

def test_both_parentheticals_say_null_or_unreadable_and_the_old_words_are_gone():
    html = _html()
    assert "(a null or unreadable exit or close fee: its own count)" in _fn(html, "deskLotLine")
    assert "(a null or unreadable exit or close fee), kept in" in _fn(html, "exposureHeadline")
    assert "a null exit, or a null close fee on an exit of 0 or 1" not in html
    assert "open for the architect's ruling" not in html
    assert "open for the architect's ruling" not in inspect.getsource(lf)


def test_each_reader_of_a_sale_names_the_other_and_the_difference():
    from src.walters import early_arm
    lr, sa = lf.lot_reading.__doc__, early_arm._sale.__doc__
    assert "early_arm._sale" in lr and "lot_reading" in sa
    for doc in (lr, sa):
        assert "670 item 1 R4" in doc and "no close fee above zero" in doc and "no close time" in doc and "infinite" in doc


def _sale_shape(v):
    return {True: "sale", False: "no sale", None: "not read"}[v]


def test_the_readers_differ_only_where_the_docstrings_say():
    """Every shape over a grid of exits and close fees: where lot_reading and _sale disagree on a sale, the case is one
    the two docstrings name (an exit inside 0 and 1 with no close fee above zero; no readable exit, no close fee above
    zero and no close time; an infinite close fee), and each named case occurs."""
    from src.walters import early_arm
    vals = [None, 0, 1, 0.5, 0.02, -0.01, -0.5, 1.5, float("inf"), float("nan"), "x", True]
    seen = set()
    for x in vals:
        for cf in vals:
            for closed in (None, "2026-09-28T18:00:00Z"):
                fx = {"exit": x, "close_fee": cf, "closed": closed}
                lr, sa = lf.lot_reading(fx), early_arm._sale(fx)
                agree = (lr == S and sa is True) or (lr == T and sa is False) or (lr == N and sa is None)
                if agree:
                    continue
                xn, cn = lf._lot_num(x), lf._lot_num(cf)
                fee_above = cn is not None and cn > 0
                case = ("inside" if xn is not None and 0 < xn < 1 and not fee_above else
                        "open" if xn is None and not fee_above and not closed and cf != float("inf") else
                        "infinite" if cf == float("inf") else None)
                assert case, (fx, lr, _sale_shape(sa))
                assert (lr, sa) == {"inside": (S, None), "open": (N, False), "infinite": (N, True)}[case], fx
                seen.add(case)
    assert seen == {"inside", "open", "infinite"}


def test_a_huge_integer_is_no_value_on_the_port_as_on_the_page(tmp_path):
    big = json.loads("{\"exit\": 1" + "0" * 400 + ", \"close_fee\": 0}")
    assert lf.lot_reading(big) == N and not lf.lot_sold_by_exit_alone(big)
    assert lf.lot_sold_by_exit_alone(json.loads("{\"exit\": 0.5, \"close_fee\": 1" + "0" * 400 + "}"))
    assert lf.lot_counts([big])[N] == 1


def test_the_arms_reader_is_not_changed():
    """670 item 1 R4: "early_arm's _sale IS NOT CHANGED". Its body, past the docstring, is the one #1213 found."""
    from src.walters import early_arm
    body = inspect.getsource(early_arm._sale).split('"""')[-1]
    assert body == ("\n    cf, ex = _num(fx.get(\"close_fee\")), _num(fx.get(\"exit\"))\n"
                    "    if cf is not None and cf > 0:\n        return True\n"
                    "    if ex is None and not fx.get(\"closed\"):\n        return False\n"
                    "    if cf is not None and cf == 0 and ex in (0.0, 1.0):\n        return False\n"
                    "    return None\n")


def test_one_row_one_close_leg_is_said_as_an_assumption():
    doc = lf.lot_reading.__doc__
    assert "One row is one close leg" in doc and "assumption" in doc and "670 item 1 R6" in doc


# ---- the line under the Desk's total (597 item 5(b)) -----------------------------------------------------------------

def _fx(cls, fid, **lot):
    return {**T82._fx("system_matched" if cls == "desk" else "off_book_sports", cls, 1.0, 0.01, 0.0, 0.0, fid), **lot}


# The Desk: 2 sold (a fee; an exit inside, the one by the exit alone), 1 settled, 2 not established (no exit; no close
# fee on an exit of 1).
# Outside the Desk: 3 sold and 1 settled, none of them counted by the line.
LOT_FILLS = [_fx("desk", "d1", exit=1.0, close_fee=0.03), _fx("desk", "d2", exit=0.5, close_fee=0),
             _fx("desk", "d3", exit=1.0, close_fee=0), _fx("desk", "d4", exit=None, close_fee=0),
             _fx("desk", "d5", exit=1.0),
             _fx("outside_the_desk", "o1", exit=0.4, close_fee=0.02), _fx("outside_the_desk", "o2", exit=0.6),
             _fx("outside_the_desk", "o3", exit=None, close_fee=0.01), _fx("outside_the_desk", "o4", exit=0, close_fee=0)]


def _want(sold, by_exit, settled, ne):
    return (f"the Desk's fills by how each lot closed: {sold} sold before settlement ({SENTENCE_594}; {by_exit} of them by "
            "the exit alone, which also fits a settlement at a part value) · "
            f"{settled} settled (an exit of 0 or 1 with a close fee of zero: a reading, not proof) · "
            f"{ne} not established (a null or unreadable exit or close fee: its own count) — read from "
            "each fill's exit and close fee, the close time no evidence (addendum 597 item 5; 670 item 1)")


def _with(fills, tmp_path):
    keep = T82.TOTAL_FILLS
    try:
        T82.TOTAL_FILLS = fills
        return T82._totals(tmp_path)
    finally:
        T82.TOTAL_FILLS = keep


def test_the_sentence_is_594s_verbatim():
    assert _const(_html(), "LOT_SALE_SENTENCE") == f'const LOT_SALE_SENTENCE="{SENTENCE_594}";'


@needs_node
def test_the_copied_block_prints_the_line_directly_under_the_desk_total(tmp_path):
    lines = _with(LOT_FILLS, tmp_path)["lines"]
    i = next(i for i, ln in enumerate(lines) if ln.startswith("DESK TOTAL"))
    assert lines[i + 1] == _want(2, 1, 1, 2)
    assert lines[i + 2].startswith("OUTSIDE THE DESK")            # under the Desk's total, never under both
    assert sum(1 for ln in lines if ln.startswith("the Desk's fills by how each lot closed")) == 1
    assert not any(ln.startswith("TOTAL") for ln in lines)


@needs_node
def test_the_card_prints_the_line_in_the_row_under_the_desk_total(tmp_path):
    h = _with(LOT_FILLS, tmp_path)["html"]
    esc = _want(2, 1, 1, 2).replace("'", "&#39;")
    row = f'<tr class="lotline"><td colspan="8" class="note">{esc}</td></tr>'
    assert h.count(row) == 1
    i, j, k = h.index("<td>DESK TOTAL</td>"), h.index(row), h.index("<td>OUTSIDE THE DESK</td>")
    assert i < j < k and h.index("</tr>", i) < j                    # the row right after the DESK TOTAL row
    assert h.count('class="lotline"') == 1


@needs_node
def test_a_desk_with_no_fills_prints_three_zeros_and_outside_sales_are_never_counted(tmp_path):
    lines = _with([f for f in LOT_FILLS if f["fill_class"] != "desk"], tmp_path)["lines"]
    assert _want(0, 0, 0, 0) in lines


@needs_node
def test_the_line_prints_no_amount(tmp_path):
    got = _with(LOT_FILLS, tmp_path)
    line = next(ln for ln in got["lines"] if ln.startswith("the Desk's fills by how each lot closed"))
    assert "$" not in line and not re.search(r"\d\.\d", line)
    # its only numbers are the counts (sold, by the exit alone, settled, not established), the "0 or 1" of its own words
    # and the addenda's citations
    assert re.findall(r"\d+", line) == ["2", "1", "1", "0", "1", "2", "597", "5", "670", "1"]
    card = got["html"][got["html"].index('class="lotline"'):]
    card = card[:card.index("</tr>")]
    assert "$" not in card


def test_the_line_and_its_helpers_hold_no_dollar_sign():
    html = _html()
    for name in ("lotReading", "lotSoldByExitAlone", "lotCounts", "deskLotLine"):
        assert "$" not in _fn(html, name).replace("${", ""), name
    assert "$" not in _const(html, "LOT_SALE_SENTENCE")


# ---- the exposure (597 item 5(c)) ------------------------------------------------------------------------------------

def _lot(f, **kw):
    return {**f, **kw}


# LAD (one game): YES 30 on the home side settled (exit 1, fee 0); YES 10 on it SOLD (a close fee); NO 20 on the away
# side NOT ESTABLISHED (no exit). BOS: its one fill sold by an exit inside (0, 1). KCKC: role undecidable AND sold.
EXPO = [_lot(U._fill(U.LAD, "yes", 30, 0.40), exit=1.0, close_fee=0),
        _lot(U._fill(U.LAD, "yes", 10, 0.50), exit=1.0, close_fee=0.01),
        _lot(U._fill(U.MIL, "no", 20, 0.30)),
        _lot(U._fill(U.BOS, "yes", 3, 0.50), exit=0.62, close_fee=0),
        _lot(U._fill("KXNFLGAME-26SEP28KCKC-KC", "yes", 1, 0.50), exit=0.5, close_fee=0.01)]


@needs_node
def test_a_sold_lot_comes_out_of_the_sums_and_a_lot_not_established_stays_in(tmp_path):
    out = U._run(tmp_path, [], fills=EXPO)
    g = out["games"]
    assert set(g) == {U.G1}                                         # BOS's only fill was sold: no game at all
    lad = g[U.G1]
    oc = {o["outcome"]: o for o in lad["outcomes"]}
    assert lad["fills"] == 2                                        # the sold YES 10 is out
    assert oc["HOME"]["contracts"] == 50 and oc["AWAY"]["contracts"] == 0   # 30 settled + 20 not established, kept
    assert out["summary"]["games"] == 1


@needs_node
def test_the_headline_says_how_many_came_out_and_how_many_stayed_in(tmp_path):
    head = U._run(tmp_path, [], fills=EXPO)["head"]
    assert ("how each lot closed, of every sport fill past the exclusions, the Desk's and outside alike (addendum 597 "
            "item 5(c); 670 item 1 R5): 2 fill(s) sold before settlement, out of the sums · 1 fill(s) not established (a "
            "null or unreadable exit or close fee), kept in: the exposure may be overstated by them · no figure of the "
            "record") in head
    # the role exclusion stays first: the undecidable sold fill counts there, never as a sale
    assert "1 fill(s) excluded (contract role not decided by the ticker)" in head


@needs_node
def test_the_exposure_counts_stand_beside_the_exclusions(tmp_path):
    html = _html()
    body = ("const rows=[]; let fileParlays=null;"
            f"const x=fillExposure({json.dumps({'fills': EXPO})},fillOrderIndex(rows,fileParlays));"
            "console.log(JSON.stringify({soldOut:x.soldOut,notEstablishedIn:x.notEstablishedIn,"
            "excludedRole:x.excludedRole,excludedEvent:x.excludedEvent,excluded:x.excluded}));")
    js = "\n".join([_const(html, "MONTHS"), _const(html, "THREE_WAY_FAMILIES"), _const(html, "TICKER_FIRST_SIDE"),
                    _const(html, "BTRACK_CAP_U"), _const(html, "FILL_UNMATCHED_LABEL"),
                    U._const_block(html, "FILL_KIND_TEXT")] + [_fn(html, n) for n in U.JS_FNS] + [body])
    f = tmp_path / "expo_counts.js"
    f.write_text(js)
    got = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert got == {"soldOut": 2, "notEstablishedIn": 1, "excludedRole": 1, "excludedEvent": 0, "excluded": 1}


@needs_node
def test_an_exposure_of_sold_fills_only_still_prints_its_line(tmp_path):
    only = [_lot(U._fill(U.BOS, "yes", 3, 0.50), exit=0.62, close_fee=0)]
    out = U._run(tmp_path, [], fills=only)
    assert out["games"] == {} and out["html"] != ""
    assert "1 fill(s) sold before settlement, out of the sums · 0 fill(s) not established" in out["html"]


@needs_node
def test_the_exposure_clause_prints_no_amount(tmp_path):
    head = U._run(tmp_path, [], fills=EXPO)["head"]
    clause = head[head.index("how each lot closed"):]
    assert "$" not in clause and not re.search(r"\d\.\d", clause)
