"""
THE CALLS LEDGER AND ITS CAPS (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items 2(e) and 2(l);
docs/specs/inferred-layer.md sections 1.1, 4 and 6). Timer calls only: the bench writes no row here and never takes the
ledger's lock (spec 4, 6). It holds no page text, no page hash and no answer text.

- THE TWO CAPS are two NAMES the operator sets, SP_INFERRED_DAILY_CALLS and SP_INFERRED_DAILY_TOKENS, in calls and
  tokens (634 item 2(e)). "The timer refuses if either is unset." (spec 6). No default stands in for either.
- COUNTED FROM THE LEDGER "for the UTC day, one count per call whatever its outcome" (spec 6). A settled call counts at
  the provider's own counts. An open call, and one that failed with no counts, counts at its bound, because tokens may
  have been billed (spec 1.1).
- RESERVED BEFORE IT IS SENT: "The call is refused unless the day's settled tokens, plus every open call at its bound,
  plus this bound, stays within `SP_INFERRED_DAILY_TOKENS`." (spec 6). The cap check and the row are one step under
  store.ledger_lock, taken per write and never per run, after the domain's own lock (spec 4), so two domains' runs
  that overlap cannot both take the day's last call.
- A SLOT IS ASKED ONCE. 634 item 2(l) rules "the token reservation with no retry", so a domain, element, game and
  bucket that already has a reservation, on any day and whatever became of it, is not asked again.
- THE ORDER (spec 1.1): the caller's manifest is committed first, then the reservation, then the request is sent. Both
  refusals are read before the manifest, so a refused call leaves none; a manifest with no reservation means the
  process stopped between the two, or the reservation's own write failed, and that call was never sent.
"""
from __future__ import annotations

import json
import re
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import and_, func, select

from src.private import schema as ps
from src.private import store
from src.private.register import utc_stamp
from src.private.writer import SIDES, begin, canonical, check_sha256, check_text, check_whole

CALLS_NAME = "SP_INFERRED_DAILY_CALLS"
TOKENS_NAME = "SP_INFERRED_DAILY_TOKENS"


class CapReached(store.Refused):
    """One more call would pass a daily cap. `cap` is that cap's NAME. Nothing was written."""

    def __init__(self, cap: str, message: str):
        super().__init__(message)
        self.cap = cap


class SlotTaken(store.Refused):
    """This domain, element, game and bucket was already asked. Nothing was written."""


@dataclass(frozen=True)
class Caps:
    """The two daily caps, each a whole number of 1 or more: NaN or infinity here would be no cap at all."""
    calls: int
    tokens: int

    def __post_init__(self):
        check_whole(self.calls, CALLS_NAME, 1)
        check_whole(self.tokens, TOKENS_NAME, 1)


@dataclass(frozen=True)
class Used:
    calls: int
    tokens: int


@dataclass(frozen=True)
class ReservationIn:
    """One timer call about to be sent. `bound_tokens` is its input bound plus its max_tokens (spec 6), the caller's
    arithmetic. `sides` are the sides asked, home and away or one of them."""
    call_id: str
    element: str
    game_key: str
    bucket: str
    sides: tuple
    domain: str
    provider: str
    model: str
    prompt_sha256: str
    bound_tokens: int


# ---------------------------------------------------------------------------
# The caps and the day's use
# ---------------------------------------------------------------------------

def _cap(get, name: str) -> int:
    v = get(name)
    v = "" if v is None else str(v).strip()
    if not v:
        raise store.Refused(f"{name} is unset: no timer call is made without both daily caps (spec 6)")
    if not re.fullmatch(r"[0-9]{1,18}", v):                     # the value is not echoed: a slip could paste a key here
        raise store.Refused(f"{name} is not a whole number of 1 or more")
    return int(v)


def read_caps(get=None) -> Caps:
    """The operator's two daily caps, read by NAME (the environment, else host.env, else the checkout's .env, as every
    setting is). Refused, naming the NAME, when either is unset, empty, not a whole number, or below 1."""
    get = store._hosting("sp_common").setting if get is None else get
    return Caps(calls=_cap(get, CALLS_NAME), tokens=_cap(get, TOKENS_NAME))


def used_today(conn, now) -> Used:
    """What the ledger holds for `now`'s UTC day, by each reservation's started_at: one count per call whatever its
    outcome, and its settled input plus output tokens, or its bound where it is open or settled with no counts."""
    day = utc_stamp(now, "now")[:10]
    r, s = ps.inferred_calls.alias("r"), ps.inferred_calls.alias("s")
    row = conn.execute(
        select(func.count(r.c.id), func.sum(func.coalesce(s.c.input_tokens + s.c.output_tokens, r.c.bound_tokens)))
        .select_from(r.outerjoin(s, and_(s.c.call_id == r.c.call_id, s.c.row_kind == "settlement")))
        .where(r.c.row_kind == "reservation", func.substr(r.c.started_at, 1, 10) == day)).one()
    return Used(calls=row[0], tokens=row[1] or 0)


def slot_taken(conn, *, domain: str, element: str, game_key: str, bucket: str) -> bool:
    """True when this domain has a reservation of this element for this game and bucket, on any day."""
    c = ps.inferred_calls.c
    rows = conn.execute(select(c.games).where(c.row_kind == "reservation", c.domain == domain, c.element == element))
    try:
        return any(g["game"] == game_key and g["bucket"] == bucket for (games,) in rows for g in json.loads(games))
    except (ValueError, TypeError, KeyError):
        raise store.Refused("a ledger row's games cannot be read, so whether this slot was asked is unknown") from None


# ---------------------------------------------------------------------------
# The two writes
# ---------------------------------------------------------------------------

@contextmanager
def _ledger(root):
    """The ledger's engine, under its lock, held to the end of the block. The store must exist (private-init makes it)
    and is looked for only once the lock is held (spec 4)."""
    with store.ledger_lock(root):
        engine = store.engine_for(store.require_store(ps.LEDGER_SOURCE, root))
        try:
            yield engine
        finally:
            engine.dispose()


def _reservation_row(r: ReservationIn, now) -> dict:
    sides = list(r.sides) if isinstance(r.sides, (list, tuple)) else []
    if not sides or any(s not in SIDES for s in sides) or len(set(sides)) != len(sides):
        raise store.Refused("a reservation's sides are home, away or both, each once")
    game = {"game": check_text(r.game_key, "the game's key"), "sides": sides,
            "bucket": check_text(r.bucket, "the bucket")}
    return {"row_kind": "reservation", "call_id": check_text(r.call_id, "the call's id"),
            "element": check_text(r.element, "the element"), "games": canonical([game]),
            "domain": store.check_source(r.domain, "inferred"), "provider": check_text(r.provider, "the provider"),
            "model": check_text(r.model, "the model"),
            "prompt_sha256": check_sha256(r.prompt_sha256, "prompt_sha256"), "started_at": utc_stamp(now, "now"),
            "bound_tokens": check_whole(r.bound_tokens, "the call's bound", 1)}


def reserve(root, reservation: ReservationIn, caps: Caps, *, now, before):
    """Reserve one timer call, all of it under the ledger's lock. The caller holds its domain's lock already.

    1. The day's use is read. A call that would pass either cap raises CapReached; a slot already asked raises
       SlotTaken; a call_id already reserved is Refused. Nothing is written by any of the three.
    2. before() runs: the caller's write_manifest on its domain's store. If it raises, no reservation is written.
    3. The reservation row is written and committed. Only then may the request be sent.

    Returns what before() returned. A lock not free within its wait is Refused, and the caller counts it (spec 4)."""
    row = _reservation_row(reservation, now)
    with _ledger(root) as engine:
        with begin(engine, "the reservation") as conn:
            used = used_today(conn, now)
            if used.calls + 1 > caps.calls:
                raise CapReached(CALLS_NAME, f"{CALLS_NAME} is reached: {used.calls} of {caps.calls} calls used on "
                                             f"{row['started_at'][:10]} (UTC); this call is not sent")
            if used.tokens + row["bound_tokens"] > caps.tokens:
                raise CapReached(TOKENS_NAME, f"{TOKENS_NAME} would be passed: {used.tokens} of {caps.tokens} tokens "
                                              f"used on {row['started_at'][:10]} (UTC) and this call's bound is "
                                              f"{row['bound_tokens']}; it is not sent")
            if slot_taken(conn, domain=row["domain"], element=row["element"], game_key=reservation.game_key,
                          bucket=reservation.bucket):
                raise SlotTaken("this domain was already asked about this game, element and bucket: a call is never "
                                "retried (634 item 2(l))")
            c = ps.inferred_calls.c
            if conn.execute(select(c.id).where(c.call_id == row["call_id"])).first():
                raise store.Refused("this call_id is already in the ledger")
        handed = before()
        with begin(engine, "the reservation") as conn:
            conn.execute(ps.inferred_calls.insert().values(**row))
    return handed


def settle(root, call_id: str, *, ended_at, outcome: str, input_tokens: int | None = None,
           output_tokens: int | None = None) -> None:
    """Write a call's settlement row under the ledger's lock (spec 1.1). `input_tokens` is the whole settled input: the
    SUM of the provider's three input fields (input_tokens, cache_creation_input_tokens, cache_read_input_tokens) is
    the caller's arithmetic. The two counts are given together or not at all, and only a failed call may have none: it
    keeps its bound as its count. Refused: a call with no reservation, or one already settled."""
    if outcome not in ps.CALL_OUTCOMES:
        raise store.Refused(f"a call's outcome is one of {', '.join(ps.CALL_OUTCOMES)}")
    if (input_tokens is None) != (output_tokens is None):
        raise store.Refused("the two token counts are given together or not at all")
    if input_tokens is None:
        if outcome != "failed":
            raise store.Refused("only a failed call settles with no token counts (spec 1.1)")
    else:
        check_whole(input_tokens, "input_tokens", 0)
        check_whole(output_tokens, "output_tokens", 0)
    row = {"row_kind": "settlement", "call_id": check_text(call_id, "the call's id"),
           "ended_at": utc_stamp(ended_at, "the call's end"), "outcome": outcome,
           "input_tokens": input_tokens, "output_tokens": output_tokens}
    with _ledger(root) as engine, begin(engine, "the settlement") as conn:
        conn.execute(ps.inferred_calls.insert().values(**row))
