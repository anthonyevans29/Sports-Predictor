"""
Parity receipt for src/walters/ledger_fills.py (the K-track receipt's port of
the Cockpit's fill classification + executed-position CLV, #87, 2026-10-06).

Imports the synthetic Kalshi CSV of scripts/cockpit_fills_verify.py through the
Cockpit's own "Import Kalshi CSV" input, reads the stored ledger back, then runs
the COCKPIT's classifyFills / executedPositions in Chromium and the Python port
on the SAME ledger, field by field: book, call_id, backed_role, backed,
no_on_role, fee class, the lot reading (#1192); per position qty, entry CLV
and fee-adj edge. One call is graded with a close so the CLV path is
exercised. Any difference is a FAIL.
Writes nothing to the repo; no DB. Needs Playwright + Chromium.
Run:  python3 scripts/ledger_fills_parity_verify.py
"""
import functools
import http.server
import os
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cockpit_fills_verify as F  # noqa: E402  (fixture: LEDGER, FILLS, HDR)
from src.walters import ledger_fills as P  # noqa: E402

CHECKS = []


def _fill(fid, ticker, side, title):
    return {"id": fid, "ticker": ticker, "side": side, "qty": 2, "entry": 0.5, "exit": 1.0, "staked": 1.0,
            "fees": 0.04, "open_fee": 0.04, "close_fee": 0, "pnl_pre": 1.0, "pnl_net": 0.96, "title": title}


EXTRA = {"calls": [
    F.call("dh1", "MLB", "Boston Red Sox", "New York Yankees", "HOME", kick="2026-09-27T17:05:00"),   # 13:05 ET
    F.call("dh2", "MLB", "Boston Red Sox", "New York Yankees", "HOME", kick="2026-09-27T23:05:00"),   # 19:05 ET
    F.call("epl", "SOCCER", "Arsenal", "Chelsea", "AWAY", kick="2026-09-27T14:00:00"),
    F.call("lad", "SOCCER", "Everton", "Fulham", "AWAY", ct="ladder", kick="2026-09-27T14:00:00"),
    F.call("tbh", "NFL", "Tampa Bay Buccaneers", "Green Bay Packers", "HOME", kick="2026-10-04T17:00:00"),
    F.call("ng1", "MLB", "Boston Red Sox", "New York Yankees", "AWAY", kick="2026-09-29T17:05:00"),   # 13:05 ET
    F.call("ng2", "MLB", "Boston Red Sox", "New York Yankees", "HOME", kick="2026-09-29T19:45:00"),   # 15:45 ET
    F.call("nyj", "NFL", "Los Angeles Chargers", "New York Jets", "AWAY", kick="2026-10-11T17:00:00"),
    F.call("rev", "MLB", "New York Yankees", "Boston Red Sox", "HOME", kick="2026-10-20T17:05:00"),  # reversed
    F.call("nyj2", "NFL", "Seattle Seahawks", "New York Jets", "AWAY", kick="2026-10-25T17:00:00"),
    F.call("jax", "NFL", "Jacksonville Jaguars", "Tennessee Titans", "HOME", kick="2026-11-01T17:00:00"),
    F.call("unc", "NCAA", "North Carolina Tar Heels", "Georgia Bulldogs", "HOME", kick="2026-11-07T19:00:00"),
    F.call("nyr", "NFL", "New York Giants", "New York Jets", "HOME", kick="2026-11-08T17:00:00"),   # Giants home
    F.call("lg1", "SOCCER", "Everton", "Fulham", "AWAY", ct="ladder", kick="2026-11-14T14:00:00"),
    F.call("lg2", "SOCCER", "Everton", "Fulham", "AWAY", ct="ladder", kick="2026-11-14T14:00:00"),  # tied ladders
    F.call("intl", "INTL", "Scotland", "England", "AWAY", kick="2026-10-10T18:45:00"),  # production INTL call
    F.call("unl", "UNL", "France", "Germany", "HOME", kick="2026-10-13T18:45:00"),
    # #1197 OPTION A (ARCHITECT 2026-11-30, addendum 602 item 3): an AWAY ladder alone; an AWAY ladder logged before an
    # AWAY straight on one game. Synthetic pairings on invented dates (2096), chosen without reading any ledger.
    F.call("lsd", "SOCCER", "Brentford", "Wolverhampton Wanderers", "AWAY", ct="ladder", kick="2096-11-21T15:00:00"),
    F.call("lst", "SOCCER", "Liverpool", "Tottenham Hotspur", "AWAY", ct="ladder", kick="2096-11-22T16:30:00"),
    F.call("sst", "SOCCER", "Liverpool", "Tottenham Hotspur", "AWAY", kick="2096-11-22T16:30:00"),
    # #1202 / 604 item 1(d): the legacy "A vs B Winner?" title read in the family's order (soccer HOME vs AWAY): the
    # right game, and the REVERSED game of the same teams on another day (it fit before the fix, the guard inverted)
    F.call("bha", "SOCCER", "Brighton and Hove Albion", "Wolverhampton Wanderers", "HOME", kick="2096-11-05T15:00:00"),
    F.call("bhr", "SOCCER", "Wolverhampton Wanderers", "Brighton and Hove Albion", "HOME", kick="2096-11-12T15:00:00"),
    # 604 item 1(a): FACUP takes NO ENTRY (no role from the ticker); invented clubs
    F.call("fa", "SOCCER", "Xeno Town", "Yarrow City", "AWAY", kick="2096-01-10T15:00:00"),
    # #1201 (ARCHITECT 2026-12-04, addendum 651 item 2): a LADDER on a DRAW pick names no instrument and is never
    # executed; graded below as the rule closes it (result null, per-side fair kept, q_close null)
    F.call("dld", "SOCCER", "Brentford", "Wolverhampton Wanderers", "DRAW", ct="ladder", kick="2096-11-28T15:00:00"),
], "fills": [
    _fill("x-dh2", "KXMLBGAME-26SEP271905NYYBOS-BOS", "yes", "Boston wins — New York Y"),  # game 2, not game 1
    _fill("x-dh1", "KXMLBGAME-26SEP271305NYYBOS-BOS", "yes", "Boston wins — New York Y"),
    _fill("x-3no", "KXEPLGAME-26SEP27ARSCHE-ARS", "no", "Arsenal wins — Chelsea"),          # NO on ARS: composite
    _fill("x-lad", "KXEPLGAME-26SEP27EVEFUL-EVE", "no", "Everton wins — Fulham"),          # the ladder's NO HOME
    _fill("x-gb", "KXNFLGAME-26OCT04GBTB-GB", "yes", "Green Bay wins — Tampa Bay"),        # side != pick (HOME)
    _fill("x-ng", "KXMLBGAME-26SEP291305NYYBOS-BOS", "yes", "Boston wins — New York Y"),   # game 1 disagrees
    _fill("x-nyg", "KXNFLGAME-26OCT11NYGLAR-NYG", "yes", "New York G wins — Los Angeles R"),  # not Jets–Chargers
    _fill("x-rev", "KXMLBGAME-26OCT201305NYYBOS-BOS", "yes", "Boston wins — New York Yankees"),  # BOS home
    _fill("x-tie", "KXEPLGAME-26SEP27ARSCHE-TIE", "no", "Tie — Arsenal vs Chelsea"),               # NO TIE: composite
    _fill("x-nygs", "KXNFLGAME-26OCT25NYGSEA-NYG", "yes", "New York G wins — Seattle"),           # weak NYG unconfirmed
    _fill("x-jax", "KXNFLGAME-26NOV01TENJAX-JAX", "yes", "Tennessee vs Jacksonville Winner?"),    # legacy title
    _fill("x-unc", "KXNCAAFGAME-26NOV07UGAUNC-UNC", "yes", "Georgia vs North Carolina Winner?"),  # 2 non-prefix codes
    _fill("x-nyj", "KXNFLGAME-26NOV08NYGNYJ-NYJ", "yes", "New York Jets wins — New York Giants"),  # NYJ home: reversed
    _fill("x-lg", "KXEPLGAME-26NOV14EVEFUL-EVE", "no", "Everton wins — Fulham"),           # two tied ladder calls
    _fill("x-intl", "KXUEFANLGAME-26OCT10SCOENG-ENG", "yes", "England wins — Scotland"),  # UEFANL -> INTL call
    _fill("x-unl", "KXUEFANLGAME-26OCT13FRAGER-FRA", "yes", "France wins — Germany"),     # UEFANL -> UNL call
    _fill("x-lsd", "KXEPLGAME-96NOV21BREWOL-WOL", "yes", "Wolverhampton wins"),          # on the ladder's side: outside
    _fill("x-lsn", "KXEPLGAME-96NOV21BREWOL-BRE", "no", "Brentford wins"),              # the ladder's X2: the ladder
    _fill("x-lst", "KXEPLGAME-96NOV22LIVTOT-TOT", "yes", "Tottenham wins"),             # ladder + straight: the straight
    _fill("x-bha", "KXEPLGAME-96NOV05BHAWOL-BHA", "yes", "Brighton vs Wolverhampton Winner?"),  # legacy: the right game
    _fill("x-bhr", "KXEPLGAME-96NOV12BHAWOL-BHA", "yes", "Brighton vs Wolverhampton Winner?"),  # ...never the reversed
    _fill("x-fano", "KXFACUPGAME-96JAN10XXXYYY-XXX", "no", "Xeno Town wins — Yarrow City"),  # FACUP NO: composite
    _fill("x-fay", "KXFACUPGAME-96JAN10XXXYYY-YYY", "yes", "Yarrow City wins"),        # FACUP YES: not resolvable
    # #1201: no fill books to the DRAW ladder: the YES on the draw is kept outside, every NO is a composite
    _fill("x-dyt", "KXEPLGAME-96NOV28BREWOL-TIE", "yes", "Tie"),                       # YES on the draw: outside
    _fill("x-dnt", "KXEPLGAME-96NOV28BREWOL-TIE", "no", "Tie"),                        # NO TIE (1 or 2): composite
    _fill("x-dnh", "KXEPLGAME-96NOV28BREWOL-BRE", "no", "Brentford wins"),            # X2: composite, no AWAY ladder
    _fill("x-dna", "KXEPLGAME-96NOV28BREWOL-WOL", "no", "Wolverhampton wins"),        # 1X: composite, no HOME ladder
    # #1192 (ARCHITECT 2026-11-30, addendum 597 item 5(a)): how each lot closed, from its own exit and close fee. Two
    # Desk fills on the ungraded jax SOLD (a close fee above zero; an exit strictly inside 0 and 1 with no fee), one NOT
    # ESTABLISHED (no exit), one on the ladder's side outside the Desk sold; no graded position moves. Invented figures;
    # the close time is never read.
    dict(_fill("x-sfee", "KXNFLGAME-26NOV01TENJAX-JAX", "yes", "Jacksonville wins — Tennessee"), close_fee=0.02),
    dict(_fill("x-sexit", "KXNFLGAME-26NOV01TENJAX-JAX", "yes", "Jacksonville wins — Tennessee"), exit=0.7),
    dict(_fill("x-nexit", "KXNFLGAME-26NOV01TENJAX-JAX", "yes", "Jacksonville wins — Tennessee"), exit=None),
    dict(_fill("x-osold", "KXEPLGAME-96NOV21BREWOL-WOL", "yes", "Wolverhampton wins"), exit=0.3),
]}
DRAW_LADDER_FILLS = ("x-dyt", "x-dnt", "x-dnh", "x-dna")
DRAW_LADDER_LABEL = "a double chance on a draw pick is 1X or X2, the Desk prices neither: no instrument (addendum 651)"
FIELDS = ("book", "call_id", "backed_role", "backed", "no_on_role", "fee_class_open", "fee_class_close",
          "ambiguous_calls", "fill_class",          # fill_class: ARCHITECT 2026-11-28, addendum 590 item 5(a)
          "no_on", "composite",                     # #1202: the FACUP null-role composite compared field by field
          "lot_reading")                            # #1192: how each lot closed, ARCHITECT 2026-11-30, 597 item 5(a)
# The SOCCER executed positions (602 item 2(e): "the executed CLV's SOCCER line"): a three-way close on the AWAY ladder
# lad (x-lad, a composite NO on HOME: held 1 - fair.HOME), the AWAY ladder lsd (x-lsn, the same) and the AWAY straight
# sst (x-lst, a YES on AWAY: held fair.AWAY), graded beside the NFL c1.
SOCCER_FAIR = {"HOME": 0.40, "AWAY": 0.35, "DRAW": 0.25}
SOCCER_GRADED = ("lad", "lsd", "sst")


def check(label, ok, detail=""):
    CHECKS.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"  — {detail}" if detail else ""))


def main():
    tmp = tempfile.mkdtemp(prefix="ledger-parity-")
    csv_path = os.path.join(tmp, "Kalshi-Fills.csv")
    with open(csv_path, "w") as f:
        f.write(F.HDR + "\n")
        for t, sd, q, en, ex, of, cf, net, pre, title in F.FILLS:
            f.write(f'sub-1,trade,{q:.2f},{t},{sd},{en:.8f},{ex:.8f},{of:.8f},{cf:.8f},{pre:.8f},{net:.8f},'
                    f'2026-09-28T18:00:00-05:00,2026-09-27T07:00:00-05:00,predictions,2026-09-01,"{title}"\n')

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                                          functools.partial(Quiet, directory=os.path.join(ROOT, "tools")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        exe = "/opt/pw-browsers/chromium"
        browser = pw.chromium.launch(**({"executable_path": exe} if os.path.exists(exe) else {}))
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{srv.server_address[1]}/cockpit.html")
        page.evaluate("l => localStorage.setItem('bd_ledger_v1', JSON.stringify(l))", F.LEDGER)
        page.click("#tabLedger")
        page.set_input_files("#kalshiCsvFile", csv_path)
        page.wait_for_function("document.getElementById('ledgerNote').textContent.includes('Kalshi CSV')")
        # each step below writes the stored text and opens the page on it: since #1409 (834 item 1) an open page merges a
        # text written under it into its own copy and collapses the fixture's calls of one key (dh1/dh2, lsd/dld)
        # fill matcher lane (2026-10-06): an MLB doubleheader told apart by the ticker's ET start time, and a
        # three-way NO (composite, two outcomes) that must never match a single-side straight
        page.evaluate("""(x) => { const L = loadLedger(); L.calls.push(...x.calls); L.fills.push(...x.fills);
            localStorage.setItem('bd_ledger_v1', JSON.stringify(L)); }""", EXTRA)
        page.reload()
        # grade c1 (KC home, picked HOME) with a close, so executedPositions has positions
        page.evaluate("""() => { const L = loadLedger();
            const c = L.calls.find(x => x.id === 'c1');
            Object.assign(c, {status: 'graded', result: 'win', graded_date: '2026-09-28',
              close_ref: {version: 'p0-3 v2', q_close: 0.62, fair: {HOME: 0.62, AWAY: 0.38}}});
            localStorage.setItem('bd_ledger_v1', JSON.stringify(L)); }""")
        page.reload()
        # the soccer calls graded with a three-way close (SOCCER_FAIR), so the soccer CLV line is compared too
        page.evaluate("""(x) => { const L = loadLedger();
            for (const id of x.ids) Object.assign(L.calls.find(c => c.id === id), {status: 'graded', result: 'win',
              graded_date: '2096-11-22', close_ref: {version: 'p0-3 v2', fair: x.fair}});
            localStorage.setItem('bd_ledger_v1', JSON.stringify(L)); }""", {"ids": list(SOCCER_GRADED),
                                                                            "fair": SOCCER_FAIR})
        page.reload()
        # #1201 (651 1(b)-(c)): the DRAW ladder closed as the rule closes it: not graded, the per-side fair kept
        page.evaluate("""(x) => { const L = loadLedger();
            Object.assign(L.calls.find(c => c.id === 'dld'), {status: 'graded', result: null, graded_date: '2096-11-28',
              units_returned: null, claim_units_returned: null, no_instrument: x.label, not_graded: 'not graded: ' + x.label,
              close_ref: {version: 'p0-3 v2', q_close: null, fair: x.fair, ref_move_claim: null, ref_move_relog: null,
                          quoted_edge_relog: null, no_instrument: x.label}});
            localStorage.setItem('bd_ledger_v1', JSON.stringify(L)); }""", {"fair": SOCCER_FAIR, "label": DRAW_LADDER_LABEL})
        page.reload()
        L = page.evaluate("loadLedger()")
        js = page.evaluate("classifyFills(loadLedger())")
        jlots = page.evaluate("lotCounts(classifyFills(loadLedger()).filter(f => f.fill_class === 'desk'))")
        jpos = page.evaluate("executedPositions(loadLedger()).pos.map(p => ({id: p.c.id, clv: p.clv, "
                             "fee_adj: p.fee_adj, fee_status: p.fee_status}))")
        browser.close()
    srv.shutdown()
    check("no page errors", not errors, "; ".join(errors))
    py = P.classify_fills(L)
    check(f"same fill count ({len(js)})", len(js) == len(py), f"js {len(js)} py {len(py)}")
    for a, b in zip(js, py):
        diff = {k: (a.get(k), b.get(k)) for k in FIELDS if a.get(k) != b.get(k)}
        check(f"{a.get('ticker')} {a.get('side')} qty {a.get('qty')} → {a.get('book')}"
              + (f" ({a.get('call_id')})" if a.get("call_id") else ""), not diff, str(diff))
    by = {f.get("id"): f for f in py}
    check("doubleheader: the 19:05 ET fill matches game 2 (dh2)", by["x-dh2"].get("call_id") == "dh2"
          and next(f for f in js if f.get("id") == "x-dh2").get("call_id") == "dh2")
    check("doubleheader: the 13:05 ET fill matches game 1 (dh1)", by["x-dh1"].get("call_id") == "dh1")
    check("three-way NO is composite, never system_matched", by["x-3no"].get("book") == "off_book_sports"
          and "composite" in (by["x-3no"].get("category") or ""))
    check("composite NO on HOME matches the AWAY ladder call", by["x-lad"].get("call_id") == "lad"
          and next(f for f in js if f.get("id") == "x-lad").get("call_id") == "lad")
    check("GB/TB: a GB (AWAY) fill never matches a TB (HOME) call (shared 'Bay')",
          by["x-gb"].get("book") == "off_book_sports" and not by["x-gb"].get("call_id")
          and next(f for f in js if f.get("id") == "x-gb").get("book") == "off_book_sports")
    check("the timed game first: a 13:05 fill whose game picked AWAY is never handed to the 15:45 HOME call",
          not by["x-ng"].get("call_id") and not next(f for f in js if f.get("id") == "x-ng").get("call_id"))
    check("same-city codes: a Giants–Rams fill never fits the Jets–Chargers call",
          not by["x-nyg"].get("call_id") and not next(f for f in js if f.get("id") == "x-nyg").get("call_id"))
    check("orientation: a BOS-home fill never fits the reversed NYY-home call",
          not by["x-rev"].get("call_id") and not next(f for f in js if f.get("id") == "x-rev").get("call_id"))
    jsby = {f.get("id"): f for f in js}
    check("NO on a three-way TIE is composite (no_on_role DRAW)", all(
        x["x-tie"].get("composite") and x["x-tie"].get("no_on_role") == "DRAW" for x in (by, jsby)))
    check("a weak NYG code is not confirmed by a strong opponent: no Jets match",
          not by["x-nygs"].get("call_id") and not jsby["x-nygs"].get("call_id"))
    check("legacy 'A vs B Winner?' title with a non-prefix code still matches (opposite code orients)",
          by["x-jax"].get("call_id") == "jax" == jsby["x-jax"].get("call_id"))
    check("legacy AWAY-vs-HOME title orients two non-prefix codes (UGAUNC)",
          by["x-unc"].get("call_id") == "unc" == jsby["x-unc"].get("call_id"))
    check("weak codes are confirmed by their OWN side's title team: the reversed Giants-home call never fits",
          not by["x-nyj"].get("call_id") and not jsby["x-nyj"].get("call_id"))
    check("tied ladder calls are flagged with every candidate, Cockpit and port alike",
          by["x-lg"].get("ambiguous_calls") == ["lg1", "lg2"] == jsby["x-lg"].get("ambiguous_calls"))
    check("Codex on #325: a KXUEFANLGAME fill matches the production INTL call (never the FUN book)",
          by["x-intl"].get("call_id") == "intl" == jsby["x-intl"].get("call_id")
          and by["x-intl"].get("book") == "system_matched" == jsby["x-intl"].get("book"))
    check("...and still matches a UNL call", by["x-unl"].get("call_id") == "unl" == jsby["x-unl"].get("call_id"))
    # #1202 (ARCHITECT 2026-11-30, addendum 602 item 4(b)(i)): the soccer block HOME code first, the US block AWAY first
    check("#1202: a soccer block reads HOME first (EVEFUL-EVE is NO on HOME), the NFL's AWAY first (GBTB-GB AWAY)",
          all(x["x-lad"].get("no_on_role") == "HOME" and x["x-gb"].get("backed_role") == "AWAY" for x in (by, jsby)))
    # #1197 OPTION A (602 item 3): the straight path skips ladder calls, Cockpit and port alike
    check("#1197 A: YES on an AWAY ladder's own side -> off_book_sports, its category, plausible, outside the Desk",
          all((x["x-lsd"].get("book"), x["x-lsd"].get("category"), x["x-lsd"].get("plausible"), x["x-lsd"].get("call_id"),
               x["x-lsd"].get("fill_class")) == ("off_book_sports", P.LADDER_SIDE_STRAIGHT, True, None,
                                                 P.OUTSIDE_THE_DESK) for x in (by, jsby)))
    check("#1197 A: the ladder's own X2 (a composite NO on HOME) still books to the ladder",
          by["x-lsn"].get("call_id") == "lsd" == jsby["x-lsn"].get("call_id"))
    check("#1197 A: a ladder and a straight on one side -> the straight, with no ambiguity flag",
          all(x["x-lst"].get("call_id") == "sst" and not x["x-lst"].get("ambiguous_calls") for x in (by, jsby)))
    check("#1202 / 604 1(d): a legacy soccer title is HOME vs AWAY: the right game matches (bha), the reversed never",
          all((x["x-bha"].get("backed_role"), x["x-bha"].get("call_id")) == ("HOME", "bha")
              and not x["x-bhr"].get("call_id") and x["x-bhr"].get("category") == "no logged call for this game"
              for x in (by, jsby)))
    check("604 1(a): FACUP has no entry: a NO on a team is composite with no role, never a straight on the other",
          all((x["x-fano"].get("composite"), x["x-fano"].get("no_on"), x["x-fano"].get("no_on_role"),
               x["x-fano"].get("backed"), x["x-fano"].get("call_id"), x["x-fano"].get("fill_class"))
              == (True, "Xeno Town", None, None, None, P.OUTSIDE_THE_DESK)
              and str(x["x-fano"].get("category")).startswith("composite contract") for x in (by, jsby)))
    check("604 1(a): a FACUP YES takes no role (null, never guessed): side not resolvable, outside",
          all(x["x-fay"].get("backed_role") is None and x["x-fay"].get("call_id") is None
              and str(x["x-fay"].get("category")).startswith("side not resolvable") for x in (by, jsby)))
    # #1201 (ARCHITECT 2026-12-04, addendum 651 item 2): a YES on the draw is never booked to a DRAW ladder, nor any NO
    check("#1201: no fill books to the DRAW ladder (YES TIE, NO TIE, NO on either side), Cockpit and port alike, "
          "so it is no executed position",
          all(not x[i].get("call_id") and x[i].get("book") == "off_book_sports"
              and x[i].get("fill_class") == P.OUTSIDE_THE_DESK for x in (by, jsby) for i in DRAW_LADDER_FILLS)
          and not any(f.get("call_id") == "dld" for f in js + py))
    check("#1201: the YES on the draw keeps the ladder-side category (#1197 A); each NO is a composite",
          all(x["x-dyt"].get("category") == P.LADDER_SIDE_STRAIGHT and x["x-dyt"].get("backed_role") == "DRAW"
              and all(x[i].get("composite") and str(x[i].get("category")).startswith("composite contract")
                      for i in ("x-dnt", "x-dnh", "x-dna")) for x in (by, jsby)))
    # #1192 (597 item 5(a)/(b)): the three readings per fill (FIELDS above) and the Desk's three counts, page and port
    pby = {f.get("id"): f for f in py}
    check("#1192: x-sfee (a close fee above zero) and x-sexit (an exit inside 0 and 1, no fee) read sold, x-nexit (no "
          "exit) not established, the CSV's fills (exit 0 or 1, fee 0) settled, LEGACY (no close fee key) not "
          "established, page and port alike",
          all((x["x-sfee"]["lot_reading"], x["x-sexit"]["lot_reading"], x["x-nexit"]["lot_reading"],
               x["x-osold"]["lot_reading"], x["legacy-1"]["lot_reading"])
              == (P.LOT_SOLD, P.LOT_SOLD, P.LOT_NOT_ESTABLISHED, P.LOT_SOLD, P.LOT_NOT_ESTABLISHED) for x in (pby, jsby))
          and all(f["lot_reading"] == P.LOT_SETTLED for x in (py, js) for f in x
                  if str(f.get("id", "")).startswith("sub-1")))
    plots = P.lot_counts([f for f in py if f.get("fill_class") == P.DESK])
    check(f"#1192: the Desk's three counts and the sold count's by-exit-alone sub-count, page {jlots} = port {plots}, the "
          "outside sale never counted",
          jlots == plots and plots[P.LOT_SOLD] == 2 and plots[P.LOT_NOT_ESTABLISHED] == 2
          and plots[P.LOT_SOLD_BY_EXIT_ALONE] == 1                 # x-sexit, by the exit alone (670 item 1 R3)
          and all(pby[i]["fill_class"] == P.DESK for i in ("x-sfee", "x-sexit", "x-nexit", "legacy-1"))
          and pby["x-osold"]["fill_class"] == P.OUTSIDE_THE_DESK)
    ppos = P.executed_positions(L)["pos"]
    check(f"executed positions: js {len(jpos)} py {len(ppos)}", len(jpos) == len(ppos) and len(jpos) > 0)
    pmap = {p["c"]["id"]: p for p in ppos}
    for jp in jpos:
        pp = pmap.get(jp["id"])
        ok = pp is not None and abs(pp["clv"] - jp["clv"]) < 1e-12 and pp["fee_status"] == jp["fee_status"] and (
            (pp["fee_adj"] is None and jp["fee_adj"] is None)
            or (pp["fee_adj"] is not None and jp["fee_adj"] is not None and abs(pp["fee_adj"] - jp["fee_adj"]) < 1e-12))
        fa = "—" if jp["fee_adj"] is None else f"{jp['fee_adj'] * 100:+.4f}pp"
        check(f"position {jp['id']}: entry CLV {jp['clv'] * 100:+.4f}pp · fee-adj {fa}",
              ok, "" if ok else f"py {pp and (pp['clv'], pp['fee_adj'], pp['fee_status'])}")
    jm = {p["id"]: p for p in jpos}
    want = {"lad": 1 - SOCCER_FAIR["HOME"] - 0.5, "lsd": 1 - SOCCER_FAIR["HOME"] - 0.5, "sst": SOCCER_FAIR["AWAY"] - 0.5}
    check("#1202 soccer executed CLV: the composite NO on HOME holds 1 - fair.HOME, the AWAY straight fair.AWAY, page "
          "and port alike", all(i in jm and i in pmap and abs(jm[i]["clv"] - w) < 1e-12 and abs(pmap[i]["clv"] - w) < 1e-12
                                for i, w in want.items()), str({i: (jm.get(i, {}).get("clv"), w) for i, w in want.items()}))
    n = sum(CHECKS)
    print(f"\n{n}/{len(CHECKS)} checks passed")
    return 0 if n == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
