"""
THE FIRST PROVIDER PLUG: THE CLAUDE API (lane inferred-layer, PR 2; ARCHITECT 2026-11-13, addendum 376 item 1(a);
2026-12-03, addendum 634 items 2(g), 2(h), 2(l) and 2(m); docs/specs/inferred-layer.md sections 1.1, 3.3 and 6). One
POST, one answer, read into a Reply. request.py builds what is sent and reads what the answer says; the caller reserves
the call before and settles it after.

- A PLUG (375 item 2(j): "EVERY PART IS A PLUG."). Each provider's module gives NAME, VERSION, API_VERSION, body(),
  read_key() and send(). VERSION is kept by hand and goes up when the same input gives another body, or when the same
  answer gives another Reply: it is a part of the builder's version, and so of the lineage (634 item 2(m)).
- NO TOOLS (634 item 2(g)): "The provider's own search and fetch tools stay off." The body carries five keys and no
  others: no tool, no cache_control, no sampling setting, no metadata, no stream, no other model to fall back to.
- ONE ATTEMPT. 634 item 2(l) rules "the token reservation with no retry", so one reservation covers one request. It is
  sent with `requests`, which hands over the exact bytes that were hashed. Nothing here sends twice, no redirect is
  followed, and the session takes no setting of the machine's own (trust_env off), so no ~/.netrc entry takes the
  place of our header, no proxy variable sends the call another way and no CA variable changes who is trusted.
- THE KEY (634 item 2(h)) "lives in NO file the other units can read: one root-only file (root:root, 0600), put there
  by the operator's own hand through a hidden prompt of my block, passed by systemd's LoadCredential to the sp-inferred
  instances and to the bench's by-hand run alone." So it is read from $CREDENTIALS_DIRECTORY/anthropic-api-key and from
  nowhere else: the name ANTHROPIC_API_KEY in an environment, a .env or a host.env is not looked at. It is in no
  message, no repr and no Reply; an error of the HTTP library is told by its class name alone.
- WHAT IS BILLED IS NOT GUESSED (spec 1.1). An answer with the provider's own counts carries them, whatever became of
  it. "A call that ends without a provider usage block" carries none, and its reservation keeps its bound, "because
  tokens may have been billed."
"""
from __future__ import annotations

import json
import os
import re
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import requests

from src.private import store
from src.private.writer import MAX_WHOLE

NAME = "claude"
VERSION = 1
API_VERSION = "2026-10-21"

URL = "https://api.anthropic.com/v1/messages"
# The credential's id, which is its file's name in the unit's $CREDENTIALS_DIRECTORY: LoadCredential=<this>:<the file>.
CREDENTIAL = "anthropic-api-key"

CONNECT_S = 10
READ_S = 180                                       # the answer comes whole, after the model has done with it
MAX_ANSWER_BYTES = 4_000_000

MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,99}")              # fullmatch
REQUEST_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")                  # fullmatch

# The provider's documented words. A word that is on neither list is never repeated: it is the answer's own text.
ERROR_TYPES = ("invalid_request_error", "authentication_error", "billing_error", "permission_error", "not_found_error",
               "conflict_error", "request_too_large", "rate_limit_error", "api_error", "timeout_error",
               "overloaded_error")
STOP_REASONS = ("end_turn", "max_tokens", "stop_sequence", "tool_use", "pause_turn", "refusal",
                "model_context_window_exceeded", "schema_enforcement_failed")


# ---------------------------------------------------------------------------
# The key
# ---------------------------------------------------------------------------

class Key:
    """The key's value, which prints as "[key]" however it is shown. header() is the one way out."""
    __slots__ = ("_value",)

    def __init__(self, value: str):
        self._value = value

    def __repr__(self) -> str:
        return "[key]"

    __str__ = __repr__

    def header(self) -> str:
        return f"Bearer {self._value}"


def _credential(path: Path) -> tuple[Key | None, str | None]:
    """(the key, None), or (None, what is wrong with its file). It raises nothing itself, so that no frame of a
    traceback holds the value."""
    try:
        value = path.read_bytes().removesuffix(b"\n")                  # the one line's own end
    except FileNotFoundError:
        return None, "there is no such file"
    except OSError as e:
        return None, f"it cannot be read ({type(e).__name__})"
    if not value:
        return None, "it is empty"
    if b"\n" in value:
        return None, "it holds more than one line"
    if not all(0x21 <= c <= 0x7E for c in value):
        return None, "it holds a character outside visible ASCII"
    return Key(value.decode("ascii")), None


def read_key(environ=None) -> Key:
    """The key, from the credential systemd hands this unit and from nowhere else. Refused, saying which part failed
    and never what was read."""
    folder = (os.environ if environ is None else environ).get("CREDENTIALS_DIRECTORY")
    if not folder:
        raise store.Refused("CREDENTIALS_DIRECTORY is unset: the provider's key comes only from a systemd credential "
                            "(634 item 2(h)), so nothing is sent without one")
    key, why = _credential(Path(folder) / CREDENTIAL)
    if key is None:
        raise store.Refused(f"the credential {CREDENTIAL!r} is refused: {why} (634 item 2(h)); nothing is sent")
    return key


# ---------------------------------------------------------------------------
# The request
# ---------------------------------------------------------------------------

def body(system: str, user: str, schema: dict, max_tokens: int, effort: str, model: str) -> bytes:
    """What is sent, byte for byte: one user turn, the answer held to `schema` by the provider's structured output.
    The keys stand in the order written here, and the schema's in its own, which is the order the answer is written in;
    no spaces: the same input always gives the same bytes. The model has no default here or anywhere; one that is not a
    plain model name is Refused."""
    if not isinstance(model, str) or not MODEL_RE.fullmatch(model):
        raise store.Refused("the model must be named, in letters, digits, '.' and '-'")
    return json.dumps({"model": model, "max_tokens": max_tokens, "system": system,
                       "messages": [{"role": "user", "content": user}],
                       "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}}},
                      separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


# ---------------------------------------------------------------------------
# The answer
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Reply:
    """What came back. `outcome` is None where there is a text to read (request.read_answer reads it), else "refused"
    (the provider's own refusal, with its counts) or "failed", the ledger's two words. `cause` says why, in our words
    and the provider's documented ones. The two counts are set together or not at all; `input_tokens` is the whole
    input, the sum of the provider's three input fields (spec 1.1)."""
    outcome: str | None
    cause: str | None
    text: str | None = field(default=None, repr=False)                 # the model's words may hold a goalie's name
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None                                 # a part of output_tokens; None where not said
    model: str | None = None                                           # the model that served, as the answer names it
    stop_reason: str | None = None
    request_id: str | None = None


def _whole(v) -> bool:
    return type(v) is int and v >= 0


def _counts(usage) -> dict | None:
    """The answer's counts, or None where it has no usage block or one of the counts is not a whole number that the
    ledger can hold. A cache field that is null or left out is 0: none is asked for."""
    if not isinstance(usage, dict):
        return None
    fields = [usage.get("input_tokens")]
    fields += [0 if usage.get(k) is None else usage[k]
               for k in ("cache_creation_input_tokens", "cache_read_input_tokens")]
    out = usage.get("output_tokens")
    if not _whole(out) or not all(_whole(v) for v in fields) or max(out, sum(fields)) > MAX_WHOLE:
        return None
    details = usage.get("output_tokens_details")
    thinking = details.get("thinking_tokens") if isinstance(details, dict) else None
    return {"input_tokens": sum(fields), "output_tokens": out,
            "thinking_tokens": thinking if _whole(thinking) else None}


def _object(raw: bytes) -> dict | None:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def _http_cause(status: int, raw: bytes | None) -> str:
    """The status, and the error's type where it is a documented word. Never the message, which may quote the input."""
    if 300 <= status < 400:
        return f"HTTP {status}, a redirect that was not followed"
    error = (_object(raw or b"") or {}).get("error")
    word = error.get("type") if isinstance(error, dict) else None
    return f"HTTP {status} {word}" if word in ERROR_TYPES else f"HTTP {status}"


def _text(content) -> tuple[str | None, str | None]:
    """(the answer's one text, None) or (None, why there is none). Thinking blocks are not read."""
    content = content if isinstance(content, list) else []
    blocks = [b for b in content if isinstance(b, dict) and b.get("type") == "text"]
    if len(blocks) > 1:
        return None, "more than one text block"
    text = blocks[0].get("text") if blocks else None
    return (text, None) if isinstance(text, str) else (None, "no text block")


def _reply(status: int, raw: bytes | None, request_id: str | None, model: str) -> Reply:
    if status != 200:
        return Reply("failed", _http_cause(status, raw), request_id=request_id)
    if raw is None:
        return Reply("failed", f"an answer over {MAX_ANSWER_BYTES} bytes", request_id=request_id)
    message = _object(raw)
    if message is None:
        return Reply("failed", "the answer is not a JSON object", request_id=request_id)
    counts = _counts(message.get("usage"))
    if counts is None:
        return Reply("failed", "no usage block with whole counts", request_id=request_id)
    served, stop = message.get("model"), message.get("stop_reason")
    known = {**counts, "request_id": request_id, "stop_reason": stop if stop in STOP_REASONS else None,
             "model": served if isinstance(served, str) and MODEL_RE.fullmatch(served) else None}
    if served != model:                            # the lineage names the model asked for (634 item 4(c))
        return Reply("failed", "served by another model than the one asked for", **known)
    if stop == "refusal":
        return Reply("refused", "the provider's refusal", **known)
    if stop != "end_turn":
        return Reply("failed", f"stopped: {known['stop_reason'] or 'a reason that is not documented'}", **known)
    text, why = _text(message.get("content"))
    return Reply(None if why is None else "failed", why, text=text, **known)


def _read(response) -> bytes | None:
    """The answer's bytes, or None where there are more than MAX_ANSWER_BYTES: the rest is not read."""
    raw = bytearray()
    for chunk in response.iter_content(65536):
        raw += chunk
        if len(raw) > MAX_ANSWER_BYTES:
            return None
    return bytes(raw)


def send(body: bytes, key: Key, model: str, post=None) -> Reply:
    """Send `body` once and read what comes back. No HTTP error, timeout or broken answer is raised: each is a Reply.
    `model` is the one the body asks for; an answer that names another is failed.

    `post` stands in for requests.Session().post in a test: it is called once, with the same arguments, and returns a
    requests.Response (status_code, headers, iter_content and close are used)."""
    headers = {"Authorization": key.header(), "anthropic-version": API_VERSION, "content-type": "application/json"}
    session = None
    if post is None:
        session = requests.Session()
        session.trust_env = False
        # Even with allow_redirects off, requests reads a redirect's whole body, past any limit, and builds the next
        # request from its address. It is told of none: _reply sees the status.
        session.get_redirect_target = lambda response: None
        post = session.post
    status = request_id = None
    try:
        with closing(post(URL, data=body, headers=headers, timeout=(CONNECT_S, READ_S), allow_redirects=False,
                          stream=True)) as response:
            status = response.status_code
            rid = response.headers.get("request-id")
            request_id = rid if isinstance(rid, str) and REQUEST_ID_RE.fullmatch(rid) else None
            raw = _read(response)
    except Exception as e:                         # its text may hold the headers or the body: its class name only
        got = "no answer" if status is None else f"HTTP {status}, an answer not read to its end"
        return Reply("failed", f"{got} ({type(e).__name__})", request_id=request_id)
    finally:
        if session is not None:
            session.close()
    return _reply(status, raw, request_id, model)
