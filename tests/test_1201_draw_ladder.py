"""#1201 — A LADDER ON A DRAW PICK HAS NO INSTRUMENT (ARCHITECT 2026-12-04, addendum 651, ruling B).

"for a LADDER whose pick is DRAW the page stores no figure and no result, null and labelled" (651 item 1). Pinned here
on the page's own functions, cut by name and run under node as tests/test_cockpit_fill_units.py cuts them, and on the
port (src/walters/ledger_fills.py) beside them:
- 1(a) THE WRITER: model_p and market_p null with the label; an AWAY ladder is unchanged (pick + DRAW);
- 1(b) THE CLOSE: the block and its per-side fair kept; q_close and the reference moves null and labelled;
- 1(c) THE GRADE: "not graded", result and both returns null; the call still closes (status "graded") and is never
  graded again;
- 1(d) THE READERS: out of the fair-odds P&L (before the kickoff audit's tally), the early line and the reference
  movement, counted on a line of its own; a DRAW ladder stored before the rule (its doubled figures, a result) reads as
  not graded and is never rewritten;
- item 2: never executed (Execute now and a recorded fill refused), and no fill (a YES on the draw, NO on the draw, NO
  on either side) ever books to a DRAW ladder, page and port alike; the executed-position CLV agrees on both.
Synthetic only (invented clubs, 2096 dates): no DB, no data/, no ledger of the operator's.
"""
import copy
import json
import shutil
import subprocess

import pytest

from src.walters import ledger_fills as P
from tests.test_1202_ticker_order_by_family import MATCHER_FNS, _family_sports_block
from tests.test_cockpit_fill_units import _const, _fn, _html

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

LABEL = "a double chance on a draw pick is 1X or X2, the Desk prices neither: no instrument (addendum 651)"

CAPTURE_FNS = ("utcMs", "localDate", "kickedOff", "asOfMs", "fileQuar", "rowQuar", "isQuarShadow", "baseCall",
               "isDrawLadder", "snapshotCalls", "stampTiming")
RELOG_FNS = ("utcMs", "localDate", "isPlaceholderKickoff", "redatedLabel", "isDrawLadder", "stampTiming", "callKey",
             "parlaySig", "instKey", "pushedLeg", "movedLeg", "reopened", "ticketSettled", "ledgerTicketsAgain", "upsertCalls")
GRADE_FNS = ("utcMs", "localDate", "kickedOff", "isPlaceholderKickoff", "redatedLabel", "voidCounts", "pushedLeg",
             "ticketSettled", "legResult", "settleReturn", "isShadow", "isDrawLadder", "drawLadderCount", "clvBlock", "closeMoves", "gradeReturns", "ticketReturns",
             "execP", "gradeLedger", "auditCall", "settledBets", "agg", "earlyMarkerLine", "clvLines",
             "ledgerSummary", "gradedCount", "postseasonGraded", "intlGraded", "valueShadowGraded", "kalshiOnlyGraded",
             "pressedBet", "fillPlan", "recordFill", "executeEarly")


def _run(tmp_path, fns, prelude, body, name):
    html = _html()
    js = "\n".join([_const(html, "DRAW_LADDER_LABEL")] + prelude + [_fn(html, n) for n in fns] + [body])
    f = tmp_path / name
    f.write_text(js)
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


def test_the_label_is_the_rulings_words():
    """651 1(a): "a double chance on a draw pick is 1X or X2, the Desk prices neither, no instrument"."""
    assert _const(_html(), "DRAW_LADDER_LABEL") == f'const DRAW_LADDER_LABEL="{LABEL}";'


# ---- 1(a) THE WRITER ------------------------------------------------------------------------------------------------

def _row(home, away, pick, probs, fair):
    return {"sport": "SOCCER", "home": home, "away": away, "utc": "2096-12-05T17:30:00", "threeWay": True,
            "pick": pick, "prob": probs[pick], "mkt": fair[pick], "probsAll": probs, "fairAll": fair, "tier": "lean"}


@needs_node
def test_the_writer_stores_a_draw_ladders_figures_null_and_labelled_and_leaves_an_away_ladder_as_it_was(tmp_path):
    fair = {"HOME": 0.33, "DRAW": 0.30, "AWAY": 0.37}
    calls = [
        {"r": _row("Bravo Hawks", "Alpha Owls", "AWAY", {"HOME": 0.20, "DRAW": 0.28, "AWAY": 0.52}, fair),
         "call": "LADDER", "units": 0.5, "tags": ["ladder"], "mktRef": 0.37},
        {"r": _row("Delta Rams", "Echo Elks", "DRAW", {"HOME": 0.24, "DRAW": 0.52, "AWAY": 0.24}, fair),
         "call": "LADDER", "units": 0.5, "tags": ["ladder"], "mktRef": 0.30},
    ]
    prelude = [
        "let deskCalls=[], deskParlays=[], deskVenue=[], deskValue=[], fileParlays=null, lastCapture={};",
        "const VALUE={units:0.25}, VENUE={units:0.25,staleGapPP:8};",
        # a ladder never reads a Kalshi cost: a lookup reaching these fails the test
        "const boom=()=>{throw new Error('exec lookup reached')}; const execCostFor=boom, makerCostFor=boom, joinBidFor=boom;",
    ]
    for opts in ("{}", "{auto:true}"):        # the Log button and the auto-claim, both through snapshotCalls
        out = _run(tmp_path, CAPTURE_FNS, prelude,
                   f"deskCalls={json.dumps(calls)};"
                   f"const out=snapshotCalls(Date.parse('2096-12-04T00:00:00Z'),{opts}).map(c=>stampTiming(c,c,true));"
                   "console.log(JSON.stringify(out));", "capture_1201.js")
        away, draw = out
        assert (away["pick"], away["call_type"]) == ("AWAY", "ladder")
        assert (round(away["model_p"], 4), round(away["market_p"], 4)) == (0.80, 0.67)       # pick + DRAW, unchanged
        assert "no_instrument" not in away
        assert (draw["pick"], draw["call_type"], draw["units"]) == ("DRAW", "ladder", 0.5)
        assert draw["model_p"] is None and draw["market_p"] is None
        assert draw["no_instrument"] == LABEL
        assert draw["claim_market_p"] is None and draw["claim_model_p"] is None and draw["exec_market_p"] is None
        assert draw["reprices"] == [{"at": draw["reprices"][0]["at"], "market_p": None, "model_p": None}]
        assert draw["kalshi_exec_cost"] is None and draw["claim_exec_cost"] is None


@needs_node
def test_a_same_day_relog_whose_pick_leaves_draw_drops_the_label(tmp_path):
    """The call key has no pick, so a same-day re-log of a ladder on one game merges into the stored row: a pick that
    leaves DRAW leaves no no_instrument label behind on a ladder that has an instrument (the frozen claim is older
    than this rule and is named for the architect, not changed here)."""
    base = {"log_date": "2096-12-04", "sport": "SOCCER", "game": "Echo Elks @ Delta Rams", "home": "Delta Rams",
            "away": "Echo Elks", "kickoff": "2096-12-05T17:30:00", "engine": "model_edge", "call_type": "ladder",
            "status": "open", "units": 0.5}
    draw = {**base, "pick": "DRAW", "model_p": None, "market_p": None, "no_instrument": LABEL,
            "captured_at": "2096-12-04T10:00:00Z"}
    away = {**base, "pick": "AWAY", "model_p": 0.80, "market_p": 0.67, "captured_at": "2096-12-04T12:00:00Z"}
    out = _run(tmp_path, RELOG_FNS, ['const REDATED_DRIFT_MS=3600000, PLACEHOLDER_LABEL="void: placeholder kickoff";'],
               f"const L={{calls:[]}}; upsertCalls(L,[{json.dumps(draw)}],{{relog:true}});"
               f"const first=JSON.parse(JSON.stringify(L.calls[0]));"
               f"upsertCalls(L,[{json.dumps(away)}],{{relog:true}});"
               "console.log(JSON.stringify({first,n:L.calls.length,after:L.calls[0]}));", "relog_1201.js")
    assert out["first"]["no_instrument"] == LABEL
    assert out["n"] == 1 and out["after"]["pick"] == "AWAY" and "no_instrument" not in out["after"]
    assert out["after"]["market_p"] == 0.67


# ---- 1(b) to 1(d): THE CLOSE, THE GRADE, THE READERS -----------------------------------------------------------------

CLOSE = {"fair": {"HOME": 0.31, "DRAW": 0.33, "AWAY": 0.36}, "at": "2096-12-05T17:00:00Z", "source": "books"}


def _ladder(cid, pick, mp, kp, **kw):
    c = {"id": cid, "log_date": "2096-12-04", "sport": "SOCCER", "game": f"A{cid} @ H{cid}", "home": "H" + cid,
         "away": "A" + cid, "kickoff": "2096-12-05T17:30:00", "three_way": True, "status": "open", "pick": pick,
         "tier": "lean", "engine": "model_edge", "call_type": "ladder", "units": 0.5, "model_p": mp, "market_p": kp,
         "claim_at": "2096-12-04T10:00:00Z", "claim_market_p": kp, "claim_model_p": mp,
         "executed_at": "2096-12-05T16:00:00Z", "exec_mode": "close_default", "exec_market_p": kp,
         "rules": ["ladder: big away/draw edge → DC"]}
    c.update(kw)
    return c


# a DRAW ladder stored before the rule: its doubled figures, graded "win" at the doubled price, its doubled close
STORED = _ladder("oldDraw", "DRAW", 1.04, 0.60, status="graded", result="win", graded_date="2096-11-28",
                 units_returned=0.8333, claim_units_returned=0.8333, exec_mode="operator_early",
                 early_inputs={"edge_pp": 44.0, "below_marker": False},
                 close_ref={"version": "p0-3 v2", "q_close": 0.66, "fair": {"HOME": 0.31, "DRAW": 0.33, "AWAY": 0.36},
                            "ref_move_claim": 0.06, "ref_move_relog": 0.06, "quoted_edge_relog": None})

GRADE_PRELUDE = [
    'const REDATED_DRIFT_MS=3600000, PLACEHOLDER_LABEL="void: placeholder kickoff";',
    'const CLOSE_REF_V="p0-3 v2", TZ_FLAG="post-kickoff (tz bug)", LEG_FLAG="leg not a play (#183)";',
    "const EARLY_MARKER_PP=8, EARLY_REVIEW_N=50, POLICY_VERSION='v1.2';",
    "let lastAudit={};",
    "const findOutcome=(c,outs)=>outs.find(o=>o.game===c.game)||null, idMismatch=()=>false;",
    "const executedPositions=()=>({pos:[],unpriced:0,fee_missing:0,fee_combined:0});",
    "const dedupeNote=()=>'';",
    # each series printed as its label, its count and its values (the page's statistics are not under test here)
    "const seriesStats=(label,pts)=>`${label}: n ${pts.length} [${pts.map(p=>p.v).join(',')}]`;",
]


def _grade(tmp_path, calls, outs, extra=""):
    body = (f"let L={json.dumps({'calls': calls})}; const outs={json.dumps(outs)};"
            "const loadLedger=()=>L, saveLedger=()=>({});"
            "const before=JSON.stringify(L.calls.find(c=>c.id==='oldDraw')||null);"
            "const n=gradeLedger(L,outs); const after=JSON.stringify(L.calls.find(c=>c.id==='oldDraw')||null);"
            "const bets=settledBets(L), audit={...lastAudit};"
            f"{extra}"
            "console.log(JSON.stringify({n,calls:L.calls,bets,audit,stored_untouched:before===after,"
            "early:earlyMarkerLine(),clv:clvLines(L),count:drawLadderCount(L),summary:ledgerSummary(),"
            "ps:postseasonGraded(),regrade:gradeLedger(L,outs),extra:typeof X==='undefined'?null:X}));")
    return _run(tmp_path, GRADE_FNS, GRADE_PRELUDE, body, "grade_1201.js")


@needs_node
def test_the_close_keeps_its_fair_and_the_grade_is_not_graded_and_the_call_closes(tmp_path):
    calls = [_ladder("awayLad", "AWAY", 0.80, 0.67), _ladder("drawLad", "DRAW", None, None, no_instrument=LABEL)]
    outs = [{"game": c["game"], "winner": "DRAW", "date": "2096-12-05", "close": CLOSE} for c in calls]
    out = _grade(tmp_path, calls, outs)
    by = {c["id"]: c for c in out["calls"]}
    away, draw = by["awayLad"], by["drawLad"]
    # the AWAY ladder grades as before: a draw wins the X2 at its own price; q_close = AWAY + DRAW
    assert away["result"] == "win" and away["units_returned"] == round(0.5 / 0.67, 4)
    assert away["close_ref"]["q_close"] == 0.69
    # 1(b): the block and its per-side fair kept; q_close and the moves null, labelled
    cr = draw["close_ref"]
    assert cr["fair"] == {"HOME": 0.31, "AWAY": 0.36, "DRAW": 0.33}
    assert (cr["q_close"], cr["ref_move_claim"], cr["ref_move_relog"], cr["quoted_edge_relog"]) == (None,) * 4
    assert cr["no_instrument"] == LABEL and cr["close_at"] == CLOSE["at"] and cr["version"] == "p0-3 v2"
    # 1(c): not graded, both returns null, labelled; the call still closes on the lifecycle
    assert draw["result"] is None and draw["units_returned"] is None and draw["claim_units_returned"] is None
    assert draw["status"] == "graded" and draw["graded_date"]
    assert draw["not_graded"] == "not graded: " + LABEL and draw["no_instrument"] == LABEL
    assert out["n"] == 1                       # the intake's "graded" count is the AWAY ladder's alone
    assert out["regrade"] == 0                 # a second intake grades neither again
    # 1(d): the P&L holds the AWAY ladder alone; the audit tally never saw the DRAW ladder
    assert [b["call_type"] for b in out["bets"]] == ["ladder"] and out["bets"][0]["returned"] == away["units_returned"]
    assert out["audit"] == {"flagged": 0, "fallback": 0, "excluded": 0, "legNotPlay": 0}
    assert out["count"].startswith("1 (1 closed, not graded · 0 open — " + LABEL)


@needs_node
def test_a_close_with_no_fair_still_gives_no_block(tmp_path):
    calls = [_ladder("drawLad", "DRAW", None, None)]
    outs = [{"game": calls[0]["game"], "winner": "HOME", "date": "2096-12-05"}]
    draw = _grade(tmp_path, calls, outs)["calls"][0]
    assert "close_ref" not in draw and draw["status"] == "graded" and draw["result"] is None


@needs_node
def test_a_draw_ladder_stored_before_the_rule_reads_as_not_graded_and_is_never_rewritten(tmp_path):
    calls = [_ladder("awayLad", "AWAY", 0.80, 0.67), copy.deepcopy(STORED)]
    outs = [{"game": c["game"], "winner": "DRAW", "date": "2096-12-05", "close": CLOSE} for c in calls]
    out = _grade(tmp_path, calls, outs)
    assert out["stored_untouched"] is True                       # 651 1(d): no stored row is rewritten
    old = next(c for c in out["calls"] if c["id"] == "oldDraw")
    assert (old["result"], old["units_returned"], old["close_ref"]["q_close"]) == ("win", 0.8333, 0.66)
    # out of the fair-odds P&L, the timing lines' input and the audit tally
    assert len(out["bets"]) == 1 and out["bets"][0]["call_type"] == "ladder" and out["bets"][0]["returned"] != 0.8333
    assert out["audit"]["flagged"] == 0
    # out of the early line (an early-executed position), and of the reference movement and its count
    assert out["early"].startswith("Early executions: 0 position(s)")
    count = next(x for x in out["clv"] if "graded call(s) with a close" in x)
    assert count.strip().startswith("1 graded call(s) with a close")
    ref = sorted(x for x in out["clv"] if "ref → close" in x)
    assert ref == ["claim ref → close: n 1 [0.02]", "re-log ref → close: n 1 [0.02]"]   # the AWAY ladder's alone
    # its own line counts it; the graded counters and the per-rule summary leave it out
    assert out["count"].startswith("1 (1 closed, not graded · 0 open")
    assert out["summary"]["graded_per_rule"] == {"ladder: big away/draw edge → DC": 1}       # the AWAY ladder alone


@needs_node
def test_a_stored_draw_ladder_the_kickoff_audit_would_flag_never_reaches_its_tally(tmp_path):
    """The skip comes BEFORE the kickoff audit's tally: a stored DRAW ladder executed after its true kickoff (the audit
    would flag it) leaves the audit counts at zero; the AWAY ladder is the P&L's one bet."""
    old = copy.deepcopy(STORED)
    old["executed_at"] = "2096-12-05T18:00:00Z"                 # after the 17:30 kickoff
    calls = [_ladder("awayLad", "AWAY", 0.80, 0.67), old]
    outs = [{"game": c["game"], "winner": "DRAW", "date": "2096-12-05", "close": CLOSE} for c in calls]
    out = _grade(tmp_path, calls, outs, "const X=auditCall(L.calls.find(c=>c.id==='oldDraw')).flagged;")
    assert out["extra"] is True                                  # the audit does flag it...
    assert out["audit"] == {"flagged": 0, "fallback": 0, "excluded": 0, "legNotPlay": 0}   # ...but never tallies it
    assert [b["call_type"] for b in out["bets"]] == ["ladder"] and len(out["bets"]) == 1


@needs_node
def test_a_void_draw_ladder_is_counted_in_the_void_line_not_the_draw_ladder_line(tmp_path):
    """A DRAW ladder whose game moved more than the hour is void (addendum 106 item 4): it stays in the void count."""
    calls = [_ladder("drawLad", "DRAW", None, None, no_instrument=LABEL)]
    outs = [{"game": calls[0]["game"], "winner": "DRAW", "date": "2096-12-07T17:30:00", "close": CLOSE}]
    out = _grade(tmp_path, calls, outs, "const X=voidCounts(L);")
    assert out["calls"][0]["status"] == "void" and out["calls"][0]["void_redated"].startswith("void: re-dated")
    assert out["count"].startswith("0 (0 closed, not graded · 0 open")
    assert out["extra"] == "re-dated 1 · placeholder kickoff 0"


@needs_node
def test_the_postseason_counter_leaves_a_stored_draw_ladder_out(tmp_path):
    old = copy.deepcopy(STORED)
    old["stage"] = "postseason"
    away = _ladder("awayLad", "AWAY", 0.80, 0.67, stage="postseason", status="graded", result="win")
    assert _grade(tmp_path, [old, away], [])["ps"] == 1


@needs_node
def test_a_draw_ladder_is_never_executed_nor_filled_here(tmp_path):
    """651 item 2: no instrument, no order, no Desk position: Execute now and a recorded fill are refused."""
    open_draw = _ladder("drawLad", "DRAW", None, None, kickoff="2096-12-05T17:30:00", exec_mode=None,
                        executed_at=None)
    extra = ("Date.now=()=>Date.parse('2096-12-01T00:00:00Z');"
             "const X={exec:executeEarly('drawLad'),fill:recordFill('drawLad','limit','0.40'),"
             "after:L.calls.find(c=>c.id==='drawLad')};")
    out = _grade(tmp_path, [open_draw], [], extra)
    x = out["extra"]
    assert x["exec"] == f"Nothing to execute: {LABEL}."
    assert x["fill"].startswith(f"Nothing to record: {LABEL}")
    assert x["after"]["exec_mode"] is None and "order_type" not in x["after"] and "early_inputs" not in x["after"]
    assert out["count"].startswith("1 (0 closed, not graded · 1 open")


def test_the_page_lists_the_count_line_and_guards_the_open_list():
    html = _html()
    assert "`DRAW ladders: ${drawLadderCount(L)}`," in html                      # pnlBlock, after the Void line
    assert "· DRAW ladders ${drawLadderCount(L)} ·" in html                                   # the results intake note
    assert "const canExec=!early&&!isShadow(c)&&!dl&&!kickedOff(" in html        # no Execute now
    # the ledger's policy version is unchanged by the rule; the Desk module and its golden are pinned by
    # tests/test_desk_golden.py, which this change leaves green (651 1(e))
    assert 'POLICY_VERSION="v1.2";' in html


# ---- item 2: NO FILL BOOKS TO A DRAW LADDER, PAGE AND PORT ------------------------------------------------------------

def _call(cid, home, away, pick, ct="straight", **kw):
    c = {"id": cid, "log_date": "2096-10-12", "sport": "SOCCER", "home": home, "away": away,
         "kickoff": "2096-10-12T14:00:00", "pick": pick, "tier": "lean", "engine": "model_edge", "call_type": ct,
         "units": 0.5}
    c.update(kw)
    return c


def _fill(fid, ticker, side, title):
    return {"id": fid, "ticker": ticker, "side": side, "qty": 2, "entry": 0.30, "title": title, "open_fee": 0.02}


GRADED = {"status": "graded", "result": None, "graded_date": "2096-10-12", "no_instrument": LABEL,
          "not_graded": "not graded: " + LABEL, "units_returned": None, "claim_units_returned": None,
          "close_ref": {"version": "p0-3 v2", "q_close": None, "fair": {"HOME": 0.31, "DRAW": 0.33, "AWAY": 0.36},
                        "ref_move_claim": None, "ref_move_relog": None, "quoted_edge_relog": None,
                        "no_instrument": LABEL}}
FILLS = lambda code: [   # noqa: E731
    _fill(f"{code}-yt", f"KXEPLGAME-96OCT12{code}-TIE", "yes", "Tie"),
    _fill(f"{code}-nt", f"KXEPLGAME-96OCT12{code}-TIE", "no", "Tie"),
    _fill(f"{code}-nh", f"KXEPLGAME-96OCT12{code}-{code[:3]}", "no", "Home wins"),
    _fill(f"{code}-na", f"KXEPLGAME-96OCT12{code}-{code[3:]}", "no", "Away wins"),
]
# (i) a DRAW ladder alone, graded as the rule closes it; (ii) a DRAW ladder beside a DRAW straight on the same game
LEDGER = {"calls": [
    _call("d-lad", "Brentford", "Wolverhampton Wanderers", "DRAW", "ladder", **GRADED),
    _call("d2-lad", "Fulham", "Everton", "DRAW", "ladder", **GRADED),
    _call("d2-st", "Fulham", "Everton", "DRAW", **{**GRADED, "no_instrument": None, "not_graded": None,
                                                    "result": "win", "units_returned": 1.515}),
], "fills": FILLS("BREWOL") + FILLS("FULEVE")}
for _f in LEDGER["fills"]:
    _f["title"] = {"BRE": "Brentford wins", "WOL": "Wolverhampton wins", "FUL": "Fulham wins",
                   "EVE": "Everton wins"}.get(_f["ticker"].rsplit("-", 1)[1], _f["title"])

FIELDS = ("book", "call_id", "backed_role", "no_on_role", "composite", "category", "plausible", "fill_class")


def _norm(f):
    return {k: f.get(k) if f.get(k) not in (False, None, []) else None for k in FIELDS}


def test_the_port_books_no_fill_to_a_draw_ladder():
    by = {f["id"]: f for f in P.classify_fills(LEDGER)}
    assert not any(f.get("call_id") in ("d-lad", "d2-lad") for f in by.values())
    # (i) alone: the YES on the draw is kept outside under its own category; every NO is a composite, never the ladder
    assert (by["BREWOL-yt"]["book"], by["BREWOL-yt"]["category"], by["BREWOL-yt"]["fill_class"]) == \
        ("off_book_sports", P.LADDER_SIDE_STRAIGHT, P.OUTSIDE_THE_DESK)
    for i in ("BREWOL-nt", "BREWOL-nh", "BREWOL-na"):
        assert (by[i]["book"], by[i].get("call_id"), by[i]["fill_class"]) == \
            ("off_book_sports", None, P.OUTSIDE_THE_DESK), i
    assert by["BREWOL-nt"]["no_on_role"] == "DRAW" and by["BREWOL-nt"]["composite"]
    # (ii) beside a DRAW straight: the YES on the draw is the straight's (602 item 3(b)), never the ladder's
    assert (by["FULEVE-yt"]["book"], by["FULEVE-yt"]["call_id"]) == ("system_matched", "d2-st")
    # the executed-position CLV: the straight's fill priced from the per-side fair the rule keeps; no ladder position
    pos = P.executed_positions(LEDGER)["pos"]
    assert [p["c"]["id"] for p in pos] == ["d2-st"] and round(pos[0]["clv"], 4) == round(0.33 - 0.30, 4)


@needs_node
def test_the_page_books_every_fill_and_every_executed_position_as_the_port_does(tmp_path):
    html = _html()
    js = "\n".join([_family_sports_block(html), _const(html, "MONTHS"), _const(html, "TICKER_FIRST_SIDE"),
                    _const(html, "LADDER_SIDE_STRAIGHT"), _const(html, "THREE_WAY_FAMILIES"),
                    _const(html, "FUN_SPORTS"), _const(html, "FILL_CLASSES"),
                    "function fillFeeClass(){ return {}; } function mveClass(){ return {book:'fun'}; }",
                    "function deskPicks(){ return []; }"]
                   + [_fn(html, n) for n in MATCHER_FNS + ("heldContractFair", "executedPositions")]
                   + [f"const L={json.dumps(LEDGER)};"
                      "const x=executedPositions(L);"
                      "console.log(JSON.stringify({fills:classifyFills(L),"
                      "pos:x.pos.map(p=>({id:p.c.id,clv:+p.clv.toFixed(4)})),unpriced:x.unpriced}));"])
    f = tmp_path / "parity_1201.js"
    f.write_text(js)
    js_out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    py = P.classify_fills(LEDGER)
    assert [_norm(f) for f in js_out["fills"]] == [_norm(f) for f in py]
    assert not any(f.get("call_id") in ("d-lad", "d2-lad") for f in js_out["fills"])
    px = P.executed_positions(LEDGER)
    assert js_out["pos"] == [{"id": p["c"]["id"], "clv": round(p["clv"], 4)} for p in px["pos"]]
    assert js_out["unpriced"] == px["unpriced"] == 0
