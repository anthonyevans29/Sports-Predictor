"""
THE DOMAIN LIST (lane inferred-layer, PR 2; ARCHITECT addenda 634 items 2(b) and 2(g), and 753 item 6;
docs/specs/inferred-layer.md sections 3.2 and 5): the fixed list of domains the reader may read, as data in
domains.json, and its loader. It ships EMPTY.

- 753 item 6: "The reader, the terms phase as its own command, and an EMPTY list. It fetches nothing. No candidate
  domain is named by a session and none is read: a domain enters the list by my ruling on its terms receipt, one line
  of data, after my own block has fetched its terms." So a line carries that ruling and that receipt's sha256, and a
  line without either is refused.
- 634 item 2(b): "THE PILOT READS AT MOST TWO DOMAINS until its first verdict." MAX_DOMAINS is that number; a third
  line refuses the whole list, never its tail alone.
- A LINE'S PAGES ARE FIXED ADDRESSES on exactly the line's host: "https://", the host, a "/", then plain URL
  characters, with no port, no user name or password and no fragment. Each is held to the one spelling that an HTTP
  client sends as written (no "." or ".." part, no second "/" after the host's, no needless or lowercase "%" escape,
  no empty query: a client rewrites those), so the address asked for is the address that was read against the robots
  file and ruled on.
- ONE BAD LINE REFUSES THE LIST. Nothing here skips a line and carries on: a caller holds every line as ruled, or
  nothing. A refusal names the line (the first entry of "domains" is line 1), the key and the reason, and does not
  repeat a page address or a host, even one written where another value goes: an address may hold a password.
- Nothing here fetches, resolves or opens anything but the list's own file.

A line's "source" is the store's name and the systemd instance's (sp-inferred@<source>), so it is held to
store.check_source with type inferred; a host cannot be that name, because a source name has no dot.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, fields
from pathlib import Path

from src.private import store

# The shipped list, read at call time (a caller passes `path`, or a test points this attribute elsewhere).
PATH = Path(__file__).resolve().with_name("domains.json")
VERSION = 1

# 634 item 2(b): "THE PILOT READS AT MOST TWO DOMAINS until its first verdict."
MAX_DOMAINS = 2

# The names of the rules a page's own publication time may be read by: ONE per line, "none" for a site that shows no
# time this reader can use. The names are here, with the list that uses them; inferred_text.py holds what each one
# does. What a rule finds, or null, goes to the store's two shown-time columns (691 item 4(f)).
SHOWN_TIME_RULES = ("meta:article:published_time", "jsonld:datePublished", "time:datetime", "none")

# Every pattern is used with fullmatch: "$" would let a trailing newline in.
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
# Two labels or more, the last one starting with a letter: that alone leaves out every IPv4 address, in any base.
_HOST_RE = re.compile(rf"(?:{_LABEL}\.)+[a-z](?:[a-z0-9-]{{0,61}}[a-z0-9])?")
_HOST_MAX = 253
# What follows the host's "/": RFC 3986's characters of a path, then "?" and a query that is not empty. A "%" stands
# only as an escape in capital hex of a character that needs one ("%7E" is "~" and is written so). A space, a control
# character, a backslash, a "{team}" placeholder, a letter outside ASCII and "#" (a fragment) are all outside it.
_ESCAPE = r"%(?!2D|2E|5F|7E|3[0-9]|4[1-9A-F]|5[0-9A]|6[1-9A-F]|7[0-9A])[0-9A-F]{2}"
_CHAR = rf"[A-Za-z0-9\-._~!$&'()*+,;=:@/]|{_ESCAPE}"
_ADDRESS_RE = re.compile(rf"(?:{_CHAR})*(?:\?(?:{_CHAR}|\?)+)?")
# "addendum N item M", with the item's letter or roman numeral when it has one: "2(g)", "1(ii)".
_RULING_RE = re.compile(r"addendum [1-9][0-9]* item (?:0|[1-9][0-9]*)(?:\([a-z]{1,5}\))?")
# An unknown key is named in the refusal only when it looks like a name: anything else may be an address.
_KEY_NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Domain:
    """One line of the list. Its fields are a line's keys, all required and no other accepted."""
    source: str
    host: str
    pages: tuple[str, ...]
    shown_time_rule: str
    terms_ruling: str
    terms_receipt_sha256: str


KEYS = tuple(f.name for f in fields(Domain))


class _Object(dict):
    """A JSON object that remembers which of its keys were written twice (json keeps the last one silently)."""
    twice: tuple = ()


def _object(pairs) -> _Object:
    o = _Object(pairs)
    o.twice = tuple(k for k, n in Counter(k for k, _ in pairs).items() if n > 1)
    return o


def _keys_refusal(o: _Object, wanted: tuple) -> str | None:
    """Why the object's keys are not exactly `wanted`, each once; or None."""
    for k in wanted:
        if k not in o:
            return f"key {k!r}: missing"
    for k in o:
        if k not in wanted:
            named = f"key {k!r}" if _KEY_NAME_RE.fullmatch(k) else f"a key of {len(k)} characters that is no name"
            return f"{named}: not a key of the list (the keys are {', '.join(wanted)})"
    for k in o.twice:
        return f"key {k!r}: written twice"
    return None


def _host_refusal(host) -> str | None:
    if not isinstance(host, str) or not _HOST_RE.fullmatch(host) or len(host) > _HOST_MAX:
        return ("not a lowercase DNS name of two labels or more (no scheme, no port, no path, no IP address, no "
                "wildcard, no trailing dot)")
    return None


def _pages_refusal(pages, host: str) -> str | None:
    if not isinstance(pages, list) or not pages:
        return "not a list of one or more page addresses"
    prefix = f"https://{host}/"
    for i, page in enumerate(pages, 1):
        # The prefix is compared as text, not parsed: another scheme, another host, a port and a user name all fail it.
        if not isinstance(page, str) or not page.startswith(prefix):
            return (f"address {i} does not begin with https://, exactly the line's host and a \"/\" (no port, no user "
                    "name, no other host)")
        if "#" in page:
            return f"address {i} has a fragment (\"#\")"
        rest = page[len(prefix):]
        if not _ADDRESS_RE.fullmatch(rest):
            return (f"address {i} is not in plain URL characters (a space, a placeholder, a letter outside ASCII), or "
                    "has an empty query or a \"%\" escape that is lowercase or not needed")
        if rest.startswith("/"):        # requests 2.32 sends "//a" as "/a"; Python's robots parser misreads it
            return f"address {i} has a second \"/\" after the host's: the address sent might not be the address listed"
        if any(part in (".", "..") for part in rest.split("?", 1)[0].split("/")):
            return f"address {i} has a \".\" or \"..\" part: the address sent would not be the address listed"
        if page in pages[:i - 1]:
            return f"address {i} repeats an earlier one"
    return None


def _domain(n: int, line) -> Domain:
    """Line `n` as a Domain; store.Refused, naming the line and the key, when anything in it is not as ruled."""
    def refuse(why: str):
        raise store.Refused(f"the domain list, line {n}, {why}; nothing is read from the list")

    if not isinstance(line, _Object):
        raise store.Refused(f"the domain list, line {n}: not an object; nothing is read from the list")
    why = _keys_refusal(line, KEYS)
    if why:
        refuse(why)
    try:
        store.check_source(line["source"], "inferred")
    except store.Refused:           # its message repeats the value, and the value may be an address
        refuse("key 'source': not a name an inferred source can have (lowercase letters, digits, \"_\" and \"-\", 64 "
               "at most; no dot, no leading \"-\"; not a reserved name)")
    why = _host_refusal(line["host"])
    if why:
        refuse(f"key 'host': {why}")
    why = _pages_refusal(line["pages"], line["host"])
    if why:
        refuse(f"key 'pages': {why}")
    if line["shown_time_rule"] not in SHOWN_TIME_RULES:
        refuse(f"key 'shown_time_rule': not one of {', '.join(SHOWN_TIME_RULES)}")
    if not isinstance(line["terms_ruling"], str) or not _RULING_RE.fullmatch(line["terms_ruling"]):
        refuse("key 'terms_ruling': not \"addendum N item M\" (a domain is listed only by the architect's ruling on "
               "its terms receipt, 634 item 2(g))")
    if not isinstance(line["terms_receipt_sha256"], str) or not _SHA256_RE.fullmatch(line["terms_receipt_sha256"]):
        refuse("key 'terms_receipt_sha256': not 64 lowercase hex characters (the sha256 of the terms receipt's file)")
    return Domain(**{**line, "pages": tuple(line["pages"])})


def load(path=None) -> tuple[Domain, ...]:
    """Every line of the list, in its order; () for the shipped, empty one. Refused (store.Refused) when the file is
    absent, unreadable or not JSON, is another version, has more than MAX_DOMAINS lines, repeats a source or a host,
    or when any line is not exactly as the module says."""
    p = PATH if path is None else Path(path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=_object)
    except OSError as e:
        raise store.Refused(f"the domain list {p} cannot be read ({type(e).__name__})") from None
    except (ValueError, RecursionError) as e:       # JSONDecodeError and UnicodeDecodeError are both ValueErrors
        raise store.Refused(f"the domain list {p} is not JSON ({type(e).__name__})") from None
    if not isinstance(doc, _Object):
        raise store.Refused(f"the domain list {p} is not an object")
    why = _keys_refusal(doc, ("version", "domains"))
    if why:
        raise store.Refused(f"the domain list {p}, {why}")
    if type(doc["version"]) is not int or doc["version"] != VERSION:        # True == 1 and 1.0 == 1 in Python
        raise store.Refused(f"the domain list {p}, key 'version': not {VERSION}, the one version this reader knows")
    lines = doc["domains"]
    if not isinstance(lines, list):
        raise store.Refused(f"the domain list {p}, key 'domains': not a list")
    if len(lines) > MAX_DOMAINS:
        raise store.Refused(f"the domain list has {len(lines)} lines, and line {MAX_DOMAINS + 1} is one too many: the "
                            f"pilot reads at most {MAX_DOMAINS} domains until its first verdict (634 item 2(b)); "
                            "nothing is read from the list")
    out: list = []
    for n, line in enumerate(lines, 1):
        d = _domain(n, line)
        for m, earlier in enumerate(out, 1):
            for key in ("source", "host"):
                if getattr(d, key) == getattr(earlier, key):
                    raise store.Refused(f"the domain list, line {n}, key {key!r}: the same as line {m}'s; nothing is "
                                        "read from the list")
        out.append(d)
    return tuple(out)


def get(source: str, path=None) -> Domain:
    """The line of `source`. Refused when the name is not an inferred source's, when the list is refused, or when no
    line carries the name: a domain that is not listed is not read."""
    store.check_source(source, "inferred")
    listed = load(path)
    for d in listed:
        if d.source == source:
            return d
    raise store.Refused(f"source {source!r} is not on the domain list ({len(listed)} listed): a domain enters it by "
                        "the architect's ruling on its terms receipt (634 item 2(g); 753 item 6); nothing is fetched")
