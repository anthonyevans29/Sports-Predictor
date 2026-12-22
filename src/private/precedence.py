"""
WHICH ROW ANSWERS A QUESTION, BY KIND AND TIER (lane inferred-layer, PR 2; ARCHITECT 2026-11-13, addendum 375 item 2(a);
2026-12-03, addendum 634 item 2(l); docs/specs/inferred-layer.md section 3.4). Pure: rows in, one answer out. Nothing is
read, written or changed, and nothing in PR 2 calls it yet.

- THE RULE, 375 item 2(a): "where an API fact exists for the same question the API fact is used and the inferred row
  stays as the record to be scored." Spec 3.4: "Every reader (the graph, a page, any future input) selects by kind AND
  tier." The question is one element of one game and side. An api fact wins whatever the inferred row says and however
  sure it is, and the inferred rows come back beside it, whole.
- A CONTEXT NOTE IS NEVER SELECTED: 375 item 2(c) has it "never scored, never a model input".

THE ROW SHAPE: plain dicts under the store's own column names. Each row needs `tier`, `kind`, `side` ("home" or "away"),
`fetched_at` (UTC ISO), and the game's id in `provider_ids` or `external_ids`, each an object or the JSON text the store
keeps. An inferred_assertions row is that as stored, and `element` and `call_id` are read from it too. An api row is put
together by its caller: tier "api", with the side the record keeps in `attrs` and the fetch time of its observation. A
row that could answer the question and lacks one of these is Refused: passed over in silence, an api fact with no side
would lose to an inferred row.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from src.private import schema as ps
from src.private import store
from src.private.register import utc_stamp
from src.private.writer import KIND as INFERRED_KIND
from src.private.writer import SIDES

# For each element, the api kinds that answer its question, the strongest first: who started, who is confirmed to start,
# who is projected to. A test holds them to schema.py's copy of the kinds.
API_KINDS = {"nhl_starting_goalie": ("eventual_starter", "confirmed_starter", "projected_starter")}
KINDS_OF_TIER = {"api": ps.API_KINDS, "inferred": ps.INFERRED_KINDS}


@dataclass(frozen=True)
class Selected:
    """The row that answers a question. `row` and `also_inferred` are the rows as handed, out of the repr: they hold a
    goalie's name."""
    tier: str                                          # the row's own: "api" or "inferred"
    row: dict = field(repr=False)
    also_inferred: tuple = field(repr=False)           # every other inferred row of the question, the latest first


def _object(value) -> dict:
    """provider_ids or external_ids as an object, from the JSON text the store keeps or as handed. None gives none."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise store.Refused("a row's ids are not JSON") from None
    if value is not None and not isinstance(value, dict):
        raise store.Refused("a row's ids are not an object of ids")
    return value or {}


def _answers(row, provider: str, game_id: str, side: str) -> bool:
    """Whether a row of a kind that answers the question is of this game and side."""
    if row.get("side") not in SIDES:
        raise store.Refused("a row that could answer the question names no side, home or away")
    held = [_object(row.get(column)).get(provider) for column in ("provider_ids", "external_ids")]
    ids = {str(i).strip() for i in held if i is not None} - {""}
    if len(ids) != 1:
        raise store.Refused(f"a row that could answer the question holds {'no' if not ids else 'more than one'} "
                            f"{provider} id, so its game is unknown")
    return row["side"] == side and ids == {game_id}


def _fetched(row) -> str:
    return utc_stamp(row.get("fetched_at"), "a row's fetch time")


def select(element: str, game_key: str, side: str, api_rows, inferred_rows) -> Selected | None:
    """The one row that answers `element` for this game ("<provider>:<id>") and side, or None where no row does.

    An api row of one of the element's API_KINDS is taken before any inferred row: the strongest kind that is there, and
    of that kind the latest fetched. Two of that kind and fetch time are Refused, never chosen between: a side that used
    two goalies has two eventual_starter rows, and neither is known to be the starter. With no api row, the inferred
    rows of kind inferred_starter are read, and the latest by fetched_at is taken (the call_id orders two of the same
    second). Refused too: a row in the wrong list, or whose tier and kind disagree, whatever its question."""
    if element not in API_KINDS:
        raise store.Refused("no api kind is written for this element, so its precedence is unknown")
    provider, _, game_id = game_key.partition(":")
    if not provider or not game_id or side not in SIDES:
        raise store.Refused("a question is one game, as provider:id, and one side, home or away")
    api_rows, inferred_rows = tuple(api_rows), tuple(inferred_rows)
    for tier, rows in (("api", api_rows), ("inferred", inferred_rows)):
        if any(r.get("tier") != tier or r.get("kind") not in KINDS_OF_TIER[tier] for r in rows):
            raise store.Refused(f"a row handed as tier {tier} is not of that tier, or its kind is not one of that "
                                "tier's (spec 3.4)")
    inferred = sorted((r for r in inferred_rows if r["kind"] == INFERRED_KIND and r.get("element") == element
                       and _answers(r, provider, game_id, side)),
                      key=lambda r: (_fetched(r), str(r.get("call_id"))), reverse=True)
    api = [r for r in api_rows if r["kind"] in API_KINDS[element] and _answers(r, provider, game_id, side)]
    if api:
        kind = next(k for k in API_KINDS[element] if any(r["kind"] == k for r in api))
        latest = max(_fetched(r) for r in api if r["kind"] == kind)
        best = [r for r in api if r["kind"] == kind and _fetched(r) == latest]
        if len(best) > 1:
            raise store.Refused(f"{len(best)} {kind} rows of one fetch time answer this question: none is chosen")
        return Selected("api", best[0], tuple(inferred))
    return Selected("inferred", inferred[0], tuple(inferred[1:])) if inferred else None
