"""
THE PL NO-SIDE SHADOW RECEIPT (desk-no-side-shadow-v1; ARCHITECT 2026-12-14 17:10 ET, addendum 716, by the operator's
decision of 2026-12-14; #1287), READ-ONLY and UNSTAKED: no order, no amount, no units; nothing of it reaches the Desk's
call, an export the Desk reads, a page, a bulletin or the ledger (716 item 4(a)). It writes nothing.

THE BUILD (716 item 5), verbatim in part: "scripts/pl_no_side_shadow_receipt.py, the sibling of
scripts/pl_positive_edge_receipt.py, built from that script's readers and not beside them. (a) The database first; --db
on a copy opened mode=ro with immutable=1 (198 item 6(ii)); the keys it reads printed with the output; cuts by kickoff
for 3(b) and 3(d). (b) The counts-only form of 3(g) is the default. A read form prints the members; n, hits and the hit
rate; the close-implied NO rate and its half-width; the model's mean; the mean gap; the return a unit at the close's
fair NO price, before spread and fee; z with A named; and COMPUTED VERDICT by item 3. (c) CELLS, printed in the read form
and never knobs: by disputed side; a gap of 20 points or more; the Desk's final call where a closing row is found; a
stale stamp."

THE ANSWERS (ARCHITECT 2026-12-14 20:39 ET, addendum 717 item 3, to the five questions on #1287): the stored season
"2026/27" through one optional season argument on the sibling's reader (Q1); "pending" as two lines, what a read still
needs and the stored matches of each cut with a graded row and without, the latter by stored status (Q2); the model's
probability rounded to nine places before "0.50 or less" (Q3); the read form as below (Q4); kickoff, then match id
(Q5). Its two accepted changes: the exact comparison and the closing files of the database's own machine. 3(d)'s
database, named there: the gate read's source, the newest pulled copy of the host's database on the laptop at the read.

THE ROWS: the sibling's own readers (pl_positive_edge_receipt.read_db with season "2026/27", .pl_competition,
.read_results, .cross_check, .closing_entry, .call_label, .stats; redated.closing_rows). One row a match of the stored
season 2026/27 (Match.season; 716 item 2(a), 717 item 3 Q1), its latest graded prediction, built by export.result_row.
The row reads the live model's published probabilities and no others (716 item 2(a)): predicted.home_win_prob,
draw_prob and away_win_prob. Nothing of any candidate's arm is read: the pl-availability arm result_row adds beside
`predicted` (pl_availability.RESULT_KEY) is never opened (addendum 709 item 2).
- --db PATH: the app's configured database keeps its own mode=ro open; any other file is a copy, opened mode=ro with
  immutable=1 and no fallback (src/walters/db_copy.py, addendum 582 item 4), refused before any open (exit 2, nothing
  read) under data/, with a -wal, -shm or -journal sidecar beside it, or absent, and refused after the open when a table
  the read needs is missing. Without --db: the app's configured database, mode=ro (the sibling's read).
- the results files (--exports) are read only as the sibling's SECONDARY cross-check, never a row; the closing files
  (<exports>/closing_*.json, a flat directory: redated.closing_rows does not recurse) give the Desk's final call for
  the read form's cell and the closing-file void label. Match ids are each machine's own, so --exports names the
  closing files of the machine whose database is read: with the host's pulled copy (3(b)), the laptop's cumulative
  pull of the host's exports, exports/host/ (as scripts/qb_hold_receipt.py pairs them); with the laptop's own
  database, its exports/. A closing entry whose teams are not the row's is counted and printed (a sign of the wrong
  machine's files), never matched.

THE RULE (716 item 2), frozen:
- THE CLOSE (2(b)): graded.close_fair for HOME, DRAW and AWAY, all three inside 0 and 1, else the row is "no close",
  named, never a member. A close read from a Kalshi mid (close_reference in close.KALSHI_SOURCES) is not the book close:
  named and left out. A stale stamp (close_book_stamp_age_h over close.STALE_BOOK_H hours) is counted and printed, never
  dropped.
- THE DISPUTED SIDE (2(c)): per side, the gap is the close's fair price minus the model's probability, in points,
  rounded to nine places; the disputed side has the largest gap. Two sides equal at the top: left out and counted.
- A MEMBER (2(d)): the disputed side's gap is GAP_PP (10) points or more, and the model's probability of that side is
  P_MAX (0.50) or less, so the model has the NO at 0.50 or more.
- THE POSITION, on paper only (2(e)): NO on the disputed side; a HIT when the row's actual result is not that side;
  q, the close's fair price of that NO, is one minus the close's fair price of the side.
- LEFT OUT AND COUNTED (2(f), and law 4): a match that kicks off on 2026-12-14 UTC (3(e): in neither set, ever; it is
  never read further); a re-dated or void row; a row with no graded result; a row missing one of the three published
  probabilities, or with one outside 0 to 1.
- THE CONSTANTS (2(g)) are three and none is fitted: P_MAX and GAP_PP are the Desk's pMin and eLad of POLICY["SOCCER"],
  read 2026-12-14 at policy v1.2, and they stay if the Desk's change; A is ALLOWANCE (0.03).

THE STATISTIC AND THE TWO READS (716 item 3), frozen:
- z = (hits - sum over the members of (q + A)) / sqrt(sum over the members of q(1 - q)), A = 0.03 a member: Kalshi's
  taker fee at its largest, 1.75 points at a price of one half, and a one-cent spread taken whole, rounded up. An
  allowance, not a measured cost.
- THE GATE READ (3(b)): the members that kicked off before 2026-12-14T00:00:00Z. PASS when they number 30 or more and z
  is greater than 1.96; a z of exactly 1.96 rejects. With 30 or more and no PASS: REJECTED. With fewer (3(c)): no
  verdict then; the gate read is later made once on the first 30 members in kickoff order, the look back's first, then
  the forward cut's.
- THE CONFIRMATION (3(d)), only after a PASS: the 60 members that follow the gate read's last member, in kickoff order,
  among matches that kick off on or after 2026-12-15T00:00:00Z. PASS when the hits are greater than the sum of (q + A)
  over the 60; a tie rejects.
- THE TWO VERDICTS ARE COMPARED EXACTLY, in rational arithmetic on the close's prices as stored (each price's
  decimal, as Python's repr gives it; the close is stored to four places): the gate's "z is greater than 1.96" as
  d > 0 and d^2 > 1.96^2 x sum q(1 - q), d = hits - sum(q + A); the confirmation's as hits > sum(q + A). So a z of
  exactly 1.96 rejects and a tie rejects whatever floating point would round them to, and nothing of either verdict
  is rounded. The console prints the two sides of each comparison exactly beside COMPUTED VERDICT; the table's z is
  for reading only.
- KICKOFF ORDER (3(c), 3(d)): by the row's kickoff; members that kick off at the same instant are ordered by match id
  (the database's, of the machine read). Printed on the CUTS line; ruled by 717 item 3 Q5.
- BEFORE A READ's NUMBER IS REACHED (3(g)) the receipt prints counts only for that read: members so far, exclusions by
  cause, pending (what the read still needs). No hit, no rate, no return and no z. A read whose number is not reached
  by the season's last graded game stays at counts only, with no verdict (717 item 3 Q1).
- THE STORED MATCHES OF EACH CUT (717 item 3 Q2(ii)), so that a read cannot be short without saying so: of the stored
  PL 2026/27 matches inside the look back and inside the forward cut (716 item 5(a)'s cuts by kickoff), how many have a
  graded row (the sibling's) and how many have none, the latter by their stored status; a stored 2026/27 match that
  kicks off before the rows' window (the sibling's DEFAULT_SINCE, 2026-08-01) is one with none, so labelled. The
  2026-12-14 matches and any with no stored kickoff are counted apart. Only a match's id, kickoff, status, season and
  competition are read: no price and no prediction of an ungraded match.

THE TWO FORMS:
- the counts form (the default): the counts above, for every read. No member is listed.
- the read form (--read): for each read whose number is reached, its members, the table (n, hits, hit rate; the
  close-implied NO rate and its 95% half-width; the model's mean probability of the NO; the mean gap; the per-unit
  return at the close's fair NO price, before spread and fee; z with A named) and COMPUTED VERDICT; and the CELLS (5(c),
  never knobs): by disputed side; a gap of CELL_GAP_PP (20) points or more; the Desk's final call where a closing row is
  found; a stale stamp. A read whose number is not reached prints its counts only and says so.

    python3 scripts/pl_no_side_shadow_receipt.py [--db PATH] [--exports DIR] [--read]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from contextlib import contextmanager
from datetime import datetime
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import pl_positive_edge_receipt as pe  # noqa: E402  the sibling: its readers, never a copy beside them
from src.walters.close import KALSHI_SOURCES, STALE_BOOK_H  # noqa: E402
from src.walters.redated import as_utc, closing_rows, void_counts  # noqa: E402

CANDIDATE = "desk-no-side-shadow-v1"
SEASON = "2026/27"              # 716 item 2(a); 717 item 3 Q1: the stored season (Match.season)
P_MAX = 0.50                    # 716 item 2(d), 2(g): the Desk's pMin of POLICY["SOCCER"], read at v1.2; frozen here
GAP_PP = 10.0                   # 716 item 2(d), 2(g): the Desk's eLad of POLICY["SOCCER"], read at v1.2; frozen here
ALLOWANCE = 0.03                # A, 716 item 3(a): an allowance a member, not a measured cost
GATE_N = 30                     # 716 item 3(b), 3(c)
GATE_Z = 1.96                   # 716 item 3(b): PASS when z is greater; exactly 1.96 rejects
CONFIRM_N = 60                  # 716 item 3(d)
LOOK_BACK_BEFORE = datetime(2026, 12, 14)    # 716 item 3(b): kicked off before 2026-12-14T00:00:00Z (naive UTC)
FORWARD_FROM = datetime(2026, 12, 15)        # 716 item 3(d): kicks off on or after 2026-12-15T00:00:00Z
CELL_GAP_PP = 20.0              # 716 item 5(c): the cell of a gap of 20 points or more, not a knob
PLACES = 9                      # 716 item 2(c), 2(d): the gap's rounding before its comparison (and the 0.50's)
A_EXACT = Fraction(3, 100)      # ALLOWANCE, exactly: the verdicts are compared in rational arithmetic
GATE_Z_EXACT = Fraction(196, 100)   # GATE_Z, exactly
SIDES = ("HOME", "DRAW", "AWAY")
PROB = {"HOME": "home_win_prob", "DRAW": "draw_prob", "AWAY": "away_win_prob"}   # 716 item 2(a): no other is read
RESULT = {"HOME": "H", "DRAW": "D", "AWAY": "A"}                                   # actual.result (schema.Result)
PASS, REJECTED, NO_VERDICT = "PASS", "REJECTED", "no verdict"
A_NOTE = ("A = 0.03 a member: Kalshi's taker fee at its largest, 1.75 points at a price of one half, and a one-cent "
          "spread taken whole, rounded up; an allowance, not a measured cost (716 item 3(a))")
Z_FORMULA = "z = (hits - sum(q + A)) / sqrt(sum q(1 - q)), q = the close's fair price of the NO"
NO_IMPLIED_FORMULA = "±1.96 x sqrt(sum q(1-q)) / n, q = each member's close fair price of the NO (1 - the side's)"
NO_RETURN_FORMULA = ("the NO bought at q: a hit 1/q - 1, a miss -1; ±1.96 x sd / sqrt(n) of the per-unit returns, "
                     "sample sd")
CAUSES = (("the_day", "kicked off on 2026-12-14 UTC (3(e): in neither set, ever)"),
          ("no_kickoff", "no kickoff on the row"),
          ("void", "void or re-dated"),
          ("ungraded", "no graded result"),
          ("no_probs", "no model probabilities (one of the three missing or outside 0 to 1)"),
          ("no_close", "no close"),
          ("not_book", "close not the book close (a Kalshi mid)"),
          ("tie", "two sides tied at the top"),
          ("below", f"gap under {GAP_PP:g} points"),
          ("model_above", f"the model above {P_MAX:.2f} on the disputed side"))
KEYS = ("results row (export.result_row through pl_positive_edge_receipt.read_db): match_id, date (the kickoff), "
        "home_team, away_team, predicted.home_win_prob, predicted.draw_prob, predicted.away_win_prob, actual.result, "
        "actual.home_score, actual.away_score, graded.close_fair[HOME|DRAW|AWAY], graded.close_reference, "
        "graded.close_book_stamp_age_h, graded.close_at, graded.close_books, graded.close_stale_book, redated · "
        "closing row (pl_positive_edge_receipt.closing_entry): home_team, away_team, utc_date, desk.call; the run start "
        "(closing.start, else the file name's stamp), which picks the Desk's final entry and the void label · matches "
        "(the stored matches of each cut, 717 item 3 Q2(ii)): id, utc_date, status, season, competition_id; no price "
        "and no prediction · the rule "
        "reads neither predicted.top_pick nor graded.top_pick_hit (the sibling's cross-check alone compares them, "
        "database against files) · never read: any candidate's arm")
COPY_PROBE_TABLES = ("competitions", "matches", "teams", "predictions", "prediction_outcomes", "odds",
                     "odds_snapshots")


# ---- the database: the sibling's reader in a session this receipt opens (716 item 5(a)) ---------------------------

@contextmanager
def ro_session(db: str | None):
    """(session, label). No --db: the app's configured database through the sibling's own open
    (venue_quote_age.readonly_session, mode=ro; a missing file refused, never created). --db PATH: the app's configured
    database keeps that open; any other file is a copy, mode=ro&immutable=1 with no fallback (db_copy), refused before
    any open under data/, with a sidecar beside it, or absent, and after the open when a table the read needs is
    missing (db_copy.CopyRefused, one line, nothing read)."""
    from src.walters import db_copy
    from src.walters.venue_quote_age import readonly_session
    if db is None:
        with readonly_session() as s:
            yield s, "the app's configured database (mode=ro)"
        return
    if not str(db).strip():
        db_copy.check_copy(db)                        # an empty --db: the helper's own refusal, nothing read
    kind, path = db_copy.classify(db)                 # 582 item 4(b): a copy refused here, before any open
    if kind == "live":
        with readonly_session() as s:
            yield s, f"--db {path}: the app's configured database (mode=ro)"
        return
    from sqlalchemy.orm import Session
    eng = db_copy.copy_engine(path)                   # mode=ro&immutable=1, nothing created beside it, no fallback
    s = Session(eng, autoflush=False, expire_on_commit=False)
    try:
        _probe_copy(s, path, db_copy)
        yield s, f"--db {path}: a copy (mode=ro&immutable=1, no fallback)"
    finally:
        s.close()
        eng.dispose()


def _probe_copy(s, path: Path, db_copy) -> None:
    """A copy that cannot be read through mode=ro&immutable=1 (not a SQLite file, or a table in COPY_PROBE_TABLES
    missing) is refused: one line, the path and the error class, never a row; no fallback."""
    import sqlite3

    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    try:
        for t in COPY_PROBE_TABLES:
            s.execute(text(f"SELECT 1 FROM {t} LIMIT 1"))
    except (DBAPIError, sqlite3.Error) as e:
        err = getattr(e, "orig", None) or e
        raise db_copy.CopyRefused(f"REFUSED: --db {path}: cannot be read through a mode=ro&immutable=1 URI "
                                  f"({type(err).__name__}: {err}); no fallback; nothing read") from None


def cut_of(ko: datetime | None) -> str | None:
    """716 item 3's cuts by kickoff (naive UTC), the one place they are drawn: "look" before LOOK_BACK_BEFORE (3(b)),
    "day" on 2026-12-14 (3(e): in neither set), "forward" on or after FORWARD_FROM (3(d)); None with no kickoff."""
    if ko is None:
        return None
    return "look" if ko < LOOK_BACK_BEFORE else "forward" if ko >= FORWARD_FROM else "day"


def stored_matches(s) -> list[tuple]:
    """717 item 3 Q2(ii): every stored PL SEASON match (the sibling's PL competition; no kickoff bound, so a match the
    rows' window leaves out is still counted) as (id, kickoff as naive UTC or None, status name). A match's id,
    kickoff, status, season and competition only: no price and no prediction."""
    from sqlalchemy import select

    from src.db.schema import Match, Sport
    comp = pe.pl_competition(s)
    q = (select(Match.id, Match.utc_date, Match.status)
         .where(Match.sport == Sport.SOCCER, Match.competition_id == comp.id, Match.season == SEASON)
         .order_by(Match.id))
    return [(mid, as_utc(ko), getattr(st, "name", st)) for mid, ko, st in s.execute(q).all()]


CUT_NAMES = (("look", f"the look back (before {LOOK_BACK_BEFORE:%Y-%m-%dT%H:%M:%S}Z; the gate read's, 3(b))"),
             ("forward", f"the forward cut (on or after {FORWARD_FROM:%Y-%m-%dT%H:%M:%S}Z; the confirmation's, and the "
                         "gate read's rest under 3(c))"))


def outside_window(since: str) -> str:
    """The label of a stored match that kicks off before the rows' window (the sibling's `since`): it has no row."""
    return f"kicks off before {since}, outside the rows' window"


def cut_counts(stored: list[tuple], graded: set, since: str) -> dict:
    """717 item 3 Q2(ii): per cut (cut_of), the stored matches, those with a graded row (in `graded`, the sibling's
    rows) and those with none, by stored status; a match that kicks off before `since` (the rows' window) is one with
    none, under outside_window's label. The 2026-12-14 matches (in neither set) and those with no kickoff are
    counted apart."""
    out = {k: {"stored": 0, "graded": 0, "none": {}} for k, _ in CUT_NAMES}
    out.update(day=0, no_kickoff=0)
    start = datetime.fromisoformat(since)
    for mid, ko, status in stored:
        k = cut_of(ko)
        if k is None:
            out["no_kickoff"] += 1
            continue
        if k == "day":
            out["day"] += 1
            continue
        c = out[k]
        c["stored"] += 1
        if mid in graded:
            c["graded"] += 1
        else:
            why = outside_window(since) if ko < start else str(status)
            c["none"][why] = c["none"].get(why, 0) + 1
    return out


# ---- the rule (716 item 2) ----------------------------------------------------------------------------------------

def _prob(v) -> float | None:
    """A probability as stored: a finite number inside 0 to 1, else None."""
    x = pe._num(v)
    return x if x is not None and 0 <= x <= 1 else None


def gaps(model: dict, close: dict) -> dict:
    """716 item 2(c): per side, the close's fair price minus the model's probability, in points, rounded to nine
    places."""
    return {s: round((close[s] - model[s]) * 100, PLACES) for s in SIDES}


def disputed(g: dict) -> str | None:
    """716 item 2(c): the side with the largest gap; None when two sides are equal at the top (to nine places)."""
    top = max(g.values())
    at_top = [s for s in SIDES if g[s] == top]
    return at_top[0] if len(at_top) == 1 else None


def is_member(gap_pp: float, p_side: float) -> bool:
    """716 item 2(d): the gap is GAP_PP points or more (exactly 10.00 is in) and the model's probability of the side is
    P_MAX or less (exactly 0.50 is in)."""
    return gap_pp >= GAP_PP and round(p_side, PLACES) <= P_MAX


def classify(r: dict, void_label: str | None) -> tuple[str, dict]:
    """One results row (its kickoff already cut): ("member", the member's fields) or (a cause of CAUSES, a note)."""
    if r.get("redated") or void_label:
        return "void", {"label": r.get("redated") or void_label,
                        "by": "the results export" if r.get("redated") else "the closing files on disk"}
    act = r.get("actual") if isinstance(r.get("actual"), dict) else {}
    result = act.get("result")
    if result not in RESULT.values():
        return "ungraded", {}
    pr = r.get("predicted") if isinstance(r.get("predicted"), dict) else {}
    model = {s: _prob(pr.get(PROB[s])) for s in SIDES}
    if any(v is None for v in model.values()):
        return "no_probs", {}
    g = r.get("graded") if isinstance(r.get("graded"), dict) else {}
    fair = g.get("close_fair") if isinstance(g.get("close_fair"), dict) else None
    close = {s: pe._num(fair.get(s)) for s in SIDES} if fair else {}
    if not fair or any(v is None or not 0 < v < 1 for v in close.values()):
        why = g.get("close_stale_book") or ("close_fair null" if not fair else
                                            "a fair price of HOME, DRAW or AWAY missing or not inside 0 and 1")
        return "no_close", {"why": why, "books": g.get("close_books")}
    if g.get("close_reference") in KALSHI_SOURCES:
        return "not_book", {"reference": g.get("close_reference")}
    gp = gaps(model, close)
    side = disputed(gp)
    if side is None:
        return "tie", {}
    if gp[side] < GAP_PP:
        return "below", {}
    if not is_member(gp[side], model[side]):
        return "model_above", {}
    age = pe._num(g.get("close_book_stamp_age_h"))
    return "member", {"side": side, "p_side": model[side], "close_side": close[side], "gap_pp": gp[side],
                      "p": 1 - model[side], "q": 1 - close[side], "hit": result != RESULT[side], "result": result,
                      "score": (act.get("home_score"), act.get("away_score")), "stale": age is not None and
                      age > STALE_BOOK_H, "stamp_age_h": g.get("close_book_stamp_age_h"), "close_at":
                      g.get("close_at"), "books": g.get("close_books"), "reference": g.get("close_reference")}


# ---- the statistic and the two reads (716 item 3) -----------------------------------------------------------------

def bar(ms: list[dict]) -> float:
    """The sum over the members of (q + A)."""
    return sum(m["q"] + ALLOWANCE for m in ms)


def z_of(ms: list[dict]) -> float | None:
    """716 item 3(a): (hits - sum(q + A)) / sqrt(sum q(1 - q)); None with no member."""
    den = math.sqrt(sum(m["q"] * (1 - m["q"]) for m in ms))
    return (sum(m["hit"] for m in ms) - bar(ms)) / den if den > 0 else None


def _exact(x) -> Fraction:
    """A stored price as the exact decimal it is stored as (its shortest round-trip repr): 0.5304 is 5304/10000."""
    return Fraction(repr(float(x)))


def exact_sums(ms: list[dict]) -> dict:
    """The verdicts' terms in rational arithmetic on the close's stored prices: hits, S = sum(q + A), V = sum q(1 - q)
    and d = hits - S, q = 1 - the side's close fair price exactly."""
    qs = [1 - _exact(m["close_side"]) for m in ms]
    hits = sum(1 for m in ms if m["hit"])
    s = sum((q + A_EXACT for q in qs), Fraction(0))
    v = sum((q * (1 - q) for q in qs), Fraction(0))
    return {"hits": hits, "S": s, "V": v, "d": hits - s}


def gate_verdict(ms: list[dict]) -> str:
    """716 item 3(b): no verdict under GATE_N members; PASS when z is greater than 1.96, compared exactly (d > 0 and
    d^2 > 1.96^2 x V); REJECTED otherwise: a z of exactly 1.96 rejects."""
    if len(ms) < GATE_N:
        return NO_VERDICT
    e = exact_sums(ms)
    return PASS if e["V"] > 0 and e["d"] > 0 and e["d"] ** 2 > GATE_Z_EXACT ** 2 * e["V"] else REJECTED


def confirm_verdict(ms: list[dict]) -> str:
    """716 item 3(d): no verdict under CONFIRM_N members; PASS when the hits are greater than the sum of (q + A),
    compared exactly; a tie rejects."""
    if len(ms) < CONFIRM_N:
        return NO_VERDICT
    e = exact_sums(ms)
    return PASS if e["hits"] > e["S"] else REJECTED


def dec(x: Fraction) -> str:
    """A fraction as its exact decimal where it has one within 24 places (every sum of four-place prices does), else
    its float to 15 significant digits with "~"."""
    for k in range(25):
        y = x * 10 ** k
        if y.denominator == 1:
            s = str(abs(y.numerator)).rjust(k + 1, "0")
            return ("-" if x < 0 else "") + (s[:-k] + "." + s[-k:] if k else s)
    return f"~{float(x):.15g}"


def reads(members: list[dict]) -> dict:
    """716 item 3(b)-(d): the members in kickoff order (then match id) cut into the look back and the forward cut, the
    gate read's set (the look back when it holds GATE_N or more; else the first GATE_N in kickoff order, the look
    back's first, then the forward cut's), and the confirmation's set (the CONFIRM_N forward members after the gate
    read's last member). "reached" says whether a read's number is in; "pending" what it still needs."""
    order = sorted(members, key=lambda m: (m["ko"], m["match_id"]))
    look = [m for m in order if cut_of(m["ko"]) == "look"]
    fwd = [m for m in order if cut_of(m["ko"]) == "forward"]
    if len(look) >= GATE_N:
        gate, rest = look, fwd
    else:
        need = GATE_N - len(look)
        gate, rest = look + fwd[:need], fwd[need:]
    g_reached = len(gate) >= GATE_N
    conf = rest[:CONFIRM_N] if g_reached else []
    return {"look": look, "forward": fwd,
            "gate": {"members": gate, "reached": g_reached, "pending": max(0, GATE_N - len(gate)),
                     "from_look": sum(1 for m in gate if cut_of(m["ko"]) == "look")},
            "confirm": {"members": conf, "reached": g_reached and len(conf) >= CONFIRM_N,
                        "pending": CONFIRM_N - len(conf)}}


def table(ms: list[dict]) -> dict:
    """The read form's table (716 item 5(b)): the sibling's stats over (p the model's NO, q the close's fair NO, hit),
    with the mean gap, z, A and the sum of (q + A)."""
    t = pe.stats(ms)
    t.update(mean_gap_pp=(sum(m["gap_pp"] for m in ms) / len(ms)) if ms else None, z=z_of(ms), A=ALLOWANCE,
             bar=bar(ms))
    return t


def cells(ms: list[dict]) -> dict:
    """716 item 5(c), never knobs: by disputed side; a gap of CELL_GAP_PP points or more; the Desk's final call where a
    closing row is found (the rest counted apart); a stale stamp. n and hits each."""
    def nh(xs):
        return {"n": len(xs), "hits": sum(m["hit"] for m in xs)}
    found = [m for m in ms if m["call"] not in (pe.NO_ROW, pe.TEAMS)]
    calls = list(pe.CALLS) + sorted({m["call"] for m in found} - set(pe.CALLS))
    return {"side": {s: nh([m for m in ms if m["side"] == s]) for s in SIDES},
            "gap": nh([m for m in ms if m["gap_pp"] >= CELL_GAP_PP]),
            "call": {c: nh([m for m in found if m["call"] == c]) for c in calls},
            "no_closing_row": nh([m for m in ms if m["call"] in (pe.NO_ROW, pe.TEAMS)]),
            "stale": nh([m for m in ms if m["stale"]])}


# ---- the read ----------------------------------------------------------------------------------------------------

def read(exports_dir, db: str | None = None, since: str = pe.DEFAULT_SINCE) -> dict:
    """Every row through the rule; the cuts and the reads. Writes nothing."""
    with ro_session(db) as (s, label):
        res = pe.read_db(since, session=s, season=SEASON)
        stored = stored_matches(s)
    res["label"] = label
    res["secondary"] = pe.read_results(exports_dir)
    res["check"] = pe.cross_check(res, res["secondary"])
    cr = closing_rows(exports_dir)
    left: dict = {k: [] for k, _ in CAUSES}
    members, teams_differ = [], []
    for mid in sorted(res["rows"], key=lambda m: ((res["rows"][m][1].get("date") or ""), m)):
        fname, r = res["rows"][mid]
        game = {"match_id": mid, "file": fname, "date": r.get("date"), "home": r.get("home_team"),
                "away": r.get("away_team")}
        ko = as_utc(r.get("date"))
        if ko is None:
            left["no_kickoff"].append(game)
            continue
        if cut_of(ko) == "day":                            # 3(e): match 9314's day, never read further
            left["the_day"].append(game)
            continue
        e, lab, differ = pe.closing_entry(cr, mid, r)
        if differ:
            teams_differ.append(game)
        cause, info = classify(r, lab)
        if cause != "member":
            left[cause].append({**game, **info})
            continue
        members.append({**game, **info, "ko": ko, "call": pe.call_label(e, differ)})
    return {"results": res, "closing": cr, "left": left, "members": members, "reads": reads(members),
            "teams_differ": teams_differ, "stored": cut_counts(stored, set(res["rows"]), since)}


def _game(x: dict) -> str:
    return pe._game(x)


def _member(m: dict) -> str:
    team = {"HOME": m["home"], "AWAY": m["away"]}.get(m["side"], "Draw")
    hs, as_ = m["score"]
    stale = f" · stale stamp ({m['stamp_age_h']}h, over {STALE_BOOK_H}h)" if m["stale"] else ""
    return (f"- {_game(m)} · disputed {m['side']} ({team}) · model {m['p_side']:.4f} · close fair "
            f"{m['close_side']:.4f} · gap {m['gap_pp']:+.2f}pp · NO at q {m['q']:.4f} · result {m['result']} "
            f"({hs if hs is not None else '-'}-{as_ if as_ is not None else '-'}): {'HIT' if m['hit'] else 'miss'}"
            f" · books {m['books']}{stale} · the Desk's final call: {m['call']}")


def _pct(x) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _table_lines(label: str, ms: list[dict]) -> list[str]:
    t = table(ms)
    lines = [f"  {label}: n {t['n']} · hits {t['hits']} ({_pct(t['rate'])}) · close-implied NO rate "
             f"{_pct(t['implied'])} (±{t['implied_hw_pp']:.1f}pp at 95%: {NO_IMPLIED_FORMULA}) · the model's mean "
             f"probability of the NO {_pct(t['model'])} · mean gap {t['mean_gap_pp']:+.2f}pp"]
    if t["ret"] is not None:
        hw = "— (under 2 rows)" if t["ret_hw"] is None else f"±{t['ret_hw'] * 100:.1f} points"
        lines.append(f"  return a unit at the close's fair NO price {t['ret'] * 100:+.1f}% (interval {hw}, approximate, "
                     f"95%: {NO_RETURN_FORMULA}), before spread and fee")
    lines.append(f"  z {t['z']:+.3f} (for reading; the verdict compares exactly, below: {Z_FORMULA}; {A_NOTE}) · "
                 f"sum of (q + A) {t['bar']:.4f}")
    return lines


def _cell_lines(ms: list[dict]) -> list[str]:
    c = cells(ms)

    def one(d):
        return f"{d['n']} (hits {d['hits']})"
    return [f"  CELLS (716 item 5(c), never knobs): by disputed side "
            + " · ".join(f"{s} {one(c['side'][s])}" for s in SIDES)
            + f" · gap >= {CELL_GAP_PP:g} points {one(c['gap'])} · stale stamp {one(c['stale'])}",
            "  by the Desk's final call, where a closing row is found: "
            + " · ".join(f"{k} {one(v)}" for k, v in c["call"].items())
            + f" · no closing row {one(c['no_closing_row'])}"]


def report(exports_dir, db: str | None = None, read_form: bool = False, echo=print,
           since: str = pe.DEFAULT_SINCE) -> dict:
    out = read(exports_dir, db, since)
    res, cr, left, rd = out["results"], out["closing"], out["left"], out["reads"]
    d = str(exports_dir).rstrip("/")
    echo(f"PL NO-SIDE SHADOW RECEIPT ({CANDIDATE}; ARCHITECT 2026-12-14, addendum 716; #1287): read-only, UNSTAKED; "
         f"{'the read form (--read)' if read_form else 'the counts form (3(g); --read for the read form)'}")
    echo(f"the rule (716 item 2): per side the gap is the book close's fair price minus the model's probability, in "
         f"points, to {PLACES} places; the disputed side has the largest (a tie at the top: left out). A member: the "
         f"gap {GAP_PP:g} points or more and the model's probability of the side {P_MAX:.2f} or less. On paper only: "
         "NO on the disputed side; a HIT when the result is not that side")
    echo(f"constants (716 item 2(g), frozen, none fitted): P_MAX {P_MAX:.2f} and GAP_PP {GAP_PP:g} (the Desk's pMin "
         f"and eLad of POLICY[\"SOCCER\"], read 2026-12-14 at policy v1.2; they stay if the Desk's change) · {A_NOTE}")
    echo(f"keys: {KEYS}")
    ck, sec = res["check"], res["secondary"]
    echo(f"SOURCE: {res['label']}: prediction_outcomes of PL {SEASON} matches (Match.season) from {res['since']}, "
         "each row built by "
         "export.result_row through the sibling's reader (pl_positive_edge_receipt.read_db)")
    echo(f"  graded predictions read {res['rows_read']} · matches {len(res['rows'])} · earlier predictions of a match "
         f"not taken {len(res['dupes'])} (one row per match: its latest graded prediction)")
    echo(f"  SECONDARY, results files {d}/{pe.RESULTS_GLOB} (a cross-check, never a row): matches in both "
         f"{ck['both']} · in the database only {ck['db_only']} · in the files only {len(ck['exports_only'])} · top pick "
         f"or hit differ {len(ck['differ'])} · files read {len(sec['files'])}"
         + (f" · unreadable {len(sec['unreadable'])}" if sec["unreadable"] else "")
         + (f" · not PL soccer {len(sec['not_pl'])}" if sec["not_pl"] else ""))
    echo(f"  closing files {d}/closing_*.json (redated.closing_rows, flat, not recursive; the closings of the machine "
         f"whose database is read: with the host's pulled copy, exports/host/): {cr['files']} read, matches "
         f"{len(cr['rows'])}" + (f" · unreadable {len(cr['unreadable'])}" if cr["unreadable"] else ""))
    td = out["teams_differ"]
    echo(f"  closing entries whose teams are not the row's (never matched; many mean another machine's files): "
         f"{len(td)}" + (": " + ", ".join(f"match {x['match_id']}" for x in td[:20]) + (" ..." if len(td) > 20 else "")
                         if td else ""))
    echo(f"CUTS (716 item 3): the look back, kicked off before {LOOK_BACK_BEFORE:%Y-%m-%dT%H:%M:%S}Z · the forward cut, "
         f"on or after {FORWARD_FROM:%Y-%m-%dT%H:%M:%S}Z · a match of 2026-12-14 UTC is in neither set, ever · kickoff "
         "order, then match id where two kick off together")
    echo("LEFT OUT, counted: " + " · ".join(f"{text} {len(left[k])}" for k, text in CAUSES)
         + (f" (void: {void_counts(x['label'] for x in left['void'])})" if left["void"] else ""))
    for x in left["void"]:
        echo(f"  void: {_game(x)}: {x['label']} (by {x['by']})")
    for x in left["no_close"]:
        echo(f"  no close: {_game(x)}: {x['why']} (books {x['books']})")
    for x in left["not_book"]:
        echo(f"  close not the book close: {_game(x)}: close_reference {x['reference']}")
    echo(f"STORED PL {SEASON} MATCHES IN EACH CUT (717 item 3 Q2(ii); a match's id, kickoff and status only, no price "
         "and no prediction of an ungraded match):")
    for k, text in CUT_NAMES:
        x = out["stored"][k]
        none = sum(x["none"].values())
        echo(f"  {text}: stored {x['stored']} · with a graded row {x['graded']} · with none {none}"
             + (" (" + " · ".join(f"{st} {n}" for st, n in sorted(x["none"].items())) + ")" if none else ""))
    echo(f"  on 2026-12-14 UTC (in neither set, 3(e)): stored {out['stored']['day']} · with no kickoff stored: "
         f"{out['stored']['no_kickoff']}")
    stale = sum(1 for m in out["members"] if m["stale"])
    echo(f"MEMBERS SO FAR: {len(out['members'])} · the look back {len(rd['look'])} · the forward cut "
         f"{len(rd['forward'])} · with a stale stamp {stale} (counted, never dropped)")
    g, c = rd["gate"], rd["confirm"]
    gate_line = (f"THE GATE READ (716 item 3(b), 3(c)): {len(g['members'])} members, {GATE_N} needed (from the look back "
                 f"{g['from_look']}, from the forward cut {len(g['members']) - g['from_look']}) · pending "
                 f"{g['pending']}")
    out["verdicts"] = {"gate": NO_VERDICT, "confirm": NO_VERDICT}
    if not (read_form and g["reached"]):
        echo(gate_line + (" · its number is not reached: counts only (3(g))" if read_form else ""))
    else:
        v = gate_verdict(g["members"])
        ex = exact_sums(g["members"])
        out["verdicts"]["gate"] = v
        echo(gate_line)
        for m in g["members"]:
            echo(_member(m))
        for line in _table_lines("the gate read", g["members"]) + _cell_lines(g["members"]):
            echo(line)
        echo(f"  COMPUTED VERDICT, the gate read: {v} (PASS when the members number {GATE_N} or more and z is greater "
             f"than {GATE_Z}; exactly {GATE_Z} rejects. Compared exactly on the stored prices: d = hits - sum(q + A) = "
             f"{ex['hits']} - {dec(ex['S'])} = {dec(ex['d'])}; PASS needs d > 0 and d^2 = {dec(ex['d'] ** 2)} greater "
             f"than {GATE_Z}^2 x sum q(1 - q) = {dec(GATE_Z_EXACT ** 2 * ex['V'])})")
    conf_line = (f"THE CONFIRMATION (716 item 3(d)): {len(c['members'])} of {CONFIRM_N} forward members after the gate "
                 f"read's last · pending {c['pending']}")
    gv = out["verdicts"]["gate"]
    if not g["reached"]:
        echo(conf_line + " · it follows the gate read, whose number is not reached")
    elif read_form and gv == REJECTED:
        echo(conf_line + " · closed (gate REJECTED): no figure of its own")
    elif not (read_form and c["reached"]):
        echo(conf_line + (" · its number is not reached: counts only (3(g))" if read_form else ""))
    else:
        v = confirm_verdict(c["members"])
        ex = exact_sums(c["members"])
        out["verdicts"]["confirm"] = v
        echo(conf_line)
        for m in c["members"]:
            echo(_member(m))
        for line in _table_lines("the confirmation", c["members"]) + _cell_lines(c["members"]):
            echo(line)
        echo(f"  COMPUTED VERDICT, the confirmation: {v} (PASS when the hits are greater than the sum of (q + A) over "
             f"the {CONFIRM_N}; a tie rejects. Compared exactly on the stored prices: hits {ex['hits']} against "
             f"{dec(ex['S'])})")
    counts = {"form": "read" if read_form else "counts", "source": res["label"], "matches": len(res["rows"]),
              "rows_read": res["rows_read"], "left": {k: len(v) for k, v in left.items()},
              "members": len(out["members"]), "look_back": len(rd["look"]), "forward": len(rd["forward"]),
              "stale": stale, "teams_differ": len(td), "stored": out["stored"], "gate": {"members": len(g["members"]), "pending": g["pending"]},
              "confirm": {"members": len(c["members"]), "pending": c["pending"]}}
    if read_form:                                     # the counts form computes no verdict (3(g))
        counts["verdicts"] = out["verdicts"]
    echo("PL-NO-SIDE-SHADOW-RECEIPT " + json.dumps(counts, sort_keys=True))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="addendum 716 item 5: the PL no-side shadow (desk-no-side-shadow-v1), "
                                             "read-only and unstaked")
    ap.add_argument("--db", default=None, help="the database: the app's configured file, or a .backup copy outside "
                                               "data/ (opened mode=ro&immutable=1); default the configured file")
    ap.add_argument("--exports", default="exports", help="the exports directory: the closing files and the results "
                                                         "files' cross-check (default exports)")
    ap.add_argument("--read", action="store_true", help="the read form (716 item 5(b)); default the counts form")
    a = ap.parse_args(argv)
    from src.walters import db_copy
    from src.walters.venue_quote_age import Refused
    try:
        report(a.exports, a.db, a.read)
    except (Refused, db_copy.CopyRefused) as e:       # a refused open: one line, exit 2, nothing read
        print(str(e))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
