"""
THE SCORE OF ONE ELEMENT (lane inferred-layer, PR 3; ARCHITECT 2026-12-03, addendum 634 items 2(f) and 4; docs/specs/
inferred-layer.md sections 3.2, 7 and 8): `cli.py inferred-score`, started by hand, on the host alone. No unit, timer or
chain names it.

It reads copies: the private backups of one day (the calls ledger's and each declared domain's) and one copy of
sports.db, each opened mode=ro with immutable=1 (198 item 6(ii)), and beside them the reader's own receipt files. The
one live thing it touches is a domain's reports/ folder, where it adds a file under that domain's lock.

- ONE REPORT PER LINEAGE AND DAY, at <SP_PRIVATE_DIR>/<domain>/reports/<element>/<lineage>/<YYYY-MM-DD>.json (section
  7). It is written whole and never over another: a second run of a day keeps the reports that are there, writes the
  ones that are missing and makes the summary again from them all. src/private/gate.py judges a report.
- WHICH CLAIMS (3.2, 7.4): of each read slot the first settled one, by its call's start, then the call's id. Every
  claim that is in no stratum is counted by its cause, so the stored claims always add up.
- A SAMPLE IS READ ONCE (634 item 4(d)). It ends on the day it is reached, or on the day its stratum is closed without
  it: the regular season is over, the copies hold all of it and no claim waits. Each later report carries an ended
  sample as it stands. A last report whose written gate is not the register's stops the run: "These do not move."
- A DECLARED DOMAIN WITH NO STORE is not scored, and the others are. It was destroyed (section 4) or never made, and it
  is named in the summary with its count of calls.
- THE GAME-SIDES OFFERED (4(h)) are the schedule's, for the reads that shut while the lineage was the one being
  asked. Each is counted once: with a claim, asked and with none, not asked and why, or reached by no run.

A report names games, claims and goalies by their ids. It holds no goalie's name and no page's text, and what is printed
or leaves the host holds counts alone (src/private/summary.py).
"""
from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from src.private import gate, reader, register, store, summary, writer
from src.private import schema as ps

KIND = "inferred-score"
VERSION = 1
REPORTS = "reports"
RECEIPT_GLOB = "inferred-read_*.json"                  # the reader's own files, under <source>/receipts/
ET = ZoneInfo("America/New_York")                      # a day of the report is the game's own evening

# Why a stored claim is in no stratum
NOT_IN_LEDGER = "its call is not in the ledger's copy"
OPEN_CALL = "its call never settled"
TOO_EARLY = "made before the lineage's declared start"
AFTER_SEASON = "of a game after the regular season"
NO_READ = "made in neither read"
REPEAT = "a repeat of its read slot"
NO_RUN = "reached by no run"                           # a game-side offered that no call and no receipt names
ELSEWHERE = "asked, by a call that is not this lineage's"         # another lineage's, or of a store that is gone
ASKED = (*ps.CALL_OUTCOMES, reader.OPEN, reader.ALREADY)          # the reader's words for a game that was asked about


def instant(text: str) -> datetime:
    return datetime.fromisoformat(register.utc_stamp(text, "a stored time").replace("Z", "+00:00"))


# ---------------------------------------------------------------------------
# The copies
# ---------------------------------------------------------------------------

def backups_of_one_day(folder: Path, sources) -> tuple[str, dict]:
    """(the newest day on which every one of `sources` has a private backup, {source: its last one of that day})."""
    found = {}
    for source in sources:
        rx, days = store.backup_re(source), {}
        try:
            names = sorted(os.listdir(folder / source))
        except OSError as e:
            why = type(e).__name__
            raise store.Refused(f"the backups of {source!r} under {folder} cannot be read ({why})") from None
        for name in names:                             # a same-day repeat's "_HHMMSS" sorts after the plain one
            m = rx.match(name)
            if m:
                days[m.group(1)] = max(days.get(m.group(1), ""), name.removesuffix(".db"))
        found[source] = days
    shared = set.intersection(*(set(days) for days in found.values()))
    if not shared:
        raise store.Refused(f"there is no day on which each of {', '.join(sources)} has a backup under {folder}: the "
                            "score reads copies of one day (spec 7)")
    day = max(shared)
    return day, {source: folder / source / f"{days[day]}.db" for source, days in found.items()}


@contextmanager
def opened_copy(path: Path, source: str):
    """One private backup, read-only and immutable, once it is known to be this source's."""
    beside = [s for s in ("-wal", "-shm", "-journal") if os.path.lexists(f"{path}{s}")]
    if path.is_symlink() or not path.is_file() or beside:
        raise store.Refused(f"{path} is no finished backup copy" + (f": it has a {beside[0]} file" if beside else ""))
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    con.row_factory = sqlite3.Row
    try:
        if [r["source"] for r in con.execute("SELECT source FROM private_store")] != [source]:
            raise store.Refused(f"{path} is not a copy of the store {source!r}")
        yield con
    except sqlite3.Error as e:
        raise store.Refused(f"{path} cannot be read ({type(e).__name__}: {e})") from None
    finally:
        con.close()


def _calls(con, element: str, domain: str) -> dict:
    """{call id: its reservation, with its settlement beside it (settled: 0 or 1)}."""
    rows = con.execute(
        "SELECT r.call_id, r.games, r.model, r.prompt_sha256, r.started_at, r.bound_tokens, s.outcome, s.input_tokens, "
        "s.output_tokens, s.call_id IS NOT NULL AS settled FROM inferred_calls r LEFT JOIN inferred_calls s "
        "ON s.call_id = r.call_id AND s.row_kind = 'settlement' "
        "WHERE r.row_kind = 'reservation' AND r.element = ? AND r.domain = ?", (element, domain))
    return {r["call_id"]: {**dict(r), "game": json.loads(r["games"])[0]} for r in rows}


def _claims(con, lineage: str) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT a.call_id, a.side, a.status_word, a.claim, a.confidence, a.fetched_at, a.provider_ids, f.start_time "
        "FROM inferred_assertions a JOIN inferred_call_inputs f ON f.call_id = a.call_id AND f.row_kind = 'facts' "
        "WHERE a.lineage = ?", (lineage,))]


def _receipts(source: str, root: Path) -> list[dict]:
    """The reader's receipt files of this domain, oldest first."""
    folder = store.source_dir(source, root) / "receipts"
    out = []
    for p in sorted(folder.glob(RECEIPT_GLOB)):
        try:
            out.append(json.loads(p.read_text(encoding="ascii")))
        except (OSError, ValueError) as e:
            raise store.Refused(f"the receipt {p.name} of {source!r} cannot be read ({type(e).__name__})") from None
    return out


# ---------------------------------------------------------------------------
# The reports there are
# ---------------------------------------------------------------------------

def reports_folder(source: str, element: str, lineage: str, root: Path) -> Path:
    if "/" in lineage or "/" in element:
        raise store.Refused("a lineage or an element that holds '/' names no folder")
    folder = store.source_dir(source, root)
    return store._contained(folder / REPORTS / element / lineage, folder, "the reports folder")


def latest(source: str, element: str, lineage: str, root: Path) -> dict | None:
    """The lineage's newest report, or None where there is none yet."""
    folder = reports_folder(source, element, lineage, root)
    names = sorted(p.name for p in folder.glob("????-??-??.json")) if folder.is_dir() else []
    if not names:
        return None
    try:
        doc = json.loads((folder / names[-1]).read_text(encoding="ascii"))
    except (OSError, ValueError) as e:
        raise store.Refused(f"the report {folder / names[-1]} cannot be read ({type(e).__name__})") from None
    if (doc.get("kind"), doc.get("version"), doc.get("lineage")) != (KIND, VERSION, lineage):
        raise store.Refused(f"the report {folder / names[-1]} is not one of this lineage in version {VERSION}")
    return doc


def _write(source: str, element: str, lineage: str, root: Path, day: str, doc: dict, say) -> None:
    """Under the domain's lock: the folder's parts made 0700, the file whole or not at all, said once it is there."""
    with store.source_lock(source, root):
        store.require_store(source, root)
        folder = reports_folder(source, element, lineage, root)
        made = store.source_dir(source, root)
        for part in (REPORTS, element, lineage):
            made = made / part
            if made.is_symlink():
                raise store.Refused(f"{made} is a symlink: a report's folder is a real folder")
            made.mkdir(mode=store.FOLDER_MODE, exist_ok=True)
            os.chmod(made, store.FOLDER_MODE)
        target = folder / f"{day}.json"
        if os.path.lexists(target):
            raise store.Refused(f"{target} is already there: a report is never rewritten; a later day writes its own")
        writer._place(target, (writer.canonical(doc) + "\n").encode("ascii"), f"{REPORTS}/{day}.json")
        say(f"wrote {target}")
        for d in (folder, *folder.parents[:3]):        # each new folder's own name, up to the source's
            writer._fsync_folder(d)


# ---------------------------------------------------------------------------
# One lineage
# ---------------------------------------------------------------------------

class _Lineage:
    """What one lineage's copies hold, and its report."""

    def __init__(self, lineage: str, source: str, declared: datetime, successor: datetime | None, numbers: gate.Numbers,
                 truth):
        self.lineage, self.source, self.numbers, self.truth = lineage, source, numbers, truth
        self.element, _, self.model, self.prompt_sha256, self.builder = lineage.split("|")
        self.declared, self.successor = declared, successor       # the start of the domain's next lineage, if any
        self.season_end = truth.season_over(numbers.season)

    def read(self, ledger, own, receipts: list[dict]) -> None:
        facts = {r["call_id"]: r for r in own.execute("SELECT call_id, builder_version, start_time "
                                                      "FROM inferred_call_inputs WHERE row_kind = 'facts'")}
        self.every = _calls(ledger, self.element, self.source)
        self.calls = {i: {**c, "start": instant(facts[i]["start_time"])} for i, c in self.every.items()
                      if i in facts and (c["model"], c["prompt_sha256"], facts[i]["builder_version"])
                      == (self.model, self.prompt_sha256, self.builder)}
        self.gone = sum(i not in facts for i in self.every)
        self.receipts = receipts
        self.rows = [self._row(c) for c in _claims(own, self.lineage)]
        self._place_rows()

    # ---- the claims ----

    def _row(self, c: dict) -> dict:
        """One claim as the report holds it, before it is placed."""
        call = self.calls.get(c["call_id"])
        ids = json.loads(c["provider_ids"])
        fetched, start = instant(c["fetched_at"]), instant(c["start_time"])
        if call is None:
            out = NOT_IN_LEDGER
        elif not call["settled"]:
            out = OPEN_CALL
        elif fetched < self.declared:
            out = TOO_EARLY
        elif self._after_season(start):
            out = AFTER_SEASON
        elif self.numbers.read(fetched, start) is None:
            out = NO_READ
        else:
            out = None
        return {"call_id": c["call_id"], "started_at": call and call["started_at"], "fetched_at": c["fetched_at"],
                "game": self.truth.key(ids), "side": c["side"], "start": c["start_time"],
                "status_word": c["status_word"], "read": self.numbers.read(fetched, start),
                "confidence": c["confidence"], "out": out,
                "_ids": ids, "_name": json.loads(c["claim"])["name_short"]}

    def _place_rows(self) -> None:
        """What the truth says of each claim that counts; each slot keeps its first one (3.2), under whichever id of the
        game it was made; then the sample's order."""
        slots = set()
        for r in sorted(self.rows, key=lambda r: (r["started_at"] or "", r["call_id"], r["side"])):
            name, ids = r.pop("_name"), r.pop("_ids")
            if r["out"] is None:
                a = self.truth.settle(ids, r["side"], name, instant(r["start"]), instant(r["fetched_at"]))
                slot = (r["game"] if a.game is None else a.game, r["side"], r["read"])
                if slot in slots:
                    r["out"] = REPEAT
                else:
                    slots.add(slot)
                    r.update(settled=a.settled, cause=a.cause, goalie_id=a.goalie_id, truth_id=a.truth_id,
                             baselines=a.baselines)
        # 634 item 4(d)'s order, and what settles a tie of the fetch time: the call's start, its id, home before away
        self.rows.sort(key=lambda r: (r["fetched_at"], r["started_at"] or "", r["call_id"], r["side"] != "home"))

    @staticmethod
    def _settled(r: dict) -> gate.Settled | None:
        if not r["settled"]:
            return None
        right = None if r["cause"] else r["goalie_id"] == r["truth_id"]
        return gate.Settled(r["cause"], right, r["confidence"], {
            name: None if i is None else i == r["truth_id"] for name, i in r["baselines"].items()})

    def _stratum(self, word: str, read: str, before: dict | None, today: str, until: datetime) -> dict:
        rows = [r for r in self.rows if r["out"] is None and (r["status_word"], r["read"]) == (word, read)]
        judged = [self._settled(r) for r in rows]
        if before is not None and before["ended_on"] is not None:
            sample = before
        else:
            taken, reached = gate.first(judged, self.numbers)
            # 634 item 4(d): "A stratum under 300 when the 2026-27 regular season ends is closed NOT REACHED."
            closed = self.season_end is not None and self.season_end <= until and None not in judged
            sample = {"reached": reached, "ended_on": today if reached or closed else None,
                      **gate.tally(taken, self.numbers)}
        days = {}
        for r, j in zip(rows, judged):
            if j is not None and j.cause is None:
                d = days.setdefault(_day(instant(r["start"])), {"scored": 0, "matches": 0})
                d["scored"], d["matches"] = d["scored"] + 1, d["matches"] + j.match
        return {"status_word": word, "read": read, "claims": len(rows), "not_settled": judged.count(None),
                "all": gate.tally([j for j in judged if j is not None], self.numbers), "sample": sample,
                "days": dict(sorted(days.items()))}

    # ---- what was offered, and what it cost ----

    def _coverage(self, read: str, until: datetime) -> dict:
        """{day: {what became of a game-side: how many}} over the game-sides offered in this read."""
        shuts = timedelta(minutes=self.numbers.reads[read][1])
        asked = {(c["game"]["game"], side): c for c in sorted(self.every.values(), key=lambda c: c["started_at"],
                                                              reverse=True)
                 if c["game"]["bucket"] == read for side in c["game"]["sides"]}
        claimed = {(r["game"], r["side"]) for r in self.rows
                   if (self.calls[r["call_id"]]["game"]["bucket"] if r["call_id"] in self.calls else r["read"]) == read}
        why = {}
        for doc in self.receipts:                      # the last run that came to the game says why
            for g in doc["games"]:                     # each run after the one that asked says "already asked"
                if g["bucket"] == read and not (g["became"] == reader.ALREADY and why.get(g["game"]) in ASKED):
                    why[g["game"]] = g["became"]
            for g in doc["games_left_out"]:
                if g["game"] and self.numbers.read(instant(doc["started_at"]), instant(g["start"])) == read:
                    why[g["game"]] = g["cause"]
        days = {}
        ends = [until, self.season_end, self.successor and self.successor + shuts]
        for g in self.truth.offered(self.declared + shuts, min(e for e in ends if e)):
            for side in writer.SIDES:
                keys = [(k, side) for k in g.keys]
                call = next((asked[k] for k in keys if k in asked), None)
                if any(k in claimed for k in keys):
                    became = summary.CLAIMED
                elif call is not None:
                    became = f"asked: {call['outcome'] or 'open'}" if call["call_id"] in self.calls else ELSEWHERE
                else:
                    cause = next((why[k] for k in g.keys if k in why), None)
                    became = (NO_RUN if cause is None else f"asked: {cause}" if cause in ASKED
                              else f"not asked: {cause.removeprefix('not asked: ')}")
                days.setdefault(_day(g.start), Counter())[became] += 1
        return {day: dict(sorted(n.items())) for day, n in sorted(days.items())}

    def _after_season(self, start: datetime) -> bool:
        return self.season_end is not None and start >= self.season_end

    def _cost(self, read: str) -> dict:
        """What the reads cost whose claims a stratum can hold: a playoff game's calls are counted beside them."""
        calls = [c for c in self.calls.values() if c["game"]["bucket"] == read and not self._after_season(c["start"])]
        counted = [c for c in calls if c["input_tokens"] is not None]
        return {"calls": len(calls), "input_tokens": sum(c["input_tokens"] for c in counted),
                "output_tokens": sum(c["output_tokens"] for c in counted), "at_their_bound": len(calls) - len(counted),
                "bound_tokens": sum(c["bound_tokens"] for c in calls if c["input_tokens"] is None)}

    # ---- the report ----

    def report(self, previous: dict | None, *, today: str, made_at: str, day: str, copies: dict) -> dict:
        before = {(s["status_word"], s["read"]): s["sample"] for s in (previous or {"strata": ()})["strata"]}
        until = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)     # both reads of a game before it are in
        return {"kind": KIND, "version": VERSION, "element": self.element, "domain": self.source,
                "lineage": self.lineage, "declared_start": register.utc_stamp(self.declared, "the declared start"),
                "date": today, "made_at": made_at, "backups_of": day, "copies": copies, "rules": self.truth.rules,
                "gate": self.numbers.written, "claims_stored": len(self.rows),
                "in_no_stratum": dict(sorted(Counter(r["out"] for r in self.rows if r["out"]).items())),
                "calls_of_a_destroyed_store": self.gone,
                "calls_after_the_season": sum(self._after_season(c["start"]) for c in self.calls.values()),
                "strata": [self._stratum(word, read, before.get((word, read)), today, until)
                           for word in self.numbers.status_words for read in self.numbers.reads],
                "game_sides": {read: self._coverage(read, until) for read in self.numbers.reads},
                "cost": {read: self._cost(read) for read in self.numbers.reads}, "claims": self.rows}


def _day(at: datetime) -> str:
    return at.astimezone(ET).date().isoformat()


# ---------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------

def run(element: str, truth, sports_copy: dict, private_backups: Path, *, root: Path | None = None, now=None,
        register_path=None, exports: Path | None = None, say=print) -> int:
    """Every declared lineage of the element: its report, then the one summary of them all. Every report is made before
    the first is written. A write that is refused, by a held lock say, leaves the ones before it, and a second run of
    the day does the rest. `truth` is the element's plug (src/availability/inferred_nhl_truth.py); `sports_copy` is
    the {"path", "sha256"} it was opened on. Returns 0."""
    now = datetime.now(timezone.utc) if now is None else now
    today, made_at = now.astimezone(timezone.utc).date().isoformat(), register.utc_stamp(now, "now")
    numbers = gate.Numbers.of(register.element(element, register_path))
    declared = [(lineage, source, start) for lineage, source, start in register.lineages(element, register_path)
                if instant(start) <= now]
    if not declared:
        say(f"{KIND} {element}: the register declares no lineage of it that has started, so there is nothing to score")
        return 0
    root = store.private_dir() if root is None else root
    there = {s for _, s, _ in declared if (store.source_dir(s, root) / store.STORE_FILE).is_file()}
    day, paths = backups_of_one_day(private_backups, [ps.LEDGER_SOURCE, *sorted(there)])
    shas = {source: {"path": str(p), "sha256": store._sha256(p)} for source, p in paths.items()}
    reports, new, absent = [], [], {}
    with opened_copy(paths[ps.LEDGER_SOURCE], ps.LEDGER_SOURCE) as calls:
        for lineage, source, start in declared:
            if source not in there:
                absent[source] = len(_calls(calls, element, source))
                continue
            previous = latest(source, element, lineage, root)
            if previous is not None and gate.Numbers.of(previous["gate"]) != numbers:
                raise store.Refused(f"the written gate of {element!r} in the register is not the one the last report "
                                    f"of {lineage} was made with: it does not move (634 item 4)")
            if previous is not None and previous["date"] >= today:
                if previous["date"] > today:
                    raise store.Refused(f"the lineage {lineage} has a report of {previous['date']}, and it is {today}")
                say(f"kept the report of {today} of {lineage}: a report is never rewritten (spec 7)")
                reports.append(previous)
                continue
            later = [instant(s) for _, other, s in declared if other == source and instant(s) > instant(start)]
            one = _Lineage(lineage, source, instant(start), min(later, default=None), numbers, truth)
            with opened_copy(paths[source], source) as own:
                one.read(calls, own, _receipts(source, root))
            new.append(one.report(previous, today=today, made_at=made_at, day=day, copies={
                "sports": sports_copy, "calls": shas[ps.LEDGER_SOURCE], "domain": shas[source]}))
            reports.append(new[-1])
    for doc in new:
        _write(doc["domain"], element, doc["lineage"], root, today, doc, say)
    text = summary.text(element, reports, absent)
    say(f"wrote {summary.write(element, text, exports)}")
    say(text)
    return 0


def judge(element: str, lineage: str, *, root: Path | None = None, say=print) -> int:
    """inferred-gate: the verdicts of the lineage's latest report, from that one file; nothing is written."""
    parts = lineage.split("|")
    if len(parts) != 5 or parts[0] != element:
        raise store.Refused(f"{lineage!r} is no lineage of {element!r} (634 item 4(c))")
    root = store.private_dir() if root is None else root
    doc = latest(parts[1], element, lineage, root)
    if doc is None:
        raise store.Refused("there is no report of this lineage yet: inferred-score writes them")
    say(summary.text(element, [doc]))
    return 0
