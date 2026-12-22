"""
ONE CALL FOR ONE GAME, MADE THE SAME WAY BY THE TIMED READER AND BY THE BENCH (lane inferred-layer, PR 2; ARCHITECT
2026-12-03, addendum 634 items 2(d), 2(f), 2(g), 2(m) and 4(b); 2026-11-13, addendum 376 item 2; docs/specs/
inferred-layer.md sections 1.1, 5 and 6). The controlled tests are to say what the timer's calls cost and answer, so
what a call is handed, how it is sent and what its answer comes to are written once, here. It stores nothing and prints
nothing: the reader writes a store and the ledger, the bench writes files.

- WHAT IS HANDED. Each page the run read, trimmed for this one game; a page with no paragraph left "gives no
  observation" (634 item 2(d)), and with no page left there is no call. What the trim leaves out is counted.
- THE FETCH TIME of a call is its latest page's. 634 item 4(b) sorts a claim into a bucket "by the claim's fetch time
  against the stored start", so no page of the call was read later than the time its bucket is given by.
- WHAT A CALL COMES TO is one of the ledger's four outcomes: "answered, no evidence, refused, or failed" (spec 1.1). An
  answer that cannot be read is a failed call with its counts; one that was read and gave no claim that can be kept is
  "no evidence" (375 item 2(g)).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.private import inferred_text, store
from src.private import request as rq
from src.private.register import utc_stamp
from src.private.writer import ClaimIn, FactsIn, ObservationIn

# 634 item 4(b), verbatim: "MORNING, from 12 hours to 4 hours before; LATE, from 120 minutes to 45 minutes before." Both
# ends count.
BUCKETS = {"MORNING": (timedelta(hours=12), timedelta(hours=4)),
           "LATE": (timedelta(minutes=120), timedelta(minutes=45))}

# So many calls in a row that came back with no counts end a run's asking, the timer's and the bench's: the provider is
# not answering (no key accepted, overloaded, no network), and 634 item 2(l) has no retry, so each call more would only
# use up a slot, or one of the calls the bench was given.
NO_COUNTS_STOP = 2

# What hand() counts
PAGES_HANDED, PAGES_EMPTY = "pages handed", "pages with no paragraph left"
PAGES_UNDATED = "pages handed with no shown time"
KEPT, MARKET, OTHER = "paragraphs kept", "paragraphs dropped for a market word", "paragraphs about something else"


def bucket(fetched_at, start) -> str | None:
    """The read a claim fetched then falls in, or None: "A claim outside both is stored and counted and is in no
    stratum." (634 item 4(b)). Both are times with an offset, or their UTC text."""
    lead = _instant(start, "the game's start") - _instant(fetched_at, "the fetch time")
    return next((name for name, (first, last) in BUCKETS.items() if last <= lead <= first), None)


def _instant(value, what: str) -> datetime:
    return datetime.fromisoformat(utc_stamp(value, what).replace("Z", "+00:00"))


@dataclass(frozen=True)
class Handed:
    """What one game's call is handed, ready to be recorded and sent. `pages` and `texts` are in the manifest's order,
    which is the order the request numbers them in."""
    request: rq.Request
    pages: tuple = field(repr=False)                   # pages.Page, each with some text left
    texts: tuple[str, ...] = field(repr=False)
    fetched_at: str


def split(pages) -> tuple:
    """Each page with its paragraphs, read once for all the run's games."""
    return tuple((p, inferred_text.paragraphs(p.html)) for p in pages)


def hand(prompt: rq.Prompt, game, pages, names, model: str, provider: str) -> tuple[Handed | None, Counter]:
    """(this game's call, what the trim kept and left out). None where no page has a paragraph left. `game` is an
    inferred_nhl.Game, `pages` what split() gave, `names` the pool's names, which only the trim sees. The ids a claim is
    linked by are the game's own, checked here, before a slot is taken or a call is paid for."""
    if not game.provider_ids or not all(str(v or "").strip() for v in game.provider_ids.values()):
        raise store.Refused("the game carries no provider ids, so no claim could be linked to it (spec 1.3)")
    kept, counts = [], Counter()
    for page, paragraphs in pages:
        got = inferred_text.trim(paragraphs, game.home, game.away, names, game.date_et)
        counts.update({KEPT: got.kept, MARKET: sum(got.dropped_market.values()), OTHER: got.dropped_other,
                       PAGES_HANDED if got.text else PAGES_EMPTY: 1,
                       PAGES_UNDATED: int(bool(got.text) and page.shown_published_at is None)})
        if got.text:
            kept.append((page, got.text))
    counts = +counts                                   # a count of 0 is not kept
    if not kept:
        return None, counts
    request = rq.build(prompt, rq.GameFacts(game.home, game.away, game.start_utc, game.date_et),
                       [rq.PageText(text, page.shown_published_at) for page, text in kept], model, provider)
    return Handed(request, tuple(p for p, _ in kept), tuple(t for _, t in kept),
                  max(utc_stamp(p.fetched_at, "a page's fetch time") for p, _ in kept)), counts


def observations(handed: Handed, paths: dict) -> tuple[ObservationIn, ...]:
    """The manifest's observations, in the request's order. `paths` is {a page's sha256: where its payload was put}."""
    return tuple(ObservationIn(text=text, page_url=p.url, page_sha256=p.sha256, payload_path=paths[p.sha256],
                               trim_version=inferred_text.text_version(), fetched_at=p.fetched_at,
                               shown_published_at=p.shown_published_at, shown_time_rule=p.shown_time_rule)
                 for p, text in zip(handed.pages, handed.texts))


def facts(handed: Handed, game) -> FactsIn:
    """The manifest's one facts row: "the two teams' provider ids and the game's start time, as handed" (spec 1.1)."""
    r = handed.request
    return FactsIn(home_provider_id=game.home_provider_id, away_provider_id=game.away_provider_id,
                   start_time=game.start_utc, max_tokens=r.max_tokens, request_body_sha256=r.sha256,
                   builder_version=r.builder_version)


@dataclass(frozen=True)
class Answer:
    """One call's reply, and its claims where its text could be read as the two sides' answers. `cause` says in fixed
    words why there are none: the reply's own cause, or request.BadAnswer's."""
    reply: object                                      # the plug's Reply
    claims: tuple[ClaimIn, ...] | None = field(repr=False)
    cause: str | None

    def outcome(self, written: int) -> str:
        """The ledger's word, given how many claims were kept. A reply that is refused or failed keeps its own."""
        if self.reply.outcome is not None:
            return self.reply.outcome
        if self.claims is None:
            return "failed"
        return "answered" if written else "no_evidence"


def ask(handed: Handed, game, key, send=None) -> Answer:
    """Send the call once and read what comes back. `send` stands in for the plug's own in a test."""
    r = handed.request
    reply = (rq.PROVIDERS[r.provider].send if send is None else send)(r.body, key, r.model)
    if reply.outcome is not None:
        return Answer(reply, None, reply.cause)
    try:
        return Answer(reply, rq.read_answer(reply.text, game.provider_ids, game.external_ids), None)
    except rq.BadAnswer as e:
        return Answer(reply, None, e.cause)
