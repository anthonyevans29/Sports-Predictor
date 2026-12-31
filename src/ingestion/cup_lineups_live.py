"""
CUPS STEP B, THE LIVE T-15 OBSERVATION STORE (ARCHITECT 2026-10-23, addendum 158 item 3(a); lane cups, #106).

Verbatim: "(a) Step B's wording is reconciled: the HISTORY ingest is done (#538, kind 'history'; #541 keeps it out of
every price). Step B, due 10-29, is the LIVE T-15 observation store: per fixture the scheduled poll time and the actual
observation time, eleven team-mapped starters per side, the FIRST complete observation preserved and every later
correction appended (never replaced: the generic sync-lineups replace-on-answer is not Step B's store), and explicit
rows for failed, partial or late observations. The T-35 inputs and forecast of a declared candidate are kept apart from
the T-15 label. The EFL probe (10-27) gates nothing and does not hold Step B."

THE PREMIER LEAGUE TOO (ARCHITECT 2026-12-30, addendum 836 item 1, by the operator's decision; #1406), verbatim in part:
"The live T-15 observation the four cups have had since October (158 item 3(a); 169 item 4(i)) takes the Premier League
as well. The same store: its table carries the competition's code and its key is the game, the kickoff and the poll, so
a league row needs no new column. The same polls (T-15, T-5 and T+10), the same statuses, the same append-only rule and
the same lock." Its fences (1(f)): "Nothing prices from this store and no line-up reader sees it, as its own text says.
No row of the lineups table is written: #388 stands as 23 item 3 left it, "PL lineups stay out" [...] v22 reads nothing
new. No export, page, bulletin or Desk rule reads the store." The command keeps its name (1(g)).

Addendum 155 item 3(a), the window it rests on: "the provider's confirmed-lineup window is between T-30 and T-15 for
both cups; the answer carries no stamp, so Step B stores OUR poll time with each lineup, and the T-15 poll is the cups'
standing read".

    python cli.py observe-cup-lineups [--competition CL --competition PL ...] [--loop] [--dry-run]

How it reads and writes (law 1: every name is the code's own):
- The fixtures: the stored matches of COMPETITIONS, this module's own set: the four cups (CL, UEL, EFL and FAC:
  lineups_history.COMPETITIONS, the cups the exam set holds, which stays the history ingest's alone) and the Premier
  League. The host's tick names no competition, so it reads this set (836 item 1(d)). Of those matches, the ones whose
  stored kickoff (matches.utc_date, UTC) is within WINDOW of now, whose status is not one of kalshi_match.NOT_GAMES,
  with an API-Football fixture id (external_ids["api_football"]). A side is mapped to a stored team by its provider id
  as sync-lineups maps it: the team's own id first, then the ids a merge recorded on it (team_merge.source_ids). A side
  that maps to neither team is counted, never matched by name (law 4).
- The polls, per fixture: POLLS (T-15, the label poll the 155 ruling names; T-5 and T+10, the later reads that catch a
  correction). A poll is DUE when its scheduled time (kickoff - offset) has passed and the store holds no row for
  (fixture, the fixture's CURRENT stored kickoff, poll). A re-dated fixture (a later schedule sync moved
  matches.utc_date) therefore starts a fresh poll set; the old kickoff's rows are kept as they were (Codex on #662). A
  due poll more than MISSED_AFTER past its time gets an explicit 'missed' row and no call. Any other due poll is asked
  once: APIFootballAdapter.list_lineup_confirmed, the call sync-lineups and the Step A probe use, its pace and parse.
  The answer is stamped with OUR clock (observed_at); late is set when that is more than LATE_LIMIT after the
  scheduled time.
- The row (CupLineupObservation, one per fixture, kickoff and poll, APPEND-ONLY): status 'complete' (both stored teams hold
  exactly ELEVEN mapped starters), 'partial' (anything short of that, or an unmapped side), 'empty' (no lineup in the
  answer), 'failed' (the call raised; its error kept), 'missed'. The lineup itself, per side: the team id, formation,
  starters and bench (name, the provider's own player id, position, shirt number), as the adapter parsed them. The id
  is text, null where the provider's slot carries none, and absent from a row stored before addendum 836 item 1(e).
  is_first_complete marks the first complete row of the fixture's kickoff; a later complete row of that kickoff carries
  differs_from_first (its starters, as sets of names per side, against that first's). Nothing updates or deletes a row:
  a correction is a new row.
- It writes nothing else. No lineups row (that table is the generic sync-lineups' replace-on-answer store, and the
  pricing's), no candidate input, no forecast: the T-35 inputs and forecast of a declared candidate live apart from
  this T-15 label (158 item 3(a)).
- It writes only when migrate_cup_lineup_observations.py has run (the table AND its marker); --dry-run prints the due
  polls and makes no call and no write. The due polls are read mode=ro (venue_quote_age.readonly_session), so a
  missing DB file is refused before the app's session, which would create it, opens (law 5; Codex on #662).
- THE LOCK (ARCHITECT 2026-12-31, addendum 842 item 4(b)): "A JOB THAT PRICES NOTHING NEVER MAKES A CLOSING WAIT ON THE
  PROVIDER [...] the tick asks the provider outside the DB lock and takes the lock for each write alone. The stored
  observed time stays the answer's." So a tick reads its due polls mode=ro and asks each with no lock held. After each
  answer it writes what it has in hand, row by row, each row under the chains' DB lock (sp_common.sync_lock, #569) taken
  for that row and let go. While another run holds the lock the tick does not wait: it keeps the row and asks on, so a
  held lock delays no poll. When all are asked it waits for the lock, printing one line, and writes what is left. Every
  row keeps the time of its answer. A run stopped midway loses only what it asked while the lock was held elsewhere.
- Two overlapping runs can ask one poll twice and never store it twice: the insert that meets the unique key is skipped
  and counted "already observed", the first row written standing, whatever its status. So a run that writes is not for
  use by hand beside the host's timer; a --dry-run is. is_first_complete and differs_from_first are set under the
  lock, from what is stored then. A game whose stored match row went while the provider was asked (a dedupe takes no DB
  lock) gets no row and is counted.
- The adapter is built before any poll is asked or any row written whenever a due poll needs a provider call, so a
  missing key refuses with nothing written (Codex on #662).
- A tick with no poll due takes no lock: it reads mode=ro, refuses an unmigrated store as a real tick does, and ends
  (the host's sp-cup-observe timer, every five minutes; ARCHITECT 2026-10-27, addendum 169 item 4(i)).
- --loop: ticks every TICK seconds until no poll of the window's fixtures remains to be made (each tick is the same
  read-due-ask-append; a re-run never asks a poll that has a row). Without --loop it makes one tick (a timer's run).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.ingestion.lineups_history import COMPETITIONS as CUPS, ELEVEN, SOURCE

COMPETITIONS = (*CUPS, "PL")   # a tick's default set, the host's among them (ARCHITECT, addendum 836 item 1(d))

POLLS = ((15, "T-15"), (5, "T-5"), (-10, "T+10"))   # (minutes before kickoff, label); T-15 is the label poll
LABEL_POLL = "T-15"
LATE_LIMIT = timedelta(minutes=5)                    # a call more than this after its time is late (kept, flagged)
MISSED_AFTER = timedelta(minutes=30)                 # a due poll this far past its time: an explicit 'missed' row
WINDOW = timedelta(hours=3)                          # fixtures kicking off within this of now are read
TICK = 30.0
TABLE = "cup_lineup_observations"
MIGRATION_MARKER = "cup_lineup_observations_migration"


class Refused(Exception):
    pass


@dataclass
class Tick:
    now: datetime
    fixtures: int = 0
    due: int = 0
    rows: list = field(default_factory=list)          # the rows written (or, in a dry run, that would be)
    remaining: int = 0                                 # polls of the window's fixtures not yet due
    already: int = 0                                   # due polls another run stored first (skipped)
    gone: int = 0                                      # due polls whose match row went while they were asked (no row)


def migrated(rs) -> bool:
    """True only when migrate_cup_lineup_observations.py ran: the table AND the marker it alone writes."""
    from sqlalchemy import inspect, text
    try:
        ins = inspect(rs.get_bind())
        if not (ins.has_table(TABLE) and ins.has_table(MIGRATION_MARKER)):
            return False
        return bool(rs.execute(text(f"SELECT COUNT(*) FROM {MIGRATION_MARKER}")).scalar())
    except Exception:  # noqa: BLE001 - an unreadable marker is not a migration
        return False


def _fixtures(s, codes, now) -> list[dict]:
    from sqlalchemy import select

    from src.db.schema import Competition, Match, Team
    from src.ingestion.kalshi_match import NOT_GAMES
    from src.ingestion.team_merge import source_ids
    rows = s.execute(select(Match, Competition.code).join(Competition, Competition.id == Match.competition_id)
                     .where(Competition.code.in_(codes), Match.utc_date >= now - WINDOW,
                            Match.utc_date <= now + WINDOW)
                     .order_by(Match.utc_date, Match.id)).all()
    teams = {t.id: t for t in s.execute(select(Team).where(Team.id.in_(
        {m.home_team_id for m, _ in rows} | {m.away_team_id for m, _ in rows}))).scalars()} if rows else {}
    out = []
    for m, code in rows:
        if str(getattr(m.status, "value", m.status) or "").lower() in NOT_GAMES:
            continue
        ids: dict = {}
        for tid in (m.home_team_id, m.away_team_id):             # sync-lineups' order: own ids first (#467)
            own = (teams[tid].external_ids or {}).get(SOURCE) if tid in teams else None
            if own is not None:
                ids[str(own)] = tid
        for tid in (m.home_team_id, m.away_team_id):
            if tid in teams:
                for sid in source_ids(teams[tid].external_ids, SOURCE):
                    ids.setdefault(sid, tid)
        fid = (m.external_ids or {}).get(SOURCE)
        out.append({"match_id": m.id, "code": code, "kickoff": m.utc_date, "home": m.home_team_id,
                    "away": m.away_team_id, "fixture_id": str(fid) if fid not in (None, "") else None, "ids": ids})
    return out


def lineup_of(answer: list[dict], f: dict) -> tuple[dict, int]:
    """({"home"|"away": {team_id, formation, starters, bench}}, the blocks mapped to neither team), from the adapter's
    parsed slots (team_source_id, formation, is_starter, player_name, player_source_id, player_position,
    shirt_number). "id" is the provider's own player id beside the name (836 item 1(e))."""
    sides: dict = {}
    unmapped = set()
    for slot in answer:
        tid = f["ids"].get(str(slot.get("team_source_id")))
        side = "home" if tid == f["home"] else "away" if tid == f["away"] else None
        if side is None:
            unmapped.add(str(slot.get("team_source_id")))
            continue
        d = sides.setdefault(side, {"team_id": tid, "formation": slot.get("formation"), "starters": [], "bench": []})
        d["starters" if slot.get("is_starter") else "bench"].append(
            {"name": slot.get("player_name"), "id": slot.get("player_source_id"), "pos": slot.get("player_position"),
             "number": slot.get("shirt_number")})
    return sides, len(unmapped)


def _starter_set(lineup: dict | None, side: str) -> frozenset:
    return frozenset(p["name"] for p in ((lineup or {}).get(side) or {}).get("starters", []))


def status_of(lineup: dict, unmapped: int) -> str:
    n = {s: len((lineup.get(s) or {}).get("starters", [])) for s in ("home", "away")}
    if not lineup and not unmapped:
        return "empty"
    return "complete" if n["home"] == ELEVEN and n["away"] == ELEVEN and not unmapped else "partial"


def _db_lock(wait: bool = True):
    """The chains' DB lock (#569 RULED, addendum 153 item 2), as service._db_lock and cli._sync_lock take it:
    sp_common.sync_lock, a no-op when the caller already holds it (a chain step). Waiting prints one line. With wait
    False a lock another run holds raises TimeoutError at once."""
    import sys
    from contextlib import nullcontext
    from pathlib import Path
    hosting = str(Path(__file__).resolve().parents[2] / "deploy" / "hosting")
    if hosting not in sys.path:
        sys.path.insert(0, hosting)
    import sp_common
    if not wait:
        return nullcontext() if sp_common.lock_held_by_caller() else sp_common.db_lock(timeout_s=0)
    return sp_common.sync_lock(on_wait=lambda p: print(f"… waiting for the DB lock {p} (a chain or closing run holds "
                                                       "it)", flush=True))


def tick(now: datetime, codes=COMPETITIONS, *, dry_run: bool = False, adapter=None, clock=None) -> Tick:
    """One read-due-ask-append pass (the module docstring). Returns what it wrote (or would). Refuses a missing DB
    file before any session opens (law 5). The provider is asked with no lock held; each row is written under the
    chains' DB lock, taken for that row alone (ARCHITECT 2026-12-31, addendum 842 item 4(b)): after its answer where
    the lock is free, and once all are asked where it is not."""
    from src.walters.venue_quote_age import db_file_path
    path = db_file_path()
    if path is None or not path.is_file():
        raise Refused(f"REFUSED: no DB file at {path or '(DATABASE_URL is not a SQLite file)'}: observe-cup-lineups "
                      "never creates one (law 5). Nothing was asked or written.")
    clock = clock or (lambda: now)
    t, plan = _plan(now, codes, refuse_unmigrated=not dry_run)
    if (not dry_run and adapter is None
            and any(now - sched <= MISSED_AFTER and f["fixture_id"] is not None for f, _, sched in plan)):
        from src.adapters.api_football import APIFootballAdapter
        try:                                              # before any row is written: a refusal writes nothing
            adapter = APIFootballAdapter()
        except ValueError as e:                           # no key: the message names the variable only
            raise Refused(f"REFUSED: {e}") from None
    unwritten: list = []
    for f, label, sched in plan:
        unwritten.append(_observe(f, label, sched, now, adapter, clock, dry_run))    # no lock is held
        if not dry_run:
            _write(t, unwritten, wait=False)
    if dry_run:
        t.rows = unwritten
    else:
        _write(t, unwritten, wait=True)
    return t


def _plan(now: datetime, codes, *, refuse_unmigrated: bool) -> tuple[Tick, list[tuple[dict, str, datetime]]]:
    """The window's fixtures and their due polls, as (fixture, poll label, scheduled time), read mode=ro."""
    from sqlalchemy import select

    from src.db.schema import CupLineupObservation as Obs
    from src.walters.venue_quote_age import readonly_session
    t = Tick(now=now)
    with readonly_session() as rs:
        ok = migrated(rs)
        if refuse_unmigrated and not ok:
            raise Refused("REFUSED: migrate_cup_lineup_observations.py has not run (the table and its marker); this "
                          "command never creates either. --dry-run reads without them.")
        fixtures = _fixtures(rs, codes, now)
        t.fixtures = len(fixtures)
        have = set()                                      # (match id, kickoff, poll label) the store holds
        if fixtures and ok:
            have = {tuple(r) for r in rs.execute(select(Obs.match_id, Obs.kickoff_at, Obs.poll_label).where(
                Obs.match_id.in_([f["match_id"] for f in fixtures])))}
    plan = []
    for f in fixtures:
        for off, label in POLLS:
            if (f["match_id"], f["kickoff"], label) in have:            # done only for the CURRENT kickoff
                continue
            sched = f["kickoff"] - timedelta(minutes=off)
            if sched > now:
                t.remaining += 1
                continue
            plan.append((f, label, sched))
    t.due = len(plan)
    return t, plan


def _observe(f: dict, label: str, sched: datetime, now: datetime, adapter, clock, dry_run: bool) -> dict:
    """The row of one due poll: the provider asked once where the poll needs it, stamped with OUR clock at the answer.
    Nothing is read from or written to the DB here, and the caller holds no lock (842 item 4(b))."""
    row = {"match_id": f["match_id"], "competition": f["code"], "fixture_source_id": f["fixture_id"],
           "kickoff_at": f["kickoff"], "poll_label": label, "scheduled_at": sched, "observed_at": None,
           "late": False, "lineup": None, "home_starters": None, "away_starters": None,
           "unmapped_sides": None, "error": None, "is_first_complete": False, "differs_from_first": None,
           "source": SOURCE}
    if now - sched > MISSED_AFTER:
        row["status"] = "missed"
    elif f["fixture_id"] is None:
        row.update(status="failed", error="no API-Football fixture id on the stored match")
    elif dry_run:
        row["status"] = "(dry run: would ask)"
    else:
        try:
            answer = adapter.list_lineup_confirmed(f["fixture_id"])
        except Exception as e:  # noqa: BLE001 - a failed call is an explicit row, never a stop
            row.update(status="failed", error=f"{type(e).__name__}: {str(e)[:200]}", observed_at=clock())
        else:
            at = clock()
            lineup, unmapped = lineup_of(answer, f)
            row.update(observed_at=at, lineup=lineup or None, unmapped_sides=unmapped,
                       home_starters=len((lineup.get("home") or {}).get("starters", [])),
                       away_starters=len((lineup.get("away") or {}).get("starters", [])),
                       status=status_of(lineup, unmapped))
        row["late"] = row["observed_at"] - sched > LATE_LIMIT
    return row


def _write(t: Tick, unwritten: list[dict], *, wait: bool) -> None:
    """Append the rows in hand in order, taking them off the list, each under the chains' DB lock taken for it alone.
    With wait False it stops where another run holds the lock, the rows staying in hand."""
    while unwritten:
        try:
            with _db_lock(wait):
                _append(t, unwritten[0])
        except TimeoutError:                              # the lock's own; SQLite's is an OperationalError
            if wait:
                raise
            return
        unwritten.pop(0)


def _append(t: Tick, row: dict) -> None:
    """Append one row; the caller holds the DB lock. The row's place against the kickoff's first complete one is set
    from what is stored now. A poll another run stored meanwhile meets the unique key: its row stands, and this one is
    counted."""
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError

    from src.db.database import session_scope
    from src.db.schema import CupLineupObservation as Obs, Match
    try:
        with session_scope() as s:
            prior = s.execute(select(Obs).where(Obs.match_id == row["match_id"], Obs.kickoff_at == row["kickoff_at"])
                              .order_by(Obs.scheduled_at)).scalars().all()
            if row["status"] == "complete":
                first = next((o for o in prior if o.is_first_complete), None)
                if first is None:
                    row["is_first_complete"] = True
                else:
                    row["differs_from_first"] = any(
                        _starter_set(row["lineup"], sd) != _starter_set(first.lineup, sd) for sd in ("home", "away"))
            s.add(Obs(**row))
            s.flush()                                         # the write is open: no dedupe is halfway from here on
            if s.execute(select(Match.id).where(Match.id == row["match_id"])).first() is None:   # foreign_keys is off
                s.rollback()
                t.gone += 1
                return
    except IntegrityError as e:
        if "UNIQUE" not in str(e.orig):
            raise
        t.already += 1
        return
    t.rows.append(row)


def tick_lines(t: Tick, dry_run: bool) -> list[str]:
    L = [f"observe-cup-lineups · {t.now:%Y-%m-%d %H:%M:%S}Z · fixtures within {int(WINDOW.total_seconds() // 3600)} h "
         f"{t.fixtures} · polls due {t.due} · not yet due {t.remaining}"
         + (" · DRY RUN: no call, nothing written" if dry_run else f" · appended {len(t.rows)} row(s) to {TABLE}")
         + (f" · already observed {t.already} (another run stored them first; skipped)" if t.already else "")
         + (f" · not stored {t.gone} (the match row went while the provider was asked)" if t.gone else "")]
    for r in t.rows:
        sides = (f" · starters home {r['home_starters']} away {r['away_starters']}"
                 + (f" · unmapped sides {r['unmapped_sides']}" if r["unmapped_sides"] else "")
                 if r["home_starters"] is not None else "")
        flags = (" · FIRST COMPLETE" if r["is_first_complete"] else
                 " · a correction (differs from the first complete)" if r["differs_from_first"] else
                 " · same eleven as the first complete" if r["differs_from_first"] is False else "")
        L.append(f"  {r['competition']} match {r['match_id']} {r['poll_label']} · scheduled {r['scheduled_at']:%H:%M}Z"
                 + (f" · observed {r['observed_at']:%H:%M:%S}Z" if r["observed_at"] else " · no call")
                 + f" · {r['status']}" + (" · LATE" if r["late"] else "") + sides + flags
                 + (f" · {r['error']}" if r["error"] else ""))
    return L


def run(codes=COMPETITIONS, *, loop: bool = False, dry_run: bool = False, echo=print, adapter=None,
        now=None, sleep=time.sleep) -> int:
    from src.timeutil import utc_now_naive
    now = now or utc_now_naive
    while True:
        t = tick(now(), codes, dry_run=dry_run, adapter=adapter, clock=now)
        for ln in tick_lines(t, dry_run):
            echo(ln)
        if not loop or dry_run or not t.remaining:
            return 0
        sleep(TICK)
