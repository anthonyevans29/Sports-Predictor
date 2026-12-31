"""
NCAA re-key receipt (ARCHITECT 2026-10-03, after `dedupe-matches --apply`
found 0 pairs on a table that showed 962 at 07:51): READ-ONLY.

"Confirm from the DB receipt (ext ids on the 32612/47549-class pairs now)
and record it; if 1,006 orphan rows remain under the old ids, say so ...
Georgia@Alabama still "no odds yet" at 16:48Z with no 429s — provider-side?
check the game id resolves."

Prints, for one competition (default NCAA, source api_american_football):
  1. rows, rows re-keyed in place (carrying "<source>_prev"), source-id
     leading digits (old 22xxx vs new 23xxx/24xxx classes);
  2. the natural-key clusters (same home AND away, kickoffs within 12h) by
     the same rules as match_dedupe.find_pairs: mergeable pairs (different
     ids), SAME-id pairs, missing-id pairs, clusters of 3+, and the twin
     guard's two refusals, each its own count (addendum 781 item 2(d): "It
     counts the two refusals apart by the guard's own two tests, imported and
     not copied"): a cluster with the placeholder team on a side, and a pair
     whose two full scores differ — so a 0 from the dedupe is explained, not
     assumed;
  3. rows with no twin by id class and status (the orphan count: an old-class
     row that is SCHEDULED with its kickoff in the past is stale); a stale row
     with the placeholder team on a side is counted apart, by the guard's own
     function (addendum 842 item 1(b)(iii)): with no live id in its set the
     orphan pass refuses it before any date search and marks none an orphan;
  4. the export window (now .. +days): rows vs distinct natural keys — two
     rows per game means duplicates are still in the window;
  5. --ids: each row's ext ids, _prev, status, kickoff, odds / snapshot rows;
  6. --game "Georgia@Alabama": every row of that pairing in the window, the
     same fields; with --resolve, each row's source id is looked up at the
     provider (GET /games?id=, GET /odds?game=; never prints the key).

    python scripts/ncaa_rekey_receipt.py --ids 32612 47549 --game "Georgia@Alabama" [--resolve]
    python scripts/ncaa_rekey_receipt.py --audit-merges      # PR #270 review: provenance audit of merges

--audit-merges: every row carrying "<source>_prev" (re-keyed in place, by a sync,
a dedupe merge or an orphan merge) with any OTHER same-pair row still within 48h
of it — a competing twin the merge did not weigh. Rows whose "<source>_rekeys"
log names the provenance are labelled with it. A zero reads "no current nearby
rows found" and nothing more (#270 review 2026-10-04): it sees only the CURRENT
table, so a merge that moved the keeper's kickoff can leave a twin outside 48h
of the new kickoff that was inside 48h of the old one.

--reconstruct-merges --backup PRE.db [--plan FILE] [--expect N] (#270 review
2026-10-04): every orphan merge in the provenance log, rebuilt against the
retained PRE-APPLY backup (opened read-only): the original connected twin group
(same pair, kickoffs within 48h, different ids), the keeper's and the merged
row's pre ids / sids / kickoffs, the keeper's post kickoff (a shift is named),
every reference move (per table referencing matches: each pre row's identity —
rowid and content — and destination, plus rows on the keeper that were not in
the backup), and any same-pair row near the PRE or the POST kickoff
outside the group. --plan cross-checks the pasted `dedupe-matches --orphans`
apply output ([merge] lines): keeper AND merged row ids and both provider ids. Anything the backup or the log cannot show reads
UNKNOWN (law 4). --expect N states the reported cohort size; the receipt says
whether it accounts for all N.

Opens the DB read-only; writes nothing. --db (addendum 582 item 4): the app's configured database (no --db, or a
--db that is it by resolved path or identity) keeps its open (mode=ro; --reconstruct-merges: #421's fallback, the live
file's alone); any other file is a copy opened mode=ro&immutable=1 through src/walters/db_copy.py, no fallback, refused
(exit 2, nothing read) under data/, with a -wal/-shm/-journal sidecar beside it, absent, empty, or unreadable through
immutable=1; a machine whose configuration is not loaded reads its own live file as a copy under data/ and refuses
(addendum 582 item 4). A copy that opens and cannot be read whole (a column is missing, or a stored value is not of
its column's type: a sport our enum lacks, text that is not UTF-8, ids that are not JSON) is refused in one line too,
exit 2, no count printed (addendum 842 item 1(b)(i)).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "deploy" / "hosting"))
import sp_common as c  # noqa: E402

sys.path.insert(0, str(REPO))
# ONE definition, shared with the sync's NCAA placeholder re-key (ARCHITECT 2026-10-09, addendum 30 item 3)
from src.ingestion.placeholder import is_placeholder_kickoff, placeholder_resolved  # noqa: E402,F401
# THE TWIN GUARD'S OWN TWO TESTS (addendum 781 item 2(d)), imported and not copied; its module imports no ORM at the top
from src.ingestion.match_dedupe import _has_placeholder_side, _scores_contradict  # noqa: E402

WINDOW_H = 12
BASE = "https://v1.american-football.api-sports.io"


def _dt(v):
    if v is None:
        return None
    return datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=None)


def _sid_class(sid) -> str:
    s = str(sid or "")
    return f"{s[:2]}xxx" if s.isdigit() and len(s) >= 4 else ("none" if not s else "other")


def load(con, comp_code: str, source: str):
    cur = con.execute("SELECT id FROM competitions WHERE code = ?", (comp_code,))
    row = cur.fetchone()
    if row is None:
        raise SystemExit(f"competition {comp_code} not in DB")
    names = dict(con.execute("SELECT id, name FROM teams"))
    odds = Counter(dict(con.execute("SELECT match_id, COUNT(*) FROM odds GROUP BY match_id")))
    snaps = Counter(dict(con.execute("SELECT match_id, COUNT(*) FROM odds_snapshots GROUP BY match_id")))
    rows = []
    for mid, h, a, utc, st, st_raw, hs, as_, ext in con.execute(
            "SELECT id, home_team_id, away_team_id, utc_date, status, status_raw, home_score, away_score, "
            "external_ids FROM matches WHERE competition_id = ?", (row[0],)):
        e = json.loads(ext) if isinstance(ext, str) and ext else (ext or {})
        rows.append({"id": mid, "home": h, "away": a, "home_name": names.get(h), "away_name": names.get(a),
                     "utc": _dt(utc), "status": st, "status_raw": st_raw,
                     "score": None if hs is None else f"{hs}-{as_}", "sid": e.get(source),
                     # what the guard's two tests read, under the names they read
                     "guard": SimpleNamespace(home_team_id=h, away_team_id=a, home_score=hs, away_score=as_),
                     "prev": e.get(f"{source}_prev") or [], "rekeys": e.get(f"{source}_rekeys") or [],
                     "odds": odds.get(mid, 0), "snaps": snaps.get(mid, 0)})
    return rows


def placeholder_ids(con, comp_code: str, source: str) -> frozenset:
    """The guard's own set (match_dedupe.placeholder_team_ids, its source gate included), read through a session on the
    receipt's own open connection: no second open, nothing written; the caller still closes `con`."""
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from src.db.schema import Competition
    from src.ingestion.match_dedupe import placeholder_team_ids
    with Session(create_engine("sqlite://", creator=lambda: con, poolclass=StaticPool)) as s:
        sport = s.execute(select(Competition.sport).where(Competition.code == comp_code)).scalars().first()
        return placeholder_team_ids(s, sport, source)


def clusters(rows, p_ids=frozenset()):
    """The match_dedupe.find_pairs grouping, reported in full, its refusals in find_pairs' own order: the placeholder
    side, 3+ rows, a missing or the same id, then two full scores that differ."""
    by_pair = defaultdict(list)
    for r in rows:
        by_pair[(r["home"], r["away"])].append(r)
    win, seen, out = timedelta(hours=WINDOW_H), set(), []
    for prs in by_pair.values():
        prs.sort(key=lambda r: (r["utc"] or datetime.min, r["id"]))
        for r in prs:
            if r["id"] in seen or r["utc"] is None:
                continue
            cl = [x for x in prs if x["utc"] and abs(x["utc"] - r["utc"]) <= win]
            if len(cl) < 2:
                continue
            seen.update(x["id"] for x in cl)
            ids = [x["sid"] for x in cl]
            kind = ("placeholder_team" if _has_placeholder_side(r["guard"], p_ids)
                    else "cluster_3plus" if len(cl) > 2 else "missing_id" if None in ids
                    else "same_id" if len(set(ids)) < 2
                    else "contradicting_scores" if _scores_contradict(cl[0]["guard"], cl[1]["guard"])
                    else "mergeable")
            out.append((kind, sorted(cl, key=lambda x: x["id"])))
    return out, seen


def show(r) -> str:
    return (f"id {r['id']} · {r['away_name']} @ {r['home_name']} · {r['utc']} · {r['status']}/{r['status_raw']}"
            f" · score {r['score']} · sid {r['sid']} · prev {r['prev']} · odds {r['odds']} · snapshots {r['snaps']}")


def resolve(sid) -> str:
    """GET-only provider lookup for one game id (the key is never printed)."""
    import requests

    key = os.environ.get("API_AMERICAN_FOOTBALL_KEY") or os.environ.get("API_FOOTBALL_KEY") \
        or c._dotenv().get("API_AMERICAN_FOOTBALL_KEY") or c._dotenv().get("API_FOOTBALL_KEY")
    if not key:
        return "provider: no API key in env/.env — not looked up"
    h = {"x-apisports-key": key}
    out = []
    for path, params in (("games", {"id": sid}), ("odds", {"game": sid})):
        try:
            r = requests.get(f"{BASE}/{path}", headers=h, params=params, timeout=20)
            body = r.json()
        except Exception as e:  # noqa: BLE001 — a receipt, never a crash
            out.append(f"/{path}: {type(e).__name__}")
            continue
        resp, err = body.get("response") or [], body.get("errors")
        if path == "games":
            g = resp[0] if resp else None
            out.append(f"/games?id={sid}: HTTP {r.status_code} · " + (
                f"resolves: {g['teams']['away']['name']} @ {g['teams']['home']['name']} · "
                f"{g['game']['date']['date']} {g['game']['date'].get('time')} · {g['game']['status']['short']}"
                if g else f"NOT FOUND (results {body.get('results')}, errors {err or 'none'})"))
        else:
            books = len(resp[0].get("bookmakers") or []) if resp else 0
            out.append(f"/odds?game={sid}: HTTP {r.status_code} · results {body.get('results')} · "
                       f"bookmakers {books} · errors {err or 'none'}")
    return " | ".join(redact_all(out))


def redact_all(lines):
    return [c.redact(x) for x in lines]


TWIN_H = 48                                            # match_dedupe.TWIN_H (the orphan twin window)


def open_read(p: Path):
    """The live --db's and the --backup's read-only open; one that refuses mode=ro (the 2026-10-03 hotfix) falls back
    to a plain connect, SELECT only. A --db copy never reaches it: open_copy, no fallback (582 item 4(a)). (con, form)."""
    try:
        con = c.ro_connect(p)
        con.execute("SELECT 1 FROM matches LIMIT 1")
        return con, "mode=ro URI"
    except sqlite3.OperationalError:
        con = sqlite3.connect(str(p), timeout=60)
        con.execute("SELECT 1 FROM matches LIMIT 1")
        return con, "plain connect (mode=ro refused), SELECT only"


def ref_columns(con) -> list:
    """[(table, column)] for every column referencing matches.id."""
    out = []
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        for fk in con.execute(f'PRAGMA foreign_key_list("{t}")'):
            if fk[2] == "matches" and fk[4] == "id":
                out.append((t, fk[3]))
    return out


def ref_rows(con, t, col, ids) -> dict | None:
    """{rowid: (match_id, content)} for the rows of t.col referencing `ids`; content = every column but the
    reference itself, so a REPLACED row (same count, different identity or content) is visible (#277
    review). None when the table has no rowid (identity UNKNOWN)."""
    if not ids:
        return {}
    try:
        cur = con.execute(f'SELECT rowid, * FROM "{t}" WHERE "{col}" IN ({",".join("?" * len(ids))})', list(ids))
    except sqlite3.OperationalError:
        return None
    names = [d[0] for d in cur.description]
    ci = names.index(col, 1)
    skip = {0} | {i for i, n in enumerate(names) if n == col}   # a rowid-alias key reports rowid under col's name
    out = {}
    for row in cur:
        out[row[0]] = (row[ci], tuple(v for i, v in enumerate(row) if i not in skip))
    return out


def ref_by_rowid(con, t, col, rowids) -> dict | None:
    """{rowid: (match_id, content)} for specific rowids (where did each pre row go?)."""
    if not rowids:
        return {}
    try:
        cur = con.execute(f'SELECT rowid, * FROM "{t}" WHERE rowid IN ({",".join("?" * len(rowids))})', list(rowids))
    except sqlite3.OperationalError:
        return None
    names = [d[0] for d in cur.description]
    ci = names.index(col, 1)
    skip = {0} | {i for i, n in enumerate(names) if n == col}
    return {row[0]: (row[ci], tuple(v for i, v in enumerate(row) if i not in skip)) for row in cur}


def max_rowid(con, t) -> int | None:
    """The backup's highest rowid in t: 0 for an EMPTY table (every current row is then post-backup —
    #279 review, Codex P2), None only when the table cannot be read (no table / no rowid)."""
    try:
        v = con.execute(f'SELECT max(rowid) FROM "{t}"').fetchone()[0]
    except sqlite3.OperationalError:
        return None
    return 0 if v is None else v


COPY_PROBE_TABLES = ("competitions", "teams", "odds", "odds_snapshots", "matches")     # every table load() reads


def db_kind(arg):
    """Addendum 582 item 4 (#1089): ("live", path) for no --db or a --db that is the app's configured database (it
    keeps ro_connect / open_read, #421's fallback, the live file's alone); else ("copy", resolved path) once db_copy's
    fence passes; raises db_copy.CopyRefused before any open (empty, under data/, a sidecar beside it, or absent)."""
    from src.walters import db_copy
    if arg is None:
        return "live", c.db_path()
    kind, path = db_copy.classify(arg)
    return kind, (Path(arg) if kind == "live" else path)


def open_copy(p: Path):
    """A copy (582 item 4(a)): mode=ro&immutable=1 through db_copy.connect_copy, no fallback; one it cannot read (not a
    SQLite file, or a table of COPY_PROBE_TABLES missing) is refused (db_copy.CopyRefused: one line, the path and the
    error class, never a row) and its connection closed."""
    from src.walters import db_copy
    con = db_copy.connect_copy(p)
    try:
        for t in COPY_PROBE_TABLES:
            con.execute(f"SELECT 1 FROM {t} LIMIT 1")
    except sqlite3.Error as e:
        con.close()
        raise db_copy.CopyRefused(f"REFUSED: --db {p}: cannot be read through a mode=ro&immutable=1 URI "
                                  f"({type(e).__name__}: {e}); no fallback; nothing read") from None
    return con


def unreadable_copy(p: Path, e: Exception) -> str:
    """The one line for a copy that opened and cannot be read whole (addendum 842 item 1(b)(i)): the path, the error's
    class and SQLite's words where they name a missing table or column alone (its undecodable-text message quotes the
    stored value); never a statement or a stored value."""
    err = getattr(e, "orig", None) or e
    said = f": {err}" if re.fullmatch(r"no such (table|column): [\w.]+", str(err)) else ""
    return (f"REFUSED: --db {p}: the copy cannot be read whole ({type(err).__name__}{said}); no fallback; "
            "no count printed")


def twin_group(rows_of_pair, start) -> list:
    """The connected component of `start` in the twin graph (kickoffs within TWIN_H, different ids)."""
    seen, todo = {start["id"]}, [start]
    while todo:
        r = todo.pop()
        for x in rows_of_pair:
            if x["id"] in seen or not (x["utc"] and r["utc"] and x["sid"] and r["sid"]):
                continue
            if x["sid"] != r["sid"] and abs(x["utc"] - r["utc"]) <= timedelta(hours=TWIN_H):
                seen.add(x["id"])
                todo.append(x)
    return sorted((x for x in rows_of_pair if x["id"] in seen), key=lambda x: x["id"])


def parse_plan(path) -> dict:
    """{keeper id: {"rows": {(row id, sid), (twin id, twin sid)}, "merged": id}} from the pasted
    `[merge] id X sid Y … {'twin': T, 'twin_sid': S, 'keeper': K}` lines — BOTH row ids and BOTH
    provider ids, so a plan naming a different merged row cannot pass (#277 review)."""
    import ast
    out = {}
    for ln in Path(path).read_text(errors="replace").splitlines():
        m = re.search(r"\[merge\] id (\d+) sid (\S+) .*?(\{.*\})\s*$", ln)
        if not m:
            continue
        try:
            kw = ast.literal_eval(m.group(3))
        except (ValueError, SyntaxError):
            continue
        rid, twin = int(m.group(1)), kw.get("twin")
        keeper = kw.get("keeper", min(rid, twin) if twin else rid)
        out[keeper] = {"rows": {(rid, str(m.group(2))), (twin, str(kw.get("twin_sid")))},
                       "merged": twin if keeper == rid else rid}
    return out


def reconstruct(cur_path: Path, pre_path: Path, comp: str, source: str, plan_path, expect, cur_kind="live") -> int:
    pre_con, form = open_read(pre_path)
    if cur_kind == "live":
        cur_con, _ = open_read(cur_path)
    else:                                              # a copy: mode=ro&immutable=1, no fallback (582 item 4)
        from src.walters import db_copy
        try:
            cur_con = open_copy(cur_path)
        except db_copy.CopyRefused as e:
            pre_con.close()
            print(e)
            return db_copy.EXIT_REFUSED
    pre, cur = load(pre_con, comp, source), load(cur_con, comp, source)
    pre_by, cur_by = {r["id"]: r for r in pre}, {r["id"]: r for r in cur}
    pre_pair = defaultdict(list)
    for r in pre:
        if r["status"] not in ("CANCELLED", "STALE_ORPHAN"):
            pre_pair[(r["home"], r["away"])].append(r)
    cur_pair = defaultdict(list)
    for r in cur:
        cur_pair[(r["home"], r["away"])].append(r)
    merges = [(r, e) for r in cur for e in (r["rekeys"] or []) if e.get("via") == "orphan-merge"]
    plan = parse_plan(plan_path) if plan_path else None
    print(f"8. MERGE COHORT RECONSTRUCTION · pre-apply backup {pre_path.name} ({form}) · "
          f"orphan merges in the provenance log: {len(merges)}"
          + (f" · reported {expect}" if expect is not None else ""))
    unlogged = [r for r in cur if r["prev"] and not r["rekeys"]]
    if unlogged:
        print(f"   re-keyed rows with NO provenance log (pre-log; merge provenance UNKNOWN): {len(unlogged)}")
    flags, accounted = Counter(), Counter()
    keeper_ids = []
    for k, e in merges:
        kp = pre_by.get(k["id"])
        keeper_ids.append(k["id"])
        print(f"   merge → keeper id {k['id']} · {k['away_name']} @ {k['home_name']} · log {e.get('from')} → "
              f"{e.get('to')} at {e.get('at') or 'UNKNOWN'}")
        if kp is None:
            print("      keeper NOT in the pre-apply backup — pre state UNKNOWN")
            flags["keeper absent from backup"] += 1
            continue
        sids = {str(e.get("from")), str(e.get("to"))}
        gone = [x for x in pre_pair[(kp["home"], kp["away"])] if x["id"] not in cur_by and x["id"] != kp["id"]]
        merged = [x for x in gone if str(x["sid"]) in sids] or None
        group = twin_group(pre_pair[(kp["home"], kp["away"])], kp)
        print(f"      pre group ({len(group)} row(s)): "
              + "; ".join(f"id {x['id']} sid {x['sid']} {x['utc']} {x['status']}"
                          f"{'' if x['id'] in cur_by else ' (gone)'}" for x in group))
        if merged is None:
            print("      merged row: UNKNOWN (no gone same-pair row carries the logged ids)")
            flags["merged row UNKNOWN"] += 1
            mrow = None
        else:
            mrow = merged[0]
            if len(merged) > 1:
                print(f"      merged row AMBIGUOUS: {[x['id'] for x in merged]}")
                flags["merged row ambiguous"] += 1
            print(f"      merged row id {mrow['id']} sid {mrow['sid']} pre kickoff {mrow['utc']}")
        if len(group) != 2 or (mrow and mrow["id"] not in [x["id"] for x in group]):
            print("      ⚠ the pre group is not exactly {keeper, merged row}")
            flags["group not a clean pair"] += 1
        shift = (k["utc"] - kp["utc"]) if (k["utc"] and kp["utc"]) else None
        # placeholder → REAL kickoff only (#279 review, Codex P2): the destination must not itself be a
        # placeholder time (04:00Z → next/previous day's 04:00Z is a date change, flagged)
        placeholder = placeholder_resolved(kp["utc"], k["utc"])
        print(f"      keeper kickoff pre {kp['utc']} → post {k['utc']}"
              + ((" · placeholder 04:00Z → real kickoff (accounted, ARCHITECT 2026-10-05)" if placeholder
                  else f" · SHIFTED {shift}") if shift else "" if shift is not None else " · UNKNOWN"))
        if placeholder:
            accounted["placeholder kickoff resolved"] += 1
        elif shift:
            flags["keeper kickoff shifted"] += 1
        ids = [k["id"]] + ([mrow["id"]] if mrow else [])
        moves = []
        for t, col in ref_columns(pre_con):
            pre_rows = ref_rows(pre_con, t, col, ids)
            post_rows = ref_rows(cur_con, t, col, [k["id"]] + ([mrow["id"]] if mrow else []))
            if pre_rows is None or post_rows is None:
                moves.append(f"{t}.{col}: row identity UNKNOWN (no rowid)")
                flags["reference identity UNKNOWN"] += 1
                continue
            if not pre_rows and not post_rows:
                continue
            went = ref_by_rowid(cur_con, t, col, list(pre_rows)) or {}
            pk = sum(1 for v in pre_rows.values() if v[0] == k["id"])
            pm = sum(1 for v in pre_rows.values() if mrow and v[0] == mrow["id"])
            qk = sum(1 for v in post_rows.values() if v[0] == k["id"])
            qm = sum(1 for v in post_rows.values() if mrow and v[0] == mrow["id"])
            bad, ok_cls = [], Counter()
            if mrow is None:
                bad.append("merged row UNKNOWN")
            gone = {}
            for rid, (src_mid, content) in sorted(pre_rows.items()):
                if rid not in went:
                    gone[rid] = content
                elif went[rid][0] != k["id"]:
                    bad.append(f"row {rid} now on match {went[rid][0]}")
                elif went[rid][1] != content:
                    bad.append(f"row {rid} content changed")
            new_rows = sorted(set(post_rows) - set(pre_rows))
            # RE-POINTED (ARCHITECT 2026-10-05): a table keyed BY match_id has rowid == match_id, so the
            # merge's re-point moves the row to a new rowid with identical content: pair them, accounted
            for nr in list(new_rows):
                twin_old = next((g for g, c in gone.items() if c == post_rows[nr][1]), None)
                if twin_old is not None and post_rows[nr][0] == k["id"]:
                    del gone[twin_old]
                    new_rows.remove(nr)
                    ok_cls["re-pointed (rowid follows match_id)"] += 1
            # POST-BACKUP (ARCHITECT 2026-10-05): rowid above the backup's max = created by a later sync
            mx = max_rowid(pre_con, t)
            # ...and only when it points at the KEEPER: no FK enforcement here, so a later row can still
            # dangle on the merged-away id (Codex on #279) — that one is a destination failure
            post_backup = [nr for nr in new_rows if mx is not None and nr > mx]
            dangling = [nr for nr in post_backup if post_rows[nr][0] != k["id"]]
            post_backup = [nr for nr in post_backup if nr not in dangling]
            if post_backup:
                ok_cls["created after the backup"] += len(post_backup)
            if dangling:
                bad.append(f"rows {dangling[:5]} created after the backup still on merged match "
                           f"{post_rows[dangling[0]][0]}")
            unexplained = [nr for nr in new_rows if nr not in post_backup and nr not in dangling]
            bad += [f"row {rid} gone" for rid in sorted(gone)]
            if unexplained:
                bad.append(f"rows {unexplained[:5]} not in the backup (rowid ≤ the backup's max {mx})")
            for kcls, n in ok_cls.items():
                accounted[kcls] += n
            moves.append(f"{t}: keeper {pk}→{qk}, merged {pm if mrow else 'UNKNOWN'}→{qm if mrow else 'UNKNOWN'}"
                         + (f" ⚠ {'; '.join(bad[:4])}" if bad else " (every row identity and destination verified)")
                         + (f" · accounted: {dict(ok_cls)}" if ok_cls else ""))
            if bad:
                flags["reference move not accounted"] += 1
        print("      references: " + ("; ".join(moves) or "none on either row"))
        if plan is not None:
            pe = plan.get(k["id"])
            if pe is None:
                pass                                   # reported once below (the console samples merge lines)
            elif mrow is None:
                print("      plan: merged row UNKNOWN in the backup — the plan's rows cannot be verified")
                flags["plan rows UNKNOWN"] += 1
            else:
                have = {(k["id"], str(kp["sid"])), (mrow["id"], str(mrow["sid"]))}
                if pe["rows"] != have or pe["merged"] != mrow["id"]:
                    print(f"      ⚠ plan disagrees: plan rows {sorted(pe['rows'], key=str)} merged {pe['merged']} vs "
                          f"reconstructed {sorted(have, key=str)} merged {mrow['id']}")
                    flags["plan disagrees with the reconstruction"] += 1
                else:
                    print("      plan: keeper + merged row ids and both provider ids match")
        near = {}
        for when, label in ((kp["utc"], "pre"), (k["utc"], "post")):
            if not when:
                continue
            for src, rows_ in (("backup", pre_pair[(kp["home"], kp["away"])]), ("now", cur_pair[(kp["home"], kp["away"])])):
                for x in rows_:
                    if x["id"] in ids or not x["utc"] or abs(x["utc"] - when) > timedelta(hours=TWIN_H):
                        continue
                    near.setdefault((x["id"], src), (x, set()))[1].add(label)
        for (xid, src), (x, labels) in sorted(near.items()):
            print(f"      ⚠ same-pair row near the {'/'.join(sorted(labels))} kickoff ({src}): id {xid} sid {x['sid']} "
                  f"{x['utc']} {x['status']}")
            flags["same-pair row near pre/post kickoff"] += 1
    if plan is not None:
        missing = sorted(set(plan) - set(keeper_ids))
        extra = sorted(set(keeper_ids) - set(plan))
        print(f"   plan cross-check ({len(plan)} [merge] line(s) parsed): in the plan but not in the log {missing or 'none'}"
              f" · in the log but not in the pasted plan {extra or 'none'}"
              + (" (the console prints --sample merge lines; '… N more' are not in the paste)" if extra else ""))
        if missing:
            flags["plan merge not in the log"] += len(missing)
    n_acc = len(merges) if expect is None else f"{len(merges)}/{expect}"
    verdict = "ACCOUNTED" if (expect is None or len(merges) == expect) and not flags else "REVIEW"
    print(f"   RECONSTRUCTION: merges {n_acc} · flags {dict(flags) or 'none'} · accounted classes "
          f"{dict(accounted) or 'none'} · {verdict}")
    pre_con.close()
    cur_con.close()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--competition", default="NCAA")
    ap.add_argument("--source", default="api_american_football")
    ap.add_argument("--ids", nargs="*", type=int, default=[])
    ap.add_argument("--game", default=None, help='"Away@Home" (substring match on team names)')
    ap.add_argument("--days", type=int, default=7, help="export window length from now (UTC)")
    ap.add_argument("--resolve", action="store_true", help="look --game rows' ids up at the provider (GET)")
    ap.add_argument("--audit-merges", action="store_true", help="re-keyed rows with a same-pair row within 48h")
    ap.add_argument("--reconstruct-merges", action="store_true",
                    help="rebuild every orphan merge against the pre-apply --backup (read-only)")
    ap.add_argument("--backup", default=None, help="the retained PRE-APPLY .backup file (read-only)")
    ap.add_argument("--plan", default=None, help="the pasted dedupe-matches --orphans --apply output (optional)")
    ap.add_argument("--expect", type=int, default=None, help="the reported merge count (e.g. 30)")
    ap.add_argument("--db", default=None,
                    help="the app's configured database keeps its open (mode=ro; --reconstruct-merges: #421's "
                    "fallback, the live file's alone); any other file is a copy opened mode=ro&immutable=1, no "
                    "fallback, refused (exit 2, nothing read) under data/, with a -wal/-shm/-journal sidecar beside "
                    "it, absent, empty, or unreadable through immutable=1; a machine whose configuration is not "
                    "loaded reads its own live file as a copy under data/ and refuses (addendum 582 item 4)")
    ap.add_argument("--now", default=None, help=argparse.SUPPRESS)       # tests
    a = ap.parse_args(argv)
    from src.walters import db_copy
    try:
        kind, p = db_kind(a.db)                        # addendum 582 item 4: refused before any open
    except db_copy.CopyRefused as e:
        print(e)
        return db_copy.EXIT_REFUSED
    now = _dt(a.now) if a.now else datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        con = c.ro_connect(p) if kind == "live" else open_copy(p)   # a copy it cannot read: one REFUSED line, exit 2
    except db_copy.CopyRefused as e:
        print(e)
        return db_copy.EXIT_REFUSED
    from sqlalchemy.exc import SQLAlchemyError
    try:
        rows = load(con, a.competition, a.source)
        p_ids = placeholder_ids(con, a.competition, a.source)
    except (sqlite3.Error, SQLAlchemyError, LookupError, ValueError) as e:
        # SQLAlchemy raises LookupError itself for a name no enum of ours holds; a KeyError or IndexError is our own bug
        if kind == "live" or isinstance(e, (KeyError, IndexError)):
            raise
        print(unreadable_copy(p, e))
        return db_copy.EXIT_REFUSED
    finally:
        con.close()
    form = "read-only" if kind == "live" else "read-only, copy: mode=ro&immutable=1"
    print(f"NCAA RE-KEY RECEIPT · {a.competition} ({a.source}) · db {p} ({form}) · now {now:%Y-%m-%dT%H:%MZ}")
    rek = [r for r in rows if r["prev"]]
    print(f"1. rows {len(rows)} · re-keyed in place (carry {a.source}_prev) {len(rek)} · source-id classes "
          f"{dict(sorted(Counter(_sid_class(r['sid']) for r in rows).items()))}")
    cl, in_cluster = clusters(rows, p_ids)
    kinds = Counter(k for k, _ in cl)
    print(f"2. natural-key clusters (same home+away, kickoffs ≤{WINDOW_H}h): {sum(kinds.values())} · "
          f"mergeable (different ids) {kinds['mergeable']} · SAME id {kinds['same_id']} · "
          f"missing id {kinds['missing_id']} · 3+ rows {kinds['cluster_3plus']}")
    print(f"   refused by the twin guard (never merged): placeholder team on a side {kinds['placeholder_team']} · "
          f"two full scores that differ {kinds['contradicting_scores']}")
    print(f"   id-class pattern per cluster: "
          f"{dict(Counter((k, tuple(_sid_class(x['sid']) for x in xs)) for k, xs in cl).most_common(8))}")
    for k in ("mergeable", "same_id", "missing_id", "cluster_3plus", "placeholder_team", "contradicting_scores"):
        for _, xs in [z for z in cl if z[0] == k][:2]:
            print(f"   e.g. [{k}]")
            for x in xs:
                print(f"      {show(x)}")
    lone = [r for r in rows if r["id"] not in in_cluster]
    past = [r for r in lone if r["status"] == "SCHEDULED" and r["utc"] and r["utc"] < now - timedelta(hours=6)]
    held = [r for r in past if _has_placeholder_side(r["guard"], p_ids)]    # the guard's third place, the orphan pass
    stale = [r for r in past if not _has_placeholder_side(r["guard"], p_ids)]
    print(f"3. rows with no twin: {len(lone)} by id class/status "
          f"{dict(Counter((_sid_class(r['sid']), r['status']) for r in lone).most_common(10))}")
    print(f"   of which SCHEDULED with kickoff >6h past (stale; orphan candidates): {len(stale)} "
          f"by id class {dict(Counter(_sid_class(r['sid']) for r in stale))}")
    print(f"   counted apart, the same but with the placeholder team on a side (the twin guard: no date search, no orphan "
          f"mark): {len(held)} by id class {dict(Counter(_sid_class(r['sid']) for r in held))}")
    win = [r for r in rows if r["utc"] and now <= r["utc"] <= now + timedelta(days=a.days)]
    keys = {(r["home"], r["away"], r["utc"].date()) for r in win}
    print(f"4. export window {now:%Y-%m-%d} .. +{a.days}d: rows {len(win)} · distinct games (home, away, date) "
          f"{len(keys)} · rows with odds {sum(1 for r in win if r['odds'])} · "
          f"{'DUPLICATES IN WINDOW' if len(win) > len(keys) else 'one row per game'}")
    if a.ids:
        print("5. rows by id:")
        by_id = {r["id"]: r for r in rows}
        for i in a.ids:
            print(f"   {show(by_id[i]) if i in by_id else f'id {i}: not in {a.competition}'}")
    if a.audit_merges:
        rk = [r for r in rows if r["prev"]]
        by_pair = {}
        for r in rows:
            by_pair.setdefault((r["home"], r["away"]), []).append(r)
        hits = []
        for r in rk:
            near = [x for x in by_pair[(r["home"], r["away"])] if x["id"] != r["id"] and x["utc"] and r["utc"]
                    and abs(x["utc"] - r["utc"]) <= timedelta(hours=48)]
            if near:
                hits.append((r, near))
        via = Counter(v.get("via") for r in rk for v in (r.get("rekeys") or []))
        print(f"7. merge provenance audit: {len(rk)} re-keyed row(s) · provenance log {dict(via) or '{} (pre-log)'} · "
              f"with another same-pair row within 48h: {len(hits)} "
              f"({'no current nearby rows found' if not hits else 'REVIEW these'})")
        if not hits:
            print("   (current table only: it cannot see a pre-merge kickoff — --reconstruct-merges --backup "
                  "checks the cohort against the pre-apply backup)")
        for r, near in hits:
            print(f"   {show(r)}")
            for x in near:
                print(f"      near: {show(x)}")
    if a.reconstruct_merges:
        if not a.backup:
            print("8. --reconstruct-merges needs --backup PRE.db (the retained pre-apply backup) — REFUSED")
            return 2
        return reconstruct(p, Path(a.backup), a.competition, a.source, a.plan, a.expect, kind)
    if a.game:
        away, _, home = a.game.partition("@")
        hits = [r for r in rows if r["utc"] and abs(r["utc"] - now) <= timedelta(days=a.days)
                and away.strip().lower() in (r["away_name"] or "").lower()
                and home.strip().lower() in (r["home_name"] or "").lower()]
        print(f"6. {a.game}: {len(hits)} row(s) within ±{a.days}d")
        for r in hits:
            print(f"   {show(r)}")
            if a.resolve and r["sid"]:
                print(f"      {resolve(r['sid'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
