"""
THE SOCCER INJURIES FEED INTO THE AVAILABILITY RECORD (ARCHITECT 2026-12-23, addendum 762 item 3; #1052; lane
availability-record). Item 3's reason, verbatim: "with no history a rule about availability can only be tested forward."

WHAT IT RECORDS (3(a)), verbatim: "the list the sync writes to the injuries table, which is the list v22 is given: the
adapter's one entry for each name, inside the 14-day keep. One injury_status assertion for each entry, the player's name
verbatim, its attrs carrying the type, the reason, the position, and the entry's fixture id and fixture date. THE RAW
ANSWER is kept as the observation's payload with its sha256 [...] So the record says exactly what the model was given at
each closing, which is what is lost today, and the provider's whole list at that fetch stays recoverable."

ONE OBSERVATION PER TEAM READ, made by the hook the soccer injuries sync calls after its commit
(src/ingestion/service.py, _record_injuries); no provider call is made here (3(g)). Its status:
  - complete: the provider answered with entries. The entries inside the keep are asserted, none when all are older.
  - empty: the provider answered with no entry (the sync's own EMPTY-ANSWER, addendum 40 item 4).
  - failed: the read raised, and the sync kept the team's old rows. Its error is kept. An HTTP 200 the adapter could
    not read keeps its payload (3(a); nhl_landing's precedent); any other failed read has none.
    A read whose answer the record refuses is `failed` too, with the reason and its payload.
  A team with no provider id is never asked, so it has no observation.

WHERE AN OBSERVATION NAMES ITS TEAM (3(b): "by the provider's id, so that an empty answer is found"): in `endpoint`, the
URL asked, whose `team` parameter is the provider's team id. Each assertion names it too (source_team, the same id)
beside our team_id.

THE LIST AT AN INSTANT is list_at below (3(b), verbatim): "read from the team's latest observation at or before it whose
status is complete or empty: its assertions if complete, the empty list if empty. A failed fetch is passed over, as the
sync itself keeps the old rows after one. It is read through history(), the one path. The open intervals as_of gives for
this source are not a list and nothing reads them as one".

THE FIXTURE's KEYS (3(c)): entry_fixture_id and entry_fixture_date, as served; "Never source_match_id or match_id":
the record's match key reads both.

PAYLOADS (3(h)) are kept under logs/availability/api_football_injuries/<UTC date>/ and never pruned here. An answer
whose bytes equal the team's last kept answer names that earlier file and writes none, while it still holds them:
the writer's rules let it (record.payload_path_refusal asks for the source's folder and a date, not this fetch's date),
and the nflverse feed's unchanged answers do the same.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from src.availability import record as rec
from src.db.schema import Sport

SOURCE = "api_football_injuries"
SPORT = "soccer"
KIND = "injury_status"
LIST_STATUSES = ("complete", "empty")                # 3(b): the statuses a list is read from
PAYLOAD_BASE = Path(__file__).resolve().parents[2]   # where logs/availability/... lives (tests point it at a tmp dir)
OBS_GUARD = "trg_availability_observations_insert_guard"
assert SOURCE in rec.SOURCES and SOURCE not in rec.SNAPSHOT_SOURCES


@dataclass
class TeamRead:
    """One team's read as the sync made it: the raw answer (api_football.RawAnswer) and the entries it stored."""
    team_id: int
    source_team: str
    answer: object                                   # endpoint, fetched_at, http_status, body
    status: str                                      # complete | empty | failed
    entries: list = field(default_factory=list)      # the adapter's dicts, exactly those written to the injuries table
    error: str | None = None
    at: datetime | None = None                       # our clock for a read no answer came to


def assertion(e: dict, team_id: int, source_team: str) -> dict:
    """One entry of the list as the injuries table was given it (3(a), 3(c)): the name as stored there."""
    return {"kind": KIND, "player_name": str(e.get("player_name")).strip(), "team_id": team_id,
            "source_team": source_team,
            "attrs": {"type": e.get("type"), "reason": e.get("reason"), "position": e.get("player_position"),
                      "entry_fixture_id": e.get("fixture_source_id"), "entry_fixture_date": e.get("fixture_date")}}


# ---- the kept payload ------------------------------------------------------------------------------------------------

def _keep(at: datetime, source_team: str, body: bytes, sha: str) -> tuple[str, bool]:
    """(the relative path, created): the bytes at logs/availability/<source>/<UTC date>/<HHMMSS>Z-<sha256, first 16
    hex>-team_<provider id>.json, created exclusively. A file already there with exactly these bytes is reused; one with
    other bytes is refused (kept evidence is never overwritten). The writer's path rule is checked first."""
    rel = "/".join((*rec.PAYLOAD_ROOT, SOURCE, at.date().isoformat(),
                    f"{at:%H%M%S}Z-{sha[:16]}-team_{source_team}.json"))
    why = rec.payload_path_refusal(rel, SOURCE)
    if why:
        raise rec.Refused(f"REFUSED: {why}; nothing kept")
    final = PAYLOAD_BASE / rel
    final.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(final, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        if hashlib.sha256(final.read_bytes()).hexdigest() == sha:
            return rel, False
        raise rec.Refused(f"REFUSED: {final.name} already holds other bytes; nothing kept") from None
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(body)
    except BaseException:
        final.unlink(missing_ok=True)
        raise
    return rel, True


def _team_of(endpoint: str) -> str | None:
    """The provider's team id an endpoint names, or None."""
    got = parse_qs(urlsplit(endpoint).query).get("team") or [None]
    return got[0]


def _observations(s, source_team: str):
    """This team's observations, newest first: (id, endpoint, fetched_at, status, rows_asserted, sha256, path). The
    LIKE narrows; _team_of decides (a '_' or '%' in an id matches nothing it does not name)."""
    from sqlalchemy import select

    from src.db.schema import AvailabilityObservation as O
    q = (select(O.id, O.endpoint, O.fetched_at, O.status, O.rows_asserted, O.payload_sha256, O.payload_path)
         .where(O.sport == Sport.SOCCER, O.source == SOURCE, O.fetched_at.is_not(None),
                O.endpoint.like(f"%team={source_team}%"))
         .order_by(O.fetched_at.desc(), O.id.desc()))
    return q, (lambda r: _team_of(r.endpoint) == source_team)


def last_kept(s, source_team: str, sha: str) -> str | None:
    """The path of the team's last kept answer when it holds these very bytes, now, on disk; else None."""
    q, mine = _observations(s, source_team)
    for r in s.execute(q):
        if not mine(r) or r.payload_path is None:
            continue
        if r.payload_sha256 != sha:
            return None                              # its last kept answer is another one
        try:
            on_disk = hashlib.sha256((PAYLOAD_BASE / r.payload_path).read_bytes()).hexdigest()
        except OSError:
            return None                              # the file is gone: this answer is kept afresh
        return r.payload_path if on_disk == sha else None
    return None


# ---- the hook's one call ---------------------------------------------------------------------------------------------

@dataclass
class Tally:
    """What one sync recorded, for its line (3(h): "The receipt line prints the files and bytes written")."""
    statuses: dict = field(default_factory=dict)
    assertions: int = 0
    files: int = 0
    bytes: int = 0
    reused: int = 0
    lost: list = field(default_factory=list)         # one reason per read with no observation

    def line(self) -> str:
        n = sum(self.statuses.values())
        by = ", ".join(f"{k} {self.statuses[k]}" for k in (*LIST_STATUSES, "failed") if self.statuses.get(k))
        out = (f"  availability record ({SOURCE}): {n} observation(s)" + (f" ({by})" if by else "")
               + f", {self.assertions} assertion(s); payloads written: {self.files} file(s), {self.bytes} bytes"
               + (f"; {self.reused} unchanged, naming the earlier file" if self.reused else ""))
        if self.lost:
            why = "; ".join(dict.fromkeys(self.lost))
            out += f"; {len(self.lost)} read(s) NOT RECORDED: {why}"
        return out


def store_refusal(s) -> str | None:
    """Why this store takes no observation of this source, or None: read before any file is kept."""
    from sqlalchemy import text
    if not rec.migrated(s):
        return "migrate_availability_record.py has not run on this store"
    sql = s.execute(text("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND name = :n"),
                    {"n": OBS_GUARD}).scalar()
    if sql is not None and f"'{SOURCE}'" not in sql:
        return ("the store's source guard does not name this source: migrate_availability_record.py has not run since "
                "the word was added")
    return None


def _write(r: TeamRead, tally: Tally) -> None:
    from src.db.database import readonly_scope
    a = r.answer
    obs = {"sport": SPORT, "source": SOURCE, "endpoint": a.endpoint, "status": r.status,
           "fetched_at": a.fetched_at or r.at, "http_status": a.http_status, "error": r.error}
    why = rec.endpoint_refusal(a.endpoint)
    if why:
        raise rec.Refused(why)
    created = None
    if r.status != "failed" and a.body is None:
        raise rec.Refused("REFUSED: the answer's bytes were not kept by the fetch")
    if a.body is not None and (r.status != "failed" or a.http_status == 200):
        sha = hashlib.sha256(a.body).hexdigest()
        with readonly_scope() as s:
            rel = last_kept(s, r.source_team, sha)
        if rel is None:
            rel, new = _keep(obs["fetched_at"], r.source_team, a.body, sha)
            created = rel if new else None
        obs.update(payload_sha256=sha, payload_path=rel)
    status = r.status
    try:
        try:
            got = rec.write_observation(obs, [assertion(e, r.team_id, r.source_team) for e in r.entries])
        except rec.Refused as e:
            if status == "failed":
                raise
            status = "failed"                        # nhl_landing's precedent: a refused answer is a failed row
            got = rec.write_observation({**obs, "status": status, "error": str(e)}, [])
    except BaseException:
        if created:
            (PAYLOAD_BASE / created).unlink(missing_ok=True)      # no row names it: never an orphan payload
        raise
    tally.statuses[status] = tally.statuses.get(status, 0) + 1
    tally.assertions += got.assertions
    if created:
        tally.files, tally.bytes = tally.files + 1, tally.bytes + len(a.body)
    elif obs.get("payload_path"):
        tally.reused += 1


def record_reads(reads: list[TeamRead]) -> Tally:
    """The sync's reads into the record, one observation and one transaction each, after the sync's own commit. A read
    the store or the writer refuses is counted with its reason and the next one is tried; a database error ends the
    pass (a locked store would cost its wait again for every team)."""
    from sqlalchemy.exc import SQLAlchemyError

    from src.db.database import readonly_scope
    tally = Tally()
    if not reads:
        return tally
    with readonly_scope() as s:
        why = store_refusal(s)
    if why:
        tally.lost = [why] * len(reads)
        return tally
    for i, r in enumerate(reads):
        try:
            _write(r, tally)
        except (rec.Refused, OSError) as e:
            tally.lost.append(rec.redact(f"{type(e).__name__}: {e}")[:200])
        except SQLAlchemyError as e:
            tally.lost += [f"the database refused the write ({type(getattr(e, 'orig', None) or e).__name__})"] * \
                (len(reads) - i)
            break
    return tally


# ---- the list at an instant ------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class InjuryList:
    """What the model was given for a team, as of an instant: the observation it is read from and its entries."""
    observation_id: int
    fetched_at: datetime
    status: str                                      # complete | empty
    entries: tuple


def list_at(s, source_team: str, instant: datetime) -> InjuryList | None:
    """THE LIST AT AN INSTANT (3(b), the module docstring), under the recorded clock: None when the record holds no
    complete or empty observation of the team at or before it (no list is known: never read as an empty one)."""
    source_team, t = str(source_team), rec._instant(instant)
    q, mine = _observations(s, source_team)
    from src.db.schema import AvailabilityObservation as O
    for o in s.execute(q.where(O.fetched_at <= t, O.status.in_(LIST_STATUSES))):
        if mine(o):
            break
    else:
        return None
    rows = [r for r, _ in rec.history(s, SPORT, t, team=source_team, kind=KIND)
            if r.observation_id == o.id] if o.status == "complete" else []
    if len(rows) != o.rows_asserted:
        raise rec.Refused(f"REFUSED: observation #{o.id} asserted {o.rows_asserted} row(s) and history() gives "
                          f"{len(rows)}: the list is not read")
    rows.sort(key=lambda r: r.id)                    # the order the sync wrote them in
    return InjuryList(o.id, o.fetched_at, o.status, tuple(
        {"player_name": r.player_name, "team_id": r.team_id, **(r.attrs or {})} for r in rows))


__all__ = ["SOURCE", "SPORT", "KIND", "LIST_STATUSES", "TeamRead", "Tally", "InjuryList", "assertion", "last_kept",
           "store_refusal", "record_reads", "list_at"]
