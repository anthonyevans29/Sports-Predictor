"""
THE REGISTER, READ ONLY (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items 2(e), 4 and 4(i);
docs/specs/inferred-layer.md section 7.4). docs/inferred/register.json holds each element's written gate and each
lineage's declared start. This is the smallest reader of it: what is asked before a claim is written, a timed call is
made or a score is read.

- element(): "`private-init` and the writer refuse an element with no written sample and margin, and the values do not
  move." (section 7.4). Without the file every element is refused, so no claim can be stored.
- lineages(): the declared lineages of one element, which the score reports on.
- declared(): "THE DECLARED START of each lineage is written into the register by an addendum of mine, after the
  controlled tests and the operator's cap, at least a day ahead. The timer refuses a game before it." (634 item 4(i)).
  It gives the lineages made of the caller's own element, domain, prompt and builder whose start is written, each with
  its model. The timed read takes its model from here: no model is a default in the code, so the one that is called is
  the one the architect's addendum put in the register.

The shape read; nothing more of the file is judged here:
{"version": 1,
 "elements": {name: {"sample": int, "margin": number, ...}},
 "lineages": {lineage: {"declared_start": iso}}}

utc_stamp() lives here because this is the lowest of the modules that need it.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.private import store

# Read at call time, so a test points it elsewhere by monkeypatching this module's attribute.
PATH = store.REPO / "docs" / "inferred" / "register.json"
VERSION = 1

# An instant as text: a date, a time and an offset. datetime.fromisoformat is not asked, because it reads more forms on
# Python 3.11 and later than on 3.10.
INSTANT_RE = (r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt ]([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:[.,][0-9]+)?)? ?"
              r"(?:[Zz]|([+-])([0-9]{2})(?::?([0-5][0-9]))?)")


def utc_stamp(value, what: str) -> str:
    """A time as "YYYY-MM-DDTHH:MM:SSZ", from an aware datetime or a text of INSTANT_RE's form; a part of a second is
    left out. A time with no offset is Refused, never read as UTC (law 4). The message names `what` and never the
    value."""
    try:
        d = _read_instant(value) if isinstance(value, str) else value
        if isinstance(d, datetime) and d.utcoffset() is not None:
            return store._utc_iso(d)
    except (ValueError, OverflowError):             # no such day or offset, or one that leads out of the calendar
        pass
    raise store.Refused(f"{what} is not a time with its offset (UTC ISO)")


def _read_instant(value: str) -> datetime | None:
    m = re.fullmatch(INSTANT_RE, value)
    if m is None:
        return None
    year, month, day, hour, minute, second, sign, off_h, off_m = m.groups()
    offset = timedelta(hours=int(off_h or 0), minutes=int(off_m or 0)) * (-1 if sign == "-" else 1)
    return datetime(int(year), int(month), int(day), int(hour), int(minute), int(second or 0), tzinfo=timezone(offset))


def _once(pairs) -> dict:
    """A JSON object with each key written once: json keeps the last of two silently, and the other one may be the
    margin or the start that was ruled."""
    o = dict(pairs)
    if len(o) != len(pairs):
        raise store.Refused("the register writes a key twice in one object: which of the two holds is not for a "
                            "reader to pick")
    return o


def _read(path) -> dict | None:
    """The register, or None when the file is absent. Refused when it cannot be read, writes a key twice or is not of
    this version."""
    p = PATH if path is None else Path(path)
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as e:
        raise store.Refused(f"the register {p} cannot be read ({type(e).__name__})") from None
    try:
        reg = json.loads(raw, object_pairs_hook=_once)
    except (ValueError, RecursionError):
        raise store.Refused(f"the register {p} is not JSON") from None
    if not isinstance(reg, dict) or type(reg.get("version")) is not int or reg["version"] != VERSION:
        raise store.Refused(f"the register {p} is not version {VERSION} of its shape")
    return reg


def _part(reg: dict, name: str) -> dict:
    part = reg.get(name, {})
    if not isinstance(part, dict):
        raise store.Refused(f"the register's {name!r} is not an object")
    return part


def element(name: str, path=None) -> dict:
    """The element's entry, as written. Refused when the register is absent or unreadable, does not carry the element,
    or carries it with no written sample (a whole number, 1 or more) or margin (a number above 0)."""
    reg = _read(path)
    if reg is None:
        raise store.Refused(f"there is no register yet ({PATH if path is None else path}): no element has a written "
                            "sample and margin, so none is accepted (spec 7.4)")
    entry = _part(reg, "elements").get(name)
    if not isinstance(entry, dict):
        raise store.Refused(f"the register carries no element {name!r} (spec 7.4)")
    sample, margin = entry.get("sample"), entry.get("margin")
    if type(sample) is not int or sample < 1:
        raise store.Refused(f"element {name!r} has no written sample in the register (spec 7.4)")
    if type(margin) not in (int, float) or not 0 < margin < float("inf"):       # NaN passes neither
        raise store.Refused(f"element {name!r} has no written margin in the register (spec 7.4)")
    return dict(entry)


def _start(entry) -> str | None:
    """The declared start of one lineage's entry, or None where none is written."""
    if not isinstance(entry, dict):
        raise store.Refused("the register's entry for this lineage is not an object")
    start = entry.get("declared_start")
    return None if start is None else utc_stamp(start, "the lineage's declared start in the register")


def lineages(element: str, path=None) -> tuple[tuple[str, str, str], ...]:
    """Every (lineage, domain, declared start) of the register for this element, in the register's order: what the
    score reports on. One with no start written is not declared and is left out, as in declared()."""
    reg = _read(path)
    found = []
    for lineage, entry in ({} if reg is None else _part(reg, "lineages")).items():
        parts = lineage.split("|")
        start = _start(entry) if len(parts) == 5 and parts[0] == element else None
        if start is not None:
            found.append((lineage, store.check_source(parts[1], "inferred"), start))
    return tuple(found)


def declared(element: str, source: str, prompt_sha256: str, builder_version: str,
             path=None) -> tuple[tuple[str, str, str], ...]:
    """Every (lineage, model, declared start) of the register whose lineage is made of exactly these four parts and a
    model, in the register's order; () where there is none, or no register yet. A lineage is in writer.lineage's own
    form: its five parts in 634 item 4(c)'s order, joined by "|". One with no start written is left out: it is not
    declared. Two or more mean that the register declares more than one model, and which to call is not settled here.
    A start that is written and is not a time is Refused."""
    reg = _read(path)
    found = []
    for lineage, entry in ({} if reg is None else _part(reg, "lineages")).items():
        parts = lineage.split("|")
        if len(parts) != 5 or not parts[2].strip():
            continue                                # no lineage at all: writer.lineage refuses to make one
        if (parts[0], parts[1], parts[3], parts[4]) != (element, source, prompt_sha256, builder_version):
            continue
        start = _start(entry)
        if start is not None:
            found.append((lineage, parts[2], start))
    return tuple(found)
