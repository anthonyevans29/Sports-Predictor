"""
THE REQUEST BUILDER AND THE ANSWER'S READER, whatever the provider (lane inferred-layer, PR 2; ARCHITECT 2026-12-03,
addendum 634 items 2(f), 2(g), 2(m) and 4(a) to 4(c); docs/specs/inferred-layer.md sections 3.3, 5 and 6). Pure but for
load_prompt, which reads one file of the repo. Nothing here fetches, sends or stores.

- THE PROMPT IS A FILE (376 item 3: "the prompt and its version as files in the repo"): a short header, a line "---",
  then the system text, which is sent whole. Its sha256 is over the whole file, header included, and is a part of the
  lineage (634 item 4(c)): any change to the file is a new lineage.
- WHAT A CALL IS HANDED IS THE GAME AND THE PAGES' TEXT, and the two dataclasses can carry nothing else: no page
  address, no pool, no price, and no projected starter (634 item 2(f) keeps "the landing projection kept out of the
  model's inputs"). A page is one JSON string of the user's turn, so nothing in it can close it. A page that showed no
  time is handed over with null and never refused: user_message() is the one place of that default.
- THE BUILDER'S VERSION. 634 item 2(m): "each call's manifest records the sha256 of the whole serialised request body
  and the request builder's version, and that version is part of the lineage. A change to the system text, the schema or
  the builder starts a new lineage." builder_version() hashes the schema, the user's turn on one fixed input and the
  plug's versions, and carries the trim's own version, so a change to any of them changes it by itself.
- THE BOUND (spec 6): "the UTF-8 byte length of the whole serialised request body (the system text, the messages and
  any output schema), plus a fixed per-call overhead that the prompt file names", plus max_tokens.
- THE ANSWER IS CHECKED AGAIN. read_answer() asks for the schema's exact shape and for what no schema holds the
  provider to: one answer for each side. A cause is one of BAD_ANSWER_CAUSES and never a word of the answer (375 item
  1(ii)). What a claim needs to be stored, evidence and a confidence from 0 to 1 among it, is the writer's rule and is
  counted there, claim by claim.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from src.private import inferred_text, provider_claude, store
from src.private.register import utc_stamp
from src.private.writer import SIDES, ClaimIn, check_text

# The provider plugs by name (375 item 2(j)). provider_claude.py's docstring says what a plug is.
PROVIDERS = {provider_claude.NAME: provider_claude}

# The hand-kept number of the code below, which builder_version's hash does not see: it goes up when read_answer reads
# the same answer another way. tests/test_inferred_request.py's golden answer says when.
CODE_NUMBER = 1


# ---------------------------------------------------------------------------
# The prompt file
# ---------------------------------------------------------------------------

PROMPT_KEYS = ("version", "effort", "max_tokens", "overhead_tokens")
EFFORTS = ("low", "medium", "high")
_PROMPT_FILE_RE = re.compile(r"prompts(?:/[A-Za-z0-9_][A-Za-z0-9._-]*)+\.md")         # fullmatch
_VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}")                          # fullmatch
_WHOLE_RE = re.compile(r"[0-9]{1,9}")                                                 # fullmatch
_EFFORT_RE = re.compile("|".join(EFFORTS))                                            # fullmatch


@dataclass(frozen=True)
class Prompt:
    """A prompt file as read. `effort` is always said, because the provider's own default is not the same for every
    model, so two models compared on the bench would not be asked alike. `max_tokens` is the call's fixed output bound,
    thinking included. `overhead_tokens` covers what the provider adds that is not in our body (its own text for the
    output's form); the bench measures it."""
    file: str
    sha256: str
    version: str
    effort: str
    max_tokens: int
    overhead_tokens: int
    system: str = field(repr=False)


def _prompt_bytes(file, root: Path) -> bytes:
    if not isinstance(file, str) or not _PROMPT_FILE_RE.fullmatch(file):
        raise store.Refused(f"{file!r} is not a plain relative path of a .md file under prompts/")
    path = root
    for part in file.split("/"):
        path = path / part
        if path.is_symlink():
            raise store.Refused(f"the prompt {file} is reached by a symlink: a prompt is a real file of the repo")
    try:
        return path.read_bytes()
    except OSError as e:
        raise store.Refused(f"the prompt {file} cannot be read ({type(e).__name__})") from None


def load_prompt(file: str, root=None) -> Prompt:
    """The prompt at `file`, a path under the repo's prompts/ (`root` stands in for the repo in a test). Refused: any
    other path, a symlink on the way, a header key that is unknown, missing or repeated, a number that is not one, no
    system text, and a carriage return, which means the checkout changed the file and so its sha256."""
    raw = _prompt_bytes(file, store.REPO if root is None else Path(root))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise store.Refused(f"the prompt {file} is not UTF-8") from None
    if "\r" in text:
        raise store.Refused(f"the prompt {file} holds a carriage return: its line ends are not the repo's")
    header, line, system = text.partition("\n---\n")
    if not line:
        raise store.Refused(f"the prompt {file} has no line '---' between its header and its text")
    got = {}
    for n, entry in enumerate(header.split("\n"), start=1):
        key, colon, value = entry.partition(": ")
        if not colon or key not in PROMPT_KEYS:
            raise store.Refused(f"line {n} of the prompt {file} is not 'key: value' with one of the keys "
                                f"{', '.join(PROMPT_KEYS)}")
        if key in got:
            raise store.Refused(f"the prompt {file} gives {key} twice")
        form, called = {"version": (_VERSION_RE, "a plain version"),
                        "effort": (_EFFORT_RE, f"one of {', '.join(EFFORTS)}")}.get(key, (_WHOLE_RE, "a whole number"))
        if not form.fullmatch(value):
            raise store.Refused(f"the prompt {file}: {key} is not {called}")
        got[key] = value
    missing = [k for k in PROMPT_KEYS if k not in got]
    if missing:
        raise store.Refused(f"the prompt {file} gives no {', '.join(missing)}")
    if int(got["max_tokens"]) < 1:
        raise store.Refused(f"the prompt {file}: max_tokens is below 1")
    if not system.strip():
        raise store.Refused(f"the prompt {file} has no text after its header")
    return Prompt(file, hashlib.sha256(raw).hexdigest(), got["version"], got["effort"],
                  int(got["max_tokens"]), int(got["overhead_tokens"]), system)


# ---------------------------------------------------------------------------
# What a call is handed
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GameFacts:
    """The game: its two clubs' names, its start (UTC ISO) and its US Eastern date (a date or YYYY-MM-DD)."""
    home: str
    away: str
    start_utc: str
    date_et: str | date


@dataclass(frozen=True)
class PageText:
    """One page's trimmed text, and the time the page showed, or None where it showed none."""
    text: str = field(repr=False)
    shown_published_at: str | None


def _canonical(value) -> str:
    """Sorted keys, no spaces, and the letters as they are: an accent in a name is not made an escape."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def user_message(facts: GameFacts, pages) -> str:
    """The user's turn: one JSON object, the game and its pages numbered from 1 in the order given, which is the
    manifest's order. Refused: no page, a blank text, one that UTF-8 cannot hold, a time with no offset."""
    pages = tuple(pages)
    if not pages:
        raise store.Refused("a call with no page is not built: nothing would be read")
    game = {"home": check_text(facts.home, "the home club's name"),
            "away": check_text(facts.away, "the away club's name"),
            "start_utc": utc_stamp(facts.start_utc, "the game's start"),
            "date_us_eastern": inferred_text._day(facts.date_et).isoformat()}
    return _canonical({"game": game, "pages": [
        {"page": n, "text": check_text(p.text, f"page {n}'s text"),
         # The default for a page that showed no time (375 item 2(b); 691 item 4(f)): handed over, labelled by null.
         "shown_time": None if p.shown_published_at is None else utc_stamp(p.shown_published_at, f"page {n}'s time")}
        for n, p in enumerate(pages, start=1)]})


# ---------------------------------------------------------------------------
# The answer's form
# ---------------------------------------------------------------------------

STATUSES = ("stated", "likely", "none")
_TEXT_OR_NULL = {"type": ["string", "null"]}


def _form(properties: dict) -> dict:
    """An object of exactly these keys, each one required, so that what a page does not say is said as null."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


# THE ORDER IS PART OF THE FORM: the provider writes an object's required keys in the schema's own order (its page on
# structured outputs, read 2026-12-22). So a side finds its evidence first, then names the goalie, then says how plainly
# the pages put it, and gives its confidence last, when there is something to be confident about.
# The provider takes no bound on a number, so none is written here: the writer holds a confidence to 0 to 1, and
# read_answer holds the list to one object for each side.
ANSWER_SCHEMA = _form({"sides": {"type": "array", "items": _form({
    "side": {"type": "string", "enum": list(SIDES)},
    "evidence": {"type": "array", "items": _form({"page": {"type": "integer"}, "shown_time": _TEXT_OR_NULL})},
    "name_as_printed": _TEXT_OR_NULL,
    "name_initial_surname": _TEXT_OR_NULL,
    "status": {"type": "string", "enum": list(STATUSES)},
    "confidence": {"type": "number"}})}})


# ---------------------------------------------------------------------------
# The builder and its version
# ---------------------------------------------------------------------------

# The one fixed input whose user's turn is hashed into the version: two pages, one that showed no time.
_GOLDEN = (GameFacts("Home Club", "Away Club", "2026-01-02T00:30:00Z", "2026-01-01"),
           (PageText('First paragraph.\n\nSecond "paragraph".', "2026-01-01T15:00:00Z"),
            PageText("\u00c9t\u00e9.", None)))


def _plug(provider: str):
    plug = PROVIDERS.get(provider)
    if plug is None:
        raise store.Refused(f"no provider plug has that name; the plugs are {', '.join(sorted(PROVIDERS))}")
    return plug


def builder_version(provider: str) -> str:
    """"<CODE_NUMBER>.<12 hex of what a call is made of>+<the trim's own version>": a part of the lineage (634 item
    2(m)). It holds no "|", which separates a lineage's parts."""
    plug = _plug(provider)
    made_of = _canonical({"schema": json.dumps(ANSWER_SCHEMA), "user": user_message(*_GOLDEN),     # in its own order
                          "plug": [plug.NAME, plug.VERSION, plug.API_VERSION]})
    return f"{CODE_NUMBER}.{hashlib.sha256(made_of.encode('utf-8')).hexdigest()[:12]}+{inferred_text.text_version()}"


@dataclass(frozen=True)
class Request:
    """One call, ready to be reserved and sent. `body` is what is sent, byte for byte, and `sha256` is over it."""
    body: bytes = field(repr=False)
    sha256: str
    bound_tokens: int
    max_tokens: int
    model: str
    provider: str
    builder_version: str


def build(prompt: Prompt, facts: GameFacts, pages, model: str, provider: str) -> Request:
    """One call's request. Pure: the same input gives the same bytes. Neither the model nor the provider has a
    default: the one is a part of the lineage, the other of the builder's version, and no code here chooses them."""
    body = _plug(provider).body(prompt.system, user_message(facts, pages), ANSWER_SCHEMA, prompt.max_tokens,
                                prompt.effort, model)
    return Request(body, hashlib.sha256(body).hexdigest(), len(body) + prompt.overhead_tokens + prompt.max_tokens,
                   prompt.max_tokens, model, provider, builder_version(provider))


# ---------------------------------------------------------------------------
# The answer
# ---------------------------------------------------------------------------

NOT_JSON = "not JSON"
NOT_THE_SHAPE = "not the schema's shape"
SIDE_TWICE = "more than one object for a side"
SIDE_MISSING = "a side is missing"
BAD_ANSWER_CAUSES = (NOT_JSON, NOT_THE_SHAPE, SIDE_TWICE, SIDE_MISSING)


class BadAnswer(Exception):
    """An answer that cannot be read as claims. `cause` is one of BAD_ANSWER_CAUSES, and is all this holds. It is not a
    store.Refused: the call was made, and the caller settles it as failed with its counts."""

    def __init__(self, cause: str):
        super().__init__(cause)
        self.cause = cause


def _no_constant(_name):
    raise ValueError                               # Python reads NaN and Infinity; JSON has neither


def _parsed(text):
    """The answer's JSON; NOT_JSON where it is none. An object that gives one key twice is read as null, so that no
    choice between the two is made and the shape check turns it down."""
    try:
        return json.loads(text, parse_constant=_no_constant,
                          object_pairs_hook=lambda kv: dict(kv) if len(dict(kv)) == len(kv) else None)
    except (ValueError, TypeError, RecursionError):
        pass
    raise BadAnswer(NOT_JSON)                      # outside the except: the parser's error holds the whole text


def _fits(value, schema: dict) -> bool:
    """`value` has exactly the form `schema` asks for, by the few keywords ANSWER_SCHEMA uses. A bool is no number. An
    enum's word counts in any capitals: the provider holds an answer to the word, and on some models not to its case."""
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    if value is None:
        return "null" in kinds
    if "object" in kinds:
        return (isinstance(value, dict) and set(value) == set(schema["required"])
                and all(_fits(value[k], s) for k, s in schema["properties"].items()))
    if "array" in kinds:
        return isinstance(value, list) and all(_fits(v, schema["items"]) for v in value)
    if "string" in kinds:
        return isinstance(value, str) and _utf8(value) and value.lower() in schema.get("enum", (value.lower(),))
    return type(value) is int or (type(value) is float and "number" in kinds)


def _utf8(value: str) -> bool:
    """False for half of a surrogate pair, which a JSON escape can write and no text can hold."""
    return not any(0xD800 <= ord(c) <= 0xDFFF for c in value)


def read_answer(text: str, provider_ids: dict, external_ids: dict | None) -> tuple[ClaimIn, ...]:
    """The two sides' answers as claims, home first, for writer.write_claims to judge one by one. The game's ids come
    from the caller, never from the answer. A side with status "none" is a claim with no evidence, whatever else its
    object holds, so the writer counts it under "no evidence" (375 item 2(g): "no evidence, no row"). Raises
    BadAnswer."""
    answer = _parsed(text)
    if not _fits(answer, ANSWER_SCHEMA):
        raise BadAnswer(NOT_THE_SHAPE)
    answers = [{**s, "side": s["side"].lower(), "status": s["status"].lower()} for s in answer["sides"]]
    given = Counter(s["side"] for s in answers)
    if any(n > 1 for n in given.values()):
        raise BadAnswer(SIDE_TWICE)
    if len(given) < len(SIDES):
        raise BadAnswer(SIDE_MISSING)
    sides = {s["side"]: s for s in answers}
    return tuple(ClaimIn(
        side=side, status_word=s["status"], name_printed=s["name_as_printed"], name_short=s["name_initial_surname"],
        confidence=s["confidence"],
        evidence=[] if s["status"] == "none" else [{"position": e["page"], "shown_published_at": e["shown_time"]}
                                                   for e in s["evidence"]],
        provider_ids=provider_ids, external_ids=external_ids) for side, s in ((k, sides[k]) for k in SIDES))
