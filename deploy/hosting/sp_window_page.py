#!/usr/bin/env python3
"""Window-card pager (architect spec 2026-09-27). It runs as the `window`
chain's post-step after a clean run, or after a run where only `sync-` steps
failed and window-card ran (ARCHITECT 2026-10-16, addendum 84 item 2(b)). It
is stdlib-only (plus chains.py, plain data, beside it) and reads the card JSON only.

Delivery: the SECOND private ntfy topic, NTFY_CARD_TOPIC (read from .env).
It is DELTA-DRIVEN: it pushes only when the card changed since the previous
run. The delta classes:
    new_priced   a game in the window that now has a book fair or Kalshi
                 price, where it had none (or wasn't on the card) before
    tier         the canonical model tier changed (a new chain-slot export)
    quarantine   the quarantine flag flipped
    stale        the venue flag changed (STALE-BOOK? appeared or cleared). A
                 second-wave league's flip (chains.WAVE_CODES; ARCHITECT
                 2026-12-24, addendum 795 item 3(A)) never pages: it is one line
                 in the window's log and in the receipt's `wave_flag_flips`
    kickoff      the kickoff time moved, or the status moved to
                 POSTPONED / CANCELLED
    t90_news     injury/lineup state changed for a game inside T-90; the
                 window chain then triggers freshen:<family> (sp_run)
    line_move    LINE-MOVE ALARM (ruling 2026-09-29): the card row turned
                 "late-news?" (>= 6pp on book or Kalshi inside T-3h, from
                 stored snapshots); pages and triggers freshen:<family>. A
                 capture-only league's move (chains.WINDOW_KALSHI_CAPTURE_ONLY,
                 not in WINDOW_KALSHI; ARCHITECT 2026-10-24, addendum 165 item 1)
                 never pages and never freshens: it is one line in the window's
                 log and in the receipt's `capture_only_moves`
    model        model updated: the canonical pick, its probability (to 0.1%)
                 or the model version changed (card page, 2026-10-01)
    call         call changed: the Desk's call or units in the file changed
                 (F1 desk on the export; 2026-10-01)
    qb_news      an injured QB's status changed (#192, ruling 2026-10-01): ONE
                 news item PER PLAYER, listing every game that team plays in the
                 window; never one page per game. A player is keyed by his
                 team and his provider id, the name is display only (#458,
                 addendum 112 item 10; the key ruled by addendum 117 item 3); an
                 item with no provider id is keyed by team and name as before
                 and its page line says "no provider id"
PAGE CONTENT (architect 2026-10-01, F2 slice 1): every page line and digest
row reads "competition · away @ home · kickoff ET · model pick prob (tier) ·
reference (books, or Kalshi when kalshi-only) · edge · Desk call/units when the
file carries desk · flags"; market-only rows say so. A delta adds one "↳" line
with the change. Lines stay near 100 characters for the phone. The digest lists
the Desk's calls first.
THE LABEL (ARCHITECT 2026-11-23, addendum 473 item 3(c)): a model the card's
`certification` reads "uncertified" prints "model (uncertified) SIDE PROB (TIER)";
a read that failed ("unread"), or a card with no `certification` (written before
473), prints "model (certification not read) SIDE PROB (TIER)": Code's reading of
3(a) with 3(c), 3(a)'s words in 3(c)'s label place, as bulletin.certification_line
words it (law 4: never judged certified); "certified" prints
the row as before 473. A Desk PASS of pass_kind market_only reads "PASS
market-only". window.py reads the certification from the registry; this page only
prints it, never decides it (473 item 3(a)).
THE THIN CLOSE (ARCHITECT 2026-12-04, addendum 650 item 1(f); 767 item 6): a Desk PASS
of pass_kind thin_close (desk_policy.THIN_CLOSE_KIND; a test pins the two) reads "PASS
thin-close", the window card's label for a row the rule turned, and a turned call's
delta reads "call changed: PLAY 1u -> PASS thin-close". The card carries the kind, not
the reason, so the count of books is not printed. The Desk decides the PASS (650 item
1(a)); this page only names it. Every other PASS kind prints as before. The closing
run's phone page is not this page and is unchanged (650 item 1(h)).
THE BODY (ARCHITECT 2026-12-24, addendum 798 item 3(d); 801 item 3): a page's title
counts every change it sends, and its body shows at most BODY_MAX (25) of them: the
urgent classes first (URGENT: quarantine, line_move), then a changed call, then the
rest, each group in the card's order as before. The body is built to the bytes that are
sent (sp_notify.BODY_BYTES, the one limit deliver cuts by): changes are added in that
order while the encoded body, with room kept for the last line it would need, still
fits. Where the body shows fewer changes than the title counts, whether the 25 or the
bytes left them out, a last line says how many it does not show (NOT_SHOWN). The
priority, the title, the classes and the cap are as before.
Quiet hours are 00:00-07:00 America/New_York: everything except the
quarantine-class deltas (quarantine flips and line moves, ruling 2026-09-29) is
suppressed there, and still receipted. Plus ONE fixed daily digest
on the first run at or after 08:00 ET. State lives in SP_WINDOW_STATE
(default <receipts dir>/window_state.json). Every run appends a receipt of
kind "window_page".
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sp_common as c  # noqa: E402
from chains import WAVE_CODES, WINDOW_KALSHI, WINDOW_KALSHI_CAPTURE_ONLY  # noqa: E402  (plain data, as sp_run)

ET = ZoneInfo("America/New_York")
QUIET = (0, 7)          # [00:00, 07:00) ET
DIGEST_HOUR = 8         # first run at/after 08:00 ET
CLASSES = ("new_priced", "tier", "quarantine", "stale", "kickoff", "t90_news", "line_move", "model", "call",
           "qb_news")
FRESHEN_CLASSES = ("t90_news", "line_move")
URGENT = ("quarantine", "line_move")
# THE BODY (ARCHITECT 2026-12-24, addendum 798 item 3(d), RULED, verbatim): "a small PR, money-path: the urgent classes
# first in the body, then a changed call, then the rest in the card's order as now; and, where the body shows fewer
# changes than the title counts, a last line that says how many it does not show. With tests, my probe's case among
# them. No class is added or dropped, no threshold moves, the cap stays 25." The cap is the one the body has always had
# (send[:25]); page_body() orders and cuts, and run() sends what it returns.
# THE BYTES (ARCHITECT 2026-12-25, addendum 801 item 3(b), RULED, verbatim): "Lines are added in the ruled order while
# the encoded body, with the last line's room kept, still fits, and never more than 25. The last line counts every
# change the body does not show, whether the 25 or the bytes left it out." The limit is sp_notify.BODY_BYTES, read
# when the body is built, so deliver's cut and this body cannot part.
BODY_MAX = 25
NOT_SHOWN = "+ {n} more change(s) not shown"
# NO PAGE ON A CAPTURE-ONLY LEAGUE (ARCHITECT 2026-10-24, addendum 165 item 1, RULED, verbatim): "The URGENT 6pp-in-3h
# page exists so the operator looks at a quote the Desk can act on. PD, SA, BL1, FL1 and ELC are capture-only until a
# PASS and its confirmation: no export, no call, nothing to act on. A page the operator cannot act on is noise, and
# noise is what teaches someone to ignore the page that matters. So: the pager reads the live list (WINDOW_KALSHI)
# only, never the new table. Keep the move itself: write it to the window's log as one line (series, ticker, from, to,
# minutes to kickoff) so the capture-quality receipt of 164 item 4(b) can count large late moves per league. A logged
# move is a receipt; a paged one is a false alarm." Only the line_move class is held back, and only for these leagues
# (and, for the second wave's six, the stale flag: WAVE_LOGGED, below): every other class, and every competition in
# WINDOW_KALSHI or in neither table, pages as before. sp_run calls run()
# in-process as the window chain's post, so stdout is the window's log (the journal).
# The second wave's six leagues are in the same table (chains.WAVE_CODES), so their line moves are logged the same way
# and never paged (ARCHITECT 2026-12-18, addendum 731 item 4(a), verbatim: "Q3: not paged; logged in the capture-only
# table.").
CAPTURE_ONLY = frozenset(WINDOW_KALSHI_CAPTURE_ONLY) - frozenset(WINDOW_KALSHI)
CAPTURE_ONLY_MOVE = "· capture-only line move (addendum 165 item 1):"
# THE STALE-BOOK FLAG ON THE SECOND WAVE (ARCHITECT 2026-12-24, addendum 795 item 3(A), RULED, verbatim): "HELD BACK FOR
# THE SIX; THE FIVE STAY AS THEY ARE. A wave league can never be a call, so a page on one tells the operator nothing he
# can act on, which is 165 item 1's reason for the line move. For the six a flip of the flag is one line in the window's
# log, in the line move's form, and no page. The five have paged it since they joined the capture, as your body says,
# and that stays until the operator says otherwise." Only the `stale` class, only for these leagues: every other class
# on a wave league pages as before, and the daily digest still shows the flag on the row.
WAVE_LOGGED = frozenset(WAVE_CODES) - frozenset(WINDOW_KALSHI)
WAVE_FLAG_FLIP = "· wave-league venue flag (addendum 795 item 3(A)):"
# THE LABEL (addendum 473 item 3(c)): the registry's word as window.py wrote it into the model block, read here, never
# decided here. "certified" prints no label (the row as before 473); "uncertified" its word; anything else, an absent
# field included, is a read that did not happen and prints "certification not read" (473 item 3(a), law 4).
CERTIFIED, UNCERTIFIED = "certified", "uncertified"
NOT_READ = "certification not read"


def _capture_only_move(d: dict) -> bool:
    return d["cls"] == "line_move" and str(d["g"].get("competition") or "").upper() in CAPTURE_ONLY


def _wave_flag_flip(d: dict) -> bool:
    return d["cls"] == "stale" and str(d["g"].get("competition") or "").upper() in WAVE_LOGGED


def _iso_naive(v):
    try:
        return datetime.fromisoformat(str(v).replace("Z", "")[:19]) if v else None
    except ValueError:
        return None


def capture_only_move_line(row: dict, competition: str) -> str:
    """One log line for a capture-only league's line move: the Kalshi venue when it alarmed, else the book venue
    (series and ticker '-'). Series = the HOME leg's ticker up to its first '-' (Kalshi's own naming: the series,
    then the event, then the market); '-' when no ticker is stored. Minutes to kickoff are counted from the `to`
    capture. '-' for any part the row does not carry."""
    venues = ((row or {}).get("line_move") or {}).get("venues") or {}
    name = next((k for k in ("kalshi", "book") if (venues.get(k) or {}).get("alarm")), None)
    v = venues.get(name) or {}
    ticker = v.get("to_ticker") if name == "kalshi" else None
    series = str(ticker).split("-", 1)[0] if ticker else "-"

    def f3(x):
        return f"{x:.3f}" if isinstance(x, (int, float)) else "-"
    mv = f"{v['move_pp']:+.1f}pp" if isinstance(v.get("move_pp"), (int, float)) else "-pp"
    ko, at = _iso_naive((row or {}).get("utc_date")), _iso_naive(v.get("to_at"))
    mins = f"{round((ko - at).total_seconds() / 60)}" if ko and at else "-"
    return (f"{CAPTURE_ONLY_MOVE} {competition} {series} {ticker or '-'} {f3(v.get('from'))}->{f3(v.get('to'))} "
            f"({mv}) · {mins} min to kickoff · venue {name or '-'}")


def wave_flag_line(row: dict, competition: str, was, now, at) -> str:
    """One log line for a wave league's STALE-BOOK? flip, in the line move's form: the competition, the series and
    ticker of the HOME leg, the flag before and after ('ok' for none, the page's own word), the gap, minutes to kickoff
    counted from `at` (the card's exported_at, when the flag was computed), then the two home prices compared. '-' for
    any part the row does not carry."""
    row = row or {}
    ticker = ((row.get("kalshi_legs") or {}).get("HOME") or {}).get("ticker")
    series = str(ticker).split("-", 1)[0] if ticker else "-"

    def f3(x):
        return f"{x:.3f}" if isinstance(x, (int, float)) else "-"
    gap = f"{row['venue_gap_pp']:.1f}pp" if isinstance(row.get("venue_gap_pp"), (int, float)) else "-pp"
    ko, t = _iso_naive(row.get("utc_date")), _iso_naive(at)
    mins = f"{round((ko - t).total_seconds() / 60)}" if ko and t else "-"
    book = ((row.get("market") or {}).get("fair_prob") or {}).get("HOME")
    return (f"{WAVE_FLAG_FLIP} {competition} {series} {ticker or '-'} {was or 'ok'}->{now or 'ok'} ({gap}) · "
            f"{mins} min to kickoff · home: books {f3(book)}, Kalshi {f3(row.get('kalshi_home_norm'))}")


def state_path() -> Path:
    return Path(c.setting("SP_WINDOW_STATE") or c.receipts_path().with_name("window_state.json"))


def snapshot(card: dict) -> dict:
    out = {}
    for r in card.get("fixtures", []):
        model = r.get("model") or {}
        desk = model.get("desk") or {}
        fair = (r.get("market") or {}).get("fair_prob") or {}
        pick = model.get("top_pick")
        kal_only = desk.get("reference") == "kalshi_only"
        out[str(r["match_id"])] = {
            "label": f"{r.get('away_team')} @ {r.get('home_team')}",
            "home": r.get("home_short") or r.get("home_team"), "away": r.get("away_short") or r.get("away_team"),
            "sport": r.get("sport"), "competition": r.get("competition"),
            "utc_date": r.get("utc_date"), "status": r.get("status"),
            # addendum 37 item 3: a mismatched Kalshi block carries no price, so it never makes a row priced
            "priced": bool(r.get("market") or (r.get("kalshi") and r["kalshi"].get("status") != "mismatched")),
            "tier": r.get("tier"), "quarantine": bool(r.get("quarantine")),
            "venue_flag": r.get("venue_flag"), "edge_pp": r.get("edge_pp"),
            "engine": r.get("engine"),
            "late_news": r.get("late_news_flag"), "line_move": _move_text(r.get("line_move")),
            "time_flag": r.get("time_flag"),
            # card page (2026-10-01)
            "pick": pick, "prob": model.get("top_pick_prob"), "model_version": model.get("model_version"),
            "certification": model.get("certification"),          # addendum 473 item 3(b): the registry's word
            "ref_src": "kalshi" if kal_only else "books",
            # with a Desk call, the reference the call was made on; else the card's repriced books
            "ref_p": desk.get("market_ref") if desk else (fair.get(pick) if pick else None),
            "desk_edge": desk.get("edge_pp") if desk else None,
            "call": desk.get("call"), "units": desk.get("units"), "pass_kind": desk.get("pass_kind"),
            "fair": fair or None, "kalshi_home": r.get("kalshi_home_norm"),
            "qbs": _qbs(r.get("qb_news"))}
    return out


def _qbs(items) -> dict:
    """One game's QB news, keyed (ARCHITECT 2026-10-17, addendum 112 item 10, #458): "key by provider player id,
    name as display only". THE KEY (ARCHITECT 2026-10-17, addendum 117 item 3): "#458 — the key is (team id, provider
    player id). The ruling named the provider id to replace the name; a player listed on two teams' reports in one
    window (a trade, a provider error) is two entries, and collapsing them would hide one."
    An item with a provider id is keyed `id:<team_id>|<id>`. An item with none (a row stored before
    migrate_injury_player_source_id.py, or an entry the feed listed with no id) is keyed `<team_id>|<name>`, the key
    every item had before, so a state written before this change reads the same. The `id:` prefix keeps the two
    forms apart (a team id is a number, never `id:`); `name_key` (`<team_id>|<name>`) rides on every entry, which is
    how _rekey finds a player's id key from his name key. Items that share a key (items with no id: same team, same
    name; or one id listed twice on one team's report) are never one overwriting the other (law 4): one entry holds
    all their statuses, sorted, and counts them (`n`), so a change in any of them is a change of the entry."""
    groups: dict = {}
    for q in items or []:
        name_key = f"{q.get('team_id')}|{q.get('player')}"
        pid = q.get("player_id")
        pid = str(pid) if pid is not None and str(pid).strip() else None
        groups.setdefault(f"id:{q.get('team_id')}|{pid}" if pid else name_key, []).append((q, name_key, pid))
    out = {}
    for k, qs in groups.items():
        q, name_key, pid = qs[0]
        sts = sorted(x.get("status") or "" for x, _, _ in qs)
        out[k] = {"team": q.get("team"), "player": q.get("player"),
                  "status": sts[0] if len(sts) == 1 else " / ".join(v or "listed" for v in sts),
                  # `last`: the last item's status in the card's order, the one status the pager kept before #458
                  "statuses": sts, "last": qs[-1][0].get("status") or "",
                  "player_id": pid, "name_key": name_key, "n": len(qs)}
    return out


def _fold(side: dict, keys: list, name_key: str) -> dict:
    """#458: id-keyed entries of one team and name, folded into one name-level entry (every status, sorted), so a
    change across the key change is one line, never silent."""
    es = [side.pop(j) for j in keys]
    sts = sorted(st for e in es for st in (e.get("statuses") or [e.get("status") or ""]))
    return {"team": es[0].get("team"), "player": es[0].get("player"),
            "status": sts[0] if len(sts) == 1 else " / ".join(v or "listed" for v in sts), "statuses": sts,
            "player_id": ",".join(str(e.get("player_id")) for e in es), "name_key": name_key, "n": len(sts),
            "ids": set().union(*(e["ids"] for e in es)), "games": [g for e in es for g in e["games"]]}


def _move_text(lm) -> str | None:
    """'book 0.489->0.560 (+7.1pp)' for the venues that crossed the alarm."""
    if not lm:
        return None
    bits = [f"{k} {v['from']:.3f}->{v['to']:.3f} ({v['move_pp']:+.1f}pp)"
            for k, v in (lm.get("venues") or {}).items() if v.get("alarm")]
    return " · ".join(bits) or None


def deltas(prev: dict, cur: dict, prev_t90: dict, cur_t90: dict) -> list[dict]:
    out = []
    for mid, g in cur.items():
        p = prev.get(mid)
        if g["priced"] and (p is None or not p["priced"]):
            out.append({"cls": "new_priced", "id": mid, "g": g})
        if g.get("late_news") and (p is None or not p.get("late_news")):
            out.append({"cls": "line_move", "id": mid, "g": g})
        if p is None:
            continue
        if g["tier"] != p["tier"]:
            out.append({"cls": "tier", "id": mid, "g": g, "was": p["tier"]})
        if g["quarantine"] != p["quarantine"]:
            out.append({"cls": "quarantine", "id": mid, "g": g, "was": p["quarantine"]})
        if g["venue_flag"] != p["venue_flag"]:
            out.append({"cls": "stale", "id": mid, "g": g, "was": p["venue_flag"]})
        if "prob" in p and (g.get("pick") != p.get("pick") or g.get("model_version") != p.get("model_version")
                            or _r3(g.get("prob")) != _r3(p.get("prob"))) and g.get("prob") is not None:
            out.append({"cls": "model", "id": mid, "g": g, "was": p})
        if "call" in p and (g.get("call"), g.get("units")) != (p.get("call"), p.get("units")) and g.get("call"):
            out.append({"cls": "call", "id": mid, "g": g, "was": p})
        if g["utc_date"] != p["utc_date"] or (
                g["status"] != p["status"] and str(g["status"]).lower() in ("postponed", "cancelled")):
            out.append({"cls": "kickoff", "id": mid, "g": g, "was": p["utc_date"]})
    out += qb_deltas(prev, cur)
    for mid, sig in cur_t90.items():
        if mid in prev_t90 and prev_t90[mid] != sig and mid in cur:
            out.append({"cls": "t90_news", "id": mid, "g": cur[mid]})
    return out


def _players(games: dict) -> dict:
    """player key -> {team, player, status, ids: {match ids}, games: [snapshots]} across the window."""
    out = {}
    for mid, g in games.items():
        for k, q in (g.get("qbs") or {}).items():
            e = out.setdefault(k, {**q, "ids": set(), "games": []})
            e["ids"].add(mid)
            e["games"].append(g)
    return out


def _rekey(was: dict, now: dict) -> dict:
    """#458, the key change, so that a key change is never news and a change is never hidden by it. Mutates `was`
    and `now`.
    - A player keyed by name on one side (a state written before this change, or a row stored with no provider
      id) and by provider id on the other is carried to his id key (`id:<team_id>|<id>`, the same team) when
      exactly one id-keyed entry of that team and name is on the other side and no name-keyed one. The id keys are
      found by the `name_key` each entry carries, never by parsing a key.
    - Two or more id-keyed entries of that team and name against one name-keyed entry (the case #458 names): the
      players cannot be told apart across the change. If their statuses are the name entry's (the same statuses,
      sorted; for a state written before this change, which kept one status, that status among theirs), it is a
      baseline: no delta this run, listed in the receipt's `qb_rekey`, and from the next run each is compared by
      his own id. Otherwise the ids are folded into one name-level entry and the change pages as one line.
    - A state written before this change (no `n`: one status, the last item's) against an entry that now holds two
      or more id-less items under the same key is a baseline when its status is the new entry's last item's: the
      exact case the pager before this change was silent on too. Otherwise it pages."""
    carried, baseline, skip = [], [], set()
    for a, b in ((was, now), (now, was)):
        ids_by_name: dict = {}
        for k, e in b.items():
            if k.startswith("id:"):
                ids_by_name.setdefault(e.get("name_key"), []).append(k)
        for k in [k for k in a if not k.startswith("id:")]:
            # the old state's one entry (no `n`) against a merged id-less entry: a baseline only where the pager
            # before this change was silent too (its status is the new last item's). Only (was, now) can match:
            # this code always writes `n`.
            if (k in b and "n" not in a[k] and (b[k].get("n") or 1) > 1
                    and (a[k].get("status") or "") == (b[k].get("last") or "")):
                skip.add(k)
                baseline.append(k)
                continue
            js = ids_by_name.get(k) or []
            if not js or k in b:
                continue
            if len(js) > 1:
                theirs = sorted((b[j].get("status") or "") for j in js)
                mine = a[k]
                same = (sorted(mine.get("statuses") or []) == theirs if "n" in mine
                        else (mine.get("status") or "") in theirs)
                if same:
                    skip.update([k, *js])
                    baseline.append(k)
                else:
                    b[k] = _fold(b, js, k)
            elif js[0] not in a:
                a[js[0]] = {**a.pop(k), "name_key": k}
                carried.append(k)
    return {"carried": carried, "baseline": baseline, "skip": skip}


def qb_rekey(prev: dict, cur: dict) -> dict:
    """The receipt of the key change (#458): how many players were carried from a name key to their provider id,
    and the names held as a baseline (see _rekey)."""
    if not any("qbs" in g for g in prev.values()):
        return {"carried": 0, "baseline": []}
    rk = _rekey(_players(prev), _players(cur))
    return {"carried": len(rk["carried"]), "baseline": sorted(rk["baseline"])}


def qb_deltas(prev: dict, cur: dict) -> list[dict]:
    """#192: one delta per PLAYER whose QB injury status appeared, changed or
    cleared, however many games his team has in the window. A change is news
    only on a game that was already on the card (a game entering or leaving
    the window is not news). Silent until the previous state carries QB data
    (no flood on the upgrade). #458: a player is his team and his provider id
    (_qbs; addendum 117 item 3), so one id on two teams' reports is two
    players, each paged on his own team's games; a change of key is not news
    (_rekey)."""
    if not any("qbs" in g for g in prev.values()):
        return []
    was, now = _players(prev), _players(cur)
    skip = _rekey(was, now)["skip"]
    out = []
    for k in sorted(set(was) | set(now)):
        if k in skip:
            continue
        a, b = was.get(k), now.get(k)
        if a and b and a["status"] == b["status"]:
            continue
        stayed = [mid for mid in (b or a)["ids"] if mid in prev and mid in cur]
        if not stayed:
            continue
        q = b or a
        out.append({"cls": "qb_news", "id": k, "g": cur[stayed[0]], "player": q["player"], "team": q["team"],
                    "by_name": not q.get("player_id"), "n": q.get("n") or 1,
                    "was": a["status"] if a else None, "now": b["status"] if b else None,
                    "games": [cur[mid] for mid in sorted(stayed)]})
    return out


def _r3(v):
    return None if v is None else round(v, 3)


def _ko(g) -> str:
    """'Thu 8:15p' on the ET clock."""
    try:
        t = datetime.fromisoformat(g["utc_date"]).replace(tzinfo=ZoneInfo("UTC")).astimezone(ET)
    except (TypeError, ValueError):
        return "?"
    return f"{t:%a} {t.hour % 12 or 12}:{t:%M}{'a' if t.hour < 12 else 'p'}"


def _side(g, k) -> str:
    return g.get("home") if k == "HOME" else g.get("away") if k == "AWAY" else "Draw" if k == "DRAW" else "?"


def _call_text(g) -> str | None:
    if not g.get("call"):
        return None
    if g["call"] == "PASS":
        return "PASS" + {"noref": " no-ref", "floor": " floor",
                         "market_only": " market-only",                       # 473 item 3(c)
                         "thin_close": " thin-close"}.get(g.get("pass_kind") or "", "")   # 650 1(f); 767 item 6
    u = g.get("units")
    return f"{g['call']} {u:g}u" if isinstance(u, (int, float)) else g["call"]


def _market_text(g) -> str:
    fair = g.get("fair") or {}
    if fair:
        k = max(fair, key=lambda x: fair[x] if fair[x] is not None else -1)
        if fair[k] is not None:
            return f"books {_side(g, k)} {fair[k] * 100:.0f}%"
    kh = g.get("kalshi_home")
    if kh is not None:
        return f"kalshi {g.get('home')} {kh * 100:.0f}%" if kh >= 0.5 else f"kalshi {g.get('away')} {(1 - kh) * 100:.0f}%"
    return "unpriced"


def _cert_label(g) -> str:
    """The label after "model" (addendum 473 item 3(c)): none when the card reads the model certified, else
    " (uncertified)", else " (certification not read)" (473 item 3(a): a failed or missing read, law 4)."""
    cert = g.get("certification")
    if cert == CERTIFIED:
        return ""
    return f" ({UNCERTIFIED})" if cert == UNCERTIFIED else f" ({NOT_READ})"


def row_text(g) -> str:
    """One card row for the phone (architect 2026-10-01): competition, teams,
    kickoff ET, model pick/prob/tier, reference, edge, Desk call, flags."""
    parts = [f"{_ko(g)} {g.get('competition') or str(g.get('sport')).upper()} {g.get('away')} @ {g.get('home')}"]
    if g.get("engine") == "model_edge" and g.get("pick"):
        prob = g.get("prob")
        parts.append(f"model{_cert_label(g)} {_side(g, g['pick'])} "
                     + (f"{prob * 100:.1f}%" if prob is not None else "?")
                     + (f" ({g['tier']})" if g.get("tier") else ""))
        ref = g.get("ref_p")
        parts.append(f"{g.get('ref_src') or 'books'} " + (f"{ref * 100:.1f}%" if ref is not None else "—"))
        edge = g.get("desk_edge") if g.get("desk_edge") is not None else g.get("edge_pp")
        if edge is not None and ref is not None:
            parts.append(f"{edge:+.1f}pp")
        if (c := _call_text(g)):
            parts.append(c)
    else:
        parts += ["market-only", _market_text(g)]
    flags = [x for x in ("QUARANTINE" if g.get("quarantine") else None, g.get("venue_flag"),
                         g.get("late_news"), "⚠ time unconfirmed" if g.get("time_flag") else None) if x]
    return " · ".join(parts + flags)


def _pct(v) -> str:
    return f"{v * 100:.1f}%" if v is not None else "?"


def line(d: dict) -> str:
    g, was, cls = d["g"], d.get("was"), d["cls"]
    if cls == "new_priced":
        what = "newly priced"
    elif cls == "tier":
        what = f"tier {was} -> {g['tier']}"
    elif cls == "quarantine":
        what = f"QUARANTINE {'ON' if g['quarantine'] else 'off'}"
    elif cls == "stale":
        what = f"venue {was or 'ok'} -> {g['venue_flag'] or 'ok'}"
    elif cls == "kickoff":
        what = f"kickoff moved from {_ko({'utc_date': was})} (status {g['status']})"
    elif cls == "t90_news":
        what = "injury/lineup news inside T-90: freshen triggered"
    elif cls == "line_move":
        what = f"LINE MOVE inside T-3h: {g.get('line_move')}: {g.get('late_news')} freshen triggered"
    elif cls == "qb_news":
        st = lambda v: "off the list" if v is None else (v or "listed")
        # #458: the name is display only; an item keyed by name says so (law 4: labelled), and so does one that
        # holds more than one entry
        tags = (["no provider id"] if d.get("by_name") else []) + ([f"{d['n']} entries"] if d.get("n", 1) > 1 else [])
        who = f"{d['team']} {d['player']}" + (f" ({', '.join(tags)})" if tags else "")
        head = f"QB NEWS {who}: {st(d['was'])} -> {st(d['now'])} · {len(d['games'])} game(s)"
        return head + "".join(f"\n  ↳ {row_text(x)}" for x in d["games"])
    elif cls == "model":
        p = was or {}
        what = (f"model updated: {_side(p, p.get('pick'))} {_pct(p.get('prob'))} -> "
                f"{_side(g, g.get('pick'))} {_pct(g.get('prob'))}")
    else:                                                    # call
        what = f"call changed: {_call_text(was or {}) or 'none'} -> {_call_text(g)}"
    return f"{row_text(g)}\n  ↳ {what}"


def _is_call(g) -> bool:
    return g.get("call") in ("PLAY", "LADDER")


def digest(cur: dict) -> str:
    games = sorted(cur.values(), key=lambda g: (not _is_call(g), g["utc_date"] or ""))   # calls first
    calls = sum(1 for g in games if _is_call(g))
    lines = [f"{len(games)} games in the next 24h; "
             f"{sum(1 for g in games if g['engine'] == 'model_edge')} with a model, "
             + (f"{calls} Desk call(s), " if any(g.get("call") for g in games) else "")
             + f"{sum(1 for g in games if g['quarantine'])} quarantined, "
             f"{sum(1 for g in games if g['venue_flag'])} STALE-BOOK?"]
    for g in games[:15]:
        lines.append(row_text(g))
    if len(games) > 15:
        lines.append(f"... {len(games) - 15} more on the card")
    return "\n".join(lines)


def body_order(send: list[dict]) -> list[dict]:
    """addendum 798 item 3(d): the urgent classes first, then a changed call, then the rest; a stable sort, so each
    group keeps the card's order (deltas()' order) as before."""
    return sorted(send, key=lambda d: 0 if d["cls"] in URGENT else 1 if d["cls"] == "call" else 2)


def page_body(send: list[dict]) -> str:
    """The page's body (addendum 798 item 3(d); 801 item 3(b)): the changes in body_order, never more than BODY_MAX,
    each added while the encoded body, with the room kept for the last line it would then need, still fits in
    sp_notify.BODY_BYTES, the bytes deliver sends; and, where it shows fewer than the title counts (every change in
    `send`), a last line that says how many it does not show, whether the 25 or the bytes left them out. The body
    it returns is never longer than BODY_BYTES encoded, so deliver cuts nothing from it."""
    import sp_notify
    limit = sp_notify.BODY_BYTES
    lines: list[str] = []
    for d in body_order(send)[:BODY_MAX]:
        nxt = line(d)
        rest = len(send) - len(lines) - 1                  # what the body would not show with this change in it
        trial = lines + [nxt] + ([NOT_SHOWN.format(n=rest)] if rest else [])
        if len("\n".join(trial).encode()) > limit:
            break
        lines.append(nxt)
    if len(lines) < len(send):
        lines.append(NOT_SHOWN.format(n=len(send) - len(lines)))
    return "\n".join(lines)


def run(card_path: Path, now_utc: datetime | None = None) -> dict:
    import sp_notify
    now_utc = now_utc or c.utc_now()
    et = now_utc.astimezone(ET)
    try:
        card = json.loads(Path(card_path).read_text())
    except (OSError, ValueError) as e:
        rec = {"kind": "window_page", "exit": 1, "error": type(e).__name__}
        c.append_receipt(rec)
        return rec
    sp = state_path()
    try:
        state = json.loads(sp.read_text())
    except (OSError, ValueError):
        state = {}
    first_run = not state
    cur, cur_t90 = snapshot(card), card.get("t90_signatures") or {}
    ds = [] if first_run else deltas(state.get("games", {}), cur, state.get("t90", {}), cur_t90)
    rekey = {"carried": 0, "baseline": []} if first_run else qb_rekey(state.get("games", {}), cur)   # #458
    # addendum 165 item 1: a capture-only league's line move is logged and receipted, never paged or freshened
    held = [d for d in ds if _capture_only_move(d)]
    # addendum 795 item 3(A): a wave league's STALE-BOOK? flip is logged and receipted, never paged
    flips = [d for d in ds if _wave_flag_flip(d)]
    ds = [d for d in ds if not (_capture_only_move(d) or _wave_flag_flip(d))]
    rows = {str(r.get("match_id")): r for r in card.get("fixtures", [])}
    moves = [capture_only_move_line(rows.get(d["id"]), str(d["g"].get("competition") or "").upper()) for d in held]
    flagged = [wave_flag_line(rows.get(d["id"]), str(d["g"].get("competition") or "").upper(), d["was"],
                              d["g"]["venue_flag"], card.get("exported_at")) for d in flips]
    for m in (*moves, *flagged):
        print(m, flush=True)
    quiet = QUIET[0] <= et.hour < QUIET[1]
    # QUARANTINE-CLASS (exempt from quiet hours, high priority): quarantine flips
    # and, by ruling 2026-09-29 on #65, line moves — early European kickoffs put
    # T-3h inside 00-07 ET, exactly when late news lands.
    send = [d for d in ds if not quiet or d["cls"] in URGENT]
    suppressed = len(ds) - len(send)
    paged = False
    if send:
        body = page_body(send)                               # addendum 798 item 3(d)
        paged = sp_notify.deliver("card", f"Next 24h: {len(send)} change(s)", body,
                                  topic_var="NTFY_CARD_TOPIC",
                                  priority="high" if any(d["cls"] in URGENT for d in send)
                                  else "default")
    did_digest = False
    today = et.date().isoformat()
    if et.hour >= DIGEST_HOUR and state.get("last_digest") != today:
        did_digest = sp_notify.deliver("card", f"Next 24h digest {today}", digest(cur),
                                       topic_var="NTFY_CARD_TOPIC", priority="default")
        state["last_digest"] = today
    state.update({"games": cur, "t90": cur_t90, "updated": c.iso(now_utc)})
    sp.parent.mkdir(parents=True, exist_ok=True)
    tmp = sp.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(sp)
    counts = {k: sum(1 for d in ds if d["cls"] == k) for k in CLASSES}
    rec = {"kind": "window_page", "exit": 0, "games": len(cur), "first_run": first_run,
           "deltas": counts, "quiet_hours": quiet, "suppressed": suppressed,
           "qb_rekey": rekey,
           "capture_only_moves": {"count": len(moves), "lines": moves},
           "wave_flag_flips": {"count": len(flagged), "lines": flagged},
           "paged": paged, "digest": did_digest,
           "freshen_needed": [{"id": d["id"], "sport": d["g"]["sport"],
                               "competition": d["g"]["competition"], "reason": d["cls"]}
                              for d in ds if d["cls"] in FRESHEN_CLASSES]}
    c.append_receipt(rec)
    return rec


def main(argv=None) -> int:
    c.load_host_env()
    argv = sys.argv[1:] if argv is None else argv
    card = Path(argv[0]) if argv else c.REPO / "exports" / "window_24h.json"
    return run(card).get("exit", 1)


if __name__ == "__main__":
    sys.exit(main())
