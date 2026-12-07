"""Read the Cockpit's trading ledger export (bd_ledger_v1_*.json) — READ-ONLY.

The ledger lives in the Cockpit's browser storage; its "Export ledger (JSON)"
file is the only copy the repo can read. The export stores raw Kalshi fills but
NOT their classification (book / call_id), which the Cockpit recomputes on every
load. This is a line-for-line port of that classification and of the executed-
position CLV, so the K-track receipt (#87) reads the same numbers the Cockpit
shows. Sources (tools/cockpit.html): normTeam L974, dayDiff L1003, isShadow
L1036, heldContractFair L1075, executedPositions L1287, FAMILY_SPORTS L1552,
parseTicker L1595, titleTeams/titleParse/codeFits/tickerRole/resolveSide
L1611-1673, codesFit/sameTeam/gameFits L1674-1693, matchFill L1694,
sideFields L1744, classifyFills L1809, FEE_M_BY_FAMILY/feeLegClass L1829.
The Cockpit's in-memory desk picks (deskPicks) are not in the export, so the
"system-pick, unlogged" book can read short here; system_matched never depends
on them.
"""
from __future__ import annotations

import math
import re
import unicodedata

FAMILY_SPORTS = {"MLB": ["MLB"], "NFL": ["NFL"], "NCAAF": ["NCAA"], "NHL": ["NHL"],
                 "EPL": ["SOCCER", "PL"], "UCL": ["CL", "SOCCER"], "FACUP": ["FAC", "SOCCER"],
                 "UEFANL": ["UNL", "INTL"]}   # INTL: the production intl calls (Codex on #325)
MONTHS = {m: i + 1 for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                                          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))}
FUN_SPORTS = {"NHL", "UNL"}
THREE_WAY_FAMILIES = {"EPL", "UCL", "FACUP", "UEFANL"}     # soccer 1X2: HOME / TIE / AWAY
# THE TEAM BLOCK's ORDER, BY FAMILY (ARCHITECT 2026-11-30, addendum 602 item 4(b)(i); finding #1202): the side whose code
# comes FIRST in a game ticker's team block. "The three-way families home first, the others away first": the venue's
# soccer series put the HOME side first, the US series the AWAY side first (602 item 2(b), the mirror's receipt; 604 item
# 1(a) the counts per family). A family with no entry takes no role and no codes from the ticker: null, never guessed.
# FACUP has NO ENTRY (604 item 1(a): "the mirror holds no event of it, so it takes NO ENTRY and no role from the ticker
# (null), until a receipt reads its order"). The legacy "A vs B Winner?" title reads in the same order (604 item 1(d)).
# Page twin: tools/cockpit.html TICKER_FIRST_SIDE (tests/test_1202_ticker_order_by_family.py holds the two equal).
TICKER_FIRST_SIDE = {"MLB": "AWAY", "NFL": "AWAY", "NCAAF": "AWAY", "NHL": "AWAY",
                     "EPL": "HOME", "UCL": "HOME", "UEFANL": "HOME"}
# #1197 OPTION A (ARCHITECT 2026-11-30, addendum 602 item 3): a straight contract on a LADDER call's own side is never
# the ladder's execution (a ladder is executed only as the NO on the other side, the composite path): kept, outside.
LADDER_SIDE_STRAIGHT = "on a ladder call's side as a straight contract — not its execution"
FEE_M_BY_FAMILY = {"NFL": (1, 1), "NHL": (1, 1), "NCAAF": (1, 1), "EPL": (1, 1), "UCL": (1, 1),
                   "MLB": (0.5, 0.5)}
_STOP = {"fc", "afc", "cf", "sc", "the", "club"}


def norm_team(s) -> str:
    t = unicodedata.normalize("NFD", str(s or ""))
    t = "".join(ch for ch in t if not ("̀" <= ch <= "ͯ")).lower()
    t = re.sub(r"[^a-z0-9 ]+", " ", t.replace("&", " and "))
    return " ".join(w for w in re.split(r"\s+", t) if w and w not in _STOP)


def day_diff(a: str | None, b: str | None) -> float:
    if not a or not b:
        return float("inf")
    from datetime import date
    try:
        da, db = date(int(a[0:4]), int(a[5:7]), int(a[8:10])), date(int(b[0:4]), int(b[5:7]), int(b[8:10]))
    except ValueError:
        return float("inf")
    return abs((da - db).days)


def is_shadow(c: dict) -> bool:
    return c.get("call_type") in ("quarantine_shadow", "value_shadow")


# THE DESK CLASS (ARCHITECT 2026-11-27, addendum 583 item 2(a), as ruled by 2026-11-28 addendum 590 item 5(a); plan
# #1182): "A fill counts only as the execution of a logged PLAY or LADDER. Every other fill is OUTSIDE THE DESK" and
# "a logged VENUE call with units is a Desk call. The class is a fill matched to a logged straight or ladder with
# units, of either engine." One derived field, worked out at every read the way the book is (the export stores
# neither); its page twin is tools/cockpit.html deskCall/fillClass (tests/test_1182_desk_class.py holds the two equal).
# The bare word "outside" is never the class's text: the K-receipt uses it for its window.
DESK = "desk"
OUTSIDE_THE_DESK = "outside_the_desk"
FILL_CLASSES = (DESK, OUTSIDE_THE_DESK)


def desk_call(c) -> bool:
    """A Desk call (590 item 5(a)): a logged straight or ladder (never a parlay leg), units > 0, not a shadow, of
    either engine. The K-receipt's real call is this one (k_receipt._real_call)."""
    return (isinstance(c, dict) and c.get("call_type") in ("straight", "ladder") and (c.get("units") or 0) > 0
            and not is_shadow(c))


def fill_class(cls: dict, by_id: dict) -> str:
    """DESK where the matcher booked the fill system_matched under the id of a Desk call; OUTSIDE_THE_DESK else."""
    return DESK if (cls.get("book") == "system_matched" and cls.get("call_id") is not None
                    and desk_call(by_id.get(cls["call_id"]))) else OUTSIDE_THE_DESK


# HOW A LOT CLOSED (ARCHITECT 2026-11-30, addendum 597 item 5(a); finding #1192, from 594 item 4): "THE THREE READINGS
# STAND AS YOU WRITE THEM: sold, by a close fee above zero or an exit strictly inside 0 and 1; settled, by an exit of 0
# or 1 with a close fee of zero, said as a reading and not as proof; not established, by a null. The close time is no
# evidence and is not printed." Derived at every read like the class (the export stores none); its page twin is
# tools/cockpit.html lotReading (tests/test_1192_sold_lot_line.py holds the two equal). A value of no other shape (an
# exit outside 0 to 1, a negative close fee, a non-number) is not established too, never guessed: "VALUES OF NO SHAPE:
# KEEP THEM NOT ESTABLISHED (law 4)" (ARCHITECT 2026-12-07, addendum 670 item 1 R1). A null exit with a close fee above
# zero reads sold, as built (670 item 1 R2). Of the sold count, the lots the exit alone decides (an exit inside 0 and 1,
# the close fee not above zero) are counted beside it, worded as a reading (670 item 1 R3): LOT_SOLD_BY_EXIT_ALONE.
LOT_SOLD = "sold"
LOT_SETTLED = "settled"
LOT_NOT_ESTABLISHED = "not_established"
LOT_READINGS = (LOT_SOLD, LOT_SETTLED, LOT_NOT_ESTABLISHED)
LOT_SOLD_BY_EXIT_ALONE = "sold_by_exit_alone"   # a sub-count of LOT_SOLD, never a fourth reading (670 item 1 R3)


def _lot_num(v):
    """A stored number, or None: a missing key, a null, a bool, a string or a non-finite value reads as no value. An
    integer too large for a float (a long JSON literal, which the page's JSON.parse reads as Infinity) is no value too."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        return v if math.isfinite(v) else None
    except OverflowError:
        return None


def lot_reading(fx: dict) -> str:
    """SOLD (a close fee above zero, or an exit strictly between 0 and 1), SETTLED (an exit of exactly 0 or 1 with a close
    fee of zero: a reading, not proof) or NOT_ESTABLISHED (a null or unreadable exit or close fee decides). `closed` is
    never read.

    One row is one close leg: each fill row is read as one lot closed once, by its own exit and close fee. That stands as
    an assumption (addendum 670 item 1 R6), not a check: a row that carried more than one close leg would be read as one.

    The other reader of a sale is early_arm._sale, which answers the arm's narrower question, whether the arm paid to
    leave, and keeps its own unread state; the two differ where an exit inside 0 and 1 carries no close fee above zero
    (SOLD here, not read there), where a row has no readable exit, no close fee above zero and no close time
    (NOT_ESTABLISHED here, no sale there), and where a close fee is infinite (no value here, a sale there), and neither
    feeds the other (670 item 1 R4)."""
    x, cf = _lot_num(fx.get("exit")), _lot_num(fx.get("close_fee"))
    if cf is not None and cf > 0:
        return LOT_SOLD
    if x is not None and 0 < x < 1:
        return LOT_SOLD
    if x is not None and x in (0, 1):
        return LOT_SETTLED if cf == 0 else LOT_NOT_ESTABLISHED
    return LOT_NOT_ESTABLISHED


def lot_sold_by_exit_alone(fx: dict) -> bool:
    """True where the lot reads SOLD by its exit alone: an exit strictly inside 0 and 1 and a close fee not above zero
    (zero, null or unreadable). Such an exit also fits a settlement at a part value (addendum 670 item 1 R3)."""
    cf = _lot_num(fx.get("close_fee"))
    return lot_reading(fx) == LOT_SOLD and not (cf is not None and cf > 0)


def lot_counts(fills) -> dict:
    """The three counts over `fills` (the page's lotCounts), every reading present, zero included, and beside them the
    sold count's sub-count by the exit alone (LOT_SOLD_BY_EXIT_ALONE, 670 item 1 R3). Counts only."""
    c = dict.fromkeys(LOT_READINGS, 0)
    c[LOT_SOLD_BY_EXIT_ALONE] = 0
    for f in fills or []:
        c[lot_reading(f)] += 1
        c[LOT_SOLD_BY_EXIT_ALONE] += lot_sold_by_exit_alone(f)
    return c


def calls_by_id(calls) -> dict:
    """{call id: call}, the first call of an id winning (as early_arm.attribute and the page's Map do)."""
    by: dict = {}
    for c in calls or []:
        if isinstance(c, dict) and c.get("id") is not None:
            by.setdefault(c["id"], c)
    return by


def parse_ticker(t) -> dict:
    t = str(t or "").strip().upper()
    if t.startswith("KXMVE"):
        return {"kind": "parlay", "family": t.split("-")[0], "category": "kalshi-native parlay (MVE combo)"}
    m = re.match(r"^KX([A-Z]+?)GAME-(\d{2})([A-Z]{3})(\d{2})(\d{4})?([A-Z0-9]+)-([A-Z0-9]+)$", t)
    if not m or m.group(1) not in FAMILY_SPORTS or m.group(3) not in MONTHS:
        return {"kind": "non_sport", "category": "non-sport / unrecognised market"}
    return {"kind": "sport", "family": m.group(1), "sports": FAMILY_SPORTS[m.group(1)],
            "date": f"20{m.group(2)}-{MONTHS[m.group(3)]:02d}-{m.group(4)}",
            "teams": m.group(6), "sideCode": m.group(7),
            "start": _et_to_utc_iso(2000 + int(m.group(2)), MONTHS[m.group(3)], int(m.group(4)), m.group(5))}


def _et_to_utc_iso(y, mo, d, hhmm):
    """The ticker's HHMM is the scheduled start in US Eastern time (KalshiAdapter.ticker_start, M13).
    Naive UTC ISO to the second, like the Cockpit's etToUtcIso; None without a time."""
    if not hhmm:
        return None
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        et = datetime(y, mo, d, int(hhmm[:2]), int(hhmm[2:]), tzinfo=ZoneInfo("America/New_York"))
    except ValueError:
        return None
    return et.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def title_teams(title):
    t = re.sub(r"winner\??", "", str(title or ""), flags=re.I).strip()
    for sep in (" vs ", " vs. ", " v ", " at ", " @ "):
        i = t.lower().find(sep)
        if i > 0:
            return [t[:i].strip(), t[i + len(sep):].strip()]
    return None


def title_parse(title):
    t = str(title or "").strip()
    parts = re.split(r"\s+[—–-]\s+", t)
    if len(parts) >= 2:
        m = re.match(r"^(.*?)\s+wins?\b", parts[0], flags=re.I)
        rest = " - ".join(parts[1:]).strip()
        pair = title_teams(rest)
        if m:
            backed = m.group(1).strip()
            if re.match(r"^(tie|draw)$", backed, flags=re.I):
                return {"backed": "Draw", "teams": pair}
            return {"backed": backed, "teams": pair or [backed, rest]}
    pair = title_teams(t)
    return {"backed": None, "teams": pair} if pair else None


def code_fits(code: str, name) -> int:
    w = [x for x in norm_team(name).split(" ") if x]
    if not w:
        return 0
    ini = "".join(x[0] for x in w)
    c = code.lower()
    if ini == c:
        return 3
    if "".join(w).startswith(c) or w[0].startswith(c):
        return 2
    if len(c) >= 2 and ini.startswith(c[:2]):
        return 1
    return 0


def block_sides(family) -> tuple[str, str] | None:
    """(first, second): the sides of the team block's first and second code in this family (TICKER_FIRST_SIDE), or
    None for a family with no entry (602 item 4(b)(i): no role and no codes from the ticker, never guessed)."""
    first = TICKER_FIRST_SIDE.get(family)
    return None if first is None else (first, "HOME" if first == "AWAY" else "AWAY")


def ticker_role(p: dict) -> dict:
    """The contract's role and the block's two codes, read in the FAMILY's order (TICKER_FIRST_SIDE): the side code is
    the block's prefix (the first side) or its suffix (the second). TIE names the draw in every family (no order)."""
    T, S = p.get("teams") or "", p.get("sideCode") or ""
    if S == "TIE":
        return {"role": "DRAW", "codes": None}
    sides = block_sides(p.get("family"))
    if not S or len(T) <= len(S) or sides is None:
        return {"role": None, "codes": None}
    first, second = sides
    e, b = T.endswith(S), T.startswith(S)
    if e and not b:
        return {"role": second, "codes": {first.lower(): T[:-len(S)], second.lower(): S}}
    if b and not e:
        return {"role": first, "codes": {first.lower(): S, second.lower(): T[len(S):]}}
    return {"role": None, "codes": None}


def _tok_overlap(a, b) -> int:
    A = set(x for x in norm_team(a).split(" ") if x)
    return sum(1 for x in norm_team(b).split(" ") if x and x in A)


def same_team(a, b) -> bool:
    if not a or not b:
        return False
    if a == "Draw" or b == "Draw":
        return a == b
    return _tok_overlap(a, b) > 0


def resolve_side(p: dict, title, side) -> dict:
    tr, tp = ticker_role(p), title_parse(title)
    no = str(side or "yes").lower().startswith("n")
    r = {"role": tr["role"], "codes": tr["codes"], "teams": tp["teams"] if tp else None, "backed": None,
         "via": "ticker" if tr["role"] else None, "why": None}
    if tr["role"] == "DRAW":
        r["backed"] = "Draw"
    elif tr["role"] and r["teams"]:
        s = [code_fits(p.get("sideCode") or "", n) for n in r["teams"]]
        if s[0] != s[1] and max(s) > 0:
            r["backed"] = r["teams"][0] if s[0] > s[1] else r["teams"][1]
    if not tr["role"] and tp and tp["backed"]:
        r["backed"], r["via"] = tp["backed"], "title"
    if not tr["role"] and not r["backed"] and r["teams"] and p.get("sideCode"):
        s = [code_fits(p["sideCode"], n) for n in r["teams"]]
        if s[0] != s[1] and max(s) > 0:
            r["backed"], r["via"] = (r["teams"][0] if s[0] > s[1] else r["teams"][1]), "title"
    if not r["role"] and not r["backed"]:
        r["why"] = f"side {p.get('sideCode') or '?'} not resolvable from the ticker or the title"
        return r
    if no:
        if r["role"] == "DRAW" or r["backed"] == "Draw":
            # NO on the TIE of a three-way market is HOME-or-AWAY: composite too (Codex on #299)
            if p.get("family") in THREE_WAY_FAMILIES:
                return {**r, "role": None, "backed": None, "noOn": "Draw", "noRole": "DRAW", "composite": True,
                        "why": "NO on the draw in a three-way market (composite: two outcomes)"}
            return {**r, "role": None, "backed": None, "why": "NO on the tie leg (not a single outcome)"}
        # THREE-WAY NO = COMPOSITE (ARCHITECT 2026-10-06): two outcomes, never a single-side straight;
        # the held contract stays known for its closing fair. A role the ticker does not give (a family with no entry
        # in TICKER_FIRST_SIDE, #1202) is still a three-way NO: composite with no role, never flipped onto the other
        # team as a straight
        if p.get("family") in THREE_WAY_FAMILIES and r["role"] in ("HOME", "AWAY", None):
            why = (f"NO on {r['backed'] or r['role']} in a three-way market (composite: two outcomes)" if r["role"] else
                   f"NO on {r['backed']} in a three-way market, role not read from the ticker (composite: two outcomes)")
            return {**r, "role": None, "backed": None, "noOn": r["backed"] or r["role"], "noRole": r["role"],
                    "composite": True, "why": why}
        flip = {"HOME": "AWAY", "AWAY": "HOME"}.get(r["role"])
        other = None
        if r["backed"] and r["teams"]:
            other = r["teams"][1] if same_team(r["backed"], r["teams"][0]) else r["teams"][0]
        return {**r, "role": flip, "backed": other, "noOn": r["backed"] or r["role"], "noRole": r["role"],
                "why": "NO on " + str(r["backed"] or r["role"])}
    return r


def side_fields(p: dict, title, side) -> dict:
    r = resolve_side(p, title, side)
    return {"backed": r["backed"], "backed_role": r["role"], "teams_title": r["teams"] or None,
            "resolve_note": r["why"], "resolved_via": r["via"],
            "no_on": r.get("noOn"), "no_on_role": r.get("noRole"), "composite": bool(r.get("composite"))}


def _tok_prefix_subset(a, b) -> bool:
    """Every word of a is a prefix of some word of b."""
    A = [w for w in norm_team(a).split(" ") if w]
    B = [w for w in norm_team(b).split(" ") if w]
    return bool(A) and bool(B) and all(any(x.startswith(w) for x in B) for w in A)


def _title_by_side(fx: dict):
    """The title's teams BOUND TO SIDES (Codex on #299): "X wins — Y" puts X on the contract's (ticker) side and Y
    on the other; the legacy "A vs B Winner?" grammar reads in the FAMILY's order (block_sides; ARCHITECT 2026-11-30,
    addendum 604 item 1(d)): AWAY vs HOME in the US families (BUFKC = "Buffalo vs Kansas City"), HOME vs AWAY in a
    three-way family (the title's order is the ticker's, 604 item 1(c): AVLARS = "Aston Villa vs Arsenal"); a family
    with no entry binds nothing (None, never guessed)."""
    tp = title_parse(fx.get("title"))
    if not tp or not tp.get("teams") or len(tp["teams"]) != 2:
        return None
    role = fx.get("no_on_role") or fx.get("backed_role")
    if tp.get("backed") and tp["backed"] != "Draw":
        if role not in ("HOME", "AWAY"):
            return None
        other = tp["teams"][1] if tp["teams"][0] == tp["backed"] else tp["teams"][0]
        return {"home": tp["backed"], "away": other} if role == "HOME" else {"away": tp["backed"], "home": other}
    if not tp.get("backed"):
        sides = block_sides(fx.get("family"))
        return None if sides is None else {sides[0].lower(): tp["teams"][0], sides[1].lower(): tp["teams"][1]}
    return None


def _codes_fit(T: str, c: dict, tt=None, by_side=None, family=None) -> bool:
    """Both codes fit, the block read in the FAMILY's order (block_sides; a family with no entry fits nothing, never
    guessed: 602 item 4(b)(i)). A WEAK fit (two-letter initials only) is a same-city collision unless a title team
    confirms that side word by word: NYG ~ "New York Jets" is rejected by "New York G", while KC ~ "Kansas City"
    and MCI ~ "Man City" are confirmed (Codex post-merge on #297 and on #299)."""
    def ini(n):
        return "".join(w[0] for w in norm_team(n).split(" ") if w)

    def ok(sc, code, name, side):
        # the WHOLE code prefixing the initials (KC ~ "kcc", SF ~ "sf4") is identity; a weak fit (NYG ~ "nyj") is
        # confirmed only by the title team on the SAME side, never by the opposite team (Codex on #299)
        return sc >= 2 or (sc == 1 and (ini(name).startswith(code.lower())
                                        or (bool(by_side) and bool(by_side.get(side))
                                            and _tok_prefix_subset(by_side[side], name))))
    sides = block_sides(family)
    if sides is None:
        return False
    first, second = (x.lower() for x in sides)
    for i in range(2, min(4, len(T) - 2) + 1):
        a, h = code_fits(T[:i], c.get(first)), code_fits(T[i:], c.get(second))
        if ok(a, T[:i], c.get(first), first) and ok(h, T[i:], c.get(second), second):
            return True
    return False


def _tok_subset(a, b) -> bool:
    A = [w for w in norm_team(a).split(" ") if w]
    B = [w for w in norm_team(b).split(" ") if w]
    if not A or not B:
        return False
    x, y = (A, set(B)) if len(A) <= len(B) else (B, set(A))
    return all(w in y for w in x)


def _title_fits_strict(tt, g: dict) -> bool:
    """Two title teams on two DIFFERENT sides, each a whole-word subset of its side's name."""
    if not tt or len(tt) != 2:
        return False
    return ((_tok_subset(tt[0], g.get("home")) and _tok_subset(tt[1], g.get("away")))
            or (_tok_subset(tt[0], g.get("away")) and _tok_subset(tt[1], g.get("home"))))


def _contract_oriented(fx: dict, g: dict) -> bool:
    """The unordered title fallback must hold the CONTRACT's team (the title's "X wins" team, else the
    code-resolved name) on the ticker's side of THIS call: a reversed home/away call never fits (Codex on #299).
    A tie contract has no side; an unknown name cannot be oriented, so it does not fit."""
    role = fx.get("no_on_role") or fx.get("backed_role")
    if role not in ("HOME", "AWAY"):
        return True
    tp = title_parse(fx.get("title"))
    name = tp["backed"] if tp and tp.get("backed") and tp["backed"] != "Draw" else (
        fx.get("no_on") if fx.get("no_on_role") else fx.get("backed"))
    if name and name not in ("HOME", "AWAY") and _tok_subset(name, g.get("home") if role == "HOME" else g.get("away")):
        return True
    # a legacy "A vs B" title, in the family's order (_title_by_side): both teams on their own sides orients it (two
    # non-prefix codes too)
    bs = _title_by_side(fx)
    if (bs and not (tp or {}).get("backed") and _tok_subset(bs["away"], g.get("away"))
            and _tok_subset(bs["home"], g.get("home"))):
        return True
    # no usable name (legacy "A vs B Winner?" titles): the OTHER code fits the call's opposite side strongly
    codes = ticker_role(fx)["codes"]
    opp = "away" if role == "HOME" else "home"
    return bool(codes) and code_fits(codes[opp], g.get(opp)) >= 2


def game_fits(fx: dict, g: dict) -> bool:
    """gameFits: with ticker codes, the codes fit OR a strict two-team title fit (one shared word such as
    "United" is never identity; a non-prefix code such as JAX or BHA still matches through a TWO-team title,
    Codex on #299). The export's own title names ONE team ("Buffalo wins — Buffalo", addendum 235 item 1), which
    never fits the strict two-team rule: with that title a code that fits no name matches by the row's event
    ticker only. Tickers without codes keep the original title rule."""
    if fx.get("teams"):
        return _codes_fit(fx["teams"], g, fx.get("teams_title"), _title_by_side(fx), fx.get("family")) or (_title_fits_strict(fx.get("teams_title"), g)
                                              and _contract_oriented(fx, g))
    tt = fx.get("teams_title")
    if tt and len(tt) == 2:          # one-to-one: two DIFFERENT sides (Codex post-merge on #297)
        return ((same_team(tt[0], g.get("home")) and same_team(tt[1], g.get("away")))
                or (same_team(tt[0], g.get("away")) and same_team(tt[1], g.get("home"))))
    return bool(tt) and all(same_team(t, g.get("home")) or same_team(t, g.get("away")) for t in tt)


def _start_nearest(fx: dict, cands: list) -> list:
    """startNearest: with the ticker's start time, the candidates of the NEAREST start within 3h (ties kept);
    otherwise (no time, or none within 3h) the candidates unchanged."""
    from datetime import datetime, timezone
    if not fx.get("start"):
        return cands
    t0 = datetime.fromisoformat(fx["start"]).replace(tzinfo=timezone.utc)

    def dist(c):
        k = c.get("kickoff")
        if not k:
            return float("inf")
        try:
            kt = datetime.fromisoformat(k[:-1] + "+00:00" if k.endswith(("Z", "z")) else k)
        except ValueError:
            return float("inf")
        kt = kt.replace(tzinfo=timezone.utc) if kt.tzinfo is None else kt
        return abs((kt - t0).total_seconds())
    within = [c for c in cands if dist(c) <= 3 * 3600]
    if not within:
        return cands
    # Codex on #299: resolve the GAME first (nearest start; ties stay together and are flagged ambiguous),
    # then test the pick, so a disagreeing exact-time game never hands the fill to a later one
    m = min(dist(c) for c in within)
    return [c for c in within if dist(c) == m]


def match_fill(fx: dict, calls: list, picks: list) -> dict:
    if fx.get("kind") != "sport":
        return {"book": "fun", "category": fx.get("category")}

    def near(g):
        d = (g.get("kickoff") or g.get("log_date") or g.get("date") or "")[:10]
        return g.get("sport") in fx["sports"] and day_diff(d, fx["date"]) <= 1
    cands = [c for c in calls if c.get("call_type") != "parlay_leg" and near(c) and game_fits(fx, c)]
    if not cands and any(x in FUN_SPORTS for x in fx["sports"]):
        x = next(x for x in fx["sports"] if x in FUN_SPORTS)
        return {"book": "fun", "category": f"{x} single (market-only, no system call)"}
    if fx.get("composite"):
        # a LADDER is executed as NO on the other side (desk order line: AWAY ladder = NO on HOME = X2): a
        # composite NO matches a real ladder call whose pick is the opposite side, never a straight (Codex on #299)
        opp = {"HOME": "AWAY", "AWAY": "HOME"}.get(fx.get("no_on_role"))
        lad = [c for c in _start_nearest(fx, cands)
               if c.get("call_type") == "ladder" and c.get("pick") == opp and (c.get("units") or 0) > 0]
        if lad:
            c = lad[0]
            out = {"book": "system_matched", "category": f"{c.get('engine')} · {c.get('tier')} (ladder: NO on "
                   f"{fx.get('no_on')})", "engine": c.get("engine"), "tier": c.get("tier"), "call_id": c.get("id")}
            if len(lad) > 1:
                out["ambiguous_calls"] = [x.get("id") for x in lad]
            return out
        return {"book": "off_book_sports",
                "category": f"composite contract ({fx.get('resolve_note') or 'three-way NO'}) — never a straight",
                "plausible": True}
    if not fx.get("backed") and not fx.get("backed_role"):
        return {"book": "off_book_sports", "category": f"side not resolvable ({fx.get('resolve_note') or '?'})",
                "plausible": True}

    def pick_name(c):
        return c.get("home") if c.get("pick") == "HOME" else c.get("away") if c.get("pick") == "AWAY" else "Draw"

    def side_agrees(g):
        # ARCHITECT 2026-10-06 (matcher bug): the TICKER SUFFIX names the side, so a resolved role is
        # compared to the pick exactly (GB/TB once "agreed" through the shared word "Bay"); without a
        # role, whole-name subsets only
        if fx.get("backed_role"):
            return fx["backed_role"] == g.get("pick")
        b, p = fx.get("backed"), pick_name(g)
        if not b or not p:
            return False
        if b == "Draw" or p == "Draw":
            return b == p
        return _tok_subset(b, p)
    if not cands:
        ps = [g for g in (picks or []) if near(g) and game_fits(fx, g)]
        if not ps:
            return {"book": "off_book_sports", "category": "no logged call for this game"}
        agree = [g for g in ps if side_agrees(g)]
        if agree:
            return {"book": "system_pick_unlogged", "category": f"system-pick, unlogged ({agree[0].get('source')})"}
        return {"book": "off_book_sports", "category": "stored prediction exists but the side disagrees",
                "plausible": True}
    agree = [c for c in _start_nearest(fx, cands) if side_agrees(c)]
    # #1197 OPTION A (602 item 3): the straight path skips LADDER calls; the fill falls to the next agreeing straight
    real = [c for c in agree if c.get("call_type") not in ("quarantine_shadow", "ladder") and (c.get("units") or 0) > 0]
    if real:
        c = real[0]
        out = {"book": "system_matched", "category": f"{c.get('engine')} · {c.get('tier')}",
               "engine": c.get("engine"), "tier": c.get("tier"), "call_id": c.get("id")}
        # PARITY: the Cockpit takes the first agreeing call, so the receipt does too (its numbers must
        # match the Cockpit's). When MORE THAN ONE real call fits (e.g. an MLB doubleheader, same teams
        # and day), the attribution is ambiguous: flagged and listed, never silent (Codex on #297).
        if len(real) > 1:
            out["ambiguous_calls"] = [x.get("id") for x in real]
        return out
    # ...or, with none, it is kept outside the Desk under its own category (602 item 3; checked before the shadow line,
    # which reads any other agreeing call)
    if any(c.get("call_type") == "ladder" and (c.get("units") or 0) > 0 for c in agree):
        return {"book": "off_book_sports", "category": LADDER_SIDE_STRAIGHT, "plausible": True}
    if agree:
        return {"book": "off_book_sports", "category": "matches a quarantine SHADOW (off-policy play)",
                "plausible": True}
    return {"book": "off_book_sports", "category": "logged call exists but the side disagrees", "plausible": True}


def fee_leg_class(fee, price, qty, fam, combo):
    if fee is None or price is None or not qty or price <= 0 or price >= 1:
        return None
    pq = qty * price * (1 - price)
    if combo:
        mt, mm = 1, None
    else:
        m = FEE_M_BY_FAMILY.get(fam)
        if not m:
            return None
        mt, mm = m
    taker = 0.07 * mt * pq
    maker = taker * 0.5 if combo else 0.0175 * mm * pq

    def near(v):
        return abs(fee - v) <= 0.01 + 1e-9
    t, mk = near(taker), near(maker)
    if t and mk:
        return "ambiguous"
    if t:
        return "taker"
    if mk:
        return "maker"
    if fam == "MLB" and not combo and near(0.07 * pq):
        return "taker_live"
    return "unknown"


def classify_fills(L: dict) -> list[dict]:
    """classifyFills: every fill re-derived (ticker + side) and booked; parlays are 'fun'. Each row carries its
    fill_class (DESK or OUTSIDE_THE_DESK, 590 item 5(a)), derived after the book, over any stored key, and its
    lot_reading (sold / settled / not_established, 597 item 5(a)), from its own exit and close fee."""
    calls, picks = L.get("calls") or [], L.get("system_picks") or []
    by_id = calls_by_id(calls)
    out = []
    for f in L.get("fills") or []:
        fx = {**f, **parse_ticker(f.get("ticker"))}
        if fx["kind"] == "sport":
            fx.update(side_fields(fx, fx.get("title"), fx.get("side")))
            # three-way NO resolves as COMPOSITE in resolve_side (fill matcher lane, ARCHITECT 2026-10-06)
            fx["composite_no"] = bool(fx.get("composite"))
        cls = {"book": "fun", "category": fx.get("category")} if fx["kind"] == "parlay" else \
            match_fill(fx, calls, picks)
        combo = fx["kind"] == "parlay"
        fam = None if combo else fx.get("family")
        out.append({**fx, **cls, "fill_class": fill_class(cls, by_id),     # 590 item 5(a): derived, never stored
                    "lot_reading": lot_reading(fx),                         # 597 item 5(a): derived, never stored
                    "fee_class_open": fee_leg_class(fx.get("open_fee"), fx.get("entry"), fx.get("qty"), fam, combo),
                    "fee_class_close": (fee_leg_class(fx.get("close_fee"), fx.get("exit"), fx.get("qty"), fam, combo)
                                        if (fx.get("close_fee") or 0) > 0 else None)})
    return out


def held_contract_fair(f: dict, c: dict, fair: dict):
    def role_of(n):
        if n is None:
            return None
        if n in ("HOME", "AWAY", "DRAW"):
            return n
        if n == "Draw":
            return "DRAW"
        return "HOME" if same_team(n, c.get("home")) else "AWAY" if same_team(n, c.get("away")) else None
    if f.get("no_on_role") or f.get("no_on"):
        r = f.get("no_on_role") or role_of(f.get("no_on"))
        return 1 - fair[r] if r and fair.get(r) is not None else None
    r = f.get("backed_role") or role_of(f.get("backed"))
    return fair[r] if r and fair.get(r) is not None else None


def executed_positions(L: dict, fills: list[dict] | None = None) -> dict:
    """executedPositions: per graded, non-shadow, non-parlay call with a close, qty-weighted over its
    Desk fills (fill_class DESK, 590 item 5: system_matched to a Desk call): clv = close fair of the held contract
    − entry; fee_adj = clv − open fee/contract.
    A call the Cockpit voided as re-dated (void_redated, ARCHITECT 2026-10-17, addendum 106 item 4) is never one."""
    graded = {c.get("id"): c for c in (L.get("calls") or [])
              if c.get("status") == "graded" and c.get("close_ref") and not is_shadow(c)
              and c.get("call_type") != "parlay_leg" and not c.get("void_redated")}
    by: dict = {}
    unpriced = set()
    by_id = calls_by_id(L.get("calls"))
    for f in (fills if fills is not None else classify_fills(L)):
        # 590 item 5: the Desk's fills alone; a row a caller built without the class has it derived here, the same way
        cls = f.get("fill_class") if f.get("fill_class") in FILL_CLASSES else fill_class(f, by_id)
        if cls != DESK or not f.get("call_id") or not (f.get("qty") or 0) > 0 or f.get("entry") is None:
            continue
        c = graded.get(f["call_id"])
        if c is None:
            continue
        qf = held_contract_fair(f, c, (c["close_ref"] or {}).get("fair") or {})
        if qf is None:
            unpriced.add(c["id"])
            continue
        has_open = isinstance(f.get("open_fee"), (int, float)) and not isinstance(f.get("open_fee"), bool)
        a = by.setdefault(c["id"], {"c": c, "qty": 0, "clv": 0.0, "fee": 0.0, "feeOk": True, "combined": False,
                                    "fills": []})
        a["qty"] += f["qty"]
        a["clv"] += f["qty"] * (qf - f["entry"])
        a["fills"].append(f)
        if has_open:
            a["fee"] += f["open_fee"]
        else:
            a["feeOk"] = False
            if f.get("fees"):
                a["combined"] = True
    pos = [{"c": a["c"], "day": a["c"].get("graded_date") or a["c"].get("log_date"), "qty": a["qty"],
            "clv": a["clv"] / a["qty"], "fee_adj": (a["clv"] - a["fee"]) / a["qty"] if a["feeOk"] else None,
            "fee_status": "open_fee" if a["feeOk"] else "combined_only" if a["combined"] else "missing",
            "fills": a["fills"]} for a in by.values()]
    ids = [i for i in unpriced if i not in by]
    return {"pos": pos, "unpriced": len(ids), "unpriced_ids": ids}
