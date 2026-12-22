"""
THE TIMED READER: ONE RUN FOR ONE LISTED DOMAIN (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items
2(b), 2(e), 2(h), 2(l), 4(b), 4(h) and 4(i); docs/specs/inferred-layer.md sections 1.1, 3.2, 4, 5 and 6). It is what
sp-inferred@<source>.service runs. src/private/call.py makes each call.

- WHAT CAN REFUSE A RUN IS READ BEFORE A PAGE IS ASKED FOR: the domain on the list, the two daily caps, the domain's
  lock and the two stores, the element's written gate, the lineage's declared start, the key.
- THE MODEL COMES FROM THE REGISTER ALONE: it is that of the lineage whose start an addendum has declared. None declared
  is a refusal, and so are two, because nothing here chooses.
- NOTHING BEFORE THE DECLARED START (634 item 4(i): "The timer refuses a game before it."; 376 item 2(d): "the pilot's
  scored series starts only at its declared start"). A run before it does nothing, and a run asks only about games 45
  minutes or more ahead of it, so no game and no claim of the lineage is older than its start.
- ONE FETCH PER PAGE PER RUN, for all the run's games (spec 1.1), and none where no game is due or a cap is reached.
- THE ORDER OF A CALL (spec 1.1): its observations and manifest, then its reservation under the caps, then the request,
  then its claims and its settlement. A SLOT IS ASKED ONCE: 634 item 2(l) has no retry.
- FORWARD ONLY (375 item 2(e)): the bucket is read again on the pages' own fetch time, and a game that has started is
  not sent.
- A RUN THAT IS STOPPED SAYS SO. systemd ends one with SIGTERM: an open transaction rolls back, and a call under way has
  no settlement and stays "open", at its bound (spec 1.1). One whose answer has come was paid for, so its claims and its
  counts are stored first.
- WHAT IS PRINTED AND RECEIPTED are counts and fixed words: no goalie's name, no page's text or address, no answer (375
  item 1(ii)). The receipt's file, under <source>/receipts/, also names each game by its provider id, with its start as
  it then stood: each that stood in a bucket and what became of it, and each that was left out and why. Neither leaves a
  row anywhere else, and the pilot's report owes "the game-sides offered and the share with a claim" (634 item 4(h)):
  the stored schedule says what was offered, the ledger what was asked, and this file why the rest was not.

Exit 0: the run did its work, one with nothing due or stopped by a cap included. 2: refused, nothing fetched and nothing
sent. 1: it could not do its work (no page read, no call answered, the provider no longer answering, stopped, broken
off), or a receipt was not written.
"""
from __future__ import annotations

import signal
import traceback
import uuid
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from src.private import call, domains, ledger, pages, register, store, writer
from src.private import request as rq
from src.private import schema as ps
from src.private.provider_claude import NAME as PROVIDER           # 376 item 1(a): "the layer's first provider plug"
from src.private.register import utc_stamp

KIND = "inferred-read"                                 # the receipt's
DONE, FAILED, REFUSED = 0, 1, 2                        # the exit codes

# THE MORNING READ IS ASKED FOR FROM HERE ON, and not from the bucket's first hour. The design's two reads are "a
# morning read at T-8h and a late read at T-90" (spec 7.3 and 10, which 634 item 1 leaves standing); 634 item 4(b)'s
# bucket is what a claim's fetch time is judged by. A slot is asked once, so the first hourly run inside the bucket
# would ask about an evening game more than 11 hours ahead, and nothing the domain said after it would be read.
MORNING_FROM = timedelta(hours=8, minutes=30)

# How a run ended, where no other word says it
BEFORE_START, NOTHING_DUE = "before the declared start", "nothing due"
NO_ANSWER, STOPPED = "no call was answered", "stopped"
# What became of a game that stood in a bucket, beside the ledger's four outcomes and "cap reached: <its NAME>"
ALREADY = "already asked"                              # its slot has a reservation, of an earlier run
NO_PAGE, NO_TEXT = "no page read", "no text left"
LEFT, STARTED = "out of its bucket when read", "started before it was asked"
NOT_RESERVED = "not reserved"                          # something of its call was refused before it was sent
OPEN = "open"                                          # reserved, and never settled
UNANSWERED = "not asked: the provider was not answering"
NOT_REACHED = "not reached"                            # the run was stopped, or broke off, before it
# What is counted by its cause. The pool's rows and the trim's paragraphs are summed over the games.
COUNTED = ("pool_rows_left_out", "pages_failed", "trim", "calls_with_no_answer", "claims_refused")


class Stopped(BaseException):
    """SIGTERM. Not an Exception, so that no handler of a failed page or a failed call takes it for one."""


ENDS = (Exception, Stopped, KeyboardInterrupt)         # what a run is ended by and says so, but does not raise


class _Stop:
    """SIGTERM's handler, for one run. The first one raises Stopped where the run stands, unless it is held: what a call
    was paid for, and the receipt, are written to their end. systemd sends it once, and Python drops an exception raised
    while it frees an object, so let_go() looks again whether one came."""
    asked = held = False

    def __call__(self, *_):
        if not self.asked:
            self.asked = True
            if not self.held:
                raise Stopped

    def let_go(self) -> None:
        self.held = False
        if self.asked:
            raise Stopped


@contextmanager
def _stoppable():
    """A _Stop as SIGTERM's handler; the old one is put back. Python lets the main thread alone set one, so a run
    anywhere else ends here, before anything is read."""
    stop = _Stop()
    before = signal.signal(signal.SIGTERM, stop)
    try:
        yield stop
    finally:
        signal.signal(signal.SIGTERM, before)


def _said(counts) -> str:
    return ", ".join(f"{word} {n}" for word, n in sorted(counts.items())) or "none"


@dataclass(frozen=True)
class _With:
    """What every call of the run is made with."""
    root: Path
    caps: ledger.Caps
    prompt: rq.Prompt
    model: str
    key: object
    own: object                                        # the domain's store
    pages: tuple                                       # call.split()'s
    paths: dict                                        # {a page's sha256: where its payload was put}


@dataclass(repr=False)
class _Run:
    """One run: what it was given, then what it did, in counts and fixed words."""
    source: str
    inputs: object
    now: object
    get: object
    send: object
    key: object
    pause: object
    register_path: object
    say: object
    stop: _Stop | None = None
    exit: int = DONE
    ended: str = "done"
    refused: str | None = None
    fetching: bool = False                             # a page may have been asked for
    started_at: str | None = None
    lineage: str | None = None
    # {"game", "start", "bucket", "became"}, soonest start first, with "claims_refused" by cause where there were any
    games: list = field(default_factory=list)
    left_out: list = field(default_factory=list)       # {"game", "start", "cause"}, of the stored games not read about
    in_no_bucket: int = 0                              # stored games between the two reads
    pages_asked: int | None = 0                        # None: not known, the run ended while they were read
    pages_read: int | None = 0
    counts: dict = field(default_factory=lambda: {what: Counter() for what in COUNTED})
    due: int = 0
    calls: int = 0
    open: int = 0                                      # calls that count at their bound: not settled, or with no counts
    claims: int = 0
    input_tokens: int = 0                              # as the provider reported them, settled or not
    output_tokens: int = 0
    day: dict | None = None                            # {"calls": [used, cap], "tokens": [used, cap]}; None: not read

    # ---- the work, under the domain's lock ----

    def work(self, domain: domains.Domain, caps: ledger.Caps, root: Path) -> None:
        with store.opened(self.source, root) as own, store.opened(ps.LEDGER_SOURCE, root) as calls:
            register.element(self.inputs.element, self.register_path)
            prompt = rq.load_prompt(self.inputs.prompt_file)
            self.lineage, model, start = self.declared(prompt)
            key = rq.PROVIDERS[PROVIDER].read_key() if self.key is None else self.key
            at = self.now()
            if utc_stamp(at, "now") < start:
                self.ended = BEFORE_START
                return
            with calls.connect() as conn:
                due = self.due_games(at, conn)
                used = ledger.used_today(conn, at)
            if not due:
                self.ended = NOTHING_DUE
                return
            # The least a call can be bound at: where that does not fit, a fetch could lead to no call.
            if used.calls >= caps.calls:
                return self.rest(f"cap reached: {ledger.CALLS_NAME}")
            if used.tokens + prompt.overhead_tokens + prompt.max_tokens >= caps.tokens:
                return self.rest(f"cap reached: {ledger.TOKENS_NAME}")
            self.fetching, self.pages_asked, self.pages_read = True, None, None
            read = pages.read(domain, now=self.now, get=self.get, pause=self.pause)
            self.pages_asked, self.pages_read = read.asked, len(read.pages)
            self.counts["pages_failed"].update(read.failed)
            if not read.pages:
                return self.rest(NO_PAGE, FAILED)
            paths = {p.sha256: writer.write_payload(self.source, root, p.fetched_at[:10], p.body, ".html")[0]
                     for p in read.pages}
            self.ask_all(due, _With(root, caps, prompt, model, key, own, call.split(read.pages), paths))

    def declared(self, prompt: rq.Prompt) -> tuple[str, str, str]:
        """(the lineage, its model, its declared start): the one lineage the register declares for this run."""
        builder = rq.builder_version(PROVIDER)
        found = register.declared(self.inputs.element, self.source, prompt.sha256, builder, self.register_path)
        if len(found) != 1:
            raise store.Refused((f"the register declares {len(found)} models" if found else "no declared start is "
                                 "written") + f" for this lineage: element {self.inputs.element}, domain "
                                f"{self.source}, prompt {prompt.sha256}, builder {builder} (634 item 4(i))")
        # The plug refuses a model it cannot name when it builds a body, so one is built before a page is asked for.
        rq.PROVIDERS[PROVIDER].body(prompt.system, "", {}, prompt.max_tokens, prompt.effort, found[0][1])
        return found[0]

    def due_games(self, at: datetime, conn) -> list:
        """[(game, its entry)] of the games that are due one of the two reads and were not asked about in it, soonest
        start first."""
        games, left_out = self.inputs.games_between(at + call.BUCKETS["LATE"][1], at + MORNING_FROM)
        self.left_out = [{"game": g.key, "start": g.start_utc, "cause": g.cause} for g in left_out]
        due = []
        for game in sorted(games, key=lambda g: g.start):
            bucket = call.bucket(at, game.start)
            if bucket is None:
                self.in_no_bucket += 1
                continue
            taken = ledger.slot_taken(conn, domain=self.source, element=self.inputs.element, game_key=game.key,
                                      bucket=bucket)
            entry = {"game": game.key, "start": game.start_utc, "bucket": bucket,
                     "became": ALREADY if taken else NOT_REACHED}
            self.games.append(entry)
            if not taken:
                due.append((game, entry))
        self.due = len(due)
        return due

    def rest(self, word: str, code: int = DONE) -> None:
        """No more is asked in this run: every game not reached became `word`."""
        for entry in self.games:
            if entry["became"] == NOT_REACHED:
                entry["became"] = word
        self.ended, self.exit = word, code

    def ask_all(self, due: list, w: _With) -> None:
        """Each due game's call, in spec 1.1's order, until a cap is reached or the provider does not answer."""
        silent = 0                                     # calls in a row that came back with no counts
        for game, entry in due:
            self.stop.let_go()
            if silent == call.NO_COUNTS_STOP:
                self.rest(UNANSWERED, FAILED)
                break
            call_id = uuid.uuid4().hex
            try:
                handed = self.hand(game, entry, w)
                if handed is None:
                    continue
                self.reserve(call_id, game, entry["bucket"], handed, w)
            except ledger.CapReached as e:
                self.rest(f"cap reached: {e.cap}")
                break
            except store.Refused as e:                 # the ledger's lock was busy past its wait, say
                entry["became"] = NOT_RESERVED
                self.say(f"  a call was not reserved, and not sent: {e}")
                continue
            silent = 0 if self.make(call_id, game, entry, handed, w) else silent + 1
        self.stop.let_go()
        became = {entry["became"] for entry in self.games}
        if became & {"failed", NOT_RESERVED} and not became & {"answered", "no_evidence", "refused"}:
            self.ended, self.exit = NO_ANSWER, FAILED

    def hand(self, game, entry: dict, w: _With) -> call.Handed | None:
        """What the game's call is handed, or None where none is to be made."""
        pool = self.inputs.pool(game, self.now())
        self.counts["pool_rows_left_out"].update(pool.left_out)
        handed, counts = call.hand(w.prompt, game, w.pages, pool.names, w.model, PROVIDER)
        self.counts["trim"].update(counts)
        if handed is None:
            entry["became"] = NO_TEXT
        elif call.bucket(handed.fetched_at, game.start) != entry["bucket"]:
            entry["became"] = LEFT
        elif self.now() >= game.start:
            entry["became"] = STARTED
        else:
            return handed
        return None

    def reserve(self, call_id: str, game, bucket: str, handed: call.Handed, w: _With) -> None:
        r = handed.request
        ledger.reserve(w.root, ledger.ReservationIn(
            call_id=call_id, element=self.inputs.element, game_key=game.key, bucket=bucket, sides=writer.SIDES,
            domain=self.source, provider=r.provider, model=r.model, prompt_sha256=w.prompt.sha256,
            bound_tokens=r.bound_tokens), w.caps, now=self.now(), before=lambda: writer.write_manifest(
                w.own, call_id, call.observations(handed, w.paths), call.facts(handed, game)))

    def make(self, call_id: str, game, entry: dict, handed: call.Handed, w: _With) -> bool:
        """Send a reserved call, store its claims and settle it; True where its counts came back. What is refused after
        the sending ends the run: a claim or a count that cannot be kept is never passed over. A call whose claims
        cannot be stored is settled "failed" with its counts first."""
        entry["became"] = OPEN
        self.calls += 1
        self.open += 1
        answer = call.ask(handed, game, w.key, self.send)
        self.stop.held = True                          # until ask_all looks again
        reply, cause, error, written = answer.reply, answer.cause, None, 0
        self.input_tokens += reply.input_tokens or 0
        self.output_tokens += reply.output_tokens or 0
        if answer.claims:
            try:
                kept = writer.write_claims(
                    w.own, call_id, answer.claims, element=self.inputs.element, provider=PROVIDER, model=w.model,
                    prompt_file=w.prompt.file, prompt_sha256=w.prompt.sha256, lineage=self.lineage,
                    fetched_at=handed.fetched_at, register_path=self.register_path)
                written = kept.written
                self.claims += written
                self.counts["claims_refused"].update(kept.refused)
                if kept.refused:
                    entry["claims_refused"] = dict(kept.refused)
            except Exception as e:                     # noqa: BLE001 - raised again once the call is settled
                cause, error = "its claims could not be stored", e
        outcome = "failed" if error else answer.outcome(written)
        if cause:
            self.counts["calls_with_no_answer"][cause] += 1
        counted = reply.input_tokens is not None
        try:
            ledger.settle(w.root, call_id, ended_at=self.now(), outcome=outcome, input_tokens=reply.input_tokens,
                          output_tokens=reply.output_tokens)
            entry["became"] = outcome
            if counted:
                self.open -= 1
        finally:                                       # after it: a line that cannot be printed costs no settlement
            self.say(f"  call {self.calls}, {entry['bucket']}: {outcome}" + (f" ({cause})" if cause else "") + (
                f", {reply.input_tokens} tokens in, {reply.output_tokens} out" if counted else ", no token counts"))
        if error:
            raise error
        return counted

    # ---- how it ended, and what is kept and printed of it ----

    def broke(self, e: BaseException) -> None:
        """The run did not come to its own end. A refusal is said whole; any other error's text may hold a page's
        words, so its class and its place are what is said."""
        self.exit = FAILED
        if isinstance(e, store.Refused):
            self.ended, self.refused = "refused", str(e)
            self.exit = FAILED if self.fetching else REFUSED
        elif isinstance(e, Exception):
            at = traceback.extract_tb(e.__traceback__)[-1]
            self.ended = f"broke off: {type(e).__name__} at {Path(at.filename).name}:{at.lineno}"
        else:
            self.ended = STOPPED

    def line(self) -> dict:
        """The one receipt line."""
        rec = {"kind": KIND, "source": self.source, "exit": self.exit, "due": self.due, "calls": self.calls,
               "claims": self.claims, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
               "open": self.open}
        return rec if self.refused is None else {**rec, "refused": self.refused}

    def keep(self, root: Path, caps: ledger.Caps) -> None:
        """The run's own file under <source>/receipts/, never over another. The domain's lock is held."""
        try:
            with store.opened(ps.LEDGER_SOURCE, root) as calls, calls.connect() as conn:
                used = ledger.used_today(conn, self.now())
                # A stop can come between a reservation's commit and make(): that call is open, and its slot is taken.
                for entry in self.games:
                    if entry["became"] == NOT_REACHED and ledger.slot_taken(
                            conn, domain=self.source, element=self.inputs.element, game_key=entry["game"],
                            bucket=entry["bucket"]):
                        entry["became"], self.calls, self.open = OPEN, self.calls + 1, self.open + 1
            self.day = {"calls": [used.calls, caps.calls], "tokens": [used.tokens, caps.tokens]}
        except (store.Refused, SQLAlchemyError):
            pass                                       # the receipt then says null, never a guess
        ended_at = utc_stamp(self.now(), "now")
        name = f"{KIND}_{ended_at.replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:8]}.json"
        doc = {**self.line(), "started_at": self.started_at, "ended_at": ended_at, "ended": self.ended,
               "lineage": self.lineage, "games": self.games, "games_in_no_bucket": self.in_no_bucket,
               "games_left_out": self.left_out, "pages_asked": self.pages_asked, "pages_read": self.pages_read,
               **self.counts, "day": self.day}
        try:
            folder = store.source_dir(self.source, root)
            folder = store._contained(folder / "receipts", folder, "the receipts folder")
            writer._place(folder / name, (writer.canonical(doc) + "\n").encode("ascii"), f"receipts/{name}")
            writer._fsync_folder(folder)
        except (store.Refused, OSError) as e:
            self.unwritten("file", e)

    def unwritten(self, what: str, e: Exception) -> None:
        self.exit = FAILED
        self.say(f"  ! the receipt's {what} was not written ({type(e).__name__}: {e})")

    def report(self) -> None:
        if self.refused is not None:
            self.say(f"REFUSED: {KIND} {self.source!r}: {self.refused}"
                     + ("" if self.fetching else ". Nothing was fetched and nothing was sent."))
            if not self.fetching:
                return
        self.say(f"{KIND} {self.source}: {self.ended} (exit {self.exit})")
        self.say(f"  lineage: {self.lineage}")
        for bucket in call.BUCKETS:
            became = Counter(entry["became"] for entry in self.games if entry["bucket"] == bucket)
            self.say(f"  games in {bucket}: {became.total()} ({_said(became)})")
        self.say(f"  games in no bucket: {self.in_no_bucket}")
        self.say(f"  games left out: {_said(Counter(g['cause'] for g in self.left_out))}")
        self.say("  pages: " + ("not known, the run ended while they were read" if self.pages_asked is None else
                                f"{self.pages_asked} asked, {self.pages_read} read"))
        for what, counts in self.counts.items():
            self.say(f"  {what.replace('_', ' ')}: {_said(counts)}")
        self.say(f"  calls: {self.calls}, {self.open} of them at their bound; {self.input_tokens} tokens in, "
                 f"{self.output_tokens} out; claims stored: {self.claims}")
        self.say("  the UTC day's use: " + ("not read" if self.day is None else ", ".join(
            f"{used} of {cap} {what}" for what, (used, cap) in self.day.items())))


def run(source: str, inputs, *, now=None, get=None, send=None, key=None, pause=None, domains_path=None,
        register_path=None, caps_get=None, write_receipt=None, say=print) -> int:
    """One run for `source`; the exit code the module's docstring gives.

    `inputs` is the element's plug, given by the command because src/private reads no sports.db: .element,
    .prompt_file, .games_between(first, last) -> (games, those left out) and .pool(game, before) -> an object with
    .names and .left_out (src/availability/inferred_nhl.py). `now` is a callable that gives an aware time.
    `write_receipt` takes the run's one receipt line. The others stand in for the real thing in a test."""
    r = _Run(source, inputs, now or (lambda: datetime.now(timezone.utc)), get, send, key, pause,
             register_path, say)
    with _stoppable() as r.stop:
        try:
            r.started_at = utc_stamp(r.now(), "now")
            domain, caps = domains.get(source, domains_path), ledger.read_caps(caps_get)
            root = store.private_dir()
            with store.source_lock(source, root):      # held to the run's end, its receipt's file included (spec 4)
                try:
                    r.work(domain, caps, root)
                except ENDS as e:
                    r.broke(e)
                r.stop.held = True
                if r.exit != REFUSED:
                    r.keep(root, caps)
        except ENDS as e:
            r.broke(e)
        r.stop.held = True
        if write_receipt is not None:
            try:
                write_receipt(r.line())
            except Exception as e:                     # noqa: BLE001 - said, and exit 1
                r.unwritten("line", e)
        r.report()
    return r.exit
