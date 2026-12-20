"""
THE ONE-CAPTURE COUNT (ARCHITECT 2026-12-20, addendum 736 item 4(e)4 and 4(e)6; 737 items 2(e) and 2(f); 738 items
4(e)7 and 4(e)8; Refs #1312), READ-ONLY. Counts only.

736 item 4(e)4, verbatim: "A READ-ONLY COUNT ships with it (the architect runs it on a host copy by 198 6(ii)): of the
stored pre-kickoff boards, how many were priced from legs of more than one capture, by competition and month. Counts
only." 4(e)6 keeps two reports apart, in the PR body and in the count: (i) CLASS CHANGES by direction (PASS to PLAY,
PLAY to PASS, units down, units up); (ii) EXECUTABLE-ORDER CHANGES (a limit gained, lost or repriced; the count
changed): "A PLAY with no limit is a class and never an executable order." 737 item 2(e): the count reads the host's
stored closing pages beside the boards; 2(f): where a PASS to PLAY row exists, the operator sees the count before the
tag. 738 item 4(e)7: the executable-order report compares the ticker and the contract side, and an instrument change
is its own kind. 4(e)8: the comparison reads the venue engine's held verdict (eligible, kind, reason, with side and
divergence) and the published call; "held-verdict changes" is its own line in the class report. 737 item 2(c): the
rule has its own switch (src/walters/venue.ONE_CAPTURE_RULE) so that this count reads both arms: every reading here
runs the readers themselves, once with the rule on and once inside venue.one_capture_rule_off().

WHAT IT READS (law 1: every name read from the code at this PR's head):
- THE BOARDS (--db COPY, the standing copy fence: src/walters/db_copy.check_copy, opened by db_copy.connect_copy through
  mode=ro with immutable=1; sha256 and sidecars checked again after the read). odds_snapshots rows with source
  'kalshi' (kalshi_sync's writer), joined to matches (utc_date, sport) and competitions (code), strictly before
  kickoff (the readers' in-play rule). A game's legs are HOME and AWAY, with DRAW too where the sport is SOCCER (the
  readers' three_way: export.py three_way=(sport == SOCCER), _fixture_row's _soccer, window.py _is_soccer). A CAPTURE
  is an exact captured_at (a sync stamps every leg it stores with one `now`). A BOARD is one capture of a game, read as
  of that capture, in the two arms: OFF, each leg's newest row at or before it (the readers before the rule); ON, the
  capture's own legs alone (venue.one_capture). PRICED is venue.kalshi_home_prob's test: every leg, each with a
  devig_prob, the sum above 0. A board PRICED FROM LEGS OF MORE THAN ONE CAPTURE is one the OFF arm prices while the
  ON arm does not (its capture lacks a leg, or holds one with no price; each named). A game's FINAL board is its last
  capture before kickoff: the one every reader read at the bell. A game whose legs are mismatched (kalshi_legs.
  mismatched on the copy's own connection, addendum 37 item 3) is counted apart: no reader reads its legs.
- THE PAGES (--exports DIR, optional: the machine's exports/ or the exports mirror's <role>/<date>/; a folder named
  latest and every symbolic link are never read): the closing pages (closing_<FAMILY>_<start>.json, the newest copy
  per start, exec_non_positive_receipt's rule), the fixtures files whose rows carry a desk block (fixtures_<code>_
  <label>.json, SP_DESK_CALLS), and the window card (window_24h.json, each copy by its exported_at). Each row's game
  on the copy is found by its match id, its teams and kickoff checked (else counted "not on the copy"). Its Kalshi
  rows are those the page could have read: before kickoff and at or before the page's exported_at. The row's Kalshi
  fields are rebuilt in both arms by the readers the exports call (venue.kalshi_home_prob, latest_kalshi_by_selection,
  kalshi_exec, venue_gap, kalshi_legs_captured_at, export._summarize_kalshi), assembled as nfl_predict.py, the
  predictions export and _fixture_row assemble them (each assembler below names its lines; the tests pin it against
  the exports themselves); every other field stays as the page holds it. The Desk is recomputed on each arm at the
  page's own as_of, counts and unit, under unit_override so no day file is ever read (page_unit_basis: the page's
  order lines' label, desk_policy.file_unit_basis, rescore's read; else desk_meta.unit's label, which annotate writes
  on every page, one with no order included; else the reference fill, unit_unread; the card holds no unit and is
  read at the reference fill, the same in both arms; the figure sizes the recomputed orders and is never printed;
  counts as desk_meta holds them): the closing and fixtures pages by desk_policy.annotate, the card's rows by
  window_venue (desk_venue). OFF is compared with ON. The page's own published block is compared with OFF on one
  CONTROL line only (code or reading drift since the page was written), never in either report.
  The closing pages hold model rows only: the venue engine returns before its hold on them, so their held-verdict
  line is zero by construction; the held verdicts live on the fixtures and the card. Both layers are read (738 item
  3(b)): a Desk row's published call (class_change) and a card row's published verdict (card_change: VENUE where
  eligible, else PASS) go in the class report; the engine's own verdict under a hold goes on the held line. The CLOSING_HOLDS verdict
  (closing.hold_for) is in the run receipt, not the page, and is not read.

WHAT IT PRINTS: counts by competition and by month (the America/New_York calendar month of the kickoff), never a
match id, a team, a price, a ticker, an amount or a unit. The last line is ONE-CAPTURE-COUNT {json}.
Exit 0 done; 2 refused, nothing reported.

    python3 scripts/one_capture_count.py --db COPY
    python3 scripts/one_capture_count.py --db COPY --exports /opt/sports-predictor/exports
Python 3.10 is the floor (CONTRIBUTING.md).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True      # nothing written: no __pycache__ of the repo's code

import argparse  # noqa: E402
import copy as _copy  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
from collections import Counter, defaultdict  # noqa: E402
from contextlib import nullcontext  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace as NS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TAIL = "ONE-CAPTURE-COUNT"
TZ = "America/New_York"
ARMS = ("off", "on")
TWO, THREE = ("HOME", "AWAY"), ("HOME", "DRAW", "AWAY")
READS = {"competitions": {"id", "code"},
         "matches": {"id", "sport", "competition_id", "utc_date", "home_team_id", "away_team_id"},
         "teams": {"id", "name"},
         "odds_snapshots": {"id", "match_id", "source", "selection", "captured_at", "devig_prob", "yes_bid",
                            "yes_ask"}}
CLOSING = re.compile(r"^closing_([A-Z0-9]+)_(\d{4}-\d{2}-\d{2})T(\d{4})Z\.json$")
FIXTURES = re.compile(r"^fixtures_([A-Za-z0-9]+)_(.+)\.json$")
CARD = "window_24h.json"
CLASS_KINDS = ("PASS→PLAY", "PLAY→PASS", "units down", "units up")
ORDER_KINDS = ("limit gained", "limit lost", "repriced", "count changed", "instrument changed")
HELD_KINDS = ("held present → absent", "held absent → present", "held verdict differs")


class CountRefused(RuntimeError):
    """A refused read: exit 2, nothing reported."""


def _arm(arm: str):
    from src.walters.venue import one_capture_rule_off
    return one_capture_rule_off() if arm == "off" else nullcontext()


def parse_utc(v) -> datetime | None:
    """A stored or exported instant as naive UTC (the store's form); None when absent or unreadable (law 4)."""
    if v is None:
        return None
    if isinstance(v, datetime):
        d = v
    else:
        try:
            d = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def month(d: datetime | None) -> str:
    """The America/New_York calendar month of a naive-UTC instant."""
    if d is None:
        return "(no kickoff)"
    from zoneinfo import ZoneInfo
    return d.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(TZ)).strftime("%Y-%m")


def legs_for(sport) -> tuple:
    return THREE if str(sport or "").upper() == "SOCCER" else TWO


# ---- the copy -------------------------------------------------------------------------------------------------------

def check(db) -> Path:
    """db_copy.check_copy (under data/, the app's own file, absent, a sidecar: refused before any open), then a table
    and column probe on the copy's own connection."""
    import sqlite3

    from src.walters import db_copy
    try:
        path = db_copy.check_copy(db)
        con = db_copy.connect_copy(path)
    except db_copy.CopyRefused as e:
        raise CountRefused(str(e).replace("REFUSED: ", "", 1)) from None
    try:
        for t, cols in READS.items():
            try:
                got = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
            except sqlite3.Error as e:
                raise CountRefused(f"--db {db}: table {t} cannot be read ({type(e).__name__}); nothing read") from None
            miss = cols - got
            if miss:
                raise CountRefused(f"--db {db}: columns {', '.join(sorted(miss))} not in {t} (law 1); nothing read")
    finally:
        con.close()
    return path


def on_copy(path: Path, read):
    """read(con) on the copy's mode=ro + immutable=1 connection; refused when the copy changed during the read or a
    sidecar appeared; any failure by its class alone (never a traceback that could carry a row)."""
    from src.walters import db_copy
    from src.walters import intl_shadow as us
    try:
        before = us.copy_sha256(path)
    except OSError as e:
        raise CountRefused(f"--db {path}: the copy could not be hashed ({type(e).__name__}); nothing read") from None
    con = db_copy.connect_copy(path)
    try:
        out = read(con)
    except CountRefused:
        raise
    except Exception as e:
        raise CountRefused(f"the read failed ({type(e).__name__}); nothing reported") from None
    finally:
        con.close()
    try:
        after, sides = us.copy_sha256(path), us.copy_sidecars(path)
    except OSError as e:
        raise CountRefused(f"--db {path}: the copy could not be re-read after the read ({type(e).__name__}); nothing "
                           "reported") from None
    if sides:
        raise CountRefused(f"--db {path} changed during the read: {', '.join(sides)} appeared beside it; nothing "
                           "reported")
    if after != before:
        raise CountRefused(f"--db {path} changed during the read (sha256 {before[:16]}... before, {after[:16]}... "
                           "after); nothing reported")
    return before, out


def read_copy(con) -> dict:
    """{"games": {match_id: NS(id, ko, sport, code, home, away)}, "snaps": {match_id: [NS]}, "tickers": {id: ticker},
    "mismatched": set of match ids}: every Kalshi row of the copy (as stored; the time rules are the readers')."""
    from src.walters import kalshi_legs as kl
    snaps: dict = defaultdict(list)
    bad = 0
    for sid, mid, sel, cap, dv, bid, ask in con.execute(
            "SELECT id, match_id, selection, captured_at, devig_prob, yes_bid, yes_ask FROM odds_snapshots "
            "WHERE source = 'kalshi'"):
        at = parse_utc(cap)
        if at is None:
            bad += 1
            continue
        snaps[mid].append(NS(id=sid, match_id=mid, source="kalshi", selection=sel, captured_at=at, devig_prob=dv,
                             yes_bid=bid, yes_ask=ask))
    games = {}
    for mid, ko, sport, code, home, away in con.execute(
            "SELECT m.id, m.utc_date, m.sport, c.code, h.name, a.name FROM matches m "
            "LEFT JOIN competitions c ON c.id = m.competition_id LEFT JOIN teams h ON h.id = m.home_team_id "
            "LEFT JOIN teams a ON a.id = m.away_team_id"):
        games[mid] = NS(id=mid, ko=parse_utc(ko), sport=str(sport or "").upper(), code=code or "(no competition)",
                        home=home, away=away)
    tickers = {}
    if kl.has_tickers(con):
        tickers = {i: t for i, t in con.execute(
            "SELECT id, market_ticker FROM odds_snapshots WHERE source = 'kalshi' AND market_ticker IS NOT NULL")}
    mm = set(kl.mismatched(con, sorted(snaps))) if snaps else set()
    return {"games": games, "snaps": dict(snaps), "tickers": tickers, "mismatched": mm, "unreadable_stamps": bad}


# ---- part 1: the boards ---------------------------------------------------------------------------------------------

def priced(latest: dict, legs: tuple) -> bool:
    """venue.kalshi_home_prob's test: every leg present, each with a devig_prob, the sum above 0."""
    if set(latest) != set(legs):
        return False
    vals = [latest[k].devig_prob for k in legs]
    return all(v is not None for v in vals) and sum(vals) > 0


def boards(rows: list, ko: datetime | None, legs: tuple) -> list:
    """[(capture, OFF legs, ON legs)] for each capture of a game before kickoff, in time order: OFF each leg's newest
    row at or before the capture (on a tie in one leg the first row, by id), ON the capture's own legs. The readers
    under the switch give the same legs (tests/test_736_one_capture_count.py pins it)."""
    pre = sorted((r for r in rows if r.selection in legs and (ko is None or r.captured_at < ko)),
                 key=lambda r: (r.captured_at, r.id))
    out, cur, i = [], {}, 0
    while i < len(pre):
        t = pre[i].captured_at
        while i < len(pre) and pre[i].captured_at == t:
            r = pre[i]
            if r.selection not in cur or cur[r.selection].captured_at < t:
                cur[r.selection] = r
            i += 1
        out.append((t, dict(cur), {s: r for s, r in cur.items() if r.captured_at == t}))
    return out


def lacks(on: dict, legs: tuple) -> str:
    """The legs the board's capture lacks, named: absent, or present with no price."""
    gone = [k for k in legs if k not in on]
    bare = [k for k in legs if k in on and on[k].devig_prob is None]
    parts = ([f"{'+'.join(gone)} absent"] if gone else []) + ([f"{'+'.join(bare)} unpriced"] if bare else [])
    return ", ".join(parts) or "(none)"


def count_boards(cp: dict) -> dict:
    """Part 1's tallies: per (competition, month) the boards and the final boards, each by reading."""
    t = {"boards": Counter(), "finals": Counter(), "lacks": Counter(), "final_lacks": Counter(),
         "mismatched": Counter(), "no_game": 0, "no_pre": Counter()}
    for mid, rows in cp["snaps"].items():
        g = cp["games"].get(mid)
        if g is None:
            t["no_game"] += 1
            continue
        key = (g.code, month(g.ko))
        if mid in cp["mismatched"]:
            t["mismatched"][key] += 1
            continue
        legs = legs_for(g.sport)
        bs = boards(rows, g.ko, legs)
        if not bs:
            t["no_pre"][key] += 1
            continue
        for n, (cap, off, on) in enumerate(bs):
            po, pn = priced(off, legs), priced(on, legs)
            kind = ("one capture, priced" if pn else "MORE THAN ONE CAPTURE" if po else "unpriced in both")
            t["boards"][key + (kind,)] += 1
            if kind == "MORE THAN ONE CAPTURE":
                t["lacks"][(g.code, lacks(on, legs))] += 1
            if n == len(bs) - 1:
                t["finals"][key + (kind,)] += 1
                if kind == "MORE THAN ONE CAPTURE":
                    t["final_lacks"][(g.code, lacks(on, legs))] += 1
    return t


# ---- part 2: the pages ----------------------------------------------------------------------------------------------

def legs_json(latest: dict | None, tickers: dict) -> dict | None:
    """venue.kalshi_legs's shape, its tickers read from the copy's own column (never the app's engine)."""
    if not latest:
        return None
    return {sel: {"ticker": tickers.get(s.id), "bid": s.yes_bid, "ask": s.yes_ask} for sel, s in sorted(latest.items())}


def nfl_fields(snaps, ko, code, row, tickers) -> dict:
    """nfl_predict.export_nfl_predictions's Kalshi fields (nfl_predict.py: kal, _klatest, venue_gap, kalshi_prob,
    kalshi_captured_at, the K-track, kalshi_legs, F3, kalshi_missing_legs), under the switch as it stands."""
    from src.walters import venue as vn
    kal = vn.kalshi_home_prob(snaps, ko)
    latest = vn.latest_kalshi_by_selection(snaps, ko)
    mk = row.get("market") or {}
    fair = (mk.get("fair_prob") or {}) if mk.get("fair_source") == "1X2" else {}
    gap, flag = vn.venue_gap(fair.get("HOME"), kal["home"] if kal else None)
    return {"kalshi_prob": round(kal["home"], 4) if kal else None,
            "kalshi_captured_at": kal["captured_at"].isoformat() if kal and kal["captured_at"] else None,
            "venue_gap_pp": gap, "venue_flag": flag,
            **(vn.kalshi_exec(kal["home_bid"], kal["home_ask"], code, two_way=True) if kal
               else dict(vn.KALSHI_EXEC_NULL)),
            "kalshi_legs": legs_json(latest, tickers), "kalshi_legs_captured_at": vn.kalshi_legs_captured_at(latest),
            **({"kalshi_missing_legs": sorted(set(TWO) - set(latest))}
               if vn.ONE_CAPTURE_RULE["on"] and latest and not set(TWO) <= set(latest) else {})}


def prediction_fields(snaps, ko, sport, row, tickers) -> dict:
    """The predictions export's Kalshi fields for MLB and soccer (export.py: the prefetch's newest pre-kickoff row per
    leg and one_capture; _summarize_kalshi; _summarize_market's vs_book_pp; the K-track only where normalized, two-way
    on MLB with no DRAW; kalshi_legs; F3; input_quality.kalshi, MLB's and soccer's words)."""
    from src.walters import export as ex
    from src.walters import venue as vn
    latest = vn.latest_kalshi_by_selection(snaps, ko)
    three = sport == "SOCCER"
    pr = (row.get("prediction") or {}).get("probabilities") or {}      # model_edge_pp, as the export writes it
    pred = NS(home_win_prob=pr.get("home_win"), draw_prob=pr.get("draw"), away_win_prob=pr.get("away_win")) \
        if pr else None
    kb = ex._summarize_kalshi(pred, latest or None, three_way=three)
    mk = _copy.deepcopy(row.get("market")) if isinstance(row.get("market"), dict) else None
    if kb is not None:
        sels = (mk or {}).get("selections") or {}
        dis = {s: round((p - (sels.get(s) or {}).get("fair_prob")) * 100, 2)
               for s, p in (kb.get("prob") or {}).items()
               if p is not None and (sels.get(s) or {}).get("fair_prob") is not None}
        if dis:
            kb["vs_book_pp"] = dis
        mk = mk if mk is not None else {"selections": {}, "bookmaker_count": 0}
        mk["kalshi"] = kb
    elif mk is not None:
        mk.pop("kalshi", None)
    home = latest.get("HOME")
    out = {"market": mk,
           **(vn.kalshi_exec(home.yes_bid, home.yes_ask, row.get("competition"),
                             two_way=(sport == "MLB" and "DRAW" not in latest))
              if home is not None and kb and kb.get("normalized") else dict(vn.KALSHI_EXEC_NULL)),
           "kalshi_legs": legs_json(latest, tickers), "kalshi_legs_captured_at": vn.kalshi_legs_captured_at(latest)}
    if isinstance(row.get("input_quality"), dict):
        iq = dict(row["input_quality"])
        if sport == "MLB":
            iq["kalshi"] = "two_sided" if (kb or {}).get("normalized") else "one_sided" if kb else "absent"
        else:
            iq["kalshi"] = "three_way" if (kb or {}).get("normalized") else "partial" if kb else "absent"
        out["input_quality"] = iq
    return out


def fixture_fields(snaps, ko, sport, code, row, tickers) -> dict:
    """_fixture_row's Kalshi fields (export.py: the newest pre-kickoff row per leg and one_capture; status two_sided /
    partial / one_sided / absent; the block's raw prob, captured_at and missing_legs; the K-track only where
    two_sided; kalshi_legs; input_quality.kalshi)."""
    from src.walters import venue as vn
    latest = vn.latest_kalshi_by_selection(snaps, ko)
    soccer = sport == "SOCCER"
    legs = set(THREE if soccer else TWO)
    status = ("two_sided" if legs <= set(latest) else ("partial" if soccer else "one_sided") if latest else "absent")
    block = None
    if latest:
        block = {"status": status,
                 "prob": {k: (round(v.devig_prob, 4) if v.devig_prob is not None else None) for k, v in latest.items()},
                 "captured_at": max(v.captured_at for v in latest.values()).isoformat(),
                 **({"missing_legs": sorted(legs - set(latest))}
                    if vn.ONE_CAPTURE_RULE["on"] and not legs <= set(latest) else {})}
    home = latest.get("HOME")
    out = {"kalshi": block,
           **(vn.kalshi_exec(getattr(home, "yes_bid", None), getattr(home, "yes_ask", None), code,
                             two_way=(not soccer and "DRAW" not in latest))
              if status == "two_sided" else dict(vn.KALSHI_EXEC_NULL)),
           "kalshi_legs": legs_json(latest, tickers)}
    if isinstance(row.get("input_quality"), dict):
        out["input_quality"] = dict(row["input_quality"], kalshi=status)
    return out


def _game_of(cp: dict, row: dict):
    """The row's game on the copy: its match id, with its teams and kickoff matching; else None."""
    g = cp["games"].get(row.get("match_id")) if isinstance(row.get("match_id"), int) else None
    if g is None:
        return None
    ko = parse_utc(row.get("utc_date"))
    if (g.home, g.away) != (row.get("home_team"), row.get("away_team")) or ko is None or g.ko != ko:
        return None
    return g


def rebuild(cp: dict, row: dict, g, page_at: datetime | None, kind: str, family: str) -> dict:
    """{arm: the row with its Kalshi fields rebuilt in that arm}; the snapshots the page could have read only."""
    snaps = [s for s in cp["snaps"].get(g.id, []) if page_at is None or s.captured_at <= page_at]
    out = {}
    for arm in ARMS:
        with _arm(arm):
            if kind == "page" and family == "NFL":
                f = nfl_fields(snaps, g.ko, g.code, row, cp["tickers"])
            elif kind == "page":
                f = prediction_fields(snaps, g.ko, g.sport, row, cp["tickers"])
            else:
                f = fixture_fields(snaps, g.ko, g.sport, row.get("competition") or g.code, row, cp["tickers"])
        r = _copy.deepcopy(row)
        r.pop("desk", None)
        r.pop("desk_venue", None)
        r.update(f)
        out[arm] = r
    return out


def class_change(a: dict, b: dict) -> str | None:
    """The published call's change, OFF (a) to ON (b), by direction; another pair of calls by its own name."""
    ca, cb = a.get("call"), b.get("call")
    ua, ub = a.get("units") or 0, b.get("units") or 0
    if ca == cb:
        return "units down" if ub < ua else "units up" if ub > ua else None
    if (ca, cb) == ("PASS", "PLAY"):
        return "PASS→PLAY"
    if (ca, cb) == ("PLAY", "PASS"):
        return "PLAY→PASS"
    return f"{ca}→{cb}"


def card_change(a: dict, b: dict) -> str | None:
    """738 item 3(b), a window card's published layer: the verdict the card shows (eligible: VENUE; else PASS), OFF
    (a) to ON (b), named as class_change names a pair of calls; the same VENUE on the other side: "VENUE side
    changed". The engine's own verdict under a hold is held_change's line, not this one."""
    va = a.get("venue") if isinstance(a.get("venue"), dict) else {}
    vb = b.get("venue") if isinstance(b.get("venue"), dict) else {}
    ca, cb = ("VENUE" if va.get("eligible") else "PASS"), ("VENUE" if vb.get("eligible") else "PASS")
    if ca != cb:
        return f"{ca}→{cb}"
    return "VENUE side changed" if ca == "VENUE" and va.get("side") != vb.get("side") else None


def would_change(a: dict, b: dict) -> str | None:
    """The NFL market-only record's would-be call (desk.market_only_hold), as class_change reads the call."""
    ha, hb = a.get("market_only_hold"), b.get("market_only_hold")
    if not isinstance(ha, dict) and not isinstance(hb, dict):
        return None
    wa = {"call": (ha or {}).get("would_call"), "units": (ha or {}).get("would_units")}
    wb = {"call": (hb or {}).get("would_call"), "units": (hb or {}).get("would_units")}
    return class_change(wa, wb)


def _held(block: dict) -> tuple:
    v = block.get("venue") if isinstance(block.get("venue"), dict) else block
    h = (v or {}).get("quote_age_hold")
    return h, (v or {}).get("side"), (v or {}).get("div_pp")


def held_change(a: dict, b: dict) -> str | None:
    """738 item 4(e)8: the venue engine's held verdict (quote_age_hold: eligible, kind, reason) with the block's side
    and divergence; present against absent counts as a change."""
    (ha, sa, da), (hb, sb, db) = _held(a), _held(b)
    if ha is None and hb is None:
        return None
    if ha is not None and hb is None:
        return "held present → absent"
    if ha is None:
        return "held absent → present"
    return None if (ha, sa, da) == (hb, sb, db) else "held verdict differs"


def executable(o) -> dict | None:
    """An executable order: a limit and a count. "A PLAY with no limit is a class and never an executable order."""
    return o if isinstance(o, dict) and o.get("limit") is not None and o.get("contracts") else None


def order_changes(a: dict, b: dict) -> list:
    oa, ob = executable(a.get("order")), executable(b.get("order"))
    if oa is None and ob is None:
        return []
    if oa is None:
        return ["limit gained"]
    if ob is None:
        return ["limit lost"]
    out = []
    if (oa.get("ticker"), oa.get("side")) != (ob.get("ticker"), ob.get("side")):
        out.append("instrument changed")
    if oa.get("limit") != ob.get("limit"):
        out.append("repriced")
    if oa.get("contracts") != ob.get("contracts"):
        out.append("count changed")
    return out


def _published(d: dict) -> tuple:
    o = d.get("order") if isinstance(d.get("order"), dict) else {}
    return (d.get("call"), d.get("units"), d.get("pass_kind"), o.get("text"), _held(d))


def page_unit_basis(doc: dict) -> dict:
    """The unit the page was written under. Its order lines' label first (desk_policy.file_unit_basis, rescore's
    read); else desk_meta.unit's label, which annotate writes on every page (unit_meta), a page with no order line
    included, so a PLAY the ON arm prices on an all-PASS page is sized as the page's own unit would size it; else the
    reference fill (unit_unread: the window card holds no unit). Never the running machine's day file. The figure sizes
    the recomputed orders in memory and is never printed."""
    from src.walters import desk_policy as dp
    basis = dp.file_unit_basis(doc)
    if basis is not None:
        return basis
    label = (((doc.get("desk_meta") or {}).get("unit") or {}) if isinstance(doc.get("desk_meta"), dict)
             else {}).get("label")
    if isinstance(label, str):
        m = re.match(r"1u = \$([0-9.]+)$", label)
        if m:
            return dp.unit_basis_usd(float(m.group(1)), state="file")
        if label == dp.UNIT_UNREAD_LABEL:
            return dp.unit_unread(dp.UNIT_UNREAD_TEXT, state="file")
        if label == dp.LEGACY_CONTRACTS_LABEL:
            return dict(dp.LEGACY_CONTRACTS_BASIS, state="file")
    return dp.unit_unread("no unit in the file", state="file")


def _desk_doc(doc: dict, rows: dict, key: str) -> dict:
    """annotate on the document with the rebuilt rows, at the page's own as_of, counts and unit (page_unit_basis)."""
    from src.walters import desk_policy as dp
    d = _copy.deepcopy(doc)
    d[key] = [rows.get(i, r) for i, r in enumerate(d.get(key) or [])]
    for r in d[key]:
        if isinstance(r, dict):
            r.pop("desk", None)
    meta = doc.get("desk_meta") or {}
    now = parse_utc(meta.get("as_of")) or parse_utc(doc.get("exported_at"))
    with dp.unit_override(page_unit_basis(doc)):
        dp.annotate(d, now=now.replace(tzinfo=timezone.utc), counts=meta.get("counts") or {})
    return d


def page_files(root: Path) -> list:
    """(kind, group key, path) for every page under root; no link followed, no latest/ read."""
    out = []
    for cur, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d != "latest" and not os.path.islink(os.path.join(cur, d)))
        for n in sorted(names):
            p = Path(cur) / n
            if p.is_symlink() or not p.is_file():
                continue
            m = CLOSING.match(n)
            if m:
                out.append(("closing", (m.group(1), f"{m.group(2)}T{m.group(3)}Z"), p))
            elif FIXTURES.match(n):
                out.append(("fixtures", None, p))
            elif n == CARD:
                out.append(("card", None, p))
    return out


def _load(p: Path):
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, type(e).__name__
    return (doc, None) if isinstance(doc, dict) else (None, f"top level is {type(doc).__name__}")


def read_pages(root: Path) -> tuple:
    """([(kind, family, doc, path)], unreadable [(path, why)], superseded count): the newest copy per closing start
    (exec_non_positive_receipt's rule: by exported_at when every copy has one, else by folder then path); every
    fixtures file whose rows carry a desk block and every card, one per (name, exported_at)."""
    groups, docs, bad, seen = defaultdict(list), [], [], set()
    for kind, key, p in page_files(root):
        doc, why = _load(p)
        if kind == "closing":
            groups[key].append((doc, why, p))
            continue
        if why:
            bad.append((p, why))
            continue
        rows = doc.get("fixtures")
        if not isinstance(rows, list):
            bad.append((p, "no fixtures list"))
            continue
        if kind == "fixtures" and not any(isinstance(r, dict) and isinstance(r.get("desk"), dict) for r in rows):
            continue
        tag = (p.name, doc.get("exported_at"))
        if tag in seen:
            continue
        seen.add(tag)
        fam = (doc.get("competition_code") or FIXTURES.match(p.name).group(1)) if kind == "fixtures" else None
        docs.append((kind, fam, doc, p))
    superseded = 0
    for (fam, _), copies in sorted(groups.items()):
        ats = [c[0].get("exported_at") if c[0] is not None else None for c in copies]
        if all(isinstance(a, str) and a for a in ats):
            copies.sort(key=lambda c: (c[0]["exported_at"], c[2].parent.name, c[2].as_posix()), reverse=True)
        else:
            copies.sort(key=lambda c: (c[2].parent.name, c[2].as_posix()), reverse=True)
        doc, why, p = copies[0]
        superseded += len(copies) - 1
        if why or not isinstance(doc.get("predictions"), list):
            bad.append((p, why or "predictions is not a list"))
            continue
        docs.append(("closing", fam, doc, p))
    return docs, bad, superseded


def count_pages(cp: dict, root: Path) -> dict:
    """Part 2's tallies: per (competition, month) the class changes, the would-be and held-verdict changes, the
    executable-order changes, and the rows read, not on the copy, mismatched and the control."""
    from src.walters import desk_policy as dp
    t = {"rows": Counter(), "classes": Counter(), "would": Counter(), "held": Counter(), "orders": Counter(),
         "not_on_copy": Counter(), "mismatched": Counter(), "control": Counter(), "files": Counter()}
    docs, bad, superseded = read_pages(root)
    for kind, fam, doc, p in docs:
        t["files"][kind] += 1
        key_rows = "predictions" if kind == "closing" else "fixtures"
        page_at = parse_utc(doc.get("exported_at"))
        rebuilt: dict = {"off": {}, "on": {}}
        keys = {}
        for i, row in enumerate(doc.get(key_rows) or []):
            if not isinstance(row, dict):
                continue
            if kind != "card" and not isinstance(row.get("desk"), dict):
                continue                          # a row the Desk never annotated (a FINISHED fixture): no call
            g = _game_of(cp, row)
            ko = parse_utc(row.get("utc_date"))
            if g is None:                         # by the row's own competition (the family where it names none)
                t["not_on_copy"][(row.get("competition") or fam or "?", month(ko))] += 1
                continue
            k = (g.code, month(g.ko))             # by competition, the copy's own code
            if g.id in cp["mismatched"]:
                t["mismatched"][k] += 1
                continue
            arms = rebuild(cp, row, g, page_at, "page" if kind == "closing" else "fixture", fam)
            for arm in ARMS:
                rebuilt[arm][i] = arms[arm]
            keys[i] = k
        if not keys:
            continue
        if kind == "card":
            now = parse_utc(doc.get("exported_at"))
            ms = float((now - datetime(1970, 1, 1)) // timedelta(milliseconds=1))
            with dp.unit_override(page_unit_basis(doc)):       # the card holds no unit: the reference fill
                out = {arm: {i: {"venue": dp.window_venue(r, ms)} for i, r in rebuilt[arm].items()} for arm in ARMS}
            pub = {i: {"venue": (doc[key_rows][i] or {}).get("desk_venue") or {}} for i in keys}
        else:
            out = {}
            for arm in ARMS:                      # the Desk once per page and arm
                rows = _desk_doc(doc, rebuilt[arm], key_rows)[key_rows]
                out[arm] = {i: rows[i].get("desk") or {} for i in keys}
            pub = {i: doc[key_rows][i].get("desk") or {} for i in keys}
        for i, k in keys.items():
            a, b = out["off"][i], out["on"][i]
            t["rows"][k] += 1
            c = class_change(a, b) if kind != "card" else card_change(a, b)
            if c:
                t["classes"][k + (c,)] += 1
            w = would_change(a, b)
            if w:
                t["would"][k + (w,)] += 1
            h = held_change(a, b)
            if h:
                t["held"][k + (h,)] += 1
            for o in order_changes(a, b):
                t["orders"][k + (o,)] += 1
            if _published(pub[i]) != _published(a):
                t["control"][k] += 1
    t["unreadable"] = [(str(p), why) for p, why in bad]
    t["superseded"] = superseded
    return t


# ---- the console ----------------------------------------------------------------------------------------------------

def _table(say, title: str, c: Counter, kinds) -> None:
    say(f"\n{title}")
    keys = sorted({k[:2] for k in c})
    if not keys:
        say("  (none)")
        return
    for code, mon in keys:
        parts = [f"{kd} {c[(code, mon, kd)]}" for kd in kinds if c[(code, mon, kd)]]
        say(f"  {code} {mon}: " + " · ".join(parts))


def run(db, exports, say=print) -> int:
    try:
        path = check(db)
        root = None
        if exports is not None:
            root = Path(exports).expanduser()
            if not root.is_dir():
                raise CountRefused(f"--exports {exports} is not a folder; nothing read")
        say("reading the copy: every Kalshi row, and the leg guard over every game that has one "
            "(kalshi_legs.mismatched, the readers' own helper; on a whole host copy this can take minutes)")
        sha, cp = on_copy(path, read_copy)
    except CountRefused as e:
        say(f"REFUSED: {e}")
        return 2
    from src.walters.venue import ONE_CAPTURE_RULE
    say(f"THE ONE-CAPTURE COUNT · the copy {path.name} (sha256 {sha[:16]}..., mode=ro&immutable=1) · counts only · "
        f"the switch as merged: {'on' if ONE_CAPTURE_RULE['on'] else 'off'}; both arms read")
    b = count_boards(cp)
    kinds = ("one capture, priced", "MORE THAN ONE CAPTURE", "unpriced in both")
    _table(say, "PART 1 · EVERY STORED PRE-KICKOFF BOARD (each capture of a game), by competition and kickoff month "
                "(America/New_York): priced from legs of MORE THAN ONE CAPTURE = priced before the rule, not under it",
           b["boards"], kinds)
    _table(say, "PART 1 · EACH GAME's FINAL BOARD (its last capture before kickoff: the one read at the bell)",
           b["finals"], kinds)
    say("\nWHAT THE BOARD's CAPTURE LACKED (every board priced from more than one capture), by competition")
    for (code, why), n in sorted(b["lacks"].items()) or [(("", ""), 0)]:
        if n:
            say(f"  {code}: {why} {n} (of them final boards: {b['final_lacks'][(code, why)]})")
    if not b["lacks"]:
        say("  (none)")
    say(f"\napart: games mismatched (no reader reads their legs) {sum(b['mismatched'].values())} · games with "
        f"Kalshi rows and no stored match {b['no_game']} · games with no capture before kickoff "
        f"{sum(b['no_pre'].values())} · rows whose captured_at cannot be read {cp['unreadable_stamps']}")
    mixed = sum(n for k, n in b["boards"].items() if k[2] == "MORE THAN ONE CAPTURE")
    fmixed = sum(n for k, n in b["finals"].items() if k[2] == "MORE THAN ONE CAPTURE")
    tail = {"boards": sum(b["boards"].values()), "boards_more_than_one_capture": mixed,
            "final_boards": sum(b["finals"].values()), "final_boards_more_than_one_capture": fmixed}
    if root is None:
        say("\nPART 2 · THE PAGES: not read (no --exports)")
    else:
        try:
            p = count_pages(cp, root)
        except Exception as e:                    # by its class alone, as on_copy
            say(f"REFUSED: the pages could not be read ({type(e).__name__}); nothing reported")
            return 2
        say(f"\nPART 2 · THE PAGES under {root} (read-only): closing pages {p['files']['closing']} (newest copy per "
            f"start; {p['superseded']} older copies not read) · fixtures files with desk blocks {p['files']['fixtures']}"
            f" · window cards {p['files']['card']} · rows compared {sum(p['rows'].values())}")
        for f, why in p["unreadable"]:
            say(f"  UNREADABLE {f}: {why}")
        _table(say, "(i) CLASS CHANGES, the published call OFF → ON, by direction", p["classes"],
               CLASS_KINDS + tuple(sorted({k[2] for k in p["classes"]} - set(CLASS_KINDS))))
        _table(say, "(i) the NFL market-only record's would-be call (market_only_hold), OFF → ON", p["would"],
               CLASS_KINDS + tuple(sorted({k[2] for k in p["would"]} - set(CLASS_KINDS))))
        _table(say, "(i) HELD-VERDICT CHANGES (738 item 4(e)8: quote_age_hold with side and divergence; closing pages "
                    "hold model rows, none by construction)", p["held"], HELD_KINDS)
        _table(say, "(ii) EXECUTABLE-ORDER CHANGES (an order with a limit and a count; a PLAY with no limit is a class "
                    "and never an executable order)", p["orders"], ORDER_KINDS)
        say(f"\napart: rows not on the copy (match id, teams or kickoff differ) {sum(p['not_on_copy'].values())} · "
            f"rows of mismatched games {sum(p['mismatched'].values())} · CONTROL, the page's published block against "
            f"the OFF arm recomputed (code or reading drift since the page was written; in neither report) "
            f"{sum(p['control'].values())}")
        pub_pp = sum(n for k, n in p["classes"].items() if k[2] == "PASS→PLAY")
        would_pp = sum(n for k, n in p["would"].items() if k[2] == "PASS→PLAY")
        pp = pub_pp + would_pp                    # design Q6: an NFL row's class is its market-only would-be call
        if pp:
            say(f"\nPASS→PLAY rows: {pp} (published calls {pub_pp}; NFL market-only would-be calls {would_pp}). "
                f"737 item 2(f): the operator sees this count before the tag.")
        tail.update({"rows_compared": sum(p["rows"].values()),
                     "class_changes": {kd: sum(n for k, n in p["classes"].items() if k[2] == kd)
                                       for kd in sorted({k[2] for k in p["classes"]})},
                     "would_be_changes": {kd: sum(n for k, n in p["would"].items() if k[2] == kd)
                                          for kd in sorted({k[2] for k in p["would"]})},
                     "held_verdict_changes": sum(p["held"].values()),
                     "order_changes": {kd: sum(n for k, n in p["orders"].items() if k[2] == kd) for kd in ORDER_KINDS},
                     "pass_to_play": pp, "pass_to_play_published": pub_pp, "pass_to_play_would_be": would_pp,
                     "control": sum(p["control"].values())})
    say(f"{TAIL} {json.dumps(tail, sort_keys=True)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="736 item 4(e)4/(e)6: the one-capture count (read-only, counts only).")
    ap.add_argument("--db", required=True, help="a fresh .backup copy outside data/ (mode=ro&immutable=1)")
    ap.add_argument("--exports", default=None, help="the machine's exports/ or the exports mirror (optional)")
    a = ap.parse_args(argv)
    return run(a.db, a.exports)


if __name__ == "__main__":
    sys.exit(main())
