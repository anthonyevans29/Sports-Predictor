"""
THE BENCH OF THE CONTROLLED TESTS (lane inferred-layer, PR 2; ARCHITECT 2026-11-13, addendum 376 items 1(b), 2 and 3;
2026-12-03, addendum 634 items 2(h) and 2(l); docs/specs/inferred-layer.md sections 4 and 6): a few calls made by hand
on one listed domain's pages, so that the operator can price the pilot. src/private/call.py makes each call as the timed
reader makes it.

- BY HAND ONLY (376 item 2(a): "never by a timer or a chain"). It does not refuse under systemd, because the
  architect's block starts it as a by-hand systemd run; the rule "is held instead by a test that no unit file, timer or
  chain names the bench" (634 item 2(l)).
- TWO BOUNDS (376 item 2(b)): "a fixed number of provider calls and a fixed number of fetched pages, both arguments the
  run prints first and stops at". They are "a stop on a fault, not a spend cap", so no daily cap is read here.
- TEST ROWS ARE TEST ROWS (376 item 2(d): "they never enter the scored record"). What a run hands, gets and would have
  stored goes to files under <source>/bench/<its start>/ and nowhere else. No store is written, no ledger, register or
  declared start is read, and the lineage is written as the one it WOULD be. private-destroy removes the folder with
  the source.
- THE FILES ARE WRITTEN AS THE RUN GOES: the request before it is sent, the answer and its counts right after and before
  they are printed, and rows.json anew at each step, so a run that breaks off leaves what it paid for. A call with no
  settlement in rows.json was not known to have ended.
- WHAT IS PRINTED (376 item 2(c)): the tokens as the provider reports them and the model's name, per call and in total,
  with what the pages, the trim and the claims came to. No goalie's name, no page's text or address and no price: names
  and text are in the files alone, which stay on the host.
"""
from __future__ import annotations

import json
import os
import traceback
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from src.private import call, domains, pages, reader, store, writer
from src.private import request as rq
from src.private.register import utc_stamp

FOLDER = "bench"                                       # beside the store in <source>/ (spec 1)
ROWS = "rows.json"
NOTE = "BENCH: test rows. They are in no store and no ledger, and are never scored (376 item 2(d))."

# Why a planned call was not sent; a store.Refused of the request's builder is the other cause, in its own words
STARTED = "its start has passed"
NO_PAGE = "no page was read"
NO_TEXT = "no page has a paragraph left for it"
NO_COUNTS = f"the {call.NO_COUNTS_STOP} calls before it came back with no counts"
NOT_JUDGED = "its claims could not be judged"          # a call that failed on our side: its counts stand
# The outcomes of a call that was answered. The provider's own refusal is none: nothing was learned from it.
ANSWERED = ("answered", "no_evidence")


# ---------------------------------------------------------------------------
# The run's own folder
# ---------------------------------------------------------------------------

class _Folder:
    """<source>/bench/<YYYYMMDDTHHMMSSZ>/, made here (0700) and written by this run alone (files 0600). One that exists
    is Refused: a second run in the same second would mix two runs' files."""

    def __init__(self, source: str, root: Path, started: str):
        parent = store.source_dir(source, root) / FOLDER
        self.path = parent / started.replace("-", "").replace(":", "")
        self.rel = f"{source}/{FOLDER}/{self.path.name}"
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise store.Refused(f"{parent} is not a real folder: nothing is written through it")
        try:
            parent.mkdir(mode=store.FOLDER_MODE, exist_ok=True)
            os.chmod(parent, store.FOLDER_MODE)        # one that was there may have been opened up by hand
            for folder in (self.path, self.path / "pages"):
                folder.mkdir(mode=store.FOLDER_MODE)
        except FileExistsError:
            raise store.Refused(f"{self.path} is there already: a run never writes into another's folder") from None
        except OSError as e:
            raise store.Refused(f"the run's folder {self.path} cannot be made ({type(e).__name__})") from None

    def new(self, name: str, data: bytes) -> None:
        """Write one new file, never over another."""
        fd = os.open(self.path / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, store.STORE_MODE)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

    def rows(self, run: dict) -> None:
        """rows.json as the run stands now, replaced whole: a reader never sees half of it."""
        partial = f"{ROWS}.partial"
        (self.path / partial).unlink(missing_ok=True)
        self.new(partial, json.dumps(run, indent=1).encode("ascii"))
        os.replace(self.path / partial, self.path / ROWS)


# ---------------------------------------------------------------------------
# One call's record, in the ledger's and the manifest's own columns (spec 6)
# ---------------------------------------------------------------------------

def _as_reserved(handed: call.Handed, game, element: str, source: str, prompt: rq.Prompt, bucket, at) -> dict:
    """The columns of the ledger's reservation row (schema.inferred_calls) as a timed call would write them. The bucket
    is null where the pages were read outside both reads."""
    r = handed.request
    return {"call_id": uuid.uuid4().hex, "row_kind": "reservation", "element": element,
            "games": writer.canonical([{"game": game.key, "sides": list(writer.SIDES), "bucket": bucket}]),
            "domain": source, "provider": r.provider, "model": r.model, "prompt_sha256": prompt.sha256,
            "started_at": utc_stamp(at, "now"), "bound_tokens": r.bound_tokens}


def _as_manifest(handed: call.Handed, game, call_id: str, folder: _Folder) -> dict:
    """The manifest's facts row, and its observations in their order, each with its position in place of a store's id.
    A page's payload path is its file in this run's folder."""
    paths = {p.sha256: f"{folder.rel}/pages/{p.sha256}.html" for p in handed.pages}
    return {"facts": {"tier": writer.TIER, "call_id": call_id, "row_kind": "facts", **asdict(call.facts(handed, game))},
            "observations": [{"tier": writer.TIER, "position": n, **asdict(o),
                              "text_sha256": sha256(o.text.encode("utf-8")).hexdigest()}
                             for n, o in enumerate(call.observations(handed, paths), start=1)]}


def _as_claims(accepted, handed: call.Handed, record: dict, prompt: rq.Prompt) -> list[dict]:
    """The claims the writer accepted, in inferred_assertions' columns, but for two: the lineage is the one it would be,
    and an evidence link gives its page's position, because no observation has an id here."""
    r = record["reservation"]
    return [{"tier": writer.TIER, "call_id": r["call_id"], "kind": writer.KIND, "status_word": c.status_word,
             "element": r["element"], "side": c.side, "provider_ids": writer.canonical(c.provider_ids),
             "external_ids": None if c.external_ids is None else writer.canonical(c.external_ids),
             "claim": writer.canonical({"name_printed": c.name_printed,
                                        "name_short": c.name_short if (c.name_short or "").strip() else None}),
             "evidence": writer.canonical([{"position": handed.pages.index(p) + 1, "url": p.url,
                                            "shown_published_at": p.shown_published_at} for p in cited]),
             "fetched_at": handed.fetched_at, "provider": r["provider"], "model": r["model"],
             "prompt_file": prompt.file, "prompt_sha256": prompt.sha256,
             "lineage_would_be": record["lineage_would_be"], "confidence": float(c.confidence)}
            for c, cited in accepted]


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def _counted(counts) -> str:
    return ", ".join(f"{what}: {n}" for what, n in sorted(counts.items())) or "0"


def _added(counts) -> Counter:
    """The counts of several calls as one, a count of 0 kept."""
    total = Counter()
    for c in counts:
        total.update(c)
    return total


def _broke_off(e: Exception) -> str:
    """An error nobody foresaw, by its class and place, because its text may hold a page's words; the system's own word
    for a file's error does not."""
    at = traceback.extract_tb(e.__traceback__)[-1]
    return (f"BROKE OFF, nothing more is sent: {type(e).__name__} at {Path(at.filename).name}:{at.lineno}"
            + (f" ({e.strerror})" if isinstance(e, OSError) else ""))


def _games(inputs, ids: list[str], at: datetime) -> list:
    """Every game asked for, those past --max-calls too. One that is no stored game to play, is given twice or has
    started (375 item 2(e), forward only) refuses the run: the command is the block's to correct."""
    if not ids:
        raise store.Refused("no game was asked for")
    games = [inputs.game_by_id(i) for i in ids]
    twice = [k for k, n in Counter(g.key for g in games).items() if n > 1]
    if twice:
        raise store.Refused(f"asked for twice: {', '.join(twice)}")
    started = [g.key for g in games if g.start <= at]
    if started:
        raise store.Refused(f"{STARTED}: {', '.join(started)} (375 item 2(e): forward only)")
    return games


@dataclass
class _Run:
    """A run past its refusals: it keeps the pages, makes the calls and prints both. `rows` is rows.json's content, and
    the totals are read from it."""
    element: str
    source: str
    prompt: rq.Prompt
    provider: str
    model: str
    folder: _Folder
    rows: dict
    now: Callable
    key: object
    send: Callable | None
    say: Callable

    def go(self, read: pages.PagesRead, listed: tuple, games: list, pools: list) -> int:
        """The exit code. An error ends the asking, a file that cannot be written among them: what the next call costs
        would leave no record. The totals are printed all the same."""
        whole = False
        try:
            self._keep(read, listed)
            self._calls(games, pools, read.pages)
            self.rows["ended_at"] = utc_stamp(self.now(), "now")
            self.folder.rows(self.rows)
            whole = True
        except Exception as e:                         # noqa: BLE001 - said, and exit 1
            self.say(_broke_off(e))
        answered = self._total(len(games))
        self.say(f"TEST ROWS ONLY, in {self.folder.path}")
        return 0 if whole and answered else 1

    def _keep(self, read: pages.PagesRead, listed: tuple) -> None:
        """Print what was read of the list's addresses, each by its place there, and keep each page's bytes once."""
        self.say(f"PAGES: asked for {read.asked}, read {len(read.pages)}, failed {_counted(read.failed)}; left out by "
                 f"--max-pages {read.not_asked}")
        kept = []
        for p in read.pages:
            place = listed.index(p.url) + 1
            self.say(f"  page {place} of the list: {len(p.body)} bytes, its shown time "
                     f"{'read' if p.shown_cause is None else 'null (' + p.shown_cause + ')'}")
            kept.append({"list_place": place, "url": p.url, "sha256": p.sha256, "bytes": len(p.body),
                         "fetched_at": p.fetched_at, "shown_published_at": p.shown_published_at,
                         "shown_time_rule": p.shown_time_rule, "shown_cause": p.shown_cause})
        self.rows["pages"] = {"asked": read.asked, "failed": read.failed, "not_asked": read.not_asked, "read": kept}
        for p in {p.sha256: p for p in read.pages}.values():
            self.folder.new(f"pages/{p.sha256}.html", p.body)
        self.folder.rows(self.rows)

    def _calls(self, games: list, pools: list, read: tuple) -> None:
        """One call for each game, in the order given, until call.NO_COUNTS_STOP in a row came back with no counts. A
        game whose call is not sent is recorded and printed with its cause."""
        split, uncounted = call.split(read), 0
        for n, (game, pool) in enumerate(zip(games, pools), start=1):
            record = {"bench": NOTE, "call": n, "game": game.key, "not_sent": None, "settlement": None}
            self.rows["calls"].append(record)
            handed = None
            if not read:
                record["not_sent"] = NO_PAGE
            elif uncounted == call.NO_COUNTS_STOP:
                record["not_sent"] = NO_COUNTS
            else:
                try:
                    handed = self._prepare(game, pool, split, record)
                except store.Refused as e:
                    record["not_sent"] = str(e)
            if handed is None:
                self.folder.rows(self.rows)
                self.say(f"CALL {n}, game {game.key}: NOT SENT, {record['not_sent']}")
                continue
            self._ask(handed, game, record)
            uncounted = uncounted + 1 if record["settlement"]["input_tokens"] is None else 0

    def _prepare(self, game, pool, split: tuple, record: dict) -> call.Handed | None:
        """What the call is handed, put in its record; None, with the cause there, where nothing is left to send or the
        game has started. The clock is read here, right before the call."""
        handed, record["trim"] = call.hand(self.prompt, game, split, pool.names, self.model, self.provider)
        record["pool"] = {"names": len(pool.names), "left_out": pool.left_out}
        at = self.now()
        if handed is None or game.start <= at:
            record["not_sent"] = NO_TEXT if handed is None else STARTED
            return None
        record["bucket"] = call.bucket(handed.fetched_at, game.start)
        record["lineage_would_be"] = writer.lineage(self.element, self.source, self.model, self.prompt.sha256,
                                                    handed.request.builder_version)
        record["reservation"] = _as_reserved(handed, game, self.element, self.source, self.prompt, record["bucket"], at)
        record.update(_as_manifest(handed, game, record["reservation"]["call_id"], self.folder))
        return handed

    def _ask(self, handed: call.Handed, game, record: dict) -> None:
        """Send it once: its bytes and its record are on disk before. Its answer's text, its counts and its claims are
        put there right after, before a line is printed, and it is printed whatever the disk does, because it was paid
        for."""
        n = record["call"]
        self.folder.new(f"call-{n}.request.json", handed.request.body)
        self.folder.rows(self.rows)
        answer = call.ask(handed, game, self.key, self.send)
        error = self._settle(handed, answer, record)
        try:
            if answer.reply.text is not None:
                self.folder.new(f"call-{n}.answer.txt", answer.reply.text.encode("utf-8", "surrogatepass"))
            self.folder.rows(self.rows)
        finally:
            self._say_call(record)
        if error:
            raise error

    def _settle(self, handed: call.Handed, answer: call.Answer, record: dict) -> Exception | None:
        """Put in its record what the call came to. One whose claims cannot be judged is failed with its counts, as the
        reader settles it, and the error is given back to be raised once they are kept."""
        reply, claims = answer.reply, answer.claims or ()
        error, outcome, cause, kept, refused = None, "failed", NOT_JUDGED, [], Counter()
        try:
            accepted, refused = writer.check_claims(claims, dict(enumerate(handed.pages, start=1)))
            kept = _as_claims(accepted, handed, record, self.prompt)
            outcome, cause = answer.outcome(len(kept)), answer.cause
        except Exception as e:                         # noqa: BLE001 - raised again by _ask
            error = e
        record["settlement"] = {"call_id": record["reservation"]["call_id"], "row_kind": "settlement",
                                "ended_at": utc_stamp(self.now(), "now"), "input_tokens": reply.input_tokens,
                                "output_tokens": reply.output_tokens, "outcome": outcome}
        bound = handed.request.bound_tokens - handed.request.max_tokens
        record["answer"] = {"cause": cause, "model": reply.model, "stop_reason": reply.stop_reason,
                            "request_id": reply.request_id, "thinking_tokens": reply.thinking_tokens,
                            "input_bound": bound,
                            "input_margin": None if reply.input_tokens is None else bound - reply.input_tokens}
        record["sides"] = {status: sum(c.status_word == status for c in claims) for status in rq.STATUSES}
        record["claims"], record["claims_refused"] = kept, refused
        return error

    def _say_call(self, r: dict) -> None:
        s, a = r["settlement"], r["answer"]
        took = datetime.fromisoformat(s["ended_at"][:-1]) - datetime.fromisoformat(r["reservation"]["started_at"][:-1])
        self.say(f"CALL {r['call']}, game {r['game']}, {r['bucket'] or 'in neither'} read: {s['outcome']}"
                 + (f" ({a['cause']})" if a["cause"] else "") + f", in {took.total_seconds():.0f} s")
        self.say(f"  model {a['model'] or 'not named by the answer'}; " + (
            "no token counts from the provider" if s["input_tokens"] is None else
            f"input tokens {s['input_tokens']}, output tokens {s['output_tokens']}, thinking among them "
            f"{'not said' if a['thinking_tokens'] is None else a['thinking_tokens']}; the input's bound "
            f"{a['input_bound']}, margin {a['input_margin']}"))
        self.say(f"  sides {_counted(r['sides'])}; claims that would be kept {len(r['claims'])}, refused "
                 f"{_counted(r['claims_refused'])}")
        self.say(f"  {_counted(r['trim'])}; pool names {r['pool']['names']}, its rows left out "
                 f"{_counted(r['pool']['left_out'])}")

    def _total(self, planned: int) -> bool:
        """Print the totals. True where every planned call was sent and answered."""
        calls = self.rows["calls"]
        ended = [r for r in calls if r["settlement"]]
        paid = [r for r in ended if r["settlement"]["input_tokens"] is not None]
        thought = [r["answer"]["thinking_tokens"] for r in paid]
        not_sent = Counter(r["not_sent"] for r in calls if r["not_sent"])
        self.say(f"TOTAL: {planned} call(s) planned, {len(ended)} sent "
                 f"({_counted(Counter(r['settlement']['outcome'] for r in ended))}), not sent {_counted(not_sent)}; "
                 f"not reached, or not known to have ended {planned - len(ended) - not_sent.total()}")
        self.say(f"  models {_counted(Counter(r['answer']['model'] or 'not named' for r in ended))}")
        self.say(f"  input tokens {sum(r['settlement']['input_tokens'] for r in paid)}, output tokens "
                 f"{sum(r['settlement']['output_tokens'] for r in paid)}, thinking among them "
                 f"{sum(t or 0 for t in thought)} (not said by {thought.count(None)} call(s)); call(s) with no counts "
                 f"{len(ended) - len(paid)}")
        if paid:
            least, overhead = min(r["answer"]["input_margin"] for r in paid), self.prompt.overhead_tokens
            self.say(f"  the input's smallest margin {least}: overhead_tokens ({overhead}) "
                     + ("WAS NOT ENOUGH" if least < 0 else "was needed" if least < overhead else "was not needed"))
        self.say(f"  sides {_counted(_added(r['sides'] for r in ended))}; claims that would be kept "
                 f"{sum(len(r['claims']) for r in ended)}, refused "
                 f"{_counted(_added(r['claims_refused'] for r in ended))}")
        self.say(f"  {_counted(_added(r['trim'] for r in calls if 'trim' in r))}")
        return len(ended) == planned and all(r["settlement"]["outcome"] in ANSWERED for r in ended)


def run(source: str, inputs, *, provider: str, prompt_file: str, games, max_calls: int, max_pages: int, model: str,
        now=None, get=None, send=None, key=None, pause=None, domains_path=None, say=print) -> int:
    """One bench run on one listed domain, whose lock it holds to its end (spec 4). `inputs` is the element's plug
    (inferred_nhl.Stored); `now` to `domains_path` stand in for the real ones in a test.

    0 where every planned call was sent and answered; 1 where any was not, or the run broke off; 2 refused, with
    nothing fetched and nothing sent."""
    now = (lambda: datetime.now(timezone.utc)) if now is None else now
    ids = [str(g).strip() for g in games]
    try:
        writer.check_whole(max_calls, "--max-calls", 1)
        writer.check_whole(max_pages, "--max-pages", 1)
        say(f"BENCH, by hand. It stops at {max_calls} provider call(s) and at {max_pages} fetched page(s) "
            "(376 item 2(b))")
        say(f"  source {source}, provider {provider}, model {model}")
        say(f"  games asked for: {len(ids)} ({', '.join(ids)}); to be called {len(ids[:max_calls])}, left out by "
            f"--max-calls {len(ids[max_calls:])}")
        prompt, builder = rq.load_prompt(prompt_file), rq.builder_version(provider)
        say(f"  prompt {prompt.file}, version {prompt.version}, sha256 {prompt.sha256}; builder {builder}")
        domain = domains.get(source, domains_path)
        root = store.private_dir()
        with store.source_lock(source, root):
            # Refused where it is not there or not migrated (spec 4). "rw" writes nothing here: what a crash inside a
            # commit left is rolled back, which SQLite cannot do "ro".
            with reader._opened(source, root, "rw"):
                pass
            at = now()
            planned = _games(inputs, ids, at)[:max_calls]
            pools = [inputs.pool(g, at) for g in planned]
            # The plug refuses a model it cannot name only when it builds a body, so one is built before any fetch.
            first = planned[0]
            rq.build(prompt, rq.GameFacts(first.home, first.away, first.start_utc, first.date_et),
                     [rq.PageText("no page yet", None)], model, provider)
            key = rq.PROVIDERS[provider].read_key() if key is None else key
            started = utc_stamp(at, "now")
            folder = _Folder(source, root, started)
            read = pages.read(domain, now=now, get=get, pause=pause, max_pages=max_pages)
            rows = {"bench": NOTE, "source": source, "provider": provider, "model": model, "prompt_file": prompt.file,
                    "prompt_version": prompt.version, "prompt_sha256": prompt.sha256, "builder_version": builder,
                    "max_calls": max_calls, "max_pages": max_pages, "games_asked": ids, "started_at": started,
                    "ended_at": None, "pages": None, "calls": []}
            return _Run(inputs.element, source, prompt, provider, model, folder, rows, now, key, send, say).go(
                read, domain.pages, planned, pools)
    except store.Refused as e:
        say(f"REFUSED: {e}")
        return 2
    except Exception as e:                             # noqa: BLE001 - said, and exit 1; the pages may have been read
        say(_broke_off(e))
        return 1
