#!/usr/bin/env python3
"""The paste-ready receipts table for the architect (H0-19: the pasted table
is the H1 handoff).

    sp_receipts.py [--since 24h|7d|2026-10-08] [--steps]

Chain / backup / page / failure / boot / deploy lines, failures first, as a
markdown table: time, host, what, exit, duration, key line, backup sha prefix.
--steps adds per-step rows. Read-only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import closing as cl  # noqa: E402
import sp_common as c  # noqa: E402


def parse_since(s: str, now: datetime) -> datetime:
    m = re.fullmatch(r"(\d+)([hd])", s)
    if m:
        n = int(m.group(1))
        return now - (timedelta(hours=n) if m.group(2) == "h" else timedelta(days=n))
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def _q(v) -> str:
    return "?" if v is None else str(v)


NOTICE_NOT_TAKEN_TEXT = "NOTICE NOT TAKEN: no channel took it"


def key_line(r: dict) -> str:
    """The line's key text; addendum 503 item 1 Q7: a line whose notice no channel took says so ("it must read
    plainly in the receipts' steps view")."""
    out = _key_line(r)
    if r.get(cl.NOTICE_NOT_TAKEN):
        return f"{out}; {NOTICE_NOT_TAKEN_TEXT}" if out else NOTICE_NOT_TAKEN_TEXT
    return out


def _key_line(r: dict) -> str:
    k = r.get("kind")
    if k == "chain":
        if r.get("skipped") or r.get("refused"):
            return r.get("skipped") or f"refused: {r['refused']}"
        # addendum 204 item 3(c) (#728): a step that skipped listings of clubs not in the DB says so here too
        sk = r.get("listings_skipped") or []
        sbt = r.get("scores_by_team")       # addendum 295 item 4 (#885): both counts, whenever a step printed them
        obt = r.get("odds_by_team")         # addendum 297 C(iii): the odds commands' two counts, likewise
        return (f"steps {r.get('steps_ok')}/{r.get('steps_total')}; exports {len(r.get('exports') or [])}"
                + (f"; listings skipped (clubs not in the DB) {sum(x.get('n') or 0 for x in sk)} in "
                   f"{len(sk)} step(s)" if sk else "")
                + (f"; orientation_reversed {sbt.get('orientation_reversed')} · teams_mismatch_refused "
                   f"{sbt.get('teams_mismatch_refused')}" if sbt else "")
                # addendum 297 C(iii): both odds counts, whenever a step printed them ("?" for a line none printed)
                + (f"; orientation_swapped {_q(obt.get('orientation_swapped'))} · orientation_mismatch_unpriced "
                   f"{_q(obt.get('orientation_mismatch_unpriced'))}" if obt else "")
                # addendum 332 item 3 (#921): "a receipt line counts the held steps" — said whenever one was held
                + (f"; held steps (SP_SYNC_HOLD) {(r.get('sync_held') or {}).get('n')}"
                   if (r.get("sync_held") or {}).get("n") else "")
                + (f"; {r['release']}" if r.get("release") else ""))
    if k == "backup":
        return f"{r.get('file')} integrity={r.get('integrity')}" + (
            f" ERROR {r['error']}" if r.get("error") else "")
    if k == "step":
        if r.get("skipped"):
            return f"skipped ({r['skipped']})"
        return (r.get("tail") or [""])[-1][:90]
    if k in ("page", "failure"):
        return f"{r.get('title')} (delivered={r.get('delivered')})"
    if k == "boot":
        return (f"boot {(r.get('boot_id') or '')[:8]} {r.get('release') or 'release ?'} kernel {r.get('kernel')} "
                f"{r.get('reason') or ''}")
    if k == "closing":                # addendum 45 (#408): the closing line's key line
        head = f"{r.get('family')} {r.get('start')}"
        if r.get("refused"):
            return f"{head} refused: {r['refused']}"
        if r.get("superseded"):
            return f"{head} superseded ({r.get('why')})"
        if r.get("failed"):
            return f"{head} attempt {r.get('attempt')} FAILED: {r['failed']}"
        if "mirror" in r:             # 736 item 3: queued under the lock; its mirror line says what the push did
            m = r.get("mirror") or {}
            what = (f"mirror queued {m['queued']}" if m.get("queued") else
                    f"mirror NOT queued ({m.get('failed')}) FAILED")
        else:                         # a line written before 736: the push ran under the lock
            push = r.get("push") or {}
            what = f"push exit {push.get('exit')}" + (" FAILED" if r.get("push_failed") else "")
        return (f"{head} attempt {r.get('attempt')} paged {len(r.get('covers') or [])} game(s); {what}"
                + ("; closing file NOT WRITTEN" if r.get("closing_file_failed") else ""))
    if k == "closing_miss":
        return f"{r.get('family')} {r.get('start')} MISSED: {r.get('reason')}"
    if k == "slate":                  # addendum 126 item 2(a) (#590): the slate run's line
        head = f"{r.get('family')} {r.get('date')}"
        if r.get("refused"):
            return f"{head} slate refused: {r['refused']}"
        if r.get("superseded"):
            return f"{head} slate superseded ({r.get('why')})"
        if r.get("held"):             # held for a closing, or for the tick's one slate run (no attempt)
            page = (r.get("held_page") or {}).get("text")    # addendum 133 item 4, item 2: the HELD page, when sent
            return f"{head} slate held: {r['held']}" + (f"; HELD page: {page}" if page else "")
        if r.get("failed"):
            return f"{head} slate attempt {r.get('attempt')} FAILED: {r['failed']}"
        calls = r.get("calls") or {}
        # addendum 133 item 3(c): `<N> row(s)` by count (`1 row` on a one-game day), as the page reads
        # addendum 133 item 4, item 8: the day's counts, the rows beyond the day after them, as the page reads
        return (f"{head} slate {r.get('file')}: {cl.rows_text(r.get('rows'))}, PLAY {calls.get('PLAY', 0)}, PASS "
                f"{calls.get('PASS', 0)}" + (f"; +{r['beyond_day']} beyond the day" if r.get("beyond_day") else "")
                + (f"; LATE {r.get('late_minutes')} min" if r.get("late") else ""))
    if k == "slate_miss":
        return f"{r.get('family')} {r.get('date')} slate MISSED: {r.get('reason')}"
    if k == "mirror":                 # 736 item 3(b)4: the MIRRORED outcome, a timeout and a refusal said as such
        if r.get("snapshot_failed"):
            return f"snapshot NOT taken: {r['snapshot_failed']}"[:120]
        if r.get("queued") is None and r.get("exit") is not None:     # a push line written before 736 (per step)
            return (r.get("tail") or [""])[-1][:90]
        what = ("timed out after %ss" % r.get("bound_s") if r.get("timed_out") else
                f"refused: {r['refused']}" if r.get("refused") else
                "pushed" if r.get("exit") == 0 else
                (r.get("tail") or [""])[-1][:60] if r.get("exit") is not None else "not pushed")
        return (f"{what}; queued {len(r.get('queued') or [])}, published {len(r.get('published') or [])}, pending "
                f"{len(r.get('pending') or [])}" + (f"; set aside {len(r['aside'])}" if r.get("aside") else "")
                + (f"; notified: {(r.get('notified') or {}).get('took')}" if r.get("notified") else ""))
    if k == cl.CAPTURE_KIND:          # 645 item 3 (#1244, Q13): the capture's line holds our own states only
        return (f"{r.get('family')} odds capture {r.get('code')}" + (" asked" if r.get("asked") else " not asked" if r.get("asked") is False else " asked unknown")
                + (f"; {r['paired']} of {r.get('games')} paired" if r.get("paired") is not None else "")
                + (f"; {r['detail']}" if r.get("detail") else "")
                # 739 item 2 Q3: "its line says the publication was pending" (the capture's `publication`)
                + (f"; the closing's publication {r['publication']}" if r.get("publication") else ""))
    if k == "deploy":
        return (f"{r.get('from_release') or r.get('from_sha')} -> {r.get('to_release') or r.get('to_sha')}"
                f" ({r.get('to_sha')})")
    return ""


def failed(r: dict) -> bool:
    """ARCHITECT 2026-10-12, addendum 47 item 6 (#453): "Both count as failing in the receipts table: a closing
    miss, and a closing whose push failed after its page. The page went out, but the mirror is what the compare and
    the Cockpit read, and it is short of that file until the next push." Addendum 48 item 5 (#459): "A closing whose
    file was not written counts as failing in the receipts table, and its key line says so. It is the failed push's case
    and worse: no later push carries a file that was never written." A mirror line whose exit is not 0, null included (a
    push that timed out or was refused), counts as failing (addendum 736 item 3(b)4). A slate miss (addendum 126, #590)
    counts as failing, as a closing miss does; a slate run's failure has exit 1 and a refusal exit 2. A line whose
    notice no channel took counts as failing (addendum 502 item 2 Q5: "it exits as a failure and its receipt says so"),
    a HELD page's included."""
    return (r.get("kind") in ("failure", "closing_miss", "slate_miss") or (r.get("exit") not in (0, None))
            # 736 item 3(b)4: "a timeout or a failed push is counted as a failure wherever exits are counted, never as
            # a clean exit": a mirror line whose exit is null (timed out, refused, the child not started) fails
            or (r.get("kind") == "mirror" and r.get("exit") != 0)
            or bool(r.get(cl.NOTICE_NOT_TAKEN))
            or (r.get("kind") == "closing" and bool(r.get("push_failed") or r.get("closing_file_failed"))))


def rows(since: datetime, steps: bool) -> list[dict]:
    out = []
    p = c.receipts_path()
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("kind") == "step" and not steps:
            continue
        ts = datetime.fromisoformat(r["ts"].replace("Z", "+00:00"))
        if ts >= since:
            out.append(r)
    return out


def backup_sha(r: dict) -> str:
    """The backup sha for the table. Writers differ in shape (law 1, read
    2026-10-08): the chain receipt (sp_run.py) stores `backup` as a dict with
    `sha256`; the migrations receipt (sp_deploy.py) and the cleanup receipt
    (remove_allstar_rows.py) store `backup` as the file NAME string, the
    cleanup one with its sha beside it in `backup_sha256`; the backup receipt
    stores `sha256` at top level. A name with no sha shows empty (law 4: never
    a guessed sha); any other shape never crashes the table."""
    bk = r.get("backup")
    sha = bk.get("sha256") if isinstance(bk, dict) else None
    sha = sha or r.get("backup_sha256") or r.get("sha256")
    return sha if isinstance(sha, str) else ""


def duration(r: dict):
    """The dur s column. Writers differ (addendum 45, #408: "closing writes `seconds`, the table reads `duration_s`";
    the side that changes was left to the build): the chain and step receipts write `duration_s`, the closing receipt
    `seconds`. The table reads both; no receipt changes shape."""
    v = r.get("duration_s")
    return r.get("seconds", "") if v is None else v


def table(rs: list[dict]) -> str:
    rs = sorted(rs, key=lambda r: (not failed(r), r["ts"]))
    lines = ["| time (UTC) | host | what | exit | dur s | key line | backup sha |",
             "|---|---|---|---|---|---|---|"]
    for r in rs:
        what = r.get("unit") or r.get("kind")
        if r.get("kind") == "step":
            what = f"{r.get('run_id', '').split('-', 1)[-1]} #{r.get('step')}"
        elif r.get("kind") in ("backup", "page", "failure", "boot", "deploy"):
            what = r["kind"] + (f":{r['backup_kind']}" if r.get("backup_kind") else "")
        elif r.get("kind") in ("closing", "closing_miss", "slate", "slate_miss"):
            what = f"{r['kind']}:{r.get('family')}"
        b = backup_sha(r)
        ex = "—" if r.get("exit") is None else str(r.get("exit"))
        lines.append(f"| {r['ts'][5:16].replace('T', ' ')} | {r.get('host')} | {what} | "
                     f"{'**' + ex + '**' if failed(r) else ex} | {duration(r)} | "
                     f"{key_line(r).replace('|', '/')} | {b[:12]} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="24h")
    ap.add_argument("--steps", action="store_true")
    a = ap.parse_args(argv)
    c.load_host_env()
    rs = rows(parse_since(a.since, c.utc_now()), a.steps)
    nfail = sum(failed(r) for r in rs)
    print(f"receipts since {a.since} on {c.host_name()} · running {c.running_release() or 'release ?'}: "
          f"{len(rs)} lines, {nfail} failing (source {c.receipts_path()})\n")
    print(table(rs) if rs else "(no receipts in window)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
