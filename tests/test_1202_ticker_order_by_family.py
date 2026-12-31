"""#1202 — THE TEAM BLOCK's ORDER, READ BY FAMILY (ARCHITECT 2026-11-30, addendum 602 item 4(b)), and #1197 OPTION A
(602 item 3). The ruling, verbatim (602 item 4(b)(i)): "the order of the team block is read BY FAMILY: the three-way
families home first, the others away first. Each family's order is pinned by a test that reads real tickers from the
repository's own trimmed provider answers under tests/fixtures (law 1); if those hold no ticker of a family, say so on
the Issue and I give you the count from the mirror. A family with no entry takes no role from the ticker: null, never
guessed."

What this file pins, the port (src/walters/ledger_fills.py) and its page twin (tools/cockpit.html, its own functions run
under node, cut as tests/test_cockpit_fill_units.py cuts them) together:
- the order table: one entry per FAMILY_SPORTS family but FACUP (no entry, 604 item 1(a)), written below as a literal
  from the receipts, page == port;
- NFL and MLB on the REAL tickers of tests/fixtures (the only two families the fixtures hold, reported on #1202);
- the three-way families and the other US families on SYNTHETIC tickers, citing the architect's mirror receipt
  (602 item 2(b)); MIRROR_RECEIPT below is the place for the counts he gives;
- a family with no entry (FACUP among them): no role and no codes, its block fits no game, and a NO on a team of a
  three-way family with no entry is composite, never flipped onto the other team as a straight;
- the legacy "A vs B Winner?" title, bound in the family's order (604 item 1(d)), on kalshi_epl.txt's real events
  (604 item 1(c): the title's order is the ticker's) and on a US case beside them;
- the matcher, page against port, on synthetic ledgers of both orders and of #1197's cases.
Synthetic only: no DB, no data/, no ledger of the operator's.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src.walters import ledger_fills as P
from tests.test_cockpit_fill_units import _const, _fn, _html

FIXTURES = Path(__file__).parent / "fixtures"

# THE MIRROR's RECEIPT (ARCHITECT 2026-11-30, addendum 602 item 2(b)), verbatim: "home first in the Premier League 11 of
# 11, the Championship 16 of 16, Serie A 16 of 16, La Liga 6 of 6, the Bundesliga 3 of 3, the Nations League 4 of 4 and
# the Champions League 3 of 3; away first in the NFL 19 of 19, college football 63 of 63, the NHL 51 of 51 and the NBA
# 78 of 78. No event reads the other way in either group." Keyed here by the ticker family the matcher reads: (events
# in the family's order, events counted). The Championship, Serie A, La Liga, the Bundesliga and the NBA parse as
# non_sport (no FAMILY_SPORTS entry), so no role reader reaches them.
# >>> THE MIRROR COUNTS (#1202): given by the architect for the families the fixtures hold no ticker of (ARCHITECT
# >>> 2026-11-30, addendum 604 item 1(a), verbatim): "HOME FIRST in the Premier League 11 of 11, the Champions League 3
# >>> of 3 and the Nations League 4 of 4; AWAY FIRST in the NHL 51 of 51 and college football 63 of 63. THE FA CUP: the
# >>> mirror holds no event of it, so it takes NO ENTRY and no role from the ticker (null), until a receipt reads its
# >>> order." A count for FACUP, when a receipt reads one, goes here and its entry into the order table with it.
# The NFL rests on 602 item 2(b)'s 19 of 19 (the fixtures give its real block shapes, no home/away truth); MLB alone is
# pinned to a fixture's stored sides (tests/fixtures/kalshi_476's README), below.
MIRROR_RECEIPT = {"EPL": (11, 11), "UCL": (3, 3), "UEFANL": (4, 4), "FACUP": None,
                  "NFL": (19, 19), "NCAAF": (63, 63), "NHL": (51, 51), "MLB": None}
# THE ORDER, written as a literal from the receipts above (never derived from the code's own sets): the side of the
# block's FIRST code. FACUP has no entry.
EXPECTED_FIRST_SIDE = {"EPL": "HOME", "UCL": "HOME", "UEFANL": "HOME",
                       "NFL": "AWAY", "NCAAF": "AWAY", "NHL": "AWAY", "MLB": "AWAY"}


def _js_table(html, name):
    m = re.search(r"^const " + name + r"=(\{.*?\});", html, re.M)
    assert m, name
    return json.loads(re.sub(r"([A-Z0-9_]+):", r'"\1":', m.group(1)))


def _family_sports_block(html):
    i = html.index("const FAMILY_SPORTS=")
    return html[i:html.index("};", i) + 2]


MATCHER_FNS = ("normTeam", "dayDiff", "isShadow", "parseTicker", "etOffsetMs", "etToUtcIso", "titleTeams", "titleParse",
               "codeFits", "blockSides", "tickerRole", "resolveSide", "titleBySide", "codesFit", "tokPrefixSubset",
               "tokOverlap", "sameTeam", "tokSubset", "titleFitsStrict", "contractOriented", "gameFits", "startNearest",
               "matchFill", "sideFields", "deskCall", "fillClass", "lotReading", "callsById", "classifyFills")


def _page(tmp_path, body):
    """The page's matcher (its own source, cut by name) under node; `body` prints one JSON value."""
    html = _html()
    js = "\n".join([_family_sports_block(html), _const(html, "MONTHS"), _const(html, "TICKER_FIRST_SIDE"),
                    _const(html, "LADDER_SIDE_STRAIGHT"), _const(html, "THREE_WAY_FAMILIES"),
                    _const(html, "FUN_SPORTS"), _const(html, "FILL_CLASSES"),
                    "function fillFeeClass(){ return {}; } function mveClass(){ return {book:'fun'}; }",
                    "function deskPicks(){ return []; }"]
                   + [_fn(html, n) for n in MATCHER_FNS] + [body])
    f = tmp_path / "matcher_1202.js"
    f.write_text(js)
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


# ---- the table ----------------------------------------------------------------------------------------------------

def test_the_order_table_is_the_receipted_literal_home_first_only_in_three_way_families_facup_absent():
    assert P.TICKER_FIRST_SIDE == EXPECTED_FIRST_SIDE
    assert "FACUP" not in P.TICKER_FIRST_SIDE and P.block_sides("FACUP") is None     # 604 item 1(a): NO ENTRY
    assert set(P.TICKER_FIRST_SIDE) == set(P.FAMILY_SPORTS) - {"FACUP"}
    assert {f for f, s in P.TICKER_FIRST_SIDE.items() if s == "HOME"} <= P.THREE_WAY_FAMILIES
    assert {f for f, s in P.TICKER_FIRST_SIDE.items() if s == "HOME"} == P.THREE_WAY_FAMILIES - {"FACUP"}
    assert {f for f, s in P.TICKER_FIRST_SIDE.items() if s == "AWAY"} == set(P.FAMILY_SPORTS) - P.THREE_WAY_FAMILIES
    assert set(MIRROR_RECEIPT) == set(P.FAMILY_SPORTS)
    assert MIRROR_RECEIPT["FACUP"] is None           # the gap, named: no count, so no entry (604 item 1(a))


def test_the_page_carries_the_same_table_and_the_same_ladder_category():
    html = _html()
    assert _js_table(html, "TICKER_FIRST_SIDE") == P.TICKER_FIRST_SIDE
    assert _const(html, "LADDER_SIDE_STRAIGHT") == f'const LADDER_SIDE_STRAIGHT="{P.LADDER_SIDE_STRAIGHT}";'


# ---- the real tickers (NFL, MLB) ----------------------------------------------------------------------------------

def _fixture_legs():
    """Every market of the fixtures whose ticker is a game leg: (ticker, yes_sub_title), distinct."""
    legs = {}
    for p in sorted(FIXTURES.rglob("*.json")):
        doc = json.loads(p.read_text())
        for m in (doc.get("markets") or []) if isinstance(doc, dict) else []:
            t = m.get("ticker") or ""
            if re.match(r"^KX[A-Z]+GAME-.+-[A-Z0-9]+$", t) and m.get("yes_sub_title"):
                legs.setdefault(t, m["yes_sub_title"])
    return legs


def test_the_fixtures_real_nfl_and_mlb_legs_read_their_first_code_as_the_away_side():
    """602 item 4(b)(i)'s pin on the repository's own trimmed provider answers. They hold game legs of two families
    only, NFL and MLB (reported on #1202). Each real leg's own team (its yes_sub_title) fits its side code, and that code
    reads AWAY as the block's prefix, HOME as its suffix. MLB's sides are receipted in the fixture's README: "Main stored
    its TB leg as AWAY and its CLE leg as HOME on match 50548" (tests/fixtures/kalshi_476). THE NFL's ORDER IS NOT
    FIXTURE-RECEIPTED: its legs carry no home/away truth (titles "X wins" / "Will X win the A vs B ... game?"), so the
    NFL's AWAY-first rests on 602 item 2(b)'s mirror receipt (19 of 19); the fixture gives the real block shapes and the
    side code's fit to the leg's own team."""
    legs = _fixture_legs()
    fams = {}
    for t, name in legs.items():
        p = P.parse_ticker(t)
        assert p["kind"] == "sport", t
        fams.setdefault(p["family"], []).append(t)
        tr = P.ticker_role(p)
        first = p["teams"].startswith(p["sideCode"])
        assert tr["role"] == ("AWAY" if first else "HOME"), t
        assert tr["codes"][tr["role"].lower()] == p["sideCode"] and P.code_fits(p["sideCode"], name) > 0, (t, name)
        assert tr["codes"]["away"] + tr["codes"]["home"] == p["teams"], t
    assert {f: len(v) for f, v in fams.items()} == {"NFL": 12, "MLB": 4}, fams      # the receipt: distinct legs read
    for t in ("KXMLBGAME-26OCT161800TBCLE-TB", "KXMLBGAME-26OCT172000TBCLE-TB"):
        assert P.ticker_role(P.parse_ticker(t))["role"] == "AWAY"                     # TB away, as main stored it
    for t in ("KXMLBGAME-26OCT161800TBCLE-CLE", "KXMLBGAME-26OCT172000TBCLE-CLE"):
        assert P.ticker_role(P.parse_ticker(t))["role"] == "HOME"                     # CLE home


@needs_node
def test_the_page_reads_the_real_legs_as_the_port_does(tmp_path):
    legs = sorted(_fixture_legs())
    got = _page(tmp_path, f"console.log(JSON.stringify({json.dumps(legs)}.map(t=>tickerRole(parseTicker(t)))))")
    assert got == [P.ticker_role(P.parse_ticker(t)) for t in legs]


# ---- the synthetic pins, every family -----------------------------------------------------------------------------

# One invented block per family with an entry (codes XXX / YYY, never a real pairing): the first code is the family's
# first side, from the literal EXPECTED_FIRST_SIDE (602 item 2(b); 604 item 1(a)), never from the code's sets.
SYNTH = {f: (f"KX{f}GAME-96OCT04XXXYYY", first) for f, first in EXPECTED_FIRST_SIDE.items()}


def _synthetic_cases():
    out = []
    for fam, (ev, first) in SYNTH.items():
        second = "HOME" if first == "AWAY" else "AWAY"
        codes = {first.lower(): "XXX", second.lower(): "YYY"}
        out += [(f"{ev}-XXX", {"role": first, "codes": codes}), (f"{ev}-YYY", {"role": second, "codes": codes}),
                (f"{ev}-TIE", {"role": "DRAW", "codes": None})]
    return out


@pytest.mark.parametrize("ticker,want", _synthetic_cases())
def test_each_family_reads_its_own_order(ticker, want):
    """The three-way families with an entry (EPL, UCL, UEFANL) home code first: 602 item 2(b)'s mirror receipt, as 604
    item 1(a) restates it, the Premier League 11 of 11, the Champions League 3 of 3, the Nations League 4 of 4. The
    others away code first: the NFL 19 of 19, college football 63 of 63, the NHL 51 of 51, and MLB by its fixture
    tickers. FACUP has no entry (pinned below). TIE names the draw in every family: it carries no order."""
    assert P.ticker_role(P.parse_ticker(ticker)) == want


@needs_node
def test_the_page_reads_every_synthetic_case_as_the_port_does(tmp_path):
    cases = _synthetic_cases()
    got = _page(tmp_path, f"console.log(JSON.stringify({json.dumps([t for t, _ in cases])}"
                          ".map(t=>tickerRole(parseTicker(t)))))")
    assert got == [w for _, w in cases]


def test_a_family_with_no_entry_takes_no_role_no_codes_and_fits_no_game():
    for fam in (None, "NBA", "LALIGA", "EFLCHAMPIONSHIP", "FACUP"):
        assert P.ticker_role({"family": fam, "teams": "XXXYYY", "sideCode": "XXX"}) == {"role": None, "codes": None}
        assert P.block_sides(fam) is None
        assert not P._codes_fit("ARSCHE", {"home": "Arsenal", "away": "Chelsea"}, family=fam)
    assert P.parse_ticker("KXNBAGAME-26NOV01BOSNYK-BOS")["kind"] == "non_sport"     # never reaches a role reader
    # FACUP parses as a sport of a three-way family, and still takes no role from its block (604 item 1(a))
    fa = P.parse_ticker("KXFACUPGAME-96JAN10XXXYYY-XXX")
    assert (fa["kind"], fa["family"]) == ("sport", "FACUP") and "FACUP" in P.THREE_WAY_FAMILIES
    assert P.ticker_role(fa) == {"role": None, "codes": None}
    assert not P._codes_fit(fa["teams"], {"home": "Xeno Town", "away": "Yarrow City"}, family="FACUP")
    assert not P._codes_fit(fa["teams"], {"home": "Yarrow City", "away": "Xeno Town"}, family="FACUP")
    assert P.ticker_role(P.parse_ticker("KXFACUPGAME-96JAN10XXXYYY-TIE"))["role"] == "DRAW"    # TIE carries no order
    assert P._codes_fit("ARSCHE", {"home": "Arsenal", "away": "Chelsea"}, family="EPL")
    assert not P._codes_fit("ARSCHE", {"home": "Arsenal", "away": "Chelsea"}, family="NFL")   # the US order: reversed


@needs_node
def test_the_page_gives_no_role_to_a_family_with_no_entry(tmp_path):
    got = _page(tmp_path, "console.log(JSON.stringify([null,'NBA','LALIGA','toString','FACUP'].map(f=>["
                          "tickerRole({family:f,teams:'XXXYYY',sideCode:'XXX'}),"
                          "codesFit('ARSCHE',{home:'Arsenal',away:'Chelsea'},null,null,f)])"
                          ".concat([[codesFit('ARSCHE',{home:'Arsenal',away:'Chelsea'},null,null,'EPL'),"
                          "codesFit('ARSCHE',{home:'Arsenal',away:'Chelsea'},null,null,'NFL')]])))")
    assert got == [[{"role": None, "codes": None}, False]] * 5 + [[True, False]]


# ---- the matcher, page against port -------------------------------------------------------------------------------

def _call(cid, sport, home, away, pick, kick, ct="straight", units=1):
    return {"id": cid, "log_date": kick[:10], "sport": sport, "home": home, "away": away, "kickoff": kick,
            "pick": pick, "tier": "lean", "engine": "model_edge", "call_type": ct, "units": units}


def _fill(fid, ticker, side, title):
    return {"id": fid, "ticker": ticker, "side": side, "qty": 2, "entry": 0.5, "title": title}


# Synthetic pairings with invented dates (2096): soccer blocks HOME first, US blocks AWAY first, a US case beside each.
LEDGER = {"calls": [
    _call("s-h", "SOCCER", "Arsenal", "Chelsea", "HOME", "2096-10-04T14:00:00"),
    _call("s-lad", "SOCCER", "Arsenal", "Chelsea", "AWAY", "2096-10-04T14:00:00", ct="ladder"),
    _call("u-h", "NFL", "Kansas City Chiefs", "Buffalo Bills", "HOME", "2096-10-05T17:00:00"),
    _call("c-lad", "CL", "Liverpool", "Lille", "AWAY", "2096-10-06T19:00:00", ct="ladder"),
    _call("n-a", "UNL", "Scotland", "England", "AWAY", "2096-10-07T18:45:00"),
    _call("x-lad", "SOCCER", "Everton", "Fulham", "AWAY", "2096-10-11T14:00:00", ct="ladder"),
    _call("x-st", "SOCCER", "Everton", "Fulham", "AWAY", "2096-10-11T14:00:00"),
    _call("d-lad", "SOCCER", "Brentford", "Wolverhampton Wanderers", "DRAW", "2096-10-12T14:00:00", ct="ladder"),
    _call("m-a", "MLB", "Boston Red Sox", "New York Yankees", "AWAY", "2096-09-27T17:05:00"),
], "fills": [
    _fill("f1", "KXEPLGAME-96OCT04ARSCHE-ARS", "yes", "Arsenal wins"),          # HOME straight: the s-h call
    _fill("f2", "KXEPLGAME-96OCT04ARSCHE-ARS", "no", "Arsenal wins"),           # X2: the AWAY ladder
    _fill("f3", "KXEPLGAME-96OCT04ARSCHE-CHE", "yes", "Chelsea wins"),          # on the ladder's side: kept outside
    _fill("f4", "KXNFLGAME-96OCT05BUFKC-KC", "yes", "Kansas City wins"),        # the US block: KC is HOME
    _fill("f5", "KXNFLGAME-96OCT05BUFKC-BUF", "no", "Buffalo wins"),            # two-way NO on BUF = KC
    _fill("f6", "KXUCLGAME-96OCT06LIVLIL-LIV", "no", "Liverpool wins"),         # UCL X2: the AWAY ladder
    _fill("f7", "KXUEFANLGAME-96OCT07SCOENG-ENG", "yes", "England wins"),       # UNL: England away
    _fill("f8", "KXEPLGAME-96OCT11EVEFUL-FUL", "yes", "Fulham wins"),           # ladder + straight: the straight
    _fill("f9", "KXEPLGAME-96OCT12BREWOL-TIE", "yes", "Tie"),                   # a DRAW ladder's TIE: kept outside
    _fill("f10", "KXMLBGAME-96SEP271305NYYBOS-NYY", "yes", "New York Y wins"),  # MLB: NYY away
]}
FIELDS = ("book", "call_id", "backed_role", "no_on_role", "composite", "category", "plausible", "ambiguous_calls",
          "fill_class")
WANT = {   # id: (book, call_id, backed_role, no_on_role, fill_class)
    "f1": ("system_matched", "s-h", "HOME", None, "desk"),
    "f2": ("system_matched", "s-lad", None, "HOME", "desk"),
    "f3": ("off_book_sports", None, "AWAY", None, "outside_the_desk"),
    "f4": ("system_matched", "u-h", "HOME", None, "desk"),
    "f5": ("system_matched", "u-h", "HOME", "AWAY", "desk"),
    "f6": ("system_matched", "c-lad", None, "HOME", "desk"),
    "f7": ("system_matched", "n-a", "AWAY", None, "desk"),
    "f8": ("system_matched", "x-st", "AWAY", None, "desk"),
    "f9": ("off_book_sports", None, "DRAW", None, "outside_the_desk"),
    "f10": ("system_matched", "m-a", "AWAY", None, "desk"),
}


def _norm(f):
    return {k: f.get(k) if f.get(k) not in (False, None, []) else None for k in FIELDS}


def test_the_port_books_both_orders_and_1197s_cases():
    by = {f["id"]: f for f in P.classify_fills(LEDGER)}
    assert {i: (f["book"], f.get("call_id"), f["backed_role"], f["no_on_role"], f["fill_class"])
            for i, f in by.items()} == WANT
    for i in ("f3", "f9"):                                       # #1197 option A: kept, its own category, plausible
        assert (by[i]["category"], by[i]["plausible"]) == (P.LADDER_SIDE_STRAIGHT, True)
    assert not any(f.get("ambiguous_calls") for f in by.values())
    assert by["f2"]["category"] == "model_edge · lean (ladder: NO on HOME)"         # one-team title: the role named


@needs_node
def test_the_page_books_every_fill_as_the_port_does(tmp_path):
    js = _page(tmp_path, f"console.log(JSON.stringify(classifyFills({json.dumps(LEDGER)})))")
    py = P.classify_fills(LEDGER)
    assert [_norm(f) for f in js] == [_norm(f) for f in py]


# ---- FACUP: no entry (604 item 1(a)), and a three-way NO with no role stays composite ------------------------------

# Invented FA Cup clubs and dates (2096): Xeno Town at home, Yarrow City away; XXX / YYY their codes.
FACUP_LEDGER = {"calls": [
    _call("fa-a", "SOCCER", "Xeno Town", "Yarrow City", "AWAY", "2096-01-10T15:00:00"),
], "fills": [
    _fill("fa1", "KXFACUPGAME-96JAN10XXXYYY-XXX", "no", "Xeno Town wins — Yarrow City"),   # NO on a team, two-team title
    _fill("fa2", "KXFACUPGAME-96JAN10XXXYYY-XXX", "no", "Xeno Town wins"),                 # the venue's one-team title
    _fill("fa3", "KXFACUPGAME-96JAN10XXXYYY-YYY", "yes", "Yarrow City wins"),              # YES, one-team title
    _fill("fa4", "KXFACUPGAME-96JAN10XXXYYY-TIE", "yes", "Tie"),                           # TIE: still the draw
]}
FACUP_WANT = {   # id: (book, backed, backed_role, no_on, no_on_role, composite, fill_class)
    "fa1": ("off_book_sports", None, None, "Xeno Town", None, True, "outside_the_desk"),
    "fa2": ("off_book_sports", None, None, None, None, False, "outside_the_desk"),
    "fa3": ("off_book_sports", None, None, None, None, False, "outside_the_desk"),
    "fa4": ("off_book_sports", "Draw", "DRAW", None, None, False, "outside_the_desk"),
}


def test_a_facup_fill_takes_no_role_and_a_no_on_a_team_is_composite_never_a_straight_on_the_other():
    """604 item 1(a): FACUP takes NO ENTRY, so its ticker gives no role. A NO on a team of a three-way family is two
    outcomes whatever the ticker gives: with no role it is composite (no_on the title's team, no_on_role None), finds no
    ladder (no role to oppose), and books "composite ... never a straight", outside the Desk. It is never flipped onto
    the other team as a straight that the AWAY call would take (the P1 of the #1202 review)."""
    by = {f["id"]: f for f in P.classify_fills(FACUP_LEDGER)}
    assert {i: (f["book"], f["backed"], f["backed_role"], f["no_on"], f["no_on_role"], f["composite"], f["fill_class"])
            for i, f in by.items()} == FACUP_WANT
    assert by["fa1"]["category"].startswith("composite contract (NO on Xeno Town in a three-way market, role not read "
                                            "from the ticker") and by["fa1"]["category"].endswith("— never a straight")
    for i in ("fa2", "fa3"):
        assert by[i]["category"].startswith("side not resolvable"), by[i]["category"]
    assert not any(f.get("call_id") for f in by.values())


@needs_node
def test_the_page_books_the_facup_fills_as_the_port_does(tmp_path):
    js = _page(tmp_path, f"console.log(JSON.stringify(classifyFills({json.dumps(FACUP_LEDGER)})))")
    py = P.classify_fills(FACUP_LEDGER)
    assert [_norm(f) for f in js] == [_norm(f) for f in py]
    assert [(f.get("no_on"), f.get("composite")) for f in js] == [(f.get("no_on"), f.get("composite")) for f in py]


# ---- the legacy "A vs B Winner?" title, by family (604 items 1(c) and 1(d)) --------------------------------------

KALSHI_EPL = Path(__file__).parent.parent / "kalshi_epl.txt"


def _kalshi_epl_legs():
    """The real (ticker, title) pairs of the repository's committed kalshi_epl.txt (a provider answer of August)."""
    pairs = re.findall(r'"ticker": "(KX[A-Z]+GAME-[^"]+)",\s*\n\s*"title": "([^"]+)"', KALSHI_EPL.read_text())
    return sorted(set(pairs))


def test_kalshi_epl_txt_a_real_events_title_order_is_its_ticker_order():
    """604 item 1(c), verbatim: "A PIN MAY READ IT, for one thing only: on a real event the title's order and the
    ticker's order are the same ("Aston Villa vs Arsenal", AVLARS). It says nothing of which side was at home." So this
    pins the title's FIRST team to the block's FIRST code; which side that is comes from 604 item 1(a) (EPL home first,
    602 item 2(b)'s 11 of 11), and _title_by_side binds it so (604 item 1(d))."""
    legs = _kalshi_epl_legs()
    assert {t.rsplit("-", 1)[0] for t, _ in legs} == {"KXEPLGAME-26AUG30MUNIPS", "KXEPLGAME-26AUG31AVLARS"}
    assert len(legs) == 6
    for t, title in legs:
        p = P.parse_ticker(t)
        a, b = P.title_parse(title)["teams"]
        T = p["teams"]
        assert P.code_fits(T[:3], a) > 0 and P.code_fits(T[:3], b) == 0, (t, title)     # prefix: the title's first
        assert P.code_fits(T[3:], b) > 0 and P.code_fits(T[3:], a) == 0, (t, title)     # suffix: the title's second
        fx = {"ticker": t, "title": title, "side": "yes", **p}
        fx.update(P.side_fields(fx, title, "yes"))
        assert P._title_by_side(fx) == {"home": a, "away": b}, t                        # EPL: the first side is HOME
        right, reversed_ = {"home": a, "away": b}, {"home": b, "away": a}
        assert P.game_fits(fx, right), t
        if p["sideCode"] != "TIE":                                                       # a TIE has no side to orient
            assert not P.game_fits(fx, reversed_), t


# Synthetic legacy titles, a soccer case beside a US case (invented dates 2096): the right game fits, the reversed
# game of the same teams does not. The soccer title is written HOME vs AWAY (604 item 1(c): the title's order is the
# ticker's, home first in EPL); the NFL title AWAY vs HOME.
LEGACY = [
    ("KXEPLGAME-96NOV05BHAWOL-BHA", "Brighton vs Wolves Winner?",
     {"home": "Brighton and Hove Albion", "away": "Wolves"}, "HOME", {"home": "Brighton", "away": "Wolves"}),
    ("KXEPLGAME-96NOV05BHAWOL-WOL", "Brighton vs Wolves Winner?",
     {"home": "Brighton and Hove Albion", "away": "Wolves"}, "AWAY", {"home": "Brighton", "away": "Wolves"}),
    ("KXNFLGAME-96NOV05JAXBUF-JAX", "Jacksonville vs Buffalo Winner?",
     {"home": "Buffalo Bills", "away": "Jacksonville Jaguars"}, "AWAY", {"away": "Jacksonville", "home": "Buffalo"}),
    ("KXNFLGAME-96NOV05JAXBUF-BUF", "Jacksonville vs Buffalo Winner?",
     {"home": "Buffalo Bills", "away": "Jacksonville Jaguars"}, "HOME", {"away": "Jacksonville", "home": "Buffalo"}),
    ("KXFACUPGAME-96NOV05XXXYYY-XXX", "Xeno Town vs Yarrow City Winner?",
     {"home": "Xeno Town", "away": "Yarrow City"}, None, None),
]


def _legacy_fx(t, title):
    fx = {"ticker": t, "title": title, "side": "yes", **P.parse_ticker(t)}
    fx.update(P.side_fields(fx, title, "yes"))
    return fx


@pytest.mark.parametrize("t,title,right,role,by_side", LEGACY)
def test_the_legacy_title_is_bound_in_the_familys_order_and_a_reversed_game_never_fits(t, title, right, role, by_side):
    """604 item 1(d): "_title_by_side reads the older "A vs B Winner?" grammar as away against home, which is the US
    order. In a three-way family that title is home against away ... Same table, same PR, the page and the port; a US
    case stays pinned beside it." Before the fix the soccer case fit its REVERSED game too (the legacy guard of
    _contract_oriented read the title away first). A family with no entry (FACUP) binds nothing and resolves no side:
    its game is still found by the unordered two-team title (the game's identity, as for any role-less fill), never a
    side, so the fill books "side not resolvable"."""
    fx = _legacy_fx(t, title)
    assert fx["backed_role"] == role and P._title_by_side(fx) == by_side
    rev = {"home": right["away"], "away": right["home"]}
    assert P.game_fits(fx, right) is True
    if role is None:
        assert fx["backed"] is None and fx["resolve_note"].startswith("side XXX not resolvable")
        assert P.game_fits(fx, rev) is True                     # identity only: no side was read, none is oriented
    else:
        assert P.game_fits(fx, rev) is False


@needs_node
def test_the_page_binds_the_legacy_title_as_the_port_does(tmp_path):
    rows = [{"fx": _legacy_fx(t, title), "right": right} for t, title, right, _, _ in LEGACY]
    rows += [{"fx": _legacy_fx(t, title), "right": right} for t, title in _kalshi_epl_legs()
             for right in [dict(zip(("home", "away"), P.title_parse(title)["teams"]))]]
    got = _page(tmp_path, f"const R={json.dumps(rows)};console.log(JSON.stringify(R.map(r=>[titleBySide(r.fx),"
                          "gameFits(r.fx,r.right),gameFits(r.fx,{home:r.right.away,away:r.right.home})])))")
    want = [[P._title_by_side(r["fx"]), P.game_fits(r["fx"], r["right"]),
             P.game_fits(r["fx"], {"home": r["right"]["away"], "away": r["right"]["home"]})] for r in rows]
    assert got == want
