"""
THE WRITERS OF A DOMAIN'S STORE (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items 2(b), 2(m), 4(a)
and 4(c); docs/specs/inferred-layer.md sections 1.1, 1.2 and 7.4): the raw page's payload, a call's observations with
its manifest, and the claims of its answer. The calls ledger's writer is ledger.py. Nothing here fetches or calls.

- THE CALLER HOLDS THE DOMAIN's LOCK. Every caller holds store.source_lock(source) for its whole run and has called
  store.require_store(source) after taking it (spec 4). Nothing here takes that lock, and nothing here makes a store
  or a source's folder.
- THE WRITE ORDER (spec 1.1): "a call's observations and its manifest are committed to the domain's store BEFORE its
  reservation row (§6) and before the request is sent." So write_manifest is what ledger.reserve() is handed as its
  before(), and a call its cap refuses leaves no manifest.
- THE EVIDENCE RULE (spec 1.1): "every evidence link of a claim must resolve to an observation in that call's own
  manifest, and so to the call's own domain. The writer refuses a claim that cites anything else and counts the refusal
  by cause, with a test." The database does not enforce it; write_claims does, by check_claims, which is pure and
  public: the bench judges an answer by the same rule with no store. The answer cites a POSITION of its own manifest,
  and what is stored is the observation's id with the url and the shown time of the STORED row, never the answer's own
  words for either.
- NO PROJECTED ROW (634 item 4(a)): "The reader writes no projected row: it has no declared rule, and no evidence means
  no row (2(g))." The store's vocabulary keeps the word, so the refusal is the writer's.
- NOTHING OF A PAGE OR A NAME IN A MESSAGE (375 item 1(ii)). A refusal names the field, the position or the cause.
  begin() turns a database error into store.Refused without its bound values, which SQLAlchemy would print.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from src.private import register, store
from src.private import schema as ps

TIER = "inferred"
KIND = "inferred_starter"
SIDES = ("home", "away")
# 634 item 4(a): "THE STATUS WORDS OF THE PILOT: likely and stated."
PILOT_STATUS_WORDS = ("likely", "stated")
# Why a claim is refused, in the order they are tried: a claim is counted once, under the first that applies.
CAUSES = ("no evidence", "evidence outside the call", "projected", "status word", "side", "two answers for one side",
          "no name", "confidence", "shown time differs")

SUFFIX_RE = re.compile(r"(\.[a-z0-9]+)+")              # fullmatch
SHA256_RE = re.compile(r"[0-9a-f]{64}")                # fullmatch
MAX_WHOLE = 2**63 - 1                                  # the widest whole number SQLite holds


# ---------------------------------------------------------------------------
# The checks the writer and the ledger share
# ---------------------------------------------------------------------------

@contextmanager
def begin(engine, what: str):
    """One transaction on a private store: committed whole, or rolled back whole. A database error is Refused with
    SQLite's own words, which name a table, a column, a constraint or a trigger's fixed text and never a bound value;
    SQLAlchemy's message would print the row (a page's text, a goalie's name)."""
    try:
        with engine.begin() as conn:
            yield conn
    except SQLAlchemyError as e:
        why = f"{type(e.orig).__name__}: {e.orig}" if isinstance(e, DBAPIError) else type(e).__name__
        raise store.Refused(f"{what} was not written, nor any part of it ({why})") from None


def check_text(value, what: str) -> str:
    """A text that is not blank and that UTF-8 can hold; the message names `what`, never the text."""
    if not isinstance(value, str) or not value.strip():
        raise store.Refused(f"{what} is missing")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:                         # its own repr holds the whole text
        raise store.Refused(f"{what} is not a text that UTF-8 can hold") from None
    return value


def check_sha256(value, what: str) -> str:
    """64 lowercase hex digits. A caller that hands the text in place of its hash is refused here."""
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise store.Refused(f"{what} is not a sha256 (64 lowercase hex digits)")
    return value


def check_whole(value, what: str, least: int) -> int:
    """A whole number of `least` or more that SQLite can hold; a bool is not a number."""
    if type(value) is not int or not least <= value <= MAX_WHOLE:
        raise store.Refused(f"{what} is not a whole number from {least} to {MAX_WHOLE}")
    return value


def canonical(value) -> str:
    """The one JSON form of a stored value: sorted keys, no spaces, ASCII escapes. Refused where JSON has none (NaN,
    an object that is not data)."""
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError) as e:
        raise store.Refused(f"a value given to be stored has no JSON form ({type(e).__name__})") from None


# ---------------------------------------------------------------------------
# The lineage
# ---------------------------------------------------------------------------

def lineage(element: str, source: str, model: str, prompt_sha256: str, builder_version: str) -> str:
    """634 item 4(c): "A lineage is the element, the domain, the provider's model, the prompt's sha256 and the builder's
    version." The five parts in that order, joined by "|", each whole. A part that is empty or holds "|" is Refused, so
    two lineages can never read the same."""
    parts = (("the element", element), ("the domain", source), ("the model", model),
             ("the prompt's sha256", prompt_sha256), ("the builder's version", builder_version))
    for what, part in parts:
        if "|" in check_text(part, f"the lineage: {what}"):
            raise store.Refused(f"the lineage: {what} holds '|', which separates its parts")
    return "|".join(part for _what, part in parts)


_lineage = lineage                                     # for write_claims, whose own argument is named lineage


# ---------------------------------------------------------------------------
# The payload: the raw page, once per run
# ---------------------------------------------------------------------------

def _same_or_refuse(target: Path, body: bytes, rel: str) -> None:
    if target.is_symlink() or not target.is_file() or target.read_bytes() != body:
        raise store.Refused(f"{rel} is already there and is not these bytes: a payload is never written over")


def write_payload(source: str, root, day, body: bytes, suffix: str) -> tuple[str, str]:
    """Keep one raw page at <source>/payloads/<day>/<sha256><suffix> (file 0600, the day's folder 0700) and return
    (its path relative to SP_PRIVATE_DIR, its sha256). Written whole to a temporary file beside it, then linked into
    place, which fails where the name exists: a reader never sees half a page and nothing is written over. The same
    bytes already there are used again; anything else under that name is Refused."""
    if not isinstance(body, bytes):
        raise store.Refused("a payload is the page's raw bytes")
    if not isinstance(suffix, str) or not SUFFIX_RE.fullmatch(suffix):
        raise store.Refused("a payload's suffix is a dot and lowercase letters or digits, such as .html")
    sha = hashlib.sha256(body).hexdigest()
    rel = store.payload_path(source, day, sha + suffix)
    target = store.payload_file(rel, source, root)
    folder = target.parent
    if folder.is_symlink():
        raise store.Refused(f"the payloads folder of {rel.split('/')[2]} is a symlink: a day's folder is a real folder")
    try:
        folder.mkdir(mode=store.FOLDER_MODE, exist_ok=True)     # the day's folder alone: payloads/ is private-init's
        os.chmod(folder, store.FOLDER_MODE)
        if os.path.lexists(target):
            _same_or_refuse(target, body, rel)
        else:
            _place(target, body, rel)
        _fsync_folder(folder)                          # the file's name and the day's folder must outlive a crash of
        _fsync_folder(folder.parent)                   # the machine, one found already there too: a row will cite it
    except OSError as e:
        raise store.Refused(f"the payload {rel} cannot be kept ({type(e).__name__}: {e.strerror})") from None
    return rel, sha


def _place(target: Path, body: bytes, rel: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".", suffix=".partial", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(f.fileno(), store.STORE_MODE)
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, target)
        except FileExistsError:
            _same_or_refuse(target, body, rel)
    finally:
        os.unlink(tmp)


def _fsync_folder(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------
# The manifest: exactly what a call is handed, in order
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ObservationIn:
    """One text handed to a call: a page trimmed for one game."""
    text: str = field(repr=False)
    page_url: str
    page_sha256: str
    payload_path: str
    trim_version: str
    fetched_at: str
    shown_published_at: str | None                     # None: the page showed none that its rule could read (law 4)
    shown_time_rule: str | None


@dataclass(frozen=True)
class FactsIn:
    """The facts handed to a call beside the pages, and what its request was built with."""
    home_provider_id: str
    away_provider_id: str
    start_time: str
    max_tokens: int
    request_body_sha256: str
    builder_version: str


def _store_source(conn) -> str:
    """The source whose store this is, from its own identity row. Refused unless it is an inferred domain's store."""
    row = conn.execute(select(ps.private_store.c.source, ps.private_store.c.store_type)).first()
    if row is None or row.store_type != "inferred":
        raise store.Refused("this is not an inferred domain's store")
    return row.source


def _observation_row(o: ObservationIn, n: int, source: str) -> dict:
    what = f"observation {n}"
    text = check_text(o.text, f"{what}'s text")
    page_sha = check_sha256(o.page_sha256, f"{what}'s page_sha256")
    path = check_text(o.payload_path, f"{what}'s payload path")
    why = store.payload_path_refusal(path, source)     # spec 1.2: under <source>/payloads/ only
    if why:
        raise store.Refused(f"{what}: {why}")
    if path.split("/")[-1].partition(".")[0] != page_sha:          # write_payload names the file by its page's hash
        raise store.Refused(f"{what}: its payload is not the page its page_sha256 names")
    shown = o.shown_published_at
    if shown is not None:
        shown = register.utc_stamp(shown, f"{what}'s shown time")
    if shown is not None or o.shown_time_rule is not None:
        check_text(o.shown_time_rule, f"the rule that read {what}'s shown time")
    return {"tier": TIER, "text": text, "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "page_url": check_text(o.page_url, f"{what}'s page address"),
            "page_sha256": page_sha, "payload_path": path,
            "trim_version": check_text(o.trim_version, f"{what}'s trim version"),
            "fetched_at": register.utc_stamp(o.fetched_at, f"{what}'s fetch time"),
            "shown_published_at": shown, "shown_time_rule": o.shown_time_rule}


def write_manifest(engine, call_id: str, observations, facts: FactsIn) -> tuple[int, ...]:
    """In ONE transaction: every observation's row, then the call's manifest, which is one row per observation in the
    order given (positions from 1) and the one facts row (spec 1.1; 634 item 2(m)). Returns the observations' ids in
    that order. Refused, with nothing written: no observation, a missing or malformed value, a payload outside this
    source's own payloads/, or a call that already has its manifest."""
    check_text(call_id, "the call's id")
    observations = tuple(observations)
    if not observations:
        raise store.Refused("a call with no observation is not written: nothing would be handed to it")
    facts_row = {"tier": TIER, "call_id": call_id, "row_kind": "facts",
                 "home_provider_id": check_text(facts.home_provider_id, "the home club's provider id"),
                 "away_provider_id": check_text(facts.away_provider_id, "the away club's provider id"),
                 "start_time": check_text(facts.start_time, "the start time as handed"),
                 "max_tokens": check_whole(facts.max_tokens, "max_tokens", 1),
                 "request_body_sha256": check_sha256(facts.request_body_sha256, "request_body_sha256"),
                 "builder_version": check_text(facts.builder_version, "the builder's version")}
    ids = []
    with begin(engine, "the call's manifest") as conn:
        source = _store_source(conn)
        for n, o in enumerate(observations, start=1):
            row = _observation_row(o, n, source)
            obs_id = conn.execute(ps.inferred_observations.insert().values(**row)).inserted_primary_key[0]
            conn.execute(ps.inferred_call_inputs.insert().values(
                tier=TIER, call_id=call_id, row_kind="observation", position=n, observation_id=obs_id,
                observation_sha256=row["text_sha256"]))
            ids.append(obs_id)
        conn.execute(ps.inferred_call_inputs.insert().values(**facts_row))
    return tuple(ids)


# ---------------------------------------------------------------------------
# The claims
# ---------------------------------------------------------------------------

@dataclass(frozen=True, repr=False)                    # an answer's every field may hold a name or a page's words
class ClaimIn:
    """One side's answer. `evidence` is a list of {"position": int, "shown_published_at": iso or None}: the position of
    the observation in this call's own manifest, and the time the answer says its page showed."""
    side: str
    status_word: str
    name_printed: str
    name_short: str | None
    confidence: float
    evidence: list
    provider_ids: dict                                 # the game's ids, from the caller, never from the answer
    external_ids: dict | None


@dataclass(frozen=True)
class ClaimResult:
    written: int
    refused: Counter                                   # by cause, one of CAUSES per refused claim


def shown_time_differs(answered, stored: str | None) -> bool:
    """THE ONE RULE on a claim's shown time (put to the architect as this PR's default; his answer changes this function
    alone). Where the answer gives a time, it must be the one stored from the page, so it differs where the page showed
    none. Where the answer gives none, nothing differs: the claim keeps the page's stored time, null if none was."""
    if answered is None:
        return False
    if stored is None:
        return True
    try:
        return register.utc_stamp(answered, "the answer's time") != register.utc_stamp(stored, "the page's time")
    except store.Refused:                              # an answer that is no time at all is not the page's time
        return True


def _refusal(claim: ClaimIn, manifest: dict, answers: Counter) -> str | None:
    """The first of CAUSES that applies to this claim, or None. `manifest` is check_claims' own; `answers` counts the
    answer's claims by side, refused ones among them."""
    links = claim.evidence
    if not isinstance(links, (list, tuple)) or not links:
        return "no evidence"                           # 375 item 2(g): "no evidence, no row"
    if not all(isinstance(k, dict) and type(k.get("position")) is int and k["position"] in manifest for k in links):
        return "evidence outside the call"
    if claim.status_word == "projected":
        return "projected"
    if claim.status_word not in PILOT_STATUS_WORDS:
        return "status word"
    if claim.side not in SIDES:
        return "side"
    if answers[claim.side] > 1:
        return "two answers for one side"
    if not isinstance(claim.name_printed, str) or not claim.name_printed.strip():
        return "no name"
    if type(claim.confidence) not in (int, float) or not 0 <= claim.confidence <= 1:
        return "confidence"
    if any(shown_time_differs(k.get("shown_published_at"), manifest[k["position"]].shown_published_at) for k in links):
        return "shown time differs"
    return None


def check_claims(claims, manifest) -> tuple[list[tuple[ClaimIn, tuple]], Counter]:
    """THE EVIDENCE RULE and the other CAUSES, judged on ONE call's whole answer; it reads and writes nothing.

    `manifest` is {position: the page handed at it}, each page an object with .shown_published_at (UTC ISO, or None
    where the page showed none): a store's rows here, the pages of a bench call there. Returns the accepted claims in
    the answer's order, each with the pages it cites (each page once, in the order cited), and the refused ones counted
    by cause. Every claim is in exactly one of the two."""
    claims = tuple(claims)
    answers = Counter(c.side for c in claims if c.side in SIDES)
    accepted, refused = [], Counter()
    for c in claims:
        cause = _refusal(c, manifest, answers)
        if cause:
            refused[cause] += 1
        else:
            accepted.append((c, tuple(manifest[p] for p in dict.fromkeys(k["position"] for k in c.evidence))))
    return accepted, refused


def links_to_a_game(it) -> bool:
    """A row links to its game by provider ids alone (spec 1.3). `it` is a claim, or the game before its call is made
    (call.hand): its provider ids are an object with an id under every name, its external ids an object too, or None."""
    ids = it.provider_ids
    return (isinstance(ids, dict) and bool(ids) and all(v is not None and str(v).strip() for v in ids.values())
            and (it.external_ids is None or isinstance(it.external_ids, dict)))


def _call_manifest(conn, call_id: str) -> tuple[dict, str]:
    """({position: the observation's id, page_url and shown_published_at}, the builder's version) of one call. Refused
    where the call has no manifest here."""
    ci, ob = ps.inferred_call_inputs.c, ps.inferred_observations.c
    rows = conn.execute(select(ci.position, ob.id, ob.page_url, ob.shown_published_at)
                        .join_from(ps.inferred_call_inputs, ps.inferred_observations, ci.observation_id == ob.id)
                        .where(ci.call_id == call_id)).all()
    builder = conn.execute(select(ci.builder_version).where(ci.call_id == call_id, ci.row_kind == "facts")).scalar()
    if not rows or builder is None:
        raise store.Refused("this call has no manifest in this store, so no claim of it has evidence (spec 1.1)")
    return {r.position: r for r in rows}, builder


def write_claims(engine, call_id: str, claims, *, element: str, provider: str, model: str, prompt_file: str,
                 prompt_sha256: str, lineage: str, fetched_at: str, register_path=None) -> ClaimResult:
    """Store the claims of one call's answer, in ONE transaction, and count each refused one by its cause (CAUSES).

    Refused outright, with nothing written: an element the register does not carry with its sample and margin (spec
    7.4); a call with no manifest in this store; a call that already has claims (one call answers once, spec 3.2); a
    lineage that is not made of this call's own five parts; a claim with no provider ids of its game (spec 1.3)."""
    register.element(element, register_path)
    check_text(call_id, "the call's id")
    claims = tuple(claims)
    common = {"tier": TIER, "call_id": call_id, "kind": KIND, "element": element,
              "fetched_at": register.utc_stamp(fetched_at, "the claims' fetch time"),
              "provider": check_text(provider, "the provider"), "model": check_text(model, "the model"),
              "prompt_file": check_text(prompt_file, "the prompt's file"),
              "prompt_sha256": check_sha256(prompt_sha256, "prompt_sha256"), "lineage": lineage}
    if not all(links_to_a_game(c) for c in claims):
        raise store.Refused("a claim carries no provider ids, or ids that are not an object of ids: a row links to "
                            "its game by them alone (spec 1.3)")
    with begin(engine, "the call's claims") as conn:
        source = _store_source(conn)
        manifest, builder = _call_manifest(conn, call_id)
        if lineage != _lineage(element, source, model, prompt_sha256, builder):
            raise store.Refused("the lineage given is not this call's own: its element, its domain, its model, its "
                                "prompt's sha256 and its manifest's builder version (634 item 4(c))")
        a = ps.inferred_assertions
        if conn.execute(select(a.c.id).where(a.c.call_id == call_id).limit(1)).first():
            raise store.Refused("this call's claims are already written: one call answers once")
        accepted, refused = check_claims(claims, manifest)
        for c, cited in accepted:
            short = c.name_short if isinstance(c.name_short, str) and c.name_short.strip() else None
            conn.execute(a.insert().values(
                **common, status_word=c.status_word, side=c.side, confidence=float(c.confidence),
                provider_ids=canonical(c.provider_ids),
                external_ids=None if c.external_ids is None else canonical(c.external_ids),
                claim=canonical({"name_printed": c.name_printed, "name_short": short}),
                evidence=canonical([{"observation_id": o.id, "url": o.page_url,
                                     "shown_published_at": o.shown_published_at} for o in cited])))
    return ClaimResult(len(accepted), refused)
