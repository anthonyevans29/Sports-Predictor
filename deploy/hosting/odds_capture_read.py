"""THE CAPTURE's READ (ARCHITECT 2026-12-03, addendum 645 item 3(h); 654 item 2 Q9 and Q10). Host only, read-only.

    python deploy/hosting/odds_capture_read.py

The read's form is fixed by 645 item 3(h) before any capture line existed: "at the 40th Premier League close captured,
and apart at the 40th NFL close: for the side the Desk priced, our reference less the capture's de-vigged average, as
the middle and the 90th centile of its size, in three bands of our own books' age at the close (under 60 minutes, 60
to 180, over 180); the same for Kalshi less the capture; and the count of closes where the Desk's rule, run on the
exported row with the reference swapped, gives another call. It moves no bar and places no order." Q9: "ITS OWN SMALL
PR, read-only code." Q10: "THE SIDE IS desk.pick. The changed-call count for the NFL reads the hold's would_call, on a
line of its own that says the NFL is market-only and no call exists to change."

COUNTS AND DIFFERENCES ONLY. Nothing of the service's answer is printed: no name, no book, no price, no event id, no
header. Nothing is written anywhere: no receipt, no file, no database (none is opened). Exit 0 when read; 2 when
refused, nothing read. The last line is ODDS-CAPTURE-READ {json}.

WHAT IT READS
  * The capture's file, by odds_capture.capture_path() (the capture's own file setting, its refusals as they are).
    Each line is read as bytes and parsed alone; a line that does not parse is counted (torn) and never read further.
  * Its game lines (odds_capture.game_line): match_id, run_id, closing_file, kickoff ("...Z", ours, from our database
    at the ask), asked_at, books [{key, prices [{price, side}]}]. A game captured twice (a start paged twice, closing.py
    write_closing_file) counts once, by its LAST line in the file (the later page is the close, addendum 41 item 3),
    chosen before any join: if that line's page cannot be read, the game is counted apart and no earlier line stands
    in for it.
  * Each line's closing file: exports/<name> when its closing block's run_id is the line's, else the earlier page that
    closing.py kept at logs/<run_id>.<name>; neither -> counted apart. Only a regular file of that exact name is
    opened, never a symlink. The row is the page's row with that match_id.
  * THE ORDER and THE 40th: a family's closes are ordered by our kickoff, then match id; the read takes the first 40.
    Every close captured holds its place, those counted apart included: a close whose page cannot be read is still its
    family's (the family its closing file's name carries) and is counted apart there. Before the 40th it prints a FIRST LOOK that rules nothing (653 item 4; the plan's (j)); after it, the closes past
    the 40th are counted and not read.

HOW EACH FIGURE IS MADE
  * THE SIDE: the published desk.pick (Q10). A row without one (a withheld row) is counted apart.
  * THE CAPTURE's DE-VIGGED AVERAGE: src.walters.close.close_1x2 itself, our close's own contract, run on the game
    line's books as rows (bookmaker = the book's key, selection = the price's side, price_decimal = the price, captured
    at asked_at, cutoff our kickoff): complete books only (every outcome of the family priced above 1.0), each book
    de-vigged by its own booksum, then the plain mean. A price that is not a finite number counts as not quoted.
    No complete book: the capture is UNPRICED for that game, counted apart.
  * OUR REFERENCE: soccer market.selections[pick].fair_prob; NFL market.fair_prob[pick] when fair_source is "1X2"
    (src/walters/export.py; src/walters/nfl_predict.py). Absent: no reference figure, counted. A value that is not a
    finite number is read as absent, never as a figure (law 4); so is a Kalshi value.
  * KALSHI: desk_policy.kal_from_prediction on the row, the Desk's own read (soccer market.kalshi.prob when
    normalized; NFL kalshi_prob and its complement). Absent: no Kalshi figure, counted. The raw values are read
    first: a value that is not a number from 0 to 1 (a string or a bool, which that helper's float() would make a
    price; a number out of range, which it never checks), or a normalized flag that is not a bool, is no figure,
    counted apart. Soccer's Kalshi is always read on its three legs, whatever our own draw reference holds.
  * A DIFFERENCE is (ours less the capture's) on the pick, in percentage points, our side as exported (4 places), the
    capture's unrounded. Its SIZE is its absolute value. THE MIDDLE is the median (the mean of the two middle sizes on
    an even count); THE 90th CENTILE is the nearest rank, the ceil(0.9 n)-th smallest size.
  * OUR BOOKS' AGE: our kickoff less market.books_source_updated_at (close.book_capture_fields: the oldest provider
    stamp over the rows the close priced), in minutes, as close.stamp_age_hours measures it (the plan's (h)). The
    bands: under 60; 60 to 180 inclusive; over 180. A null stamp or one after kickoff has no band: counted apart.
  * WHICH STOOD CLOSER (ARCHITECT 2026-12-11, addendum 700 item 2(d), ruled before any capture line existed): "for
    each family, of the closes that hold both figures, on how many Kalshi's size on the pick was the smaller, on how
    many ours was, and how many were equal. Counts only." A close holds both figures when it has a band, our
    reference less the capture and Kalshi less the capture (the two sizes the bands hold); the two sizes are compared
    at 6 places of a point, far below the 0.01 point the exports round a probability to, so float noise never splits
    a tie (ours and Kalshi the same distance from the capture on either side is equal).
  * THE CHANGED CALL, only on a row whose exported reference is whole (soccer: the three selections' fair_prob; NFL:
    fair_source "1X2" with HOME and AWAY), since a reference is swapped, never added; any other row is counted apart.
    The Desk's rule (desk_policy.evaluate) runs twice on the row alone, under its page's as_of, counts and unit basis
    (desk_policy.rescore's way, the file's own unit, never a day file, never the clock: the unit of the page's order
    lines, else desk_meta.unit, which every page carries, since a page of PASS rows, every NFL page among them, has no
    order line; a page whose as_of or unit does not read is counted apart, never re-run at a guessed unit): once as
    exported, once with our reference replaced by the capture's de-vigged average rounded to 4 places as the exports
    round it (soccer: the three selections' fair_prob; NFL: fair_prob HOME and AWAY with fair_source "1X2", and its
    market_divergence_pp and quarantine recomputed exactly as nfl_predict does, since the NFL quarantine reads them).
    Nothing else of the row moves: the model, the book count, Kalshi, the legs. Soccer compares the call; the NFL
    compares the market-only hold's call (would_call), on its own line. The first run must give the page's own call:
    a row where it does not is counted apart and never counted as changed.

ANY OTHER UNKNOWN: a close whose figures cannot be made from what the files hold (a value of a shape no writer of
ours writes) is counted apart by its error's type, never a crash and never a figure.

THE FENCE: no code of the repo but this file names it (no import, no child argv, no unit, no timer; its tests and
the docs may: tests/test_odds_capture_read.py pins it); it imports odds_capture for the file's path, never the reverse. It names
neither the capture's file setting nor its tables' setting.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sp_common as c  # noqa: E402
import odds_capture as oc  # noqa: E402

TAG = "ODDS-CAPTURE-READ"
AT = 40                                                 # 645 item 3(h): the 40th close, each family apart
FAMILIES = ("SOCCER", "NFL")
LABEL = {"SOCCER": "PREMIER LEAGUE", "NFL": "NFL"}
OUTCOMES = {"SOCCER": ("HOME", "DRAW", "AWAY"), "NFL": ("HOME", "AWAY")}
BANDS = ("under 60 minutes", "60 to 180", "over 180")   # 645 item 3(h)
AGE_FIELD = "books_source_updated_at"                   # the plan's (h): stamp against kickoff (close.stamp_age_hours)
NFL_QUARANTINE_PP = 15.0                                # nfl_predict: abs(market_divergence_pp) >= 15.0
_NAME = re.compile(r"closing_[A-Za-z0-9_.:-]+\.json")
_RUN = re.compile(r"[A-Za-z0-9_.:-]+")


class Refused(Exception):
    pass


# -------------------------------------------------------------------------------------------------------- reading --
def _utc(s) -> datetime | None:
    """An ISO time as naive UTC (the close contract's form, close._naive_utc); None when it does not read."""
    if not isinstance(s, str) or not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d
    except (ValueError, OverflowError):
        return None


def _num(v) -> float | None:
    """A finite number (never a bool, a string or NaN), else None: law 4, an unknown is never a figure."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        v = float(v)
    except OverflowError:
        return None
    return v if math.isfinite(v) else None


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def read_lines(p: Path) -> tuple[list[dict], int]:
    """(the lines that parse as objects, the count of lines that do not). Bytes, one line at a time."""
    out, torn = [], 0
    with open(p, "rb") as f:
        for raw in f:
            text = raw.decode("utf-8", "replace").strip()
            if not text:
                continue
            try:
                d = json.loads(text)
            except (ValueError, RecursionError):   # RecursionError: JSON nested past the interpreter's limit
                torn += 1
                continue
            if isinstance(d, dict):
                out.append(d)
            else:
                torn += 1
    return out, torn


def _load(p: Path):
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


def closing_doc(rel, run_id, cache: dict):
    """This run's own closing page: exports/<name> when its closing.run_id is run_id, else logs/<run_id>.<name> (the
    earlier page closing.py keeps on a second page). None when neither is this run's, and at once when either is not a
    string (a list or an object is no cache key, and no writer of ours writes one)."""
    if not isinstance(rel, str) or not isinstance(run_id, str):
        return None
    key = (rel, run_id)
    if key in cache:
        return cache[key]
    doc = None
    if _RUN.fullmatch(run_id):
        parts = rel.split("/")
        if len(parts) == 2 and parts[0] == "exports" and _NAME.fullmatch(parts[1]):
            for p in (c.REPO / "exports" / parts[1], c.REPO / "logs" / f"{run_id}.{parts[1]}"):
                try:                       # a name past the file system's limit (ENAMETOOLONG) is a page not found
                    if p.is_symlink() or not p.is_file():
                        continue
                except OSError:
                    continue
                d = _load(p)
                if d is not None and isinstance(d.get("closing"), dict) and d["closing"].get("run_id") == run_id:
                    doc = d
                    break
    cache[key] = doc
    return doc


_FAMILY_OF_NAME = re.compile(r"exports/closing_(SOCCER|NFL)_[A-Za-z0-9_.:-]*\.json")


def name_family(rel) -> str | None:
    """The family a closing file's name carries (closing.closing_name: closing_<FAM>_<start>.json), so a close whose
    page cannot be read still counts as its family's close captured."""
    m = _FAMILY_OF_NAME.fullmatch(rel) if isinstance(rel, str) else None
    return m.group(1) if m else None


def _row(doc: dict, mid):
    rows = doc.get("predictions")
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and r.get("match_id") == mid:
            return r
    return None


def closes(lines: list[dict], apart: dict) -> dict:
    """{family: [close, ...]} ordered by our kickoff then match id; one close per game, its last line in the file."""
    cache: dict = {}
    last: dict = {}
    seen = Counter()
    for ln in lines:                       # the close is the game's LAST line, chosen before any join (match ids are
        if ln.get("type") != "game":       # one table's, so one key across both families)
            continue
        mid = ln.get("match_id")
        if not isinstance(mid, int) or isinstance(mid, bool) or _utc(ln.get("kickoff")) is None:
            apart["game line unreadable"] += 1
            continue
        seen[mid] += 1
        last[mid] = ln
    for n in seen.values():
        if n > 1:
            apart["game captured again (its last line read)"] += n - 1
    out = {f: [] for f in FAMILIES}
    for mid, ln in last.items():
        named = name_family(ln.get("closing_file"))
        doc = closing_doc(ln.get("closing_file"), ln.get("run_id"), cache)
        fam = doc["closing"].get("family") if doc is not None else named
        if fam not in FAMILIES:
            apart["closing page of no family read" if doc is None else "closing page of another family"] += 1
            continue
        x = {"line": ln, "doc": doc, "row": None, "family": fam, "match_id": mid, "kickoff": _utc(ln["kickoff"]),
             "apart": None}
        if doc is None:                      # still one of its family's closes captured: it holds its place in the 40
            x["apart"] = "closing page not found for the line's run"
        else:
            x["row"] = _row(doc, mid)
            if not isinstance(x["row"], dict):
                x["apart"] = "game not on its closing page"
        out[fam].append(x)
    for f in out:
        out[f].sort(key=lambda x: (x["kickoff"], x["match_id"]))
    return out


# -------------------------------------------------------------------------------------------------------- figures --


def capture_fair(line: dict, kickoff: datetime, outcomes: tuple) -> dict | None:
    """The capture's de-vigged average by our close's own function (close.close_1x2). None: unpriced."""
    from src.walters.close import close_1x2
    asked = _utc(line.get("asked_at"))
    rows = []
    books = line.get("books")
    for b in books if isinstance(books, list) else []:
        if not isinstance(b, dict) or not isinstance(b.get("key"), str):
            continue
        prices = b.get("prices")
        for pr in prices if isinstance(prices, list) else []:
            if not isinstance(pr, dict) or not isinstance(pr.get("side"), str):
                continue
            rows.append(SimpleNamespace(market="1X2", bookmaker=b["key"], selection=pr["side"].upper(), line=None,
                                        price_decimal=_num(pr.get("price")), captured_at=asked))
    if asked is None or not rows:
        return None
    cl = close_1x2(rows, kickoff, outcomes)
    return (cl or {}).get("fair")


def our_reference(fam: str, row: dict) -> dict:
    """Our exported reference per side, each a finite number or None (soccer's selections; the NFL's 1X2 close)."""
    mk = _dict(row.get("market"))
    if fam == "SOCCER":
        sel = _dict(mk.get("selections"))
        return {k: _num(_dict(sel.get(k)).get("fair_prob")) for k in OUTCOMES[fam]}
    if mk.get("fair_source") != "1X2":
        return {}
    fp = _dict(mk.get("fair_prob"))
    return {k: _num(fp.get(k)) for k in OUTCOMES[fam]}


def _price(v) -> bool:
    n = _num(v)
    return n is not None and 0.0 <= n <= 1.0


def kalshi_raw_ok(row: dict) -> bool:
    """The row's raw Kalshi values are prices (numbers 0 to 1) or absent, read BEFORE the Desk's own helper, whose
    float() would make a string or a bool a price and which checks no range (law 4: an unknown is never a figure).
    The row's kalshi_prob; market.kalshi's normalized flag (a bool or absent: "false" is truthy to the helper) and
    each value of its prob. The writers: nfl_predict's round(kal["home"], 4); export's prob, normalized to 1."""
    raw = row.get("kalshi_prob")
    if raw is not None and not _price(raw):
        return False
    k = _dict(row.get("market")).get("kalshi")
    if k is None:
        return True
    if not isinstance(k, dict):
        return False
    if k.get("normalized") is not None and not isinstance(k.get("normalized"), bool):
        return False
    prob = k.get("prob")
    if prob is None:
        return True
    if not isinstance(prob, dict):
        return False
    return all(v is None or _price(v) for v in prob.values())


def whole(fam: str, ours: dict) -> bool:
    """The exported reference is whole: every side of the family priced (what a swap replaces, never adds)."""
    return all(ours.get(k) is not None for k in OUTCOMES[fam])


def band(kickoff: datetime, row: dict) -> str | None:
    st = _utc(_dict(row.get("market")).get(AGE_FIELD))
    if st is None:
        return None
    age = (kickoff - st).total_seconds() / 60.0
    if age < 0:
        return None
    return BANDS[0] if age < 60 else (BANDS[1] if age <= 180 else BANDS[2])


def swapped_row(fam: str, row: dict, cap: dict) -> dict:
    """The exported row with our reference replaced by the capture's, as the exports round it; nothing else moves
    but the NFL's divergence and quarantine, which nfl_predict derives from that reference."""
    r = json.loads(json.dumps(row))
    r.pop("desk", None)
    mk = _dict(r.get("market"))
    if fam == "SOCCER":
        sel = _dict(mk.get("selections"))
        mk["selections"] = {k: {**(sel.get(k) if isinstance(sel.get(k), dict) else {}), "fair_prob": round(cap[k], 4)}
                            for k in OUTCOMES[fam]}
    else:
        mk["fair_prob"] = {k: round(cap[k], 4) for k in OUTCOMES[fam]}
        mk["fair_source"] = "1X2"
        p_home = _num(_dict(r.get("prediction")).get("home_win_prob"))
        div = round((p_home - mk["fair_prob"]["HOME"]) * 100, 1) if p_home is not None else None
        r["market_divergence_pp"] = div
        r["quarantine"] = div is not None and abs(div) >= NFL_QUARANTINE_PP
    r["market"] = mk
    return r


CLOSER = ("kalshi", "ours", "equal")                    # 700 item 2(d): the three counts, in that order


def which_closer(ref_pp: float, kal_pp: float) -> str:
    """700 item 2(d): which of the two sizes on the pick is the smaller, ours less the capture or Kalshi less it."""
    r, k = round(abs(ref_pp), 6), round(abs(kal_pp), 6)
    return CLOSER[0] if k < r else (CLOSER[1] if r < k else CLOSER[2])


def _call(c_: dict) -> str | None:
    hold = c_.get("mktOnlyHold")
    return (hold or {}).get("call") if hold else c_.get("call")


class NoRerun(Exception):
    """The page cannot be re-run as it was made: counted apart, never re-run at a guessed clock or unit."""


_USD = re.compile(r"1u = \$([0-9.]+)")


def page_unit(doc: dict) -> dict:
    """The unit the page was sized under: its order lines' (desk_policy.file_unit_basis, rescore's read), else its
    desk_meta.unit (annotate's unit_meta, on every page: a page of PASS rows has no order line)."""
    from src.walters import desk_policy as dp
    basis = dp.file_unit_basis(doc)
    if basis is not None:
        return basis
    u = _dict(_dict(doc.get("desk_meta")).get("unit"))
    label = u.get("label")
    m = _USD.fullmatch(label) if isinstance(label, str) else None
    if m:
        try:
            return dp.unit_basis_usd(float(m.group(1)), state="file")
        except ValueError:
            pass
    if label == dp.UNIT_UNREAD_LABEL:
        return dp.unit_unread(dp.UNIT_UNREAD_TEXT, state="file")
    if label == dp.LEGACY_CONTRACTS_LABEL:
        return dict(dp.LEGACY_CONTRACTS_BASIS, state="file")
    raise NoRerun("the page's unit does not read (not re-run)")


def rerun(doc: dict, row: dict) -> str | None:
    """The Desk's call on the row alone, at its page's as_of, counts and unit (desk_policy.rescore's way)."""
    from src.walters import desk_policy as dp
    meta = _dict(doc.get("desk_meta"))
    now = _utc(meta.get("as_of"))
    if now is None:
        raise NoRerun("the page's as_of does not read (not re-run)")
    basis = page_unit(doc)
    now_ms = (now - datetime(1970, 1, 1)).total_seconds() * 1000.0
    one = {k: v for k, v in doc.items() if k not in ("predictions", "desk_meta", "closing")}
    one["predictions"] = [row]
    with dp.unit_override(basis):
        calls = dp.evaluate(one, now_ms, _dict(meta.get("counts")))["calls"]
    return _call(calls[0][1]) if calls else None


def published(fam: str, row: dict) -> str | None:
    d = _dict(row.get("desk"))
    if fam == "NFL":
        return _dict(d.get("market_only_hold")).get("would_call") if d.get("market_only_hold") else d.get("call")
    return d.get("call")


def size_stats(xs: list[float]) -> dict:
    s = sorted(abs(x) for x in xs)
    n = len(s)
    if not n:
        return {"n": 0, "middle": None, "p90": None}
    mid = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    return {"n": n, "middle": round(mid, 2), "p90": round(s[math.ceil(0.9 * n) - 1], 2)}


def one_close(fam: str, x: dict, dp) -> dict:
    """One close's figures: {band, ref, kal, call: (base, swapped) or None, apart: [reasons]}. Raises NoRerun when its
    page cannot be re-run; every figure of a close that raises is dropped with it."""
    row, doc = x["row"], x["doc"]
    out = {"band": None, "ref": None, "kal": None, "call": None, "apart": []}
    if x.get("apart"):
        out["apart"].append(x["apart"])
        return out
    pick = _dict(row.get("desk")).get("pick")
    if pick not in OUTCOMES[fam]:
        out["apart"].append("no side priced (withheld or no Desk pick)")
        return out
    cap = capture_fair(x["line"], x["kickoff"], OUTCOMES[fam])
    if not cap or any(_num(cap.get(k)) is None for k in OUTCOMES[fam]):
        out["apart"].append("capture unpriced (no complete book)")
        return out
    ours = our_reference(fam, row)
    fair = {k: v for k, v in ours.items() if v is not None}
    kal_ok = kalshi_raw_ok(row)
    # The helper reads its third argument only for whether a DRAW leg is wanted (desk_policy.kal_from_prediction):
    # soccer is always three legs, so a page whose own draw reference is absent never gets a two-leg Kalshi.
    legs = {"DRAW": 1.0} if fam == "SOCCER" else (fair or None)
    k = dp.kal_from_prediction(row, _dict(row.get("market")), legs) if kal_ok else None
    kp = _num(_dict(k).get(pick))
    out["band"] = band(x["kickoff"], row)
    if out["band"] is None:
        out["apart"].append("our books' age unknown (no band)")
    else:
        if ours.get(pick) is not None:
            out["ref"] = (ours[pick] - cap[pick]) * 100
        else:
            out["apart"].append("our reference absent")
        if kp is not None:
            out["kal"] = (kp - cap[pick]) * 100
        elif not kal_ok:
            out["apart"].append("Kalshi value not a price")
        else:
            out["apart"].append("Kalshi absent")
    if not whole(fam, ours):
        out["apart"].append("our reference not whole: nothing to swap (not re-run)")
        return out
    base = rerun(doc, json.loads(json.dumps({kk: vv for kk, vv in row.items() if kk != "desk"})))
    if base is None or base != published(fam, row):
        out["apart"].append("re-run differs from the page (not counted as changed)")
        return out
    out["call"] = (base, rerun(doc, swapped_row(fam, row, cap)))
    return out


def read_family(fam: str, cl: list[dict]) -> dict:
    from src.walters import desk_policy as dp
    used, later = cl[:AT], max(0, len(cl) - AT)
    apart = Counter()
    ref = {b: [] for b in BANDS}
    kal = {b: [] for b in BANDS}
    changed, reran, moves = 0, 0, Counter()
    closer = Counter({k: 0 for k in CLOSER})
    for x in used:
        try:
            got = one_close(fam, x, dp)
        except NoRerun as e:
            apart[str(e)] += 1
            continue
        except Exception as e:  # noqa: BLE001 - law 4: a shape no writer of ours writes is counted, never a crash
            apart[f"close unreadable ({type(e).__name__})"] += 1
            continue
        for key in got["apart"]:
            apart[key] += 1
        if got["band"] is not None:
            if got["ref"] is not None:
                ref[got["band"]].append(got["ref"])
            if got["kal"] is not None:
                kal[got["band"]].append(got["kal"])
            if got["ref"] is not None and got["kal"] is not None:
                closer[which_closer(got["ref"], got["kal"])] += 1
        if got["call"] is not None:
            base, new = got["call"]
            reran += 1
            if new != base:
                changed += 1
                moves[f"{base}->{new}"] += 1
    return {"captured": len(cl), "read": len(used), "later_not_read": later, "first_look": len(cl) < AT,
            "reference": {b: size_stats(v) for b, v in ref.items()},
            "kalshi": {b: size_stats(v) for b, v in kal.items()},
            "closer": {"both": sum(closer.values()), **{k: closer[k] for k in CLOSER}},
            "changed": changed, "rerun": reran, "moves": dict(sorted(moves.items())), "apart": dict(sorted(apart.items()))}


# ---------------------------------------------------------------------------------------------------------- print --
def _fig(s: dict) -> str:
    if not s["n"]:
        return "n 0"
    return f"n {s['n']}, middle {s['middle']:.2f}pp, 90th centile {s['p90']:.2f}pp"


def report(res: dict, echo=print) -> None:
    echo("ODDS CAPTURE READ (645 item 3(h)): counts and differences only. It moves no bar and places no order.")
    echo(f"FILE: {res['lines']} lines read, {res['torn']} that do not parse; "
         f"apart before the families: {json.dumps(res['apart'], sort_keys=True)}")
    for fam in FAMILIES:
        r = res["families"][fam]
        head = f"{LABEL[fam]}: closes captured {r['captured']}"
        if r["first_look"]:
            head += f", read {r['read']} of {AT}: A FIRST LOOK, before the {AT}th close; it rules nothing"
        else:
            head += f", read at the {AT}th close ({r['later_not_read']} later closes not read)"
        echo(head)
        echo(f"  apart: {json.dumps(r['apart'], sort_keys=True)}")
        echo("  OUR REFERENCE LESS THE CAPTURE, size on the Desk's pick, by our books' age at kickoff:")
        for b in BANDS:
            echo(f"    {b}: {_fig(r['reference'][b])}")
        echo("  KALSHI LESS THE CAPTURE, size on the Desk's pick, by our books' age at kickoff:")
        for b in BANDS:
            echo(f"    {b}: {_fig(r['kalshi'][b])}")
        w = r["closer"]
        echo(f"  WHICH STOOD CLOSER TO THE CAPTURE (addendum 700 item 2(d)), of the {w['both']} closes holding both "
             f"figures: Kalshi's size the smaller on {w['kalshi']}, ours on {w['ours']}, equal on {w['equal']}")
        moves = json.dumps(r["moves"], sort_keys=True)
        if fam == "NFL":
            echo("  NFL IS MARKET-ONLY (addendum 214): NO CALL EXISTS TO CHANGE. The market-only hold's would_call, "
                 f"re-run with the reference swapped, changes on {r['changed']} of {r['rerun']} re-run {moves}")
        else:
            echo(f"  CHANGED CALLS (the Desk's rule on the exported row with the reference swapped): {r['changed']} "
                 f"of {r['rerun']} re-run {moves}")


def read(echo=print) -> dict:
    try:
        p = oc.capture_path()
    except oc.Refusal as e:
        raise Refused(f"{e.code}: {e.detail}") from None
    except ValueError as e:
        raise Refused(f"BAD_FILE: {e}") from None
    if not p.is_file():
        raise Refused("NO_CAPTURE: the capture's file does not exist (nothing captured yet, or the wrong path)")
    try:
        lines, torn = read_lines(p)
    except OSError as e:
        raise Refused(f"UNREADABLE: {type(e).__name__}") from None
    if str(c.REPO) not in sys.path:
        sys.path.insert(0, str(c.REPO))
    apart = Counter()
    by = closes(lines, apart)
    res = {"lines": len(lines) + torn, "torn": torn, "apart": dict(sorted(apart.items())),
           "families": {f: read_family(f, by[f]) for f in FAMILIES}}
    report(res, echo)
    return res


def main(argv=None, echo=print) -> int:
    ap = argparse.ArgumentParser(prog="odds_capture_read.py", description=__doc__.split("\n\n")[0])
    ap.parse_args(argv)
    c.load_host_env()
    try:
        res = read(echo)
    except Refused as e:
        echo(f"ODDS CAPTURE READ REFUSED: {e} (nothing read)")
        echo(TAG + " " + json.dumps({"refused": str(e)}, sort_keys=True))
        return 2
    echo(TAG + " " + json.dumps(res, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
