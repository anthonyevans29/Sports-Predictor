"""THE GRADED RECORDS' HEADER (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a), verbatim in part: "as a header
line and not per game, the three graded records (the nfl-grade console, the export-nfl-results file with one top-level
field, the results-tally NFL section). The header says since when, from the entry's own certification text, so a game
called while v1 stood certified is not relabelled.").

Unit tests of the one reader the three records share, src/walters/registry.py: certification_since (the stamp of the
entry's certification_note, read only when its addendum is the one the certification field cites) and
certification_header (never raises; certified, uncertified, unread). Read-only: the real registry is read, never
written; every other state is a fixture file under tmp_path (passed as `path`, or monkeypatched onto registry.LEDGER).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.walters import registry as reg
from src.walters.nfl_predict import MODEL_VERSION

# Written out, not imported: the header the three records print on the registry as it stands (nfl-elo-v1 UNCERTIFIED
# by addendum 214, its certification_note stamped "ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(b)").
REAL_TEXT = "UNCERTIFIED — shadow, confirmation window (addendum 214 item 3)"
REAL_SINCE = "2026-11-02 10:15 ET"
REAL_HEADER = ("nfl_elo_v1 — UNCERTIFIED — shadow, confirmation window (addendum 214 item 3) (registry nfl-elo-v1), "
               "since 2026-11-02 10:15 ET; a game called before then was called while it stood certified")
KEYS = {"state", "registry_id", "text", "since", "header"}


def _real_entries() -> list[dict]:
    return json.loads(Path(reg.LEDGER).read_text())


def _nfl(entries: list[dict]) -> dict:
    return next(e for e in entries if e.get("id") == "nfl-elo-v1")


def _write(tmp_path: Path, entries, name: str = "experiments_fixture.json") -> str:
    p = tmp_path / name
    p.write_text(json.dumps(entries))
    return str(p)


# ---- the real registry ----------------------------------------------------------------------------------------------

def test_the_version_key_is_the_constant():
    assert MODEL_VERSION == "nfl_elo_v1"


def test_the_real_registry_reads_the_exact_header():
    before = hashlib.sha256(Path(reg.LEDGER).read_bytes()).hexdigest()
    h = reg.certification_header("NFL", MODEL_VERSION)
    assert set(h) == KEYS
    assert h == {"state": "uncertified", "registry_id": "nfl-elo-v1", "text": REAL_TEXT, "since": REAL_SINCE,
                 "header": REAL_HEADER}
    assert "\n" not in h["header"]                               # one line, never per game
    assert hashlib.sha256(Path(reg.LEDGER).read_bytes()).hexdigest() == before     # read-only


def test_the_real_entry_since_is_its_note_stamp():
    e = _nfl(_real_entries())
    assert e["certification_note"].startswith("ARCHITECT 2026-11-02 10:15 ET, addendum 214 ")
    assert reg.certification_since(e) == REAL_SINCE


def test_the_header_reads_ledger_at_call_time(tmp_path, monkeypatch):
    """path None reads registry.LEDGER when called, so a monkeypatched LEDGER is the file read."""
    entries = _real_entries()
    _nfl(entries)["certification"] = "certified (fixture)"
    monkeypatch.setattr(reg, "LEDGER", _write(tmp_path, entries))
    assert reg.certification_header("NFL", MODEL_VERSION)["state"] == "certified"


# ---- certified ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("via", ["path", "ledger"])
def test_a_certified_entry_reads_certified_with_its_id(tmp_path, monkeypatch, via):
    entries = _real_entries()
    _nfl(entries)["certification"] = "certified (fixture)"
    p = _write(tmp_path, entries)
    if via == "ledger":
        monkeypatch.setattr(reg, "LEDGER", p)
        h = reg.certification_header("NFL", MODEL_VERSION)
    else:
        h = reg.certification_header("NFL", MODEL_VERSION, path=p)
    assert h == {"state": "certified", "registry_id": "nfl-elo-v1", "text": None, "since": None,
                 "header": "nfl_elo_v1 — certified (registry nfl-elo-v1)"}


def test_another_family_is_untouched_soccer_reads_certified_on_the_real_registry():
    """The family key holds: soccer's v22 entry is certified on the real registry; nothing NFL leaks into it."""
    h = reg.certification_header("SOCCER", "v22")
    assert h == {"state": "certified", "registry_id": "soccer-elo-poisson-v22", "text": None, "since": None,
                 "header": "v22 — certified (registry soccer-elo-poisson-v22)"}


def test_the_nfl_version_under_another_family_is_not_read():
    """A bare version names no model (addendum 299 item 3(a)): nfl_elo_v1 under SOCCER is unread, never NFL's state."""
    h = reg.certification_header("SOCCER", MODEL_VERSION)
    assert h["state"] == "unread" and h["registry_id"] is None
    assert h["header"] == "nfl_elo_v1 — certification not read (no registry entry for SOCCER nfl_elo_v1)"


# ---- uncertified, since not read ------------------------------------------------------------------------------------

def test_a_note_citing_a_different_addendum_gives_no_since(tmp_path):
    entries = _real_entries()
    e = _nfl(entries)
    e["certification_note"] = "ARCHITECT 2026-11-05 09:00 ET, addendum 999 item 1: some other ruling about this entry."
    assert reg.certification_since(e) is None
    h = reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, entries))
    assert h["state"] == "uncertified" and h["registry_id"] == "nfl-elo-v1"
    assert h["text"] == REAL_TEXT and h["since"] is None
    assert h["header"] == f"nfl_elo_v1 — {REAL_TEXT} (registry nfl-elo-v1), since: not read"
    assert h["header"].endswith(", since: not read") and h["header"].endswith(reg.SINCE_NOT_READ)


@pytest.mark.parametrize("note", [
    "the state as of addendum 214; no stamp opens this note",
    "",
    "ARCHITECT 2026-11-02, addendum 214 item 4(b): a date with no time is not the stamp",
    " ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(b): the stamp must open the note",
])
def test_a_note_with_no_stamp_gives_no_since(tmp_path, note):
    entries = _real_entries()
    e = _nfl(entries)
    e["certification_note"] = note
    assert reg.certification_since(e) is None
    h = reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, entries))
    assert (h["state"], h["since"]) == ("uncertified", None)
    assert h["header"] == f"nfl_elo_v1 — {REAL_TEXT} (registry nfl-elo-v1), since: not read"


def test_a_missing_note_gives_no_since(tmp_path):
    entries = _real_entries()
    _nfl(entries).pop("certification_note")
    h = reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, entries))
    assert (h["state"], h["since"]) == ("uncertified", None)
    assert h["header"].endswith(", since: not read")


@pytest.mark.parametrize("entry", [
    None,
    "not a dict",
    {},
    {"certification": "UNCERTIFIED (addendum 214)"},                                         # no note
    {"certification_note": "ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(b)"},        # no certification
    {"certification": 214, "certification_note": "ARCHITECT 2026-11-02 10:15 ET, addendum 214"},
    {"certification": "UNCERTIFIED, no addendum cited",
     "certification_note": "ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(b)"},
    {"certification": "UNCERTIFIED (addendum 2140)",                                         # 2140 is not 214
     "certification_note": "ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(b)"},
])
def test_certification_since_is_none_when_not_read(entry):
    assert reg.certification_since(entry) is None


def test_certification_since_reads_the_matching_stamp():
    assert reg.certification_since({"certification": "UNCERTIFIED (addendum 7 item 1)",
                                    "certification_note": "ARCHITECT 2027-01-04 08:05 ET, addendum 7 item 1: x"}) \
        == "2027-01-04 08:05 ET"


def test_an_uncertified_state_whose_entry_cannot_be_found_says_uncertified_and_not_read(tmp_path, monkeypatch):
    """The read names an id with no entry to hand: the header keeps the state, with no text and no since."""
    monkeypatch.setattr(reg, "_certification_read", lambda family, mv, path=None: ("uncertified", "no-such-id", None))
    h = reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, _real_entries()))
    assert h == {"state": "uncertified", "registry_id": "no-such-id", "text": None, "since": None,
                 "header": "nfl_elo_v1 — UNCERTIFIED (registry no-such-id), since: not read"}


# ---- unread ---------------------------------------------------------------------------------------------------------

def test_no_entry_for_the_model_is_unread(tmp_path):
    entries = [e for e in _real_entries() if e.get("model_version") != MODEL_VERSION]
    h = reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, entries))
    assert h == {"state": "unread", "registry_id": None, "text": None, "since": None,
                 "header": "nfl_elo_v1 — certification not read (no registry entry for NFL nfl_elo_v1)"}


@pytest.mark.parametrize("via", ["path", "ledger"])
def test_a_missing_file_is_unread(tmp_path, monkeypatch, via):
    p = str(tmp_path / "no_such_registry.json")
    if via == "ledger":
        monkeypatch.setattr(reg, "LEDGER", p)
        h = reg.certification_header("NFL", MODEL_VERSION)
    else:
        h = reg.certification_header("NFL", MODEL_VERSION, path=p)
    assert h == {"state": "unread", "registry_id": None, "text": None, "since": None,
                 "header": f"nfl_elo_v1 — certification not read (no registry file at {p})"}
    assert not Path(p).exists()                                  # never created


def test_an_unparseable_file_is_unread(tmp_path):
    p = tmp_path / "broken.json"
    p.write_text("{ not json")
    h = reg.certification_header("NFL", MODEL_VERSION, path=str(p))
    assert h["state"] == "unread"
    assert h["header"] == "nfl_elo_v1 — certification not read (the registry cannot be read: JSONDecodeError)"


def test_a_file_that_is_not_a_list_is_unread(tmp_path):
    h = reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, {"entries": []}))
    assert h["header"] == "nfl_elo_v1 — certification not read (the registry is not a list of entries)"


@pytest.mark.parametrize("exc", [RuntimeError("boom"), KeyError("id"), ValueError("bad")])
def test_a_raising_read_is_unread_and_never_raises(monkeypatch, exc):
    def boom(*a, **k):
        raise exc
    monkeypatch.setattr(reg, "_certification_read", boom)
    h = reg.certification_header("NFL", MODEL_VERSION)
    assert h == {"state": "unread", "registry_id": None, "text": None, "since": None,
                 "header": f"nfl_elo_v1 — certification not read ({type(exc).__name__})"}


@pytest.mark.parametrize("family", ["", None])
def test_an_empty_family_is_unread(family):
    h = reg.certification_header(family, MODEL_VERSION)
    assert h["state"] == "unread" and h["registry_id"] is None
    assert h["header"] == f"nfl_elo_v1 — certification not read ({reg.NO_FAMILY_WHY})"


def test_an_empty_version_is_unread_and_says_so():
    h = reg.certification_header("NFL", "")
    assert h["state"] == "unread"
    assert h["header"].startswith("model version not stored — certification not read (")


def test_an_unread_header_never_reads_certified(tmp_path):
    """Law 4: no unread path prints the word certified on its own."""
    for h in (reg.certification_header("NFL", MODEL_VERSION, path=str(tmp_path / "missing.json")),
              reg.certification_header("", MODEL_VERSION),
              reg.certification_header("NFL", MODEL_VERSION, path=_write(tmp_path, []))):
        assert h["state"] == "unread"
        assert " — certification not read (" in h["header"]
        assert " — certified" not in h["header"]


# ---- one read (ARCHITECT 2026-11-30 15:35 ET, addendum 610 item 2 Q8) -------------------------------------------------

def test_the_header_reads_the_registry_once(monkeypatch):
    """The state, the entry, its text and its date come from one read of the file: load is called exactly once."""
    calls = []
    real_load = reg.load

    def counting(path=reg.LEDGER):
        calls.append(path)
        return real_load(path)
    monkeypatch.setattr(reg, "load", counting)
    h = reg.certification_header("NFL", MODEL_VERSION)
    assert h["header"] == REAL_HEADER
    assert len(calls) == 1


def test_a_registry_replaced_between_reads_never_pairs_two_copies(tmp_path, monkeypatch):
    """A file replaced after the first read (a certification ruling being deployed): the header is the FIRST copy's,
    whole. The uncertified copy is read; a second read, were there one, would see the certified copy and its text."""
    uncert = _real_entries()
    cert = json.loads(json.dumps(uncert))
    e = _nfl(cert)
    e["certification"] = "CERTIFIED (addendum 999 item 1)"
    e["certification_note"] = "ARCHITECT 2027-02-10 09:00 ET, addendum 999 item 1: certified on the forward read."
    copies = [uncert, cert]

    def replaced(path=reg.LEDGER):
        return copies.pop(0) if copies else cert
    monkeypatch.setattr(reg, "load", replaced)
    p = _write(tmp_path, uncert)                                  # exists, so the read is attempted
    h = reg.certification_header("NFL", MODEL_VERSION, path=p)
    assert h["state"] == "uncertified"
    assert h["text"] == REAL_TEXT and h["since"] == REAL_SINCE
    assert "CERTIFIED (addendum 999" not in h["header"] and "2027-02-10" not in h["header"]
    assert copies == [cert]                                       # the second copy was never read


def test_certification_of_is_unchanged_by_the_one_read(tmp_path):
    """certification_of keeps its own two-value answer on every state."""
    assert reg.certification_of("NFL", MODEL_VERSION) == ("uncertified", "nfl-elo-v1")
    assert reg.certification_of("", MODEL_VERSION)[0] == "unread"
    assert reg.certification_of("NFL", MODEL_VERSION, path=str(tmp_path / "none.json"))[0] == "unread"
